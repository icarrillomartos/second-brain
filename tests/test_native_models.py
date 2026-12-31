import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from second_brain.api import Brain
from second_brain.models import audit_usage
from second_brain.native_models import NativeModels
from second_brain.store import BrainError, Store


class NativeModelTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-native-model-test-")
        self.root = Path(self.temp.name) / "instance"
        Store.create(self.root).close()
        self.brain = Brain(self.root)
        self.job = self.brain.work.create("Resume", "Respuesta", ["r.md"], [{"id": "brief", "description": "Breve"}], mode="quick")
        self.catalog = patch.object(NativeModels, "discover", return_value={"executable": "/fixture/codex", "models": [{"id": "test-efficient", "efforts": ["medium"]}], "catalog_basis": "test_only"})
        self.catalog.start()
        self.args = dict(request_id="one-text-step", job=self.job["entity"], phase="execution", model="test-efficient", prompt="Resume el texto ficticio.")

    def tearDown(self):
        self.catalog.stop(); self.brain.store.close(); self.temp.cleanup()

    def configure(self):
        self.brain.native_models.configure(["test-efficient"], "Autorización ficticia solo para esta prueba")

    def complete(self, command, instructions, trace, errors, timeout_seconds):
        self.assertNotIn("--approve-for-me", command)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", command)
        self.assertEqual(command[command.index("--sandbox") + 1], "read-only")
        self.assertIn("No delegues", instructions)
        Path(command[command.index("-o") + 1]).write_text("Resultado provisional.", encoding="utf-8")
        trace.write(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 70, "output_tokens": 20, "reasoning_output_tokens": 4}}) + "\n")
        return 0

    def test_provider_requires_local_authority_and_an_observed_model(self):
        with patch.object(NativeModels, "_execute") as executor:
            with self.assertRaises(BrainError):
                self.brain.native_models.run(**self.args)
            with self.assertRaises(BrainError):
                self.brain.native_models.configure(["unobserved-model"], "Configure")
            self.assertFalse(executor.called)
        self.assertEqual(self.brain.store.all("usage"), [])

    def test_native_selection_usage_and_transport_retry_do_not_double_charge(self):
        self.configure()
        with patch.object(NativeModels, "_execute", side_effect=self.complete) as executor:
            first = self.brain.native_models.run(**self.args)
            again = self.brain.native_models.run(**self.args)
            self.assertEqual(executor.call_count, 1)
        self.assertEqual(first["text"], "Resultado provisional.")
        self.assertTrue(again["replayed"])
        self.assertFalse(first["report"]["backend_identity_certified"])
        report = audit_usage(self.brain.store, self.job["entity"])
        self.assertEqual(report["groups"][0]["known_input"], 100)
        self.assertEqual(report["groups"][0]["known_output"], 20)
        self.assertEqual(report["groups"][0]["calls"], 1)
        self.assertEqual(self.brain.store.all("receipt"), [])
        with self.assertRaises(BrainError):
            self.brain.native_models.run(**{**self.args, "prompt": "Otro contenido con la misma clave"})

    def test_permission_denial_is_not_a_fallback_authorization(self):
        self.configure()
        def denied(command, instructions, trace, errors, timeout):
            trace.write(json.dumps({"type": "turn.failed", "error": {"message": "Permission denied by approval review"}}) + "\n")
            return 1
        with patch.object(NativeModels, "_execute", side_effect=denied):
            result = self.brain.native_models.run(**self.args)
        self.assertEqual(result["report"]["status"], "failed")
        self.assertFalse(result["fallback_eligible"])
        self.assertIsNone(result["text"])
        self.assertEqual(audit_usage(self.brain.store, self.job["entity"])["groups"][0]["unknown_calls"], 1)

    def test_missing_model_keeps_unknown_usage_and_allows_only_authorized_alternative(self):
        self.configure()
        def unavailable(command, instructions, trace, errors, timeout):
            trace.write(json.dumps({"type": "turn.failed", "error": {"message": "model_not_found"}}) + "\n")
            return 1
        with patch.object(NativeModels, "_execute", side_effect=unavailable):
            result = self.brain.native_models.run(**self.args)
        self.assertTrue(result["fallback_eligible"])
        self.assertEqual(result["report"]["usage_reports"], 0)

    def test_timeout_does_not_silently_repeat_a_paid_step(self):
        self.configure()
        with patch.object(NativeModels, "_execute", side_effect=subprocess.TimeoutExpired("fixture", 10)) as executor:
            first = self.brain.native_models.run(**self.args)
            again = self.brain.native_models.run(**self.args)
            self.assertEqual(executor.call_count, 1)
        self.assertEqual(first["report"]["status"], "timed_out")
        self.assertTrue(again["replayed"])

    def test_changed_parent_and_edited_worker_output_are_not_silently_accepted(self):
        self.configure()
        def changed(*args):
            self.brain.work.checkpoint(self.job["entity"], self.job["id"], "Cambio concurrente", "Recuperar")
            return self.complete(*args)
        with patch.object(NativeModels, "_execute", side_effect=changed):
            result = self.brain.native_models.run(**self.args)
        self.assertTrue(result["report"]["parent_changed"])
        Path(result["result_path"]).write_text("Edición manual", encoding="utf-8")
        with self.assertRaises(BrainError):
            self.brain.native_models.run(**self.args)

    def test_actual_process_group_is_stopped_on_timeout(self):
        pidfile = Path(self.temp.name) / "child.pid"
        command = [sys.executable, "-c", "import os,time,pathlib; pathlib.Path(%r).write_text(str(os.getpid()), encoding='utf-8'); time.sleep(10)" % str(pidfile)]
        with (Path(self.temp.name) / "stdout").open("w") as out, (Path(self.temp.name) / "stderr").open("w") as err:
            with self.assertRaises(subprocess.TimeoutExpired):
                NativeModels._execute(command, "", out, err, 0.3)
        pid = int(pidfile.read_text(encoding="utf-8"))
        if os.name == "nt":
            listed = subprocess.run(["tasklist", "/FI", "PID eq " + str(pid), "/FO", "CSV"], capture_output=True, text=True, timeout=10)
            self.assertNotIn('"' + str(pid) + '"', listed.stdout)
        else:
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)


if __name__ == "__main__":
    unittest.main()
