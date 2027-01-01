"""Fail closed until every approved pre-publication requirement has evidence."""
import json
import sys
import hashlib
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
path = root / "docs/requirements/status.json"
if not path.is_file():
    print(json.dumps({"release_allowed": False, "technical_acceptance_passed": False,
                      "publication_authorized": False,
                      "problems": ["Falta el estado completo de aceptación"]}))
    sys.exit(1)
status = json.loads(path.read_text(encoding="utf-8"))
problems = []
required = {"SB-%02d" % i for i in range(1, 27)} | {"DOC-%02d" % i for i in range(1, 8)}
required |= {"SEM-%02d" % i for i in range(1,6)}
version_match = re.search(r"(?m)^version\s*=\s*['\"](\d+)\.(\d+)\.(\d+)(?:[-+][^'\"]*)?['\"]\s*$",
                         (root / "pyproject.toml").read_text(encoding="utf-8"))
candidate = tuple(int(part) for part in version_match.groups()) if version_match else None
if candidate and candidate >= (5, 2, 0):
    required |= {"AG-%02d" % i for i in range(1, 6)}
if candidate and candidate >= (5, 3, 0):
    required |= {"P53-%02d" % i for i in range(1, 6)}
elif not version_match:
    problems.append("No se pudo determinar la versión candidata en pyproject.toml")
rows = {row["id"]: row for row in status["requirements"]}
deferred = []
# An explicit later user instruction may defer manual acceptance, but never
# silently turn it into evidence. Keep the original rows and the quoted scope.
# Only these quoted human instructions may defer manual acceptance, each for the rows it names.
# status.json must repeat the quote and scope verbatim; anything else is not a deferral.
ACCEPTED_DEFERRALS = [
    {"quote": "Deja esa prueba sin hacer y ya la haré yo",
     "question_scope": "Instalación y continuidad en dos Mac físicos y primer uso con una persona que no conozca el producto",
     "rows": {"SB-02", "SB-25", "DOC-01"}},
    {"quote": "quiero tenerlo todo listo para hacer una simulación de cómo va a ser en realidad",
     "question_scope": "Instalador en un Mac real y limpio, recorrido con una persona, dos Mac físicos y ensayo en vivo de la conducta del agente en Claude Code y Codex",
     "rows": {"SB-02", "SB-05", "SB-25", "SB-26", "DOC-01", "DOC-02"}},
]
manual_deferral_ids = set()
for item in status.get("user_deferrals", []):
    for accepted in ACCEPTED_DEFERRALS:
        if item.get("quote") == accepted["quote"] and item.get("question_scope") == accepted["question_scope"]:
            manual_deferral_ids |= accepted["rows"] & set(item.get("requirements_with_deferred_portion", []))
deferral = bool(manual_deferral_ids)
manifest = json.loads((root / "docs/evidence/source-manifest.json").read_text(encoding="utf-8"))
for name, expected in manifest["files"].items():
    file = root / name
    if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != expected:
        problems.append("La evidencia corresponde a otro contenido: " + name)
for key in sorted(required):
    row = rows.get(key)
    if key == "AG-05" and candidate and candidate >= (5, 3, 0):
        # The retired GUI result is history, never evidence that URL installation
        # passed. Its replacement keeps the same configuration/recovery guarantees.
        historical = (row or {}).get("historical_acceptance") or {}
        current = (row or {}).get("current_acceptance") or {}
        if (historical.get("candidate") != "5.2.0" or historical.get("profile") != "gui_installer_5.2"
                or historical.get("status") != "implemented_unverified"
                or not all(historical.get(field) for field in ("revision", "environment", "observed", "remaining"))
                or not isinstance(historical.get("evidence"), list) or not historical["evidence"]
                or current.get("profile") != "url_agent_mcp_5.3"):
            problems.append("AG-05: falta aceptación vigente URL 5.3 con historial GUI preservado")
            continue
        for evidence in historical["evidence"]:
            if not isinstance(evidence, str) or not (root / evidence).is_file():
                problems.append("AG-05: evidencia histórica GUI ausente " + str(evidence))
        row = current
    if row and row.get("status") == "deferred_to_user" and key in manual_deferral_ids and deferral:
        deferred.append(key)
        continue
    if row is None or row.get("status") != "verified":
        problems.append(key + ": " + (row or {}).get("status", "missing"))
        continue
    if not row.get("evidence") or not row.get("revision") or not row.get("environment"):
        problems.append(key + ": falta revisión, entorno o evidencia")
    if row.get("revision") != status.get("checkpoint"):
        problems.append(key + ": revisión distinta del checkpoint")
    for evidence in row.get("evidence", []):
        if not (root / evidence).is_file():
            problems.append(key + ": evidencia ausente " + evidence)
