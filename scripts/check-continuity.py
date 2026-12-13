"""Real process restarts and a temporarily unavailable local Git transport.

This is a one-computer integration test, not physical two-Mac acceptance.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from second_brain.api import Brain
from second_brain.store import Store
from second_brain.sync import restore

def call(root, group, operation, data):
    result = subprocess.run([sys.executable, "-m", "second_brain", "--root", str(root), "call", group, operation], input=json.dumps(data), text=True, capture_output=True, cwd=str(SOURCE), check=True)
    return json.loads(result.stdout)

with tempfile.TemporaryDirectory(prefix="sb-continuity-") as temp:
    base = Path(temp)
    remote = base / "data.git"
    subprocess.run(["git", "init", "--bare", str(remote)], capture_output=True, check=True)
    Store.create(base / "a").close()
    a = Brain(base / "a")
    a.onboard("Ana ficticia", "Escritura", "Quiero usarlo para escribir")
    a.sync.configure("git", str(remote), "Datos ficticios de prueba, remoto dedicado")
    assert a.sync.run()["verified"]
    recovered = restore(base / "b", "git", str(remote), "Recuperación de datos ficticios", vault=a.store.vault)
    assert recovered["complete"]
    a.store.close()
    source = call(base / "b", "memory", "capture", {"title": "Cambio decisivo", "author": "Ana ficticia", "role": "user", "scope": ["escritura"], "text": "Ahora prefiero descansar si estoy agotada."})
    assert call(base / "b", "sync", "run", {})["verified"]
    fresh = call(base / "a", "context", "begin", {"query": "decisivo"})
    assert fresh["freshness"]["verified"] and fresh["onboarding"] == "ready"
    assert source["entity"] in [x["entity"] for x in fresh["candidates"]["cards"]]
    version = fresh["version"]
    unavailable = base / "temporarily-unavailable.git"
    remote.rename(unavailable)
    try:
        offline = call(base / "a", "context", "begin", {"query": "decisivo"})
        assert offline["ready"] and not offline["freshness"]["verified"] and offline["freshness"]["status"] == "pending"
        local = call(base / "a", "memory", "capture", {"title": "Avance local", "author": "Ana ficticia", "role": "user", "scope": ["escritura"], "text": "Este avance se conserva aunque el remoto no responde."})
        assert call(base / "a", "sync", "status", {})["pending_events"] > 0
    finally:
        unavailable.rename(remote)
    online = call(base / "a", "context", "begin", {})
    receiver = call(base / "b", "context", "begin", {"query": "avance"})
    assert online["freshness"]["verified"] and receiver["freshness"]["verified"]
    assert local["entity"] in [x["entity"] for x in receiver["candidates"]["cards"]]
    original = call(base / "b", "memory", "original", {"source": local["entity"]})
    assert Path(original["path"]).read_text() == local["payload"]["text"]
    assert receiver["instance"] == fresh["instance"] and receiver["version"] == version
    print(json.dumps({"kind": "real_CLI_processes_with_local_Git_remote", "recovered_identity": True, "freshness_before_context": True, "onboarding_not_repeated": True, "offline_local_progress": True, "offline_marked_pending": True, "local_advance_preserved_after_reconnect": True, "original_bytes_recovered": True, "program_version_unchanged": True, "limits": ["Two directories, one Mac", "No claim of cloud credentials or physical transfer", "Remote unavailability induced by moving the disposable bare repository"]}, ensure_ascii=False, indent=2))
