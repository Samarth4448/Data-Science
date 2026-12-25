# RateLab | Treasury curve research and portfolio risk

A reproducible fixed-income analytics case study using the official U.S. Treasury daily nominal par-yield archive. The goal is to answer three distinct questions: how does the curve move, is a 21-observation rate change forecast better than a simple benchmark, and how sensitive is a **hypothetical** fixed-coupon portfolio to historical and specified rate shocks?

This project is intended for data analytics, quantitative research and risk analytics learning. It does not place orders, provide personalized investment advice, or claim a strategy is profitable.

## Quick start

Python 3.11+; no API key or paid data required.

```bash
python -m venv .venv
source .venv/bin/activate     # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
# A frozen official archive is included; alternatively fetch it again:
# python -m rate_risk fetch --data data/treasury.csv --overwrite
python -m rate_risk run
python -m unittest discover -s tests -v
```

Open `reports/dashboard.html` locally (self-contained, no JavaScript or external resources). CSV tables and a local SQLite database are generated alongside it. `sql/investigate.sql` contains examples to reconcile the dashboard with SQL.

## Architecture

```
U.S. Treasury historical CSV + SHA-256
          │
  schema / missingness checks
          │
  complete observation panel (2007–2024)
          ├── end-of-date features → purged monthly walk-forward forecast
          │                          → no-change / mean / Ridge / boosted trees
          │                          → block-bootstrap paired loss + regime metrics
          ├── trailing PCA → levels / slope / curvature diagnostics
          ├── hypothetical par bonds → exact proxy stress repricing → VaR/ES
          └── SQLite tables + audit views + metrics CSV + HTML dashboard
```

## What to review

* `rate_risk/data.py`: input validation, provenance and structural missingness.
* `rate_risk/features.py`: composable end-of-date features and explicitly dated target labels.
* `rate_risk/forecast.py`: chronological validation, purging, no-change benchmark, two fixed models, block-resampling uncertainty.
* `rate_risk/risk.py`: three-component PCA on yield changes, semiannual cash flows, DV01, convexity, historical shock distribution, stress scenarios.
* `rate_risk/store.py` and `sql/investigate.sql`: clean, queryable outputs and independent metric/time-boundary checks.
* `tests/test_pipeline.py`: input reconciliation, predictor causality, target alignment, purging, numeric checks and SQL parity.
* `docs/methodology.md` describes assumptions, limits and an actual future roadmap; `docs/data_dictionary.md` defines tables and units.

## Reproduced results (frozen archive)

| Check / model | Result |
|---|---:|
| Complete daily observations, 2007–2024 | 4,504 |
| Walk-forward folds passing the label-date purge | 95 / 95 |
| Out-of-sample forecasts per model | 1,979 |
| No-change forecast MAE | 19.08 bp |
| Ridge MAE | 20.18 bp |
| Trailing mean MAE | 20.40 bp |
| Histogram gradient boosting MAE | 21.48 bp |
| Latest 252-observation PCA, variance explained by 3 factors | 98.15% |
| Archive-end hypothetical $1m book DV01 | $753.64/bp |
| Historical one-day 95% VaR (252 observations) | $7,919.68 |
| Hypothetical parallel +100 bp shock | −$69,910.01 |

The benchmark wins. Ridge's mean absolute error is 1.11 bp higher; its approximate paired block-bootstrap interval for that difference is +0.09 to +2.15 bp. No profitability or investment-performance claim follows from these statistics. See the dashboard for yearly/regime model results and risk distributions.

All nine automated tests passed. The reproduced run used Python 3.12.16, NumPy 2.3.5, pandas 2.2.3, scikit-learn 1.8.0, SciPy 1.17.0 and matplotlib 3.10.8. Use `requirements-tested.txt` to match these library versions exactly.

## Data provenance

[Official Treasury archive page](https://home.treasury.gov/interest-rates-data-csv-archive/), [1990–2024 CSV](https://home.treasury.gov/system/files/276/yield-curve-rates-1990-2024.csv), [Treasury curve methodology](https://home.treasury.gov/policy-issues/treasury-borrowing/interest-rate-statistics/treasury-yield-curve-methodology), [interest rate FAQ](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/interest-rates-frequently-asked-questions). Source is publicly available official U.S. federal numerical data. The immutable snapshot is attributed to Treasury and remains distinct from code; no proprietary market feed or third-party price history is used.

The values are CMT par yields derived from indicative secondary-market quotations, not traded bond prices. Treasury indicates publication is generally by 6 PM ET. The archive can be revised and is not a vintage/release-date dataset; no trading execution assumptions are made.

## Limitations

This is a research prototype. Forecast performance is not investment performance. A static $1m fictional par-bond book is repriced using its maturity-specific yield rather than a full spot-rate term structure. There is no live portfolio, leverage, execution pricing, transaction-cost model, cashflow-based hedge optimization, or claim of a profitable trading strategy. The model assessment is based on a fixed archive through December 2024 and should not be used as a current market forecast.

Results, units and uncertainty are available in the generated dashboard; see methodology.

## v0.2: curve bootstrap and key-rate DV01

A separate discount-curve engine now linearly interpolates the nine published CMT par rates to a 60-point semiannual grid, bootstraps positive discount factors and revalues coupon cash flows. It preserves the original proxy model for comparison. Outputs include independent key-rate and parallel bump reconciliation, exact versus linear stress results and a 3% off-par-coupon book sensitivity illustration. Six new numerical tests validate the methodology. See [methodology](docs/discount_curve.md), [key-rate sensitivities](reports/key_rate_dv01.csv), [off-par risk](reports/off_par_key_rate_dv01.csv), [scenario comparison](reports/discount_stress.csv) and [reconciliation](reports/discount_checks.json).

Verified frozen-snapshot results: full-curve par-book market value $1,000,000, parallel DV01 $755.629795/bp, summed key-rate DV01 $755.629394/bp (difference about $0.000401/bp). A +100 bp scenario produces an exact −$70,076.30 revaluation versus a linear −$75,562.94; this is theoretical stress, not actual loss. The separate 3% off-par coupon book values at $876,467.69, with parallel DV01 $653.891823/bp. All 15 local tests passed (nine original plus six new). The earlier v0.1 figures remain unchanged.
