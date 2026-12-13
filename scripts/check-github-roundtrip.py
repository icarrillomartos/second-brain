"""Explicit private GitHub transport acceptance across Mac/Windows CI stages.

Only fictional data and a new dedicated data branch are permitted. Originals
travel as a private Actions artifact, NOT as Dropbox or Git event objects.
Tokens stay in the process environment and are never saved in config/reports.
"""
import argparse
import base64
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from second_brain import __version__
from second_brain.api import Brain
from second_brain.store import Store
from second_brain.sync import restore, git

AUTHORIZATION = 'Authorized private disposable fictional cross-platform release audit; not personal data or product repository'
TEXT = 'Fixture de transporte: el sobre es turquesa y su código es SB-5312.\n'


def authorize(repository):
    assert re.fullmatch(r'[A-Za-z0-9_.-]+/second-brain-sync-test-[A-Za-z0-9_.-]+', repository), 'Use a new dedicated second-brain-sync-test-* repository'
    token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    for key in ('GIT_TRACE', 'GIT_TRACE_CURL', 'GIT_CURL_VERBOSE'):
        os.environ.pop(key, None)
    if token:
        request = urllib.request.Request('https://api.github.com/repos/'+repository, headers={'Authorization': 'Bearer '+token, 'Accept': 'application/vnd.github+json'})
        with urllib.request.urlopen(request, timeout=30) as response:
            info = json.load(response)
        # Git uses this ephemeral header in child processes. It is not written to disk.
        os.environ['GIT_CONFIG_COUNT'] = '1'
        os.environ['GIT_CONFIG_KEY_0'] = 'http.https://github.com/.extraheader'
        os.environ['GIT_CONFIG_VALUE_0'] = 'AUTHORIZATION: basic '+base64.b64encode(('x-access-token:'+token).encode()).decode()
    else:
        info = json.loads(subprocess.check_output(['gh', 'api', 'repos/'+repository], text=True))
    assert info['private'] is True and info['full_name'] == repository, 'Private fixture repository must be verified before writing'
    return 'https://github.com/'+repository+'.git'


