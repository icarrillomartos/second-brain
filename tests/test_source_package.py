"""The URL ZIP must carry the committed notices/inventory and reproduce by hash."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

SOURCE = Path(__file__).resolve().parents[1]


class SourcePackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='sb-source-package-')
        self.root = Path(self.temp.name)
        files = {
            'pyproject.toml': '[project]\nname = "second-brain"\nversion = "5.3.0"\n',
            'second_brain/__init__.py': '__version__ = "5.3.0"\n',
            'macos/extract.swift': '// Fictional source fixture\n',
            'README.md': '# Fictional package fixture\n',
            'THIRD_PARTY_NOTICES.md': '[Inventory](docs/licenses/inventory.json) and [license](docs/licenses/sample-LICENSE).\n',
            'docs/windows.md': 'Windows fixture\n', 'docs/mejoras-memoria.md': 'Memory fixture\n',
            'docs/antigravity.md': 'Client fixture\n', 'INSTALAR-ANTIGRAVITY.md': 'Guide fixture\n',
            'docs/licenses/sample-LICENSE': 'Sample committed notice text.\n',
            'docs/licenses/nested/NOTICE.txt': 'Nested committed notice text.\n',
            'docs/licenses/inventory.json': json.dumps([{'name': 'fictional-dependency', 'version': '1.0', 'notices': ['docs/licenses/sample-LICENSE', 'docs/licenses/nested/NOTICE.txt']}]),
            'LICENSE': 'Fixture project license.\n',
            'README.en.md': '# Fictional English README.\n',
            'docs/README.md': 'Candidate docs index.\n',
            'docs/next54-install.md': 'Candidate install guide.\n',
            'docs/next54-readonly.md': 'Candidate read-only guide.\n',
            'docs/next54-sync.md': 'Candidate sync guide.\n',
            'docs/next54-work.md': 'Candidate work guide.\n',
        }
        for name, text in files.items():
            path = self.root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
        (self.root/'scripts').mkdir()
        shutil.copy2(SOURCE/'scripts/build-source-package.py', self.root/'scripts/build-source-package.py')
        self.git('init', '-b', 'main')
        self.git('config', 'user.name', 'Second Brain fixture')
        self.git('config', 'user.email', 'second-brain@localhost')
        self.git('add', '.')
        self.git('commit', '-m', 'Fictional package fixture')
        self.files = files

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, text=True).strip()

    def build(self, name):
        output = self.root/name
        result = subprocess.run([sys.executable, self.root/'scripts/build-source-package.py', '--output', output], cwd=self.root, capture_output=True, text=True)
        return output, result

    def test_complete_committed_notice_payload_hashes_and_reproducibility(self):
        # Dirty/untracked content must not leak into a committed release artifact.
        (self.root/'docs/licenses/sample-LICENSE').write_text('Uncommitted private draft', encoding='utf-8')
        (self.root/'docs/licenses/untracked.txt').write_text('Untracked private fixture', encoding='utf-8')
        first, result = self.build('first.zip')
        self.assertEqual(result.returncode, 0, result.stderr)
        second, repeat = self.build('second.zip')
        self.assertEqual(repeat.returncode, 0, repeat.stderr)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        metadata = json.loads(result.stdout)
        self.assertEqual(metadata['sha256'], hashlib.sha256(first.read_bytes()).hexdigest())
        prefix = 'second-brain-5.3.0/'
        with zipfile.ZipFile(first) as archive:
            manifest = json.loads(archive.read(prefix+'SOURCE.json'))
            self.assertEqual(manifest['commit'], self.git('rev-parse', 'HEAD'))
            self.assertEqual(set(manifest['files']), set(self.files))
            self.assertEqual(set(archive.namelist()), {prefix+name for name in self.files} | {prefix+'SOURCE.json'})
            for name, expected in self.files.items():
                content = archive.read(prefix+name)
                self.assertEqual(content, expected.encode('utf-8'), name)
                self.assertEqual(manifest['files'][name], hashlib.sha256(content).hexdigest(), name)
            inventory = json.loads(archive.read(prefix+'docs/licenses/inventory.json'))
            for item in inventory:
                for name in item['notices']:
                    self.assertIn(prefix+name, archive.namelist())

    def test_candidate_docs_are_optional_for_older_source_commits(self):
        optional = ('README.en.md', 'docs/README.md', 'docs/next54-install.md',
                    'docs/next54-readonly.md', 'docs/next54-sync.md', 'docs/next54-work.md')
        self.git('rm', *optional)
        self.git('commit', '-m', 'Fixture without optional candidate docs')
        output, result = self.build('older.zip')
        self.assertEqual(result.returncode, 0, result.stderr)
        with zipfile.ZipFile(output) as archive:
            names = set(archive.namelist())
            prefix = 'second-brain-5.3.0/'
            for name in optional:
                self.assertNotIn(prefix+name, names)

    def test_missing_inventory_notice_blocks_package_before_writing_zip(self):
        inventory = self.root/'docs/licenses/inventory.json'
        inventory.write_text(json.dumps([{'name': 'fixture', 'notices': ['docs/licenses/missing-LICENSE']}]), encoding='utf-8')
        self.git('add', str(inventory))
        self.git('commit', '-m', 'Inject missing notice fixture')
        output, result = self.build('invalid.zip')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Missing committed third-party notices', result.stderr)
        self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
