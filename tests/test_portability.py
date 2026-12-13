import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from second_brain.portability import lock_file
from second_brain.store import Store, atomic


class PortabilityTest(unittest.TestCase):
    def test_interprocess_contention_and_release_after_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'lock'
            code = ('from second_brain.portability import lock_file; import sys; '
                    'f=open(sys.argv[1], "a+b"); lock_file(f, blocking=False)')
            with path.open('a+b') as held:
                lock_file(held)
                child = subprocess.run([sys.executable, '-c', code, str(path)], capture_output=True, timeout=10)
                self.assertNotEqual(child.returncode, 0)
                self.assertIn(b'BlockingIOError', child.stderr)
            subprocess.run([sys.executable, '-c', code, str(path)], check=True, timeout=10)

    def test_concurrent_initialization_keeps_one_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'instancia con tildes á'
            command = [sys.executable, '-m', 'second_brain', '--root', str(root), 'init']
            children = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(4)]
            import json
            values = []
            outcomes = [(child, *child.communicate(timeout=30)) for child in children]
            for child, out, err in outcomes:
                self.assertEqual(child.returncode, 0, err)
                values.append(json.loads(out)['instance'])
            self.assertEqual(len(set(values)), 1)

    def test_atomic_replacement_and_unicode(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'árbol con espacios.txt'
            atomic(path, 'Primera versión'.encode())
            atomic(path, 'Segunda versión 🧠'.encode())
            self.assertEqual(path.read_text(encoding='utf-8'), 'Segunda versión 🧠')
            self.assertEqual(list(path.parent.glob('.pending-*')), [])
