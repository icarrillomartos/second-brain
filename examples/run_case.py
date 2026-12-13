"""A scripted mechanism demo, explicitly NOT a native-agent evaluation."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from second_brain.store import Store, BrainError
from second_brain.memory import Memory
from second_brain.work import Work


def run(root):
    store = Store.create(root)
    memory, work = Memory(store), Work(store)
    source = memory.capture(title="Reflexión de Ana", author="Ana (persona ficticia)", role="user", scope=["ensayo-personal"],
                            text="A veces empiezo sin ganas y la motivación llega después. No sé si vale para todos.")
    note = memory.note(title="Motivación después de actuar", body="Ana describe una experiencia, sin afirmar una regla universal.", author="Ana (persona ficticia)",
                       category="user_position", scope=["ensayo-personal"], topics=["motivación"],
                       provenance=[{"entity": source["entity"], "revision": source["id"], "location": "frases 1–2", "access": "full"}])
    job = work.create("Hazme algo con lo que pienso de la motivación", "Artículo sobre la experiencia de actuar antes de tener ganas", ["articulo.md"],
                      [{"id": "attribution", "description": "No convertir la experiencia en una ley universal"}], scope=["ensayo-personal"], topics=["motivación"],
                      context={"memory_refs": [{"entity": note["entity"], "revision": note["id"]}], "memory_empty_reason": None, "gaps": [], "external_refs": []})
    job = work.approve(job["entity"], job["id"], "Sí, así; solo en Markdown", "Acepta la propuesta y delimita formato; no autoriza publicación")
    job = work.artifact(job["entity"], job["id"], "articulo.md", text="La motivación siempre aparece después de actuar.")
    work.review(job["entity"], "attribution", ["articulo.md"], False, "La palabra siempre convierte una experiencia en una ley que la fuente no sostiene.", reviewer={"role": "reviewer", "model": "scripted-test-reviewer"})
    rejected = work.audit(job["entity"])
    try:
        work.seal(job["entity"], job["id"], "Sin nuevo aprendizaje")
        raise AssertionError("Un resultado fallido no debe sellarse")
    except BrainError:
        pass
    text = "# Empezar sin ganas\n\nA veces espero a estar motivada para actuar. Pero también me ha pasado lo contrario: comienzo sin ganas y, mientras hago, aparecen. No sé si esto vale para todo el mundo. Es una experiencia que quiero seguir explorando.\n"
    job = work.artifact(job["entity"], job["id"], "articulo.md", text=text)
    work.review(job["entity"], "attribution", ["articulo.md"], True, "Mantiene primera persona, experiencia limitada y falta de universalidad.",
                dependencies=[{"entity": note["entity"], "revision": note["id"]}], reviewer={"role": "reviewer", "model": "scripted-test-reviewer", "kind": "scripted_test_fixture"})
    closed = work.seal(job["entity"], job["id"], "Se conserva la distinción entre una experiencia y una afirmación universal.", [{"entity": note["entity"], "revision": note["id"]}])
    delivery = work.deliver(closed["receipt"]["entity"])
    store.close()
    reopened = Store(root)
    assert reopened.get(job["entity"])["payload"]["acceptance"] == "awaiting_feedback"
    report = {"kind": "scripted_mechanism_demonstration", "model_calls": 0, "original_preserved": True,
              "failed_criterion_prevented_delivery": not rejected["ready"], "receipt": closed["receipt"]["entity"],
              "resumed_without_feedback": True, "delivery": delivery}
    reopened.close()
    return report


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(json.dumps(run(sys.argv[1]), ensure_ascii=False, indent=2))
    else:
        with tempfile.TemporaryDirectory(prefix="sb-example-") as temp:
            print(json.dumps(run(Path(temp) / "instance"), ensure_ascii=False, indent=2))
