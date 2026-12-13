"""Create a fictional 5.1 instance with the actual tagged code, then upgrade a copy.

Uses no private memory, credentials, native chats or downloads. The local model
is supplied explicitly. Preserves immutable events, originals, capability files,
identity, history and receipts; checks semantic re-preparation and fail-closed
work gates. This is a fixture upgrade, not a backup of the user's installation.
"""
import argparse
import hashlib
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

BASELINE_COMMIT = 'e2d618ed4fb7be58bd2b144156c07ce24985d92b'
BASELINE_ARCHIVE_SHA256 = '219589244279fdb7cf5ae062a6f6bc191f48c51aa910b622712a913f1dab56ba'
SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from second_brain import __version__
from second_brain.api import Brain
from second_brain.store import Store, BrainError, blob_ids, canonical

SEED = r'''
import json,sys
from pathlib import Path
from second_brain import __version__
from second_brain.api import Brain
from second_brain.store import Store, canonical
root,vault,model=map(Path,sys.argv[1:])
Store.create(root,vault).close()
b=Brain(root)
try:
 b.context(model='synthetic-fixture-not-a-host-model')
 b.onboard('Persona ficticia','Ensayo de actualización','Esta identidad y todos los datos son ficticios.')
 source=b.memory.capture(title='Sobre de ensayo',author='Persona ficticia',role='user',scope=['fixture'],text='El sobre es turquesa y su código es SB-5312.\n')
 correction=b.memory.capture(title='Corrección de ensayo',author='Persona ficticia',role='user',scope=['fixture'],text='Ahora el sobre es cobre; el código sigue siendo SB-5312.\n')
 fruit=b.memory.capture(title='Fruta ficticia',author='Persona ficticia',role='user',scope=['fixture'],text='Una manzana roja descansa sobre la mesa.\n')
 note=b.memory.note(title='Color vigente',body='El sobre es turquesa.',author='Persona ficticia',category='user_position',scope=['fixture'],provenance=[{'entity':source['entity'],'revision':source['id'],'location':'text','access':'full'}])
 current=b.memory.note(title='Color vigente',body='El sobre es cobre.',author='Persona ficticia',category='user_position',scope=['fixture'],provenance=[{'entity':correction['entity'],'revision':correction['id'],'location':'text','access':'full'}],entity=note['entity'],expected=note['id'])
 cap=b.capability('Procedimiento ficticio','Leer la muestra; no realizar efectos externos.',['fixture'],[],attachments=[{'name':'references/muestra.md','text':'Muestra ficticia exacta.\n'}])
 reply=b.call('work','respond',{'request_id':'upgrade-fixture-quick-reply','request':'Conserva una respuesta ficticia','objective':'Respuesta exacta','name':'respuesta.md','text':'Respuesta ficticia conservada en 5.1.','checks':[{'id':'exact','description':'Contenido ficticio literal','passed':True,'explanation':'Prueba de conservación, sin modelo'}],'memory_summary':'Ensayo ficticio sin preferencia transferible'})
 b.memory.semantic.prepare(model_path=str(model))
 while b.memory.semantic.index(limit=64,max_chunks=256)['build_pending']:pass
 assert not b.memory.search(['alimento carmesí'],strategy='lexical')['cards']
 assert fruit['entity'] in [c['entity'] for c in b.memory.search(['alimento carmesí'],strategy='semantic')['cards']]
 result={'version':__version__,'instance':b.store.config['instance'],'device':b.store.config['device'],'events':b.store.export_events(),'entities':{'source':source['entity'],'correction':correction['entity'],'fruit':fruit['entity'],'note':note['entity'],'capability':cap['entity'],'job':reply['job']},'note_revisions':[note['id'],current['id']],'receipt_entities':[e['entity'] for e in b.store.all('receipt')],'semantic_pipeline':b.memory.semantic.config().get('pipeline')}
 print(json.dumps(result,ensure_ascii=False))
finally:b.store.close()
'''


