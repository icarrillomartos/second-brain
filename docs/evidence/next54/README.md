# Next 5.4 candidate evidence summary

This page aggregates local candidate evidence without source material, personal identifiers, private paths, or user-resource hashes. The candidate is not released and the installed instance remains on 5.3.

- Public documentation was verified across four pages at commit `936de1b`; the stable manifest still points to 5.3.
- An integrity scan verified 31,115 resource hashes across 80,577,743,137 bytes. The consistent SQLite backup was restored separately, preserving identity, events, heads, receipts and outbox. The original vault was not duplicated.
- Reversible cleanup moved one redundant intermediate copy under the authorized cleanup (12,571 bytes) to quarantine. No canonical objects or events were removed; physical bytes reclaimed: zero.
- Three legacy resource references have inaccurate declared sizes. Their SHA-256 identities verify; the candidate reads them and reports observed size plus a warning.
- An isolated candidate API trial copied, verified, and restored one file larger than 256 MB (288,986,407 bytes); hash and size matched, with 24.5 MiB peak process RSS. A synthetic candidate-to-legacy rollback also reopened a capture, note, and quick receipt.
- Windows CI exposed concurrent state-file replacement and locale-dependent fixture errors. Corrections serialize internal readers and writers, retain worker-owned transitions under temporary contention, block nonretryable periodic polls, and fail visibly if a transition cannot be persisted. The corrected Windows rerun is pending. The first isolated observation was deliberately interrupted after seven samples and 360 seconds; it does not count towards the corrected candidate.
- The current source fingerprint is recorded in [candidate-source.json](candidate-source.json). All 383 local tests passed without skips, including four real local-encoder checks and the optional 5.3 differential. Native-client, service and release gates remain incomplete.
- The independent quality comparison failed: 3 of 12 paired cases were inferior and a critical new-content issue was found. This historical result remains unchanged.

## Retrieval default after the quality failure

The candidate keeps the established `begin → orient/search → read` route as the normal path. `brief` and `read_many` remain callable only by explicit operation name and are labeled experimental. MCP advertises full operation descriptions by default; exact per-operation schemas remain available. Hooks and read-only initialization describe the same route. Search candidates do not count as reads, and preferences are checked with the matching scope and job.

A local synthetic integration test now sends the same fixture revisions through separate read-only CLI and MCP stdio processes. It compares source, note and preference responses, confirms repeated reads are idempotent, and verifies that a rejected capture leaves the fixture unchanged. The optional [5.3/5.4 differential](retrieval-differential.json) compares search order, identities and revisions plus exact reads on one byte-identical synthetic event copy; it covers lexical and auto without prepared embeddings, long-tail exception text, attribution, history and stale dependencies. These are local contract checks, not a GUI/native-client run, prepared-hybrid comparison, or generative re-evaluation. R17 remains failed and no global gate is promoted.

The [legacy-fallback gate contract](legacy-fallback-contract.md) allows a future, hash-bound acceptance of the route only. It preserves the failed R17 experiment and still requires its method, losses and later-step context cost evidence. The current gate remains blocked. [X5](x5-scope-exclusion.json) and [X6](x6-scope-exclusion.json) document scope exclusions, not implemented features.

A permission failure while persisting a completed or blocked attempt stops that worker with an observable error and no second remote call in the same process. A native supervisor can restart it when the failed transition was not persisted; that restart policy is still unverified and must be addressed before certifying the production service. The real macOS service also lacks the required Documents access. No permission was changed or bypassed.

See [upgrade-summary.json](upgrade-summary.json) and [media-summary.json](media-summary.json) for the aggregate counters and code hashes. These results do not mark any release gate as passed.

Local reports: [regression](tests-summary.json), [exact lexical scale](retrieval/final-1000-10000-100000.json), [3 GiB streaming](large-resource-3gib.json), [short concurrency/restart probe](soak-smoke.json), and [candidate source identity](candidate-source.json).
