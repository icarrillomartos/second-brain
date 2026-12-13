"""Measures local retrieval mechanics, not model tokens or subjective quality."""
import json
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from second_brain.store import Store
from second_brain.memory import Memory

with tempfile.TemporaryDirectory(prefix="sb-retrieval-") as temp:
    store = Store.create(Path(temp) / "instance")
    memory = Memory(store)
    started = time.perf_counter()
    corpus_chars = 0
    for i in range(2000):
        body = ("Información de jardinería sobre especies ornamentales. " * 20) + str(i)
        if i == 1543:
            body = "La motivación aparece a veces después de actuar. Este apoyo es decisivo para el encargo."
        corpus_chars += len(body)
        store.put("note/fixture-%d" % i, "note", {"title": "Ficha %d" % i, "body": body, "topics": ["motivación" if i == 1543 else "jardinería"], "status": "current"})
    built = time.perf_counter()
    result = memory.search(["motivación", "actuar"], budget_chars=1500)
    mapped = memory.map()
    elapsed = time.perf_counter() - built
    found = any(c["entity"] == "note/fixture-1543" for c in result["cards"])
    assert found and result["chars"] <= 1500
    print(json.dumps({"kind": "synthetic_local_benchmark", "entities": 2000, "corpus_chars": corpus_chars,
                      "returned_card_chars": result["chars"], "decisive_support_found": found, "topics": len(mapped["topics"]),
                      "setup_seconds": round(built-started, 4), "search_and_map_seconds": round(elapsed, 4),
                      "model_tokens_measured": False, "quality_comparison": "not_performed"}, indent=2))
    store.close()
