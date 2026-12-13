import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from second_brain.api import Brain
from second_brain.store import BrainError, Store


class QuickReplyTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-quick-")
        Store.create(Path(self.temp.name)/"instance").close()
        self.brain = Brain(Path(self.temp.name)/"instance")
        self.data = {"request_id": "test-turn-one", "request": "Un resumen breve", "objective": "Dos frases",
                     "name": "respuesta.md", "text": "Primera frase. Segunda frase.",
                     "checks": [{"id": "brief", "description": "Dos frases", "passed": True, "explanation": "Contadas las dos frases"}],
                     "memory_summary": "No hay nuevo aprendizaje transferible"}

    def tearDown(self):
        self.brain.store.close(); self.temp.cleanup()

    def test_quick_reply_is_closed_before_return_and_retry_does_not_duplicate(self):
        result = self.brain.work.respond(**self.data)
        again = self.brain.work.respond(**self.data)
        self.assertTrue(result["complete"])
        self.assertEqual(result["receipt"], again["receipt"])
        self.assertEqual(len(self.brain.store.all("job")), 1)
        self.assertEqual(len(self.brain.store.all("receipt")), 1)
        self.assertEqual(Path(result["artifacts"][0]["path"]).read_text(), self.data["text"])
        self.assertEqual(result["response_text"], self.data["text"])
        self.assertEqual(again["response_text"], result["response_text"])
        self.assertEqual(self.brain.store.all("job")[0]["payload"]["acceptance"], "awaiting_feedback")
        with self.assertRaises(BrainError):
            self.brain.work.respond(**{**self.data, "text": "Otra respuesta con la misma clave"})

    def test_failed_check_saves_draft_without_delivery(self):
        self.data["checks"][0]["passed"] = False
        result = self.brain.work.respond(**self.data)
        self.assertFalse(result["complete"])
        self.assertEqual(len(self.brain.store.all("receipt")), 0)
        self.assertEqual(self.brain.store.all("job")[0]["payload"]["status"], "working")

    def test_explicit_quick_mode_is_equivalent_but_cannot_bypass_substantial_agreement(self):
        with self.assertRaises(BrainError):
            self.brain.work.respond(**self.data, mode="substantial")
        self.assertEqual(self.brain.store.all("job"), [])
        first = self.brain.work.respond(**self.data, mode="quick")
        retry = self.brain.work.respond(**self.data)
        self.assertEqual(first["receipt"], retry["receipt"])
        self.assertEqual(len(self.brain.store.all("receipt")), 1)

    def test_failure_late_in_compound_write_rolls_back_the_whole_cycle(self):
        insert = self.brain.store._insert
        def fail_observation(key, doc, local=False):
            if doc["kind"] == "observation":
                raise BrainError("Injected disk failure after receipt")
            return insert(key, doc, local)
        with patch.object(self.brain.store, "_insert", side_effect=fail_observation):
            with self.assertRaises(BrainError):
                self.brain.work.respond(**self.data)
        self.assertEqual(self.brain.store.all("job"), [])
        self.assertEqual(self.brain.store.all("receipt"), [])
