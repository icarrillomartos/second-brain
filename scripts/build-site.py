#!/usr/bin/env python3
"""Genera la web de producto de Second Brain con el sistema visual de hardMent.

Uso:  python3 scripts/build-site.py [--no-tests] [--regresiones N]

1. Rellena site/index.html (portada de venta escrita a mano) con cifras reales
   del producto y los datos del instalador. Los huecos se marcan con data-sb.
2. Convierte README.md y docs/**/*.md en site/docs/**/*.html con una plantilla
   de documentación (índice lateral, contenido y «En esta página»).
3. Copia el DMG de dist/ a site/descargas/ y escribe version.json con su nombre,
   bytes y SHA-256.

Solo biblioteca estándar. Se puede ejecutar cuantas veces haga falta: rehace
site/docs/ y site/descargas/ desde cero y respeta lo demás.
"""
import argparse
import ast
import hashlib
import html
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DOCS = ROOT / "docs"
OUT_DOCS = SITE / "docs"
DOWNLOADS = SITE / "descargas"
REPO = "https://github.com/icarrillomartos/second-brain-public"
BRANCH = "main"
MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"
IMAGE_EXT = {".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp"}

# Orden de respaldo si docs/README.md todavía no existe o no enlaza un documento.
DEFAULT_GROUPS = [
    ("Empezar", ["instalacion.md", "recorrido.md"]),
    ("Cómo funciona", ["memoria.md", "encargo.md", "continuidad.md", "modelos.md", "aprendizaje.md"]),
    ("Técnica", ["arquitectura.md", "architecture/diagrams.md", "operacion.md", "pruebas.md",
                 "requirements/acceptance.md", "requirements/decisions.md"]),
    ("Contexto", ["casos.md", "karpathy.md", "migracion.md", "referencias.md"]),
]


# --------------------------------------------------------------------------- cifras

def audit_scripts(override=None):
    """Guiones de la auditoría convertidos en regresión automática.

    Regla reproducible: filas de la tabla bajo el título «## … regresiones de la auditoría» de
    docs/pruebas.md cuyo archivo de pruebas citado existe en tests/. Los docstrings de tests/ no
    sirven: no todos los archivos de regresión lo declaran (test_continuity.py, por ejemplo).
    """
    source = ROOT / "docs" / "pruebas.md"
    if override is not None:
        return {"regresiones": override, "regresiones_fuente": "--regresiones (valor dado a mano)"}
    if not source.exists():
        return {"regresiones": None, "regresiones_fuente": "docs/pruebas.md no existe"}
    section = re.search(r"^## [^\n]*regresiones de la auditor[ií]a[^\n]*\n(.*?)(?=^## |\Z)",
                        source.read_text(encoding="utf-8"), flags=re.M | re.S | re.I)
    if not section:
        return {"regresiones": None, "regresiones_fuente": "docs/pruebas.md sin sección de regresiones de la auditoría"}
    rows = [line for line in section.group(1).splitlines()
            if line.startswith("|") and not re.match(r"^\|\s*:?-", line)][1:]   # sin cabecera ni separador
    valid = [row for row in rows
             if all((ROOT / "tests" / name).exists() for name in re.findall(r"(test_\w+\.py)", row))
             and re.findall(r"(test_\w+\.py)", row)]
    if len(valid) != len(rows):
        print("AVISO: alguna fila de regresiones cita pruebas que no existen en tests/.", file=sys.stderr)
    return {"regresiones": len(valid),
            "regresiones_fuente": "filas de la tabla «regresiones de la auditoría» en docs/pruebas.md con su archivo en tests/"}


