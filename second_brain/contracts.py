"""Shared, small schemas for nested arguments whose shape is not obvious.

Use the same contract for tool discovery and validation. Operation-specific required
arguments are still checked against the callable signature; domain rules remain in
their modules. This intentionally implements only the schema subset declared here.
"""
import re
import inspect
from copy import deepcopy
from .memory import ELABORATION_OUTCOMES, NOTE_CATEGORIES, NOTE_STATUSES
from .store import SEARCH_KINDS
from .models import USAGE_BASES, CHANNELS, TASK_ROLES
from .store import require


REVISION = {"type": "string", "pattern": "^[a-f0-9]{64}$", "description": "Identificador SHA-256 de la revisión devuelta por la herramienta."}
EXPECTED = {**REVISION, "type": ["string", "null"],
            "description": "Revisión actual de la entidad, no una expectativa del usuario. Omite o usa null al crear; al actualizar usa el id SHA-256 devuelto por la herramienta."}
REFERENCE = {"type": "object", "properties": {"entity": {"type": "string"}, "revision": REVISION},
             "required": ["entity", "revision"]}
REFERENCES = {"type": ["array", "null"], "items": REFERENCE}
PROVENANCE = {"type": "array", "items": {"type": "object", "properties": {
    **REFERENCE["properties"], "location": {"type": "string"},
    "access": {"type": "string", "enum": ["full", "excerpt", "metadata"]}},
    "required": ["entity", "revision", "location", "access"]}}
CRITERION = {"type": "object", "properties": {"id": {"type": "string"}, "description": {"type": "string"}},
             "required": ["id", "description"]}
