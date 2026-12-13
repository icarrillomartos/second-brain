"""Scripted contract continuation; not a conversation-quality evaluation."""
import json
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from second_brain.api import Brain
from second_brain.store import BrainError, Store

with tempfile.TemporaryDirectory(prefix="sb-checkpoint-") as temp:
    root = Path(temp) / "instance"
    Store.create(root).close()
    b = Brain(root)
    criteria = [{"id": "complete", "description": "Síntesis incluye la entrevista decisiva, sin inventarla"}]
    j = b.work.create("Síntesis de los materiales de prueba", "Sintetizar evidencia disponible", ["sintesis.md"], criteria, limits=["Ampliación costosa requiere decisión"],
                      context={"memory_refs": [], "memory_empty_reason": "Instancia de prueba sin memoria previa", "gaps": [], "external_refs": []})
    j = b.work.approve(j["entity"], j["id"], "Sí, haz la síntesis", "Acuerdo sintético de prueba")
    original_approval = j["payload"]["approval"]
    contract = j["payload"]["contract_id"]
    j = b.work.artifact(j["entity"], j["id"], "sintesis.md", text="Avance conservado. Falta procesar la entrevista decisiva.")
    prior_hash = j["payload"]["draft"]["sintesis.md"]["content"]["$blob"]
    j = b.work.checkpoint(j["entity"], j["id"], "Encontrada entrevista aún pendiente: procesarla añade coste material. Puede conservarse el avance parcial o procesarla.", "Esperar decisión sobre esa ampliación", status="waiting_input")
    entity = j["entity"]
    b.store.close()
    b = Brain(root)  # interruption/restart before the user's answer
    recovered = b.store.get(entity)
    assert recovered["payload"]["status"] == "waiting_input"
    assert recovered["payload"]["draft"]["sintesis.md"]["content"]["$blob"] == prior_hash
    assert not b.work.audit(entity)["ready"] and not b.store.all("receipt")
    try:
        b.work.seal(entity, recovered["id"], "No se puede dar por completa")
        raise AssertionError("Incomplete work was delivered")
    except BrainError:
        pass
    j = b.work.checkpoint(entity, recovered["id"], 'Decisión de prueba: «Sí, procesa esa entrevista y sigue». Amplía solo el esfuerzo, conserva objetivo y salida.', "Procesar la fuente adicional y terminar")
    assert j["payload"]["contract_id"] == contract and j["payload"]["approval"] == original_approval
    source = b.memory.capture(title="Entrevista sintética", author="Persona ficticia", role="external", scope=["ensayo"], text="La entrevista confirma dos situaciones, sin resolver cuál explica cada caso.")
    ref = {"entity": source["entity"], "revision": source["id"]}
    j = b.work.artifact(entity, j["id"], "sintesis.md", text="La entrevista distingue dos situaciones; no resuelve su explicación.", dependencies=[ref])
    b.work.review(entity, "complete", ["sintesis.md"], True, "La síntesis conserva la distinción y el límite de la entrevista", dependencies=[ref], reviewer={"role": "reviewer", "model": "scripted-test-reviewer"})
    result = b.work.seal(entity, j["id"], "Fuente incorporada; sin nuevas preferencias")
    assert result["receipt"] and b.store.read_blob(prior_hash).startswith(b"Avance conservado")
    assert len([e for e in b.store.history(entity) if e["payload"].get("approval") and e["payload"]["approval"] != original_approval]) == 0
    print(json.dumps({"kind": "scripted_API_checkpoint_integration", "draft_survived_restart": True, "central_missing_source_prevented_delivery": True, "same_job_contract_and_initial_approval": True, "supplemental_decision_in_history": True, "old_draft_bytes_retained": True, "complete_after_missing_source_resolved": True, "limits": ["The script supplies the decision; no autonomous detection or native UX claim", "Agent still decides when a resource change is material"]}, indent=2))
    b.store.close()
