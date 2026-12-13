"""Explicit, instance-specific personal Antigravity registrations.

No discovery guesses and no shared global Second Brain slot. Registration files
are owned separately from the instance and can only be removed unchanged.
"""
import json
import os
import shutil
import stat
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath

from . import __version__
from .store import BrainError, atomic, canonical, digest, require
from .portability import lock_file


MANIFEST = ".second-brain-registration.json"


def _safe_path(path):
    """Check the supplied spelling before resolving any symbolic links."""
    path = Path(os.path.abspath(os.fspath(path)))
    cursor = Path(path.anchor)
    for part in path.parts[1:]:
        cursor /= part
        try:
            info = cursor.lstat()
        except FileNotFoundError:
            continue
        redirected = stat.S_ISLNK(info.st_mode) or bool(
            getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
        require(not redirected, "Un enlace simbólico o punto de redirección desvía el registro Antigravity: " + str(cursor))
    return path


def instance_identity(root, expected=None):
    """Read identity without opening SQLite or starting a synchronization worker."""
    root = Path(root).resolve()
    path = root / "instance.json"
    require(not path.is_symlink() and path.is_file(), "Selecciona una instancia existente con identidad local válida.")
    value = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(value, dict) and value.get("schema") == 1 and
            isinstance(value.get("instance"), str) and value["instance"], "Identidad de instancia no válida.")
    require(expected is None or value["instance"] == expected,
            "La identidad de esta carpeta no coincide con la instancia esperada; no se ha abierto la memoria.")
    return root, value["instance"]


def _names(instance):
    try:
        token = uuid.UUID(instance).hex
    except ValueError as exc:
        raise BrainError("El registro personal requiere una identidad UUID válida; no se ha cambiado la instancia.") from exc
    return "sb-" + token, "memory"


def _server(root, instance, command=None):
    frozen = getattr(sys, "frozen", False)
    executable, args = (command[0], list(command[1:])) if command else (
        (sys.executable, []) if frozen else (sys.executable, ["-m", "second_brain"]))
    args += ["--root", str(root), "--expected-instance", instance]
    extractor = Path(sys.executable).parent.parent / "sb-extract"
    portable = Path(sys.executable).parent / "second-brain-extract.exe"
    if not extractor.is_file() and os.name == "nt" and portable.is_file():
        extractor = portable
    if extractor.is_file():
        args += ["--extractor", str(extractor)]
    args += ["serve"]
    return {"command": executable, "args": args,
            "env": {} if frozen else {"PYTHONPATH": str(Path(__file__).resolve().parent.parent)}}


def _owned(plugin, root, instance, alias, server):
    manifest_path = _safe_path(plugin / MANIFEST)
    require(manifest_path.is_file(), "Ese destino Antigravity ya existe sin propiedad verificada; no se modifica.")
    value = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(isinstance(value, dict) and value.get("schema") == 1 and value.get("instance") == instance and
            value.get("root") == str(root) and value.get("alias") == alias and value.get("server") == server,
            "El registro Antigravity pertenece a otra instancia o ruta; concilia antes de cambiarlo.")
    files = value.get("files")
    require(isinstance(files, dict) and files, "El manifiesto de registro Antigravity no contiene archivos válidos.")
    for name, expected in files.items():
        require(isinstance(name, str) and isinstance(expected, str), "Propiedad Antigravity no válida.")
        relative = Path(name)
        require(not relative.anchor and not PureWindowsPath(name).anchor and "\\" not in name and
                ".." not in relative.parts and name != MANIFEST and relative.parts,
                "Ruta de propiedad Antigravity no válida.")
        path = _safe_path(plugin / relative)
        require(plugin in path.resolve().parents, "La propiedad Antigravity sale de su plugin.")
        require(path.is_file() and digest(path.read_bytes()) == expected,
                "Un archivo del registro Antigravity cambió o falta; no se modifica: " + name)
    return value


def _transaction(plugin, changes):
    """Commit one registration with rollback copies on the same filesystem."""
    previous, missing_dirs = {}, set()
    for name in changes:
        path = _safe_path(plugin / name)
        require(not path.exists() or path.is_file(), "El destino Antigravity no es un archivo: " + str(path))
        previous[name] = (path.read_bytes(), stat.S_IMODE(path.stat().st_mode)) if path.exists() else None
        parent = path.parent
        while not parent.exists():
            missing_dirs.add(parent)
            parent = parent.parent
    plugin.parent.mkdir(parents=True, exist_ok=True)
    backup_dir = Path(tempfile.mkdtemp(prefix=".second-brain-registration-rollback-", dir=plugin.parent))
    backups, attempted, preserve = {}, [], False
    try:
        for index, (name, old) in enumerate(previous.items()):
            if old is not None:
                backup = backup_dir / str(index)
                with backup.open("wb") as stream:
                    stream.write(old[0]); stream.flush(); os.fsync(stream.fileno())
                os.chmod(backup, old[1])
                backups[name] = backup
        for name, content in changes.items():
            attempted.append(name)
            path = plugin / name
            if content is None:
                path.unlink()
            else:
                atomic(path, content)
                if previous[name] is not None:
                    os.chmod(path, previous[name][1])
    except BaseException as exc:
        errors = []
        for name in reversed(attempted):
            path = plugin / name
            try:
                if name in backups:
                    os.replace(backups[name], path)
                elif path.exists():
                    path.unlink()
            except OSError as error:
                errors.append(name + ": " + str(error))
        if errors:
            preserve = True
            raise BrainError("Reversión Antigravity incompleta: " + "; ".join(errors) +
                             ". Copias de recuperación en " + str(backup_dir)) from exc
        raise
    finally:
        if not preserve:
            shutil.rmtree(backup_dir, ignore_errors=True)
            for directory in sorted(missing_dirs, key=lambda p: len(p.parts), reverse=True):
                try:
                    directory.rmdir()
                except OSError:
                    pass


