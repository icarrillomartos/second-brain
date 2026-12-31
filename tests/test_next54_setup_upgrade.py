import json
import unittest

from second_brain.setup import _merge_claude_hooks, _merge_codex_hooks


class HookUpgradeTests(unittest.TestCase):
    def test_exact_owned_handler_is_replaced_without_losing_foreign_group_metadata(self):
        old = {"type": "command", "command": "old-runtime hook", "timeout": 8}
        new = {"type": "command", "command": "new-runtime hook", "timeout": 8}
        foreign = {"type": "command", "command": "user-notification"}
        settings = {"custom": "keep", "hooks": {"SessionStart": [
            {"matcher": "startup", "custom_policy": {"keep": True}, "hooks": [old]},
            {"matcher": "resume", "hooks": [foreign]},
        ]}}
        expected = json.loads(json.dumps(settings))
        expected["hooks"]["SessionStart"][0]["hooks"] = [new]
        for merge in (
            lambda value: json.loads(_merge_codex_hooks(json.dumps(value), {"SessionStart": new}, {"SessionStart": old})),
            lambda value: _merge_claude_hooks(value, {"SessionStart": new}, {"SessionStart": old}),
        ):
            self.assertEqual(merge(settings), expected)
            self.assertEqual(merge(expected), expected)


if __name__ == "__main__":
    unittest.main()
