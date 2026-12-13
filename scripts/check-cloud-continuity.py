"""Explicit live remote acceptance with synthetic data, never an automatic test.

Creates new instances and writes to the dedicated private repository supplied by
the operator. It does not create accounts, read secrets or change credentials.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from second_brain.api import Brain
from second_brain.setup import setup
from second_brain.store import require, now
from second_brain.sync import restore

parser = argparse.ArgumentParser()
parser.add_argument("root", type=Path)
parser.add_argument("repository", help="owner/dedicated-private-data-repository")
parser.add_argument("--authorization", required=True)
parser.add_argument("--branch", default=None, help="Rama nueva y dedicada en el repositorio de ensayo; sin ella el repositorio debe estar vacío")
args = parser.parse_args()
require(args.authorization.strip(), "Explicit remote-test authorization required")
root = args.root.resolve()
require(not root.exists(), "Use a new fixture root")
metadata = json.loads(subprocess.run(["gh", "repo", "view", args.repository,
    "--json", "nameWithOwner,isPrivate,url,defaultBranchRef"], capture_output=True, text=True, check=True).stdout)
require(metadata["isPrivate"], "This test only uses private data repositories")
remote = metadata["url"] + ".git"
refs = subprocess.run(["git", "ls-remote", remote], capture_output=True, text=True, check=True,
                      env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}).stdout.strip()
branch = args.branch or "main"
if args.branch:
    require(all(c.isalnum() or c in "-_/" for c in branch) and not branch.startswith("-"), "Branch name invalid")
    require(("refs/heads/" + branch) not in refs, "Use a branch that does not exist yet on the dedicated test repository")
    require("sync-test" in args.repository, "A dedicated branch is only accepted on a dedicated sync-test repository")
else:
    require(not refs, "Use an empty dedicated data repository; never reuse code or user data")
root.mkdir()
setup(root / "sender")
(root / "sender" / ".synthetic-acceptance-fixture").write_text("Fictional cloud continuity acceptance.\n")
a = Brain(root / "sender")
b = None
try:
    a.onboard("Ana ficticia", "Ensayo de continuidad", "Estos datos son ficticios para probar la continuidad.")
    text = "Reflexión ficticia: hoy prefiero descansar antes de volver al borrador.\n"
    source = a.memory.capture(title="Reflexión ficticia", author="Ana ficticia", role="user", scope=["ensayo"], text=text)
    a.sync.configure("git", remote, args.authorization, branch)
    first = a.sync.run()
    require(first["verified"], "Remote sync not verified: " + str(first))
    # Two channels: events travel by Git; originals live in the vault folder that Dropbox copies between
    # computers. The receiver points at the same vault folder, as a second Mac with Dropbox would.
    recovered = restore(root / "receiver", "git", remote, args.authorization, branch, vault=str(a.store.vault))
    require(recovered["complete"], "Restore incomplete")
    (root / "receiver" / ".synthetic-acceptance-fixture").write_text("Fictional cloud continuity acceptance.\n")
    b = Brain(root / "receiver")
    original = b.memory.original(source["entity"])
    require(Path(original["path"]).read_bytes() == text.encode(), "Original differs on receiver")
    require(a.store.config["instance"] == b.store.config["instance"], "Instance identity changed")
    require(a.store.config["device"] != b.store.config["device"], "Device identity was copied")
    update = b.memory.capture(title="Aclaración ficticia", author="Ana ficticia", role="user", scope=["ensayo"], text="El borrador se continuará mañana; esta es una nota ficticia.")
    require(b.sync.run()["verified"], "Receiver change not verified remotely")
    fresh = a.context("aclaración ficticia")
    require(fresh["freshness"]["verified"], "Sender failed to refresh before reading")
    require(a.store.get(update["entity"])["id"] == update["id"], "Receiver update missing")
    print(json.dumps({"kind": "live_private_GitHub_synthetic_continuity", "at": now(),
        "repository": metadata["url"], "branch": branch, "private_checked_before_write": True,
        "first_sync": first, "restore_complete": True, "same_instance_distinct_devices": True,
        "source_entity": source["entity"], "original_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "original_bytes_equal": True, "receiver_update": update["id"],
        "freshness_before_context": fresh["freshness"], "sender_integrity": a.store.integrity(),
        "receiver_integrity": b.store.integrity(),
        "limits": ["Two instances on one physical Mac sharing one originals folder (as Dropbox would), not two Mac acceptance",
                   "Existing host GitHub authentication, not first-time OAuth onboarding",
                   "Only fictional data; no private vault or credentials exported",
                   "Remote availability verified at the recorded observation"]}, ensure_ascii=False, indent=2))
finally:
    a.store.close()
    if b:
        b.store.close()
