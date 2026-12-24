# Data dictionary

* `yield_curve`: observation date, canonical tenor name, nominal par CMT yield in **percentage points**.
* `features`: daily/5/21/63-observation transformations, 10Y spread, curvature, 21/63-observation standard deviation of rate changes (**bps**), high-volatility flag, forward target date and realized target (**bps**). The final horizon of rows has no label.
* `predictions`: unique (forecast date, model), realized target date, monthly fold, actual and predicted basis-point change, high-volatility flag.
* `folds`: train count, final label's observation date, first/last test date, test count; view `v_purge_audit` checks no test-date overlap.
* `metrics`, `metrics_yearly`, `metrics_regime`: MAE / RMSE / signed error in bp, descriptive directional accuracy; overall paired absolute-loss delta and approximate 95% moving-block bootstrap interval.
* `pca_loadings`, `pca_variance`, `pca_scores`: dimensionless eigenvector coefficients, variance fractions, daily factor score (bp). Latest 252 complete change vectors only.
* `positions`: hypothetical face amount/coupon, clean price on coupon date, central-difference DV01 (USD/bp), modified duration and convexity.
* `stress_scenarios`: specified maturity-wide rate shocks in bp plus exact proxy cash-flow repricing P&L in USD.
* `historical_pnl`: one-day historical shock date; theoretical P&L from repricing the static portfolio.
* `risk_metrics`: confidence level, scenario count, VaR, expected shortfall and hypothetical market value (USD).
