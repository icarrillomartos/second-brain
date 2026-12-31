"""Write-time quote attribution checks using disposable fictional instances."""
import copy
import tempfile
import unittest
from pathlib import Path

from second_brain.api import Brain
from second_brain.memory import Memory
from second_brain.store import Store, BrainError, canonical, digest
from second_brain.quality import validate_support_quotes


class QuoteAttributionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="sb-quote-attribution-")
        self.root = Path(self.tmp.name) / "instance"
        store = Store.create(self.root)
        self.memory = Memory(store)
        self.source = self.memory.capture(
            title="fixture source", author="Fixture Human", role="user",
            scope=["fixture"], text="The tentative date is May 12. The meeting is at 10:30.")
        self.ref = {"entity": self.source["entity"], "revision": self.source["id"],
                    "location": "message", "access": "full"}
        store.close()
        self.brains = []

    def tearDown(self):
        for brain in self.brains:
            brain.store.close()
        self.tmp.cleanup()

    def brain(self):
        brain = Brain(self.root)
        self.brains.append(brain)
        return brain

    def note_payload(self, body, *, category="quote", author="user", provenance=None):
        return {"title": "fixture quote", "body": body, "author": author,
                "category": category, "status": "current", "scope": ["fixture"],
                "provenance": copy.deepcopy([self.ref] if provenance is None else provenance)}

    def fork(self, brain, event):
        doc = {key: copy.deepcopy(value) for key, value in event.items() if key != "id"}
        doc["parents"] = []
        doc["device"] = "fixture-device"
        doc["payload"]["title"] = "divergent branch"
        branch = {"id": digest(canonical(doc)), **doc}
        brain.store.import_events([branch])
        return brain.store.heads(event["entity"])

    def test_literal_body_is_inferred_without_claim_offset(self):
        brain = self.brain()
        event = brain.memory.note(**self.note_payload("The tentative date is May 12."))
        self.assertEqual(event["payload"]["body"], "The tentative date is May 12.")

    def test_unrelated_valid_claim_does_not_certify_invented_body(self):
        brain = self.brain()
        before_heads = brain.store.heads("note/fixture")
        before_events = brain.store.export_events()
        payload = self.note_payload("The tentative date is May 16.")
        text = self.source["payload"]["text"]
        payload["claims"] = [{"text": "The meeting is at 10:30.",
                              "entity": self.source["entity"], "revision": self.source["id"],
                              "quote": "The meeting is at 10:30.", "field": "text",
                              "offset": text.index("The meeting is at 10:30.")}]
        supports = [brain.store.get(self.source["entity"], self.source["id"])]
        self.assertTrue(validate_support_quotes(payload["claims"], supports)["valid"])
        with self.assertRaises(BrainError):
            brain.memory.note(**payload)
        self.assertEqual(brain.store.heads("note/fixture"), before_heads)
        self.assertEqual(brain.store.export_events(), before_events)

    def test_note_legacy_support_alone_does_not_certify_new_quote(self):
        brain = self.brain()
        legacy = brain.store.put("note/legacy", "note", self.note_payload("invented legacy quote"))
        ref = {"entity": legacy["entity"], "revision": legacy["id"],
               "location": "body", "access": "full"}
        payload = self.note_payload("invented legacy quote", provenance=[ref])
        with self.assertRaises(BrainError):
            brain.memory.note(**payload)

    def test_source_plus_legacy_note_support_accepts_literal_source_body(self):
        brain = self.brain()
        legacy = brain.store.put("note/legacy", "note", self.note_payload("old note"))
        refs = [self.ref, {"entity": legacy["entity"], "revision": legacy["id"],
                           "location": "body", "access": "full"}]
        event = brain.memory.note(**self.note_payload("The meeting is at 10:30.", provenance=refs))
        self.assertEqual(event["payload"]["body"], "The meeting is at 10:30.")

    def test_literal_check_does_not_require_author_alias_resolution(self):
        brain = self.brain()
        event = brain.memory.note(**self.note_payload("The meeting is at 10:30.", author="user"))
        self.assertEqual(event["payload"]["author"], "user")

    def test_mixed_quote_and_commentary_remains_synthesis(self):
        brain = self.brain()
        event = brain.memory.note(**self.note_payload(
            "The meeting is at 10:30. This likely means the team can meet before lunch.",
            category="synthesis", author="assistant"))
        self.assertEqual(event["payload"]["category"], "synthesis")

    def test_synthesis_author_error_names_literal_schema_value(self):
        brain = self.brain()
        with self.assertRaisesRegex(BrainError, "author='assistant'"):
            brain.memory.note(**self.note_payload(
                "A paraphrase.", category="synthesis", author="agent"))

    def test_resolve_rejects_unanchored_quote_and_preserves_history(self):
        brain = self.brain()
        first = brain.store.put("note/resolve", "note", self.note_payload("invented legacy quote"))
        heads = self.fork(brain, first)
        payload = copy.deepcopy(first["payload"])
        payload["body"] = "changed invented quote"
        before = brain.store.export_events()
        with self.assertRaises(BrainError):
            brain.resolve(first["entity"], heads, payload, "fixture reconciliation")
        self.assertEqual(brain.store.heads(first["entity"]), heads)
        self.assertEqual(brain.store.export_events(), before)

    def test_resolve_legacy_escape_does_not_accept_mutated_author_or_provenance(self):
        brain = self.brain()
        legacy = brain.store.put("note/legacy-mutations", "note", self.note_payload("invented legacy quote"))
        heads = self.fork(brain, legacy)
        before = brain.store.export_events()
        for field in ("author", "provenance"):
            payload = copy.deepcopy(legacy["payload"])
            payload[field] = "assistant" if field == "author" else []
            with self.subTest(field=field), self.assertRaises(BrainError):
                brain.resolve(legacy["entity"], heads, payload, "fixture reconciliation")
            self.assertEqual(brain.store.heads(legacy["entity"]), heads)
            self.assertEqual(brain.store.export_events(), before)

    def test_resolve_cannot_convert_synthesis_to_quote(self):
        brain = self.brain()
        synthesis = brain.memory.note(**self.note_payload(
            "The date may be later.", category="synthesis", author="assistant"))
        heads = self.fork(brain, synthesis)
        payload = copy.deepcopy(synthesis["payload"])
        payload["category"] = "quote"
        with self.assertRaises(BrainError):
            brain.resolve(synthesis["entity"], heads, payload, "fixture reconciliation")
        self.assertEqual(brain.store.heads(synthesis["entity"]), heads)

    def test_resolve_only_selects_full_exact_legacy_quote_branch(self):
        brain = self.brain()
        legacy = brain.store.put("note/legacy-select", "note", self.note_payload("invented legacy quote"))
        heads = self.fork(brain, legacy)
        result = brain.resolve(legacy["entity"], heads, copy.deepcopy(legacy["payload"]),
                              "select preserved historical branch")
        self.assertIn("legacy", result["resolution_warning"].lower())
        self.assertEqual(result["payload"]["body"], legacy["payload"]["body"])
        self.assertEqual(brain.store.event(legacy["id"])["payload"], legacy["payload"])
        self.assertIn(result["id"], [event["id"] for event in brain.store.history(legacy["entity"])])

    def test_import_history_and_export_keep_unvalidated_legacy_quote(self):
        brain = self.brain()
        store = brain.store
        doc = {"schema": 1, "instance": store.config["instance"], "entity": "note/imported-legacy",
               "kind": "note", "parents": [], "at": "fixture-time", "device": store.config["device"],
               "payload": self.note_payload("invented imported quote")}
        event_id = digest(canonical(doc))
        store.import_events([{"id": event_id, **doc}])
        self.assertEqual(store.get("note/imported-legacy")["payload"]["body"], "invented imported quote")
        self.assertEqual(store.history("note/imported-legacy")[0]["id"], event_id)
        self.assertEqual(store.export_events([event_id])[0]["payload"]["body"], "invented imported quote")


if __name__ == "__main__":
    unittest.main()
