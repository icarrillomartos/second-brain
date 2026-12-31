import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts import release_authorization
from scripts.release_authorization import AUTHORIZATION_PATH, evaluate_54_publication


class ReleaseAuthorizationTests(unittest.TestCase):
    def setUp(self):
        original_digest = release_authorization.AUTHORIZATION_RECORD_SHA256
        self.addCleanup(setattr, release_authorization, "AUTHORIZATION_RECORD_SHA256", original_digest)
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        status = self.root / "docs/requirements/next54-status.json"
        status.parent.mkdir(parents=True)
        evidence = self.root / "docs/evidence/r17.json"
        evidence.parent.mkdir(parents=True)
        evidence.write_text('{"status":"failed"}\n', encoding="utf-8")
        reference = {"path": "docs/evidence/r17.json", "sha256": hashlib.sha256(evidence.read_bytes()).hexdigest()}
        status.write_text(json.dumps({"status": "failed and partial", "requirements": [
            {"id": "R17", "evidence": [reference]}
        ]}) + "\n", encoding="utf-8")
        self.fingerprint = "a" * 64
        self.open = ["R17: pending 5.4 acceptance", "48-hour real observation has not passed"]
        self.record = {
            "schema": 1,
            "version": "5.4.0",
            "runtime_sha256": self.fingerprint,
            "acceptance_status_sha256": hashlib.sha256(status.read_bytes()).hexdigest(),
            "publication_authorized": True,
            "technical_acceptance_passed": False,
            "authorization": {
                "kind": "owner_explicit_publication_instruction",
                "date": "2026-12-31",
                "instruction_sha256": "b" * 64,
                "scope": "Publish stable Second Brain 5.4.0 only, with named open acceptance conditions retained.",
            },
            "allowed_open_conditions": list(self.open),
        }
        self.record_digest = None

    def tearDown(self):
        self.temp.cleanup()

    def save(self):
        path = self.root / AUTHORIZATION_PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.record), encoding="utf-8")
        if self.record_digest is None:
            release_authorization.AUTHORIZATION_RECORD_SHA256 = hashlib.sha256(path.read_bytes()).hexdigest()
            self.record_digest = release_authorization.AUTHORIZATION_RECORD_SHA256

    def test_exact_authorization_keeps_open_conditions_open(self):
        self.save()
        result = evaluate_54_publication(self.root, "5.4.0", self.fingerprint, self.open)
        self.assertTrue(result["authorized"])
        self.assertEqual(result["open_conditions"], sorted(self.open))

    def test_missing_or_changed_decision_is_denied(self):
        result = evaluate_54_publication(self.root, "5.4.0", self.fingerprint, self.open)
        self.assertFalse(result["authorized"])
        self.save()
        self.record["publication_authorized"] = False
        self.save()
        self.assertFalse(evaluate_54_publication(
            self.root, "5.4.0", self.fingerprint, self.open)["authorized"])

    def test_instruction_and_scope_mutations_are_denied_by_record_anchor(self):
        self.save()
        for field, value in (("instruction_sha256", "c" * 64), ("scope", "another release"),
                             ("date", "2026-12-30")):
            with self.subTest(field=field):
                self.record["authorization"][field] = value
                self.save()
                result = evaluate_54_publication(self.root, "5.4.0", self.fingerprint, self.open)
                self.assertFalse(result["authorized"])
                self.assertIn("5.4 publication authorization record hash mismatch", result["problems"])
                self.record["authorization"][field] = {
                    "instruction_sha256": "b" * 64,
                    "scope": "Publish stable Second Brain 5.4.0 only, with named open acceptance conditions retained.",
                    "date": "2026-12-31",
                }[field]

    def test_open_condition_list_mutation_is_denied_by_record_anchor(self):
        self.save()
        self.record["allowed_open_conditions"].append("new unexpected failure")
        self.save()
        result = evaluate_54_publication(self.root, "5.4.0", self.fingerprint, self.open)
        self.assertFalse(result["authorized"])
        self.assertIn("5.4 publication authorization record hash mismatch", result["problems"])

    def test_wrong_version_or_fingerprint_is_denied(self):
        self.save()
        self.assertFalse(evaluate_54_publication(
            self.root, "5.4.1", self.fingerprint, self.open)["authorized"])
        self.assertFalse(evaluate_54_publication(
            self.root, "5.4.0", "c" * 64, self.open)["authorized"])

    def test_new_blocker_is_not_absorbed_by_authorization(self):
        self.save()
        result = evaluate_54_publication(
            self.root, "5.4.0", self.fingerprint, self.open + ["unit tests failed"])
        self.assertFalse(result["authorized"])
        self.assertTrue(any("Unexpected release blocker" in item for item in result["problems"]))

    def test_changed_acceptance_snapshot_is_denied(self):
        self.save()
        status = self.root / "docs/requirements/next54-status.json"
        status.write_text('{"status":"changed"}\n', encoding="utf-8")
        result = evaluate_54_publication(self.root, "5.4.0", self.fingerprint, self.open)
        self.assertFalse(result["authorized"])
        self.assertIn("Publication authorization acceptance snapshot mismatch", result["problems"])

    def test_broken_referenced_evidence_is_denied_even_when_status_is_unchanged(self):
        self.save()
        evidence = self.root / "docs/evidence/r17.json"
        evidence.write_text('{"status":"changed"}\n', encoding="utf-8")
        result = evaluate_54_publication(self.root, "5.4.0", self.fingerprint, self.open)
        self.assertFalse(result["authorized"])
        self.assertTrue(any("5.4 acceptance evidence is missing or changed" in item
                            for item in result["problems"]))


if __name__ == "__main__":
    unittest.main()
