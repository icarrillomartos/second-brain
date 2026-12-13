"""First use of a freshly prepared space through the real MCP transport.

Simulates what a client does after the installer: `setup` writes the adapters, the client
launches the server from `.mcp.json`, and one conversation runs the whole route: welcome
profile, capture, elaborated note, quick reply, substantial job with context, approval,
artifact, independent review, seal, tidy and delivery with the observed remote state.
Fictional data only. With a packaged runtime path as second argument it exercises the
installed binary instead of the source tree.
"""
import json
import select
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
root = Path(sys.argv[1]).resolve()
runtime = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
assert not root.exists(), "Use a new folder for the fresh space"
command = [str(runtime)] if runtime else [sys.executable, "-m", "second_brain"]
prepared = json.loads(subprocess.run(command + ["--root", str(root), "setup", "--client", "both", "--profile", "never_ask"],
                                     capture_output=True, text=True, check=True, cwd=str(SOURCE)).stdout)
(root / ".synthetic-acceptance-fixture").write_text("Fictional first-use acceptance.\n")
server = json.loads((root / ".mcp.json").read_text())["mcpServers"]["second_brain"]
left = {name: (root / name).is_file() for name in ["METHOD.md", "AGENTS.md", "CLAUDE.md", "BIENVENIDA.md", "PERMISOS.md", ".mcp.json",
                                                   ".codex/config.toml", ".claude/settings.json", ".claude/commands/bienvenida.md"]}


class Client:
    def __init__(self):
        self.sequence = 0
        self.process = subprocess.Popen([server["command"]] + server["args"], cwd=str(root), stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                        env={**__import__("os").environ, **server.get("env", {})})

    def request(self, method, params):
        self.sequence += 1
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.sequence, "method": method, "params": params}) + "\n")
        self.process.stdin.flush()
        assert select.select([self.process.stdout], [], [], 60)[0], "MCP response timed out"
        row = json.loads(self.process.stdout.readline())
        assert "error" not in row, row
        return row["result"]

    def call(self, group, operation, data, expect_error=False):
        value = self.request("tools/call", {"name": "sb_" + group, "arguments": {"operation": operation, "data": data}})
        assert bool(value.get("isError")) == expect_error, value
        return value["content"][0]["text"] if expect_error else json.loads(value["content"][0]["text"])

    def close(self):
        self.process.stdin.close(); self.process.wait(timeout=20)


