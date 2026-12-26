"""Build a self-contained offline BI report from reconciled SQL marts."""
from pathlib import Path
import csv,json,sqlite3
from html import escape

def rows(db,query):
    cur=db.execute(query);cols=[d[0] for d in cur.description]
    return [dict(zip(cols,r)) for r in cur]

def render(db:sqlite3.Connection,out:Path,summary:dict):
    out.mkdir(parents=True,exist_ok=True)
    data={
      'daily':rows(db,'SELECT * FROM mart_daily ORDER BY day'),
      'zone_hour':rows(db,'SELECT * FROM mart_zone_hour ORDER BY month,zone_id,weekday,hour'),
      'od':rows(db,'SELECT * FROM mart_od ORDER BY month,pickup_borough,dropoff_borough'),
      'quality':rows(db,'SELECT * FROM mart_quality ORDER BY month'),
      'reject_reasons':rows(db,'SELECT * FROM mart_reject_reason ORDER BY month,reason'),
      'manifest':rows(db,'SELECT * FROM source_partition ORDER BY month'),
      'top_zones':rows(db,"SELECT z.zone_id,z.borough,z.zone_name, count(*) AS trips FROM fact_trip f JOIN dim_zone z on f.pu_zone=z.zone_id GROUP BY z.zone_id ORDER BY trips DESC LIMIT 15"),
      'zone_dim':rows(db,'SELECT * FROM dim_zone ORDER BY zone_id'),
      'dimension_provenance':rows(db,"SELECT name,sha256,'https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv' AS source_url FROM dimension_manifest")
    }
    for name,records in data.items():
        if not records:continue
        with (out/f'{name}.csv').open('w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    # Aggregate before embedding: do not include raw trip records or source row ids.
    hourly=rows(db,'SELECT month,weekday,hour,sum(trips) AS trips FROM mart_zone_hour GROUP BY month,weekday,hour')
    zone_month=rows(db,'SELECT month,borough,zone_name,sum(trips) AS trips FROM mart_zone_hour GROUP BY month,zone_id')
    encoded=json.dumps({'daily':data['daily'],'hourly':hourly,'zone_month':zone_month,'od':data['od'],'quality':data['quality'],'reasons':data['reject_reasons'],'manifest':data['manifest']},separators=(',',':')).replace('<','\\u003c')
    html=(Path(__file__).resolve().parents[1]/'metropulse/dashboard_template.html').read_text()
    (out/'dashboard.html').write_text(html.replace('/*__DATA__*/',encoded),encoding='utf-8')