def step(args):
    assert args.authorization.strip(), 'Explicit test authorization is required'
    assert re.fullmatch(r'audit-[A-Za-z0-9_-]+', args.branch), 'Use a new isolated audit-* data branch'
    assert not args.root.exists(), 'A new disposable instance root is required'
    remote = authorize(args.repository)
    args.exchange.mkdir(parents=True, exist_ok=True)
    vault = args.exchange/'vault'
    metadata_path = args.exchange/'fixture.json'
    if args.phase == 'seed':
        refs = subprocess.check_output(['git', 'ls-remote', '--heads', remote, 'refs/heads/'+args.branch], text=True)
        assert not refs.strip(), 'The dedicated test data branch must not already exist'
        Store.create(args.root, vault).close()
        brain = Brain(args.root)
        metadata = {'repository': args.repository, 'branch': args.branch}
    else:
        metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
        assert metadata['repository'] == args.repository and metadata['branch'] == args.branch
        recovered = restore(args.root, 'git', remote, AUTHORIZATION, args.branch, vault=vault)
        assert recovered['complete'], recovered
        brain = Brain(args.root)
    try:
        opening = brain.context()
        assert opening['ready']
        if args.phase == 'seed':
            brain.onboard('Persona ficticia', 'Transporte entre runners', 'Estos datos son ficticios para aceptar el transporte Git.')
            source = brain.memory.capture(title='Sobre ficticio', author='Persona ficticia', role='user', scope=['fixture'], text=TEXT)
            note = brain.memory.note(title='Color vigente', body='El sobre es turquesa.', author='Persona ficticia', category='user_position', scope=['fixture'], provenance=[{'entity': source['entity'], 'revision': source['id'], 'location': 'text', 'access': 'full'}])
            reply = brain.call('work', 'respond', {'request_id': 'github-seed-reply', 'request': 'Conserva una respuesta de ensayo', 'objective': 'Respuesta ficticia', 'name': 'mac.md', 'text': 'Respuesta ficticia creada en Mac CI.', 'checks': [{'id': 'fixture', 'description': 'Literal conocido', 'passed': True, 'explanation': 'Solo ensayo de transporte'}], 'memory_summary': 'Sin aprendizaje transferible'})
            brain.sync.configure('git', remote, AUTHORIZATION, args.branch)
            metadata.update(instance=brain.store.config['instance'], seed_device=brain.store.config['device'], source=source['entity'], source_hash=hashlib.sha256(TEXT.encode()).hexdigest(), note=note['entity'], base_note_revision=note['id'], seed_receipts=[e['entity'] for e in brain.store.all('receipt')])
            checks = {'new_private_data_branch': True, 'seed_source_and_receipt': reply['complete']}
        else:
            assert brain.store.config['instance'] == metadata['instance'] and brain.store.config['device'] != metadata['seed_device']
            original = brain.memory.original(metadata['source'])
            assert original['sha256'] == metadata['source_hash']
            assert Path(original['path']).read_bytes() == TEXT.encode()
            assert set(metadata['seed_receipts']) <= {e['entity'] for e in brain.store.all('receipt')}
            checks = {'same_instance_distinct_device': True, 'original_hash_and_bytes': True, 'seed_receipt_preserved': True}
            if args.phase == 'windows':
                assert platform.system() == 'Windows', 'The Windows stage requires a real Windows runner'
                assert brain.store.get(metadata['note'])['id'] == metadata['base_note_revision']
                correction = brain.memory.capture(title='Corrección desde Windows', author='Persona ficticia', role='user', scope=['fixture'], text='Ahora el sobre es cobre; el código sigue siendo SB-5312.\n')
                note = brain.memory.note(title='Color vigente', body='El sobre es cobre.', author='Persona ficticia', category='user_position', scope=['fixture'], provenance=[{'entity': correction['entity'], 'revision': correction['id'], 'location': 'text', 'access': 'full'}], entity=metadata['note'], expected=metadata['base_note_revision'])
                brain.call('work', 'respond', {'request_id': 'github-windows-reply', 'request': 'Conserva la corrección ficticia', 'objective': 'Respuesta de Windows', 'name': 'windows.md', 'text': 'Windows conserva la corrección ficticia.', 'checks': [{'id': 'fixture', 'description': 'Literal conocido', 'passed': True, 'explanation': 'Solo ensayo de transporte'}], 'memory_summary': 'Sin aprendizaje transferible'})
                # Reject network access only for this process, without changing credentials or the remote.
                os.environ.update(GIT_CONFIG_COUNT='2', GIT_CONFIG_KEY_1='http.proxy', GIT_CONFIG_VALUE_1='http://127.0.0.1:9')
                try:
                    failure = brain.sync.run()
                    assert not failure['verified'] and failure['status'] == 'pending' and brain.sync.status()['pending_events'] > 0
                finally:
                    os.environ['GIT_CONFIG_COUNT'] = '1'
                    os.environ.pop('GIT_CONFIG_KEY_1', None)
                    os.environ.pop('GIT_CONFIG_VALUE_1', None)
                metadata.update(windows_device=brain.store.config['device'], current_note_revision=note['id'], correction=correction['entity'])
                checks['network_failure_is_pending_local_progress_kept'] = True
            else:
                assert platform.system() == 'Darwin', 'The final stage requires a real Mac runner'
                assert brain.store.config['device'] != metadata['windows_device']
                assert brain.store.get(metadata['note'])['id'] == metadata['current_note_revision']
                assert brain.store.get(metadata['note'])['payload']['body'] == 'El sobre es cobre.'
                assert {e['id'] for e in brain.store.history(metadata['note'])} == {metadata['base_note_revision'], metadata['current_note_revision']}
                assert {e['id'] for e in brain.store.export_events()} == set(metadata['events'])
                checks.update(windows_correction_seen_in_new_mac_instance=True, both_note_revisions_preserved=True, exact_event_set_roundtrip=True)
        outcome = brain.sync.run()
        assert outcome['verified'], outcome
        assert brain.store.integrity() == 'ok'
        remote_paths = git(brain.store.root/'.sync-cache', 'ls-tree', '-r', '--name-only', 'HEAD').splitlines()
        assert all(path == 'data/identity.json' or path.startswith('data/events/') for path in remote_paths)
        metadata['events'] = sorted(e['id'] for e in brain.store.export_events())
        metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        report = {'kind': 'private_github_mac_windows_mac_CI_roundtrip', 'phase': args.phase, 'passed': True, 'version': __version__, 'platform': platform.platform(), 'python': platform.python_version(), 'repository': args.repository, 'branch': args.branch, 'private_checked_before_write': True, 'transport': 'real_GitHub_HTTPS', 'originals_transport': 'private_Actions_artifact_not_Dropbox', 'remote_commit': outcome['commit_observed'], 'events': len(metadata['events']), 'receipts': len(brain.store.all('receipt')), 'checks': {**checks, 'remote_verified_after_retry': True, 'remote_only_identity_and_events': True, 'sqlite_integrity': 'ok'}, 'source_sha256': {str(p.relative_to(SOURCE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted([*SOURCE.glob('second_brain/*.py'), Path(__file__).resolve()])}, 'limits': ['Fictional data, dedicated private fixture repository, isolated data branch', 'Hosted CI runners, not two user physical devices', 'Originals transferred explicitly as private workflow artifacts, not Dropbox', 'No native chat, human onboarding, LLM answers, credential onboarding or subscription billing assessed']}
        (args.exchange/(args.phase+'-report.json')).write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        brain.store.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase', choices=['seed', 'windows', 'verify'], required=True)
    parser.add_argument('--repository', required=True)
    parser.add_argument('--branch', required=True)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--exchange', type=Path, required=True)
    parser.add_argument('--authorization', required=True)
    step(parser.parse_args())
