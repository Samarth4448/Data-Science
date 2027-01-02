# Portfolio review and reproducibility guide

This guide is for a technical review of the existing portfolio. Each example is a public-data or synthetic research exercise. The results below are recorded in the repository, not claims of employer work or real client impact.

## Five-minute review

| Role | Start with | Check the evidence | Decision supported by the experiment |
| --- | --- | --- | --- |
| Analytics / BI | [Retail SQL dashboard](retail-sales-sql-dashboard/README.md) | [SQL definitions](retail-sales-sql-dashboard/src/analysis.sql) | Distinguish order volume, net value and repeat purchasing; revenue is not profit. |
| Data quality | [Reconciliation](data-quality-reconciliation/README.md) | [Release counts](data-quality-reconciliation/outputs/summary.csv) | Do not publish a batch with unresolved key or field changes. |
| Data engineering | [MetroPulse](metro-pulse/README.md) | [Recorded release verification](metro-pulse/reports/prepublication_review.json) | Reject ambiguous source revisions and verify row-level integrity, not just aggregate totals. |
| Data science | [News engagement](news-engagement-analytics/README.md) | [Held-out evaluation](news-engagement-analytics/outputs/evaluation_summary.json) | Retain a simple heuristic when it wins at the actual selection capacity. |
| Quantitative / risk analytics | [RateLab](RateLab_Treasury_Curve_Risk/README.md) | [Key-rate checks](RateLab_Treasury_Curve_Risk/reports/discount_checks.json) | Separate forecast accuracy from hypothetical interest-rate exposure. |

## Inspect the work without installing Python

| Artifact | What to review |
| --- | --- |
| [Retail KPI dashboard (PNG)](retail-sales-sql-dashboard/outputs/dashboard.png) and [editable Excel workbook](retail-sales-sql-dashboard/outputs/retail_dashboard.xlsx) | Compare net revenue, return rate and cohort retention using the stated metric definitions. Download the workbook to inspect its sheets. |
| [Customer segmentation visual (PNG)](customer-segmentation-python/outputs/segmentation.png) | Compare the three RFM groups and the trade-off between model separation and business usefulness. |
| [MetroPulse offline dashboard (HTML file)](metro-pulse/reports/dashboard.html) | Download the raw HTML from GitHub and open the saved file in a browser; review the month filter, daily trend, heatmap and data-quality ledger. No hosted dashboard is claimed. |

These are checked-in example outputs. Read the project assumptions before interpreting the numbers; the workbook and charts are synthetic examples, and MetroPulse uses historical official NYC trip records.

## Three technical walkthroughs

### 1. SQL: why the correct join can produce the wrong KPI

The [join-cardinality audit](data-quality-reconciliation/README.md#extension-sql-join-cardinality-audit) uses two order headers worth 3,000 cents in total. Joining to three line items repeats one header: the summed order amount becomes 4,200 cents, while distinct order count stays two. That is a 40% overstatement in the controlled fixture. Summing additive line amounts at line grain is valid; reporting header amounts requires first restoring order grain.

From the **repository root**, run:

```bash
python data-quality-reconciliation/join_cardinality.py
python data-quality-reconciliation/join_cardinality.py --test
python data-quality-reconciliation/audit.py
```

The published evidence records seven join-audit tests. The separate batch reconciliation reports 10,000 source rows, 10,003 target rows, 25 affected keys (including three missing source keys), 26 quarantined target rows and 9,977 target rows passing the checks. The overall release is **FAIL**; the retained subset is not a complete business report.

**Review questions:** Why does COUNT(DISTINCT order_id) remain unchanged? How would an offsetting pair of amount errors evade a totals-only test? Why do duplicate keys need an authoritative tie-break rather than an arbitrary first row?

### 2. Data engineering: replay, isolation and integrity

The [MetroPulse contract](metro-pulse/docs/contract.md) defines the schema, exclusions and metric units. For the frozen official NYC Green Taxi Q1 2024 source, 156,246 accepted rows plus 11,339 quarantined rows equal 167,585 source rows. Accepted reported charges total 351,263,901 integer cents.

The release evidence compares an incomplete legacy warehouse, migrated warehouse and fresh rebuild. The incomplete warehouse lacks seals. Verified replay and migration produce matching logical schema, partition and dimension evidence with a PASS gate. A controlled source revision is rejected unless reviewed; an invalid replacement leaves the prior good partition intact. See the [prepublication changes](metro-pulse/docs/review_findings.md).

From **metro-pulse/** after following its dependency setup:

```bash
python -m metropulse run
python -m metropulse run --offline
python -m metropulse audit
python -m unittest discover -s tests -v
```

The published release records 50 local tests and successful dashboard JavaScript smoke checks. Running the full data pipeline requires the official frozen Q1 data or its local cached copy. No cloud deployment or external CI certification is claimed. Local hashes detect mutations relative to recorded evidence; they are not an externally signed proof against a privileged writer.

**Review questions:** What does the partition identity mean when the source has no trip identifier? Why stage before atomic replacement? What changes if a dimension's business meaning changes between source versions?

### 3. Model evaluation: select using the business objective

The news analysis ranks historical articles, with a fixed 20% editorial selection capacity. The 6,954-article chronological holdout selects 1,391 articles; channel-rate baseline precision is 36.38% (506 hits), and logistic regression precision is 36.16% (503 hits). The model has higher ROC-AUC but loses by three hits at the chosen cutoff.

From **news-engagement-analytics/** after installing its requirements, run `python src/analyze.py`. Consult the documented data splits, feature exclusions, fixed threshold and evaluation receipt. The predicted score is not a calibrated probability and a historical share outcome is not prospective promotional lift.

RateLab highlights the same discipline: a naive no-change forecast has MAE 19.08 basis points compared with Ridge at 20.18. The separate curve-risk exercise sums key-rate DV01 to $755.629394/bp against parallel DV01 $755.629795/bp for a fictional $1 million book (approximately $0.000401/bp numerical residual). This is a reproducible analytical reconciliation, not an investment recommendation or actual trading result.

**Review questions:** Why split chronologically? Why might a model with higher ROC-AUC lose at a fixed capacity? What new evidence would justify choosing a more complex model?

## Reproduction boundaries

Commands and expected outputs refer to the individual project documentation. The examples preserve their original assumptions, dependencies and data provenance; rerun with the documented environment for exact comparison. This guide links existing verified results and does not assert that a fresh test run was executed for this document.
