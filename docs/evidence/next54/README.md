# Next 5.4 candidate evidence summary

This page aggregates local candidate evidence without source material, personal identifiers, private paths, or user-resource hashes. The candidate is not released and the installed instance remains on 5.3.

- Public documentation was verified across four pages at commit `936de1b`; the stable manifest still points to 5.3.
- An integrity scan verified 31,115 resource hashes across 80,577,743,137 bytes. The consistent SQLite backup was restored separately, preserving identity, events, heads, receipts and outbox. The original vault was not duplicated.
- Reversible cleanup moved one redundant intermediate copy under the authorized cleanup (12,571 bytes) to quarantine. No canonical objects or events were removed; physical bytes reclaimed: zero.
- Three legacy resource references have inaccurate declared sizes. Their SHA-256 identities verify; the candidate reads them and reports observed size plus a warning.
- An isolated candidate API trial copied, verified, and restored one file larger than 256 MB (288,986,407 bytes); hash and size matched, with 24.5 MiB peak process RSS. A synthetic candidate-to-legacy rollback also reopened a capture, note, and quick receipt.
- Four reproduced coordinator regressions were corrected and 34 coordinator-focused checks passed. `sync.run` routes through the coordinator. Native service access remains TCC-blocked; the 48-hour soak has not started.
- The independent quality comparison failed: 3 of 12 paired cases were inferior and a critical new-content issue was found. The final local suite passes 355 tests, including four real local-encoder checks. Native-client and release gates remain incomplete.

See [upgrade-summary.json](upgrade-summary.json) and [media-summary.json](media-summary.json) for the aggregate counters and code hashes. These results do not mark any release gate as passed.

Local reports: [regression](tests-summary.json), [exact lexical scale](retrieval/final-1000-10000-100000.json), [3 GiB streaming](large-resource-3gib.json), [short concurrency/restart probe](soak-smoke.json), and [candidate source identity](candidate-source.json).
