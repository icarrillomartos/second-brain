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

from second_brain.coordinator import SyncCoordinator, status_snapshot
from second_brain.coordinator import _owned_task, _service_python_code, install_service, serve, uninstall_service
from second_brain.portability import lock_file
from second_brain.store import BrainError, Store
from second_brain.sync import FolderRemote, GitRemote, Sync
from second_brain.setup import setup


def _process_request(root, number, queue):
    coordinator = SyncCoordinator(root)
    request_id = "process-request-" + str(number)
    deadline = time.monotonic() + 4.5
    while True:
        result = coordinator.request("process-" + str(number), priority=True, request_id=request_id)
        if result.get("queued") or result.get("code") != "coordinator_busy" or time.monotonic() >= deadline:
            queue.put({"submitted_id": request_id, "result": result})
            return
        time.sleep(0.02)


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

    @staticmethod
    def _read_state_until(coordinator, predicate, deadline):
        """Poll while tolerating only the coordinator's documented busy result."""
        state = {}
        while time.monotonic() < deadline:
            try:
                state = coordinator._read_state(timeout=min(0.05, max(0.001, deadline - time.monotonic())))
            except TimeoutError:
                if time.monotonic() >= deadline:
                    break
                time.sleep(min(0.01, max(0, deadline - time.monotonic())))
                continue
            if predicate(state):
                return state
            time.sleep(min(0.01, max(0, deadline - time.monotonic())))
        return state

    def test_service_ownership_matches_escaped_windows_root(self):
        root = r"C:\Users\fixture\instance"
        python = r"C:\Python\python.exe"
        command = _service_python_code(root)
        xml = f"<Task><Command>{python}</Command><Arguments>-c {command}</Arguments></Task>"
        self.assertTrue(_owned_task(xml, python, root))
        self.assertFalse(_owned_task(xml, python, r"C:\Users\other\instance"))

    def test_coordinator_writers_for_same_root_serialize_in_process(self):
        first, second = SyncCoordinator(self.root), SyncCoordinator(self.root)
        coordinator_module = __import__("second_brain.coordinator", fromlist=["_read"])
        real_read = coordinator_module._read
        seed = first.request("seed-existing-state", priority=True)
        self.assertTrue(seed["queued"])
        reader_entered = threading.Event()
        release_reader = threading.Event()
        concurrent_access = threading.Event()
        results = {}
        errors = []

        def observed_read(path):
            if threading.current_thread().name == "coord-status-reader":
                reader_entered.set()
                if not release_reader.wait(timeout=2):
                    raise TimeoutError("test did not release its state reader")
            elif threading.current_thread().name == "coord-request-writer":
                if reader_entered.is_set() and not release_reader.is_set():
                    concurrent_access.set()
            elif reader_entered.is_set() and not release_reader.is_set():
                concurrent_access.set()
            return real_read(path)

        def capture(name, operation):
            try:
                results[name] = operation()
            except BaseException as exc:
                errors.append(exc)

        reader = threading.Thread(target=capture, name="coord-status-reader", args=("status", first.status))
        writer = threading.Thread(target=capture, name="coord-request-writer",
                                  args=("request", lambda: second.request("parallel-write", priority=False,
                                                                            request_id="parallel-write-001")))

        with patch("second_brain.coordinator.lock_file"), \
             patch("second_brain.coordinator._read", side_effect=observed_read):
            reader.start()
            try:
                self.assertTrue(reader_entered.wait(timeout=2))
                acquired = second._mutex.acquire(blocking=False)
                if acquired:
                    second._mutex.release()
                self.assertFalse(acquired, "the shared-root mutex was not held during the state read")
                writer.start()
                overlapped = concurrent_access.wait(timeout=0.04)
            finally:
                release_reader.set()
                reader.join(timeout=3)
                if writer.ident is not None:
                    writer.join(timeout=3)
        self.assertFalse(reader.is_alive())
        self.assertFalse(writer.is_alive())
        self.assertEqual(errors, [])
        self.assertFalse(overlapped)
        request = results["request"]
        self.assertFalse(concurrent_access.is_set())
        if not request["queued"] and not request.get("blocked"):
            request = second.request("parallel-write", priority=False, request_id="parallel-write-001")
        self.assertTrue(request["queued"])
        state = json.loads((self.root / ".sync-coordinator.json").read_text(encoding="utf-8"))
        self.assertEqual({item["reason"] for item in state["requests"]}, {"seed-existing-state", "parallel-write"})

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
                state = self._read_state_until(coordinator, lambda value: bool(value.get("blocked")), deadline)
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

    def test_wait_does_not_busy_spin_or_consume_worker_wake(self):
        coordinator = SyncCoordinator(self.root)
        reads = []
        coordinator.wake.set()
        def queued_state(**kwargs):
            reads.append(time.monotonic())
            return {"schema": 1, "requests": [{"id": "queued-fixture", "status": "queued"}]}
        with patch.object(coordinator, "_read_state", side_effect=queued_state):
            result = coordinator.wait("queued-fixture", timeout=0.15)
        self.assertTrue(result["wait_expired"])
        self.assertLessEqual(len(reads), 4, "wait spun on a pre-set worker wake event")
        self.assertTrue(coordinator.wake.is_set(), "client wait consumed the worker's wake signal")

    def test_wait_retries_transient_busy_and_preserves_last_observation(self):
        coordinator = SyncCoordinator(self.root)
        complete = {"schema": 1, "requests": [{"id": "busy-read", "status": "complete"}]}
        with patch.object(coordinator, "_read_state", side_effect=[TimeoutError("busy"), complete]):
            result = coordinator.wait("busy-read", timeout=0.3)
        self.assertEqual(result["status"], "complete")
        self.assertNotIn("wait_expired", result)

        queued = {"schema": 1, "requests": [{"id": "busy-read", "status": "queued", "reasons": ["fixture"]}]}
        reads = 0
        def queued_then_busy(**kwargs):
            nonlocal reads
            reads += 1
            if reads == 1:
                return queued
            raise TimeoutError("synthetic busy")
        with patch.object(coordinator, "_read_state", side_effect=queued_then_busy):
            result = coordinator.wait("busy-read", timeout=0.12)
        self.assertEqual(result["status"], "queued")
        self.assertTrue(result["wait_expired"])

    def test_wait_busy_exhaustion_is_unknown_and_read_errors_still_propagate(self):
        coordinator = SyncCoordinator(self.root)
        unobserved = coordinator.wait("zero-budget", timeout=0)
        self.assertEqual(unobserved, {"id": "zero-budget", "status": "unknown",
                                      "wait_expired": True, "observation": "not_observed"})
        with patch.object(coordinator, "_read_state", side_effect=TimeoutError("busy")):
            result = coordinator.wait("never-observed", timeout=0.12)
        self.assertEqual(result, {"id": "never-observed", "status": "unknown",
                                  "wait_expired": True, "observation": "busy"})
        with patch.object(coordinator, "_read_state", side_effect=PermissionError("denied")):
            with self.assertRaises(PermissionError):
                coordinator.wait("permission-denied", timeout=0.2)
        with patch.object(coordinator, "_read_state", side_effect=BrainError("corrupt", code="coordinator_state_invalid")):
            with self.assertRaises(BrainError) as invalid:
                coordinator.wait("corrupt", timeout=0.2)
        self.assertEqual(invalid.exception.code, "coordinator_state_invalid")

    def test_read_state_uses_one_budget_for_mutex_and_file_lock(self):
        coordinator = SyncCoordinator(self.root)
        clock = SimpleNamespace(now=0.0)
        lock_attempts = []

        class FakeClock:
            @staticmethod
            def monotonic():
                return clock.now

            @staticmethod
            def sleep(_seconds):
                clock.now += 0.015

        class ConsumingMutex:
            def acquire(self, timeout=None):
                self.timeout = timeout
                clock.now += 0.03
                return True

            @staticmethod
            def release():
                pass

        def busy_file_lock(_file, blocking=False):
            lock_attempts.append(blocking)
            raise BlockingIOError("fixture keeps the file lock busy")

        coordinator._mutex = ConsumingMutex()
        with patch("second_brain.coordinator.time", FakeClock), \
             patch("second_brain.coordinator.lock_file", side_effect=busy_file_lock):
            with self.assertRaises(TimeoutError):
                coordinator._read_state(timeout=0.04)

        self.assertAlmostEqual(coordinator._mutex.timeout, 0.04)
        # 30 ms are consumed by the mutex; the file-lock loop gets only the
        # remaining 10 ms and must not start another full timeout window.
        self.assertEqual(len(lock_attempts), 2)
        self.assertGreater(clock.now, 0.04)

    def test_wait_handles_transient_and_exhausted_real_mutex_contention(self):
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("mutex deadline fixture", priority=True, request_id="mutex-wait")
        coordinator._mutate(lambda state: next(item for item in state["requests"]
                                               if item["id"] == request["request_id"]).update(status="complete"))
        raw_mutex = coordinator._mutex
        reader_attempted = threading.Event()

        class ObservedMutex:
            def acquire(self, *args, **kwargs):
                reader_attempted.set()
                return raw_mutex.acquire(*args, **kwargs)

            def release(self):
                return raw_mutex.release()

        coordinator._mutex = ObservedMutex()
        raw_mutex.acquire()
        main_holds_mutex = True
        result_box = {}
        waiter = threading.Thread(target=lambda: result_box.setdefault(
            "result", coordinator.wait(request["request_id"], timeout=0.3)))
        waiter.start()
        try:
            self.assertTrue(reader_attempted.wait(timeout=1))
            raw_mutex.release()
            main_holds_mutex = False
            waiter.join(timeout=1)
            self.assertFalse(waiter.is_alive())
            self.assertEqual(result_box["result"]["status"], "complete")
        finally:
            if main_holds_mutex:
                raw_mutex.release()
            if waiter.is_alive():
                waiter.join(timeout=1)

        reader_attempted.clear()
        holder_ready = threading.Event()
        release_holder = threading.Event()
        holder_errors = []

        def retain_mutex():
            acquired = raw_mutex.acquire(timeout=1)
            if not acquired:
                holder_errors.append("could not acquire mutex")
                return
            try:
                holder_ready.set()
                if not release_holder.wait(timeout=1):
                    holder_errors.append("release signal was not received")
            finally:
                raw_mutex.release()

        holder = threading.Thread(target=retain_mutex)
        holder.start()
        try:
            self.assertTrue(holder_ready.wait(timeout=1))
            result = coordinator.wait(request["request_id"], timeout=0.04)
            self.assertEqual(result["status"], "unknown")
            self.assertEqual(result["observation"], "busy")
            self.assertTrue(result["wait_expired"])
        finally:
            release_holder.set()
            holder.join(timeout=1)
            self.assertFalse(holder.is_alive())
        self.assertEqual(holder_errors, [])

    def test_request_busy_preserves_explicit_retry_id_and_legacy_missing_id_shape(self):
        coordinator = SyncCoordinator(self.root)
        with patch.object(coordinator, "_mutate", side_effect=TimeoutError("busy")):
            explicit = coordinator.request("busy fixture", priority=True, request_id="stable-busy-id")
            generated = coordinator.request("busy fixture", priority=True)
        self.assertFalse(explicit["queued"])
        self.assertEqual(explicit["code"], "coordinator_busy")
        self.assertEqual(explicit["request_id"], "stable-busy-id")
        self.assertFalse(generated["queued"])
        self.assertEqual(generated["code"], "coordinator_busy")
        self.assertIsNone(generated["request_id"])

    def test_explicit_sync_busy_response_does_not_wait_or_claim_verified(self):
        from second_brain.api import Brain
        brain = Brain(self.root)
        try:
            busy = {"queued": False, "request_id": "explicit-busy-id",
                    "priority": True, "code": "coordinator_busy", "reason": "busy"}
            with patch.object(SyncCoordinator, "request", return_value=busy), \
                 patch.object(SyncCoordinator, "wait") as wait:
                result = brain.sync_run(wait_seconds=0.1)
            self.assertEqual(result["request"], busy)
            self.assertIsNone(result["attempt"])
            self.assertFalse(result["verified"])
            wait.assert_not_called()
        finally:
            brain.store.close()

    def test_delivery_keeps_local_result_when_coordinator_wait_is_busy(self):
        from second_brain.api import Brain
        Sync(self.store).configure("folder", str(self.base / "delivery-wait-remote"), "fixture authorization")
        brain = Brain(self.root)
        try:
            with patch.object(SyncCoordinator, "_read_state", side_effect=TimeoutError("busy")), \
                 patch("second_brain.api.Work.deliver", return_value={"status": "local_delivered", "receipt": "fixture"}) as local:
                result = brain.deliver("fixture-receipt", wait_seconds=0.12)
            self.assertEqual(result["status"], "local_delivered")
            local.assert_called_once_with("fixture-receipt")
        finally:
            brain.store.close()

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
                return_value=SimpleNamespace(returncode=0, stdout="", stderr="")) as launchctl, \
             patch("second_brain.coordinator.os.getuid", return_value=12345, create=True):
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

    def test_darwin_uninstall_handles_escaped_root_and_preserves_foreign_definition(self):
        import plistlib
        root = self.base / "instance-quote-'backslash-\\-fixture"
        python = str(Path(__import__("sys").executable).resolve())
        with patch("pathlib.Path.home", return_value=self.base), \
             patch("second_brain.coordinator.subprocess.run",
                   return_value=SimpleNamespace(returncode=0, stdout="", stderr="")) as launchctl, \
             patch("second_brain.coordinator.os.getuid", return_value=12345, create=True):
            prepared = install_service(root, platform="darwin", python=python)
            destination = Path(prepared["definition"])
            self.assertTrue(uninstall_service(root, platform="darwin", python=python)["removed"])
            self.assertFalse(destination.exists())

            foreign = {"Label": prepared["label"], "ProgramArguments": [python, "-c", "import sys; sys.path.insert(0, '/other'); from second_brain.coordinator import main; main(['--root', '/other'])"]}
            destination.write_bytes(plistlib.dumps(foreign, fmt=plistlib.FMT_XML))
            before = destination.read_bytes()
            call_count = launchctl.call_count
            with self.assertRaisesRegex(OSError, "no coincide con esta instancia"):
                uninstall_service(root, platform="darwin", python=python)
            self.assertEqual(destination.read_bytes(), before)
            self.assertEqual(launchctl.call_count, call_count)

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
        self.assertTrue(all(item["result"]["queued"] for item in results))
        state = json.loads((self.root / ".sync-coordinator.json").read_text())
        active = [r for r in state["requests"] if r["status"] == "queued"]
        self.assertEqual(len(active), 1)
        self.assertEqual(set(active[0]["reasons"]), {"process-" + str(n) for n in range(4)})
        self.assertEqual({item["submitted_id"] for item in results},
                         {"process-request-" + str(i) for i in range(4)})
        self.assertEqual({item["result"]["request_id"] for item in results}, {active[0]["id"]})
        self.assertFalse((self.root / ".sync-coordinator-owner.lock").exists(),
                         "client requests must not start or claim the sync worker")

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
        try:
            first.start()
            deadline = time.monotonic() + 2
            while first._owner_lock is None and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertIsNotNone(first._owner_lock)
            second.start()
            second.thread.join(timeout=1)
            self.assertFalse(second.thread.is_alive(), "a second coordinator must not acquire the held owner lock")
            self.assertTrue(first.thread.is_alive())
            self.assertIsNotNone(first._owner_lock)
            self.assertIsNone(second._owner_lock)
        finally:
            first.close()
            second.close()
            if first.thread is not None:
                first.thread.join(timeout=1)
            if second.thread is not None:
                second.thread.join(timeout=1)
        state = {"schema": 1, "requests": [{"id": "crashed", "status": "running", "priority": True}]}
        (self.root / ".sync-coordinator.json").write_text(json.dumps(state), encoding="utf-8")
        recovered = SyncCoordinator(self.root)
        recovered._recover_requests()
        recovered_state = json.loads((self.root / ".sync-coordinator.json").read_text())
        self.assertEqual(recovered_state["requests"][0]["status"], "blocked")
        self.assertEqual(recovered_state["last_attempt"]["outcome"], "outcome_unknown")
        self.assertFalse(recovered_state["blocked"]["automatic_retry"])

    def test_service_stop_interrupts_bounded_owner_lock_retry(self):
        coordinator = SyncCoordinator(self.root)
        attempted = threading.Event()
        real_lock = lock_file

        def held_owner(stream, blocking=True):
            if (Path(stream.name).name == ".sync-coordinator-owner.lock"
                    and threading.current_thread().name == "second-brain-sync-coordinator"):
                attempted.set()
                raise BlockingIOError("synthetic other owner")
            return real_lock(stream, blocking=blocking)

        with patch("second_brain.coordinator.lock_file", side_effect=held_owner), \
             patch.object(Sync, "run") as remote:
            coordinator.start()
            try:
                self.assertTrue(attempted.wait(timeout=1))
            finally:
                coordinator.close(timeout=1)
            self.assertFalse(coordinator.thread.is_alive())
            self.assertIsNone(coordinator._owner_lock)
            remote.assert_not_called()

    def test_owner_start_retries_while_status_observer_holds_owner_lock(self):
        first = SyncCoordinator(self.root)
        first.request("owner startup observer", priority=True)
        owner_path = self.root / ".sync-coordinator-owner.lock"
        release_observer = threading.Event()
        worker_attempted = threading.Event()
        real_lock = lock_file

        def observed_lock(stream, blocking=True):
            is_owner_probe = Path(stream.name).name == owner_path.name
            is_worker_owner = (is_owner_probe
                               and threading.current_thread().name == "second-brain-sync-coordinator")
            if is_owner_probe and not release_observer.is_set():
                if is_worker_owner:
                    worker_attempted.set()
                raise BlockingIOError("synthetic status observer holds owner lock")
            try:
                return real_lock(stream, blocking=blocking)
            except BlockingIOError:
                if is_worker_owner:
                    worker_attempted.set()
                raise

        try:
            with patch("second_brain.coordinator.lock_file", side_effect=observed_lock):
                first.start()
                self.assertTrue(worker_attempted.wait(timeout=1))
                status = status_snapshot(self.root)
                self.assertEqual(status["service"], "running")
                release_observer.set()
                deadline = time.monotonic() + 1
                while first._owner_lock is None and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertIsNotNone(first._owner_lock)
                self.assertTrue(first.thread.is_alive())
        finally:
            release_observer.set()
            first.close()
            if first.thread is not None:
                first.thread.join(timeout=1)

    def test_durable_attempt_write_failure_prevents_sync_call(self):
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("intent must be durable", priority=True)
        real_mutate = coordinator._mutate
        def refuse_intent(update):
            preview = json.loads(coordinator.state_path.read_text(encoding="utf-8"))
            update(preview)
            if preview.get("active_attempt"):
                raise PermissionError("synthetic write denial")
            return real_mutate(update)
        with patch.object(coordinator, "_mutate", side_effect=refuse_intent), \
             patch.object(Sync, "run") as remote:
            coordinator.start()
            try:
                time.sleep(0.15)
                remote.assert_not_called()
            finally:
                coordinator.close()
        saved = json.loads(coordinator.state_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["requests"][0]["status"], "queued")
        self.assertNotIn("active_attempt", saved)

    def test_restart_with_ambiguous_request_attempt_does_not_repeat_network_in_subprocess(self):
        import sys
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("simulated crash after remote attempt", priority=True)
        state = json.loads(coordinator.state_path.read_text(encoding="utf-8"))
        attempt = {"id": "attempt-crashed", "kind": "request", "request_id": request["request_id"], "started": "fixture"}
        state["requests"][0]["status"] = "running"
        state["active_attempt"] = attempt
        coordinator.state_path.write_text(json.dumps(state), encoding="utf-8")
        marker = self.base / "unexpected-remote-call"
        package_root = str(Path(__file__).resolve().parents[1])
        child = (
            "import sys,time;sys.path.insert(0," + repr(package_root) + ");from pathlib import Path;from unittest.mock import patch;"
            "from second_brain.coordinator import SyncCoordinator;from second_brain.sync import Sync;"
            "root=Path(sys.argv[1]); marker=Path(sys.argv[2]); c=SyncCoordinator(root);"
            "fn=lambda *a,**k:(marker.write_text('called'),{'status':'synced'})[1];"
            "p=patch.object(Sync,'run',side_effect=fn);p.start();c.start();"
            "deadline=time.monotonic()+3;"
            "exec(\"while time.monotonic()<deadline and not c._read_state().get('blocked'):\\n time.sleep(.02)\");"
            "c.close();p.stop();s=c._read_state();assert s['blocked']['outcome']=='outcome_unknown';"
            "assert not marker.exists();assert s['requests'][0]['status']=='blocked'"
        )
        result = subprocess.run([sys.executable, "-c", child, str(self.root), str(marker)],
                                cwd=str(self.base), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        saved = json.loads(coordinator.state_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["last_attempt"]["outcome"], "outcome_unknown")
        self.assertFalse(marker.exists())
        sync_status = Sync(self.store).status()
        self.assertEqual(sync_status["control_state"], "outcome_unknown")
        self.assertEqual(sync_status["coordinator"]["blocked"]["next_operation"], "sync.run")

    def test_explicit_retry_after_unknown_keeps_history_and_runs_new_attempt(self):
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("retry after ambiguity", priority=True, request_id="retry-unknown")
        state = json.loads(coordinator.state_path.read_text(encoding="utf-8"))
        state["requests"][0]["status"] = "running"
        state["active_attempt"] = {"id": "attempt-unknown", "kind": "request",
                                   "request_id": request["request_id"], "started": "fixture"}
        coordinator.state_path.write_text(json.dumps(state), encoding="utf-8")
        coordinator._recover_requests()
        retried = coordinator.request("retry after ambiguity", priority=True,
                                      request_id=request["request_id"], retry_blocked=True)
        self.assertTrue(retried["queued"])
        result = {"status": "synced", "events_verified": True, "inbound_complete": True}
        with patch.object(Sync, "run", return_value=result) as remote:
            coordinator.start()
            try:
                finished = coordinator.wait(request["request_id"], timeout=3)
                self.assertEqual(finished["status"], "complete")
                self.assertEqual(remote.call_count, 1)
            finally:
                coordinator.close()
        saved = json.loads(coordinator.state_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["attempt_history"][0]["outcome"], "outcome_unknown")
        self.assertEqual(saved["last_attempt"]["outcome"], "complete")

    def test_sync_exception_blocks_same_request_and_explicit_retry_runs_again(self):
        coordinator = SyncCoordinator(self.root)
        request = coordinator.request("exception retry proof", priority=True, request_id="exception-retry")
        success = {"status": "synced", "events_verified": True, "inbound_complete": True}
        with patch.object(Sync, "run", side_effect=[ValueError("synthetic ambiguous result"), success]) as remote:
            coordinator.start()
            try:
                first = coordinator.wait(request["request_id"], timeout=3)
                self.assertEqual(first["status"], "blocked")
                self.assertEqual(first["result"]["status"], "outcome_unknown")
                retry = coordinator.request("exception retry proof", priority=True,
                                            request_id=request["request_id"], retry_blocked=True)
                self.assertTrue(retry["queued"])
                second = coordinator.wait(request["request_id"], timeout=3)
                self.assertEqual(second["status"], "complete")
                self.assertEqual(remote.call_count, 2)
            finally:
                coordinator.close()
        saved = json.loads(coordinator.state_path.read_text(encoding="utf-8"))
        outcomes = [item["outcome"] for item in saved["attempt_history"]]
        self.assertIn("outcome_unknown", outcomes)
        self.assertIn("complete", outcomes)

    def test_automatic_poll_records_offline_and_partial_outcomes_honestly(self):
        cases = (
            ("offline", {"status": "pending", "error": "network unreachable"}, "retryable_error"),
            ("partial", {"status": "pending_inbound", "events_verified": True,
                          "inbound_complete": False}, "partial"),
        )
        for name, result, expected in cases:
            with self.subTest(outcome=name):
                root = self.base / ("poll-" + name)
                store = Store.create(root)
                coordinator = SyncCoordinator(root)
                finish_attempt = coordinator._finish_attempt
                def stop_after_finish(*args, **kwargs):
                    finish_attempt(*args, **kwargs)
                    coordinator.stop_event.set()
                with patch.object(Sync, "run", return_value=result) as remote, \
                     patch.object(coordinator, "_finish_attempt", side_effect=stop_after_finish), \
                     patch("second_brain.coordinator.REMOTE_POLL_SECONDS", 0):
                    coordinator.start()
                    try:
                        deadline = time.monotonic() + 3
                        state = self._read_state_until(coordinator,
                                                       lambda value: bool(value.get("last_attempt")), deadline)
                        self.assertEqual(state.get("last_attempt", {}).get("outcome"), expected)
                        self.assertEqual(remote.call_count, 1)
                    finally:
                        coordinator.close()
                        store.close()

    def test_restart_with_ambiguous_poll_attempt_does_not_call_sync(self):
        import sys
        coordinator = SyncCoordinator(self.root)
        state = {"schema": 1, "requests": [],
                 "active_attempt": {"id": "poll-crashed", "kind": "poll", "request_id": None, "started": "fixture"}}
        coordinator.state_path.write_text(json.dumps(state), encoding="utf-8")
        coordinator.lock_path.touch()
        marker = self.base / "unexpected-poll-call"
        package_root = str(Path(__file__).resolve().parents[1])
        child = (
            "import sys,time;sys.path.insert(0," + repr(package_root) + ");from pathlib import Path;from unittest.mock import patch;"
            "from second_brain.coordinator import SyncCoordinator;from second_brain.sync import Sync;"
            "root=Path(sys.argv[1]); marker=Path(sys.argv[2]); c=SyncCoordinator(root);"
            "fn=lambda *a,**k:(marker.write_text('called'),{'status':'synced'})[1];"
            "p=patch.object(Sync,'run',side_effect=fn);p.start();q=patch('second_brain.coordinator.REMOTE_POLL_SECONDS',0);q.start();"
            "c.start();time.sleep(.2);c.close();p.stop();q.stop();"
            "s=c._read_state();assert s['blocked']['outcome']=='outcome_unknown';assert not marker.exists()"
        )
        result = subprocess.run([sys.executable, "-c", child, str(self.root), str(marker)],
                                cwd=str(self.base), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(marker.exists())

    def test_sync_status_does_not_create_coordinator_sidecars(self):
        for name in (".sync-coordinator.json", ".sync-coordinator.lock", ".sync-coordinator-owner.lock"):
            path = self.root / name
            if path.exists():
                path.unlink()
        status = Sync(self.store).status()
        self.assertEqual(status["coordinator"]["service"], "stopped")
        self.assertFalse((self.root / ".sync-coordinator.json").exists())
        self.assertFalse((self.root / ".sync-coordinator.lock").exists())
        self.assertFalse((self.root / ".sync-coordinator-owner.lock").exists())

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
