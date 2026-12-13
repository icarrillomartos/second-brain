"""Immutable object/event replication. Never sync or merge the live SQLite file."""
from .portability import lock_file
import json
import os
import sys
import subprocess
import threading
import sqlite3
import tempfile
import time
from pathlib import Path
from .store import BrainError, Store, atomic, blob_ids, canonical, digest, now, require


def write_once(path, data):
    """Concurrent writers of the same hash must agree; no mutable last-write-wins."""
    path = Path(path)
    if path.exists():
        require(path.read_bytes() == data, "Conflicto de bytes remotos: " + path.name)
        return
    atomic(path, data)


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

    def put(self, events, store, objects=True):
        self.prepare()
        # Publish objects first, then events. A reader never has to guess success.
        # With objects=False (Git channel) only text events travel; originals stay in the vault.
        if objects:
            for e in events:
                for value in blob_ids(e["payload"]):
                    write_once(self.checked("objects", value[:2], value), store.read_blob(value))
        for e in events:
            write_once(self.checked("events", e["id"] + ".json"), canonical(e))

    def load(self, store, objects=True):
        self.prepare()
        events = []
        for path in sorted((self.path / "events").glob("*.json")):
            self.checked("events", path.name)
            require(path.stat().st_size <= 8_000_000, "Evento remoto demasiado grande.")
            e = json.loads(path.read_text(encoding="utf-8"))
            require(path.name == e["id"] + ".json", "Nombre de evento remoto incoherente.")
            for value in blob_ids(e["payload"]):
                dest = store.blob_path(value)  # validates the hash before using a path
                if not objects:
                    # A repository written before the two-channel design may still hold originals:
                    # recover them into the vault when missing; new ones are never published there.
                    legacy = self.path / "objects" / value[:2] / value
                    if not dest.is_file() and legacy.is_file() and not legacy.is_symlink() and legacy.stat().st_size <= 256_000_000:
                        data = legacy.read_bytes()
                        if digest(data) == value:
                            store.put_blob(data)
                    continue
                origin = self.checked("objects", value[:2], value)
                require(origin.is_file() and not origin.is_symlink() and self.path in origin.resolve().parents, "Falta un original remoto o su ruta no es válida; el traspaso queda pendiente: " + value)
                require(origin.stat().st_size <= 256_000_000, "Original remoto demasiado grande.")
                data = origin.read_bytes()
                require(digest(data) == value, "Original remoto alterado: " + value)
                store.put_blob(data)
            events.append(e)
        return events

    def verify(self, events, store, objects=True):
        for e in events:
            require(self.checked("events", e["id"] + ".json").read_bytes() == canonical(e), "Evento remoto no confirmado.")
            if objects:
                for value in blob_ids(e["payload"]):
                    path = self.checked("objects", value[:2], value)
                    require(path.is_file() and digest(path.read_bytes()) == value, "Original remoto no confirmado.")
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

    def refresh(self):
        self.cache.mkdir(exist_ok=True)
        if not (self.cache / ".git").exists():
            require(not any(self.cache.iterdir()), "La caché remota contiene archivos ajenos.")
            git(self.cache, "init", "-b", self.branch)
            git(self.cache, "remote", "add", "origin", self.url)
            git(self.cache, "config", "user.name", "Second Brain")
            git(self.cache, "config", "user.email", "second-brain@localhost")
        require(git(self.cache, "remote", "get-url", "origin") == self.url, "El remoto de la caché no coincide.")
        refs = git(self.cache, "ls-remote", "--heads", "origin", "refs/heads/" + self.branch)
        if refs:
            git(self.cache, "fetch", "--no-tags", "origin", self.branch)
            git(self.cache, "reset", "--hard", "FETCH_HEAD")
        require(all(p.name in {".git", "data"} for p in self.cache.iterdir()), "El repositorio contiene archivos ajenos a Second Brain. Usa un repositorio de datos vacío y dedicado.")
        return FolderRemote(self.cache / "data", self.store.config["instance"])

    def run(self):
        last = None
        for _ in range(3):
            try:
                remote = self.refresh()
                self.store.import_events(remote.load(self.store, objects=False), require_objects=False)
                events = self.store.export_events()
                remote.put(events, self.store, objects=False)
                git(self.cache, "add", "data")
                if git(self.cache, "status", "--porcelain", "--", "data"):
                    git(self.cache, "commit", "-m", "Persist immutable Second Brain revisions")
                git(self.cache, "push", "origin", "HEAD:refs/heads/" + self.branch)
                local_sha = git(self.cache, "rev-parse", "HEAD")
                observed = git(self.cache, "ls-remote", "--heads", "origin", "refs/heads/" + self.branch).split()[0]
                # Another writer may have advanced; refresh and verify the union.
                verified = self.refresh()
                legacy = verified.verify(events, self.store, objects=False)["legacy_objects_in_text_channel"]
                proof = {"provider": "git", "commit_pushed": local_sha, "commit_observed": observed,
                         "channels": {"events": "git", "objects": "vault_folder"}}
                if legacy:
                    proof["warning"] = "El repositorio conserva originales de una versión anterior; se recuperan al almacén y no se publican nuevos."
                return events, proof
            except (BrainError, OSError, subprocess.TimeoutExpired) as exc:
                last = exc
        raise BrainError(str(last))


