"""Bounded, disposable cache for deterministic text extraction, never originals."""
import json

from .store import canonical, digest


class ExtractionCache:
    def __init__(self, store):
        self.store = store
        store.db.execute('CREATE TABLE IF NOT EXISTS extraction_cache (key TEXT PRIMARY KEY, payload TEXT NOT NULL, checksum TEXT NOT NULL, used INTEGER NOT NULL)')

    def clear(self):
        self.store.db.execute('DELETE FROM extraction_cache')

    def get(self, original_hash, mime, signature):
        key = digest(canonical([original_hash, mime, signature]))
        if self.store.local('extraction_cache_enabled') is False: return key, None
        row = self.store.db.execute('SELECT payload,checksum FROM extraction_cache WHERE key=?', (key,)).fetchone()
        if row:
            try:
                value = json.loads(row[0])
                if (digest(row[0].encode()) == row[1] and isinstance(value, dict) and
                        isinstance(value.get('text'), str) and isinstance(value.get('method'), str)):
                    return key, value
            except (ValueError, TypeError):
                pass
            self.store.db.execute('DELETE FROM extraction_cache WHERE key=?', (key,))
        return key, None

    def put(self, key, text, method):
        if self.store.local('extraction_cache_enabled') is False: return
        payload = canonical({'text': text, 'method': method}).decode()
        if len(payload.encode()) > 6_000_000: return
        with self.store.transaction():
            sequence = self.store.db.execute('SELECT coalesce(max(used),0)+1 FROM extraction_cache').fetchone()[0]
            self.store.db.execute('INSERT OR REPLACE INTO extraction_cache VALUES(?,?,?,?)',
                                  (key, payload, digest(payload.encode()), sequence))
            while True:
                count, size = self.store.db.execute('SELECT count(*), coalesce(sum(length(CAST(payload AS BLOB))),0) FROM extraction_cache').fetchone()
                if count <= 128 and size <= 32_000_000: break
                self.store.db.execute('DELETE FROM extraction_cache WHERE key=(SELECT key FROM extraction_cache ORDER BY used,key LIMIT 1)')
