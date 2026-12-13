"""Three simultaneous MCP processes, two fixture devices, local Git and real embeddings.

This is a deterministic integration harness, NOT three native chat applications,
Dropbox, a physical handoff, or an assessment of an LLM's answers. No credentials
or personal instance is used. Model preparation uses only a verified local path.
"""
import argparse
import concurrent.futures
import hashlib
import json
import platform
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from second_brain import __version__
from second_brain.portability import lock_file
from second_brain.store import Store
from second_brain.sync import Sync, restore


class Client:
    def __init__(self, root, name):
        self.sequence = 0
        self.lines = queue.Queue()
        self.errors = tempfile.TemporaryFile(mode='w+b')
        self.process = subprocess.Popen(
            [sys.executable, '-m', 'second_brain', '--root', str(root), 'serve'],
            cwd=str(SOURCE), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.errors, text=True, encoding='utf-8', bufsize=1,
        )
        def read():
            for line in self.process.stdout:
                self.lines.put(line)
            self.lines.put(None)
        self.reader = threading.Thread(target=read, daemon=True)
        self.reader.start()
        self.request('initialize', {'clientInfo': {'name': name, 'version': 'synthetic-harness-1'}})

    def request(self, method, params):
        self.sequence += 1
        self.process.stdin.write(json.dumps({'jsonrpc': '2.0', 'id': self.sequence, 'method': method, 'params': params}) + '\n')
        self.process.stdin.flush()
        try:
            line = self.lines.get(timeout=90)
        except queue.Empty as exc:
            raise AssertionError('MCP request timed out: '+method) from exc
        assert line is not None, 'MCP exited before replying'
        row = json.loads(line)
        assert row.get('id') == self.sequence and 'error' not in row, row
        return row['result']

    def call(self, group, operation, data=None, expect_error=False):
        result = self.request('tools/call', {'name': 'sb_'+group, 'arguments': {'operation': operation, 'data': data or {}}})
        if expect_error:
            assert result.get('isError'), result
            return result['content'][0]['text']
        assert not result.get('isError'), result
        return json.loads(result['content'][0]['text'])

    def kill(self):
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait(timeout=10)
        self.reader.join(timeout=5)
        assert not self.reader.is_alive(), 'MCP stdout reader did not stop after process exit'
        self.process.stdin.close()
        self.process.stdout.close()
        self.errors.close()


def observe(root):
    store = Store(root)
    try:
        return {'sync': Sync(store).status(), 'receipts': len(store.all('receipt')), 'integrity': store.integrity()}
    finally:
        store.close()


def hold_sync(roots):
    locks = []
    for root in roots:
        stream = (root/'.sync.lock').open('a+b')
        lock_file(stream)
        locks.append(stream)
    return locks


