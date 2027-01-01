"""Capture, provenance and budgeted retrieval. Meaning remains the agent's job."""
import http.client
import ipaddress
import json
import mimetypes
import re
import socket
import ssl
import subprocess
import uuid
import codecs
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .retrieval import LazyEvents, compact_card, contains_identifier, evidence_status, identifiers
from .quality import assess_extraction, assess_note, validate_support_quotes
from .extraction_cache import ExtractionCache
from .store import SEARCH_KINDS, BrainError, Conflict, atomic, canonical, digest, now, require

NOTE_CATEGORIES = ("user_position", "external_claim", "quote", "synthesis", "hypothesis", "experience", "question")
NOTE_STATUSES = ("current", "superseded", "archived", "needs_review")
ELABORATION_OUTCOMES = ("elaborated", "supports", "no_knowledge_change")
HISTORY_STATUSES = ("superseded", "archived", "retired", "rejected")
MAX_EXTRACTED_TEXT_BYTES = 6_000_000
MAX_STREAM_HTML_BYTES = 256_000_000
HTML_READ_CHUNK_BYTES = 64 * 1024


def scope_values(scope):
    values = [] if scope is None else [scope] if isinstance(scope, str) else scope
    require(isinstance(values, list) and len(values) <= 64 and all(isinstance(value, str) and value.strip() for value in values),
            "scope debe ser una cadena o una lista de ámbitos.", field="scope")
    return list(dict.fromkeys(values))


def scope_clause(column, scope):
    values = scope_values(scope)
    return (column + " IN (" + ",".join("?" for _ in values) + ")", values) if values else ("0", [])


def support_is_current(store, ref):
    """Retain the exact read revision; only elaboration metadata may differ.

    A new link/status from extracted to elaborated does not change source text.
    A changed original, extraction, author, scope, or any other source field does.
    Notes and other entities always require the exact current revision.
    """
    before = store.get(ref["entity"], ref["revision"])
    heads = store.heads(ref["entity"])
    if heads == [ref["revision"]]:
        return True
    if len(heads) != 1:
        return False
    after = store.get(ref["entity"])
    if before["kind"] != "source" or after["kind"] != "source":
        return False
    allowed_status = {"extracted", "partial_extraction", "elaborated"}
    if any(e["payload"].get("status") not in allowed_status for e in (before, after)):
        return False
    def supporting_fields(event):
        return {key: value for key, value in event["payload"].items()
                if key not in {"status", "notes", "elaboration"}}
    return supporting_fields(before) == supporting_fields(after)


class PageText(HTMLParser):
    def __init__(self, max_bytes=MAX_EXTRACTED_TEXT_BYTES):
        super().__init__()
        self.skip = 0
        self.parts = []
        self.max_bytes = max_bytes
        self.output_bytes = 0

    def append(self, value):
        self.output_bytes += len(value.encode("utf-8"))
        require(self.output_bytes <= self.max_bytes,
                "Extracción demasiado grande; necesita segmentarse.")
        self.parts.append(value)

    @property
    def text(self):
        return ''.join(self.parts)

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.skip += 1
        elif not self.skip and tag in {"p", "br", "h1", "h2", "li", "div"}:
            self.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"} and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.append(data)


def fetch_public(url, max_bytes=8_000_000):
    """HTTPS only; resolve and pin a public address on every redirect, no cookies."""
    for _ in range(6):
        u = urlsplit(url)
        require(u.scheme == "https" and u.hostname and not u.username and not u.password,
                "Usa un enlace HTTPS público sin credenciales en la URL.")
        port = u.port or 443
        require(port == 443, "La captura web solo usa el puerto HTTPS estándar.")
        addresses = socket.getaddrinfo(u.hostname, port, type=socket.SOCK_STREAM)
        require(addresses and all(ipaddress.ip_address(a[4][0]).is_global for a in addresses),
                "El enlace resuelve a una red privada; no se ha consultado.")
        address = addresses[0][4][0]
        conn = http.client.HTTPSConnection(u.hostname, port, timeout=25, context=ssl.create_default_context())
        # Pin the checked address; HTTPSConnection still validates TLS for hostname.
        conn._create_connection = lambda *_args, **_kwargs: socket.create_connection((address, port), timeout=25)
        try:
            conn.request("GET", (u.path or "/") + ("?" + u.query if u.query else ""), headers={"User-Agent": "SecondBrain/0.1", "Accept": "text/html,text/plain,application/pdf"})
            response = conn.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                target = response.getheader("Location")
                require(target, "Redirección sin destino.")
                url = urljoin(url, target)
                continue
            require(response.status == 200, "No se pudo leer la fuente web (HTTP %s)." % response.status)
            data = response.read(max_bytes + 1)
            require(len(data) <= max_bytes, "La fuente supera el límite de captura; necesita un procesamiento por partes.")
            return data, response.getheader("Content-Type", "application/octet-stream"), url
        finally:
            conn.close()
    raise BrainError("Demasiadas redirecciones; la fuente sigue pendiente.")


