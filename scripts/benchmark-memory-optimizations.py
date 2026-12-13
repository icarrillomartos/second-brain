"""Paired local experiment on fictional data; measures no hosted model tokens."""
import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from second_brain.memory import Memory
from second_brain.store import Store


def run(model_path, output):
    fixtures = Path(__file__).resolve().parents[1] / 'tests' / 'fixtures'
    with tempfile.TemporaryDirectory(prefix='sb-optimization-') as tmp:
        store = Store.create(Path(tmp) / 'instance')
        try:
            memory = Memory(store)
            for i, (title, body, es, en) in enumerate(json.loads((fixtures / 'semantic_cases.json').read_text(encoding='utf-8'))):
                store.put('note/topic-%03d' % i, 'note', {'title': title, 'body': body, 'scope': ['fictional'], 'status': 'current'})
            for i in range(400):
                store.put('note/distractor-%04d' % i, 'note', {'title': 'Inventario '+str(i), 'body': 'Recuento de cajas cerámicas del lote '+str(i), 'scope': ['fictional'], 'status': 'current'})
            memory.semantic.prepare(model_path=model_path)
            while memory.semantic.index(limit=256, max_chunks=1024)['build_pending']: pass
            queries = json.loads((fixtures / 'semantic_holdout.json').read_text(encoding='utf-8'))['queries']
            def retrieve(query, mode):
                store.local('semantic_scoring', mode)
                before = time.perf_counter()
                rows = memory.semantic.candidates([query])[0]
                return rows, time.perf_counter()-before
            for mode in ('scalar', 'matrix'): retrieve(queries[0]['query'], mode)
            rows = []
            for i, query in enumerate(queries):
                times = {'scalar': [], 'matrix': []}
                for repeat in range(4):
                    result = {}
                    order = ('scalar', 'matrix') if (i+repeat) % 2 == 0 else ('matrix', 'scalar')
                    for mode in order:
                        result[mode], elapsed = retrieve(query['query'], mode)
                        times[mode].append(elapsed)
                    project = lambda values: [(v['entity'], v['revision'], v['passage'], v['excerpt']) for v in values]
                    assert project(result['scalar']) == project(result['matrix']), query['id']
                rows.append({'id': query['id'], 'scalar_seconds': statistics.median(times['scalar']),
                             'matrix_seconds': statistics.median(times['matrix']), 'order_and_passages_equal': True})
            params = dict(title='Texto repetido', author='Persona ficticia', role='external', scope=['fictional'], text='La caja ámbar pertenece al proyecto de prueba.')
            first = memory.capture(**params)
            first_index = memory.semantic.index()
            second = memory.capture(**params)
            repeated = memory.semantic.index()
            store.put(second['entity'], 'source', {**second['payload'], 'topics': ['metadata']}, second['id'])
            metadata = memory.semantic.index()
            assert repeated['encoded_chunks'] == metadata['encoded_chunks'] == 0
            assert first['payload']['original'] == second['payload']['original'] and first['entity'] != second['entity']
            for i in range(3):
                store.put('note/repeated-%d' % i, 'note', {'title': '', 'body': 'Información repetida verificable y con procedencia independiente. '*10, 'scope': ['duplicates'], 'status': 'current'})
            while memory.semantic.index(limit=256, max_chunks=1024)['build_pending']: pass
            full = memory.search(['Información repetida verificable'], scope='duplicates', strategy='hybrid', context_mode='full', limit=3)
            compact = memory.search(['Información repetida verificable'], scope='duplicates', strategy='hybrid', context_mode='compact', limit=3)
            assert [c['entity'] for c in full['cards']] == [c['entity'] for c in compact['cards']]
            result = {'scope': 'fictional, same computer; no LLM output, token or billing measurements',
                      'queries': rows, 'warmup': True, 'alternating_order': True, 'repeats_per_query': 4,
                      'entities_in_timing_corpus': 440,
                      'median_scalar_seconds': statistics.median(r['scalar_seconds'] for r in rows),
                      'median_matrix_seconds': statistics.median(r['matrix_seconds'] for r in rows),
                      'cache': {'first_encoded_chunks': first_index['encoded_chunks'], 'repeated_encoded_chunks': repeated['encoded_chunks'],
                                'metadata_encoded_chunks': metadata['encoded_chunks'], 'repeated_hits': repeated['cache_hits']},
                      'context': {'same_identities': True, 'full_chars': full['chars'], 'compact_chars': compact['chars'],
                                  'chars_saved': compact['context_chars_saved']},
                      'pipeline': memory.semantic.config()['pipeline']}
            Path(output).write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
            print(json.dumps({k:v for k,v in result.items() if k != 'queries'}, ensure_ascii=False, indent=2))
        finally:
            store.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-path', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    run(args.model_path, args.output)
