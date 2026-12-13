"""Migración 4.3.1 → 5.0 (C20/D12): ensayo en seco, dos pasadas, ida y vuelta, idempotencia y origen intacto."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from second_brain.api import Brain
from second_brain.migrate import Migration, migrate, yaml_load, split_frontmatter, classify_role
from second_brain.store import Store, BrainError, digest

ORIGINAL = bytes(range(256)) * 64  # un original binario de 16 KB


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text, encoding="utf-8")
    return path


def build_corpus(root):
    """Una bóveda con la forma de 4.3.1: notas de cada tipo, relaciones, un encargo, una capacidad e incidencias."""
    sha = hashlib.sha256(ORIGINAL).hexdigest()
    write(root, ".second-brain/instance.json", json.dumps({"name": "Iván", "schema": 4}))
    write(root, "adjuntos/libro/originales/src-pdf/r1/original.pdf", ORIGINAL)
    write(root, "adjuntos/libro/originales/src-pdf/r1/procedencia.md", "Descargado el 1 de octubre.\n")
    write(root, "adjuntos/libro/originales/src-huerfano/r1/audio.mp3", b"ID3 audio sin ficha")
    write(root, "memoria/fuentes/src-pdf.md", f"""---
id: src-pdf
kind: source
revision: 1
updated: '2026-10-01T10:00:00+00:00'
review: current
scopes:
- proyecto:libro
provenance:
- source: https://example.org/informe.pdf
  location: informe completo
  access: full
  accessed: '2026-10-01'
links: []
depends_on: []
storage:
  path: adjuntos/libro/originales/src-pdf/r1/original.pdf
  sha256: {sha}
  bytes: {len(ORIGINAL)}
---
# Informe sobre cuadernos de bitácora

El informe describe cómo los equipos registran aprendizajes en cuadernos de bitácora.
""")
    write(root, "memoria/fuentes/src-mensaje.md", """---
{
  "id": "src-mensaje",
  "kind": "source",
  "revision": 1,
  "updated": "2026-10-02T10:00:00+00:00",
  "review": "current",
  "scopes": ["proyecto:libro"],
  "provenance": [{"source": "mensaje-humano-chat-actual", "location": "mensaje de Iván", "access": "full"}],
  "links": [],
  "depends_on": []
}
---
# Mensaje de Iván sobre el tono

«Quiero que el libro suene a conversación, no a manual.»
""")
    write(root, "memoria/conocimientos/postura-tono.md", """---
id: mem-postura-tono
kind: knowledge
revision: 2
updated: '2026-10-02'
review: current
epistemic_status: reflexion-propia
topics:
- tono
aliases: [voz conversacional]
scopes:
- proyecto:libro
provenance:
- source: src-mensaje
  location: mensaje completo
  access: full
links:
- id: mem-cita-bitacora
  relation: related
  note: la cita respalda el formato de bitácora
depends_on:
- id: src-mensaje
  relation: supports
---
# El libro debe sonar a conversación

Iván quiere un tono conversacional y cercano para el libro.
""")
    write(root, "memoria/conocimientos/cita-bitacora.md", """---
id: mem-cita-bitacora
kind: knowledge
revision: 1
updated: '2026-10-01'
review: current
epistemic_status: referencia-citada
scopes: ['proyecto:libro']
provenance:
- source: src-pdf
  location: página 3
  access: excerpt
links:
- id: mem-postura-tono
  relation: related
- id: mem-inexistente
  relation: related
depends_on:
- id: src-pdf
  relation: supports
---
# Los cuadernos de bitácora fijan aprendizajes

Según el informe, escribir después de cada sesión consolida lo aprendido.
""")
    write(root, "memoria/conocimientos/falsa-postura.md", """---
id: mem-falsa-postura
kind: knowledge
revision: 1
updated: '2026-10-03'
review: current
epistemic_status: reflexion-propia
scopes: ['proyecto:libro']
provenance:
- source: src-pdf
  location: página 9
  access: excerpt
links: []
depends_on: []
---
# Una cita que no es postura de Iván

El informe afirma que los manuales aburren; esto es del informe, no de Iván.
""")
    write(root, "memoria/conocimientos/sin-estado.md", """---
id: mem-sin-estado
kind: knowledge
revision: 1
review: needs_review
scopes: ['proyecto:libro']
provenance: []
links: []
depends_on: []
---
# Nota sin estado epistémico

