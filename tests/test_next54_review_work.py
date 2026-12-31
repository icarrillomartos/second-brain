"""Independent adversarial round 1. Only disposable fictitious instances."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from second_brain.store import Store, BrainError
from second_brain.work import Work
from second_brain.memory import Memory
from second_brain.validators import validate_payload

R = {"role": "reviewer", "model": "fixture-reviewer"}
class IndependentWorkReview(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="sb-independent-r1-")
        self.store = Store.create(Path(self.tmp.name)/"instance")
        self.work = Work(self.store)
        self.memory = Memory(self.store)
    def tearDown(self):
        self.store.close(); self.tmp.cleanup()
    def ready(self, name="final.txt"):
        j=self.work.create("fixture", "fixture", [name], [{"id":"c","description":"fixture"}], mode="quick")
        j=self.work.artifact(j["entity"],j["id"],name,text="fixture bytes")
        self.work.review(j["entity"],"c",[name],True,"checked",reviewer=R)
        return j
    def test_manifest_filename_remains_deliverable(self):
        j=self.ready("manifest.json")
        result=self.work.close(j["entity"],j["id"],"none",idempotency_key="c")
        self.assertTrue(result["complete"])
    def test_interrupted_manifest_publication_resumes_without_duplicate_receipt(self):
        from second_brain import portability
        j=self.ready()
        original=portability.publish_file
        def interrupt_manifest(source,destination):
            if str(destination).endswith(".manifest.json"):
                self.assertFalse(Path(destination).exists())
                raise OSError("simulated process interruption before manifest publication")
            return original(source,destination)
        with patch.object(portability,"publish_file",side_effect=interrupt_manifest):
            with self.assertRaises(OSError):
                self.work.close(j["entity"],j["id"],"none",idempotency_key="manifest-retry")
        self.assertEqual(len(self.store.all("receipt")),1)
        result=self.work.close(j["entity"],j["id"],"none",idempotency_key="manifest-retry")
        self.assertTrue(result["complete"])
        self.assertEqual(len(self.store.all("receipt")),1)
    def test_remote_small_file_cannot_overwrite_concurrent_foreign_bytes(self):
        from second_brain import portability
        from second_brain.sync import write_once
        target=Path(self.tmp.name)/"event.json"
        original=portability.publish_file
        def foreign_writer(source,destination):
            Path(destination).write_bytes(b"foreign immutable bytes")
            return original(source,destination)
        with patch.object(portability,"publish_file",side_effect=foreign_writer):
            with self.assertRaises(BrainError):write_once(target,b"expected event")
        self.assertEqual(target.read_bytes(),b"foreign immutable bytes")
    def test_common_note_validator_rejects_empty_provenance(self):
        p={"title":"x","body":"x","author":"assistant","category":"synthesis","status":"current","scope":["x"],"provenance":[]}
        with self.assertRaises(BrainError):
            self.memory.note(**{k:v for k,v in p.items() if k != "status"})
        with self.assertRaises(BrainError): validate_payload("note",p,self.store)
    def test_common_note_validator_rejects_fabricated_quote(self):
        src=self.memory.capture(title="x",author="Human",role="user",scope=["x"],text="actual statement")
        ref={"entity":src["entity"],"revision":src["id"],"location":"all","access":"full"}
        p={"title":"x","body":"x","author":"assistant","category":"synthesis","status":"current","scope":["x"],"provenance":[ref],"claims":[{"text":"invented","entity":src["entity"],"revision":src["id"],"quote":"never said","field":"text","offset":0}]}
        with self.assertRaises(BrainError): self.memory.note(**p)
        with self.assertRaises(BrainError): validate_payload("note",p,self.store)
    def test_common_job_validator_accepts_actual_quick_job(self):
        j=self.ready()
        self.assertTrue(validate_payload("job",j["payload"],self.store))
    def test_common_job_validator_rejects_forged_delivered(self):
        j=self.ready();p=copy.deepcopy(j["payload"])
        p.update(status="delivered", receipts=[], contract_id="invented")
        p["approval"]={"contract_id":"invented","quote":"fabricated","verification":"host_event_bound"}
        with self.assertRaises(BrainError): validate_payload("job",p,self.store)
    def test_integrity_only_review_does_not_read_whole_blob(self):
        j=self.ready()
        with patch.object(self.store,"read_blob",side_effect=AssertionError("whole blob allocated")):
            self.work.review(j["entity"],"c",["final.txt"],True,"checked",reviewer=R)
            self.assertTrue(self.work.audit(j["entity"])["ready"])
    def test_close_cannot_reuse_seal_with_different_memory(self):
        j=self.ready()
        self.work.seal(j["entity"],j["id"],"first memory")
        with self.assertRaises(BrainError):
            self.work.close(j["entity"],j["id"],"different memory",idempotency_key="new-attempt")
    def test_delivery_never_borrows_unrelated_provider_confirmation(self):
        j=self.ready();r=self.work.seal(j["entity"],j["id"],"none")["receipt"]
        self.store.config["sync"]["enabled"]=True
        self.store.db.execute("UPDATE outbox SET acknowledged='fixture-observed'")
        self.store.local("last_sync",{"verified":True,"events_verified":True,"provider":"git","objects":{"channel":"vault_folder"}})
        result=self.work.deliver(r["entity"])
        self.assertNotEqual(result["remote"]["state"],"verified")
    def test_resource_publication_preserves_concurrent_foreign_bytes(self):
        from second_brain import resources
        source=Path(self.tmp.name)/"input.bin";source.write_bytes(b"new original")
        original_replace=resources.publish_file
        touched=[]
        def racing_replace(src,dst):
            Path(dst).write_bytes(b"concurrent unique bytes")
            touched.append(Path(dst))
            return original_replace(src,dst)
        with patch.object(resources,"publish_file",side_effect=racing_replace):
            with self.assertRaises(BrainError): self.store.put_blob_file(source)
        self.assertEqual(touched[0].read_bytes(),b"concurrent unique bytes")
    def test_offline_text_artifact_is_preserved_in_emergency(self):
        j=self.work.create("fixture", "fixture", ["a.txt"], [{"id":"c","description":"fixture"}], mode="quick")
        self.store.vault.rename(self.store.vault.with_name("vault-disconnected"))
        j=self.work.artifact(j["entity"],j["id"],"a.txt",text="new useful content")
        self.assertEqual(self.store.read_blob(j["payload"]["draft"]["a.txt"]["content"]),b"new useful content")
if __name__ == "__main__": unittest.main()
