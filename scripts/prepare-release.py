"""Prepare assets for a new stable tag; never overwrite an existing release."""
import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--tag', required=True)
parser.add_argument('--repository', required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
version = re.search(r'(?m)^version = "([^"]+)"', (root/'pyproject.toml').read_text()).group(1)
if args.tag != version or not re.fullmatch(r'\d+\.\d+\.\d+', version):
    raise SystemExit('Tag must equal the stable package version')
catalog = json.loads((root/'distribution/versions.json').read_text())
if not any(v['version'] == version and v['status'] == 'stable' for v in catalog['versions']):
    raise SystemExit('Missing stable version in the version catalog')
if not (root/'distribution/release-notes.md').read_text().startswith('# Second Brain '+version+'\n'):
    raise SystemExit('Update the release notes for this version')
args.output.mkdir(parents=True,exist_ok=True)
archive = args.output/f'second-brain-{version}-fuente.zip'
subprocess.run(['python',str(root/'scripts/build-source-package.py'),'--output',str(archive)],check=True)
spec = importlib.util.spec_from_file_location('distribution', root/'scripts/build-distribution.py')
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
module.build(archive,args.output,args.repository)
(args.output/'versions.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2)+'\n')
lines = [hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name for p in sorted(args.output.iterdir()) if p.is_file()]
(args.output/'SHA256SUMS.txt').write_text('\n'.join(lines)+'\n')