def product_figures(run_tests=True, regressions=None):
    figures = {}
    init = (ROOT / "second_brain" / "__init__.py").read_text(encoding="utf-8")
    figures["version"] = re.search(r'__version__\s*=\s*"([^"]+)"', init).group(1)

    setup = (ROOT / "second_brain" / "setup.py").read_text(encoding="utf-8")
    method = ast.literal_eval(next(n.value for n in ast.walk(ast.parse(setup))
                                   if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "METHOD" for t in n.targets)))
    figures["tramos"] = len(re.findall(r"^## \d+ · ", method, flags=re.M))

    mcp = ast.parse((ROOT / "second_brain" / "mcp.py").read_text(encoding="utf-8"))
    operations = next(n.value for n in ast.walk(mcp)
                      if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "OPERATIONS" for t in n.targets))
    figures["grupos"] = len(operations.keys)

    api = ast.parse((ROOT / "second_brain" / "api.py").read_text(encoding="utf-8"))
    routes = next(n.value for n in ast.walk(api)
                  if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "routes" for t in n.targets))
    figures["operaciones"] = sum(len(v.keys) for v in routes.values if isinstance(v, ast.Dict))

    static = sum(len(re.findall(r"^\s*def test_", p.read_text(encoding="utf-8"), flags=re.M))
                 for p in (ROOT / "tests").glob("test_*.py"))
    figures["pruebas"], figures["pruebas_fuente"] = static, "recuento estático de def test_"
    if run_tests:
        try:
            done = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=ROOT,
                                  capture_output=True, text=True, timeout=600)
            ran = re.search(r"^Ran (\d+) tests?", done.stderr, flags=re.M)
            if ran:
                figures["pruebas"] = int(ran.group(1))
                figures["pruebas_fuente"] = "python3 -m unittest discover -s tests"
                figures["pruebas_ok"] = done.returncode == 0
                if done.returncode != 0:
                    print("AVISO: la batería de pruebas no pasa entera; la cifra cuenta pruebas ejecutadas.", file=sys.stderr)
        except (OSError, subprocess.TimeoutExpired) as exc:
            print("AVISO: no se pudieron ejecutar las pruebas (" + str(exc) + "); uso el recuento estático.", file=sys.stderr)
    figures.update(audit_scripts(regressions))
    figures["licencia"] = "Código abierto" if any(ROOT.glob("LICENSE*")) or any(ROOT.glob("LICENCE*")) else "Código en GitHub"
    return figures


# --------------------------------------------------------------------------- descarga

def human_size(n):
    return (f"{n / 1_000_000:.1f} MB" if n >= 1_000_000 else f"{n / 1000:.0f} kB").replace(".", ",")


