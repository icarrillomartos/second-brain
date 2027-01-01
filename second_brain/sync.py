"""Immutable object/event replication. Never sync or merge the live SQLite file."""
from .portability import lock_file, publish_file, publish_bytes
import json
import os
import shutil
import sys
import subprocess
import threading
import sqlite3
import tempfile
import time
from pathlib import Path
from .store import BrainError, Store, atomic, blob_ids, canonical, now, require


def write_once(path, data):
    """Concurrent writers of the same hash must agree; no mutable last-write-wins."""
    path = Path(path)
    if path.exists():
        require(path.read_bytes() == data, "Conflicto de bytes remotos: " + path.name)
        return
    try:
        publish_bytes(path, data)
    except FileExistsError:
        require(path.read_bytes() == data, "Conflicto de bytes remotos: " + path.name)


def _file_hash(path, deadline=None):
    value = __import__("hashlib").sha256()
    with Path(path).open("rb") as stream:
        while True:
            require(deadline is None or time.monotonic() < deadline,
                    "Se agotó el presupuesto de 120 segundos de sincronización.")
            block = stream.read(1024 * 1024)
            if not block:
                break
            value.update(block)
    return value.hexdigest()


def write_once_file(path, source, expected, deadline=None):
    """Publish a large content-addressed file without loading it into memory."""
    path, source = Path(path), Path(source)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        require(_file_hash(path, deadline) == expected, "Conflicto de bytes remotos: " + path.name)
        return
    fd, temporary = tempfile.mkstemp(prefix=".pending-", dir=str(path.parent))
    try:
        value = __import__("hashlib").sha256()
        with source.open("rb") as incoming, os.fdopen(fd, "wb") as outgoing:
            while True:
                require(deadline is None or time.monotonic() < deadline,
                        "Se agotó el presupuesto de 120 segundos de sincronización.")
                block = incoming.read(1024 * 1024)
                if not block:
                    break
                value.update(block)
                outgoing.write(block)
            outgoing.flush()
            os.fsync(outgoing.fileno())
        require(value.hexdigest() == expected, "Original local alterado: " + expected)
        try:
            publish_file(temporary, path)
        except FileExistsError:
            require(_file_hash(path, deadline) == expected, "Conflicto de bytes remotos: " + path.name)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class FolderRemote:
    def __init__(self, path, instance):
        self.path = Path(path).expanduser().resolve()
        self.instance = instance

    def checked(self, *parts):
        path = self.path.joinpath(*parts)
        require(not path.is_symlink() and self.path in path.resolve().parents, "La ruta remota no permanece dentro del almacén dedicado.")
        return path

    def prepare(self):
        self.path.mkdir(parents=True, exist_ok=True)
        marker = self.checked("identity.json")
        require(marker.exists() or not any(self.path.iterdir()), "Elige una carpeta remota vacía y dedicada a esta instancia.")
        identity = canonical({"schema": 1, "instance": self.instance})
        # O_EXCL makes selecting this folder for two different instances fail.
        try:
            fd = os.open(str(marker), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as file:
                file.write(identity); file.flush(); os.fsync(file.fileno())
        except FileExistsError:
            pass
        require(marker.read_bytes() == identity, "El remoto pertenece a otra instancia; no se ha sobrescrito.")

    def put(self, events, store, objects=True, deadline=None):
        self.prepare()
        # Publish objects first, then events. A reader never has to guess success.
        # With objects=False (Git channel) only text events travel; originals stay in the vault.
        if objects:
            for e in events:
                require(deadline is None or time.monotonic() < deadline,
                        "Se agotó el presupuesto de 120 segundos de sincronización.")
                for value in blob_ids(e["payload"]):
                    write_once_file(self.checked("objects", value[:2], value), store.blob_path(value), value, deadline)
        for e in events:
            require(deadline is None or time.monotonic() < deadline,
                    "Se agotó el presupuesto de 120 segundos de sincronización.")
            write_once(self.checked("events", e["id"] + ".json"), canonical(e))

    def load(self, store, objects=True, unknown_only=False, limit=None, deadline=None):
        self.prepare()
        self.load_more = False
        paths = sorted((self.path / "events").glob("*.json"))
        events = []
        if unknown_only:
            found = {}
            class OverLimit(Exception):
                pass
            def read_one(event_id, candidate, visiting):
                require(deadline is None or time.monotonic() < deadline,
                        "Se agotó el presupuesto de 120 segundos de sincronización.")
                if event_id in candidate or event_id in found or store.db.execute("SELECT 1 FROM events WHERE id=?", (event_id,)).fetchone():
                    return
                require(event_id not in visiting, "Paquete remoto cíclico.")
                path = self.checked("events", event_id + ".json")
                require(path.is_file() and not path.is_symlink(), "Falta una revisión anterior: " + event_id)
                require(path.stat().st_size <= 8_000_000, "Evento remoto demasiado grande.")
                e = json.loads(path.read_text(encoding="utf-8"))
                require(path.name == e["id"] + ".json", "Nombre de evento remoto incoherente.")
                visiting.add(event_id)
                for parent in e.get("parents", []):
                    read_one(parent, candidate, visiting)
                visiting.remove(event_id)
                candidate[event_id] = e
                if limit is not None and len(found) + len(candidate) > limit:
                    raise OverLimit()
            for path in paths:
                require(deadline is None or time.monotonic() < deadline,
                        "Se agotó el presupuesto de 120 segundos de sincronización.")
                event_id = path.name[:-5]
                if not path.name.endswith(".json") or store.db.execute("SELECT 1 FROM events WHERE id=?", (event_id,)).fetchone():
                    continue
                candidate = {}
                try:
                    read_one(event_id, candidate, set())
                except OverLimit:
                    self.load_more = True
                    continue
                found.update(candidate)
            events = list(found.values())
        else:
            for path in paths:
                require(deadline is None or time.monotonic() < deadline,
                        "Se agotó el presupuesto de 120 segundos de sincronización.")
                self.checked("events", path.name)
                if limit is not None and len(events) >= limit:
                    self.load_more = True
                    break
                require(path.stat().st_size <= 8_000_000, "Evento remoto demasiado grande.")
                e = json.loads(path.read_text(encoding="utf-8"))
                require(path.name == e["id"] + ".json", "Nombre de evento remoto incoherente.")
                events.append(e)
        for e in events:
            require(deadline is None or time.monotonic() < deadline,
                    "Se agotó el presupuesto de 120 segundos de sincronización.")
            event_id = e["id"]
            path = self.checked("events", event_id + ".json")
            require(path.stat().st_size <= 8_000_000, "Evento remoto demasiado grande.")
            require(path.name == e["id"] + ".json", "Nombre de evento remoto incoherente.")
            for value in blob_ids(e["payload"]):
                dest = store.blob_path(value)  # validates the hash before using a path
                if not objects:
                    # A repository written before the two-channel design may still hold originals:
                    # recover them into the vault when missing; new ones are never published there.
                    legacy = self.path / "objects" / value[:2] / value
                    if not dest.is_file() and legacy.is_file() and not legacy.is_symlink() and legacy.stat().st_size <= 256_000_000:
                        saved = store.put_blob_file(legacy, max_bytes=256_000_000, allow_pending=False,
                                                    cancel=lambda: deadline is not None and time.monotonic() >= deadline)
                        require(saved["$blob"] == value, "Original remoto alterado: " + value)
                    continue
                origin = self.checked("objects", value[:2], value)
                require(origin.is_file() and not origin.is_symlink() and self.path in origin.resolve().parents, "Falta un original remoto o su ruta no es válida; el traspaso queda pendiente: " + value)
                require(origin.stat().st_size <= 256_000_000, "Original remoto demasiado grande.")
                saved = store.put_blob_file(origin, max_bytes=256_000_000, allow_pending=False,
                                            cancel=lambda: deadline is not None and time.monotonic() >= deadline)
                require(saved["$blob"] == value, "Original remoto alterado: " + value)
        return events

    def verify(self, events, store, objects=True, deadline=None):
        for e in events:
            require(deadline is None or time.monotonic() < deadline,
                    "Se agotó el presupuesto de 120 segundos de sincronización.")
            require(self.checked("events", e["id"] + ".json").read_bytes() == canonical(e), "Evento remoto no confirmado.")
            if objects:
                for value in blob_ids(e["payload"]):
                    path = self.checked("objects", value[:2], value)
                    require(path.is_file() and _file_hash(path, deadline) == value, "Original remoto no confirmado.")
        legacy = (self.path / "objects").exists() if not objects else False
        return {"legacy_objects_in_text_channel": legacy}


def git_executable():
    """Git without surprises: an explicit SB_GIT, Apple's tools when installed (never the
    /usr/bin shim, which opens the Command Line Tools dialog), GitHub Desktop's copy, or PATH."""
    forced = os.environ.get("SB_GIT")
    if forced and os.path.isfile(forced):
        return forced
    if sys.platform == "darwin":
        for candidate in ("/Library/Developer/CommandLineTools/usr/bin/git",
                          "/Applications/Xcode.app/Contents/Developer/usr/bin/git",
                          "/Applications/GitHub Desktop.app/Contents/Resources/app/git/bin/git"):
            if os.path.isfile(candidate):
                return candidate
    return "git"


def git_command(*args):
    # No credentials in arguments, shell interpolation, hooks or global writes. On macOS the
    # keychain helper is named explicitly because the system gitconfig is ignored.
    helper = ["-c", "credential.helper=osxkeychain"] if sys.platform == "darwin" else []
    return [git_executable(), "-c", "core.hooksPath=/dev/null", "-c", "credential.interactive=false", *helper, *args]


def git(cwd, *args):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"}
    proc = subprocess.run(git_command(*args), cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", timeout=60, env=env)
    require(proc.returncode == 0, "Git no pudo completar " + args[0] + ": " + proc.stderr[-1200:])
    return proc.stdout.strip()


class GitRemote:
    """Dedicated private data repository; fetch before push, never force push.

    Every retry starts in an owned cache and republishes immutable local events.
    This is not the program's repository and is never the user's working tree.
    Two channels (D9): only text events go to Git; originals and heavy deliverables
    live in the vault, a folder the person's Dropbox copies between computers.
    """
    def __init__(self, url, branch, store):
        require(url.startswith("https://") or url.startswith("ssh://") or url.startswith("git@") or Path(url).is_absolute(), "URL de Git no admitida.")
        require("\n" not in url and not branch.startswith("-") and all(c.isalnum() or c in "-_/" for c in branch), "Referencia Git inválida.")
        # A user name before @ chooses the keychain account; a password (user:secret@) is refused.
        require(not url.startswith("https://") or ":" not in url.split("/", 3)[2].rsplit("@", 1)[0] or "@" not in url.split("/", 3)[2], "No guardes credenciales en el remoto.")
        self.url, self.branch, self.store = url, branch, store
        self.cache = store.root / ".sync-cache"
        self.deadline = None

    def command(self, *args):
        timeout = 60
        if self.deadline is not None:
            remaining = self.deadline - time.monotonic()
            require(remaining > 0, "Se agotó el presupuesto de 120 segundos de sincronización.")
            timeout = min(timeout, remaining)
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"}
        proc = subprocess.run(git_command(*args), cwd=str(self.cache), capture_output=True, text=True,
                              encoding="utf-8", timeout=timeout, env=env)
        require(proc.returncode == 0, "Git no pudo completar " + args[0] + ": " + proc.stderr[-1200:])
        return proc.stdout.strip()

    def refresh(self):
        self.cache.mkdir(exist_ok=True)
        if not (self.cache / ".git").exists():
            require(not any(self.cache.iterdir()), "La caché remota contiene archivos ajenos.")
            self.command("init", "-b", self.branch)
            self.command("remote", "add", "origin", self.url)
            self.command("config", "user.name", "Second Brain")
            self.command("config", "user.email", "second-brain@localhost")
        require(self.command("remote", "get-url", "origin") == self.url, "El remoto de la caché no coincide.")
        refs = self.command("ls-remote", "--heads", "origin", "refs/heads/" + self.branch)
        require(refs or not self.store.local("sync_git_observed"),
                "El remoto ya no anuncia la rama verificada; se conserva la cola local y no se sobrescribe.")
        if refs:
            self.command("fetch", "--no-tags", "origin", self.branch)
            observed_base = self.store.local("sync_git_observed")
            if observed_base:
                check = subprocess.run(git_command("merge-base", "--is-ancestor", observed_base, "FETCH_HEAD"),
                                       cwd=str(self.cache), capture_output=True, timeout=min(10, max(.01, self.deadline - time.monotonic())),
                                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"})
                require(check.returncode == 0, "La historia remota cambió o retrocedió desde la revisión verificada; se conserva la cola local y no se sobrescribe.")
                changes = self.command("diff", "--name-status", observed_base, "FETCH_HEAD", "--", "data/events")
                require(not any(line.split("\t", 1)[0] != "A" for line in changes.splitlines() if line.strip()),
                        "El remoto modificó o eliminó un evento inmutable; se conserva la cola local.")
            self.command("reset", "--hard", "FETCH_HEAD")
            self.remote_observed_sha = self.command("rev-parse", "FETCH_HEAD")
        else:
            self.remote_observed_sha = None
        require(all(p.name in {".git", "data"} for p in self.cache.iterdir()), "El repositorio contiene archivos ajenos a Second Brain. Usa un repositorio de datos vacío y dedicado.")
        return FolderRemote(self.cache / "data", self.store.config["instance"])

    def run(self, events=(), deadline=None):
        """Publish one immutable outbox batch and only dependencies absent remotely."""
        self.deadline = deadline or (time.monotonic() + 120)
        remote = self.refresh()
        remote_events = remote.load(self.store, objects=False, unknown_only=True, limit=500, deadline=self.deadline)
        import_bounded(self.store, remote_events, require_objects=False)
        inbound_complete = not remote.load_more
        remote_head = self.remote_observed_sha
        closure = self.store.event_dependency_closure([event["id"] for event in events]) if events else []
        missing_events = [event for event in closure
                          if not remote.checked("events", event["id"] + ".json").is_file()]
        # A remote poll with no new local event must never create an empty commit or push.
        if not missing_events:
            proof = {"provider": "git", "remote_polled": True, "inbound_complete": inbound_complete,
                     "remote_observed_at": now(), "remote_head": remote_head,
                     "channels": {"events": "git", "objects": "vault_folder"}}
            if remote.verify(events, self.store, objects=False, deadline=self.deadline)["legacy_objects_in_text_channel"]:
                proof["warning"] = "El repositorio conserva originales de una versión anterior; se recuperan al almacén y no se publican nuevos."
            if events:
                remote.verify(events, self.store, objects=False, deadline=self.deadline)
            if remote_head:
                self.store.local("sync_git_observed", remote_head)
            return [], proof
        remote.put(missing_events, self.store, objects=False, deadline=self.deadline)
        self.command("add", "data")
        if self.command("status", "--porcelain", "--", "data"):
            self.command("commit", "-m", "Persist immutable Second Brain revisions")
            self.command("push", "origin", "HEAD:refs/heads/" + self.branch)
        local_sha = self.command("rev-parse", "HEAD")
        observed_ref = self.command("ls-remote", "--heads", "origin", "refs/heads/" + self.branch)
        require(observed_ref, "El remoto no devolvió la rama publicada.")
        observed = observed_ref.split()[0]
        # Verify the exact batch from the configured remote after push.
        verified = self.refresh()
        verified.verify(missing_events, self.store, objects=False, deadline=self.deadline)
        legacy = verified.verify(events, self.store, objects=False, deadline=self.deadline)["legacy_objects_in_text_channel"]
        self.store.local("sync_git_observed", observed)
        proof = {"provider": "git", "commit_pushed": local_sha, "commit_observed": observed,
                 "inbound_complete": inbound_complete, "remote_observed_at": now(), "remote_head": observed,
                 "channels": {"events": "git", "objects": "vault_folder"}}
        if legacy:
            proof["warning"] = "El repositorio conserva originales de una versión anterior; se recuperan al almacén y no se publican nuevos."
        proof["published_events"] = len(missing_events)
        return missing_events, proof


STATEMENTS = {"disabled": "Guardado solo en este equipo.",
              "pending": "Guardado en este equipo; la publicación remota sigue pendiente y se reintenta sola.",
              "verified": "Guardado en este equipo y verificado en el destino configurado; una carpeta de Dropbox no prueba su subida a la nube."}


def import_bounded(store, events, require_objects=True, chunk_size=100):
    """Topologically import remote deltas in short transactions, never over 100 events."""
    pending = {e["id"]: e for e in events}
    while pending:
        ready = [event for event in pending.values()
                 if all(store.db.execute("SELECT 1 FROM events WHERE id=?", (parent,)).fetchone()
                        for parent in event["parents"])]
        require(ready, "Paquete incompleto o cíclico: faltan revisiones anteriores.")
        chunk = ready[:chunk_size]
        store.import_events(chunk, require_objects=require_objects)
        for event in chunk:
            pending.pop(event["id"], None)


class Sync:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def destination_signature(instance, config):
        value = {"instance": instance, "provider": config.get("provider"),
                 "location": config.get("location"), "branch": config.get("branch", "main")}
        return __import__("hashlib").sha256(canonical(value)).hexdigest()

    def configure(self, provider, location, authorization, branch="main"):
        require(not self.store.readonly, "La sesión solo admite consultas.", code="read_only")
        require(provider in {"folder", "git"} and authorization.strip(), "Se necesita destino y autorización expresa para copiar la instancia.")
        if provider == "folder":
            path = Path(location).expanduser().resolve()
            require(path != self.store.root and self.store.root not in path.parents and path not in self.store.root.parents,
                    "El remoto debe estar separado de la instancia.")
            require(path != self.store.vault and self.store.vault not in path.parents and path not in self.store.vault.parents,
                    "El remoto debe estar separado del almacén local de originales.")
        lock_path = self.store.root / ".sync.lock"
        with open(lock_path, "a+b") as lock:
            lock_file(lock, blocking=True)
            disk = json.loads((self.store.root / "instance.json").read_text(encoding="utf-8"))
            config = {**disk, "sync": {"enabled": True, "provider": provider, "location": location, "branch": branch,
                      "authorization": authorization, "verification": "not_yet_verified"}}
            atomic(self.store.root / "instance.json", canonical(config))
            self.store.config = config
        return {"configured": True, "verified": False, "note": "La carpeta de un proveedor no acredita su subida a la nube."}

    def run(self, wait_for_active=False, batch_limit=None):
        require(not self.store.readonly, "La sesión solo admite consultas.", code="read_only")
        attempt_deadline = time.monotonic() + 120
        # Another client may have configured continuity since this server began.
        disk = json.loads((self.store.root / "instance.json").read_text(encoding="utf-8"))
        require(disk["instance"] == self.store.config["instance"], "La identidad local ha cambiado; abre de nuevo la instancia.")
        self.store.config["sync"] = disk["sync"]
        config = disk["sync"]
        if not config["enabled"]:
            return {"status": "disabled", "verified": False}
        with open(self.store.root / ".sync.lock", "a+b") as lock:
            deadline = time.monotonic() + (10 if wait_for_active else 0)
            while True:
                try:
                    lock_file(lock, blocking=False)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        return {"status": "worker_active", "verified": False}
                    time.sleep(0.05)
            event_ids = []
            try:
                # Configuration changes share this lock. Re-read the destination
                # after acquiring it, then invalidate acknowledgements from any
                # previous destination before freezing this attempt's event cut.
                disk = json.loads((self.store.root / "instance.json").read_text(encoding="utf-8"))
                require(disk["instance"] == self.store.config["instance"], "La identidad local ha cambiado; abre de nuevo la instancia.")
                config = disk["sync"]
                if not config["enabled"]:
                    return {"status": "disabled", "verified": False}
                self.store.config["sync"] = config
                destination = self.destination_signature(disk["instance"], config)
                previous = self.store.local("outbox_destination")
                if previous != destination:
                    with self.store.transaction():
                        self.store.db.execute("UPDATE outbox SET acknowledged=NULL,error=NULL")
                        self.store.local("outbox_destination", destination)
                        self.store.db.execute("DELETE FROM local WHERE key='last_sync'")
                query = "SELECT event FROM outbox WHERE acknowledged IS NULL ORDER BY rowid"
                if batch_limit is not None:
                    query += " LIMIT " + str(max(1, int(batch_limit)))
                event_ids = [r[0] for r in self.store.db.execute(query)]
                events = [self.store.event(eid) for eid in event_ids]
                # The event IDs were frozen before network I/O. Import remote changes;
                # the outbound batch cannot grow while this attempt is in flight.
                if config["provider"] != "git":
                    remote = FolderRemote(config["location"], self.store.config["instance"])
                    import_bounded(self.store, remote.load(self.store, unknown_only=True, limit=500, deadline=attempt_deadline))
                    inbound_complete = not remote.load_more
                if config["provider"] == "git":
                    published, proof = GitRemote(config["location"], config["branch"], self.store).run(events, deadline=attempt_deadline)
                    publish_events = published
                else:
                    closure = self.store.event_dependency_closure(event_ids) if event_ids else []
                    publish_events = [event for event in closure
                                      if not remote.checked("events", event["id"] + ".json").is_file()]
                    remote.put(publish_events, self.store, deadline=attempt_deadline)
                    # Verify this immutable cut only. A later remote event is picked up by
                    # the next delta poll and cannot grow or be acked with this batch.
                    remote.verify(publish_events, self.store, deadline=attempt_deadline)
                    remote.verify(events, self.store, deadline=attempt_deadline)
                    proof = {"provider": "folder", "cloud_verified": False}
                    proof.update(inbound_complete=inbound_complete, remote_observed_at=now(), remote_head=None)
                # A concurrent reconfiguration cannot occur through configure()
                # while this lock is held. Still verify the on-disk identity before
                # acknowledging in case another writer edited instance.json.
                latest = json.loads((self.store.root / "instance.json").read_text(encoding="utf-8"))
                latest_destination = self.destination_signature(latest["instance"], latest["sync"])
                require(latest_destination == destination, "El destino cambió durante el intento; los eventos siguen pendientes.")
                proof = {**proof, "destination": destination}
                event_ids = [e["id"] for e in events]
                with self.store.transaction():
                    self.store.db.executemany("UPDATE outbox SET acknowledged=?,error=NULL WHERE event=?", [(now(), e) for e in event_ids])
                missing = self.store.pending_objects()
                verification_events = (self.store.event_dependency_closure(event_ids) if batch_limit is not None and event_ids
                                       else [] if batch_limit is not None else self.store.export_events())
                known = {m["blob"] for m in missing}
                require(time.monotonic() < attempt_deadline, "Se agotó el presupuesto de 120 segundos de sincronización.")
                missing += [m for m in self.store.verify_objects(verification_events) if m["blob"] not in known]
                # Events are verified in the text channel; originals that have not reached the vault
                # are declared pending, never assumed uploaded or arrived.
                result = {"status": "pending_inbound" if not proof.get("inbound_complete", True) else "synced" if not missing else "pending_objects",
                          "verified": not missing and proof.get("inbound_complete", True), "events_verified": True,
                          "at": now(), "events": len(event_ids), "published_events": len(publish_events), "conflicts": self.store.conflicts(),
                          "objects": {"pending": len(missing), "missing": missing[:20], "channel": "vault_folder"},
                          "scope": "configured_remote_at_observation", **proof}
                self.store.local("last_sync", result)
                return result
            except (BrainError, OSError, ValueError, subprocess.TimeoutExpired, sqlite3.Error) as exc:
                error = str(exc)[:2000]
                with self.store.transaction():
                    self.store.db.executemany("UPDATE outbox SET attempts=attempts+1,error=? WHERE event=? AND acknowledged IS NULL",
                                              [(error, eid) for eid in event_ids])
                result = {"status": "pending", "verified": False, "error": error, "at": now(), "local_available": True}
                self.store.local("last_sync", result)
                return result

    def status(self):
        pending = self.store.db.execute("SELECT count(*) FROM outbox WHERE acknowledged IS NULL").fetchone()[0]
        # Status is a cheap local snapshot. Hashing large originals belongs to a
        # bounded sync/verification attempt, never to a status request.
        missing = self.store.db.execute("SELECT count(*) FROM pending_objects").fetchone()[0]
        config = self.store.config["sync"]
        last = self.store.local("last_sync") or {}
        destination = self.destination_signature(self.store.config["instance"], config) if config.get("enabled") else None
        destination_current = bool(last.get("destination") == destination)
        proof_current = bool(last.get("verified") and destination_current)
        state = "disabled" if not config.get("enabled") else "pending" if pending or missing else "verified" if last.get("verified") else "pending"
        if config.get("enabled") and not destination_current:
            state = "pending"
            if last:
                last = {**last, "verified": False, "events_verified": False,
                        "destination_current": False}
        result = {"config": {k: v for k, v in config.items() if k != "authorization"}, "pending_events": pending,
                "pending_objects": missing, "state": state, "statement": STATEMENTS[state],
                "last_attempt": last, "conflicts": self.store.conflicts(),
                "channels": {"events": {"local_pending": pending,
                                         "remote_state": "verified" if last.get("events_verified") else "pending" if pending else "unknown"},
                             "objects": {"local_pending": missing, "provider_state": "unverified"},
                             "provider_validation": "unverified"}}
        try:
            from .coordinator import status_snapshot
            control = status_snapshot(self.store.root)
            if control:
                result["coordinator"] = control
                if control.get("blocked"):
                    result["control_state"] = control["blocked"].get("outcome", "blocked")
        except (BrainError, OSError, ValueError) as exc:
            result["coordinator"] = {"status_error": str(exc)[:500]}
        return result


class SyncWorker:
    def __init__(self, root):
        self.root = root
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True, name="second-brain-sync")

    def loop(self):
        while not self.stop.is_set():
            self.wake.wait(20)
            self.wake.clear()
            if self.stop.is_set():
                break
            store = None
            try:
                store = Store(self.root)
                Sync(store).run()
            except (BrainError, OSError, sqlite3.Error):
                pass  # Next safe point retries; synchronous status exposes errors.
            finally:
                if store:
                    store.close()

    def start(self):
        self.thread.start(); self.wake.set()

    def close(self):
        self.stop.set(); self.wake.set(); self.thread.join(timeout=1)


def restore(root, provider, location, authorization, branch="main", vault=None):
    require(authorization.strip() and provider in {"folder", "git"}, "Indica el remoto y autoriza recuperar esta instancia.")
    root = Path(root).resolve()
    require(not root.exists() or not any(root.iterdir()), "La recuperación necesita una carpeta nueva para no mezclar instancias.")
    if provider == "folder":
        marker = Path(location).expanduser().resolve() / "identity.json"
        require(marker.is_file(), "No se encuentra la identidad del remoto.")
        identity = json.loads(marker.read_text(encoding="utf-8"))
    else:
        require(not branch.startswith("-") and all(c.isalnum() or c in "-_/" for c in branch), "Rama inválida.")
        require(location.startswith(("https://", "ssh://", "git@")) or Path(location).is_absolute(), "Remoto inválido.")
        with tempfile.TemporaryDirectory(prefix="sb-restore-") as temp:
            git(temp, "init"); git(temp, "remote", "add", "origin", location)
            git(temp, "fetch", "--no-tags", "origin", branch)
            identity = json.loads(git(temp, "show", "FETCH_HEAD:data/identity.json"))
    require(identity.get("schema") == 1 and isinstance(identity.get("instance"), str), "Identidad remota incompatible.")
    store = Store.create(root, vault, instance_id=identity["instance"])
    try:
        sync = Sync(store); sync.configure(provider, location, authorization, branch)
        result = sync.run()
        pending = (result.get("objects") or {}).get("pending", 0)
        return {"root": str(root), "instance": store.config["instance"], "recovery": result, "vault": str(store.vault),
                "complete": result.get("verified") is True and not result.get("conflicts"), "pending_objects": pending,
                "next": ("Los originales llegan por la carpeta compartida de originales; si este equipo no la tiene (por ejemplo en Dropbox), "
                         "indícala con vault al recuperar o seguirán pendientes.") if pending else None}
    finally:
        store.close()
