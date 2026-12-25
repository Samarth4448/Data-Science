# Discount-curve risk | v0.2 research milestone

The original v0.1 risk engine prices each bond using its maturity-specific Treasury CMT par yield. That proxy is deliberately kept, so the new engine can be independently compared rather than silently replacing old results.

## Bootstrapping

The published daily CMT observations are nominal par yields, not spot yields or market prices. At the frozen archive-end date (2024-12-31), annual interpolated par coupon rates are mapped onto 60 semiannual maturities from 0.5 to 30 years. For each maturity n, its coupon per half-year c is the annual percentage divided by 200. A unit-face par instrument satisfies `1 = c * sum(D_i, i=1..n) + D_n`, so `D_n = (1 - c * sum(D_i, i=1..n-1)) / (1+c)`. The nominal semiannual zero rate is `200 * (D_n^(-1/n) - 1)` percent. The implementation fails on nonpositive discount factors rather than fabricating a curve.

Every coupon cash flow is discounted separately. All nine CMT par nodes are bumped by ±1 bp independently, rebuilding the entire discount curve each time. Key-rate DV01 is `(PV_down - PV_up)/2`, in dollars per basis point. The sum of key sensitivities is reconciled against an independent ±1 bp parallel shock; small discrepancies reflect nonlinear central differences, not a missing risk bucket. Full scenario repricing is compared with `-sum(key_DV01 * scenario_bp)`; the difference is nonlinear curvature, not strategy P&L.

The original hypothetical book has four bonds with coupons set at the corresponding market par yields; therefore its key sensitivities naturally concentrate at the maturity node and negligible exposure appears elsewhere. A second hypothetical book retains faces and maturities but fixes all coupons at 3%. Its non-par cash flows exhibit exposure to other nodes. This distinction is useful when explaining why par-rate key sensitivity is not equivalent to individual spot-rate cash-flow sensitivity.

## Limits

The interpolated curve is a model, not the official Treasury curve. Annual par interpolation is linear, settlement is on a coupon date, maturities are fixed, and there is no day-count, bid/ask, liquidity, accrued interest, arbitrage-free smoothing, funding, hedging or execution model. These are not live positions, forecasts, returns, investment advice, or market risk capital requirements.

Run `python -m rate_risk run` to reproduce the four new CSV tables, SQLite tables, and `reports/discount_checks.json`. Run `python -m unittest discover -s tests -v` to reproduce all validation tests, including flat-curve recovery, exact par calibration at every observed node, par instrument repricing, finite-difference convergence, scenario identity and both books' risk reconciliations.
