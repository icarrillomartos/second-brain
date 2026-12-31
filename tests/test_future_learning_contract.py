"""Local shape checks for future X4 fixtures; these do not test transport or ingestion."""
import hashlib
import json
import unittest
from pathlib import Path


FIXTURES = Path(__file__).parent / "fixtures" / "future-learning-envelope"


def shape_errors(envelope):
    errors = []
    if envelope.get("schema") != "future-learning-envelope/0":
        errors.append("schema")
    if not envelope.get("id") or not isinstance(envelope.get("origin"), dict):
        errors.append("identity")
    origin = envelope.get("origin", {})
    for key in ("client", "thread", "project", "date", "role", "authentication"):
        if key not in origin:
            errors.append("origin." + key)
    request = envelope.get("request", {})
    if not request.get("requested_by") or not request.get("request_id") or not request.get("authorized_scope"):
        errors.append("request authorization")
    sources = envelope.get("sources", [])
    by_id = {source.get("id"): source for source in sources}
    if len(by_id) != len(sources):
        errors.append("duplicate source id")
    for source in sources:
        if source.get("role") not in {"person_literal", "agent_reported", "external"}:
            errors.append("source role")
        if hashlib.sha256(source.get("text", "").encode("utf-8")).hexdigest() != source.get("sha256"):
            errors.append("source hash")
    for proposal in envelope.get("proposals", []):
        for key in ("id", "title", "body", "scope", "conditions", "citations"):
            if key not in proposal:
                errors.append("proposal." + key)
        conditions = proposal.get("conditions", {})
        if any(key not in conditions for key in ("problem", "tried", "worked", "repeat_when", "not_applicable_when")):
            errors.append("proposal.conditions")
        for citation in proposal.get("citations", []):
            source = by_id.get(citation.get("source_id"))
            if source is None or not citation.get("quote") or citation["quote"] not in source.get("text", ""):
                errors.append("citation")
    return errors


class FutureLearningContractTest(unittest.TestCase):
    def test_valid_fixture_matches_v0_shape_and_literal_citations(self):
        envelope = json.loads((FIXTURES / "v0-valid.json").read_text(encoding="utf-8"))
        self.assertEqual(shape_errors(envelope), [])

    def test_invalid_fixture_is_rejected_as_a_whole_for_missing_authorized_scope(self):
        envelope = json.loads((FIXTURES / "v0-invalid.json").read_text(encoding="utf-8"))
        self.assertIn("request authorization", shape_errors(envelope))
