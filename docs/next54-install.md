# 5.4: installation and client lifecycle

This guide describes Second Brain 5.4.1 installation and client lifecycle. Its release authorization is limited to named open acceptance conditions; see the [version evidence](evidence/next541/README.md). Publication authorization does not mean that every acceptance gate passed.

The installer resolves its version and assets from the public `latest` manifest. The tagged release workflow builds versioned assets from the reviewed source commit. The 5.4.1 patch fixes read-only CLI mutation paths, large-HTML extraction with explicit input/output limits, and binding captured text to the immutable stored original. See the [5.4.1 release notes](../distribution/release-notes.md) and its [version evidence](evidence/next541/README.md).

The isolated bootstrap check installed the runtime, semantic dependencies, and extractor only. Instance initialization, onboarding, model/index preparation, and sync remain separate pending phases; that check did not start a system service or download a semantic model.

## Runtime installation

The bootstrap installer reads the package manifest. When `--version` is omitted, it selects the manifest's `default_version`; if the field is absent, it stops and asks for an explicit version. An explicit `--version` selects that exact manifest entry. Packages outside the stable channel require `--experimental`.

Before extraction, the installer checks the archive's declared byte count and SHA-256, its source commit, and required components. It creates a new runtime directory and refuses to replace an existing one. A failed operation leaves an incomplete install state for inspection; it does not report success. The runtime install is separate from the user's instance.

## Instance and update handling

Choose an existing instance only when its `instance.json` identifies a supported Second Brain instance. Setup adds or merges the selected client adapters, retaining unrelated entries in configuration files; invalid or conflicting owned blocks stop setup for reconciliation. It must not replace the instance identity, memory, or original files.

For a new instance, the agreed policies are `delivery_policy='vault'` and `learning_policy='v2'`. Applying these policies to an existing instance is an approved migration action, not a side effect of merely registering another client. When a user only registers a client for an existing instance, retain that instance's configured policies.

For updates, install the new runtime alongside the current runtime, back up and validate the instance, and verify the new runtime before switching the client adapter. Keep the prior runtime available for rollback. Do not copy private source material or a personal instance into this repository.

The 5.4.0 manifest marks the 5.3-to-5.4 path `automatic_upgrade_verified: false`. It does not claim universal compatibility. An individually assessed, assisted transition may proceed only with a coherent backup, isolated-copy checks, explicit approval, and a reviewed result. Publication authorization is not compatibility evidence.

Before enabling sync during a per-instance 5.3-to-5.4 transition, close the clients and stop their old managed MCP servers. The 5.3 worker can continue its 20-second sync loop and read configuration from disk even after the client configuration points to 5.4. With sync disabled, configure and reopen the 5.4 client, then verify the instance root and UUID. Check that the 5.3 server does not relaunch. Only then enable sync, activate the 5.4 coordinator, and verify its status. Do not run both coordinators against one instance.

## Client lifecycle hooks

Setup writes project-scoped hooks for session start, user request, and session close where the client has a matching lifecycle event:

| Client | Start | Request | Close | Semantics |
|---|---|---|---|---|
| Codex | `SessionStart` | `UserPromptSubmit` | `SessionEnd` | Project hooks in `.codex/hooks.json`; Codex may ask the user to trust or review project hooks before running them. |
| Claude Code | `SessionStart` | `UserPromptSubmit` | `SessionEnd` | Merged into `.claude/settings.json` while preserving unrelated settings and hooks. |
| Antigravity | `SessionStart` | `PreInvocation` | `Stop` | `PreInvocation` runs before each model call, so it is not guaranteed to run exactly once per user message. |

Each hook invokes the local `second_brain hook` command with the client and event. Its response is client-specific: Codex and Claude accept `additionalContext` for start and prompt events; Antigravity accepts `injectSteps` for `SessionStart` and `PreInvocation`. Close events are informational and cannot add context. Hook input arrives as JSON on standard input and output as JSON on standard output.

Hooks provide bounded, deterministic, read-only guidance about context, pending work, and applicable preferences. They do not call a model, capture a full chat transcript, write memory, or replace the MCP tools. MCP tools continue to perform explicit reads and writes.

Project hook configuration and merge behavior have local automated coverage. Native hook execution and host-specific display behavior still require checks inside each client. Treat hooks as configured behavior, not a verified native integration. If a client does not load project hooks, open the instance's `METHOD.md` and use the `sb_*` MCP tools as usual; a missing hook does not mean the instance is empty. Source contracts: [Codex hooks](https://developers.openai.com/de-DE/docs/hooks), [Claude Code hooks](https://code.claude.com/docs/en/hooks), and [Antigravity hooks](https://antigravity.google/docs/hooks/?tab=cli).

## Validation status

The setup and installer unit tests cover configuration merging, repeat setup, manifest default-version selection, explicit version selection, and missing manifest defaults. These tests do not establish that each host accepts or displays hook output. The [release evidence](https://github.com/icarrillomartos/second-brain/blob/main/docs/evidence/next54/README.md) records the current native limits and the exact client versions observed.
