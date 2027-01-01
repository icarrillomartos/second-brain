"""Validate the owner's narrowly scoped 5.4 publication authorization."""
import hashlib
import json
import re
from pathlib import Path


AUTHORIZATION_PATH = "docs/evidence/next54/publication-authorization-5.4.json"
AUTHORIZATION_RECORD_SHA256 = "f5f42aaa636a3f30d882957c119fb8ae1cd5770521c460c533ffcce14bbad4a7"
AUTHORIZATION_541_PATH = "docs/evidence/next541/publication-authorization-5.4.1.json"
AUTHORIZATION_541_RECORD_SHA256 = "82f54ab0a93f59a8e2bdd09f7ae21ac28010ded54746119c76d74933143e856b"


def evaluate_54_publication(root, version, runtime_sha256, observed_open_conditions):
    """Return a fail-closed publication decision without changing evidence statuses.

    This authorization can account only for the open conditions listed in its
    reviewed record. It never excuses source-manifest, test, packaging, version,
    or other release-check failures supplied separately by the caller.
    """
    root = Path(root).resolve()
    path = root / AUTHORIZATION_PATH
    problems = []
    if version != "5.4.0":
        return {"authorized": False, "problems": ["Publication authorization applies only to 5.4.0"]}
    if not path.is_file():
        return {"authorized": False, "problems": ["Missing explicit 5.4 publication authorization"]}
    try:
        raw_record = path.read_bytes()
        record = json.loads(raw_record.decode("utf-8"))
    except (OSError, ValueError, TypeError):
        return {"authorized": False, "problems": ["Invalid 5.4 publication authorization"]}
    if hashlib.sha256(raw_record).hexdigest() != AUTHORIZATION_RECORD_SHA256:
        problems.append("5.4 publication authorization record hash mismatch")
    if not isinstance(record, dict) or record.get("schema") != 1:
        problems.append("Unsupported 5.4 publication authorization schema")
    if record.get("version") != version:
        problems.append("Publication authorization version mismatch")
    if record.get("runtime_sha256") != runtime_sha256:
        problems.append("Publication authorization runtime fingerprint mismatch")
    status_path = root / "docs/requirements/next54-status.json"
    try:
        status_bytes = status_path.read_bytes()
        status_hash = hashlib.sha256(status_bytes).hexdigest()
        status = json.loads(status_bytes)
    except OSError:
        status_hash = None
        status = None
    except (ValueError, TypeError):
        status_hash = None
        status = None
    if record.get("acceptance_status_sha256") != status_hash:
        problems.append("Publication authorization acceptance snapshot mismatch")
    broken_evidence = _broken_evidence_references(root, status)
    if broken_evidence:
        problems.append("5.4 acceptance evidence is missing or changed: " + "; ".join(broken_evidence))
    authorization = record.get("authorization", {})
    if (not isinstance(authorization, dict)
            or authorization.get("kind") != "owner_explicit_publication_instruction"
            or not isinstance(authorization.get("date"), str)
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", authorization.get("date", ""))
            or not isinstance(authorization.get("instruction_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", authorization.get("instruction_sha256", ""))
            or not isinstance(authorization.get("scope"), str)
            or not authorization.get("scope")):
        problems.append("Publication authorization record is incomplete")
    if record.get("publication_authorized") is not True:
        problems.append("Publication authorization is not active")
    if record.get("technical_acceptance_passed") is not False:
        problems.append("Technical acceptance must remain explicitly unpassed")
    allowed = record.get("allowed_open_conditions")
    if (not isinstance(allowed, list) or not all(isinstance(item, str) and item for item in allowed)
            or len(allowed) != len(set(allowed))):
        problems.append("Publication authorization open-condition list is invalid")
        allowed = []
    unexpected = sorted(set(observed_open_conditions) - set(allowed))
    if unexpected:
        problems.append("Unexpected release blocker(s): " + "; ".join(unexpected))
    return {
        "authorized": not problems,
        "problems": problems,
        "open_conditions": sorted(set(observed_open_conditions)),
        "allowed_open_conditions": allowed,
        "runtime_sha256": runtime_sha256,
    }


def evaluate_541_publication(root, version, runtime_sha256, observed_open_conditions):
    """Validate the separately pinned 5.4.1 patch-release decision.

    The 5.4.0 decision is intentionally not reused. Only named acceptance
    conditions may remain open; current test evidence, file integrity, version,
    runtime identity and any unexpected blocker remain hard requirements.
    """
    root = Path(root).resolve()
    path = root / AUTHORIZATION_541_PATH
    problems = []
    if version != "5.4.1":
        return {"authorized": False, "problems": ["Publication authorization applies only to 5.4.1"]}
    try:
        raw_record = path.read_bytes()
        record = json.loads(raw_record.decode("utf-8"))
    except (OSError, ValueError, TypeError):
        return {"authorized": False, "problems": ["Missing or invalid 5.4.1 publication authorization"]}
    if hashlib.sha256(raw_record).hexdigest() != AUTHORIZATION_541_RECORD_SHA256:
        problems.append("5.4.1 publication authorization record hash mismatch")
    if not isinstance(record, dict) or record.get("schema") != 1:
        problems.append("Unsupported 5.4.1 publication authorization schema")
    if record.get("version") != version:
        problems.append("5.4.1 publication authorization version mismatch")
    if record.get("runtime_sha256") != runtime_sha256:
        problems.append("5.4.1 publication authorization runtime fingerprint mismatch")

    status_relative = "docs/requirements/next541-status.json"
    status_path = root / status_relative
    try:
        status_bytes = status_path.read_bytes()
        status = json.loads(status_bytes.decode("utf-8"))
        status_hash = hashlib.sha256(status_bytes).hexdigest()
    except (OSError, ValueError, TypeError):
        status = None
        status_hash = None
    if record.get("acceptance_status_sha256") != status_hash:
        problems.append("5.4.1 acceptance snapshot hash mismatch")
    if not isinstance(status, dict) or status.get("candidate") != "5.4.1" or status.get("runtime_sha256") != runtime_sha256:
        problems.append("5.4.1 acceptance snapshot does not bind this implementation")
    broken_evidence = _broken_evidence_references(root, status)
    if broken_evidence:
        problems.append("5.4.1 acceptance evidence is missing or changed: " + "; ".join(broken_evidence))

    prior = root / "docs/requirements/next54-status.json"
    try:
        prior_hash = hashlib.sha256(prior.read_bytes()).hexdigest()
    except OSError:
        prior_hash = None
    if record.get("prior_5_4_0_status_sha256") != prior_hash:
        problems.append("5.4.0 historical acceptance snapshot changed")
    prior_authorization = root / AUTHORIZATION_PATH
    try:
        prior_authorization_hash = hashlib.sha256(prior_authorization.read_bytes()).hexdigest()
    except OSError:
        prior_authorization_hash = None
    if record.get("prior_5_4_0_authorization_sha256") != prior_authorization_hash:
        problems.append("5.4.0 historical publication authorization changed")

    tests = record.get("current_test_evidence")
    if not isinstance(tests, dict) or not isinstance(tests.get("path"), str):
        problems.append("5.4.1 current test evidence is missing")
    else:
        test_path = Path(tests["path"])
        candidate = root / test_path
        try:
            safe = (not test_path.is_absolute() and ".." not in test_path.parts
                    and candidate.resolve().is_relative_to(root) and candidate.is_file())
            test_bytes = candidate.read_bytes() if safe else b""
            test_report = json.loads(test_bytes.decode("utf-8")) if safe else {}
        except (OSError, ValueError, TypeError):
            safe, test_bytes, test_report = False, b"", {}
        if (not safe or hashlib.sha256(test_bytes).hexdigest() != tests.get("sha256")
                or test_report.get("version") != "5.4.1"
                or test_report.get("runtime_sha256") != runtime_sha256):
            problems.append("5.4.1 current test evidence is missing, changed, or stale")
        suite = test_report.get("suite") if isinstance(test_report, dict) else None
        if (not isinstance(suite, dict) or type(suite.get("tests")) is not int or suite["tests"] <= 0
                or suite.get("failures") != 0 or suite.get("errors") != 0
                or type(suite.get("skipped")) is not int or suite["skipped"] < 0
                or not isinstance(suite.get("command"), str) or not suite["command"]):
            problems.append("5.4.1 current full-suite evidence does not show a clean run")

    authorization = record.get("authorization", {})
    if (not isinstance(authorization, dict)
            or authorization.get("kind") != "owner_explicit_patch_publication_instruction"
            or not isinstance(authorization.get("date"), str)
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", authorization.get("date", ""))
            or not isinstance(authorization.get("instruction_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", authorization.get("instruction_sha256", ""))
            or not isinstance(authorization.get("scope"), str)
            or not authorization.get("scope")):
        problems.append("5.4.1 publication authorization record is incomplete")
    if record.get("publication_authorized") is not True:
        problems.append("5.4.1 publication authorization is not active")
    if record.get("technical_acceptance_passed") is not False:
        problems.append("5.4.1 technical acceptance must remain explicitly unpassed")
    allowed = record.get("allowed_open_conditions")
    if (not isinstance(allowed, list) or not all(isinstance(item, str) and item for item in allowed)
            or len(allowed) != len(set(allowed))):
        problems.append("5.4.1 publication open-condition list is invalid")
        allowed = []
    unexpected = sorted(set(observed_open_conditions) - set(allowed))
    if unexpected:
        problems.append("Unexpected 5.4.1 release blocker(s): " + "; ".join(unexpected))
    return {"authorized": not problems, "problems": problems,
            "open_conditions": sorted(set(observed_open_conditions)),
            "allowed_open_conditions": allowed, "runtime_sha256": runtime_sha256,
            "technical_acceptance_passed": False}


def _broken_evidence_references(root, status):
    """Verify every path/hash reference in the current 5.4 status snapshot."""
    if not isinstance(status, dict):
        return ["docs/requirements/next54-status.json"]
    root = Path(root).resolve()
    broken = []

    def visit(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "evidence" and isinstance(child, list):
                    for entry in child:
                        if not isinstance(entry, dict):
                            continue
                        relative = entry.get("path")
                        digest = entry.get("sha256")
                        if not isinstance(relative, str) or not re.fullmatch(r"[0-9a-f]{64}", str(digest)):
                            broken.append(str(relative or "<invalid evidence reference>"))
                            continue
                        candidate = root / relative
                        try:
                            safe = (not Path(relative).is_absolute() and ".." not in Path(relative).parts
                                    and candidate.resolve().is_relative_to(root)
                                    and candidate.is_file()
                                    and hashlib.sha256(candidate.read_bytes()).hexdigest() == digest)
                        except OSError:
                            safe = False
                        if not safe:
                            broken.append(relative)
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(status)
    return sorted(set(broken))