Texto sin clasificar.
""")
    write(root, "memoria/experiencias/exp-piloto.md", """---
id: exp-piloto
kind: experience
revision: 1
review: current
scopes: ['proyecto:libro']
provenance:
- source: src-pdf
  location: resumen
  access: full
links: []
depends_on: []
---
# El piloto funcionó con lectores reales

Observado en la sesión del 3 de octubre.
""")
    write(root, "memoria/perfil/tono-libro.md", """---
id: perfil-tono-libro
kind: profile
revision: 1
review: current
scopes: ['usuario', 'proyecto:libro']
provenance:
- source: usuario:conversacion-1
  access: full
links: []
depends_on: []
---
# Tono del libro

Preferencia declarada: tono conversacional.
""")
    write(root, "memoria/perfil/sin-declaracion.md", """---
id: perfil-sin-declaracion
kind: profile
revision: 1
review: current
scopes: ['usuario']
provenance:
- source: https://example.org/estilo
  location: guía
  access: excerpt
links: []
depends_on: []
---
# Estilo inferido

Inferido por el agente a partir de una guía.
""")
    write(root, "memoria/conocimientos/no-indexada.md", """---
id: mem-no-indexada
kind: knowledge
revision: 1
review: current
epistemic_status: sintesis-agente
scopes: ['proyecto:libro']
provenance:
- source: src-pdf
  location: conclusión
  access: full
links: []
depends_on: []
---
# Síntesis no indexada

Una síntesis del agente que no figura en el índice.
""")
    enc = "proyectos/libro/encargos/capitulo-1"
    write(root, enc + "/estado.md", """---
id: encargo-libro-capitulo-1
kind: project
revision: 4
review: current
scopes:
- proyecto:libro
phase: F06
substate: entregado
objective: Redactar el capítulo 1
next_action: Esperar la revisión de Iván
approved_plan:
  plan_id: plan-capitulo-1
  plan_version: 1
  plan:
    objective: Redactar el capítulo 1 con tono conversacional
    criteria:
    - Tono conversacional
    - Cita el informe
    artifacts:
    - id: art-capitulo-1
    limits:
      scope: [Solo el capítulo 1]
      external_effects: [Ninguno]
provenance: []
links: []
depends_on: []
---
# Capítulo 1

Encargo de redacción del primer capítulo.
""")
    write(root, enc + "/indice.md", "# Índice\n\n| ID | Ruta |\n|---|---|\n| art-capitulo-1 | [ficha](../proyectos/libro/encargos/capitulo-1/artefactos/art-capitulo-1.md) |\n")
    write(root, enc + "/planes/plan-capitulo-1-v1.md", "# Plan v1\n\nObjetivo: Redactar el capítulo 1.\n")
    write(root, enc + "/planes/plan-capitulo-1-v1.json", json.dumps({"plan_id": "plan-capitulo-1", "plan_version": 1, "objective": "Redactar el capítulo 1",
                                                                     "criteria": ["Tono conversacional"]}))
    write(root, enc + "/recibos/solicitud-r1.json", json.dumps({"schema": 3, "outcome": "complete"}))
    write(root, enc + "/entregables/art-capitulo-1/r1/capitulo-1.md", "# Capítulo 1\n\nTexto entregado.\n")
    write(root, enc + "/entregables/art-capitulo-1/r1/portada.png", b"\x89PNG portada")
    write(root, enc + "/trabajo/borrador-largo.txt", "borrador que no migra\n")
    write(root, enc + "/artefactos/art-capitulo-1.md", """---
id: art-capitulo-1
kind: artifact
revision: 1
review: current
scopes: ['proyecto:libro']
provenance:
- source: mem-postura-tono
  location: tono aplicado
  access: full
links:
- id: encargo-libro-capitulo-1
  relation: delivers
depends_on:
- id: mem-cita-bitacora
  relation: supports
  sha256: 0000000000000000000000000000000000000000000000000000000000000000
---
# Capítulo 1 entregado

