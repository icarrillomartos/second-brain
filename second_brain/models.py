"""Provider-neutral selection advice and usage arithmetic, not imaginary telemetry."""
from .store import canonical, digest, require

USAGE_BASES = ("provider_report", "reported", "estimated", "unknown")
ROLES = ("direction", "execution", "review")
TASK_ROLES = ROLES + ("mechanical",)
# Real delegation channels each client offers today. The chat window stays the director.
CLIENT_CHANNELS = {"claude": ("subagent",), "codex": ("subagent", "native_cli"), "antigravity": ("subagent",)}
CHANNELS = ("host_window", "subagent", "native_cli", "deterministic")


def choose(catalog, role, required=None, unavailable=None):
    require(role in {"direction", "execution", "review"}, "Función de modelo desconocida.")
    required, unavailable = set(required or []), set(unavailable or [])
    eligible = [m for m in catalog if m.get("available") is True and m["id"] not in unavailable and required <= set(m.get("capabilities", []))]
    require(eligible, "No hay modelo disponible acreditado para este bloque; conserva avance y resuelve la dependencia.")
    if role in {"direction", "review"}:
        ranked = [m for m in eligible if isinstance(m.get("quality_rank"), (int, float))]
        selected = max(ranked, key=lambda m: m["quality_rank"]) if ranked else eligible[0]
        basis = "declared_capability_rank" if ranked else "only_observed_options_no_ranking"
    else:
        priced = [m for m in eligible if isinstance(m.get("cost_per_unit"), (int, float))]
        selected = min(priced, key=lambda m: m["cost_per_unit"]) if len(priced) == len(eligible) else eligible[0]
        basis = "declared_comparable_cost" if len(priced) == len(eligible) else "cost_unknown_no_cheapest_claim"
    return {"requested": selected["id"], "role": role, "basis": basis, "observed": None,
            "next": "El adaptador debe seleccionar y observar el modelo; esta recomendación no lo cambia.",
            "independent_reviewer_available": len(eligible) > 1, "catalog_provenance": selected.get("provenance")}


def plan(catalog, tasks, client=None, unavailable=None, window_model=None, native_authorized=False):
    """Assign a model and a real channel per task; never pretend a switch the host lacks.

    Direction stays with the window model (the most capable observed). Execution and
    review go to a subagent or native executor only when the client offers that channel;
    otherwise the same model does the work and the plan declares it. Mechanical tasks
    (index, hashes, queue, checks) get no model at all.
    """
    require(isinstance(tasks, list) and tasks and all(isinstance(t, dict) and t.get("id") and t.get("role") in TASK_ROLES for t in tasks),
            "Describe cada tarea con id y función: " + ", ".join(TASK_ROLES) + ".")
    require(len({t["id"] for t in tasks}) == len(tasks), "Hay tareas duplicadas.")
    channels = CLIENT_CHANNELS.get(client, ())
    delegate = "native_cli" if "native_cli" in channels and native_authorized else (channels[0] if channels else None)
    assignments, by_role = [], {}
    for task in tasks:
        if task["role"] == "mechanical":
            assignments.append({"id": task["id"], "role": "mechanical", "model": None, "channel": "deterministic",
                                "basis": "no_model_needed"})
            continue
        choice = choose(catalog, task["role"], task.get("required"), unavailable)
        channel = "host_window" if task["role"] == "direction" or not delegate else delegate
        if channel == "host_window":
            # The window runs whatever model it runs: the observed one when known, never a pretended switch.
            model = window_model or (choice["requested"] if task["role"] == "direction" else None)
            basis = "observed_window_model" if window_model else ("declared_capability_rank" if task["role"] == "direction" else "same_window_model_unobserved")
        else:
            model, basis = choice["requested"], choice["basis"]
        by_role.setdefault(task["role"], set()).add(model)
        assignments.append({"id": task["id"], "role": task["role"], "model": model, "channel": channel, "basis": basis,
                            "independent_reviewer_available": choice["independent_reviewer_available"]})
    direction = by_role.get("direction", set())
    same_execution = not channels or bool(direction & by_role.get("execution", set()))
    same_review = not channels or bool(direction & by_role.get("review", set()))
    # A separate session (subagent or native executor) is a distinct reviewer identity even with the same model.
    declaration = {"direction_and_execution_same_model": same_execution if "execution" in by_role else None,
                   "same_model_review": same_review if "review" in by_role else None,
                   "independent_review_identity": (bool(channels) or not same_review) if "review" in by_role else None,
                   "client": client, "channels": list(channels)}
    return {"tasks": assignments, "declaration": declaration, "observed": None,
            "next": "El adaptador selecciona y observa cada modelo; registra cada paso delegado con usage.record, model y channel. Sin canal, el recibo declara el mismo modelo."}