def run(model_path, model_config):
    start = time.monotonic()
    report = {
        'kind': 'three_real_stdio_processes_two_synthetic_devices_local_git_real_embeddings',
        'version': __version__, 'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=SOURCE, text=True).strip(),
        'tree': subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=SOURCE, text=True).strip(),
        'platform': platform.platform(), 'python': platform.python_version(),
        'limits': ['One physical computer; two fixture directories, not two physical devices',
                   'Three synthetic protocol drivers, not Codex/Claude/Antigravity conversations',
                   'Dedicated disposable local Git remote, no GitHub credentials or real network',
                   'Shared local vault, not Dropbox transfer or cloud availability',
                   'Real local embedding retrieval, not LLM answer quality, billing or model allocation'],
        'model': {key: value for key, value in model_config.items() if key != 'path'},
        'source_sha256': {str(path.relative_to(SOURCE)): hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in sorted([*SOURCE.glob('second_brain/*.py'), Path(__file__).resolve()])},
        'checks': {},
    }
    clients = []
    with tempfile.TemporaryDirectory(prefix='sb-three-client-') as tmp:
        base = Path(tmp)
        roots = [base/'device-a', base/'device-b']
        remote, offline_remote, vault = base/'remote.git', base/'remote-offline.git', base/'shared-originals'
        subprocess.run(['git', 'init', '--bare', str(remote)], capture_output=True, check=True)
        store = Store.create(roots[0], vault)
        identity, first_device = store.config['instance'], store.config['device']
        try:
            Sync(store).configure('git', str(remote), 'Authorized disposable fictional integration fixture')
            assert Sync(store).run()['verified']
        finally:
            store.close()
        recovered = restore(roots[1], 'git', str(remote), 'Restore disposable fictional fixture', vault=vault)
        assert recovered['complete'] and recovered['instance'] == identity
        store = Store(roots[1])
        try:
            assert store.config['device'] != first_device
        finally:
            store.close()
        report['checks']['same_instance_distinct_device_ids'] = True
        try:
            for index, root in enumerate((roots[0], roots[0], roots[1])):
                clients.append(Client(root, 'synthetic-client-%d'%index))
            for client in clients:
                opening = client.call('context', 'begin')
                assert opening['ready'] and opening['instance'] == identity
                assert len(client.request('tools/list', {})['tools']) == 6
            source_text = 'Una manzana roja descansa sobre la mesa.\n'
            source = clients[0].call('memory', 'capture', {'title': 'Fruta ficticia', 'author': 'Persona ficticia', 'role': 'user', 'scope': ['fixture'], 'text': source_text})
            provenance = [{'entity': source['entity'], 'revision': source['id'], 'location': 'text', 'access': 'full'}]
            note_args = {'title': 'Decisión ficticia', 'body': 'La primera alternativa sigue abierta.', 'author': 'assistant', 'category': 'hypothesis', 'scope': ['fixture'], 'provenance': provenance}
            note = clients[0].call('memory', 'note', note_args)
            clients[0].call('sync', 'run', {'wait_for_active': True})
            assert clients[2].call('context', 'begin')['freshness']['verified']
            assert clients[2].call('context', 'get', {'entity': note['entity']})['id'] == note['id']
            models = []
            for client in (clients[0], clients[2]):
                client.call('memory', 'semantic_prepare', {'model_path': str(model_path)})
                while client.call('memory', 'semantic_index', {'limit': 32, 'max_chunks': 128})['build_pending']:
                    pass
                status = client.call('memory', 'semantic_status')
                assert status['prepared'] and status['pending'] == 0
                assert not client.call('memory', 'search', {'queries': ['alimento carmesí'], 'strategy': 'lexical'})['cards']
                matches = client.call('memory', 'search', {'queries': ['alimento carmesí'], 'strategy': 'semantic'})['cards']
                assert any(c['entity'] == source['entity'] and 'semantic' in c['retrieved_by'] for c in matches), matches
                models.append({'prepared': status['prepared'], 'pending': status['pending']})
            report['checks']['real_concept_search_on_both_devices_without_lexical_match'] = models
            locks = hold_sync(roots)
            try:
                barrier = threading.Barrier(3)
                def reply(index):
                    barrier.wait(timeout=10)
                    before = time.monotonic()
                    result = clients[index].call('work', 'respond', {
                        'request_id': 'three-process-reply-%d'%index, 'request': 'Conserva una respuesta ficticia independiente',
                        'objective': 'Respuesta local concurrente', 'name': 'respuesta-%d.md'%index,
                        'text': 'Respuesta ficticia del proceso %d.'%index,
                        'checks': [{'id': 'fixture', 'description': 'Contenido sintético conocido', 'passed': True, 'explanation': 'Solo prueba el transporte y conservación'}],
                        'memory_summary': 'Ensayo ficticio, sin aprendizaje transferible',
                    })
                    assert result['complete'], result
                    return round(time.monotonic()-before, 3)
                with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                    timings = list(pool.map(reply, range(3)))
                assert all(t < 10 for t in timings), timings
                assert observe(roots[0])['receipts'] == 2 and observe(roots[1])['receipts'] == 1
                assert all(observe(root)['sync']['pending_events'] > 0 for root in roots)
                clients[0].kill()
                clients[0] = None
            finally:
                for lock in locks:
                    lock.close()
            flush_start = time.monotonic()
            while time.monotonic()-flush_start < 65:
                if all(observe(root)['sync']['pending_events'] == 0 for root in roots):
                    break
                time.sleep(.2)
            assert all(observe(root)['sync']['pending_events'] == 0 for root in roots)
            report['checks']['simultaneous_three_process_conservation_and_passive_automatic_retry'] = {
                'clients_active_at_seal': 3, 'reply_seconds': timings, 'producer_killed_before_flush': True,
                'passive_flush_seconds': round(time.monotonic()-flush_start, 3), 'no_client_requests_while_waiting': True,
            }
            for client in clients[1:]:
                assert client.call('context', 'begin')['freshness']['verified']
            assert all(observe(root)['receipts'] == 3 for root in roots)
            # Moving only the disposable bare remote induces transport failure without touching credentials.
            locks = hold_sync(roots)
            try:
                remote.rename(offline_remote)
            finally:
                for lock in locks:
                    lock.close()
            try:
                for client in clients[1:]:
                    opening = client.call('context', 'begin')
                    assert opening['ready'] and not opening['freshness']['verified'] and opening['freshness']['status'] == 'pending'
                left = clients[1].call('memory', 'note', {**note_args, 'entity': note['entity'], 'expected': note['id'], 'body': 'Alternativa A: conservar el borrador.'})
                right = clients[2].call('memory', 'note', {**note_args, 'entity': note['entity'], 'expected': note['id'], 'body': 'Alternativa B: revisar el calendario.'})
                for client in clients[1:]:
                    assert not client.call('sync', 'run', {'wait_for_active': True})['verified']
                    assert client.call('sync', 'status')['pending_events'] > 0
                clients[2].kill()
                clients[2] = Client(roots[1], 'synthetic-client-2-reopened-offline')
                assert clients[2].call('context', 'begin')['ready']
                assert clients[2].call('context', 'get', {'entity': note['entity']})['id'] == right['id']
            finally:
                offline_remote.rename(remote)
            clients[1].call('sync', 'run', {'wait_for_active': True})
            opening = clients[2].call('context', 'begin')
            expected_heads = {left['id'], right['id']}
            assert set(opening['conflicts'][note['entity']]) == expected_heads, opening
            assert set(clients[1].call('context', 'begin')['conflicts'][note['entity']]) == expected_heads
            # Both divergent revisions remain readable before explicit reconciliation.
            for event in (left, right):
                assert clients[2].call('context', 'get', {'entity': note['entity'], 'revision': event['id']})['payload']['body'] == event['payload']['body']
            merged = clients[2].call('context', 'resolve', {'entity': note['entity'], 'expected_heads': sorted(expected_heads),
                'payload': {**note['payload'], 'body': left['payload']['body']+' '+right['payload']['body']},
                'explanation': 'Conservar ambas alternativas ficticias sin elegir por fecha.'})
            clients[2].call('sync', 'run', {'wait_for_active': True})
            assert not clients[1].call('context', 'begin')['conflicts']
            assert clients[1].call('context', 'get', {'entity': note['entity']})['id'] == merged['id']
            history = clients[1].call('context', 'history', {'entity': note['entity']})
            assert {e['id'] for e in history} == {note['id'], left['id'], right['id'], merged['id']}
            report['checks']['offline_restart_divergence_and_explicit_reconciliation'] = {
                'offline_marked_pending': True, 'offline_edits_survived_restart': True,
                'both_heads_preserved_and_readable': True, 'history_revisions': len(history), 'same_merged_revision': True,
            }
            original = clients[2].call('memory', 'original', {'source': source['entity']})
            expected_hash = hashlib.sha256(source_text.encode('utf-8')).hexdigest()
            assert original['sha256'] == expected_hash and Path(original['path']).read_bytes() == source_text.encode('utf-8')
            store = Store(roots[0])
            try:
                blob_path = store.blob_path(expected_hash)
            finally:
                store.close()
            missing_blob = base/'temporarily-missing-original'
            locks = hold_sync(roots)
            try:
                blob_path.rename(missing_blob)
            finally:
                for lock in locks:
                    lock.close()
            try:
                clients[2].call('memory', 'original', {'source': source['entity']}, expect_error=True)
                pending = clients[2].call('sync', 'run', {'wait_for_active': True})
                assert not pending['verified'] and pending['objects']['pending'] > 0, pending
            finally:
                missing_blob.rename(blob_path)
            assert clients[2].call('sync', 'run', {'wait_for_active': True})['verified']
            assert clients[2].call('memory', 'original', {'source': source['entity']})['sha256'] == expected_hash
            clients[0] = Client(roots[0], 'synthetic-client-0-reopened')
            for client in clients:
                opening = client.call('context', 'begin')
                assert opening['instance'] == identity and opening['ready'] and not opening['conflicts']
                assert len(opening['jobs']) == 3
                assert client.call('context', 'get', {'entity': note['entity']})['id'] == merged['id']
                assert client.call('context', 'doctor')['integrity'] == 'ok'
            stores = [Store(root) for root in roots]
            try:
                assert {e['id'] for e in stores[0].export_events()} == {e['id'] for e in stores[1].export_events()}
                event_count = len(stores[0].export_events())
                assert all(store.integrity() == 'ok' for store in stores)
            finally:
                for store in stores:
                    store.close()
            remote_paths = subprocess.check_output(['git', '--git-dir', str(remote), 'ls-tree', '-r', '--name-only', 'main'], text=True).splitlines()
            assert all(path == 'data/identity.json' or path.startswith('data/events/') for path in remote_paths), remote_paths
            report['checks']['original_hash_missing_object_retry_and_final_convergence'] = {
                'original_sha256': expected_hash, 'original_bytes_equal': True, 'missing_object_marked_pending': True,
                'retry_verified': True, 'remote_contains_only_events_and_identity': True,
                'three_reopened_clients_observe_three_receipts_and_same_revision': True,
                'event_sets_equal': True, 'events_per_device': event_count, 'sqlite_integrity': 'ok',
            }
            report['passed'] = True
            report['elapsed_seconds'] = round(time.monotonic()-start, 3)
            return report
        finally:
            for client in clients:
                if client is not None:
                    client.kill()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-instance', required=True, type=Path, help='Fictional prepared instance; read only its local model configuration')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    model_store = Store(args.model_instance)
    try:
        model_config = model_store.local('semantic_config')
        assert model_config and model_config.get('path'), 'A prepared local embedding model is required'
        model_path = Path(model_config['path'])
    finally:
        model_store.close()
    result = run(model_path, model_config)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
