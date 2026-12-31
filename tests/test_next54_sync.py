"""Local acceptance checks for the 5.4 sync coordinator boundaries."""
import subprocess
import tempfile
import unittest
import multiprocessing
import json
import os
import signal
import io
import contextlib
import time
import threading
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

from second_brain.coordinator import SyncCoordinator
from second_brain.coordinator import _owned_task, _service_python_code, install_service, serve, uninstall_service
from second_brain.portability import lock_file
from second_brain.store import BrainError, Store
from second_brain.sync import FolderRemote, GitRemote, Sync
from second_brain.setup import setup


def _process_request(root, number, queue):
    queue.put(SyncCoordinator(root).request("process-" + str(number), priority=True))


def _process_write(root, number, queue):
    store = Store(root)
    try:
        event = store.put("note:post-cut-" + str(number), "note",
                          {"title": "Post cut " + str(number), "body": "concurrent", "topics": []})
        queue.put(event["id"])
    finally:
        store.close()


class Next54SyncTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-next54-sync-")
        self.base = Path(self.temp.name)
        self.root = self.base / "instance"
        self.store = Store.create(self.root)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def put(self, title):
        return self.store.put("note:" + title.lower().replace(" ", "-"), "note",
                              {"title": title, "body": title, "topics": []})

    def test_service_ownership_matches_escaped_windows_root(self):
        root = r"C:\Users\fixture\instance"
        python = r"C:\Python\python.exe"
        command = _service_python_code(root)
        xml = f"<Task><Command>{python}</Command><Arguments>-c {command}</Arguments></Task>"
        self.assertTrue(_owned_task(xml, python, root))
        self.assertFalse(_owned_task(xml, python, r"C:\Users\other\instance"))

    def test_coordinator_writers_for_same_root_serialize_in_process(self):
        first, second = SyncCoordinator(self.root), SyncCoordinator(self.root)
        coordinator_module = __import__("second_brain.coordinator", fromlist=["atomic", "_read"])
        real_atomic, real_read = coordinator_module.atomic, coordinator_module._read
        active = 0
        peak = 0
        guard = threading.Lock()
        barrier = threading.Barrier(2)

        def enter():
            nonlocal active, peak
            with guard:
                active += 1
                peak = max(peak, active)
            time.sleep(0.015)

        def leave():
            nonlocal active
            with guard:
                active -= 1

        def observed_atomic(path, data):
            enter()
            try: real_atomic(path, data)
            finally: leave()

        def observed_read(path):
            enter()
            try: return real_read(path)
            finally: leave()

        def send(coordinator, reason, priority):
            barrier.wait(timeout=2)
            return coordinator.request(reason, priority=priority)

        def read_status():
            barrier.wait(timeout=2)
            return first.status()

        with patch("second_brain.coordinator.lock_file"), \
             patch("second_brain.coordinator.atomic", side_effect=observed_atomic), \
             patch("second_brain.coordinator._read", side_effect=observed_read):
            workers = [threading.Thread(target=send, args=(second, "priority", True)),
                       threading.Thread(target=read_status)]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(timeout=3)
        self.assertTrue(all(not worker.is_alive() for worker in workers))
        self.assertEqual(peak, 1)
        state = json.loads((self.root / ".sync-coordinator.json").read_text(encoding="utf-8"))
        self.assertEqual([item["reason"] for item in state["requests"]], ["priority"])

    def test_corrupt_or_unreadable_coordinator_state_is_never_replaced(self):
        coordinator = SyncCoordinator(self.root)
        coordinator.request("persisted", priority=True)
        state_path = coordinator.state_path
        state_path.write_bytes(b"{broken json")
        corrupt = state_path.read_bytes()
        with self.assertRaises(BrainError) as invalid:
            coordinator.request("must not overwrite", priority=True)
        self.assertEqual(invalid.exception.code, "coordinator_state_unreadable")
        self.assertEqual(state_path.read_bytes(), corrupt)
        with patch("pathlib.Path.read_text", side_effect=PermissionError("fixture access denied")):
            with self.assertRaises(BrainError) as denied:
                coordinator.status()
        self.assertEqual(denied.exception.code, "coordinator_state_unreadable")
        self.assertEqual(state_path.read_bytes(), corrupt)
        state_path.write_text(json.dumps({"schema": 1, "requests": [1]}), encoding="utf-8")
        malformed = state_path.read_bytes()
        with self.assertRaises(BrainError) as invalid_shape:
            coordinator.request("must not overwrite malformed requests", priority=True)
        self.assertEqual(invalid_shape.exception.code, "coordinator_state_invalid")
        self.assertEqual(state_path.read_bytes(), malformed)

    def test_context_begin_remains_local_ready_when_coordinator_state_is_corrupt(self):
        from second_brain.api import Brain
        Sync(self.store).configure("folder", str(self.base / "begin-remote"), "fictional test")
        coordinator = SyncCoordinator(self.root)
        coordinator.request("persisted", priority=True)
        coordinator.state_path.write_bytes(b"{broken json")
        brain = Brain(self.root)
        try:
            result = brain.context()
            self.assertTrue(result["local_ready"])
            self.assertEqual(result["freshness"]["refresh_request"]["queued"], False)
        finally:
            brain.store.close()

    def test_worker_survives_temporary_lock_contention_and_processes_queue(self):
        Sync(self.store).configure("folder", str(self.base / "lock-contention-remote"), "fictional test")
        self.put("Wait for state lock")
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("survive lock contention", priority=True)
        with open(coordinator.lock_path, "a+b") as held:
            lock_file(held)
            coordinator.start()
            time.sleep(0.15)
            self.assertTrue(coordinator.thread.is_alive())
        try:
            result = coordinator.wait(request["request_id"], timeout=5)
            self.assertEqual(result["status"], "complete")
            self.assertIsNone(coordinator.failure)
        finally:
            coordinator.close()

    def test_native_service_entrypoint_reports_terminal_corrupt_state(self):
        SyncCoordinator(self.root).state_path.write_bytes(b"{broken json")
        with self.assertRaises(BrainError) as failed:
            serve(self.root)
        self.assertEqual(failed.exception.code, "coordinator_state_unreadable")

    def test_complete_transition_retries_without_running_sync_twice(self):
        Sync(self.store).configure("folder", str(self.base / "complete-transition-remote"), "fictional test")
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("finish after brief lock contention", priority=True)
        sync_finished = threading.Event()
        injected = False
        real_mutate = coordinator._mutate

        def fail_first_terminal_write(update):
            nonlocal injected
            if sync_finished.is_set() and not injected:
                injected = True
                raise TimeoutError("synthetic temporary lock contention")
            return real_mutate(update)

        def successful_sync(*args, **kwargs):
            sync_finished.set()
            return {"status": "synced", "events_verified": True, "inbound_complete": True}

        with patch.object(coordinator, "_mutate", side_effect=fail_first_terminal_write), \
             patch.object(Sync, "run", side_effect=successful_sync) as remote:
            coordinator.start()
            try:
                result = coordinator.wait(request["request_id"], timeout=5)
                self.assertEqual(result["status"], "complete")
                self.assertTrue(injected)
                self.assertEqual(remote.call_count, 1)
            finally:
                coordinator.close()

    def test_blocked_transition_retries_atomically_without_retrying_denial(self):
        Sync(self.store).configure("folder", str(self.base / "blocked-transition-remote"), "fictional test")
        self.put("Denied once")
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("permission denied once", priority=True)
        sync_finished = threading.Event()
        injected = False
        real_mutate = coordinator._mutate

        def fail_first_terminal_write(update):
            nonlocal injected
            if sync_finished.is_set() and not injected:
                injected = True
                raise TimeoutError("synthetic temporary lock contention")
            return real_mutate(update)

        def denied_sync(*args, **kwargs):
            sync_finished.set()
            return {"status": "pending", "error": "permission denied", "verified": False}

        with patch.object(coordinator, "_mutate", side_effect=fail_first_terminal_write), \
             patch.object(Sync, "run", side_effect=denied_sync) as remote:
            coordinator.start()
            try:
                result = coordinator.wait(request["request_id"], timeout=5)
                self.assertEqual(result["status"], "blocked")
                time.sleep(0.15)
                self.assertTrue(injected)
                self.assertEqual(remote.call_count, 1)
                state = json.loads(coordinator.state_path.read_text(encoding="utf-8"))
                self.assertEqual(state["last_request"]["status"], "blocked")
                self.assertFalse(state["blocked"]["automatic_retry"])
            finally:
                coordinator.close()

    def test_denied_automatic_poll_persists_block_before_another_poll(self):
        Sync(self.store).configure("folder", str(self.base / "poll-transition-remote"), "fictional test")
        coordinator = SyncCoordinator(self.root)
        sync_finished = threading.Event()
        injected = False
        real_mutate = coordinator._mutate

        def fail_first_terminal_write(update):
            nonlocal injected
            if sync_finished.is_set() and not injected:
                injected = True
                raise TimeoutError("synthetic temporary lock contention")
            return real_mutate(update)

        def denied_poll(*args, **kwargs):
            sync_finished.set()
            return {"status": "pending", "error": "authentication denied", "verified": False}

        with patch.object(coordinator, "_mutate", side_effect=fail_first_terminal_write), \
             patch.object(Sync, "run", side_effect=denied_poll) as remote, \
             patch("second_brain.coordinator.REMOTE_POLL_SECONDS", 0.05):
            coordinator.start()
            try:
                deadline = time.monotonic() + 3
                state = {}
                while time.monotonic() < deadline:
                    state = coordinator._read_state()
                    if state.get("blocked"):
                        break
                    time.sleep(0.02)
                self.assertTrue(state.get("blocked"))
                self.assertTrue(injected)
                time.sleep(0.15)
                self.assertEqual(remote.call_count, 1)
            finally:
                coordinator.close()

    def test_permission_error_persisting_complete_stops_worker_without_second_sync(self):
        Sync(self.store).configure("folder", str(self.base / "complete-permission-remote"), "fictional test")
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("terminal complete write failure", priority=True)
        sync_finished = threading.Event()
        injected = False
        real_mutate = coordinator._mutate

        def deny_first_terminal_write(update):
            nonlocal injected
            if sync_finished.is_set() and not injected:
                injected = True
                raise PermissionError("synthetic WinError 5")
            return real_mutate(update)

        def successful_sync(*args, **kwargs):
            sync_finished.set()
            return {"status": "synced", "events_verified": True, "inbound_complete": True}

        with patch.object(coordinator, "_mutate", side_effect=deny_first_terminal_write), \
             patch.object(Sync, "run", side_effect=successful_sync) as remote:
            coordinator.start()
            deadline = time.monotonic() + 3
            while coordinator.thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertFalse(coordinator.thread.is_alive())
            self.assertTrue(injected)
            self.assertEqual(remote.call_count, 1)
            self.assertEqual(coordinator.failure.code, "coordinator_transition_unpersisted")
            state = json.loads(coordinator.state_path.read_text(encoding="utf-8"))
            request_state = next(item for item in state["requests"] if item["id"] == request["request_id"])
            self.assertEqual(request_state["status"], "running")
            coordinator.close()

    def test_permission_error_persisting_blocked_stops_worker_without_retrying_denial(self):
        Sync(self.store).configure("folder", str(self.base / "blocked-permission-remote"), "fictional test")
        self.put("Permission denial fixture")
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("terminal blocked write failure", priority=True)
        sync_finished = threading.Event()
        injected = False
        real_mutate = coordinator._mutate

        def deny_first_terminal_write(update):
            nonlocal injected
            if sync_finished.is_set() and not injected:
                injected = True
                raise PermissionError("synthetic WinError 5")
            return real_mutate(update)

        def denied_sync(*args, **kwargs):
            sync_finished.set()
            return {"status": "pending", "error": "permission denied", "verified": False}

        with patch.object(coordinator, "_mutate", side_effect=deny_first_terminal_write), \
             patch.object(Sync, "run", side_effect=denied_sync) as remote:
            coordinator.start()
            deadline = time.monotonic() + 3
            while coordinator.thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertFalse(coordinator.thread.is_alive())
            self.assertTrue(injected)
            self.assertEqual(remote.call_count, 1)
            self.assertEqual(coordinator.failure.code, "coordinator_transition_unpersisted")
            state = json.loads(coordinator.state_path.read_text(encoding="utf-8"))
            request_state = next(item for item in state["requests"] if item["id"] == request["request_id"])
            self.assertEqual(request_state["status"], "running")
            self.assertNotIn("blocked", state)
            coordinator.close()

    def test_request_persists_without_network_and_status_uses_read_only_store(self):
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("cambios", priority=True)
        self.assertTrue(request["queued"])
        state = coordinator.status()
        self.assertEqual(state["active_request"]["id"], request["request_id"])
        self.assertEqual(state["service"], "stopped")
        self.assertEqual(state["sync"]["pending_events"], 0)

    def test_sync_acknowledges_only_frozen_outbox_ids(self):
        remote_path = self.base / "remote"
        Sync(self.store).configure("folder", str(remote_path), "Local test destination")
        first = self.put("First")
        original_put = FolderRemote.put
        created = []

        def mutate_after_cut(remote, events, store, objects=True, deadline=None):
            if not created:
                context = multiprocessing.get_context("spawn")
                queue = context.Queue()
                processes = [context.Process(target=_process_write, args=(str(self.root), n, queue)) for n in range(4)]
                for process in processes:
                    process.start()
                created.extend(queue.get(timeout=5) for _ in processes)
                for process in processes:
                    process.join(5)
                    self.assertEqual(process.exitcode, 0)
            return original_put(remote, events, store, objects, deadline)

        with patch.object(FolderRemote, "put", mutate_after_cut):
            result = Sync(self.store).run(batch_limit=1)
        self.assertTrue(result["events_verified"])
        self.assertIsNotNone(self.store.db.execute("SELECT acknowledged FROM outbox WHERE event=?", (first["id"],)).fetchone()[0])
        self.assertTrue(all(self.store.db.execute("SELECT acknowledged FROM outbox WHERE event=?", (event_id,)).fetchone()[0] is None
                            for event_id in created))

    def test_empty_git_poll_does_not_commit_or_push(self):
        remote = self.base / "events.git"
        subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
        Sync(self.store).configure("git", str(remote), "Local bare repository")
        before = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "--verify", "refs/heads/main"],
                                capture_output=True, text=True)
        self.assertNotEqual(before.returncode, 0)
        result = Sync(self.store).run()
        after = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "--verify", "refs/heads/main"],
                               capture_output=True, text=True)
        self.assertTrue(result["events_verified"])
        self.assertNotEqual(after.returncode, 0)

    def test_git_rewrite_after_verified_base_is_blocked_without_force_recovery(self):
        remote = self.base / "rewritten.git"
        clone = self.base / "rewrite"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True, capture_output=True)
        Sync(self.store).configure("git", str(remote), "Local bare repository")
        self.put("Before rewrite")
        self.assertTrue(Sync(self.store).run()["verified"])
        subprocess.run(["git", "clone", "-q", str(remote), str(clone)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(clone), "checkout", "--orphan", "rewritten"], check=True, capture_output=True)
        (clone / "unrelated.txt").write_text("replacement history", encoding="utf-8")
        subprocess.run(["git", "-C", str(clone), "add", "unrelated.txt"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(clone), "-c", "user.name=test", "-c", "user.email=test@local", "commit", "-m", "rewrite"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(clone), "push", "-q", "--force", "origin", "HEAD:main"], check=True, capture_output=True)
        result = Sync(self.store).run()
        self.assertEqual(result["status"], "pending")
        self.assertIn("historia remota cambió", result["error"])

    def test_git_forward_commit_cannot_rewrite_an_immutable_event_file(self):
        remote = self.base / "mutated.git"
        clone = self.base / "mutator"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True, capture_output=True)
        Sync(self.store).configure("git", str(remote), "Local bare repository")
        self.put("Immutable")
        self.assertTrue(Sync(self.store).run()["verified"])
        subprocess.run(["git", "clone", "-q", str(remote), str(clone)], check=True, capture_output=True)
        event_file = next((clone / "data" / "events").glob("*.json"))
        event_file.write_bytes(event_file.read_bytes() + b" ")
        subprocess.run(["git", "-C", str(clone), "add", "data/events"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(clone), "-c", "user.name=test", "-c", "user.email=test@local", "commit", "-m", "altered event"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(clone), "push", "-q", "origin", "main"], check=True, capture_output=True)
        result = Sync(self.store).run()
        self.assertEqual(result["status"], "pending")
        self.assertIn("evento inmutable", result["error"])

    def test_git_command_budget_is_shared_across_the_whole_attempt(self):
        remote = GitRemote(str(self.base / "bare.git"), "main", self.store)
        remote.deadline = time.monotonic() + 120
        calls = []

        def finish_first(*args, **kwargs):
            calls.append(args)
            remote.deadline = time.monotonic() - 1
            return SimpleNamespace(returncode=0, stdout="ok\n", stderr="")

        with patch("second_brain.sync.subprocess.run", side_effect=finish_first):
            self.assertEqual(remote.command("fetch"), "ok")
            with self.assertRaisesRegex(BrainError, "presupuesto de 120 segundos"):
                remote.command("push")
        self.assertEqual(len(calls), 1)

    def test_service_installers_prepare_and_activate_only_owned_definitions(self):
        root = self.root
        python = str(Path(__import__("sys").executable).resolve())
        with patch("pathlib.Path.home", return_value=self.base), patch("second_brain.coordinator.subprocess.run",
                return_value=SimpleNamespace(returncode=0, stdout="", stderr="")) as launchctl:
            prepared = install_service(root, platform="darwin", python=python)
            self.assertTrue(prepared["prepared"])
            self.assertFalse(prepared["enabled"])
            active = install_service(root, platform="darwin", python=python, activate=True)
            self.assertTrue(active["enabled"])
            self.assertTrue(any("bootstrap" in call.args[0] for call in launchctl.call_args_list))
            self.assertTrue(uninstall_service(root, platform="darwin", python=python)["removed"])

        with patch("second_brain.coordinator.subprocess.run",
                   return_value=SimpleNamespace(returncode=1, stdout="", stderr="not found")) as query, \
             patch("second_brain.coordinator._schtasks") as scheduler:
            prepared = install_service(root, platform="win32", python=python)
            self.assertTrue(prepared["prepared"])
            self.assertFalse(prepared["enabled"])
            active = install_service(root, platform="win32", python=python, activate=True)
            self.assertTrue(active["enabled"])
            self.assertTrue(any("/Create" in call.args[0] for call in scheduler.call_args_list))

    def test_setup_only_activates_service_when_sync_is_explicitly_enabled(self):
        with patch("second_brain.coordinator.install_service") as installer:
            installer.return_value = {"platform": "darwin", "enabled": True, "prepared": True}
            result = setup(self.root, "codex")
            self.assertFalse(result["sync_service"]["enabled"])
            installer.assert_not_called()
            Sync(self.store).configure("folder", str(self.base / "remote"), "Explicit local authorization")
            enabled = setup(self.root, "codex")
            self.assertTrue(enabled["sync_service"]["enabled"])
            installer.assert_called_once()
            self.assertTrue(installer.call_args.kwargs["activate"])

    def test_cli_status_is_local_and_disabled_instance_cannot_install_service(self):
        from second_brain.cli import main
        output = io.StringIO()
        with patch("sys.argv", ["second-brain", "--root", str(self.root), "sync-service", "status"]), \
             contextlib.redirect_stdout(output):
            main()
        state = json.loads(output.getvalue())
        self.assertEqual(state["service"], "stopped")
        self.assertEqual(state["sync"]["state"], "disabled")
        errors = io.StringIO()
        with patch("sys.argv", ["second-brain", "--root", str(self.root), "sync-service", "activate"]), \
             contextlib.redirect_stderr(errors), self.assertRaises(SystemExit) as stopped:
            main()
        self.assertEqual(stopped.exception.code, 2)
        self.assertIn("sincronización", errors.getvalue())

    def test_inbound_delta_pages_are_not_reported_verified_until_the_last_page(self):
        remote_path = self.base / "paged-remote"
        Sync(self.store).configure("folder", str(remote_path), "Local page test")
        self.store.batch([(f"signal:{number}", "signal", {"body": str(number)}, None) for number in range(501)])
        sent = Sync(self.store).run(batch_limit=600)
        self.assertTrue(sent["verified"])
        receiver = Store.create(self.base / "receiver", instance_id=self.store.config["instance"])
        try:
            Sync(receiver).configure("folder", str(remote_path), "Receive local page test")
            first = Sync(receiver).run(batch_limit=1)
            self.assertFalse(first["verified"])
            self.assertEqual(first["status"], "pending_inbound")
            self.assertFalse(first["inbound_complete"])
            self.assertIsNotNone(first["remote_observed_at"])
            second = Sync(receiver).run(batch_limit=1)
            self.assertTrue(second["verified"])
            self.assertTrue(second["inbound_complete"])
            self.assertEqual(receiver.db.execute("SELECT count(*) FROM events").fetchone()[0], 501)
        finally:
            receiver.close()

    def test_four_processes_enqueue_without_starting_duplicate_sync_workers(self):
        context = multiprocessing.get_context("spawn")
        queue = context.Queue()
        processes = [context.Process(target=_process_request, args=(str(self.root), n, queue)) for n in range(4)]
        for process in processes:
            process.start()
        results = [queue.get(timeout=5) for _ in processes]
        for process in processes:
            process.join(5)
            self.assertEqual(process.exitcode, 0)
        self.assertTrue(all(result["queued"] for result in results))
        state = json.loads((self.root / ".sync-coordinator.json").read_text())
        active = [r for r in state["requests"] if r["status"] == "queued"]
        self.assertEqual(len(active), 1)

    def test_handoff_seals_event_cut_and_reports_local_hashes_without_cloud_claim(self):
        blob = self.store.put_blob(b"handoff bytes")
        event = self.store.put("note:handoff", "note", {"title": "Handoff", "body": "ref", "original": blob})
        self.store.blob_path(blob["$blob"]).unlink()
        prepared = SyncCoordinator(self.root).prepare_handoff(request_id="fixture-handoff-request")
        manifest = json.loads(Path(prepared["manifest"]).read_text(encoding="utf-8"))
        self.assertIn(event["id"], manifest["event_cut"])
        self.assertEqual(manifest["provider_state"], "unverified")
        self.assertEqual(manifest["resources"][0]["local_state"], "not_checked")
        self.assertEqual(prepared["provider_state"], "unverified")
        handoff = self.store.event(self.store.heads("handoff:" + prepared["manifest_sha256"])[0])
        self.assertEqual(handoff["payload"]["manifest"], prepared["manifest_ref"])
        again = SyncCoordinator(self.root).prepare_handoff(request_id="fixture-handoff-request")
        self.assertEqual(again["manifest_sha256"], prepared["manifest_sha256"])
        self.assertEqual(again["request"]["request_id"], prepared["request"]["request_id"])

    def test_destination_change_requeues_all_acknowledged_events_for_new_target(self):
        event = self.put("Destination migration")
        first_remote, second_remote = self.base / "remote-a", self.base / "remote-b"
        sync = Sync(self.store)
        sync.configure("folder", str(first_remote), "authorization")
        self.assertTrue(sync.run()["verified"])
        self.assertIsNotNone(self.store.db.execute("SELECT acknowledged FROM outbox WHERE event=?", (event["id"],)).fetchone()[0])
        sync.configure("folder", str(second_remote), "authorization")
        self.assertEqual(sync.status()["state"], "pending")
        result = sync.run()
        self.assertTrue(result["verified"])
        self.assertTrue((second_remote / "events" / (event["id"] + ".json")).is_file())
        self.assertEqual(result["destination"], sync.destination_signature(self.store.config["instance"], self.store.config["sync"]))

    def test_handoff_does_not_hide_user_manifest_fields_or_pollute_note_retrieval(self):
        event = self.store.put("note:user-manifest", "note", {"title": "User manifest", "body": "User content",
                               "manifest": "ordinary text", "manifest_sha256": "ordinary metadata"})
        coordinator = SyncCoordinator(self.root)
        prepared = coordinator.prepare_handoff(request_id="owned-request")
        manifest = json.loads(Path(prepared["manifest"]).read_text())
        self.assertIn(event["id"], manifest["event_cut"])
        self.assertEqual(len(self.store.all("note")), 1)
        self.assertEqual(len(self.store.all("observation")), 1)
        self.assertEqual(coordinator.prepare_handoff(request_id="owned-request")["manifest_sha256"], prepared["manifest_sha256"])
        self.put("Later work")
        with self.assertRaisesRegex(BrainError, "otra solicitud"):
            coordinator.prepare_handoff(request_id="owned-request")

    def test_priority_request_stays_queued_until_all_outbound_pages_are_acknowledged(self):
        Sync(self.store).configure("folder", str(self.base / "request-remote"), "fictional test")
        self.store.batch([(f"note:batch-{i}", "note", {"title": str(i), "body": str(i)}, None) for i in range(3)])
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("complete all pages", priority=True)
        with patch("second_brain.coordinator.MAX_BATCH_EVENTS", 1):
            coordinator.start()
            try:
                result = coordinator.wait(request["request_id"], timeout=10)
                self.assertEqual(result["status"], "complete")
                self.assertEqual(self.store.db.execute("SELECT count(*) FROM outbox WHERE acknowledged IS NULL").fetchone()[0], 0)
            finally:
                coordinator.close()

    def test_nonretryable_denial_stops_automatic_attempts_until_explicit_request(self):
        Sync(self.store).configure("folder", str(self.base / "blocked-remote"), "fictional test")
        self.put("Pending")
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("first attempt", priority=True)
        with patch.object(Sync, "run", return_value={"status": "pending", "error": "permission denied", "verified": False}) as run, \
             patch("second_brain.coordinator.NORMAL_BATCH_SECONDS", 0), \
             patch("second_brain.coordinator.BACKOFF_BASE_SECONDS", 0):
            coordinator.start()
            try:
                self.assertEqual(coordinator.wait(request["request_id"], timeout=3)["status"], "blocked")
                time.sleep(1.2)
                self.assertEqual(run.call_count, 1)
                coordinator.request("explicit retry", priority=True, retry_blocked=True)
                deadline = time.monotonic() + 3
                while run.call_count < 2 and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertEqual(run.call_count, 2)
            finally:
                coordinator.close()

    def test_automatic_begin_and_close_requests_preserve_blocked_state(self):
        from second_brain.api import Brain
        Sync(self.store).configure("folder", str(self.base / "automatic-remote"), "fictional test")
        coordinator = SyncCoordinator(self.root)
        coordinator._set_blocked("permission denied")
        brain = Brain(self.root)
        try:
            with patch.object(Sync, "run", side_effect=AssertionError("Client must not start network")):
                brain.context()
                for reason in ("begin", "close", "changes", "delivery"):
                    result = coordinator.request(reason, priority=True)
                    self.assertFalse(result["queued"])
                    self.assertTrue(result["blocked"])
                self.assertIn("blocked", json.loads(coordinator.state_path.read_text()))
                requested = brain.call("sync", "run", {"wait_seconds": 0})
                self.assertTrue(requested["request"]["queued"])
                self.assertEqual(requested["network_owner"], "coordinator")
                self.assertNotIn("blocked", json.loads(coordinator.state_path.read_text()))
        finally:
            brain.store.close()

    def test_reconfigure_waits_for_active_attempt_and_old_ack_does_not_cover_new_target(self):
        event = self.put("Concurrent destination migration")
        first_remote, second_remote = self.base / "remote-active-a", self.base / "remote-active-b"
        sync = Sync(self.store)
        sync.configure("folder", str(first_remote), "authorization")
        entered, release = threading.Event(), threading.Event()
        original_put = FolderRemote.put

        def delayed_put(remote, events, store, objects=True, deadline=None):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("test release timed out")
            return original_put(remote, events, store, objects, deadline)

        run_result = []
        def run_in_own_store():
            store = Store(self.root)
            try:
                run_result.append(Sync(store).run())
            finally:
                store.close()
        with patch.object(FolderRemote, "put", delayed_put):
            attempt = threading.Thread(target=run_in_own_store)
            attempt.start()
            self.assertTrue(entered.wait(3))
            configured = threading.Event()
            def reconfigure():
                sync.configure("folder", str(second_remote), "authorization")
                configured.set()
            writer = threading.Thread(target=reconfigure)
            writer.start()
            time.sleep(.05)
            self.assertFalse(configured.is_set())
            release.set()
            attempt.join(5); writer.join(5)
        self.assertFalse(attempt.is_alive())
        self.assertTrue(configured.is_set())
        self.assertEqual(sync.status()["state"], "pending")
        self.assertTrue(sync.run()["verified"])
        self.assertTrue((second_remote / "events" / (event["id"] + ".json")).is_file())

    def test_service_owner_is_unique_and_running_request_recovers_after_restart(self):
        first = SyncCoordinator(self.root)
        second = SyncCoordinator(self.root)
        first.start()
        deadline = __import__("time").monotonic() + 2
        while first._service_state() != "running" and __import__("time").monotonic() < deadline:
            __import__("time").sleep(.01)
        second.start()
        self.assertEqual(first._service_state(), "running")
        self.assertEqual(second._service_state(), "running")
        first.close()
        second.close()
        state = {"schema": 1, "requests": [{"id": "crashed", "status": "running", "priority": True}]}
        (self.root / ".sync-coordinator.json").write_text(json.dumps(state), encoding="utf-8")
        recovered = SyncCoordinator(self.root)
        recovered._recover_requests()
        self.assertEqual(json.loads((self.root / ".sync-coordinator.json").read_text())["requests"][0]["status"], "queued")

    def test_service_process_starts_outside_client_cwd_without_pythonpath(self):
        other = self.base / "other-cwd"
        other.mkdir()
        env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
        process = subprocess.Popen([__import__("sys").executable, "-c", _service_python_code(self.root)],
                                   cwd=other, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 5
            while SyncCoordinator(self.root)._service_state() != "running" and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertEqual(SyncCoordinator(self.root)._service_state(), "running")
        finally:
            process.send_signal(signal.SIGTERM)
            process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