def publish_dmg(version):
    preferred = ROOT / "dist" / f"Second-Brain-{version}.dmg"
    candidates = [preferred] if preferred.exists() else sorted((ROOT / "dist").glob("*.dmg"), key=lambda p: p.stat().st_mtime, reverse=True)
    if DOWNLOADS.exists():
        shutil.rmtree(DOWNLOADS)
    DOWNLOADS.mkdir(parents=True)
    if not candidates:
        print("AVISO: no hay ningún DMG en dist/; el botón apuntará a la publicación de GitHub.", file=sys.stderr)
        return None
    source = candidates[0]
    target = DOWNLOADS / source.name
    shutil.copy2(source, target)
    digest = hashlib.sha256()
    with target.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    info = {"name": target.name, "bytes": target.stat().st_size, "sha256": digest.hexdigest(),
            "version": version, "source": str(source.relative_to(ROOT)),
            "generated": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    (DOWNLOADS / "version.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return info


def publish_installer_script():
    """Copia scripts/instalar.sh a site/instalar.sh (la vía «desde el Terminal»)."""
    source = ROOT / "scripts" / "instalar.sh"
    target = SITE / "instalar.sh"
    shutil.copy2(source, target)
    return target


# --------------------------------------------------------------------------- Markdown

def esc(text):
    return html.escape(text, quote=True)


def slugify(text, used):
    base = re.sub(r"<[^>]+>", "", text)
    base = re.sub(r"[^\w\s-]", "", base.lower(), flags=re.U).strip()
    base = re.sub(r"[\s_]+", "-", base) or "seccion"
    slug, n = base, 2
    while slug in used:
        slug, n = f"{base}-{n}", n + 1
    used.add(slug)
    return slug


LIST_RE = re.compile(r"^( *)([-*+]|\d{1,9}[.)])( +|$)")
FENCE_RE = re.compile(r"^( {0,3})(`{3,}|~{3,})\s*([^\s`]*)")
HEADING_RE = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
HR_RE = re.compile(r"^ {0,3}([-*_])( *\1){2,} *$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$")
HTML_BLOCK_RE = re.compile(r"^ {0,3}<(?:!--|/?(?:div|details|summary|table|thead|tbody|tr|td|th|img|p|figure|figcaption|picture|"
                           r"source|section|article|aside|br|hr|video|audio|iframe|pre|ul|ol|li|dl|dt|dd|center|h[1-6]|blockquote|nav|svg)\b)", re.I)
INLINE_HTML_RE = re.compile(r"</?(?:br|kbd|sub|sup|b|i|em|strong|span|small|mark|u|s|abbr|img|a|code|del|ins)\b[^<>]*>", re.I)


def blank(line):
    return not line.strip()


def indentation(line):
    return len(line) - len(line.lstrip(" "))


class Markdown:
    """Conversor Markdown → HTML suficiente para la documentación del producto."""

    def __init__(self, resolver):
        self.resolve = resolver
        self.toc = []
        self.used = set()
        self.title = None
        self.mermaid = False
        self.stash = []

    # ---- bloques
    def render(self, text):
        text = text.replace("\r\n", "\n").replace("\t", "    ")
        if text.startswith("---\n"):
            end = text.find("\n---", 4)
            if end != -1:
                text = text[end + 4:].lstrip("\n")
        return self.blocks(text.split("\n"))

    def starts_block(self, line):
        return bool(HEADING_RE.match(line) or FENCE_RE.match(line) or re.match(r"^ {0,3}>", line)
                    or HR_RE.match(line) or re.match(r"^ {0,3}([-*+]|1[.)]) +\S", line) or HTML_BLOCK_RE.match(line))

    def blocks(self, lines, tight=False):
        out, i, n = [], 0, len(lines)
        while i < n:
            line = lines[i]
            if blank(line):
                i += 1
                continue
            fence = FENCE_RE.match(line)
            if fence:
                indent, mark, lang = len(fence.group(1)), fence.group(2), fence.group(3).lower()
                body, i = [], i + 1
                while i < n and not re.match(r"^ {0,3}" + re.escape(mark[0]) + "{" + str(len(mark)) + r",}\s*$", lines[i]):
                    body.append(lines[i][indent:] if lines[i][:indent].strip() == "" else lines[i])
                    i += 1
                i += 1
                code = "\n".join(body)
                if lang == "mermaid":
                    self.mermaid = True
                    out.append('<pre class="mermaid">' + esc(code) + "</pre>")
                else:
                    cls = f' class="language-{esc(lang)}"' if lang else ""
                    out.append(f"<pre><code{cls}>" + esc(code) + "</code></pre>")
                continue
            heading = HEADING_RE.match(line)
            if heading:
                level, content = len(heading.group(1)), self.inline(heading.group(2))
                plain = html.unescape(re.sub(r"<[^>]+>", "", content))
                if level == 1 and self.title is None:
                    self.title = plain
                slug = slugify(plain, self.used)
                if level in (2, 3):
                    self.toc.append((level, slug, plain))
                out.append(f'<h{level} id="{slug}">{content}</h{level}>')
                i += 1
                continue
            if HR_RE.match(line):
                out.append("<hr>")
                i += 1
                continue
            if "|" in line and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1]) and "-" in lines[i + 1]:
                i = self.table(lines, i, out)
                continue
            if re.match(r"^ {0,3}>", line):
                quote = []
                while i < n and not blank(lines[i]) and (re.match(r"^ {0,3}>", lines[i]) or not self.starts_block(lines[i])):
                    quote.append(re.sub(r"^ {0,3}> ?", "", lines[i]))
                    i += 1
                out.append("<blockquote>" + self.blocks(quote) + "</blockquote>")
                continue
            if LIST_RE.match(line) and (LIST_RE.match(line).group(3) or True):
                i = self.list(lines, i, out)
                continue
            if HTML_BLOCK_RE.match(line):
                raw = []
                while i < n and not blank(lines[i]):
                    raw.append(lines[i])
                    i += 1
                out.append(self.rewrite_attrs("\n".join(raw)))
                continue
            para = [line.strip() if not para_hard(line) else line.lstrip()]
            i += 1
            while i < n and not blank(lines[i]) and not self.starts_block(lines[i]) \
                    and not ("|" in lines[i] and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1])):
                para.append(lines[i].lstrip())
                i += 1
            out.append(self.paragraph("\n".join(para).rstrip(), tight))
        return "\n".join(out)

    def paragraph(self, text, tight):
        only = re.fullmatch(r"!?\[([^\]]*)\]\(\s*<?([^)\s>]+)>?\s*\)\.?", text.strip())
        if only and only.group(2).split("#")[0].endswith(".mmd") and text.strip().startswith("!"):
            return self.diagram(only.group(2), only.group(1))
        content = self.inline(text)
        return content if tight else "<p>" + content + "</p>"

    def diagram(self, href, alt):
        svg, mmd = self.resolve(href, "diagram")
        if svg:
            return f'<figure class="diagram"><img src="{esc(svg)}" alt="{esc(alt or "Diagrama")}" loading="lazy"></figure>'
        self.mermaid = True
        return f'<figure class="diagram"><pre class="mermaid">{esc(mmd or "")}</pre></figure>'

    def table(self, lines, i, out):
        def cells(row):
            row = row.strip()
            row = row[1:] if row.startswith("|") else row
            row = row[:-1] if row.endswith("|") and not row.endswith("\\|") else row
            parts, cur, code = [], "", False
            k = 0
            while k < len(row):
                ch = row[k]
                if ch == "\\" and k + 1 < len(row) and row[k + 1] == "|":
                    cur += "|"
                    k += 2
                    continue
                if ch == "`":
                    code = not code
                if ch == "|" and not code:
                    parts.append(cur.strip())
                    cur = ""
                else:
                    cur += ch
                k += 1
            parts.append(cur.strip())
            return parts
        head = cells(lines[i])
        aligns = []
        for spec in cells(lines[i + 1]):
            left, right = spec.startswith(":"), spec.endswith(":")
            aligns.append("center" if left and right else "right" if right else "left" if left else "")
        i += 2
        rows = []
        while i < len(lines) and not blank(lines[i]) and "|" in lines[i]:
            rows.append(cells(lines[i]))
            i += 1

        def attr(k):
            return f' style="text-align:{aligns[k]}"' if k < len(aligns) and aligns[k] else ""
        parts = ['<div class="table-wrap"><table><thead><tr>']
        parts += [f"<th{attr(k)}>{self.inline(c)}</th>" for k, c in enumerate(head)]
        parts.append("</tr></thead><tbody>")
        for row in rows:
            row = (row + [""] * len(head))[:max(len(head), 1)]
            parts.append("<tr>" + "".join(f"<td{attr(k)}>{self.inline(c)}</td>" for k, c in enumerate(row)) + "</tr>")
        parts.append("</tbody></table></div>")
        out.append("".join(parts))
        return i

    def list(self, lines, i, out):
        first = LIST_RE.match(lines[i])
        indent = len(first.group(1))
        ordered = first.group(2)[0].isdigit()
        start = int(first.group(2)[:-1]) if ordered else 1
        items, loose, n = [], False, len(lines)
        while i < n:
            m = LIST_RE.match(lines[i])
            if not (m and len(m.group(1)) == indent and m.group(2)[0].isdigit() == ordered):
                break
            offset = len(m.group(0)) if m.group(3) else len(m.group(1)) + len(m.group(2)) + 1
            item = [lines[i][offset:] if len(lines[i]) >= offset else ""]
            i += 1
            while i < n:
                line = lines[i]
                if blank(line):
                    j = i
                    while j < n and blank(lines[j]):
                        j += 1
                    if j < n and indentation(lines[j]) > indent and not (LIST_RE.match(lines[j]) and indentation(lines[j]) <= indent):
                        item += [""] * (j - i)
                        nested = LIST_RE.match(lines[j])
                        if not nested:
                            loose = True
                        i = j
                        continue
                    break
                m2 = LIST_RE.match(line)
                if m2 and len(m2.group(1)) <= indent:
                    break
                ind = indentation(line)
                if ind > indent:
                    item.append(line[min(ind, offset):])
                    i += 1
                elif not self.starts_block(line) and not blank(item[-1]):
                    item.append(line.strip())
                    i += 1
                else:
                    break
            items.append(item)
            if i < n and blank(lines[i]):
                j = i
                while j < n and blank(lines[j]):
                    j += 1
                nxt = LIST_RE.match(lines[j]) if j < n else None
                if nxt and len(nxt.group(1)) == indent and nxt.group(2)[0].isdigit() == ordered:
                    loose = True
                    i = j
                    continue
                break
        tag = "ol" if ordered else "ul"
        start_attr = f' start="{start}"' if ordered and start != 1 else ""
        parts = [f"<{tag}{start_attr}>"]
        for item in items:
            task = re.match(r"^\[([ xX])\]\s+", item[0])
            prefix = ""
            if task:
                item[0] = item[0][task.end():]
                checked = " checked" if task.group(1) in "xX" else ""
                prefix = f'<input type="checkbox" disabled{checked}> '
            parts.append("<li>" + prefix + self.blocks(item, tight=not loose) + "</li>")
        parts.append(f"</{tag}>")
        out.append("".join(parts))
        return i

    # ---- en línea
    def rewrite_attrs(self, fragment):
        def fix(m):
            return f'{m.group(1)}="{esc(self.resolve(html.unescape(m.group(2)), "image" if m.group(1) == "src" else "link"))}"'
        return re.sub(r'\b(src|href)="([^"]*)"', fix, fragment)

    def inline(self, text):
        stash = self.stash  # compartido: una etiqueta de enlace se procesa dentro de otra llamada

        def keep(value):
            stash.append(value)
            return f"{len(stash) - 1}"

        text = re.sub(r"(?:  +|\\)\n", lambda m: keep("<br>\n"), text)
        text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|>~<])", lambda m: keep(esc(m.group(1))), text)
        text = re.sub(r"(`+)(.+?)\1", lambda m: keep("<code>" + esc(m.group(2).strip() if m.group(2).strip() else m.group(2)) + "</code>"), text, flags=re.S)
        text = re.sub(r"<(https?://[^>\s]+|mailto:[^>\s]+)>", lambda m: keep(f'<a href="{esc(m.group(1))}">{esc(m.group(1).replace("mailto:", ""))}</a>'), text)
        text = INLINE_HTML_RE.sub(lambda m: keep(self.rewrite_attrs(m.group(0))), text)

        def image(m):
            alt, src, title = m.group(1), m.group(2), m.group(3)
            if src.split("#")[0].endswith(".mmd"):
                return keep(self.diagram(src, alt))
            t = f' title="{esc(title)}"' if title else ""
            return keep(f'<img src="{esc(self.resolve(src, "image"))}" alt="{esc(alt)}"{t} loading="lazy">')
        text = re.sub(r'!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+"([^"]*)")?\s*\)', image, text)

        def link(m):
            label, href, title = m.group(1), m.group(2), m.group(3)
            target = self.resolve(href, "link")
            t = f' title="{esc(title)}"' if title else ""
            ext = ' rel="noopener"' if target.startswith("http") else ""
            return keep(f'<a href="{esc(target)}"{t}{ext}>{self.inline(label)}</a>')
        text = re.sub(r'\[((?:[^\[\]]|\[[^\]]*\])*)\]\(\s*<?([^)\s>]*)>?(?:\s+"([^"]*)")?\s*\)', link, text)
        text = re.sub(r"(?<![\w/\"'=])(https?://[^\s<>()]+[^\s<>().,;:!?'\"])",
                      lambda m: keep(f'<a href="{esc(m.group(1))}" rel="noopener">{esc(m.group(1))}</a>'), text)
        text = esc(text)
        text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", text, flags=re.S)
        text = re.sub(r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)", r"<strong>\1</strong>", text, flags=re.S)
        text = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", text, flags=re.S)
        text = re.sub(r"(?<![\w])_(?=\S)(.+?)(?<=\S)_(?![\w])", r"<em>\1</em>", text, flags=re.S)
        text = re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"<del>\1</del>", text, flags=re.S)
        pattern = re.compile("(\\d+)")
        while pattern.search(text):
            text = pattern.sub(lambda m: stash[int(m.group(1))], text)
        return text


