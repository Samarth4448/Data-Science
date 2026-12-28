# Source retention and recovery — v0.3

## Decision
A successful database transaction does not make the raw source reproducible when the upstream publisher replaces a file. Store the exact bytes by full SHA-256, separately from the mutable upstream filename. The warehouse's committed manifest is the single authority for the version used; there is no mutable “latest” alias.

- Download or import legacy cache bytes into an isolated temporary file on the same filesystem, reject empty data or incompatible schema, and recheck content after validation.
- Flush file bytes and atomically hard-link the validated candidate to its digest name. An existing object is not overwritten. Identical bytes collapse to the same path. Every archive read verifies the full checksum.
- Existing warehouses migrate their legacy source only if its actual digest matches the manifest. Missing or corrupted pinned bytes fail closed instead of silently fetching new inputs. A fresh warehouse with multiple archived versions requires an explicit choice.
- Refresh archives the candidate; ingest still checks the quality contract and demands explicit `--replace` before changing a valid partition. Valid-schema candidates that fail row quality can be retained for investigation, but the warehouse continues to pin the last good version.
- Zone lookup bytes are archived too, though a changed dimension still requires review and a separate warehouse. Never overwrite the old dimensional mapping to force a refresh.

## Runbook

```bash
# import existing source cache and migrate existing warehouse
python -m metropulse run --offline

# list retained versions on disk (Linux/macOS)
ls data/raw/.versions/green_tripdata_2024-01.parquet/

# replay a reviewed archive version; use a digest recorded in the manifest
python -m metropulse run --offline --months 2024-01 --source-version 2024-01=<64-character-sha256> --replace

# isolated synthetic source change/rollback drill, no external download
PYTHONPATH=. python tools/replay_drill.py
python -m unittest discover -s tests -v
```

For a fresh warehouse with more than one version, pin each ambiguous month explicitly; for zone lookup use `--source-version zone=<sha256>`. Do not combine refresh with offline or pinned-version selection. The former warehouse manifest and corresponding raw source hash should be retained together; a rollback rebuilds the partition, so processing timestamps are newly assigned.

## Verification and limits
24 unit/regression tests passed locally, eight focused on archive migration, deduplication, cleanup, wrong pins, corruption, invalid path and option handling. The isolated synthetic CLI drill uses 10, 12 and 13-row fixtures (not modified NYC source records); the 13 rows deliberately fail the acceptance contract. The retained source versions support an exact original source hash and original aggregate restoration. See the machine-readable drill result. The real Q1 archive imports all official bytes and returns unchanged on the existing warehouse. A fresh offline rebuild from those four archive objects reproduced all 167,585 raw records, 156,246 accepted and 11,339 rejected, 351,263,901 cents; the complete ordered content digests matched the existing warehouse across facts, rejects, source manifests (excluding processing time), and all 265 zones. See [comparison result](../reports/source_replay_real_comparison.json).

This is a local content-addressed cache, not immutable storage enforced by permissions or remote replication. SHA-256 validates bytes, not publisher truth or provenance authenticity. Hard-link publication is atomic on the local tested filesystem; portability to all filesystems, directory fsync/power-loss durability, external backup/retention policy, cross-host concurrency, schema migration and security audits remain untested. A malformed Parquet body may still pass its metadata check, in which case ingestion fails closed; the archive is not an authorization to publish warehouse records. Recovery of lost bytes requires an independently retained matching source.

## Interview walkthrough
1. Why is the database manifest more reliable than a mutable latest-file alias? A successful change of bytes cannot silently change the previously committed warehouse input.
2. Why doesn't a valid checksum mean the source is trustworthy? It proves integrity relative to a known digest, not correctness, authenticity or conformance to business rules.
3. How do you undo an upstream correction? Retrieve the exact original digest, review the change, replay through the same contract with `--replace`, then reconcile row and monetary counts.
