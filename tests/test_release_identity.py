"""Second Brain 5.4.1 patch identity and stable-release boundary."""
import re
import unittest
import json
import contextlib
import io
import runpy
import sys
import hashlib
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class ReleaseIdentity(unittest.TestCase):
    def test_version_is_consistent_everywhere(self):
        from second_brain import __version__
        self.assertEqual(__version__, "5.4.1")
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('name = "second-brain"', pyproject)
        self.assertIn('version = "5.4.1"', pyproject)
        build = (ROOT / "scripts/build-macos.sh").read_text(encoding="utf-8")
        self.assertIn("com.secondbrain.setup", build)
        self.assertIn('VERSION="5.4.1"', build)
        self.assertIn('<string>$VERSION</string>', build)
        self.assertIn('Second-Brain-$VERSION.dmg', build)
        self.assertIn("AppIcon.icns", build)
        self.assertTrue((ROOT / "macos/AppIcon.icns").is_file())

    def test_stable_install_default_and_open_acceptance_are_distinct(self):
        import json
        manifest = json.loads((ROOT / "distribution/manifest-template.json").read_text(encoding="utf-8"))
        catalog = json.loads((ROOT / "distribution/versions.json").read_text(encoding="utf-8"))
        from second_brain.release_evidence import runtime_fingerprint
        self.assertEqual(manifest["default_version"], "5.4.1")
        self.assertEqual(manifest["publication_status"]["version"], "5.4.1")
        self.assertTrue(manifest["publication_status"]["publication_authorized"])
        self.assertFalse(manifest["publication_status"]["technical_acceptance_passed"])
        self.assertEqual(manifest["packages"][0]["version"], "5.4.1")
        self.assertTrue(manifest["packages"][0]["recommended"])
        self.assertEqual(manifest["packages"][0]["validation"]["local_suite"],
                         {"tests": 435, "passed": 431, "failures": 0, "errors": 0, "skipped": 4,
                          "evidence": "https://github.com/icarrillomartos/second-brain/blob/main/docs/evidence/next541/tests-summary.json"})
        self.assertEqual(manifest["packages"][0]["validation"]["runtime_sha256"], runtime_fingerprint(ROOT)[0])
        self.assertEqual(manifest["packages"][0]["validation"]["quality_comparison"]["status"],
                         "not_retested_for_5.4.1")
        self.assertEqual(manifest["packages"][0]["validation"]["soak_48h"]["status"], "not_started_on_5.4.1")
        self.assertEqual(manifest["packages"][1]["version"], "5.4.0")
        self.assertFalse(manifest["packages"][1]["recommended"])
        self.assertEqual(manifest["packages"][1]["commit"], "46be4aedd1530f68611eea32cf96c0fa287d68d3")
        self.assertEqual(manifest["packages"][1]["bytes"], 334963)
        self.assertEqual(manifest["packages"][1]["sha256"],
                         "5f23e52b8635ce8f7b08c4bd44fa05b150cd2cda671a729ca85fc17a4ac26491")
        self.assertEqual(manifest["packages"][1]["archive"],
                         "https://github.com/icarrillomartos/second-brain/releases/download/5.4.0/second-brain-5.4.0-fuente.zip")
        historical_54 = manifest["packages"][1]["validation"]
        self.assertEqual(historical_54["runtime_sha256"], "d6232e1b327c5ef83bda827d15ae1540aba8bf9539a5386b67f39608aae24d50")
        self.assertEqual(historical_54["local_suite"]["tests"], 420)
        historical = manifest["packages"][1]["historical_validation"]
        self.assertEqual(historical["runtime_sha256"], "8692d1a161b879fe65c03f699f6b55b56f019ec2cee32979b1a3772ccc7e07af")
        self.assertEqual(historical["status"], "automated_checks_passed_with_open_acceptance_conditions")
        self.assertEqual(historical["local_suite"], {"tests": 410, "skipped": 0})
        self.assertEqual(manifest["packages"][2]["version"], "5.3.0")
        update = next(item for item in manifest["lifecycle"]["update_paths"]
                      if item["from"] == "5.3.0" and item["to"] == "5.4.0")
        self.assertFalse(update["automatic_upgrade_verified"])
        self.assertEqual(catalog["versions"][0]["version"], "5.4.1")
        self.assertEqual(catalog["versions"][0]["status"], "stable")
        self.assertEqual(catalog["versions"][1]["version"], "5.4.0")
        self.assertEqual(catalog["versions"][1]["status"], "stable")
        update_541 = next(item for item in manifest["lifecycle"]["update_paths"]
                          if item["from"] == "5.4.0" and item["to"] == "5.4.1")
        self.assertFalse(update_541["automatic_upgrade_verified"])

    def test_user_facing_texts_do_not_name_the_old_product(self):
        for name in ["second_brain/setup.py", "macos/Onboarding.swift"]:
            text = (ROOT / name).read_text(encoding="utf-8")
            strings = re.findall(r'"([^"\n]*)"', text)
            offenders = [s for s in strings if re.search(r"\bNext\b|alpha", s) and "OAuth" not in s]
            self.assertEqual(offenders, [], name)

    def test_release_checker_uses_utf8_when_default_text_codec_is_cp1252(self):
        original_read_text = Path.read_text

        with tempfile.TemporaryDirectory(prefix="sb-release-checker-utf8-") as temp:
            root = Path(temp)
            (root / "scripts").mkdir()
            (root / "second_brain").mkdir()
            (root / "docs/requirements").mkdir(parents=True)
            (root / "docs/evidence/official-release").mkdir(parents=True)
            (root / "docs/evidence/next541").mkdir(parents=True)
            (root / "tests/fixtures").mkdir(parents=True)
            (root / "scripts/check-release.py").write_bytes((ROOT / "scripts/check-release.py").read_bytes())
            (root / "second_brain/release_evidence.py").write_bytes((ROOT / "second_brain/release_evidence.py").read_bytes())
            (root / "pyproject.toml").write_text('[project]\nname="second-brain"\nversion="5.4.1"\n', encoding="utf-8")

            quote = "quiero tenerlo todo listo para hacer una simulación de cómo va a ser en realidad"
            question_scope = "Instalador en un Mac real y limpio, recorrido con una persona, dos Mac físicos y ensayo en vivo de la conducta del agente en Claude Code y Codex"
            citation = root / "docs/evidence/fixture-citation.txt"
            citation.write_text("Cita española: " + quote + "\n", encoding="utf-8")
            (root / "docs/evidence/gui.json").write_text('{"historical":true}\n', encoding="utf-8")
            (root / "docs/evidence/current.json").write_text('{"fixture":true}\n', encoding="utf-8")
            (root / "docs/evidence/source-manifest.json").write_text(json.dumps({
                "files": {"docs/evidence/fixture-citation.txt": hashlib.sha256(citation.read_bytes()).hexdigest()}
            }, ensure_ascii=False) + "\n", encoding="utf-8")

            cases = root / "tests/fixtures/semantic_cases.json"
            holdout = root / "tests/fixtures/semantic_holdout.json"
            cases.write_text('{"fixture":"cases"}\n', encoding="utf-8")
            holdout.write_text('{"fixture":"holdout"}\n', encoding="utf-8")
            benchmark = {
                "summary": [
                    {"split": "independent", "type": "paraphrase", "strategy": "lexical", "recall_at_10": 0.1},
                    {"split": "independent", "type": "paraphrase", "strategy": "hybrid", "recall_at_10": 0.3},
                    {"split": "heldout", "type": "exact", "strategy": "hybrid", "mrr": 1},
                ],
                "fixture_sha256": hashlib.sha256(cases.read_bytes()).hexdigest(),
                "holdout_sha256": hashlib.sha256(holdout.read_bytes()).hexdigest(),
            }
            (root / "docs/evidence/official-release/semantic-5.3.json").write_text(json.dumps(benchmark) + "\n", encoding="utf-8")

            ids = ([f"SB-{i:02d}" for i in range(1, 27)] + [f"DOC-{i:02d}" for i in range(1, 8)]
                   + [f"SEM-{i:02d}" for i in range(1, 6)] + [f"AG-{i:02d}" for i in range(1, 6)]
                   + [f"P53-{i:02d}" for i in range(1, 6)])
            evidence = ["docs/evidence/current.json"]
            requirements = []
            for identity in ids:
                row = {"id": identity, "status": "verified", "evidence": evidence,
                       "revision": "fixture-checkpoint", "environment": "synthetic release-gate test"}
                if identity == "SB-02":
                    row["status"] = "deferred_to_user"
                if identity == "AG-05":
                    row["historical_acceptance"] = {"candidate": "5.2.0", "profile": "gui_installer_5.2",
                        "status": "implemented_unverified", "revision": "fixture", "environment": "fixture",
                        "observed": "historical GUI path", "remaining": "not exercised",
                        "evidence": ["docs/evidence/gui.json"]}
                    row["current_acceptance"] = {"profile": "url_agent_mcp_5.3", "status": "verified",
                        "evidence": evidence, "revision": "fixture-checkpoint", "environment": "synthetic release-gate test"}
                requirements.append(row)
            status = {
                "checkpoint": "fixture-checkpoint",
                "requirements": requirements,
                "user_deferrals": [{"quote": quote, "question_scope": question_scope,
                    "requirements_with_deferred_portion": ["SB-02"]}],
            }
            status_path = root / "docs/requirements/status.json"
            status_path.write_text(json.dumps(status, ensure_ascii=False) + "\n", encoding="utf-8")
            original_status_bytes = status_path.read_bytes()

            from second_brain.release_evidence import runtime_fingerprint, check_next54, DECISIONS
            fingerprint = runtime_fingerprint(root)[0]
            (root / "docs/requirements/next541-status.json").write_text(json.dumps({
                "candidate": "5.4.1", "runtime_sha256": fingerprint,
                "requirements": [{"id": identity, "status": "pending"} for identity in DECISIONS],
                "soak": {"status": "not_started"},
            }) + "\n", encoding="utf-8")
            open_conditions = check_next54(root, "docs/requirements/next541-status.json")["problems"]

            prior_status = root / "docs/requirements/next54-status.json"
            prior_status.write_text('{"candidate":"5.4.0","historical":true}\n', encoding="utf-8")
            prior_authorization = root / "docs/evidence/next54/publication-authorization-5.4.json"
            prior_authorization.parent.mkdir(parents=True)
            prior_authorization.write_text('{"version":"5.4.0","historical":true}\n', encoding="utf-8")
            tests_evidence = root / "docs/evidence/next541/tests-summary.json"
            tests_evidence.write_text(json.dumps({"version": "5.4.1", "runtime_sha256": fingerprint,
                "suite": {"command": "python -m unittest", "tests": 1, "failures": 0, "errors": 0, "skipped": 0}}) + "\n", encoding="utf-8")
            status_bytes = (root / "docs/requirements/next541-status.json").read_bytes()
            authorization = {
                "schema": 1, "version": "5.4.1", "runtime_sha256": fingerprint,
                "acceptance_status_sha256": hashlib.sha256(status_bytes).hexdigest(),
                "prior_5_4_0_status_sha256": hashlib.sha256(prior_status.read_bytes()).hexdigest(),
                "prior_5_4_0_authorization_sha256": hashlib.sha256(prior_authorization.read_bytes()).hexdigest(),
                "current_test_evidence": {"path": "docs/evidence/next541/tests-summary.json",
                    "sha256": hashlib.sha256(tests_evidence.read_bytes()).hexdigest()},
                "publication_authorized": True, "technical_acceptance_passed": False,
                "authorization": {"kind": "owner_explicit_patch_publication_instruction", "date": "2027-01-01",
                    "instruction_sha256": "0" * 64, "scope": "Synthetic fixture for CP1252 regression only."},
                "allowed_open_conditions": open_conditions,
            }
            auth_path = root / "docs/evidence/next541/publication-authorization-5.4.1.json"
            auth_path.write_text(json.dumps(authorization) + "\n", encoding="utf-8")
            auth_digest = hashlib.sha256(auth_path.read_bytes()).hexdigest()
            auth_source = (ROOT / "scripts/release_authorization.py").read_text(encoding="utf-8")
            auth_source = re.sub(r'(?m)^AUTHORIZATION_541_RECORD_SHA256 = "[0-9a-f]{64}"$',
                                 'AUTHORIZATION_541_RECORD_SHA256 = "' + auth_digest + '"', auth_source)
            (root / "scripts/release_authorization.py").write_text(auth_source, encoding="utf-8")

            def run_gate(alter_quote=False):
                status_path.write_bytes(original_status_bytes)
                if alter_quote:
                    altered = dict(status)
                    altered["user_deferrals"] = [dict(status["user_deferrals"][0],
                        quote=quote.replace("todo", "todoX", 1))]
                    status_path.write_text(json.dumps(altered, ensure_ascii=False) + "\n", encoding="utf-8")
                output = io.StringIO()
                original_path = sys.path[:]
                prior_release_module = sys.modules.get("release_authorization")
                sys.modules.pop("release_authorization", None)
                sys.path.insert(0, str(root / "scripts"))
                try:
                    with patch.object(Path, "read_text", lambda path, encoding=None, errors=None:
                            original_read_text(path, encoding=encoding or "cp1252", errors=errors)), contextlib.redirect_stdout(output):
                        try:
                            runpy.run_path(str(root / "scripts/check-release.py"), run_name="__main__")
                        except SystemExit as exc:
                            exit_code = exc.code
                        else:
                            exit_code = 0
                finally:
                    sys.path[:] = original_path
                    if prior_release_module is None:
                        sys.modules.pop("release_authorization", None)
                    else:
                        sys.modules["release_authorization"] = prior_release_module
                return exit_code, json.loads(output.getvalue())

            exit_code, result = run_gate()
            self.assertEqual(exit_code, 0, result)
            self.assertTrue(result["release_allowed"])
            self.assertFalse(result["technical_acceptance_passed"])
            altered_exit, altered = run_gate(alter_quote=True)
            self.assertEqual(altered_exit, 1)
            self.assertFalse(altered["release_allowed"])
            self.assertTrue(any("Unexpected 5.4.1 release blocker" in problem for problem in altered["problems"]))

            citation.write_text(citation.read_text(encoding="utf-8") + "altered\n", encoding="utf-8")
            integrity_exit, integrity = run_gate()
            self.assertEqual(integrity_exit, 1)
            self.assertFalse(integrity["release_allowed"])
            self.assertTrue(integrity["publication_authorized"])
            self.assertTrue(any("La evidencia corresponde a otro contenido" in problem for problem in integrity["problems"]))
if __name__ == "__main__":
    unittest.main()
