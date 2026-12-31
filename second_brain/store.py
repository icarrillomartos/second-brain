"""Immutable revisions, transactional local state and explicit concurrent heads.

SQLite is the local transaction boundary. Portable event bundles are the sync and
recovery format; Markdown is an inspectable projection, never a silently merged DB.
"""
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import uuid
from .portability import lock_file, replace_file
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path


class BrainError(Exception):
    """A recoverable domain error, suitable for a conversational explanation."""

    def __init__(self, message, *, code="invalid_input", field=None, recoverable=True, next_operation=None):
        super().__init__(message)
        self.code, self.field = code, field
        self.recoverable, self.next_operation = recoverable, next_operation

    def as_dict(self):
        return {"code": self.code, "field": self.field, "why": str(self),
                "recoverable": self.recoverable, "next_operation": self.next_operation}


class Conflict(BrainError):
    def __init__(self, message, **kwargs):
        super().__init__(message, code="conflict", next_operation="context.get", **kwargs)


def require(condition, message, **details):
    if not condition:
        raise BrainError(message, **details)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".pending-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        replace_file(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def blob_ids(value):
    if isinstance(value, dict):
        if "$blob" in value:
            yield value["$blob"]
        for key, item in value.items():
            if key != "$blob":
                yield from blob_ids(item)
    elif isinstance(value, list):
        for item in value:
            yield from blob_ids(item)


KINDS = {"source", "note", "job", "evidence", "receipt", "feedback", "preference", "capability", "usage", "profile", "observation", "signal"}
SEARCH_KINDS = ("note", "source", "preference", "job", "capability")
INDEX_VERSION = 3
INDEX_TABLES = ("search", "topics", "links", "cards", "scopes", "cites")


