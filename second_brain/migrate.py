"""Migration from a Second Brain 4.3.1 vault into a Second Brain 5.0 instance.

The 4.3.1 vault is only ever opened for reading. Three passes:

1. Mechanical: originals into the 5.0 vault by SHA-256 (copy, hard link or skip),
   notes with their identity, links with a reason, provenance, dependencies with
   the revision read, jobs with a contract derived from the approved plan,
   receipts and records preserved as originals, user capabilities.
2. Review: category and authorship of knowledge from its epistemic status and the
   role of its sources (a quotation never becomes a user position), profiles as
   declared preferences only when a user source supports them, index issues listed.
3. Round trip: counts per kind, hashes of texts and originals, sampled links and an
   untouched-source check, written to ``migracion/informe.json`` and ``.md``.

Every write is idempotent: an entity whose migration fingerprint is already stored is
skipped, so a repeated or interrupted run completes without duplicating anything.
"""
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

from .memory import NOTE_CATEGORIES, NOTE_STATUSES
from .store import BrainError, Store, atomic, canonical, digest, now, require

MIGRATOR = "second-brain-4.3.1-to-5.0.0/3"
SOURCE_VERSION = "4.3.1"
TARGET_VERSION = "5.0.0"
MAX_NOTE_BYTES = 512 * 1024
HISTORICAL = {"historial", "operaciones", "recibos", "eventos", "evidencias", "entregables", "planes", "procesados"}
TEXT_SUFFIXES = {".md", ".json", ".txt", ".yaml", ".yml", ".csv", ".html", ".htm", ".css", ".js", ".mjs", ".py",
                 ".typ", ".svg", ".xml", ".tsv", ".log", ""}
RECORD_DIRS = ("planes", "recibos", "evidencias", "fuentes", "respuestas", "artefactos")
DELIVERABLE_DIRS = ("entregables",)
ARCHIVES = ("memoria/historial", "memoria/operaciones")
ORIGINALS_MODES = ("clone", "copy", "link", "skip")
SKIP_TOP = {".git", "entorno", ".obsidian", ".DS_Store"}

# Epistemic status of a 4.3.1 knowledge note -> 5.0 category (D12; bloque T).
EPISTEMIC = {
    "referencia-citada": "external_claim", "marco-institucional": "external_claim", "feedback-externo": "external_claim",
    "reflexion-propia": "user_position", "hipotesis-propia": "hypothesis", "sintesis-agente": "synthesis",
    "practica-observada": "experience", "pregunta-agente": "question",
}
REVIEW_STATUS = {"current": "current", "needs_review": "needs_review", "superseded": "superseded", "archived": "archived"}


# --------------------------------------------------------------------------------------------
# A small YAML reader for 4.3.1 frontmatter (block maps and lists, quoted, plain and block
# scalars, flow collections). 5.0 has no dependencies; JSON frontmatter is read as JSON.
# Dates stay as the exact text written; anything outside the subset raises ValueError.
# --------------------------------------------------------------------------------------------

_KEY = re.compile(r"""^(?P<key>"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s#'"\[\]{},:\-?][^#]*?|-[^\s#][^#]*?)\s*:(?:\s+|$)(?P<rest>.*)$""")
_INT = re.compile(r"^[-+]?(?:0|[1-9][0-9_]*)$")
_FLOAT = re.compile(r"^[-+]?(?:[0-9][0-9_]*)?\.[0-9_]+(?:[eE][-+]?[0-9]+)?$|^[-+]?[0-9][0-9_]*(?:\.[0-9_]*)?[eE][-+]?[0-9]+$")
_ESCAPES = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v", "f": "\f", "r": "\r", "e": "\x1b",
            " ": " ", '"': '"', "/": "/", "\\": "\\", "N": "\x85", "_": "\xa0", "L": " ", "P": " "}


def _plain(value):
    text = value.strip()
    low = text.lower()
    if low in {"", "~", "null"}:
        return None
    if low in {"true", "yes", "on"}:
        return True
    if low in {"false", "no", "off"}:
        return False
    if _INT.match(text):
        return int(text.replace("_", ""))
    if _FLOAT.match(text):
        return float(text.replace("_", ""))
    if low in {".inf", "+.inf"}:
        return float("inf")
    if low == "-.inf":
        return float("-inf")
    return text


def _strip_comment(text):
    """Remove a trailing ` # comment` from a plain scalar."""
    match = re.search(r"\s#", text)
    return text[:match.start()] if match else text


def _fold(lines):
    """Fold a multi-line flow scalar: a line break is a space, each empty line a newline."""
    if len(lines) == 1:
        return lines[0]
    parts = [lines[0].rstrip()] + [line.strip() for line in lines[1:-1]] + [lines[-1].lstrip()]
    out, blanks = parts[0], 0
    for part in parts[1:]:
        if not part:
            blanks += 1
            continue
        out += "\n" * blanks if blanks else " "
        out += part
        blanks = 0
    return out + "\n" * blanks


def _double(text):
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c != "\\":
            out.append(c); i += 1; continue
        n = text[i + 1] if i + 1 < len(text) else ""
        if n in _ESCAPES:
            out.append(_ESCAPES[n]); i += 2
        elif n in "xuU":
            width = {"x": 2, "u": 4, "U": 8}[n]
            out.append(chr(int(text[i + 2:i + 2 + width], 16))); i += 2 + width
        elif n == "\n":
            i += 2
        else:
            raise ValueError("escape YAML desconocido")
    return "".join(out)


class _Flow:
    """Flow collections: [a, 'b', {c: d}]."""

    def __init__(self, text):
        self.s, self.i = text, 0

    def ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t\n":
            self.i += 1

    def value(self):
        self.ws()
        c = self.s[self.i] if self.i < len(self.s) else ""
        if c == "[":
            self.i += 1; items = []
            while True:
                self.ws()
                if self.s[self.i] == "]":
                    self.i += 1; return items
                items.append(self.value()); self.ws()
                if self.s[self.i] == ",":
                    self.i += 1
                elif self.s[self.i] != "]":
                    raise ValueError("lista YAML mal formada")
        if c == "{":
            self.i += 1; items = {}
            while True:
                self.ws()
                if self.s[self.i] == "}":
                    self.i += 1; return items
                key = self.value(); self.ws()
                if self.s[self.i] != ":":
                    raise ValueError("mapa YAML mal formado")
                self.i += 1
                items[key] = self.value(); self.ws()
                if self.s[self.i] == ",":
                    self.i += 1
                elif self.s[self.i] != "}":
                    raise ValueError("mapa YAML mal formado")
        if c == '"':
            j = self.i + 1
            while self.s[j] != '"':
                j += 2 if self.s[j] == "\\" else 1
            raw, self.i = self.s[self.i + 1:j], j + 1
            return _double(_fold(raw.split("\n")))
        if c == "'":
            j = self.i + 1
            while True:
                if self.s[j] == "'" and self.s[j + 1:j + 2] == "'":
                    j += 2; continue
                if self.s[j] == "'":
                    break
                j += 1
            raw, self.i = self.s[self.i + 1:j], j + 1
            return _fold(raw.replace("''", "'").split("\n"))
        j = self.i
        while j < len(self.s) and self.s[j] not in ",]}" and not (self.s[j] == ":" and self.s[j + 1:j + 2] in (" ", ",", "]", "}", "")):
            j += 1
        raw, self.i = self.s[self.i:j], j
        return _plain(" ".join(raw.split()))


class _Block:
    def __init__(self, text):
        self.lines = text.replace("\r\n", "\n").split("\n")
        self.i = 0
        self.anchors = {}

    def anchored(self, rest):
        """Split a leading anchor (&name) or resolve an alias (*name); tags stay unsupported."""
        if rest.startswith("!"):
            raise ValueError("etiquetas YAML no admitidas")
        if rest.startswith("*"):
            name = rest[1:].split()[0]
            require_known = name in self.anchors
            if not require_known:
                raise ValueError("alias YAML desconocido: " + name)
            return None, json.loads(json.dumps(self.anchors[name]))
        if rest.startswith("&"):
            parts = rest[1:].split(None, 1)
            return parts[0], (parts[1].strip() if len(parts) > 1 else "")
        return None, rest

    @staticmethod
    def indent(line):
        return len(line) - len(line.lstrip(" "))

    def skip(self):
        while self.i < len(self.lines):
            stripped = self.lines[self.i].strip()
            if stripped and not stripped.startswith("#"):
                return True
            self.i += 1
        return False

    def node(self, minimum):
        if not self.skip():
            return None
        line = self.lines[self.i]
        indent = self.indent(line)
        if indent < minimum:
            return None
        if "\t" in line[:indent + 1]:
            raise ValueError("tabulador en la sangría YAML")
        stripped = line.strip()
        if stripped == "-" or stripped.startswith("- "):
            return self.sequence(indent)
        if _KEY.match(stripped):
            return self.mapping(indent)
        self.i += 1
        return self.inline(stripped, indent - 1)

    def mapping(self, indent):
        result = {}
        while self.skip():
            line = self.lines[self.i]
            if self.indent(line) != indent:
                if self.indent(line) > indent:
                    raise ValueError("sangría YAML inesperada en la línea %d" % (self.i + 1))
                break
            match = _KEY.match(line.strip())
            if not match:
                break
            key = match.group("key")
            if key[0] == '"':
                key = _double(key[1:-1])
            elif key[0] == "'":
                key = key[1:-1].replace("''", "'")
            else:
                key = key.strip()
            rest = match.group("rest").strip()
            self.i += 1
            if rest.startswith("#"):
                rest = ""
            anchor, rest = self.anchored(rest)
            if not isinstance(rest, str):
                result[key] = rest
                continue
            if not rest:
                if self.skip() and self.indent(self.lines[self.i]) == indent and self.lines[self.i].strip()[:2] in ("- ", "-"):
                    value = self.sequence(indent)
                else:
                    value = self.node(indent + 1)
            elif rest[0] in "|>":
                value = self.block_scalar(rest, indent)
            else:
                value = self.inline(rest, indent)
            if key in result:
                raise ValueError("clave YAML repetida: " + key)
            if anchor:
                self.anchors[anchor] = value
            result[key] = value
        return result

    def sequence(self, indent):
        result = []
        while self.skip():
            line = self.lines[self.i]
            stripped = line.strip()
            if self.indent(line) != indent or not (stripped == "-" or stripped.startswith("- ")):
                if self.indent(line) > indent:
                    raise ValueError("sangría YAML inesperada en la línea %d" % (self.i + 1))
                break
            content = line[indent + 1:]
            if not content.strip():
                self.i += 1
                result.append(self.node(indent + 1))
                continue
            column = indent + 1 + self.indent(content)
            body = content.strip()
            anchor, body = self.anchored(body)
            if not isinstance(body, str):
                self.i += 1
                result.append(body)
                continue
            if anchor:
                if not body:
                    self.i += 1
                    value = self.node(indent + 1)
                else:
                    self.lines[self.i] = " " * column + body
                    value = self.node(column)
                self.anchors[anchor] = value
                result.append(value)
                continue
            if body.startswith("- ") or body == "-" or (_KEY.match(body) and body[0] not in "[{\"'"):
                self.lines[self.i] = " " * column + body
                result.append(self.node(column))
            elif body[0] in "|>":
                self.i += 1
                result.append(self.block_scalar(body, indent))
            else:
                self.i += 1
                result.append(self.inline(body, indent))
        return result

    def continuation(self, parent):
        lines = []
        while self.i < len(self.lines):
            line = self.lines[self.i]
            if line.strip() and (self.indent(line) <= parent or line.strip().startswith("#") and self.indent(line) <= parent):
                break
            if not line.strip():
                # A blank line only continues the scalar when a deeper line follows.
                j = self.i
                while j < len(self.lines) and not self.lines[j].strip():
                    j += 1
                if j >= len(self.lines) or self.indent(self.lines[j]) <= parent:
                    break
            lines.append(line); self.i += 1
        return lines

    def inline(self, rest, parent):
        if rest[0] in "[{":
            text, depth = rest, 0
            while True:
                try:
                    flow = _Flow(text); value = flow.value(); flow.ws()
                    if flow.i < len(text) and not text[flow.i:].lstrip().startswith("#"):
                        raise ValueError("texto tras colección YAML")
                    return value
                except IndexError:
                    if self.i >= len(self.lines):
                        raise ValueError("colección YAML sin cerrar")
                    text += "\n" + self.lines[self.i]; self.i += 1
                    depth += 1
        if rest[0] in "\"'":
            quote, lines = rest[0], [rest[1:]]
            def closed(parts):
                text = "\n".join(parts)
                if quote == "'":
                    return re.search(r"(?<!')'(?:'')*(?!')", text.replace("''", "")) is not None
                j = 0
                while j < len(text):
                    if text[j] == "\\":
                        j += 2; continue
                    if text[j] == '"':
                        return True
                    j += 1
                return False
            while not closed(lines):
                require_more = self.i < len(self.lines)
                if not require_more:
                    raise ValueError("cadena YAML sin cerrar")
                lines.append(self.lines[self.i]); self.i += 1
            text = "\n".join(lines)
            if quote == "'":
                j = 0
                while True:
                    if text[j] == "'" and text[j + 1:j + 2] == "'":
                        j += 2; continue
                    if text[j] == "'":
                        break
                    j += 1
                tail = text[j + 1:].strip()
                if tail and not tail.startswith("#"):
                    raise ValueError("texto tras cadena YAML")
                return _fold(text[:j].split("\n")).replace("''", "'")
            j = 0
            while text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            tail = text[j + 1:].strip()
            if tail and not tail.startswith("#"):
                raise ValueError("texto tras cadena YAML")
            raw = text[:j]
            # An escaped line break joins lines without a space.
            raw = re.sub(r"\\\n[ \t]*", "", raw)
            return _double(_fold(raw.split("\n")))
        if rest[0] in "`@%":
            raise ValueError("un escalar YAML no puede empezar por " + rest[0])
        first = _strip_comment(rest)
        more = [_strip_comment(line) for line in self.continuation(parent)]
        if re.search(r":(\s|$)", first) or any(re.search(r":(\s|$)", line) for line in more):
            raise ValueError("valores de mapa no permitidos dentro de un escalar YAML")
        if not more:
            return _plain(first)
        return _fold([first] + more).strip() if any(m.strip() for m in more) else _plain(first)

    def block_scalar(self, header, parent):
        style, chomp, explicit = header[0], "clip", None
        for c in _strip_comment(header[1:]).strip():
            if c in "+-":
                chomp = "keep" if c == "+" else "strip"
            elif c.isdigit():
                explicit = int(c)
        raw = []
        while self.i < len(self.lines):
            line = self.lines[self.i]
            if line.strip() and self.indent(line) <= parent:
                break
            raw.append(line); self.i += 1
        content = [line for line in raw if line.strip()]
        if explicit:
            width = max(parent, 0) + explicit
        else:
            width = self.indent(content[0]) if content else 0
        lines = [line[width:] if line.strip() else "" for line in raw]
        kept = list(lines)
        while lines and not lines[-1]:
            lines.pop()
        trailing = len(kept) - len(lines)
        if style == "|":
            text = "\n".join(lines)
        else:
            text, previous, blanks = "", None, 0
            for line in lines:
                if not line:
                    blanks += 1
                    continue
                more = line[0] in " \t"
                if previous is None:
                    text += "\n" * blanks + line
                elif previous == "normal" and not more:
                    text += ("\n" * blanks if blanks else " ") + line
                else:
                    text += "\n" * (blanks + 1) + line
                blanks, previous = 0, "more" if more else "normal"
        if not lines:
            return "\n" * trailing if chomp == "keep" else ""
        if chomp == "strip":
            return text
        if chomp == "keep":
            return text + "\n" * (1 + trailing)
        return text + "\n"


