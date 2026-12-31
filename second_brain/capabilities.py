"""Packaged capabilities: a tested procedure plus versioned attachments, portable as a client skill folder."""
import json
import mimetypes
import os
import re
import tempfile
import unicodedata
import uuid
from pathlib import Path

from .store import atomic, require

CAPABILITY_STATUSES = ("candidate", "available", "retired")
YAML_INDICATOR = tuple("-?:,[]{}#&*!|>'\"%@`")


def attachment_name(name):
    require(isinstance(name, str) and 0 < len(name) <= 200, "Cada adjunto necesita un nombre relativo de hasta 200 caracteres, p. ej. assets/plantilla.typ.")
    parts = name.replace("\\", "/").split("/")
    require(not name.startswith(("/", "\\")) and all(part.strip() and part not in {".", ".."} for part in parts),
            "El nombre del adjunto debe ser una ruta relativa sin «..» ni segmentos vacíos: " + name)
    return "/".join(parts)


def slug(title):
    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") or "capacidad"


def yaml_scalar(value):
    """Plain when YAML would read it back unchanged; otherwise a JSON string, which is valid YAML."""
    value = value.replace("\n", " ").strip()
    plain = value and not value.startswith(YAML_INDICATOR) and ": " not in value and " #" not in value and not value.endswith(":")
    return value if plain else json.dumps(value, ensure_ascii=False)


