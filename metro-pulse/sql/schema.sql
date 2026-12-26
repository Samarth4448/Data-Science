PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS dimension_manifest(name TEXT PRIMARY KEY,sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dim_zone (
  zone_id INTEGER PRIMARY KEY, borough TEXT NOT NULL, zone_name TEXT NOT NULL, service_zone TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS source_partition(
  month TEXT PRIMARY KEY, sha256 TEXT NOT NULL, source_url TEXT NOT NULL,
  source_bytes INTEGER NOT NULL, raw_rows INTEGER NOT NULL CHECK(raw_rows>0),
  accepted_rows INTEGER NOT NULL, reject_rows INTEGER NOT NULL,
  processed_at_utc TEXT NOT NULL, contract_version TEXT NOT NULL,
  CHECK(raw_rows=accepted_rows+reject_rows)
);
CREATE TABLE IF NOT EXISTS fact_trip(
  month TEXT NOT NULL REFERENCES source_partition(month) ON DELETE CASCADE,
  row_id INTEGER NOT NULL, pickup_at TEXT NOT NULL, dropoff_at TEXT NOT NULL,
  pu_zone INTEGER NOT NULL REFERENCES dim_zone(zone_id),
  do_zone INTEGER NOT NULL REFERENCES dim_zone(zone_id),
  duration_sec INTEGER NOT NULL CHECK(duration_sec BETWEEN 60 AND 14400),
  distance_mi REAL NOT NULL CHECK(distance_mi>0 AND distance_mi<=200),
  total_cents INTEGER NOT NULL CHECK(total_cents>=0 AND total_cents<=100000),
  primary key(month,row_id)
);
CREATE TABLE IF NOT EXISTS rejected_trip(
  month TEXT NOT NULL REFERENCES source_partition(month) ON DELETE CASCADE,
  row_id INTEGER NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(month,row_id)
);
CREATE INDEX IF NOT EXISTS fact_pickup ON fact_trip(pickup_at);
CREATE INDEX IF NOT EXISTS fact_zone ON fact_trip(pu_zone,pickup_at);
CREATE VIEW IF NOT EXISTS mart_daily AS
SELECT month,substr(pickup_at,1,10) AS day,COUNT(*) AS trips,
sum(total_cents) AS total_cents, avg(duration_sec)/60.0 AS avg_duration_min,
avg(distance_mi) AS avg_distance_mi FROM fact_trip GROUP BY month,day;
CREATE VIEW IF NOT EXISTS mart_zone_hour AS
SELECT f.month,z.borough,z.zone_name,z.zone_id,
CAST(strftime('%w',pickup_at) AS INTEGER) AS weekday,
CAST(strftime('%H',pickup_at) AS INTEGER) AS hour,
count(*) AS trips,sum(total_cents) AS total_cents,avg(duration_sec)/60.0 AS avg_duration_min
FROM fact_trip f JOIN dim_zone z ON f.pu_zone=z.zone_id
GROUP BY f.month,z.zone_id,weekday,hour;
CREATE VIEW IF NOT EXISTS mart_od AS
SELECT f.month,a.borough as pickup_borough,b.borough as dropoff_borough,
count(*) AS trips, avg(duration_sec)/60.0 AS avg_duration_min
FROM fact_trip f JOIN dim_zone a ON f.pu_zone=a.zone_id JOIN dim_zone b ON f.do_zone=b.zone_id
GROUP BY f.month,pickup_borough,dropoff_borough;
CREATE VIEW IF NOT EXISTS mart_quality AS
SELECT month,raw_rows,accepted_rows,reject_rows,round(100.0*accepted_rows/raw_rows,2) AS accepted_pct
FROM source_partition;
CREATE VIEW IF NOT EXISTS mart_reject_reason AS
SELECT month,reason,count(*) AS rows FROM rejected_trip GROUP BY month,reason;
