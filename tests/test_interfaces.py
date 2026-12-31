import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from second_brain.store import Store, BrainError
from second_brain.api import Brain
from second_brain.mcp import Server, serve, tools_list
from second_brain.contracts import operation_schema, validate
from second_brain.setup import setup
from second_brain.sync import Sync, restore


class InterfacesTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-interface-")
        self.base = Path(self.temp.name)
        self.root = self.base / "instance"
        Store.create(self.root).close()
        self.brain = Brain(self.root)

    def tearDown(self):
        self.brain.store.close(); self.temp.cleanup()

    def test_stdio_real_process_handshake_and_memory_are_persistent(self):
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"clientInfo": {"name": "test-driver", "version": "1"}, "protocolVersion": "2025-11-25"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "sb_memory", "arguments": {"operation": "capture", "data": {"title": "Prueba", "author": "Test", "role": "user", "scope": ["test"], "text": "Una idea persistente"}}}}]
        proc = subprocess.run([sys.executable, "-m", "second_brain", "--root", str(self.root), "serve"], input="\n".join(json.dumps(m) for m in msgs) + "\n", capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(len(lines[1]["result"]["tools"]), 6)
        self.assertFalse(lines[2]["result"]["isError"])
        self.assertEqual(len(self.brain.store.all("source")), 1)

    def test_malformed_request_does_not_execute_anything(self):
        server = Server(self.brain)
        out = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertIn("error", out)
        with self.assertRaises(BrainError):
            self.brain.call("context", "__init__", {})
        with self.assertRaises(BrainError):
            self.brain.call("memory", "capture", {"shell": "bad"})

    def test_note_vocabulary_is_discoverable_and_bad_call_is_repairable(self):
        memory = next(t for t in tools_list(routes=self.brain.routes()) if t["name"] == "sb_memory")
        note_schema = next(branch["properties"]["data"] for branch in memory["inputSchema"]["oneOf"]
                           if branch["properties"]["operation"]["const"] == "note")
        categories = note_schema["properties"]["category"]["enum"]
        self.assertIn("user_position", categories)
        self.assertIn("question", categories)
        source = self.brain.memory.capture(title="Mi pregunta", author="Ana", role="user", scope=["writing"], text="No tengo clara mi postura.")
        data = {"title": "Postura abierta", "body": "Ana no tiene clara su postura.", "author": "Ana", "scope": ["writing"],
                "provenance": [{"entity": source["entity"], "revision": source["id"], "location": "texto completo", "access": "full"}], "category": "position"}
        server = Server(self.brain)
        server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        request = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "sb_memory", "arguments": {"operation": "note", "data": data}}}
        failed = server.handle(request)["result"]
        self.assertTrue(failed["isError"])
        self.assertIn("user_position", failed["content"][0]["text"])
        self.assertEqual(self.brain.store.all("note"), [])
        data["category"] = "user_position"
        self.assertFalse(server.handle(request)["result"]["isError"])
        self.assertEqual(len(self.brain.store.all("note")), 1)

    def test_tools_list_advertises_exact_fields_for_observed_operations(self):
        tools = {tool["name"]: tool for tool in tools_list(routes=self.brain.routes())}
        observed = {
            "sb_context": {"begin": ("note",), "help": ("entity",)},
            "sb_memory": {"orient": ("request", "context_mode"),
                          "read_many": ("context_mode",), "brief": ("requests",)},
            "sb_work": {"seal": ("mode",)},
        }
        for tool_name, operations in observed.items():
            branches = tools[tool_name]["inputSchema"]["oneOf"]
            for operation, rejected_fields in operations.items():
                branch = next(item for item in branches
                              if item["properties"]["operation"]["const"] == operation)
                data = branch["properties"]["data"]
                self.assertEqual(data["additionalProperties"], False, (tool_name, operation))
                for field in rejected_fields:
                    self.assertNotIn(field, data["properties"], (tool_name, operation, field))

        orient = next(item["properties"]["data"] for item in tools["sb_memory"]["inputSchema"]["oneOf"]
                      if item["properties"]["operation"]["const"] == "orient")
        self.assertIn("queries", orient["required"])
        self.assertEqual(orient["properties"]["queries"]["type"], "array")
        read_many = next(item["properties"]["data"] for item in tools["sb_memory"]["inputSchema"]["oneOf"]
                         if item["properties"]["operation"]["const"] == "read_many")
        self.assertIn("requests", read_many["required"])
        self.assertEqual(read_many["properties"]["requests"]["type"], "array")

    def test_tools_list_defaults_to_full_description_and_keeps_experimental_schemas(self):
        tools = {item["name"]: item for item in tools_list(routes=self.brain.routes())}
        memory = tools["sb_memory"]["description"]
        self.assertIn("Habitual retrieval", memory)
        self.assertIn("brief(request", memory)
        self.assertIn("read_many(requests", memory)
        self.assertIn("experimental explicit operations", memory)
        self.assertIn("orient", memory)
        self.assertIn("restricts results to the supplied scope", memory)
        self.assertIn("prioritizes the supplied scope first without excluding other scopes", memory)
        compact_tools = {item["name"]: item for item in tools_list(compact=True, routes=self.brain.routes())}
        self.assertNotIn("brief(request", compact_tools["sb_memory"]["description"])
        full_branches = tools["sb_memory"]["inputSchema"]["oneOf"]
        self.assertEqual(full_branches, compact_tools["sb_memory"]["inputSchema"]["oneOf"])

    def test_tools_list_contract_matches_every_dispatch_signature(self):
        routes = self.brain.routes()
        tools = {tool["name"][3:]: tool for tool in tools_list(routes=routes)}
        self.assertEqual(set(tools), set(routes))
        for group, operations in routes.items():
            schema = tools[group]["inputSchema"]
            self.assertEqual(schema["properties"]["operation"]["enum"], sorted(operations))
            branches = {item["properties"]["operation"]["const"]: item
                        for item in schema["oneOf"]}
            self.assertEqual(set(branches), set(operations))
            for operation, function in operations.items():
                self.assertEqual(branches[operation]["properties"]["data"],
                                 operation_schema(group, operation, function))

    def test_server_rejects_fields_excluded_by_advertised_operation_contract(self):
        server = Server(self.brain)
        server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        cases = [
            ("sb_context", "begin", {"note": "wrong"}, "data.note"),
            ("sb_memory", "orient", {"queries": ["test"], "request": "test"}, "data.request"),
            ("sb_memory", "read_many", {"requests": [], "context_mode": "full"}, "data.context_mode"),
            ("sb_work", "seal", {"job": "missing", "expected": None,
                                   "memory_summary": "none", "mode": "quick"}, "data.mode"),
        ]
        for index, (name, operation, data, field) in enumerate(cases, 2):
            reply = server.handle({"jsonrpc": "2.0", "id": index, "method": "tools/call",
                                   "params": {"name": name, "arguments": {"operation": operation, "data": data}}})
            error = reply["result"]["structuredContent"]["error"]
            self.assertEqual(error["field"], field)

    def test_nullable_enum_accepts_null_and_reports_invalid_values(self):
        schema = {"type": ["string", "null"], "enum": ["active", None]}
        validate(schema, None)
        validate(schema, "active")
        with self.assertRaises(BrainError) as caught:
            validate(schema, "retired-ish")
        self.assertIn("active", str(caught.exception))
        self.assertIn("None", str(caught.exception))

    def test_onboarding_is_explicit_not_an_empty_search(self):
        self.assertEqual(self.brain.context()["onboarding"], "not_completed")
        self.brain.onboard("Ana", "Escribir", "Soy Ana; quiero escribir")
        self.brain.memory.search(["inexistente"])
        self.assertEqual(self.brain.context()["onboarding"], "ready")

    def test_setup_is_idempotent_and_preserves_unrelated_configuration(self):
        (self.root / ".mcp.json").write_text(json.dumps({"mcpServers": {"other": {"command": "existing"}}}))
        result = setup(self.root)
        first = (self.root / ".mcp.json").read_text()
        setup(self.root)
        self.assertEqual((self.root / ".mcp.json").read_text(), first)
        self.assertIn("other", json.loads(first)["mcpServers"])
        self.assertFalse(result["native_verified"])
        (self.root / "METHOD.md").write_text("Human edit")
        with self.assertRaises(BrainError):
            setup(self.root)
        self.assertEqual((self.root / "METHOD.md").read_text(), "Human edit")

    def test_native_configuration_points_to_same_runtime_and_instance(self):
        setup(self.root)
        mcp = json.loads((self.root / ".mcp.json").read_text())["mcpServers"]["second_brain"]
        toml = (self.root / ".codex/config.toml").read_text()
        self.assertIn(json.dumps(str(self.root.resolve())), toml)
        self.assertIn(str(self.root.resolve()), mcp["args"])
        self.assertIn("serve", mcp["args"])
        self.assertTrue((self.root / ".claude/commands/continuar.md").exists())

    def test_codex_configuration_survives_second_setup(self):
        path = self.root / ".codex/config.toml"
        path.parent.mkdir()
        path.write_text('model = "existing-model"\n')
        setup(self.root); setup(self.root)
        self.assertIn('model = "existing-model"', path.read_text())
        self.assertEqual(path.read_text().count("[mcp_servers.second_brain]"), 1)

    def test_restore_preserves_identity_without_restarting_profile(self):
        self.brain.onboard("Ana", "Escribir", "Quiero escribir")
        remote = self.base / "shared"
        self.brain.sync.configure("folder", str(remote), "Guardar mi instancia de prueba")
        self.assertTrue(self.brain.sync.run()["verified"])
        recovered_root = self.base / "restored"
        result = restore(recovered_root, "folder", str(remote), "Recuperar la misma instancia")
        self.assertTrue(result["complete"], result)
        other = Brain(recovered_root)
        try:
            self.assertEqual(other.store.config["instance"], self.brain.store.config["instance"])
            self.assertNotEqual(other.store.config["device"], self.brain.store.config["device"])
            self.assertEqual(other.context()["onboarding"], "ready")
        finally:
            other.store.close()
        with self.assertRaises(BrainError):
            restore(recovered_root, "folder", str(remote), "No mezclar datos")

    def test_process_exit_after_seal_keeps_receipt_without_finally(self):
        code = '''
import os,sys
from second_brain.store import Store
from second_brain.work import Work
s=Store(sys.argv[1]); w=Work(s)
j=w.create("Resume esto", "Resumen", ["r.md"], [{"id":"brief","description":"Breve"}], mode="quick")
j=w.artifact(j["entity"],j["id"],"r.md",text="Resultado")
w.review(j["entity"],"brief",["r.md"],True,"Una frase suficiente",reviewer={"role":"reviewer","model":"test-reviewer"})
w.seal(j["entity"],j["id"],"Sin nueva memoria útil")
os._exit(23)
'''
        proc = subprocess.run([sys.executable, "-c", code, str(self.root)], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 23, proc.stderr)
        receipts = self.brain.store.all("receipt")
        self.assertEqual(len(receipts), 1)
        self.assertEqual(self.brain.store.all("job")[0]["payload"]["acceptance"], "awaiting_feedback")
        self.assertTrue(self.brain.work.deliver(receipts[0]["entity"])["artifacts"])

    def test_local_git_remote_roundtrip_without_force(self):
        remote = self.base / "remote.git"
        subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
        self.brain.memory.capture(title="Original", author="Ana", role="user", scope=["test"], text="Contenido del original")
        self.brain.sync.configure("git", str(remote), "Sincronizar la instancia de prueba")
        result = self.brain.sync.run()
        self.assertTrue(result["verified"], result)
        # Two channels: the repository carries text events only; originals travel by the shared vault folder.
        tree = subprocess.run(["git", "--git-dir", str(remote), "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True, check=True).stdout
        self.assertNotIn("objects/", tree)
        other = Store.create(self.base / "receiver", vault=self.brain.store.vault, instance_id=self.brain.store.config["instance"])
        try:
            sync = Sync(other); sync.configure("git", str(remote), "Recuperar instancia de prueba")
            copied = sync.run()
            self.assertTrue(copied["verified"], copied)
            self.assertEqual(copied["channels"], {"events": "git", "objects": "vault_folder"})
            self.assertEqual(len(other.all("source")), 1)
            self.assertEqual(other.read_blob(other.all("source")[0]["payload"]["original"]), b"Contenido del original")
        finally:
            other.close()


if __name__ == "__main__":
    unittest.main()
