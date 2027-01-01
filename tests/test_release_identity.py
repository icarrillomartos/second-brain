"""Second Brain 5.4.1 patch identity and stable-release boundary."""
import re
import unittest
import json
import contextlib
import io
import runpy
import sys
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

        def run_gate(alter_quote=False):
            def cp1252_default(path, encoding=None, errors=None):
                text = original_read_text(path, encoding=encoding or "cp1252", errors=errors)
                if alter_quote and path == ROOT / "docs/requirements/status.json":
                    text = text.replace("quiero tenerlo todo listo para hacer una simulación de cómo va a ser en realidad",
                                        "quiero tenerlo todo listo para hacer una simulación de como va a ser en realidad", 1)
                return text

            output = io.StringIO()
            original_path = sys.path[:]
            sys.path.insert(0, str(ROOT / "scripts"))
            try:
                with patch.object(Path, "read_text", cp1252_default), contextlib.redirect_stdout(output):
                    try:
                        runpy.run_path(str(ROOT / "scripts/check-release.py"), run_name="__main__")
                    except SystemExit as exc:
                        exit_code = exc.code
                    else:
                        exit_code = 0
            finally:
                sys.path[:] = original_path
            return exit_code, json.loads(output.getvalue())

        exit_code, result = run_gate()
        self.assertEqual(exit_code, 0, result)
        self.assertTrue(result["release_allowed"])
        self.assertFalse(result["technical_acceptance_passed"])
        self.assertEqual(result["problems"], [])
        altered_exit, altered = run_gate(alter_quote=True)
        self.assertEqual(altered_exit, 1)
        self.assertFalse(altered["release_allowed"])
        self.assertFalse(altered["technical_acceptance_passed"])
        self.assertTrue(any("Unexpected 5.4.1 release blocker" in problem for problem in altered["problems"]))


if __name__ == "__main__":
    unittest.main()
