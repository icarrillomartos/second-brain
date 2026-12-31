# 5.4 candidate: installation and client lifecycle

This guide describes the 5.4 candidate in this repository. It is not the current stable installation guide: 5.3.0 remains the published stable release. Do not install this candidate for regular use or advertise it as released until the release gates pass.

## Runtime installation

The bootstrap installer reads the package manifest. When `--version` is omitted, it selects the manifest's `default_version`; if the field is absent, it stops and asks for an explicit version. An explicit `--version` selects that exact manifest entry. Packages outside the stable channel require `--experimental`.

Before extraction, the installer checks the archive's declared byte count and SHA-256, its source commit, and required components. It creates a new runtime directory and refuses to replace an existing one. A failed operation leaves an incomplete install state for inspection; it does not report success. The runtime install is separate from the user's instance.

## Instance and update handling

Choose an existing instance only when its `instance.json` identifies a supported Second Brain instance. Setup adds or merges the selected client adapters, retaining unrelated entries in configuration files; invalid or conflicting owned blocks stop setup for reconciliation. It must not replace the instance identity, memory, or original files.

For a new instance, the agreed policies are `delivery_policy='vault'` and `learning_policy='v2'`. Applying these policies to an existing instance is an approved migration action, not a side effect of merely registering another client. When a user only registers a client for an existing instance, retain that instance's configured policies.

For updates, install the new runtime alongside the current runtime, back up and validate the instance, and verify the new runtime before switching the client adapter. Keep the prior runtime available for rollback. Do not copy private source material or a personal instance into this repository.

## Client lifecycle hooks

Setup writes project-scoped hooks for session start, user request, and session close where the client has a matching lifecycle event:

| Client | Start | Request | Close | Semantics |
|---|---|---|---|---|
| Codex | `SessionStart` | `UserPromptSubmit` | `SessionEnd` | Project hooks in `.codex/hooks.json`; Codex may ask the user to trust or review project hooks before running them. |
| Claude Code | `SessionStart` | `UserPromptSubmit` | `SessionEnd` | Merged into `.claude/settings.json` while preserving unrelated settings and hooks. |
| Antigravity | `SessionStart` | `PreInvocation` | `Stop` | `PreInvocation` runs before each model call, so it is not guaranteed to run exactly once per user message. |

Each hook invokes the local `second_brain hook` command with the client and event. Its response is client-specific: Codex and Claude accept `additionalContext` for start and prompt events; Antigravity accepts `injectSteps` for `SessionStart` and `PreInvocation`. Close events are informational and cannot add context. Hook input arrives as JSON on standard input and output as JSON on standard output.

Hooks provide bounded, deterministic, read-only guidance about context, pending work, and applicable preferences. They do not call a model, capture a full chat transcript, write memory, or replace the MCP tools. MCP tools continue to perform explicit reads and writes.

Project hook configuration and merge behavior have local automated coverage. Native hook execution and host-specific display behavior still require checks inside each client. Until those checks pass, treat this as configured candidate behavior, not a verified native integration. If a client does not load project hooks, open the instance's `METHOD.md` and use the `sb_*` MCP tools as usual; a missing hook does not mean the instance is empty. Source contracts: [Codex hooks](https://developers.openai.com/de-DE/docs/hooks), [Claude Code hooks](https://code.claude.com/docs/en/hooks), and [Antigravity hooks](https://antigravity.google/docs/hooks/?tab=cli).

## Validation status

The setup and installer unit tests cover configuration merging, repeat setup, manifest default-version selection, explicit version selection, and missing manifest defaults. These tests do not establish that each host accepts or displays hook output. The release checklist must record the exact client and version used for native checks before making claims about native lifecycle behavior.
