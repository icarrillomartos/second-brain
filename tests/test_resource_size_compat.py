"""Synthetic resource checks: legacy byte metadata is advisory, SHA-256 is mandatory."""
import tempfile
import unittest
from pathlib import Path

from second_brain.memory import Memory
from second_brain.store import BrainError, Store


class ResourceSizeCompatibilityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "instance"
        self.store = Store.create(self.root)
        self.memory = Memory(self.store)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def make_source(self, payload=b"fictional original"):
        blob = self.store.put_blob(payload)
        result = self.store.put("source/fixture", "source", {
            "title": "Synthetic fixture", "author": "test", "scope": ["fictional"],
            "mime": "application/octet-stream", "text": None, "status": "captured",
            "origin": {"filename": "fixture.bin", "role": "user", "access": "full"},
            "original": blob,
        })
        return result, blob

    def test_false_declared_size_is_reported_but_valid_hash_is_readable(self):
        source, blob = self.make_source()
        payload = dict(source["payload"])
        payload["original"] = {**blob, "bytes": blob["bytes"] + 17}
        source = self.store.put(source["entity"], "source", payload, source["id"])
        self.store.close()
        readonly = Store(self.root, readonly=True)
        try:
            result = Memory(readonly).original(source["entity"])
            self.assertEqual(result["bytes"], len(b"fictional original"))
            self.assertEqual(result["declared_bytes"], len(b"fictional original") + 17)
            self.assertTrue(result["size_mismatch"])
            self.assertIn("tamaño declarado", result["warning"])
            self.assertEqual(Path(result["path"]).read_bytes(), b"fictional original")
        finally:
            readonly.close()

    def test_corrupt_blob_is_rejected_even_when_declared_size_matches(self):
        source, blob = self.make_source()
        path = self.store.blob_path(blob["$blob"])
        path.write_bytes(b"corrupt fixture")
        with self.assertRaises(BrainError) as caught:
            self.memory.original(source["entity"])
        self.assertEqual(caught.exception.code, "integrity_error")


if __name__ == "__main__":
    unittest.main()
