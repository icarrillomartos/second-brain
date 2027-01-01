import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from second_brain.memory import Memory
from second_brain.store import BrainError, Store
from second_brain.sync import Sync


class ReadonlyAndCaptureCompatibilityTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-compat-regression-")
        self.base = Path(self.temp.name)
        self.root = self.base / "instance"
        self.store = Store.create(self.root)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def cli(self, root, *args):
        return subprocess.run(
            [sys.executable, "-m", "second_brain", "--root", str(root), "--read-only", *args],
            text=True, capture_output=True, timeout=20,
        )

    def test_readonly_init_and_setup_are_rejected_before_writing(self):
        new_root = self.base / "must-not-exist"
        proc = self.cli(new_root, "init")
        self.assertEqual(proc.returncode, 2)
        self.assertFalse(new_root.exists())

        proc = self.cli(self.root, "setup", "--client", "codex")
        self.assertEqual(proc.returncode, 2)
        self.assertFalse((self.root / "METHOD.md").exists())
        self.assertFalse((self.root / ".codex/config.toml").exists())

    def test_readonly_cli_sync_rejects_before_remote_publication(self):
        remote = self.base / "remote"
        Sync(self.store).configure("folder", str(remote), "fictional fixture authorization")
        Sync(self.store).run()
        Memory(self.store).capture(title="Fictional", author="Fixture", role="user",
                                   scope=["fixture"], text="Outgoing event stays local.")

        def snapshot():
            return {str(path.relative_to(remote)): hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in remote.rglob("*") if path.is_file()}

        before = snapshot()
        proc = self.cli(self.root, "sync")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(snapshot(), before)

    def test_sync_methods_defend_readonly_store_directly(self):
        remote = self.base / "remote-direct"
        readonly = Store(self.root, readonly=True)
        try:
            with self.assertRaises(BrainError) as configured:
                Sync(readonly).configure("folder", str(remote), "fictional fixture authorization")
            self.assertEqual(configured.exception.code, "read_only")
            with self.assertRaises(BrainError) as run:
                Sync(readonly).run()
            self.assertEqual(run.exception.code, "read_only")
            self.assertFalse(remote.exists())
        finally:
            readonly.close()

    def test_large_html_uses_bounded_streaming_and_keeps_visible_text(self):
        path = self.base / "large.html"
        path.write_bytes(b"<!--" + b"x" * 6_000_000 + b"--><p>VISIBLE-MARKER-\xc3\xa9</p>")
        source = Memory(self.store).capture(title="Fictional HTML", author="Fixture", role="external",
                                            scope=["fixture"], path=str(path))
        self.assertEqual(source["payload"]["status"], "extracted")
        self.assertEqual(source["payload"]["text"].strip(), "VISIBLE-MARKER-é")
        self.assertEqual(source["payload"]["extraction"]["original"],
                         source["payload"]["original"]["$blob"])

    def test_large_html_comments_attributes_and_rawtext_match_visible_parser_behavior(self):
        path = self.base / "markup-context.html"
        path.write_bytes(
            b"<!--" + b"x" * 6_000_000 + b"--><p>BEFORE</p>"
            b'<p title="<!--">VISIBLE-CONDITION</p><p>AFTER-CONDITION</p>'
            b"<script>" + b"s" * 1_100_000 + b"</script>"
            b"<style>" + b"c" * 1_100_000 + b"</style><!-- closed -->"
        )
        source = Memory(self.store).capture(title="Fictional markup", author="Fixture", role="external",
                                            scope=["fixture"], path=str(path))
        self.assertEqual(source["payload"]["status"], "extracted")
        self.assertEqual(source["payload"]["text"], "\nBEFORE\nVISIBLE-CONDITION\nAFTER-CONDITION")

    def test_capture_extracts_the_preserved_blob_after_source_path_changes(self):
        path = self.base / "changing.txt"
        original_text = "Original date is May 12."
        path.write_text(original_text, encoding="utf-8")
        put_blob_file = self.store.put_blob_file

        def edit_after_copy(source_path):
            ref = put_blob_file(source_path)
            Path(source_path).write_text("External edit changes date to May 16.", encoding="utf-8")
            return ref

        self.store.put_blob_file = edit_after_copy
        try:
            source = Memory(self.store).capture(title="Fictional race", author="Fixture", role="user",
                                                scope=["fixture"], path=str(path))
        finally:
            self.store.put_blob_file = put_blob_file
        self.assertEqual(source["payload"]["text"], original_text)
        self.assertEqual(self.store.read_blob(source["payload"]["original"]).decode("utf-8"), original_text)

    def test_html_visible_output_over_limit_remains_pending(self):
        path = self.base / "large-visible.html"
        path.write_bytes(b"<p>" + b"x" * 6_000_001 + b"</p>")
        source = Memory(self.store).capture(title="Fictional large text", author="Fixture", role="external",
                                            scope=["fixture"], path=str(path))
        self.assertEqual(source["payload"]["status"], "pending_extraction")
        self.assertEqual(source["payload"]["text"], "")
        self.assertEqual(source["payload"]["original"]["bytes"], path.stat().st_size)


if __name__ == "__main__":
    unittest.main()
