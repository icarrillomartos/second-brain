# Next 5.4 candidate evidence summary

This page aggregates local candidate evidence without source material, personal identifiers, private paths, or user-resource hashes. The candidate is not released and the installed instance remains on 5.3.

- Public documentation was verified across four pages at commit `936de1b`; the stable manifest still points to 5.3.
- An integrity scan verified 31,115 resource hashes across 80,577,743,137 bytes. The consistent SQLite backup was restored separately, preserving identity, events, heads, receipts and outbox. The original vault was not duplicated.
- Reversible cleanup moved one redundant intermediate copy under the authorized cleanup (12,571 bytes) to quarantine. No canonical objects or events were removed; physical bytes reclaimed: zero.
- Three legacy resource references have inaccurate declared sizes. Their SHA-256 identities verify; the candidate reads them and reports observed size plus a warning.
- An isolated candidate API trial copied, verified, and restored one file larger than 256 MB (288,986,407 bytes); hash and size matched, with 24.5 MiB peak process RSS. A synthetic candidate-to-legacy rollback also reopened a capture, note, and quick receipt.
- Windows CI exposed concurrent state-file replacement and locale-dependent fixtures, followed by transient coordinator contention in the separate prepared-encoder portability workflow. The prior Runtime Windows workflow and Portability macOS workflow passed; that Portability Windows workflow failed. The new correction is covered by real mutex deadlines and four-process tests, and its cross-platform reruns are pending. Earlier failures and interrupted observations are preserved.
- The current source fingerprint is recorded in [candidate-source.json](candidate-source.json). All 398 local tests passed without skips, including four real local-encoder checks and the optional 5.3 differential. Native-client, service and release gates remain incomplete.
- The independent quality comparison failed: 3 of 12 paired cases were inferior and a critical new-content issue was found. This historical result remains unchanged.

## Retrieval default after the quality failure

The candidate keeps the established `begin → orient/search → read` route as the normal path. `brief` and `read_many` remain callable only by explicit operation name and are labeled experimental. MCP advertises full operation descriptions by default; exact per-operation schemas remain available. Hooks and read-only initialization describe the same route. Search candidates do not count as reads, and preferences are checked with the matching scope and job.

A local synthetic integration test now sends the same fixture revisions through separate read-only CLI and MCP stdio processes. It compares source, note and preference responses, confirms repeated reads are idempotent, and verifies that a rejected capture leaves the fixture unchanged. The optional [5.3/5.4 differential](retrieval-differential.json) compares search order, identities and revisions plus exact reads on one byte-identical synthetic event copy; it covers lexical and auto without prepared embeddings, long-tail exception text, attribution, history and stale dependencies. These are local contract checks, not a GUI/native-client run, prepared-hybrid comparison, or generative re-evaluation. R17 remains failed and no global gate is promoted.

The [legacy-fallback gate contract](legacy-fallback-contract.md) allows a future, hash-bound acceptance of the route only. It preserves the failed R17 experiment and still requires its method, losses and later-step context cost evidence. The current gate remains blocked. [X5](x5-scope-exclusion.json) and [X6](x6-scope-exclusion.json) document scope exclusions, not implemented features.

Every request, outbox attempt and periodic poll now persists an intent before remote I/O. Result, request transition and intent completion are saved atomically. If a restart finds an unfinished intent, it reports `outcome_unknown` and blocks automatic retries; an explicit retry can recover it. Independent local and subprocess checks verify no repeated remote call after a result-write failure, zero remote calls when intent cannot be persisted, and read-only diagnosis without creating coordination files. Offline and partial polls retain their actual outcomes. This corrects the reproduced restart defect; it does not certify the native supervisor or service. The real macOS service still lacks the required Documents access. No permission was changed or bypassed.

See [upgrade-summary.json](upgrade-summary.json) and [media-summary.json](media-summary.json) for the aggregate counters and code hashes. These results do not mark any release gate as passed.

Local reports: [warm entry while transport is held](local-entry-latency.json), [regression](tests-summary.json), [exact lexical scale](retrieval/final-1000-10000-100000.json), [3 GiB streaming](large-resource-3gib.json), [short concurrency/restart probe](soak-smoke.json), and [candidate source identity](candidate-source.json).

A complete local run exposed a busy-spin when the client wait observed an already-set worker signal. The corrected wait uses a bounded rest without consuming that signal; the regression checks its read count and unchanged deadline. Escaped-path ownership is also checked consistently during service installation and removal. Earlier failing observations are retained privately; the final local suite is bound to the current source fingerprint.

The prior isolated 48-hour observation was deliberately interrupted after 13 samples, 720.19 observed seconds and three restarts when the portability failure required a runtime correction. Its time does not count towards the corrected candidate. A new 48-hour observation has not started. See the [interrupted observation](soak-interrupted-adfe.json) and [current observation snapshot](soak-running.json); these files are not continuous live status.

Client waits now tolerate transient coordinator contention within a single deadline. Exhaustion preserves the last observed state or reports that no state could be observed; it never implies completion. Corruption and permission errors still propagate. A busy enqueue is explicit, and four client processes retain every reason without starting a worker.
