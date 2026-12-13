"""Regresión de las pruebas de auditoría 01 y 02 con el resultado corregido (C3, C6) y dependencias con aviso (C22)."""
import tempfile
import unittest
from pathlib import Path

from second_brain.api import Brain
from second_brain.store import Store, BrainError


class ElaborationClosureTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-closure-")
        Store.create(Path(self.temp.name) / "instance").close()
        self.brain = Brain(Path(self.temp.name) / "instance")
        self.memory, self.store = self.brain.memory, self.brain.store

    def tearDown(self):
        self.brain.store.close()
        self.temp.cleanup()

    def provenance(self, source):
        return [{"entity": source["entity"], "revision": source["id"], "location": "texto completo", "access": "full"}]

    def test_01_review_without_new_note_is_an_explicit_outcome(self):
        """01 (C3): revisar una fuente sin nota nueva se cierra con no_knowledge_change y motivo; sin motivo o resultado se rechaza."""
        source = self.memory.capture(title="Artículo ajeno", author="Autora ajena", role="external", scope=["motivacion"], text="La motivación llega al actuar.")
        self.assertEqual(source["payload"]["status"], "extracted")
        with self.assertRaisesRegex(BrainError, "no_knowledge_change"):
            self.memory.elaborate(source["entity"], source["id"], [], "Comprendido")
        with self.assertRaisesRegex(BrainError, "outcome"):
            self.memory.elaborate(source["entity"], source["id"], notes=[], explanation="Revisada", outcome="reviewed")
        with self.assertRaisesRegex(BrainError, "alcance"):
            self.memory.elaborate(source["entity"], source["id"], explanation="Revisada", outcome="no_knowledge_change", access="partial")
        with self.assertRaisesRegex(BrainError, "explicación"):
            self.memory.elaborate(source["entity"], source["id"], explanation="  ", outcome="no_knowledge_change")
        closed = self.memory.elaborate(source["entity"], source["id"], explanation="Repite lo que ya recoge la memoria; no añade conocimiento.",
                                       outcome="no_knowledge_change", access="excerpt")
        self.assertEqual(closed["payload"]["status"], "elaborated")
        self.assertEqual(closed["payload"]["elaboration"]["outcome"], "no_knowledge_change")
        self.assertEqual(closed["payload"]["elaboration"]["access"], "excerpt")
        self.assertEqual(closed["payload"]["notes"], [])
        with self.assertRaisesRegex(BrainError, "postura del usuario"):
            self.memory.note(title="Postura", body="Iván cree X", author="Iván", category="user_position", scope=["motivacion"], provenance=self.provenance(source))

    def test_02_external_support_closes_the_source_and_provenance_is_navigable_backwards(self):
        """02 (C3, C6): una fuente B que respalda una conclusión se cierra con supports desde la nota vinculada; desde A se llega a la nota por cites."""
        a = self.memory.capture(title="Reflexión de Iván", author="Iván", role="user", scope=["motivacion"], text="Empezar una tarea pequeña me da la motivación que faltaba.")
        note = self.memory.note(title="Empezar genera motivación", body="Empezar una tarea pequeña suele generar la motivación que faltaba al principio.",
                                author="Iván", category="user_position", scope=["motivacion"], provenance=self.provenance(a))
        b = self.memory.capture(title="Estudio externo", author="Autora ajena", role="external", scope=["motivacion"], text="Los participantes que empezaron sin ganas acabaron motivados.")
        with self.assertRaisesRegex(BrainError, "postura del usuario"):
            self.memory.note(title=note["payload"]["title"], body=note["payload"]["body"], author="Iván", category="user_position", scope=["motivacion"],
                             provenance=self.provenance(a) + self.provenance(b), entity=note["entity"], expected=note["id"])
        linked = self.memory.note(title=note["payload"]["title"], body=note["payload"]["body"], author="Iván", category="user_position", scope=["motivacion"],
                                  provenance=self.provenance(a), entity=note["entity"], expected=note["id"],
                                  links=[{"entity": b["entity"], "relation": "supported_by", "reason": "El extracto coincide con la conclusión; apoyo externo, no prueba independiente."}])
        self.assertEqual(linked["payload"]["body"], note["payload"]["body"])
        self.assertEqual(len(self.store.history(note["entity"])), 2)
        closed = self.memory.elaborate(b["entity"], b["id"], [note["entity"]], "Respalda la conclusión de Iván sin cambiarla.", outcome="supports")
        self.assertEqual((closed["payload"]["status"], closed["payload"]["elaboration"]["outcome"], closed["payload"]["notes"]), ("elaborated", "supports", [note["entity"]]))
        self.assertEqual(len(self.store.all("note")), 1)
        from_a = self.memory.neighbors(a["entity"])["links"]
        self.assertEqual(from_a, [{"direction": "in", "entity": note["entity"], "relation": "cites", "reason": "procedencia"}])
        from_note = {(l["direction"], l["entity"], l["relation"]) for l in self.memory.neighbors(note["entity"])["links"]}
        self.assertEqual(from_note, {("out", a["entity"], "cites"), ("out", b["entity"], "supported_by")})
        from_b = self.memory.neighbors(b["entity"])["links"]
        self.assertEqual([(l["direction"], l["entity"], l["relation"]) for l in from_b], [("in", note["entity"], "supported_by")])
        self.assertEqual(self.store.read_blob(a["payload"]["original"]).decode(), a["payload"]["text"])
        self.assertEqual(self.store.conflicts(), {})
        self.assertEqual(len(self.store.history(b["entity"])), 2)
        unrelated = self.memory.note(title="Otra", body="Sin relación con B.", author="assistant", category="synthesis", scope=["motivacion"], provenance=self.provenance(a))
        with self.assertRaisesRegex(BrainError, "no cita ni vincula"):
            self.memory.elaborate(b["entity"], closed["id"], [unrelated["entity"]], "Intento de cierre con una nota ajena", outcome="supports")

    def test_c22_dependencies_warn_when_their_revision_changes(self):
        """C22: depends_on exige entidad, revisión y motivo; una revisión nueva de la dependencia aparece en stale_dependencies."""
        source = self.memory.capture(title="Fuente", author="Iván", role="user", scope=["web"], text="Criterios visuales de la web.")
        base = self.memory.note(title="Criterios base", body="Tipografía y espaciado de la web.", author="assistant", category="synthesis", scope=["web"], provenance=self.provenance(source))
        with self.assertRaisesRegex(BrainError, "dependencia"):
            self.memory.note(title="Derivada", body="Aplica los criterios base a la web nueva.", author="assistant", category="synthesis", scope=["web"],
                             provenance=self.provenance(source), depends_on=[{"entity": base["entity"], "revision": base["id"], "reason": " "}])
        with self.assertRaisesRegex(BrainError, "otra identidad"):
            self.memory.note(title="Derivada", body="Aplica los criterios base a la web nueva.", author="assistant", category="synthesis", scope=["web"],
                             provenance=self.provenance(source), depends_on=[{"entity": base["entity"], "revision": source["id"], "reason": "Hereda los criterios"}])
        derived = self.memory.note(title="Derivada", body="Aplica los criterios base a la web nueva.", author="assistant", category="synthesis", scope=["web"],
                                   provenance=self.provenance(source), depends_on=[{"entity": base["entity"], "revision": base["id"], "reason": "Hereda los criterios"}])
        self.assertEqual(self.memory.stale(derived), [])
        self.assertIn({"direction": "out", "entity": base["entity"], "relation": "depends_on", "reason": "Hereda los criterios"}, self.memory.neighbors(derived["entity"])["links"])
        self.memory.note(title="Criterios base", body="Tipografía, espaciado y color de la web.", author="assistant", category="synthesis", scope=["web"],
                         provenance=self.provenance(source), entity=base["entity"], expected=base["id"])
        self.assertEqual(self.memory.stale(self.store.get(derived["entity"])), [base["entity"]])
        card = next(c for c in self.memory.search(["web nueva"])["cards"] if c["entity"] == derived["entity"])
        self.assertEqual(card["stale_dependencies"], [base["entity"]])
        self.assertEqual(self.memory.read(derived["entity"])["stale_dependencies"], [base["entity"]])

    def test_partial_extraction_cannot_be_closed_as_full_reading(self):
        """Revisión D6 (C3): una fuente con extracción parcial solo se cierra declarando access excerpt."""
        path = Path(self.temp.name) / "audio.wav"; path.write_bytes(b"RIFFfake")
        source = self.memory.capture(title="Audio", author="Iván", role="user", scope=["voz"], path=str(path))
        partial = self.memory.extracted(source["entity"], source["id"], "Primera mitad transcrita.", "host transcription", source["payload"]["original"]["$blob"], access="excerpt")
        self.assertEqual(partial["payload"]["status"], "partial_extraction")
        with self.assertRaisesRegex(BrainError, "extracción parcial"):
            self.memory.elaborate(source["entity"], partial["id"], explanation="Nada nuevo", outcome="no_knowledge_change")
        closed = self.memory.elaborate(source["entity"], partial["id"], explanation="La mitad leída no cambia el conocimiento", outcome="no_knowledge_change", access="excerpt")
        self.assertEqual(closed["payload"]["elaboration"]["access"], "excerpt")

    def test_tool_contract_covers_new_arguments(self):
        """Puertas por Brain.call: kinds, orient, outcome y depends_on se validan antes de ejecutar."""
        source = self.brain.call("memory", "capture", {"title": "Fuente", "author": "Iván", "role": "user", "scope": ["web"], "text": "Diseño de la web."})
        with self.assertRaisesRegex(BrainError, r"data.kinds\[0\]"):
            self.brain.call("memory", "search", {"queries": ["web"], "kinds": ["pdf"]})
        self.assertEqual(self.brain.call("memory", "search", {"queries": ["web"], "kinds": ["source"]})["total_matches"], 1)
        self.assertEqual(self.brain.call("memory", "orient", {"queries": ["web"]})["groups"][0]["group"], "scope:web")
        with self.assertRaisesRegex(BrainError, r"data.outcome"):
            self.brain.call("memory", "elaborate", {"source": source["entity"], "expected": source["id"], "explanation": "Revisada", "outcome": "done"})
        closed = self.brain.call("memory", "elaborate", {"source": source["entity"], "expected": source["id"], "explanation": "Revisada sin cambios", "outcome": "no_knowledge_change"})
        self.assertEqual(closed["payload"]["elaboration"]["outcome"], "no_knowledge_change")
        with self.assertRaisesRegex(BrainError, r"data.depends_on\[0\].reason"):
            self.brain.call("memory", "note", {"title": "Nota", "body": "Texto", "author": "assistant", "category": "synthesis", "scope": ["web"],
                                               "provenance": [{"entity": source["entity"], "revision": source["id"], "location": "texto", "access": "full"}],
                                               "depends_on": [{"entity": source["entity"], "revision": source["id"]}]})


if __name__ == "__main__":
    unittest.main()
