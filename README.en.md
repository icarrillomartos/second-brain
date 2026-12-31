# Second Brain 5.4 candidate

Second Brain keeps a local, sourced memory for work with Claude Code, Codex, and Antigravity. It helps recover relevant context, agree on substantial work, keep evidence with deliverables, and apply corrections later.

This checkout contains a **5.4 release candidate**. It is not the stable release. The published stable release remains [5.3.0](https://github.com/icarrillomartos/second-brain/releases/tag/5.3.0). Do not use this candidate as an upgrade source for an existing installation until the release gates pass.

The 48-hour observation gate has not passed. No 5.4.0 package is available from the stable installation manifest.

## Install

Use the installation manifest and choose a new destination for the runtime. If the manifest declares `default_version`, the installer selects that version when `--version` is omitted. Otherwise pass an exact version. Experimental packages require `--experimental`; verify the package size and SHA-256 against the manifest before installation.

See [candidate installation and lifecycle hooks](docs/next54-install.md) for instance setup, updates, client integration, and current validation limits. The guide does not replace the published 5.3 installation page.

## Data and privacy

The instance and original files stay in the locations chosen by the user. Lifecycle hooks provide bounded context to a client; they do not capture full conversations, call a model, or write to the instance. MCP tools remain the route for explicit memory and work operations.

## Project status

This repository is the product source. Personal instances, private sources, and credentials do not belong in it. Candidate code and docs must not be presented as deployed or stable until the release gates are complete.
