"""Deterministic checks for extraction quality and note source coverage.

These helpers report observable gaps. They do not judge whether a source supports
the meaning of a claim.
"""

import unicodedata


_REPLACEMENT = "\ufffd"
_ALLOWED_CONTROLS = {"\n", "\r", "\t", "\f"}
_SPARSE_MIME_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
_SPARSE_CHAR_LIMIT = 120


def _text(value):
    return value if isinstance(value, str) else ""


def _page_coverage(metadata):
    pages = metadata.get("pages") if isinstance(metadata, dict) else None
    if not isinstance(pages, list):
        return None
    valid = [p for p in pages if isinstance(p, dict) and type(p.get("page")) is int and isinstance(p.get("text"), str)]
    if not valid:
        return {"reported": 0, "with_text": 0, "empty": 0, "page_numbers": []}
    # Count distinct page numbers so duplicate metadata cannot inflate coverage.
    by_page = {}
    for page in valid:
        number = page["page"]
        by_page[number] = by_page.get(number, "") + page["text"]
    with_text = sum(bool(value.strip()) for value in by_page.values())
    return {"reported": len(by_page), "with_text": with_text,
            "empty": len(by_page) - with_text, "page_numbers": sorted(by_page)}


def assess_extraction(text, mime, method=None, access="full", metadata=None):
    """Summarize extraction signals without exposing extracted text.

    Page counts are reported only when form-feed separators or explicit page
    metadata provide them. ``pages`` metadata is useful for coverage, but its
    page text is never included in the result.
    """
    text = _text(text)
    warnings = []
    stripped = text.strip()
    if not stripped:
        warnings.append("La extracción no contiene texto.")
    if _REPLACEMENT in text:
        warnings.append("La extracción contiene caracteres de reemplazo (�).")
    if any(unicodedata.category(ch) == "Cc" and ch not in _ALLOWED_CONTROLS for ch in text):
        warnings.append("La extracción contiene caracteres de control inusuales.")
    mime_type = (mime or "").split(";", 1)[0].strip().lower() if isinstance(mime, str) else ""
    if stripped and mime_type in _SPARSE_MIME_TYPES and len(stripped) < _SPARSE_CHAR_LIMIT:
        warnings.append("La extracción contiene muy poco texto para este tipo de documento.")
    if access in {"excerpt", "partial"}:
        warnings.append("La extracción es parcial; no cubre toda la fuente.")
    elif access != "full":
        warnings.append("El alcance de extracción no está reconocido.")

    coverage = _page_coverage(metadata)
    if coverage and coverage["empty"]:
        warnings.append("Hay páginas declaradas sin texto extraído.")
    form_feed_pages = text.count("\f") + 1 if "\f" in text else None
    known_pages = coverage["reported"] if coverage is not None else form_feed_pages
    return {
        "characters": len(text),
        "pages": known_pages,
        "page_coverage": coverage,
        "mime": mime_type or None,
        "method": method if isinstance(method, str) else None,
        "access": access,
        "warnings": warnings,
        "needs_review": bool(warnings),
    }


def _event_payload(event):
    payload = event.get("payload") if isinstance(event, dict) else None
    return payload if isinstance(payload, dict) else (event if isinstance(event, dict) else {})


def assess_note(body, category, provenance, supports):
    """Report missing source coverage for a note, without assessing entailment."""
    provenance = provenance if isinstance(provenance, list) else []
    supports = supports if isinstance(supports, list) else []
    warnings = []
    metadata_refs = [ref for ref in provenance if isinstance(ref, dict) and ref.get("access") == "metadata"]
    if metadata_refs:
        warnings.append("La nota cita fuentes consultadas solo como metadatos.")

    # Reading a relevant excerpt is normal; it is not a failed extraction.
    partial = False
    review = False
    for event in supports:
        payload = _event_payload(event)
        extraction = payload.get("extraction") if isinstance(payload.get("extraction"), dict) else {}
        if payload.get("status") == "partial_extraction" or extraction.get("access") in {"excerpt", "partial"}:
            partial = True
        if (payload.get("status") == "needs_review" or payload.get("needs_review") is True or
                extraction.get("quality", {}).get("needs_review") is True or
                payload.get("quality", {}).get("needs_review") is True):
            review = True
    if partial:
        warnings.append("Una fuente tiene extracción parcial; revisa la nota.")
        review = True
    if review and not partial:
        warnings.append("Una fuente está marcada para revisión.")
    if not supports:
        warnings.append("No se aportaron eventos de soporte para los claims de la nota.")
    return {
        "category": category,
        "characters": len(_text(body)),
        "provenance_count": len(provenance),
        "support_count": len(supports),
        "warnings": warnings,
        "needs_review": bool(warnings) or review,
        "entailment_checked": False,
    }