Ficha del entregable.
""")
    write(root, "capacidades/usuario/escribir/SKILL.md", "---\nname: escribir\ndescription: Escribir con la voz de Iván.\n---\n\n# Escribir\n\nPasos.\n")
    write(root, "capacidades/usuario/escribir/references/muestra.md", "Muestra de voz.\n")
    write(root, "capacidades/usuario/escribir.md", "---\nid: CU-ESCRIBIR\nscopes:\n- usuario:escritura\n---\n# Capacidad escribir\n\nDefinición 4.3.1.\n")
    write(root, "capacidades/usuario/indice.md", "# Capacidades\n")
    write(root, "memoria/historial/mem-postura-tono/r1.md", "---\nid: mem-postura-tono\n---\n# Revisión antigua\n")
    write(root, "sistema/metodo.md", "# Método 4.3.1\n")
    # Real false positives of the old role rule: a vault path with «-ivan», an interview «al autor».
    write(root, "memoria/fuentes/src-podcast-ajeno.md", """---
id: src-podcast-ajeno
kind: source
revision: 1
review: current
scopes: ['proyecto:libro']
provenance:
- source: dropbox:/second-brain-ivan/adjuntos/podcast/episodio.mp3
  location: proyectos/bitacoras-ivan/fuentes/episodio-ajeno.md
  access: full
links: []
depends_on: []
---
# Episodio de un podcast ajeno

Conversación entre dos invitados que no son Iván.
""")
    write(root, "memoria/fuentes/src-entrevista-autor.md", """---
id: src-entrevista-autor
kind: source
revision: 1
review: current
scopes: ['proyecto:libro']
provenance:
- source: entrevista al autor del libro (Human Relations)
  location: transcripción
  access: full
links: []
depends_on: []
---
# Entrevista al autor de un libro de emprendimiento

El autor del libro explica su método.
""")
    write(root, "memoria/fuentes/src-mixta.md", """---
id: src-mixta
kind: source
revision: 1
review: current
scopes: ['proyecto:libro']
provenance:
- source: mensaje humano del chat
  location: mensaje
  access: full
- source: https://example.org/articulo
  location: artículo
  access: excerpt
links: []
depends_on: []
---
# Mensaje con un artículo pegado

Mezcla de origen.
""")
    write(root, "memoria/conocimientos/postura-entrevista.md", """---
id: mem-postura-entrevista
kind: knowledge
revision: 1
review: current
epistemic_status: reflexion-propia
scopes: ['proyecto:libro']
provenance:
- source: src-entrevista-autor
  location: minuto 3
  access: excerpt
links: []
depends_on: []
---
# El método del autor entrevistado