def run(baseline, model_path, baseline_archive=None, baseline_sha256=None):
    with tempfile.TemporaryDirectory(prefix='sb-upgrade-fixture-') as tmp:
        base = Path(tmp)
        baseline_code = base/'baseline-code'
        baseline_code.mkdir()
        if baseline:
            assert baseline_archive is None and baseline_sha256 is None, 'Choose a local Git ref or a verified source archive'
            archive = subprocess.check_output(['git', 'archive', baseline], cwd=SOURCE)
            baseline_commit = subprocess.check_output(['git', 'rev-parse', baseline], cwd=SOURCE, text=True).strip()
            baseline_origin = {'kind': 'local_git_ref', 'commit': baseline_commit}
        else:
            path = baseline_archive or SOURCE/'tests/fixtures/second-brain-5.1-runtime.tar.gz'
            expected_hash = baseline_sha256 if baseline_archive else BASELINE_ARCHIVE_SHA256
            assert expected_hash, 'An explicit baseline archive requires --baseline-sha256'
            archive = path.read_bytes()
            observed_hash = hashlib.sha256(archive).hexdigest()
            assert observed_hash == expected_hash, 'Baseline source archive hash differs'
            baseline_origin = {'kind': 'explicit_source_archive' if baseline_archive else 'bundled_verified_source_archive', 'sha256': observed_hash}
            baseline_commit = BASELINE_COMMIT
        # Only trusted local product code or an explicitly hash-verified source snapshot is executed.
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for member in tar.getmembers():
                assert not member.issym() and not member.islnk()
                assert not Path(member.name).is_absolute() and '..' not in Path(member.name).parts
            tar.extractall(baseline_code)
        if not baseline:
            metadata = json.loads((baseline_code/'BASELINE.json').read_text(encoding='utf-8'))
            assert metadata['commit'] == BASELINE_COMMIT and metadata['version'] == '5.1.0'
            assert {str(p.relative_to(baseline_code)) for p in baseline_code.rglob('*') if p.is_file()} == set(metadata['files']) | {'BASELINE.json'}
            for name, expected_hash in metadata['files'].items():
                assert hashlib.sha256((baseline_code/name).read_bytes()).hexdigest() == expected_hash, name
        env = dict(os.environ)
        env.pop('PYTHONPATH', None)
        seeded = subprocess.run([sys.executable, '-c', SEED, str(base/'baseline-instance'), str(base/'baseline-originals'), str(model_path)],
            cwd=baseline_code, env=env, text=True, encoding='utf-8', capture_output=True, timeout=180, check=True)
        snapshot = json.loads(seeded.stdout)
        assert snapshot['version'] == '5.1.0', 'The upgrade baseline must be actual 5.1.0 code'
        # All baseline processes have exited before copying SQLite and originals.
        root, vault = base/'upgraded-instance', base/'upgraded-originals'
        shutil.copytree(base/'baseline-instance', root)
        shutil.copytree(base/'baseline-originals', vault)
        config = json.loads((root/'instance.json').read_text(encoding='utf-8'))
        config['vault'] = str(vault)
        (root/'instance.json').write_bytes(canonical(config))
        brain = Brain(root)
        try:
            assert brain.store.config['instance'] == snapshot['instance'] and brain.store.config['device'] == snapshot['device']
            assert brain.store.export_events() == snapshot['events']
            originals = {blob: hashlib.sha256(brain.store.read_blob(blob)).hexdigest()
                         for event in snapshot['events'] for blob in blob_ids(event['payload'])}
            assert all(blob == digest for blob, digest in originals.items())
            ids = snapshot['entities']
            assert [e['id'] for e in brain.store.history(ids['note'])] == snapshot['note_revisions']
            assert brain.store.get(ids['note'])['payload']['body'] == 'El sobre es cobre.'
            assert [e['entity'] for e in brain.store.all('receipt')] == snapshot['receipt_entities']
            assert brain.store.get(ids['job'])['payload']['status'] == 'delivered'
            attachment = brain.store.get(ids['capability'])['payload']['attachments']['references/muestra.md']['content']
            assert brain.store.read_blob(attachment) == b'Muestra ficticia exacta.\n'
            status_before = brain.memory.semantic.status()
            assert status_before['needs_prepare'], 'Legacy semantic configuration must request explicit preparation'
            degraded = brain.memory.search(['SB-5312'], strategy='auto')
            assert degraded['cards']
            brain.memory.semantic.prepare(model_path=str(model_path))
            while brain.memory.semantic.index(limit=64, max_chunks=256)['build_pending']:
                pass
            status_after = brain.memory.semantic.status()
            assert status_after['prepared'] and status_after['pending'] == 0 and not status_after['needs_prepare']
            assert not brain.memory.search(['alimento carmesí'], strategy='lexical')['cards']
            assert ids['fruit'] in [c['entity'] for c in brain.memory.search(['alimento carmesí'], strategy='semantic')['cards']]
            # Preparation/reindexing must not mutate a single immutable event.
            assert brain.store.export_events() == snapshot['events']
            brain.call('context', 'begin', {})
            proposed = brain.call('work', 'create', {'request': 'Encargo sustancial ficticio', 'objective': 'Conservar puerta de contexto', 'output': ['resultado.md'], 'criteria': [{'id': 'fixture', 'description': 'No ejecutar sin contexto'}]})
            assert proposed['payload']['status'] == 'proposed_without_context'
            try:
                brain.call('work', 'approve', {'job': proposed['entity'], 'expected': proposed['id'], 'quote': 'Sí ficticio de ensayo', 'interpretation': 'Ensayo de rechazo por contexto ausente'})
            except BrainError:
                context_gate = True
            else:
                raise AssertionError('Substantial job approved without context')
            failed = brain.call('work', 'respond', {'request_id': 'upgrade-failed-check-fixture', 'request': 'Ensayo ficticio de fallo', 'objective': 'No entregar fallo', 'name': 'fallo.md', 'text': 'Borrador ficticio.', 'checks': [{'id': 'must-fail', 'description': 'Fallo inyectado', 'passed': False, 'explanation': 'Resultado deliberadamente rechazado'}], 'memory_summary': 'No hay entrega aprobada'})
            assert not failed['complete'] and len(brain.store.all('receipt')) == len(snapshot['receipt_entities'])
            assert brain.store.integrity() == 'ok'
            return {
                'kind': 'actual_5.1_tag_creates_fixture_current_runtime_upgrades_offline_copy', 'passed': True,
                'baseline_commit': baseline_commit, 'baseline_source': baseline_origin,
                'baseline_version': snapshot['version'], 'candidate_version': __version__, 'python': platform.python_version(),
                'platform': platform.platform(), 'source_sha256': {str(p.relative_to(SOURCE)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted([*SOURCE.glob('second_brain/*.py'), Path(__file__).resolve()])},
                'checks': {'same_instance_and_device': True, 'immutable_events_unchanged_after_upgrade_and_index': len(snapshot['events']),
                    'all_original_and_artifact_hashes_preserved': len(originals), 'note_history_and_current_version_preserved': True,
                    'receipt_and_delivered_job_preserved': True, 'capability_attachment_exact': True,
                    'legacy_index_requires_explicit_prepare': status_before['needs_prepare'], 'lexical_fallback_available': True,
                    'local_model_reprepare_and_reindex_complete': True, 'real_concept_query_recovered_same_source': True,
                    'context_before_approval_gate': context_gate, 'failed_check_does_not_create_receipt': True, 'sqlite_integrity': 'ok'},
                'limits': ['One fictional fixture, not every possible 5.1 installation', 'Same local Python dependencies for both code versions',
                    'No personal memory, credentials, physical transfer or native chat application', 'This does not assess LLM answers or UI installation'],
            }
        finally:
            brain.store.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', help='Optional local Git ref; default uses the bundled verified source snapshot')
    parser.add_argument('--baseline-archive', type=Path, help='Explicit alternative source archive; requires its SHA-256')
    parser.add_argument('--baseline-sha256', help='Expected SHA-256 for --baseline-archive')
    parser.add_argument('--model-instance', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    model = Store(args.model_instance)
    try:
        model_path = Path(model.local('semantic_config')['path'])
    finally:
        model.close()
    report = run(args.baseline, model_path, args.baseline_archive, args.baseline_sha256)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
