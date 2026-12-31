"""Bind 5.4 observations to the implementation actually exercised."""
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

DECISIONS = ["R" + str(n) for n in range(1, 18)] + ["S" + str(n) for n in range(1, 10)] + ["X" + str(n) for n in range(1, 10)]


def runtime_fingerprint(root):
    root = Path(root)
    names = list((root / "second_brain").glob("*.py"))
    names += list((root / "installer").rglob("*.py"))
    names += [root / "pyproject.toml"]
    names += [root / "scripts" / name for name in (
        "soak-next54.py", "check-next54.py", "check-large-resource.py", "benchmark-next54.py")]
    files = {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in sorted(names) if path.is_file()}
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(), files


def finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def valid_soak_duration(soak):
    try:
        start, end = (datetime.fromisoformat(soak[key]) for key in ("started_at", "finished_at"))
        duration = (end - start).total_seconds()
        observed = soak.get("observed_seconds")
        return bool(start.tzinfo and end.tzinfo and finite_number(observed)
                    and 48*3600 <= observed <= duration + 2
                    and end <= datetime.now(timezone.utc)
                    and type(soak.get("samples")) is int and soak["samples"] >= 48)
    except (KeyError, ValueError, TypeError, OverflowError):
        return False


def evidence_files(root, entries):
    if not isinstance(entries, list) or not entries:
        return None
    found = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            return None
        relative = Path(entry["path"])
        file = root / relative
        if relative.is_absolute() or ".." in relative.parts or root not in file.resolve().parents or not file.is_file():
            return None
        if hashlib.sha256(file.read_bytes()).hexdigest() != entry.get("sha256"):
            return None
        role = entry.get("role", entry["path"])
        if role in found:
            return None
        found[role] = file
    return found


def valid_soak_evidence(root, soak, fingerprint):
    files = evidence_files(root, soak.get("evidence"))
    if not files or not {"observation", "samples"} <= set(files):
        return False
    try:
        observation = json.loads(files["observation"].read_text(encoding="utf-8"))
        keys = ("status", "runtime_sha256", "started_at", "finished_at", "observed_seconds", "samples", "failures")
        if any(observation.get(key) != soak.get(key) for key in keys) or not valid_soak_duration(observation):
            return False
        previous, previous_time, count = -1, None, 0
        start = datetime.fromisoformat(soak["started_at"])
        end = datetime.fromisoformat(soak["finished_at"])
        with files["samples"].open(encoding="utf-8") as stream:
            for line in stream:
                sample = json.loads(line)
                elapsed = sample.get("observed_seconds")
                at = datetime.fromisoformat(sample["at"])
                if (not finite_number(elapsed) or elapsed < previous or not at.tzinfo
                        or previous_time is not None and at <= previous_time
                        or at < start or at > end or elapsed > (at - start).total_seconds() + 2
                        or sample.get("clients") != 4 or sample.get("pending") != [0, 0]
                        or sample.get("cycle") != count + 1):
                    return False
                count += 1
                previous, previous_time = elapsed, at
        return (count == soak["samples"] and previous == soak["observed_seconds"]
                and observation.get("runtime_sha256") == fingerprint and observation.get("restarts", 0) > 0)
    except (OSError, KeyError, ValueError, TypeError):
        return False


def check_next54(root):
    root = Path(root).resolve()
    path = root / "docs/requirements/next54-status.json"
    if not path.is_file():
        return {"passed": False, "problems": ["Missing 5.4 acceptance evidence"]}
    state = json.loads(path.read_text(encoding="utf-8"))
    fingerprint, _ = runtime_fingerprint(root)
    problems = []
    if state.get("runtime_sha256") != fingerprint:
        problems.append("5.4 evidence does not bind the current implementation")
    rows = {item["id"]: item for item in state.get("requirements", [])}
    for identity in DECISIONS:
        row = rows.get(identity, {})
        if row.get("status") != "verified" or not row.get("evidence"):
            problems.append(identity + ": pending 5.4 acceptance")
            continue
        if not evidence_files(root, row["evidence"]):
            problems.append(identity + ": missing or changed evidence")
    soak = state.get("soak", {})
    if (soak.get("status") != "passed" or soak.get("runtime_sha256") != fingerprint
            or not valid_soak_duration(soak) or not valid_soak_evidence(root, soak, fingerprint)
            or soak.get("failures") != []):
        problems.append("48-hour real observation has not passed on this implementation")
    for name in ("quality_comparison", "native_clients", "upgrade_restore", "platforms"):
        result = state.get(name, {})
        if result.get("status") != "passed" or result.get("runtime_sha256") != fingerprint:
            problems.append(name + ": missing current observation")
        files = evidence_files(root, result.get("evidence"))
        try:
            report = json.loads(files["report"].read_text(encoding="utf-8")) if files else {}
            checks = report.get("checks")
            valid = (report.get("kind") == name and report.get("status") == "passed"
                     and report.get("runtime_sha256") == fingerprint
                     and isinstance(checks, list) and bool(checks)
                     and all(isinstance(check, dict) and check.get("passed") is True
                             and check.get("evidence") for check in checks))
        except (KeyError, OSError, ValueError, TypeError):
            valid = False
        if not valid:
            problems.append(name + ": missing hashed observation report and checks")
    return {"passed": not problems, "runtime_sha256": fingerprint, "problems": problems}
