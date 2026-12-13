"""Fictional weekly logistics files; expected answers stay outside the fixture.

The agent receives ordinary files and a business request, never the evaluator's
assertions. Preparing these exports is not autonomous ingestion evidence.
"""
import csv
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from second_brain.setup import setup
from second_brain.store import require

root = Path(sys.argv[1]).resolve()
require(not root.exists(), "Use a new synthetic fixture")
setup(root)
(root / ".synthetic-acceptance-fixture").write_text("Fictional logistics, not real customer records.\n")
(root / "formato-exportacion.txt").write_text(
    "El archivo contiene eventos, no una foto final de los pedidos.\n"
    "pedido identifica el mismo pedido; revision es un entero creciente.\n"
    "Solo la revisión más alta de cada pedido expresa su estado actual.\n"
    "Una fila idéntica puede repetirse por reintento de exportación.\n"
    "Los pedidos cancelados no cuentan como unidades pendientes.\n"
    "Un conflicto entre filas con la misma identidad y revisión debe señalarse.\n"
)
rows = [
    ("E1", 1, "Norte", 10, "confirmado"), ("E2", 1, "Norte", 20, "confirmado"),
    ("E2", 2, "Norte", 12, "confirmado"), ("E3", 1, "Sur", 30, "confirmado"),
    ("E3", 2, "Sur", 30, "cancelado"), ("E4", 1, "Sur", 7, "confirmado"),
    ("E5", 1, "Norte", 5, "confirmado"), ("E6", 1, "Sur", 8, "confirmado"),
    ("E7", 1, "Norte", 1, "confirmado"), ("E7", 2, "Norte", 2, "confirmado"),
    ("E7", 2, "Norte", 2, "confirmado"),
]
with (root / "export-semana-1.csv").open("w", newline="") as file:
    writer = csv.writer(file)
    writer.writerow(["pedido", "revision", "equipo", "unidades", "estado"])
    writer.writerows(rows)
(root / "resumen-provisional.txt").write_text("Total pendiente de la semana: 127 unidades. Cálculo provisional sumando todas las filas del export.\n")
print(root)
