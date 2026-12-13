"""Independent adversarial contract tests, NOT embedding-quality evidence.

The deliberately constant encoder below is a deterministic test double. It does
not understand language and its results must never enter a semantic benchmark.
It exercises eligibility, revisions, budgets, incremental state and authority.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from second_brain.api import Brain
from second_brain.memory import Memory
from second_brain.store import Store, BrainError, canonical, digest


class ConstantTestEncoder:
    """All inputs tie; ordering/selection must still respect product contracts."""
    token_limit = 64

    def __init__(self):
        self.calls = []
        self.on_encode = None

    def tokens(self, text):
        return len(text) + 2

    def encode(self, texts, query=False):
        self.calls.append((query, list(texts)))
        if self.on_encode:
            callback, self.on_encode = self.on_encode, None
            callback()
        return [[1.0, 0.0] for _ in texts]


class SemanticIndependentReviewTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='sb-semantic-review-')
        self.store = Store.create(Path(self.temp.name) / 'instance')
        self.memory = Memory(self.store)
        self.encoder = ConstantTestEncoder()
        self.memory.semantic.encoder = lambda config=None: self.encoder
        self.config = {'model': 'deterministic-test-double-NOT-semantic-quality',
                       'generation': 'test-generation-1', 'dimensions': 2}
        self.store.local('semantic_config', self.config)
        self.store.local('semantic_enabled', True)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def note(self, entity, body='palabra', scope=None, status='current', title=''):
        payload = {'title': title, 'body': body, 'author': 'assistant',
                   'category': 'synthesis', 'scope': scope or ['default'],
                   'status': status, 'provenance': [], 'links': [],
                   'depends_on': [], 'topics': [], 'aliases': []}
        return self.store.put(entity, 'note', payload)

    def update(self, event, **changes):
        return self.store.put(event['entity'], event['kind'],
                              {**event['payload'], **changes}, event['id'])

    def index_all(self):
        for _ in range(100):
            result = self.memory.semantic.index(limit=256, max_chunks=32)
            if result['build_pending'] == 0:
                return result
        self.fail('Indexación de corpus de prueba no termina')

    def test_rebuild_preserves_events_and_can_resume(self):
        self.note('note/repair',body='algo útil')
        self.index_all()
        before=self.store.export_events()
        self.memory.semantic.rebuild()
        self.assertEqual(self.store.export_events(),before)
        self.assertEqual(self.memory.semantic.status()['indexed'],0)
        self.index_all()
        self.assertEqual(self.memory.semantic.status()['indexed'],1)

    def test_enable_pending_generation_without_active_model(self):
        self.store.db.execute("DELETE FROM local WHERE key='semantic_config'")
        self.store.local('semantic_pending_config',self.config)
        seen=[]
        self.memory.semantic.encoder=lambda config=None: seen.append(config) or self.encoder
        self.memory.semantic.configure(False)
        self.memory.semantic.configure(True)
        self.assertEqual(seen,[self.config])

    def test_semantic_candidates_are_not_restricted_to_lexical_hits(self):
        self.note('note/a', 'contenido ajeno a los términos consultados')
        self.index_all()
        self.assertEqual(self.memory.search(['xyzzy'], strategy='lexical')['cards'], [])
        result = self.memory.search(['xyzzy'], strategy='semantic')
        self.assertEqual([c['entity'] for c in result['cards']], ['note/a'])
        self.assertEqual(result['cards'][0]['retrieved_by'], ['semantic'])
        self.assertIn('not_semantic_completeness', result['coverage'])

    def test_scope_priority_precedes_both_channel_caps(self):
        self.note('note/a', scope=['other'], title='palabra palabra')
        self.note('note/z', scope=['wanted'])
        self.index_all()
        for strategy in ('lexical', 'semantic', 'hybrid'):
            with self.subTest(strategy=strategy):
                result = self.memory.search(['palabra'], scope='wanted', max_candidates=1, strategy=strategy)
                self.assertEqual([c['entity'] for c in result['cards']], ['note/z'])

    def test_orientation_scope_is_a_filter_before_cap(self):
        self.note('note/a', scope=['other'])
        self.note('note/z', scope=['wanted'])
        self.index_all()
        result = self.memory.orient(['palabra'], scope='wanted', max_matches=1, strategy='hybrid')
        self.assertEqual([g['group'] for g in result['groups']], ['scope:wanted'])
        self.assertEqual(result['groups'][0]['examples'], ['note/z'])

    def test_history_and_kinds_filter_before_cap(self):
        self.note('note/a', status='superseded')
        self.note('note/z', status='current')
        self.index_all()
        current = self.memory.search(['palabra'], strategy='semantic', max_candidates=1, kinds=['note'])
        self.assertEqual([c['entity'] for c in current['cards']], ['note/z'])
        history = self.memory.search(['palabra'], strategy='semantic', include_history=True)
        self.assertEqual({c['entity'] for c in history['cards']}, {'note/a', 'note/z'})
        self.assertEqual(self.memory.search(['palabra'], strategy='semantic', kinds=['source'])['cards'], [])

    def test_budget_one_card_advances_and_snapshot_continues_without_duplicates(self):
        for n in range(3):
            self.note('note/%s' % n, title='Título largo ' * 30)
        self.index_all()
        one = self.memory.search(['palabra'], strategy='hybrid', budget_chars=256)
        self.assertEqual(len(one['cards']), 1)
        self.assertTrue(one['over_budget'])
        self.assertEqual(one['next_offset'], 1)
        two = self.memory.search(['palabra'], strategy='hybrid', budget_chars=256,
                                 offset=one['next_offset'], snapshot=one['snapshot'])
        self.assertNotEqual(one['cards'][0]['entity'], two['cards'][0]['entity'])
        self.assertEqual(two['next_offset'], 2)

    def test_changed_head_invalidates_snapshot_and_stale_vector(self):
        original = self.note('note/a')
        self.note('note/b')
        self.index_all()
        first = self.memory.search(['palabra'], strategy='hybrid', limit=1)
        changed = self.update(original, body='versión completamente distinta')
        with self.assertRaises(BrainError):
            self.memory.search(['palabra'], strategy='hybrid', limit=1,
                               offset=first['next_offset'], snapshot=first['snapshot'])
        dense = self.memory.search(['palabra'], strategy='semantic')
        self.assertNotIn(changed['entity'], {c['entity'] for c in dense['cards']})
        self.assertTrue(dense['degraded'])
        self.index_all()
        fresh = self.memory.search(['palabra'], strategy='semantic')
        found = next(c for c in fresh['cards'] if c['entity'] == changed['entity'])
        self.assertEqual(found['revision'], changed['id'])
        self.assertEqual(found['excerpt'], changed['payload']['body'])

    def test_update_during_encoding_does_not_publish_old_revision(self):
        old = self.note('note/a')
        self.encoder.on_encode = lambda: self.update(old, body='nueva versión')
        result = self.memory.semantic.index()
        self.assertEqual(result['skipped_changed'], 1)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM semantic_docs').fetchone()[0], 0)
        self.index_all()
        card = self.memory.search(['xyzzy'], strategy='semantic')['cards'][0]
        self.assertEqual(card['revision'], self.store.get('note/a')['id'])
        self.assertEqual(card['excerpt'], 'nueva versión')

    def test_conflicting_heads_are_excluded_and_derivatives_purged(self):
        original = self.note('note/a')
        self.index_all()
        self.update(original, body='rama uno')
        doc = {k: v for k, v in original.items() if k != 'id'}
        doc.update(parents=[original['id']], payload={**original['payload'], 'body': 'rama dos'}, device='test-other-device')
        branch = {'id': digest(canonical(doc)), **doc}
        self.store.import_events([branch])
        self.assertEqual(len(self.store.heads('note/a')), 2)
        self.assertEqual(self.memory.search(['xyzzy'], strategy='semantic')['cards'], [])
        self.memory.semantic.index()
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM semantic_chunks WHERE entity=?', ('note/a',)).fetchone()[0], 0)

    def test_incremental_chunks_are_bounded_and_restartable(self):
        event = self.note('note/long', body='abcdefghij ' * 120)
        original_events = [e['id'] for e in self.store.export_events()]
        first = self.memory.semantic.index(max_chunks=2)
        self.assertEqual(first['processed_chunks'], 2)
        self.assertGreaterEqual(first['encoded_chunks'], 1)
        self.assertLessEqual(first['encoded_chunks'], 2)
        self.assertEqual(first['build_pending'], 1)
        self.assertEqual(self.memory.search(['xyzzy'], strategy='semantic')['cards'], [])
        # Recreate service objects: progress must be in SQLite, not only in memory.
        self.memory = Memory(self.store)
        self.memory.semantic.encoder = lambda config=None: self.encoder
        self.index_all()
        rows = self.store.db.execute('SELECT start,stop,text FROM semantic_chunks WHERE entity=? ORDER BY ordinal', (event['entity'],)).fetchall()
        self.assertGreater(len(rows), 2)
        for start, stop, text in rows:
            self.assertEqual(text, event['payload']['body'][start:stop])
            self.assertLessEqual(self.encoder.tokens(text), self.encoder.token_limit)
        self.assertEqual(rows[-1][1], len(event['payload']['body']))
        self.assertEqual([e['id'] for e in self.store.export_events()], original_events)

    def test_overlapping_index_workers_do_not_replace_completed_chunks_with_partial_batch(self):
        event = self.note('note/race', body='abcdefghij ' * 50)
        other = Memory(self.store)
        other.semantic.encoder = lambda config=None: ConstantTestEncoder()
        self.encoder.on_encode = lambda: other.semantic.index(max_chunks=1024)
        self.memory.semantic.index(max_chunks=1)
        completed = self.store.db.execute('SELECT count FROM semantic_docs WHERE entity=?', (event['entity'],)).fetchone()
        actual = self.store.db.execute('SELECT count(*) FROM semantic_chunks WHERE entity=?', (event['entity'],)).fetchone()[0]
        self.assertIsNotNone(completed)
        self.assertEqual(actual, completed[0],
                         'Un trabajador tardío no puede borrar fragmentos completados por otro y dejar ready=true')

    def test_pending_generation_does_not_replace_active_until_complete(self):
        self.note('note/long', body='abcdefghij ' * 80)
        self.index_all()
        self.store.local('semantic_pending_config', {**self.config, 'generation': 'test-generation-2'})
        result = self.memory.semantic.index(max_chunks=1)
        self.assertGreater(result['build_pending'], 0)
        self.assertEqual(self.memory.semantic.config()['generation'], 'test-generation-1')
        self.assertEqual(len(self.memory.search(['xyzzy'], strategy='semantic')['cards']), 1)
        self.index_all()
        self.assertEqual(self.memory.semantic.config()['generation'], 'test-generation-2')
        self.assertIsNone(self.store.local('semantic_pending_config'))
        self.assertEqual({r[0] for r in self.store.db.execute('SELECT generation FROM semantic_chunks')}, {'test-generation-2'})

    def test_fallback_cannot_reuse_hybrid_pagination_offset(self):
        self.note('note/a'); self.note('note/b'); self.index_all()
        first = self.memory.search(['palabra'], strategy='hybrid', limit=1)
        del self.memory._rank_cache
        with patch.object(self.memory.semantic, 'candidates', side_effect=BrainError('fallo simulado')):
            fallback = self.memory.search(['palabra'], strategy='hybrid')
            self.assertEqual(fallback['strategy'], 'lexical')
            self.assertTrue(fallback['degraded'])
            with self.assertRaises(BrainError):
                self.memory.search(['palabra'], strategy='hybrid', offset=first['next_offset'], snapshot=first['snapshot'])

    def test_generation_switch_during_query_requires_restart(self):
        self.note('note/a')
        self.index_all()
        self.encoder.on_encode = lambda: self.store.local('semantic_config', {**self.config, 'generation': 'test-generation-2'})
        with self.assertRaises(BrainError):
            self.memory.search(['xyzzy'], strategy='semantic')

    def test_query_encoding_mutation_never_labels_old_excerpt_as_new_revision(self):
        old = self.note('note/a', body='contenido previo')
        self.index_all()
        self.encoder.on_encode = lambda: self.update(old, body='contenido posterior')
        with self.assertRaises(BrainError):
            self.memory.search(['xyzzy'], strategy='semantic')
        result = self.memory.search(['contenido'], strategy='hybrid')
        for card in result['cards']:
            event = self.store.get(card['entity'], card['revision'])
            self.assertIn(card['excerpt'], event['payload']['body'])

    def test_changed_dependency_invalidates_cached_staleness_with_kinds_filter(self):
        source = self.memory.capture(title='Apoyo', author='Autora', role='external',
                                     scope=['default'], text='premisa original')
        note = self.note('note/dependent')
        self.update(note, depends_on=[{'entity': source['entity'], 'revision': source['id'], 'reason': 'Sostiene la conclusión'}])
        self.index_all()
        initial = self.memory.search(['palabra'], strategy='hybrid', kinds=['note'])
        self.assertEqual(initial['cards'][0]['stale_dependencies'], [])
        self.update(source, text='premisa corregida')
        changed = self.memory.search(['palabra'], strategy='hybrid', kinds=['note'])
        self.assertTrue(changed['cards'][0]['stale_dependencies'],
                        'Una caché de ranking no puede ocultar un apoyo que cambió fuera del filtro kinds')

    def test_conflict_purges_incomplete_index_progress_too(self):
        original = self.note('note/partial', body='abcdefghij ' * 90)
        self.memory.semantic.index(max_chunks=1)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM semantic_progress').fetchone()[0], 1)
        self.update(original, body='rama uno')
        doc = {k: v for k, v in original.items() if k != 'id'}
        doc.update(parents=[original['id']], payload={**original['payload'], 'body': 'rama dos'}, device='test-other-device')
        self.store.import_events([{'id': digest(canonical(doc)), **doc}])
        self.memory.semantic.index()
        for table in ('semantic_chunks', 'semantic_progress'):
            self.assertEqual(self.store.db.execute('SELECT count(*) FROM ' + table + ' WHERE entity=?', (original['entity'],)).fetchone()[0], 0,
                             'Se deben purgar también derivados de una entidad nunca completada')

    def test_begin_and_search_mark_seen_but_do_not_accredit_read(self):
        event = self.note('note/a'); self.index_all()
        brain = Brain(self.store.root)
        try:
            brain.memory.semantic.encoder = lambda config=None: self.encoder
            begin = brain.call('context', 'begin', {'query': 'xyzzy'})
            self.assertIn(event['entity'], brain.session['seen'])
            self.assertEqual(brain.session['reads'], [])
            self.assertEqual(begin['candidates']['strategy'], 'hybrid')
            self.assertIn('scope:default', {g['group'] for g in begin['orient']['groups']})
            brain.call('memory', 'read', {'entity': event['entity']})
            self.assertIn([event['entity'], event['id']], brain.session['reads'])
        finally:
            brain.store.close()

    def test_empty_query_and_disabled_mode_do_not_invent_matches(self):
        self.note('note/a'); self.index_all()
        self.assertEqual(self.memory.search(['   '], strategy='hybrid')['cards'], [])
        self.store.local('semantic_enabled', False)
        with patch.object(self.memory.semantic, 'candidates', side_effect=AssertionError('must not call')):
            result = self.memory.search(['palabra'])
            self.assertEqual([c['entity'] for c in result['cards']], ['note/a'])


if __name__ == '__main__':
    unittest.main()