def para_hard(line):
    return line.endswith("  ")


# --------------------------------------------------------------------------- páginas

class Page:
    def __init__(self, source, output, group=None):
        self.source = source          # ruta relativa al repositorio (posix)
        self.output = output          # ruta relativa a site/docs (posix)
        self.group = group
        self.title = None
        self.body = ""
        self.toc = []
        self.mermaid = False


def collect_pages():
    pages = {}
    if (ROOT / "README.md").exists():
        pages["README.md"] = Page("README.md", "leeme.html")
    if DOCS.exists():
        for path in sorted(DOCS.rglob("*.md")):
            rel = path.relative_to(ROOT).as_posix()
            inner = path.relative_to(DOCS).as_posix()
            output = "index.html" if inner == "README.md" else inner[:-3] + ".html"
            pages[rel] = Page(rel, output)
    return pages


def first_heading(path):
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = HEADING_RE.match(line)
        if m and len(m.group(1)) == 1:
            return re.sub(r"[`*_]", "", m.group(2)).strip()
    return None


def navigation(pages):
    """Grupos del índice lateral: los de docs/README.md, después los de respaldo y el resto."""
    groups, placed = [], set()

    def add(name, rel):
        if rel in pages and rel not in placed and rel not in ("docs/README.md",):
            placed.add(rel)
            if not groups or groups[-1][0] != name:
                groups.append((name, []))
            groups[-1][1].append(rel)

    index = DOCS / "README.md"
    if index.exists():
        current = "Documentación"
        for line in index.read_text(encoding="utf-8").splitlines():
            h = HEADING_RE.match(line)
            if h and len(h.group(1)) >= 2:
                current = re.sub(r"[`*_]", "", h.group(2)).strip()
                continue
            for href in re.findall(r"\]\(\s*<?([^)\s>#]+\.md)", line):
                rel = posixpath.normpath(posixpath.join("docs", href))
                add(current, rel)
    for name, files in DEFAULT_GROUPS:
        for f in files:
            add(name, "docs/" + f)
    rest = sorted(r for r in pages if r not in placed and r not in ("README.md", "docs/README.md") and not r.startswith("docs/evidence/"))
    for rel in rest:
        add("Más documentos", rel)
    for rel in sorted(r for r in pages if r.startswith("docs/evidence/") and r not in placed):
        add("Evidencias", rel)
    if "README.md" in pages:
        groups.append(("Repositorio", ["README.md"]))
        placed.add("README.md")
    # Fusiona grupos repetidos conservando el orden de aparición.
    merged = {}
    for name, rels in groups:
        merged.setdefault(name, []).extend(rels)
    return list(merged.items())


