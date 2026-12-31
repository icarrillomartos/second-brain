import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from second_brain.coordinator import SyncCoordinator
from second_brain.store import Store
from second_brain.sync import Sync


class CoordinatorDenials(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "fixture"
        self.store = Store.create(self.root)
        self.addCleanup(self.store.close)
        Sync(self.store).configure("folder", str(Path(self.temp.name) / "remote"), "fictional fixture")
        self.coordinator = SyncCoordinator(self.root)
        self.addCleanup(self.coordinator.close)

    def test_denial_also_stops_automatic_requests_queued_before_it(self):
        queued = self.coordinator.request("begin")
        priority = self.coordinator.request("explicit_sync", priority=True, retry_blocked=True)
        with patch.object(Sync, "run", return_value={"status": "pending", "error": "permission denied"}) as attempt, \
             patch("second_brain.coordinator.NORMAL_BATCH_SECONDS", 0), \
             patch("second_brain.coordinator.BACKOFF_BASE_SECONDS", 0):
            self.coordinator.start()
            self.assertEqual(self.coordinator.wait(priority["request_id"], 3)["status"], "blocked")
            time.sleep(1.2)
            self.assertEqual(attempt.call_count, 1)
            state = json.loads(self.coordinator.state_path.read_text())
            automatic = next(row for row in state["requests"] if row["id"] == queued["request_id"])
            self.assertEqual(automatic["status"], "queued")
            self.assertIn("blocked", state)

    def test_explicit_handoff_retry_requeues_same_failed_request_but_completed_retry_is_inert(self):
        handoff = self.coordinator.prepare_handoff(request_id="same-cut")
        request_id = handoff["request"]["request_id"]
        self.coordinator._set_request(request_id, "blocked", {"error": "permission denied"})
        self.coordinator._set_blocked("permission denied")
        retried = self.coordinator.prepare_handoff(request_id="same-cut")
        self.assertEqual(retried["manifest_sha256"], handoff["manifest_sha256"])
        state = json.loads(self.coordinator.state_path.read_text())
        self.assertNotIn("blocked", state)
        self.assertEqual(state["requests"][0]["status"], "queued")
        self.coordinator._set_request(request_id, "complete", {"verified": True})
        before = len(self.store.all("observation"))
        self.coordinator.prepare_handoff(request_id="same-cut")
        self.assertEqual(len(self.store.all("observation")), before)
        self.assertEqual(json.loads(self.coordinator.state_path.read_text())["requests"][0]["status"], "complete")


if __name__ == "__main__":
    unittest.main()
