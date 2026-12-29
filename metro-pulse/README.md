# MetroPulse | NYC mobility operations warehouse
**Research milestone v0.4.1 – replayable source versions, batch-staged completed-trip analytics and BI.**

MetroPulse answers a realistic operating question: **When and where are reported Green Taxi trips concentrated, and what evidence makes those metrics trustworthy?** It builds a reproducible local data warehouse from publicly released trip records instead of a manually assembled spreadsheet. It is an engineering portfolio case study, not a commissioned client system or a citywide demand forecast.

## Current verified release slice
- Official NYC Taxi & Limousine Commission, January–March 2024 Green Taxi Parquet partitions and zone lookup dimension.
- Three source partitions, **167,585 reported source rows**, **156,246 accepted records**, **11,339 quarantined records** under the stated analytic contract.
- **93.23% acceptance overall**, $3,512,639.01 reported total charges across accepted rows (not profit, fare revenue, or driver earnings).
- Exact count and integer-cent reconciliation across warehouse facts, daily, zone/hour and borough-flow marts; foreign keys checked.
- v0.2 stages one Arrow batch at a time into disk-backed SQLite TEMP tables; a final atomic publish protects existing months. Fault-injection tests verify rollback after both mid-batch and final insert failure.
- v0.3 archives source bytes by SHA-256 before ingestion, retaining older versions and using the warehouse manifest to select the committed source.
- v0.4.1 adds source-schema evidence, explicit review of required-field drift, transactional migration, and ordered fact/reject/dimension digests. Legacy seals require verified source replay. See [schema migration](docs/schema_migration.md) and [quality review](docs/review_findings.md).
- Same-hash sealed partitions skip ingestion after validating logical integrity; unsealed legacy partitions replay before being sealed. A changed source requires explicit replacement; per-partition transactions prevent deleting a good partition on failure.
- Interactive offline HTML dashboard with month selector, daily trend, weekday-hour heatmap, origin–destination flows, zone ranking and quality ledger.
- Automated fixtures validate contract drift, failure precedence, duplicate reruns, failed replacement preservation, independent partition isolation, dimensions, monetary accuracy, SQL and report generation.

## Architecture
```
TLC monthly trip parquet     zone CSV
         |                    |
         | content-addressed | hash-pinned lookup
         | source archive    | version archive
         v                    v
 Arrow column contract -- typed local timestamp checks
         |     quarantine + first failure
         v
 Disk-backed SQLite staging (bounded Arrow batches)
         |     counts, identity, source hash, acceptance
         v
 SQLite partition ledger + fact_trip + dim_zone + rejected_trip
         |
    count/cent/FK gates
         |
 SQL views: daily, zone-hour, OD, data quality
         |
 CSV marts + source manifest + offline HTML report
```

## Reproduce

Python 3.11+; pandas, numpy, PyArrow; SQLite built in. No cloud subscription, database server or API key.

```bash
python -m venv .venv
source .venv/bin/activate     # PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt  # exact tested versions: requirements-tested.txt
python -m metropulse run                       # downloads the official frozen Q1 files
python -m metropulse run --offline             # repeat using cached records, should be unchanged
python -m metropulse run --offline --batch-size 5000  # tune on fresh partitions
python -m metropulse audit
python -m metropulse schema-check --baseline data/raw/green_tripdata_2024-01.parquet --candidate data/raw/green_tripdata_2024-03.parquet
python -m unittest discover -s tests -v
node tests/check_dashboard.js                  # optional actual Q1 report JS smoke test
```

Open `reports/dashboard.html` directly in a modern browser; no server or external assets required. CSV marts can be loaded into Excel, Tableau or Power BI.

For one new month, e.g. `python -m metropulse run --months 2024-04`. Earlier partitions remain and reports reflect all loaded partitions. `--refresh` fetches again; a changed partition needs explicit `--replace`. The dimension hash is pinned and changed dimensions require a fresh reviewed DB. Source versions are retained in `data/raw/.versions/<source>/<sha256>`; see [source version recovery](docs/source_versions.md) for explicit offline replay and a tested recovery drill. Avoid reusing the same warehouse for contract changes without reviewing replacements.

## Source and caveats
Official [TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page); [Green Taxi data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_green.pdf); [trip-record guide](https://www.nyc.gov/assets/tlc/downloads/pdf/trip_record_user_guide.pdf). Exact download URLs and byte hashes are recorded in `reports/manifest.csv`. The source records are vendor-reported and TLC explicitly cannot guarantee their accuracy or completeness. Data is downloaded directly from the official URLs; raw caches/SQLite binaries are local and excluded from source control. The dashboard contains aggregate data only.

Green taxis are a subset of the transport market. Completed recorded trips are not latent/unmet demand or unique riders. No causal claims, fleet-sizing recommendation, revenue forecast or fabricated business impact. See [data contract and assumptions](docs/contract.md) for exclusions and [roadmap](docs/roadmap.md) for genuinely unfinished stages.

## Verification status
Tested with Python 3.12.16, SQLite 3.55.0, pandas 2.2.3, NumPy 2.3.5 and PyArrow 25.0.1. Fifty Python unit and regression tests passed locally (including 18 prepublication hardening tests); all three real-data reruns returned unchanged; aggregate report JavaScript passed the all-month/February filter smoke test with 168 heatmap cells. A full browser/mobile visual audit was not possible because the local Chromium wrapper was installed without its executable, and the Playwright browser was not available. No CI service or production deployment was tested.

## v0.2 staging validation
See [staging benchmark and recovery runbook](docs/staging.md) and [measured results](reports/staging_benchmark.json). All 167,585 source rows reconcile to identical ordered fact/reject hashes under both 5,000-row and 20,000-row batches versus v0.1. No change to the analytic contract.

## v0.3 reproducible source recovery
See [source version recovery](docs/source_versions.md) and [synthetic drill results](reports/source_replay_drill.json). The isolated CLI run loads 10 records, rejects an unreviewed 12-row revision, promotes it after explicit approval, rejects a 13-row invalid candidate without changing the good partition, and restores the original 10 rows and exact source hash. All three source versions remain available; final rerun is unchanged.

Fresh offline rebuild from the archived official Q1 bytes passed the audit and matched all ordered fact, reject, manifest and zone digests; [comparison evidence](reports/source_replay_real_comparison.json).

## v0.4 schema migration
See [schema migration runbook](docs/schema_migration.md), [synthetic drift matrix](reports/schema_drift_drill.json), [migration comparison](reports/schema_migration_comparison.json), and [fresh rebuild comparison](reports/schema_fresh_comparison.json). Three legacy months gained schema and row integrity evidence only after exact replay, without changing logical facts, rejects, manifest fields or zone rows. Incomplete evidence yields INCOMPLETE, and required-field drift requires separate review. See [prepublication quality findings](docs/review_findings.md).

Final review evidence: [verification results](reports/prepublication_review.json). The optional review graphic can be regenerated with Pillow: `python tools/plot_review.py review.png`. This is a local research release, not production certification.
