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
