# Methodology and review checklist

1. Immutable 1990–2024 official archive, SHA-256 and fail-fast schema checks; preserve missing-values diagnostics. Restrict the complete analysis panel to 2007 onward, as the 30Y series was absent for several earlier years. Drop only rows missing one of the chosen core tenors; no interpolation or artificial business-day calendar.
2. End-of-observation features only. The 21-observation 10Y yield change (in bps) is a forward label, not an observed feature. The model assumes the source value is known after daily publication; results are forecasting errors and are not converted to tradable returns.
3. Expanding training windows with monthly refits from January 2017. Each training label must end strictly before its fold's first forecast day. The holdout is never randomly sampled. All model hyperparameters are fixed for this case study, not optimized on the displayed test set. Because 21-observation labels overlap, report moving-block bootstrap intervals rather than independent daily confidence intervals.
4. Baselines: no future change and trailing 252 training-label average. Ridge and histogram gradient boosting use the same ten end-of-date predictors. Metrics include annual and contemporaneous volatility regime breakdowns, which can reveal unstable performance. An inferior learned model is a relevant result.
5. Last 252 rate-change observations are used for retrospective PCA; factor orientation is deterministic but not economically constrained. Scenario set includes parallel shifts, curve slope, belly shock and +/- three standard-deviation factor shocks. Risk approximates four par bonds with fixed coupon and tenor, ignoring roll/carry, fixed settlement conventions and nonparallel cashflow bucket valuation.
6. Historical scenario VaR and expected shortfall use observed maturity-specific daily shocks; the 99% tail is estimated from very few observations. These quantities are sensitivities, not live capital requirements.
7. Treasury changed its curve construction methodology in December 2021. Cross-era comparability, revisions, missing observations, and publication latency can affect the study. True vintage files are not provided. No claims of production readiness, market profitability or live trading.

## Proposed 2–3 week development roadmap

The current v0.1 is a working portfolio research prototype, not a claim that work has already spanned weeks.

* Week 1: data contract, official source snapshot, missing dates/revisions investigation, SQLite schema, baseline feature tests.
* Week 2: pre-registered alternative forecast experiments (horizon sensitivity, year/regime robustness, alternative purged validation), improve bootstrap diagnostics, document model failure cases.
* Week 3: genuine zero-coupon discount curve construction, cashflow-level key-rate duration/hedge attribution, expanded dashboard review, CI and a reproducible release tag. Publish only verified results and record actual progress without backdating.

## v0.2 update: bootstrapped discount curve

The first part of the Week 3 roadmap is now implemented as a research-only par-to-discount bootstrap, separate from the original maturity-yield proxy. It calibrates a 60-point semiannual grid and assesses key-rate DV01 and exact scenario revaluation, with a separate off-par coupon sensitivity example. Reconciliation, limitations, units and implementation equations are documented in [discount_curve.md](discount_curve.md). Full arbitrage-free curve construction, market-convention cash flows and hedge attribution remain future work.
