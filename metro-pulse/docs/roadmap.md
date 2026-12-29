# 16-week flagship engineering roadmap
This is a future plan, not elapsed time or evidence of completion. v0.1 is the verified first vertical slice. v0.2 completes the batch-staging and failure-recovery sub-milestone; v0.3 implements local immutable-by-design source version retention, manifest-pinned reads and an explicit replay drill. v0.4.1 adds schema and row integrity evidence migrations, verified legacy backfill, structural compatibility preflight and explicit required-field drift review; dimension versioning, semantic compatibility, external storage and larger-scale tests remain unfinished. Each milestone has a measurable gate.

| Weeks | Work | Acceptance gate |
|---|---|---|
| 1–2 | Source contracts, frozen partitions, test fixtures, manifest and first SQL warehouse | v0.1: source rows reconcile; negative cases fail; rerun unchanged |
| 3–4 | Immutable object-store/cache versioning, schema compatibility matrix, row-group staging, dimension versioning, logging, migration scripts | replacement recovery with old and new version; bounded-memory benchmark; migrations tested |
| 5–6 | Extend Green Taxi to 24 months, profile anomalies by source/zone/year, incremental SQL materialized views, month-level partition audit | complete lineage, performance baseline, no silent drift; compare to published aggregate reports using matched definitions |
| 7–8 | Test trend decomposition and calendar effects, explicit holiday/event feature sources and point-in-time feature availability, train/test splits | no lookahead, baseline and holdout comparisons with uncertainty; no demand inference from completed trips alone |
| 9–10 | Hierarchical borough/zone forecast of recorded trips, compare seasonal naive baseline, calibration and error by regime | report all models including failed benchmarks; realistic holdout and interval coverage |
| 11–12 | BI semantic model, metric contracts, cohort/drill-through and interactive dashboard usability | reconcile Power BI/SQL at same grain if licensed tool available; mobile and accessibility review |
| 13–14 | Reproducible CI, pipeline scheduler in local/container setup, retry and alerting, structured logs; load and fault tests | rebuild from scratch with pinned dependencies, reproducible hashes, recover from corrupted source without good-partition loss |
| 15–16 | Interview-ready case study, architecture decision records, limitation review, handoff and measured improvements | reproducible release tag, tests/benchmark evidence, demo, user's own walkthrough and comprehension check |

No commercial impact, infrastructure deployment, live forecasting, production SLAs, public release or specific completion dates are claimed at v0.4.1.