STATEMENTS = {"disabled": "Guardado solo en este equipo.",
              "pending": "Guardado en este equipo; la publicación remota sigue pendiente y se reintenta sola.",
              "verified": "Guardado en este equipo y verificado en el destino configurado; una carpeta de Dropbox no prueba su subida a la nube."}


class Sync:
    def __init__(self, store):
        self.store = store

    def configure(self, provider, location, authorization, branch="main"):
        require(provider in {"folder", "git"} and authorization.strip(), "Se necesita destino y autorización expresa para copiar la instancia.")
        if provider == "folder":
            path = Path(location).expanduser().resolve()
            require(path != self.store.root and self.store.root not in path.parents and path not in self.store.root.parents,
                    "El remoto debe estar separado de la instancia.")
            require(path != self.store.vault and self.store.vault not in path.parents and path not in self.store.vault.parents,
                    "El remoto debe estar separado del almacén local de originales.")
        config = {**self.store.config, "sync": {"enabled": True, "provider": provider, "location": location, "branch": branch,
                  "authorization": authorization, "verification": "not_yet_verified"}}
        atomic(self.store.root / "instance.json", canonical(config))
        self.store.config = config
        return {"configured": True, "verified": False, "note": "La carpeta de un proveedor no acredita su subida a la nube."}

    def run(self, wait_for_active=False):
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
            try:
                if config["provider"] == "git":
                    events, proof = GitRemote(config["location"], config["branch"], self.store).run()
                else:
                    remote = FolderRemote(config["location"], self.store.config["instance"])
                    self.store.import_events(remote.load(self.store))
                    events = self.store.export_events()
                    remote.put(events, self.store)
                    # Re-read catches concurrent complete events. No last-write-wins.
                    self.store.import_events(remote.load(self.store))
                    remote.verify(events, self.store)
                    proof = {"provider": "folder", "cloud_verified": False}
                event_ids = [e["id"] for e in events]
                with self.store.transaction():
                    self.store.db.executemany("UPDATE outbox SET acknowledged=?,error=NULL WHERE event=?", [(now(), e) for e in event_ids])
                missing = self.store.pending_objects()
                if config["provider"] == "git":
                    known = {m["blob"] for m in missing}
                    missing += [m for m in self.store.verify_objects(events) if m["blob"] not in known]
                # Events are verified in the text channel; originals that have not reached the vault
                # are declared pending, never assumed uploaded or arrived.
                result = {"status": "synced" if not missing else "pending_objects", "verified": not missing, "events_verified": True,
                          "at": now(), "events": len(events), "conflicts": self.store.conflicts(),
                          "objects": {"pending": len(missing), "missing": missing[:20], "channel": "vault_folder"},
                          "scope": "configured_remote_at_observation", **proof}
                self.store.local("last_sync", result)
                return result
            except (BrainError, OSError, ValueError, subprocess.TimeoutExpired, sqlite3.Error) as exc:
                error = str(exc)[:2000]
                self.store.db.execute("UPDATE outbox SET attempts=attempts+1,error=? WHERE acknowledged IS NULL", (error,))
                result = {"status": "pending", "verified": False, "error": error, "at": now(), "local_available": True}
                self.store.local("last_sync", result)
                return result

    def status(self):
        pending = self.store.db.execute("SELECT count(*) FROM outbox WHERE acknowledged IS NULL").fetchone()[0]
        missing = self.store.pending_objects()
        config = self.store.config["sync"]
        state = "disabled" if not config.get("enabled") else "pending" if pending or missing else "verified" if (self.store.local("last_sync") or {}).get("verified") else "pending"
        return {"config": {k: v for k, v in config.items() if k != "authorization"}, "pending_events": pending,
                "pending_objects": len(missing), "state": state, "statement": STATEMENTS[state],
                "last_attempt": self.store.local("last_sync"), "conflicts": self.store.conflicts()}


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
