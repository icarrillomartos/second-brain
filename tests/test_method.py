import json
import re
import tempfile
import unittest
from pathlib import Path

from second_brain.setup import METHOD, setup


class MethodTest(unittest.TestCase):
    def test_method_has_six_stretches_in_order(self):
        headings = re.findall(r"^## (\d) · (.+)$", METHOD, flags=re.M)
        self.assertEqual([h[0] for h in headings], ["1", "2", "3", "4", "5", "6"])
        self.assertEqual([h[1] for h in headings], ["Situar", "Contextualizar, dentro y fuera", "Acordar", "Trabajar",
                                                     "Cerrar y entregar", "Aprender y retomar"])

    def test_method_states_the_user_rules(self):
        # feedback 5: branching search, two depths, Pareto
        for phrase in ("ramificada", "focos", "Dos\nprofundidades", "Pareto"):
            self.assertIn(phrase, METHOD)
        # feedback 8: search outside on gaps without asking; saving never justifies losing quality
        self.assertIn("sin pedir permiso", METHOD)
        self.assertIn("Ahorrar nunca justifica perder calidad", METHOD)
        # feedback 9: the gatekeeper compares against the contract and needs a distinct reviewer
        self.assertIn("El portero es `audit` y `seal`", METHOD)
        self.assertIn("revisor distinto del productor", METHOD)
        # feedback 15: think with the most capable, execute with the cheapest capable, mechanical without model
        self.assertIn("modelo más capaz observado, sin economizar", METHOD)
        self.assertIn("más barato entre\nlos capaces", METHOD)
        self.assertIn("no necesitan modelo", METHOD)
        self.assertIn("dirección y ejecución fueron el mismo modelo", METHOD)
        # feedback 7/10: close order and honest remote state; learning from approvals
        self.assertIn("`seal` (atómico, no requiere feedback) → `tidy`", METHOD)
        self.assertIn("Nunca digas «está en la nube»", METHOD)
        self.assertIn("Aprender es predecir mejor la expectativa del usuario", METHOD)
        self.assertIn("El coste de retomar debe ser una fracción", METHOD)
        self.assertIn("ruta habitual `orient` → `search`", METHOD)
        self.assertIn("son experimentales y no la", METHOD)
        self.assertIn("preferences` con ámbito y encargo", METHOD)

    def test_method_has_no_previous_product_names(self):
        self.assertIsNone(re.search(r"alpha|\bnext\b", METHOD, flags=re.I))

    def test_welcome_script_is_installed_and_skipped_for_recovered_spaces(self):
        from second_brain.setup import WELCOME
        self.assertIn("## Bienvenida", METHOD)
        self.assertIn("BIENVENIDA.md", METHOD)
        for phrase in ("Conocernos mejor", "Ingerir nuevo conocimiento", "Iniciar un encargo", "sb_context onboard", "no\nhagas esta bienvenida"):
            self.assertIn(phrase, WELCOME)
        with tempfile.TemporaryDirectory(prefix="sb-welcome-") as temp:
            root = Path(temp) / "instance"
            setup(root, "both")
            self.assertEqual((root / "BIENVENIDA.md").read_text(encoding="utf-8"), WELCOME)
            self.assertIn("BIENVENIDA.md", (root / ".claude/commands/bienvenida.md").read_text(encoding="utf-8"))

    def test_setup_installs_method_for_both_clients(self):
        with tempfile.TemporaryDirectory(prefix="sb-method-") as temp:
            root = Path(temp) / "instance"
            result = setup(root, "both")
            self.assertEqual(result["configured_clients"], ["codex", "claude"])
            self.assertEqual((root / "METHOD.md").read_text(encoding="utf-8"), METHOD)
            for name in ("AGENTS.md", "CLAUDE.md"):
                self.assertIn("METHOD.md", (root / name).read_text(encoding="utf-8"))
            self.assertIn("second_brain", json.loads((root / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"])


if __name__ == "__main__":
    unittest.main()
