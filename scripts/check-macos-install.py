"""Exercise stable runtime installation in isolated temp folders, without UI.

This does NOT certify download/notarization or a nontechnical user's journey.
"""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
app = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "dist/Second Brain.app"
with tempfile.TemporaryDirectory(prefix="sb-macos-install-") as directory:
    temp = Path(directory)
    helper = temp / "install-check"
    subprocess.run(["swiftc", "-module-cache-path", str(temp / "swift-cache"), str(root / "macos/RuntimeInstall.swift"), str(root / "scripts/install-check.swift"), "-o", str(helper)], check=True)
    resources = temp / "download"
    shutil.copytree(app / "Contents/Resources", resources, symlinks=True)
    command = [str(helper), str(resources), str(temp / "support")]
    first = subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()
    second = subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()
    assert first == second
    stable = Path(first)
    shutil.rmtree(resources)  # Only our disposable copy of the downloaded bytes.
    instance = temp / "instance"
    proc = subprocess.run([first, "--root", str(instance), "setup", "--client", "both"], capture_output=True, text=True, check=True)
    setup = json.loads(proc.stdout)
    assert setup["native_verified"] is False
    config = json.loads((instance / ".mcp.json").read_text())["mcpServers"]["second_brain"]
    assert Path(config["command"]).resolve() == stable.resolve() and str(resources) not in json.dumps(config)
    doctor = json.loads(subprocess.run([first, "--root", str(instance), "doctor"], capture_output=True, text=True, check=True).stdout)
    assert doctor["integrity"] == "ok"
    shutil.copytree(app / "Contents/Resources", resources, symlinks=True)
    stable.write_bytes(b"changed test runtime")
    rejected = subprocess.run(command, capture_output=True, text=True)
    assert rejected.returncode != 0 and "huella" in rejected.stderr
    print(json.dumps({"kind": "native_runtime_installer_not_gui", "checks": {"stable_path": True, "idempotent": True, "works_after_download_removed": True, "both_adapters_use_stable_runtime": True, "tampered_runtime_rejected": True}, "app_manifest_sha256": hashlib.sha256((app / "Contents/Resources/runtime-manifest.json").read_bytes()).hexdigest(), "not_proven": ["notarization", "clean_mac", "nontechnical_user", "native_client_conversation"]}, ensure_ascii=False, indent=2))
