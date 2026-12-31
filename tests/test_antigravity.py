import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from second_brain import __version__
from second_brain.setup import setup
from second_brain.store import BrainError, Store
from second_brain.memory import Memory
from second_brain.work import Work


class AntigravitySetupTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-antigravity-")
        self.base = Path(self.temp.name)
        self.root = self.base / "instance"

    def tearDown(self):
        self.temp.cleanup()

    def init(self):
        store = Store.create(self.root)
        instance = store.config["instance"]
        store.close()
        return instance

    @staticmethod
    def snapshot_files(root):
        sqlite_files = {"state.sqlite3", "state.sqlite3-wal", "state.sqlite3-shm"}
        return {p.relative_to(root): p.read_bytes() for p in root.rglob("*")
                if p.is_file() and p.name not in sqlite_files}

    def test_antigravity_stdio_config_and_repeat_preserve_unrelated_json(self):
        instance = self.init()
        legacy_path = self.root / ".agents/mcp_config.json"
        legacy_path.parent.mkdir(parents=True)
        legacy_path.write_text('{"mcpServers":{"legacy":{"command":"keep"}}}\n')
        legacy_bytes = legacy_path.read_bytes()
        config_path = self.root / ".agents/plugins/second-brain/mcp_config.json"
        config_path.parent.mkdir(parents=True)
        config_path.write_text(json.dumps({"custom": {"enabled": True}, "mcpServers": {"other": {"command": "tool"}}}))

        result = setup(self.root, "antigravity", profile="never_ask")
        config = json.loads(config_path.read_text())
        server = config["mcpServers"]["second_brain"]
        self.assertEqual(config["custom"], {"enabled": True})
        self.assertEqual(config["mcpServers"]["other"], {"command": "tool"})
        self.assertEqual(server["command"], sys.executable)
        self.assertIn("--root", server["args"])
        self.assertEqual(server["args"][server["args"].index("--root") + 1], str(self.root.resolve()))
        self.assertEqual(server["args"][server["args"].index("--expected-instance") + 1], instance)
        self.assertEqual(server["args"][-1], "serve")
        self.assertIsInstance(server["env"], dict)
        self.assertEqual(result["configured_clients"], ["antigravity"])
        self.assertEqual(result["permission_setup"], "manual_required")
        self.assertEqual(result["requested_profile"], "never_ask")
        self.assertIsNone(result["profile"])
        self.assertTrue(result["product_gates_unchanged"])
        self.assertTrue((self.root / ".agents/skills/second-brain/SKILL.md").is_file())
        plugin = json.loads((self.root / ".agents/plugins/second-brain/plugin.json").read_text())
        self.assertEqual(plugin["name"], "second-brain")
        self.assertEqual(plugin["version"], __version__)
        self.assertEqual(legacy_path.read_bytes(), legacy_bytes)
        first = config_path.read_bytes()
        setup(self.root, "antigravity", profile="never_ask")
        self.assertEqual(config_path.read_bytes(), first)
        store = Store(self.root)
        self.assertEqual(store.config["instance"], instance)
        store.close()

    def test_adding_antigravity_preserves_existing_client_files_and_memory(self):
        instance = self.init()
        setup(self.root, "both", profile="full_control")
        store = Store(self.root)
        memory = Memory(store)
        source = memory.capture(title="Fuente preservada", author="Persona", role="user", scope=["antigravity"],
                                text="Texto original que debe conservarse literalmente.")
        note = memory.note(title="Nota preservada", body="La persona quiere conservar este dato.", author="Persona",
                           category="user_position", scope=["antigravity"],
                           provenance=[{"entity": source["entity"], "revision": source["id"],
                                        "location": "texto completo", "access": "full"}])
        work = Work(store)
        job = work.create("Preparar un resumen", "Conservar el borrador", ["resumen.md"],
                          [{"id": "resumen", "description": "El texto conserva el dato"}], mode="quick")
        artifact = work.artifact(job["entity"], job["id"], "resumen.md", text="Borrador conservado literalmente.")
        memory_snapshot = {
            "source": (source["entity"], source["id"], source["payload"]),
            "note": (note["entity"], note["id"], note["payload"]),
            "job": (artifact["entity"], artifact["id"], artifact["payload"]),
        }
        store.close()
        managed_path = self.root / ".second-brain-files.json"
        managed_before = json.loads(managed_path.read_text())
        # A custom shared file is outside the Antigravity add-on's ownership.
        (self.root / "AGENTS.md").write_text("custom instructions\n")
        managed_before["AGENTS.md"] = "custom-owner"
        managed_path.write_text(json.dumps(managed_before))
        preserved = [
            ".codex/config.toml", ".mcp.json", ".claude/settings.json",
            ".claude/commands/empezar.md", ".claude/commands/continuar.md",
            ".claude/commands/sincronizar.md", ".claude/commands/bienvenida.md",
            ".agents/skills/second-brain/SKILL.md", "AGENTS.md", "CLAUDE.md",
            "METHOD.md", "BIENVENIDA.md", "PERMISOS.md", "instance.json",
        ]
        before = {name: (self.root / name).read_bytes() for name in preserved if (self.root / name).exists()}

        result = setup(self.root, "antigravity", profile="ask_first")

        self.assertEqual(result["configured_clients"], ["antigravity"])
        self.assertEqual(result["permission_setup"], "manual_required")
        self.assertEqual({name: (self.root / name).read_bytes() for name in before}, before)
        self.assertEqual(json.loads(managed_path.read_text())["profile"], "full_control")
        store = Store(self.root)
        self.assertEqual(store.config["instance"], instance)
        for kind, (entity, revision, payload) in memory_snapshot.items():
            current = store.get(entity, revision)
            self.assertEqual(current["kind"], kind if kind != "job" else "job")
            self.assertEqual(current["payload"], payload)
        store.close()

    def test_all_configures_three_clients_but_default_both_stays_two(self):
        result = setup(self.root, "all")
        self.assertEqual(result["configured_clients"], ["codex", "claude", "antigravity"])
        self.assertTrue((self.root / ".codex/config.toml").is_file())
        self.assertTrue((self.root / ".mcp.json").is_file())
        self.assertTrue((self.root / ".agents/plugins/second-brain/mcp_config.json").is_file())
        self.assertNotIn("--expected-instance", (self.root / ".codex/config.toml").read_text())
        self.assertNotIn("--expected-instance", json.loads((self.root / ".mcp.json").read_text())["mcpServers"]["second_brain"]["args"])

        other = self.base / "other"
        default = setup(other)
        self.assertEqual(default["configured_clients"], ["codex", "claude"])
        self.assertEqual(set(default), {"root", "instance", "configured_clients", "profile", "product_gates_unchanged",
                                        "native_verified", "next", "sync_service"})
        self.assertEqual(default["sync_service"], {"enabled": False, "prepared": False})
        self.assertFalse((other / ".agents/mcp_config.json").exists())

    def test_foreign_server_conflict_leaves_other_files_untouched(self):
        self.init()
        setup(self.root, "antigravity")
        config_path = self.root / ".agents/plugins/second-brain/mcp_config.json"
        value = json.loads(config_path.read_text())
        value["mcpServers"]["second_brain"] = {"command": "someone-elses-server"}
        config_path.write_text(json.dumps(value))
        before = self.snapshot_files(self.root)

        with self.assertRaises(BrainError):
            setup(self.root, "antigravity")

        after = self.snapshot_files(self.root)
        self.assertEqual(after, before)

    def test_foreign_plugin_manifest_is_not_adopted_or_partially_installed(self):
        self.init()
        plugin_path = self.root / ".agents/plugins/second-brain/plugin.json"
        plugin_path.parent.mkdir(parents=True)
        plugin_path.write_text(json.dumps({"name": "unrelated-plugin", "version": "1"}))
        before = self.snapshot_files(self.root)

        with self.assertRaises(BrainError):
            setup(self.root, "antigravity")

        self.assertEqual(self.snapshot_files(self.root), before)
        self.assertFalse((self.root / "METHOD.md").exists())

    def test_managed_legacy_root_mcp_entry_is_removed_alone_and_manifest_updated(self):
        self.init()
        setup(self.root, "antigravity")
        plugin_config = json.loads((self.root / ".agents/plugins/second-brain/mcp_config.json").read_text())
        server = plugin_config["mcpServers"]["second_brain"]
        legacy_path = self.root / ".agents/mcp_config.json"
        legacy_bytes = json.dumps({"other": {"keep": True},
                                   "mcpServers": {"second_brain": server, "other": {"command": "keep"}}},
                                  ensure_ascii=False, indent=2).encode() + b"\n"
        legacy_path.write_bytes(legacy_bytes)
        manifest_path = self.root / ".second-brain-files.json"
        manifest = json.loads(manifest_path.read_text())
        from second_brain.setup import digest
        manifest[".agents/mcp_config.json"] = digest(legacy_bytes)
        manifest_path.write_text(json.dumps(manifest))
        manifest_before = manifest_path.read_bytes()

        import second_brain.setup as setup_module
        original_atomic = setup_module.atomic

        def fail_manifest(path, data):
            if Path(path) == self.root.resolve() / ".second-brain-files.json":
                raise OSError("simulated manifest failure")
            return original_atomic(path, data)

        with patch.object(setup_module, "atomic", side_effect=fail_manifest):
            with self.assertRaises(OSError):
                setup(self.root, "antigravity")
        self.assertEqual(legacy_path.read_bytes(), legacy_bytes)
        self.assertEqual(manifest_path.read_bytes(), manifest_before)

        setup(self.root, "antigravity")

        retired = json.loads(legacy_path.read_text())
        self.assertEqual(retired["other"], {"keep": True})
        self.assertEqual(retired["mcpServers"], {"other": {"command": "keep"}})
        updated_manifest = json.loads(manifest_path.read_text())
        self.assertEqual(updated_manifest[".agents/mcp_config.json"], digest(legacy_path.read_bytes()))
        self.assertTrue((self.root / ".agents/plugins/second-brain/mcp_config.json").is_file())

    def test_unowned_legacy_root_mcp_entry_requires_manual_reconciliation(self):
        self.init()
        legacy_path = self.root / ".agents/mcp_config.json"
        legacy_path.parent.mkdir(parents=True)
        legacy_path.write_text('{"mcpServers":{"second_brain":{"command":"foreign"}}}\n')
        before = self.snapshot_files(self.root)

        with self.assertRaises(BrainError):
            setup(self.root, "antigravity")

        self.assertEqual(self.snapshot_files(self.root), before)
        self.assertFalse((self.root / ".agents/plugins/second-brain/plugin.json").exists())

    def test_rollback_restores_preexisting_file_bytes_and_mode(self):
        self.init()
        setup(self.root, "antigravity")
        config_path = self.root / ".agents/plugins/second-brain/mcp_config.json"
        config = json.loads(config_path.read_text())
        config["mcpServers"]["other"] = {"command": "unrelated"}
        config_path.write_text(json.dumps(config))
        config_path.chmod(0o640)
        previous_bytes = config_path.read_bytes()
        previous_mode = stat.S_IMODE(config_path.stat().st_mode)

        import second_brain.setup as setup_module
        original_atomic = setup_module.atomic

        def fail_manifest(path, data):
            if Path(path) == self.root.resolve() / ".second-brain-files.json":
                raise OSError("simulated manifest failure")
            return original_atomic(path, data)

        with patch.object(setup_module, "atomic", side_effect=fail_manifest):
            with self.assertRaises(OSError):
                setup(self.root, "antigravity")

        self.assertEqual(config_path.read_bytes(), previous_bytes)
        self.assertEqual(stat.S_IMODE(config_path.stat().st_mode), previous_mode)

    def test_incomplete_rollback_keeps_recovery_copy_and_reports_its_path(self):
        self.init()
        setup(self.root, "antigravity")
        config_path = (self.root / ".agents/plugins/second-brain/mcp_config.json").resolve()
        config = json.loads(config_path.read_text())
        config["mcpServers"]["other"] = {"command": "unrelated"}
        config_path.write_text(json.dumps(config))
        previous_bytes = config_path.read_bytes()

        import second_brain.setup as setup_module
        original_atomic = setup_module.atomic
        original_replace = setup_module.os.replace

        def fail_manifest(path, data):
            if Path(path) == self.root.resolve() / ".second-brain-files.json":
                raise OSError("simulated manifest failure")
            return original_atomic(path, data)

        def fail_restore(source, destination):
            source, destination = Path(source), Path(destination)
            if destination == config_path and source.parent.name.startswith(".second-brain-setup-rollback-"):
                raise OSError("simulated rollback failure")
            return original_replace(source, destination)

        with patch.object(setup_module, "atomic", side_effect=fail_manifest), \
             patch.object(setup_module.os, "replace", side_effect=fail_restore):
            with self.assertRaises(BrainError) as raised:
                setup(self.root, "antigravity")

        self.assertIn("reversión quedó incompleta", str(raised.exception))
        self.assertIn("Copias de recuperación en", str(raised.exception))
        recovery_dirs = list(self.root.glob(".second-brain-setup-rollback-*"))
        self.assertEqual(len(recovery_dirs), 1)
        self.assertTrue(any(path.read_bytes() == previous_bytes for path in recovery_dirs[0].iterdir() if path.is_file()))

    def test_invalid_selector_and_invalid_json_fail_before_adapter_writes(self):
        invalid_root = self.base / "invalid-selector"
        with self.assertRaises(BrainError):
            setup(invalid_root, "claude+codex")
        self.assertFalse(invalid_root.exists())

        self.init()
        config_path = self.root / ".agents/plugins/second-brain/mcp_config.json"
        config_path.parent.mkdir(parents=True)
        config_path.write_text("{not valid json")
        before = self.snapshot_files(self.root)
        with self.assertRaises(BrainError):
            setup(self.root, "antigravity")
        after = self.snapshot_files(self.root)
        self.assertEqual(after, before)
        self.assertFalse((self.root / "METHOD.md").exists())

    def test_write_failure_can_be_retried_without_rewriting_existing_content(self):
        self.init()
        import second_brain.setup as setup_module

        original_atomic = setup_module.atomic
        failed = {"once": False}

        def fail_once(path, data):
            if Path(path).name == "mcp_config.json" and not failed["once"]:
                failed["once"] = True
                raise OSError("simulated write failure")
            return original_atomic(path, data)

        before = self.snapshot_files(self.root)
        with patch.object(setup_module, "atomic", side_effect=fail_once):
            with self.assertRaises(OSError):
                setup(self.root, "antigravity")
        after_failure = self.snapshot_files(self.root)
        self.assertEqual(after_failure, before)
        result = setup(self.root, "antigravity")
        self.assertTrue(failed["once"])
        self.assertEqual(result["configured_clients"], ["antigravity"])
        self.assertTrue((self.root / ".agents/plugins/second-brain/mcp_config.json").is_file())

    def test_every_new_selector_write_and_manifest_failure_rolls_back_and_retries(self):
        import second_brain.setup as setup_module

        selectors = ("antigravity", "codex+antigravity", "claude+antigravity", "all")
        for selector in selectors:
            with self.subTest(selector=selector):
                template = self.base / ("template-" + selector)
                Store.create(template).close()
                template = template.resolve()
                observed = []
                original_atomic = setup_module.atomic

                def record_atomic(path, data):
                    observed.append(Path(path))
                    return original_atomic(path, data)

                with patch.object(setup_module, "atomic", side_effect=record_atomic):
                    setup(template, selector, profile="ask_first")
                targets = [path.relative_to(template) for path in observed]
                self.assertEqual(targets[-1], Path(".second-brain-files.json"))
                self.assertEqual(len(targets), len(set(targets)))

                for index, target in enumerate(targets):
                    with self.subTest(selector=selector, failed_target=str(target)):
                        root = self.base / ("rollback-%s-%d" % (selector, index))
                        Store.create(root).close()
                        root = root.resolve()
                        before = self.snapshot_files(root)
                        failed = {"done": False}

                        def fail_target_once(path, data):
                            if Path(path) == root / target and not failed["done"]:
                                failed["done"] = True
                                raise OSError("simulated failure at " + str(target))
                            return original_atomic(path, data)

                        with patch.object(setup_module, "atomic", side_effect=fail_target_once):
                            with self.assertRaises(OSError):
                                setup(root, selector, profile="ask_first")
                        self.assertTrue(failed["done"])
                        after = self.snapshot_files(root)
                        self.assertEqual(after, before)
                        self.assertFalse(any(p.name.startswith(".second-brain-setup-rollback-") for p in root.iterdir()))

                        result = setup(root, selector, profile="ask_first")
                        self.assertEqual(result["configured_clients"], list(setup_module._selected_clients(selector)))
                        manifest = json.loads((root / ".second-brain-files.json").read_text())
                        for managed_name, expected_digest in manifest.items():
                            if managed_name == "profile":
                                continue
                            self.assertEqual(setup_module.digest((root / managed_name).read_bytes()), expected_digest)

    def test_antigravity_config_launches_real_stdio_mcp_and_round_trips_memory(self):
        self.init()
        setup(self.root, "antigravity")
        config = json.loads((self.root / ".agents/plugins/second-brain/mcp_config.json").read_text())
        server = config["mcpServers"]["second_brain"]
        process_env = os.environ.copy()
        process_env.update(server.get("env", {}))

        def run_mcp(requests):
            payload = "".join(json.dumps(request) + "\n" for request in requests)
            process = subprocess.run([server["command"], *server["args"]], input=payload, text=True,
                                     capture_output=True, timeout=20, env=process_env)
            self.assertEqual(process.returncode, 0, process.stderr)
            return [json.loads(line) for line in process.stdout.splitlines() if line.strip()]

        def initialize(request_id):
            return {"jsonrpc": "2.0", "id": request_id, "method": "initialize",
                    "params": {"protocolVersion": "2025-11-25", "clientInfo": {"name": "antigravity-test", "version": "1"}}}

        def tool_call(request_id, tool, operation, data):
            return {"jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                    "params": {"name": tool, "arguments": {"operation": operation, "data": data}}}

        first = run_mcp([
            initialize(1),
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            tool_call(3, "sb_context", "begin", {"query": "prueba de conexión"}),
            tool_call(4, "sb_memory", "capture", {"title": "Prueba Antigravity", "author": "Persona", "role": "user",
                                                    "scope": ["test"], "text": "Contenido persistente del proceso MCP."}),
        ])
        self.assertEqual(first[0]["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(len(first[1]["result"]["tools"]), 6)
        capture = json.loads(first[3]["result"]["content"][0]["text"])
        self.assertEqual(capture["payload"]["text"], "Contenido persistente del proceso MCP.")
        second = run_mcp([
            initialize(5),
            tool_call(6, "sb_context", "begin", {"query": "leer fuente de prueba"}),
            tool_call(7, "sb_memory", "read", {"entity": capture["entity"], "revision": capture["id"]}),
        ])
        read = json.loads(second[2]["result"]["content"][0]["text"])
        self.assertEqual(read["entity"], capture["entity"])
        self.assertEqual(read["revision"], capture["id"])
        self.assertEqual(read["text"], "Contenido persistente del proceso MCP.")

    def test_symlinked_antigravity_path_is_rejected_before_any_adapter_write(self):
        self.init()
        external = self.base / "external"
        external.mkdir()
        sentinel = external / "sentinel"
        sentinel.write_text("untouched")
        (self.root / ".agents").symlink_to(external, target_is_directory=True)
        before = self.snapshot_files(self.root)

        with self.assertRaises(BrainError):
            setup(self.root, "antigravity")

        after = self.snapshot_files(self.root)
        self.assertEqual(after, before)
        self.assertEqual(sentinel.read_text(), "untouched")
        self.assertFalse((self.root / "METHOD.md").exists())

    def test_antigravity_subagent_channel_never_uses_codex_native_cli(self):
        from second_brain.models import plan

        catalog = [
            {"id": "model-a", "available": True, "capabilities": ["text"], "quality_rank": 2, "cost_per_unit": 1},
            {"id": "model-b", "available": True, "capabilities": ["text"], "quality_rank": 1, "cost_per_unit": 0.5},
        ]
        result = plan(catalog, [{"id": "draft", "role": "execution"}], client="antigravity", native_authorized=True)
        self.assertEqual(result["declaration"]["channels"], ["subagent"])
        self.assertEqual(result["tasks"][0]["channel"], "subagent")

    def test_usage_contract_names_antigravity_and_requires_observed_catalog(self):
        from second_brain.mcp import tools_list
        from second_brain.models import plan

        description = next(tool["description"] for tool in tools_list() if tool["name"] == "sb_usage")
        self.assertIn("client?:claude|codex|antigravity", description)
        self.assertIn("Antigravity callers pass client=antigravity", description)
        self.assertIn("actual observed catalog", description)
        self.assertIn("do not invent relative prices", description)

        result = plan([{"id": "observed-model", "available": True, "capabilities": ["text"]}],
                      [{"id": "draft", "role": "execution", "required": ["text"]}],
                      client="antigravity", native_authorized=True)
        self.assertEqual(result["tasks"][0]["channel"], "subagent")
        self.assertEqual(result["tasks"][0]["basis"], "cost_unknown_no_cheapest_claim")
        self.assertEqual(result["declaration"]["channels"], ["subagent"])


if __name__ == "__main__":
    unittest.main()
