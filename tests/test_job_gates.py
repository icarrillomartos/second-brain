"""Regression tests for the audited gates: context before proposing, host-bound approval,
annotations, independent reviewer and divergence signals."""
import tempfile
import unittest
from pathlib import Path

from second_brain.api import Brain
from second_brain.store import BrainError, Store

EMPTY = {"memory_refs": [], "memory_empty_reason": "Sin memoria pertinente", "gaps": [], "external_refs": []}
REVIEWER = {"role": "reviewer", "model": "test-reviewer"}
CRITERIA = [{"id": "claims", "description": "Postura bien atribuida"}]


class JobGatesTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-gates-")
        root = Path(self.temp.name) / "instance"
        Store.create(root).close()
        self.brain = Brain(root)
        self.work = self.brain.work

    def tearDown(self):
        self.brain.store.close()
        self.temp.cleanup()

    def create(self, context=None, **kw):
        return self.work.create("Escribe algo", "Un artículo", ["a.md"], CRITERIA, scope=["escritura"], context=context, **kw)

    def approve(self, job, **kw):
        return self.work.approve(job["entity"], job["id"], "Sí, adelante", "Aprueba la propuesta", **kw)

    def source(self):
        return self.brain.memory.capture(title="Fuente", author="Ana", role="external", scope=["escritura"], text="Texto externo capturado.")

    def test_without_context_cannot_be_approved_until_contextualized(self):
        job = self.create()
        self.assertEqual(job["payload"]["status"], "proposed_without_context")
        self.assertTrue(job["payload"]["context_issues"])
        self.assertIn("Recupera contexto", job["payload"]["next_action"])
        with self.assertRaisesRegex(BrainError, "contexto"):
            self.approve(job)
        job = self.work.contextualize(job["entity"], job["id"], EMPTY)
        self.assertEqual(job["payload"]["status"], "proposed")
        self.assertEqual(self.approve(job)["payload"]["status"], "working")

    def test_gaps_need_external_sources_or_a_decision(self):
        gaps = {**EMPTY, "gaps": ["Falta el dato de 2025"]}
        self.assertEqual(self.create(gaps)["payload"]["status"], "proposed_without_context")
        self.assertEqual(self.create({**gaps, "gap_decision": "Se declara el límite en el texto"})["payload"]["status"], "proposed")
        src = self.source()
        with_source = self.create({**gaps, "external_refs": [{"entity": src["entity"], "revision": src["id"]}]})
        self.assertEqual(with_source["payload"]["status"], "proposed")
        self.assertEqual(len(with_source["payload"]["context"]["external_refs"]), 1)

    def test_empty_memory_needs_a_reason_and_external_refs_must_be_sources(self):
        self.assertEqual(self.create({"memory_refs": [], "gaps": [], "external_refs": []})["payload"]["status"], "proposed_without_context")
        src = self.source()
        note = self.brain.memory.note(title="N", body="Cuerpo", author="assistant", category="synthesis", scope=["escritura"],
                                      provenance=[{"entity": src["entity"], "revision": src["id"], "location": "todo", "access": "full"}])
        bad = self.create({**EMPTY, "external_refs": [{"entity": note["entity"], "revision": note["id"]}]})
        self.assertEqual(bad["payload"]["status"], "proposed_without_context")

    def test_through_call_requires_begin_and_a_read_memory_ref(self):
        data = {"request": "Escribe algo", "objective": "Un artículo", "output": ["a.md"], "criteria": CRITERIA, "scope": ["escritura"], "context": EMPTY}
        with self.assertRaisesRegex(BrainError, "begin"):
            self.brain.call("work", "create", data)
        src = self.source()
        note = self.brain.memory.note(title="Postura", body="Ana duda.", author="assistant", category="synthesis", scope=["escritura"], topics=["postura"],
                                      provenance=[{"entity": src["entity"], "revision": src["id"], "location": "todo", "access": "full"}])
        self.brain.call("context", "begin", {"model": "m-test"})
        ref = {"memory_refs": [{"entity": note["entity"], "revision": note["id"]}], "gaps": [], "external_refs": []}
        unread = self.brain.call("work", "create", {**data, "context": ref})
        self.assertEqual(unread["payload"]["status"], "proposed_without_context")
        self.assertTrue(any("no leída" in i for i in unread["payload"]["context_issues"]))
        self.brain.call("memory", "search", {"queries": ["postura"]})
        self.assertIn(note["entity"], self.brain.session["seen"])
        self.assertEqual(self.brain.call("work", "create", {**data, "context": ref})["payload"]["status"], "proposed_without_context")  # seen is not read
        self.brain.call("memory", "read", {"entity": note["entity"]})
        self.assertIn([note["entity"], note["id"]], self.brain.session["reads"])
        ok = self.brain.call("work", "create", {**data, "context": ref})
        self.assertEqual(ok["payload"]["status"], "proposed")
        self.assertEqual(ok["payload"]["context"]["cost"]["calls"], 3)  # begin + search + read
        stale = {"memory_refs": [{"entity": src["entity"], "revision": src["id"]}], "gaps": [], "external_refs": []}
        self.assertEqual(self.brain.call("work", "create", {**data, "context": stale})["payload"]["status"], "proposed_without_context")
        self.assertEqual(ok["payload"]["context"]["cost"]["external_sources"], 0)
        other = Brain(self.brain.store.root)
        try:
            with self.assertRaisesRegex(BrainError, "begin"):
                other.call("work", "approve", {"job": ok["entity"], "expected": ok["id"], "quote": "Sí", "interpretation": "Aprueba"})
        finally:
            other.store.close()

    def test_approval_bound_to_a_host_event(self):
        approved = self.approve(self.create(EMPTY), event={"at": "2026-11-11T10:00:00Z", "id": "evt-1"})
        self.assertEqual(approved["payload"]["approval"]["verification"], "host_event_bound")
        self.assertEqual(approved["payload"]["approval"]["event"]["id"], "evt-1")
        with self.assertRaises(BrainError):
            self.approve(self.create(EMPTY), event={"at": "2026-11-11T10:00:00Z"})
        plain = self.approve(self.create(EMPTY))
        self.assertEqual(plain["payload"]["approval"]["verification"], "agent_reported_not_native_attestation")

    def test_annotations_do_not_change_the_contract(self):
        job = self.approve(self.create(EMPTY))
        contract = job["payload"]["contract_id"]
        with self.assertRaises(BrainError):
            self.work.checkpoint(job["entity"], job["id"], "Cambio de enfoque", "Seguir", note_kind="strategy")
        saved = self.work.checkpoint(job["entity"], job["id"], "Cambio de enfoque", "Seguir", note_kind="strategy", reason="La fuente cambia el alcance")
        note = saved["payload"]["annotations"][-1]
        self.assertEqual((note["kind"], note["reason"]), ("strategy", "La fuente cambia el alcance"))
        self.assertEqual(saved["payload"]["contract_id"], contract)
        with self.assertRaises(BrainError):
            self.work.checkpoint(saved["entity"], saved["id"], "x", "y", note_kind="inventado")

    def produce(self, job, producer=None):
        job = self.work.artifact(job["entity"], job["id"], "a.md", text="Texto", producer=producer)
        return job

    def test_review_requires_identity_of_the_reviewer(self):
        job = self.produce(self.approve(self.create(EMPTY)))
        with self.assertRaises(TypeError):
            self.work.review(job["entity"], "claims", ["a.md"], True, "ok")
        with self.assertRaises(BrainError):
            self.work.review(job["entity"], "claims", ["a.md"], True, "ok", reviewer={"role": "juez", "model": "x"})
        with self.assertRaises(BrainError):
            self.work.review(job["entity"], "claims", ["a.md"], True, "ok", reviewer={"role": "reviewer", "model": " "})

    def test_gatekeeper_blocks_self_review_when_an_independent_reviewer_exists(self):
        producer = {"model": "m1", "session": "s1"}
        job = self.produce(self.approve(self.create(EMPTY)), producer)
        self.work.review(job["entity"], "claims", ["a.md"], True, "Comprobado", reviewer={"role": "producer", "model": "m1", "session": "s1"})
        with self.assertRaisesRegex(BrainError, "revisor distinto"):
            self.work.seal(job["entity"], job["id"], "Nada", independent_reviewer_available=True)
        sealed = self.work.seal(job["entity"], job["id"], "Sin revisor independiente disponible", independent_reviewer_available=False)
        review = sealed["receipt"]["payload"]["review"]
        self.assertTrue(review["same_model_review"])
        self.assertIs(review["independent_reviewer_available"], False)
        self.assertEqual(review["reviewers"][0]["criterion"], "claims")

    def test_independent_review_is_recorded_as_such(self):
        job = self.produce(self.approve(self.create(EMPTY)), {"model": "m1", "session": "s1"})
        self.work.review(job["entity"], "claims", ["a.md"], True, "Comprobado", reviewer={"role": "reviewer", "model": "m2"})
        sealed = self.work.seal(job["entity"], job["id"], "Nada", independent_reviewer_available=True)
        self.assertFalse(sealed["receipt"]["payload"]["review"]["same_model_review"])

    def brain_job(self, model="m-prod"):
        self.brain.call("context", "begin", {"model": model})
        job = self.brain.call("work", "create", {"request": "Escribe", "objective": "Artículo", "output": ["a.md"], "criteria": CRITERIA, "context": EMPTY})
        job = self.brain.call("work", "approve", {"job": job["entity"], "expected": job["id"], "quote": "Sí", "interpretation": "Aprueba"})
        return self.brain.call("work", "artifact", {"job": job["entity"], "expected": job["id"], "name": "a.md", "text": "Texto"})

    def choose(self, models=2):
        catalog = [{"id": "m%d" % i, "available": True, "capabilities": ["x"]} for i in range(models)]
        return self.brain.call("usage", "choose", {"catalog": catalog, "role": "review", "required": ["x"]})

    def review_through_brain(self, job, reviewer):
        return self.brain.call("work", "review", {"job": job["entity"], "criterion": "claims", "names": ["a.md"], "passed": True, "explanation": "ok", "reviewer": reviewer})

    def seal_through_brain(self, job):
        return self.brain.call("work", "seal", {"job": job["entity"], "expected": job["id"], "memory_summary": "Nada"})

    def test_session_choice_and_producer_flow_through_brain(self):
        job = self.brain_job()
        self.assertEqual(job["payload"]["draft"]["a.md"]["producer"]["model"], "m-prod")
        self.review_through_brain(job, {"role": "producer", "model": "m-prod"})
        with self.assertRaisesRegex(BrainError, "usage.choose"):
            self.seal_through_brain(job)  # no availability declared yet
        self.assertTrue(self.choose(2)["independent_reviewer_available"])
        with self.assertRaisesRegex(BrainError, "revisor distinto"):
            self.seal_through_brain(job)
        self.choose(1)  # a later narrower catalog cannot switch the gate off
        with self.assertRaisesRegex(BrainError, "revisor distinto"):
            self.seal_through_brain(job)

    def test_self_declared_session_or_model_name_does_not_prove_independence(self):
        job = self.brain_job()
        self.choose(2)
        self.review_through_brain(job, {"role": "reviewer", "model": "m-prod", "session": "inventada"})
        with self.assertRaisesRegex(BrainError, "revisor distinto"):
            self.seal_through_brain(job)
        evidence = self.brain.store.all("evidence")[0]["payload"]["reviewer"]
        self.assertEqual(evidence["session"], self.brain.holder)
        # A second begin in the same process is still the same identity and keeps the declared availability.
        job = self.brain_job()
        self.brain.call("context", "begin", {"model": "m-prod"})
        self.review_through_brain(job, {"role": "reviewer", "model": "m-prod"})
        with self.assertRaisesRegex(BrainError, "revisor distinto"):
            self.seal_through_brain(job)
        # Producer model unobserved (a fresh server process that never learnt the window model):
        # a different model name is not evidence either.
        self.brain.store.close(); self.brain = Brain(self.brain.store.root); self.work = self.brain.work
        job = self.brain_job(model=None)
        self.choose(2)
        self.review_through_brain(job, {"role": "reviewer", "model": "otro"})
        with self.assertRaisesRegex(BrainError, "revisor distinto"):
            self.seal_through_brain(job)

    def test_independence_is_proven_by_a_registered_delegated_step_or_another_observed_model(self):
        job = self.brain_job()
        self.choose(2)
        with self.assertRaisesRegex(BrainError, "delegación"):
            self.review_through_brain(job, {"role": "reviewer", "model": "m-prod", "delegation": "paso-no-registrado"})
        self.brain.call("usage", "record", {"call_id": "paso-1", "job": job["entity"], "phase": "review", "model": "m-prod", "channel": "subagent"})
        self.review_through_brain(job, {"role": "reviewer", "model": "m-prod", "delegation": "paso-1"})
        sealed = self.seal_through_brain(job)
        review = sealed["receipt"]["payload"]["review"]
        self.assertFalse(review["same_identity_review"]); self.assertTrue(review["same_model_review"])  # same model, other session
        self.assertEqual(review["reviewers"][0]["session"], "delegated:paso-1")
        other = self.brain_job()
        self.choose(2)
        self.review_through_brain(other, {"role": "reviewer", "model": "m-review"})
        self.assertFalse(self.seal_through_brain(other)["receipt"]["payload"]["review"]["same_model_review"])

    def test_amend_signal_is_human_only_with_a_quote_and_learning_checks_scope(self):
        job = self.approve(self.create(EMPTY))
        self.work.amend(job["entity"], job["id"], "Otro", ["a.md"], CRITERIA, [], [])
        agent_signal = [s for s in self.brain.store.all("signal") if s["payload"]["kind"] == "plan_corrected"][0]
        self.assertEqual(agent_signal["payload"]["origin"], "assistant")
        with self.assertRaises(BrainError):
            self.brain.memory.learn("P", "x", ["escritura"], [agent_signal["entity"]], "Sin cita humana")
        job = self.store_job(job)
        self.work.amend(job["entity"], job["id"], "Otro más", ["a.md"], CRITERIA, [], [], quote="Hazlo más corto")
        human = [s for s in self.brain.store.all("signal") if s["payload"].get("quote") == "Hazlo más corto"][0]
        self.assertEqual(human["payload"]["origin"], "user")
        with self.assertRaises(BrainError):
            self.brain.memory.learn("P", "x", ["otro-ambito"], [human["entity"]], "Ámbito distinto")
        self.assertEqual(self.brain.memory.learn("P", "Más corto", ["escritura"], [human["entity"]], "Corrección")["payload"]["status"], "active")

    def store_job(self, job):
        return self.brain.store.get(job["entity"])

    def test_corrected_assumptions_at_approval_are_not_a_direct_approval(self):
        job = self.create(EMPTY, assumptions=["Tono formal"])
        self.approve(job, corrected=["a1"])
        self.assertEqual(self.brain.store.all("signal")[0]["payload"]["kind"], "plan_approved_after_correction")

    def test_legacy_assumptions_and_string_scopes_are_normalized(self):
        job = self.create(EMPTY)
        legacy = {**job["payload"], "assumptions": ["texto antiguo"]}
        job = self.brain.store.put(job["entity"], "job", legacy, job["id"])
        approved = self.approve(job, corrected=["a1"])
        self.assertEqual(approved["payload"]["assumptions"][0], {"id": "a1", "text": "texto antiguo", "scope": [], "status": "corrected"})
        job = self.work.create("Otro", "Objetivo", ["b.md"], CRITERIA, scope="viajes", context=EMPTY, assumptions=[{"text": "x", "scope": "playa"}])
        self.assertEqual(job["payload"]["scope"], ["viajes"])
        self.assertEqual(job["payload"]["assumptions"][0]["scope"], ["playa"])
        with self.assertRaises(BrainError):
            self.create(EMPTY, assumptions=[{"id": "a1", "text": "uno"}, {"id": "a1", "text": "dos"}])
        old = {**job["payload"], "status": "proposed"}; old.pop("context")
        job = self.brain.store.put(job["entity"], "job", old, job["id"])
        with self.assertRaisesRegex(BrainError, "contextualize"):
            self.approve(job)

    def test_host_event_is_validated_and_not_reused(self):
        first = self.approve(self.create(EMPTY), event={"at": "2026-11-11T10:00:00Z", "id": "evt-9"})
        self.assertEqual(first["payload"]["approval"]["event"]["id"], "evt-9")
        with self.assertRaises(BrainError):
            self.approve(self.create(EMPTY), event={"at": "ayer", "id": "evt-10"})
        with self.assertRaises(BrainError):
            self.approve(self.create(EMPTY), event={"at": "2026-11-11T10:00:00Z", "sha256": "abc"})
        with self.assertRaisesRegex(BrainError, "ya respalda"):
            self.approve(self.create(EMPTY), event={"at": "2026-11-11T10:00:00Z", "id": "evt-9"})

    def test_contextualize_rejects_bad_context_without_degrading_a_valid_proposal(self):
        job = self.create(EMPTY)
        with self.assertRaises(BrainError):
            self.work.contextualize(job["entity"], job["id"], {"memory_refs": [], "gaps": ["x"], "external_refs": []})
        self.assertEqual(self.brain.store.get(job["entity"])["payload"]["status"], "proposed")
        with self.assertRaises(BrainError):
            self.brain.divergence(limit="abc")

    def test_stale_review_after_draft_change_blocks_sealing(self):
        job = self.produce(self.approve(self.create(EMPTY)))
        self.work.review(job["entity"], "claims", ["a.md"], True, "ok", reviewer=REVIEWER)
        job = self.work.artifact(job["entity"], job["id"], "a.md", text="Texto distinto sin revisar")
        with self.assertRaises(BrainError):
            self.work.seal(job["entity"], job["id"], "Nada")

    def test_amend_requires_a_new_approval_before_producing(self):
        job = self.approve(self.create(EMPTY))
        amended = self.work.amend(job["entity"], job["id"], "Otro objetivo", ["a.md"], CRITERIA, [], [])
        self.assertEqual(amended["payload"]["status"], "proposed")
        with self.assertRaises(BrainError):
            self.work.artifact(amended["entity"], amended["id"], "a.md", text="Sin reaprobar")

    def test_signals_are_written_and_accepted_as_learning_evidence(self):
        job = self.approve(self.create(EMPTY))
        direct = [s for s in self.brain.store.all("signal")]
        self.assertEqual(direct[0]["payload"]["kind"], "plan_approved_directly")
        amended = self.work.amend(job["entity"], job["id"], "Otro", ["a.md"], CRITERIA, [], [])
        self.assertEqual(amended["payload"]["amendments"], 1)
        kinds = [s["payload"]["kind"] for s in self.brain.store.all("signal")]
        self.assertIn("plan_corrected", kinds)
        self.assertEqual([s for s in self.brain.store.all("signal") if s["payload"]["kind"] == "plan_corrected"][0]["payload"]["changes"], ["objective"])
        self.approve(amended)
        self.assertIn("plan_approved_after_correction", [s["payload"]["kind"] for s in self.brain.store.all("signal")])
        signal = direct[0]
        pref = self.brain.memory.learn("Preferencia", "Aprobar planes breves", ["escritura"], [signal["entity"]], "Señal de aprobación directa")
        self.assertEqual(pref["payload"]["status"], "active")
        with self.assertRaises(BrainError):
            self.brain.memory.learn("Otra", "x", ["escritura"], [job["entity"]], "Un encargo no es una señal")

    def test_divergence_counts_confirmed_and_corrected_per_scope(self):
        job = self.create(EMPTY, assumptions=["Tono formal", {"id": "len", "text": "Una página"}])
        self.assertEqual([a["id"] for a in job["payload"]["assumptions"]], ["a1", "len"])
        self.assertTrue(all(a["status"] == "pending" for a in job["payload"]["assumptions"]))
        self.approve(job, corrected=["len"])
        other = self.work.create("Otro", "Otro objetivo", ["b.md"], CRITERIA, scope=["viajes"], context=EMPTY, assumptions=["En español"])
        self.approve(other)
        pref = self.brain.memory.learn("Prefiero extensión corta", "Una página", ["escritura"], [self.brain.store.all("signal")[0]["entity"]], "Corregido")
        report = self.brain.call("learning", "divergence", {})
        self.assertEqual(report["coverage"], "registered_assumptions_only")
        self.assertEqual((report["scopes"]["escritura"]["confirmed"], report["scopes"]["escritura"]["corrected"]), (1, 1))
        self.assertEqual((report["scopes"]["viajes"]["confirmed"], report["scopes"]["viajes"]["corrected"]), (1, 0))
        self.assertEqual(report["scopes"]["escritura"]["preferences"][0]["entity"], pref["entity"])
        only = self.brain.call("learning", "divergence", {"scope": "viajes"})
        self.assertEqual(list(only["scopes"]), ["viajes"])


if __name__ == "__main__":
    unittest.main()
