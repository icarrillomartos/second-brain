"""Real-process parity checks for the local CLI and MCP stdio adapters."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from second_brain.api import Brain
from second_brain.store import Store


class AdapterInteropTest(unittest.TestCase):
    def test_readonly_cli_and_mcp_share_same_fixture_revisions_and_reject_writes(self):
        with tempfile.TemporaryDirectory(prefix="sb-adapter-interop-") as temp:
            root = Path(temp) / "fixture"
            Store.create(root).close()
            fixture = json.loads((Path(__file__).parent / "fixtures" / "adapter-interop.json").read_text(encoding="utf-8"))
            writer = Brain(root)
            try:
                source = writer.memory.capture(
                    title=fixture["source_title"], author="Persona ficticia", role="user",
                    scope=fixture["scope"], text=fixture["source_text"],
                )
                note = writer.memory.note(
                    title=fixture["note_title"], body=fixture["note_body"],
                    author="Persona ficticia", category="user_position", scope=fixture["scope"],
                    provenance=[{"entity": source["entity"], "revision": source["id"],
                                 "location": "texto completo", "access": "full"}],
                )
                preference = writer.memory.learn_v2(
                    title=fixture["preference_title"], body=fixture["preference_body"],
                    scope=fixture["scope"], corrections=[], explanation=fixture["explanation"],
                    declarations=[{"entity": source["entity"], "revision": source["id"],
                                   "location": "texto completo"}],
                )
            finally:
                writer.store.close()

            def cli(group, operation, data):
                proc = subprocess.run(
                    [sys.executable, "-m", "second_brain", "--root", str(root), "--read-only",
                     "call", group, operation],
                    input=json.dumps(data), text=True, capture_output=True, timeout=20,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return json.loads(proc.stdout)

            cli_source = cli("memory", "read", {"entity": source["entity"], "revision": source["id"],
                                                  "offset": 0, "max_chars": 2000})
            cli_note = cli("memory", "read", {"entity": note["entity"], "revision": note["id"],
                                                "offset": 0, "max_chars": 2000})
            cli_preferences = cli("memory", "preferences", {"scope": fixture["scope"], "job": None})
            cli_source_repeat = cli("memory", "read", {"entity": source["entity"], "revision": source["id"],
                                                         "offset": 0, "max_chars": 2000})

            requests = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2025-11-25", "clientInfo": {"name": "fixture", "version": "1"}}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                self._tool(3, "sb_memory", "read", {"entity": source["entity"], "revision": source["id"],
                                                       "offset": 0, "max_chars": 2000}),
                self._tool(4, "sb_memory", "read", {"entity": note["entity"], "revision": note["id"],
                                                       "offset": 0, "max_chars": 2000}),
                self._tool(5, "sb_memory", "preferences", {"scope": fixture["scope"], "job": None}),
                self._tool(6, "sb_memory", "read", {"entity": source["entity"], "revision": source["id"],
                                                       "offset": 0, "max_chars": 2000}),
                self._tool(7, "sb_memory", "capture", {"title": "No debe escribirse", "author": "Fixture",
                                                           "role": "user", "scope": ["fixture/topic"],
                                                           "text": "escritura inválida en modo readonly"}),
            ]
            proc = subprocess.run(
                [sys.executable, "-m", "second_brain", "--root", str(root), "--read-only", "serve"],
                input="\n".join(json.dumps(item) for item in requests) + "\n",
                text=True, capture_output=True, timeout=20,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            replies = {item["id"]: item for item in map(json.loads, proc.stdout.splitlines()) if "id" in item}
            self.assertEqual(replies[1]["result"]["protocolVersion"], "2025-11-25")
            descriptions = {tool["name"]: tool["description"] for tool in replies[2]["result"]["tools"]}
            self.assertIn("orient/search", replies[1]["result"]["instructions"])
            self.assertIn("experimental explicit operations", descriptions["sb_memory"])
            mcp_source = self._content(replies[3])
            mcp_note = self._content(replies[4])
            mcp_preferences = self._content(replies[5])
            mcp_source_repeat = self._content(replies[6])
            self.assertEqual(mcp_source, cli_source)
            self.assertEqual(mcp_note, cli_note)
            self.assertEqual(mcp_preferences, cli_preferences)
            self.assertEqual(mcp_source_repeat, mcp_source)
            self.assertEqual(mcp_source["revision"], source["id"])
            self.assertEqual(mcp_note["revision"], note["id"])
            self.assertEqual(mcp_preferences[0]["id"], preference["id"])
            self.assertTrue(replies[7]["result"]["isError"])
            self.assertEqual(replies[7]["result"]["structuredContent"]["error"]["code"], "read_only")

            check = Store(root, readonly=True)
            try:
                self.assertEqual(len(check.all("source")), 1)
                self.assertEqual(len(check.all("note")), 1)
                self.assertEqual(len(check.all("preference")), 1)
            finally:
                check.close()

    @staticmethod
    def _tool(request_id, name, operation, data):
        return {"jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                "params": {"name": name, "arguments": {"operation": operation, "data": data}}}

    @staticmethod
    def _content(reply):
        return json.loads(reply["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
