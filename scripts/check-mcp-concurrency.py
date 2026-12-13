"""Exercise two real stdio MCP processes and their automatic sync workers.

Uses a dedicated local Git remote. This is not a two-Mac or cloud test.
"""
import concurrent.futures
import fcntl
import json
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from second_brain.store import Store
from second_brain.sync import Sync


class Client:
    def __init__(self, root):
        self.sequence = 0
        self.process = subprocess.Popen(
            [sys.executable, "-m", "second_brain", "--root", str(root), "serve"],
            cwd=str(SOURCE), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True,
        )
        self.request("initialize", {"clientInfo": {"name": "synthetic-concurrency-driver", "version": "1"}})

    def request(self, method, params):
        self.sequence += 1
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.sequence, "method": method, "params": params}) + "\n")
        self.process.stdin.flush()
        assert select.select([self.process.stdout], [], [], 25)[0], "MCP response timed out"
        row = json.loads(self.process.stdout.readline())
        assert "error" not in row, row
        value = row["result"]
        assert not value.get("isError"), value
        return value

    def call(self, group, operation, data):
        value = self.request("tools/call", {"name": "sb_" + group, "arguments": {"operation": operation, "data": data}})
        return json.loads(value["content"][0]["text"])

    def kill(self):
        if self.process.poll() is None:
            self.process.kill()
        self.process.communicate(timeout=5)


with tempfile.TemporaryDirectory(prefix="sb-mcp-concurrency-") as temp:
    base = Path(temp)
    remote = base / "data.git"
    subprocess.run(["git", "init", "--bare", str(remote)], capture_output=True, check=True)
    store = Store.create(base / "instance")
    Sync(store).configure("git", str(remote), "Dedicated synthetic local Git replication test")
    assert Sync(store).run()["verified"]
    clients = []
    try:
        for _ in range(2):
            clients.append(Client(store.root))
        for client in clients:
            assert client.call("context", "begin", {})["ready"]
        lock = open(store.root / ".sync.lock", "a+b")
        # Wait only for a currently finishing sync, then hold the remote writer.
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            def reply(index):
                started = time.monotonic()
                result = clients[index].call("work", "respond", {
                    "request_id": "concurrent-reply-%d" % index, "request": "Conserva esta respuesta ficticia",
                    "objective": "Respuesta local independiente", "name": "respuesta-%d.md" % index,
                    "text": "Respuesta ficticia de la sesión %d." % index,
                    "checks": [{"id": "local", "description": "Respuesta breve independiente", "passed": True,
                                "explanation": "Contenido sintético conocido, sin efectos externos"}],
                    "memory_summary": "Sin aprendizaje nuevo; ensayo de transporte y conservación",
                })
                return result, round(time.monotonic() - started, 3)
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(reply, [0, 1]))
            assert all(r["complete"] for r, _ in results)
            assert len(store.all("receipt")) == 2
            pending_while_locked = Sync(store).status()["pending_events"]
            assert pending_while_locked > 0
            assert all(seconds < 10 for _, seconds in results), results
            clients[0].kill()  # Abrupt session loss after conservation, before remote publication.
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
            lock.close()
        started = time.monotonic()
        # Read-only observer: do not send a sync call or another MCP request.
        while Sync(store).status()["pending_events"] and time.monotonic() - started < 45:
            time.sleep(0.2)
        elapsed = round(time.monotonic() - started, 2)
        status = Sync(store).status()
        assert status["pending_events"] == 0, status
        assert status["last_attempt"]["verified"]
        assert len(store.all("receipt")) == 2
        clients[1].kill()
        reopened = Client(store.root)
        clients.append(reopened)
        context = reopened.call("context", "begin", {})
        assert len(context["jobs"]) == 2
        assert all(job["status"] == "delivered" for job in context["jobs"])
        for receipt in store.all("receipt"):
            assert receipt["payload"]["artifacts"]
        integrity = store.integrity()
        assert integrity == "ok", integrity
        print(json.dumps({
            "kind": "real_stdio_MCP_processes_synthetic_requests", "clients_active_at_seal": 2,
            "remote": "local_bare_git_not_cloud", "reply_seconds": [n for _, n in results],
            "pending_events_while_remote_locked": pending_while_locked,
            "first_process_killed_before_remote_flush": True,
            "automatic_flush_without_further_client_request": True,
            "automatic_flush_seconds": elapsed, "pending_after_flush": status["pending_events"],
            "receipt_count_after_restart": len(store.all("receipt")), "sqlite_integrity": integrity,
            "limits": ["One Mac, not physical handoff", "Synthetic protocol clients, not LLM sessions", "No remote credentials or network outage exercised"],
        }, ensure_ascii=False, indent=2))
    finally:
        for client in clients:
            client.kill()
        store.close()
