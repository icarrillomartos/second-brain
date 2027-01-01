import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts import release_authorization
from scripts.release_authorization import evaluate_541_publication


class ReleaseAuthorization541Tests(unittest.TestCase):
    def setUp(self):
        original_digest = release_authorization.AUTHORIZATION_541_RECORD_SHA256
        self.addCleanup(setattr, release_authorization, "AUTHORIZATION_541_RECORD_SHA256", original_digest)
        self.temp = tempfile.TemporaryDirectory(prefix="sb-release-541-")
        self.root = Path(self.temp.name)
        self.fingerprint = "a" * 64
        self.open = ["R17: pending 5.4 acceptance", "48-hour real observation has not passed on this implementation"]
        (self.root / "docs/requirements").mkdir(parents=True)
        historical = self.root / "docs/requirements/next54-status.json"
        historical.write_text('{"candidate":"5.4.0","runtime_sha256":"old"}\n', encoding="utf-8")
        self.prior_hash = hashlib.sha256(historical.read_bytes()).hexdigest()
        prior_auth = self.root / release_authorization.AUTHORIZATION_PATH
        prior_auth.parent.mkdir(parents=True, exist_ok=True)
        prior_auth.write_text('{"version":"5.4.0","historical":true}\n', encoding="utf-8")
        self.prior_auth_hash = hashlib.sha256(prior_auth.read_bytes()).hexdigest()

        self.evidence = self.root / "docs/evidence/next541/tests-summary.json"
        self.evidence.parent.mkdir(parents=True)
        self.report = {
            "schema": 1,
            "version": "5.4.1",
            "runtime_sha256": self.fingerprint,
            "suite": {"command": "python -m unittest discover -s tests -v", "tests": 428,
                      "failures": 0, "errors": 0, "skipped": 5},
        }
        self.write_report()
        reference = {"path": "docs/evidence/next541/tests-summary.json",
                     "sha256": hashlib.sha256(self.evidence.read_bytes()).hexdigest()}
        self.status = self.root / "docs/requirements/next541-status.json"
        self.status.write_text(json.dumps({
            "candidate": "5.4.1", "runtime_sha256": self.fingerprint,
            "requirements": [{"id": "R2", "status": "incomplete", "evidence": [reference]}],
            "R17": {"status": "failed"},
        }) + "\n", encoding="utf-8")
        self.open_snapshot = hashlib.sha256(self.status.read_bytes()).hexdigest()
        self.record = {
            "schema": 1,
            "version": "5.4.1",
            "runtime_sha256": self.fingerprint,
            "acceptance_status_sha256": self.open_snapshot,
            "prior_5_4_0_status_sha256": self.prior_hash,
            "prior_5_4_0_authorization_sha256": self.prior_auth_hash,
            "current_test_evidence": {"path": "docs/evidence/next541/tests-summary.json", "sha256": reference["sha256"]},
            "publication_authorized": True,
            "technical_acceptance_passed": False,
            "authorization": {
                "kind": "owner_explicit_patch_publication_instruction",
                "date": "2027-01-01",
                "instruction_sha256": "b" * 64,
                "scope": "Publish the reviewed Second Brain 5.4.1 patch only; preserve named acceptance gaps.",
            },
            "allowed_open_conditions": list(self.open),
        }
        self.record_path = self.root / release_authorization.AUTHORIZATION_541_PATH
        self.record_path.parent.mkdir(parents=True, exist_ok=True)
        self.save_and_pin()

    def tearDown(self):
        self.temp.cleanup()

    def write_report(self):
        self.evidence.write_text(json.dumps(self.report) + "\n", encoding="utf-8")

    def save_and_pin(self):
        self.record_path.write_text(json.dumps(self.record) + "\n", encoding="utf-8")
        release_authorization.AUTHORIZATION_541_RECORD_SHA256 = hashlib.sha256(self.record_path.read_bytes()).hexdigest()

    def result(self, version="5.4.1", fingerprint=None, conditions=None):
        return evaluate_541_publication(self.root, version, fingerprint or self.fingerprint,
                                        self.open if conditions is None else conditions)

    def test_exact_patch_record_allows_only_named_open_conditions(self):
        result = self.result()
        self.assertTrue(result["authorized"], result)
        self.assertFalse(result["technical_acceptance_passed"])
        self.assertEqual(result["open_conditions"], sorted(self.open))

    def test_authorization_is_exactly_versioned_and_fingerprint_bound(self):
        self.assertFalse(self.result(version="5.4.0")["authorized"])
        self.assertFalse(self.result(version="5.4.2")["authorized"])
        self.assertFalse(self.result(fingerprint="c" * 64)["authorized"])

    def test_mutated_record_or_open_list_fails_its_pin(self):
        self.record["authorization"]["scope"] = "Publish any future patch"
        self.record_path.write_text(json.dumps(self.record) + "\n", encoding="utf-8")
        self.assertFalse(self.result()["authorized"])

    def test_unexpected_release_blocker_is_not_absorbed(self):
        result = self.result(conditions=self.open + ["unit tests failed"])
        self.assertFalse(result["authorized"])
        self.assertTrue(any("Unexpected 5.4.1 release blocker" in item for item in result["problems"]))

    def test_stale_or_changed_test_evidence_is_denied(self):
        self.report["runtime_sha256"] = "c" * 64
        self.write_report()
        self.assertFalse(self.result()["authorized"])
        self.assertTrue(any("current test evidence" in item for item in self.result()["problems"]))

    def test_test_failure_is_hard_even_if_record_is_reanchored(self):
        self.report["suite"]["failures"] = 1
        self.write_report()
        reference_sha = hashlib.sha256(self.evidence.read_bytes()).hexdigest()
        self.record["current_test_evidence"]["sha256"] = reference_sha
        self.record["allowed_open_conditions"] = list(self.open)
        status_data = json.loads(self.status.read_text(encoding="utf-8"))
        status_data["requirements"][0]["evidence"][0]["sha256"] = reference_sha
        self.status.write_text(json.dumps(status_data) + "\n", encoding="utf-8")
        self.record["acceptance_status_sha256"] = hashlib.sha256(self.status.read_bytes()).hexdigest()
        self.save_and_pin()
        result = self.result()
        self.assertFalse(result["authorized"])
        self.assertTrue(any("full-suite evidence does not show a clean run" in item for item in result["problems"]))

    def test_missing_or_changed_status_and_evidence_are_denied(self):
        self.status.write_text('{"candidate":"5.4.1"}\n', encoding="utf-8")
        self.assertFalse(self.result()["authorized"])
        self.assertTrue(any("acceptance snapshot hash mismatch" in item for item in self.result()["problems"]))


if __name__ == "__main__":
    unittest.main()
