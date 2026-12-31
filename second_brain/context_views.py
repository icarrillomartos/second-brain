"""Deterministic, budgeted views; presentation limits never imply completeness."""
from .store import canonical, require


def _size(value):
    return len(canonical(value).decode())


def _measured(value):
    while value.get("chars") != _size(value):
        value["chars"] = _size(value)
    return value


def read_many(memory, requests, budget_chars=12000):
    require(isinstance(requests, list) and 0 < len(requests) <= 50,
            "Indica entre 1 y 50 pasajes.", field="requests")
    require(type(budget_chars) is int and 512 <= budget_chars <= 64000,
            "El presupuesto debe estar entre 512 y 64000 caracteres.", field="budget_chars")
    pending = [dict(request) for request in requests]
    result = {"passages": [], "continuation": [], "budget_chars": budget_chars,
              "truncated": False, "coverage": "served_fragments_only", "chars": 0}
    for index, request in enumerate(pending):
        require(set(request) <= {"entity", "revision", "offset", "max_chars"} and request.get("entity"),
                "Cada pasaje necesita entity y admite revision, offset y max_chars.", field="requests")
        offset, wanted = request.get("offset", 0), request.get("max_chars", 32000)
        value = memory.read(request["entity"], request.get("revision"), offset, min(wanted, 32000))
        metadata = value["metadata"]
        keep = {"title", "author", "category", "scope", "status", "provenance", "conditions", "exceptions", "origin",
                "authority", "policy", "application", "promotion", "declarations", "corrections"}
        value["metadata"] = {key: item for key, item in metadata.items() if key in keep}
        value["metadata_omitted"] = sorted(set(metadata) - keep)
        # Bound metadata too. A large provenance graph remains accessible by
        # exact revision, and is explicitly not represented as fully served.
        if _size(value["metadata"]) > budget_chars // 2:
            value["metadata"] = {key: metadata[key] for key in ("title", "author", "category", "scope", "status") if key in metadata}
            value["metadata_omitted"] = sorted(set(metadata) - set(value["metadata"]))
        original_text = value["text"]
        while True:
            stop = offset + len(value["text"])
            value["next_offset"] = stop if stop < value["total_chars"] else None
            value["complete"] = offset == 0 and stop == value["total_chars"]
            value["field"] = "body" if memory.store.get(request["entity"], value["revision"])["payload"].get("body") is not None else "text"
            rest = pending[index + 1:]
            if value["next_offset"] is not None:
                rest = [{"entity": value["entity"], "revision": value["revision"], "offset": stop}] + rest
            candidate = {**result, "passages": result["passages"] + [value], "continuation": rest,
                         "truncated": bool(rest), "chars": budget_chars}
            excess = _size(candidate) - budget_chars
            if excess <= 0:
                result = candidate
                break
            if len(value["text"]) <= excess:
                result["continuation"] = pending[index:]
                result["truncated"] = True
                result["next"] = "memory.read_many con continuation y un presupuesto mayor si no cabe un pasaje."
                break
            value["text"] = value["text"][:-excess - 16]
        if result.get("continuation") and (not result["passages"] or result["passages"][-1].get("entity") != value["entity"] or value.get("next_offset") is not None or len(value["text"]) < len(original_text)):
            break
    # A caller cannot smuggle an unbounded request list into a bounded response.
    if _size(result) > budget_chars:
        result = {"passages": [], "continuation": [], "truncated": True, "budget_chars": budget_chars,
                  "coverage": "none", "retry_requests": True,
                  "error": {"code": "budget_too_small", "field": "budget_chars", "next_operation": "memory.read_many"},
                  "next": "Reenvía las mismas requests con mayor presupuesto o divide el lote; no se ha leído ni completado ninguna.", "chars": 0}
    return _measured(result)


def brief(memory, request, scope=None, budget_chars=12000, limit=8, job=None):
    require(isinstance(request, str) and request.strip(), "Describe el encargo completo.", field="request")
    require(type(budget_chars) is int and 2000 <= budget_chars <= 64000, "Presupuesto entre 2000 y 64000.", field="budget_chars")
    require(type(limit) is int and 1 <= limit <= 20, "Límite entre 1 y 20.", field="limit")
    if job is not None:
        current_job = memory.store.get(job)
        require(current_job["kind"] == "job", "Indica un encargo válido.", field="job")
        scope = scope or current_job["payload"].get("scope")
    # Cover the end of long requests as well as their opening. The complete input
    # remains the selection specification; no summarizing model is called.
    chunks = [request[i:i+500] for i in range(0, len(request), 500)]
    queries = chunks if len(chunks) <= 12 else chunks[:6] + chunks[-6:]
    # Candidate cards are internal, not returned to the model. A small display
    # budget here used to hide relevant references before the shared passage
    # budget could select or expose their continuation.
    selection = memory.search(queries, budget_chars=32000, limit=min(40, limit * 2), scope=scope)
    cards = selection.get("cards", [])
    if scope:
        scopes = [scope] if isinstance(scope, str) else scope
        explicit = memory.preferences(scopes, job=job)
        refs = [{"entity": event["entity"], "revision": event["id"]} for event in explicit]
    else:
        refs = []
    refs += [{"entity": card["entity"], "revision": card["revision"]} for card in cards]
    unique = []
    seen = set()
    for ref in refs:
        if ref["entity"] not in seen:
            seen.add(ref["entity"])
            unique.append(ref)
    selected, omitted = unique[:limit], unique[limit:]
    envelope = {"contract_version": "1.0", "request_chars": len(request), "scope": scope, "job": job,
                "known_omitted": omitted, "selection_complete": False,
                "query_coverage": "full" if len(chunks) <= 12 else "bounded_start_and_end",
                "limitations": "La búsqueda no garantiza exhaustividad. Los pasajes truncados pueden omitir condiciones; amplíalos antes de usarlos como regla.",
                "amplify": "memory.read_many / memory.read; context.get para metadatos completos; memory.search para otras ramas.",
                "budget_chars": budget_chars, "chars": 0}
    if not selected:
        envelope.update(passages=[], continuation=[], truncated=False)
    else:
        remaining = max(512, budget_chars - _size(envelope) - 128)
        view = read_many(memory, selected, remaining)
        envelope.update({key: value for key, value in view.items() if key not in {"chars", "budget_chars"}})
    _measured(envelope)
    require(envelope["chars"] <= budget_chars, "El presupuesto no permite presentar estas referencias; reduce el lote.", code="budget_exceeded")
    return envelope
