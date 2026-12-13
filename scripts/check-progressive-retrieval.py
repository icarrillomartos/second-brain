"""Growing synthetic corpus, exact passage, history and original recovery.

Exercises the public API with known answers, not an autonomous semantic agent.
"""
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from second_brain.api import Brain
from second_brain.store import Store

with tempfile.TemporaryDirectory(prefix="sb-progressive-") as temp:
    Store.create(Path(temp) / "instance").close()
    brain = Brain(Path(temp) / "instance")
    try:
        # A decisive clause lies beyond the first tool excerpt.
        prefix = "Antecedente de prueba sin condición decisiva.\n" * 250
        clause = "CLÁUSULA ÁMBAR: si hay agotamiento, descansar antes de escribir."
        original = prefix + clause + "\nFin del original."
        source = brain.memory.capture(title="Reflexión original extensa", author="Ana ficticia", role="user", scope=["escritura"], text=original)
        ref = {"entity": source["entity"], "revision": source["id"], "location": "cláusula final", "access": "excerpt"}
        prior = brain.memory.note(title="Criterio sobre escritura", body="Probar diez minutos antes de parar.", author="Ana ficticia", category="user_position", scope=["escritura"], provenance=[ref], topics=["escritura"])
        current = brain.memory.note(title="Criterio sobre escritura", body="Si hay agotamiento, la cláusula ámbar propone descansar. Consultar la fuente al final.", author="Ana ficticia", category="user_position", scope=["escritura"], provenance=[ref], topics=["escritura"], entity=prior["entity"], expected=prior["id"])
        seed = brain.memory.note(title="Mapa de bloqueo al redactar", body="El bloqueo requiere distinguir cansancio. Sigue la condición del criterio relacionado.", author="assistant", category="synthesis", scope=["escritura"], provenance=[ref], topics=["escritura"], links=[{"entity": current["entity"], "relation": "conditions", "reason": "La condición cambia la propuesta de acción"}])
        measurements = []
        before = 0
        for size in (100, 1000, 3000):
            for i in range(before, size):
                brain.store.put("note/noise-%d" % i, "note", {"title": "Especie ornamental %d" % i, "body": "Riego y jardinería. " * 80, "topics": ["jardinería"], "status": "current"})
            before = size
            started = time.perf_counter()
            cards = brain.memory.search(["bloqueo", "redactar"], budget_chars=1200)
            assert any(c["entity"] == seed["entity"] for c in cards["cards"])
            assert all(c["entity"] != "note/noise-0" for c in cards["cards"])
            links = brain.memory.neighbors(seed["entity"])
            assert current["entity"] in [l["entity"] for l in links["links"]]
            note = brain.memory.read(current["entity"], max_chars=800)
            excerpt = brain.memory.read(source["entity"], offset=len(prefix), max_chars=len(clause))
            old = brain.memory.read(prior["entity"], revision=prior["id"], max_chars=800)
            assert excerpt["text"] == clause and not excerpt["complete"]
            assert old["text"] == prior["payload"]["body"] and old["text"] != note["text"]
            recovered = brain.memory.original(source["entity"])
            assert Path(recovered["path"]).read_bytes() == original.encode()
            measurements.append({"noise_notes": size, "card_chars": cards["chars"], "explicit_read_chars": len(note["text"]) + len(excerpt["text"]) + len(old["text"]), "branches_expanded": 1, "decisive_clause_exact": True, "history_distinct": True, "original_sha256": hashlib.sha256(original.encode()).hexdigest(), "seconds": round(time.perf_counter()-started, 4)})
        print(json.dumps({"kind": "synthetic_api_retrieval_integration", "measurements": measurements, "limits": ["Known query and exact offset, not an LLM discovery benchmark", "Characters are not model tokens", "Lexical retrieval requires agent-supplied variants; no semantic completeness claim"]}, ensure_ascii=False, indent=2))
    finally:
        brain.store.close()