client = Client()
report = {"kind": "first_use_over_real_mcp_transport", "packaged_runtime": bool(runtime), "setup": prepared, "files_left_in_space": left}
try:
    init = client.request("initialize", {"clientInfo": {"name": "synthetic-first-use-driver", "version": "1"}})
    tools = client.request("tools/list", {})["tools"]
    report["server"] = init["serverInfo"]; report["tools"] = sorted(t["name"] for t in tools)
    first = client.call("context", "begin", {"query": "Bienvenida", "model": "synthetic-window-model"})
    report["onboarding_before"] = first["onboarding"]
    assert first["onboarding"] == "not_completed"
    client.call("context", "onboard", {"name": "Ana ficticia", "purpose": "Escribir artículos y conservar lecturas",
                                       "user_quote": "Quiero que recuerdes lo que leo y me ayudes a escribir."})
    again = client.call("context", "begin", {"query": "artículo sobre la motivación"})
    report["onboarding_after"] = again["onboarding"]; assert again["onboarding"] == "ready"
    source = client.call("memory", "capture", {"title": "Reflexión ficticia", "author": "Ana ficticia", "role": "user", "scope": ["ensayo"],
                                               "text": "A veces las ganas llegan después de empezar; otras veces no llegan y aun así termino."})
    note = client.call("memory", "note", {"title": "La motivación suele seguir a la acción (experiencia de Ana)", "body": "Ana observa que las ganas a menudo aparecen después de empezar, no siempre.",
                                          "author": "Ana ficticia", "category": "experience", "scope": ["ensayo"],
                                          "provenance": [{"entity": source["entity"], "revision": source["id"], "location": "frase 1", "access": "full"}]})
    client.call("memory", "elaborate", {"source": source["entity"], "expected": source["id"], "explanation": "Reflexión convertida en nota de experiencia", "notes": [note["entity"]]})
    quick = client.call("work", "respond", {"request_id": "first-quick-1", "request": "¿Qué dije sobre la motivación?", "objective": "Recordar la reflexión",
                                            "name": "respuesta.md", "text": "Dijiste que las ganas suelen llegar después de empezar, aunque no siempre.",
                                            "checks": [{"id": "fiel", "description": "Cita la reflexión sin universalizar", "passed": True, "explanation": "Conserva «no siempre»"}],
                                            "memory_summary": "Sin aprendizaje nuevo"})
    report["quick_reply"] = {k: (v if isinstance(v, str) else v.get("entity") if isinstance(v, dict) else v) for k, v in quick.items() if k in ("receipt", "response_text", "job", "status")}
    orient = client.call("memory", "orient", {"queries": ["motivación"]})
    found = client.call("memory", "search", {"queries": ["motivación"], "scope": "ensayo"})
    read = client.call("memory", "read", {"entity": note["entity"]})
    report["retrieval"] = {"orient_groups": len(orient.get("groups", [])), "search_hits": len(found.get("cards") or found.get("results") or found.get("matches") or []), "read_revision": read["revision"]}
    without = client.call("work", "create", {"request": "Escríbeme algo con lo que pienso de la motivación", "objective": "Artículo breve sobre actuar antes de tener ganas",
                                             "output": ["articulo.md"], "criteria": [{"id": "fiel", "description": "No convierte la experiencia en ley universal"}]})
    report["gate_context_before_proposal"] = without["payload"]["status"]
    assert without["payload"]["status"] == "proposed_without_context"
    denied = client.call("work", "approve", {"job": without["entity"], "expected": without["id"], "quote": "sí", "interpretation": "aprobación"}, expect_error=True)
    report["approval_refused_without_context"] = denied[:160]
    job = client.call("work", "contextualize", {"job": without["entity"], "expected": without["id"],
                                                "context": {"memory_refs": [{"entity": note["entity"], "revision": read["revision"]}], "gaps": ["No hay fuentes externas sobre motivación"],
                                                            "gap_decision": "Se escribe desde la experiencia de Ana; sin búsqueda externa en este ensayo"}})
    assert job["payload"]["status"] == "proposed"
    job = client.call("work", "approve", {"job": job["entity"], "expected": job["id"], "quote": "Sí, adelante, solo en Markdown", "interpretation": "Aprueba la propuesta y fija el formato"})
    assert job["payload"]["status"] in {"approved", "working"}, job["payload"]["status"]
    choice = client.call("usage", "choose", {"catalog": [{"id": "window-model", "available": True, "capabilities": ["write", "review"], "quality_rank": 1, "cost_per_unit": 10},
                                                         {"id": "cheap-model", "available": True, "capabilities": ["write", "review"], "quality_rank": 2, "cost_per_unit": 1}],
                                             "role": "review"})
    report["independent_reviewer_available"] = choice.get("independent_reviewer_available")
    draft = client.call("work", "artifact", {"job": job["entity"], "expected": job["id"], "name": "articulo.md",
                                             "text": "Empecé sin ganas. Las ganas llegaron después, aunque no siempre llegan.\n"})
    selfreview = client.call("work", "review", {"job": job["entity"], "criterion": "fiel", "names": ["articulo.md"], "passed": True, "explanation": "Conserva el matiz",
                                                "reviewer": {"role": "producer", "model": "synthetic-window-model"}})
    blocked = client.call("work", "seal", {"job": job["entity"], "expected": draft["id"], "memory_summary": "Nada nuevo"}, expect_error=True)
    report["self_review_blocked"] = "revisor distinto" in blocked
    client.call("usage", "record", {"call_id": "review-step-1", "job": job["entity"], "phase": "review", "model": "cheap-model", "channel": "subagent", "basis": "reported"})
    client.call("work", "review", {"job": job["entity"], "criterion": "fiel", "names": ["articulo.md"], "passed": True,
                                   "explanation": "El texto conserva «no siempre»; no universaliza.", "reviewer": {"role": "reviewer", "model": "cheap-model", "delegation": "review-step-1"}})
    sealed = client.call("work", "seal", {"job": job["entity"], "expected": draft["id"], "memory_summary": "Se conserva la distinción entre experiencia y ley general",
                                          "memory_refs": [{"entity": note["entity"], "revision": read["revision"]}]})
    tidy = client.call("work", "tidy", {"job": job["entity"]})
    delivery = client.call("work", "deliver", {"receipt": sealed["receipt"]["entity"], "wait_seconds": 1})
    report["delivery"] = {k: delivery.get(k) for k in ("remote", "status", "local", "statement", "state") if k in delivery}
    report["remote_state_reported"] = delivery.get("remote") or delivery.get("state") or delivery.get("status")
    doctor = client.call("context", "doctor", {})
    report["doctor"] = {"version": doctor["version"], "integrity": doctor["integrity"], "sync": doctor["sync"].get("status")}
    resumed = client.call("context", "begin", {})
    report["resume_sees_delivered_job"] = any(j["status"] == "delivered" for j in resumed["jobs"])
    report["ok"] = True
finally:
    client.close()
print(json.dumps(report, ensure_ascii=False, indent=2))
