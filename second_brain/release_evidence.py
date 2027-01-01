"""Bind 5.4 observations to the implementation actually exercised."""
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

DECISIONS = ["R" + str(n) for n in range(1, 18)] + ["S" + str(n) for n in range(1, 10)] + ["X" + str(n) for n in range(1, 10)]
LEGACY_FALLBACK_REQUIREMENTS = {"R1", "R5", "R17"}
LEGACY_EXCLUSIONS = {"X5", "X6"}
LEGACY_CHECKS = {
    "habitual_begin_orient_search_read",
    "brief_read_many_explicit_only",
    "full_mcp_descriptions_and_exact_schemas",
    "cross_adapter_compatibility",
    "managed_upgrade_and_human_preservation",
    "r17_failed_experiment_preserved",
    "r17_measurement_and_documentation_complete",
}
R17_MEASUREMENT_SUBCHECKS = {
    "method_results_and_losses_documented",
    "post_step_context_cost_observed",
}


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


def _entry_matches(entries, path, sha256):
    return isinstance(entries, list) and any(
        isinstance(entry, dict) and entry.get("path") == path and entry.get("sha256") == sha256
        for entry in entries
    )


def _exact_string_set(value, expected):
    return (isinstance(value, list) and all(isinstance(item, str) for item in value)
            and len(value) == len(set(value)) and set(value) == expected)