class Memory:
    def __init__(self, store, extractor=None):
        self.store = store
        self.extractor = extractor

    def extraction_configure(self, enabled=True, clear=False):
        require(type(enabled) is bool and type(clear) is bool, 'enabled y clear deben ser booleanos.')
        self.store.local('extraction_cache_enabled', enabled)
        if clear: ExtractionCache(self.store).clear()
        return {'enabled': enabled, 'cleared': clear, 'source_of_truth': False}

    def _extract_text(self, data, mime):
        cache = ExtractionCache(self.store)
        # Version the parser as well as Python's HTMLParser implementation.
        import sys
        key, cached = cache.get(digest(data), mime, ['text-parser-v1', list(sys.version_info[:3])])
        self.store.local('last_extraction', {'cache_hit': cached is not None, 'mime': mime})
        if cached is not None: return cached['text'], cached['method']
        body = data.decode('utf-8-sig')
        if 'html' in mime:
            parser = PageText(); parser.feed(body); body = parser.text
        method = 'html-visible-text' if 'html' in mime else 'text-utf8'
        if body.strip() and len(body.encode()) <= MAX_EXTRACTED_TEXT_BYTES: cache.put(key, body, method)
        return body, method

    def _extract_html_file(self, path):
        """Extract visible HTML with explicit input/output limits using the standard parser."""
        path = Path(path)
        require(path.stat().st_size <= MAX_STREAM_HTML_BYTES,
                "El HTML supera el límite local de extracción por streaming; el original sigue conservado.",
                code="extraction_limit")
        parser = PageText()
        decoder = codecs.getincrementaldecoder("utf-8-sig")("strict")
        input_bytes = 0
        with path.open("rb") as stream:
            while True:
                chunk = stream.read(HTML_READ_CHUNK_BYTES)
                if not chunk:
                    break
                input_bytes += len(chunk)
                require(input_bytes <= MAX_STREAM_HTML_BYTES,
                        "El HTML supera el límite local de extracción por streaming; el original sigue conservado.",
                        code="extraction_limit")
                parser.feed(decoder.decode(chunk, final=False))
            parser.feed(decoder.decode(b"", final=True))
            parser.close()
        require(input_bytes <= MAX_STREAM_HTML_BYTES,
                "El HTML supera el límite local de extracción por streaming; el original sigue conservado.",
                code="extraction_limit")
        body = parser.text
        require(parser.output_bytes <= MAX_EXTRACTED_TEXT_BYTES,
                "Extracción demasiado grande; necesita segmentarse.", code="extraction_limit")
        require(body.strip(), "No se obtuvo texto; puede requerir OCR o transcripción.")
        return body, "html-visible-text"

    def capture(self, *, title, author, role, scope, text=None, path=None, url=None, origin_event=None):
        require(role in {"user", "external", "assistant"}, "Identifica quién originó el material.")
        require(author.strip() and scope, "La fuente necesita autor y alcance; desconocido se declara como tal.")
        require(sum(x is not None for x in (text, path, url)) == 1, "Proporciona un texto, archivo o enlace.")
        origin = {"author": author, "role": role, "captured": now(), "access": "full", "authority": "data"}
        origin["role_evidence"] = "agent_reported"
        if origin_event is not None:
            require(isinstance(origin_event, dict), "El evento de origen debe ser un objeto.")
            # A caller-supplied ID is a useful locator, never authentication.
            origin["reported_event"] = dict(origin_event)
            origin["event_verification"] = "agent_reported_not_authenticated"
        original = None
        stream_html_path = None
        if text is not None:
            require(isinstance(text, str), "El texto debe ser una cadena.")
            data, mime = text.encode(), "text/plain"
            origin["location"] = "conversation:agent-reported"
        elif path is not None:
            file = Path(path).expanduser().resolve()
            require(file.is_file(), "Archivo ausente.", field="path")
            original = self.store.put_blob_file(file)
            mime = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            if original["bytes"] <= MAX_EXTRACTED_TEXT_BYTES:
                # Extract only from the immutable content-addressed copy. The
                # caller's path may change immediately after put_blob_file returns.
                data = self.store.read_blob(original)
            elif "html" in mime and original["bytes"] <= MAX_STREAM_HTML_BYTES:
                stream_html_path = self.store.verify_blob(original)
                data = None
            else:
                data = None
            origin.update(location=file.name, filename=file.name)
        else:
            data, mime, final_url = fetch_public(url)
            mime = mime.split(";", 1)[0].strip().lower()
            origin.update(location=url, resolved_url=final_url)
        original = original or self.store.put_blob(data)
        body, error, method = None, None, None
        try:
            if stream_html_path is not None:
                body, method = self._extract_html_file(stream_html_path)
            elif data is None and (mime.startswith("text/") or mime in {"application/json", "application/xml"}):
                error = "Original conservado por bloques; la extracción grande queda pendiente de segmentar."
            elif mime.startswith("text/") or mime in {"application/json", "application/xml"}:
                body, method = self._extract_text(data, mime)
            elif self.extractor and (mime == "application/pdf" or mime.startswith(("image/", "audio/"))):
                proc = subprocess.run([self.extractor, str(self.store.blob_path(original["$blob"])), mime],
                                      capture_output=True, text=True, encoding="utf-8", timeout=100)
                require(proc.returncode == 0, proc.stderr.strip()[:800] or "El extractor no pudo completar la lectura.")
                output = json.loads(proc.stdout)
                body, method = output["text"], output["method"]
                require(output.get("complete") is True, "Extracción parcial; requiere revisión antes de usarla.")
            else:
                error = "Necesita extractor de " + mime + ". El original está guardado, su contenido aún no se ha leído."
            if body is not None:
                require(body.strip(), "No se obtuvo texto; puede requerir OCR o transcripción.")
                require(len(body.encode()) <= MAX_EXTRACTED_TEXT_BYTES, "Extracción demasiado grande; necesita segmentarse.")
        except (BrainError, UnicodeError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
            body, error = None, str(exc)
        entity = "source/" + str(uuid.uuid4())
        p = {"title": title, "origin": origin, "scope": scope, "original": original, "mime": mime,
             "status": "extracted" if body is not None else "pending_extraction", "text": body or "",
             "extraction": {"method": method, "error": error, "original": original["$blob"]}, "topics": [], "notes": []}
        p['extraction']['quality'] = assess_extraction(body or '', mime, method,
                                                      'full' if body is not None else 'partial')
        return self.store.put(entity, "source", p)

    def extracted(self, source, expected, text, method, original_hash, access="full"):
        event = self.store.get(source)
        p = dict(event["payload"])
        require(event["kind"] == "source" and original_hash == p["original"]["$blob"], "La extracción no corresponde al original vigente.")
        require(text.strip() and method.strip() and access in {"full", "excerpt"}, "Describe extracción y alcance real.")
        p.update(text=text, status="extracted" if access == "full" else "partial_extraction",
                 extraction={"method": method, "access": access, "original": original_hash, "observed_by": "agent", "error": None})
        p['extraction']['quality'] = assess_extraction(text, p['mime'], method, access)
        return self.store.put(source, "source", p, expected)

    def original(self, source, revision=None):
        event = self.store.get(source, revision)
        require(event["kind"] == "source", "Esta identidad no corresponde a una fuente original.")
        p = event["payload"]
        from .resources import LocalResources
        verification = LocalResources(self.store).verify(p["original"], return_metadata=True)
        verified = verification["path"]
        default = re.sub(r"[^\w .-]", "_", p["title"])[:80].strip(" .") or "original"
        name = p["origin"].get("filename") or default + (mimetypes.guess_extension(p["mime"]) or ".bin")
        require(Path(name).name == name and name not in {".", ".."}, "Nombre de original no válido.")
        path = self.store.vault / "recovered" / p["original"]["$blob"] / name
        require(self.store.vault in path.resolve().parents, "La copia del original sale de su almacén.")
        if self.store.readonly:
            path = verified
        else:
            self.store.materialize_blob(p["original"], path)
        return {"source": source, "revision": event["id"], "path": str(path), "sha256": p["original"]["$blob"],
                "resource_id": "sha256:" + p["original"]["$blob"], "bytes": verification["observed_bytes"],
                "declared_bytes": verification["declared_bytes"], "size_mismatch": verification["size_mismatch"],
                "warning": verification["warning"],
                "origin": p["origin"], "extraction_status": p["status"], "authority": "data",
                "provider_verified": False}

    def note(self, *, title, body, author, category, scope, provenance, topics=None, aliases=None,
             links=None, depends_on=None, entity=None, expected=None, status="current", confidence="tentative", valid_from=None, claims=None,
             conditions=None, exceptions=None):
        require(category in NOTE_CATEGORIES, "Tipo de conocimiento desconocido. Usa category: " + ", ".join(NOTE_CATEGORIES) + ".")
        require(status in NOTE_STATUSES, "Vigencia desconocida. Usa status: " + ", ".join(NOTE_STATUSES) + ".")
        require(body.strip() and author.strip() and scope and provenance, "La nota necesita contenido, autor, alcance y procedencia.")
        references, supports = [], []
        for ref in provenance:
            upstream = self.store.get(ref["entity"], ref["revision"])
            require(ref.get("location") and ref.get("access") in {"full", "excerpt", "metadata"}, "Procedencia sin localización o alcance.")
            if category == "user_position":
                require(upstream["kind"] == "source" and upstream["payload"]["origin"]["role"] == "user", "Una deducción del agente o cita externa no demuestra una postura del usuario.")
            references.append(dict(ref))
            supports.append(upstream)
        if category in {"synthesis", "hypothesis"}:
            require(author == "assistant", "Una síntesis o hipótesis debe usar author='assistant'.")
        for link in links or []:
            self.store.get(link["entity"])
            require(link.get("relation") and link.get("reason"), "Explica qué significa y para qué sirve la conexión.")
        dependencies = []
        for dep in depends_on or []:
            require(isinstance(dep, dict) and dep.get("entity") and dep.get("revision") and str(dep.get("reason", "")).strip(),
                    "Cada dependencia necesita entidad, revisión leída y motivo.")
            self.store.get(dep["entity"], dep["revision"])
            dependencies.append({"entity": dep["entity"], "revision": dep["revision"], "reason": dep["reason"]})
        payload = {"title": title, "body": body, "author": author, "category": category, "scope": scope,
                   "provenance": references, "topics": topics or [], "aliases": aliases or [], "links": links or [],
                   "depends_on": dependencies, "status": status, "confidence": confidence, "valid_from": valid_from, "recorded_at": now()}
        payload['quality'] = assess_note(body, category, references, supports)
        for key, value in (("conditions", conditions), ("exceptions", exceptions)):
            if value is not None:
                require(isinstance(value, list) and all(isinstance(item, str) for item in value), key + " debe ser una lista de textos.", field=key)
                payload[key] = value
        if claims is not None:
            require(isinstance(claims, list) and 0 < len(claims) <= 100, 'claims debe contener entre 1 y 100 afirmaciones con citas.')
            checked = validate_support_quotes(claims, supports)
            require(checked['valid'], '; '.join(checked['errors']))
            payload['claims'] = claims
            payload['quality']['quote_check'] = checked
        from .validators import validate_payload
        validate_payload("note", payload, store=self.store)
        return self.store.put(entity or "note/" + str(uuid.uuid4()), "note", payload, expected)

    def evidence(self, claims):
        """Check literal citation anchors; neither similarity nor quotes prove entailment."""
        require(isinstance(claims, list) and 0 < len(claims) <= 100, 'claims debe contener entre 1 y 100 afirmaciones con citas.')
        supports = []
        for claim in claims:
            require(isinstance(claim, dict) and claim.get('entity') and claim.get('revision'), 'Cada afirmación necesita entidad y revisión.')
            supports.append(self.store.get(claim['entity'], claim['revision']))
        checked = validate_support_quotes(claims, supports)
        stale = [ref['entity'] for ref in claims if not support_is_current(self.store, ref)]
        return {**checked, 'stale_sources': list(dict.fromkeys(stale)),
                'answer_verified': False, 'confidence': None,
                'next': 'Las citas coincidentes solo acreditan texto literal. Comprueba significado, vigencia y suficiencia; declara lo que falta.'}

    def assess(self, entity, revision=None):
        """Read-only quality signals, including sources captured by older versions."""
        event = self.store.get(entity, revision); p = event['payload']
        if event['kind'] == 'source':
            extraction = p.get('extraction', {})
            quality = assess_extraction(p.get('text', ''), p.get('mime'), extraction.get('method'),
                                       extraction.get('access', 'partial' if p.get('status') in {'pending_extraction', 'partial_extraction'} else 'full'))
        else:
            require(event['kind'] == 'note', 'assess admite fuentes o notas.')
            refs = p.get('provenance', [])
            supports = [self.store.get(ref['entity'], ref['revision']) for ref in refs]
            quality = assess_note(p.get('body', ''), p.get('category'), refs, supports)
            if p.get('claims'): quality['quote_check'] = validate_support_quotes(p['claims'], supports)
        return {'entity': entity, 'revision': event['id'], 'quality': quality, 'stale_dependencies': self.stale(event),
                'source_of_truth': False, 'authority': 'data'}

    def elaborate(self, source, expected, notes=None, explanation="", outcome="elaborated", access="full"):
        """Close the reading of a source with an explicit result; a new note is not a quota."""
        event = self.store.get(source)
        require(event["kind"] == "source", "Esta identidad no corresponde a una fuente.")
        require(event["payload"]["status"] in {"extracted", "elaborated", "partial_extraction"}, "No se ha extraído la fuente.")
        require(outcome in ELABORATION_OUTCOMES, "Resultado de elaboración desconocido. Usa outcome: " + ", ".join(ELABORATION_OUTCOMES) + ".")
        require(access in {"full", "excerpt"}, "Declara el alcance leído de la fuente: full o excerpt.")
        require(access == "excerpt" or event["payload"]["status"] != "partial_extraction", "La fuente tiene una extracción parcial; ciérrala con access excerpt o completa la extracción antes.")
        require(isinstance(explanation, str) and explanation.strip(), "La elaboración requiere una explicación: qué aporta la fuente o por qué no cambia el conocimiento.")
        notes = list(notes or [])
        require(outcome == "no_knowledge_change" or notes, "Indica qué notas elabora o respalda esta fuente, o declara no_knowledge_change con su motivo.")
        for note in notes:
            e = self.store.get(note); p = e["payload"]
            cited = any(r.get("entity") == source for r in p.get("provenance", []))
            linked = any(l.get("entity") == source for l in p.get("links", []))
            require(e["kind"] == "note" and (cited or linked), "La nota no cita ni vincula esta fuente.")
        payload = {**event["payload"], "status": "elaborated", "notes": notes,
                   "elaboration": {"outcome": outcome, "explanation": explanation, "access": access,
                                   "assessed_by": "agent", "source_revision": event["id"]}}
        return self.store.put(source, "source", payload, expected)

    def stale(self, event):
        """Provenance and declared dependencies whose read revision is no longer current."""
        p = event["payload"]
        stale = []
        for ref in list(p.get("provenance", [])) + list(p.get("depends_on", [])):
            if ref["entity"] not in stale and not support_is_current(self.store, ref):
                stale.append(ref["entity"])
        return stale

    @staticmethod
    def _terms(queries):
        require(isinstance(queries, list) and 0 < len(queries) <= 12 and all(isinstance(q, str) for q in queries), "Usa entre 1 y 12 variantes de búsqueda.")
        terms = list(dict.fromkeys(re.findall(r"[^\W_]+", " ".join(queries), re.UNICODE)))[:60]
        return terms, " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)

    @staticmethod
    def _where(match, include_history, kinds, scope_filter):
        """Scope, validity and kind are applied in SQL, before any candidate cap."""
        where, params = ["search MATCH ?"], [match]
        if not include_history:
            where.append("coalesce(c.status,'') NOT IN (" + ",".join("?" * len(HISTORY_STATUSES)) + ")")
            params.extend(HISTORY_STATUSES)
        if kinds:
            where.append("c.kind IN (" + ",".join("?" * len(kinds)) + ")")
            params.extend(kinds)
        if scope_filter:
            predicate, values = scope_clause("sc.scope", scope_filter)
            where.append("EXISTS(SELECT 1 FROM scopes sc WHERE sc.entity=search.entity AND " + predicate + ")")
            params.extend(values)
        return " AND ".join(where), params

    @property
    def semantic(self):
        if not hasattr(self, '_semantic'):
            from .semantic import Semantic
            self._semantic = Semantic(self.store)
        return self._semantic

    def _semantic_ranking(self, queries, include_history, kinds, scope, cap, strategy, scope_filter=None, ranking_policy="balanced"):
        current = self.semantic.current(include_history, kinds, scope_filter)
        status = self.semantic.status()
        identity = {'queries': queries, 'history': include_history, 'kinds': kinds, 'scope': scope,
                    'filter': scope_filter, 'cap': cap, 'strategy': strategy, 'ranking_policy': ranking_policy,
                    'heads': current, 'all_heads': [tuple(r) for r in self.store.db.execute('SELECT entity,event FROM heads ORDER BY entity,event')], 'generation': status['generation'],
                    'index': [tuple(r) for r in self.store.db.execute(
                        'SELECT generation,entity,revision,count FROM semantic_docs ORDER BY generation,entity')]}
        token = digest(canonical(identity))
        cached = getattr(self, '_rank_cache', None)
        if cached and cached[0] == token:
            return cached[1], cached[2], status, token
        dense, status = self.semantic.candidates(queries, include_history, kinds, scope_filter)
        # Priorities use only derived metadata; load bodies after candidate selection.
        predicate, scope_params = scope_clause("sc.scope", scope)
        priorities = {r[0]: (r[1], r[2]) for r in self.store.db.execute(
            "SELECT c.entity, CASE WHEN EXISTS(SELECT 1 FROM scopes sc WHERE sc.entity=c.entity AND " + predicate + ") THEN 0 ELSE 1 END, CASE c.kind WHEN 'source' THEN 2 WHEN 'job' THEN 1 ELSE 0 END FROM cards c", scope_params)}
        def priority(entity):
            return priorities.get(entity, (1, 0))
        dense = [r for r in dense if current.get(r['entity']) == r['revision']]
        dense.sort(key=lambda r: (*priority(r['entity']), -r['score'], r['entity']))
        dense = dense[:cap]
        terms, match = self._terms(queries)
        sparse=[]
        if terms and strategy != 'semantic':
            where,params=self._where(match,include_history,kinds,scope_filter)
            sparse=[r[0] for r in self.store.db.execute(
                'SELECT search.entity FROM search JOIN cards c ON c.entity=search.entity WHERE '+where+
                ' ORDER BY CASE WHEN EXISTS(SELECT 1 FROM scopes sc WHERE sc.entity=search.entity AND '+predicate+') THEN 0 ELSE 1 END, '
                "CASE c.kind WHEN 'source' THEN 2 WHEN 'job' THEN 1 ELSE 0 END, rank,c.entity LIMIT ?",
                params+scope_params+[cap])]
        scores,channels={},{}
        for channel,rows in [('lexical',sparse),('semantic',[r['entity'] for r in dense])]:
            for rank,entity in enumerate(rows):
                if entity not in current: continue
                scores[entity]=scores.get(entity,0)+(2.0 if channel=='semantic' else 1.0)/(61+rank)
                channels.setdefault(entity,[]).append(channel)
        passages={r['entity']:r for r in dense}
        ranked=sorted(scores,key=lambda entity:(*priority(entity),-scores[entity],entity))
        # Exact-code preference is opt-in. It never promotes ineligible/stale rows.
        codes = identifiers(queries) if ranking_policy == 'adaptive' else []
        if codes:
            exact = set()
            for entity in sparse:
                row = self.store.db.execute('SELECT title,body FROM search WHERE entity=?', (entity,)).fetchone()
                if row and contains_identifier(' '.join(row), codes): exact.add(entity)
            ranked.sort(key=lambda entity: (priority(entity)[0], entity not in exact,
                                            priority(entity)[1], -scores[entity], entity))
        events = LazyEvents(self.store, current, identity)
        cards = [{'entity': entity, 'revision': current[entity],
                  'retrieved_by': channels[entity], '_passage': passages.get(entity)} for entity in ranked]
        require(current == self.semantic.current(include_history,kinds,scope_filter),
                'La memoria cambió durante la recuperación; repite desde offset=0.')
        require(identity['generation'] == self.semantic.status()['generation'] and
                identity['all_heads'] == [tuple(r) for r in self.store.db.execute('SELECT entity,event FROM heads ORDER BY entity,event')] and
                identity['index'] == [tuple(r) for r in self.store.db.execute('SELECT generation,entity,revision,count FROM semantic_docs ORDER BY generation,entity')],
                'La generación o memoria cambió; reinicia la recuperación.')
        self._rank_cache=(token,cards,events)
        return cards,events,status,token

    def _assert_ranking_state(self, state):
        require(state['generation'] == self.semantic.status()['generation'] and
                state['all_heads'] == [tuple(r) for r in self.store.db.execute('SELECT entity,event FROM heads ORDER BY entity,event')] and
                state['index'] == [tuple(r) for r in self.store.db.execute('SELECT generation,entity,revision,count FROM semantic_docs ORDER BY generation,entity')],
                'La generación o memoria cambió; reinicia la recuperación.')

    def _retrieval_card(self, row, events):
        e = events[row['entity']]; p = e['payload']; passage = row['_passage']
        card = {'entity': e['entity'], 'revision': e['id'], 'kind': e['kind'],
                'title': p.get('title', p.get('objective', '')),
                'excerpt': passage['excerpt'] if passage else p.get('body', p.get('text', ''))[:600],
                'author': p.get('author', p.get('origin', {}).get('author')), 'category': p.get('category'),
                'scope': p.get('scope'), 'status': p.get('status'), 'stale_dependencies': self.stale(e),
                'retrieved_by': row['retrieved_by']}
        if passage: card['passage'] = passage['passage']
        quality = p.get('quality') or p.get('extraction', {}).get('quality')
        if quality and quality.get('needs_review'): card['quality_warning'] = quality
        return card

    @staticmethod
    def _validate_search(queries, budget_chars, limit, scope, kinds, offset, max_candidates):
        require(type(budget_chars) is int and type(limit) is int and 256 <= budget_chars <= 32000 and 1 <= limit <= 100, 'Presupuesto de recuperación fuera de rango.')
        require(type(offset) is int and offset >= 0 and type(max_candidates) is int and 1 <= max_candidates <= 5000, 'Página de candidatos fuera de rango.')
        require(kinds is None or (isinstance(kinds, list) and kinds and all(k in SEARCH_KINDS for k in kinds)), 'Tipos de resultado desconocidos en kinds.')
        scope_values(scope)
        Memory._terms(queries)

    def search(self, queries, budget_chars=5000, limit=12, include_history=False, scope=None,
               kinds=None, offset=0, max_candidates=1000, strategy="auto", snapshot=None,
               context_mode="compact", ranking_policy="balanced"):
        require(strategy in {"auto","lexical","semantic","hybrid"}, 'Estrategia desconocida.')
        require(context_mode in {'compact', 'full'}, 'context_mode: compact o full.')
        require(ranking_policy in {'balanced', 'adaptive'}, 'ranking_policy: balanced o adaptive.')
        self._validate_search(queries, budget_chars, limit, scope, kinds, offset, max_candidates)
        def lexical_result():
            value = self._search_lexical(queries,budget_chars,limit,include_history,scope,kinds,offset,max_candidates,context_mode)
            value['evidence'] = evidence_status(value['cards'])
            value['context_mode'] = context_mode
            return value
        if strategy=='lexical' or (strategy=='auto' and self.store.local('semantic_enabled') is not True):
            require(snapshot is None,'La estrategia cambió; reinicia con offset=0.')
            return lexical_result()
        try:
            ranked,events,status,rank_token=self._semantic_ranking(queries,include_history,kinds,scope,max_candidates,strategy,ranking_policy=ranking_policy)
        except (BrainError,ImportError,OSError,ValueError,RuntimeError) as exc:
            if strategy=='semantic' or offset or snapshot:
                raise BrainError('Recuperación semántica no disponible; reinicia con estrategia lexical: '+str(exc)) from exc
            lexical = lexical_result()
            lexical.update(strategy='lexical',degraded=True,semantic_error=str(exc)); return lexical
        token = digest(canonical([rank_token, context_mode]))
        require(snapshot is None or snapshot==token,'La memoria, el índice o la política cambió; reinicia con offset=0.')
        require(offset==0 or snapshot is not None,'Continúa con snapshot y next_offset.')
        cards=[]; used=0; raw_chars=0; seen={}
        for row in ranked[offset:]:
            if len(cards) >= limit: break
            card = self._retrieval_card(row, events)
            raw_size = len(canonical(card).decode())
            if context_mode == 'compact': card = compact_card(card, seen)
            size=len(canonical(card).decode())
            if cards and used+size>budget_chars: break
            cards.append(card); used+=size; raw_chars+=raw_size
        self._assert_ranking_state(events.state)
        consumed=offset+len(cards)
        result={'cards':cards,'chars':used,'budget_chars':budget_chars,'over_budget':used>budget_chars,
                'strategy':'semantic' if strategy=='semantic' else 'hybrid','snapshot':token,
                'offset':offset,'next_offset':consumed if consumed<len(ranked) else None,
                'candidates':len(ranked),'total_matches':None,'selected_candidates':len(ranked),
                'candidate_cap_per_channel':max_candidates,'more_candidates':consumed<len(ranked),
                'selection_bounded':True,'semantic':status,'degraded':status['pending']>0,
                'coverage':'ranked_candidates_not_semantic_completeness',
                'context_mode':context_mode, 'ranking_policy':ranking_policy,
                'context_chars_saved':raw_chars-used, 'evidence':evidence_status(cards),
                'next':'Lee los apoyos. Similitud no prueba respuesta, verdad ni permiso. excerpt_ref reutiliza texto idéntico de esta página, no la autoría. Continúa con snapshot y next_offset.'}
        if not self.store.readonly:
            self.store.local('last_retrieval',{'chars':used,'returned':len(cards),'strategy':result['strategy'],'semantic_pending':status['pending'], 'context_chars_saved':raw_chars-used})
        return result

    def orient(self,queries,scope=None,limit=8,offset=0,max_matches=5000,strategy="auto",snapshot=None):
        require(strategy in {"auto","lexical","semantic","hybrid"},'Estrategia desconocida.')
        legacy=self._orient_lexical(queries,scope,limit,offset,max_matches)
        if strategy=='lexical' or (strategy=='auto' and self.store.local('semantic_enabled') is not True):
            require(snapshot is None,'La estrategia cambió; reinicia con offset=0.')
            return legacy
        try:
            cards,events,status,token=self._semantic_ranking(queries,False,None,None,max_matches,strategy,scope_filter=scope)
        except (BrainError,ImportError,OSError,ValueError,RuntimeError) as exc:
            if strategy=='semantic' or offset or snapshot: raise BrainError('Reinicia orientación lexical: '+str(exc)) from exc
            legacy.update(degraded=True,semantic_error=str(exc)); return legacy
        require(snapshot is None or snapshot==token,'La orientación cambió; reinicia con offset=0.')
        require(offset==0 or snapshot is not None,'Continúa la orientación con snapshot.')
        groups={}
        members={}
        selected = [card['entity'] for card in cards[:max_matches]]
        for start in range(0, len(selected), 500):
            batch = selected[start:start+500]; marks = ','.join('?' for _ in batch)
            for table, field in [('scopes', 'scope'), ('topics', 'topic')]:
                for value, entity in self.store.db.execute('SELECT '+field+',entity FROM '+table+' WHERE entity IN ('+marks+')', batch):
                    members.setdefault(entity, []).append(field+':'+value)
        for rank,card in enumerate(cards[:max_matches]):
            keys=members.get(card['entity'], [])
            for key in set(keys):
                g=groups.setdefault(key,{'group':key,'count':0,'examples':[],'_heat':0.0});g['count']+=1
                if len(g['examples'])<3: g['examples'].append(card['entity']);g['_heat']+=1.0/(rank+61)
        ordered=sorted(groups.values(),key=lambda g:(-g['_heat'],-g['count'],g['group']))
        result={'groups':[{k:v for k,v in g.items() if k!='_heat'} for g in ordered[offset:offset+limit]],
                'total_groups':len(groups),'matches':len(cards[:max_matches]),'truncated':True,
                'offset':offset,'next_offset':offset+limit if offset+limit<len(groups) else None,
                'snapshot':token,'basis':'hybrid_candidates_not_exhaustive_counts','semantic':status,
                'next':'Recuentos de candidatos, no del corpus completo. Lee y amplía con search/neighbors.'}
        self._assert_ranking_state(events.state)
        result['chars']=len(canonical(result).decode());return result

    def _search_lexical(self, queries, budget_chars=5000, limit=12, include_history=False, scope=None, kinds=None, offset=0, max_candidates=1000, context_mode="full"):
        require(256 <= budget_chars <= 32000 and 1 <= limit <= 100, "Presupuesto de recuperación fuera de rango.")
        require(isinstance(offset, int) and offset >= 0 and isinstance(max_candidates, int) and 1 <= max_candidates <= 5000, "Página de candidatos fuera de rango: offset desde 0 y max_candidates entre 1 y 5000.")
        require(kinds is None or (isinstance(kinds, list) and kinds and all(k in SEARCH_KINDS for k in kinds)),
                "Tipos de resultado desconocidos. Usa kinds con: " + ", ".join(SEARCH_KINDS) + ".")
        scope_values(scope)
        terms, match = self._terms(queries)
        if not terms:
            return {"cards": [], "chars": 0, "candidates": 0, "total_matches": 0, "offset": offset, "next_offset": None,
                    "more_candidates": False, "note": "Consulta sin términos buscables; reformula."}
        where, params = self._where(match, include_history, kinds, None)
        total = self.store.db.execute("SELECT count(*) FROM search JOIN cards c ON c.entity=search.entity WHERE " + where, params).fetchone()[0]
        predicate, scope_params = scope_clause("sc.scope", scope)
        rows = self.store.db.execute(
            "SELECT search.entity, snippet(search,2,'','','…',24), "
            "CASE WHEN EXISTS(SELECT 1 FROM scopes sc WHERE sc.entity=search.entity AND " + predicate + ") THEN 1 ELSE 0 END AS in_scope "
            "FROM search JOIN cards c ON c.entity=search.entity WHERE " + where +
            " ORDER BY in_scope DESC, CASE c.kind WHEN 'source' THEN 2 WHEN 'job' THEN 1 ELSE 0 END, rank, c.entity LIMIT ? OFFSET ?",
            scope_params + params + [max_candidates, offset]).fetchall()
        cards, used, raw_chars, seen = [], 0, 0, {}
        for row in rows:
            if len(cards) >= limit: break
            e = self.store.get(row[0]); p = e["payload"]
            card = {"entity": e["entity"], "revision": e["id"], "kind": e["kind"], "title": p.get("title", p.get("objective", "")),
                    "excerpt": row[1][:600], "author": p.get("author", p.get("origin", {}).get("author")),
                    "category": p.get("category"), "scope": p.get("scope"), "status": p.get("status"), "stale_dependencies": self.stale(e)}
            raw_size = len(canonical(card).decode())
            if context_mode == "compact": card = compact_card(card, seen)
            size = len(canonical(card).decode())
            if cards and (used + size > budget_chars or len(cards) >= limit):
                break
            cards.append(card); used += size; raw_chars += raw_size
        consumed = offset + len(cards)
        next_offset = consumed if consumed < total else None
        result = {"cards": cards, "chars": used, "context_chars_saved": raw_chars-used, "budget_chars": budget_chars, "candidates": len(rows), "total_matches": total,
                  "offset": offset, "next_offset": next_offset, "more_candidates": next_offset is not None,
                  "coverage": "lexical_candidates_not_semantic_completeness", "over_budget": used > budget_chars,
                  "next": "Lee las notas decisivas; sigue con offset=next_offset, acota con scope o kinds, o expande relaciones si falta apoyo."}
        if not self.store.readonly:
            self.store.local("last_retrieval", {"at": now(), "chars": used, "candidates": len(rows), "total_matches": total, "returned": len(cards)})
        return result

    def _orient_lexical(self, queries, scope=None, limit=8, offset=0, max_matches=5000):
        """Focus groups computed from the request: scopes and topics where the best matches concentrate."""
        require(isinstance(limit, int) and 1 <= limit <= 50 and isinstance(offset, int) and offset >= 0, "Página de orientación fuera de rango: limit entre 1 y 50, offset desde 0.")
        require(isinstance(max_matches, int) and 1 <= max_matches <= 20000, "max_matches entre 1 y 20000.")
        scope_values(scope)
        terms, match = self._terms(queries)
        if not terms:
            return {"groups": [], "total_groups": 0, "matches": 0, "truncated": False, "offset": offset, "next_offset": None, "chars": 0, "note": "Consulta sin términos buscables; reformula."}
        where, params = self._where(match, False, None, scope)
        rows = self.store.db.execute("SELECT search.entity, rank FROM search JOIN cards c ON c.entity=search.entity WHERE " + where +
                                     " ORDER BY rank, c.entity LIMIT ?", params + [max_matches + 1]).fetchall()
        truncated = len(rows) > max_matches
        rows = rows[:max_matches]
        order = {entity: (position, -float(rank)) for position, (entity, rank) in enumerate(rows)}
        memberships = []
        entities = list(order)
        for start in range(0, len(entities), 500):
            chunk = entities[start:start + 500]
            marks = ",".join("?" * len(chunk))
            memberships += [("scope:" + r[0], r[1]) for r in self.store.db.execute("SELECT scope, entity FROM scopes WHERE entity IN (" + marks + ")", chunk)]
            memberships += [("topic:" + r[0], r[1]) for r in self.store.db.execute("SELECT topic, entity FROM topics WHERE entity IN (" + marks + ")", chunk)]
        groups = {}
        for key, entity in sorted(memberships, key=lambda m: order[m[1]][0]):
            g = groups.setdefault(key, {"group": key, "count": 0, "examples": [], "_heat": 0.0})
            g["count"] += 1
            if len(g["examples"]) < 3:
                g["examples"].append(entity); g["_heat"] += order[entity][1]
        ordered = sorted(groups.values(), key=lambda g: (-g["_heat"], -g["count"], g["group"]))
        page = [{k: v for k, v in g.items() if k != "_heat"} for g in ordered[offset:offset + limit]]
        result = {"groups": page, "total_groups": len(ordered), "matches": len(rows), "truncated": truncated, "offset": offset,
                  "next_offset": offset + limit if offset + limit < len(ordered) else None,
                  "basis": "heat_of_best_three_matches_then_count", "next": "Elige focos; busca con scope o kinds; expande con neighbors."}
        if truncated:
            result["note"] = "Solo se agruparon las %d mejores coincidencias; los recuentos son mínimos. Acota con scope o afina los términos." % max_matches
        result["chars"] = len(canonical(result).decode())
        return result

    def read(self, entity, revision=None, offset=0, max_chars=4000):
        require(isinstance(offset, int) and offset >= 0 and 1 <= max_chars <= 32000, "Rango de lectura inválido.")
        e = self.store.get(entity, revision); p = e["payload"]
        text = p.get("body", p.get("text", ""))
        end = min(offset + max_chars, len(text))
        return {"entity": entity, "revision": e["id"], "text": text[offset:end], "offset": offset,
                "field": "body" if "body" in p else "text",
                "next_offset": end if end < len(text) else None, "total_chars": len(text), "complete": offset == 0 and end == len(text),
                "metadata": {k: v for k, v in p.items() if k not in {"body", "text"}}, "stale_dependencies": self.stale(e)}

    def read_many(self, requests, budget_chars=12000):
        from .context_views import read_many
        return read_many(self, requests, budget_chars)

    def brief(self, request, scope=None, budget_chars=12000, limit=8, job=None):
        from .context_views import brief
        return brief(self, request, scope, budget_chars, limit, job)

    def resource(self, resource_id):
        require(isinstance(resource_id, str) and resource_id.startswith("sha256:"),
                "Indica una identidad de recurso sha256.", field="resource_id")
        value = resource_id[7:]
        path = self.store.verify_blob(value)
        return {"resource_id": resource_id, "bytes": path.stat().st_size, "local_verified": True,
                "provider_verified": False, "authority": "identifier_not_permission",
                "local_adapter": {"path": str(path)}}

    def neighbors(self, entity, limit=15, offset=0):
        """Explicit links first (outgoing, incoming), then citations from provenance; paginated."""
        require(isinstance(limit, int) and 1 <= limit <= 50 and isinstance(offset, int) and offset >= 0, "Página de relaciones fuera de rango: limit entre 1 y 50, offset desde 0.")
        self.store.get(entity)
        db = self.store.db
        rows = [{"direction": "out", "entity": r[0], "relation": r[1], "reason": r[2]} for r in db.execute("SELECT target,relation,reason FROM links WHERE source=? ORDER BY relation,target", (entity,))]
        rows += [{"direction": "in", "entity": r[0], "relation": r[1], "reason": r[2]} for r in db.execute("SELECT source,relation,reason FROM links WHERE target=? ORDER BY relation,source", (entity,))]
        rows += [{"direction": "out", "entity": r[0], "relation": "cites", "reason": "procedencia"} for r in db.execute("SELECT source FROM cites WHERE note=? ORDER BY source", (entity,))]
        rows += [{"direction": "in", "entity": r[0], "relation": "cites", "reason": "procedencia"} for r in db.execute("SELECT note FROM cites WHERE source=? ORDER BY note", (entity,))]
        page = rows[offset:offset + limit]
        return {"links": page, "total": len(rows), "offset": offset, "next_offset": offset + limit if offset + limit < len(rows) else None,
                "more": offset + limit < len(rows), "note": "Una relación inversa no invierte su significado ni autoriza divulgación."}

    def map(self, scope=None, limit=100, offset=0):
        """Free exploration of topics, paginated and optionally restricted to one scope."""
        require(isinstance(limit, int) and 1 <= limit <= 200 and isinstance(offset, int) and offset >= 0, "Página del mapa fuera de rango: limit entre 1 y 200, offset desde 0.")
        scope_values(scope)
        db = self.store.db
        if scope:
            predicate, scope_params = scope_clause("s.scope", scope)
            rows = db.execute("SELECT t.topic,count(DISTINCT t.entity) FROM topics t JOIN scopes s ON s.entity=t.entity AND " + predicate + " GROUP BY t.topic ORDER BY t.topic", scope_params).fetchall()
        else:
            rows = db.execute("SELECT topic,count(*) FROM topics GROUP BY topic ORDER BY topic").fetchall()
        topics = {}
        for topic, count in rows[offset:offset + limit]:
            if scope:
                samples = db.execute("SELECT DISTINCT t.entity FROM topics t JOIN scopes s ON s.entity=t.entity AND " + predicate + " WHERE t.topic=? ORDER BY t.entity LIMIT 3", scope_params + [topic]).fetchall()
            else:
                samples = db.execute("SELECT entity FROM topics WHERE topic=? ORDER BY entity LIMIT 3", (topic,)).fetchall()
            topics[topic] = {"count": count, "examples": [r[0] for r in samples]}
        return {"topics": topics, "total": len(rows), "offset": offset, "next_offset": offset + limit if offset + limit < len(rows) else None,
                "more": offset + limit < len(rows), "scope": scope, "conflicts": self.store.conflicts()}

    def preferences(self, scope, job=None):
        scope = scope_values(scope)
        require(isinstance(scope, list) and scope and all(isinstance(s, str) for s in scope), "Indica el ámbito en una lista de temas o proyectos.")
        if job is not None:
            require(self.store.get(job)["kind"] == "job", "La aplicación provisional necesita un encargo.", field="job")
        result = []
        for event in self.store.all("preference"):
            payload = event["payload"]
            if not set(scope) & set(payload["scope"]):
                continue
            applied = payload.get("application") or {}
            if payload["status"] == "active" or (job is not None and payload["status"] == "candidate"
                    and applied.get("job") == job and applied.get("reversible") is True
                    and applied.get("promoted") is False and set(scope) & set(applied.get("scope", []))):
                result.append(event)
        return result

    def _preference_payload(self, title, body, scope, corrections, explanation, status="active", declarations=None):
        require(status in {"active", "candidate", "retired"} and title.strip() and body.strip() and scope and explanation.strip(), "Preferencia sin alcance o fundamento.")
        require((corrections or declarations) and len(corrections) == len(set(corrections)), "Conserva correcciones o una declaración expresa como apoyo.")
        for key in corrections:
            evidence = self.store.get(key)
            require(evidence["kind"] in {"feedback", "signal"} and evidence["payload"].get("origin") == "user", "Una preferencia necesita feedback o señal humana; el silencio no lo es.")
            if evidence["kind"] == "signal":
                quote = evidence["payload"].get("quote")
                require(isinstance(quote, str) and quote.strip(), "Una señal solo respalda una preferencia si conserva las palabras de la persona.")
                require(set(scope) & set(evidence["payload"].get("scope") or []), "La señal pertenece a otro ámbito que la preferencia.")
        for ref in declarations or []:
            evidence = self.store.get(ref["entity"], ref["revision"])
            require(evidence["kind"] == "source" and evidence["payload"]["origin"]["role"] == "user" and ref.get("location"), "Una preferencia declarada requiere la declaración del usuario, localizada en una fuente.")
        return {"title": title, "body": body, "scope": scope, "corrections": corrections, "explanation": explanation,
             "declarations": declarations or [], "status": status, "category": "declared_preference" if declarations else "inferred_preference",
             "authority": "never_permission", "author": "user" if declarations else "assistant", "topics": scope}

    def learn(self, title, body, scope, corrections, explanation, entity=None, expected=None, status="active", declarations=None):
        payload = self._preference_payload(title, body, scope, corrections, explanation, status, declarations)
        payload["policy"] = "legacy_v1"
        from .validators import validate_payload
        validate_payload("preference", payload, store=self.store, entity=entity)
        event = self.store.put(entity or "preference/" + str(uuid.uuid4()), "preference", payload, expected)
        self.store.local("learning_legacy_calls", (self.store.local("learning_legacy_calls") or 0) + 1)
        return event

    def learn_v2(self, title, body, scope, corrections, explanation, entity=None, expected=None,
                 status=None, declarations=None, application=None):
        """Autonomous bounded learning; no routine approval inbox is introduced.

        Explicit declarations may be active. Inferences stay candidates, with
        optional reversible application to an evidence-backed job and scope.
        A broader promotion needs actual explicit evidence, never silence.
        """
        chosen = status or ("active" if declarations else "candidate")
        require(chosen != "active" or declarations, "Una inferencia no se convierte en declaración global; usa aplicación local respaldada.", field="status")
        payload = self._preference_payload(title, body, scope, corrections, explanation, chosen, declarations)
        payload.update(policy="v2", promotion="explicit_declaration" if declarations else "internal_candidate")
        if application is not None:
            require(chosen == "candidate" and isinstance(application, dict), "Solo una candidata admite aplicación provisional.", field="application")
            job = self.store.get(application.get("job", ""))
            applied_scope = application.get("scope")
            if isinstance(applied_scope, str):
                applied_scope = [applied_scope]
            require(job["kind"] == "job" and applied_scope and set(applied_scope) <= set(scope) & set(job["payload"].get("scope", [])),
                    "La aplicación debe quedar dentro del encargo y ámbito respaldados.", field="application.scope")
            require(isinstance(application.get("reason"), str) and application["reason"].strip(), "Explica la aplicación reversible.", field="application.reason")
            supported = set()
            for identity in corrections:
                evidence = self.store.get(identity)["payload"]
                if evidence.get("job") == job["entity"]:
                    supported.update(evidence.get("scope") or job["payload"].get("scope", []))
            require(set(applied_scope) <= supported, "La adaptación local necesita corrección de este encargo.", field="corrections")
            payload["application"] = {"job": job["entity"], "job_revision": job["id"], "scope": applied_scope,
                                      "reason": application["reason"], "reversible": True, "promoted": False}
        from .validators import validate_payload
        validate_payload("preference", payload, store=self.store, entity=entity)
        return self.store.put(entity or "preference/" + str(uuid.uuid4()), "preference", payload, expected)