# Feature gate uses observed benchmark outcomes, not a release-label assertion.
benchmark_path = root / ('docs/evidence/official-release/semantic-5.3.json'
                         if candidate and candidate >= (5, 3, 0) else 'docs/evidence/semantic/minilm.json')
if benchmark_path.is_file():
    benchmark = json.loads(benchmark_path.read_text(encoding="utf-8"))
    summary = {(r['split'],r['type'],r['strategy']):r for r in benchmark['summary']}
    baseline = summary.get(('independent','paraphrase','lexical'),{})
    hybrid = summary.get(('independent','paraphrase','hybrid'),{})
    exact = summary.get(('heldout','exact','hybrid'),{})
    if hybrid.get('recall_at_10',0)-baseline.get('recall_at_10',1) < .15 or exact.get('mrr',0) != 1:
        problems.append('Semantic evaluation acceptance threshold not met')
    for filename,key in [('semantic_cases.json','fixture_sha256'),('semantic_holdout.json','holdout_sha256')]:
        if hashlib.sha256((root/'tests/fixtures'/filename).read_bytes()).hexdigest() != benchmark.get(key):
            problems.append('Semantic fixture changed after evaluation: '+filename)
else:
    problems.append('Missing observed semantic benchmark')
next54_problems = []
next54_passed = None
if candidate and candidate >= (5, 4, 0):
    sys.path.insert(0, str(root))
    from second_brain.release_evidence import check_next54
    status_path = ("docs/requirements/next541-status.json" if candidate == (5, 4, 1)
                   else "docs/requirements/next54-status.json")
    current = check_next54(root, status_path)
    next54_passed = current["passed"]
    next54_problems = current["problems"]
    problems.extend(next54_problems)

if candidate == (5, 4, 0):
    from release_authorization import evaluate_54_publication
    # A user authorization can account for named acceptance conditions only.
    # Source-manifest mismatches remain unconditional integrity failures.
    integrity_prefix = "La evidencia corresponde a otro contenido: "
    integrity_problems = [item for item in problems if item.startswith(integrity_prefix)]
    observed_open_conditions = [item for item in problems if not item.startswith(integrity_prefix)]
    decision = evaluate_54_publication(
        root, "5.4.0", current["runtime_sha256"], observed_open_conditions)
    hard_problems = integrity_problems + decision["problems"]
    release_allowed = bool(decision["authorized"] and not integrity_problems)
    result = {
        "release_allowed": release_allowed,
        "publication_authorized": bool(decision["authorized"]),
        "technical_acceptance_passed": bool(next54_passed and not observed_open_conditions),
        "runtime_sha256": current["runtime_sha256"],
        "deferred_to_user_not_passed": deferred,
        "open_conditions": decision.get("open_conditions", observed_open_conditions),
        "problems": hard_problems if release_allowed else hard_problems + observed_open_conditions,
    }
elif candidate == (5, 4, 1):
    from release_authorization import evaluate_541_publication
    integrity_prefix = "La evidencia corresponde a otro contenido: "
    integrity_problems = [item for item in problems if item.startswith(integrity_prefix)]
    observed_open_conditions = [item for item in problems if not item.startswith(integrity_prefix)]
    decision = evaluate_541_publication(
        root, "5.4.1", current["runtime_sha256"], observed_open_conditions)
    hard_problems = integrity_problems + decision["problems"]
    release_allowed = bool(decision["authorized"] and not integrity_problems)
    result = {
        "release_allowed": release_allowed,
        "publication_authorized": bool(decision["authorized"]),
        "technical_acceptance_passed": False,
        "runtime_sha256": current["runtime_sha256"],
        "deferred_to_user_not_passed": deferred,
        "open_conditions": decision.get("open_conditions", observed_open_conditions),
        "problems": hard_problems if release_allowed else hard_problems + observed_open_conditions,
    }
else:
    result = {
        "release_allowed": not problems,
        "publication_authorized": False,
        "technical_acceptance_passed": not problems,
        "deferred_to_user_not_passed": deferred,
        "problems": problems,
    }
print(json.dumps(result, ensure_ascii=False, indent=2))
sys.exit(0 if result["release_allowed"] else 1)
