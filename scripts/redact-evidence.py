"""Keep migration evidence as counts only: no private note names, no personal paths."""
import json
import sys
from pathlib import Path

KEEP = {"product", "migrator", "dry_run", "originals_mode", "started", "finished", "complete", "source_untouched",
        "summary", "issues_total", "onboarding_profile_created", "writes"}
for name in sys.argv[1:]:
    path = Path(name)
    data = json.loads(path.read_text(encoding="utf-8"))
    out = {k: data[k] for k in KEEP if k in data}
    if "source_counts" in data:
        # Its per-folder breakdown has private names as dictionary keys even
        # though the leaves are counts. Keep only the aggregate totals.
        out["source_counts"] = {k: v for k, v in data["source_counts"].items() if k != "not_migrated"}
    out["from"] = "<bóveda Second Brain 4.3.1 (ruta privada omitida)>"
    out["destination"] = "<espacio 5.0 de ensayo (ruta omitida)>"
    verification = data.get("verification", {})
    out["verification"] = {k: v for k, v in verification.items() if k in {"ok", "missing_count", "counts", "edges", "edges_equal", "links_migrated", "sqlite_integrity"}}
    out["verification"]["texts"] = {"checked": verification.get("texts", {}).get("checked"), "mismatched_count": len(verification.get("texts", {}).get("mismatched", []))}
    originals = verification.get("originals", {})
    out["verification"]["originals"] = {k: (len(v) if isinstance(v, list) else v) for k, v in originals.items()}
    review = data.get("review", {})
    out["review"] = {k: v for k, v in review.items() if isinstance(v, (int, float, dict)) and not isinstance(v, list)}
    out["redaction"] = "Listas de archivos, incidencias y nombres de notas omitidos: la bóveda es privada. Recuentos íntegros."
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(path, "redacted")