def _valid_failed_r17(root, quality, r17, fingerprint=None):
    if not isinstance(quality, dict) or not isinstance(r17, dict):
        return None
    path = quality.get("report")
    sha256 = quality.get("report_sha256")
    if not isinstance(path, str) or not isinstance(sha256, str):
        return None
    evidence = r17.get("evidence")
    if not _entry_matches(evidence, path, sha256):
        return None
    files = evidence_files(root, [{"path": path, "sha256": sha256, "role": "r17"}])
    if not files:
        return None
    try:
        report = json.loads(files["r17"].read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    cases = report.get("paired_cases")
    if (quality.get("status") != "failed" or r17.get("status") != "failed"
            or report.get("status") != "quality_noninferiority_not_met"
            or report.get("release_approved") is not False
            or type(report.get("inferior_pairs54")) is not int or report["inferior_pairs54"] <= 0
            or not isinstance(cases, list) or not cases
            or not all(isinstance(case, dict) and "lost_vs53" in case for case in cases)):
        return None
    return {"path": path, "sha256": sha256, "report": report}


def _valid_post_step_cost(root, entry, fingerprint):
    files = evidence_files(root, entry.get("evidence")) if isinstance(entry, dict) else None
    if not files:
        return False
    valid = False
    for file in files.values():
        try:
            report = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            continue
        if not isinstance(report, dict):
            continue
        steps = report.get("steps")
        if (report.get("kind") != "r17_post_step_context_cost"
                or report.get("status") != "observed"
                or report.get("runtime_sha256") != fingerprint
                or not isinstance(steps, list) or len(steps) < 2):
            continue
        measured = []
        for step in steps:
            if (not isinstance(step, dict) or step.get("basis") != "provider_report"
                    or type(step.get("input_tokens")) is not int or step["input_tokens"] <= 0
                    or not isinstance(step.get("phase"), str) or not step["phase"]
                    or not isinstance(step.get("trial_id"), str) or not step["trial_id"]
                    or not isinstance(step.get("call_id"), str) or not step["call_id"]):
                continue
            observation_files = evidence_files(root, step.get("evidence"))
            if not observation_files:
                continue
            observed_step = False
            for observation_file in observation_files.values():
                try:
                    observation = json.loads(observation_file.read_text(encoding="utf-8"))
                except (OSError, ValueError, TypeError):
                    continue
                if (isinstance(observation, dict)
                        and observation.get("kind") == "provider_usage_observation"
                        and observation.get("status") == "observed"
                        and observation.get("runtime_sha256") == fingerprint
                        and observation.get("trial_id") == step["trial_id"]
                        and observation.get("call_id") == step["call_id"]
                        and observation.get("phase") == step["phase"]
                        and observation.get("input_tokens") == step["input_tokens"]):
                    observed_step = True
                    break
            if observed_step:
                measured.append(step)
        trial_ids = {step["trial_id"] for step in measured}
        call_ids = {step["call_id"] for step in measured}
        initial = [step for step in measured if step["phase"] in {"initial", "first_step"}]
        later = [step for step in measured if step["phase"] not in {"initial", "first_step"}]
        if (len(measured) >= 2 and len(trial_ids) == 1 and len(call_ids) == len(measured)
                and initial and later):
            valid = True
            break
    return valid


def valid_legacy_fallback(root, state, fingerprint):
    """Validate a narrowly scoped route fallback while retaining the failed trial."""
    route = state.get("legacy_fallback")
    if not isinstance(route, dict) or route.get("status") != "accepted_with_legacy_fallback":
        return False
    if (route.get("runtime_sha256") != fingerprint
            or not _exact_string_set(route.get("requirements"), LEGACY_FALLBACK_REQUIREMENTS)
            or route.get("substituted_condition") != "optimization_activation_noninferiority"
            or not _exact_string_set(route.get("non_waived_commitments"), {
                "r17_method_results_losses", "r17_post_step_context_cost"})):
        return False
    report_ref = route.get("report")
    failed_ref = route.get("r17_failed_report")
    if not isinstance(report_ref, dict) or not isinstance(failed_ref, dict):
        return False
    report_files = evidence_files(root, [report_ref])
    if not report_files:
        return False
    requirements = state.get("requirements")
    if not isinstance(requirements, list):
        return False
    failed = _valid_failed_r17(root, state.get("quality_comparison", {}),
                               next((row for row in requirements if isinstance(row, dict)
                                     and row.get("id") == "R17"), {}))
    if not failed or (failed_ref.get("path"), failed_ref.get("sha256")) != (failed["path"], failed["sha256"]):
        return False
    try:
        report = json.loads(report_files[report_ref.get("role", report_ref.get("path"))].read_text(encoding="utf-8"))
    except (KeyError, OSError, ValueError, TypeError):
        return False
    if (not isinstance(report, dict)
            or report.get("kind") != "legacy_fallback"
            or report.get("status") != "accepted_with_legacy_fallback"
            or report.get("runtime_sha256") != fingerprint
            or not _exact_string_set(report.get("requirements"), LEGACY_FALLBACK_REQUIREMENTS)
            or report.get("substituted_condition") != "optimization_activation_noninferiority"
            or not _exact_string_set(report.get("non_waived_commitments"), {
                "r17_method_results_losses", "r17_post_step_context_cost"})
            or report.get("r17_failed_report") != {"path": failed["path"], "sha256": failed["sha256"]}):
        return False
    checks = report.get("checks")
    if not isinstance(checks, list) or len(checks) != len(LEGACY_CHECKS):
        return False
    indexed = {}
    for check in checks:
        if (not isinstance(check, dict) or not isinstance(check.get("id"), str)
                or check.get("id") not in LEGACY_CHECKS
                or check.get("passed") is not True or check["id"] in indexed
                or not evidence_files(root, check.get("evidence"))):
            return False
        indexed[check["id"]] = check
    if set(indexed) != LEGACY_CHECKS:
        return False
    failed_check = indexed["r17_failed_experiment_preserved"]
    if not _entry_matches(failed_check.get("evidence"), failed["path"], failed["sha256"]):
        return False
    measurement = indexed["r17_measurement_and_documentation_complete"]
    subchecks = measurement.get("subchecks")
    if not isinstance(subchecks, list) or len(subchecks) != len(R17_MEASUREMENT_SUBCHECKS):
        return False
    subindexed = {}
    for subcheck in subchecks:
        if (not isinstance(subcheck, dict) or not isinstance(subcheck.get("id"), str)
                or subcheck.get("id") not in R17_MEASUREMENT_SUBCHECKS
                or subcheck.get("passed") is not True or subcheck["id"] in subindexed
                or not evidence_files(root, subcheck.get("evidence"))):
            return False
        subindexed[subcheck["id"]] = subcheck
    if set(subindexed) != R17_MEASUREMENT_SUBCHECKS:
        return False
    method_evidence = subindexed["method_results_and_losses_documented"].get("evidence")
    if not _entry_matches(method_evidence, failed["path"], failed["sha256"]):
        return False
    method_files = evidence_files(root, method_evidence)
    method_documented = False
    for file in method_files.values() if method_files else ():
        try:
            method_report = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            continue
        if (isinstance(method_report, dict)
                and method_report.get("kind") == "r17_method_results_losses"
                and method_report.get("status") == "documented"
                and method_report.get("runtime_sha256") == fingerprint
                and method_report.get("failed_report") == {"path": failed["path"], "sha256": failed["sha256"]}
                and isinstance(method_report.get("method"), str) and method_report["method"].strip()
                and method_report.get("results") and method_report.get("losses")):
            method_documented = True
            break
    if not method_documented:
        return False
    if not _valid_post_step_cost(root, subindexed["post_step_context_cost_observed"], fingerprint):
        return False
    rows = {row.get("id"): row for row in state.get("requirements", []) if isinstance(row, dict)}
    for identity in ("R1", "R5"):
        row = rows.get(identity, {})
        if (row.get("status") != "accepted_with_legacy_fallback"
                or not _entry_matches(row.get("evidence"), report_ref.get("path"), report_ref.get("sha256"))):
            return False
    r17_row = rows.get("R17", {})
    acceptance = r17_row.get("acceptance")
    if (r17_row.get("status") != "failed" or not isinstance(acceptance, dict)
            or acceptance.get("status") != "accepted_with_legacy_fallback"
            or not _entry_matches(acceptance.get("evidence"), report_ref.get("path"), report_ref.get("sha256"))):
        return False
    return True


def valid_scope_exclusion(root, identity, row):
    if identity not in LEGACY_EXCLUSIONS or row.get("status") != "excluded_as_approved":
        return False
    files = evidence_files(root, row.get("evidence"))
    if not files:
        return False
    for file in files.values():
        try:
            report = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            continue
        if (isinstance(report, dict) and report.get("kind") == "scope_exclusion"
                and report.get("status") == "excluded_as_approved"
                and report.get("requirement") == identity
                and report.get("implemented") is False
                and isinstance(report.get("scope_basis"), str) and report["scope_basis"].strip()):
            return True
    return False


def check_next54(root, status_path="docs/requirements/next54-status.json"):
    root = Path(root).resolve()
    path = root / status_path
    if not path.is_file():
        return {"passed": False, "problems": ["Missing acceptance evidence: " + status_path]}
    state = json.loads(path.read_text(encoding="utf-8"))
    fingerprint, _ = runtime_fingerprint(root)
    problems = []
    if state.get("runtime_sha256") != fingerprint:
        problems.append("5.4 evidence does not bind the current implementation")
    rows = {item["id"]: item for item in state.get("requirements", [])}
    legacy_fallback_valid = valid_legacy_fallback(root, state, fingerprint)
    for identity in DECISIONS:
        row = rows.get(identity, {})
        if (identity == "R17" and row.get("status") == "failed"
                and isinstance(row.get("acceptance"), dict)
                and row["acceptance"].get("status") == "accepted_with_legacy_fallback"
                and legacy_fallback_valid
                and _entry_matches(row["acceptance"].get("evidence"),
                                   state.get("legacy_fallback", {}).get("report", {}).get("path"),
                                   state.get("legacy_fallback", {}).get("report", {}).get("sha256"))):
            continue
        if row.get("status") == "accepted_with_legacy_fallback":
            if identity not in LEGACY_FALLBACK_REQUIREMENTS or not legacy_fallback_valid:
                problems.append(identity + ": invalid or out-of-scope legacy fallback acceptance")
                continue
            continue
        if row.get("status") == "excluded_as_approved":
            if not valid_scope_exclusion(root, identity, row):
                problems.append(identity + ": exclusion lacks explicit scope evidence")
                continue
            continue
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
        if name == "quality_comparison" and legacy_fallback_valid:
            continue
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