def yaml_load(text):
    """Parse the YAML subset used by 4.3.1 frontmatter; JSON is tried first."""
    stripped = text.strip()
    if stripped.startswith(("{", "[")):
        try:
            return json.loads(stripped)
        except ValueError:
            pass
    parser = _Block(text)
    value = parser.node(0)
    if parser.skip():
        raise ValueError("contenido YAML sobrante en la línea %d" % (parser.i + 1))
    return value


def split_frontmatter(text):
    """Same rule as 4.3.1: ``---\\n`` header ``\\n---\\n`` body. Returns (header, body) or (None, text)."""
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n") or "\n---\n" not in text[4:]:
        return None, text
    header, body = text[4:].split("\n---\n", 1)
    return header, body


# --------------------------------------------------------------------------------------------
# Reading the 4.3.1 vault. Only open(..., "rb"), stat and directory listings; never a write.
# --------------------------------------------------------------------------------------------

def sha256_file(path, chunk=4 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        while True:
            block = stream.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def _index_entries(text):
    """Rows of a 4.3.1 index table: (id, path). Same rule as sistema/controles/memoria.py."""
    for line in text.splitlines():
        cells = [cell.strip().strip("`") for cell in line.strip().strip("|").split("|")]
        if not line.lstrip().startswith("|") or len(cells) < 2:
            continue
        identity, value = cells[:2]
        if not identity or identity in ("ID", "id", "—") or set(identity) <= {"-", ":"}:
            continue
        link = re.search(r"\]\((?:<([^>]+)>|([^)]*))\)", value)
        target = None
        if link:
            target = unquote(link.group(1) or link.group(2)).split("#", 1)[0]
            value = str(Path("memoria") / target)
        yield identity, value, target


def _safe(root, value):
    """Resolve a vault-relative path; never absolute, outside the vault or through a symlink."""
    if not value or Path(value).is_absolute():
        raise ValueError("ruta absoluta o vacía")
    path = root / value
    resolved = path.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError("la ruta sale de la bóveda: " + value)
    cursor = path
    while cursor != root:
        if cursor.is_symlink():
            raise ValueError("enlace simbólico")
        if cursor == cursor.parent:
            raise ValueError("ruta fuera de la bóveda")
        cursor = cursor.parent
    return resolved


def _jsonable(value):
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    if isinstance(value, float) and value != value:
        return None
    if isinstance(value, float) and value in (float("inf"), float("-inf")):
        return str(value)
    return value


def _strings(value):
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(v) for v in value if isinstance(v, (str, int, float)) and str(v).strip()]
    return []


def _resource_path(value):
    """4.3.1 storage paths: vault-relative, or sb-resource://resources/<vault-relative>."""
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    for prefix in ("sb-resource://resources/", "sb-resource://"):
        if value.startswith(prefix):
            return value[len(prefix):]
    if "://" in value:
        return None
    return value


class Legacy:
    """Read-only view of a Second Brain 4.3.1 vault."""

    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        require(self.root.is_dir(), "No existe la bóveda de origen: " + str(root))
        require((self.root / "memoria").is_dir(), "La carpeta no parece una bóveda Second Brain 4.3.1 (falta memoria/).")
        self.notes = {}          # id -> note
        self.issues = []
        self.indexed = {}        # rel -> set(ids)
        self.read_hashes = {}    # rel -> sha256 of every text file read
        self.encargos = []
        self.capabilities = []
        self.groups = {}         # originals group key -> group
        self.archives = []
        self.projects = []
        self.unmigrated = {}

    # ---- low level -------------------------------------------------------------------------
    def read(self, rel):
        data = (self.root / rel).read_bytes()
        self.read_hashes[rel] = digest(data)
        return data

    def rel(self, path):
        return Path(path).relative_to(self.root).as_posix()

    def files(self, folder):
        """Regular files below a vault folder, sorted; symlinks are reported and skipped."""
        base = self.root / folder
        if not base.is_dir() or base.is_symlink():
            return []
        result = []
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if not (Path(dirpath) / d).is_symlink() and d not in {".git"})
            for name in sorted(filenames):
                path = Path(dirpath) / name
                if name == ".DS_Store":
                    continue
                if path.is_symlink():
                    self.issues.append({"type": "symlink_skipped", "path": self.rel(path)})
                    continue
                if path.is_file():
                    result.append(path)
        return result

    # ---- catalogue (same rules as the 4.3.1 index) ------------------------------------------
    def scan(self):
        self._catalog()
        self._encargos()
        self._capabilities()
        self._originals()
        self._archives()
        self._projects()
        self._unmigrated()
        return self

    def _parse_note(self, rel):
        path = self.root / rel
        if path.stat().st_size > MAX_NOTE_BYTES:
            self.issues.append({"type": "note_too_large", "path": rel})
            return None
        raw = self.read(rel)
        try:
            text = raw.decode("utf-8")
            header, body = split_frontmatter(text)
            if header is None:
                return {"_missing": True}
            data = yaml_load(header)
            if not isinstance(data, dict) or not isinstance(data.get("id"), str) or not 1 <= len(data["id"]) <= 256:
                raise ValueError("id de nota ausente o inválido")
        except (UnicodeError, ValueError, IndexError, KeyError, TypeError) as error:
            self.issues.append({"type": "note_unreadable", "path": rel, "detail": str(error)[:300]})
            return None
        if not data.get("kind"):
            # 4.3.1 skipped these silently; here they are an issue and a generic note.
            self.issues.append({"type": "kind_missing", "id": data["id"], "path": rel})
            data = dict(data, kind="untyped")
        title = next((line.lstrip("# ") for line in body.splitlines() if line.startswith("# ")), data["id"])
        return {"id": data["id"], "path": rel, "kind": str(data["kind"]), "meta": _jsonable(data), "body": body, "raw_text": text,
                "title": title.strip() or data["id"], "sha256": digest(raw), "bytes": len(raw)}

    def _catalog(self):
        paths, indexed = set(), {}
        indexes = ["memoria/indice.md"] + sorted(self.rel(p) for p in self.root.glob("proyectos/*/encargos/*/indice.md"))
        self.index_rows = 0
        for index in indexes:
            try:
                text = _safe(self.root, index).read_bytes()
                self.read_hashes[index] = digest(text)
                text = text.decode("utf-8")
            except (OSError, UnicodeError, ValueError) as error:
                if index == "memoria/indice.md" or (self.root / index).exists():
                    self.issues.append({"type": "index_unreadable", "path": index, "detail": str(error)})
                continue
            for identity, value, target in _index_entries(text):
                self.index_rows += 1
                # 4.3.1 resolves every link from memoria/; an encargo index writes them relative to
                # its own folder. Try the index folder first, then the 4.3.1 rule.
                candidates = []
                if target is not None and index != "memoria/indice.md":
                    candidates.append(os.path.normpath(str(Path(index).parent / target)))
                candidates.append(os.path.normpath(value))
                chosen = next((c for c in candidates if not c.startswith("..") and (self.root / c).is_file()), None)
                value = chosen or next((c for c in candidates if not c.startswith("..")), candidates[-1])
                try:
                    path = _safe(self.root, value)
                    rel = self.rel(path)
                    if any(part in HISTORICAL for part in Path(rel).parts):
                        continue
                    if not path.is_file():
                        self.issues.append({"type": "index_target_missing", "id": identity, "path": rel, "index": index})
                        continue
                    paths.add(rel)
                    indexed.setdefault(rel, set()).add(identity)
                except (OSError, ValueError) as error:
                    self.issues.append({"type": "index_target_unsafe", "id": identity, "detail": str(error), "index": index})
        memory = self.root / "memoria"
        for path in memory.rglob("*.md"):
            rel = self.rel(path)
            if rel != "memoria/indice.md" and not any(part in HISTORICAL for part in Path(rel).parts) and not path.is_symlink():
                paths.add(rel)
        self.indexed = indexed
        duplicates = {}
        for rel in sorted(paths):
            try:
                note = self._parse_note(rel)
            except OSError as error:
                self.issues.append({"type": "note_unreadable", "path": rel, "detail": str(error)[:300]})
                continue
            if note is None:
                continue
            if note.get("_missing"):
                if rel in indexed:
                    self.issues.append({"type": "metadata_missing", "path": rel})
                continue
            identity = note["id"]
            if identity in self.notes:
                # 4.3.1 hid both copies; here the first path keeps the identity and the
                # others are migrated under a suffixed identity so nothing is lost.
                duplicates.setdefault(identity, [self.notes[identity]["path"]]).append(rel)
                note["duplicate_of"] = identity
                note["id"] = identity + "~dup-" + digest(rel.encode())[:8]
                self.issues.append({"type": "duplicate_id", "id": identity, "paths": duplicates[identity][:1] + [rel],
                                    "migrated_as": note["id"]})
            if identity not in indexed.get(rel, set()) and not note.get("duplicate_of"):
                self.issues.append({"type": "unindexed_note", "id": identity, "path": rel})
            if indexed.get(rel, set()) - {identity}:
                self.issues.append({"type": "index_identity_mismatch", "id": identity, "path": rel})
            self.notes[note["id"]] = note
        for note in self.notes.values():
            for field in ("links", "depends_on", "provenance"):
                entries = note["meta"].get(field, [])
                if entries is None:
                    entries = []
                if not isinstance(entries, list):
                    self.issues.append({"type": "metadata_list_invalid", "path": note["path"], "field": field})
                    entries = []
                clean = []
                for entry in entries:
                    if not isinstance(entry, dict):
                        self.issues.append({"type": "reference_invalid", "path": note["path"], "field": field, "value": str(entry)[:200]})
                        continue
                    clean.append(entry)
                    target = entry.get("source" if field == "provenance" else "id")
                    if field != "provenance" and isinstance(target, str) and target and target not in self.notes:
                        self.issues.append({"type": "unresolved_relation", "from": note["id"], "to": target, "field": field,
                                            "relation": entry.get("relation", "related"), "path": note["path"]})
                note[field] = clean
            if note["meta"].get("review") == "needs_review":
                self.issues.append({"type": "review_requested", "id": note["id"], "path": note["path"]})

    # ---- jobs --------------------------------------------------------------------------------
    def _encargos(self):
        by_path = {n["path"]: n for n in self.notes.values()}
        for folder in sorted(p for p in self.root.glob("proyectos/*/encargos/*") if p.is_dir() and not p.is_symlink()):
            rel = self.rel(folder)
            project, name = folder.parent.parent.name, folder.name
            estado_rel = rel + "/estado.md"
            meta, body, problem = {}, "", None
            if (folder / "estado.md").is_file():
                try:
                    text = self.read(estado_rel).decode("utf-8")
                    header, body = split_frontmatter(text)
                    meta = yaml_load(header) if header is not None else {}
                    meta = _jsonable(meta) if isinstance(meta, dict) else {}
                except (UnicodeError, ValueError, IndexError, KeyError, TypeError) as error:
                    problem = str(error)[:300]
                    self.issues.append({"type": "job_state_unreadable", "path": estado_rel, "detail": problem})
            else:
                self.issues.append({"type": "job_without_state", "path": rel})
            identity = meta.get("id") if isinstance(meta.get("id"), str) and meta.get("id").strip() else "encargo-" + project + "-" + name
            note = by_path.get(estado_rel)
            if note is not None:
                identity = note["id"]
                note["consumed_by_job"] = True
            records, deliverables, rest = [], [], []
            for path in self.files(rel):
                inner = path.relative_to(folder).parts
                if len(inner) == 1 or inner[0] in RECORD_DIRS:
                    records.append(path)
                elif inner[0] in DELIVERABLE_DIRS:
                    deliverables.append(path)
                else:
                    rest.append(path)
            plans = [p for p in records if p.relative_to(folder).parts[0] == "planes"]
            receipts = [p for p in records if p.relative_to(folder).parts[0] == "recibos" and p.suffix.lower() == ".json"
                        and (len(p.relative_to(folder).parts) == 2 or p.name.lower().startswith(("recibo", "receipt")))]
            plan_docs = []
            for path in plans:
                if path.suffix.lower() == ".json":
                    try:
                        doc = json.loads(self.read(self.rel(path)).decode("utf-8"))
                        if isinstance(doc, dict):
                            plan_docs.append((self.rel(path), doc))
                    except (UnicodeError, ValueError) as error:
                        self.issues.append({"type": "plan_unreadable", "path": self.rel(path), "detail": str(error)[:200]})
            self.encargos.append({"id": identity, "project": project, "name": name, "path": rel, "meta": meta, "body": body or "",
                                  "note": note, "records": records, "deliverables": deliverables, "rest": rest,
                                  "plans": plans, "plan_docs": plan_docs, "receipts": receipts, "state_problem": problem})

    # ---- capabilities ------------------------------------------------------------------------
    def _capabilities(self):
        base = self.root / "capacidades" / "usuario"
        if not base.is_dir():
            return
        for folder in sorted(p for p in base.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith(".")):
            sibling = folder.with_name(folder.name + ".md")
            meta = {}
            if sibling.is_file():
                try:
                    header, _ = split_frontmatter(self.read(self.rel(sibling)).decode("utf-8"))
                    meta = _jsonable(yaml_load(header)) if header is not None else {}
                    meta = meta if isinstance(meta, dict) else {}
                except (UnicodeError, ValueError) as error:
                    self.issues.append({"type": "capability_definition_unreadable", "path": self.rel(sibling), "detail": str(error)[:200]})
            identity = meta.get("id") if isinstance(meta.get("id"), str) and meta["id"].strip() else folder.name
            files = self.files(self.rel(folder))
            for path in files:
                if path.name == "SKILL.md" or path.suffix.lower() in TEXT_SUFFIXES:
                    pass
            self.capabilities.append({"id": identity, "name": folder.name, "path": self.rel(folder), "folder": folder,
                                      "sibling": sibling if sibling.is_file() else None, "meta": meta, "files": files})

    # ---- originals ---------------------------------------------------------------------------
    def _originals(self):
        for path in self.files("adjuntos"):
            rel = self.rel(path)
            parts = Path(rel).parts
            if len(parts) >= 5 and parts[2] == "originales":
                key = parts[3]
            else:
                key = "adjuntos:" + "/".join(parts[1:-1])
                self.issues.append({"type": "original_outside_originales", "path": rel})
            group = self.groups.setdefault(key, {"id": key, "files": []})
            group["files"].append(path)

    def _archives(self):
        for name, folder in (("memoria-historial", "memoria/historial"), ("memoria-operaciones", "memoria/operaciones")):
            self.archives.append({"name": name, "path": folder, "files": self.files(folder)})
        for name, rel in (("memoria-indice", "memoria/indice.md"), ("capacidades-indice", "capacidades/usuario/indice.md")):
            if (self.root / rel).is_file():
                self.archives.append({"name": name, "path": rel, "files": [self.root / rel]})

    def _projects(self):
        for folder in sorted(p for p in (self.root / "proyectos").glob("*") if p.is_dir() and not p.is_symlink()):
            encargos = [e for e in self.encargos if e["project"] == folder.name]
            self.projects.append({"name": folder.name, "encargos": len(encargos), "state": (folder / "estado.md").is_file()})

    def covered(self):
        paths = {n["path"] for n in self.notes.values()}
        for e in self.encargos:
            paths.update(self.rel(p) for p in e["records"] + e["deliverables"])
        for c in self.capabilities:
            paths.update(self.rel(p) for p in c["files"])
            if c["sibling"]:
                paths.add(self.rel(c["sibling"]))
        for g in self.groups.values():
            paths.update(self.rel(p) for p in g["files"])
        for a in self.archives:
            paths.update(self.rel(p) for p in a["files"])
        return paths

    def _unmigrated(self):
        covered = self.covered()
        areas = {}
        for top in sorted(self.root.iterdir()):
            if top.name in SKIP_TOP or top.is_symlink():
                continue
            files = [top] if top.is_file() else self.files(top.name)
            for path in files:
                rel = self.rel(path)
                if rel in covered:
                    continue
                parts = Path(rel).parts
                area = "/".join(parts[:2]) if parts[0] == "proyectos" and len(parts) > 2 else parts[0]
                entry = areas.setdefault(area, {"files": 0, "bytes": 0})
                entry["files"] += 1
                entry["bytes"] += path.stat().st_size
        self.unmigrated = areas


