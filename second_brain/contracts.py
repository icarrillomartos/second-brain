"""Shared, small schemas for nested arguments whose shape is not obvious.

Use the same contract for tool discovery and validation. Operation-specific required
arguments are still checked against the callable signature; domain rules remain in
their modules. This intentionally implements only the schema subset declared here.
"""
import re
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
        "note": {"type": "string"}, "model": {"type": ["string", "null"]}, "job": {"type": ["string", "null"]}}},
    "memory": {"type": "object", "properties": {
        "expected": EXPECTED, "revision": REVISION,
        "category": {"type": "string", "enum": list(NOTE_CATEGORIES)},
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
        require(value in schema["enum"], path + " admite: " + ", ".join(schema["enum"]) + ".")
    if "pattern" in schema:
        require(re.fullmatch(schema["pattern"], value) is not None,
                path + ": " + schema.get("description", "Formato incorrecto."))
    if isinstance(value, dict):
        for key in schema.get("required", []):
            require(key in value, path + "." + key + " es obligatorio.")
        for key, subschema in schema.get("properties", {}).items():
            if key in value:
                validate(subschema, value[key], path + "." + key)
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            validate(schema["items"], item, path + "[" + str(index) + "]")
