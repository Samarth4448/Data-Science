"""SQLite deliverables for analyst access; each table is a documented unit."""
import sqlite3
from pathlib import Path
import pandas as pd

def build_db(path:Path,tables:dict[str,pd.DataFrame]) -> None:
    temp=path.with_suffix(".tmp")
    if temp.exists():temp.unlink()
    with sqlite3.connect(temp) as con:
        for name,frame in tables.items():
            frame.to_sql(name,con,index=False,if_exists="fail")
        con.executescript("""
        CREATE UNIQUE INDEX ix_yields ON yield_curve(date, tenor);
        CREATE UNIQUE INDEX ix_pred ON predictions(date, model);
        CREATE UNIQUE INDEX ix_folds ON folds(fold);
        CREATE VIEW v_curve_spreads AS
        SELECT a.date, 100*(a.yield_pct-b.yield_pct) AS slope_10y_2y_bp
        FROM yield_curve a JOIN yield_curve b ON a.date=b.date
        WHERE a.tenor='10 Yr' AND b.tenor='2 Yr';
        CREATE VIEW v_forecast_mae AS
        SELECT model, count(*) AS n, avg(abs(actual_bp-prediction_bp)) AS mae_bp
        FROM predictions GROUP BY model;
        CREATE VIEW v_purge_audit AS
        SELECT fold, max_training_label_date, first_test_date,
               max_training_label_date < first_test_date AS passed
        FROM folds;
        """)
        if con.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
            raise RuntimeError("SQLite integrity check failed")
    temp.replace(path)