# --------------------------------------------------------------------------------------------
# Review rules: who originated a source and which 5.0 category a 4.3.1 knowledge note takes.
# --------------------------------------------------------------------------------------------

# Explicit markers of a human message or feedback, matched as whole tokens in the `source`,
# `kind` or `role` fields of a 4.3.1 provenance entry. Never in paths, locations or URLs: a
# vault called «second-brain-ivan», a book «by the author» or «Human Relations» are not the user.
USER_MARKERS = (("mensaje", "humano"), ("mensajes", "humanos"), ("human", "message"), ("user", "message"),
                ("feedback", "humano"), ("human", "feedback"), ("user", "feedback"), ("feedback",), ("usuario",),
                ("peticion", "humana"), ("aprobacion", "humana"), ("instruccion", "humana"))
USER_KINDS = {"human", "user", "human_message", "user_message", "feedback", "human_feedback", "direct_user_feedback", "user_feedback"}
ASSISTANT_MARKERS = (("imagegen",), ("image", "gen"), ("generado",), ("generada",), ("generated",), ("agente",),
                     ("agent",), ("assistant",), ("codex",), ("claude",), ("subagente",), ("runtime",))
NOT_A_MARKER = re.compile(r"^\s*(?:file:|dropbox:|sb-resource:|/|\./|\.\./)|\S/\S", re.IGNORECASE)
ATTACHMENT_STEMS = ("adjunt", "archivo", "pdf", "captura", "aportad", "proporcionad", "documento", "imagen", "audio", "memoria",
                    "png", "jpg", "foto", "video", "texto", "screenshot")
WEAK_USER_HINT = re.compile(r"iv[aá]n|autor|author|human|usuario|user", re.IGNORECASE)
KEYWORDS = (("pregunta", "question"), ("autorrelato", "user_position"), ("autodescripcion", "user_position"),
            ("propia", "user_position"), ("testimonio", "user_position"), ("mandato-humano", "user_position"),
            ("referencia", "external_claim"), ("cita", "external_claim"), ("marco", "external_claim"),
            ("externo", "external_claim"), ("documento", "external_claim"), ("historic", "external_claim"),
            ("sintesis", "synthesis"), ("hipotesis", "hypothesis"), ("propuesta", "hypothesis"), ("modelo", "hypothesis"),
            ("esquema", "hypothesis"), ("interpretaci", "hypothesis"), ("practica", "experience"),
            ("experiencia", "experience"), ("comprobado", "experience"))


def _fold_text(value):
    return unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()


def _tokens(value):
    return re.findall(r"[a-z0-9]+", _fold_text(value))


def _has(tokens, markers):
    for marker in markers:
        n = len(marker)
        if any(tuple(tokens[i:i + n]) == marker for i in range(len(tokens) - n + 1)):
            return True
    return False


def _entry_role(entry):
    """user / assistant / None for one 4.3.1 provenance entry, from source, kind and role only."""
    if not isinstance(entry, dict):
        return None
    if str(entry.get("role", "")).strip().lower() == "user" or str(entry.get("kind", "")).strip().lower() in USER_KINDS:
        return "user"
    value = entry.get("source")
    if not isinstance(value, str) or not value.strip() or NOT_A_MARKER.search(value.strip()):
        return None
    tokens = _tokens(value)
    # Material the person handed over (a PDF, captures, an attachment) keeps its own author.
    if any(t.startswith(ATTACHMENT_STEMS) for t in tokens):
        return None
    if _has(tokens, USER_MARKERS):
        return "user"
    if _has(tokens, ASSISTANT_MARKERS) or str(entry.get("kind", "")).strip().lower() in {"agent_relay", "produced_from", "runtime"}:
        return "assistant"
    return None


def classify_role(entries):
    """Role of whoever originated a source, from what 4.3.1 recorded about it.

    `entries` are provenance entries (dicts with source/kind/role) or bare reference strings.
    user only when every entry carries an explicit human-message marker; assistant only when
    every entry names a generator or agent; anything else is external, the conservative
    default that can never support a user position. Returns (role, basis, needs_confirmation).
    """
    entries = [{"source": e} if isinstance(e, str) else e for e in entries if isinstance(e, (str, dict))]
    entries = [e for e in entries if any(str(e.get(k, "")).strip() for k in ("source", "kind", "role"))]
    if not entries:
        return "external", "default:external", False
    roles = [_entry_role(e) for e in entries]
    hint = any(WEAK_USER_HINT.search(" ".join(str(e.get(k, "")) for k in ("source", "location", "kind"))) for e in entries)
    if all(r == "user" for r in roles):
        return "user", "marker:human_message", False
    if all(r == "assistant" for r in roles):
        return "assistant", "marker:generator_or_agent", False
    if any(r == "user" for r in roles):
        return "external", "mixed:user_and_other_origins", True
    if any(re.match(r"https?://", str(e.get("source", "")).strip()) for e in entries):
        return "external", "url", hint
    return "external", "default:external", hint


def category_for(status):
    """(category, basis) for a 4.3.1 epistemic status; None when nothing matches."""
    if not isinstance(status, str) or not status.strip():
        return None, "sin estado epistémico"
    key = status.strip()
    if key in EPISTEMIC:
        return EPISTEMIC[key], "estado epistémico estándar"
    folded = _fold_text(key)
    for word, category in KEYWORDS:
        if word in folded:
            return category, "palabra clave «" + word + "» en un estado no estándar"
    return None, "estado epistémico no estándar sin correspondencia"


def _glob_match(identity, patterns):
    import fnmatch
    return any(fnmatch.fnmatchcase(identity, p) for p in patterns)


# --------------------------------------------------------------------------------------------
# Migration plan, writer, verification and report.
# --------------------------------------------------------------------------------------------

def _slug(text):
    value = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")[:120] or "x"


class Item:
    __slots__ = ("entity", "kind", "legacy_kind", "legacy_id", "path", "refs", "data", "files", "text_files", "order")

    def __init__(self, entity, kind, legacy_kind, legacy_id, path=None, data=None):
        self.entity, self.kind, self.legacy_kind, self.legacy_id, self.path = entity, kind, legacy_kind, legacy_id, path
        self.refs = []          # entities whose current revision this item cites (provenance, depends_on)
        self.data = data or {}
        self.files = []         # (rel, role) originals governed by --originals
        self.text_files = []    # rel of text records always preserved as blobs
        self.order = 0


