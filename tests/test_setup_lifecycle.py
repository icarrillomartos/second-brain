import json
import sys
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from second_brain.setup import setup
from second_brain.store import Store
from second_brain.lifecycle import hook_response


class SetupLifecycleTests(unittest.TestCase):
    def test_hook_uses_configured_runtime_from_an_unrelated_directory(self):
        with tempfile.TemporaryDirectory(prefix="sb-hook-native-") as temp:
            root = Path(temp) / "fixture"
            setup(root, client="claude", command=[sys.executable, "-m", "second_brain"])
            settings = json.loads((root / ".claude/settings.json").read_text())
            env = dict(os.environ)
            env.pop("PYTHONPATH", None)
            for event in ("SessionStart", "UserPromptSubmit", "SessionEnd"):
                command = settings["hooks"][event][0]["hooks"][0]["command"]
                result = subprocess.run(command, shell=True, cwd=temp, env=env, input="{}", text=True,
                                        capture_output=True, timeout=15, encoding="utf-8")
                self.assertEqual(result.returncode, 0, result.stderr)
                value = json.loads(result.stdout)
                if event == "SessionEnd":
                    self.assertEqual(value, {})
                else:
                    self.assertEqual(value["hookSpecificOutput"]["hookEventName"], event)

    def test_hook_outputs_use_only_supported_injection_shapes_and_leave_close_advisory(self):
        class FakeStore:
            @staticmethod
            def all(kind):
                self.assertEqual(kind, "preference")
                return [{"entity": "preference/tono", "id": "a" * 64,
                         "payload": {"title": "Tono", "body": "Directo", "scope": ["writing"],
                                     "status": "active", "policy": "v2"}}]

        class FakeBrain:
            store = FakeStore()

            @staticmethod
            def jobs(limit, pending_only):
                return {"pending_count": 2, "jobs": []}

        brain = FakeBrain()
        codex = hook_response(brain, "session_start", "codex")
        self.assertEqual(codex["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("2 encargos pendientes", codex["hookSpecificOutput"]["additionalContext"])
        self.assertIn("Tono [writing, v2; ref preference/tono@" + "a" * 64 + "]: Directo",
                      codex["hookSpecificOutput"]["additionalContext"])
        self.assertIn("lee la preferencia completa", codex["hookSpecificOutput"]["additionalContext"])

        claude = hook_response(brain, "user_request", "claude")
        self.assertEqual(claude["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("brief", claude["hookSpecificOutput"]["additionalContext"])

        antigravity = hook_response(brain, "user_request", "antigravity")
        self.assertIn("injectSteps", antigravity)
        self.assertEqual(hook_response(brain, "session_close", "codex"), {})
        self.assertEqual(hook_response(brain, "session_close", "claude"), {})
        self.assertEqual(hook_response(brain, "session_close", "antigravity"), {})

    def test_opening_hook_marks_preference_excerpt_and_requires_full_read(self):
        body = "A" * 240 + "CONDICIÓN Y EXCEPCIÓN COMPLETAS"

        class FakeStore:
            @staticmethod
            def all(kind):
                if kind == "preference":
                    return [{"entity": "preference/long", "id": "b" * 64,
                             "payload": {"title": "Política larga", "body": body,
                                         "scope": ["one", "two", "three", "four"],
                                         "status": "active", "policy": "v2"}}]
                return []

        class FakeBrain:
            store = FakeStore()

            @staticmethod
            def jobs(limit, pending_only):
                return {"pending_count": 0, "jobs": []}

        text = hook_response(FakeBrain(), "session_start", "claude")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("recorte: 240 de " + str(len(body)) + " caracteres", text)
        self.assertIn("(+1 ámbitos)", text)
        self.assertIn("preference/long@" + "b" * 64, text)
        self.assertNotIn("CONDICIÓN Y EXCEPCIÓN COMPLETAS", text)
        self.assertIn("lee la preferencia completa", text)

    def test_setup_installs_readonly_lifecycle_hooks_and_preserves_existing_hooks(self):
        with tempfile.TemporaryDirectory(prefix="sb-hooks-") as temp:
            root = Path(temp) / "space"
            Store.create(root).close()
            codex_hooks = root / ".codex/hooks.json"
            codex_hooks.parent.mkdir(parents=True)
            codex_hooks.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "user-hook"}]}]}}))
            (root / ".claude").mkdir()
            (root / ".claude/settings.json").write_text(json.dumps({"env": {"KEEP": "yes"}}))

            result = setup(root, client="all", command=[sys.executable, "-m", "second_brain"])
            self.assertEqual(set(result["configured_clients"]), {"codex", "claude", "antigravity"})

            codex = json.loads(codex_hooks.read_text())["hooks"]
            self.assertEqual(codex["SessionStart"][0]["hooks"][0]["type"], "command")
            self.assertTrue(any(h.get("command") == "user-hook" for group in codex["Stop"] for h in group["hooks"]))
            self.assertTrue(any("--event user_request" in h["command"] for group in codex["UserPromptSubmit"] for h in group["hooks"]))

            claude = json.loads((root / ".claude/settings.json").read_text())
            self.assertEqual(claude["env"]["KEEP"], "yes")
            self.assertEqual(set(claude["hooks"]), {"SessionStart", "UserPromptSubmit", "SessionEnd"})

            antigravity = json.loads((root / ".agents/hooks.json").read_text())["second-brain-lifecycle"]
            self.assertEqual(set(antigravity), {"SessionStart", "PreInvocation", "Stop"})
            self.assertIsInstance(antigravity["SessionStart"][0], dict)
            self.assertEqual(antigravity["SessionStart"][0]["type"], "command")
            self.assertTrue(any("--event user_request" in h["command"] for h in antigravity["PreInvocation"]))

            first = (root / ".agents/hooks.json").read_bytes()
            setup(root, client="all", command=[sys.executable, "-m", "second_brain"])
            self.assertEqual((root / ".agents/hooks.json").read_bytes(), first)
