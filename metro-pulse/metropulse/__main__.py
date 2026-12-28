from pathlib import Path
import argparse,json
from .pipeline import connect,load_zones,ingest,audit,source_url,ZONE_URL,validate_schema,valid_month
from .archive import RawArchive
import pyarrow.parquet as pq
import pandas as pd
from .report import render

def main():
    p=argparse.ArgumentParser(description='MetroPulse reproducible NYC Green Taxi warehouse')
    p.add_argument('command',choices=['run','audit'])
    p.add_argument('--months',nargs='+',default=['2024-01','2024-02','2024-03'])
    p.add_argument('--raw',type=Path,default=Path('data/raw'))
    p.add_argument('--db',type=Path,default=Path('warehouse/metro.sqlite'))
    p.add_argument('--out',type=Path,default=Path('reports'))
    p.add_argument('--offline',action='store_true')
    p.add_argument('--refresh',action='store_true')
    p.add_argument('--replace',action='store_true')
    p.add_argument('--batch-size',type=int,default=20000,help='Arrow rows per staging batch (1 to 200000)')
    p.add_argument('--source-version',action='append',default=[],metavar='MONTH=SHA256',help='Pin an archive version (repeatable); use zone=SHA256 for lookup)')
    a=p.parse_args()
    versions={}
    for entry in a.source_version:
        try:
            key,sha=entry.split('=',1)
            if key!='zone':valid_month(key)
            if key in versions:raise ValueError('Duplicate source version')
            versions[key]=sha
        except ValueError as exc:p.error(str(exc))
    if set(versions)-set(a.months)-{'zone'}:p.error('Pinned source must be in --months')
    if a.refresh and (a.offline or versions):p.error('--refresh conflicts with --offline or --source-version')
    archive=RawArchive(a.raw)
    if a.command=='run':
        def validate_zone(path):
            header=pd.read_csv(path,nrows=0)
            if not {'LocationID','Borough','Zone','service_zone'}<=set(header):
                raise ValueError('Zone schema mismatch')
        def validate_trip(path):validate_schema(pq.ParquetFile(path))
        with connect(a.db) as db:
            row=db.execute("SELECT sha256 FROM dimension_manifest WHERE name='taxi_zones'").fetchone()
            zone=archive.resolve('taxi_zone_lookup.csv',ZONE_URL,validate_zone,
                manifest_sha=row[0] if row else None,version=versions.get('zone'),
                offline=a.offline,refresh=a.refresh)
            load_zones(db,zone)
            for month in a.months:
                url=source_url(month)
                row=db.execute('SELECT sha256 FROM source_partition WHERE month=?',(month,)).fetchone()
                f=archive.resolve(Path(url).name,url,validate_trip,
                    manifest_sha=row[0] if row else None,version=versions.get(month),
                    offline=a.offline,refresh=a.refresh)
                print(month,ingest(db,f,month,a.replace,batch_size=a.batch_size))
            result=audit(db);render(db,a.out,result)
    else:
        if not a.db.exists():p.error('Warehouse does not exist')
        with connect(a.db) as db:result=audit(db)
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
