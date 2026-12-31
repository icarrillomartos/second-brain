#!/usr/bin/env python3
"""Exercise real large-file streaming and recovery using synthetic bytes only."""
import argparse
import json
import os
import platform
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from second_brain.api import Brain
from second_brain.release_evidence import runtime_fingerprint
from second_brain.resources import hash_file
from second_brain.store import BrainError, Store, canonical


def run(size_mib):
    expected_runtime = runtime_fingerprint(ROOT)[0]
    started = time.monotonic()
    tracemalloc.start()
    checks = {}
    with tempfile.TemporaryDirectory(prefix="sb-large-resource-") as temporary:
        root = Path(temporary)
        source = root / "synthetic.bin"
        with source.open("wb") as stream:
            stream.truncate(size_mib * 1024**2)
        expected = hash_file(source)
        Store.create(root / "instance").close()
        brain = Brain(root / "instance")
        try:
            event = brain.call("memory", "capture", dict(title="Synthetic large file", author="Fixture",
                role="external", scope=["test"], path=str(source)))
            ref = brain.store.get(event["entity"])["payload"]["original"]
            checks["exact_original"] = (ref["$blob"], ref["bytes"]) == expected
            delivery = root / "delivery.bin"
            brain.store.materialize_blob(ref, delivery)
            checks["exact_materialization"] = hash_file(delivery) == expected
            calls = 0
            def cancel():
                nonlocal calls
                calls += 1
                return calls >= 3
            interrupted = root / "interrupted.bin"
            try:
                brain.store.materialize_blob(ref, interrupted, cancel=cancel)
            except BrainError as exc:
                checks["cancelled_without_partial_final"] = exc.code == "cancelled" and not interrupted.exists()
            else:
                checks["cancelled_without_partial_final"] = False
            class FullDisk:
                free = 0
            with patch("second_brain.resources.shutil.disk_usage", return_value=FullDisk()):
                try:
                    brain.store.put_blob_file(source)
                except BrainError as exc:
                    checks["disk_full_preserves_source"] = exc.code == "disk_full" and hash_file(source) == expected
                else:
                    checks["disk_full_preserves_source"] = False
            delivery.write_bytes(b"human edited copy")
            try:
                brain.store.materialize_blob(ref, delivery)
            except BrainError as exc:
                checks["human_edit_never_overwritten"] = exc.code == "resource_edited" and delivery.read_bytes() == b"human edited copy"
            else:
                checks["human_edit_never_overwritten"] = False
            vault = brain.store.vault
            parked = vault.with_name(vault.name + "-temporarily-unavailable")
            vault.rename(parked)
            try:
                pending = brain.call("memory", "capture", dict(title="Synthetic offline original", author="Fixture",
                    role="external", scope=["test"], path=str(source)))
                pending_ref = brain.store.get(pending["entity"])["payload"]["original"]
                checks["offline_original_saved"] = pending_ref.get("storage") == "pending_local" and not vault.exists()
                checks["offline_original_readable"] = hash_file(brain.store.verify_blob(pending_ref)) == expected
            finally:
                parked.rename(vault)
            promoted = brain.store.promote_pending()
            checks["promoted_after_vault_returns"] = promoted["promoted"] == 1 and hash_file(brain.store.verify_blob(ref)) == expected
            checks["queue_not_deleted_to_hide_pending"] = brain.sync.status()["pending_events"] >= 2
            checks["integrity"] = brain.store.integrity() == "ok"
        finally:
            brain.store.close()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        rss_bytes = rss if sys.platform == "darwin" else rss * 1024
    except ImportError:
        rss_bytes = None
    checks["bounded_python_allocations"] = peak < 64 * 1024**2
    checks["candidate_unchanged"] = runtime_fingerprint(ROOT)[0] == expected_runtime
    return dict(passed=all(checks.values()), runtime_sha256=expected_runtime, checks=checks,
                source_bytes=size_mib*1024**2, elapsed_seconds=time.monotonic()-started,
                python_tracemalloc_peak_bytes=peak, process_peak_rss_bytes=rss_bytes,
                python=platform.python_version(), system=platform.system(), synthetic_only=True,
                cloud_verification=False, model_calls=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size-mib", type=int, default=1024)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if not 1 <= args.size_mib <= 8192:
        parser.error("size-mib must be between 1 and 8192")
    result = run(args.size_mib)
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(canonical(result))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
