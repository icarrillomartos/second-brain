"""Deterministic implementation checks; these are not semantic-quality evidence."""
import hashlib
import math
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from second_brain.memory import Memory
from second_brain.semantic import LocalEncoder, pipeline_descriptor
from second_brain.store import BrainError, Store
from second_brain.vector_scoring import numpy_module, scalar_score, scored_blocks


class FakeEncoder:
    token_limit = 64

    def __init__(self):
        self.calls = []
        self.callback = None
        self.query = [1.0, 0.125, -0.5]

    def tokens(self, text):
        return len(text) + 2

    def encode(self, texts, query=False):
        self.calls.append((query, list(texts)))
        if self.callback:
            callback, self.callback = self.callback, None
            callback()
        if query:
            return [self.query[:] for text in texts]
        return [[(n + 1) / 256 for n in hashlib.sha256(text.encode()).digest()[:3]] for text in texts]


class SemanticOptimizationsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='sb-vector-test-')
        self.store = Store.create(Path(self.temp.name) / 'instance')
        self.memory = Memory(self.store)
        self.semantic = self.memory.semantic
        self.encoder = FakeEncoder()
        self.semantic.encoder = lambda config=None: self.encoder
        self.config = {'model': 'FAKE-NOT-QUALITY-EVIDENCE', 'generation': 'fake-1', 'dimensions': 3}
        self.store.local('semantic_config', self.config)
        self.store.local('semantic_enabled', True)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def note(self, entity, body='body', title='', scope='default', status='current'):
        return self.store.put(entity, 'note', {'title': title, 'body': body, 'author': 'assistant',
            'category': 'synthesis', 'scope': [scope], 'status': status, 'provenance': [],
            'links': [], 'depends_on': [], 'topics': [], 'aliases': []})

    def update(self, event, **changes):
        return self.store.put(event['entity'], event['kind'], {**event['payload'], **changes}, event['id'])

    def finish(self, max_chunks=1024):
        for _ in range(100):
            result = self.semantic.index(limit=256, max_chunks=max_chunks)
            if not result['build_pending']:
                return result
        self.fail('Index did not finish')

    def encoded(self):
        return sum(len(texts) for query, texts in self.encoder.calls if not query)

    def candidates(self, mode, **kwargs):
        self.store.local('semantic_scoring', mode)
        return self.semantic.candidates(['q'], **kwargs)[0]

    def test_metadata_and_repeated_text_reuse_identical_storage_bytes(self):
        old = self.note('note/a', body='identical text')
        first = self.finish()
        blob = self.store.db.execute('SELECT vector FROM semantic_chunks').fetchone()[0]
        self.assertEqual((first['processed_chunks'], first['encoded_chunks'], first['cache_hits']), (1, 1, 0))
        old = self.update(old, scope=['changed'], topics=['metadata'])
        second = self.finish()
        self.assertEqual((second['processed_chunks'], second['encoded_chunks'], second['cache_hits']), (1, 0, 1))
        self.assertEqual(self.encoded(), 1)
        self.assertEqual(tuple(self.store.db.execute('SELECT revision,vector FROM semantic_chunks').fetchone()),
                         (old['id'], blob))
        self.note('note/b', body='identical text')
        self.assertEqual(self.finish()['encoded_chunks'], 0)
        old = self.update(old, body='different text')
        self.assertEqual(self.finish()['encoded_chunks'], 1)
        self.assertEqual(self.encoded(), 2)

    def test_configure_persists_rollback_and_cache_bypass(self):
        event = self.note('note/a')
        self.finish()
        status = self.semantic.configure(scoring='scalar', cache_enabled=False)
        self.assertEqual(status['scoring'], 'scalar')
        self.assertFalse(status['cache_enabled'])
        self.assertEqual(self.store.local('semantic_scoring'), 'scalar')
        self.assertIs(self.store.local('semantic_cache_enabled'), False)
        before = self.store.db.execute('SELECT checksum FROM semantic_embeddings').fetchone()[0]
        event = self.update(event, topics=['metadata'])
        result = self.finish()
        self.assertEqual((result['processed_chunks'], result['encoded_chunks'], result['cache_hits']), (1, 1, 0))
        self.assertEqual(self.store.db.execute('SELECT checksum FROM semantic_embeddings').fetchone()[0], before)
        for arguments in ({'scoring': 'automatic'}, {'cache_enabled': 1}, {'enabled': 1}):
            with self.assertRaises(BrainError):
                self.semantic.configure(**arguments)
        self.semantic.configure(scoring='matrix', cache_enabled=True)
        event = self.update(event, topics=['more metadata'])
        self.assertEqual(self.finish()['encoded_chunks'], 0)

    def test_cache_entry_budget_prunes_oldest_rows_without_touching_index_or_events(self):
        for n in range(6):
            self.note('note/%d' % n, body='text %d' % n)
        before = self.store.export_events()
        with patch('second_brain.semantic.EMBEDDING_CACHE_MAX_ENTRIES', 3):
            self.finish()
        texts = [row[0] for row in self.store.db.execute('SELECT text FROM semantic_embeddings ORDER BY rowid')]
        self.assertEqual(texts, ['text 3', 'text 4', 'text 5'])
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM semantic_chunks').fetchone()[0], 6)
        self.assertEqual(len(self.candidates('scalar')), 6)
        self.assertEqual(self.store.export_events(), before)

    def test_cache_byte_budget_uses_utf8_text_and_preserves_cache_independence(self):
        # Three Unicode characters occupy six UTF-8 bytes, plus 12 vector bytes.
        for n in range(4):
            self.note('note/%d' % n, body='áá' + str(n))
        with patch('second_brain.semantic.EMBEDDING_CACHE_MAX_BYTES', 34):
            self.finish()
        rows = list(self.store.db.execute('SELECT length(vector)+length(CAST(text AS BLOB)) FROM semantic_embeddings'))
        self.assertEqual(len(rows), 2)
        self.assertEqual(sum(row[0] for row in rows), 34)
        self.assertEqual(len(self.candidates('scalar')), 4)
        # A cache budget smaller than one vector simply disables retention.
        with patch('second_brain.semantic.EMBEDDING_CACHE_MAX_BYTES', 1):
            self.semantic.index()
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM semantic_embeddings').fetchone()[0], 0)
        self.assertEqual(len(self.candidates('scalar')), 4)

    def test_promoting_generations_discards_old_cache_signatures(self):
        self.note('note/a', body='a text')
        self.note('note/b', body='b text')
        self.finish()
        old_signature = self.store.db.execute('SELECT signature FROM semantic_embeddings LIMIT 1').fetchone()[0]
        before = self.store.export_events()
        for generation in ('fake-2', 'fake-3'):
            self.store.local('semantic_pending_config', {**self.config, 'generation': generation})
            self.semantic.index(max_chunks=1)
            # Both generations may coexist until the pending index is complete.
            self.assertEqual(self.store.db.execute('SELECT count(DISTINCT signature) FROM semantic_embeddings').fetchone()[0], 2)
            self.finish()
            signatures = [row[0] for row in self.store.db.execute('SELECT DISTINCT signature FROM semantic_embeddings')]
            self.assertEqual(len(signatures), 1)
            self.assertNotEqual(signatures[0], old_signature)
            old_signature = signatures[0]
            self.assertEqual(self.semantic.config()['generation'], generation)
            self.assertEqual(self.store.export_events(), before)

    def test_status_reports_prepare_needed_without_loading_or_mutating(self):
        self.note('note/a')
        before = self.store.export_events()
        with patch('second_brain.semantic.LocalEncoder', side_effect=AssertionError('status must not load a model')):
            legacy = self.semantic.status()
            self.assertTrue(legacy['prepared'])
            self.assertTrue(legacy['needs_prepare'])
            self.assertIn('prepara explícitamente', legacy['diagnostic'])
            compatible = {**self.config, 'pipeline': pipeline_descriptor()}
            self.store.local('semantic_config', compatible)
            ready = self.semantic.status()
            self.assertFalse(ready['needs_prepare'])
            self.assertIsNone(ready['diagnostic'])
            self.store.local('semantic_config', self.config)
            self.store.local('semantic_pending_config', {**compatible, 'generation': 'fake-2'})
            building = self.semantic.status()
            self.assertFalse(building['needs_prepare'])
            self.assertIn('termina la indexación', building['diagnostic'])
            self.store.local('semantic_pending_config', {**compatible, 'pipeline': {'version': -1}})
            self.assertTrue(self.semantic.status()['needs_prepare'])
        self.assertEqual(self.store.export_events(), before)

    def test_cold_batch_deduplicates_identical_title_and_body(self):
        self.note('note/a', title='identical text', body='identical text')
        result = self.finish()
        self.assertEqual((result['processed_chunks'], result['encoded_chunks'], result['cache_hits']), (2, 1, 1))
        self.assertEqual(self.encoded(), 1)
        rows = list(self.store.db.execute('SELECT field,text,vector FROM semantic_chunks ORDER BY ordinal'))
        self.assertEqual([row[0] for row in rows], ['title', 'body'])
        self.assertEqual(rows[0][1:], rows[1][1:])

    def test_cold_batch_deduplicates_repeated_chunks_without_losing_offsets(self):
        text = 'abcdefghij ' * 60
        event = self.note('note/a', body=text)
        result = self.semantic.index(max_chunks=2)
        self.assertEqual((result['processed_chunks'], result['encoded_chunks'], result['cache_hits']), (2, 1, 1))
        rows = list(self.store.db.execute('SELECT start,stop,text,vector FROM semantic_chunks ORDER BY ordinal'))
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0][0], rows[1][0])
        self.assertEqual(rows[0][2:], rows[1][2:])
        self.assertTrue(all(chunk == text[start:stop] for start, stop, chunk, vector in rows))
        self.finish(max_chunks=2)
        self.assertEqual(self.semantic.current()[event['entity']], event['id'])
        last = self.store.db.execute('SELECT stop FROM semantic_chunks ORDER BY ordinal DESC LIMIT 1').fetchone()[0]
        self.assertEqual(last, len(text))

    def test_exact_text_and_pipeline_signature_invalidate_cache(self):
        event = self.note('note/a', body='Case')
        self.finish()
        event = self.update(event, body='case')
        self.assertEqual(self.finish()['encoded_chunks'], 1)
        event = self.update(event, topics=['metadata'])
        descriptor = pipeline_descriptor()
        with patch('second_brain.semantic.pipeline_descriptor', return_value={**descriptor, 'version': 999}):
            self.assertEqual(self.finish()['encoded_chunks'], 1)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM semantic_embeddings').fetchone()[0], 3)

    def test_corrupt_cache_is_repaired_and_rebuild_discards_it(self):
        event = self.note('note/a')
        self.finish()
        original = self.store.export_events()
        self.store.db.execute("UPDATE semantic_embeddings SET vector=?", (b'bad',))
        event = self.update(event, topics=['metadata'])
        self.assertEqual(self.finish()['encoded_chunks'], 1)
        row = self.store.db.execute('SELECT vector,checksum FROM semantic_embeddings').fetchone()
        self.assertEqual(hashlib.sha256(row[0]).hexdigest(), row[1])
        self.assertEqual(len(row[0]), 12)
        self.semantic.rebuild()
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM semantic_embeddings').fetchone()[0], 0)
        self.assertEqual(self.store.export_events()[:len(original)], original)
        self.assertEqual(self.finish()['encoded_chunks'], 1)

    def test_hits_still_count_towards_work_limit_and_resume_offsets(self):
        text = 'abcdefghij ' * 60
        original = self.note('note/a', body=text)
        self.finish()
        changed = self.update(original, topics=['metadata'])
        result = self.semantic.index(max_chunks=2)
        self.assertEqual((result['processed_chunks'], result['encoded_chunks'], result['cache_hits']), (2, 0, 2))
        self.assertEqual(result['build_pending'], 1)
        # Recreate service to prove persistent progress/cache, including offsets.
        self.memory = Memory(self.store)
        self.semantic = self.memory.semantic
        self.semantic.encoder = lambda config=None: self.encoder
        self.finish(max_chunks=2)
        rows = self.store.db.execute('SELECT revision,start,stop,text FROM semantic_chunks ORDER BY ordinal').fetchall()
        self.assertGreater(len(rows), 2)
        self.assertTrue(all(revision == changed['id'] and chunk == text[start:stop]
                            for revision, start, stop, chunk in rows))
        self.assertEqual(rows[-1][2], len(text))

    def test_generation_isolated_and_active_model_remains_until_build_finishes(self):
        self.note('note/a', body='abcdefghij ' * 20)
        self.finish()
        active_count = self.encoded()
        self.store.local('semantic_pending_config', {**self.config, 'generation': 'fake-2'})
        partial = self.semantic.index(max_chunks=1)
        self.assertEqual(partial['encoded_chunks'], 1)
        self.assertEqual(self.semantic.config()['generation'], 'fake-1')
        self.assertTrue(self.candidates('scalar'))
        self.finish()
        self.assertEqual(self.semantic.config()['generation'], 'fake-2')
        self.assertGreater(self.encoded(), active_count)
        self.assertIsNone(self.store.local('semantic_pending_config'))

    def test_changed_revision_during_encoding_is_not_published(self):
        old = self.note('note/a', body='old')
        self.encoder.callback = lambda: self.update(old, body='new')
        result = self.semantic.index()
        self.assertEqual(result['skipped_changed'], 1)
        self.assertEqual(result['processed_chunks'], 1)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM semantic_docs').fetchone()[0], 0)
        self.finish()
        self.assertEqual(self.candidates('scalar')[0]['excerpt'], 'new')

    def test_legacy_or_changed_real_pipeline_requires_explicit_prepare(self):
        # Validation precedes imports/model access, so neither path can download.
        with self.assertRaisesRegex(BrainError, 'prepara explícitamente'):
            LocalEncoder(self.config)
        with self.assertRaisesRegex(BrainError, 'prepara explícitamente'):
            LocalEncoder({**self.config, 'pipeline': {'version': -1}})

    @unittest.skipIf(numpy_module() is None, 'NumPy optional extra unavailable')
    def test_near_ties_and_passage_ties_match_original_scalar_order(self):
        self.note('note/a', body='best-body', title='first-title')
        self.note('note/z', body='tie-body', title='tie-title')
        self.finish()
        self.encoder.query = [1.0, 1e-16, -1.0]
        self.store.db.execute("UPDATE semantic_chunks SET vector=?", (struct.pack('<3f', 1, 1, 1),))
        self.store.db.execute("UPDATE semantic_chunks SET vector=? WHERE entity='note/a' AND field='body'",
                              (struct.pack('<3f', 0, 1, 0),))
        scalar = self.candidates('scalar')
        matrix = self.candidates('matrix')
        self.assertEqual(matrix, scalar)
        self.assertEqual([r['entity'] for r in matrix], ['note/a', 'note/z'])
        # Python 3.12 uses compensated float summation: the title's
        # cancellation becomes an exact tie, which keeps the first passage.
        # Preserve the original scalar semantics of the running interpreter.
        title_score = sum([1.0, 1e-16, -1.0])
        expected = 'body' if 1e-16 > title_score else 'title'
        self.assertEqual(matrix[0]['passage']['field'], expected)
        self.assertEqual(matrix[1]['passage']['field'], 'title')

    @unittest.skipIf(numpy_module() is None, 'NumPy optional extra unavailable')
    def test_disjoint_scores_do_not_recompute_every_winner(self):
        self.note('note/a')
        self.note('note/b')
        self.finish()
        self.store.db.execute("UPDATE semantic_chunks SET vector=? WHERE entity='note/a'",
                              (struct.pack('<3f', 1, 0, 0),))
        self.store.db.execute("UPDATE semantic_chunks SET vector=? WHERE entity='note/b'",
                              (struct.pack('<3f', 0, 1, 0),))
        with patch('second_brain.semantic.scalar_score', wraps=scalar_score) as exact:
            self.candidates('matrix')
            self.assertEqual(exact.call_count, 0)

    def test_matrix_order_passages_and_filters_match_scalar_across_blocks(self):
        for n in range(270):
            self.note('note/%03d' % n, body='body %d' % n, title='title %d' % n,
                      scope='wanted' if n % 2 else 'other', status='superseded' if n % 3 else 'current')
        self.finish()
        for filters in ({}, {'include_history': True}, {'scope': 'wanted'}, {'kinds': ['source']}):
            scalar = self.candidates('scalar', **filters)
            matrix = self.candidates('matrix', **filters)
            self.assertEqual([(r['entity'], r['passage']) for r in matrix],
                             [(r['entity'], r['passage']) for r in scalar])
            for a, b in zip(matrix, scalar):
                self.assertAlmostEqual(a['score'], b['score'], places=13)

    def test_dimensions_nonfinite_and_corrupt_vectors_are_rejected(self):
        self.note('note/a')
        self.finish()
        for query in ([1.0], [1.0, math.nan, 0.0]):
            self.encoder.query = query
            for mode in ('scalar', 'matrix'):
                with self.assertRaises(BrainError):
                    self.candidates(mode)
        self.encoder.query = [1.0, 0.0, 0.0]
        for blob in (b'bad', struct.pack('<3f', math.inf, 0, 0), struct.pack('<3f', math.nan, 0, 0)):
            self.store.db.execute('UPDATE semantic_chunks SET vector=?', (blob,))
            for mode in ('scalar', 'matrix'):
                with self.assertRaises(BrainError):
                    self.candidates(mode)

    def test_matrix_mode_falls_back_when_numpy_is_unavailable(self):
        self.note('note/a')
        self.finish()
        scalar = self.candidates('scalar')
        with patch('second_brain.vector_scoring.numpy_module', return_value=None):
            self.assertEqual(self.candidates('matrix'), scalar)

    @unittest.skipIf(numpy_module() is None, 'NumPy optional extra unavailable')
    def test_scoring_stream_uses_bounded_blocks(self):
        def rows():
            for n in range(520):
                yield (n, struct.pack('<3f', 1, 0, 0))
        stream = scored_blocks(rows(), [[1.0, 0.0, 0.0]], 3)
        self.assertEqual(sum(1 for _ in stream), 520)


if __name__ == '__main__':
    unittest.main()
