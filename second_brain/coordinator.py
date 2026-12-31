"""One durable sync coordinator per instance, independent of client processes.

Clients use request()/status(); the service owns scheduling and remote work. Requests
are persisted before acknowledgement so a service restart cannot forget a handoff.
"""
import argparse
import getpass
import html
import json
import os
import random
import sys
import threading
import time
import uuid
import subprocess
from pathlib import Path

from .portability import lock_file
from .store import BrainError, Store, atomic, canonical, now
from .sync import Sync, write_once
from .store import blob_ids

NORMAL_BATCH_SECONDS = 30
MAX_ATTEMPT_SECONDS = 120
REMOTE_POLL_SECONDS = 300
DELIVERY_WAIT_SECONDS = 5
HANDOFF_WAIT_SECONDS = 30
OWNER_LOCK_STARTUP_SECONDS = 0.25
MAX_BATCH_EVENTS = 200
BACKOFF_BASE_SECONDS = 2
BACKOFF_MAX_SECONDS = 300
_PROCESS_LOCKS = {}
_PROCESS_LOCKS_GUARD = threading.Lock()


def _process_lock(root):
    """Share the in-process mutation lock across coordinator objects for one root."""
    key = str(Path(root).resolve())
    with _PROCESS_LOCKS_GUARD:
        return _PROCESS_LOCKS.setdefault(key, threading.RLock())


def _service_identity(root):
    return __import__("hashlib").sha256(str(Path(root).resolve()).encode()).hexdigest()[:12]


def _service_python_code(root):
    package_root = Path(__file__).absolute().parent.parent
    return "import sys;sys.path.insert(0," + repr(str(package_root)) + ");from second_brain.coordinator import main;main(['--root'," + repr(str(root)) + "])"


def _contains_root_argument(command, root):
    # The command embeds repr(root); Windows separators are escaped in that repr.
    return repr(str(root)) in command


def _owned_task(xml_text, python, root):
    try:
        import xml.etree.ElementTree as ET
        node = ET.fromstring(xml_text)
    except Exception:
        return False
    commands = [x.text or "" for x in node.iter() if x.tag.endswith("Command")]
    args = [x.text or "" for x in node.iter() if x.tag.endswith("Arguments")]
    return python in commands and any("second_brain.coordinator" in arg and _contains_root_argument(arg, root) for arg in args)


