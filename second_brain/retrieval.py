"""Local retrieval views: preserve identities and evidence, reduce repeated text."""
import re

from .store import canonical, digest


class LazyEvents(dict):
    """Materialize only the requested page; revisions belong to a checked snapshot."""
    def __init__(self, store, revisions, state):
        super().__init__()
        self.store, self.revisions, self.state = store, revisions, state

    def __missing__(self, entity):
        event = self.store.get(entity, self.revisions[entity])
        self[entity] = event
        return event


def identifiers(queries):
    """Only explicit mixed alphanumeric codes; ordinary concepts keep balanced RRF."""
    words = re.findall(r'(?<!\w)[\w]+(?:[-.][\w]+)+(?!\w)', ' '.join(queries))
    return list(dict.fromkeys(w for w in words if any(c.isdigit() for c in w)
                             and any(c.isalpha() for c in w)))[:12]


def contains_identifier(text, codes):
    return all(re.search(r'(?<![\w.-])' + re.escape(code) + r'(?![\w.-])', text, re.I)
               for code in codes)


def compact_card(card, seen):
    """Replace exact repeated excerpts, never sources or near-duplicate assertions.

    References point only to a full excerpt earlier in THIS page. Titles, authors,
    revisions, status and provenance locations remain visible for every identity.
    """
    excerpt = card.get('excerpt', '')
    if not excerpt:
        return card
    key = digest(excerpt.encode('utf-8'))
    if key in seen:
        reduced = {**card, 'excerpt': '', 'excerpt_ref': seen[key]}
        if len(canonical(reduced)) < len(canonical(card)):
            return reduced
    else:
        seen[key] = {'entity': card['entity'], 'revision': card['revision']}
    return card


def evidence_status(cards):
    return {'state': 'candidates_unverified' if cards else 'no_candidates',
            'answer_verified': False, 'confidence': None,
            'next': 'Lee el pasaje y comprueba su apoyo. Si falta evidencia, declara la laguna; la similitud no es una probabilidad.'}
