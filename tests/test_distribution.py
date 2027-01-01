import importlib.util
import json
import tempfile
import unittest
import zipfile
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('release_distribution', ROOT/'scripts/build-distribution.py')
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


class DistributionTests(unittest.TestCase):
    def archive(self, root, version='5.4.1', bad_hash=False):
        archive = root/'source.zip'
        data = b'public fixture'
        source = {'version': version, 'commit': 'a'*40, 'files': {'file.txt': '0'*64 if bad_hash else hashlib.sha256(data).hexdigest()}}
        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr('source/SOURCE.json', json.dumps(source)); z.writestr('source/file.txt', data)
        return archive

    def test_release_resources_are_pinned_and_hashed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); archive = self.archive(root); output = root/'output'
            result = module.build(archive, output, 'owner/product')
            self.assertEqual(result['manifest_url'], 'https://github.com/owner/product/releases/download/5.4.1/manifest.json')
            for key, url in {'entry': result['entry'], **result['resources']}.items():
                self.assertTrue(url.startswith('https://github.com/owner/product/releases/download/5.4.1/'))
                self.assertEqual(hashlib.sha256((output/url.rsplit('/',1)[1]).read_bytes()).hexdigest(),result['resource_sha256'][key])
            self.assertEqual(result['packages'][0]['sha256'], hashlib.sha256(archive.read_bytes()).hexdigest())
            historical = result['packages'][1]
            self.assertEqual(historical['version'], '5.4.0')
            self.assertEqual(historical['archive'], 'https://github.com/icarrillomartos/second-brain/releases/download/5.4.0/second-brain-5.4.0-fuente.zip')
            self.assertEqual(historical['bytes'], 334963)
            self.assertEqual(historical['sha256'], '5f23e52b8635ce8f7b08c4bd44fa05b150cd2cda671a729ca85fc17a4ac26491')
            self.assertEqual(historical['commit'], '46be4aedd1530f68611eea32cf96c0fa287d68d3')
            historical = result['packages'][2]
            self.assertEqual(historical['version'], '5.3.0')
            self.assertEqual(historical['archive'], 'https://github.com/icarrillomartos/second-brain/releases/download/5.3.0/second-brain-5.3.0-fuente.zip')
            self.assertEqual(historical['bytes'], 274918)
            self.assertEqual(historical['sha256'], '05589ed9e61d7002b80bcfaa408f9a18beec187122712409f69ffc643e055813')
            self.assertEqual(historical['commit'], 'bb61383f17172dac9a358a84280e4e183ca0d796')

    def test_corrupt_source_and_unreviewed_version_are_rejected(self):
        for kwargs in ({'bad_hash':True}, {'version':'9.0.0'}, {'version':'5.4.0-rc.1'}):
            with self.subTest(kwargs=kwargs), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                with self.assertRaises(ValueError):
                    module.build(self.archive(root, **kwargs), root/'output', 'owner/product')
                self.assertFalse((root/'output/manifest.json').exists())
