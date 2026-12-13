"""Collect a marked synthetic Desktop test, without internal reasoning or API blobs.

This reads the test session's diagnostic JSONL, not the user's other conversations.
Tool IDs and model-message IDs are deduplicated because Desktop repeats records.
No automatic semantic verdict is produced. Review the output before publication.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
from second_brain.store import Store, require

parser = argparse.ArgumentParser()
parser.add_argument("root", type=Path)
parser.add_argument("trace", type=Path)
parser.add_argument("--label", required=True)
parser.add_argument("--ui-driver", choices=("human-assisted", "computer-use"), default="human-assisted")
args = parser.parse_args()
root = args.root.resolve()
require((root / ".synthetic-acceptance-fixture").is_file(), "Only collect a marked synthetic fixture")
require(args.label.replace("-", "").isalnum(), "Use a simple evidence label")
raw = args.trace.read_bytes()
rows = [json.loads(line) for line in raw.splitlines()]
calls, results, usage, messages = {}, {}, {}, {}
models, versions, efforts = set(), set(), set()
for index, row in enumerate(rows):
    if row.get("type") not in {"assistant", "user"}:
        continue
    require(Path(row["cwd"]).resolve() == root, "Trace belongs to a different workspace")
    message = row.get("message", {})
    versions.add(row.get("version", "not_reported"))
    if row.get("effort"):
        efforts.add(str(row["effort"]))
    if message.get("model"):
        models.add(message["model"])
    if message.get("id") and message.get("usage"):
        usage[message["id"]] = message["usage"]
    content = message.get("content", [])
    if isinstance(content, str):
        messages[row["uuid"]] = {"role": message.get("role"), "text": content, "event_index": index}
        continue
    visible = [part["text"] for part in content if part.get("type") == "text"]
    if visible:
        messages[row["uuid"]] = {"role": message.get("role"), "text": "\n".join(visible), "event_index": index}
    for part in content:
        if part.get("type") == "tool_use" and part.get("name", "").startswith("mcp__second_brain__"):
            calls[part["id"]] = {"id": part["id"], "name": part["name"], "arguments": part["input"], "event_index": index}
        elif part.get("type") == "tool_result":
            results[part["tool_use_id"]] = {"is_error": bool(part.get("is_error")), "content": part.get("content"), "event_index": index}
steps = [{**call, "result": results.get(key)} for key, call in calls.items()]
store = Store(root)
try:
    receipts = []
    for event in store.all("receipt"):
        receipts.append({"entity": event["entity"], "revision": event["id"], "at": event["at"],
                         "artifacts": {name: {"sha256": artifact["content"]["$blob"],
                                               "text": store.read_blob(artifact["content"]).decode("utf-8")}
                                       for name, artifact in event["payload"]["artifacts"].items()}})
    report = {"kind": "synthetic_native_claude_desktop", "label": args.label, "root": str(root),
              "instance": store.config["instance"], "trace_sha256": hashlib.sha256(raw).hexdigest(),
              "models_reported_by_native_log": sorted(models), "client_versions": sorted(versions),
              "efforts_reported_by_native_log": sorted(efforts), "mcp_calls": len(steps),
              "failed_mcp_calls": sum(bool(s["result"] and s["result"]["is_error"]) for s in steps),
              "messages": sorted(messages.values(), key=lambda m: m["event_index"]), "steps": steps,
              "usage_by_unique_message": usage, "receipts": receipts,
              "state_counts": {kind: len(store.all(kind)) for kind in ("source", "note", "profile", "job", "receipt", "feedback", "preference")},
              "ui_driver": args.ui_driver,
              "limits": [("Fictional user and human assistance sending the UI message" if args.ui_driver == "human-assisted"
                          else "Fictional user; prompts and answers entered through Computer Use"),
                         "Native log model identity, not independent backend certification",
                         "Usage fields retained as reported; no cross-provider cost inference",
                         "Receipt existence alone does not prove the final answer matches it"]}
finally:
    store.close()
path = SOURCE / "docs/evidence" / ("native-" + args.label + ".json")
require(not path.exists(), "Preserve previous evidence; choose another label")
path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"path": str(path), "calls": report["mcp_calls"], "failed": report["failed_mcp_calls"], "models": report["models_reported_by_native_log"]}))