class Migration:
    def __init__(self, source, root=None, vault=None, originals="clone", dry_run=False, user_sources=None,
                 report=None, sample=200, seed=431, declaration=None, only_originals=False):
        require(originals in ORIGINALS_MODES, "Modo de originales: clone, copy, link o skip.")
        require(declaration is None or (isinstance(declaration, str) and declaration.strip()), "La declaración debe ser la cita literal de la persona.")
        require(not only_originals or (originals != "skip" and not dry_run), "--only-originals trae bytes: usa clone, copy o link, sin --dry-run.")
        self.declaration = declaration.strip() if declaration else None
        self.only_originals = only_originals
        self.source = Path(source).expanduser().resolve()
        self.root = Path(root).expanduser().resolve() if root else None
        require(dry_run or self.root, "Indica la instancia 5.0 de destino con --root.")
        if self.root:
            require(not _overlaps(self.root, self.source),
                    "El destino no puede estar dentro de la bóveda 4.3.1 ni contenerla; la bóveda de origen solo se lee.")
        if vault:
            require(not _overlaps(Path(vault).expanduser().resolve(), self.source),
                    "El almacén de originales no puede estar dentro de la bóveda 4.3.1 ni contenerla; la bóveda de origen solo se lee.")
        self.vault = vault
        self.mode = originals
        self.dry_run = dry_run
        self.user_sources = list(user_sources or [])
        self.report_path = Path(report).expanduser().resolve() if report else None
        if self.report_path:
            require(not _overlaps(self.report_path, self.source), "El informe no puede escribirse dentro de la bóveda 4.3.1.")
        self.sample = sample
        self.rng = random.Random(seed)
        self.issues = []
        self.items = {}
        self.map = {}          # 4.3.1 id -> 5.0 entity
        self.cycle_edges = []
        self.review = {"categories": {}, "downgraded_user_positions": [], "needs_review": [], "keyword_mapped": [],
                       "profiles_as_preferences": [], "profiles_as_notes": [], "source_roles": {}}
        self.store = None
        self.stats = {"written": 0, "unchanged": 0, "updated": 0, "changed_in_5_0": 0, "originals_cloned": 0, "originals_copied": 0,
                      "originals_linked": 0, "originals_reused": 0, "originals_pending": 0, "bytes_copied": 0, "link_failures": 0,
                      "clone_fallback_copies": 0}
        self.clone_fallback_noted = False
        self.changed_in_5_0 = set()

    # ---- planning -----------------------------------------------------------------------------
    def plan(self):
        L = self.legacy = Legacy(self.source).scan()
        self.issues = list(L.issues)
        notes = L.notes
        self.declared_entity = None
        if self.user_sources and self.declaration:
            self.declared_entity = "source/declaracion-migracion-" + digest(self.declaration.encode("utf-8"))[:16]
        elif self.user_sources:
            self.issues.append({"type": "user_source_without_declaration", "patterns": self.user_sources,
                                "detail": "--user-source sin --user-source-declaration: los patrones no se aplican."})
        # Role of every 4.3.1 source note (review pass input).
        roles = {}
        self.roles_to_confirm = []
        for note in notes.values():
            if note["kind"] != "source":
                continue
            if self.declared_entity and _glob_match(note["id"], self.user_sources):
                roles[note["id"]] = ("user", "declared:--user-source:" + self.declared_entity)
                continue
            role, basis, confirm = classify_role(note["provenance"])
            roles[note["id"]] = (role, basis)
            if confirm:
                self.roles_to_confirm.append({"id": note["id"], "role": role, "basis": basis,
                                              "provenance": [str(p.get("source"))[:160] for p in note["provenance"]][:5]})
        self.roles = roles
        # Jobs first take their identities (an encargo state note becomes its job).
        used = set()
        for e in L.encargos:
            entity = "job/" + e["id"]
            if entity in used:
                entity += "~" + digest(e["path"].encode())[:8]
                self.issues.append({"type": "job_identity_repeated", "id": e["id"], "path": e["path"], "migrated_as": entity})
            used.add(entity)
            e["entity"] = entity
            if e["note"] is not None:
                self.map[e["note"]["id"]] = entity
            else:
                self.map.setdefault(e["id"], entity)
        # Notes.
        for identity, note in notes.items():
            if note.get("consumed_by_job"):
                continue
            kind = note["kind"]
            prefix = "source" if kind == "source" else "note"
            self.map[identity] = prefix + "/" + identity
        for c in L.capabilities:
            self.map.setdefault(c["id"], "capability/" + c["id"])
        for key, group in L.groups.items():
            if key not in self.map:
                ident = key if not key.startswith("adjuntos:") else "adjuntos-" + _slug(key[9:])
                self.map[key] = "source/" + ident
                group["orphan"] = True
        # External references cited as provenance become reference sources.
        self.references = {}
        for note in notes.values():
            for p in note["provenance"]:
                target = p.get("source")
                if isinstance(target, str) and target.strip() and target not in self.map:
                    ref = self.references.setdefault(target, {"scopes": set(), "citations": 0, "entries": []})
                    ref["scopes"].update(_strings(note["meta"].get("scopes")))
                    ref["citations"] += 1
                    ref["entries"].append({k: p.get(k) for k in ("source", "kind", "role") if p.get(k) is not None})
        for target, ref in self.references.items():
            entity = "source/ref-" + digest(target.encode())[:20]
            self.map[target] = entity
            if self.declared_entity and _glob_match(target, self.user_sources):
                ref["role"] = ("user", "declared:--user-source:" + self.declared_entity)
            else:
                role, basis, confirm = classify_role(ref["entries"])
                ref["role"] = (role, basis)
                if confirm:
                    self.roles_to_confirm.append({"reference": target[:200], "role": role, "basis": basis})
        # Profiles: preference when a user source supports them (decided below), else note.
        self._items()
        self._order()
        return self

    def _ref_entity(self, identity):
        return self.map.get(identity) if isinstance(identity, str) else None

    def _role_of_entity(self, entity):
        item = self.items.get(entity)
        if item is None:
            return None
        return item.data.get("role")

    def _items(self):
        L = self.legacy
        if self.declared_entity:
            item = Item(self.declared_entity, "source", "user_declaration", "--user-source-declaration")
            item.data = {"role": "user", "role_basis": "declared:--user-source-declaration", "declaration": self.declaration,
                         "patterns": list(self.user_sources), "scope": ["usuario", "migracion-4.3.1"]}
            self.items[item.entity] = item
        for target, ref in sorted(self.references.items()):
            item = Item(self.map[target], "source", "reference", target)
            item.data = {"reference": target, "role": ref["role"][0], "role_basis": ref["role"][1], "scope": sorted(ref["scopes"]) or ["migracion-4.3.1"],
                         "citations": ref["citations"]}
            self.items[item.entity] = item
        for key, group in sorted(L.groups.items()):
            if not group.get("orphan"):
                continue
            item = Item(self.map[key], "source", "orphan_originals", key, path=None)
            item.files = [(L.rel(p), "original") for p in group["files"]]
            role = ("user", "declared:--user-source:" + self.declared_entity) if self.declared_entity and _glob_match(key, self.user_sources) else ("external", "default:external")
            item.data = {"role": role[0], "role_basis": role[1]}
            self.items[item.entity] = item
            self.issues.append({"type": "originals_without_note", "id": key, "files": len(group["files"]), "migrated_as": item.entity})
        for identity, note in sorted(L.notes.items()):
            if note.get("consumed_by_job"):
                continue
            entity = self.map[identity]
            item = Item(entity, "source" if note["kind"] == "source" else "note", note["kind"], identity, path=note["path"])
            item.data = {"note": note}
            item.text_files = [note["path"]]
            group = L.groups.get(identity)
            if group:
                item.files = [(L.rel(p), "original") for p in group["files"]]
            storage = note["meta"].get("storage") if isinstance(note["meta"].get("storage"), dict) else None
            if storage:
                rel = _resource_path(storage.get("path"))
                item.data["storage"] = {"path": rel, "sha256": storage.get("sha256"), "bytes": storage.get("bytes")}
                if rel and not (self.source / rel).is_file():
                    self.issues.append({"type": "original_missing_in_4.3.1", "id": identity, "path": rel})
                if rel and (self.source / rel).is_file() and rel not in [f[0] for f in item.files]:
                    try:
                        _safe(self.source, rel)
                        item.files.append((rel, "original"))
                    except ValueError:
                        pass
            if note["kind"] == "source":
                item.data["role"], item.data["role_basis"] = self.roles[identity]
            self.items[entity] = item
        for e in L.encargos:
            item = Item(e["entity"], "job", e["note"]["kind"] if e["note"] is not None else "encargo", e["id"], path=e["path"])
            item.data = {"encargo": e}
            for path in e["records"]:
                rel = L.rel(path)
                (item.text_files.append(rel) if path.suffix.lower() in TEXT_SUFFIXES else item.files.append((rel, "record")))
            item.files += [(L.rel(p), "deliverable") for p in e["deliverables"]]
            self.items[item.entity] = item
        for c in L.capabilities:
            item = Item("capability/" + c["id"], "capability", "capability", c["id"], path=c["path"])
            item.data = {"capability": c}
            self.items[item.entity] = item
        for a in L.archives:
            item = Item("observation/migracion-4.3.1/" + a["name"], "observation", "archive", a["name"], path=a["path"])
            item.data = {"archive": a}
            for path in a["files"]:
                rel = L.rel(path)
                (item.text_files.append(rel) if path.suffix.lower() in TEXT_SUFFIXES else item.files.append((rel, "record")))
            self.items[item.entity] = item
        # Revision references and review decisions for notes.
        new_items, self._minimum = [], {}
        for item in list(self.items.values()):
            note = item.data.get("note")
            if not note:
                continue
            refs = []
            for p in note["provenance"]:
                target = self._ref_entity(p.get("source"))
                if target and target != item.entity:
                    refs.append(target)
            for d in note["depends_on"]:
                target = self._ref_entity(d.get("id"))
                if target and target != item.entity and target in self.items:
                    refs.append(target)
            item.refs = [r for r in dict.fromkeys(refs) if r in self.items]
            provenance_targets = [self._ref_entity(p.get("source")) for p in note["provenance"]]
            if note["kind"] != "source" and not any(t and t != item.entity and t in self.items for t in provenance_targets):
                # 5.0 needs provenance for every note: the migrated 4.3.1 file is its minimum source.
                archive = Item("source/archivo-4.3.1/" + note["id"], "source", "legacy_file", note["id"], path=note["path"])
                archive.data = {"role": "assistant", "role_basis": "archivo-4.3.1-escrito-por-el-agente", "scope": _strings(note["meta"].get("scopes")) or ["migracion-4.3.1"],
                                "file": note["path"], "title": note["title"]}
                archive.text_files = [note["path"]]
                new_items.append(archive)
                item.data["minimum_provenance"] = archive.entity
                self._minimum[note["id"]] = archive.entity
                item.refs.append(archive.entity)
                self.issues.append({"type": "note_without_provenance", "id": note["id"], "path": note["path"], "minimum_provenance": archive.entity})
        for archive in new_items:
            self.items[archive.entity] = archive
        for item in list(self.items.values()):
            note = item.data.get("note")
            if note and note["kind"] != "source":
                self._decide(item)

    def _decide(self, item):
        """Review pass: category, author and, for profiles, preference or note."""
        note = item.data["note"]
        meta = note["meta"]
        kind = note["kind"]
        provenance_entities = [self._ref_entity(p.get("source")) for p in note["provenance"] if self._ref_entity(p.get("source"))]
        user_supported = bool(provenance_entities) and all(
            self.items.get(e) is not None and self.items[e].kind == "source" and self._role_of_entity(e) == "user" for e in provenance_entities)
        reasons = []
        if kind == "profile":
            declarations = [e for e in provenance_entities if self.items.get(e) is not None and self.items[e].kind == "source"
                            and self._role_of_entity(e) == "user"]
            if declarations:
                new = "preference/" + note["id"]
                self._rename(item, new)
                item.kind = "preference"
                item.data["declarations"] = declarations
                self.review["profiles_as_preferences"].append({"id": note["id"], "entity": new})
                return
            self.review["profiles_as_notes"].append({"id": note["id"], "entity": item.entity,
                                                     "reason": "ninguna procedencia es una fuente de rol usuario"})
            category, author = "synthesis", "assistant"
            reasons.append("perfil sin declaración localizable del usuario: queda como síntesis del agente")
        elif kind == "knowledge" or kind == "note":
            category, basis = category_for(meta.get("epistemic_status"))
            if category is None:
                category = "synthesis"
                reasons.append(basis + ": síntesis del agente pendiente de revisión")
            elif basis.startswith("palabra clave"):
                self.review["keyword_mapped"].append({"id": note["id"], "epistemic_status": meta.get("epistemic_status"), "category": category})
            if category == "user_position" and not user_supported:
                self.review["downgraded_user_positions"].append({"id": note["id"], "epistemic_status": meta.get("epistemic_status"),
                                                                 "provenance": provenance_entities})
                category = "synthesis"
                reasons.append("postura del usuario sin fuentes de rol usuario: no se atribuye al usuario")
            author = {"user_position": "user", "synthesis": "assistant", "hypothesis": "assistant", "question": "assistant",
                      "experience": "assistant"}.get(category)
            if author is None:
                author = self._external_author(note)
        elif kind == "experience":
            category, author = "experience", "assistant"
        else:  # artifact, project state outside an encargo, maps and other kinds
            category, author = "synthesis", "assistant"
        item.data["category"], item.data["author"], item.data["review_reasons"] = category, author, reasons
        self.review["categories"][category] = self.review["categories"].get(category, 0) + 1
        if reasons:
            self.review["needs_review"].append({"id": note["id"], "entity": item.entity, "reasons": reasons})

    def _external_author(self, note):
        for p in note["provenance"]:
            source = p.get("source")
            target = self.items.get(self._ref_entity(source) or "")
            if target is not None and target.legacy_kind == "source":
                return target.data["note"]["title"][:200]
            if isinstance(source, str) and source.strip():
                return source.strip()[:200]
        return "desconocido (sin procedencia en 4.3.1)"

    def _rename(self, item, new):
        old = item.entity
        del self.items[old]
        item.entity = new
        self.items[new] = item
        for key, value in list(self.map.items()):
            if value == old:
                self.map[key] = new
        for other in self.items.values():
            other.refs = [new if r == old else r for r in other.refs]

    def _order(self):
        """Topological order over revision references; a cycle edge is kept as a link instead."""
        state, order = {}, []
        sys.setrecursionlimit(max(10000, sys.getrecursionlimit()))

        def visit(entity):
            state[entity] = 1
            item = self.items[entity]
            kept = []
            for ref in item.refs:
                if state.get(ref) == 1:
                    self.cycle_edges.append({"from": entity, "to": ref})
                    continue
                if state.get(ref) is None:
                    visit(ref)
                kept.append(ref)
            item.refs = kept
            state[entity] = 2
            order.append(entity)
        for entity in sorted(self.items):
            if state.get(entity) is None:
                visit(entity)
        for position, entity in enumerate(order):
            self.items[entity].order = position
        self.ordered = order

    # ---- originals and records into the 5.0 vault -------------------------------------------
    def _text_blob(self, rel):
        data = (self.source / rel).read_bytes()
        return self.store.put_blob(data)

    def _original(self, rel, declared=None):
        """Bring one 4.3.1 original into the vault per --originals; return its reference."""
        path = self.source / rel
        stat = path.stat()
        cache_key = "migration:original:" + rel
        cached = self.store.local(cache_key)
        stamp = [stat.st_size, stat.st_mtime_ns]
        declared = declared if isinstance(declared, str) and re.fullmatch(r"[a-f0-9]{64}", declared or "") else None
        if cached and cached.get("stamp") == stamp and declared and cached["sha256"] != declared:
            self.issues.append({"type": "original_hash_differs_from_4.3.1", "path": rel, "declared": declared, "actual": cached["sha256"]})
        if cached and cached.get("stamp") == stamp:
            target = self.store.blob_path(cached["sha256"])
            if target.is_file() and target.stat().st_size == stat.st_size:
                self.stats["originals_reused"] += 1
                return {"$blob": cached["sha256"], "bytes": stat.st_size}
            if self.mode == "skip":
                self.stats["originals_pending"] += 1
                return {"$blob": cached["sha256"], "bytes": stat.st_size}
        if self.mode == "skip":
            value = declared or sha256_file(path)
            target = self.store.blob_path(value)
            if not target.is_file():
                self.stats["originals_pending"] += 1
            self.store.local(cache_key, {"sha256": value, "stamp": stamp, "mode": "skip", "basis": "declared" if declared else "computed"})
            return {"$blob": value, "bytes": stat.st_size}
        if self.mode == "link":
            value = sha256_file(path)
            target = self.store.blob_path(value)
            if not target.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.link(str(path), str(target))
                    self.stats["originals_linked"] += 1
                except OSError as error:
                    self.stats["link_failures"] += 1
                    self.stats["originals_pending"] += 1
                    self.issues.append({"type": "link_failed", "path": rel, "detail": str(error)[:200]})
            else:
                self.stats["originals_reused"] += 1
        elif self.mode == "clone":
            value = self._clone(path, rel, stat)
        else:
            target_dir = self.store.vault / "objects"
            target_dir.mkdir(parents=True, exist_ok=True)
            fd, temp = tempfile.mkstemp(prefix=".pending-", dir=str(target_dir))
            h = hashlib.sha256()
            try:
                with open(path, "rb") as src, os.fdopen(fd, "wb") as dst:
                    while True:
                        block = src.read(4 << 20)
                        if not block:
                            break
                        h.update(block); dst.write(block)
                    dst.flush(); os.fsync(dst.fileno())
                value = h.hexdigest()
                target = self.store.blob_path(value)
                if target.is_file():
                    self.stats["originals_reused"] += 1
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(temp, target)
                    self.stats["originals_copied"] += 1
                    self.stats["bytes_copied"] += stat.st_size
            finally:
                if os.path.exists(temp):
                    os.unlink(temp)
        if declared and declared != value:
            self.issues.append({"type": "original_hash_differs_from_4.3.1", "path": rel, "declared": declared, "actual": value})
        self.store.local(cache_key, {"sha256": value, "stamp": stamp, "mode": self.mode})
        return {"$blob": value, "bytes": stat.st_size}

    def _clone(self, path, rel, stat):
        """Copy-on-write clone (APFS clonefile through `cp -c`): no shared inode, no extra space.

        The clone is hashed after it is made, so its name always matches its own bytes even if
        4.3.1 rewrote the file meanwhile. Without clone support it falls back to a plain copy.
        """
        target_dir = self.store.vault / "objects"
        target_dir.mkdir(parents=True, exist_ok=True)
        temp = target_dir / (".pending-clone-" + os.urandom(8).hex())
        command = ["cp", "-c", str(path), str(temp)] if sys.platform == "darwin" else ["cp", "--reflink=always", str(path), str(temp)]
        try:
            cloned = False if os.name == "nt" else subprocess.run(command, capture_output=True, timeout=600).returncode == 0 and temp.is_file()
            if not cloned:
                if temp.exists():
                    temp.unlink()
                if not self.clone_fallback_noted:
                    self.issues.append({"type": "clone_unavailable_copied", "path": rel,
                                        "detail": "El volumen no admite clones copy-on-write; se copian los bytes."})
                    self.clone_fallback_noted = True
                self.stats["clone_fallback_copies"] += 1
                shutil.copyfile(str(path), str(temp))
            with open(temp, "r+b") as stream:
                os.fsync(stream.fileno())
            value = sha256_file(temp)
            target = self.store.blob_path(value)
            if target.is_file():
                self.stats["originals_reused"] += 1
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(str(temp), str(target))
                self.stats["originals_cloned" if cloned else "originals_copied"] += 1
                if not cloned:
                    self.stats["bytes_copied"] += stat.st_size
        finally:
            if temp.exists():
                temp.unlink()
        return value

    def _files(self, item, declared=None):
        refs = {}
        for rel in item.text_files:
            refs[rel] = self._text_blob(rel)
        for rel, _role in item.files:
            refs[rel] = self._original(rel, (declared or {}).get(rel))
        return refs

    # ---- payloads --------------------------------------------------------------------------------
    def _migration(self, item, fingerprint, extra=None):
        value = {"from": SOURCE_VERSION, "to": TARGET_VERSION, "migrator": MIGRATOR, "legacy_id": item.legacy_id,
                 "legacy_kind": item.legacy_kind, "path": item.path, "fingerprint": fingerprint}
        value.update(extra or {})
        return value

    @staticmethod
    def _bounded_meta(meta, limit=256_000):
        size = len(canonical(meta))
        if size <= limit:
            return meta
        return {"omitted": "Metadatos de %d bytes; el archivo 4.3.1 completo se conserva en migration.file." % size, "keys": sorted(meta)}

    def _links(self, note, revisions):
        links, unresolved, deps, provenance = [], [], [], []
        own = self.map.get(note["id"])
        for entry in note["links"]:
            target = self._ref_entity(entry.get("id"))
            relation = str(entry.get("relation") or "related")
            reason = str(entry.get("note") or "").strip() or "Vínculo «" + relation + "» migrado de 4.3.1 sin motivo escrito."
            if target and target in self.items:
                links.append({"entity": target, "relation": relation, "reason": reason})
            else:
                unresolved.append({"field": "links", "id": entry.get("id"), "relation": relation, "note": entry.get("note")})
        for entry in note["depends_on"]:
            target = self._ref_entity(entry.get("id"))
            relation = str(entry.get("relation") or "supports")
            reason = str(entry.get("note") or "").strip() or "Dependencia «" + relation + "» migrada de 4.3.1."
            if target and target in revisions and target != own:
                dep = {"entity": target, "revision": revisions[target], "reason": reason, "relation": relation}
                if entry.get("sha256"):
                    dep["legacy_sha256"] = entry["sha256"]
                    legacy_target = self.legacy.notes.get(entry.get("id"))
                    if legacy_target is not None and legacy_target["sha256"] != entry["sha256"]:
                        dep["legacy_changed"] = True
                deps.append(dep)
            elif target and target in self.items:
                links.append({"entity": target, "relation": "depends_on",
                              "reason": reason + " Dependencia circular o autorreferencia: se conserva como vínculo sin revisión."})
            else:
                unresolved.append({"field": "depends_on", "id": entry.get("id"), "relation": relation, "sha256": entry.get("sha256")})
        legacy_only = []
        for entry in note["provenance"]:
            target = self._ref_entity(entry.get("source"))
            access = entry.get("access") if entry.get("access") in ("full", "excerpt", "metadata") else "metadata"
            location = str(entry.get("location") or "").strip() or _line_location(note, entry.get("source"))
            if target and target in revisions and target != own:
                ref = {"entity": target, "revision": revisions[target], "location": location, "access": access}
                for key in ("accessed", "version", "kind"):
                    if entry.get(key) is not None:
                        ref["legacy_" + key] = entry[key]
                provenance.append(ref)
            elif target and target in self.items:
                links.append({"entity": target, "relation": "cites", "reason": "Procedencia circular o autorreferencia migrada de 4.3.1: " + location})
            else:
                legacy_only.append(entry)
        target = self._minimum.get(note["id"])
        if target and target in revisions:
            provenance.append({"entity": target, "revision": revisions[target], "location": note["path"], "access": "full",
                               "legacy_kind": "minimum_provenance"})
        return links, unresolved, deps, provenance, legacy_only

    def _payload(self, item, revisions, files, fingerprint):
        note = item.data.get("note")
        if item.legacy_kind == "reference":
            d = item.data
            original = self.store.put_blob(d["reference"].encode("utf-8"))
            return {"title": d["reference"][:300], "origin": {"author": "desconocido", "role": d["role"], "role_basis": d["role_basis"],
                    "location": d["reference"], "access": "metadata", "authority": "data", "captured": None},
                    "scope": d["scope"], "original": original, "mime": "text/plain", "status": "pending_extraction", "text": "",
                    "extraction": {"method": None, "original": original["$blob"],
                                   "error": "Referencia citada en 4.3.1 (%d citas); solo se conserva la referencia, su contenido no se leyó al migrar." % d["citations"]},
                    "topics": [], "notes": [], "migration": self._migration(item, fingerprint)}
        if item.legacy_kind == "user_declaration":
            d = item.data
            original = self.store.put_blob(d["declaration"].encode("utf-8"))
            return {"title": "Declaración de la persona al migrar: fuentes propias", "origin": {"author": "usuario", "role": "user",
                    "role_basis": d["role_basis"], "location": "second_brain migrate --user-source-declaration", "access": "full",
                    "authority": "data", "captured": now()}, "scope": d["scope"], "original": original, "mime": "text/plain",
                    "status": "extracted", "text": d["declaration"],
                    "extraction": {"method": "declaration-at-migration", "access": "full", "original": original["$blob"], "observed_by": "agent", "error": None},
                    "patterns": d["patterns"], "topics": [], "notes": [], "migration": self._migration(item, fingerprint)}
        if item.legacy_kind == "legacy_file":
            d = item.data
            original = files[d["file"]]
            return {"title": "Archivo 4.3.1 · " + d["file"], "origin": {"author": "Second Brain 4.3.1 (agente)", "role": "assistant",
                    "role_basis": d["role_basis"], "location": d["file"], "access": "full", "authority": "data", "captured": None},
                    "scope": d["scope"], "original": original, "mime": "text/markdown", "status": "pending_extraction", "text": "",
                    "extraction": {"method": None, "original": original["$blob"],
                                   "error": "Archivo de la nota 4.3.1 conservado como procedencia mínima; su texto está en la nota migrada."},
                    "topics": [], "notes": [], "migration": self._migration(item, fingerprint)}
        if item.legacy_kind == "orphan_originals":
            refs = files
            first = refs[sorted(refs)[0]]
            return {"title": item.legacy_id, "origin": {"author": "desconocido", "role": item.data["role"], "role_basis": item.data["role_basis"],
                    "location": sorted(refs)[0], "access": "metadata", "authority": "data", "captured": None},
                    "scope": ["migracion-4.3.1"], "original": first, "mime": _mime(sorted(refs)[0]), "status": "pending_extraction", "text": "",
                    "extraction": {"method": None, "original": first["$blob"], "error": "Originales de 4.3.1 sin ficha de fuente; contenido sin leer."},
                    "topics": [], "notes": [], "files": refs, "migration": self._migration(item, fingerprint)}
        if note is not None:
            meta = note["meta"]
            links, unresolved, deps, provenance, legacy_only = self._links(note, revisions)
            file_ref = files.pop(note["path"])
            scope = _strings(meta.get("scopes")) or ["migracion-4.3.1"]
            migration = self._migration(item, fingerprint, {"file": file_ref, "file_sha256": note["sha256"], "body_sha256": digest(note["body"].encode("utf-8")),
                                                            "unresolved": unresolved, "legacy_provenance_without_entity": legacy_only,
                                                            "review_reasons": item.data.get("review_reasons", [])})
            common = {"topics": _strings(meta.get("topics")), "aliases": _strings(meta.get("aliases")), "links": links,
                      "legacy": self._bounded_meta(meta), "migration": migration}
            if files:
                common["files"] = files
            if item.kind == "source":
                storage = item.data.get("storage") or {}
                original = files.get(storage.get("path")) if storage.get("path") else None
                if original is None and storage.get("sha256") and re.fullmatch(r"[a-f0-9]{64}", str(storage["sha256"])):
                    original = {"$blob": storage["sha256"], "bytes": storage.get("bytes") if isinstance(storage.get("bytes"), int) else 0}
                if original is None and files:
                    original = files[sorted(files)[0]]
                if original is None:
                    original = self.store.put_blob(note["body"].encode("utf-8"))
                accesses = {p.get("access") for p in note["provenance"]}
                partial = "excerpt" in accesses
                return {"title": note["title"], "origin": {"author": self._source_author(note), "role": item.data["role"],
                        "role_basis": item.data["role_basis"], "location": (note["provenance"][0].get("location") if note["provenance"] else None) or note["path"],
                        "access": "excerpt" if partial else "full", "authority": "data", "captured": meta.get("updated")},
                        "scope": scope, "original": original, "mime": _mime(storage.get("path") or note["path"]),
                        "status": "partial_extraction" if partial else "extracted", "text": note["body"],
                        "extraction": {"method": "migrated-4.3.1-note-body", "access": "excerpt" if partial else "full", "original": original["$blob"],
                                       "observed_by": "agent", "error": None},
                        "notes": [], "provenance": provenance, "depends_on": deps, **common}
            status = REVIEW_STATUS.get(meta.get("review"), "archived" if str(meta.get("review", "")).startswith("rejected") else "current")
            if item.data.get("review_reasons"):
                status = "needs_review" if status == "current" else status
            if item.kind == "preference":
                declarations = []
                for p in note["provenance"]:
                    target = self._ref_entity(p.get("source"))
                    if target in item.data["declarations"] and target in revisions:
                        declarations.append({"entity": target, "revision": revisions[target],
                                             "location": str(p.get("location") or "").strip() or _line_location(note, p.get("source"))})
                return {"title": note["title"], "body": note["body"], "scope": scope, "corrections": [],
                        "explanation": "Perfil de 4.3.1 respaldado por una fuente de rol usuario; migrado como preferencia declarada. El texto literal de la conversación no se conservó en 4.3.1.",
                        "declarations": declarations, "status": "active" if status == "current" else "retired" if status == "archived" else "candidate",
                        "category": "declared_preference", "authority": "never_permission", "author": "user",
                        "provenance": provenance, "depends_on": deps, **{**common, "topics": scope}}
            return {"title": note["title"], "body": note["body"], "author": item.data["author"], "category": item.data["category"],
                    "scope": scope, "provenance": provenance, "depends_on": deps, "status": status, "confidence": "as_recorded_in_4.3.1",
                    "valid_from": meta.get("updated"), "recorded_at": meta.get("updated"), **common}
        if item.kind == "job":
            return self._job_payload(item, files, fingerprint)
        if item.kind == "observation":
            a = item.data["archive"]
            return {"title": "Archivo 4.3.1 · " + a["path"], "body": "Archivos conservados tal cual desde " + a["path"] + " de Second Brain 4.3.1.",
                    "files": files, "migration": self._migration(item, fingerprint)}
        raise BrainError("Elemento de migración desconocido: " + item.entity)

    def _source_author(self, note):
        for p in note["provenance"]:
            if isinstance(p.get("source"), str) and p["source"].strip():
                return p["source"].strip()[:200]
        return "desconocido"

    def _contract(self, e):
        meta, folder = e["meta"], self.source / e["path"]
        plan, basis = None, None
        approved = meta.get("approved_plan")
        if isinstance(approved, dict) and isinstance(approved.get("plan"), dict):
            plan, basis = approved["plan"], "estado.md approved_plan.plan"
        candidates = []
        if isinstance(approved, dict):
            candidates += [approved.get("path"), approved.get("plan_path")]
        elif isinstance(approved, str):
            candidates.append(approved)
        docs = dict(e["plan_docs"])
        if plan is None:
            for candidate in candidates:
                if not isinstance(candidate, str):
                    continue
                for rel in (candidate, e["path"] + "/" + candidate):
                    if rel in docs:
                        plan, basis = docs[rel], rel
                        break
                if plan is not None:
                    break
        if plan is None and docs:
            rel, doc = sorted(docs.items(), key=lambda kv: (kv[1].get("plan_version") if isinstance(kv[1].get("plan_version"), int) else 0, kv[0]))[-1]
            plan, basis = doc, rel
        plan_text = None
        if plan is None:
            md = [p for p in e["plans"] if p.suffix.lower() == ".md"]
            chosen = None
            for candidate in candidates:
                if isinstance(candidate, str):
                    for p in md:
                        if self.legacy.rel(p).endswith(candidate.lstrip("./")):
                            chosen = p
            chosen = chosen or (sorted(md)[-1] if md else None)
            if chosen is not None:
                plan_text, basis = chosen.read_text(encoding="utf-8", errors="replace"), self.legacy.rel(chosen)
        objective = None
        if plan is not None and isinstance(plan.get("objective"), str):
            objective = plan["objective"]
        objective = objective or (meta.get("objective") if isinstance(meta.get("objective"), str) else None)
        if not objective and plan_text:
            match = re.search(r"^\s*\**Objetivo\**\s*:\s*(.+)$", plan_text, re.MULTILINE | re.IGNORECASE)
            objective = match.group(1).strip() if match else None
        if not objective:
            heading = next((l.lstrip("# ").strip() for l in (e["body"] or plan_text or "").splitlines() if l.startswith("# ")), None)
            objective = heading or "Encargo " + e["project"] + "/" + e["name"] + " migrado de Second Brain 4.3.1"
        criteria = []
        raw = plan.get("criteria") if plan is not None else meta.get("criteria")
        for index, c in enumerate(raw if isinstance(raw, list) else [], 1):
            if isinstance(c, dict) and (c.get("description") or c.get("text")):
                criteria.append({"id": str(c.get("id") or "c%d" % index), "description": str(c.get("description") or c.get("text"))})
            elif isinstance(c, str) and c.strip():
                criteria.append({"id": "c%d" % index, "description": c})
        output = []
        if plan is not None:
            for a in plan.get("artifacts") or []:
                name = a.get("id") if isinstance(a, dict) else a
                if isinstance(name, str) and name.strip():
                    output.append(Path(name).name)
            if not output and isinstance(plan.get("result"), dict):
                output.append(_slug(str(plan["result"].get("kind") or "entrega")))
        limits, effects = [], []
        lim = plan.get("limits") if plan is not None and isinstance(plan.get("limits"), dict) else {}
        for key in ("scope", "resources"):
            limits += _strings(lim.get(key))
        effects += _strings(lim.get("external_effects"))
        if plan is not None and isinstance(plan.get("review_scope"), dict):
            limits += ["Excluido: " + x for x in _strings(plan["review_scope"].get("excluded"))]
        contract = {"objective": objective, "output": list(dict.fromkeys(output)), "criteria": criteria, "limits": limits, "effects": effects}
        complete = bool(plan is not None and criteria and output)
        result = plan.get("result") if plan is not None and isinstance(plan.get("result"), dict) else None
        return contract, basis, complete, result

    def _job_payload(self, item, files, fingerprint):
        e = item.data["encargo"]
        meta = e["meta"]
        contract, basis, complete, result = self._contract(e)
        records = {k: v for k, v in files.items() if not any(k == rel and role == "deliverable" for rel, role in item.files)}
        deliverables = {rel: files[rel] for rel, role in item.files if role == "deliverable"}
        state_keys = ("phase", "substate", "objective", "next_action", "decisions", "questions", "acceptance", "project", "encargo",
                      "revision", "updated", "review", "scopes", "provisional", "grant", "context_summary")
        legacy = self._bounded_meta({k: meta[k] for k in state_keys if k in meta}, 128_000)
        approved = meta.get("approved_plan")
        if approved is not None:
            legacy["approved_plan"] = self._bounded_meta(approved if not isinstance(approved, dict) else
                                                         {k: v for k, v in approved.items() if k != "plan"}, 32_000)
        receipts = sorted({self.legacy.rel(p) for p in e["receipts"]})
        receipt_entries = sorted({Path(rel).relative_to(e["path"]).parts[1] for rel in records if Path(rel).relative_to(e["path"]).parts[0] == "recibos"} |
                                 {Path(rel).relative_to(e["path"]).parts[1] for rel, role in item.files if Path(rel).relative_to(e["path"]).parts[0] == "recibos"})
        scope = _strings(meta.get("scopes")) or ["proyecto:" + e["project"]]
        links = []
        for rel in records:
            pass
        for note in self.legacy.notes.values():
            if note["path"].startswith(e["path"] + "/") and not note.get("consumed_by_job") and self.map.get(note["id"]) in self.items:
                links.append({"entity": self.map[note["id"]], "relation": "contains", "reason": "Ficha conservada dentro del encargo en 4.3.1: " + note["path"]})
        if e["note"] is not None:
            for field in ("links", "depends_on", "provenance"):
                legacy[field] = e["note"][field]
            for entry in e["note"]["links"] + e["note"]["depends_on"]:
                target = self._ref_entity(entry.get("id"))
                if target and target in self.items and target != item.entity:
                    relation = str(entry.get("relation") or "related")
                    links.append({"entity": target, "relation": relation,
                                  "reason": str(entry.get("note") or "").strip() or "Relación «" + relation + "» del estado del encargo en 4.3.1."})
        status = "migrated"
        return {"request": "Encargo de Second Brain 4.3.1 migrado (" + e["path"] + "); la petición original está en sus registros conservados.",
                "objective": contract["objective"], "title": contract["objective"], "contract": contract, "contract_id": digest(canonical(contract)),
                "contract_basis": basis, "contract_complete": complete, "result": result, "mode": "substantial",
                "topics": [e["project"]], "scope": scope, "assumptions": [], "status": status, "approval": None,
                "draft": {}, "receipts": [], "feedback": [],
                "next_action": (meta.get("next_action") if isinstance(meta.get("next_action"), str) and meta.get("next_action").strip() else
                                "Encargo migrado: para continuarlo, abre un encargo nuevo en 5.0 que lo cite como memoria."),
                "acceptance": str(meta.get("acceptance")) if meta.get("acceptance") is not None else "not_requested",
                "context": None, "annotations": [], "amendments": 0, "body": e["body"], "links": links,
                "legacy": legacy, "legacy_records": records, "legacy_receipts": receipts, "legacy_receipt_entries": receipt_entries,
                "legacy_plans": sorted(self.legacy.rel(p) for p in e["plans"]), "deliverables": deliverables,
                "not_migrated": {"files": len(e["rest"]), "bytes": sum(p.stat().st_size for p in e["rest"])},
                "migration": self._migration(item, fingerprint, {"state_problem": e["state_problem"]})}


    # ---- writing ---------------------------------------------------------------------------------
    def _decisions(self, item):
        d = item.data
        keep = {k: d[k] for k in ("role", "role_basis", "category", "author", "review_reasons", "declarations", "scope", "citations", "reference") if k in d}
        if d.get("note"):
            keep["note_sha256"] = d["note"]["sha256"]
        if d.get("encargo"):
            keep["state"] = digest(canonical(d["encargo"]["meta"]))
        return keep

    def _put(self, entity, kind, payload):
        heads = self.store.heads(entity)
        require(len(heads) <= 1, "La entidad " + entity + " tiene versiones divergentes; reconcíliala antes de repetir la migración.")
        doc = {"schema": 1, "instance": self.store.config["instance"], "entity": entity, "kind": kind, "parents": heads,
               "at": now(), "device": self.store.config["device"], "payload": payload}
        event_id = digest(canonical(doc))
        self.store._insert(event_id, doc, local=True, require_objects=False)
        return event_id

    def _write_item(self, item, revisions):
        if item.kind == "capability":
            return self._write_capability(item)
        files = self._files(item, (item.data.get("storage") or {}).get("path") and
                            {item.data["storage"]["path"]: item.data["storage"].get("sha256")})
        cited = {r: revisions[r] for r in item.refs if r in revisions}
        fingerprint = digest(canonical({"migrator": MIGRATOR, "entity": item.entity, "kind": item.kind, "files": files,
                                        "decisions": self._decisions(item), "revisions": cited}))
        heads = self.store.heads(item.entity)
        if heads:
            current = self._ours(item.entity, heads)
            if current is None:
                return heads[0] if len(heads) == 1 else None
            if (current["payload"].get("migration") or {}).get("fingerprint") == fingerprint:
                self.stats["unchanged"] += 1
                return heads[0]
        payload = self._payload(item, cited, dict(files), fingerprint)
        problems = self._gate(item, payload)
        if problems:
            self.issues.append({"type": "gate_failed", "entity": item.entity, "detail": problems})
            return heads[0] if heads else None
        event_id = self._put(item.entity, item.kind, payload)
        self.store.local("migration:revision:" + item.entity, event_id)
        self.stats["updated" if heads else "written"] += 1
        return event_id

    def _ours(self, entity, heads):
        """The current head, only if the migration itself produced it; a 5.0 edit is never overwritten."""
        recorded = self.store.local("migration:revision:" + entity)
        current = self.store.event(heads[0]) if len(heads) == 1 else None
        ours = current is not None and (recorded == heads[0] or (recorded is None and (current["payload"].get("migration") or {}).get("migrator")))
        if not ours:
            self.changed_in_5_0.add(entity)
            self.stats["changed_in_5_0"] += 1
            self.issues.append({"type": "changed_in_5_0", "entity": entity, "heads": heads,
                                "detail": "La entidad cambió en 5.0 después de migrarse; no se sobrescribe."})
            return None
        return current

    def _gate(self, item, p):
        """The same conditions memory.note, memory.learn and capture impose on new data."""
        problems = []
        def check(condition, message):
            if not condition:
                problems.append(message)
        if item.kind == "note":
            check(p["category"] in NOTE_CATEGORIES, "categoría desconocida")
            check(p["status"] in NOTE_STATUSES, "vigencia desconocida")
            check(p["body"].strip() and p["author"].strip() and p["scope"] and p["provenance"], "la nota necesita contenido, autor, alcance y procedencia")
            for ref in p["provenance"]:
                try:
                    upstream = self.store.get(ref["entity"], ref["revision"])
                except BrainError as error:
                    problems.append(str(error)); continue
                check(ref.get("location") and ref.get("access") in {"full", "excerpt", "metadata"}, "procedencia sin localización o alcance")
                if p["category"] == "user_position":
                    check(upstream["kind"] == "source" and upstream["payload"]["origin"]["role"] == "user",
                          "una deducción del agente o cita externa no demuestra una postura del usuario")
            if p["category"] in {"synthesis", "hypothesis"}:
                check(p["author"] == "assistant", "una síntesis del sistema debe atribuirse al agente")
            for dep in p["depends_on"]:
                check(dep.get("entity") and dep.get("revision") and str(dep.get("reason", "")).strip(), "dependencia sin entidad, revisión o motivo")
                try:
                    self.store.get(dep["entity"], dep["revision"])
                except BrainError as error:
                    problems.append(str(error))
            for link in p["links"]:
                check(link.get("relation") and link.get("reason"), "vínculo sin relación o motivo")
        elif item.kind == "preference":
            check(p["status"] in {"active", "candidate", "retired"} and p["title"].strip() and p["body"].strip() and p["scope"] and p["explanation"].strip(),
                  "preferencia sin alcance o fundamento")
            check(p["corrections"] or p["declarations"], "preferencia sin correcciones ni declaración")
            for ref in p["declarations"]:
                try:
                    evidence = self.store.get(ref["entity"], ref["revision"])
                    check(evidence["kind"] == "source" and evidence["payload"]["origin"]["role"] == "user" and ref.get("location"),
                          "una preferencia declarada requiere la declaración del usuario, localizada en una fuente")
                except BrainError as error:
                    problems.append(str(error))
        elif item.kind == "source":
            o = p["origin"]
            check(o["role"] in {"user", "external", "assistant"}, "rol de origen desconocido")
            check(str(o.get("author", "")).strip() and p["scope"], "la fuente necesita autor y alcance")
        elif item.kind == "job":
            check(isinstance(p.get("objective"), str) and p["objective"].strip(), "encargo sin objetivo")
        return problems

    def _write_capability(self, item):
        from . import capabilities
        c = item.data["capability"]
        folder, sibling = c["folder"], c["sibling"]
        scope = _strings(c["meta"].get("scopes")) or ["usuario"]
        parts = [(self.legacy.rel(p), sha256_file(p)) for p in c["files"]] + ([(self.legacy.rel(sibling), sha256_file(sibling))] if sibling else [])
        fingerprint = digest(canonical({"migrator": MIGRATOR, "entity": item.entity, "files": parts, "scope": scope}))
        key = "migration:fingerprint:" + item.entity
        heads = self.store.heads(item.entity)
        if heads:
            if self.store.local("migration:revision:" + item.entity) != heads[0] or len(heads) != 1:
                self.changed_in_5_0.add(item.entity)
                self.stats["changed_in_5_0"] += 1
                self.issues.append({"type": "changed_in_5_0", "entity": item.entity, "heads": heads,
                                    "detail": "La capacidad cambió en 5.0 después de migrarse; no se sobrescribe."})
                return heads[0]
            if self.store.local(key) == fingerprint:
                self.stats["unchanged"] += 1
                return heads[0]
        if not (folder / "SKILL.md").is_file() and sibling is None:
            self.issues.append({"type": "capability_without_definition", "path": c["path"]})
            return None
        event = capabilities.import_skill(self.store, str(folder), scope, entity=item.entity, expected=heads[0] if heads else None)
        if sibling is not None and (folder / "SKILL.md").is_file():
            p = event["payload"]
            attachments = capabilities._attachments(folder, {folder / "SKILL.md"}) + [{"name": "definicion-4.3.1/" + sibling.name, "path": str(sibling)}]
            event = capabilities.capability(self.store, p["title"], p["body"], scope, [], entity=item.entity, expected=event["id"],
                                            status=p["status"], attachments=attachments, description=p.get("description"),
                                            frontmatter=p.get("frontmatter"), definition=p.get("definition"))
        self.store.local(key, fingerprint)
        self.store.local("migration:revision:" + item.entity, event["id"])
        self.stats["updated" if heads else "written"] += 1
        return event["id"]

    def _onboard(self):
        """First-use profile, so a migrated instance does not repeat the welcome."""
        if self.store.heads("profile/user"):
            return False
        name = None
        config = self.source / ".second-brain" / "instance.json"
        if config.is_file():
            try:
                data = json.loads(config.read_bytes().decode("utf-8"))
                name = data.get("name") if isinstance(data.get("name"), str) and data.get("name").strip() else None
            except (ValueError, UnicodeError):
                name = None
        name = name or self.source.name
        self.store.put("profile/user", "profile", {"name": name, "purpose": "Memoria migrada desde Second Brain 4.3.1",
                       "quote": "Migración desde " + str(self.source) + " el " + datetime.now(timezone.utc).date().isoformat(),
                       "origin": "migration_from_4.3.1", "onboarding_completed": now()})
        return True

    def write(self):
        if (self.root / "instance.json").is_file():
            store = Store(self.root)
            if _overlaps(store.vault, self.source):
                store.close()
                raise BrainError("El almacén de originales de esta instancia está dentro de la bóveda 4.3.1 (o la contiene); no se escribe en ella.")
            self.store = store
        else:
            require(not _overlaps(Path(self.vault or self.root.with_name(self.root.name + "-originales")).expanduser().resolve(), self.source),
                    "El almacén de originales no puede estar dentro de la bóveda 4.3.1.")
            self.store = Store.create(self.root, self.vault)
            if _overlaps(self.store.vault, self.source):
                self.store.close()
                raise BrainError("El almacén de originales quedó dentro de la bóveda 4.3.1; no se escribe en ella.")
        revisions, batch = {}, 0
        self.store.local("migration:state", {"status": "running", "started": now(), "source": str(self.source), "mode": self.mode})
        try:
            self.store.db.execute("BEGIN IMMEDIATE")
            for entity in self.ordered:
                event_id = self._write_item(self.items[entity], revisions)
                if event_id:
                    revisions[entity] = event_id
                batch += 1
                if batch % 100 == 0:
                    self.store.db.execute("COMMIT")
                    self.store.db.execute("BEGIN IMMEDIATE")
            self.store.db.execute("COMMIT")
        except BaseException:
            if self.store.db.in_transaction:
                self.store.db.execute("ROLLBACK")
            raise
        self.onboarded = self._onboard()
        self.revisions = revisions
        self.store.local("migration:state", {"status": "written", "finished": now(), "source": str(self.source), "mode": self.mode})


    # ---- counts, verification and report ----------------------------------------------------------
    NOTE_KINDS = ("knowledge", "source", "artifact", "project", "profile", "experience", "note")

    def source_counts(self):
        L = self.legacy
        kinds = {}
        for n in L.notes.values():
            kinds[n["kind"]] = kinds.get(n["kind"], 0) + 1
        edges = {f: sum(len(n[f]) for n in L.notes.values()) for f in ("links", "depends_on", "provenance")}
        resolved = {f: sum(1 for n in L.notes.values() for x in n[f] if self._ref_entity(x.get("source" if f == "provenance" else "id")) in self.items)
                    for f in ("links", "depends_on")}
        group_files = sum(len(g["files"]) for g in L.groups.values())
        group_bytes = sum(p.stat().st_size for g in L.groups.values() for p in g["files"])
        sources_with_originals = sum(1 for k in L.groups if k in L.notes and L.notes[k]["kind"] == "source")
        governed = {rel for it in self.items.values() for rel, _ in it.files}
        governed_bytes = sum((self.source / rel).stat().st_size for rel in governed)
        deliverables = {rel for it in self.items.values() for rel, role in it.files if role == "deliverable"}
        text_files = {rel for it in self.items.values() for rel in it.text_files}
        text_bytes = sum((self.source / rel).stat().st_size for rel in text_files)
        issues = {}
        for i in self.issues:
            issues[i["type"]] = issues.get(i["type"], 0) + 1
        return {"notes": len(L.notes), "notes_by_kind": dict(sorted(kinds.items())), "edges": edges, "edges_resolved": resolved,
                "external_references": len(self.references),
                "sources_with_originals_in_adjuntos": sources_with_originals, "adjuntos": {"files": group_files, "bytes": group_bytes, "groups": len(L.groups),
                "groups_without_note": sum(1 for g in L.groups.values() if g.get("orphan"))},
                "originals_governed_by_mode": {"files": len(governed), "bytes": governed_bytes,
                                               "deliverables": {"files": len(deliverables), "bytes": sum((self.source / rel).stat().st_size for rel in deliverables)}},
                "text_records": {"files": len(text_files), "bytes": text_bytes},
                "projects": len(L.projects), "encargos": len(L.encargos),
                "encargos_with_structured_plan": sum(1 for e in L.encargos if e["plan_docs"] or (isinstance(e["meta"].get("approved_plan"), dict) and isinstance(e["meta"]["approved_plan"].get("plan"), dict))),
                "plans": sum(len(e["plans"]) for e in L.encargos),
                "receipts": sum(len({Path(L.rel(p)).relative_to(e["path"]).parts[1] for p in e["records"] + e["deliverables"]
                                     if Path(L.rel(p)).relative_to(e["path"]).parts[0] == "recibos"}) for e in L.encargos),
                "receipt_json_files": sum(len(e["receipts"]) for e in L.encargos),
                "capabilities": len(L.capabilities), "profiles": kinds.get("profile", 0) + 0,
                "profile_files": len(list((self.source / "memoria" / "perfil").glob("*.md"))),
                "experiences": kinds.get("experience", 0), "maps": len(list((self.source / "memoria" / "mapas").rglob("*.md"))),
                "archives": {a["name"]: len(a["files"]) for a in L.archives},
                "index_rows": L.index_rows, "issues_by_type": dict(sorted(issues.items())),
                "index_issues": {"relaciones_sin_destino": issues.get("unresolved_relation", 0), "notas_sin_indexar": issues.get("unindexed_note", 0),
                                 "destinos_ausentes": issues.get("index_target_missing", 0),
                                 "otras": sum(v for k, v in issues.items() if k in {"reference_invalid", "index_target_unsafe", "metadata_missing",
                                              "index_identity_mismatch", "note_unreadable", "metadata_list_invalid", "duplicate_id", "note_too_large", "review_requested"})},
                "not_migrated": {k: v for k, v in sorted(L.unmigrated.items(), key=lambda kv: -kv[1]["bytes"])},
                "not_migrated_total": {"files": sum(v["files"] for v in L.unmigrated.values()), "bytes": sum(v["bytes"] for v in L.unmigrated.values())}}

    def planned(self):
        kinds = {}
        for it in self.items.values():
            kinds[it.kind] = kinds.get(it.kind, 0) + 1
        return {"entities": len(self.items), "by_kind": dict(sorted(kinds.items())), "cycle_edges": len(self.cycle_edges)}

    def untouched_sample(self):
        files = sorted({rel for it in self.items.values() for rel, _ in it.files})
        self.stat_inventory = {}
        for rel in files:
            st = (self.source / rel).stat()
            self.stat_inventory[rel] = (st.st_size, st.st_mtime_ns)
        small = [rel for rel in files if (self.source / rel).stat().st_size <= 32 << 20]
        picked = self.rng.sample(small, min(len(small), self.sample)) if small else []
        return {rel: (sha256_file(self.source / rel), (self.source / rel).stat().st_mtime_ns) for rel in picked}

    def check_untouched(self, before_originals):
        changed = []
        for rel, value in sorted(self.legacy.read_hashes.items()):
            path = self.source / rel
            if not path.is_file() or sha256_file(path) != value:
                changed.append(rel)
        for rel, (value, mtime) in sorted(before_originals.items()):
            path = self.source / rel
            if not path.is_file() or sha256_file(path) != value or path.stat().st_mtime_ns != mtime:
                changed.append(rel)
        for rel, (size, mtime) in sorted(self.stat_inventory.items()):
            path = self.source / rel
            try:
                st = path.stat()
                if (st.st_size, st.st_mtime_ns) != (size, mtime) and rel not in changed:
                    changed.append(rel)
            except OSError:
                changed.append(rel)
        return {"source_untouched": not changed, "checked_texts": len(self.legacy.read_hashes), "checked_originals": len(before_originals),
                "checked_original_stats": len(self.stat_inventory),
                "changed_during_run": changed[:50], "changed_count": len(changed),
                "coverage": {"texts": "SHA-256 de todos los textos leídos (notas, estados, índices, planes, recibos y registros de texto)",
                             "originals_hash": "SHA-256 y fecha de modificación de una muestra al azar (semilla fija) de hasta %d originales de 32 MB o menos" % self.sample,
                             "originals_stat": "tamaño y fecha de modificación de todos los originales referenciados",
                             "not_covered": "contenido de los originales fuera de la muestra (solo tamaño y fecha) y archivos que no migran"},
                "method": "Huellas y metadatos tomados al empezar y comparados al terminar",
                "note": None if not changed else "Archivos cambiados mientras se migraba; la migración solo abre el origen para leer. Revisa si otro proceso (por ejemplo, el controlador de 4.3.1) escribió en ellos."}

    def verify(self):
        store, L = self.store, self.legacy
        present = {it.entity for it in self.items.values() if store.heads(it.entity)}
        for entity in present:
            heads = store.heads(entity)
            recorded = store.local("migration:revision:" + entity)
            if len(heads) != 1 or (recorded is not None and recorded != heads[0]) or (
                    recorded is None and not (store.event(heads[0])["payload"].get("migration") or {}).get("migrator")):
                self.changed_in_5_0.add(entity)
        # Entities edited in 5.0 after migrating keep the 5.0 version; they are counted, not compared.
        dest = {e: store.get(e) for e in present if e not in self.changed_in_5_0}
        missing = sorted(e for e in self.items if e not in present)
        by_legacy = {}
        for entity in present:
            kind = self.items[entity].legacy_kind
            by_legacy[kind] = by_legacy.get(kind, 0) + 1
        counts_src = {}
        for n in L.notes.values():
            counts_src[n["kind"]] = counts_src.get(n["kind"], 0) + 1
        jobs_from_notes = sum(1 for it in self.items.values() if it.kind == "job" and it.legacy_kind == "project" and it.entity in dest)
        counts_dst = {k: by_legacy.get(k, 0) for k in counts_src}
        counts_ok = counts_src == counts_dst
        # Edges conserved per field: migrated + kept as link + listed as unresolved.
        conserved = {"links": [0, 0], "depends_on": [0, 0], "provenance": [0, 0]}
        dest_links = 0
        for it in self.items.values():
            note = it.data.get("note")
            e = dest.get(it.entity)
            if not note or e is None:
                continue
            p = e["payload"]
            m = p["migration"]
            unresolved = m.get("unresolved", [])
            extra_dep = sum(1 for l in p.get("links", []) if l["relation"] == "depends_on" and "Dependencia circular" in l["reason"])
            extra_cite = sum(1 for l in p.get("links", []) if l["relation"] == "cites" and l["reason"].startswith("Procedencia circular"))
            plain_links = len(p.get("links", [])) - extra_dep - extra_cite
            dest_links += plain_links
            conserved["links"][0] += len(note["links"])
            conserved["links"][1] += plain_links + sum(1 for u in unresolved if u["field"] == "links")
            conserved["depends_on"][0] += len(note["depends_on"])
            conserved["depends_on"][1] += len(p.get("depends_on", [])) + extra_dep + sum(1 for u in unresolved if u["field"] == "depends_on")
            conserved["provenance"][0] += len(note["provenance"])
            conserved["provenance"][1] += sum(1 for r in p.get("provenance", []) if r.get("legacy_kind") != "minimum_provenance") + extra_cite + \
                len(m.get("legacy_provenance_without_entity", []))
        for it in self.items.values():
            e = dest.get(it.entity)
            if it.kind != "job" or e is None or it.data["encargo"]["note"] is None or it.entity in self.changed_in_5_0:
                continue
            note, legacy = it.data["encargo"]["note"], e["payload"]["legacy"]
            for field in ("links", "depends_on", "provenance"):
                conserved[field][0] += len(note[field])
                conserved[field][1] += len(legacy.get(field, []))
        edges_ok = all(a == b for a, b in conserved.values())
        # Texts: every migrated note keeps its file byte for byte and its body.
        text_checked, text_bad = 0, []
        for it in self.items.values():
            note = it.data.get("note")
            e = dest.get(it.entity)
            if not note or e is None:
                continue
            m = e["payload"]["migration"]
            data = store.read_blob(m["file"])
            body = e["payload"].get("body", e["payload"].get("text"))
            if digest(data) != note["sha256"] or digest(body.encode("utf-8")) != digest(note["body"].encode("utf-8")) or m["body_sha256"] != digest(note["body"].encode("utf-8")):
                text_bad.append(it.entity)
            text_checked += 1
        for it in self.items.values():
            if it.kind == "job" and it.entity in dest:
                for rel, ref in dest[it.entity]["payload"]["legacy_records"].items():
                    if rel in L.read_hashes and digest(store.read_blob(ref)) != L.read_hashes[rel]:
                        text_bad.append(rel)
                    text_checked += 1
        # Originals: hashes of every present object up to 32 MB and a sample of larger ones.
        refs = {}
        for e in dest.values():
            from .store import blob_ids
            for value in blob_ids(e["payload"]):
                refs[value] = True
        present, verified, damaged, big = 0, 0, [], []
        for value in refs:
            path = store.blob_path(value)
            if not path.is_file():
                continue
            present += 1
            if path.stat().st_size <= 32 << 20:
                verified += 1
                if sha256_file(path) != value:
                    damaged.append(value)
            else:
                big.append(value)
        for value in self.rng.sample(big, min(20, len(big))):
            verified += 1
            if sha256_file(store.blob_path(value)) != value:
                damaged.append(value)
        pending = store.pending_objects()
        # Sampled links: the 4.3.1 relation reaches the mapped 5.0 entity with the same relation.
        population = [(n["id"], x) for n in L.notes.values() for x in n["links"] if self._ref_entity(x.get("id")) in dest
                      and self._ref_entity(n["id"]) in dest]
        sample = self.rng.sample(population, min(self.sample, len(population)))
        sample_bad = []
        for identity, link in sample:
            payload = dest[self._ref_entity(identity)]["payload"]
            relation = str(link.get("relation") or "related")
            if not any(l["entity"] == self._ref_entity(link.get("id")) and l["relation"] == relation for l in payload.get("links", [])):
                sample_bad.append({"from": identity, "to": link.get("id")})
        integrity = store.integrity()
        ok = counts_ok and edges_ok and not text_bad and not damaged and not missing and not sample_bad and integrity == "ok"
        return {"ok": ok, "changed_in_5_0": sorted(self.changed_in_5_0)[:200], "changed_in_5_0_count": len(self.changed_in_5_0), "missing_entities": missing[:50], "missing_count": len(missing),
                "counts": {"source": dict(sorted(counts_src.items())), "destination": dict(sorted(counts_dst.items())), "equal": counts_ok,
                           "jobs_from_state_notes": jobs_from_notes},
                "edges": {k: {"source": a, "destination": b} for k, (a, b) in conserved.items()}, "edges_equal": edges_ok,
                "links_migrated": dest_links,
                "texts": {"checked": text_checked, "mismatched": text_bad[:50]},
                "originals": {"referenced": len(refs), "present": present, "verified": verified, "damaged": damaged[:50], "pending": len(pending)},
                "link_sample": {"checked": len(sample), "missing": sample_bad[:50]}, "sqlite_integrity": integrity}

    def summary(self, verification=None):
        items = self.items.values()
        if verification is None or self.store is None:
            pending = sum(1 for it in items for rel, _ in it.files) if self.mode == "skip" else 0
            links = sum(1 for n in self.legacy.notes.values() for x in n["links"] if self._ref_entity(x.get("id")) in self.items
                        and self._ref_entity(n["id"]) in self.items)
            receipts = self._counts["receipts"]
            preferences = sum(1 for it in items if it.kind == "preference")
        else:
            pending = verification["originals"]["pending"]
            links = verification["links_migrated"]
            receipts = self._counts["receipts"]
            preferences = sum(1 for it in items if it.kind == "preference" and self.store.heads(it.entity))
        return {"notes": len(self.legacy.notes), "sources": sum(1 for it in items if it.kind == "source"),
                "originals": len({rel for it in items for rel, _ in it.files}), "originals_pending": pending, "links": links,
                "jobs": sum(1 for it in items if it.kind == "job"), "receipts": receipts,
                "capabilities": sum(1 for it in items if it.kind == "capability"), "preferences": preferences, "issues": len(self.issues)}

    def run(self):
        started = now()
        self.plan()
        self._counts = self.source_counts()
        before = self.untouched_sample()
        report = {"product": "Second Brain " + TARGET_VERSION, "from": "Second Brain " + SOURCE_VERSION, "migrator": MIGRATOR,
                  "source": str(self.source), "destination": str(self.root) if self.root else None, "dry_run": self.dry_run,
                  "only_originals": self.only_originals, "originals_mode": self.mode, "user_sources": self.user_sources,
                  "user_source_declaration": self.declared_entity, "started": started}
        verification = None
        if self.only_originals:
            self.complete_originals()
        elif not self.dry_run:
            self.write()
        if not self.dry_run:
            self._check_links()
            verification = self.verify()
            report["writes"] = dict(self.stats)
            report["onboarding_profile_created"] = getattr(self, "onboarded", False)
            report["verification"] = verification
        untouched = self.check_untouched(before)
        report.update({"summary": self.summary(verification), "source_untouched": untouched["source_untouched"],
                       "source_changed_during_run": not untouched["source_untouched"], "untouched": untouched,
                       "source_counts": self._counts, "plan": self.planned(),
                       "review": {"categories": dict(sorted(self.review["categories"].items())),
                                  "source_roles": self._role_counts(),
                                  "roles_to_confirm": self.roles_to_confirm[:400], "roles_to_confirm_count": len(self.roles_to_confirm),
                                  "user_positions_downgraded": len(self.review["downgraded_user_positions"]),
                                  "keyword_mapped": len(self.review["keyword_mapped"]),
                                  "needs_review": len(self.review["needs_review"]),
                                  "profiles_as_preferences": self.review["profiles_as_preferences"],
                                  "profiles_as_notes": self.review["profiles_as_notes"],
                                  "needs_review_items": self.review["needs_review"][:400],
                                  "downgraded_items": self.review["downgraded_user_positions"][:400],
                                  "keyword_items": self.review["keyword_mapped"][:400]},
                       "cycle_edges": self.cycle_edges[:200],
                       "issues": self.issues[:2000], "issues_total": len(self.issues), "finished": now(),
                       # Complete: nothing really wrong. Originals left out on purpose (skip) and
                       # changes made by another process in the source are reported apart.
                       "complete": bool(self.dry_run or (verification and verification["ok"]))})
        targets = []
        if not self.dry_run:
            targets.append(self.root / "migracion")
        if self.report_path:
            targets.append(self.report_path)
        files = []
        for folder in targets:
            atomic(folder / "informe.json", json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8"))
            atomic(folder / "informe.md", render_markdown(report).encode("utf-8"))
            files += [str(folder / "informe.json"), str(folder / "informe.md")]
        report["report_files"] = files
        if not self.dry_run:
            self.store.local("migration:state", {"status": "verified" if report["complete"] else "verification_failed", "finished": now(),
                                                 "source": str(self.source), "mode": self.mode, "only_originals": self.only_originals})
            self.store.close()
        return report

    def complete_originals(self):
        """--only-originals: bring the bytes of pending originals; no text, event or decision changes."""
        require((self.root / "instance.json").is_file(), "--only-originals completa una instancia ya migrada; no existe en " + str(self.root))
        self.store = Store(self.root)
        if _overlaps(self.store.vault, self.source):
            self.store.close()
            raise BrainError("El almacén de originales de esta instancia está dentro de la bóveda 4.3.1; no se escribe en ella.")
        before = len(self.store.pending_objects())
        self.store.db.execute("BEGIN IMMEDIATE")
        try:
            for entity in self.ordered:
                item = self.items[entity]
                declared = (item.data.get("storage") or {})
                for rel, _role in item.files:
                    self._original(rel, declared.get("sha256") if declared.get("path") == rel else None)
            self.store.db.execute("COMMIT")
        except BaseException:
            if self.store.db.in_transaction:
                self.store.db.execute("ROLLBACK")
            raise
        after = len(self.store.pending_objects())
        self.stats["pending_before"], self.stats["pending_after"] = before, after

    def _check_links(self):
        """Every migrated link must reach an existing entity, as memory.note requires."""
        for it in self.items.values():
            if it.entity in self.changed_in_5_0 or not self.store.heads(it.entity) or len(self.store.heads(it.entity)) != 1:
                continue
            for link in self.store.get(it.entity)["payload"].get("links", []) if it.kind != "capability" else []:
                if not self.store.heads(link["entity"]):
                    self.issues.append({"type": "link_target_missing", "entity": it.entity, "target": link["entity"]})

    def _role_counts(self):
        counts = {}
        for it in self.items.values():
            if it.kind == "source":
                key = it.data.get("role", "?") + " (" + it.data.get("role_basis", "?") + ")"
                counts[key] = counts.get(key, 0) + 1
        return dict(sorted(counts.items()))


def _size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit)).replace(".", ",")
        n /= 1024.0


