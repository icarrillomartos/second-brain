"""Continuity measured by results (feedback 11, R1-R6) and the two-channel design (D9, C13-C16).

Two instance folders on one computer stand in for two Macs; a local folder or bare Git
repository stands in for the remote. Nothing here proves a cloud upload.
"""
import json
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from second_brain.api import Brain
from second_brain.store import Store, canonical, blob_ids
from second_brain.store import BrainError
from second_brain.sync import restore
from second_brain.coordinator import SyncCoordinator

EMPTY = {"memory_refs": [], "memory_empty_reason": "Sin memoria previa", "gaps": [], "external_refs": []}
CRITERIA = [{"id": "brief", "description": "Una página"}]


class ContinuityTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-continuity-")
        self.base = Path(self.temp.name)
        Store.create(self.base / "a").close()
        self.a = Brain(self.base / "a")
        self.opened = [self.a]
        self.coordinators = []

    def tearDown(self):
        for coordinator in self.coordinators:
            coordinator.close()
        for brain in self.opened:
            brain.store.close()
        self.temp.cleanup()

    def brain(self, root):
        brain = Brain(root); self.opened.append(brain); return brain

    def coordinator(self, store):
        coordinator = SyncCoordinator(store.root)
        coordinator.start()
        self.coordinators.append(coordinator)
        return coordinator

    def delivered_job(self, brain):
        brain.context(model="m-a")
        w = brain.work
        job = w.create("Escribe la nota", "Nota breve", ["nota.md"], CRITERIA, scope=["notas"], context=EMPTY)
        job = w.approve(job["entity"], job["id"], "Sí", "Aprueba")
        job = w.checkpoint(job["entity"], job["id"], "Borrador avanzado; falta la última fuente", "Revisar la fuente y cerrar")
        job = w.artifact(job["entity"], job["id"], "nota.md", text="Una página sobre continuidad.\n")
        w.review(job["entity"], "brief", ["nota.md"], True, "Cabe en una página", reviewer={"role": "reviewer", "model": "m-r"})
        sealed = w.seal(job["entity"], job["id"], "Nada nuevo que aprender")
        return sealed["job"], sealed["receipt"]

    def test_r1_r2_r5_r6_resume_on_another_computer_without_asking_to_sync(self):
        remote = self.base / "remote"
        self.a.sync.configure("folder", str(remote), "Autorizo la copia de prueba")
        job, receipt = self.delivered_job(self.a)
        self.coordinator(self.a.store)
        delivery = self.a.deliver(receipt["entity"], wait_seconds=5)
        self.assertEqual(delivery["remote"]["state"], "pending")  # configured-folder presence is not provider proof
        self.assertTrue(delivery["remote"]["events_acknowledged"])
        self.assertTrue(delivery["remote"]["last_sync"]["events_verified"])
        self.assertTrue(delivery["remote"]["last_sync"]["inbound_complete"])
        for artifact in delivery["artifacts"]:
            self.assertEqual(Path(artifact["path"]).read_bytes(), self.a.store.read_blob(artifact["sha256"]))
        self.assertNotIn("nube", delivery["remote"]["statement"].split("no prueba")[0])
        # R1: the other computer sees the job and its next action at begin; R2: nobody asked to sync.
        recovered = restore(self.base / "b", "folder", str(remote), "Recuperar en el otro equipo")
        self.assertTrue(recovered["complete"])
        b = self.brain(self.base / "b")
        opening = b.context(job=job["entity"])
        found = [j for j in opening["jobs"] if j["entity"] == job["entity"]][0]
        self.assertEqual((found["status"], found["next_action"]), ("delivered", "Feedback opcional; versión conservada"))
        self.assertEqual(opening["job"]["payload"]["summary"], "Borrador avanzado; falta la última fuente")
        # R5: nothing lost, counted across events and originals, each original hash-verified.
        self.assertEqual(sorted(e["id"] for e in self.a.store.export_events()), sorted(e["id"] for e in b.store.export_events()))
        for event in b.store.export_events():
            for blob in blob_ids(event["payload"]):
                b.store.read_blob(blob)
        # R6: resuming costs one call and a bounded payload; no memory re-read, no production repeated.
        self.assertEqual(b.session["retrieval"]["calls"], 1)
        self.assertLess(len(canonical(opening)), 8000)
        self.assertEqual(len(b.store.all("receipt")), 1)
        self.assertEqual(b.work.deliver(receipt["entity"])["artifacts"][0]["sha256"], receipt["payload"]["artifacts"]["nota.md"]["content"]["$blob"])

    def test_r3_r4_parallel_edits_do_not_block_and_nothing_is_corrupted(self):
        remote = self.base / "remote"
        self.a.sync.configure("folder", str(remote), "Copia de prueba")
        self.a.context()
        note = self.a.memory.capture(title="Idea", author="Ana", role="user", scope=["notas"], text="Primera versión.")
        self.a.sync.run()
        restore(self.base / "b", "folder", str(remote), "Recuperar")
        b = self.brain(self.base / "b")
        service_b = self.coordinator(b.store)
        b.context()
        left = self.a.store.put(note["entity"], "source", {**note["payload"], "title": "Idea (A)"}, note["id"])
        right = b.store.put(note["entity"], "source", {**note["payload"], "title": "Idea (B)"}, note["id"])
        self.a.sync.run()
        refresh = service_b.request("fixture conflict import", priority=True)
        self.assertEqual(service_b.wait(refresh["request_id"], 5)["status"], "complete")
        opening = b.context()
        self.assertEqual(set(opening["conflicts"][note["entity"]]), {left["id"], right["id"]})
        self.assertIn("reconcilia", opening["next"].lower())
        # R3: the conflict does not stop other work on either side.
        other = b.memory.capture(title="Otra", author="Ana", role="user", scope=["notas"], text="Sigue trabajando.")
        self.a.sync.run()
        self.assertEqual(self.a.context()["conflicts"].keys(), {note["entity"]})
        self.a.memory.capture(title="Y otra", author="Ana", role="user", scope=["notas"], text="También en A.")
        merged = b.resolve(note["entity"], sorted([left["id"], right["id"]]), {**note["payload"], "title": "Idea (A y B)"}, "Se conservan ambas aportaciones")
        b.sync.run(); self.a.sync.run()
        self.assertEqual(self.a.store.get(note["entity"])["id"], merged["id"])
        self.assertEqual(self.a.context()["conflicts"], {})
        # R4: no corruption; every stored original matches its hash and the databases are sound.
        for brain in (self.a, b):
            self.assertEqual(brain.store.integrity(), "ok")
            for event in brain.store.export_events():
                for blob in blob_ids(event["payload"]):
                    brain.store.read_blob(blob)
        self.assertIn(other["entity"], [e["entity"] for e in self.a.store.all("source")])

    def test_two_channels_git_never_receives_originals_and_pending_objects_are_declared(self):
        remote = self.base / "data.git"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True, capture_output=True)
        pdf = self.base / "informe.pdf"; pdf.write_bytes(b"%PDF-1.4 fake binary " + bytes(range(256)) * 40)
        self.a.sync.configure("git", str(remote), "Datos de prueba en repositorio dedicado")
        source = self.a.memory.capture(title="Informe", author="Ana", role="user", scope=["notas"], path=str(pdf))
        result = self.a.sync.run()
        self.assertEqual((result["status"], result["verified"], result["channels"]), ("synced", True, {"events": "git", "objects": "vault_folder"}))
        tree = subprocess.run(["git", "--git-dir", str(remote), "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True, check=True).stdout
        self.assertNotIn("objects/", tree)
        self.assertNotIn(pdf.read_bytes(), subprocess.run(["git", "--git-dir", str(remote), "cat-file", "--batch-all-objects", "--batch"], capture_output=True, check=True).stdout)
        # The other computer has its own vault folder (Dropbox has not copied the PDF yet).
        recovered = restore(self.base / "b", "git", str(remote), "Recuperar", vault=self.base / "b-vault")
        self.assertFalse(recovered["complete"]); self.assertEqual(recovered["pending_objects"], 1)
        b = self.brain(self.base / "b")
        opening = b.context()
        self.assertEqual(opening["pending_objects"], 1)
        self.assertEqual(b.store.get(source["entity"])["payload"]["title"], "Informe")  # text arrived by Git
        with self.assertRaisesRegex(BrainError, "Falta el original"):
            b.memory.original(source["entity"])
        status = b.sync.status()
        self.assertEqual((status["state"], status["pending_objects"]), ("pending", 1))
        # Dropbox brings the file: copy the object into b's vault and the next sync completes.
        blob = source["payload"]["original"]["$blob"]
        target = b.store.blob_path(blob); target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(self.a.store.blob_path(blob), target)
        again = b.sync.run()
        self.assertEqual((again["status"], again["objects"]["pending"]), ("synced", 0))
        self.assertEqual(Path(b.memory.original(source["entity"])["path"]).read_bytes(), pdf.read_bytes())
        self.assertEqual(b.sync.status()["state"], "verified")

    def test_optional_lease_warns_other_sessions_without_blocking(self):
        self.a.context()
        note = self.a.memory.capture(title="Idea", author="Ana", role="user", scope=["notas"], text="Texto.")
        granted = self.a.lease(note["entity"], ttl_seconds=60, note="Editando la idea")
        self.assertTrue(granted["granted"]); self.assertEqual(granted["authority"], "warning_only")
        other = self.brain(self.base / "a")
        opening = other.context()
        self.assertEqual([l["entity"] for l in opening["leases"]], [note["entity"]])
        held = other.lease(note["entity"])
        self.assertFalse(held["granted"]); self.assertEqual(held["held_by"], self.a.holder)
        self.a.context()  # a new begin in the same process keeps the lease mine
        self.assertEqual(self.a.context()["leases"], [])
        self.assertTrue(self.a.lease(note["entity"])["granted"])
        other.store.put(note["entity"], "source", {**note["payload"], "title": "Cambiada igualmente"}, note["id"])  # not a lock
        self.assertFalse(other.release(note["entity"])["released"])  # not the holder
        self.assertTrue(self.a.release(note["entity"])["released"])
        self.assertTrue(other.lease(note["entity"])["granted"])
        with self.assertRaises(BrainError):
            self.a.lease(note["entity"], ttl_seconds=0)
        self.a.store.db.execute("UPDATE leases SET until='2000-01-01T00:00:00+00:00'")
        self.assertEqual(self.a.store.leases(), [])

    def test_delivery_waits_a_bounded_time_and_reports_the_real_remote_state(self):
        job, receipt = self.delivered_job(self.a)
        self.assertEqual(self.a.deliver(receipt["entity"])["remote"]["state"], "local_only")
        remote = self.base / "data.git"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True, capture_output=True)
        self.a.sync.configure("git", str(remote), "Repositorio de prueba")
        self.coordinator(self.a.store)
        delivered = self.a.deliver(receipt["entity"], wait_seconds=20)
        self.assertEqual(delivered["remote"]["state"], "pending")
        self.assertTrue(delivered["remote"]["events_acknowledged"])
        self.assertTrue(delivered["remote"]["last_sync"]["events_verified"])
        self.assertTrue(Path(delivered["artifacts"][0]["path"]).is_file())
        remote.rename(self.base / "unavailable.git")
        self.a.memory.capture(title="Nuevo", author="Ana", role="user", scope=["notas"], text="Cambio sin remoto.")
        started = time.monotonic()
        pending = self.a.deliver(receipt["entity"], wait_seconds=3)
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual(pending["remote"]["state"], "pending")
        self.assertIn("pendiente", pending["remote"]["statement"])
        self.assertGreater(self.a.sync.status()["pending_events"], 0)
        with self.assertRaises(BrainError):
            self.a.deliver(receipt["entity"], wait_seconds=1000)

    def test_tidy_removes_temporaries_after_sealing_and_keeps_every_event(self):
        self.a.context(model="m-a")
        job = self.a.work.create("Escribe", "Nota", ["nota.md"], CRITERIA, scope=["notas"], context=EMPTY)
        job = self.a.work.approve(job["entity"], job["id"], "Sí", "Aprueba")
        scratch = Path(self.a.work.scratch(job["entity"])["path"])
        (scratch / "borrador-temporal.txt").write_text("se puede borrar")
        with self.assertRaises(BrainError):
            self.a.work.tidy(job["entity"])
        job = self.a.work.artifact(job["entity"], job["id"], "nota.md", path=str(scratch / "borrador-temporal.txt"))
        self.a.work.review(job["entity"], "brief", ["nota.md"], True, "ok", reviewer={"role": "reviewer", "model": "m-r"})
        sealed = self.a.work.seal(job["entity"], job["id"], "Nada")
        runs = self.a.store.root / "model-runs" / "native-x"; runs.mkdir(parents=True)
        (runs / "report.json").write_text(json.dumps({"job": job["entity"]})); (runs / "trace.jsonl").write_text("{}"); (runs / "result.md").write_text("r")
        before = self.a.store.db.execute("SELECT count(*) FROM events").fetchone()[0]
        cleaned = self.a.work.tidy(job["entity"])
        self.assertFalse(scratch.exists()); self.assertFalse((runs / "trace.jsonl").exists()); self.assertTrue((runs / "result.md").exists())
        self.assertEqual(cleaned["events_kept"], before)
        self.assertEqual(self.a.work.deliver(sealed["receipt"]["entity"])["artifacts"][0]["name"], "nota.md")


    def git_remote(self):
        remote = self.base / "data.git"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True, capture_output=True)
        return remote

    def test_delivery_is_verified_only_when_its_own_events_and_originals_were_confirmed(self):
        remote = self.git_remote()
        self.a.sync.configure("git", str(remote), "Repositorio de prueba")
        self.assertTrue(self.a.sync.run()["verified"])
        job, receipt = self.delivered_job(self.a)
        # last_sync says verified, but the receipt was sealed after it: with no wait, honesty requires pending.
        quick = self.a.deliver(receipt["entity"], wait_seconds=0)
        self.assertEqual(quick["remote"]["state"], "pending"); self.assertFalse(quick["remote"]["events_acknowledged"])
        self.coordinator(self.a.store)
        delivered = self.a.deliver(receipt["entity"], wait_seconds=20)
        self.assertEqual(delivered["remote"]["state"], "pending")
        self.assertTrue(delivered["remote"]["events_acknowledged"])
        self.assertTrue(delivered["remote"]["last_sync"]["events_verified"])
        self.assertTrue(delivered["remote"]["last_sync"]["inbound_complete"])
        self.assertTrue(Path(delivered["artifacts"][0]["path"]).is_file())
        # A delivery whose original has not arrived is pending on the other computer, and says why.
        restore(self.base / "b", "git", str(remote), "Recuperar", vault=self.base / "b-vault")
        b = self.brain(self.base / "b"); b.context()
        with self.assertRaisesRegex(BrainError, "pendiente en la carpeta compartida"):
            b.work.deliver(receipt["entity"])
        self.assertEqual([i["kind"] for i in b.work.audit(job["entity"])["issues"] if i["kind"] == "pending_object"], ["pending_object"])

    def test_work_continues_on_the_other_computer_while_originals_are_pending(self):
        remote = self.git_remote()
        self.a.sync.configure("git", str(remote), "Repositorio de prueba")
        self.a.context(model="m-a")
        job = self.a.work.create("Escribe", "Nota", ["nota.md"], CRITERIA, scope=["notas"], context=EMPTY)
        job = self.a.work.approve(job["entity"], job["id"], "Sí", "Aprueba")
        job = self.a.work.artifact(job["entity"], job["id"], "nota.md", text="Borrador en A")
        source = self.a.memory.capture(title="Fuente", author="Ana", role="user", scope=["notas"], text="Texto de la fuente.")
        self.a.sync.run()
        recovered = restore(self.base / "b", "git", str(remote), "Recuperar", vault=self.base / "b-vault")
        self.assertEqual(recovered["pending_objects"], 2); self.assertIn("vault", recovered["next"])
        b = self.brain(self.base / "b"); b.context(model="m-b")
        moved = b.work.checkpoint(job["entity"], job["id"], "Sigo en B", "Terminar aquí")  # inherits the pending draft blob
        self.assertEqual(moved["payload"]["summary"], "Sigo en B")
        b.store.put(source["entity"], "source", {**source["payload"], "title": "Fuente (B)"}, source["id"])
        b.sync.run(); self.a.sync.run()
        self.assertEqual(self.a.store.get(job["entity"])["payload"]["summary"], "Sigo en B")
        self.assertEqual(self.a.store.get(source["entity"])["payload"]["title"], "Fuente (B)")

    def test_a_damaged_original_is_pending_and_does_not_block_other_events(self):
        remote = self.git_remote()
        self.a.sync.configure("git", str(remote), "Repositorio de prueba")
        first = self.a.memory.capture(title="Uno", author="Ana", role="user", scope=["notas"], text="Primero.")
        second = self.a.memory.capture(title="Dos", author="Ana", role="user", scope=["notas"], text="Segundo.")
        self.a.sync.run()
        vault = self.base / "b-vault"
        temporary = Store.create(self.base / "tmp", vault)
        damaged = temporary.blob_path(first["payload"]["original"]["$blob"])
        temporary.close()
        damaged.parent.mkdir(parents=True, exist_ok=True); damaged.write_bytes(b"parcial")
        restore(self.base / "b", "git", str(remote), "Recuperar", vault=vault)
        b = self.brain(self.base / "b")
        self.assertEqual({e["entity"] for e in b.store.all("source")}, {first["entity"], second["entity"]})
        pending = b.store.pending_objects()
        self.assertEqual([(m["reason"]) for m in pending if m["blob"] == first["payload"]["original"]["$blob"]], ["hash_mismatch"])
        with self.assertRaises(BrainError):
            b.store.read_blob(first["payload"]["original"])
        # A damaged original in A's own vault is reported, not hidden, by the text channel.
        self.a.store.blob_path(second["payload"]["original"]["$blob"]).write_bytes(b"corrupto")
        result = self.a.sync.run()
        self.assertEqual(result["status"], "pending_objects")
        self.assertIn("hash_mismatch", [m["reason"] for m in result["objects"]["missing"]])

    def test_legacy_objects_in_the_text_channel_are_recovered_and_the_sync_still_verifies(self):
        remote = self.git_remote()
        self.a.sync.configure("git", str(remote), "Repositorio de prueba")
        source = self.a.memory.capture(title="Uno", author="Ana", role="user", scope=["notas"], text="Primero.")
        self.a.sync.run()
        blob = source["payload"]["original"]["$blob"]
        clone = self.base / "clone"
        subprocess.run(["git", "clone", "-q", str(remote), str(clone)], check=True, capture_output=True)
        legacy = clone / "data/objects" / blob[:2] / blob; legacy.parent.mkdir(parents=True)
        legacy.write_bytes(self.a.store.read_blob(blob))
        subprocess.run(["git", "-C", str(clone), "add", "data"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(clone), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "legacy"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(clone), "push", "-q", "origin", "main"], check=True, capture_output=True)
        result = self.a.sync.run()
        self.assertEqual(result["status"], "synced"); self.assertIn("warning", result)
        restore(self.base / "b", "git", str(remote), "Recuperar", vault=self.base / "b-vault")
        b = self.brain(self.base / "b")
        self.assertEqual(b.store.read_blob(blob), b"Primero.")
        self.assertEqual(b.store.pending_objects(), [])

    def test_instance_cannot_live_inside_the_shared_vault(self):
        with self.assertRaises(BrainError):
            Store.create(self.base / "dropbox" / "instancia", vault=self.base / "dropbox")

    def test_tidy_refuses_a_job_reopened_by_feedback(self):
        job, receipt = self.delivered_job(self.a)
        reopened = self.a.work.feedback(job["entity"], job["id"], "Cambia el final")[-1]
        self.assertEqual(reopened["payload"]["status"], "working")
        with self.assertRaises(BrainError):
            self.a.work.tidy(job["entity"])


if __name__ == "__main__":
    unittest.main()


class GitExecutableTest(unittest.TestCase):
    def test_git_executable_honours_override_and_names_the_keychain_helper_on_mac(self):
        import os
        import sys
        from second_brain.sync import git_command, git_executable
        with tempfile.TemporaryDirectory(prefix="sb-git-") as temp:
            fake = Path(temp) / "git"
            fake.write_text("#!/bin/sh\n")
            previous = os.environ.get("SB_GIT")
            os.environ["SB_GIT"] = str(fake)
            try:
                self.assertEqual(git_executable(), str(fake))
                command = git_command("ls-remote")
                self.assertEqual(command[0], str(fake))
                self.assertIn("core.hooksPath=/dev/null", command)
                self.assertEqual("credential.helper=osxkeychain" in command, sys.platform == "darwin")
                self.assertEqual(command[-1], "ls-remote")
            finally:
                if previous is None:
                    del os.environ["SB_GIT"]
                else:
                    os.environ["SB_GIT"] = previous
