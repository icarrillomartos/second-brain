"""Shared write-time payload validation for conflict resolution.

Imported events are intentionally not revalidated here: this module is used by
new writes, so older retained history can remain readable and reconcilable.
"""
from pathlib import Path

from .store import BrainError, require
from .quality import validate_literal_quote_body, validate_support_quotes


NOTE_CATEGORIES = {"user_position", "external_claim", "quote", "synthesis", "hypothesis", "experience", "question"}
NOTE_STATUSES = {"current", "superseded", "archived", "needs_review"}
PREFERENCE_STATUSES = {"active", "candidate", "retired"}
CAPABILITY_STATUSES = {"candidate", "available", "retired"}
JOB_STATUSES = {"proposed", "proposed_without_context", "working", "waiting_input", "cancelled", "delivered"}
RECEIPT_ACCEPTANCE = {"awaiting_feedback", "accepted", "revise", "reject"}


def _text(payload, key, required=True):
    value = payload.get(key)
    require((not required and value is None) or (isinstance(value, str) and (not required or value.strip())),
            "Payload inválido: " + key + " debe ser texto" + (" no vacío." if required else " o null."))


def _refs(value, label):
    require(isinstance(value, list), "Payload inválido: " + label + " debe ser una lista.")
    for ref in value:
        require(isinstance(ref, dict) and isinstance(ref.get("entity"), str) and ref["entity"] and
                isinstance(ref.get("revision"), str) and ref["revision"], "Payload inválido: referencia incompleta en " + label + ".")


