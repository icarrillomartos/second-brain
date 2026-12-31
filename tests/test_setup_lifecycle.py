import json
import hashlib
import sys
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from second_brain.setup import METHOD, setup
from second_brain.store import Store
from second_brain.lifecycle import hook_response


class SetupLifecycleTests(unittest.TestCase):
    def test_antigravity_only_preserves_human_method_and_installs_new_hook_route(self):
        with tempfile.TemporaryDirectory(prefix="sb-antigravity-method-") as temp:
            root = Path(temp) / "fixture"
            Store.create(root).close()
            method = root / "METHOD.md"
            method.write_text("Human-maintained directions.\n", encoding="utf-8")
            result = setup(root, client="antigravity")
            self.assertEqual(method.read_text(encoding="utf-8"), "Human-maintained directions.\n")
            self.assertEqual(result["method_status"], "preserved_unmanaged")
            self.assertIn("fallback de recuperación habitual no se ha aplicado", result["method_notice"])
            config = json.loads((root / ".agents/plugins/second-brain/mcp_config.json").read_text(encoding="utf-8"))
            self.assertIn("second_brain", config["mcpServers"])

    def test_antigravity_only_updates_old_managed_method_but_not_unowned_files(self):
        with tempfile.TemporaryDirectory(prefix="sb-antigravity-managed-method-") as temp:
            root = Path(temp) / "fixture"
            setup(root, client="both")
            method = root / "METHOD.md"
            new_block = ("Para cada petición, usa la ruta habitual `orient` → `search` por ámbito y tipo\n"
                         "→ `read` de las revisiones y pasajes exactos; continúa las páginas si falta\n"
                         "apoyo. Un candidato de búsqueda no cuenta como leído. `brief` y `read_many`\n"
                         "siguen disponibles por invocación explícita, pero son experimentales y no la\n"
                         "ruta habitual hasta demostrar que conservan las mismas condiciones y fuentes.\n"
                         "Consulta `preferences` con ámbito y encargo; antes de aplicar una preferencia,\n"
                         "lee su referencia completa y comprueba condiciones y excepciones.")
            old_block = ("Para cada petición, usa `brief` con sus palabras para recuperar contexto con\n"
                         "procedencia y omisiones; `read_many` comparte presupuesto entre pasajes y `read`\n"
                         "amplía lo necesario. Comprueba preferencias y candidatas aplicadas para el mismo\n"
                         "encargo antes de usarlas.")
            previous_generated = METHOD.replace(new_block, old_block)
            self.assertIn("Para cada petición, usa `brief`", previous_generated)
            # Preserve the generated LF bytes on Windows; text-mode writes
            # translate newlines and would invalidate the ownership digest.
            method.write_bytes(previous_generated.encode("utf-8"))
            manifest_path = root / ".second-brain-files.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["METHOD.md"] = hashlib.sha256(previous_generated.encode("utf-8")).hexdigest()
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            result = setup(root, client="antigravity")
            self.assertEqual(result["method_status"], "updated_managed")
            self.assertNotIn("method_notice", result)
            self.assertEqual(method.read_text(encoding="utf-8"), METHOD)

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
        self.assertIn("orient/search", claude["hookSpecificOutput"]["additionalContext"])
        self.assertIn("brief/read_many son operaciones experimentales", claude["hookSpecificOutput"]["additionalContext"])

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
