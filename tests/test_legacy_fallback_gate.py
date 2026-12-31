"""Synthetic checker fixtures only; they are not release evidence."""
import hashlib
import json
import copy
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from second_brain.release_evidence import (
    DECISIONS, LEGACY_CHECKS, R17_MEASUREMENT_SUBCHECKS, check_next54,
    runtime_fingerprint, valid_legacy_fallback, _valid_post_step_cost,
)


class LegacyFallbackGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="sb-fallback-gate-fixture-")
        self.root = Path(self.tmp.name)
        (self.root / "second_brain").mkdir()
        (self.root / "second_brain/fixture.py").write_text("# synthetic gate fixture\n", encoding="utf-8")
        self.fingerprint = runtime_fingerprint(self.root)[0]
        self.generic_ref = self._write("evidence/generic.json", {"kind": "fixture", "status": "observed"})
        self.r17_report = {
            "status": "quality_noninferiority_not_met", "release_approved": False,
            "inferior_pairs54": 3, "paired_cases": [{"lost_vs53": ["fixture-loss"]}],
        }
        self.r17_ref = self._write("evidence/r17-failed.json", self.r17_report)
        self.method_ref = self._write("evidence/r17-method.json", {
            "kind": "r17_method_results_losses", "status": "documented",
            "runtime_sha256": self.fingerprint,
            "failed_report": {"path": self.r17_ref["path"], "sha256": self.r17_ref["sha256"]},
            "method": "synthetic method description", "results": {"paired": 12},
            "losses": [{"case": "synthetic", "lost": "fixture-loss"}],
        })
        self.cost_refs = []
        steps = []
        trial_id = "synthetic-trial"
        for call_id, phase, tokens in (("call-initial", "initial", 120), ("call-followup", "followup", 47)):
            observation_ref = self._write("evidence/" + call_id + ".json", {
                "kind": "provider_usage_observation", "status": "observed",
                "runtime_sha256": self.fingerprint, "trial_id": trial_id,
                "call_id": call_id, "phase": phase, "input_tokens": tokens,
            })
            self.cost_refs.append(observation_ref)
            steps.append({"trial_id": trial_id, "call_id": call_id, "phase": phase,
                          "basis": "provider_report", "input_tokens": tokens,
                          "evidence": [observation_ref]})
        self.cost_ref = self._write("evidence/r17-post-step-cost.json", {
            "kind": "r17_post_step_context_cost", "status": "observed",
            "runtime_sha256": self.fingerprint, "steps": steps,
        })
        fallback_ref = self._write("evidence/legacy-fallback.json", self._fallback_report())
        self.fallback_ref = fallback_ref
        self.scope_refs = {
            identity: self._write("evidence/" + identity + "-scope.json", {
                "kind": "scope_exclusion", "status": "excluded_as_approved",
                "requirement": identity, "implemented": False,
                "scope_basis": "Synthetic explicit exclusion fixture.",
            }) for identity in ("X5", "X6")
        }
        self.state = self._complete_synthetic_state()

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
        path.write_bytes(raw)
        return {"path": relative, "sha256": hashlib.sha256(raw).hexdigest(), "role": relative}

    def _fallback_report(self):
        checks = []
        for identity in sorted(LEGACY_CHECKS):
            evidence = [self.generic_ref]
            check = {"id": identity, "passed": True, "evidence": evidence}
            if identity == "r17_failed_experiment_preserved":
                check["evidence"] = [self.r17_ref]
            if identity == "r17_measurement_and_documentation_complete":
                check["evidence"] = [self.r17_ref, self.method_ref, self.cost_ref]
                check["subchecks"] = [
                    {"id": "method_results_and_losses_documented", "passed": True,
                     "evidence": [self.r17_ref, self.method_ref]},
                    {"id": "post_step_context_cost_observed", "passed": True,
                     "evidence": [self.cost_ref]},
                ]
            checks.append(check)
        return {
            "kind": "legacy_fallback", "status": "accepted_with_legacy_fallback",
            "runtime_sha256": self.fingerprint, "requirements": ["R1", "R5", "R17"],
            "substituted_condition": "optimization_activation_noninferiority",
            "non_waived_commitments": ["r17_method_results_losses", "r17_post_step_context_cost"],
            "r17_failed_report": {"path": self.r17_ref["path"], "sha256": self.r17_ref["sha256"]},
            "checks": checks,
        }

    def _complete_synthetic_state(self):
        evidence = self.generic_ref
        fallback = {
            "status": "accepted_with_legacy_fallback", "runtime_sha256": self.fingerprint,
            "requirements": ["R1", "R5", "R17"],
            "substituted_condition": "optimization_activation_noninferiority",
            "non_waived_commitments": ["r17_method_results_losses", "r17_post_step_context_cost"],
            "report": self.fallback_ref,
            "r17_failed_report": {"path": self.r17_ref["path"], "sha256": self.r17_ref["sha256"]},
        }
        requirements = []
        for identity in DECISIONS:
            if identity in {"R1", "R5"}:
                requirements.append({"id": identity, "status": "accepted_with_legacy_fallback",
                                     "evidence": [self.fallback_ref]})
            elif identity == "R17":
                requirements.append({"id": identity, "status": "failed", "evidence": [self.r17_ref],
                                     "acceptance": {"status": "accepted_with_legacy_fallback",
                                                    "evidence": [self.fallback_ref]}})
            elif identity in {"X5", "X6"}:
                requirements.append({"id": identity, "status": "excluded_as_approved",
                                     "evidence": [self.scope_refs[identity]]})
            else:
                requirements.append({"id": identity, "status": "verified", "evidence": [evidence]})

        gate_reports = {}
        for name in ("native_clients", "upgrade_restore", "platforms"):
            report_ref = self._write("evidence/" + name + ".json", {
                "kind": name, "status": "passed", "runtime_sha256": self.fingerprint,
                "checks": [{"passed": True, "evidence": [evidence]}],
            })
            gate_reports[name] = {"status": "passed", "runtime_sha256": self.fingerprint,
                                  "evidence": [report_ref | {"role": "report"}]}

        now = datetime.now(timezone.utc) - timedelta(days=3)
        start = now.isoformat()
        finish = (now + timedelta(hours=48)).isoformat()
        samples = []
        for cycle in range(1, 49):
            at = (now + timedelta(hours=cycle)).isoformat()
            samples.append({"cycle": cycle, "at": at, "observed_seconds": cycle * 3600,
                            "clients": 4, "pending": [0, 0]})
        sample_path = self.root / "evidence/soak-samples.jsonl"
        sample_path.parent.mkdir(parents=True, exist_ok=True)
        sample_raw = "".join(json.dumps(item) + "\n" for item in samples).encode("utf-8")
        sample_path.write_bytes(sample_raw)
        sample_ref = {"path": "evidence/soak-samples.jsonl", "sha256": hashlib.sha256(sample_raw).hexdigest(), "role": "samples"}
        soak_report = {"status": "passed", "runtime_sha256": self.fingerprint, "started_at": start,
                       "finished_at": finish, "observed_seconds": 172800, "samples": 48,
                       "failures": [], "restarts": 1}
        observation_ref = self._write("evidence/soak-observation.json", soak_report | {"kind": "observation"})
        soak = soak_report | {"evidence": [observation_ref | {"role": "observation"}, sample_ref]}
        return {
            "runtime_sha256": self.fingerprint,
            "requirements": requirements,
            "legacy_fallback": fallback,
            "soak": soak,
            "quality_comparison": {"status": "failed", "report": self.r17_ref["path"],
                                   "report_sha256": self.r17_ref["sha256"]},
            **gate_reports,
        }

    def _check(self):
        path = self.root / "docs/requirements/next54-status.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.state), encoding="utf-8")
        return check_next54(self.root)

    def _replace_fallback_report(self, report):
        ref = self._write(self.fallback_ref["path"], report)
        self.fallback_ref = ref
        self.state["legacy_fallback"]["report"] = ref
        for row in self.state["requirements"]:
            if row["id"] in {"R1", "R5"}:
                row["evidence"] = [ref]
            elif row["id"] == "R17":
                row["acceptance"]["evidence"] = [ref]

    def test_complete_synthetic_legacy_path_passes_without_rewriting_r17_failure(self):
        result = self._check()
        self.assertTrue(result["passed"], result["problems"])
        row = next(item for item in self.state["requirements"] if item["id"] == "R17")
        self.assertEqual(row["status"], "failed")
        self.assertEqual(self.state["quality_comparison"]["status"], "failed")

    def test_missing_check_is_rejected_even_when_all_hash_links_are_current(self):
        report_path = self.root / self.fallback_ref["path"]
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["checks"] = [item for item in report["checks"] if item["id"] != "cross_adapter_compatibility"]
        self._replace_fallback_report(report)
        self.assertFalse(self._check()["passed"])

    def test_duplicate_unknown_or_false_check_is_rejected(self):
        for mutation in ("duplicate", "unknown", "false"):
            with self.subTest(mutation=mutation):
                report = self._fallback_report()
                if mutation == "duplicate":
                    report["checks"][-1] = dict(report["checks"][0])
                elif mutation == "unknown":
                    report["checks"][0]["id"] = "invented_check"
                else:
                    report["checks"][0]["passed"] = False
                self._replace_fallback_report(report)
                self.assertFalse(self._check()["passed"])

    def test_old_fingerprint_is_rejected(self):
        self.state["legacy_fallback"]["runtime_sha256"] = "0" * 64
        self.assertFalse(self._check()["passed"])

    def test_changed_fallback_report_is_rejected_by_its_hash(self):
        report_path = self.root / self.fallback_ref["path"]
        report_path.write_text(report_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
        self.assertFalse(self._check()["passed"])

    def test_wrong_failed_r17_hash_is_rejected(self):
        self.state["legacy_fallback"]["r17_failed_report"]["sha256"] = "0" * 64
        self.assertFalse(self._check()["passed"])

    def _cost_entry(self, steps):
        checked_steps = []
        for index, step in enumerate(steps):
            observation_ref = self._write("evidence/cost-step-%d.json" % index, {
                "kind": "provider_usage_observation", "status": "observed",
                "runtime_sha256": self.fingerprint, "trial_id": step["trial_id"],
                "call_id": step["call_id"], "phase": step["phase"],
                "input_tokens": step["input_tokens"],
            })
            checked_steps.append({**step, "evidence": [observation_ref]})
        aggregate = self._write("evidence/cost-aggregate.json", {
            "kind": "r17_post_step_context_cost", "status": "observed",
            "runtime_sha256": self.fingerprint, "steps": checked_steps,
        })
        return {"evidence": [aggregate]}

    def test_post_step_cost_requires_linked_initial_and_later_observations(self):
        base = [
            {"trial_id": "same-trial", "call_id": "initial-call", "phase": "initial",
             "basis": "provider_report", "input_tokens": 120},
            {"trial_id": "same-trial", "call_id": "followup-call", "phase": "followup",
             "basis": "provider_report", "input_tokens": 47},
        ]
        root = self.root.resolve()
        self.assertTrue(_valid_post_step_cost(root, self._cost_entry(base), self.fingerprint))
        only_later = [dict(step, phase="followup") for step in base]
        self.assertFalse(_valid_post_step_cost(root, self._cost_entry(only_later), self.fingerprint))
        different_trials = [base[0], dict(base[1], trial_id="other-trial")]
        self.assertFalse(_valid_post_step_cost(root, self._cost_entry(different_trials), self.fingerprint))
        duplicate_calls = [base[0], dict(base[1], call_id=base[0]["call_id"], phase="followup")]
        self.assertFalse(_valid_post_step_cost(root, self._cost_entry(duplicate_calls), self.fingerprint))
        missing = self._cost_entry(base)
        aggregate_ref = missing["evidence"][0]
        aggregate_path = self.root / aggregate_ref["path"]
        aggregate = json.loads(aggregate_path.read_text(encoding="utf-8"))
        aggregate["steps"][1].pop("evidence")
        changed = self._write(aggregate_ref["path"], aggregate)
        self.assertFalse(_valid_post_step_cost(root, {"evidence": [changed]}, self.fingerprint))

        altered = self._cost_entry(base)
        altered_aggregate = json.loads((self.root / altered["evidence"][0]["path"]).read_text(encoding="utf-8"))
        observation_ref = altered_aggregate["steps"][0]["evidence"][0]
        observation_path = self.root / observation_ref["path"]
        observation_path.write_text(observation_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
        self.assertFalse(_valid_post_step_cost(root, altered, self.fingerprint))

    def test_acceptance_cannot_be_applied_to_another_requirement_and_remaining_gates_stay_and(self):
        result = self._check()
        self.assertTrue(result["passed"], result["problems"])
        row = next(item for item in self.state["requirements"] if item["id"] == "R2")
        row["status"] = "accepted_with_legacy_fallback"
        row["evidence"] = [self.fallback_ref]
        self.assertFalse(self._check()["passed"])

        self.state = self._complete_synthetic_state()
        self.state["native_clients"] = {"status": "incomplete"}
        result = self._check()
        self.assertFalse(result["passed"])
        self.assertTrue(any("native_clients" in problem for problem in result["problems"]))

    def test_scope_exclusions_are_limited_to_x5_and_x6(self):
        self.assertTrue(self._check()["passed"])
        row = next(item for item in self.state["requirements"] if item["id"] == "X4")
        row.update(status="excluded_as_approved", evidence=[self.scope_refs["X5"]])
        self.assertFalse(self._check()["passed"])

    def test_current_candidate_without_fallback_report_remains_blocked(self):
        from second_brain.release_evidence import valid_legacy_fallback
        state = json.loads((Path(__file__).resolve().parents[1] / "docs/requirements/next54-status.json").read_text(encoding="utf-8"))
        fingerprint = runtime_fingerprint(Path(__file__).resolve().parents[1])[0]
        self.assertFalse(valid_legacy_fallback(Path(__file__).resolve().parents[1], state, fingerprint))


if __name__ == "__main__":
    unittest.main()