Lo que dice el autor entrevistado sobre su método.
""")
    write(root, "memoria/conocimientos/sin-kind.md", "---\nid: mem-sin-kind\nscopes: ['proyecto:libro']\n---\n# Nota sin tipo\n\nTexto conservado.\n")
    write(root, "proyectos/libro/encargos/capitulo-2/indice.md",
          "# Índice\n\n| ID | Ruta |\n|---|---|\n| mem-cita-bitacora | [cita](../../../../memoria/conocimientos/cita-bitacora.md) |\n")
    index = ["# Índice de memoria", "", "| ID | Ruta | Clase | Alcance | Estado |", "|---|---|---|---|---|"]
    for identity, rel in [("src-pdf", "fuentes/src-pdf.md"), ("src-mensaje", "fuentes/src-mensaje.md"),
                          ("mem-postura-tono", "conocimientos/postura-tono.md"), ("mem-cita-bitacora", "conocimientos/cita-bitacora.md"),
                          ("mem-falsa-postura", "conocimientos/falsa-postura.md"), ("mem-sin-estado", "conocimientos/sin-estado.md"),
                          ("exp-piloto", "experiencias/exp-piloto.md"), ("perfil-tono-libro", "perfil/tono-libro.md"),
                          ("perfil-sin-declaracion", "perfil/sin-declaracion.md"),
                          ("encargo-libro-capitulo-1", "../proyectos/libro/encargos/capitulo-1/estado.md"),
                          ("art-capitulo-1", "../proyectos/libro/encargos/capitulo-1/artefactos/art-capitulo-1.md"),
                          ("mem-borrada", "conocimientos/borrada.md")]:
        index.append("| %s | [%s](%s) | x | y | current |" % (identity, Path(rel).name, rel))
    write(root, "memoria/indice.md", "\n".join(index) + "\n")


def tree_hashes(root):
    return {p.relative_to(root).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
            for p in sorted(root.rglob("*")) if p.is_file()}


class YamlReaderTest(unittest.TestCase):
    def test_frontmatter_subset_matches_4_3_1(self):
        text = ("id: x\nlinks: &a\n- id: y\n  relation: related\n  note: largo\n    continuado\ndepends_on: *a\nlista: ['a', \"b\\n\"]\n"
                "bloque: |\n  l1\n  l2\nfecha: 2026-10-01\nnulo:\nverdad: true\nnumero: 3\n")
        value = yaml_load(text)
        self.assertEqual(value["links"], [{"id": "y", "relation": "related", "note": "largo continuado"}])
        self.assertEqual(value["depends_on"], value["links"])
        self.assertEqual(value["lista"], ["a", "b\n"])
        self.assertEqual(value["bloque"], "l1\nl2\n")
        self.assertEqual((value["fecha"], value["nulo"], value["verdad"], value["numero"]), ("2026-10-01", None, True, 3))
        self.assertEqual(yaml_load('{"id": "j", "kind": "source"}'), {"id": "j", "kind": "source"})
        with self.assertRaises(ValueError):
            yaml_load("titulo: valor: con dos puntos\n")
        self.assertEqual(split_frontmatter("---\nid: a\n---\n# T\n"), ("id: a", "# T\n"))

    def test_roles_are_conservative(self):
        self.assertEqual(classify_role([{"source": "mensaje-humano-chat-actual"}])[0], "user")
        self.assertEqual(classify_role([{"source": "usuario:conversacion-1"}])[0], "user")
        self.assertEqual(classify_role([{"source": "x", "kind": "direct_user_feedback"}])[0], "user")
        self.assertEqual(classify_role(["https://example.org/usuario"])[0], "external")
        self.assertEqual(classify_role(["imagegen-tool"])[0], "assistant")
        self.assertEqual(classify_role(["Actas y Agendas.xlsx"])[0], "external")
        for false_positive in ("dropbox:/second-brain-ivan/adjuntos/everleinner/podcast.mp3", "proyectos/bitacoras-ivan/fuentes/x.md",
                               "entrevista al autor", "Human Relations Journal", "file:/Users/ivan/libro.pdf",
                               "Aulet, Disciplined Entrepreneurship (autor)", "PDF Roberto proporcionado por usuario",
                               "capturas-aportadas-usuario"):
            self.assertEqual(classify_role([{"source": false_positive, "location": "mensaje humano"}])[0], "external", false_positive)
        role, basis, confirm = classify_role([{"source": "mensaje humano"}, {"source": "https://example.org"}])
        self.assertEqual((role, confirm), ("external", True))


class MigrationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-migration-")
        self.base = Path(self.temp.name)
        self.source = self.base / "second-brain-ivan"
        build_corpus(self.source)
        self.before = tree_hashes(self.source)
        self.root = self.base / "instancia"

    def tearDown(self):
        self.temp.cleanup()

    def migrate(self, **kw):
        return migrate(str(self.source), str(self.root), str(self.base / "originales"), **kw)

    def test_dry_run_reports_by_type_and_writes_nothing(self):
        report = migrate(str(self.source), str(self.root), dry_run=True)
        self.assertFalse(self.root.exists())
        self.assertFalse((self.base / "instancia-originals").exists() or (self.base / "instancia-originales").exists())
        self.assertTrue(report["dry_run"] and report["source_untouched"])
        counts = report["source_counts"]
        self.assertEqual(counts["notes_by_kind"], {"artifact": 1, "experience": 1, "knowledge": 6, "profile": 2, "project": 1, "source": 5, "untyped": 1})
        self.assertEqual(counts["edges"], {"links": 4, "depends_on": 3, "provenance": 15})
        self.assertEqual(counts["issues_by_type"]["kind_missing"], 1)
        self.assertNotIn("index_target_unsafe", counts["issues_by_type"])
        self.assertEqual((counts["encargos"], counts["plans"], counts["receipts"], counts["capabilities"]), (2, 2, 1, 1))
        self.assertEqual(counts["sources_with_originals_in_adjuntos"], 1)
        self.assertEqual(counts["index_issues"]["relaciones_sin_destino"], 1)
        self.assertEqual(counts["index_issues"]["notas_sin_indexar"], 6)
        self.assertEqual(counts["index_issues"]["destinos_ausentes"], 1)
        self.assertEqual(set(report["summary"]), {"notes", "sources", "originals", "originals_pending", "links", "jobs", "receipts",
                                                  "capabilities", "preferences", "issues"})
        self.assertTrue(all(type(v) is int for v in report["summary"].values()))
        self.assertEqual(report["summary"]["jobs"], 2)
        self.assertEqual(tree_hashes(self.source), self.before)

    def test_full_migration_round_trip_review_and_search(self):
        report = self.migrate(originals="copy")
        self.assertTrue(report["complete"], report.get("verification"))
        self.assertTrue(report["source_untouched"])
        self.assertEqual(tree_hashes(self.source), self.before)
        v = report["verification"]
        self.assertTrue(v["counts"]["equal"] and v["edges_equal"])
        self.assertEqual(v["originals"]["pending"], 0)
        self.assertFalse(v["texts"]["mismatched"])
        self.assertTrue((self.root / "migracion" / "informe.json").is_file() and (self.root / "migracion" / "informe.md").is_file())
        store = Store(self.root)
        try:
            # Identity derived from the 4.3.1 id; text and file preserved byte for byte.
            tono = store.get("note/mem-postura-tono")["payload"]
            self.assertEqual((tono["category"], tono["author"]), ("user_position", "user"))
            raw = (self.source / "memoria/conocimientos/postura-tono.md").read_bytes()
            self.assertEqual(store.read_blob(tono["migration"]["file"]), raw)
            self.assertEqual(tono["links"][0]["entity"], "note/mem-cita-bitacora")
            self.assertTrue(tono["links"][0]["reason"])
            self.assertEqual(tono["depends_on"][0]["entity"], "source/src-mensaje")
            self.assertEqual(tono["depends_on"][0]["revision"], store.heads("source/src-mensaje")[0])
            # A quotation never becomes a user position.
            falsa = store.get("note/mem-falsa-postura")["payload"]
            self.assertEqual((falsa["category"], falsa["author"], falsa["status"]), ("synthesis", "assistant", "needs_review"))
            cita = store.get("note/mem-cita-bitacora")["payload"]
            self.assertEqual(cita["category"], "external_claim")
            self.assertEqual(cita["migration"]["unresolved"][0]["id"], "mem-inexistente")
            self.assertEqual(store.get("note/mem-sin-estado")["payload"]["status"], "needs_review")
            self.assertEqual(store.get("note/exp-piloto")["payload"]["category"], "experience")
            # Originals by hash; the orphan original also keeps its bytes.
            pdf = store.get("source/src-pdf")["payload"]
            self.assertEqual(pdf["original"]["$blob"], hashlib.sha256(ORIGINAL).hexdigest())
            self.assertEqual(store.read_blob(pdf["original"]), ORIGINAL)
            self.assertEqual(pdf["origin"]["role"], "external")
            self.assertEqual(len(pdf["files"]), 2)
            self.assertEqual(store.get("source/src-mensaje")["payload"]["origin"]["role"], "user")
            orphan = store.get("source/src-huerfano")["payload"]
            self.assertEqual(store.read_blob(orphan["original"]), b"ID3 audio sin ficha")
            # Profiles: declared preference only with a user source; otherwise an agent note.
            pref = store.get("preference/perfil-tono-libro")["payload"]
            self.assertEqual((pref["category"], pref["author"], pref["status"]), ("declared_preference", "user", "active"))
            self.assertEqual(store.get(pref["declarations"][0]["entity"])["payload"]["origin"]["role"], "user")
            self.assertEqual(store.get("note/perfil-sin-declaracion")["payload"]["author"], "assistant")
            # Job with contract from the approved plan; receipt and records preserved as originals.
            job = store.get("job/encargo-libro-capitulo-1")["payload"]
            self.assertEqual(job["status"], "migrated")
            self.assertIsNone(job["approval"])
            self.assertEqual(job["contract"]["objective"], "Redactar el capítulo 1 con tono conversacional")
            self.assertEqual([c["description"] for c in job["contract"]["criteria"]], ["Tono conversacional", "Cita el informe"])
            self.assertEqual(job["contract"]["output"], ["art-capitulo-1"])
            self.assertEqual(job["contract"]["effects"], ["Ninguno"])
            receipt = "proyectos/libro/encargos/capitulo-1/recibos/solicitud-r1.json"
            self.assertEqual(store.read_blob(job["legacy_records"][receipt]), (self.source / receipt).read_bytes())
            self.assertEqual(job["legacy_receipts"], [receipt])
            self.assertEqual(set(job["deliverables"]), {"proyectos/libro/encargos/capitulo-1/entregables/art-capitulo-1/r1/capitulo-1.md",
                                                        "proyectos/libro/encargos/capitulo-1/entregables/art-capitulo-1/r1/portada.png"})
            self.assertEqual(job["not_migrated"]["files"], 1)
            art = store.get("note/art-capitulo-1")["payload"]
            self.assertTrue(art["depends_on"][0]["legacy_changed"])
            # Capability through import_skill, with the sibling definition attached.
            cap = store.get("capability/CU-ESCRIBIR")["payload"]
            self.assertEqual(set(cap["attachments"]), {"references/muestra.md", "definicion-4.3.1/escribir.md"})
            self.assertEqual(cap["scope"], ["usuario:escritura"])
            self.assertTrue(store.get("observation/migracion-4.3.1/memoria-historial")["payload"]["files"])
        finally:
            store.close()
        brain = Brain(self.root)
        try:
            begin = brain.context()
            self.assertEqual(begin["onboarding"], "ready")
            self.assertEqual(begin["profile"]["name"], "Iván")
            found = brain.memory.search(["conversación tono libro"])
            self.assertIn("note/mem-postura-tono", [c["entity"] for c in found["cards"]])
            self.assertIn("job/encargo-libro-capitulo-1", [c["entity"] for c in brain.memory.search(["capítulo"], kinds=["job"])["cards"]])
            self.assertEqual(brain.memory.read("note/mem-postura-tono")["stale_dependencies"], [])
        finally:
            brain.store.close()

    def test_idempotent_and_resumable(self):
        first = self.migrate(originals="copy")
        store = Store(self.root)
        events = store.db.execute("SELECT count(*) FROM events").fetchone()[0]
        store.close()
        second = self.migrate(originals="copy")
        self.assertTrue(second["complete"])
        self.assertEqual(second["writes"]["written"] + second["writes"]["updated"], 0)
        store = Store(self.root)
        self.assertEqual(store.db.execute("SELECT count(*) FROM events").fetchone()[0], events)
        store.close()
        # Compare the same requested copy mode after interruption. The default
        # clone mode legitimately reports an extra fallback on Windows.
        # An interrupted run (failure in the middle of writing) completes when repeated.
        other = self.base / "otra"
        original = Migration._write_item
        calls = {"n": 0}

        def failing(self, item, revisions):
            calls["n"] += 1
            if calls["n"] == 12:
                raise OSError("corte simulado")
            return original(self, item, revisions)
        Migration._write_item = failing
        try:
            with self.assertRaises(OSError):
                migrate(str(self.source), str(other), str(self.base / "otra-originales"), originals="copy")
        finally:
            Migration._write_item = original
        resumed = migrate(str(self.source), str(other), str(self.base / "otra-originales"), originals="copy")
        self.assertTrue(resumed["complete"], resumed["verification"])
        self.assertEqual(resumed["summary"], first["summary"])
        self.assertEqual(tree_hashes(self.source), self.before)

    def test_skip_then_copy_and_link_modes(self):
        report = self.migrate(originals="skip")
        self.assertTrue(report["verification"]["counts"]["equal"])
        self.assertGreater(report["summary"]["originals_pending"], 0)
        store = Store(self.root)
        pdf = store.get("source/src-pdf")["payload"]["original"]
        self.assertTrue(store.is_pending(pdf["$blob"]))
        self.assertFalse(store.blob_path(pdf["$blob"]).exists())
        store.close()
        completed = self.migrate(originals="copy")
        self.assertEqual(completed["summary"]["originals_pending"], 0)
        self.assertTrue(completed["complete"])
        linked = migrate(str(self.source), str(self.base / "enlazada"), str(self.base / "enlazada-originales"), originals="link")
        self.assertTrue(linked["complete"], linked["verification"])
        store = Store(self.base / "enlazada")
        try:
            path = store.blob_path(hashlib.sha256(ORIGINAL).hexdigest())
            self.assertEqual(path.stat().st_ino, (self.source / "adjuntos/libro/originales/src-pdf/r1/original.pdf").stat().st_ino)
        finally:
            store.close()
        self.assertEqual({k: v[0] for k, v in tree_hashes(self.source).items()}, {k: v[0] for k, v in self.before.items()})

    def test_roles_need_explicit_markers_and_never_promote_quotes(self):
        report = self.migrate()
        self.assertTrue(report["complete"], report["verification"])
        store = Store(self.root)
        try:
            role = lambda e: store.get(e)["payload"]["origin"]["role"]
            self.assertEqual(role("source/src-podcast-ajeno"), "external")
            self.assertEqual(role("source/src-entrevista-autor"), "external")
            self.assertEqual(role("source/src-mixta"), "external")
            self.assertEqual(role("source/src-mensaje"), "user")
            note = store.get("note/mem-postura-entrevista")["payload"]
            self.assertEqual((note["category"], note["author"], note["status"]), ("synthesis", "assistant", "needs_review"))
            self.assertIn("src-mixta", [r.get("id") for r in report["review"]["roles_to_confirm"]])
            # The profile had no location: the declaration points to its file and line.
            pref = store.get("preference/perfil-tono-libro")["payload"]
            self.assertEqual(pref["declarations"][0]["location"], "memoria/perfil/tono-libro.md:8")
            # A note without provenance cites the migrated 4.3.1 file as minimum provenance.
            bare = store.get("note/mem-sin-estado")["payload"]
            self.assertEqual(bare["provenance"][0]["entity"], "source/archivo-4.3.1/mem-sin-estado")
            self.assertEqual(store.get("note/mem-sin-kind")["payload"]["migration"]["legacy_kind"], "untyped")
        finally:
            store.close()
        # Every migrated note passes memory.note's own gates with the same arguments.
        from second_brain.memory import Memory
        store = Store(self.root)
        try:
            memory = Memory(store)
            for event in store.all("note"):
                p = event["payload"]
                memory.note(title=p["title"], body=p["body"], author=p["author"], category=p["category"], scope=p["scope"],
                            provenance=[{k: r[k] for k in ("entity", "revision", "location", "access")} for r in p["provenance"]],
                            links=[l for l in p["links"]], depends_on=[{k: d[k] for k in ("entity", "revision", "reason")} for d in p["depends_on"]],
                            status=p["status"], entity="note/regate-" + digest(event["entity"].encode())[:12])
            for event in store.all("preference"):
                p = event["payload"]
                memory.learn(p["title"], p["body"], p["scope"], [], p["explanation"], declarations=p["declarations"],
                             entity="preference/regate-" + digest(event["entity"].encode())[:12])
        finally:
            store.close()

    def test_user_sources_need_a_literal_declaration(self):
        ignored = self.migrate(user_sources=["src-pdf"])
        self.assertIn("user_source_without_declaration", [i["type"] for i in ignored["issues"]])
        store = Store(self.root)
        try:
            self.assertEqual(store.get("note/mem-falsa-postura")["payload"]["category"], "synthesis")
        finally:
            store.close()
        other = self.base / "declarada"
        quote = "Las fuentes src-pdf son textos míos."
        migrate(str(self.source), str(other), str(self.base / "declarada-originales"), user_sources=["src-pdf"], declaration=quote)
        store = Store(other)
        try:
            pdf = store.get("source/src-pdf")["payload"]["origin"]
            self.assertEqual(pdf["role"], "user")
            declaration = store.get(pdf["role_basis"].split(":", 2)[2])["payload"]
            self.assertEqual((declaration["text"], declaration["origin"]["role"]), (quote, "user"))
            self.assertEqual(store.get("note/mem-falsa-postura")["payload"]["category"], "user_position")
        finally:
            store.close()

    def test_nothing_is_written_inside_the_source(self):
        with self.assertRaisesRegex(BrainError, "dentro de la bóveda"):
            migrate(str(self.source), str(self.source / "dentro"))
        with self.assertRaisesRegex(BrainError, "dentro de la bóveda"):
            migrate(str(self.source), str(self.base / "fuera"), str(self.source / "originales"))
        with self.assertRaisesRegex(BrainError, "dentro de la bóveda"):
            migrate(str(self.source), str(self.base / "fuera"), dry_run=True, report=str(self.source / "informe"))
        Store.create(self.base / "previa", self.source / "almacen").close()
        before = tree_hashes(self.source)
        with self.assertRaisesRegex(BrainError, "dentro de la bóveda"):
            migrate(str(self.source), str(self.base / "previa"))
        self.assertEqual(tree_hashes(self.source), before)
        self.assertFalse((self.base / "fuera").exists())

    def test_remigration_never_overwrites_work_done_in_5_0(self):
        self.migrate()
        from second_brain.memory import Memory
        store = Store(self.root)
        try:
            event = store.get("note/mem-cita-bitacora")
            p = event["payload"]
            edited = Memory(store).note(title=p["title"], body="Texto corregido en 5.0.", author=p["author"], category=p["category"], scope=p["scope"],
                                        provenance=[{k: r[k] for k in ("entity", "revision", "location", "access")} for r in p["provenance"]],
                                        entity="note/mem-cita-bitacora", expected=event["id"])
        finally:
            store.close()
        write(self.source, "memoria/conocimientos/cita-bitacora.md",
              (self.source / "memoria/conocimientos/cita-bitacora.md").read_text() + "\nAñadido en 4.3.1.\n")
        again = self.migrate()
        self.assertTrue(again["complete"], again["verification"])
        self.assertIn("note/mem-cita-bitacora", again["verification"]["changed_in_5_0"])
        self.assertIn("changed_in_5_0", [i["type"] for i in again["issues"]])
        store = Store(self.root)
        try:
            self.assertEqual(store.heads("note/mem-cita-bitacora"), [edited["id"]])
            self.assertEqual(store.get("note/mem-cita-bitacora")["payload"]["body"], "Texto corregido en 5.0.")
        finally:
            store.close()

    def test_clone_is_default_and_shares_no_inode(self):
        report = self.migrate()
        self.assertEqual(report["originals_mode"], "clone")
        if os.name == "nt":
            self.assertIn("clone_unavailable_copied", [issue["type"] for issue in report["issues"]])
            self.assertGreater(report["writes"]["clone_fallback_copies"], 0)
        self.assertTrue(report["complete"], report["verification"])
        store = Store(self.root)
        try:
            source = self.source / "adjuntos/libro/originales/src-pdf/r1/original.pdf"
            path = store.blob_path(hashlib.sha256(ORIGINAL).hexdigest())
            self.assertEqual(path.read_bytes(), ORIGINAL)
            self.assertNotEqual(path.stat().st_ino, source.stat().st_ino)
            self.assertEqual(source.stat().st_nlink, 1)
        finally:
            store.close()
        self.assertEqual(report["writes"]["originals_cloned"] + report["writes"]["clone_fallback_copies"] + report["writes"]["originals_reused"] > 0, True)

    def test_only_originals_completes_pending_without_touching_texts(self):
        self.migrate(originals="skip")
        store = Store(self.root)
        events = store.db.execute("SELECT count(*) FROM events").fetchone()[0]
        pending = len(store.pending_objects())
        store.close()
        self.assertGreater(pending, 0)
        with self.assertRaises(BrainError):
            migrate(str(self.source), str(self.root), originals="skip", only_originals=True)
        done = migrate(str(self.source), str(self.root), originals="clone", only_originals=True)
        self.assertTrue(done["complete"], done["verification"])
        self.assertEqual((done["writes"]["pending_before"], done["writes"]["pending_after"]), (pending, 0))
        self.assertEqual(done["summary"]["originals_pending"], 0)
        store = Store(self.root)
        try:
            self.assertEqual(store.db.execute("SELECT count(*) FROM events").fetchone()[0], events)
        finally:
            store.close()

    def test_report_option_is_respected_in_a_real_run(self):
        folder = self.base / "informe"
        report = migrate(str(self.source), str(self.root), str(self.base / "originales"), report=str(folder))
        self.assertTrue((folder / "informe.json").is_file() and (self.root / "migracion" / "informe.json").is_file())
        self.assertIn(str(folder.resolve() / "informe.md"), report["report_files"])
        self.assertIn("coverage", report["untouched"])
        self.assertGreater(report["untouched"]["checked_original_stats"], 0)

    def test_cli_command(self):
        result = subprocess.run([sys.executable, "-m", "second_brain", "--root", str(self.root), "migrate", "--from", str(self.source), "--dry-run"],
                                capture_output=True, text=True, cwd=str(Path(__file__).resolve().parents[1]))
        self.assertEqual(result.returncode, 0, result.stderr)
        value = json.loads(result.stdout)
        self.assertTrue(value["source_untouched"])
        self.assertEqual(value["summary"]["notes"], 17)
        self.assertFalse(self.root.exists())


if __name__ == "__main__":
    unittest.main()
