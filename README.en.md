# Second Brain 5.4.1 · consolidation patch

Second Brain 5.4.1 is the patch release for this line. The installer resolves its version and resources through `releases/latest/download/manifest.json`. The 5.4.0 authorization and evidence are version-specific; 5.4.1 has its own test report and publication decision.

Second Brain keeps a local, sourced memory for work with Claude Code, Codex, and Antigravity. It helps recover relevant context, agree on substantial work, keep evidence with deliverables, and apply corrections later.

**Second Brain 5.4.1** has a limited publication authorization. Publication does not mean every acceptance gate passed. R17 remains failed, and native-client, platform, and long-running acceptance remain incomplete. See the [5.4.1 evidence and limits](docs/evidence/next541/README.md).

The 5.4.1 patch fixes three reproduced defects: mutating CLI commands under read-only mode, extraction of large HTML files with little visible text, and capture text becoming detached from the preserved original after an external edit. The GitHub manifest determines which version the installer selects. The 5.4.1 local suite recorded 435 tests: 431 passed, 0 failed, and 4 encoder tests were skipped because the fixture did not include a public model. R17 remains failed; native-client, platform, and long-running acceptance for 5.4.1 remain open.

The prior 8692 48-hour observation was interrupted after about 8.2 hours; its time does not transfer to 5.4.1. Native-client, platform, and long-running acceptance for 5.4.1 remain incomplete. The installer resolves the current release from the [GitHub `latest` manifest](https://github.com/icarrillomartos/second-brain/releases/latest/download/manifest.json).

## Install

Use the installation manifest and choose a new destination for the runtime. If the manifest declares `default_version`, the installer selects that version when `--version` is omitted. Otherwise pass an exact version. Experimental packages require `--experimental`; verify the package size and SHA-256 against the manifest before installation. The 5.3-to-5.4 path is not automatically verified; any existing-instance update requires an assisted assessment for that instance. Release authorization is not upgrade compatibility.

See [5.4 installation and client lifecycle](docs/next54-install.md) for instance setup, updates, client integration, and validation limits.

## Data and privacy

The instance and original files stay in the locations chosen by the user. Lifecycle hooks provide bounded context to a client; they do not capture full conversations, call a model, or write to the instance. MCP tools remain the route for explicit memory and work operations.

## Validation status

This repository is the product source. Personal instances, private sources, and credentials do not belong in it. The 5.4.0 release authorization records its own open acceptance conditions and does not authorize 5.4.1. The 5.4.1 decision is version-specific and does not mark its open conditions as passed.