def usage(store, *, call_id, job, phase, model, input_tokens=None, output_tokens=None, cached_input=None,
          reasoning_output=None, basis="reported", provider=None, channel=None):
    require(basis in USAGE_BASES, "Origen de uso inválido. Usa basis: " + ", ".join(USAGE_BASES) + ".")
    require(call_id and job and phase and model, "Identifica llamada, encargo, fase y modelo.")
    require(channel is None or channel in CHANNELS, "Canal desconocido. Usa channel: " + ", ".join(CHANNELS) + ".")
    for value in (input_tokens, output_tokens, cached_input, reasoning_output):
        require(value is None or type(value) is int and value >= 0, "Conteo de tokens inválido.")
    require(cached_input is None or input_tokens is not None and cached_input <= input_tokens, "La caché es parte de la entrada, no se suma otra vez.")
    require(reasoning_output is None or output_tokens is not None and reasoning_output <= output_tokens, "El razonamiento debe estar incluido en el total de salida del proveedor.")
    require(basis != "provider_report" or provider, "Identifica el informe del proveedor.")
    p = {"call_id": call_id, "job": job, "phase": phase, "model": model, "input": input_tokens, "output": output_tokens,
         "cached_input": cached_input, "reasoning_output": reasoning_output, "basis": basis, "provider": provider, "channel": channel}
    key = "usage/" + digest((str(provider) + ":" + call_id).encode())
    if store.heads(key):
        prior = store.get(key)
        require(prior["payload"] == p, "La misma llamada trae medidas distintas; no se duplica ni se sustituye.")
        return prior
    return store.put(key, "usage", p)


def audit_usage(store, job):
    rows = [e["payload"] for e in store.all("usage") if e["payload"]["job"] == job]
    groups = {}
    for row in rows:
        key = (row["phase"], row["model"], row["basis"])
        g = groups.setdefault(key, {"phase": key[0], "model": key[1], "basis": key[2], "calls": 0, "known_input": 0, "known_output": 0, "unknown_calls": 0})
        g["calls"] += 1
        g["known_input"] += row["input"] or 0
        g["known_output"] += row["output"] or 0
        g["unknown_calls"] += int(row["input"] is None or row["output"] is None)
    models, in_window = {}, {}
    for row in rows:
        models.setdefault(row["phase"], set()).add(row["model"])
        in_window[row["phase"]] = in_window.get(row["phase"], False) or row.get("channel") == "host_window"
    def shared(phase):
        # Without a registered direction step nothing can be claimed; a step in the host window is the window's model.
        if phase not in models:
            return None
        if in_window.get(phase):
            return True
        if "direction" not in models:
            return None
        return bool(models["direction"] & models[phase])
    same = {"direction_and_execution_same_model": shared("execution"), "same_model_review": shared("review"),
            "channels": sorted({row.get("channel") for row in rows if row.get("channel")})}
    return {"job": job, "groups": list(groups.values()), "coverage": "registered_calls_only" if rows else "no_telemetry", "models": same,
            "last_retrieval": store.local("last_retrieval"), "note": "Caché y razonamiento son subconjuntos; no se suman. Caracteres de lectura no equivalen a tokens. No es la factura de la suscripción."}
