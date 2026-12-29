# Prepublication quality review / v0.4.1

The following issues were identified in the v0.4 private draft and corrected before publishing. Synthetic tests are deliberately small, controlled, and not production incidents.

| Finding | Correction | Reproducible check |
|---|---|---|
| Count/cent reconciliation misses offsetting edits | Canonical ordered fact and reject digests, source-linked and checked on audit and rerun | +100 cents and -100 cents leave 22,340 cents unchanged but now fail audit |
| Mutated reject reason or renamed zone may leave aggregates valid | Separate reject and dimension fingerprints | Both mutations trigger a digest error |
| Legacy schema backfill verified metadata, not historical fact values | Reclassify checksum-pinned source and compare every ordered logical row before sealing | One-cent legacy tampering fails backfill and no seal is created |
| Partial/unknown database could be modified by base schema setup | Transactional DDL, recognized schema validation, application identity and migration version | Unrelated database and missing required table fail without modifying file bytes |
| Preflight REVIEW could be bypassed by ordinary replacement | Required schema width/nullability change needs separate explicit review flag | int64 to int32 blocked without flag; allowed verified change passes |
| A database trigger could change committed values while preserving counts | Compare persisted and staged digests before commit | Injected trigger is rejected, old facts and seal survive |
| An incomplete or empty warehouse could display a pass | Missing schema/row/zone evidence or no partitions returns INCOMPLETE | CLI exit 2 before legacy replay; synthetic empty DB incomplete |
| CSV files from earlier runs could survive an empty result | Write headers even for empty exports; stage the report first | Clean replacement clears prior rejection rows; injected render failure preserves exports |
| Dashboard rounded dollars, skipped zero-activity calendar days and grouped named zones without IDs | Two-decimal charges, zero-day series, zone identity in ranking and visible evidence | Synthetic duplicate zone labels stay distinct; 31 January points shown |
| Schema creation/reporting did not express a consistent read snapshot | One transaction per audit and CLI report; deterministic schema comparison | Local real-data and synthetic smoke tests |

## Remaining limits
- Source archive and database are local. A privileged writer can alter both records and digests; signed or externally immutable evidence is future work.
- Numeric field types do not establish actual units or semantics. The source contract continues to use cents tolerance and local naïve timestamps (DST ambiguity); stored timestamps are truncated to seconds and duration is rounded to seconds as in the earlier analytic contract.
- Explicit dimensional *version migration* and old/new business meaning of zone labels remain future work; changed lookup bytes still require a separate reviewed rebuild.
- No external CI, production service, load test beyond the Q1 dataset, browser/device accessibility certification, production security guarantee, or employer data.
