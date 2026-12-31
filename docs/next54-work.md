# Next 5.4 work and delivery primitives

## Current contract

The contract stored on a job is authoritative for the next receipt. `seal` now
copies only names in `contract.output` to the receipt. Drafts omitted from a
later contract remain in immutable job history, and do not enter the delivery
manifest. Reviews stay separate evidence records, one per criterion, each bound
to artifact hashes and support revisions.

`review_batch(job, expected, reviews)` records per-criterion evidence under one
SQLite transaction. Every item has `criterion`, `names`, `passed`, `explanation`,
and the same reviewer fields required by `review`. The Brain adapter must supply
delegation-derived session identity when available; the method does not invent
or certify a reviewer identity. Invalid batches roll back every evidence write.
Before sealing, every output named by the current contract must appear in at
least one passing, still-current review binding.

## Close and retry

`Work.close(job, expected, memory_summary, memory_refs=None, *,
idempotency_key, independent_reviewer_available=None, declaration=None,
wait_seconds=0)` is the durable core sequence. It saves an observation marker,
seals once, materializes the receipt, then tidies job-local scratch data. Reuse
of a key with changed close arguments fails. Repeating after an interruption
recovers the receipt by job revision and contract, repeats safe delivery checks,
and completes cleanup. Approval remains a prior independent step. This core
method does not authenticate host events or delegated reviewer sessions; a
Brain-facing close wrapper must preserve those gates and provide the
independent-reviewer result.

## Delivery projection

Legacy `deliver` remains under `instance/deliveries/<receipt-id>/` unless
`instance.json` explicitly selects `delivery_policy: "vault"`. Vault policy
uses `vault/entregas/<job-slug>/<receipt-event-id>/`. `close` always requests
the vault destination. Each artifact gets SHA-256 plus 4 MiB block hashes in a
stable sibling `<receipt-event-id>.manifest.json`, leaving output names such as
`manifest.json` available. Existing bytes and manifests are compared before any
retry; edits or extra conflicting content cause an error and are never replaced.
The immutable blob remains authoritative. Local materialization does not claim
that Dropbox has uploaded or verified the file remotely.

## Shared validators

`validators.validate_payload(kind, payload)` is for new writes, especially
conflict resolution. It checks notes, preferences, capabilities, jobs, and
receipts for their structural rules and allowed states, including that an
available capability has test evidence and that working/delivered jobs carry
approval. It deliberately does not walk and rewrite imported event history.
Callers still need semantic checks against the store for provenance, source
roles, current revisions, and evidence integrity; structural validation alone
cannot prove those facts.
For job resolution, pass `entity=` as well as `store` so the validator can
compare approvals and delivery state with divergent heads and require a fresh
proposal when contracts differ.

## Current API surface and limits

File ingestion and delivery use the Store streaming helpers, so they avoid
loading the whole file into memory and use the configured resource limit.
`Brain.review_batch` and `Brain.close` are public API/MCP operations in this
candidate. `close` wraps the durable work sequence and reports delivery state;
its adapter still must provide the correct session identity and enforce the
independent-reviewer and host-event requirements. This code-level API surface
does not establish native client behavior or release acceptance. Those checks
remain part of the 5.4 release gates.
