"""Capacidades empaquetadas (C17): procedimiento más archivos versionados, exportables e importables como carpeta de skill."""
import tempfile
import unittest
from pathlib import Path

from second_brain.api import Brain
from second_brain.store import Store, BrainError, digest


class PackagedCapabilityTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-capability-")
        self.base = Path(self.temp.name)
        Store.create(self.base / "instance").close()
        self.brain = Brain(self.base / "instance")

    def tearDown(self):
        self.brain.store.close()
        self.temp.cleanup()

    def test_attachments_are_kept_by_hash_and_names_are_validated(self):
        """C17: plantillas y muestras viajan con la capacidad, con huella y bytes; nombres relativos únicamente."""
        template = self.base / "base.typ"; template.write_bytes(b"#set page(width: 152.4mm)\n")
        attachments = [{"name": "assets/base.typ", "path": str(template)}, {"name": "references/muestra.md", "text": "Muestra de voz.\n"}]
        cap = self.brain.call("learning", "capability", {"title": "Maquetar libro", "procedure": "Aplicar la base Typst aprobada.\n\nPasos del montaje.",
                                                          "scope": ["everleinner"], "test_evidence": [], "attachments": attachments})
        packed = cap["payload"]["attachments"]
        self.assertEqual(set(packed), {"assets/base.typ", "references/muestra.md"})
        self.assertEqual(packed["assets/base.typ"]["content"]["$blob"], digest(template.read_bytes()))
        self.assertEqual(self.brain.store.read_blob(packed["references/muestra.md"]["content"]), b"Muestra de voz.\n")
        self.assertEqual(cap["payload"]["status"], "candidate")
        with self.assertRaisesRegex(BrainError, "evidencia de prueba"):
            self.brain.capability("Maquetar libro", "Procedimiento", ["everleinner"], [], status="available")
        for bad in ("../fuera.md", "/etc/hosts", "assets//x", "assets/./x"):
            with self.assertRaisesRegex(BrainError, "relativa"):
                self.brain.capability("Mala", "Procedimiento", ["x"], [], attachments=[{"name": bad, "text": "x"}])
        with self.assertRaisesRegex(BrainError, "repetido"):
            self.brain.capability("Mala", "Procedimiento", ["x"], [], attachments=[{"name": "a.md", "text": "x"}, {"name": "a.md", "text": "y"}])
        with self.assertRaisesRegex(BrainError, r"data.attachments\[0\].name"):
            self.brain.call("learning", "capability", {"title": "Mala", "procedure": "P", "scope": ["x"], "test_evidence": [], "attachments": [{"text": "x"}]})
        updated = self.brain.capability("Maquetar libro", "Procedimiento revisado", ["everleinner"], [], entity=cap["entity"], expected=cap["id"],
                                        attachments=[{"name": "assets/base.typ", "path": str(template)}])
        self.assertEqual(set(updated["payload"]["attachments"]), {"assets/base.typ"})
        self.assertEqual(len(self.brain.store.history(cap["entity"])), 2)

    def test_export_writes_a_skill_folder_and_never_overwrites(self):
        """C17: exportar produce SKILL.md más los adjuntos con bytes idénticos; una carpeta existente no se toca."""
        cap = self.brain.capability("Escribir como Iván", "Voz directa, frases cortas.\n\n## Pasos\n\nLeer muestras.", ["escritura"], [],
                                    attachments=[{"name": "references/muestra-1.md", "text": "Texto de muestra uno.\n"}, {"name": "assets/logo.bin", "text": "\x00\x01"}])
        exported = self.brain.call("learning", "capability_export", {"entity": cap["entity"], "destination": str(self.base / "skills")})
        folder = Path(exported["path"])
        self.assertEqual(folder.name, "escribir-como-ivan")
        skill = (folder / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill.startswith("---\nname: escribir-como-ivan\ndescription: Voz directa, frases cortas.\n---\n"))
        self.assertIn("## Pasos", skill)
        self.assertEqual((folder / "references/muestra-1.md").read_text(encoding="utf-8"), "Texto de muestra uno.\n")
        self.assertEqual((folder / "assets/logo.bin").read_bytes(), "\x00\x01".encode())
        self.assertEqual({f["name"] for f in exported["files"]}, {"references/muestra-1.md", "assets/logo.bin"})
        with self.assertRaisesRegex(BrainError, "no se sobrescribe"):
            self.brain.capability_export(cap["entity"], str(self.base / "skills"))
        self.assertEqual((folder / "references/muestra-1.md").read_text(encoding="utf-8"), "Texto de muestra uno.\n")

    def test_import_reads_a_skill_folder_like_the_previous_product(self):
        """C17: una carpeta de skill (SKILL.md, assets, references, agents) entra como una capacidad empaquetada y se vuelve a exportar igual."""
        skill = self.base / "capacidades" / "maquetar-everleinner"
        (skill / "assets").mkdir(parents=True); (skill / "references").mkdir(); (skill / "agents").mkdir()
        (skill / "SKILL.md").write_text("---\nname: maquetar-everleinner\ndescription: Maqueta el libro con el diseño aprobado r7+r3.\n---\n\n# Maquetar\n\nReproducir el diseño aprobado.\n", encoding="utf-8")
        (skill / "assets" / "base-libro.typ").write_bytes(b"#set text(size: 10.5pt)\n")
        (skill / "references" / "diseno-aprobado.md").write_text("Márgenes 24/18/30/20 mm.\n", encoding="utf-8")
        (skill / "agents" / "openai.yaml").write_text("interface:\n  display_name: Maquetar\n", encoding="utf-8")
        (skill / ".DS_Store").write_bytes(b"\x00")
        cap = self.brain.call("learning", "capability_import", {"path": str(skill), "scope": ["everleinner"]})
        self.assertEqual(cap["payload"]["title"], "maquetar-everleinner")
        self.assertEqual(cap["payload"]["description"], "Maqueta el libro con el diseño aprobado r7+r3.")
        self.assertTrue(cap["payload"]["body"].startswith("# Maquetar\n\nReproducir el diseño aprobado."))
        self.assertEqual(cap["payload"]["definition"], "skill")
        self.assertEqual(set(cap["payload"]["attachments"]), {"assets/base-libro.typ", "references/diseno-aprobado.md", "agents/openai.yaml"})
        self.assertEqual(cap["payload"]["attachments"]["assets/base-libro.typ"]["content"]["$blob"], digest(b"#set text(size: 10.5pt)\n"))
        self.assertEqual(cap["payload"]["status"], "candidate")
        with self.assertRaisesRegex(BrainError, "evidencia de prueba"):
            self.brain.capability_import(str(skill), ["everleinner"], status="available")
        with self.assertRaisesRegex(BrainError, "SKILL.md"):
            self.brain.capability_import(str(self.base / "capacidades"), ["everleinner"])
        exported = self.brain.capability_export(cap["entity"], str(self.base / "out"))
        for name in ("assets/base-libro.typ", "references/diseno-aprobado.md", "agents/openai.yaml"):
            self.assertEqual((Path(exported["path"]) / name).read_bytes(), (skill / name).read_bytes())
        self.assertFalse((Path(exported["path"]) / ".DS_Store").exists())

    def test_previous_product_capability_folder_with_sibling_definition_imports(self):
        """C17 (revisión D2): una capacidad de 4.3.1 sin SKILL.md (carpeta más <nombre>.md hermano) entra con su frontmatter intacto."""
        base = self.base / "capacidades"
        (base / "jcs-web" / "assets" / "source").mkdir(parents=True)
        (base / "jcs-web" / "preparar-tema.py").write_text("print('tema')\n", encoding="utf-8")
        (base / "jcs-web" / "assets" / "source" / "package.json").write_text("{}\n", encoding="utf-8")
        (base / "jcs-web" / "assets" / "source" / ".gitignore").write_text("node_modules\n", encoding="utf-8")
        definition = ("---\nid: CU-JCS-WEB\nversion: \"1.0.0\"\ntipo: capacidad\nscopes: [\"usuario\", \"proyecto:jcs-reutilizable\"]\n"
                      "provenance:\n  - source: src-jcs-proyecto\n    access: excerpt\n---\n\n# Web como JuegoConSentido\n\n## Activación y contrato\n\nActivar con «web JCS».\n")
        (base / "jcs-web.md").write_text(definition, encoding="utf-8")
        cap = self.brain.capability_import(str(base / "jcs-web"), ["proyecto:jcs-reutilizable"])
        self.assertEqual(cap["payload"]["title"], "jcs-web")
        self.assertIsNone(cap["payload"]["description"])
        self.assertEqual(cap["payload"]["body"], "# Web como JuegoConSentido\n\n## Activación y contrato\n\nActivar con «web JCS».\n")
        self.assertIn("provenance:\n  - source: src-jcs-proyecto", cap["payload"]["frontmatter"])
        self.assertEqual(set(cap["payload"]["attachments"]), {"preparar-tema.py", "assets/source/package.json"})
        self.assertEqual(cap["payload"]["definition"], "capability-folder-with-sibling-definition")
        exported = self.brain.capability_export(cap["entity"], str(self.base / "out"))
        skill = (Path(exported["path"]) / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill.startswith('---\nname: jcs-web\ndescription: "# Web como JuegoConSentido"\nid: CU-JCS-WEB\nversion: "1.0.0"\n'))
        self.assertIn("provenance:\n  - source: src-jcs-proyecto\n    access: excerpt\n---\n", skill)

    def test_export_import_round_trip_keeps_body_description_and_frontmatter(self):
        """C17 (revisión D3): exportar e importar no duplica la descripción, no la recorta y conserva las claves anidadas del frontmatter."""
        base = self.base / "capacidades" / "crear-bitacora-ivan"
        (base / "assets").mkdir(parents=True)
        long_description = "Convierte una semilla o fuentes en una entrada didáctica para ivancarrillo.com, con voz de Iván, imágenes útiles y montaje adaptado al sitio vigente; no publica sin autorización. " * 2
        (base / "SKILL.md").write_text("---\nname: crear-bitacora-ivan\nmetadata:\n  short-description: Crear bitácoras didácticas\ndescription: " + long_description.strip()
                                      + "\n---\n\n# Crear una bitácora: pasos\n\nUsa esta capacidad cuando Iván pida transformar una idea.\n", encoding="utf-8")
        (base / "assets" / "plantilla.html").write_text("<html></html>\n", encoding="utf-8")
        first = self.brain.capability_import(str(base), ["bitacoras"])
        exported = self.brain.capability_export(first["entity"], str(self.base / "out-1"))
        second = self.brain.capability_import(exported["path"], ["bitacoras"])
        for key in ("body", "description", "attachments"):
            self.assertEqual(first["payload"][key], second["payload"][key], key)
        self.assertEqual(second["payload"]["description"], long_description.strip())
        self.assertIn("metadata:\n  short-description: Crear bitácoras didácticas", second["payload"]["frontmatter"])
        self.assertEqual(second["payload"]["body"], "# Crear una bitácora: pasos\n\nUsa esta capacidad cuando Iván pida transformar una idea.\n")
        again = self.brain.capability_export(second["entity"], str(self.base / "out-2"))
        self.assertEqual((Path(again["path"]) / "SKILL.md").read_bytes(), (Path(exported["path"]) / "SKILL.md").read_bytes())
        titled = self.brain.capability("Con dos puntos", "Hace X: con dos puntos\n\nCuerpo.", ["x"], [], description="Hace X: con dos puntos")
        skill = (Path(self.brain.capability_export(titled["entity"], str(self.base / "out-3"))["path"]) / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn('description: "Hace X: con dos puntos"\n', skill)
        reread = self.brain.capability_import(str(self.base / "out-3" / "con-dos-puntos"), ["x"])
        self.assertEqual(reread["payload"]["description"], "Hace X: con dos puntos")

    def test_failed_export_leaves_nothing_behind(self):
        """C17 (revisión D4): si falta un original, la exportación no deja carpeta a medias y el reintento sigue siendo posible."""
        cap = self.brain.capability("Incompleta", "Procedimiento.", ["x"], [], attachments=[{"name": "assets/a.bin", "text": "datos"}])
        blob = self.brain.store.blob_path(cap["payload"]["attachments"]["assets/a.bin"]["content"]["$blob"])
        blob.unlink()
        with self.assertRaisesRegex(BrainError, "Falta el original"):
            self.brain.capability_export(cap["entity"], str(self.base / "out"))
        self.assertEqual(sorted(p.name for p in (self.base / "out").iterdir()), [])
        with self.assertRaisesRegex(BrainError, "Falta el original"):
            self.brain.capability_export(cap["entity"], str(self.base / "out"))

    def test_attachment_gates_cover_links_and_missing_files(self):
        """Puertas: adjunto con path y text a la vez, path inexistente y enlace simbólico que sale de la carpeta importada."""
        with self.assertRaisesRegex(BrainError, "no ambos"):
            self.brain.capability("Mala", "P", ["x"], [], attachments=[{"name": "a.md", "text": "x", "path": str(self.base)}])
        with self.assertRaisesRegex(BrainError, "ausente"):
            self.brain.capability("Mala", "P", ["x"], [], attachments=[{"name": "a.md", "path": str(self.base / "no-existe.md")}])
        skill = self.base / "capacidades" / "enlazada"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: enlazada\n---\n\nProcedimiento.\n", encoding="utf-8")
        outside = self.base / "secreto.txt"; outside.write_text("fuera", encoding="utf-8")
        (skill / "enlace.txt").symlink_to(outside)
        with self.assertRaisesRegex(BrainError, "fuera de su carpeta"):
            self.brain.capability_import(str(skill), ["x"])


if __name__ == "__main__":
    unittest.main()
