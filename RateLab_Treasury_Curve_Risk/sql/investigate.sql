-- sqlite3 reports/rate_risk.sqlite < sql/investigate.sql
.headers on
.mode column
SELECT * FROM v_forecast_mae ORDER BY mae_bp;
SELECT count(*) AS failed_folds FROM v_purge_audit WHERE passed=0;
SELECT substr(date,1,4) AS year, count(*) AS trading_days,
       round(avg(slope_10y_2y_bp),1) AS mean_slope_bp,
       round(100.0*avg(CASE WHEN slope_10y_2y_bp<0 THEN 1 ELSE 0 END),1) AS inverted_pct
FROM v_curve_spreads GROUP BY year ORDER BY year DESC;
SELECT scenario,round(pnl_usd,2) AS scenario_pnl_usd FROM stress_scenarios ORDER BY pnl_usd;
-- Discount-curve milestone: key-rate decomposition and nonlinear stress error
SELECT tenor, round(book_dv01_usd,4) AS par_dv01 FROM key_rate_dv01;
SELECT tenor, round(book_dv01_usd,4) AS off_par_dv01 FROM off_par_key_rate_dv01;
SELECT scenario, round(discount_curve_exact_pnl_usd,2) AS exact_pnl,
       round(key_rate_linear_pnl_usd,2) AS linear_pnl,
       round(nonlinear_residual_usd,2) AS nonlinear_residual
FROM discount_stress ORDER BY exact_pnl;
