"""Build a self-contained offline BI report from one reconciled SQL snapshot."""
from pathlib import Path
import csv,json,sqlite3,tempfile
from . import __version__

def rows(db,query):
    cur=db.execute(query);cols=[d[0] for d in cur.description]
    return [dict(zip(cols,r)) for r in cur]

def render(db:sqlite3.Connection,out:Path,summary:dict):
    out.mkdir(parents=True,exist_ok=True)
    # Build everything before touching the previous files. Individual replaces
    # are atomic; this is not an atomic directory swap across all files.
    with tempfile.TemporaryDirectory(prefix='.metropulse-report-',dir=out.parent) as tmp:
        stage=Path(tmp)
        _render(db,stage,summary)
        for file in sorted(stage.iterdir(),key=lambda f:(f.name=='summary.json',f.name)):
            file.replace(out/file.name)

def _render(db:sqlite3.Connection,out:Path,summary:dict):
    queries={
      'daily':'SELECT * FROM mart_daily ORDER BY day',
      'zone_hour':'SELECT * FROM mart_zone_hour ORDER BY month,zone_id,weekday,hour',
      'od':'SELECT * FROM mart_od ORDER BY month,pickup_borough,dropoff_borough',
      'quality':'SELECT * FROM mart_quality ORDER BY month',
      'reject_reasons':'SELECT * FROM mart_reject_reason ORDER BY month,reason',
      'manifest':'SELECT * FROM source_partition ORDER BY month',
      'top_zones':"SELECT z.zone_id,z.borough,z.zone_name, count(*) AS trips FROM fact_trip f JOIN dim_zone z on f.pu_zone=z.zone_id GROUP BY z.zone_id ORDER BY trips DESC,z.zone_id LIMIT 15",
      'zone_dim':'SELECT * FROM dim_zone ORDER BY zone_id',
      'dimension_provenance':"SELECT name,sha256,'https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv' AS source_url FROM dimension_manifest",
      'schema_evidence':'SELECT * FROM partition_schema ORDER BY month',
      'partition_integrity':'SELECT * FROM partition_integrity ORDER BY month',
      'dimension_integrity':'SELECT * FROM dimension_integrity ORDER BY name'
    }
    data={}
    for name,query in queries.items():
        cur=db.execute(query)
        fields=[d[0] for d in cur.description]
        # Always replace exports, even if empty, so old rejects cannot survive
        # a clean replacement. Stream the detailed zone/hour export to disk.
        with (out/f'{name}.csv').open('w',newline='',encoding='utf-8') as f:
            writer=csv.writer(f);writer.writerow(fields)
            if name in ('daily','od','quality','reject_reasons','manifest','schema_evidence','partition_integrity'):
                records=cur.fetchall();writer.writerows(records)
                data[name]=[dict(zip(fields,r)) for r in records]
            else:writer.writerows(cur)
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    hourly=rows(db,'SELECT month,weekday,hour,sum(trips) AS trips FROM mart_zone_hour GROUP BY month,weekday,hour')
    zone_month=rows(db,'SELECT month,zone_id,borough,zone_name,sum(trips) AS trips FROM mart_zone_hour GROUP BY month,zone_id')
    evidence=[{'month':r['month'],'schema':r['fingerprint']} for r in data['schema_evidence']]
    integrity=[{'month':r['month'],'fact':r['fact_sha'],'reject':r['reject_sha']} for r in data['partition_integrity']]
    encoded=json.dumps({'daily':data['daily'],'hourly':hourly,'zone_month':zone_month,'od':data['od'],
       'quality':data['quality'],'reasons':data['reject_reasons'],'manifest':data['manifest'],
       'schema_evidence':evidence,'integrity':integrity,'summary':summary,'version':__version__},
       separators=(',',':'),allow_nan=False).replace('<','\\u003c')
    html=(Path(__file__).resolve().parents[1]/'metropulse/dashboard_template.html').read_text()
    (out/'dashboard.html').write_text(html.replace('/*__DATA__*/',encoded),encoding='utf-8')
