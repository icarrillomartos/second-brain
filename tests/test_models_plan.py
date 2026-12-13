import tempfile
import unittest
from pathlib import Path

from second_brain.models import plan, usage, audit_usage
from second_brain.store import BrainError, Store


CATALOG = [{"id": "capaz", "available": True, "capabilities": ["code", "review"], "quality_rank": 3, "cost_per_unit": 10},
           {"id": "barato", "available": True, "capabilities": ["code"], "quality_rank": 1, "cost_per_unit": 1},
           {"id": "apagado", "available": False, "capabilities": ["code", "review"], "quality_rank": 5, "cost_per_unit": 0}]
TASKS = [{"id": "decidir", "role": "direction"}, {"id": "redactar", "role": "execution", "required": ["code"]},
         {"id": "fiscalizar", "role": "review", "required": ["review"]}, {"id": "indexar", "role": "mechanical"}]


class ModelPlanTest(unittest.TestCase):
    def test_direction_most_capable_execution_cheapest_capable_mechanical_without_model(self):
        result = plan(CATALOG, TASKS, client="claude")
        by_id = {t["id"]: t for t in result["tasks"]}
        self.assertEqual((by_id["decidir"]["model"], by_id["decidir"]["channel"]), ("capaz", "host_window"))
        self.assertEqual((by_id["redactar"]["model"], by_id["redactar"]["channel"]), ("barato", "subagent"))
        self.assertEqual((by_id["fiscalizar"]["model"], by_id["fiscalizar"]["channel"]), ("capaz", "subagent"))
        self.assertEqual((by_id["indexar"]["model"], by_id["indexar"]["channel"]), (None, "deterministic"))
        self.assertFalse(result["declaration"]["direction_and_execution_same_model"])
        self.assertTrue(result["declaration"]["independent_review_identity"])
        self.assertIsNone(result["observed"])

    def test_without_channel_the_plan_declares_same_model_instead_of_pretending(self):
        result = plan(CATALOG, TASKS, client="unknown-client", window_model="barato")
        self.assertEqual({t["channel"] for t in result["tasks"] if t["role"] != "mechanical"}, {"host_window"})
        self.assertEqual({t["model"] for t in result["tasks"] if t["role"] != "mechanical"}, {"barato"})  # the window's real model
        unobserved = plan(CATALOG, TASKS, client="unknown-client")
        self.assertIsNone([t for t in unobserved["tasks"] if t["role"] == "execution"][0]["model"])
        self.assertEqual([t for t in unobserved["tasks"] if t["role"] == "execution"][0]["basis"], "same_window_model_unobserved")
        self.assertTrue(result["declaration"]["direction_and_execution_same_model"])
        self.assertTrue(result["declaration"]["same_model_review"])
        self.assertFalse(result["declaration"]["independent_review_identity"])
        self.assertEqual(result["declaration"]["channels"], [])

    def test_codex_offers_native_executor_and_capability_gaps_block(self):
        result = plan(CATALOG, [{"id": "r", "role": "execution"}], client="codex")
        self.assertEqual(result["declaration"]["channels"], ["subagent", "native_cli"])
        self.assertEqual(result["tasks"][0]["channel"], "subagent")  # native executor only when authorized
        self.assertEqual(plan(CATALOG, [{"id": "r", "role": "execution"}], client="codex", native_authorized=True)["tasks"][0]["channel"], "native_cli")
        with self.assertRaises(BrainError):
            plan(CATALOG, [{"id": "r", "role": "review", "required": ["vision"]}], client="codex")
        with self.assertRaises(BrainError):
            plan(CATALOG, [{"id": "r", "role": "pensar"}], client="codex")

    def test_usage_records_channel_and_audit_reports_same_model_flags(self):
        with tempfile.TemporaryDirectory(prefix="sb-plan-") as temp:
            store = Store.create(Path(temp) / "instance")
            try:
                usage(store, call_id="c1", job="job/x", phase="direction", model="capaz", input_tokens=10, output_tokens=2, channel="host_window")
                usage(store, call_id="c2", job="job/x", phase="execution", model="barato", input_tokens=50, output_tokens=20, channel="subagent")
                usage(store, call_id="c3", job="job/x", phase="review", model="capaz", channel="subagent", basis="unknown")
                with self.assertRaises(BrainError):
                    usage(store, call_id="c4", job="job/x", phase="review", model="capaz", channel="telepatia")
                report = audit_usage(store, "job/x")
                self.assertFalse(report["models"]["direction_and_execution_same_model"])
                self.assertTrue(report["models"]["same_model_review"])
                self.assertEqual(report["models"]["channels"], ["host_window", "subagent"])
                # Without a registered direction step nothing is claimed; a window step is the window's model.
                usage(store, call_id="d1", job="job/y", phase="execution", model="barato", channel="subagent")
                self.assertIsNone(audit_usage(store, "job/y")["models"]["direction_and_execution_same_model"])
                usage(store, call_id="d2", job="job/z", phase="execution", model="x", channel="host_window")
                self.assertTrue(audit_usage(store, "job/z")["models"]["direction_and_execution_same_model"])
            finally:
                store.close()



class PlanThroughBrainTest(unittest.TestCase):
    def test_plan_route_declares_reviewer_identity_for_the_gatekeeper(self):
        from second_brain.api import Brain
        with tempfile.TemporaryDirectory(prefix="sb-plan-brain-") as temp:
            root = Path(temp) / "instance"
            Store.create(root).close()
            brain = Brain(root)
            try:
                brain.call("context", "begin", {"model": "capaz"})
                result = brain.call("usage", "plan", {"catalog": CATALOG, "tasks": TASKS, "client": "claude"})
                self.assertEqual(brain.session["review_choices"], [True])
                self.assertEqual(result["tasks"][1]["channel"], "subagent")
                self.assertEqual((result["tasks"][0]["model"], result["tasks"][0]["basis"]), ("capaz", "observed_window_model"))
                self.assertEqual(brain.plan_declaration["client"], "claude")
                with self.assertRaises(BrainError):
                    brain.call("usage", "plan", {"catalog": CATALOG, "tasks": [{"id": "x", "role": "pensar"}]})
                with self.assertRaises(BrainError):
                    brain.call("usage", "record", {"call_id": "c", "job": "job/x", "phase": "review", "model": "capaz", "channel": "telepatia"})
            finally:
                brain.store.close()


if __name__ == "__main__":
    unittest.main()
