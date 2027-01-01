# Data Science & Analytics Portfolio

**Samarth Awasthi | B.Tech CSE (Data Science & Analytics)**

This repository brings together introductory Python practice and reproducible analytics portfolio projects. The projects use synthetic or licensed public data, not confidential employer or personal data, and are intended for learning and discussion rather than claims of professional client outcomes.

**[Technical review and reproducibility guide](PORTFOLIO_REVIEW.md)** — project evidence, exact run commands, and interview discussion questions by role.

## Featured projects

| Project | Tools | Deliverables |
| --- | --- | --- |
| [Retail sales analysis](retail-sales-sql-dashboard/) | SQL (SQLite), Python, Excel | 10,000 synthetic transactions, revenue KPIs, product rankings, cohort retention, workbook and dashboard |
| [Customer segmentation](customer-segmentation-python/) | Python, Pandas, scikit-learn | 900 synthetic customer profiles, RFM features, K-means model comparison and visualizations |
| [News engagement analytics](news-engagement-analytics/) | SQL, Python, scikit-learn, Excel | 39,644 public historical news articles, chronological holdout, ranking benchmark, reconciliation and dashboard |
| [Data quality & reconciliation](data-quality-reconciliation/) | Python, SQLite, SQL | 10,000 synthetic source orders, 25 affected keys, exception report, release gate and join-cardinality audit (controlled 40% overcount) |
| [RateLab — Treasury curve research & risk](RateLab_Treasury_Curve_Risk/) | Python, pandas, scikit-learn, SQLite, HTML | 4,504 real daily observations; 95 purged walk-forward folds; benchmark comparison, PCA, DV01, scenario stress and VaR; 15 tests |
| [Semiconductor yield-risk analytics](semiconductor-yield-risk/) | Python, scikit-learn, SciPy, Matplotlib | Public UCI SECOM; chronological holdout, review capacity sensitivity, uncertainty audit, reproducible code and five invariant checks |
| [MetroPulse — NYC mobility operations warehouse](metro-pulse/) | Python, PyArrow, SQLite, SQL, HTML | v0.4.1: 167,585 official source rows; 11,339 quarantined; atomic refresh, source replay, schema-drift review, row-level integrity, offline dashboard and 50 local tests |

Each project's README explains the business question, method, results, limitations and reproduction steps. Existing introductory notebook files remain available at the root.

## Start here by role

- **Data engineering / analytics engineering:** [MetroPulse architecture and reproducibility](metro-pulse/README.md), [schema migration and validation](metro-pulse/docs/schema_migration.md), [record-level integrity review](metro-pulse/docs/review_findings.md) and [50-test release evidence](metro-pulse/reports/prepublication_review.json).
- **Data analyst / business intelligence:** [Retail sales KPIs and cohort retention](retail-sales-sql-dashboard/), [source-to-target reconciliation and SQL join audit](data-quality-reconciliation/), and [customer segmentation](customer-segmentation-python/).
- **Data science / risk analytics:** [News engagement baseline comparison](news-engagement-analytics/), [SECOM inspection-capacity tradeoffs](semiconductor-yield-risk/) and [RateLab curve bootstrap and cash-flow repricing](RateLab_Treasury_Curve_Risk/docs/discount_curve.md).

Each example is an offline research or synthetic demonstration; recorded test results are local, not a production certification.

## Next steps

Work through the analysis, test assumptions on new data, and practice explaining why each metric or modeling choice is appropriate. These are portfolio case studies, with no professional impact metrics claimed.
