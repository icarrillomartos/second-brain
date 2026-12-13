import json
import tempfile
import unittest
from pathlib import Path

from second_brain.api import Brain
from second_brain.store import Store, BrainError


class ToolContextTest(unittest.TestCase):
    def test_onboarding_explains_revision_and_protects_later_profile_changes(self):
        with tempfile.TemporaryDirectory(prefix="sb-profile-") as temp:
            Store.create(Path(temp) / "instance").close()
            brain = Brain(Path(temp) / "instance")
            try:
                data = {"name": "Ana", "purpose": "Pensar y escribir", "user_quote": "Soy Ana y quiero escribir"}
                self.assertIsNone(brain.call("context", "begin", {})["profile_revision"])
                with self.assertRaisesRegex(BrainError, r"expected.*no una expectativa"):
                    brain.call("context", "onboard", {**data, "expected": "Guardar mis reflexiones"})
                self.assertEqual(brain.store.all("profile"), [])
                first = brain.call("context", "onboard", data)
                self.assertEqual(brain.call("context", "begin", {})["profile_revision"], first["id"])
                second = brain.call("context", "onboard", {**data, "purpose": "Escribir y estudiar", "expected": first["id"]})
                with self.assertRaises(BrainError):
                    brain.call("context", "onboard", {**data, "expected": first["id"]})
                self.assertEqual(brain.store.get("profile/user")["id"], second["id"])
            finally:
                brain.store.close()

    def test_usage_basis_error_lists_valid_values_without_recording_fake_counts(self):
        with tempfile.TemporaryDirectory(prefix="sb-usage-") as temp:
            Store.create(Path(temp) / "instance").close()
            brain = Brain(Path(temp) / "instance")
            try:
                data = {"call_id": "reported-test-call", "job": "synthetic-test", "phase": "review", "model": "model-not-verified", "basis": "Long narrative instead of a category"}
                with self.assertRaisesRegex(BrainError, r"data.basis.*unknown"):
                    brain.call("usage", "record", data)
                self.assertEqual(brain.store.all("usage"), [])
                data["basis"] = "unknown"
                brain.call("usage", "record", data)
                audit = brain.call("usage", "audit", {"job": "synthetic-test"})
                self.assertEqual(audit["groups"][0]["unknown_calls"], 1)
                self.assertEqual(audit["groups"][0]["known_input"], 0)
            finally:
                brain.store.close()

    def test_bad_reference_explains_repair_before_creating_work(self):
        with tempfile.TemporaryDirectory(prefix="sb-reference-") as temp:
            Store.create(Path(temp) / "instance").close()
            brain = Brain(Path(temp) / "instance")
            try:
                data = {"request_id": "repair-reference-test", "request": "Resume", "objective": "Resumen", "name": "respuesta.md", "text": "Respuesta",
                        "checks": [{"id": "brief", "description": "Breve", "passed": True, "explanation": "Una frase"}], "memory_summary": "Sin aprendizaje nuevo", "memory_refs": ["note/only-an-id"]}
                with self.assertRaisesRegex(BrainError, r"data.memory_refs\[0\].*entity, revision"):
                    brain.call("work", "respond", data)
                self.assertEqual(brain.store.all("job"), [])
                self.assertEqual(brain.store.all("receipt"), [])
                data["memory_refs"] = []
                brain.context()
                self.assertTrue(brain.call("work", "respond", data)["complete"])
            finally:
                brain.store.close()

    def test_long_capture_returns_explicit_excerpt_and_recovers_exact_tail(self):
        with tempfile.TemporaryDirectory(prefix="sb-context-") as temp:
            Store.create(Path(temp) / "instance").close()
            brain = Brain(Path(temp) / "instance")
            try:
                text = "Inicio. " + "Contenido de la fuente. " * 500 + "APOYO DECISIVO AL FINAL."
                source = brain.call("memory", "capture", {"title": "Fuente extensa", "author": "Ana", "role": "user", "scope": ["writing"], "text": text})
                self.assertLess(len(json.dumps(source, ensure_ascii=False)), 6000)
                self.assertEqual(source["view"]["access"], "excerpt")
                self.assertFalse(source["view"]["full_event"])
                self.assertNotIn("APOYO DECISIVO", source["payload"]["text"])
                self.assertEqual(brain.store.get(source["entity"])["payload"]["text"], text)
                self.assertEqual(brain.store.read_blob(source["payload"]["original"]).decode(), text)
                recovered = source["payload"]["text"]
                args = source["continue"]["data"]
                while True:
                    page = brain.call("memory", "read", args)
                    recovered += page["text"]
                    if page["next_offset"] is None:
                        break
                    args = {**args, "offset": page["next_offset"]}
                self.assertEqual(recovered, text)
                self.assertTrue(recovered.endswith("APOYO DECISIVO AL FINAL."))
                # Alternate inspection paths must not silently dump the long text.
                self.assertFalse(brain.call("context", "get", {"entity": source["entity"]})["view"]["full_event"])
                self.assertFalse(brain.call("context", "history", {"entity": source["entity"]})[0]["view"]["full_event"])
            finally:
                brain.store.close()


if __name__ == "__main__":
    unittest.main()
