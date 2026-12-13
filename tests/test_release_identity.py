"""Second Brain 5.3.0 identity: version, package name, bundle and installer texts without the old names."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReleaseIdentity(unittest.TestCase):
    def test_version_is_consistent_everywhere(self):
        from second_brain import __version__
        self.assertEqual(__version__, "5.3.0")
        pyproject = (ROOT / "pyproject.toml").read_text()
        self.assertIn('name = "second-brain"', pyproject)
        self.assertIn('version = "5.3.0"', pyproject)
        build = (ROOT / "scripts/build-macos.sh").read_text()
        self.assertIn("com.secondbrain.setup", build)
        self.assertIn("<string>5.3.0</string>", build)
        self.assertIn("Second-Brain-5.3.0.dmg", build)
        self.assertIn("AppIcon.icns", build)
        self.assertTrue((ROOT / "macos/AppIcon.icns").is_file())

    def test_user_facing_texts_do_not_name_the_old_product(self):
        for name in ["second_brain/setup.py", "macos/Onboarding.swift"]:
            text = (ROOT / name).read_text()
            strings = re.findall(r'"([^"\n]*)"', text)
            offenders = [s for s in strings if re.search(r"\bNext\b|alpha", s) and "OAuth" not in s]
            self.assertEqual(offenders, [], name)


if __name__ == "__main__":
    unittest.main()
