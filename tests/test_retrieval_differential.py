"""Optional 5.3/5.4 retrieval comparison. Set SB_53_PYTHON to the observed 5.3 interpreter."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from second_brain.api import Brain
from second_brain.store import Store


BASELINE = os.environ.get("SB_53_PYTHON")


@unittest.skipUnless(BASELINE, "Set SB_53_PYTHON to a Python 3.12 environment with Second Brain 5.3 installed.")
class RetrievalDifferentialTest(unittest.TestCase):
    def test_same_event_copy_preserves_search_identity_order_and_read_content(self):
        with tempfile.TemporaryDirectory(prefix="sb-retrieval-diff-") as temp:
            folder = Path(temp)
            candidate_root = folder / "candidate-instance"
            baseline_root = folder / "baseline-instance"
            Store.create(candidate_root).close()
            writer = Brain(candidate_root)
            try:
                user = writer.memory.capture(
                    title="Identidad usuario", author="Persona ficticia", role="user", scope=["fixture/topic"],
                    text="MATCH-IDENTICAL fixture excerpt.",
                )
                external = writer.memory.capture(
                    title="Identidad externa", author="Fuente ficticia", role="external", scope=["fixture/topic"],
                    text="MATCH-IDENTICAL fixture excerpt.",
                )
                historical = writer.memory.capture(
                    title="Versionada", author="Persona ficticia", role="user", scope=["fixture/topic"],
                    text="HISTORICAL-MARKER old condition.",
                )
                current_payload = {**historical["payload"], "text": "CURRENT-MARKER revised condition."}
                current = writer.store.put(historical["entity"], "source", current_payload, historical["id"])
                long_body = ("FILLER-SEGMENT " * 2200) + "FINAL-EXCEPTION: only after exact review."
                long_note = writer.memory.note(
                    title="Long fixture with final exception", body=long_body, author="Persona ficticia",
                    category="user_position", scope=["fixture/topic"],
                    provenance=[{"entity": user["entity"], "revision": user["id"],
                                 "location": "full synthetic source", "access": "full"}],
                )
                self.assertGreater(len(long_body), 32000)
                dependent = writer.memory.note(
                    title="Stale dependency fixture", body="This note cites the first history revision.",
                    author="Persona ficticia", category="user_position", scope=["fixture/topic"],
                    provenance=[{"entity": user["entity"], "revision": user["id"],
                                 "location": "full synthetic source", "access": "full"}],
                    depends_on=[{"entity": historical["entity"], "revision": historical["id"],
                                 "reason": "fixture dependency"}],
                )
            finally:
                writer.store.close()

            # The second database is a byte-for-byte copy of the exact same fixture events.
            shutil.copytree(candidate_root, baseline_root)
            baseline_env = os.environ.copy()
            baseline_env.pop("PYTHONPATH", None)
            observed = subprocess.run(
                [BASELINE, "-c", "import second_brain; print(second_brain.__version__)"],
                cwd=temp, capture_output=True, text=True, timeout=20, env=baseline_env)
            self.assertEqual(observed.returncode, 0, observed.stderr)
            self.assertEqual(observed.stdout.strip(), "5.3.0")

            def invoke(python, root, group, operation, data, candidate=False):
                env = os.environ.copy()
                env.pop("PYTHONPATH", None)
                readonly_args = ["--read-only"] if candidate else []
                proc = subprocess.run(
                    [python, "-m", "second_brain", "--root", str(root), *readonly_args,
                     "call", group, operation],
                    input=json.dumps(data), text=True, capture_output=True, timeout=25,
                    cwd=Path(__file__).resolve().parents[1] if candidate else temp, env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return json.loads(proc.stdout)

            for strategy in ("lexical", "auto"):
                request = {"queries": ["MATCH-IDENTICAL"], "scope": "fixture/topic",
                           "kinds": ["source"], "include_history": True, "strategy": strategy}
                old = invoke(BASELINE, baseline_root, "memory", "search", request)
                new = invoke(sys.executable, candidate_root, "memory", "search", request, candidate=True)
                old_identity = [(card["entity"], card["revision"]) for card in old["cards"]]
                new_identity = [(card["entity"], card["revision"]) for card in new["cards"]]
                self.assertEqual(new_identity, old_identity, strategy)
                self.assertIn((user["entity"], user["id"]), new_identity)
                self.assertIn((external["entity"], external["id"]), new_identity)

            refs = [(user["entity"], user["id"]), (external["entity"], external["id"]),
                    (historical["entity"], historical["id"]), (current["entity"], current["id"]),
                    (long_note["entity"], long_note["id"]), (dependent["entity"], dependent["id"])]
            for entity, revision in refs:
                old = self._read_all(invoke, BASELINE, baseline_root, entity, revision, candidate=False)
                new = self._read_all(invoke, sys.executable, candidate_root, entity, revision, candidate=True)
                self.assertEqual(new["text"], old["text"], entity)
                old_metadata = old["metadata"]
                new_metadata = new["metadata"]
                self.assertEqual(new_metadata, old_metadata, entity)
            long_read = self._read_all(invoke, sys.executable, candidate_root, long_note["entity"], long_note["id"], candidate=True)
            self.assertTrue(long_read["text"].endswith("FINAL-EXCEPTION: only after exact review."))
            external_read = self._read_all(invoke, sys.executable, candidate_root, external["entity"], external["id"], candidate=True)
            user_read = self._read_all(invoke, sys.executable, candidate_root, user["entity"], user["id"], candidate=True)
            self.assertEqual(external_read["metadata"]["origin"]["role"], "external")
            self.assertEqual(user_read["metadata"]["origin"]["role"], "user")
            stale_read = self._read_all(invoke, sys.executable, candidate_root, dependent["entity"], dependent["id"], candidate=True)
            self.assertTrue(stale_read["stale_dependencies"])

    @staticmethod
    def _read_all(invoke, python, root, entity, revision, candidate):
        offset = 0
        chunks = []
        last = None
        while True:
            last = invoke(python, root, "memory", "read", {"entity": entity, "revision": revision,
                                                               "offset": offset, "max_chars": 32000},
                          candidate=candidate)
            chunks.append(last["text"])
            if last["next_offset"] is None:
                break
            offset = last["next_offset"]
        return {**last, "text": "".join(chunks)}


class HabitualRouteSentinelTest(unittest.TestCase):
    def test_work_and_readonly_habitual_route_never_calls_experimental_views(self):
        with tempfile.TemporaryDirectory(prefix="sb-retrieval-sentinel-") as temp:
            root = Path(temp) / "fixture"
            Store.create(root).close()
            writer = Brain(root)
            source = writer.memory.capture(title="Synthetic candidate", author="Fixture", role="user",
                                           scope=["fixture/topic"], text="Locate and read this exact marker.")
            writer.store.close()
            for readonly in (False, True):
                brain = Brain(root, readonly=readonly)
                try:
                    with patch("second_brain.memory.Memory.brief", side_effect=AssertionError("brief used")), \
                         patch("second_brain.memory.Memory.read_many", side_effect=AssertionError("read_many used")):
                        brain.context("exact marker")
                        result = brain.memory.search(["exact marker"], scope="fixture/topic", strategy="lexical")
                        self.assertTrue(result["cards"])
                        card = result["cards"][0]
                        read = brain.memory.read(card["entity"], card["revision"])
                        self.assertIn("exact marker", read["text"])
                finally:
                    brain.store.close()


if __name__ == "__main__":
    unittest.main()