def _destination(root, plugins_dir):
    root, instance = instance_identity(root)
    parent = _safe_path(plugins_dir)
    require(not parent.exists() or parent.is_dir(), "El directorio de plugins Antigravity no es una carpeta.")
    # Keep registration ownership separate from the instance adapters.
    require(parent != root and root not in parent.parents, "El registro personal necesita un directorio de plugins externo a la instancia.")
    alias, server = _names(instance)
    plugin = _safe_path(parent / alias)
    require(not plugin.exists() or plugin.is_dir(), "El destino del plugin Antigravity no es una carpeta.")
    return root, instance, alias, server, plugin


def _result(root, instance, alias, server, plugin, registered):
    return {"root": str(root), "instance": instance, "scope": "personal", "alias": alias,
            "server": server, "path": str(plugin), "registered": registered,
            "native_verified": False, "verify_required": registered,
            "available_all_projects": registered,
            "next": ("La conexión personal está disponible en todos los proyectos. En una conversación nueva, usa doctor de este alias y compara UUID y root antes de begin, buscar o escribir. "
                     "El adaptador de proyecto puede coexistir; elige una sola conexión de la instancia verificada."
                     if registered else "Registro personal retirado; las demás conexiones y la memoria se conservan.")}


@contextmanager
def _registration_lock(plugin):
    # This file outlives each operation: unlinking it would split lock ownership.
    parent = _safe_path(plugin.parent)
    parent.mkdir(parents=True, exist_ok=True)
    path = _safe_path(parent / ("." + plugin.name + ".lock"))
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags, 0o600), "a+b") as stream:
        lock_file(stream)
        yield


def register(root, plugins_dir, command=None):
    _, instance, _, _, plugin = _destination(root, plugins_dir)
    with _registration_lock(plugin):
        return _register(root, plugins_dir, command, instance)


def _register(root, plugins_dir, command=None, expected=None):
    root, instance, alias, server, plugin = _destination(root, plugins_dir)
    require(expected is None or instance == expected, "La identidad cambió mientras se esperaba el registro; no se ha modificado la conexión.")
    old = _owned(plugin, root, instance, alias, server) if plugin.exists() else None
    skill = ("---\nname: second-brain-instance\ndescription: Selecciona de forma explícita esta instancia personal de Second Brain y verifica su identidad.\n---\n\n"
             "Esta conexión personal está disponible en todos los proyectos. Úsala solo si la persona ha elegido esta instancia.\n"
             "Instancia esperada: " + instance + "\nCarpeta esperada: " + str(root) + "\n"
             "Antes de begin, buscar o escribir, llama sb_context doctor de este plugin y comprueba instance y root. "
             "Si no coinciden o la instancia elegida es ambigua, detén esta conexión y aclara cuál usar. "
             "No elijas otra memoria por compartir el nombre Second Brain. El plugin de proyecto puede coexistir; "
             "utiliza una sola conexión verificada. Después lee AGENTS.md y METHOD.md de la carpeta esperada.\n")
    files = {"plugin.json": canonical({"name": alias, "displayName": "Second Brain · " + root.name + " · " + instance,
                                       "version": __version__, "description": "Conexión personal a una instancia elegida de Second Brain."}),
             "mcp_config.json": canonical({"mcpServers": {server: _server(root, instance, command)}}),
             "skills/second-brain-instance/SKILL.md": skill.encode()}
    if old:
        # A newly introduced file must not overwrite previously unowned content.
        for name in files:
            require(name in old["files"] or not (plugin / name).exists(), "Un archivo ajeno ocupa el registro Antigravity: " + name)
    manifest = {"schema": 1, "root": str(root), "instance": instance, "alias": alias, "server": server,
                "files": {name: digest(content) for name, content in files.items()}}
    changes = {name: None for name in (old["files"] if old else {}) if name not in files}
    changes.update(files)
    changes[MANIFEST] = canonical(manifest)
    _transaction(plugin, changes)
    return _result(root, instance, alias, server, plugin, True)


def unregister(root, plugins_dir):
    _, instance, _, _, plugin = _destination(root, plugins_dir)
    with _registration_lock(plugin):
        return _unregister(root, plugins_dir, instance)


def _unregister(root, plugins_dir, expected=None):
    root, instance, alias, server, plugin = _destination(root, plugins_dir)
    require(expected is None or instance == expected, "La identidad cambió mientras se esperaba el registro; no se ha modificado la conexión.")
    if plugin.exists():
        owned = _owned(plugin, root, instance, alias, server)
        _transaction(plugin, {**{name: None for name in owned["files"]}, MANIFEST: None})
        # Only empty directories are removed; unknown files always remain.
        directories = set()
        for name in owned["files"]:
            parent = (plugin / name).parent
            while parent != plugin:
                directories.add(parent)
                parent = parent.parent
        for directory in sorted(directories, key=lambda p: len(p.parts), reverse=True):
            try:
                directory.rmdir()
            except OSError:
                pass
        try:
            plugin.rmdir()
        except OSError:
            pass
    return _result(root, instance, alias, server, plugin, False)
