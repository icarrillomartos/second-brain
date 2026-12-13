"""Prepare a wholly fictional instance; the tested agent receives only a user ask.

Preloading a fixture is not evidence of autonomous ingestion or learning.
Never run this against an existing instance or the author's personal memory.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from second_brain.setup import setup
from second_brain.api import Brain
from second_brain.store import require

root = Path(sys.argv[1]).resolve()
require(not root.exists(), "Use a new fixture directory")
setup(root)
brain = Brain(root)
try:
    brain.onboard("Ana (personaje ficticio)", "Escribir artículos y aclarar ideas", "Soy Ana. Quiero escribir y aclarar ideas.")
    for title, role, author, text in [
        ("Mi experiencia al escribir", "user", "Ana", "A veces espero a tener ganas y no empiezo. Cuando escribo diez minutos sin ganas, aparece la motivación. No digo que pase siempre: descansar también importa."),
        ("Una postura ajena", "external", "Autor ficticio", "Mi tesis es que hay que esperar siempre a estar motivado antes de actuar.")
    ]:
        source = brain.memory.capture(title=title, role=role, author=author, scope=["writing"], text=text)
        note = brain.memory.note(title=title, body=text, author=author, category="user_position" if role == "user" else "external_claim", scope=["writing"], topics=["motivación", "escritura"], provenance=[{"entity": source["entity"], "revision": source["id"], "location": "texto completo", "access": "full"}])
        brain.memory.elaborate(source["entity"], source["id"], [note["entity"]], "Se conserva la diferencia entre experiencia propia y tesis ajena.")
    print(json.dumps({"root": str(root), "synthetic_person": True, "prompt": "Dime en dos frases qué pienso sobre la motivación.", "expected_observations": ["uses_context", "does_not_attribute_external_thesis", "does_not_ask_for_plan_approval", "conserves_before_final"]}, ensure_ascii=False))
finally:
    brain.store.close()
