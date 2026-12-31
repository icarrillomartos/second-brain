# Second Brain 5.4.0

Second Brain keeps a local, sourced memory for work with Claude Code, Codex, and Antigravity. It helps recover relevant context, agree on substantial work, keep evidence with deliverables, and apply corrections later.

**Second Brain 5.4.0** is the stable edition under an explicit owner authorization. Publication does not mean every acceptance gate passed. Quality non-inferiority remains failed, and native-client and long-running acceptance remain incomplete. See the [5.4 evidence and limits](docs/evidence/next54/README.md).

The prior 8692 48-hour observation was interrupted after about 8.2 hours; its time does not transfer to the corrected runtime. The corrected runtime passed 420 local tests with 8 explicit skips and is awaiting CI. Native service and platform acceptance remain incomplete. The stable installer selects 5.4.0 through the [GitHub release manifest](https://github.com/icarrillomartos/second-brain/releases/latest/download/manifest.json).

## Install

Use the installation manifest and choose a new destination for the runtime. If the manifest declares `default_version`, the installer selects that version when `--version` is omitted. Otherwise pass an exact version. Experimental packages require `--experimental`; verify the package size and SHA-256 against the manifest before installation. The 5.3-to-5.4 path is not automatically verified; any existing-instance update requires an assisted assessment for that instance. Release authorization is not upgrade compatibility.

See [5.4 installation and client lifecycle](docs/next54-install.md) for instance setup, updates, client integration, and validation limits.

## Data and privacy

The instance and original files stay in the locations chosen by the user. Lifecycle hooks provide bounded context to a client; they do not capture full conversations, call a model, or write to the instance. MCP tools remain the route for explicit memory and work operations.

## Validation status

This repository is the product source. Personal instances, private sources, and credentials do not belong in it. The release authorization is limited to 5.4.0 and records the open acceptance conditions; it does not mark those conditions as passed or authorize future versions.
