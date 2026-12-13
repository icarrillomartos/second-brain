import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from second_brain.antigravity import MANIFEST, register, unregister
from second_brain.store import BrainError, Store, atomic, canonical


class AntigravityRegistrationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-personal-registration-")
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / "instance"
        store = Store.create(self.root)
        self.instance = store.config["instance"]
        store.close()
        self.plugins = self.base / "profile" / "plugins"

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def snapshot(root):
        return {str(p.relative_to(root)): (p.read_bytes(), stat.S_IMODE(p.stat().st_mode))
                for p in root.rglob("*") if p.is_file() and not p.is_symlink()}

    def cli(self, *args, root=None, input_text=None):
        return subprocess.run([sys.executable, "-m", "second_brain", "--root", str(root or self.root), *args],
                              input=input_text, text=True, capture_output=True, timeout=20)

    def test_explicit_registration_repeat_update_and_two_instances_preserve_global(self):
        global_plugin = self.plugins / "second-brain"
        global_plugin.mkdir(parents=True)
        (global_plugin / "plugin.json").write_text('{"name":"second-brain","version":"personal"}')
        original = self.snapshot(global_plugin)
        instance_before = self.snapshot(self.root)
        result = register(self.root, self.plugins)
        self.assertEqual(self.snapshot(self.root), instance_before)
        self.assertEqual(self.snapshot(global_plugin), original)
        self.assertEqual(result["scope"], "personal")
        self.assertEqual(result["instance"], self.instance)
        self.assertFalse(result["native_verified"])
        self.assertTrue(result["verify_required"])
        self.assertTrue(result["available_all_projects"])
        from second_brain.mcp import tools_list
        self.assertIn(self.instance.replace("-", ""), result["alias"])
        for tool in tools_list():
            self.assertLessEqual(len("mcp__" + result["alias"] + "_" + result["server"] + "__" + tool["name"]), 64)
        plugin = Path(result["path"])
        first = self.snapshot(plugin)
        register(self.root, self.plugins)
        self.assertEqual(self.snapshot(plugin), first)
        with patch("second_brain.antigravity.__version__", "99.0.0"):
            register(self.root, self.plugins)
        self.assertEqual(json.loads((plugin / "plugin.json").read_text())["version"], "99.0.0")
        second = self.base / "second"
        Store.create(second).close()
        other = register(second, self.plugins)
        self.assertNotEqual(other["alias"], result["alias"])
        self.assertNotEqual(other["alias"] + "_" + other["server"], result["alias"] + "_" + result["server"])
        self.assertTrue(Path(other["path"]).is_dir())
        self.assertEqual(self.snapshot(global_plugin), original)

    def test_unregister_removes_only_owned_unchanged_files_and_is_repeatable(self):
        result = register(self.root, self.plugins)
        plugin = Path(result["path"])
        (plugin / "extra.txt").write_text("leave this")
        (plugin / "unowned-empty-directory").mkdir()
        response = unregister(self.root, self.plugins)
        self.assertFalse(response["registered"])
        self.assertFalse((plugin / "plugin.json").exists())
        self.assertEqual((plugin / "extra.txt").read_text(), "leave this")
        self.assertTrue((plugin / "unowned-empty-directory").is_dir())
        # A foreign remaining directory is no longer an owned registration.
        with self.assertRaises(BrainError):
            unregister(self.root, self.plugins)
        (plugin / "extra.txt").unlink()
        (plugin / "unowned-empty-directory").rmdir()
        plugin.rmdir()
        self.assertFalse(unregister(self.root, self.plugins)["registered"])

    def test_foreign_or_edited_registration_is_never_adopted(self):
        result = register(self.root, self.plugins)
        plugin = Path(result["path"])
        (plugin / "mcp_config.json").write_text('{"mcpServers":{"foreign":{}}}')
        before = self.snapshot(self.plugins)
        for operation in (register, unregister):
            with self.assertRaises(BrainError):
                operation(self.root, self.plugins)
            self.assertEqual(self.snapshot(self.plugins), before)
        (plugin / MANIFEST).unlink()
        before = self.snapshot(self.plugins)
        for operation in (register, unregister):
            with self.assertRaises(BrainError):
                operation(self.root, self.plugins)
            self.assertEqual(self.snapshot(self.plugins), before)

    def test_same_identity_in_another_root_requires_reconciliation(self):
        register(self.root, self.plugins)
        clone = self.base / "clone"
        Store.create(clone, instance_id=self.instance).close()
        before = self.snapshot(self.plugins)
        for operation in (register, unregister):
            with self.assertRaises(BrainError):
                operation(clone, self.plugins)
        self.assertEqual(self.snapshot(self.plugins), before)

    def test_symlinked_directory_and_managed_file_are_rejected(self):
        actual = self.base / "actual-plugins"
        actual.mkdir()
        link = self.base / "linked-plugins"
        link.symlink_to(actual, target_is_directory=True)
        with self.assertRaises(BrainError):
            register(self.root, link)
        self.assertEqual(list(actual.iterdir()), [])
        result = register(self.root, self.plugins)
        plugin = Path(result["path"])
        target = self.base / "external-config"
        target.write_bytes((plugin / "mcp_config.json").read_bytes())
        (plugin / "mcp_config.json").unlink()
        (plugin / "mcp_config.json").symlink_to(target)
        before = target.read_bytes()
        for operation in (register, unregister):
            with self.assertRaises(BrainError):
                operation(self.root, self.plugins)
        self.assertEqual(target.read_bytes(), before)

    def test_invalid_missing_or_in_instance_destination_does_not_create_memory(self):
        missing = self.base / "missing-instance"
        with self.assertRaises(BrainError):
            register(missing, self.plugins)
        self.assertFalse(missing.exists())
        with self.assertRaises(BrainError):
            register(self.root, self.root / "personal-plugins")
        self.assertFalse((self.root / "personal-plugins").exists())

    def test_windows_reparse_directory_metadata_is_rejected(self):
        self.plugins.mkdir(parents=True)
        original_lstat = Path.lstat

        def reparse_metadata(path, *args, **kwargs):
            info = original_lstat(path, *args, **kwargs)
            if path == self.plugins:
                return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
            return info

        # This checks the Windows metadata branch; it is not a native Windows test.
        with patch.object(Path, "lstat", reparse_metadata):
            with self.assertRaises(BrainError):
                register(self.root, self.plugins)
        self.assertEqual(list(self.plugins.iterdir()), [])

    def test_new_registration_failure_at_each_write_rolls_back_and_retries(self):
        writes = []

        def observe(path, data):
            writes.append(Path(path).name)
            return atomic(path, data)

        with patch("second_brain.antigravity.atomic", side_effect=observe):
            register(self.root, self.plugins)
        unregister(self.root, self.plugins)
        for index in range(len(writes)):
            with self.subTest(index=index):
                destination = self.base / ("plugins-" + str(index))
                calls = {"n": 0}

                def fail(path, data):
                    calls["n"] += 1
                    if calls["n"] == index + 1:
                        raise OSError("simulated write failure")
                    return atomic(path, data)

                with patch("second_brain.antigravity.atomic", side_effect=fail):
                    with self.assertRaises(OSError):
                        register(self.root, destination)
                self.assertEqual([p for p in destination.iterdir() if not p.name.endswith(".lock")], [])
                self.assertTrue(register(self.root, destination)["registered"])

    def test_concurrent_same_uuid_different_roots_has_one_owner(self):
        clone = self.base / "clone"
        Store.create(clone, instance_id=self.instance).close()
        # Delay each writer after ownership preflight. Without the shared lock,
        # both processes would see an empty destination and report success.
        script = """
import sys, time
import second_brain.antigravity as ag
original = ag._transaction
def delayed(*args):
    time.sleep(0.2)
    return original(*args)
ag._transaction = delayed
try:
    ag.register(sys.argv[1], sys.argv[2])
except ag.BrainError:
    sys.exit(2)
"""
        processes = [subprocess.Popen([sys.executable, "-c", script, str(root), str(self.plugins)],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                     for root in (self.root, clone)]
        for process in processes:
            process.communicate(timeout=20)
        self.assertEqual(sorted(p.returncode for p in processes), [0, 2])
        plugins = [p for p in self.plugins.iterdir() if p.is_dir()]
        self.assertEqual(len(plugins), 1)
        manifest = json.loads((plugins[0] / MANIFEST).read_text())
        self.assertIn(manifest["root"], [str(self.root), str(clone)])
        self.assertTrue((self.plugins / ("." + plugins[0].name + ".lock")).is_file())

    def test_custom_non_uuid_identity_is_rejected_without_registration(self):
        custom = self.base / "custom"
        Store.create(custom, instance_id="old-custom-identity").close()
        with self.assertRaises(BrainError):
            register(custom, self.plugins)
        self.assertFalse(self.plugins.exists())

    def test_identity_change_while_waiting_for_lock_cannot_change_registration(self):
        register(self.root, self.plugins)
        identity_path = self.root / "instance.json"
        original = identity_path.read_bytes()
        changed = json.loads(original)
        changed["instance"] = str(uuid.uuid4())
        before = self.snapshot(self.plugins)

        @contextmanager
        def delayed_lock(plugin):
            identity_path.write_bytes(canonical(changed))
            yield

        for operation in (register, unregister):
            identity_path.write_bytes(original)
            with patch("second_brain.antigravity._registration_lock", delayed_lock):
                with self.assertRaisesRegex(BrainError, "identidad cambió"):
                    operation(self.root, self.plugins)
            self.assertEqual(self.snapshot(self.plugins), before)

    def test_update_failure_restores_all_bytes_modes_and_ownership(self):
        result = register(self.root, self.plugins)
        plugin = Path(result["path"])
        os.chmod(plugin / "mcp_config.json", 0o640)
        before = self.snapshot(self.plugins)
        for failed_name in ("plugin.json", "mcp_config.json", "SKILL.md", MANIFEST):
            def fail(path, data):
                if Path(path).name == failed_name:
                    raise OSError("simulated update failure")
                return atomic(path, data)
            with self.subTest(failed_name=failed_name):
                with patch("second_brain.antigravity.atomic", side_effect=fail), patch("second_brain.antigravity.__version__", "99.0.0"):
                    with self.assertRaises(OSError):
                        register(self.root, self.plugins)
                self.assertEqual(self.snapshot(self.plugins), before)

    def test_incomplete_rollback_keeps_recovery_copies(self):
        result = register(self.root, self.plugins)
        plugin = Path(result["path"])
        original_plugin = (plugin / "plugin.json").read_bytes()
        original_replace = os.replace

        def fail_write(path, data):
            if Path(path).name == MANIFEST:
                raise OSError("simulated manifest failure")
            return atomic(path, data)

        def fail_restore(source, target):
            if "rollback" in str(source) and Path(target) == plugin / "plugin.json":
                raise OSError("simulated rollback failure")
            return original_replace(source, target)

        with patch("second_brain.antigravity.atomic", side_effect=fail_write), patch("second_brain.antigravity.os.replace", side_effect=fail_restore), patch("second_brain.antigravity.__version__", "99.0.0"):
            with self.assertRaisesRegex(BrainError, "Copias de recuperación"):
                register(self.root, self.plugins)
        backups = list(self.plugins.glob(".second-brain-registration-rollback-*"))
        self.assertEqual(len(backups), 1)
        self.assertTrue(any(p.read_bytes() == original_plugin for p in backups[0].iterdir()))

    def test_manifest_paths_cannot_escape_on_posix_or_windows(self):
        result = register(self.root, self.plugins)
        plugin = Path(result["path"])
        path = plugin / MANIFEST
        original = json.loads(path.read_text())
        for name in ("../escape", "/escape", "C:escape", "\\escape", "C:\\escape", "a/../../escape"):
            with self.subTest(name=name):
                malformed = {**original, "files": {name: "0" * 64}}
                path.write_bytes(canonical(malformed))
                before = self.snapshot(self.plugins)
                for operation in (register, unregister):
                    with self.assertRaisesRegex(BrainError, "Ruta de propiedad Antigravity no válida"):
                        operation(self.root, self.plugins)
                    self.assertEqual(self.snapshot(self.plugins), before)

    def test_unregister_failure_rolls_back_every_owned_file(self):
        register(self.root, self.plugins)
        before = self.snapshot(self.plugins)
        original_unlink = Path.unlink
        failed = {"done": False}

        def fail_manifest(path, *args, **kwargs):
            if path.name == MANIFEST and not failed["done"]:
                failed["done"] = True
                raise OSError("simulated removal failure")
            return original_unlink(path, *args, **kwargs)

        with patch.object(Path, "unlink", fail_manifest):
            with self.assertRaises(OSError):
                unregister(self.root, self.plugins)
        self.assertEqual(self.snapshot(self.plugins), before)

    def test_expected_identity_rejects_replaced_instance_before_database_effects(self):
        result = register(self.root, self.plugins)
        config = json.loads((Path(result["path"]) / "mcp_config.json").read_text())
        server = config["mcpServers"][result["server"]]
        identity = self.root / "instance.json"
        data = json.loads(identity.read_text())
        data["instance"] = "replacement-identity"
        identity.write_bytes(canonical(data))
        before = self.snapshot(self.root)
        env = os.environ.copy(); env.update(server["env"])
        process = subprocess.run([server["command"], *server["args"]], input="", text=True,
                                 capture_output=True, timeout=20, env=env)
        self.assertEqual(process.returncode, 2)
        self.assertIn("identidad", process.stderr)
        self.assertEqual(process.stdout, "")
        self.assertEqual(self.snapshot(self.root), before)

    def test_cli_and_generated_personal_mcp_round_trip(self):
        process = self.cli("antigravity-register", "--plugins-dir", str(self.plugins))
        self.assertEqual(process.returncode, 0, process.stderr)
        result = json.loads(process.stdout)
        config = json.loads((Path(result["path"]) / "mcp_config.json").read_text())
        server = config["mcpServers"][result["server"]]
        env = os.environ.copy(); env.update(server["env"])

        def call(ident, operation, data, tool="sb_context"):
            return {"jsonrpc": "2.0", "id": ident, "method": "tools/call",
                    "params": {"name": tool, "arguments": {"operation": operation, "data": data}}}

        def run(requests):
            initialize = {"jsonrpc": "2.0", "id": 0, "method": "initialize",
                          "params": {"clientInfo": {"name": "personal-registration-test", "version": "1"}}}
            payload = "".join(json.dumps(item) + "\n" for item in [initialize, *requests])
            process = subprocess.run([server["command"], *server["args"]], input=payload, text=True,
                                     capture_output=True, timeout=20, env=env)
            self.assertEqual(process.returncode, 0, process.stderr)
            return [json.loads(json.loads(line)["result"]["content"][0]["text"])
                    for line in process.stdout.splitlines()[1:]]

        doctor, _, captured = run([call(1, "doctor", {}), call(2, "begin", {}),
                                   call(3, "capture", {"title": "Ficticio", "author": "Persona", "role": "user",
                                                       "scope": ["test"], "text": "Registro personal aislado."}, "sb_memory")])
        self.assertEqual(doctor["instance"], self.instance)
        self.assertEqual(doctor["root"], str(self.root))
        _, recovered = run([call(1, "begin", {}), call(2, "read", {"entity": captured["entity"],
                                                                  "revision": captured["id"]}, "sb_memory")])
        self.assertEqual(recovered["text"], "Registro personal aislado.")
        removed = self.cli("antigravity-unregister", "--plugins-dir", str(self.plugins))
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse(Path(result["path"]).exists())


if __name__ == "__main__":
    unittest.main()
