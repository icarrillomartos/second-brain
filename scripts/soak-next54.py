#!/usr/bin/env python3
"""Observe an unchanged candidate for 48 real hours using disposable local peers.

No model calls, credentials, personal instance, or public network. Interruptions
longer than two sampling intervals do not count as observed time. A short probe
cannot pass the release gate. State and samples remain outside the repository.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from second_brain.api import Brain
from second_brain.coordinator import SyncCoordinator
from second_brain.release_evidence import runtime_fingerprint
from second_brain.store import Store, atomic, canonical
from second_brain.sync import restore


def stamp():
    return datetime.now(timezone.utc).isoformat()


WRITER = '''import json,sys
from second_brain.api import Brain
b=Brain(sys.argv[1]);b.call("context","begin",{})
event=b.call("memory","capture",dict(title="Synthetic soak "+sys.argv[2],
 author="Fictional test source",role="external",scope=["soak"],text="Fixture "+sys.argv[2]))
print(json.dumps({"event":event["id"],"entity":event["entity"],"session":b.session["id"]}))
b.store.close()
'''


def refresh(peers, coordinators):
    for _ in range(5):
        for coordinator in coordinators:
            request = coordinator.request("soak-check", priority=True)
            if not request.get("queued"):
                raise RuntimeError("Coordinator did not persist request")
            coordinator.wait(request["request_id"], 10)
        ids = []
        for peer in peers:
            store = Store(peer, readonly=True)
            try:
                ids.append({row[0] for row in store.db.execute("SELECT id FROM events")})
            finally:
                store.close()
        if ids[0] == ids[1]:
            return ids[0]
    raise RuntimeError("Peers did not converge within bounded checks")


def start_services(peers, base, env):
    processes = []
    for index, peer in enumerate(peers):
        with (base / ("service-" + str(index) + ".log")).open("a") as log:
            processes.append(subprocess.Popen([sys.executable, "-m", "second_brain.coordinator",
                "--root", str(peer)], cwd=base, stdout=log, stderr=log, env=env))
    return processes


def stop_services(processes):
    for process in processes:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)


def execute(args):
    base = Path(args.state_dir).expanduser().resolve()
    if base == ROOT or ROOT in base.parents:
        raise SystemExit("Observation state must remain outside the repository")
    base.mkdir(parents=True, exist_ok=True)
    fingerprint, files = runtime_fingerprint(ROOT)
    state_path = base / "observation.json"
    if state_path.exists():
        state = json.loads(state_path.read_text())
        if state["runtime_sha256"] != fingerprint:
            raise SystemExit("Candidate changed: use a new observation directory")
    else:
        state = dict(schema=1, status="running", started_at=stamp(), finished_at=None,
                     runtime_sha256=fingerprint, runtime_files=files, observed_seconds=0,
                     samples=0, failures=[], restarts=0, excluded_gap_seconds=0,
                     duration_required_seconds=48*3600, model_calls=0,
                     scope="two_isolated_local_peers_not_two_physical_computers")
    if state["failures"]:
        raise SystemExit("Previous failure must be investigated; start a new observation after correction")
    peers = [base / "peer-a", base / "peer-b"]
    remote = base / "remote"
    if not (peers[0] / "instance.json").exists():
        Store.create(peers[0]).close()
        brain = Brain(peers[0])
        brain.sync.configure("folder", str(remote), "Synthetic isolated soak only")
        brain.sync.run()
        brain.store.close()
        restore(peers[1], "folder", str(remote), "Synthetic isolated soak only")
    coordinators = [SyncCoordinator(peer) for peer in peers]
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    services = start_services(peers, base, env)
    previous_tick = None
    iterations = 0
    atomic(state_path, canonical(state))
    try:
        while state["observed_seconds"] < 48*3600:
            if runtime_fingerprint(ROOT)[0] != fingerprint:
                raise RuntimeError("Candidate changed during observation")
            tick = time.monotonic()
            cycle = state["samples"] + 1
            processes = [subprocess.Popen([sys.executable, "-c", WRITER, str(peers[i % 2]),
                         str(cycle) + "-" + str(i)], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, env=env) for i in range(4)]
            written = []
            try:
                for process in processes:
                    out, err = process.communicate(timeout=30)
                    if process.returncode:
                        raise RuntimeError("Writer failed: " + err[-2000:])
                    written.append(json.loads(out))
            finally:
                for process in processes:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=10)
            if len({item["session"] for item in written}) != 4:
                raise RuntimeError("Independent sessions collided")
            offline_checked = False
            if cycle % 5 == 0:
                # Hide the same local destination temporarily. Keep its identity
                # fixed so this measures an outage, not destination migration.
                parked = base / "remote-parked"
                os.replace(remote, parked)
                # A missing folder would be recreated by FolderRemote. Occupy
                # this disposable destination with a file to exercise unavailability.
                marker = b"synthetic offline destination\n"
                with remote.open("xb") as stream:
                    stream.write(marker)
                try:
                    request = coordinators[0].request("soak-offline", priority=True)
                    coordinators[0].wait(request["request_id"], 10)
                    check = Brain(peers[0])
                    try:
                        start = time.monotonic()
                        opened = check.context()
                        if not opened["local_ready"] or time.monotonic() - start > 2:
                            raise RuntimeError("Local begin blocked behind failed synchronization")
                    finally:
                        check.store.close()
                    offline_checked = True
                finally:
                    # Stop both test services while restoring the test directory
                    # so neither can recreate it in the unlink/rename gap.
                    stop_services(services)
                    if remote.read_bytes() != marker:
                        raise RuntimeError("Offline fixture marker changed; retaining both paths")
                    remote.unlink()
                    os.replace(parked, remote)
                    services = start_services(peers, base, env)
                    state["restarts"] += 1
            if cycle % 8 == 0:
                stop_services(services)
                services = start_services(peers, base, env)
                state["restarts"] += 1
            event_ids = refresh(peers, coordinators)
            if not {item["event"] for item in written} <= event_ids:
                raise RuntimeError("A committed event disappeared")
            pending = []
            for peer in peers:
                check = Brain(peer, readonly=True)
                try:
                    status = check.sync.status()
                    pending.append(status["pending_events"])
                    if check.store.integrity() != "ok":
                        raise RuntimeError("Store integrity check failed")
                finally:
                    check.store.close()
            if any(pending):
                raise RuntimeError("Confirmed peers retained pending events")
            if previous_tick is not None:
                interval = tick - previous_tick
                if 0 < interval <= args.interval_seconds * 2:
                    state["observed_seconds"] += interval
                else:
                    state["excluded_gap_seconds"] += max(0, interval)
            previous_tick = tick
            state["samples"] += 1
            state["last_sample_at"] = stamp()
            sample = dict(at=stamp(), cycle=cycle, events=len(event_ids), pending=pending,
                          clients=4, offline_local_destination_checked=offline_checked,
                          observed_seconds=state["observed_seconds"])
            with (base / "samples.jsonl").open("a") as stream:
                stream.write(json.dumps(sample, sort_keys=True) + "\n")
                stream.flush(); os.fsync(stream.fileno())
            atomic(state_path, canonical(state))
            print(json.dumps(sample), flush=True)
            iterations += 1
            if args.max_cycles and iterations >= args.max_cycles:
                state["status"] = "probe_completed_not_48h"
                break
            time.sleep(max(0, args.interval_seconds - (time.monotonic() - tick)))
        if state["observed_seconds"] >= 48*3600:
            state.update(status="passed", finished_at=stamp())
    except BaseException as exc:
        state.update(status="interrupted" if isinstance(exc, KeyboardInterrupt) else "failed")
        if not isinstance(exc, KeyboardInterrupt):
            state["failures"].append(dict(at=stamp(), error=type(exc).__name__ + ": " + str(exc)))
        raise
    finally:
        stop_services(services)
        atomic(state_path, canonical(state))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--interval-seconds", type=int, default=60)
    parser.add_argument("--max-cycles", type=int, default=0)
    args = parser.parse_args()
    if args.interval_seconds < 10 or args.max_cycles < 0:
        parser.error("interval must be >=10 seconds and max-cycles >=0")
    execute(args)