def _support_identity(event):
    if not isinstance(event, dict):
        return None, None
    entity = event.get("entity")
    revision = event.get("revision", event.get("id"))
    return entity, revision


def _support_field(event, field):
    payload = _event_payload(event)
    value = payload.get(field)
    return value if isinstance(value, str) else None


def validate_support_quotes(claims, supports):
    """Check explicit quote positions against the exact cited, read revision.

    A matching quote establishes only that the characters occur at the stated
    offset; it does not establish that they prove the associated claim.
    """
    claims = claims if isinstance(claims, list) else []
    supports = supports if isinstance(supports, list) else []
    errors = []
    for index, claim in enumerate(claims):
        label = "claim {}".format(index + 1)
        if not isinstance(claim, dict):
            errors.append("{}: formato inválido.".format(label))
            continue
        if not isinstance(claim.get("text"), str) or not claim['text'].strip():
            errors.append("{}: falta el texto de la afirmación.".format(label))
            continue
        quote, field, offset = claim.get("quote"), claim.get("field"), claim.get("offset")
        if not isinstance(quote, str) or not quote:
            errors.append("{}: la cita está vacía o no es texto.".format(label))
            continue
        if field not in {"text", "body"}:
            errors.append("{}: campo debe ser 'text' o 'body'.".format(label))
            continue
        if type(offset) is not int or offset < 0:
            errors.append("{}: offset debe ser un entero no negativo.".format(label))
            continue
        matches = [event for event in supports if _support_identity(event) == (claim.get("entity"), claim.get("revision"))]
        if not matches:
            errors.append("{}: no se encontró el evento de soporte para esa revisión.".format(label))
            continue
        contents = [_support_field(event, field) for event in matches]
        contents = [content for content in contents if content is not None]
        if not contents:
            errors.append("{}: el evento no contiene el campo '{}' leído.".format(label, field))
            continue
        if not any(content.startswith(quote, offset) for content in contents):
            errors.append("{}: la cita no coincide exactamente en el offset {} de la revisión indicada.".format(label, offset))
    return {"valid": not errors, "errors": errors, "entailment_checked": False}


def validate_literal_quote_body(body, provenance, supports):
    """Require a new quote note's complete body to occur in a cited source.

    This proves literal presence only. It does not authenticate the source or
    establish that its declared author actually said the text.
    """
    if not isinstance(body, str) or not body:
        return {"valid": False, "errors": ["La cita necesita un cuerpo de texto no vacío."],
                "literal_checked": False, "author_authenticated": False,
                "entailment_checked": False}
    refs = {(ref.get("entity"), ref.get("revision")) for ref in provenance if isinstance(ref, dict)}
    for event in supports:
        if not isinstance(event, dict) or event.get("kind") != "source":
            continue
        if _support_identity(event) not in refs:
            continue
        text = _support_field(event, "text")
        if isinstance(text, str) and body in text:
            return {"valid": True, "errors": [], "literal_checked": True,
                    "author_authenticated": False, "entailment_checked": False}
    return {"valid": False,
            "errors": ["Una nota quote nueva debe conservar literalmente todo el body dentro de text de una fuente de tipo source citada en provenance; los claims no sustituyen esa comprobación y la coincidencia no autentica author. Cita la fuente original o conserva una paráfrasis como synthesis con author='assistant'."],
            "literal_checked": False, "author_authenticated": False,
            "entailment_checked": False}