def make_resolver(page, pages, copied):
    src_dir = posixpath.dirname(page.source)
    out_dir = posixpath.dirname(page.output)

    def rel_from_page(target):
        return posixpath.relpath(target, out_dir or ".")

    def copy_asset(repo_rel):
        dest = repo_rel[len("docs/"):] if repo_rel.startswith("docs/") else "_repo/" + repo_rel
        if dest not in copied:
            (OUT_DOCS / dest).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / repo_rel, OUT_DOCS / dest)
            copied.add(dest)
        return dest

    def resolve(href, kind):
        if kind == "diagram":
            path = posixpath.normpath(posixpath.join(src_dir, href.split("#")[0]))
            svg = path[:-4] + ".svg"
            if (ROOT / svg).exists():
                return rel_from_page(copy_asset(svg)), None
            mmd = (ROOT / path).read_text(encoding="utf-8") if (ROOT / path).exists() else "graph TD\n  A[Diagrama no encontrado]"
            return None, mmd
        if not href or href.startswith(("#", "http://", "https://", "mailto:", "data:", "//")):
            return href
        path, _, frag = href.partition("#")
        anchor = "#" + frag if frag else ""
        if path.startswith("/"):
            return href
        target = posixpath.normpath(posixpath.join(src_dir, path))
        if target.startswith(".."):
            return href
        if target.startswith("site/"):
            return posixpath.relpath(target[len("site/"):], posixpath.join("docs", out_dir) if out_dir else "docs") + anchor
        if target in pages:
            return rel_from_page(pages[target].output) + anchor
        full = ROOT / target
        ext = posixpath.splitext(target)[1].lower()
        if full.is_file() and (ext in IMAGE_EXT or kind == "image"):
            return rel_from_page(copy_asset(target)) + anchor
        if full.is_dir():
            return f"{REPO}/tree/{BRANCH}/{target}" + anchor
        return f"{REPO}/blob/{BRANCH}/{target}" + anchor
    return resolve


