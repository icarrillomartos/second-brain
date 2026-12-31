import json
import multiprocessing
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from second_brain.store import Store, BrainError, Conflict, digest, canonical
from second_brain.memory import Memory
from second_brain.work import Work
from second_brain.sync import Sync, FolderRemote
from second_brain.models import usage, audit_usage, choose


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-next-test-")
        self.base = Path(self.temp.name)
        self.store = Store.create(self.base / "a")
        self.memory, self.work = Memory(self.store), Work(self.store)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def source(self, text="La motivación a veces aparece al actuar.", role="user"):
        return self.memory.capture(title="Motivación", author="Persona" if role == "user" else "Autora ajena", role=role, scope=["personal"], text=text)

    def job(self, outputs=None, criteria=None):
        e = self.work.create("Escríbeme algo sobre motivación", "Explicar mi postura sin inventarla", outputs or ["articulo.md"],
                             criteria or [{"id": "claims", "description": "Postura atribuida correctamente"}], topics=["motivación"], scope=["personal"],
                             context={"memory_refs": [], "memory_empty_reason": "Sin memoria pertinente en la prueba", "gaps": [], "external_refs": []})
        return self.work.approve(e["entity"], e["id"], "Sí, prepara ese artículo", "Confirma la propuesta de artículo en Markdown; no publicarlo")

    def draft(self, job, name="articulo.md", text="La motivación puede aparecer después de actuar."):
        return self.work.artifact(job["entity"], job["id"], name, text=text)

    def checked(self, job, criterion="claims", names=None):
        return self.work.review(job["entity"], criterion, names or ["articulo.md"], True, "Texto cotejado con el criterio; no atribuye una postura firme.", reviewer={"role": "reviewer", "model": "test-reviewer"})

    def delivered(self):
        job = self.draft(self.job()); self.checked(job)
        return self.work.seal(job["entity"], job["id"], "Sin nueva preferencia inferible.")

    def test_original_kept_exact_and_duplicate_bytes_do_not_merge_authorship(self):
        a = self.source(); b = self.source(role="external")
        self.assertEqual(a["payload"]["original"], b["payload"]["original"])
        self.assertNotEqual(a["entity"], b["entity"])
        self.assertEqual(self.store.read_blob(a["payload"]["original"]).decode(), a["payload"]["text"])
        self.assertNotIn(self.store.root, self.store.vault.parents)

    def test_unsupported_media_is_pending_not_read(self):
        path = self.base / "input.wav"; path.write_bytes(b"RIFFfakeaudio")
        e = self.memory.capture(title="Audio", author="Persona", role="user", scope=["personal"], path=str(path))
        self.assertEqual(e["payload"]["status"], "pending_extraction")
        self.assertEqual(e["payload"]["text"], "")
        with self.assertRaises(BrainError):
            self.memory.elaborate(e["entity"], e["id"], ["note/fake"], "Comprendido")

    def test_transcript_bound_to_original(self):
        path = self.base / "input.wav"; path.write_bytes(b"RIFFtest")
        e = self.memory.capture(title="Audio", author="Persona", role="user", scope=["personal"], path=str(path))
        with self.assertRaises(BrainError):
            self.memory.extracted(e["entity"], e["id"], "Texto", "host", "0" * 64)
        x = self.memory.extracted(e["entity"], e["id"], "Texto", "host transcription", e["payload"]["original"]["$blob"])
        self.assertEqual(x["payload"]["status"], "extracted")

    def test_external_claim_cannot_be_promoted_to_user_position(self):
        source = self.source(role="external")
        args = dict(title="Postura", body="La persona cree X", author="Persona", category="user_position", scope=["personal"],
            provenance=[{"entity": source["entity"], "revision": source["id"], "location": "texto", "access": "full"}])
        with self.assertRaises(BrainError):
            self.memory.note(**args)
        args.update(category="hypothesis", author="assistant")
        result = self.memory.note(**args)
        self.assertEqual(result["payload"]["confidence"], "tentative")

    def test_history_is_retained_and_latest_does_not_silently_win(self):
        source = self.source()
        p = [{"entity": source["entity"], "revision": source["id"], "location": "frase 1", "access": "full"}]
        a = self.memory.note(title="Reflexión", body="A veces necesito ganas.", author="Persona", category="user_position", scope=["personal"], provenance=p, topics=["motivación"])
        b = self.memory.note(title="Otra reflexión", body="Otras veces empiezo sin ganas.", author="Persona", category="user_position", scope=["personal"], provenance=p, topics=["motivación"],
                             links=[{"entity": a["entity"], "relation": "qualifies", "reason": "Describe otra situación; no revoca la anterior."}])
        self.assertEqual(self.store.get(a["entity"])["id"], a["id"])
        old = self.memory.note(title="Reflexión", body=a["payload"]["body"], author="Persona", category="user_position", scope=["personal"], provenance=p,
                               topics=["motivación"], entity=a["entity"], expected=a["id"], status="superseded")
        current = self.memory.search(["motivación"], budget_chars=6000)
        self.assertNotIn(a["entity"], [c["entity"] for c in current["cards"]])
        self.assertEqual(self.memory.read(a["entity"], revision=a["id"])["text"], a["payload"]["body"])
        self.assertEqual(self.memory.neighbors(a["entity"])["links"][0]["entity"], b["entity"])

    def test_search_budget_and_excerpt_not_full_read(self):
        s = self.source("motivación " * 2000)
        result = self.memory.search(["motivacion"], budget_chars=1000)
        self.assertLessEqual(result["chars"], 1000)
        result = self.memory.read(s["entity"], max_chars=37)
        self.assertFalse(result["complete"])
        self.assertEqual(result["next_offset"], 37)
        next_part = self.memory.read(s["entity"], offset=37, max_chars=37)
        self.assertEqual(next_part["text"], s["payload"]["text"][37:74])

    def test_optimistic_writers_preserve_the_first_write(self):
        e = self.source()
        other = Store(self.store.root)
        try:
            a = self.store.put(e["entity"], "source", {**e["payload"], "title": "Cambio A"}, e["id"])
            with self.assertRaises(Conflict):
                other.put(e["entity"], "source", {**e["payload"], "title": "Cambio B"}, e["id"])
            self.assertEqual(other.get(e["entity"])["id"], a["id"])
        finally:
            other.close()

    def test_quick_path_does_not_need_a_plan_approval_or_external_effects(self):
        e = self.work.create("Resume esto", "Síntesis breve", ["respuesta.md"], [{"id": "brief", "description": "Síntesis de una frase"}], mode="quick", assumptions=["Respuesta en el chat"])
        self.assertEqual(e["payload"]["status"], "working")
        self.assertFalse(self.work.effect_allowed(e["entity"], "publish:website")["allowed"])
        with self.assertRaises(BrainError):
            self.work.create("Resume", "Resumen", ["r.md"], [{"id": "x", "description": "breve"}], mode="quick", effects=["publish:website"])

    def test_substantial_work_waits_for_specific_plan(self):
        e = self.work.create("Una web", "Prototipo", ["index.html"], [{"id": "layout", "description": "Legible"}], context={"memory_refs": [], "memory_empty_reason": "Sin memoria pertinente en la prueba", "gaps": [], "external_refs": []})
        with self.assertRaises(BrainError):
            self.work.artifact(e["entity"], e["id"], "index.html", text="<h1>Hola</h1>")

    def test_failed_criterion_blocks_delivery_then_correction_succeeds(self):
        job = self.draft(self.job(), text="La motivación siempre viene antes.")
        self.work.review(job["entity"], "claims", ["articulo.md"], False, "Siempre no se sostiene en la fuente.", reviewer={"role": "reviewer", "model": "test-reviewer"})
        with self.assertRaises(BrainError):
            self.work.seal(job["entity"], job["id"], "No procede aprender.")
        job = self.draft(job)
        self.checked(job)
        saved = self.work.seal(job["entity"], job["id"], "Conservar matiz; no convertir una reflexión en ley.")
        self.assertEqual(saved["job"]["payload"]["status"], "delivered")
        self.assertTrue(self.work.deliver(saved["receipt"]["entity"])["artifacts"])

    def test_review_reuses_only_unchanged_artifact(self):
        job = self.job(["articulo.md", "imagen.txt"], [{"id": "claims", "description": "Postura correcta"}, {"id": "visual", "description": "Imagen coherente"}])
        job = self.draft(job); job = self.draft(job, "imagen.txt", "azul")
        self.checked(job); visual = self.checked(job, "visual", ["imagen.txt"])
        job = self.draft(job, text="Otro artículo con los mismos apoyos.")
        audit = self.work.audit(job["entity"])
        self.assertFalse(audit["ready"])
        self.assertEqual([i["id"] for i in audit["issues"] if i["kind"] == "criterion"], ["claims"])
        self.assertTrue(next(c for c in audit["checks"] if c["revision"] == visual["id"])["valid"])

    def test_dependency_change_invalidates_a_stamp(self):
        src = self.source(); job = self.job()
        job = self.work.artifact(job["entity"], job["id"], "articulo.md", text="Texto", dependencies=[{"entity": src["entity"], "revision": src["id"]}])
        self.checked(job)
        self.store.put(src["entity"], "source", {**src["payload"], "text": "Mi postura cambió."}, src["id"])
        self.assertFalse(self.work.audit(job["entity"])["ready"])

    def test_failed_persistence_rolls_back_receipt_and_closed_state(self):
        job = self.draft(self.job()); self.checked(job)
        self.store.db.execute("CREATE TRIGGER fail_job BEFORE INSERT ON events WHEN NEW.kind='job' BEGIN SELECT RAISE(ABORT,'disk fault injection'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.work.seal(job["entity"], job["id"], "No nuevo aprendizaje")
        self.assertFalse(self.store.all("receipt"))
        self.assertEqual(self.store.get(job["entity"])["payload"]["status"], "working")

    def test_no_feedback_still_persists_and_late_feedback_reopens(self):
        saved = self.delivered()
        other = Store(self.store.root)
        try:
            job = other.get(saved["job"]["entity"])
            self.assertEqual(job["payload"]["acceptance"], "awaiting_feedback")
            old_receipt = other.get(saved["receipt"]["entity"])
            fb = Work(other).feedback(job["entity"], job["id"], "Quítale los subtítulos", "revise")
            self.assertEqual(fb[-1]["payload"]["status"], "working")
            self.assertEqual(other.get(old_receipt["entity"]), old_receipt)
        finally:
            other.close()

    def test_learning_uses_feedback_is_scoped_and_reversible(self):
        corrections = []
        for _ in range(3):
            saved = self.delivered()
            corrections.append(self.work.feedback(saved["job"]["entity"], saved["job"]["id"], "Sin subtítulos en mis ensayos personales")[0]["entity"])
        pref = self.memory.learn("Ensayo sin subtítulos", "Evitar subtítulos", ["ensayo-personal"], corrections, "Patrón observado en tres encargos distintos")
        self.assertEqual(len(self.memory.preferences(["ensayo-personal"])), 1)
        self.assertEqual(self.memory.preferences(["informe-técnico"]), [])
        retired = self.memory.learn("Ensayo sin subtítulos", "Evitar subtítulos", ["ensayo-personal"], corrections, "Retirada tras corrección del alcance", entity=pref["entity"], expected=pref["id"], status="retired")
        self.assertEqual(self.memory.preferences(["ensayo-personal"]), [])
        self.assertEqual(len(self.store.history(retired["entity"])), 2)
        with self.assertRaises(BrainError):
            self.memory.learn("Inventada", "inventada", ["personal"], [self.source()["entity"]], "Sin feedback real")

    def test_offline_divergence_keeps_both_branches_and_requires_resolution(self):
        src = self.source()
        remote = self.base / "remote"
        Sync(self.store).configure("folder", str(remote), "Autorizo copia a carpeta de prueba")
        self.assertTrue(Sync(self.store).run()["verified"])
        receiver = Store.create(self.base / "b", instance_id=self.store.config["instance"])
        try:
            Sync(receiver).configure("folder", str(remote), "Recuperar esta instancia")
            self.assertTrue(Sync(receiver).run()["verified"])
            left = self.store.put(src["entity"], "source", {**src["payload"], "title": "Cambio en A"}, src["id"])
            right = receiver.put(src["entity"], "source", {**src["payload"], "title": "Cambio en B"}, src["id"])
            Sync(self.store).run(); result = Sync(receiver).run()
            self.assertEqual(set(result["conflicts"][src["entity"]]), {left["id"], right["id"]})
            with self.assertRaises(Conflict):
                receiver.get(src["entity"])
            merged = receiver.put(src["entity"], "source", {**src["payload"], "title": "Reconciliado"}, [left["id"], right["id"]])
            Sync(receiver).run(); Sync(self.store).run()
            self.assertEqual(self.store.get(src["entity"])["id"], merged["id"])
            self.assertEqual(len(self.store.history(src["entity"])), 4)
        finally:
            receiver.close()

    def test_missing_remote_original_is_pending_not_success(self):
        src = self.source(); remote = self.base / "remote"
        Sync(self.store).configure("folder", str(remote), "Copia de prueba")
        Sync(self.store).run()
        h = src["payload"]["original"]["$blob"]
        (remote / "objects" / h[:2] / h).unlink()
        receiver = Store.create(self.base / "b", instance_id=self.store.config["instance"])
        try:
            Sync(receiver).configure("folder", str(remote), "Recuperar")
            result = Sync(receiver).run()
            self.assertFalse(result["verified"])
            self.assertFalse(receiver.heads(src["entity"]))
            self.assertIn("original", result["error"])
        finally:
            receiver.close()

    def test_import_tampering_is_atomic(self):
        a = self.source(); events = self.store.export_events()
        receiver = Store.create(self.base / "b", instance_id=self.store.config["instance"])
        try:
            receiver.put_blob(self.store.read_blob(a["payload"]["original"]))
            events[0]["payload"]["title"] = "Tampered"
            with self.assertRaises(BrainError):
                receiver.import_events(events)
            self.assertEqual(receiver.all(), [])
        finally:
            receiver.close()

    def test_hash_corruption_blocks_delivery(self):
        job = self.draft(self.job()); self.checked(job)
        h = job["payload"]["draft"]["articulo.md"]["content"]["$blob"]
        self.store.blob_path(h).write_bytes(b"Corrupted")
        with self.assertRaises(BrainError):
            self.work.seal(job["entity"], job["id"], "No nuevo aprendizaje")

    def test_missing_vault_preserves_textual_memory_but_blocks_false_delivery(self):
        source = self.source()
        moved = self.base / "disconnected-vault"
        self.store.vault.rename(moved)
        other = Store(self.store.root)
        try:
            self.assertEqual(Memory(other).read(source["entity"])["text"], source["payload"]["text"])
            pending = other.put_blob(b"new")
            self.assertEqual(pending["storage"], "pending_local")
            self.assertEqual(other.read_blob(pending), b"new")
            self.assertFalse(other.vault.exists())
            with self.assertRaises(BrainError):
                other.read_blob(source["payload"]["original"])
        finally:
            other.close()
            moved.rename(self.store.vault)

    def test_usage_is_idempotent_and_does_not_double_count(self):
        args = dict(call_id="provider-response-1", job="job/test", phase="execute", model="observed-model", input_tokens=1000,
                    output_tokens=500, cached_input=800, reasoning_output=300, basis="provider_report", provider="synthetic-fixture")
        usage(self.store, **args); usage(self.store, **args)
        result = audit_usage(self.store, "job/test")
        self.assertEqual(result["groups"][0]["calls"], 1)
        self.assertEqual(result["groups"][0]["known_input"] + result["groups"][0]["known_output"], 1500)
        with self.assertRaises(BrainError):
            usage(self.store, **{**args, "input_tokens": 20})
        self.assertEqual(audit_usage(self.store, "missing")["coverage"], "no_telemetry")

    def test_model_recommendation_is_not_observed_selection(self):
        cat = [{"id": "high", "quality_rank": 10, "cost_per_unit": 10, "available": True, "capabilities": ["write"]},
               {"id": "cheap", "quality_rank": 5, "cost_per_unit": 1, "available": True, "capabilities": ["write"]}]
        self.assertEqual(choose(cat, "direction")["requested"], "high")
        self.assertEqual(choose(cat, "execution", ["write"])["requested"], "cheap")
        self.assertEqual(choose(cat, "execution", ["write"], ["cheap"])["requested"], "high")
        self.assertIsNone(choose(cat, "review")["observed"])

    def test_export_is_portable_and_does_not_overwrite(self):
        self.source()
        folder = Path(self.store.projection())
        self.assertTrue((folder / "events.json").is_file())
        self.assertTrue((folder / "index.md").is_file())
        with self.assertRaises(BrainError):
            self.store.projection(folder)


if __name__ == "__main__":
    unittest.main()
