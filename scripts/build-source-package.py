"""Export only committed source for the agent URL installer, without personal data."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

repo = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output', required=True)
args = parser.parse_args()
commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
def committed(name):
    return subprocess.check_output(['git', 'show', commit + ':' + name], cwd=repo)
version = re.search(rb'(?m)^version = "([^"]+)"', committed('pyproject.toml')).group(1).decode()
files = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', commit, '--', 'second_brain'], cwd=repo, text=True).splitlines()
files = [name for name in files if name.endswith('.py')]
files += ['pyproject.toml', 'macos/extract.swift', 'README.md', 'THIRD_PARTY_NOTICES.md', 'docs/windows.md', 'docs/mejoras-memoria.md', 'docs/antigravity.md', 'INSTALAR-ANTIGRAVITY.md']
# Keep the 5.4 candidate's user-facing guides together when present in the
# committed source. Older source snapshots continue to package without them.
candidate_docs = (
    'README.en.md', 'docs/README.md', 'docs/next54-install.md',
    'docs/next54-readonly.md', 'docs/next54-sync.md', 'docs/next54-work.md',
)
for name in candidate_docs:
    if subprocess.run(['git', 'cat-file', '-e', commit+':'+name], cwd=repo,
                      stderr=subprocess.DEVNULL).returncode == 0:
        files.append(name)
# The notices document links the full license tree and its version inventory.
# Package committed notice bytes, not whatever happens to be in the build tree.
notices = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', commit, '--', 'docs/licenses'], cwd=repo, text=True).splitlines()
if 'docs/licenses/inventory.json' not in notices:
    raise SystemExit('Missing committed third-party license inventory; package not generated')
inventory = json.loads(committed('docs/licenses/inventory.json'))
missing_notices = [name for item in inventory for name in item.get('notices', []) if name not in notices]
if missing_notices:
    raise SystemExit('Missing committed third-party notices: ' + ', '.join(missing_notices))
files += notices
# Preserve the repository license when one is present in the committed tree.
for name in ('LICENSE', 'LICENSE.md'):
    if subprocess.run(['git', 'cat-file', '-e', commit+':'+name], cwd=repo, stderr=subprocess.DEVNULL).returncode == 0:
        files.append(name)
output = Path(args.output).resolve()
output.parent.mkdir(parents=True, exist_ok=True)
prefix = 'second-brain-' + version + '/'
manifest = {'version': version, 'commit': commit, 'files': {}}
with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
    def write(name, data):
        item = zipfile.ZipInfo(prefix+name, date_time=(2026,1,1,0,0,0))
        item.external_attr = 0o100644 << 16
        item.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(item,data)
    for name in sorted(set(files)):
        data = committed(name)
        manifest['files'][name] = hashlib.sha256(data).hexdigest()
        write(name,data)
    write('SOURCE.json',(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode())
print(json.dumps({'version':version,'commit':commit,'archive':str(output),'bytes':output.stat().st_size,'sha256':hashlib.sha256(output.read_bytes()).hexdigest()},indent=2))
