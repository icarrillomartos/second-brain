"""Migration evidence must retain totals without leaking per-folder names."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class EvidenceRedactionTests(unittest.TestCase):
    def test_numeric_folder_breakdown_does_not_disclose_private_names(self):
        private_folder = '/Users/fictional/Proyecto Reservado'
        private_note = 'clientes/Cuenta Confidencial/reunion.md'
        safe_counts = {
            'notes': 3,
            'notes_by_kind': {'source': 2, 'knowledge': 1},
            'not_migrated_total': {'files': 3, 'bytes': 73},
        }
        evidence = {
            'product': 'Second Brain', 'dry_run': True,
            'from': private_folder, 'destination': private_folder+'/copy',
            'summary': {'notes': 3, 'sources': 2},
            'source_counts': {
                **safe_counts,
                'not_migrated': {
                    private_folder: {'files': 2, 'bytes': 42},
                    private_note: {'files': 1, 'bytes': 31},
                },
            },
        }
        with tempfile.TemporaryDirectory(prefix='sb-redact-evidence-') as temp:
            path = Path(temp)/'migration.json'
            path.write_text(json.dumps(evidence, ensure_ascii=False), encoding='utf-8')
            result = subprocess.run([sys.executable, ROOT/'scripts/redact-evidence.py', path],
                                    text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            redacted_text = path.read_text(encoding='utf-8')
            redacted = json.loads(redacted_text)
        self.assertNotIn(private_folder, redacted_text)
        self.assertNotIn(private_note, redacted_text)
        self.assertNotIn('not_migrated', redacted['source_counts'])
        self.assertEqual(redacted['source_counts'], safe_counts)
        self.assertEqual(redacted['summary'], evidence['summary'])
        self.assertTrue(redacted['dry_run'])


if __name__ == '__main__':
    unittest.main()
