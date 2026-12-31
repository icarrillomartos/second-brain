"""Work contracts and incremental review, without a prescribed reasoning path."""
import json
import re
import shutil
import uuid
import hashlib
import os
import tempfile
from datetime import datetime
from pathlib import Path
from .store import BrainError, atomic, canonical, digest, now, require
from .memory import support_is_current
from .portability import publish_bytes


def contract_id(contract):
    return digest(canonical(contract))


NEEDS_CONTEXT = "Recupera contexto (memoria, lagunas y fuentes externas) antes de proponer"


def scope_list(value, what="scope"):
    """A scope is a list of names; a bare string is one name, never a sequence of letters."""
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    require(isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value), what + " debe ser una lista de ámbitos.")
    return value
NOTE_KINDS = {"progress", "strategy", "discovery", "return"}
REVIEWER_ROLES = {"producer", "reviewer", "auditor"}
DELIVERY_BLOCK_BYTES = 4 * 1024 * 1024


class Work:
    def __init__(self, store):
        self.store = store

    def respond(self, request_id, request, objective, name, text, checks, memory_summary, *, topics=None,
                scope=None, assumptions=None, dependencies=None, memory_refs=None, reviewer=None, mode="quick"):
        """Compact quick path: preserve the same checks/receipt in one call.

        This is only for a small reversible reply. No effects or substantial
        contract are accepted here. A failed check saves a draft, never success.
        A caller-provided turn/request key makes transport retries idempotent.
        """
        require(isinstance(request_id, str) and 5 <= len(request_id) <= 300, "Identifica esta petición con una clave única; reutilízala solo al reintentar la misma llamada.")
        require(mode == "quick", "respond solo admite mode=quick; para un encargo sustancial usa create y conserva su acuerdo.")
        require(checks and all(isinstance(c.get("passed"), bool) and c.get("explanation") for c in checks), "Fiscaliza los criterios antes de conservar una respuesta breve.")
        arguments = {"request": request, "objective": objective, "name": name, "text": text, "checks": checks,
                     "memory_summary": memory_summary, "topics": topics, "scope": scope, "assumptions": assumptions,
                     "dependencies": dependencies, "memory_refs": memory_refs, "reviewer": reviewer}
        fingerprint = digest(canonical(arguments))
        key = "observation/quick-" + digest(request_id.encode())
        with self.store.transaction():
            if self.store.heads(key):
                saved = self.store.get(key)["payload"]
                require(saved["arguments"] == fingerprint, "La clave identifica otra respuesta. Recupera el encargo para corregirlo o usa una clave nueva para otra petición.")
            else:
                criteria = [{"id": c["id"], "description": c["description"]} for c in checks]
                job = self.create(request, objective, [name], criteria, mode="quick", topics=topics, scope=scope, assumptions=assumptions)
                job = self.artifact(job["entity"], job["id"], name, text=text, dependencies=dependencies)
                for check in checks:
                    self.review(job["entity"], check["id"], [name], check["passed"], check["explanation"],
                                reviewer=reviewer or {"role": "producer", "model": "not_observed"})
                audit = self.audit(job["entity"])
                receipt = self.seal(job["entity"], job["id"], memory_summary, memory_refs)["receipt"] if audit["ready"] else None
                saved = {"arguments": fingerprint, "job": job["entity"], "receipt": receipt["entity"] if receipt else None,
                         "complete": receipt is not None, "issues": audit["issues"]}
                self.store.put(key, "observation", saved)
        if saved["complete"]:
            receipt = self.store.get(saved["receipt"])
            preserved = self.store.read_blob(receipt["payload"]["artifacts"][name]["content"]).decode("utf-8")
            return {"complete": True, "job": saved["job"], "response_text": preserved,
                    "display_instruction": "Muestra response_text como respuesta conservada; no lo sustituyas por un resumen nuevo. Puedes añadir la ubicación verificada.",
                    **self.deliver(saved["receipt"])}
        return {**saved, "next": "Corrige el borrador y revisa los criterios fallidos antes de mostrar una entrega."}

    def create(self, request, objective, output, criteria, *, mode="substantial", topics=None, scope=None,
               assumptions=None, limits=None, effects=None, context=None, read_refs=None, cost=None):
        require(mode in {"quick", "substantial"}, "Tipo de encargo desconocido.")
        contract = self._contract(objective, output, criteria, limits or [], effects or [])
        require(mode != "quick" or not effects, "Una consulta rápida no autoriza efectos externos.")
        require(request.strip(), "Conserva la petición original, no solo la interpretación.")
        scope = scope_list(scope)
        declared = [a.get("id") for a in (assumptions or []) if isinstance(a, dict) and a.get("id")]
        require(len(declared) == len(set(declared)), "Hay suposiciones con el mismo id.")
        normalized_context, issues = (None, []) if mode == "quick" else self._assess_context(context, read_refs, cost)
        proposed = mode == "substantial" and not issues
        status = "working" if mode == "quick" else "proposed" if proposed else "proposed_without_context"
        next_action = "Producir y comprobar" if mode == "quick" else "Confirmar la propuesta" if proposed else NEEDS_CONTEXT
        p = {"request": request, "objective": objective, "title": objective, "contract": contract,
             "contract_id": contract_id(contract), "mode": mode, "topics": topics or [], "scope": scope or [],
             "assumptions": self._assumptions(assumptions, scope, []), "status": status,
             "approval": {"kind": "direct_reversible_request", "quote": request, "verification": "agent_reported"} if mode == "quick" else None,
             "draft": {}, "receipts": [], "feedback": [], "next_action": next_action, "acceptance": "not_requested",
             "context": normalized_context, "annotations": [], "amendments": 0}
        if issues:
            p["context_issues"] = issues
        return self.store.put("job/" + str(uuid.uuid4()), "job", p)

    def contextualize(self, job, expected, context, read_refs=None, cost=None):
        e = self.store.get(job); p = dict(e["payload"])
        require(e["id"] == expected, "El encargo cambió; recupera su versión antes de añadir contexto.")
        require(p["status"] in {"proposed_without_context", "proposed"} and p["mode"] == "substantial",
                "Solo un encargo sustancial pendiente de propuesta admite contexto.")
        normalized, issues = self._assess_context(context, read_refs, cost)
        require(not issues, "El contexto no sirve todavía: " + "; ".join(issues))
        p.pop("context_issues", None)
        p.update(status="proposed", context=normalized, next_action="Confirmar la propuesta")
        return self.store.put(job, "job", p, expected)

    def _assess_context(self, context, read_refs, cost):
        if context is None:
            return None, ["No se ha recuperado contexto (memoria, lagunas y fuentes externas) antes de proponer."]
        if not isinstance(context, dict):
            return None, ["El contexto debe ser un objeto."]
        issues = []

        def refs(name):
            value = context.get(name) or []
            if not isinstance(value, list) or not all(isinstance(r, dict) and r.get("entity") and r.get("revision") for r in value):
                issues.append(name + " debe ser una lista de {entity, revision}.")
                return []
            return value
        memory_refs, external_refs = refs("memory_refs"), refs("external_refs")
        gaps = context.get("gaps") or []
        if not isinstance(gaps, list) or not all(isinstance(g, str) and g.strip() for g in gaps):
            issues.append("gaps debe ser una lista de descripciones.")
            gaps = []
        reason, decision = context.get("memory_empty_reason"), context.get("gap_decision")
        if not memory_refs and not (isinstance(reason, str) and reason.strip()):
            issues.append("Sin memory_refs hace falta memory_empty_reason: di por qué la memoria no aporta nada.")
        for ref in memory_refs:
            try:
                self.store.get(ref["entity"], ref["revision"])
            except BrainError:
                issues.append("Referencia de memoria inexistente: " + ref["entity"])
                continue
            if read_refs is not None and (ref["entity"], ref["revision"]) not in {tuple(r) for r in read_refs}:
                issues.append("Referencia no leída en esta sesión con esa revisión: " + ref["entity"])
        for ref in external_refs:
            try:
                event = self.store.get(ref["entity"], ref["revision"])
            except BrainError:
                issues.append("Fuente externa inexistente: " + ref["entity"])
                continue
            if event["kind"] != "source":
                issues.append("La fuente externa debe ser una fuente capturada: " + ref["entity"])
        if gaps and not external_refs and not (isinstance(decision, str) and decision.strip()):
            issues.append("Hay lagunas sin fuentes externas: registra gap_decision (qué se decide con ellas).")
        if issues:
            return None, issues
        normalized = {"memory_refs": memory_refs, "memory_empty_reason": reason if isinstance(reason, str) and reason.strip() else None,
                      "gaps": gaps, "external_refs": external_refs, "gap_decision": decision if isinstance(decision, str) and decision.strip() else None}
        if cost is not None:
            normalized["cost"] = cost
        return normalized, []

    @staticmethod
    def _legacy(assumptions):
        """Assumptions stored before labelling were bare strings; read them as pending labelled ones."""
        result, taken = [], set()
        for item in assumptions or []:
            if isinstance(item, str):
                n = len(result) + 1
                while "a%d" % n in taken:
                    n += 1
                item = {"id": "a%d" % n, "text": item, "scope": [], "status": "pending"}
            result.append(item); taken.add(item["id"])
        return result

    @staticmethod
    def _assumptions(items, scope, existing):
        result = Work._legacy(existing)
        taken = {a["id"] for a in result}
        for item in items or []:
            if isinstance(item, str):
                n = len(result) + 1
                while "a%d" % n in taken:
                    n += 1
                item = {"id": "a%d" % n, "text": item}
            require(isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip(), "Cada suposición necesita texto.")
            n = len(result) + 1
            while "a%d" % n in taken and not item.get("id"):
                n += 1
            ident = item.get("id") or "a%d" % n
            entry = {"id": ident, "text": item["text"], "scope": scope_list(item.get("scope", scope), "assumptions[].scope"), "status": "pending"}
            result = [a for a in result if a["id"] != ident] + [entry]
            taken.add(ident)
        return result

    @staticmethod
    def _mark_assumptions(assumptions, corrected, confirm_rest):
        assumptions = Work._legacy(assumptions)
        corrected = list(corrected or [])
        require(isinstance(corrected, list) and all(isinstance(c, str) for c in corrected), "corrected es una lista de ids de suposiciones.")
        known = {a["id"] for a in assumptions}
        unknown = [c for c in corrected if c not in known]
        require(not unknown, "Suposiciones desconocidas: " + ", ".join(unknown))
        result = []
        for a in assumptions:
            status = "corrected" if a["id"] in corrected or a["status"] == "corrected" else "confirmed" if confirm_rest or a["status"] == "confirmed" else a["status"]
            result.append({**a, "status": status})
        return result

    @staticmethod
    def _contract(objective, output, criteria, limits, effects):
        require(objective.strip() and isinstance(output, list) and output, "Resuelve objetivo y formato de salida antes de producir.")
        require(all(isinstance(x, str) and x.strip() and Path(x).name == x and x not in {".", ".."} for x in output) and len(output) == len(set(output)), "Los entregables deben tener nombres únicos, sin rutas.")
        require(isinstance(criteria, list) and criteria and all(isinstance(x, dict) and x.get("id") and x.get("description") for x in criteria), "Define criterios de salida comprobables.")
        require(len({c["id"] for c in criteria}) == len(criteria), "Hay criterios duplicados.")
        require(all(isinstance(x, str) for x in limits + effects), "Límites y efectos deben ser descripciones.")
        return {"objective": objective, "output": output, "criteria": criteria, "limits": limits, "effects": effects}

    def approve(self, job, expected, quote, interpretation, event=None, corrected=None):
        e = self.store.get(job); p = dict(e["payload"])
        require(p["status"] != "proposed_without_context",
                "El encargo no tiene contexto recuperado: aporta contexto con contextualize antes de pedir la aprobación. " + "; ".join(p.get("context_issues", [])))
        require(p["status"] == "proposed" and quote.strip() and interpretation.strip(), "Hace falta la aprobación humana de la propuesta vigente.")
        require(p["mode"] == "quick" or p.get("context") is not None,
                "El encargo se propuso sin bloque de contexto: aporta contexto con contextualize antes de pedir la aprobación.")
        approval = {"quote": quote, "interpretation": interpretation, "contract_id": p["contract_id"], "at": now()}
        if event is not None:
            approval.update(verification="host_event_bound", origin_assurance="agent_reported_locator",
                            event=self._host_event(event, job))
        else:
            approval.update(verification="agent_reported_not_native_attestation",
                            origin_assurance="agent_reported_no_attestation")
        direct = p.get("amendments", 0) == 0 and not corrected
        p.update(status="working", approval=approval, next_action="Ejecutar dentro del acuerdo",
                 assumptions=self._mark_assumptions(p["assumptions"], corrected, True))
        signal = {"job": job, "kind": "plan_approved_directly" if direct else "plan_approved_after_correction", "quote": quote,
                  "scope": p["scope"], "origin": "user", "observation": "agent_reported", "at": now()}
        return self.store.batch([("signal/" + str(uuid.uuid4()), "signal", signal, None), (job, "job", p, expected)])[1]

    def _host_event(self, event, job):
        require(isinstance(event, dict) and isinstance(event.get("at"), str) and (event.get("id") or event.get("sha256")),
                "El evento del anfitrión necesita at (ISO 8601) y id o sha256.")
        try:
            datetime.fromisoformat(event["at"].replace("Z", "+00:00"))
        except ValueError:
            raise BrainError("El instante del evento del anfitrión debe ser ISO 8601.")
        require(event.get("sha256") is None or re.fullmatch(r"[a-f0-9]{64}", str(event["sha256"])), "sha256 del evento inválido.")
        require(event.get("id") is None or (isinstance(event["id"], str) and event["id"].strip()), "id del evento inválido.")
        for other in self.store.all("job"):
            approval = other["payload"].get("approval") or {}
            bound = approval.get("event") or {}
            if other["entity"] != job and bound and (bound.get("id") == event.get("id") or (event.get("sha256") and bound.get("sha256") == event.get("sha256"))):
                raise BrainError("Ese evento del anfitrión ya respalda otra aprobación: " + other["entity"])
        return {"at": event["at"], "id": event.get("id"), "sha256": event.get("sha256")}

    def amend(self, job, expected, objective, output, criteria, limits, effects, corrected=None, assumptions=None, quote=None):
        e = self.store.get(job); p = dict(e["payload"])
        contract = self._contract(objective, output, criteria, limits, effects)
        old = p["contract"]
        changes = [k for k in contract if contract[k] != old.get(k)]
        marked = self._mark_assumptions(p["assumptions"], corrected, False)
        marked = self._assumptions(assumptions, p["scope"], marked)
        keeps_context = p.get("mode") == "quick" or p.get("context") is not None
        p.update(contract=contract, contract_id=contract_id(contract), objective=objective, assumptions=marked,
                 status="proposed" if keeps_context else "proposed_without_context", approval=None,
                 amendments=p.get("amendments", 0) + 1,
                 next_action="Confirmar solo el cambio de alcance; borradores e historia conservados" if keeps_context else NEEDS_CONTEXT)
        human = isinstance(quote, str) and quote.strip()
        signal = {"job": job, "kind": "plan_corrected", "changes": changes, "quote": quote if human else None, "scope": p["scope"],
                  "origin": "user" if human else "assistant", "observation": "agent_reported", "at": now()}
        return self.store.batch([("signal/" + str(uuid.uuid4()), "signal", signal, None), (job, "job", p, expected)])[1]

    def checkpoint(self, job, expected, summary, next_action, status="working", note_kind="progress", reason=None):
        kind = note_kind
        require(status in {"working", "waiting_input", "cancelled"}, "Estado de avance no permitido.")
        require(kind in NOTE_KINDS, "Tipo de anotación: " + ", ".join(sorted(NOTE_KINDS)) + ".")
        require(kind == "progress" or (isinstance(reason, str) and reason.strip()), "Un cambio de estrategia, hallazgo o retorno necesita su motivo (reason).")
        e = self.store.get(job); p = dict(e["payload"])
        require(p["approval"] is not None and p["status"] not in {"proposed", "proposed_without_context", "delivered"}, "Recupera o acuerda el encargo antes de continuar.")
        p.update(summary=summary, next_action=next_action, status=status,
                 annotations=list(p.get("annotations", [])) + [{"kind": kind, "summary": summary, "reason": reason, "at": now()}])
        return self.store.put(job, "job", p, expected)

    def artifact(self, job, expected, name, *, text=None, path=None, dependencies=None, producer=None):
        e = self.store.get(job); p = dict(e["payload"])
        require(p["status"] == "working" and p["approval"] is not None, "Este encargo no está listo para producir.")
        require(Path(name).name == name and name and name not in {".", ".."}, "Nombre de entrega inválido.")
        require((text is None) != (path is None), "Proporciona texto o archivo del borrador.")
        if path is not None:
            file = Path(path).resolve()
            require(file.is_file(), "Archivo ausente o demasiado grande.")
            blob = self.store.put_blob_file(file)
        else:
            data = text.encode()
            fd, temporary = tempfile.mkstemp(prefix=".artifact-", dir=str(self.store.root))
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                    stream.flush(); os.fsync(stream.fileno())
                blob = self.store.put_blob_file(temporary)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
        deps = dependencies or []
        for dep in deps:
            self.store.get(dep["entity"], dep["revision"])
        require(producer is None or isinstance(producer, dict), "producer es un objeto con el modelo observado.")
        p["draft"] = {**p["draft"], name: {"content": blob, "dependencies": deps, "saved": now(), "producer": producer or {"model": "not_observed"}}}
        return self.store.put(job, "job", p, expected)

    def _binding(self, job_event, names, dependencies):
        p = job_event["payload"]
        require(names and len(names) == len(set(names)), "Una comprobación debe identificar qué entregables comprueba.")
        artifacts = {}
        for name in names:
            require(name in p["draft"], "Falta el entregable que se intenta comprobar: " + name)
            a = p["draft"][name]
            self.store.verify_blob(a["content"])
            artifacts[name] = a["content"]["$blob"]
        for dep in dependencies:
            require(support_is_current(self.store, dep), "El apoyo ha cambiado: " + dep["entity"])
        return {"contract": p["contract_id"], "artifacts": artifacts, "dependencies": dependencies}

    def review(self, job, criterion, names, passed, explanation, *, dependencies=None, reviewer):
        require(isinstance(reviewer, dict) and reviewer.get("role") in REVIEWER_ROLES and isinstance(reviewer.get("model"), str) and reviewer["model"].strip(),
                "Identifica a quien revisa: reviewer={role: producer|reviewer|auditor, model}.")
        e = self.store.get(job); p = e["payload"]
        require(p["status"] == "working", "La revisión requiere un borrador en trabajo.")
        require(criterion in {c["id"] for c in p["contract"]["criteria"]}, "Criterio ajeno al acuerdo.")
        require(isinstance(passed, bool) and explanation.strip(), "La revisión requiere resultado y evidencia explicada.")
        deps = list(dependencies or [])
        for name in names:
            for dep in p["draft"].get(name, {}).get("dependencies", []):
                if dep not in deps:
                    deps.append(dep)
        binding = self._binding(e, names, deps)
        key = "evidence/" + digest((job + "|" + criterion).encode())
        old = self.store.heads(key)
        require(len(old) <= 1, "La comprobación tiene una divergencia pendiente.")
        return self.store.put(key, "evidence", {"job": job, "criterion": criterion, "passed": passed,
             "explanation": explanation, "binding": binding, "reviewer": reviewer,
             "verification": "agent_judgment_with_mechanical_integrity", "at": now()}, old)

    def review_batch(self, job, expected, reviews):
        """Record several per-criterion reviews atomically against one job revision."""
        require(isinstance(reviews, list) and reviews, "Incluye al menos una revisión.")
        event = self.store.get(job)
        require(event["id"] == expected, "El encargo cambió; recupera su versión antes de revisar.")
        criteria = {c["id"] for c in event["payload"]["contract"]["criteria"]}
        ids = [r.get("criterion") for r in reviews if isinstance(r, dict)]
        require(len(ids) == len(reviews) and len(ids) == len(set(ids)) and set(ids) <= criteria,
                "Cada revisión debe identificar un criterio único del acuerdo vigente.")
        # Nested store writes use savepoints; an invalid later review rolls the whole batch back.
        result = []
        with self.store.transaction():
            require(self.store.get(job)["id"] == expected, "El encargo cambió durante la revisión.")
            for r in reviews:
                result.append(self.review(job, r["criterion"], r.get("names"), r.get("passed"),
                    r.get("explanation"), dependencies=r.get("dependencies"), reviewer=r.get("reviewer")))
        return {"job": job, "job_revision": expected, "reviews": result}

    def audit(self, job):
        e = self.store.get(job); p = e["payload"]
        issues = []
        if not p["approval"] or p["status"] != "working":
            issues.append({"kind": "state", "reason": "El encargo no está en ejecución autorizada."})
        for name in p["contract"]["output"]:
            if name not in p["draft"]:
                issues.append({"kind": "missing_artifact", "name": name})
        checks = []
        covered_outputs = set()
        for criterion in p["contract"]["criteria"]:
            key = "evidence/" + digest((job + "|" + criterion["id"]).encode())
            try:
                evidence = self.store.get(key)
                b = evidence["payload"]["binding"]
                actual = self._binding(e, list(b["artifacts"]), b["dependencies"])
                valid = actual == b and evidence["payload"]["passed"] is True
                if valid:
                    covered_outputs.update(b["artifacts"])
                if not valid:
                    issues.append({"kind": "criterion", "id": criterion["id"], "reason": "Comprobación fallida u obsoleta."})
                checks.append({"entity": key, "revision": evidence["id"], "valid": valid})
            except BrainError as exc:
                issues.append({"kind": "criterion", "id": criterion["id"], "reason": str(exc)})
        uncovered = sorted(set(p["contract"]["output"]) - covered_outputs)
        if uncovered:
            issues.append({"kind": "unreviewed_outputs", "names": uncovered,
                           "reason": "Cada archivo de la entrega vigente debe aparecer en una revisión aprobada."})
        # Even artifacts outside the criterion subset must still have present bytes.
        # Retired drafts remain in job history but are not part of this delivery
        # and cannot block closing the current agreement.
        for name in p["contract"]["output"]:
            if name not in p["draft"]:
                continue
            a = p["draft"][name]
            if self.store.is_pending(a["content"]["$blob"]):
                issues.append({"kind": "pending_object", "name": name, "blob": a["content"]["$blob"],
                               "reason": "El original de este borrador aún no ha llegado por la carpeta compartida."})
                continue
            try:
                self.store.verify_blob(a["content"])
                for dep in a["dependencies"]:
                    require(support_is_current(self.store, dep), "Apoyo del artefacto cambiado: " + dep["entity"])
            except BrainError as exc:
                issues.append({"kind": "integrity", "reason": str(exc)})
        return {"ready": not issues, "issues": issues, "checks": checks, "job_revision": e["id"]}

    def seal(self, job, expected, memory_summary, memory_refs=None, independent_reviewer_available=None, declaration=None):
        """Audit and persistence share one SQLite write transaction (no TOCTOU)."""
        require(memory_summary.strip(), "Registra qué se aprendió o por qué no hay nada útil que añadir.")
        with self.store.transaction():
            e = self.store.get(job)
            require(e["id"] == expected, "El encargo cambió; recupera su versión antes de cerrar.")
            audit = self.audit(job)
            require(audit["ready"], "La entrega no cumple todavía: " + str(audit["issues"]))
            refs = memory_refs or []
            for ref in refs:
                require(support_is_current(self.store, ref), "Memoria de cierre obsoleta: " + ref["entity"])
            p = dict(e["payload"])
            reviewers, any_same, same_model = [], False, False
            for criterion in p["contract"]["criteria"]:
                evidence = self.store.get("evidence/" + digest((job + "|" + criterion["id"]).encode()))["payload"]
                reviewer = evidence.get("reviewer") or {"model": "not_observed"}
                producers = [p["draft"][n].get("producer", {"model": "not_observed"}) for n in evidence["binding"]["artifacts"] if n in p["draft"]]
                # Independence needs a different session (a registered delegated step) or, when the
                # producer's model was observed, a different model. A self-declared session proves nothing:
                # Brain only sets reviewer.session from delegation evidence.
                def distinct(pr):
                    other_session = bool(reviewer.get("session")) and reviewer.get("session") != pr.get("session")
                    other_model = pr.get("model") not in (None, "not_observed") and reviewer.get("model") != pr.get("model")
                    return other_session or other_model
                same = reviewer.get("role") == "producer" or not producers or not all(distinct(pr) for pr in producers)
                require(not (same and independent_reviewer_available is True),
                        "El portero exige un revisor distinto del productor para: " + criterion["id"])
                any_same = any_same or same
                # Identity and model are separate facts: a delegated step can run the same model.
                same_model = same_model or any(pr.get("model") in (None, "not_observed") or pr.get("model") == reviewer.get("model") for pr in producers)
                reviewers.append({"criterion": criterion["id"], "role": reviewer.get("role"), "model": reviewer.get("model"), "session": reviewer.get("session")})
            review = {"independent_reviewer_available": independent_reviewer_available, "same_identity_review": any_same,
                      "same_model_review": same_model, "reviewers": reviewers,
                      "direction_and_execution_same_model": (declaration or {}).get("direction_and_execution_same_model"),
                      "plan_declaration": declaration}
            receipt_entity = "receipt/" + str(uuid.uuid4())
            current_artifacts = {name: p["draft"][name] for name in p["contract"]["output"]}
            receipt = {"job": job, "job_revision": expected, "contract": p["contract"], "contract_id": p["contract_id"],
                       "artifacts": current_artifacts, "checks": audit["checks"], "memory": {"summary": memory_summary, "refs": refs},
                       "review": review, "closed_at": now(), "acceptance": "awaiting_feedback"}
            # Use the same primitive as batch without a nested transaction.
            writes = [(receipt_entity, "receipt", receipt, []),
                      (job, "job", {**p, "status": "delivered", "acceptance": "awaiting_feedback",
                       "receipts": p["receipts"] + [receipt_entity], "next_action": "Feedback opcional; versión conservada"}, [expected])]
            saved = []
            for entity, kind, payload, parents in writes:
                doc = {"schema": 1, "instance": self.store.config["instance"], "entity": entity, "kind": kind,
                       "parents": parents, "at": now(), "device": self.store.config["device"], "payload": payload}
                event_id = digest(canonical(doc))
                self.store._insert(event_id, doc, local=True)
                saved.append({"id": event_id, **doc})
        return {"receipt": saved[0], "job": saved[1], "local": "verified", "remote": "pending" if self.store.config["sync"]["enabled"] else "disabled"}

    def deliver(self, receipt):
        return self._deliver(receipt, force_vault=False)

    def _deliver(self, receipt, *, force_vault):
        e = self.store.get(receipt)
        require(e["kind"] == "receipt", "La entrega necesita un recibo conservado.")
        artifacts = []
        manifest_files = []
        configured = self.store.config.get("delivery_root")
        vault_policy = force_vault or self.store.config.get("delivery_policy") == "vault"
        delivery_root = (Path(configured).expanduser().resolve() if configured else self.store.vault / "entregas") if vault_policy else self.store.root / "deliveries"
        delivery_root.mkdir(parents=True, exist_ok=True)
        require((delivery_root == self.store.vault or self.store.vault in delivery_root.parents) if vault_policy else self.store.root in delivery_root.parents,
                "La carpeta de entrega debe permanecer dentro del almacén de recursos.")
        job_slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", e["payload"]["job"]).strip("-")[:100] or "encargo"
        folder = (delivery_root / job_slug / e["id"]) if vault_policy else (delivery_root / e["id"])
        require(delivery_root in folder.resolve().parents, "La entrega apunta fuera del almacén.")
        folder.mkdir(parents=True, exist_ok=True)
        for name, artifact in e["payload"]["artifacts"].items():
            require(not self.store.is_pending(artifact["content"]["$blob"]),
                    "El entregable " + name + " aún no ha llegado a este equipo: su original está pendiente en la carpeta compartida.")
            source = self.store.verify_blob(artifact["content"])
            require(Path(name).name == name and name not in {".", ".."}, "Nombre de entrega no válido.")
            # A readable projection has the real filename/extension, while the
            # immutable blob remains authoritative. Never overwrite user edits.
            path = folder / name
            require(folder in path.resolve().parents, "La entrega apunta fuera de su carpeta.")
            blocks = []
            with source.open("rb") as stream:
                while True:
                    block = stream.read(DELIVERY_BLOCK_BYTES)
                    if not block:
                        break
                    blocks.append(hashlib.sha256(block).hexdigest())
            materialized = self.store.materialize_blob(artifact["content"], path)
            entry = {"name": name, "path": str(path), "sha256": artifact["content"]["$blob"], "bytes": materialized["bytes"],
                     "block_bytes": DELIVERY_BLOCK_BYTES, "block_sha256": blocks}
            artifacts.append(entry); manifest_files.append({k: entry[k] for k in ("name", "sha256", "bytes", "block_bytes", "block_sha256")})
        # Metadata lives beside the approved output directory so the formerly
        # valid output name "manifest.json" remains available to the job.
        manifest_path = folder.parent / (e["id"] + ".manifest.json")
        manifest = {"schema": 1, "receipt": e["id"], "job": e["payload"]["job"],
                    "contract_id": e["payload"]["contract_id"], "files": manifest_files}
        encoded_manifest = canonical(manifest)
        if manifest_path.exists():
            require(manifest_path.read_bytes() == encoded_manifest,
                    "El manifiesto de entrega fue editado; se conserva sin sobrescribir: " + str(manifest_path))
        else:
            # Atomic no-clobber publication keeps a crash before rename from
            # leaving a partial manifest that would obstruct every later retry.
            try:
                publish_bytes(manifest_path, encoded_manifest)
            except FileExistsError:
                require(manifest_path.read_bytes() == encoded_manifest,
                        "El manifiesto de entrega fue editado; se conserva sin sobrescribir: " + str(manifest_path))
        last = self.store.local("last_sync") or {}
        enabled = bool(self.store.config.get("sync", {}).get("enabled"))
        # The remote state is what was observed for THIS delivery: its receipt and job events must be
        # acknowledged by the remote and its originals present. Never "cloud", never inferred.
        job_head = self.store.heads(e["payload"]["job"])
        ids = [e["id"]] + job_head
        rows = self.store.db.execute("SELECT event, acknowledged FROM outbox WHERE event IN (%s)" % ",".join("?" * len(ids)), ids).fetchall()
        acknowledged = all(r[1] for r in rows) and len(rows) == len(ids)
        objects_pending = [a["sha256"] for a in artifacts if self.store.is_pending(a["sha256"])]
        # Git event acknowledgement and local Dropbox-folder presence do not
        # prove provider confirmation for these exact delivery resources.
        state = "local_only" if not enabled else "pending"
        return {"receipt": receipt, "manifest": str(manifest_path), "artifacts": artifacts, "acceptance": "no_inference_from_silence",
                "remote": {"state": state, "last_sync": last or None, "events_acknowledged": acknowledged, "objects_pending": objects_pending, "statement": {
                    "local_only": "Entrega guardada en este equipo; sin continuidad configurada.",
                    "pending": "Entrega guardada en este equipo; la publicación remota sigue pendiente y se reintenta sola.",
                    "verified": "Entrega guardada y verificada en el destino configurado; una carpeta de Dropbox no prueba su subida a la nube."}[state]}}

    def close(self, job, expected, memory_summary, memory_refs=None, *, idempotency_key,
              independent_reviewer_available=None, declaration=None, wait_seconds=0):
        """Durable resumable close: seal once, materialize, then clean only this job."""
        require(isinstance(idempotency_key, str) and idempotency_key.strip(), "close requiere una clave estable de reintento.")
        args = {"job": job, "expected": expected, "memory_summary": memory_summary, "memory_refs": memory_refs or [],
                "independent_reviewer_available": independent_reviewer_available, "declaration": declaration}
        fingerprint = digest(canonical(args))
        marker = "observation/close-" + digest((job + "|" + idempotency_key).encode())
        with self.store.transaction():
            heads = self.store.heads(marker)
            if heads:
                saved = self.store.get(marker)["payload"]
                require(saved["arguments"] == fingerprint, "La clave de cierre ya identifica otros argumentos.")
            else:
                self.store.put(marker, "observation", {"arguments": fingerprint, "job": job, "receipt": None, "phase": "started"})
                saved = self.store.get(marker)["payload"]
        receipt_id = saved.get("receipt")
        if not receipt_id:
            job_event = self.store.get(job)
            # Recover a seal committed immediately before a process interruption.
            prior = [r for r in self.store.all("receipt") if r["payload"].get("job") == job and
                     r["payload"].get("job_revision") == expected and r["payload"].get("contract_id") == job_event["payload"].get("contract_id")]
            if prior:
                receipt_id = prior[-1]["entity"]
                prior_payload = prior[-1]["payload"]
                require(prior_payload.get("memory", {}).get("summary") == memory_summary and
                        prior_payload.get("memory", {}).get("refs", []) == (memory_refs or []) and
                        prior_payload.get("review", {}).get("independent_reviewer_available") == independent_reviewer_available and
                        prior_payload.get("review", {}).get("plan_declaration") == declaration,
                        "Hay un sello previo con argumentos distintos; no se reutiliza como cierre actual.")
            else:
                sealed = self.seal(job, expected, memory_summary, memory_refs,
                    independent_reviewer_available=independent_reviewer_available, declaration=declaration)
                receipt_id = sealed["receipt"]["entity"]
            current = self.store.get(marker)
            self.store.put(marker, "observation", {**current["payload"], "receipt": receipt_id, "phase": "sealed"}, current["id"])
        delivery = self._deliver(receipt_id, force_vault=True)
        current = self.store.get(marker)
        if current["payload"].get("phase") != "complete":
            self.tidy(job)
            self.store.put(marker, "observation", {**current["payload"], "phase": "complete"}, current["id"])
        return {"complete": True, "receipt": receipt_id, "delivery": delivery, "cleanup": "complete", "wait_seconds": wait_seconds}

    def scratch(self, job):
        """A disposable folder for this job's temporaries, inside the instance; tidy removes it."""
        self.store.get(job)
        folder = self.store.root / "scratch" / digest(job.encode())[:16]
        require(self.store.root in folder.resolve().parents, "La carpeta temporal sale de la instancia.")
        folder.mkdir(parents=True, exist_ok=True)
        return {"job": job, "path": str(folder), "note": "Temporales de este encargo; tidy los elimina al cerrar. Los eventos nunca se borran."}

    def tidy(self, job):
        """Close-out cleanup: temporaries and model-step traces of this job. Events and originals stay."""
        e = self.store.get(job)
        require(e["payload"]["status"] == "delivered", "Limpia después de sellar y antes de reabrir: un encargo en revisión conserva sus temporales.")
        removed = []
        folder = self.store.root / "scratch" / digest(job.encode())[:16]
        if folder.is_dir() and not folder.is_symlink() and self.store.root in folder.resolve().parents:
            shutil.rmtree(folder); removed.append(str(folder))
        runs = self.store.root / "model-runs"
        if runs.is_dir():
            for run in runs.iterdir():
                report = run / "report.json"
                if run.is_symlink() or self.store.root not in run.resolve().parents or not report.is_file():
                    continue
                try:
                    if json.loads(report.read_text(encoding="utf-8")).get("job") != job:
                        continue
                except ValueError:
                    continue
                for name in ("trace.jsonl", "stderr.txt"):
                    path = run / name
                    if path.is_file() and not path.is_symlink():
                        path.unlink(); removed.append(str(path))
        events = self.store.db.execute("SELECT count(*) FROM events").fetchone()[0]
        return {"job": job, "removed": removed, "events_kept": events, "originals_kept": True}

    def feedback(self, job, expected, quote, kind="revise", corrected=None):
        require(kind in {"revise", "accept", "reject"} and quote.strip(), "Indica feedback humano real.")
        e = self.store.get(job); p = dict(e["payload"])
        require(p["receipts"], "No hay entrega previa sobre la que registrar feedback.")
        key = "feedback/" + str(uuid.uuid4())
        if corrected:
            p["assumptions"] = self._mark_assumptions(p["assumptions"], corrected, False)
        p.update(feedback=p["feedback"] + [key], status="working" if kind in {"revise", "reject"} else p["status"],
                 acceptance="accepted" if kind == "accept" else kind, next_action="Corregir dentro del acuerdo" if kind != "accept" else "Trabajo aceptado")
        return self.store.batch([(key, "feedback", {"job": job, "receipt": p["receipts"][-1], "quote": quote, "kind": kind,
                "origin": "user", "observation": "agent_reported", "at": now()}, None), (job, "job", p, expected)])

    def effect_allowed(self, job, effect):
        e = self.store.get(job); p = e["payload"]
        return {"allowed": bool(p["approval"] and p["status"] == "working" and effect in p["contract"]["effects"]),
                "effect": effect, "basis": "explicit_contract_only", "host_permissions_still_apply": True}
