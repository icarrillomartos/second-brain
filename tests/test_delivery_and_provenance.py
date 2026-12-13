import tempfile
import unittest
from pathlib import Path
from second_brain.api import Brain
from second_brain.store import Store, BrainError


class DeliveryAndProvenanceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-delivery-")
        Store.create(Path(self.temp.name) / "instance").close()
        self.brain = Brain(Path(self.temp.name) / "instance")

    def tearDown(self):
        self.brain.store.close()
        self.temp.cleanup()

    def test_delivery_has_filename_and_never_overwrites_personal_edits(self):
        w = self.brain.work
        j = w.create("Un resumen", "Resumen", ["resumen.md"], [{"id": "brief", "description": "Una frase"}], mode="quick")
        j = w.artifact(j["entity"], j["id"], "resumen.md", text="Un resultado.\n")
        w.review(j["entity"], "brief", ["resumen.md"], True, "Una frase comprobada", reviewer={"role": "reviewer", "model": "test-reviewer"})
        receipt = w.seal(j["entity"], j["id"], "Sin nueva memoria útil")["receipt"]
        path = Path(w.deliver(receipt["entity"])["artifacts"][0]["path"])
        self.assertEqual(path.name, "resumen.md")
        self.assertEqual(path.read_text(), "Un resultado.\n")
        self.assertEqual(w.deliver(receipt["entity"])["artifacts"][0]["path"], str(path))
        path.write_text("Mi edición a mano")
        with self.assertRaises(BrainError):
            w.deliver(receipt["entity"])
        self.assertEqual(path.read_text(), "Mi edición a mano")
        original = receipt["payload"]["artifacts"]["resumen.md"]["content"]
        self.assertEqual(self.brain.store.read_blob(original), b"Un resultado.\n")

    def test_elaboration_does_not_stale_its_own_note_but_new_text_does(self):
        m = self.brain.memory
        source = m.capture(title="Reflexión", author="Ana", role="user", scope=["writing"], text="Primero actúo, después aparecen las ganas.")
        note = m.note(title="Mi motivación", body="Actuar puede preceder a la motivación.", author="Ana", category="user_position", scope=["writing"],
                      provenance=[{"entity": source["entity"], "revision": source["id"], "location": "texto completo", "access": "full"}])
        elaborated = m.elaborate(source["entity"], source["id"], [note["entity"]], "Conecta experiencia y motivación")
        self.assertEqual(m.stale(note), [])
        m.extracted(source["entity"], elaborated["id"], "Corrección de la transcripción: primero hago una pausa.", "user correction", source["payload"]["original"]["$blob"])
        self.assertEqual(m.stale(note), [source["entity"]])

    def test_original_can_be_recovered_even_when_extraction_is_pending(self):
        source_file = Path(self.temp.name) / "grabacion.wav"
        source_file.write_bytes(b"synthetic not playable audio")
        source = self.brain.memory.capture(title="Grabación", author="Ana", role="user", scope=["voice"], path=str(source_file))
        self.assertEqual(source["payload"]["status"], "pending_extraction")
        recovered = self.brain.memory.original(source["entity"])
        self.assertEqual(Path(recovered["path"]).name, "grabacion.wav")
        self.assertEqual(Path(recovered["path"]).read_bytes(), source_file.read_bytes())
        self.assertEqual(recovered["extraction_status"], "pending_extraction")

    def test_elaboration_preserves_review_but_extraction_change_invalidates_it(self):
        m, w = self.brain.memory, self.brain.work
        source = m.capture(title="Reflexión", author="Ana", role="user", scope=["writing"], text="A veces escribir me ayuda a empezar.")
        ref = {"entity": source["entity"], "revision": source["id"]}
        note = m.note(title="Experiencia", body="A veces escribir ayuda a Ana.", author="Ana", category="experience", scope=["writing"],
                      provenance=[{**ref, "location": "texto completo", "access": "full"}])
        job = w.create("Resume", "Resumen", ["respuesta.md"], [{"id": "faithful", "description": "Fiel a la fuente"}], mode="quick")
        job = w.artifact(job["entity"], job["id"], "respuesta.md", text="A veces escribir ayuda a Ana.", dependencies=[ref])
        evidence = w.review(job["entity"], "faithful", ["respuesta.md"], True, "Conserva a veces y la autoría", reviewer={"role": "reviewer", "model": "test-reviewer"})
        elaborated = m.elaborate(source["entity"], source["id"], [note["entity"]], "Distingue una experiencia personal")
        audit = w.audit(job["entity"])
        self.assertTrue(audit["ready"])
        self.assertEqual(audit["checks"][0]["revision"], evidence["id"])
        # The source's exact read revision remains traceable; no invented reread.
        sealed = w.seal(job["entity"], job["id"], "Conservada la reflexión y su matiz", [ref])
        self.assertEqual(sealed["receipt"]["payload"]["memory"]["refs"], [ref])
        reopened = w.feedback(job["entity"], sealed["job"]["id"], "Comprueba de nuevo la atribución")[-1]
        m.extracted(source["entity"], elaborated["id"], "Corrección: descansar me ayuda a empezar.", "transcripción corregida", source["payload"]["original"]["$blob"])
        self.assertFalse(w.audit(job["entity"])["ready"])
        with self.assertRaises(BrainError):
            w.seal(job["entity"], reopened["id"], "No debe cerrar con respaldo antiguo", [ref])
        self.assertEqual(len(self.brain.store.all("receipt")), 1)

    def test_source_author_change_is_not_elaboration_metadata(self):
        m = self.brain.memory
        source = m.capture(title="Texto", author="Ana", role="user", scope=["writing"], text="Mi postura.")
        note = m.note(title="Postura", body="Mi postura.", author="Ana", category="user_position", scope=["writing"],
                      provenance=[{"entity": source["entity"], "revision": source["id"], "location": "texto", "access": "full"}])
        payload = {**source["payload"], "origin": {**source["payload"]["origin"], "author": "Otra persona", "role": "external"}}
        self.brain.store.put(source["entity"], "source", payload, source["id"])
        self.assertEqual(m.stale(note), [source["entity"]])

    def test_explicit_preference_needs_no_fabricated_feedback(self):
        m = self.brain.memory
        source = m.capture(title="Preferencia", author="Ana", role="user", scope=["writing"], text="Prefiero los borradores en Markdown.")
        ref = {"entity": source["entity"], "revision": source["id"], "location": "declaración completa"}
        preference = m.learn("Formato borrador", "Usar Markdown para borradores", ["writing"], [], "Petición expresa del usuario", declarations=[ref])
        self.assertEqual(preference["payload"]["category"], "declared_preference")
        self.assertEqual(preference["payload"]["authority"], "never_permission")
        self.assertEqual(len(m.preferences(["writing"])), 1)
        foreign = m.capture(title="Otra opinión", author="Tercero", role="external", scope=["writing"], text="Mi formato favorito es PDF")
        with self.assertRaises(BrainError):
            m.learn("Formato falso", "PDF", ["writing"], [], "No es del usuario", declarations=[{"entity": foreign["entity"], "revision": foreign["id"], "location": "texto"}])