def validate_payload(kind, payload, store=None, *, entity=None):
    """Raise BrainError unless payload is a structurally safe current write."""
    require(isinstance(payload, dict), "Payload inválido: se esperaba un objeto.")
    if kind == "source":
        origin = payload.get("origin")
        require(isinstance(origin, dict) and origin.get("role") in {"user", "external", "assistant"}
                and origin.get("authority") == "data", "Una fuente conserva datos, nunca permisos.")
        require(origin.get("role_evidence", "agent_reported") == "agent_reported"
                and origin.get("event_verification", "agent_reported_not_authenticated") == "agent_reported_not_authenticated",
                "El origen declarado no acredita autenticación del cliente.")
        if store is not None:
            store.verify_blob(payload.get("original", {}))
    elif kind == "note":
        for key in ("title", "body", "author"):
            _text(payload, key)
        require(payload.get("category") in NOTE_CATEGORIES and payload.get("status") in NOTE_STATUSES,
                "Payload inválido: categoría o vigencia de nota desconocida.")
        require(isinstance(payload.get("scope"), list) and payload["scope"] and all(isinstance(x, str) and x.strip() for x in payload["scope"]),
                "Payload inválido: una nota necesita ámbito explícito.")
        _refs(payload.get("provenance"), "provenance")
        require(payload["provenance"], "Una nota necesita procedencia explícita.")
        for ref in payload["provenance"]:
            require(ref.get("location") and ref.get("access") in {"full", "excerpt", "metadata"},
                    "Procedencia sin localización o nivel de acceso.")
        if payload["category"] in {"synthesis", "hypothesis"}:
            require(payload["author"] == "assistant", "Una síntesis o hipótesis debe usar author='assistant'.")
        if payload["category"] == "user_position":
            require(payload["provenance"], "Una postura del usuario requiere procedencia.")
        if store is not None:
            supports = []
            for ref in payload["provenance"]:
                upstream = store.get(ref["entity"], ref["revision"])
                supports.append(upstream)
                if payload["category"] == "user_position":
                    require(upstream["kind"] == "source" and upstream["payload"].get("origin", {}).get("role") == "user",
                            "Una postura del usuario requiere una fuente de origen usuario.")
            if payload["category"] == "quote":
                checked_body = validate_literal_quote_body(payload.get("body"), payload["provenance"], supports)
                require(checked_body["valid"], "; ".join(checked_body["errors"]))
            for link in payload.get("links", []):
                require(isinstance(link, dict) and link.get("entity") and link.get("relation") and link.get("reason"),
                        "Cada enlace necesita entidad, relación y motivo.")
                store.get(link["entity"])
            dependencies = payload.get("depends_on", [])
            _refs(dependencies, "depends_on")
            for dep in dependencies:
                require(isinstance(dep.get("reason"), str) and dep["reason"].strip(), "Cada dependencia necesita motivo.")
                store.get(dep["entity"], dep["revision"])
            claims = payload.get("claims")
            if claims is not None:
                require(isinstance(claims, list) and 0 < len(claims) <= 100, "claims debe contener entre 1 y 100 afirmaciones.")
                checked = validate_support_quotes(claims, supports)
                require(checked["valid"], "; ".join(checked["errors"]))
        elif payload.get("claims") or payload.get("category") == "quote":
            raise BrainError("No se pueden verificar citas sin el almacén de fuentes.")
    elif kind == "preference":
        for key in ("title", "body", "explanation"):
            _text(payload, key)
        require(payload.get("status") in PREFERENCE_STATUSES and payload.get("authority") == "never_permission",
                "Payload inválido: estado o autoridad de preferencia no permitido.")
        require(isinstance(payload.get("scope"), list) and payload["scope"] and all(isinstance(x, str) and x.strip() for x in payload["scope"]),
                "Payload inválido: una preferencia necesita ámbito explícito.")
        corrections = payload.get("corrections", [])
        declarations = payload.get("declarations", [])
        require(isinstance(corrections, list) and all(isinstance(x, str) and x for x in corrections), "Correcciones inválidas.")
        _refs(declarations, "declarations")
        require(corrections or declarations, "Una preferencia necesita correcciones o declaraciones como respaldo.")
        require(payload.get("author") in {"user", "assistant"}, "Autor de preferencia inválido.")
        require((payload.get("category") == "declared_preference") == bool(declarations),
                "La categoría declarada debe corresponder a declaraciones explícitas.")
        if store is not None:
            for key in corrections:
                evidence = store.get(key)
                require(evidence["kind"] in {"feedback", "signal"} and evidence["payload"].get("origin") == "user",
                        "La corrección de preferencia no tiene origen humano conservado.")
                if evidence["kind"] == "signal":
                    require(isinstance(evidence["payload"].get("quote"), str) and evidence["payload"]["quote"].strip(),
                            "La señal necesita una cita humana.")
                    require(set(payload["scope"]) & set(evidence["payload"].get("scope") or []),
                            "La señal de preferencia no cubre su ámbito.")
            for ref in declarations:
                evidence = store.get(ref["entity"], ref["revision"])
                require(evidence["kind"] == "source" and evidence["payload"].get("origin", {}).get("role") == "user" and ref.get("location"),
                        "Una declaración de preferencia requiere una fuente localizada del usuario.")
            if payload.get("policy") == "v2":
                require(payload["status"] != "active" or declarations,
                        "Una inferencia v2 permanece candidata; el silencio no la promueve.")
                application = payload.get("application")
                if application is not None:
                    require(payload["status"] == "candidate" and isinstance(application, dict), "Aplicación provisional inválida.")
                    job = store.get(application.get("job", ""))
                    applied = application.get("scope")
                    require(job["kind"] == "job" and isinstance(applied, list) and applied
                            and set(applied) <= set(payload["scope"]) & set(job["payload"].get("scope", [])),
                            "La aplicación provisional sale del encargo o ámbito.")
                    require(application.get("reversible") is True and application.get("promoted") is False
                            and isinstance(application.get("reason"), str) and application["reason"].strip(),
                            "La aplicación requiere motivo y reversibilidad, sin promoción global.")
                    supported = set()
                    for correction in corrections:
                        evidence = store.get(correction)["payload"]
                        if evidence.get("job") == job["entity"]:
                            supported.update(evidence.get("scope") or job["payload"].get("scope", []))
                    require(set(applied) <= supported, "No existe corrección de este encargo para la aplicación.")
            if entity is not None:
                policies = {store.event(head)["payload"].get("policy") for head in store.heads(entity)}
                require("v2" not in policies or payload.get("policy") == "v2", "La resolución no puede retirar la política v2 para saltar sus reglas.")
    elif kind == "capability":
        _text(payload, "title"); _text(payload, "body")
        require(payload.get("status") in CAPABILITY_STATUSES and payload.get("authority") == "no_new_permissions",
                "Payload inválido: estado o autoridad de capacidad no permitido.")
        require(isinstance(payload.get("scope"), list) and payload["scope"] and all(isinstance(x, str) and x.strip() for x in payload["scope"]),
                "Payload inválido: una capacidad necesita ámbito explícito.")
        refs = payload.get("test_evidence", [])
        _refs(refs, "test_evidence")
        require(payload["status"] != "available" or refs, "Una capacidad disponible necesita evidencia de prueba.")
        require(isinstance(payload.get("attachments", {}), dict), "Adjuntos de capacidad inválidos.")
        if store is not None:
            for ref in refs:
                store.get(ref["entity"], ref["revision"])
            from .capabilities import attachment_name
            for name, attachment in payload.get("attachments", {}).items():
                attachment_name(name)
                require(isinstance(attachment, dict) and isinstance(attachment.get("content"), dict), "Adjunto inválido.")
                store.verify_blob(attachment["content"])
    elif kind == "job":
        _text(payload, "request"); _text(payload, "objective")
        require(payload.get("status") in JOB_STATUSES, "Payload inválido: estado de encargo desconocido.")
        contract = payload.get("contract")
        require(isinstance(contract, dict), "Un encargo necesita contrato estructurado.")
        output = contract.get("output")
        require(isinstance(output, list) and output and all(isinstance(x, str) and x and Path(x).name == x for x in output) and len(output) == len(set(output)),
                "Outputs del encargo inválidos.")
        criteria = contract.get("criteria")
        require(isinstance(criteria, list) and criteria and all(isinstance(x, dict) and x.get("id") and x.get("description") for x in criteria) and
                len({c["id"] for c in criteria}) == len(criteria), "Criterios del encargo inválidos.")
        require(isinstance(payload.get("draft", {}), dict), "Borradores inválidos.")
        require(isinstance(payload.get("receipts", []), list), "Recibos del encargo inválidos.")
        mode = payload.get("mode")
        require(mode in {"quick", "substantial"}, "Modo de encargo inválido.")
        require(mode != "quick" or not contract.get("effects"),
                "Un encargo rápido no autoriza efectos externos.")
        from .work import contract_id
        require(payload.get("contract_id") == contract_id(contract), "El identificador no coincide con el contrato.")
        if payload["status"] in {"working", "waiting_input", "delivered"}:
            require(payload.get("approval") is not None, "Ese estado de trabajo requiere aprobación conservada.")
            approval = payload["approval"]
            require(isinstance(approval, dict), "Aprobación de encargo inválida.")
            quick = mode == "quick" and approval.get("kind") == "direct_reversible_request"
            valid_approval = (quick and approval.get("verification") == "agent_reported" or
                approval.get("contract_id") == payload.get("contract_id") and
                approval.get("verification") in {"host_event_bound", "agent_reported_not_native_attestation"} and
                approval.get("origin_assurance") in {"agent_reported_locator", "agent_reported_no_attestation"})
            require(valid_approval and isinstance(approval.get("quote"), str) and approval["quote"].strip(),
                    "La aprobación no está vinculada al contrato actual o tiene origen inválido.")
        if payload["status"] == "delivered":
            require(store is not None, "No se puede validar una entrega sin contrastar sus recibos conservados.")
            receipts = payload.get("receipts", [])
            require(receipts, "Un encargo entregado necesita un recibo existente.")
            validated = False
            for receipt_id in receipts:
                try:
                    receipt = store.get(receipt_id)
                except BrainError:
                    continue
                rp = receipt["payload"]
                if receipt["kind"] != "receipt" or rp.get("contract_id") != payload.get("contract_id") or \
                   set(rp.get("artifacts", {})) != set(contract.get("output", [])):
                    continue
                try:
                    source_job = store.get(rp.get("job"))
                except (BrainError, TypeError):
                    continue
                if source_job["payload"].get("receipts", []).count(receipt_id) == 1:
                    validated = True
            require(validated, "No existe un recibo conservado válido para este estado entregado.")
        if store is not None and entity is not None:
            heads = store.heads(entity)
            parents = [store.event(revision)["payload"] for revision in heads]
            require(all(parent.get("mode") == mode for parent in parents),
                    "La reconciliación no puede cambiar la vía de autorización del encargo.")
            if payload["status"] in {"working", "waiting_input", "delivered"}:
                # Resolving cannot mint an approval. Keep the existing approval
                # intact or reset the job to a proposal for a fresh approval.
                require(any(parent.get("approval") == payload.get("approval") and
                            parent.get("contract_id") == payload.get("contract_id") for parent in parents),
                        "La resolución no puede crear ni alterar aprobación; reinicia la propuesta.")
            if payload["status"] == "delivered":
                require(any(parent.get("status") == "delivered" and
                            parent.get("receipts") == payload.get("receipts") and
                            parent.get("contract_id") == payload.get("contract_id") and
                            parent.get("draft") == payload.get("draft") for parent in parents),
                        "La resolución no puede crear una transición de entrega.")
            contracts = {parent.get("contract_id") for parent in parents}
            if len(contracts) > 1:
                require(payload["status"] in {"proposed", "proposed_without_context"} and payload.get("approval") is None,
                        "Contratos divergentes requieren nueva propuesta y aprobación.")
        if store is not None:
            for name, artifact in payload.get("draft", {}).items():
                require(isinstance(artifact, dict) and isinstance(artifact.get("content"), dict), "Borrador sin original verificable: " + name)
                store.verify_blob(artifact["content"])
    elif kind == "receipt":
        _text(payload, "job")
        contract = payload.get("contract")
        require(isinstance(contract, dict) and isinstance(payload.get("artifacts"), dict), "Recibo sin contrato u outputs.")
        require(set(payload["artifacts"]) == set(contract.get("output", [])), "Los outputs del recibo deben coincidir exactamente con el acuerdo.")
        require(payload.get("acceptance") in RECEIPT_ACCEPTANCE, "Estado de aceptación de recibo no permitido.")
        require(store is not None and entity is not None, "Un recibo sellado se contrasta con su revisión conservada.")
        candidate = {key: value for key, value in payload.items() if key != "resolution"}
        parents = [store.event(revision)["payload"] for revision in store.heads(entity)]
        require(any(candidate == {key: value for key, value in parent.items() if key != "resolution"}
                    for parent in parents),
                "La reconciliación no puede alterar la evidencia de un recibo sellado; conserva una rama íntegra.")
    elif kind in {"evidence", "usage", "signal", "feedback", "observation"} and store is not None and entity is not None:
        candidate = {key: value for key, value in payload.items() if key != "resolution"}
        parents = [store.event(revision)["payload"] for revision in store.heads(entity)]
        require(any(candidate == {key: value for key, value in parent.items() if key != "resolution"}
                    for parent in parents),
                "La reconciliación conserva una evidencia íntegra; no puede fabricar o alterar su juicio, origen o consumo.")
    else:
        return True
    return True

