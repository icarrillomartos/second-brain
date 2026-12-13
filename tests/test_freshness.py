import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from second_brain.api import Brain
from second_brain.store import Store, BrainError
from second_brain.sync import restore


class FreshnessTest(unittest.TestCase):
    def test_new_task_checks_remote_even_in_a_long_lived_server(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Store.create(root/"a").close()
            a = Brain(root/"a")
            try:
                a.onboard("Ana", "Escribir", "Quiero escribir")
                a.sync.configure("folder", str(root/"remote"), "Sincronizar datos de prueba")
                a.context()
                restore(root/"b", "folder", str(root/"remote"), "Recuperar datos de prueba")
                b = Brain(root/"b")
                try:
                    b.memory.capture(title="Nuevo dato decisivo", author="Ana", role="user", scope=["test"], text="Cambio de postura sobre motivación")
                    self.assertTrue(b.sync.run()["verified"])
                finally:
                    b.store.close()
                current = a.context(query="decisivo")
                self.assertTrue(current["freshness"]["verified"])
                self.assertEqual(len(current["candidates"]["cards"]), 1)
                self.assertEqual(current["profile"]["name"], "Ana")
            finally:
                a.store.close()

    def test_busy_initial_sync_does_not_silently_read_stale_context(self):
        with tempfile.TemporaryDirectory() as temp:
            Store.create(Path(temp)/"instance").close()
            brain = Brain(Path(temp)/"instance")
            try:
                with patch.object(brain.sync, "run", return_value={"status": "worker_active", "verified": False}):
                    self.assertFalse(brain.context()["ready"])
                    with self.assertRaises(BrainError):
                        brain.call("memory", "search", {"queries": ["motivación"]})
            finally:
                brain.store.close()
