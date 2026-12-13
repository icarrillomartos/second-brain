"""Refresh exact source/evidence bytes without changing acceptance decisions.

Run separately on the working product and the sanitized publication snapshot:
redacted evidence has different bytes. No network, runtime, old status updater or
release is invoked. --write binds current row revisions and writes the manifest;
historical AG-05 and deferred rows remain untouched. Decisions require review.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

PREFIXES = ('second_brain/', 'installer/', 'macos/', 'scripts/', 'tests/', '.github/', 'docs/')
ROOT_FILES = {'AGENTS.md', 'README.md', 'pyproject.toml', 'THIRD_PARTY_NOTICES.md', 'INSTALAR-ANTIGRAVITY.md', 'LICENSE', 'LICENSE.md', '.gitattributes', '.gitignore'}
EXCLUDED = {'docs/requirements/status.json', 'docs/evidence/source-manifest.json', 'docs/evidence/public-snapshot.json'}


def selected_files(root):
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode('utf-8').split('\0')
    names = {name for name in tracked if name in ROOT_FILES or name.startswith(PREFIXES)}
    # Deliberately include reviewed evidence not yet committed during preparation.
    evidence = root/'docs/evidence/official-release'
    if evidence.is_dir():
        names |= {p.relative_to(root).as_posix() for p in evidence.rglob('*')
                  if p.is_file() and p.suffix in {'.json', '.md'}}
    names.add('scripts/refresh-release-checkpoint.py')
    return sorted(name for name in names if name and name not in EXCLUDED
                  and not (name.startswith('docs/evidence/') and Path(name).name.startswith('release-gate') and name.endswith('.json'))
                  and (root/name).is_file())


def refresh(root, write=False):
    status_path = root/'docs/requirements/status.json'
    status = json.loads(status_path.read_text(encoding='utf-8'))
    before = json.loads(json.dumps(status))
    files = {name: hashlib.sha256((root/name).read_bytes()).hexdigest() for name in selected_files(root)}
    # Same hash rule as prior checkpoints: a sorted JSON hash map, UTF-8 bytes.
    checkpoint = hashlib.sha256(json.dumps(files, sort_keys=True).encode('utf-8')).hexdigest()
    for row in status['requirements']:
        if row.get('status') == 'deferred_to_user':
            continue
        if row['id'] == 'AG-05':
            row['current_acceptance']['revision'] = checkpoint
        else:
            row['revision'] = checkpoint
    status['checkpoint'] = checkpoint
    status['checkpoint_scope'] = ('SHA-256 of the current file bytes listed in docs/evidence/source-manifest.json; '
        'the checkpoint is SHA-256(json.dumps(files, sort_keys=True).encode("utf-8")). '
        'Revision bindings do not redate historical observations or convert pending/deferred tests. '
        'See docs/evidence/official-release/checkpoint-methodology-5.3.md. '
        'Regenerate independently after publication-snapshot redaction; working and sanitized bytes can differ.')
    assert [r for r in before['requirements'] if r.get('status') == 'deferred_to_user'] == [r for r in status['requirements'] if r.get('status') == 'deferred_to_user']
    old_ag = next(r for r in before['requirements'] if r['id'] == 'AG-05')
    new_ag = next(r for r in status['requirements'] if r['id'] == 'AG-05')
    assert {k:v for k,v in old_ag.items() if k != 'current_acceptance'} == {k:v for k,v in new_ag.items() if k != 'current_acceptance'}
    assert [(r['id'],r['status']) for r in before['requirements']] == [(r['id'],r['status']) for r in status['requirements']]
    if write:
        status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        (root/'docs/evidence/source-manifest.json').write_text(json.dumps({'checkpoint': checkpoint, 'files': files}, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return {'checkpoint': checkpoint, 'files': len(files), 'written': write,
            'acceptance_decisions_unchanged': True, 'deferred_rows_unchanged': True,
            'historical_AG05_unchanged': True, 'publication_snapshot_requires_its_own_refresh': True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    print(json.dumps(refresh(args.root.resolve(), args.write), ensure_ascii=False, indent=2))