def chrome(root):
    """Cabecera y pie de la portada, con rutas relativas al nivel de la página."""
    index = (SITE / "index.html").read_text(encoding="utf-8")
    header = re.search(r'<header class="hm-header">.*?</header>', index, flags=re.S).group(0)
    footer = re.search(r'<footer class="site-footer">.*?</footer>', index, flags=re.S).group(0)

    def prefix(fragment):
        return re.sub(r'\b(src|href)="(?!https?:|mailto:|#|/)([^"]*)"', lambda m: f'{m.group(1)}="{root}{m.group(2)}"', fragment)
    return prefix(header), prefix(footer)


def render_page(page, groups, pages, figures, dmg, order):
    depth = page.output.count("/")
    root = "../" * (depth + 1)          # hasta site/
    docs_root = "../" * depth            # hasta site/docs/
    header, footer = chrome(root)
    nav = []
    for name, rels in groups:
        nav.append(f"<h4>{esc(name)}</h4><ul>")
        for rel in rels:
            p = pages[rel]
            current = ' aria-current="page"' if p is page else ""
            nav.append(f'<li><a href="{docs_root}{p.output}"{current}>{esc(p.title)}</a></li>')
        nav.append("</ul>")
    home = ' aria-current="page"' if page.output == "index.html" else ""
    download = (f'<a class="button" href="{root}descargas/{esc(dmg["name"])}" download>Instalar en el Mac</a>' if dmg else
                f'<a class="button" href="{REPO}/releases/tag/{figures["version"]}">Instalar en el Mac</a>')
    side = f"""<aside class="doc-side" aria-label="Documentación">
  <details open><summary>Índice de la documentación</summary><div class="doc-nav-body">
  <div class="doc-product"><strong>Second Brain</strong><span>Versión {esc(figures["version"])} · Mac con Apple Silicon</span>{download}
  <a class="text-link" href="{REPO}/tree/{BRANCH}">Código en GitHub</a></div>
  <ul><li><a href="{docs_root}index.html"{home}>Inicio de la documentación</a></li></ul>
  {''.join(nav)}
  </div></details>
</aside>"""
    toc = ""
    entries = [t for t in page.toc if t[0] == 2]
    if len(entries) >= 2:
        toc = '<nav class="doc-toc" aria-label="En esta página"><h4>En esta página</h4><ul>' + \
              "".join(f'<li><a href="#{slug}">{esc(text)}</a></li>' for _, slug, text in entries) + "</ul></nav>"
    else:
        toc = "<div></div>"
    pager = ""
    if page.source in order:
        k = order.index(page.source)
        prev_p = pages[order[k - 1]] if k > 0 else None
        next_p = pages[order[k + 1]] if k + 1 < len(order) else None
        if prev_p or next_p:
            pager = '<nav class="doc-pager" aria-label="Paginación">'
            if prev_p:
                pager += f'<a href="{docs_root}{prev_p.output}"><small>Anterior</small>{esc(prev_p.title)}</a>'
            if next_p:
                pager += f'<a class="next" href="{docs_root}{next_p.output}"><small>Siguiente</small>{esc(next_p.title)}</a>'
            pager += "</nav>"
    crumbs = (f'<nav class="breadcrumb" aria-label="Ruta"><a href="https://hardment.com/proyectos.html">Proyectos</a> / '
              f'<a href="{root}index.html">Second Brain</a> / ' +
              (f'<a href="{docs_root}index.html">Documentación</a> / {esc(page.title)}' if page.output != "index.html" else "Documentación") + "</nav>")
    source = f'<p class="doc-source">Fuente: <a href="{REPO}/blob/{BRANCH}/{page.source}">{esc(page.source)}</a> en GitHub.</p>'
    mermaid = ""
    if page.mermaid:
        mermaid = (f'<script src="{MERMAID}"></script><script>mermaid.initialize({{startOnLoad:true,theme:"base",'
                   'themeVariables:{fontFamily:"Manrope, Arial, sans-serif",primaryColor:"#eff4fb",primaryBorderColor:"#245bc1",'
                   'primaryTextColor:"#142b4b",lineColor:"#59697f",secondaryColor:"#ebf1fd",tertiaryColor:"#ffffff"}});</script>')
    title = "Documentación" if page.output == "index.html" else page.title
    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#245bc1">
  <title>{esc(title)} · Second Brain · hardMent</title>
  <meta name="description" content="Documentación técnica y funcional de Second Brain {esc(figures['version'])}.">
  <link rel="icon" type="image/png" href="{root}assets/logo-hardment.png">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap">
  <link rel="stylesheet" href="{root}assets/site.css">
