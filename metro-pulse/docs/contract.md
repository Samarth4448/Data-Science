# Source contract, warehouse and metric definitions

## Source

Three complete official monthly Green Taxi parquet submissions for calendar Q1 2024 plus taxi-zone lookup. Partition key is the month in the filename, not a system-generated trip ID. Each source's SHA-256, UTC processing time, URL, bytes and accepted/rejected counts are persisted.

Required columns: timestamp(naive) lpep_pickup_datetime and lpep_dropoff_datetime; numeric PULocationID, DOLocationID, trip_distance (miles), total_amount (US dollars). Other columns are retained in the source cache but not used; added columns do not break v0.1. Changes in required columns and incompatible types fail before committing. NYC local timestamps lack offset information; DST transitions may ambiguously represent duration, and unusual timestamps are excluded or reported. We do not impute missing dates.

## Analysis eligibility contract

The following mutually exclusive reason is assigned to a rejected row in priority order. These are transparent analytical scope choices, not a declaration that each underlying trip is fraudulent or invalid.

1. missing/invalid pickup or dropoff timestamp
2. pickup timestamp outside the named monthly partition
3. duration outside 1 minute through 4 hours, calculated from naive local timestamps
4. pickup or dropoff location not present in the official zone dimension (known “Unknown” zone codes remain valid dimension keys)
5. trip distance not positive or beyond 200 miles
6. total charge outside USD [0,1000], including negative corrections/refunds
7. amount cannot be represented to a cent within numerical tolerance

An 80% pre-commit acceptance floor is a deliberately conservative research guardrail, not a TLC SLA. This prototype requires all input rows partitioned into accepted or rejected; it rejects unexpected source schema before writes. Each fact/rejected row stores original zero-based parquet row ordinal with file month; no trip identifier exists in this source. Duplicate-looking trips may belong to different passengers and are **not** deduplicated without reliable identity. The v0.3 raw archive retains local source versions by full SHA-256. The warehouse ledger pins the reviewed version, rather than the last mutable download; refresh creates a verified distinct object and replacement still requires explicit review. The archive verifies bytes on read and never overwrites an existing object. This is logical immutability, not a tamper-proof external object store. See source_versions.md.

## Schema and metrics

- dim_zone: one official lookup row per zone ID, borough, zone name, service zone
- source_partition: monthly manifest and reconciliation counts
- fact_trip: accepted records, two role-playing foreign keys to dim_zone, source month/ordinal, timestamps, duration, distance, integer cents
- rejected_trip: monthly original ordinal and first exclusion reason (trace back to local source)
- mart_daily: grouped by pickup calendar day, record count, integer charge sum, mean duration and distance
- mart_zone_hour: month × zone × weekday × hour, count, charge sum, average duration
- mart_od: month × pickup borough × dropoff borough, count and average duration
- mart_quality and mart_reject_reason: source/accepted/rejected reconciliation, reason aggregates

The dashboard month filter limits aggregated marts to the selected month; daily trips count is accepted observed records. Weekday-hour heatmap divides total trips by calendar occurrences (e.g. all Mondays in selected months), not just days that have a trip. The average duration combines daily averages weighted by trips. Average trips/day uses calendar days, not active days. Total charge is total_amount from the submitted record, inclusive of applicable fare components and charges; no profit measure is present.

## Transaction and quality invariants

A changed hash or contract cannot silently overwrite a partition. Stage and validate before an explicit write transaction; recheck the manifest inside the lock; delete only matching partition with FK cascade, insert ledger + both outputs, verify counts, then commit or rollback. Same hash/contract returns unchanged. Global and per-partition count gates, integer charge totals, ordinal bounds, fact/reject disjointness, foreign keys, and independent marts reconcile. v0.2 uses disk-backed TEMP stages per connection, limits Python accepted/rejected tuple lists to one Arrow batch, validates all counts and ordinal integrity before publishing, and removes temporary tables on success and failure. The source hash is rechecked before publishing. See staging.md for actual local benchmark and recovery limitations. Multi-year/yellow-taxi scale remains untested.

## Metadata and integrity evolution (v0.4.1)
The version-2 warehouse stores schema evidence, ordered partition digests and lookup-row integrity. A legacy month is sealed only after checksum-pinned replay matches persisted rows. Missing evidence or zero partitions returns INCOMPLETE. Same-hash sealed partitions check digest and acceptance values before skipping. Required-field schema drift needs separate explicit review on replacement; incompatible changes cannot commit. See schema_migration.md for semantics, limits, and reproducibility evidence. The schema gate and row checks do not certify business semantics or detect a writer capable of replacing both data and evidence.