def _schtasks(*args):
    result = subprocess.run(["schtasks", *args], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if result.returncode:
        raise OSError("Task Scheduler no pudo completar la operación: " + result.stderr[-1000:])
    return result.stdout


def install_service(root, platform=None, python=None, activate=False):
    """Prepare a per-user service definition; activation is opt-in and reversible."""
    root = Path(root).resolve()
    platform = platform or sys.platform
    # Keep a venv's executable symlink. Resolving it may escape the venv and lose
    # its installed package dependencies (and the product itself).
    python = os.path.abspath(os.path.expanduser(str(python or sys.executable)))
    identity = _service_identity(root)
    command = _service_python_code(root)
    if platform == "darwin":
        import plistlib
        folder = Path.home() / "Library" / "LaunchAgents"
        folder.mkdir(parents=True, exist_ok=True)
        label = "com.secondbrain.sync." + identity
        destination = folder / (label + ".plist")
        definition = {"Label": label, "ProgramArguments": [python, "-c", command],
                      "RunAtLoad": True, "KeepAlive": True,
                      "StandardOutPath": str(root / "sync-service.log"),
                      "StandardErrorPath": str(root / "sync-service-error.log")}
        if destination.exists():
            try:
                previous = plistlib.loads(destination.read_bytes())
            except Exception as exc:
                raise OSError("La definición LaunchAgent existente no es legible; no se ha sobrescrito.") from exc
            previous_args = previous.get("ProgramArguments", [])
            if previous.get("Label") != label or python not in previous_args or not _contains_root_argument(" ".join(previous_args), root):
                raise OSError("La ruta LaunchAgent ya existe pero no pertenece a esta instancia.")
        atomic(destination, plistlib.dumps(definition, fmt=plistlib.FMT_XML, sort_keys=True))
        result = {"platform": "darwin", "prepared": True, "enabled": False,
                  "definition": str(destination), "label": label}
        if activate:
            domain = "gui/" + str(os.getuid())
            subprocess.run(["launchctl", "bootout", domain, str(destination)], capture_output=True, text=True, timeout=15)
            for command in (["bootstrap", domain, str(destination)], ["enable", domain + "/" + label],
                            ["kickstart", "-k", domain + "/" + label]):
                completed = subprocess.run(["launchctl", *command], capture_output=True, text=True, timeout=15)
                if completed.returncode:
                    raise OSError("launchd no pudo activar el coordinador: " + completed.stderr[-1000:])
            result["enabled"] = True
        return result
    if platform in {"win32", "cygwin"}:
        name = "SecondBrainSync-" + identity
        definition_path = root / ".sync-service-task.xml"
        user = html.escape((os.environ.get("USERDOMAIN", "") + "\\" + getpass.getuser()).lstrip("\\"))
        arguments = "-c \"" + command + "\""
        xml = f'''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Second Brain sync for {html.escape(str(root))}</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled></LogonTrigger></Triggers>
  <Principals><Principal id="User"><UserId>{user}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><StartWhenAvailable>true</StartWhenAvailable>
    <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure><ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
  </Settings><Actions Context="User"><Exec><Command>{html.escape(python)}</Command>
    <Arguments>{html.escape(arguments)}</Arguments>
    <WorkingDirectory>{html.escape(str(root))}</WorkingDirectory></Exec></Actions>
</Task>'''
        existing = subprocess.run(["schtasks", "/Query", "/TN", name, "/XML"], capture_output=True, text=True, encoding="utf-8", timeout=30)
        if existing.returncode == 0 and not _owned_task(existing.stdout, python, root):
            raise OSError("La tarea Scheduler ya existe y no pertenece a esta instancia; no se ha reemplazado.")
        if definition_path.exists():
            try:
                previous_text = definition_path.read_text(encoding="utf-16")
            except (OSError, UnicodeError) as exc:
                raise OSError("El XML Task Scheduler existente no es legible; no se ha sobrescrito.") from exc
            if not _owned_task(previous_text, python, root):
                raise OSError("El XML Task Scheduler local no pertenece a esta instancia; no se ha sobrescrito.")
        atomic(definition_path, xml.encode("utf-16"))
        result = {"platform": "windows", "prepared": True, "enabled": False,
                  "task_name": name, "definition": str(definition_path), "program": python}
        if activate:
            _schtasks("/Create", "/TN", name, "/XML", str(definition_path), "/F")
            _schtasks("/Run", "/TN", name)
            result["enabled"] = True
        return result
    raise ValueError("La instalación del servicio está descrita para macOS y Windows.")


def uninstall_service(root, platform=None, python=None):
    """Remove only a service definition that matches the exact local instance."""
    root = Path(root).resolve()
    platform = platform or sys.platform
    python = os.path.abspath(os.path.expanduser(str(python or sys.executable)))
    identity = _service_identity(root)
    if platform == "darwin":
        import plistlib
        label = "com.secondbrain.sync." + identity
        destination = Path.home() / "Library" / "LaunchAgents" / (label + ".plist")
        if not destination.exists():
            return {"removed": False, "platform": "darwin"}
        previous = plistlib.loads(destination.read_bytes())
        previous_args = previous.get("ProgramArguments", [])
        if previous.get("Label") != label or python not in previous_args or not _contains_root_argument(" ".join(previous_args), root):
            raise OSError("LaunchAgent existente no coincide con esta instancia; no se ha eliminado.")
        domain = "gui/" + str(os.getuid())
        subprocess.run(["launchctl", "bootout", domain, str(destination)], capture_output=True, text=True, timeout=15)
        destination.unlink()
        return {"removed": True, "platform": "darwin", "definition": str(destination)}
    if platform in {"win32", "cygwin"}:
        name = "SecondBrainSync-" + identity
        existing = subprocess.run(["schtasks", "/Query", "/TN", name, "/XML"], capture_output=True, text=True, encoding="utf-8", timeout=30)
        if not existing.returncode and not _owned_task(existing.stdout, python, root):
            raise OSError("La tarea Scheduler no coincide con esta instancia; no se ha eliminado.")
        removed = False
        if not existing.returncode:
            _schtasks("/End", "/TN", name)
            _schtasks("/Delete", "/TN", name, "/F")
            removed = True
        definition = root / ".sync-service-task.xml"
        if definition.exists():
            if not _owned_task(definition.read_text(encoding="utf-16"), python, root):
                raise OSError("El XML local no coincide con esta instancia; no se ha eliminado.")
            definition.unlink()
            removed = True
        return {"removed": removed, "platform": "windows", "task_name": name}
    raise ValueError("La instalación del servicio está descrita para macOS y Windows.")


def _read(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"schema": 1, "requests": []}
    except (OSError, UnicodeError, ValueError) as exc:
        raise BrainError("No se pudo leer el estado del coordinador; no se ha modificado.",
                         code="coordinator_state_unreadable", next_operation="sync.status") from exc
    requests = value.get("requests", []) if isinstance(value, dict) else None
    if (not isinstance(value, dict) or value.get("schema", 1) != 1 or
            not isinstance(requests, list) or not all(isinstance(item, dict) for item in requests)):
        raise BrainError("El estado del coordinador no tiene un formato compatible; no se ha modificado.",
                         code="coordinator_state_invalid", next_operation="sync.status")
    return value


def status_snapshot(root):
    """Return coordinator control state without creating files or doing network I/O."""
    root = Path(root).resolve()
    path = root / ".sync-coordinator.json"
    if not path.is_file():
        return {"service": _observed_service(root)}
    lock_path = root / ".sync-coordinator.lock"
    if not lock_path.is_file():
        return {"service": "missing_lock", "status_error": "Falta el lock de estado; no se ha creado ni reparado desde una consulta."}
    mutex = _process_lock(root)
    if not mutex.acquire(timeout=0.05):
        return {"service": "busy", "status_error": "El coordinador está ocupado; vuelve a consultar."}
    try:
        with open(lock_path, "r+b") as state_lock:
            deadline = time.monotonic() + 0.05
            while True:
                try:
                    lock_file(state_lock, blocking=False)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        return {"service": "busy", "status_error": "El coordinador está ocupado; vuelve a consultar."}
                    time.sleep(.005)
            state = _read(path)
    finally:
        mutex.release()
    active = next((r for r in reversed(state.get("requests", []))
                   if r.get("status") in {"queued", "running"}), None)
    service = _observed_service(root)
    return {"service": service, "active_request": active,
            "last_request": state.get("last_request"), "blocked": state.get("blocked"),
            "active_attempt": state.get("active_attempt"),
            "last_attempt": state.get("last_attempt"), "last_error": state.get("last_error")}


def _observed_service(root):
    owner_path = Path(root) / ".sync-coordinator-owner.lock"
    if not owner_path.exists():
        return "stopped"
    try:
        with open(owner_path, "r+b") as lock:
            try:
                lock_file(lock, blocking=False)
                return "stopped"
            except BlockingIOError:
                return "running"
    except OSError:
        return "unknown"


class SyncCoordinator:
    """Durable request queue and a single worker thread for one local instance."""
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.state_path = self.root / ".sync-coordinator.json"
        self.lock_path = self.root / ".sync-coordinator.lock"
        self.wake = threading.Event()
        self.stop_event = threading.Event()
        self.thread = None
        self._owner_lock = None
        self._mutex = _process_lock(self.root)
        self.failure = None

    def _mutate(self, fn):
        # A client request never waits on the service for more than 50 ms.
        if not self._mutex.acquire(timeout=0.05):
            raise TimeoutError("Coordinador ocupado; el evento local sigue en la outbox.")
        try:
            with open(self.lock_path, "a+b") as lock:
                deadline = time.monotonic() + 0.05
                while True:
                    try:
                        lock_file(lock, blocking=False)
                        break
                    except BlockingIOError:
                        if time.monotonic() >= deadline:
                            raise TimeoutError("Coordinador ocupado; el evento local sigue en la outbox.")
                        time.sleep(.005)
                # This read is already protected by both process and file locks.
                state = _read(self.state_path)
                state.setdefault("schema", 1)
                state.setdefault("requests", [])
                result = fn(state)
                atomic(self.state_path, canonical(state))
                return result
        finally:
            self._mutex.release()

    def _read_state(self, timeout=0.05):
        """Read the replaceable JSON while holding the same cross-process lock as writers.

        Python's normal Windows file handles do not grant delete sharing, so a
        concurrent unlocked reader can make MoveFileExW fail during replacement.
        """
        deadline = time.monotonic() + max(0.0, float(timeout))
        if not self._mutex.acquire(timeout=max(0.0, deadline - time.monotonic())):
            raise TimeoutError("Coordinador ocupado; vuelve a consultar sync.status.")
        try:
            if time.monotonic() >= deadline:
                raise TimeoutError("Coordinador ocupado; vuelve a consultar sync.status.")
            with open(self.lock_path, "a+b") as lock:
                while True:
                    try:
                        lock_file(lock, blocking=False)
                        break
                    except BlockingIOError:
                        if time.monotonic() >= deadline:
                            raise TimeoutError("Coordinador ocupado; vuelve a consultar sync.status.")
                        time.sleep(.005)
                return _read(self.state_path)
        finally:
            self._mutex.release()

    def request(self, reason="changes", priority=False, request_id=None, retry_blocked=False):
        """Durably enqueue an attempt and return immediately; never performs network I/O."""
        require_reason = isinstance(reason, str) and reason.strip() and len(reason) <= 120
        if not require_reason:
            raise ValueError("Indica un motivo breve para solicitar sincronización.")
        supplied_request_id = request_id is not None
        request_id = str(request_id or uuid.uuid4())
        def add(state):
            same = next((r for r in state["requests"] if r.get("id") == request_id), None)
            if same:
                if reason not in same.get("reasons", [same.get("reason")]):
                    raise BrainError("El identificador ya corresponde a otra solicitud; utiliza uno nuevo para este corte.",
                                     code="conflict", field="request_id")
                if same.get("status") == "complete":
                    return same["id"]
                if state.get("blocked") and not retry_blocked:
                    return None
                if retry_blocked:
                    state.pop("blocked", None)
                    if same.get("status") in {"failed", "blocked"}:
                        same.update(status="queued", not_before=time.time(), updated=now())
                return same["id"]
            if state.get("blocked") and not retry_blocked:
                return None
            if retry_blocked:
                state.pop("blocked", None)
            active = next((r for r in state["requests"] if r.get("status") in {"queued", "running"}
                           and r.get("priority") == bool(priority)), None)
            if active:
                reasons = active.setdefault("reasons", [])
                if reason not in reasons and len(reasons) < 20:
                    reasons.append(reason)
                return active["id"]
            state["requests"].append({"id": request_id, "reason": reason, "reasons": [reason],
                                      "priority": bool(priority), "status": "queued", "created": now(),
                                      "not_before": time.time() if priority else time.time() + NORMAL_BATCH_SECONDS})
            state["requests"] = [r for r in state["requests"] if r.get("status") in {"queued", "running"}][-100:] + \
                                 [r for r in state["requests"] if r.get("status") not in {"queued", "running"}][-50:]
            return request_id
        try:
            actual = self._mutate(add)
        except TimeoutError as exc:
            return {"request_id": request_id if supplied_request_id else None,
                    "queued": False, "priority": bool(priority), "code": "coordinator_busy",
                    "reason": str(exc)}
        self.wake.set()
        return {"request_id": actual, "queued": actual is not None, "priority": bool(priority),
                **({"blocked": True, "reason": "La sincronización espera un reintento explícito tras corregir el error."} if actual is None else {})}

    def status(self):
        control = status_snapshot(self.root)
        store = Store(self.root, readonly=True)
        try:
            sync = Sync(store).status()
        finally:
            store.close()
        return {**control, "sync": sync}

    def _service_state(self):
        try:
            lock = open(self.root / ".sync-coordinator-owner.lock", "a+b")
        except OSError:
            return "unknown"
        try:
            try:
                lock_file(lock, blocking=False)
                return "stopped"
            except BlockingIOError:
                return "running"
        finally:
            lock.close()

    def wait(self, request_id, timeout=DELIVERY_WAIT_SECONDS):
        """Bounded client wait; service continues if this caller times out."""
        deadline = time.monotonic() + min(max(float(timeout), 0), HANDOFF_WAIT_SECONDS)
        last_item = None
        observed = False
        last_read_busy = False
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                state = self._read_state(timeout=remaining)
            except TimeoutError:
                last_read_busy = True
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(0.05, remaining))
                continue
            item = next((r for r in state.get("requests", []) if r.get("id") == request_id), None)
            last_read_busy = False
            if item is None or item.get("status") in {"complete", "failed", "blocked"}:
                return item
            last_item = item
            observed = True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            # A request leaves the shared worker wake event set. Client polling
            # must not consume that signal or spin while starving the writer.
            time.sleep(min(0.1, remaining))
        if observed:
            return {**last_item, "wait_expired": True}
        return {"id": request_id, "status": "unknown", "wait_expired": True,
                "observation": "busy" if last_read_busy else "not_observed"}

    def prepare_handoff(self, request_id=None):
        """Seal an immutable local event cut and resource hash manifest, then prioritize it.

        Local presence is recorded honestly; provider arrival remains unverified until a
        provider adapter supplies proof. No uploader is started by this operation.
        """
        store = Store(self.root)
        try:
            store.db.execute("BEGIN")
            instance = store.config["instance"]
            ids, refs = [], set()
            for event_id, document in store.db.execute("SELECT id,document FROM events ORDER BY rowid"):
                event = json.loads(document)
                payload = event.get("payload", {})
                # The durable manifest-reference observation is not part of the
                # user event cut; excluding it keeps retries on the same cut.
                if (event.get("kind") == "observation"
                        and payload.get("type") == "sync_handoff"
                        and event.get("entity") == "handoff:" + str(payload.get("manifest_sha256"))):
                    continue
                ids.append(event_id)
                refs.update(blob_ids(payload))
            store.db.execute("COMMIT")
        except BaseException:
            if store.db.in_transaction:
                store.db.execute("ROLLBACK")
            raise
        finally:
            store.close()
        manifest = {"schema": 1, "instance": instance,
                    "event_cut": ids, "event_count": len(ids),
                    "resources": [{"sha256": value, "local_state": "not_checked",
                                   "provider_state": "unverified"} for value in sorted(refs)],
                    "provider_state": "unverified"}
        manifest["manifest_sha256"] = __import__("hashlib").sha256(canonical(manifest)).hexdigest()
        folder = self.root / "handoffs"
        folder.mkdir(exist_ok=True)
        path = folder / (manifest["manifest_sha256"] + ".json")
        manifest_bytes = canonical(manifest)
        write_once(path, manifest_bytes)
        store = Store(self.root)
        try:
            manifest_ref = store.put_blob_file(path)
            handoff_entity = "handoff:" + manifest["manifest_sha256"]
            with store.transaction():
                existing = store.heads(handoff_entity)
                if not existing:
                    store.put(handoff_entity, "observation", {"type": "sync_handoff",
                                "manifest": manifest_ref, "manifest_sha256": manifest["manifest_sha256"],
                                "event_count": len(ids)})
        finally:
            store.close()
        request = self.request("handoff:" + manifest["manifest_sha256"][:12], priority=True,
                               request_id=request_id or "handoff-" + manifest["manifest_sha256"], retry_blocked=True)
        return {"manifest": str(path), "manifest_sha256": manifest["manifest_sha256"],
                "manifest_ref": manifest_ref, "events": len(ids), "resources": len(refs),
                "provider_state": "unverified", "request": request}

    def start(self):
        if self.thread and self.thread.is_alive():
            return {"started": False, "already_running": True}
        self.stop_event.clear()
        self.failure = None
        self.thread = threading.Thread(target=self._serve, daemon=True, name="second-brain-sync-coordinator")
        self.thread.start()
        return {"started": True}

    def _serve(self):
        try:
            self._serve_loop()
        except BaseException as exc:
            # The native service entry point re-raises this after the worker exits,
            # so a terminal state-file error cannot look like a clean service stop.
            self.failure = exc

    def _serve_loop(self):
        # Ownership is process-wide. A second service exits instead of making a shadow worker.
        owner = open(self.root / ".sync-coordinator-owner.lock", "a+b")
        try:
            owner_deadline = time.monotonic() + OWNER_LOCK_STARTUP_SECONDS
            while True:
                try:
                    lock_file(owner, blocking=False)
                    break
                except BlockingIOError:
                    remaining = owner_deadline - time.monotonic()
                    if self.stop_event.is_set() or remaining <= 0:
                        return
                    self.stop_event.wait(min(0.005, remaining))
            self._owner_lock = owner
            while not self.stop_event.is_set():
                try:
                    self._recover_requests()
                    break
                except TimeoutError:
                    self.wake.wait(0.05)
            last_remote_poll = time.monotonic()
            batch_due_at = None
            next_attempt = 0.0
            failures = 0
            while not self.stop_event.is_set():
                store = None
                pending = False
                queued = None
                try:
                    store = Store(self.root)
                    pending = store.db.execute("SELECT 1 FROM outbox WHERE acknowledged IS NULL LIMIT 1").fetchone() is not None
                    state = self._read_state()
                    queued = (next((r for r in state.get("requests", []) if r.get("status") == "queued" and r.get("priority")), None)
                              or next((r for r in state.get("requests", []) if r.get("status") == "queued"), None))
                    blocked = state.get("blocked")
                    priority = bool(queued and queued.get("priority"))
                    now_mono = time.monotonic()
                    if pending and batch_due_at is None:
                        batch_due_at = now_mono + NORMAL_BATCH_SECONDS
                    elif not pending:
                        batch_due_at = None
                    due = not blocked and ((queued and (priority or (time.time() >= queued.get("not_before", 0) and now_mono >= next_attempt))) or (pending and batch_due_at is not None and now_mono >= batch_due_at and now_mono >= next_attempt))
                    if due:
                        request_id = queued.get("id") if queued else None
                        attempt_id = self._begin_attempt(request_id, "request" if request_id else "outbox")
                        try:
                            result = Sync(store).run(batch_limit=MAX_BATCH_EVENTS)
                        except BaseException as exc:
                            self._finish_attempt(attempt_id, request_id, "outcome_unknown",
                                                 {"status": "outcome_unknown", "error": str(exc)[:1000]},
                                                 request_status="blocked",
                                                 blocked_error="outcome_unknown: la operación remota terminó sin resultado durable.")
                            raise
                        last_remote_poll = time.monotonic()
                        batch_due_at = time.monotonic() + NORMAL_BATCH_SECONDS if store.db.execute("SELECT 1 FROM outbox WHERE acknowledged IS NULL LIMIT 1").fetchone() else None
                        inbound_complete = result.get("inbound_complete", True)
                        remaining_outbound = store.db.execute("SELECT 1 FROM outbox WHERE acknowledged IS NULL LIMIT 1").fetchone() is not None
                        if not result.get("error") and result.get("events_verified") and (not inbound_complete or remaining_outbound):
                            last_remote_poll -= REMOTE_POLL_SECONDS
                            self._finish_attempt(attempt_id, request_id, "partial", result,
                                                 request_status="queued")
                        elif result.get("status") in {"pending", "worker_active"} or bool(result.get("error")):
                            failures += 1
                            delay = min(BACKOFF_MAX_SECONDS, BACKOFF_BASE_SECONDS * (2 ** min(failures - 1, 8)))
                            next_attempt = time.monotonic() + delay * random.uniform(0.75, 1.25)
                            is_blocked = self._nonretryable(result.get("error", ""))
                            state_result = "blocked" if is_blocked else "failed"
                            self._finish_attempt(attempt_id, request_id,
                                                 "blocked" if is_blocked else "retryable_error", result,
                                                 request_status="blocked" if is_blocked else "failed",
                                                 blocked_error=result.get("error", "Error de autenticación/integridad.") if is_blocked else None)
                        else:
                            failures = 0
                            next_attempt = 0.0
                            self._finish_attempt(attempt_id, request_id, "complete", result,
                                                 request_status="complete")
                except (BrainError, OSError, ValueError) as exc:
                    if isinstance(exc, BrainError) and exc.code == "coordinator_transition_unpersisted":
                        raise
                    failures += 1
                    next_attempt = time.monotonic() + min(BACKOFF_MAX_SECONDS, 2 ** min(failures, 8)) * random.uniform(.75, 1.25)
                    self._record_error(str(exc))
                finally:
                    if store:
                        store.close()
                try:
                    poll_state = self._read_state()
                except TimeoutError:
                    poll_state = {"blocked": True}
                if time.monotonic() - last_remote_poll >= REMOTE_POLL_SECONDS and not pending and not queued and not poll_state.get("blocked"):
                    poll_store = None
                    try:
                        poll_store = Store(self.root)
                        attempt_id = self._begin_attempt(None, "poll")
                        try:
                            poll_result = Sync(poll_store).run(batch_limit=MAX_BATCH_EVENTS)
                        except BaseException as exc:
                            self._finish_attempt(attempt_id, None, "outcome_unknown",
                                                 {"status": "outcome_unknown", "error": str(exc)[:1000]},
                                                 blocked_error="outcome_unknown: la consulta remota terminó sin resultado durable.")
                            raise
                    except (BrainError, OSError, ValueError) as exc:
                        if isinstance(exc, BrainError) and exc.code == "coordinator_transition_unpersisted":
                            raise
                        poll_result = None
                    finally:
                        if poll_store:
                            poll_store.close()
                        last_remote_poll = time.monotonic()
                    if poll_result:
                        blocked_error = poll_result.get("error") if self._nonretryable(poll_result.get("error", "")) else None
                        if blocked_error:
                            outcome = "blocked"
                        elif (not poll_result.get("error") and poll_result.get("events_verified")
                              and not poll_result.get("inbound_complete", True)):
                            outcome = "partial"
                        elif poll_result.get("error") or poll_result.get("status") in {"pending", "worker_active"}:
                            outcome = "retryable_error"
                        else:
                            outcome = "complete"
                        self._finish_attempt(attempt_id, None, outcome, poll_result,
                                             blocked_error=blocked_error)
                self._heartbeat()
                self.wake.wait(1.0)
                self.wake.clear()
        finally:
            self._owner_lock = None
            owner.close()

    @staticmethod
    def _nonretryable(error):
        text = (error or "").lower()
        return any(word in text for word in ("credencial", "auth", "permission denied", "integridad", "alterado", "conflicto", "pertenece a otra instancia"))

    def _set_request(self, request_id, status, result=None):
        def update(state):
            for item in state["requests"]:
                if item.get("id") == request_id:
                    item["status"] = status
                    item["updated"] = now()
                    if result is not None:
                        item["result"] = result
                    state["last_request"] = item
                    break
        self._mutate(update)
        self.wake.set()

    def _persist_request(self, request_id, status, result=None):
        """Keep retrying a worker-owned transition after brief state-lock contention."""
        while not self.stop_event.is_set():
            try:
                self._set_request(request_id, status, result)
                return True
            except TimeoutError:
                self.stop_event.wait(0.05)
            except (BrainError, OSError, ValueError) as exc:
                raise BrainError("No se pudo conservar una transición del coordinador; no se repetirá la operación remota.",
                                 code="coordinator_transition_unpersisted", next_operation="sync.status") from exc
        return False

    def _persist_blocked_request(self, request_id, result, error):
        """Persist the global stop and request result in the same durable update."""
        def update(state):
            state["blocked"] = {"error": error[:1000], "at": now(), "automatic_retry": False}
            if request_id:
                for item in state.get("requests", []):
                    if item.get("id") == request_id:
                        item.update(status="blocked", updated=now(), result=result)
                        state["last_request"] = item
                        break
        while not self.stop_event.is_set():
            try:
                self._mutate(update)
                self.wake.set()
                return True
            except TimeoutError:
                self.stop_event.wait(0.05)
            except (BrainError, OSError, ValueError) as exc:
                raise BrainError("No se pudo conservar el bloqueo del coordinador; no se repetirá la operación remota.",
                                 code="coordinator_transition_unpersisted", next_operation="sync.status") from exc
        return False

    def _recover_requests(self):
        def recover(state):
            active = state.get("active_attempt")
            running = [item for item in state.get("requests", []) if item.get("status") == "running"]
            if active or running:
                request_id = active.get("request_id") if isinstance(active, dict) else None
                record = {"id": active.get("id") if isinstance(active, dict) else str(uuid.uuid4()),
                          "kind": active.get("kind", "legacy_request") if isinstance(active, dict) else "legacy_request",
                          "request_id": request_id, "outcome": "outcome_unknown", "recovered": now()}
                history = state.setdefault("attempt_history", [])
                history.append(record)
                state["attempt_history"] = history[-50:]
                state["last_attempt"] = record
                state.pop("active_attempt", None)
                state["blocked"] = {"error": "outcome_unknown: el servicio se interrumpió antes de guardar el resultado remoto.",
                                     "at": now(), "automatic_retry": False, "outcome": "outcome_unknown",
                                     "next_operation": "sync.run"}
            for item in running:
                item.update(status="blocked", recovered=now(), result={"status": "outcome_unknown"})
                state["last_request"] = item
        self._mutate(recover)

    def _heartbeat(self):
        def update(state):
            state["heartbeat"] = {"at": now(), "pid": os.getpid()}
        try:
            self._mutate(update)
        except TimeoutError:
            pass

    def _record_error(self, error):
        try:
            self._mutate(lambda state: state.update(last_error={"error": error[:1000], "at": now()}))
        except TimeoutError:
            pass

    def _set_blocked(self, error):
        self._mutate(lambda state: state.update(blocked={"error": error[:1000], "at": now(), "automatic_retry": False}))

    def _begin_attempt(self, request_id, kind):
        attempt = {"id": str(uuid.uuid4()), "kind": kind, "request_id": request_id,
                   "started": now()}
        def update(state):
            if state.get("blocked"):
                raise BrainError("La sincronización está bloqueada y requiere reintento explícito.", code="sync_blocked")
            if state.get("active_attempt"):
                raise BrainError("Hay un intento remoto sin resolver; consulta sync.status.", code="outcome_unknown")
            if request_id:
                item = next((r for r in state.get("requests", []) if r.get("id") == request_id), None)
                if item is None or item.get("status") != "queued":
                    raise BrainError("La solicitud ya no está en cola.", code="coordinator_request_changed")
                item.update(status="running", updated=now())
            state["active_attempt"] = attempt
        self._mutate(update)
        return attempt["id"]

    def _finish_attempt(self, attempt_id, request_id, outcome, result, request_status=None,
                        blocked_error=None):
        def update(state):
            active = state.get("active_attempt")
            if not isinstance(active, dict) or active.get("id") != attempt_id:
                raise BrainError("Cambió el intento remoto antes de guardar su resultado.",
                                 code="coordinator_transition_unpersisted")
            record = {"id": attempt_id, "kind": active.get("kind"),
                      "request_id": request_id, "outcome": outcome, "finished": now()}
            if result.get("error"):
                record["error"] = str(result["error"])[:1000]
            history = state.setdefault("attempt_history", [])
            history.append(record)
            state["attempt_history"] = history[-50:]
            state["last_attempt"] = record
            state.pop("active_attempt", None)
            if blocked_error:
                state["blocked"] = {"error": str(blocked_error)[:1000], "at": now(),
                                     "automatic_retry": False, "outcome": outcome,
                                     "next_operation": "sync.run"}
            if request_id:
                item = next((r for r in state.get("requests", []) if r.get("id") == request_id), None)
                if item:
                    item.update(status=request_status or outcome, updated=now(), result=result)
                    if request_status == "queued":
                        item["not_before"] = time.time()
                    state["last_request"] = item
        while not self.stop_event.is_set():
            try:
                self._mutate(update)
                self.wake.set()
                return
            except TimeoutError:
                self.stop_event.wait(0.05)
            except (BrainError, OSError, ValueError) as exc:
                raise BrainError("No se pudo conservar el resultado remoto; el siguiente arranque marcará outcome_unknown.",
                                 code="coordinator_transition_unpersisted", next_operation="sync.status") from exc
        raise BrainError("El servicio se detuvo antes de guardar el resultado; consulta outcome_unknown.",
                         code="coordinator_transition_unpersisted", next_operation="sync.status")

    def close(self, timeout=5):
        self.stop_event.set()
        self.wake.set()
        if self.thread:
            self.thread.join(timeout=min(max(timeout, 0), MAX_ATTEMPT_SECONDS))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Second Brain background sync service")
    parser.add_argument("--root", required=True, help="Local instance directory")
    args = parser.parse_args(argv)
    serve(args.root)


def request(root, reason="changes", priority=False):
    return SyncCoordinator(root).request(reason, priority)


def status(root):
    return SyncCoordinator(root).status()


def serve(root):
    coordinator = SyncCoordinator(root)
    coordinator.start()
    try:
        while coordinator.thread and coordinator.thread.is_alive():
            time.sleep(1)
    except KeyboardInterrupt:
        coordinator.close()
        return
    if coordinator.failure is not None:
        raise coordinator.failure


if __name__ == "__main__":
    main()