def parse_frontmatter(text):
    """Top-level `key: value` pairs plus the raw block, kept verbatim so nested keys survive a round trip."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, "", text
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return {}, "", text
    meta = {}
    for line in lines[1:end]:
        if ":" in line and not line.startswith((" ", "\t", "#", "-")):
            key, value = line.split(":", 1)
            value = value.strip()
            if value.startswith('"') and value.endswith('"') and len(value) >= 2:
                try:
                    value = json.loads(value)
                except ValueError:
                    value = value[1:-1]
            elif value.startswith("'") and value.endswith("'") and len(value) >= 2:
                value = value[1:-1]
            meta[key.strip()] = value
    return meta, "\n".join(lines[1:end]), "\n".join(lines[end + 1:])


def render_frontmatter(name, description, raw):
    """Keep every original line; only name and description are set from the capability."""
    kept = []
    for line in (raw or "").splitlines():
        key = line.split(":", 1)[0].strip() if ":" in line and not line.startswith((" ", "\t", "#", "-")) else None
        if key in {"name", "description"}:
            continue
        kept.append(line)
    header = ["name: " + name]
    if description:
        header.append("description: " + yaml_scalar(description))
    return "---\n" + "\n".join(header + kept) + "\n---\n"


def capability(store, title, procedure, scope, test_evidence, *, entity=None, expected=None, status="candidate",
               attachments=None, description=None, frontmatter=None, definition="api"):
    """Each revision is complete: title, procedure, scope, evidence and the whole attachment set."""
    require(status in CAPABILITY_STATUSES and scope and isinstance(procedure, str) and procedure.strip(), "Capacidad sin alcance o procedimiento.")
    require(isinstance(title, str) and title.strip(), "La capacidad necesita un título.")
    require(status != "available" or test_evidence, "Una capacidad disponible necesita evidencia de prueba.")
    require(description is None or isinstance(description, str), "La descripción es un texto breve.")
    for ref in test_evidence or []:
        store.get(ref["entity"], ref["revision"])
    packaged = {}
    for item in attachments or []:
        require(isinstance(item, dict), "Cada adjunto es un objeto con name y path o text.")
        name = attachment_name(item.get("name"))
        require(name not in packaged, "Adjunto repetido: " + name)
        require((item.get("path") is None) != (item.get("text") is None), "Cada adjunto aporta path o text, no ambos: " + name)
        if item.get("path") is not None:
            file = Path(item["path"]).expanduser().resolve()
            require(file.is_file(), "Adjunto ausente: " + name)
            content = store.put_blob_file(file)
        else:
            require(isinstance(item["text"], str), "El texto del adjunto debe ser una cadena: " + name)
            content = store.put_blob(item["text"].encode())
        packaged[name] = {"content": content, "mime": mimetypes.guess_type(name)[0] or "application/octet-stream"}
    payload = {
        "title": title, "body": procedure, "description": description, "scope": scope, "test_evidence": list(test_evidence or []),
        "attachments": packaged, "frontmatter": frontmatter or "", "definition": definition,
        "status": status, "optional": True, "authority": "no_new_permissions", "topics": scope}
    from .validators import validate_payload
    validate_payload("capability", payload, store=store)
    return store.put(entity or "capability/" + str(uuid.uuid4()), "capability", payload, expected)


def export_skill(store, entity, destination):
    """Write SKILL.md plus verified attachments into a new folder, atomically; never overwrite."""
    e = store.get(entity)
    require(e["kind"] == "capability", "Esta identidad no corresponde a una capacidad.")
    p = e["payload"]
    name = slug(p["title"])
    parent = Path(destination).expanduser().resolve()
    folder = parent / name
    require(not folder.exists(), "La carpeta de la skill ya existe; no se sobrescribe: " + str(folder))
    description = p.get("description") or (p["body"].strip().splitlines() or [p["title"]])[0]
    skill = render_frontmatter(name, description, p.get("frontmatter")) + "\n" + p["body"].rstrip() + "\n"
    parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".pending-" + name + "-", dir=str(parent)))
    try:
        files = []
        for attachment, meta in sorted(p.get("attachments", {}).items()):
            path = staging / attachment_name(attachment)
            require(staging in path.resolve().parents, "El adjunto sale de la carpeta de la skill: " + attachment)
            data = store.read_blob(meta["content"])
            atomic(path, data)
            files.append({"name": attachment, "sha256": meta["content"]["$blob"], "bytes": len(data)})
        atomic(staging / "SKILL.md", skill.encode())
        require(not folder.exists(), "La carpeta de la skill ya existe; no se sobrescribe: " + str(folder))
        os.rename(staging, folder)
    except BaseException:
        for file in sorted(staging.rglob("*"), reverse=True):
            file.unlink() if file.is_file() else file.rmdir()
        if staging.exists():
            staging.rmdir()
        raise
    return {"path": str(folder), "skill": "SKILL.md", "files": files, "entity": entity, "revision": e["id"]}


def _attachments(folder, skip):
    attachments = []
    for file in sorted(folder.rglob("*")):
        relative = file.relative_to(folder)
        if file in skip or not file.is_file() or any(part.startswith(".") for part in relative.parts):
            continue
        require(folder in file.resolve().parents, "La skill enlaza archivos fuera de su carpeta: " + relative.as_posix())
        attachments.append({"name": relative.as_posix(), "path": str(file)})
    return attachments


def import_skill(store, path, scope, *, test_evidence=None, status="candidate", entity=None, expected=None):
    """Read a skill folder (SKILL.md plus files) or a previous-product capability (folder plus sibling <name>.md)."""
    folder = Path(path).expanduser().resolve()
    require(folder.is_dir(), "La carpeta de la capacidad no existe: " + str(folder))
    skill, sibling = folder / "SKILL.md", folder.with_name(folder.name + ".md")
    if skill.is_file():
        definition_file, definition = skill, "skill"
    else:
        require(sibling.is_file(), "La carpeta necesita un SKILL.md o un archivo hermano " + sibling.name + " con la definición de la capacidad.")
        definition_file, definition = sibling, "capability-folder-with-sibling-definition"
    meta, raw, body = parse_frontmatter(definition_file.read_text(encoding="utf-8"))
    title = meta.get("name") or folder.name
    return capability(store, title, body.strip() + "\n", scope, test_evidence or [], entity=entity, expected=expected, status=status,
                      attachments=_attachments(folder, {skill}), description=meta.get("description") or None, frontmatter=raw, definition=definition)
