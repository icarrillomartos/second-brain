"""Behavioral regression checks on isolated fictional memory, never personal data."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from second_brain.api import Brain
from second_brain.memory import Memory
from second_brain.store import Store, BrainError


class Encoder:
    token_limit = 512
    def tokens(self, text): return len(text.split()) + 2
    def encode(self, texts, query=False): return [[1., 0.] for _ in texts]


class MemoryImprovementsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store.create(Path(self.tmp.name) / 'instance')
        self.memory = Memory(self.store)
        self.memory.semantic.encoder = lambda config=None: Encoder()
        self.store.local('semantic_config', {'model': 'test', 'generation': 'test', 'dimensions': 2})
        self.store.local('semantic_enabled', True)

    def tearDown(self):
        self.store.close(); self.tmp.cleanup()

    def note(self, name, body='palabra ' * 60, **overrides):
        return self.store.put('note/' + name, 'note', {
            'title': '', 'body': body, 'scope': ['fictional'], 'status': 'current',
            'author': 'assistant', 'topics': ['test'], **overrides})

    def index(self):
        while self.memory.semantic.index(limit=256, max_chunks=1024)['build_pending']: pass

    def test_only_requested_page_materializes_events_and_orientation_uses_metadata(self):
        for n in range(60): self.note(str(n))
        self.index()
        with patch.object(self.store, 'get', wraps=self.store.get) as read:
            first = self.memory.search(['palabra'], limit=1, strategy='hybrid')
            self.assertEqual(read.call_count, 1)
            self.assertEqual(len(first['cards']), 1)
            read.reset_mock()
            self.memory.orient(['palabra'], strategy='hybrid')
            self.assertEqual(read.call_count, 0)

    def test_compaction_references_only_same_page_and_keeps_all_identities(self):
        for name in ['a', 'b', 'c']: self.note(name)
        self.index()
        full = self.memory.search(['palabra'], context_mode='full', strategy='semantic')
        compact = self.memory.search(['palabra'], strategy='semantic')
        self.assertEqual([x['entity'] for x in full['cards']], [x['entity'] for x in compact['cards']])
        self.assertLess(compact['chars'], full['chars'])
        self.assertGreater(compact['context_chars_saved'], 0)
        self.assertEqual(compact['cards'][1]['excerpt_ref']['entity'], compact['cards'][0]['entity'])
        first = self.memory.search(['palabra'], limit=1, strategy='semantic')
        second = self.memory.search(['palabra'], limit=1, strategy='semantic',
                                    offset=first['next_offset'], snapshot=first['snapshot'])
        self.assertTrue(second['cards'][0]['excerpt'])
        self.assertNotIn('excerpt_ref', second['cards'][0])

    def test_contradictions_are_never_collapsed_as_near_duplicates(self):
        self.note('a', 'La caja es violeta. ' * 20)
        self.note('b', 'La caja NO es violeta. ' * 20)
        self.index()
        cards = self.memory.search(['caja'], strategy='semantic')['cards']
        self.assertEqual(len(cards), 2)
        self.assertTrue(all(c['excerpt'] and 'excerpt_ref' not in c for c in cards))

    def test_page_policy_and_concurrent_write_invalidate_snapshot(self):
        event = self.note('a'); self.note('b'); self.index()
        page = self.memory.search(['palabra'], strategy='semantic', limit=1)
        with self.assertRaises(BrainError):
            self.memory.search(['palabra'], strategy='semantic', offset=page['next_offset'],
                               snapshot=page['snapshot'], context_mode='full')
        original_get = self.store.get
        def mutate(*args, **kwargs):
            result = original_get(*args, **kwargs)
            if args[0] == event['entity'] and self.store.heads(event['entity']) == [event['id']]:
                self.store.put(event['entity'], 'note', {**event['payload'], 'body': 'cambio'}, event['id'])
            return result
        del self.memory._rank_cache
        with patch.object(self.store, 'get', side_effect=mutate), self.assertRaises(BrainError):
            self.memory.search(['palabra'], strategy='semantic', limit=1)

    def test_adaptive_identifier_ranking_and_snapshot_are_explicit(self):
        self.note('a', 'ZXQ-12340 no es el expediente requerido.')
        self.note('z', 'ZXQ-1234 es el expediente requerido.')
        self.index()
        out = self.memory.search(['ZXQ-1234'], ranking_policy='adaptive', strategy='hybrid')
        self.assertEqual(out['cards'][0]['entity'], 'note/z')
        self.assertEqual(out['ranking_policy'], 'adaptive')
        self.assertFalse(out['evidence']['answer_verified'])

    def test_no_candidates_and_neighbors_never_assert_an_answer(self):
        empty = self.memory.search(['ausente'], strategy='lexical')
        self.assertEqual(empty['evidence']['state'], 'no_candidates')
        self.note('a'); self.index()
        nearest = self.memory.search(['tema inexistente'], strategy='semantic')
        self.assertEqual(nearest['evidence']['state'], 'candidates_unverified')
        self.assertIsNone(nearest['evidence']['confidence'])

    def source(self, text='La caja es ámbar.'):
        return self.memory.capture(title='Ficción', author='Persona ficticia', role='user', scope=['fictional'], text=text)

    def test_repeated_capture_reuses_extraction_not_identity_or_provenance(self):
        first = self.source(); second = self.source()
        self.assertTrue(self.store.local('last_extraction')['cache_hit'])
        self.assertEqual(first['payload']['original'], second['payload']['original'])
        self.assertNotEqual(first['entity'], second['entity'])
        self.assertFalse(first['payload']['extraction']['quality']['needs_review'])
        self.memory.extraction_configure(enabled=False, clear=True)
        self.source()
        self.assertFalse(self.store.local('last_extraction')['cache_hit'])

    def test_corrupt_text_cache_is_recomputed_without_changing_original(self):
        first = self.source()
        self.store.db.execute("UPDATE extraction_cache SET payload='corrupt'")
        second = self.source()
        self.assertEqual(first['payload']['text'], second['payload']['text'])
        self.assertEqual(first['payload']['original'], second['payload']['original'])
        self.assertFalse(self.store.local('last_extraction')['cache_hit'])

    def test_note_quotes_checked_before_writing_and_staleness_reported(self):
        source = self.source()
        claim = {'entity': source['entity'], 'revision': source['id'], 'text': 'Color actual',
                 'field': 'text', 'quote': 'La caja es ámbar.', 'offset': 0}
        args = dict(title='Color', body='La caja es ámbar.', author='assistant', category='synthesis',
                    scope=['fictional'], provenance=[{'entity': source['entity'], 'revision': source['id'],
                    'location': 'primera frase', 'access': 'excerpt'}])
        before = len(self.store.export_events())
        with self.assertRaises(BrainError):
            self.memory.note(**args, claims=[{**claim, 'quote': 'La caja es roja.'}])
        self.assertEqual(len(self.store.export_events()), before)
        note = self.memory.note(**args, claims=[claim])
        self.assertTrue(note['payload']['quality']['quote_check']['valid'])
        checked = self.memory.evidence([claim])
        self.assertFalse(checked['entailment_checked'])
        self.assertFalse(checked['answer_verified'])
        self.store.put(source['entity'], 'source', {**source['payload'], 'text': 'La caja es roja.'}, source['id'])
        self.assertIn(source['entity'], self.memory.evidence([claim])['stale_sources'])

    def test_quality_checks_surface_partial_and_preserve_original(self):
        source = self.source('Texto con � incompleto')
        quality = self.memory.assess(source['entity'])
        self.assertTrue(quality['quality']['needs_review'])
        partial = self.memory.extracted(source['entity'], source['id'], 'Solo una parte', 'manual',
                                       source['payload']['original']['$blob'], access='excerpt')
        self.assertTrue(self.memory.assess(partial['entity'])['quality']['needs_review'])
        recovered = self.memory.original(source['entity'])
        self.assertEqual(Path(recovered['path']).read_text(encoding='utf-8'), 'Texto con � incompleto')

    def test_new_operations_are_exposed_without_treating_checks_as_reads(self):
        source = self.source()
        brain = Brain(self.store.root)
        try:
            brain.freshness_checked = True
            self.assertIn('quality', brain.call('memory', 'assess', {'entity': source['entity']}))
            self.assertTrue(brain.call('memory', 'extraction_configure', {'enabled': True, 'clear': True})['cleared'])
        finally:
            brain.store.close()


if __name__ == '__main__': unittest.main()