</head>
<body class="docs-page">
<a class="skip-link" href="#contenido">Saltar al contenido</a>
{header}
<div class="container">
{crumbs}
<div class="doc-layout">
{side}
<main id="contenido" class="doc">
{page.body}
{pager}
{source}
</main>
{toc}
</div>
</div>
{footer}
<script src="{root}assets/site.js" defer></script>
{mermaid}
</body>
</html>
"""


def fallback_index(groups, pages):
    parts = ["# Documentación de Second Brain", "",
             "Documentación técnica y funcional del producto: cómo se instala, cómo trabaja y cómo está construido.", ""]
    for name, rels in groups:
        parts += [f"## {name}", ""]
        parts += [f"- [{pages[r].title}]({posixpath.relpath(r, 'docs')})" for r in rels]
        parts.append("")
    return "\n".join(parts)


def build_docs(figures, dmg):
    if OUT_DOCS.exists():
        shutil.rmtree(OUT_DOCS)
    OUT_DOCS.mkdir(parents=True)
    pages = collect_pages()
    for p in pages.values():
        p.title = first_heading(ROOT / p.source) or posixpath.splitext(posixpath.basename(p.source))[0].replace("-", " ").capitalize()
    if "README.md" in pages:
        pages["README.md"].title = "README del repositorio"
    groups = navigation(pages)
    order = [r for _, rels in groups for r in rels]
    if "docs/README.md" not in pages:
        pages["docs/README.md"] = Page("docs/README.md", "index.html")
        pages["docs/README.md"].title = "Documentación"
        index_source = fallback_index(groups, pages)
    else:
        index_source = None
    order = ["docs/README.md"] + order
    copied = set()
    for rel, page in pages.items():
        md = Markdown(make_resolver(page, pages, copied))
        text = index_source if (rel == "docs/README.md" and index_source is not None) else (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        page.body = md.render(text)
        page.toc, page.mermaid = md.toc, md.mermaid
        if md.title and rel != "README.md":
            page.title = page.title or md.title
    for page in pages.values():
        target = OUT_DOCS / page.output
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_page(page, groups, pages, figures, dmg, order), encoding="utf-8")
    return pages


# --------------------------------------------------------------------------- portada

def fill_landing(figures, dmg):
    path = SITE / "index.html"
    text = path.read_text(encoding="utf-8")
    values = {k: str(figures[k]) for k in ("version", "tramos", "grupos", "operaciones", "pruebas", "licencia")}
    values["regresiones"] = str(figures["regresiones"]) if figures.get("regresiones") else "varios"
    if dmg:
        values["dmg-meta"] = f"{dmg['name']} · {human_size(dmg['bytes'])} · macOS 13 o posterior"
        values["sha"] = values["sha2"] = dmg["sha256"]
        values["dmg-name"] = dmg["name"]
    else:
        values["dmg-meta"] = "Instalador en la publicación de GitHub · macOS 13 o posterior"
        values["sha"] = values["sha2"] = "publicada junto al instalador en GitHub"
    for key, value in values.items():
        text = re.sub(r'(<(\w+)\b[^>]*\bdata-sb="' + re.escape(key) + r'"[^>]*>)(.*?)(</\2>)',
                      lambda m: m.group(1) + esc(value) + m.group(4), text, flags=re.S)

    def fix_href(m):
        tag = m.group(0)
        if dmg:
            tag = re.sub(r'href="[^"]*"', f'href="descargas/{esc(dmg["name"])}"', tag)
            return tag if " download" in tag else tag[:-1] + " download>"
        tag = re.sub(r'href="[^"]*"', f'href="{REPO}/releases/tag/{figures["version"]}"', tag)
        return tag.replace(" download", "")
    text = re.sub(r'<a\b[^>]*\bdata-sb-href="dmg"[^>]*>', fix_href, text)
    path.write_text(text, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-tests", action="store_true", help="no ejecutar la batería; contar def test_")
    parser.add_argument("--regresiones", type=int, default=None,
                        help="forzar el número de guiones de la auditoría (por defecto se cuenta en docs/pruebas.md)")
    args = parser.parse_args()
    figures = product_figures(run_tests=not args.no_tests, regressions=args.regresiones)
    dmg = publish_dmg(figures["version"])
    publish_installer_script()
    fill_landing(figures, dmg)
    pages = build_docs(figures, dmg)
    (SITE / "assets" / "cifras.json").write_text(json.dumps(figures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Portada: {SITE / 'index.html'}")
    print(f"Documentación: {len(pages)} páginas en {OUT_DOCS}")
    print("Cifras: " + ", ".join(f"{k}={v}" for k, v in figures.items()))
    print("Descarga: " + (f"{dmg['name']} · {dmg['bytes']} bytes · SHA-256 {dmg['sha256']}" if dmg else "sin DMG en dist/"))


if __name__ == "__main__":
    main()
