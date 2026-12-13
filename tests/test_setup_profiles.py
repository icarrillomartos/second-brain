import json
import tempfile
import unittest
from pathlib import Path

from second_brain.setup import setup
from second_brain.store import BrainError


class SetupProfilesTest(unittest.TestCase):
    def test_full_control_profile_configures_both_clients_without_touching_product_gates(self):
        with tempfile.TemporaryDirectory(prefix="sb-profile-") as temp:
            root = Path(temp) / "instance"
            result = setup(root, "both", profile="full_control")
            self.assertEqual(result["profile"], "full_control")
            self.assertTrue(result["product_gates_unchanged"])
            claude = json.loads((root / ".claude/settings.json").read_text())
            self.assertEqual(claude["permissions"]["defaultMode"], "acceptEdits")
            self.assertIn("mcp__second_brain", claude["permissions"]["allow"])
            self.assertTrue(claude["enableAllProjectMcpServers"])
            codex = (root / ".codex/config.toml").read_text()
            self.assertIn('approval_policy = "on-request"', codex)
            self.assertIn("network_access = true", codex)
            self.assertLess(codex.index("approval_policy"), codex.index("[mcp_servers.second_brain]"))
            self.assertIn("control amplio", (root / "PERMISOS.md").read_text())
            self.assertIn("siguen vigentes las puertas del producto", (root / "PERMISOS.md").read_text())

    def test_ask_first_profile_keeps_clients_asking_and_only_allows_the_product_tools(self):
        with tempfile.TemporaryDirectory(prefix="sb-profile-") as temp:
            root = Path(temp) / "instance"
            result = setup(root, "both", profile="ask_first")
            self.assertEqual(result["profile"], "ask_first")
            claude = json.loads((root / ".claude/settings.json").read_text())
            self.assertEqual(claude["permissions"]["defaultMode"], "default")
            self.assertEqual(claude["permissions"]["allow"], ["mcp__second_brain"])
            codex = (root / ".codex/config.toml").read_text()
            self.assertIn('approval_policy = "untrusted"', codex)
            self.assertNotIn("danger-full-access", codex)
            self.assertIn("pregunta antes de actuar", (root / "PERMISOS.md").read_text())
            setup(root, "both", profile="never_ask")
            self.assertEqual(json.loads((root / ".claude/settings.json").read_text())["permissions"]["defaultMode"], "bypassPermissions")

    def test_never_ask_profile_and_switching_back_are_idempotent(self):
        with tempfile.TemporaryDirectory(prefix="sb-profile-") as temp:
            root = Path(temp) / "instance"
            setup(root, "both", profile="never_ask")
            self.assertEqual(json.loads((root / ".claude/settings.json").read_text())["permissions"]["defaultMode"], "bypassPermissions")
            codex = (root / ".codex/config.toml").read_text()
            self.assertIn('approval_policy = "never"', codex)
            self.assertIn('sandbox_mode = "danger-full-access"', codex)
            setup(root, "both", profile="full_control")
            codex = (root / ".codex/config.toml").read_text()
            self.assertEqual(codex.count("# BEGIN SECOND BRAIN\n"), 1); self.assertEqual(codex.count("# BEGIN SECOND BRAIN PROFILE"), 1)
            self.assertNotIn("danger-full-access", codex)
            self.assertEqual(json.loads((root / ".claude/settings.json").read_text())["permissions"]["defaultMode"], "acceptEdits")
            # A later setup without profile keeps the chosen one coherently in both clients.
            setup(root, "both")
            self.assertIn('approval_policy = "on-request"', (root / ".codex/config.toml").read_text())
            self.assertEqual(json.loads((root / ".claude/settings.json").read_text())["permissions"]["defaultMode"], "acceptEdits")
            self.assertIn("control amplio", (root / "PERMISOS.md").read_text())

    def test_codex_profile_goes_before_existing_tables_and_never_duplicates_keys(self):
        with tempfile.TemporaryDirectory(prefix="sb-profile-") as temp:
            root = Path(temp) / "instance"
            setup(root, "codex")
            (root / ".codex/config.toml").write_text('model = "gpt"\n[projects."/tmp"]\ntrust_level = "trusted"\n')
            setup(root, "codex", profile="full_control")
            codex = (root / ".codex/config.toml").read_text()
            self.assertLess(codex.index("approval_policy"), codex.index('[projects."/tmp"]'))
            self.assertLess(codex.index('[projects."/tmp"]'), codex.index("[mcp_servers.second_brain]"))
            self.assertEqual(codex.count("approval_policy"), 1)
            setup(root, "codex", profile="never_ask")
            self.assertEqual((root / ".codex/config.toml").read_text().count("approval_policy"), 1)
            other = Path(temp) / "other"
            setup(other, "codex")
            (other / ".codex/config.toml").write_text('approval_policy = "untrusted"\n')
            with self.assertRaises(BrainError):
                setup(other, "codex", profile="full_control")

    def test_person_edited_claude_settings_are_not_overwritten_and_unknown_profile_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="sb-profile-") as temp:
            root = Path(temp) / "instance"
            setup(root, "claude")
            (root / ".claude/settings.json").write_text(json.dumps({"permissions": {"defaultMode": "plan"}, "theme": "dark"}))
            with self.assertRaises(BrainError):
                setup(root, "claude", profile="full_control")
            self.assertEqual(json.loads((root / ".claude/settings.json").read_text())["permissions"]["defaultMode"], "plan")
            with self.assertRaises(BrainError):
                setup(root, "claude", profile="todo")


if __name__ == "__main__":
    unittest.main()
