import tempfile
import unittest
from pathlib import Path

from second_brain.api import Brain
from second_brain.store import Store


class DiagnosticTest(unittest.TestCase):
    def test_diagnosis_after_another_connection_writes_uses_persisted_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "instance"
            first = Store.create(root)
            second = Store(root)
            try:
                second.put("note/test", "note", {"title": "Texto vigente", "body": "Contenido único", "topics": []})
                self.assertEqual(first.integrity(), "ok")
                self.assertEqual(first.db.execute("SELECT count(*) FROM search WHERE search MATCH 'único'").fetchone()[0], 1)
                self.assertEqual(second.integrity(), "ok")
            finally:
                first.close(); second.close()

    def test_fresh_diagnosis_still_detects_a_really_damaged_database(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "instance"
            Store.create(root).close()
            brain = Brain(root)
            try:
                brain.store.put("note/test", "note", {"title": "Original", "body": "Contenido", "topics": []})
                brain.store.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                # Only this disposable fixture: corrupt its header on disk while
                # an older connection remains open. No production repair/rebuild.
                with (root / "state.sqlite3").open("r+b") as file:
                    file.write(b"invalid database")
                self.assertNotEqual(brain.store.integrity(), "ok")
            finally:
                brain.store.close()


if __name__ == "__main__":
    unittest.main()