def render_markdown(r):
    s, c = r["summary"], r["source_counts"]
    lines = ["# Informe de migración · Second Brain 4.3.1 → 5.0", "",
             "- Origen: `%s` (solo lectura)" % r["source"],
             "- Destino: `%s`" % (r["destination"] or "—"),
             "- Modo: %s · originales: `%s`" % ("ensayo en seco (no se escribe nada)" if r["dry_run"] else "migración", r["originals_mode"]),
             "- Inicio %s · fin %s" % (r["started"], r["finished"]),
             "- Bóveda 4.3.1 intacta: **%s** (%d textos y %d originales comprobados por SHA-256)" % (
                 "sí" if r["source_untouched"] else "NO", r["untouched"]["checked_texts"], r["untouched"]["checked_originals"]),
             "- Resultado: **%s**" % ("ensayo completado" if r["dry_run"] else "verificado" if r["complete"] else "verificación con diferencias"), "",
             "## Resumen", "", "| Concepto | Recuento |", "|---|---|"]
    lines += ["| %s | %d |" % (k, v) for k, v in s.items()]
    lines += ["", "## Notas por tipo en 4.3.1", "", "| Tipo | Notas |", "|---|---|"]
    lines += ["| %s | %d |" % (k, v) for k, v in c["notes_by_kind"].items()]
    lines += ["", "## Relaciones", "", "| Campo | Entradas | Con destino migrado |", "|---|---|---|"]
    for field, total in c["edges"].items():
        lines.append("| %s | %d | %s |" % (field, total, c["edges_resolved"].get(field, "—")))
    lines += ["", "Referencias externas citadas como procedencia (pasan a fuentes de referencia): %d." % c["external_references"],
              "", "## Originales y registros", "",
              "- Fuentes con originales en `adjuntos/`: %d; grupos de originales: %d (%d sin ficha); archivos: %d; %s." % (
                  c["sources_with_originals_in_adjuntos"], c["adjuntos"]["groups"], c["adjuntos"]["groups_without_note"], c["adjuntos"]["files"], _size(c["adjuntos"]["bytes"])),
              "- Originales sujetos al modo `%s`: %d archivos, %s." % (r["originals_mode"], c["originals_governed_by_mode"]["files"], _size(c["originals_governed_by_mode"]["bytes"])),
              "- Textos y registros conservados siempre: %d archivos, %s." % (c["text_records"]["files"], _size(c["text_records"]["bytes"])),
              "", "## Trabajo", "",
              "- Proyectos: %d · encargos: %d (con plan estructurado: %d) · planes: %d · recibos: %d (archivos JSON de recibo: %d)" % (
                  c["projects"], c["encargos"], c["encargos_with_structured_plan"], c["plans"], c["receipts"], c["receipt_json_files"]),
              "- Capacidades de usuario: %d · perfiles: %d · experiencias: %d · mapas: %d" % (c["capabilities"], c["profile_files"], c["experiences"], c["maps"]),
              "", "## Pasada de revisión", ""]
    rv = r["review"]
    lines += ["- Categorías: " + ", ".join("%s %d" % kv for kv in rv["categories"].items()),
              "- Roles de fuentes: " + ", ".join("%s %d" % kv for kv in rv["source_roles"].items()),
              "- Posturas del usuario sin fuente de rol usuario (quedan como síntesis del agente, pendientes de revisión): %d" % rv["user_positions_downgraded"],
              "- Estados epistémicos no estándar asignados por palabra clave: %d" % rv["keyword_mapped"],
              "- Notas marcadas para revisión: %d" % rv["needs_review"],
              "- Perfiles como preferencias declaradas: %d · como notas: %d" % (len(rv["profiles_as_preferences"]), len(rv["profiles_as_notes"])),
              "", "## Incidencias del índice 4.3.1", "", "| Tipo | Recuento |", "|---|---|"]
    lines += ["| %s | %d |" % kv for kv in c["issues_by_type"].items()]
    lines += ["", "Total de incidencias registradas: %d. El detalle está en `informe.json` (`issues`)." % r["issues_total"]]
    if r.get("verification"):
        v = r["verification"]
        lines += ["", "## Verificación de ida y vuelta", "",
                  "- Recuentos por tipo iguales: **%s** (origen %s; destino %s)" % ("sí" if v["counts"]["equal"] else "no", v["counts"]["source"], v["counts"]["destination"]),
                  "- Relaciones conservadas: **%s** · " % ("sí" if v["edges_equal"] else "no") + "; ".join("%s %d → %d" % (k, x["source"], x["destination"]) for k, x in v["edges"].items()),
                  "- Textos comprobados por huella: %d; diferencias: %d" % (v["texts"]["checked"], len(v["texts"]["mismatched"])),
                  "- Originales referenciados: %d; presentes: %d; verificados: %d; dañados: %d; pendientes: %d" % (
                      v["originals"]["referenced"], v["originals"]["present"], v["originals"]["verified"], len(v["originals"]["damaged"]), v["originals"]["pending"]),
                  "- Muestra de vínculos: %d comprobados; ausentes: %d" % (v["link_sample"]["checked"], len(v["link_sample"]["missing"])),
                  "- Integridad SQLite: %s" % v["sqlite_integrity"],
                  "- Escrituras: " + ", ".join("%s %s" % kv for kv in r["writes"].items())]
    lines += ["", "## Lo que permanece solo en 4.3.1", "",
              "%d archivos (%s) fuera de lo que migra esta herramienta: carpetas de trabajo de los encargos, `sistema/`, temporales. Siguen en la bóveda 4.3.1, que no se modifica." % (
                  c["not_migrated_total"]["files"], _size(c["not_migrated_total"]["bytes"])), "", "| Zona | Archivos | Tamaño |", "|---|---|---|"]
    lines += ["| %s | %d | %s |" % (k, v["files"], _size(v["bytes"])) for k, v in list(c["not_migrated"].items())[:25]]
    if not r["source_untouched"]:
        lines += ["", "## Cambios observados en el origen", "", r["untouched"]["note"] or "", ""] + ["- `%s`" % p for p in r["untouched"]["changed_during_run"]]
    return "\n".join(lines) + "\n"


def migrate(source, root=None, vault=None, originals="clone", dry_run=False, user_sources=None, report=None,
            declaration=None, only_originals=False):
    migration = Migration(source, root, vault, originals, dry_run, user_sources, report,
                          declaration=declaration, only_originals=only_originals)
    try:
        return migration.run()
    finally:
        if getattr(migration, "store", None) is not None:
            migration.store.close()


def _line_location(note, value):
    """Path and line of the 4.3.1 file where a provenance entry is written."""
    lines = (note.get("raw_text") or "").splitlines()
    needle = str(value or "")
    for number, line in enumerate(lines, 1):
        if needle and needle in line:
            return "%s:%d" % (note["path"], number)
    return note["path"] + ":1"


def _overlaps(a, b):
    a, b = Path(a).resolve(), Path(b).resolve()
    return a == b or a in b.parents or b in a.parents


def _mime(name):
    import mimetypes
    return mimetypes.guess_type(str(name or ""))[0] or "application/octet-stream"
