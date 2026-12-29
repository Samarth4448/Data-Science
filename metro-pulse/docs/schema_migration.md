# Schema evolution and integrity (v0.4.1)

Retaining the original source bytes is necessary but not sufficient: an aggregate reconciliation can miss equal and opposite changes to two rows, and a warehouse schema can accept renamed or widened fields without examining their meaning. This release adds source-schema evidence, logical row integrity checks, and deliberate migration and replacement gates.

## Compatibility is not identity

The required projection still follows the green-v1 contract. Duplicate field names, missing required fields, incompatible numeric types and non-naive timestamps are rejected. Added and reordered fields can be structurally admissible; required type/nullability changes are marked REVIEW even when the parser could accept them. A descriptor fingerprint is order-sensitive and ignores Arrow schema metadata. It is a schema fingerprint, not a content digest; the separate source SHA-256 supplies the latter. Changes in business units or time conventions cannot be established from field types.

Run a preflight before approving source replacement:
```bash
python -m metropulse schema-check --baseline data/raw/green_tripdata_2024-01.parquet --candidate data/raw/green_tripdata_2024-03.parquet
PYTHONPATH=. python tools/schema_drift_drill.py
```
The preflight exits 2 for REVIEW or BLOCK. Ingestion requires `--replace` for a changed month; required-field drift additionally requires `--allow-schema-review` after review. BLOCK cannot be overridden. A legacy month must first backfill evidence from its committed source. Cross-month comparisons remain explicit CLI checks rather than a global schema-lock policy. Recheck business semantics separately; schema admissibility is not conformance.

## Migration and row integrity

SQLite schema version 0 (v0.3) or version 1 (private v0.4 review) upgrades to version 2. The migration runs entirely inside a single write transaction, verifies the recognizable base schema and application ID, and refuses unrelated or future-version databases. The new tables are:

- partition_schema: current month's source SHA, ordered schema SHA and JSON evidence.
- partition_integrity: current month's source SHA plus separately ordered fact/reject row SHA-256 digests.
- dimension_integrity: lookup source SHA plus ordered zone row digest.

A legacy month is not declared verified just because its source checksum matches: the unchanged source is replayed in bounded batches and compared against existing logical row fingerprints before sealing it. Original facts, rejects, source manifest and processing timestamps are not rewritten. The pinned zone lookup is compared to all persisted dimension rows. Missing metadata is counted explicitly, and the audit returns INCOMPLETE (CLI exit code 2) until the necessary evidence exists. New or replaced months commit facts, rejects and metadata atomically; persisted data is compared to staged checksums before commit. A staged source and dimension are rechecked before publication. Failed changes preserve the previous partition.

Canonical row fingerprints stream ordered JSON rows, including row identity, value and type; they detect post-commit data modifications even when aggregate totals match. They are not cryptographic signatures, a security boundary or proof against a writer who can replace both data and stored digests. No external audit trail, crash-proof storage or signed source manifest is claimed.

The audit reads all counts, checks and marts within a single transaction and runs SQLite quick_check. CLI report generation uses the same read snapshot. Empty exports always replace old files (rather than retaining old rejects). The report builds files in staging before replacing the prior files individually; a multi-file publish is not one atomic directory swap.

## Verification

See [review findings](review_findings.md), [migration comparison](../reports/schema_migration_comparison.json), [fresh rebuild comparison](../reports/schema_fresh_comparison.json) and [synthetic drift matrix](../reports/schema_drift_drill.json). Q1 source counts, monetary sum and logical tables are checked; no employer data or live deployments are involved.

## Interview questions

1. Why do equal totals fail to prove identical records? How do ordered row digests detect offsetting changes?
2. Why explicitly review even a required numeric width change that the parser accepts?
3. Why must a legacy warehouse replay the manifest-pinned source before sealing old facts?
4. What does INCOMPLETE distinguish from a verified PASS? Why are SHA-256 digests stored in the same database not tamper-proof?
