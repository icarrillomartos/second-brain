"""Local resource adapter. Stable content identities do not grant access rights.

Files stay outside the event store. Copying, hashing and recovery are bounded in
memory; a temporarily unavailable vault uses an explicitly pending local spool.
The spool is never a second permanent vault and is never part of job scratch.
"""
import hashlib
import os
import shutil
import tempfile
from pathlib import Path

from .store import BrainError, Conflict, require
from .portability import publish_file

CHUNK_BYTES = 1024 * 1024


def hash_file(path, cancel=None):
    value, size = hashlib.sha256(), 0
    with Path(path).open("rb") as stream:
        while True:
            if cancel and cancel():
                raise BrainError("Copia cancelada; el original se conserva.", code="cancelled")
            block = stream.read(CHUNK_BYTES)
            if not block:
                break
            value.update(block)
            size += len(block)
    return value.hexdigest(), size


class LocalResources:
    def __init__(self, store):
        self.store = store

    def pending_path(self, value):
        # blob_path validates the identity and vault boundary, even when offline.
        self.store.blob_path(value)
        return self.store.root / "pending-originals" / "objects" / value[:2] / value

    def verify(self, ref, *, allow_pending=True, cancel=None, return_metadata=False):
        value = ref["$blob"] if isinstance(ref, dict) else ref.removeprefix("sha256:")
        target = self.store.blob_path(value)
        if not target.is_file() and allow_pending:
            target = self.pending_path(value)
        require(target.is_file(), "Falta el original: " + value, code="pending_object", next_operation="sync.status")
        actual, size = hash_file(target, cancel=cancel)
        require(actual == value, "La huella del original no coincide: " + value, code="integrity_error")
        declared = ref.get("bytes") if isinstance(ref, dict) else None
        size_mismatch = type(declared) is int and size != declared
        warning = ("El tamaño declarado no coincide con los bytes cuya huella SHA-256 se verificó." if size_mismatch else None)
        if return_metadata:
            return {"path": target, "sha256": actual, "observed_bytes": size,
                    "declared_bytes": declared, "size_mismatch": size_mismatch, "warning": warning}
        return target

    def put_file(self, path, *, max_bytes=None, cancel=None, allow_pending=True):
        require(not self.store.readonly, "La sesión solo admite consultas.", code="read_only")
        source = Path(path).expanduser().resolve()
        require(source.is_file(), "Archivo ausente.", field="path")
        before = source.stat()
        limit = max_bytes if max_bytes is not None else self.store.config.get("resources", {}).get("max_bytes", 64 * 1024**3)
        require(type(limit) is int and limit > 0 and before.st_size <= limit,
                "El archivo supera el límite configurado.", code="resource_limit", field="path")
        available = self.store.vault.is_dir()
        require(available or allow_pending, "El almacén no está disponible.", code="pending_object")
        base = self.store.vault if available else self.store.root / "pending-originals"
        staging = base / ".staging"
        staging.mkdir(parents=True, exist_ok=True)
        reserve = self.store.config.get("resources", {}).get("reserve_bytes", 64 * 1024**2)
        require(shutil.disk_usage(staging).free >= before.st_size + reserve,
                "No hay espacio suficiente para conservar el original.", code="disk_full", field="path")
        fd, temporary = tempfile.mkstemp(prefix=".copy-", dir=str(staging))
        value, size = hashlib.sha256(), 0
        try:
            with source.open("rb") as incoming, os.fdopen(fd, "wb") as outgoing:
                while True:
                    if cancel and cancel():
                        raise BrainError("Copia cancelada; el original se conserva.", code="cancelled")
                    block = incoming.read(CHUNK_BYTES)
                    if not block:
                        break
                    size += len(block)
                    require(size <= limit, "El archivo creció por encima del límite.", code="resource_limit")
                    value.update(block)
                    outgoing.write(block)
                outgoing.flush()
                os.fsync(outgoing.fileno())
            after = source.stat()
            require((before.st_size, before.st_mtime_ns, before.st_ino) ==
                    (after.st_size, after.st_mtime_ns, after.st_ino) and size == before.st_size,
                    "El archivo cambió durante la copia; repite cuando termine la edición.", code="resource_changed")
            identity = value.hexdigest()
            target = self.store.blob_path(identity) if available else self.pending_path(identity)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                require(hash_file(target) == (identity, size), "Original dañado; no se sobrescribe.", code="integrity_error")
            else:
                try:
                    publish_file(temporary, target)
                except FileExistsError:
                    require(hash_file(target) == (identity, size), "Original concurrente distinto; no se sobrescribe.", code="integrity_error")
            result = {"$blob": identity, "bytes": size}
            if not available:
                result["storage"] = "pending_local"
            return result
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def materialize(self, ref, destination, *, cancel=None):
        require(not self.store.readonly, "La sesión solo admite consultas.", code="read_only")
        verification = self.verify(ref, cancel=cancel, return_metadata=True)
        source = verification["path"]
        target = Path(destination)
        identity = ref["$blob"] if isinstance(ref, dict) else ref.removeprefix("sha256:")
        if target.exists():
            require(target.is_file() and hash_file(target)[0] == identity,
                    "La copia fue editada; se conserva sin sobrescribir.", code="resource_edited", field="destination")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix=".copy-", dir=str(target.parent))
            try:
                with source.open("rb") as incoming, os.fdopen(fd, "wb") as outgoing:
                    while True:
                        if cancel and cancel():
                            raise BrainError("Copia cancelada; puedes reanudarla.", code="cancelled")
                        block = incoming.read(CHUNK_BYTES)
                        if not block:
                            break
                        outgoing.write(block)
                    outgoing.flush()
                    os.fsync(outgoing.fileno())
                require(hash_file(temporary)[0] == identity, "La copia no conserva la huella.", code="integrity_error")
                # Atomic no-clobber publication: a user edit or another writer
                # appearing after the check must never be replaced.
                try:
                    publish_file(temporary, target)
                except FileExistsError:
                    require(hash_file(target)[0] == identity, "La copia fue editada; no se sobrescribe.", code="resource_edited")
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
        observed = target.stat().st_size
        mismatch = type(verification["declared_bytes"]) is int and observed != verification["declared_bytes"]
        warning = "El tamaño declarado no coincide con los bytes cuya huella SHA-256 se verificó." if mismatch else None
        return {"resource_id": "sha256:" + identity, "path": str(target), "sha256": identity,
                "bytes": observed, "declared_bytes": verification["declared_bytes"],
                "size_mismatch": mismatch, "warning": warning,
                "local_verified": True, "provider_verified": False}

    def promote_pending(self, limit=20):
        require(not self.store.readonly, "La sesión solo admite consultas.", code="read_only")
        if not self.store.vault.is_dir():
            return {"promoted": 0, "status": "vault_unavailable"}
        root = self.store.root / "pending-originals" / "objects"
        count = 0
        for path in sorted(root.glob("*/*")):
            if count >= limit:
                break
            ref = self.put_file(path, allow_pending=False)
            require(ref["$blob"] == path.name, "Objeto pendiente alterado.", code="integrity_error")
            self.verify(ref, allow_pending=False)
            path.unlink()  # verified canonical bytes already exist
            count += 1
        return {"promoted": count, "status": "ready"}
