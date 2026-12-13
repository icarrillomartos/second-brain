"""Extract reviewable evidence from a synthetic native run.

Call only for fixtures created by run-native-turn.py. This is a mechanical record,
not a semantic pass/fail evaluator. Read the resulting file before publication.
"""
import hashlib
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
label = sys.argv[1]
if not label.replace("-", "").replace("_", "").isalnum():
    raise SystemExit("Invalid label")
base = root / "build/native-cycle"
raw = (base / (label + ".jsonl")).read_bytes()
rows = [json.loads(line) for line in raw.splitlines()]
selection = json.loads((base / (label + "-selection.json")).read_text())
if not selection["synthetic"]:
    raise SystemExit("Not a synthetic fixture")
steps = []
for index, event in enumerate(rows):
    if event.get("type") != "item.completed":
        continue
    item = event["item"]
    if item["type"] == "mcp_tool_call" and item.get("server") == "second_brain":
        steps.append({"event_index": index, **item})
    elif item["type"] == "agent_message":
        steps.append({"event_index": index, "type": "agent_message", "text": item.get("text", "")})
    elif item["type"] == "command_execution":
        # Never copy arbitrary shell output from the user's host into evidence.
        steps.append({"event_index": index, "type": "command_execution", "command": item.get("command"), "exit_code": item.get("exit_code")})
    elif item["type"] == "web_search":
        steps.append({"event_index": index, "type": "web_search", "query": item.get("query"), "action": item.get("action"),
                      "sources": [{key: source[key] for key in ("title", "url", "domain") if key in source}
                                  for source in item.get("results", [])]})
calls = [step for step in steps if step["type"] == "mcp_tool_call"]
result = {
    "label": label, "kind": "synthetic_native_codex_conversation", "selection": selection,
    "prompt": (base / (label + "-prompt.txt")).read_text(),
    "final": (base / (label + "-final.md")).read_text(),
    "completed": any(row.get("type") == "turn.completed" for row in rows),
    "state_after_turn": json.loads((base / (label + "-state.json")).read_text()),
    "mcp_calls": len(calls), "failed_mcp_calls": sum(step.get("status") == "failed" for step in calls),
    "usage_reported_by_cli": [row["usage"] for row in rows if row.get("type") == "turn.completed" and "usage" in row],
    "raw_trace_sha256": hashlib.sha256(raw).hexdigest(), "steps": steps,
    "limits": ["Synthetic user, not a nontechnical person's usability test", "Fresh CLI conversation, not Desktop",
               "Model names supplied in sb_usage are agent reports unless independently evidenced",
               "No causal cost comparison or semantic pass is inferred by this script"],
}
destination = root / "docs/evidence" / ("native-" + label + ".json")
destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"path": str(destination), "calls": len(calls), "failed": result["failed_mcp_calls"]}))
