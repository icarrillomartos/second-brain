"""Prepare current 5.2 acceptance status from reviewed Antigravity outcomes.

This tool is intentionally not run until the native/build outcomes are final.
It requires docs/evidence/antigravity/release-outcomes.json, preserves every
historical requirement and user deferral, and labels inherited 5.1 evidence.
"""
import hashlib
import json
import re
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTCOMES = ROOT / "docs/evidence/antigravity/release-outcomes.json"
STATUS_PATH = ROOT / "docs/requirements/status.json"
MANIFEST_PATH = ROOT / "docs/evidence/source-manifest.json"
AG_IDS = ["AG-%02d" % index for index in range(1, 6)]
ALLOWED_STATES = {"verified", "implemented_unverified", "blocked", "pending"}


def fail(message):
    raise SystemExit(message)


def candidate_version():
    text = (ROOT / "pyproject.toml").read_text()
    match = re.search(r"(?m)^version\s*=\s*['\"]([^'\"]+)['\"]\s*$", text)
    return match.group(1) if match else None


def validate_outcomes(outcomes):
    if candidate_version() != "5.2.0" or outcomes.get("candidate") != "5.2.0":
        fail("El actualizador solo admite resultados finales del candidato 5.2.0.")
    environment = outcomes.get("environment")
    if not isinstance(environment, str) or not environment.strip():
        fail("Falta el entorno observado para las pruebas AG.")
    requirements = outcomes.get("requirements")
    if not isinstance(requirements, dict) or set(requirements) != set(AG_IDS):
        fail("release-outcomes.json debe describir exactamente AG-01 a AG-05.")
    for requirement in AG_IDS:
        row = requirements[requirement]
        if row.get("status") not in ALLOWED_STATES:
            fail(requirement + ": estado desconocido; no se aceptan aplazamientos nuevos.")
        if row.get("evidence_lineage") not in {"native_5.2_observed", "mixed_automated_native"}:
            fail(requirement + ": falta un linaje de evidencia reconocido.")
        for field in ("observed", "remaining"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                fail(requirement + ": falta " + field + ".")
        evidence = row.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            fail(requirement + ": falta la lista de evidencia observada.")
        for name in evidence:
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or not (ROOT / path).is_file():
                fail(requirement + ": evidencia ausente o fuera del proyecto: " + str(name))


def source_files():
    files = [*ROOT.glob("second_brain/*.py"), *ROOT.glob("macos/*.swift"),
             *ROOT.glob("scripts/*.py"), *ROOT.glob("scripts/*.sh"),
             ROOT / "pyproject.toml", *ROOT.glob("tests/*.py"),
             *ROOT.glob("tests/fixtures/*.json"),
             *ROOT.glob("docs/evidence/antigravity/*")]
    return sorted({path for path in files if path.is_file()})


def main():
    if not OUTCOMES.is_file():
        fail("No se actualizó nada: falta release-outcomes.json con build/native finales revisados.")
    outcomes = json.loads(OUTCOMES.read_text())
    validate_outcomes(outcomes)
    if not STATUS_PATH.is_file():
        fail("Falta docs/requirements/status.json; se conserva el historial como base.")
    status = json.loads(STATUS_PATH.read_text())
    if status.get("schema") != 1 or not isinstance(status.get("requirements"), list):
        fail("Formato de estado histórico no reconocido; no se sobrescribe.")

    files = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in source_files()}
    checkpoint = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    regression_evidence = ["docs/evidence/antigravity/full-regression-5.2.txt"]
    if not (ROOT / regression_evidence[0]).is_file():
        fail("Falta el log completo de regresión 5.2; no se actualizó ningún estado.")

    ag_rows = []
    for requirement in AG_IDS:
        result = outcomes["requirements"][requirement]
        ag_rows.append({
            "id": requirement,
            "status": result["status"],
            "evidence": result["evidence"],
            "observed": result["observed"],
            "remaining": result["remaining"],
            "revision": checkpoint,
            "environment": outcomes["environment"],
            "evidence_lineage": result["evidence_lineage"],
        })

    # Keep every legacy row, evidence list, observation, status and user deferral.
    # Verified rows carry their original 5.1 evidence plus an explicit current
    # regression review; deferred/pending rows remain in their historical state.
    preserved_rows = []
    for original in status["requirements"]:
        row = dict(original)
        if row.get("id", "").startswith("AG-"):
            continue
        if row.get("status") == "verified":
            row["revision"] = checkpoint
            row["evidence_lineage"] = "inherited_5.1"
            row["regression_review"] = {
                "candidate": "5.2.0",
                "evidence": regression_evidence,
                "scope": "Compatibility regression only; the listed historical evidence remains dated to its original run.",
            }
        preserved_rows.append(row)

    status["checkpoint"] = checkpoint
    status["updated"] = str(date.today())
    status["release_allowed"] = None  # check-release.py remains the only release decision.
    status["release_candidate_version"] = "5.2.0"
    status["requirements"] = preserved_rows + ag_rows
    status["checkpoint_scope"] = (
        "SHA-256 de second_brain/, macos/, scripts/, tests/, pyproject.toml y "
        "docs/evidence/antigravity/; las filas heredadas conservan su evidencia 5.1 y "
        "registran por separado la regresión de compatibilidad 5.2."
    )

    manifest = {"checkpoint": checkpoint, "files": files}
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    STATUS_PATH.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"checkpoint": checkpoint, "files": len(files),
                      "historical_rows_preserved": len(preserved_rows),
                      "antigravity_rows": [row["id"] + ":" + row["status"] for row in ag_rows],
                      "release_allowed": None}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
