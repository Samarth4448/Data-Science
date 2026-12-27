# v0.2 Batch staging and atomic replacement
## Engineering change
v0.1 read Arrow batches but retained all accepted and rejected Python tuples for a month. v0.2 classifies one batch, inserts both result sets into connection-local SQLite TEMP tables (PRAGMA temp_store=FILE), checks schema, source fingerprint and partition-wide row identity/count/acceptance gates, commits the temporary stage, then opens the main warehouse write transaction. That transaction rechecks the previous manifest under lock and replaces only one month; any final-write error rolls back ledger and facts together. Staging tables are dropped in a finally block. Disk staging trades space and SQLite I/O for smaller live Python lists; it does not promise a strict bound on overall process RSS, Arrow buffers or SQLite cache.

## Measured local replay
All three frozen Q1 2024 partitions were replayed into fresh databases and reports regenerated, with one observation per configuration:

| Configuration | Batch rows | Peak RSS (MiB) | Wall time (seconds) |
|---|---:|---:|---:|
| v0.1 baseline | 20,000 | 174.92 | 31.674 |
| v0.2 staged | 20,000 | 172.31 | 39.079 |
| v0.2 staged | 5,000 | 145.12 | 30.164 |

Peak child-process RSS is reported by Linux getrusage; wall clock includes imports, frozen local reads, validation, SQLite writes and report generation. The smaller-batch configuration was about 17% below the baseline peak RSS in this one run; its batch size also differs. Same-batch difference was small. These are not statistically meaningful throughput comparisons or production SLAs. See reports/staging_benchmark.json for measured values and exact ordered-content hashes. Every configuration passed the same count/cent/FK gates; the baseline and both staged versions had identical ordered hashes over all 156,246 accepted and 11,339 rejected records, plus partition fingerprints and 265 zone rows.

## Reproduce and recover
Run from repository folder with locally downloaded official sources:

    python -m metropulse run --offline --db /tmp/metro-a.sqlite --out /tmp/metro-a --batch-size 20000
    python -m metropulse run --offline --db /tmp/metro-b.sqlite --out /tmp/metro-b --batch-size 5000
    python tools/compare_warehouse.py /tmp/metro-a.sqlite /tmp/metro-b.sqlite
    python -m unittest discover -s tests -v

Use fresh database paths to measure ingestion, not the unchanged fast path. The comparison intentionally excludes manifest processing time and includes source hash, row count, every fact and reject ordinal/reason, and dimension content. For an exact v0.1 comparison, run the previous Git revision separately with the same cached source files and fresh database. Before a real refresh/replacement keep the old raw source safely backed up. Inspect reasons if the acceptance floor fails. Retry only after reviewing the replacement; a bad stage or injected final insert failure must leave the previous release intact. This is local SQLite prototype engineering, not distributed ingestion. Immutable multi-version cache, concurrent writer stress testing, migrations, full-scale benchmarks and live scheduler remain future work.

## Interview walkthrough
1. Why is validating an entire partition before replacing its previous good version more reliable than committing each batch? What happens if the last batch fails?
2. How do the source ordinal and partition key prevent a missing or duplicate observation across batch boundaries, and why does the full ordered hash give stronger equivalence evidence than count and sum alone?
3. Why is 5,000 a useful tuning experiment rather than a universal best batch size? Explain the tradeoff among Arrow allocations, SQLite I/O, disk space and transaction duration.
