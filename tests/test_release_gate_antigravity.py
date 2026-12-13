"""The 5.2 release gate adds Antigravity evidence without changing the 5.1 gate."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SOURCE_ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT = "candidate-checkpoint"
BASE_REQUIREMENTS = ({"SB-%02d" % i for i in range(1, 27)}
                     | {"DOC-%02d" % i for i in range(1, 8)}
                     | {"SEM-%02d" % i for i in range(1, 6)})
AG_REQUIREMENTS = {"AG-%02d" % i for i in range(1, 6)}
PORTABLE_REQUIREMENTS = {"P53-%02d" % i for i in range(1, 6)}


class AntigravityReleaseGateTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-release-gate-")
        self.root = Path(self.temp.name)
        (self.root / "scripts").mkdir()
        (self.root / "docs/requirements").mkdir(parents=True)
        (self.root / "docs/evidence/semantic").mkdir(parents=True)
        (self.root / "docs/evidence/antigravity").mkdir(parents=True)
        (self.root / "tests/fixtures").mkdir(parents=True)
        shutil.copy2(SOURCE_ROOT / "scripts/check-release.py", self.root / "scripts/check-release.py")
        (self.root / "docs/evidence/source-manifest.json").write_text(json.dumps({"files": {}}))
        self._write_semantic_evidence()

    def tearDown(self):
        self.temp.cleanup()

    def _write_semantic_evidence(self):
        cases = b"[]\n"
        holdout = b"[]\n"
        (self.root / "tests/fixtures/semantic_cases.json").write_bytes(cases)
        (self.root / "tests/fixtures/semantic_holdout.json").write_bytes(holdout)
        summary = [
            {"split": "independent", "type": "paraphrase", "strategy": "lexical", "recall_at_10": .1},
            {"split": "independent", "type": "paraphrase", "strategy": "hybrid", "recall_at_10": .3},
            {"split": "heldout", "type": "exact", "strategy": "hybrid", "mrr": 1},
        ]
        benchmark = {"summary": summary,
                     "fixture_sha256": hashlib.sha256(cases).hexdigest(),
                     "holdout_sha256": hashlib.sha256(holdout).hexdigest()}
        (self.root / "docs/evidence/semantic/minilm.json").write_text(json.dumps(benchmark))

    def _write_status(self, version, include_antigravity=False, changes=None):
        (self.root / "pyproject.toml").write_text('[project]\nname = "second-brain"\nversion = "%s"\n' % version)
        shared_evidence = "docs/evidence/antigravity/validation.md"
        (self.root / shared_evidence).write_text("Fixture evidence reviewed for this candidate.\n")
        requirements = set(BASE_REQUIREMENTS)
        if include_antigravity:
            requirements |= AG_REQUIREMENTS
        rows = []
        for requirement in sorted(requirements):
            row = {"id": requirement, "status": "verified", "evidence": [shared_evidence],
                   "revision": CHECKPOINT, "environment": "fixture environment"}
            if changes and requirement in changes:
                row.update(changes[requirement])
            rows.append(row)
        status = {"schema": 1, "checkpoint": CHECKPOINT, "requirements": rows, "user_deferrals": []}
        (self.root / "docs/requirements/status.json").write_text(json.dumps(status))

    def _run_gate(self):
        result = subprocess.run([sys.executable, str(self.root / "scripts/check-release.py")],
                                text=True, capture_output=True, check=False)
        return result.returncode, json.loads(result.stdout)

    def test_51_keeps_the_existing_requirement_set(self):
        self._write_status("5.1.0", include_antigravity=False)
        code, result = self._run_gate()
        self.assertEqual(code, 0, result)
        self.assertTrue(result["release_allowed"])

    def test_52_rejects_missing_antigravity_rows(self):
        self._write_status("5.2.0", include_antigravity=False)
        code, result = self._run_gate()
        self.assertEqual(code, 1)
        self.assertFalse(result["release_allowed"])
        for requirement in sorted(AG_REQUIREMENTS):
            self.assertIn(requirement + ": missing", result["problems"])

    def test_52_rejects_stale_revision_or_missing_current_evidence(self):
        self._write_status("5.2.0", include_antigravity=True, changes={
            "AG-03": {"revision": "previous-checkpoint"},
            "AG-04": {"evidence": ["docs/evidence/antigravity/not-run.md"]},
        })
        code, result = self._run_gate()
        self.assertEqual(code, 1)
        self.assertIn("AG-03: revisión distinta del checkpoint", result["problems"])
        self.assertIn("AG-04: evidencia ausente docs/evidence/antigravity/not-run.md", result["problems"])

    def test_52_accepts_all_current_verified_antigravity_rows(self):
        self._write_status("5.2.0", include_antigravity=True)
        code, result = self._run_gate()
        self.assertEqual(code, 0, result)
        self.assertTrue(result["release_allowed"])

    def _extend_53(self, current_status="verified"):
        path = self.root / "docs/requirements/status.json"
        status = json.loads(path.read_text())
        evidence = "docs/evidence/antigravity/validation.md"
        benchmark = self.root / "docs/evidence/official-release/semantic-5.3.json"
        benchmark.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.root / "docs/evidence/semantic/minilm.json", benchmark)
        for requirement in sorted(PORTABLE_REQUIREMENTS):
            status["requirements"].append({"id": requirement, "status": "verified", "evidence": [evidence],
                "revision": CHECKPOINT, "environment": "synthetic gate fixture, not native evidence"})
        ag05 = next(row for row in status["requirements"] if row["id"] == "AG-05")
        ag05["status"] = "implemented_unverified"
        ag05["historical_acceptance"] = {"candidate": "5.2.0", "profile": "gui_installer_5.2", "status": "implemented_unverified", "evidence": [evidence],
            "revision": "historical-checkpoint", "environment": "historical synthetic fixture", "observed": "Historical GUI did not complete", "remaining": "Historical GUI trajectory unverified"}
        ag05["current_acceptance"] = {"profile": "url_agent_mcp_5.3", "status": current_status,
            "evidence": [evidence], "revision": CHECKPOINT, "environment": "synthetic gate fixture, not native evidence"}
        path.write_text(json.dumps(status))

    def test_53_requires_portable_contract_without_weakening_52(self):
        self._write_status("5.3.0", include_antigravity=True)
        code, result = self._run_gate()
        self.assertEqual(code, 1)
        for requirement in sorted(PORTABLE_REQUIREMENTS):
            self.assertIn(requirement + ": missing", result["problems"])
        self.assertTrue(any("AG-05:" in item for item in result["problems"]))

    def test_53_does_not_inherit_gui_verification_as_url_acceptance(self):
        self._write_status("5.3.0", include_antigravity=True)
        self._extend_53(current_status="implemented_unverified")
        code, result = self._run_gate()
        self.assertEqual(code, 1)
        self.assertIn("AG-05: implemented_unverified", result["problems"])

    def test_53_can_accept_current_url_evidence_without_rewriting_gui_history(self):
        self._write_status("5.3.0", include_antigravity=True)
        self._extend_53()
        code, result = self._run_gate()
        self.assertEqual(code, 0, result)
        status = json.loads((self.root / "docs/requirements/status.json").read_text())
        row = next(r for r in status["requirements"] if r["id"] == "AG-05")
        self.assertEqual(row["historical_acceptance"]["status"], "implemented_unverified")
        self.assertEqual(row["status"], "implemented_unverified")

    def test_53_rejects_stale_current_url_evidence(self):
        self._write_status("5.3.0", include_antigravity=True)
        self._extend_53()
        path = self.root / "docs/requirements/status.json"
        status = json.loads(path.read_text())
        next(r for r in status["requirements"] if r["id"] == "AG-05")["current_acceptance"]["revision"] = "old"
        path.write_text(json.dumps(status))
        code, result = self._run_gate()
        self.assertEqual(code, 1)
        self.assertIn("AG-05: revisión distinta del checkpoint", result["problems"])

    def test_53_requires_current_semantic_observation_instead_of_historical_file(self):
        self._write_status("5.3.0", include_antigravity=True)
        self._extend_53()
        (self.root / "docs/evidence/official-release/semantic-5.3.json").unlink()
        code, result = self._run_gate()
        self.assertEqual(code, 1)
        self.assertIn("Missing observed semantic benchmark", result["problems"])

    def test_53_rejects_rewritten_or_incomplete_gui_history(self):
        changes = [
            {"profile": "url_agent_mcp_5.3"}, {"status": "verified"}, {"remaining": ""},
            {"evidence": ["docs/evidence/missing-historical-gui.json"]},
        ]
        for change in changes:
            with self.subTest(change=change):
                self._write_status("5.3.0", include_antigravity=True)
                self._extend_53()
                path = self.root / "docs/requirements/status.json"
                status = json.loads(path.read_text())
                next(r for r in status["requirements"] if r["id"] == "AG-05")["historical_acceptance"].update(change)
                path.write_text(json.dumps(status))
                code, result = self._run_gate()
                self.assertEqual(code, 1, result)
                self.assertTrue(any("AG-05:" in item for item in result["problems"]), result)


if __name__ == "__main__":
    unittest.main()
