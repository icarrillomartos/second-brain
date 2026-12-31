import importlib.util
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from second_brain.migrate import split_frontmatter

spec = importlib.util.spec_from_file_location('url_bootstrap', Path(__file__).resolve().parents[1]/'installer/bootstrap.py')
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)


class PortableInstallerTests(unittest.TestCase):
    def test_version_defaults_to_manifest_and_explicit_version_wins(self):
        manifest = {'default_version': '5.4.0-rc.1', 'packages': [{'version': '5.3.0'}, {'version': '5.4.0-rc.1'}]}
        self.assertEqual(bootstrap.manifest_version(manifest), '5.4.0-rc.1')
        self.assertEqual(bootstrap.manifest_version(manifest, '5.3.0'), '5.3.0')
        with self.assertRaisesRegex(ValueError, 'default_version'):
            bootstrap.manifest_version({'packages': []})

    def test_windows_unsafe_archive_paths_are_rejected_on_every_platform(self):
        for name in ('../escape', 'C:/escape', 'source/file:stream', 'source/NUL.txt', 'source/COM1', 'source/trailing.', 'source/trailing '):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                blob = io.BytesIO()
                with zipfile.ZipFile(blob,'w') as archive:
                    archive.writestr(name,'unsafe')
                with self.assertRaises(ValueError):
                    bootstrap.unpack(blob.getvalue(),Path(temp)/'unpack')
                self.assertFalse((Path(temp)/'unpack').exists())

    def test_case_colliding_archive_is_rejected(self):
        blob = io.BytesIO()
        with zipfile.ZipFile(blob,'w') as archive:
            archive.writestr('Source/a.py','one'); archive.writestr('source/A.py','two')
        with tempfile.TemporaryDirectory() as temp, self.assertRaises(ValueError):
            bootstrap.unpack(blob.getvalue(),Path(temp)/'unpack')

    def test_windows_frontmatter_is_parsed_without_changing_original_bytes(self):
        original = b'---\r\nid: test\r\nkind: knowledge\r\n---\r\nContenido\r\n'
        header,body = split_frontmatter(original.decode())
        self.assertIn('id: test',header)
        self.assertEqual(body,'Contenido\n')
        self.assertIn(b'\r\n',original)
