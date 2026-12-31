"""Optional local embeddings. Derived cache only; events remain authoritative.

No network is attempted by retrieval. prepare() explicitly downloads model files;
all later inference is local. Indexing is bounded, resumable and revision checked.
"""
import hashlib
import importlib.metadata
import json
import math
import itertools
import sqlite3
import struct
import time
import sys
from pathlib import Path

from .store import BrainError, canonical, digest, require, SEARCH_KINDS
from .vector_scoring import checked_blob, checked_queries, numpy_module, scalar_score, scored_blocks

DEFAULT_MODEL = 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'
MODELS = {
    DEFAULT_MODEL: ('qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q', 'model_optimized.onnx'),
    'sentence-transformers/paraphrase-multilingual-mpnet-base-v2':
        ('xenova/paraphrase-multilingual-mpnet-base-v2', 'onnx/model.onnx'),
}
SEGMENT_VERSION = 1
EMBEDDING_CACHE_MAX_BYTES = 64 * 1024 * 1024
EMBEDDING_CACHE_MAX_ENTRIES = 50000
HISTORY = {'superseded', 'archived', 'retired', 'rejected'}


def pipeline_descriptor():
    """Explicit preparation pins the inference pipeline as well as model files."""
    versions = {}
    for package in ('fastembed', 'tokenizers', 'onnxruntime'):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return {'version': 1, 'packages': versions, 'pooling': 'fastembed-model-defined',
            'normalization': 'python-l2-encoder-and-storage-float32-le-v1',
            'segmentation': SEGMENT_VERSION}


def encoder_signature(config):
    # Include generation even when two prepared generations have identical files.
    # Legacy test/custom encoders are isolated by their complete configuration;
    # LocalEncoder itself refuses legacy real pipelines until explicit prepare.
    identity = {k: v for k, v in config.items() if k != 'path'}
    return digest(canonical({'config': identity, 'runtime_pipeline': pipeline_descriptor()}))


def dimensions_of(config):
    dimensions = config.get('dimensions')
    require(isinstance(dimensions, int) and not isinstance(dimensions, bool) and dimensions > 0,
            'Dimensiones incompatibles.')
    return dimensions


def file_hash(path):
    h = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def normalized(vector):
    values = [float(v) for v in vector]
    require(values and all(math.isfinite(v) for v in values), 'Embedding inválido.')
    norm = math.sqrt(sum(v * v for v in values))
    require(math.isfinite(norm) and norm > 0, 'Embedding vacío o inválido.')
    return [v / norm for v in values]


class LocalEncoder:
    def __init__(self, config):
        require(config.get('pipeline') == pipeline_descriptor(),
                'El pipeline semántico cambió; prepara explícitamente el modelo antes de usarlo.')
        try:
            from fastembed import TextEmbedding
        except ImportError as exc:
            raise BrainError('Componente semántico no instalado: instala second-brain[semantic].') from exc
        self.config = config
        directory = Path(config['path'])
        for name, expected in config['files'].items():
            require((directory / name).is_file() and file_hash(directory / name) == expected,
                    'Modelo local ausente o modificado; prepara de nuevo la búsqueda semántica.')
        self.model = TextEmbedding(model_name=config['model'], specific_model_path=str(directory),
                                   local_files_only=True, threads=2)
        from tokenizers import Tokenizer
        self.tokenizer = Tokenizer.from_str(self.model.model.tokenizer.to_str())
        # Match the actual model token limit, not a guessed character budget.
        self.token_limit = (self.tokenizer.truncation or {}).get('max_length', 128)
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()

    def tokens(self, text):
        return len(self.tokenizer.encode(text).ids)

    def encode(self, texts, query=False):
        for text in texts:
            require(self.tokens(text) <= self.token_limit, 'Texto supera el límite del modelo; acota la consulta.')
        return [normalized(v) for v in self.model.embed(texts, batch_size=16)]