class Store:
    def __init__(self, root, readonly=False):
        self.readonly = readonly
        self.root = Path(root).resolve()
        path = self.root / "instance.json"
        require(path.is_file(), "Esta instancia aún no está preparada. Usa el asistente de instalación.")
        self.config = json.loads(path.read_text(encoding="utf-8"))
        require(self.config.get("schema") == 1, "Versión de instancia no compatible; no se ha modificado.")
        self.vault = Path(self.config["vault"]).resolve()
        db_path = self.root / "state.sqlite3"
        self.db = sqlite3.connect(db_path.as_uri() + "?mode=ro" if readonly else str(db_path),
                                  uri=readonly, timeout=15, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        if readonly:
            self.db.execute("PRAGMA query_only=ON")
            return  # never initialize, migrate, reindex or clean while querying
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, entity TEXT NOT NULL,
            kind TEXT NOT NULL, document TEXT NOT NULL, at TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS heads(entity TEXT NOT NULL, event TEXT NOT NULL REFERENCES events(id),
            PRIMARY KEY(entity,event));
          CREATE TABLE IF NOT EXISTS outbox(event TEXT PRIMARY KEY REFERENCES events(id),
            attempts INTEGER NOT NULL DEFAULT 0, error TEXT, acknowledged TEXT);
          CREATE TABLE IF NOT EXISTS local(key TEXT PRIMARY KEY,value TEXT NOT NULL);
          CREATE INDEX IF NOT EXISTS events_entity ON events(entity);
          CREATE INDEX IF NOT EXISTS events_kind ON events(kind);
          CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(entity UNINDEXED, title, body, tags,
            tokenize='unicode61 remove_diacritics 2');
          CREATE TABLE IF NOT EXISTS topics(topic TEXT NOT NULL,entity TEXT NOT NULL, PRIMARY KEY(topic,entity));
          CREATE INDEX IF NOT EXISTS topics_entity ON topics(entity);
          CREATE TABLE IF NOT EXISTS links(source TEXT NOT NULL,target TEXT NOT NULL,relation TEXT NOT NULL,reason TEXT NOT NULL);
          CREATE INDEX IF NOT EXISTS links_source ON links(source);
          CREATE INDEX IF NOT EXISTS links_target ON links(target);
          CREATE TABLE IF NOT EXISTS cards(entity TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT);
          CREATE TABLE IF NOT EXISTS scopes(scope TEXT NOT NULL, entity TEXT NOT NULL, PRIMARY KEY(scope,entity));
          CREATE INDEX IF NOT EXISTS scopes_entity ON scopes(entity);
          CREATE TABLE IF NOT EXISTS cites(note TEXT NOT NULL, source TEXT NOT NULL, revision TEXT NOT NULL, PRIMARY KEY(note,source));
          CREATE INDEX IF NOT EXISTS cites_source ON cites(source);
          CREATE TABLE IF NOT EXISTS pending_objects(blob TEXT PRIMARY KEY, event TEXT NOT NULL, since TEXT NOT NULL,
            reason TEXT NOT NULL DEFAULT 'missing');
          CREATE TABLE IF NOT EXISTS leases(entity TEXT PRIMARY KEY, holder TEXT NOT NULL, device TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '', until TEXT NOT NULL);
        """)
        if self.local("index_version") != INDEX_VERSION:
            with self.transaction():
                for table in INDEX_TABLES:
                    self.db.execute("DELETE FROM " + table)
                for event in self.all():
                    self._index(event, clear_existing=False)
                self.local("index_version", INDEX_VERSION)

    @classmethod
    def create(cls, root, vault=None, instance_id=None):
        root = Path(root).resolve()
        root.mkdir(parents=True, exist_ok=True)
        with open(root / ".init.lock", "a+b") as lock:
            lock_file(lock)
            if (root / "instance.json").exists():
                return cls(root)
            require(not [p for p in root.iterdir() if p.name != ".init.lock"], "La carpeta no está vacía; selecciona otra o recupera su instancia.")
            vault = Path(vault or root.with_name(root.name + "-originales")).resolve()
            require(vault != root and root not in vault.parents and vault not in root.parents,
                    "Los originales necesitan un almacén separado de la instancia, y la instancia no puede vivir dentro de él (Dropbox copiaría la base de datos abierta).")
            vault.mkdir(parents=True, exist_ok=True)
            config = {"schema": 1, "instance": instance_id or str(uuid.uuid4()), "device": str(uuid.uuid4()),
                      "vault": str(vault), "created": now(), "sync": {"enabled": False},
                      "delivery_policy": "vault", "learning_policy": "v2"}
            atomic(root / "instance.json", canonical(config))
            # Keep initialization serialized until SQLite schema/WAL exist too.
            return cls(root)

    def close(self):
        self.db.close()

    @contextmanager
    def snapshot(self):
        """One read transaction across a compound query; no maintenance side effects."""
        nested = self.db.in_transaction
        if not nested:
            self.db.execute("BEGIN")
        try:
            yield
        finally:
            if not nested:
                self.db.execute("ROLLBACK")

    def integrity(self):
        """Check a fresh read snapshot, including all reported failures.

        SQLite 3.54.0 reproduced a stale FTS5 checksum in an already-open
        connection after another connection committed. A fresh connection and
        a subsequent MATCH both read the correct index. Do not rebuild or hide
        errors: independently inspect the persisted state without stale caches.
        """
        connection = sqlite3.connect((self.root / "state.sqlite3").as_uri() + "?mode=ro", uri=True, timeout=15)
        try:
            connection.execute("BEGIN")
            results = [row[0] for row in connection.execute("PRAGMA integrity_check")]
            return "ok" if results == ["ok"] else "; ".join(results)
        except sqlite3.DatabaseError as exc:
            return "SQLite: " + str(exc)
        finally:
            connection.close()

    @contextmanager
    def transaction(self):
        require(not self.readonly, "La sesión solo admite consultas.", code="read_only")
        nested = self.db.in_transaction
        savepoint = "sb_" + uuid.uuid4().hex
        self.db.execute("SAVEPOINT " + savepoint if nested else "BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("RELEASE SAVEPOINT " + savepoint if nested else "COMMIT")
        except BaseException:
            if nested:
                self.db.execute("ROLLBACK TO SAVEPOINT " + savepoint)
                self.db.execute("RELEASE SAVEPOINT " + savepoint)
            else:
                self.db.execute("ROLLBACK")
            raise

    def heads(self, entity):
        return sorted(r[0] for r in self.db.execute("SELECT event FROM heads WHERE entity=?", (entity,)))

    def event(self, event_id):
        row = self.db.execute("SELECT document FROM events WHERE id=?", (event_id,)).fetchone()
        require(row is not None, "Revisión desconocida: " + str(event_id))
        return {"id": event_id, **json.loads(row[0])}

    def get(self, entity, revision=None):
        heads = self.heads(entity)
        if revision:
            event = self.event(revision)
            require(event["entity"] == entity, "La revisión corresponde a otra identidad.")
            return event
        require(heads, "No se ha encontrado: " + entity)
        if len(heads) != 1:
            raise Conflict("Hay versiones divergentes de " + entity + "; ambas están conservadas. Elige o reconcilia antes de usarla.")
        return self.event(heads[0])

    def all(self, kind=None):
        rows = self.db.execute("SELECT h.entity FROM heads h JOIN events e ON e.id=h.event WHERE (? IS NULL OR e.kind=?) AND h.entity IN (SELECT entity FROM heads GROUP BY entity HAVING count(*)=1) ORDER BY e.rowid", (kind, kind))
        result = []
        for row in rows:
            event = self.get(row[0])
            if kind is None or event["kind"] == kind:
                result.append(event)
        return result

    def history(self, entity):
        return [self.event(r[0]) for r in self.db.execute("SELECT id FROM events WHERE entity=? ORDER BY rowid", (entity,))]

    def put_blob(self, data):
        require(not self.readonly, "La sesión solo admite consultas.", code="read_only")
        require(isinstance(data, bytes), "El original debe conservarse como bytes.")
        with tempfile.TemporaryDirectory(prefix=".resource-input-", dir=str(self.root)) as folder:
            path = Path(folder) / "input"
            path.write_bytes(data)
            return self.put_blob_file(path)

    def put_blob_file(self, path, max_bytes=None, cancel=None, allow_pending=True):
        from .resources import LocalResources
        return LocalResources(self).put_file(path, max_bytes=max_bytes, cancel=cancel, allow_pending=allow_pending)

    def verify_blob(self, ref):
        from .resources import LocalResources
        return LocalResources(self).verify(ref)

    def materialize_blob(self, ref, destination, cancel=None):
        from .resources import LocalResources
        return LocalResources(self).materialize(ref, destination, cancel=cancel)

    def promote_pending(self, limit=20):
        from .resources import LocalResources
        return LocalResources(self).promote_pending(limit)

    def blob_path(self, value):
        require(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value), "Identificador de original inválido.")
        path = self.vault / "objects" / value[:2] / value
        require(self.vault in path.resolve().parents, "Ruta de original fuera del almacén.")
        return path

    def read_blob(self, ref):
        # Compatibility API for consumers needing bytes. Capture/materialization
        # and integrity checks use streaming methods instead.
        return self.verify_blob(ref).read_bytes()

    def put(self, entity, kind, payload, expected=None):
        return self.batch([(entity, kind, payload, expected)])[0]

    def batch(self, writes):
        result = []
        with self.transaction():
            for entity, kind, payload, expected in writes:
                heads = self.heads(entity)
                expect = [] if expected is None else ([expected] if isinstance(expected, str) else sorted(expected))
                if heads != expect:
                    raise Conflict("La versión de " + entity + " cambió. Recupera antes de escribir; no se ha sobrescrito.")
                doc = {"schema": 1, "instance": self.config["instance"], "entity": entity, "kind": kind,
                       "parents": heads, "at": now(), "device": self.config["device"], "payload": payload}
                event_id = digest(canonical(doc))
                self._insert(event_id, doc, local=True)
                result.append({"id": event_id, **doc})
        return result

    def _insert(self, event_id, doc, local=False, require_objects=True):
        require(set(doc) == {"schema", "instance", "entity", "kind", "parents", "at", "device", "payload"}, "Evento con esquema desconocido.")
        require(doc["schema"] == 1 and doc["instance"] == self.config["instance"], "El paquete pertenece a otra instancia o versión.")
        require(event_id == digest(canonical(doc)), "Evento alterado; la huella no coincide.")
        require(doc["kind"] in KINDS and isinstance(doc["payload"], dict), "Tipo de evento no admitido.")
        require(isinstance(doc["entity"], str) and 0 < len(doc["entity"]) <= 240, "Identidad inválida.")
        require(isinstance(doc["parents"], list) and len(set(doc["parents"])) == len(doc["parents"]), "Padres inválidos.")
        require(len(canonical(doc)) <= 8_000_000, "Evento demasiado grande. Guarda archivos como originales.")
        if self.db.execute("SELECT 1 FROM events WHERE id=?", (event_id,)).fetchone():
            return
        for parent in doc["parents"]:
            old = self.event(parent)
            require(old["entity"] == doc["entity"] and old["kind"] == doc["kind"], "Linaje de evento incoherente.")
        for value in blob_ids(doc["payload"]):
            path = self.blob_path(value)
            if self.db.execute("SELECT 1 FROM pending_objects WHERE blob=?", (value,)).fetchone():
                # An original already declared pending may be cited again by later revisions (a
                # checkpoint, an approval, a new draft): continuing the work must not need its bytes.
                if path.is_file() and self._blob_matches(path, value):
                    self.db.execute("DELETE FROM pending_objects WHERE blob=?", (value,))
                continue
            if require_objects:
                verified = self.verify_blob(value)
                if verified != path:
                    self.db.execute("INSERT OR IGNORE INTO pending_objects VALUES(?,?,?,?)",
                                    (value, event_id, now(), "vault_unavailable"))
            elif path.is_file() and self._blob_matches(path, value):
                continue
            else:
                # Two channels: the event (text) travels by Git; its original arrives by the shared
                # folder on its own schedule. Record what is missing or damaged instead of pretending.
                self.db.execute("INSERT OR IGNORE INTO pending_objects VALUES(?,?,?,?)",
                                (value, event_id, now(), "hash_mismatch" if path.is_file() else "missing"))
        first_revision = not self.db.execute("SELECT 1 FROM events WHERE entity=? LIMIT 1", (doc["entity"],)).fetchone()
        self.db.execute("INSERT INTO events VALUES(?,?,?,?,?)", (event_id, doc["entity"], doc["kind"], canonical(doc).decode(), doc["at"]))
        for parent in doc["parents"]:
            self.db.execute("DELETE FROM heads WHERE entity=? AND event=?", (doc["entity"], parent))
        self.db.execute("INSERT INTO heads VALUES(?,?)", (doc["entity"], event_id))
        self._index(doc, clear_existing=not first_revision)
        if local:
            self.db.execute("INSERT INTO outbox(event) VALUES(?)", (event_id,))

    def _index(self, doc, clear_existing=True):
        """Rebuildable projections of one entity: text, scopes, topics, explicit links, citations."""
        entity = doc["entity"]
        # A first revision has no projection to remove. In particular FTS5's
        # unindexed identity lookup must not scan the full corpus for each insert.
        if clear_existing:
            for table, column in (("search", "entity"), ("topics", "entity"), ("links", "source"), ("cards", "entity"), ("scopes", "entity"), ("cites", "note")):
                self.db.execute("DELETE FROM " + table + " WHERE " + column + "=?", (entity,))
        if len(self.heads(entity)) != 1:
            return
        p = doc["payload"]
        if doc["kind"] in SEARCH_KINDS:
            self.db.execute("INSERT INTO search VALUES(?,?,?,?)", (entity, p.get("title", p.get("objective", "")),
                p.get("body", p.get("text", "")), " ".join(p.get("topics", []) + p.get("aliases", []))))
            self.db.execute("INSERT INTO cards VALUES(?,?,?)", (entity, doc["kind"], p.get("status")))
            scope = p.get("scope") if isinstance(p.get("scope"), list) else []
            self.db.executemany("INSERT OR IGNORE INTO scopes VALUES(?,?)", [(s, entity) for s in scope if isinstance(s, str)])
        if p.get("status") not in {"superseded", "archived", "retired"}:
            self.db.executemany("INSERT OR IGNORE INTO topics VALUES(?,?)", [(t, entity) for t in p.get("topics", [])])
        self.db.executemany("INSERT INTO links VALUES(?,?,?,?)", [(entity, x["entity"], x["relation"], x.get("reason", "")) for x in p.get("links", [])])
        self.db.executemany("INSERT INTO links VALUES(?,?,?,?)", [(entity, x["entity"], "depends_on", x.get("reason", "")) for x in p.get("depends_on", [])])
        self.db.executemany("INSERT OR IGNORE INTO cites VALUES(?,?,?)", [(entity, x["entity"], x.get("revision", "")) for x in p.get("provenance", [])
                            if isinstance(x, dict) and x.get("entity")])

    def export_events(self, ids=None):
        if ids is None:
            return [self.event(row[0]) for row in self.db.execute("SELECT id FROM events ORDER BY rowid")]
        wanted = set(ids)
        return [self.event(row[0]) for row in self.db.execute("SELECT id FROM events ORDER BY rowid") if row[0] in wanted]

    def event_dependency_closure(self, ids):
        """Immutable parent and explicit revision closure, in insertion order."""
        found, queue = set(), list(ids)
        def revisions(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if key in {"revision", "source_revision", "job_revision", "contract_revision"} and isinstance(item, str):
                        if self.db.execute("SELECT 1 FROM events WHERE id=?", (item,)).fetchone():
                            yield item
                    else:
                        yield from revisions(item)
            elif isinstance(value, list):
                for item in value:
                    yield from revisions(item)
        while queue:
            identity = queue.pop()
            if identity in found:
                continue
            event = self.event(identity)
            found.add(identity)
            queue.extend(event["parents"])
            queue.extend(revisions(event["payload"]))
        return self.export_events(found)

    @staticmethod
    def _blob_matches(path, value):
        from .resources import hash_file
        return hash_file(path)[0] == value

    def import_events(self, events, require_objects=True):
        pending = {e["id"]: {k: v for k, v in e.items() if k != "id"} for e in events}
        with self.transaction():
            while pending:
                ready = [key for key, e in pending.items() if all(self.db.execute("SELECT 1 FROM events WHERE id=?", (p,)).fetchone() for p in e["parents"])]
                require(ready, "Paquete incompleto o cíclico: faltan revisiones anteriores.")
                for key in ready:
                    self._insert(key, pending.pop(key), require_objects=require_objects)
        return self.conflicts()

    def pending_objects(self):
        """Originals cited by stored events that have not reached the local vault yet; verified on each call."""
        rows = self.db.execute("SELECT blob, event, since, reason FROM pending_objects ORDER BY since").fetchall()
        still = []
        for blob, event, since, reason in rows:
            path = self.blob_path(blob)
            if path.is_file() and self._blob_matches(path, blob):
                if not self.readonly:
                    self.db.execute("DELETE FROM pending_objects WHERE blob=?", (blob,))
            else:
                still.append({"blob": blob, "event": event, "since": since, "reason": "hash_mismatch" if path.is_file() else "missing"})
        return still

    def is_pending(self, blob):
        return self.db.execute("SELECT 1 FROM pending_objects WHERE blob=?", (blob,)).fetchone() is not None

    def verify_objects(self, events):
        """Every original cited by these events must exist in the vault with its hash (R4, R5)."""
        problems, seen = [], set()
        for e in events:
            for value in blob_ids(e["payload"]):
                if value in seen:
                    continue
                seen.add(value)
                path = self.blob_path(value)
                if not path.is_file():
                    problems.append({"blob": value, "event": e["id"], "reason": "missing"})
                elif not self._blob_matches(path, value):
                    problems.append({"blob": value, "event": e["id"], "reason": "hash_mismatch"})
        return problems

    # Light optional leases for parallel sessions on one instance: a warning, never a lock.
    def lease(self, entity, holder, ttl_seconds=900, note=""):
        require(isinstance(entity, str) and entity.strip() and isinstance(holder, str) and holder.strip(), "Indica entidad y titular.")
        require(type(ttl_seconds) is int and 1 <= ttl_seconds <= 86400, "La reserva dura entre 1 segundo y 24 horas.")
        with self.transaction():
            self._expire_leases()
            row = self.db.execute("SELECT holder, device, note, until FROM leases WHERE entity=?", (entity,)).fetchone()
            until = (datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)).isoformat()
            if row and row[0] != holder:
                return {"entity": entity, "granted": False, "held_by": row[0], "device": row[1], "note": row[2], "until": row[3],
                        "authority": "warning_only", "next": "Otra sesión trabaja sobre esta entidad; coordina o continúa sabiendo que habrá que reconciliar."}
            self.db.execute("INSERT OR REPLACE INTO leases VALUES(?,?,?,?,?)", (entity, holder, self.config["device"], note or "", until))
        return {"entity": entity, "granted": True, "holder": holder, "until": until, "authority": "warning_only"}

    def release_lease(self, entity, holder):
        cursor = self.db.execute("DELETE FROM leases WHERE entity=? AND holder=?", (entity, holder))
        return {"entity": entity, "released": cursor.rowcount > 0}

    def leases(self, holder=None):
        if not self.readonly:
            self._expire_leases()
        rows = self.db.execute("SELECT entity, holder, device, note, until FROM leases WHERE until>=? ORDER BY until", (now(),)).fetchall()
        return [{"entity": r[0], "holder": r[1], "device": r[2], "note": r[3], "until": r[4], "mine": r[1] == holder} for r in rows]

    def _expire_leases(self):
        self.db.execute("DELETE FROM leases WHERE until < ?", (now(),))

    def conflicts(self):
        return {r[0]: self.heads(r[0]) for r in self.db.execute("SELECT entity FROM heads GROUP BY entity HAVING count(*)>1")}

    def local(self, key, value=None):
        if value is not None:
            require(not self.readonly, "La sesión solo admite consultas.", code="read_only")
            self.db.execute("INSERT OR REPLACE INTO local VALUES(?,?)", (key, canonical(value).decode()))
        row = self.db.execute("SELECT value FROM local WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def projection(self, destination=None):
        """Export a fresh portable, navigable view; never overwrite a human edit."""
        folder = Path(destination or self.root / "exports" / str(uuid.uuid4())).resolve()
        require(not folder.exists(), "La carpeta de exportación ya existe; no se sobrescribe.")
        folder.mkdir(parents=True)
        rows = self.all()
        filenames = {e["entity"]: digest(e["entity"].encode())[:20] + ".md" for e in rows}
        index = ["# Second Brain · memoria y encargos", "", "Vista exportada; la historia completa está en events.json.", ""]
        for e in rows:
            p = e["payload"]
            meta = {"id": e["entity"], "revision": e["id"], "kind": e["kind"], "at": e["at"], "metadata": p}
            links = []
            for link in p.get("links", []):
                if link.get("entity") in filenames:
                    links.append("- [" + link["entity"] + "](" + filenames[link["entity"]] + "): " + link.get("reason", ""))
            text = "---\n" + json.dumps(meta, ensure_ascii=False, indent=2) + "\n---\n\n# " + p.get("title", e["entity"]) + "\n\n" + p.get("body", p.get("text", "")) + "\n\n" + "\n".join(links)
            atomic(folder / filenames[e["entity"]], text.encode())
            index.append("- [" + e["entity"] + "](" + filenames[e["entity"]] + ")")
        atomic(folder / "index.md", "\n".join(index).encode())
        atomic(folder / "events.json", canonical(self.export_events()))
        return str(folder)
