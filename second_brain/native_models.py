"""Optional bounded model steps through an already installed Codex CLI.

No API credentials are copied. The native read-only sandbox stays enabled.
This is a text worker, not a replacement for the host's tool authority.
"""
import json
import os
from .portability import lock_file
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

from .models import usage
from .store import BrainError, atomic, canonical, digest, now, require


class NativeModels:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def discover():
        executable = shutil.which("codex")
        bundled = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex")
        if not executable and bundled.is_file():
            executable = str(bundled)
        cache = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))) / "models_cache.json"
        models, fetched = [], None
        if cache.is_file() and cache.stat().st_size < 8_000_000:
            try:
                data = json.loads(cache.read_text(encoding="utf-8"))
                fetched = data.get("fetched_at")
                models = [{"id": m["slug"], "description": m.get("description"),
                           "efforts": [x["effort"] for x in m.get("supported_reasoning_levels", [])]}
                          for m in data.get("models", []) if m.get("visibility") == "list"]
            except (ValueError, KeyError, TypeError):
                pass
        return {"provider": "codex_native_cli", "executable": executable, "models": models,
                "catalog_fetched_at": fetched, "catalog_basis": "local_client_cache_not_live_quota",
                "credentials_read": False, "backend_identity_certified": False}

    def status(self):
        discovery = self.discover()
        policy = self.store.local("native_model_policy")
        return {**discovery, "enabled": bool(policy),
                "allowed_models": policy["allowed_models"] if policy else [],
                "next": "Sin ejecutor autorizado, conserva las fases lógicas con el modelo del host; no finjas otro modelo."}

    def configure(self, allowed_models, authorization):
        require(isinstance(authorization, str) and authorization.strip(), "Autoriza el uso del cliente Codex y sus modelos para este espacio; no se deduce de una preferencia.")
        available = self.discover()
        require(available["executable"], "Codex CLI no está instalado; utiliza las capacidades reales del host.")
        known = {m["id"] for m in available["models"]}
        require(isinstance(allowed_models, list) and allowed_models and all(m in known for m in allowed_models),
                "Selecciona modelos observados en native_status. Un catálogo no certifica cuota disponible.")
        policy = {"provider": "codex_native_cli", "allowed_models": sorted(set(allowed_models)),
                  "authorization": authorization, "at": now(), "scope": "this_local_instance", "verification": "agent_reported"}
        self.store.local("native_model_policy", policy)
        return {"enabled": True, "allowed_models": policy["allowed_models"], "native_permissions_unchanged": True}

    def run(self, request_id, job, phase, model, prompt, effort="medium", timeout_seconds=180):
        require(isinstance(request_id, str) and 5 <= len(request_id) <= 300, "Identifica el paso; al reintentar usa la misma clave para no gastar dos veces.")
        call_id = "native-" + digest(request_id.encode())
        folder = self.store.root / "model-runs" / call_id
        require(self.store.root in folder.resolve().parents, "El almacén de pasos sale de la instancia.")
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        arguments = {"job": job, "phase": phase, "model": model, "prompt": prompt, "effort": effort, "timeout_seconds": timeout_seconds}
        fingerprint = digest(canonical(arguments))
        with (folder / "run.lock").open("a+b") as lock:
            try:
                lock_file(lock, blocking=False)
            except BlockingIOError:
                return {"status": "running", "call_id": call_id, "next": "Este paso sigue activo; no se ha lanzado otra llamada. Recupera con la misma clave más tarde."}
            intent = folder / "intent.json"
            if intent.exists():
                require(json.loads(intent.read_text(encoding="utf-8"))["arguments_sha256"] == fingerprint, "La clave identifica otro paso de modelo; no se repite ni cambia silenciosamente.")
                report_path = folder / "report.json"
                if report_path.exists():
                    return self._view(json.loads(report_path.read_text(encoding="utf-8")), folder, replayed=True)
                return {"status": "interrupted", "call_id": call_id, "usage": "unknown",
                        "next": "El proceso se interrumpió; no se relanza automáticamente una llamada de coste desconocido. Conserva el avance y decide si usar otra alternativa."}
            # Validate before recording intent: a rejected configuration never
            # consumes a request key or launches a second provider.
            self._validate(job, phase, model, prompt, effort, timeout_seconds)
            atomic(intent, canonical({"arguments_sha256": fingerprint, "at": now()}))
            return self._perform(call_id, folder, **arguments)

    def _validate(self, job, phase, model, prompt, effort, timeout_seconds):
        policy = self.store.local("native_model_policy")
        require(policy and model in policy["allowed_models"], "Este modelo/proveedor no está autorizado en la instancia local. Recupera native_status o usa el host actual.")
        event = self.store.get(job)
        require(event["kind"] == "job" and event["payload"]["status"] == "working" and event["payload"].get("approval"),
                "El paso de modelo necesita un encargo en ejecución autorizada.")
        require(phase in {"direction", "execution", "review"}, "Identifica direction, execution o review.")
        require(isinstance(prompt, str) and 0 < len(prompt) <= 80_000, "Entrega al modelo solo el contexto pertinente, hasta 80000 caracteres por paso.")
        require(type(timeout_seconds) is int and 10 <= timeout_seconds <= 600, "Acota el paso entre 10 y 600 segundos.")
        available = self.discover()
        entry = next((m for m in available["models"] if m["id"] == model), None)
        require(entry and effort in entry["efforts"], "Modelo o esfuerzo no observado en el catálogo local; no se cambia silenciosamente.")
        require(available["executable"], "El ejecutor nativo no está disponible.")
        return event, available

    @staticmethod
    def _execute(command, instructions, trace, errors, timeout_seconds):
        process = subprocess.Popen(command, stdin=subprocess.PIPE, text=True, stdout=trace, stderr=errors, encoding="utf-8",
                                   **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}))
        try:
            process.communicate(instructions, timeout=timeout_seconds)
            return process.returncode
        except subprocess.TimeoutExpired:
            # Only the process group created by this call. Do not leave a child
            # agent running after the owner declares a bounded step timed out.
            if os.name == "nt":
                # Restrict termination to the tree created by this invocation.
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                               capture_output=True, timeout=15, check=False)
                if process.poll() is None:
                    process.kill()
                process.communicate(timeout=5)
            else:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.communicate(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.communicate(timeout=2)
            raise

    def _perform(self, call_id, folder, job, phase, model, prompt, effort, timeout_seconds):
        event, available = self._validate(job, phase, model, prompt, effort, timeout_seconds)
        report = {"call_id": call_id, "job": job, "job_revision_at_start": event["id"], "phase": phase,
                  "model_requested": model, "effort_requested": effort, "model_basis": "native_cli_invocation",
                  "backend_identity_certified": False, "prompt_sha256": digest(prompt.encode()), "at": now()}
        with tempfile.TemporaryDirectory(prefix="sb-model-step-") as workspace:
            result_path = Path(workspace) / "result.md"
            command = [available["executable"], "exec", "--ignore-user-config", "--ephemeral",
                       "--skip-git-repo-check", "--sandbox", "read-only",
                       "--model", model, "-c", "model_reasoning_effort=" + json.dumps(effort),
                       "-C", workspace, "--json", "-o", str(result_path), "-"]
            instructions = ("Realiza únicamente este paso acotado para un agente director. Devuelve un resultado provisional, no una entrega al usuario. "
                            "Trabaja con el contexto adjunto; no publiques, envíes mensajes, instales nada ni cambies archivos del usuario. "
                            "Si falta información, indícalo. No delegues a otro modelo.\n\n" + prompt)
            try:
                with (folder / "trace.jsonl").open("w", encoding="utf-8") as trace, (folder / "stderr.txt").open("w", encoding="utf-8") as errors:
                    returncode = self._execute(command, instructions, trace, errors, timeout_seconds)
                report["exit_code"] = returncode
                require((folder / "trace.jsonl").stat().st_size <= 16_000_000, "La traza del paso excede el límite de lectura; conserva el diagnóstico local.")
                rows = [json.loads(line) for line in (folder / "trace.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
                usage_rows = [row.get("usage") for row in rows if row.get("type") == "turn.completed" and row.get("usage")]
                report["status"] = "completed" if returncode == 0 and result_path.is_file() and any(r.get("type") == "turn.completed" for r in rows) else "failed"
                if report["status"] == "failed":
                    errors_text = " ".join(str(r.get("error", r.get("message", ""))) for r in rows
                                           if r.get("type") in {"error", "turn.failed"}).lower()
                    report["failure_category"] = (
                        "permission" if any(word in errors_text for word in ("permission", "approval", "denied", "sandbox")) else
                        "model_availability" if any(word in errors_text for word in ("model_not_found", "model is not supported", "model not found", "quota", "rate_limit", "usage limit")) else "unknown")
                if report["status"] == "completed":
                    require(result_path.stat().st_size <= 2_000_000, "El resultado necesita revisión local por tamaño.")
                    content = result_path.read_bytes()
                    report["result"] = self.store.put_blob(content)
                    atomic(folder / "result.md", content)
                report["usage_reports"] = len(usage_rows)
                for index, measured in enumerate(usage_rows):
                    usage(self.store, call_id=call_id + ":" + str(index), job=job, phase=phase, model=model,
                          input_tokens=measured.get("input_tokens"), output_tokens=measured.get("output_tokens"),
                          cached_input=measured.get("cached_input_tokens"), reasoning_output=measured.get("reasoning_output_tokens"),
                          basis="reported", provider="codex_native_cli", channel="native_cli")
            except subprocess.TimeoutExpired:
                report.update(status="timed_out", usage_reports=0)
            except (OSError, ValueError, BrainError) as exc:
                report.update(status="failed", error=str(exc)[:500], usage_reports=report.get("usage_reports", 0))
            if not report["usage_reports"]:
                usage(self.store, call_id=call_id + ":unknown", job=job, phase=phase, model=model,
                      basis="unknown", provider="codex_native_cli", channel="native_cli")
        report["job_revision_at_end"] = self.store.get(job)["id"]
        report["parent_changed"] = report["job_revision_at_end"] != report["job_revision_at_start"]
        self.store.put("observation/" + call_id, "observation", report)
        atomic(folder / "report.json", canonical(report))
        return self._view(report, folder)

    def _view(self, report, folder, replayed=False):
        text = (folder / "result.md").read_text(encoding="utf-8") if report["status"] == "completed" else None
        if text is not None:
            require(digest(text.encode()) == report["result"]["$blob"], "El resultado del paso fue modificado; recupera el objeto conservado antes de usarlo.")
        return {"report": report, "replayed": replayed, "text": text[:8000] if text else None, "text_complete": text is not None and len(text) <= 8000,
                "result_path": str(folder / "result.md") if text else None,
                "fallback_eligible": report.get("failure_category") == "model_availability",
                "next": "Fiscaliza el resultado contra el acuerdo; si cambió, recupera su versión. Ante falta de modelo usa una alternativa autorizada. Un rechazo de permisos no autoriza otro ejecutor; detén esa rama. Sin telemetría, consumo desconocido, no cero."}