SCHEMAS = {
    "context": {"type": "object", "properties": {"expected": EXPECTED, "revision": REVISION,
        "entity": {"type": "string"}, "ttl_seconds": {"type": "number", "description": "Duración de la reserva en segundos, de 1 a 86400."},
        "note": {"type": "string"}, "model": {"type": ["string", "null"]},
        "job": {"type": ["string", "null"], "description": "Usa la identidad devuelta por jobs/orient/una operación anterior; no inventes un job."},
        "require_fresh": {"type": "boolean", "description": "True solo si la tarea exige frescura remota verificada. Si sync está disabled, no se puede obtener; el trabajo local no afirma frescura remota."}}},
    "memory": {"type": "object", "properties": {
        "expected": EXPECTED, "revision": REVISION,
        "category": {"type": "string", "enum": list(NOTE_CATEGORIES),
                      "description": "Una nueva quote debe conservar literalmente todo body en text de una fuente source citada. Para paráfrasis o comentario usa synthesis; esa categoría exige author='assistant'."},
        "author": {"type": "string", "description": "Para synthesis o hypothesis usa exactamente 'assistant'. Una coincidencia literal en una fuente no autentica la identidad humana del autor de quote."},
        "status": {"type": "string", "enum": list(NOTE_STATUSES)},
        "role": {"type": "string", "enum": ["user", "external", "assistant"]},
        "provenance": PROVENANCE,
        "links": {"type": ["array", "null"], "items": {"type": "object", "properties": {
            "entity": {"type": "string"}, "relation": {"type": "string"}, "reason": {"type": "string"}},
            "required": ["entity", "relation", "reason"]}},
        "depends_on": {"type": ["array", "null"], "items": {"type": "object", "properties": {
            **REFERENCE["properties"], "reason": {"type": "string"}}, "required": ["entity", "revision", "reason"]}},
        "outcome": {"type": "string", "enum": list(ELABORATION_OUTCOMES)},
        "access": {"type": "string", "enum": ["full", "excerpt"]},
        "strategy": {"type": "string", "enum": ["auto", "lexical", "semantic", "hybrid"]},
        "snapshot": {"type": ["string", "null"]}, "enabled": {"type": "boolean"},
        "model": {"type": "string"}, "model_path": {"type": ["string", "null"]},
        "max_chunks": {"type": "number"},
        "context_mode": {"type": "string", "enum": ["compact", "full"]},
        "ranking_policy": {"type": "string", "enum": ["balanced", "adaptive"]},
        "scoring": {"type": ["string", "null"], "enum": ["matrix", "scalar"]},
        "cache_enabled": {"type": ["boolean", "null"]},
        "clear": {"type": "boolean"},
        "claims": {"type": ["array", "null"], "items": {"type": "object", "properties": {
            **REFERENCE["properties"], "text": {"type": "string"}, "quote": {"type": "string"},
            "field": {"type": "string", "enum": ["text", "body"]}, "offset": {"type": "number"}},
            "required": ["entity", "revision", "text", "quote", "field", "offset"]}},
        "kinds": {"type": ["array", "null"], "items": {"type": "string", "enum": list(SEARCH_KINDS)}},
    }},
    "work": {"type": "object", "properties": {
        "expected": EXPECTED,
        "dependencies": REFERENCES, "memory_refs": REFERENCES,
        "criteria": {"type": "array", "items": CRITERION},
        "checks": {"type": "array", "items": {"type": "object", "properties": {
            **CRITERION["properties"], "passed": {"type": "boolean"}, "explanation": {"type": "string"}},
            "required": ["id", "description", "passed", "explanation"]}},
        "mode": {"type": "string", "enum": ["quick", "substantial"]},
        "kind": {"type": "string", "enum": ["revise", "accept", "reject"]},
        "note_kind": {"type": ["string", "null"], "enum": ["progress", "strategy", "discovery", "return"],
                      "description": "Tipo de anotación de checkpoint; strategy, discovery y return exigen reason."},
        "context": {"type": ["object", "null"], "properties": {
            "memory_refs": REFERENCES, "memory_empty_reason": {"type": ["string", "null"]},
            "gaps": {"type": ["array", "null"], "items": {"type": "string"}},
            "external_refs": REFERENCES, "gap_decision": {"type": ["string", "null"]}}},
        "event": {"type": ["object", "null"], "properties": {"at": {"type": "string"}, "id": {"type": "string"}, "sha256": {"type": "string"}}},
        "reviewer": {"type": "object", "properties": {
            "role": {"type": "string", "enum": ["producer", "reviewer", "auditor"]}, "model": {"type": "string"},
            "delegation": {"type": "string", "description": "call_id de un paso delegado registrado con usage.record (channel subagent o native_cli)."}},
            "required": ["role", "model"]},
        "corrected": {"type": ["array", "null"], "items": {"type": "string"}},
        "scope": {"type": ["array", "null"], "items": {"type": "string"}},
        "quote": {"type": ["string", "null"]},
        "job": {"type": "string"}, "receipt": {"type": "string"},
        "wait_seconds": {"type": "number", "description": "Espera acotada de la sincronización al entregar, de 0 a 120 segundos."},
    }},
    "learning": {"type": "object", "properties": {
        "expected": EXPECTED,
        "corrections": {"type": "array", "items": {"type": "string"}},
        "scope": {"type": ["array", "string", "null"], "items": {"type": "string"}},
        "limit": {"type": "number"},
        "test_evidence": REFERENCES,
        "attachments": {"type": ["array", "null"], "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "path": {"type": "string"}, "text": {"type": "string"}}, "required": ["name"]}},
        "declarations": {"type": ["array", "null"], "items": {"type": "object", "properties": {
            **REFERENCE["properties"], "location": {"type": "string"}}, "required": ["entity", "revision", "location"]}},
    }},
    "usage": {"type": "object", "properties": {
        "basis": {"type": "string", "enum": list(USAGE_BASES)},
        "role": {"type": "string", "enum": ["direction", "execution", "review"]},
        "channel": {"type": ["string", "null"], "enum": list(CHANNELS)},
        "client": {"type": ["string", "null"]},
        "tasks": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string"}, "role": {"type": "string", "enum": list(TASK_ROLES)},
            "required": {"type": ["array", "null"], "items": {"type": "string"}}}, "required": ["id", "role"]}},
    }},
}


def data_schema(group):
    return SCHEMAS.get(group, {"type": "object"})


# Shapes used by the new operations are shared by discovery, help and dispatch.
SCHEMAS["memory"]["properties"].update({
    "requests": {"type": "array", "items": {"type": "object", "properties": {
        "entity": {"type": "string"}, "revision": REVISION,
        "offset": {"type": "number"}, "max_chars": {"type": "number"}},
        "required": ["entity"], "additionalProperties": False}},
    "conditions": {"type": ["array", "null"], "items": {"type": "string"}},
    "exceptions": {"type": ["array", "null"], "items": {"type": "string"}},
})
SCHEMAS["work"]["properties"]["reviews"] = {"type": "array", "items": {
    "type": "object", "properties": {
        "criterion": {"type": "string"}, "names": {"type": "array", "items": {"type": "string"}},
        "passed": {"type": "boolean"}, "explanation": {"type": "string"},
        "reviewer": SCHEMAS["work"]["properties"]["reviewer"], "dependencies": REFERENCES},
    "required": ["criterion", "names", "passed", "explanation", "reviewer"], "additionalProperties": False}}
