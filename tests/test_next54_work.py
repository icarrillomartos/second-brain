import tempfile
import unittest
from pathlib import Path

from second_brain.api import Brain
from second_brain.store import BrainError, Store
from second_brain.validators import validate_payload


REVIEWER = {"role": "reviewer", "model": "test-reviewer"}


class Next54WorkTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sb-next54-work-")
        root = Path(self.temp.name) / "instance"
        Store.create(root).close()
        self.brain = Brain(root)
        self.work = self.brain.work

    def tearDown(self):
        self.brain.store.close()
        self.temp.cleanup()

    def job(self, output=None):
        return self.work.create("Preparar entrega", "Entrega vigente", output or ["final.md"],
            [{"id": "complete", "description": "El archivo final está completo"}], mode="quick")

    def test_receipt_and_delivery_include_only_current_contract_outputs(self):
        job = self.job()
        job = self.work.artifact(job["entity"], job["id"], "retirado.md", text="histórico")
        retired_blob = job["payload"]["draft"]["retirado.md"]["content"]["$blob"]
        job = self.work.artifact(job["entity"], job["id"], "final.md", text="vigente")
        self.work.review(job["entity"], "complete", ["final.md"], True, "Revisado", reviewer=REVIEWER)
        receipt = self.work.seal(job["entity"], job["id"], "Sin aprendizaje nuevo")["receipt"]
        self.assertEqual(set(receipt["payload"]["artifacts"]), {"final.md"})
        result = self.work.deliver(receipt["entity"])
        self.assertEqual([x["name"] for x in result["artifacts"]], ["final.md"])
        self.assertTrue(Path(result["manifest"]).is_file())
        self.assertEqual(self.brain.store.get(job["entity"])["payload"]["draft"]["retirado.md"]["content"]["$blob"], retired_blob)

    def test_delivery_manifest_and_outputs_detect_human_edits(self):
        job = self.job()
        job = self.work.artifact(job["entity"], job["id"], "final.md", text="original")
        self.work.review(job["entity"], "complete", ["final.md"], True, "Revisado", reviewer=REVIEWER)
        receipt = self.work.seal(job["entity"], job["id"], "Nada")["receipt"]
        output = Path(self.work.deliver(receipt["entity"])["artifacts"][0]["path"])
        output.write_text("edición humana")
        with self.assertRaisesRegex(BrainError, "editada"):
            self.work.deliver(receipt["entity"])
        self.assertEqual(output.read_text(), "edición humana")

    def test_review_batch_is_atomic_and_keeps_each_criterion(self):
        job = self.job()
        job = self.work.artifact(job["entity"], job["id"], "final.md", text="final")
        with self.assertRaises(BrainError):
            self.work.review_batch(job["entity"], job["id"], [
                {"criterion": "complete", "names": ["final.md"], "passed": True, "explanation": "ok", "reviewer": REVIEWER},
                {"criterion": "missing", "names": ["final.md"], "passed": True, "explanation": "bad", "reviewer": REVIEWER},
            ])
        self.assertFalse(self.brain.store.heads("evidence/" + __import__("hashlib").sha256((job["entity"] + "|complete").encode()).hexdigest()))
        result = self.work.review_batch(job["entity"], job["id"], [{
            "criterion": "complete", "names": ["final.md"], "passed": True, "explanation": "Revisado", "reviewer": REVIEWER}])
        self.assertEqual(len(result["reviews"]), 1)
        self.assertTrue(self.work.audit(job["entity"])["ready"])

    def test_close_retries_are_idempotent_and_key_is_bound_to_arguments(self):
        job = self.job()
        job = self.work.artifact(job["entity"], job["id"], "final.md", text="final")
        self.work.review(job["entity"], "complete", ["final.md"], True, "Revisado", reviewer=REVIEWER)
        first = self.work.close(job["entity"], job["id"], "Nada", idempotency_key="close-1")
        second = self.work.close(job["entity"], job["id"], "Nada", idempotency_key="close-1")
        self.assertEqual(first["receipt"], second["receipt"])
        self.assertEqual(len(self.brain.store.all("receipt")), 1)
        with self.assertRaisesRegex(BrainError, "otros argumentos"):
            self.work.close(job["entity"], job["id"], "Distinto", idempotency_key="close-1")

    def test_validators_reject_invented_approval_states_and_unsafe_available_skill(self):
        with self.assertRaises(BrainError):
            validate_payload("job", {"request": "r", "objective": "o", "status": "approved", "contract": {}, "draft": {}, "receipts": []})
        with self.assertRaises(BrainError):
            validate_payload("capability", {"title": "x", "body": "x", "status": "available", "authority": "no_new_permissions", "scope": ["x"], "test_evidence": []})

    def test_r11_old_pending_jobs_precede_recent_jobs_across_bounded_pages_and_context(self):
        oldest = []
        for index in range(5):
            oldest.append(self.work.create("Solicitud antigua " + str(index), "Resolver solicitud antigua " + str(index),
                ["salida.txt"], [{"id": "ok", "description": "La salida está conservada"}], mode="quick"))
        recent = []
        for index in range(95):
            job = self.work.create("Solicitud reciente " + str(index), "Resolver solicitud reciente " + str(index),
                ["salida.txt"], [{"id": "ok", "description": "La salida está conservada"}], mode="quick")
            recent.append(self.work.checkpoint(job["entity"], job["id"], "Cancelado en la prueba", "Sin siguiente paso",
                                               status="cancelled"))

        first = self.brain.jobs(offset=0, limit=20)
        self.assertEqual(first["pending_count"], 5)
        self.assertEqual(first["total"], 100)
        self.assertEqual(first["next_offset"], 20)
        self.assertEqual({row["entity"] for row in first["jobs"][:5]}, {row["entity"] for row in oldest})
        self.assertEqual([row["status"] for row in first["jobs"][:5]], ["working"] * 5)

        pages = [first]
        while pages[-1]["next_offset"] is not None:
            pages.append(self.brain.jobs(offset=pages[-1]["next_offset"], limit=20))
        self.assertEqual(len(pages), 5)
        self.assertEqual(sum(len(page["jobs"]) for page in pages), 100)
        self.assertEqual({row["entity"] for page in pages for row in page["jobs"]},
                         {row["entity"] for row in oldest + recent})
        context = self.brain.context()
        self.assertEqual(context["jobs_page"]["pending_count"], 5)
        self.assertEqual({row["entity"] for row in context["jobs"][:5]}, {row["entity"] for row in oldest})
        self.assertLessEqual(len(context["jobs"]), 12)
        with self.assertRaises(BrainError):
            self.brain.jobs(offset=0, limit=101)


if __name__ == "__main__":
    unittest.main()
