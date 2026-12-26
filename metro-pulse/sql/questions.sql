-- sqlite3 warehouse/metro.sqlite < sql/questions.sql
.headers on
.mode column
SELECT * FROM mart_quality ORDER BY month;
SELECT reason,sum(rows) AS quarantined FROM mart_reject_reason GROUP BY reason ORDER BY quarantined DESC;
SELECT z.borough,z.zone_name,count(*) AS trips,round(avg(duration_sec)/60,1) AS avg_min
FROM fact_trip AS f JOIN dim_zone AS z ON f.pu_zone=z.zone_id
GROUP BY z.zone_id ORDER BY trips DESC LIMIT 10;
SELECT month,sum(trips) AS mart_records,sum(total_cents) AS charge_cents FROM mart_daily GROUP BY month;
SELECT month,weekday,hour,sum(trips) AS completed_records FROM mart_zone_hour
GROUP BY month,weekday,hour ORDER BY completed_records DESC LIMIT 10;
