"""Explicitly authorized live Codex model-selection test with fictional data.

This makes model calls. It is deliberately not part of the automatic unit suite.
The catalog's cost comparison is a dated credit-rate reference, not a bill.
"""
import json
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from second_brain.api import Brain
from second_brain.models import choose, audit_usage
from second_brain.setup import setup
from second_brain.store import require

root = Path(sys.argv[1]).resolve()
require(not root.exists(), "Use a new synthetic instance")
setup(root)
(root / ".synthetic-acceptance-fixture").write_text("Fictional native model selection test.\n")
brain = Brain(root)
try:
    discovery = brain.native_models.status()
    catalog = [
        {"id": "gpt-6-luna", "available": True, "capabilities": ["small_text_step"], "quality_rank": 1, "cost_per_unit": 2.5,
         "provenance": "https://learn.chatgpt.com/docs/pricing ; standard input credits per million, observed 2026-11-06"},
        {"id": "gpt-6-astra", "available": True, "capabilities": ["small_text_step"], "quality_rank": 2, "cost_per_unit": 250,
         "provenance": "https://learn.chatgpt.com/docs/models ; capability for this small test, not a general benchmark"},
    ]
    observed = {m["id"] for m in discovery["models"]}
    require(all(m["id"] in observed for m in catalog), "Required models are not observed on this host")
    brain.native_models.configure([m["id"] for m in catalog], "User-authorized testing of model allocation with wholly fictional inputs; current product development task")
    job = brain.work.create("Comprueba las unidades ficticias", "Una frase correcta", ["resultado.md"], [{"id": "sum", "description": "6 + 10 = 16, sin datos añadidos"}], mode="quick")
    execution = choose(catalog, "execution", ["small_text_step"])
    first_args = {"request_id": "synthetic-small-execution", "job": job["entity"], "phase": "execution", "model": execution["requested"],
                  "prompt": 'Datos ficticios: Norte tiene 6 unidades pendientes y Sur tiene 10. Devuelve solo JSON con las claves "norte", "sur" y "total", todos enteros. Calcula el total. No necesitas herramientas.', "effort": "medium", "timeout_seconds": 180}
    first = brain.native_models.run(**first_args)
    require(first["report"]["status"] == "completed", "Execution failed; inspect the preserved report")
    require(json.loads(first["text"]) == {"norte": 6, "sur": 10, "total": 16}, "Incorrect execution output")
    retry = brain.native_models.run(**first_args)
    require(retry["replayed"], "Transport retry was not deduplicated")
    review = choose(catalog, "review", ["small_text_step"])
    second = brain.native_models.run(request_id="synthetic-independent-review", job=job["entity"], phase="review", model=review["requested"],
                prompt='Datos originales ficticios: Norte 6; Sur 10. Revisa este JSON contra los datos y la suma, sin añadir información. Devuelve solo JSON con "passed" booleano y "reason" breve. Resultado:\n' + first["text"],
                effort="max", timeout_seconds=180)
    require(second["report"]["status"] == "completed" and json.loads(second["text"])["passed"] is True, "Review failed; inspect preserved results")
    result = brain.work.artifact(job["entity"], job["id"], "resultado.md", text="Norte: 6; Sur: 10. Total: 16 unidades pendientes.")
    brain.work.review(job["entity"], "sum", ["resultado.md"], True, json.loads(second["text"])["reason"],
                      reviewer={"requested": second["report"]["model_requested"], "basis": "native_cli_invocation", "backend_independently_certified": False, "role": "reviewer", "model": second["report"]["model_requested"]})
    sealed = brain.work.seal(job["entity"], result["id"], "Caso sintético sin preferencias transferibles")
    print(json.dumps({"kind": "live_native_model_steps_synthetic_inputs", "selection": {"execution": execution, "review": review},
                      "runs": [first["report"], second["report"]], "execution_result": first["text"], "review_result": second["text"],
                      "retry_replayed": retry["replayed"], "usage": audit_usage(brain.store, job["entity"]),
                      "receipt": sealed["receipt"]["id"], "limits": ["Two text steps, not autonomous provider onboarding", "Catalog availability is not live quota", "No quota exhaustion induced", "No claim of independent backend certification or total subscription bill"]}, ensure_ascii=False, indent=2))
finally:
    brain.store.close()