class Semantic:
    def __init__(self, store):
        self.store = store
        self._encoder = None
        self._identity = None
        if store.readonly:
            return
        self.store.db.executescript('''
          CREATE TABLE IF NOT EXISTS semantic_docs(
            generation TEXT, entity TEXT, revision TEXT, count INTEGER,
            PRIMARY KEY(generation,entity));
          CREATE TABLE IF NOT EXISTS semantic_progress(
            generation TEXT, entity TEXT, revision TEXT, ordinal INTEGER,
            PRIMARY KEY(generation,entity));
          CREATE TABLE IF NOT EXISTS semantic_chunks(
            generation TEXT, entity TEXT, revision TEXT, ordinal INTEGER,
            field TEXT, start INTEGER, stop INTEGER, text TEXT, vector BLOB,
            PRIMARY KEY(generation,entity,ordinal));
          CREATE TABLE IF NOT EXISTS semantic_embeddings(
            signature TEXT, text TEXT, dimensions INTEGER, vector BLOB, checksum TEXT,
            PRIMARY KEY(signature,text));
        ''')

    def maintain(self):
        """One bounded local batch per interaction; never download implicitly."""
        if self.store.readonly:
            return self.status()
        enabled = self.store.local('semantic_enabled')
        bundled = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / 'semantic-model'
        try:
            if enabled is not False and not self.config() and not self.store.local('semantic_pending_config') and bundled.is_dir():
                self.prepare(model_path=str(bundled))
            if self.store.local('semantic_enabled') is True:
                return self.index(limit=4, max_chunks=16)
            return self.status()
        except (BrainError, ImportError, OSError, ValueError, RuntimeError) as exc:
            return {**self.status(), 'degraded': True, 'error': str(exc)}

    def config(self):
        return self.store.local('semantic_config')

    def encoder(self, config=None):
        config = config or self.config()
        require(config is not None, 'Prepara primero el modelo semántico.')
        require(config.get('pipeline') == pipeline_descriptor(),
                'El pipeline semántico cambió; prepara explícitamente el modelo antes de usarlo.')
        identity = config['generation']
        if self._encoder is None or self._identity != identity:
            self._encoder = LocalEncoder(config)
            self._identity = identity
        return self._encoder

    def configure(self, enabled=True, scoring=None, cache_enabled=None):
        require(isinstance(enabled, bool), 'enabled debe ser booleano.')
        require(scoring in (None, 'scalar', 'matrix'), 'scoring: scalar o matrix.')
        require(cache_enabled is None or isinstance(cache_enabled, bool), 'cache_enabled debe ser booleano.')
        if enabled:
            self.encoder(self.store.local('semantic_pending_config') or self.config())
        self.store.local('semantic_enabled', enabled)
        if scoring is not None:
            self.store.local('semantic_scoring', scoring)
        if cache_enabled is not None:
            self.store.local('semantic_cache_enabled', cache_enabled)
        return self.status()

    def prepare(self, model=DEFAULT_MODEL, model_path=None):
        require(model in MODELS, 'Modelo semántico no admitido.')
        try:
            from huggingface_hub import HfApi, snapshot_download
            import fastembed  # Verify installed extra before downloading anything.
        except ImportError as exc:
            raise BrainError('Instala el extra semantic antes de preparar el modelo.') from exc
        repo, weights = MODELS[model]
        if model_path is not None:
            directory = Path(model_path).resolve()
            require(directory.is_dir() and (directory / weights).is_file(), 'Carpeta de modelo inválida.')
            revision = 'local-verified-by-sha256'
        else:
            revision = HfApi().model_info(repo).sha
            directory = Path(snapshot_download(repo, revision=revision,
                cache_dir=str(self.store.root / 'semantic-models'),
                allow_patterns=[weights, 'config.json', 'tokenizer.json', 'tokenizer_config.json',
                                'special_tokens_map.json', 'vocab.txt', 'sentencepiece.bpe.model']))
        files = {str(p.relative_to(directory)): file_hash(p) for p in sorted(directory.rglob('*')) if p.is_file()}
        config = {'model': model, 'repository': repo, 'revision': revision, 'path': str(directory),
                  'files': files, 'segment_version': SEGMENT_VERSION,
                  'pipeline': pipeline_descriptor()}
        config['generation'] = digest(canonical({k: v for k, v in config.items() if k != 'path'}))
        # Fully load and smoke-test before replacing the previous configuration.
        encoder = LocalEncoder(config)
        config['dimensions'] = len(encoder.encode(['prueba'])[0])
        self.store.local('semantic_pending_config', config)
        self._encoder, self._identity = encoder, config['generation']
        self.store.local('semantic_enabled', True)
        return self.status()

    def current(self, include_history=True, kinds=None, scope=None):
        where, params = [], []
        if not include_history:
            where.append("coalesce(c.status,'') NOT IN ('superseded','archived','retired','rejected')")
        if kinds:
            where.append('c.kind IN (' + ','.join('?' for _ in kinds) + ')'); params.extend(kinds)
        if scope:
            from .memory import scope_clause
            predicate, values = scope_clause('s.scope', scope)
            where.append('EXISTS(SELECT 1 FROM scopes s WHERE s.entity=c.entity AND '+predicate+')'); params.extend(values)
        sql = 'SELECT c.entity,h.event FROM cards c JOIN heads h ON h.entity=c.entity'
        sql += ' WHERE (SELECT count(*) FROM heads hh WHERE hh.entity=c.entity)=1'
        if where: sql += ' AND ' + ' AND '.join(where)
        return dict(self.store.db.execute(sql + ' ORDER BY c.entity', params).fetchall())

    def status(self):
        config = self.config()
        pending = self.store.local('semantic_pending_config')
        target = pending or config
        pipeline = pipeline_descriptor()
        needs_prepare = not target or target.get('pipeline') != pipeline
        diagnostic = None
        if needs_prepare:
            diagnostic = ('El pipeline semántico cambió; prepara explícitamente el modelo antes de usarlo.'
                          if target else 'Prepara explícitamente el modelo semántico.')
        elif pending and (not config or config.get('pipeline') != pipeline):
            diagnostic = 'Modelo preparado; termina la indexación para activar la búsqueda semántica.'
        current = self.current()
        ready = 0
        if config:
            ready = sum(current.get(r[0]) == r[1] for r in self.store.db.execute(
                'SELECT entity,revision FROM semantic_docs WHERE generation=?', (config['generation'],)))
        return {'enabled': self.store.local('semantic_enabled') is True, 'prepared': bool(config),
                'model': config['model'] if config else None,
                'generation': config['generation'] if config else None,
                'indexed': ready, 'eligible': len(current), 'pending': len(current) - ready,
                'building_model': (pending or {}).get('model'),
                'needs_prepare': bool(needs_prepare), 'diagnostic': diagnostic,
                'network_during_search': False, 'source_of_truth': False,
                'scoring': ('scalar' if self.store.local('semantic_scoring') == 'scalar' or numpy_module() is None else 'matrix'),
                'cache_enabled': self.store.local('semantic_cache_enabled') is not False}

    def _prune_embedding_cache(self, keep_signature=None):
        """FIFO eviction of disposable rows; inspect SQL lengths, never blobs.

        The budget counts UTF-8 text and vector bytes, excluding SQLite/index
        overhead. Call inside the caller's transaction; canonical data and the
        searchable chunk index are entirely independent of this cache.
        """
        if keep_signature is not None:
            self.store.db.execute('DELETE FROM semantic_embeddings WHERE signature<>?', (keep_signature,))
        size_sql = 'coalesce(length(vector),0)+coalesce(length(CAST(text AS BLOB)),0)'
        count, size = self.store.db.execute(
            'SELECT count(*),coalesce(sum(' + size_sql + '),0) FROM semantic_embeddings').fetchone()
        max_count = max(0, EMBEDDING_CACHE_MAX_ENTRIES)
        max_bytes = max(0, EMBEDDING_CACHE_MAX_BYTES)
        if count <= max_count and size <= max_bytes:
            return
        cutoff = None
        for rowid, row_size in self.store.db.execute(
                'SELECT rowid,' + size_sql + ' FROM semantic_embeddings ORDER BY rowid'):
            count -= 1
            size -= row_size
            cutoff = rowid
            if count <= max_count and size <= max_bytes:
                break
        if cutoff is not None:
            self.store.db.execute('DELETE FROM semantic_embeddings WHERE rowid<=?', (cutoff,))

    def segments(self, event, encoder, resume=None):
        p = event['payload']
        fields = [('title', p.get('title', p.get('objective', ''))),
                  ('text' if event['kind'] == 'source' else 'body', p.get('body', p.get('text', '')))]
        # Separate title vectors prevent an enormous title from consuming every body chunk.
        waiting = resume is not None
        for field, text in fields:
            if waiting and field != resume[0]: continue
            if not isinstance(text, str) or not text.strip(): continue
            start = resume[1] if waiting else 0
            waiting = False
            while start < len(text):
                low, high = start + 1, min(len(text), start + 1600)
                require(encoder.tokens(text[start:low]) <= encoder.token_limit, 'Tokenizador no admite el pasaje.')
                while low < high:
                    mid = (low + high + 1) // 2
                    if encoder.tokens(text[start:mid]) <= encoder.token_limit: low = mid
                    else: high = mid - 1
                end = low
                if end < len(text):
                    boundary = max(text.rfind('\n', start + (end-start)//2, end), text.rfind(' ', start + (end-start)//2, end))
                    if boundary > start: end = boundary
                yield field, start, end, text[start:end]
                if end == len(text): break
                start = max(start + 1, end - min(80, (end - start) // 5))

    def index(self, limit=32, max_chunks=128):
        require(isinstance(limit, int) and not isinstance(limit, bool) and 1 <= limit <= 256, 'limit: 1–256 entidades.')
        require(isinstance(max_chunks, int) and not isinstance(max_chunks, bool) and 1 <= max_chunks <= 1024, 'max_chunks: 1–1024.')
        config = self.store.local('semantic_pending_config') or self.config()
        require(config is not None, 'Prepara primero el modelo semántico.')
        encoder = self.encoder(config); generation = config['generation']
        dimensions = dimensions_of(config); signature = encoder_signature(config)
        cache_enabled = self.store.local('semantic_cache_enabled') is not False
        current = self.current()
        old = dict(self.store.db.execute('SELECT entity,revision FROM semantic_docs WHERE generation=?', (generation,)))
        processed = skipped = encoded = processed_chunks = cache_hits = 0
        for entity, revision in current.items():
            if old.get(entity) == revision: continue
            event = self.store.get(entity, revision)
            progress = self.store.db.execute('SELECT revision,ordinal FROM semantic_progress WHERE generation=? AND entity=?', (generation,entity)).fetchone()
            start = progress[1] if progress and progress[0] == revision else 0
            available = max_chunks - processed_chunks
            resume = None
            if start:
                last = self.store.db.execute('SELECT field,start,stop FROM semantic_chunks WHERE generation=? AND entity=? AND ordinal=?', (generation,entity,start-1)).fetchone()
                require(last is not None, 'Progreso semántico incompleto; vuelve a preparar el índice.')
                field_text = event['payload'].get(last[0], event['payload'].get('objective',''))
                next_offset = last[2] if last[2] == len(field_text) else max(last[1]+1,last[2]-min(80,(last[2]-last[1])//5))
                resume = (last[0],next_offset)
            chunks = list(itertools.islice(self.segments(event, encoder, resume), available + 1))
            complete = len(chunks) <= available
            chunks = chunks[:available]
            # Cache only the normalized storage bytes. Re-normalizing a hit
            # would change float32 rounding on every metadata-only revision.
            # cache_hits counts chunk occurrences reused from either persistent
            # cache or another identical text in this batch; encoded_chunks
            # counts inputs actually sent to the encoder after deduplication
            # within each batch.
            blobs, missing, missing_seen = {}, [], set()
            for chunk in chunks:
                text = chunk[3]
                if text in blobs or text in missing_seen:
                    continue
                cached = self.store.db.execute(
                    'SELECT dimensions,vector,checksum FROM semantic_embeddings WHERE signature=? AND text=?',
                    (signature, text)).fetchone() if cache_enabled else None
                if cached and cached[0] == dimensions:
                    try:
                        values = checked_blob(cached[1], dimensions)
                        require(hashlib.sha256(cached[1]).hexdigest() == cached[2], 'Caché inválida.')
                        require(abs(sum(v * v for v in values) - 1.0) < 1e-5,
                                'Caché inválida.')
                        blobs[text] = cached[1]
                    except (BrainError, TypeError, ValueError, struct.error):
                        missing.append(text)
                        missing_seen.add(text)
                else:
                    missing.append(text)
                    missing_seen.add(text)
            vectors = encoder.encode(missing) if missing else []
            require(len(vectors) == len(missing), 'Respuesta incompleta del modelo.')
            require(all(len(v) == dimensions for v in vectors), 'Dimensiones incompatibles.')
            for text, vector in zip(missing, vectors):
                blobs[text] = struct.pack('<%sf' % dimensions, *normalized(vector))
                checked_blob(blobs[text], dimensions)
            encoded += len(missing)
            processed_chunks += len(chunks)
            cache_hits += len(chunks) - len(missing)
            with self.store.transaction():
                self.store.db.executemany('INSERT OR REPLACE INTO semantic_embeddings VALUES(?,?,?,?,?)',
                    [(signature, text, dimensions, blobs[text], hashlib.sha256(blobs[text]).hexdigest())
                     for text in missing] if cache_enabled else [])
                latest = self.store.local('semantic_pending_config') or self.config()
                committed = self.store.db.execute('SELECT revision FROM semantic_docs WHERE generation=? AND entity=?',(generation,entity)).fetchone()
                latest_progress = self.store.db.execute('SELECT revision,ordinal FROM semantic_progress WHERE generation=? AND entity=?',(generation,entity)).fetchone()
                progress_changed = (tuple(progress) if progress else None) != (tuple(latest_progress) if latest_progress else None)
                if self.store.heads(entity) != [revision] or latest['generation'] != generation or progress_changed or (committed and committed[0] == revision):
                    skipped += 1
                else:
                    if start == 0:
                        self.store.db.execute('DELETE FROM semantic_chunks WHERE generation=? AND entity=?', (generation, entity))
                    self.store.db.executemany('INSERT OR REPLACE INTO semantic_chunks VALUES(?,?,?,?,?,?,?,?,?)',
                        [(generation, entity, revision, start+n, *chunk, blobs[chunk[3]])
                         for n, chunk in enumerate(chunks)])
                    self.store.db.execute('INSERT OR REPLACE INTO semantic_progress VALUES(?,?,?,?)', (generation,entity,revision,start+len(chunks)))
                    if complete:
                        self.store.db.execute('INSERT OR REPLACE INTO semantic_docs VALUES(?,?,?,?)', (generation, entity, revision, start+len(chunks)))
                        self.store.db.execute('DELETE FROM semantic_progress WHERE generation=? AND entity=?', (generation,entity))
                        processed += 1
            if processed + skipped >= limit or processed_chunks >= max_chunks: break
        with self.store.transaction():
            current = self.current()
            cached_entities = {r[0] for table in ('semantic_docs','semantic_chunks','semantic_progress') for r in self.store.db.execute('SELECT entity FROM '+table)}
            for entity in cached_entities - set(current):
                for table in ('semantic_docs', 'semantic_chunks', 'semantic_progress'):
                    self.store.db.execute('DELETE FROM '+table+' WHERE entity=?', (entity,))
            ready = dict(self.store.db.execute('SELECT entity,revision FROM semantic_docs WHERE generation=?', (generation,)))
            pending = self.store.local('semantic_pending_config')
            remaining = sum(ready.get(entity) != revision for entity,revision in current.items())
            if remaining == 0 and pending and pending['generation'] == generation:
                self.store.local('semantic_config', config)
                self.store.db.execute("DELETE FROM local WHERE key='semantic_pending_config'")
                for table in ('semantic_docs','semantic_chunks','semantic_progress'):
                    self.store.db.execute('DELETE FROM '+table+' WHERE generation<>?', (generation,))
                self._prune_embedding_cache(keep_signature=signature)
            else:
                self._prune_embedding_cache()
        return {**self.status(), 'processed': processed, 'processed_chunks': processed_chunks,
                'encoded_chunks': encoded, 'cache_hits': cache_hits,
                'skipped_changed': skipped, 'build_pending': remaining}

    def rebuild(self):
        """Discard only derived vectors/progress, never canonical events or originals."""
        with self.store.transaction():
            for table in ('semantic_docs','semantic_chunks','semantic_progress','semantic_embeddings'):
                self.store.db.execute('DELETE FROM '+table)
        return {**self.status(), 'next': 'Continúa con semantic_index; texto sigue disponible.'}

    def candidates(self, queries, include_history=False, kinds=None, scope=None):
        encoder = self.encoder(); config = self.config()
        current = self.current(include_history, kinds, scope)
        # Ignore blank variants but preserve phrases instead of splitting them into OR words.
        queries = [q.strip() for q in queries if q.strip()]
        if not queries: return [], self.status()
        dimensions = dimensions_of(config)
        encoded_queries = encoder.encode(queries, query=True)
        require(len(encoded_queries) == len(queries), 'Respuesta incompleta del modelo.')
        vectors = checked_queries(encoded_queries, dimensions)
        mode = self.store.local('semantic_scoring')
        require(mode in (None, 'scalar', 'matrix'), 'semantic_scoring: scalar o matrix.')
        rows = self.store.db.execute('SELECT sc.entity,sc.revision,sc.field,sc.start,sc.stop,sc.text,sc.ordinal,sc.vector FROM semantic_chunks sc JOIN semantic_docs d ON d.generation=sc.generation AND d.entity=sc.entity AND d.revision=sc.revision WHERE sc.generation=?', (config['generation'],))
        eligible = (row for row in rows if current.get(row[0]) == row[1])
        scores = {}

        def exact(item, blob=None):
            if item['error']:
                if blob is None:
                    row = item['row']
                    stored = self.store.db.execute(
                        'SELECT vector FROM semantic_chunks WHERE generation=? AND entity=? AND revision=? AND ordinal=?',
                        (config['generation'], row[0], row[1], row[6])).fetchone()
                    require(stored is not None, 'El índice cambió durante la búsqueda; repite la consulta.')
                    blob = stored[0]
                item['score'] = scalar_score(vectors, blob, dimensions)
                item['error'] = 0.0

        for row, score, error in scored_blocks(eligible, vectors, dimensions, matrix=mode != 'scalar'):
            # Keep only winner metadata, never one vector blob per entity.
            item = {'row': tuple(row[:-1]), 'score': score, 'error': error}
            previous = scores.get(row[0])
            if previous is not None:
                # Preserve the first passage on exact ties, just as the original
                # strict > update did. Resolve uncertain comparisons in scalar.
                if abs(previous['score'] - score) <= previous['error'] + error:
                    exact(previous); exact(item, row[-1])
                if item['score'] <= previous['score']:
                    continue
            scores[row[0]] = item
        ordered = sorted(scores.values(), key=lambda item: -(item['score'] + item['error']))
        # Connected overlapping intervals include every possibly reordered pair.
        # Disjoint groups are already provably in the scalar order.
        offset = 0
        while offset < len(ordered):
            end = offset + 1
            lower = ordered[offset]['score'] - ordered[offset]['error']
            while end < len(ordered) and ordered[end]['score'] + ordered[end]['error'] >= lower:
                lower = min(lower, ordered[end]['score'] - ordered[end]['error'])
                end += 1
            if end - offset > 1:
                for item in ordered[offset:end]:
                    exact(item)
            offset = end
        result = []
        for item in sorted(ordered, key=lambda x: (-x['score'], x['row'][0])):
            entity, revision, field, start, stop, text, ordinal = item['row']
            result.append({'entity': entity, 'revision': revision, 'score': item['score'],
                'excerpt': text[:600], 'passage': {'field': field, 'offset': start, 'end': stop, 'access': 'excerpt'}})
        return result, self.status()
