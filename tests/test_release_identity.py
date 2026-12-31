"""Second Brain 5.4.0 candidate identity and stable manifest boundary."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReleaseIdentity(unittest.TestCase):
    def test_version_is_consistent_everywhere(self):
        from second_brain import __version__
        self.assertEqual(__version__, "5.4.0")
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('name = "second-brain"', pyproject)
        self.assertIn('version = "5.4.0"', pyproject)
        build = (ROOT / "scripts/build-macos.sh").read_text(encoding="utf-8")
        self.assertIn("com.secondbrain.setup", build)
        self.assertIn('VERSION="5.4.0"', build)
        self.assertIn('<string>$VERSION</string>', build)
        self.assertIn('Second-Brain-$VERSION.dmg', build)
        self.assertIn("AppIcon.icns", build)
        self.assertTrue((ROOT / "macos/AppIcon.icns").is_file())

    def test_candidate_metadata_does_not_change_stable_install_default(self):
        import json
        manifest = json.loads((ROOT / "distribution/manifest-template.json").read_text(encoding="utf-8"))
        catalog = json.loads((ROOT / "distribution/versions.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["default_version"], "5.3.0")
        self.assertEqual(manifest["release_candidate"]["version"], "5.4.0")
        self.assertFalse(manifest["release_candidate"]["available"])
        self.assertEqual(catalog["versions"][0]["version"], "5.4.0")
        self.assertEqual(catalog["versions"][0]["status"], "candidate")

    def test_user_facing_texts_do_not_name_the_old_product(self):
        for name in ["second_brain/setup.py", "macos/Onboarding.swift"]:
            text = (ROOT / name).read_text(encoding="utf-8")
            strings = re.findall(r'"([^"\n]*)"', text)
            offenders = [s for s in strings if re.search(r"\bNext\b|alpha", s) and "OAuth" not in s]
            self.assertEqual(offenders, [], name)


if __name__ == "__main__":
    unittest.main()
