import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from second_brain.api import Brain
from second_brain.store import Store, BrainError
from second_brain.sync import restore
from second_brain.coordinator import SyncCoordinator


class FreshnessTest(unittest.TestCase):
    def test_new_task_checks_remote_even_in_a_long_lived_server(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            Store.create(root/"a").close()
            a = Brain(root/"a")
            coordinators = []
            try:
                a.onboard("Ana", "Escribir", "Quiero escribir")
                a.sync.configure("folder", str(root/"remote"), "Sincronizar datos de prueba")
                service_a = SyncCoordinator(a.store.root); service_a.start(); coordinators.append(service_a)
                request = service_a.request("fixture seed", priority=True)
                self.assertEqual(service_a.wait(request["request_id"], 5)["status"], "complete")
                a.context()
                restore(root/"b", "folder", str(root/"remote"), "Recuperar datos de prueba")
                b = Brain(root/"b")
                try:
                    b.memory.capture(title="Nuevo dato decisivo", author="Ana", role="user", scope=["test"], text="Cambio de postura sobre motivación")
                    service_b = SyncCoordinator(b.store.root); service_b.start(); coordinators.append(service_b)
                    request_b = service_b.request("fixture remote update", priority=True)
                    self.assertEqual(service_b.wait(request_b["request_id"], 5)["status"], "complete")
                finally:
                    b.store.close()
                refresh = service_a.request("fixture refresh", priority=True)
                self.assertEqual(service_a.wait(refresh["request_id"], 5)["status"], "complete")
                current = a.context(query="decisivo")
                self.assertTrue(current["freshness"]["verified"])
                self.assertEqual(len(current["candidates"]["cards"]), 1)
                self.assertEqual(current["profile"]["name"], "Ana")
            finally:
                for coordinator in coordinators:
                    coordinator.close()
                a.store.close()

    def test_busy_initial_sync_does_not_silently_read_stale_context(self):
        with tempfile.TemporaryDirectory() as temp:
            Store.create(Path(temp)/"instance").close()
            brain = Brain(Path(temp)/"instance")
            try:
                brain.sync.configure("folder", str(Path(temp) / "remote"), "Autorizado para el fixture")
                local = brain.context()
                self.assertTrue(local["ready"])
                self.assertTrue(local["local_ready"])
                strict = brain.context(require_fresh=True)
                self.assertFalse(strict["ready"])
                self.assertTrue(strict["local_ready"])
                self.assertIn("refresh_request", strict["freshness"])
                with self.assertRaises(BrainError):
                    brain.call("memory", "search", {"queries": ["motivación"]})
            finally:
                brain.store.close()