SCHEMAS["learning"]["properties"]["application"] = {"type": ["object", "null"], "properties": {
    "job": {"type": "string"}, "scope": {"type": ["array", "string"], "items": {"type": "string"}},
    "reason": {"type": "string"}}, "required": ["job", "scope", "reason"], "additionalProperties": False}


def operation_schema(group, operation, function):
    """The callable signature is authoritative; detailed nested shapes are shared."""
    declared = data_schema(group).get("properties", {})
    properties, required = {}, []
    list_names = {"scope", "queries", "requests", "reviews", "criteria", "output", "topics", "aliases", "provenance", "links", "depends_on", "memory_refs", "declarations", "corrections", "expected_heads", "names", "checks", "catalog", "tasks", "required", "allowed_models", "attachments", "test_evidence", "conditions", "exceptions", "notes", "effects", "limits", "assumptions", "dependencies"}
    object_names = {"context", "payload", "reviewer", "event", "application", "origin_event"}
    boolean_names = {"passed", "enabled", "clear", "include_history", "require_fresh", "pending_only", "cache_enabled", "wait_for_active"}
    number_names = {"input_tokens", "output_tokens", "cached_input", "reasoning_output", "batch_limit", "max_bytes", "limit", "offset", "max_chars", "budget_chars", "wait_seconds", "ttl_seconds", "timeout_seconds", "max_chunks", "max_candidates", "max_matches"}
    for name, parameter in inspect.signature(function).parameters.items():
        if name == "self" or parameter.kind in {parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD}:
            continue
        if name in declared:
            schema = deepcopy(declared[name])
        elif name in list_names:
            schema = {"type": "array"}
        elif name in object_names:
            schema = {"type": "object"}
        elif name in boolean_names or type(parameter.default) is bool:
            schema = {"type": "boolean"}
        elif name in number_names or type(parameter.default) in (int, float):
            schema = {"type": "number"}
        else:
            schema = {"type": "string"}
        if name == "scope":
            allowed_types = ["array", "string"]
            if parameter.default is None:
                allowed_types.append("null")
            schema = {"type": allowed_types, "items": {"type": "string"}}
        elif parameter.default is None:
            observed = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
            schema["type"] = list(dict.fromkeys(observed + ["null"]))
        if "null" in (schema["type"] if isinstance(schema["type"], list) else [schema["type"]]):
            if "enum" in schema and None not in schema["enum"]:
                schema["enum"] = [*schema["enum"], None]
        if parameter.default is inspect.Parameter.empty:
            required.append(name)
        properties[name] = schema
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


def validate(schema, value, path="data"):
    types = schema.get("type")
    types = types if isinstance(types, list) else [types]
    observed = "null" if value is None else "boolean" if isinstance(value, bool) else "object" if isinstance(value, dict) else "array" if isinstance(value, list) else "string" if isinstance(value, str) else "number"
    expected = " | ".join(types)
    fields = "; campos: " + ", ".join(schema["required"]) if schema.get("required") else ""
    require(observed in types, path + " debe tener tipo " + expected + fields + ".")
    if value is None:
        return
    if "enum" in schema:
        require(value in schema["enum"], path + " admite: " + ", ".join(str(item) for item in schema["enum"]) + ".")
    if "pattern" in schema:
        require(re.fullmatch(schema["pattern"], value) is not None,
                path + ": " + schema.get("description", "Formato incorrecto."))
    if isinstance(value, dict):
        if schema.get("additionalProperties") is False:
            for key in value:
                require(key in schema.get("properties", {}), path + "." + key + " no es un argumento admitido.", field=path + "." + key)
        for key in schema.get("required", []):
            require(key in value, path + "." + key + " es obligatorio.")
        for key, subschema in schema.get("properties", {}).items():
            if key in value:
                validate(subschema, value[key], path + "." + key)
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            validate(schema["items"], item, path + "[" + str(index) + "]")
