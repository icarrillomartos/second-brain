"""Run one authorized synthetic acceptance turn through the installed Codex CLI.

The fixture is a new instance, not the author's vault. Prompts are supplied as files
so the agent sees ordinary user language, without the evaluator's expected answer.
Each turn has a fresh ephemeral conversation: continuity must come from the instance.
Raw output remains in build/, never in public evidence without manual review.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from second_brain.setup import setup
from second_brain.store import Store, require


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("prompt", type=Path)
    parser.add_argument("--label", required=True)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    label = args.label
    require(label.replace("-", "").replace("_", "").isalnum(), "Use a simple evidence label")
    marker = root / ".synthetic-acceptance-fixture"
    if args.create:
        require(not root.exists(), "A new fixture must not already exist")
        setup(root)
        marker.write_text("Fictional acceptance data only; no personal instance.\n")
    require(marker.is_file(), "Run only on an explicitly created acceptance fixture")
    output = SOURCE / "build" / "native-cycle"
    output.mkdir(parents=True, exist_ok=True)
    require(not (output / (label + ".jsonl")).exists(), "Preserve existing evidence; choose a new label")
    prompt = args.prompt.read_text()
    (output / (label + "-prompt.txt")).write_text(prompt)
    command = [shutil.which("codex") or "codex", "exec", "--ignore-user-config", "--ephemeral",
               "--skip-git-repo-check", "--approve-for-me", "--model", "gpt-6-astra",
               "-c", 'model_reasoning_effort="max"', "-C", str(root),
               "-c", "mcp_servers.second_brain.command=" + json.dumps(sys.executable),
               "-c", "mcp_servers.second_brain.args=" + json.dumps(["-m", "second_brain", "--root", str(root), "serve"]),
               "-c", "mcp_servers.second_brain.env.PYTHONPATH=" + json.dumps(str(SOURCE)),
               "--json", "-o", str(output / (label + "-final.md")), "-"]
    source_files = {str(p.relative_to(SOURCE)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted((SOURCE / "second_brain").glob("*.py"))}
    (output / (label + "-selection.json")).write_text(json.dumps({
        "synthetic": True, "fresh_conversation": True, "model_requested": "gpt-6-astra",
        "effort_requested": "max", "approval_mode": "native_automatic_review",
        "not_proven": ["desktop_UI", "nontechnical_person", "independent_backend_identity"],
        "command": command, "runtime_source_sha256": source_files,
        "installed_guidance_sha256": {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                                     for name in ("AGENTS.md", "CLAUDE.md", "METHOD.md") if (root / name).is_file()},
    }, ensure_ascii=False, indent=2))
    with (output / (label + ".jsonl")).open("w") as events, (output / (label + "-stderr.txt")).open("w") as errors:
        completed = subprocess.run(command, input=prompt, text=True, stdout=events, stderr=errors)
    store = Store(root)
    try:
        summary = {"exit_code": completed.returncode, "label": label,
                   "state_counts": {kind: len(store.all(kind)) for kind in
                                    ("source", "note", "job", "receipt", "feedback", "preference", "capability")}}
        (output / (label + "-state.json")).write_text(json.dumps(summary, indent=2))
        print(json.dumps(summary))
    finally:
        store.close()
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
