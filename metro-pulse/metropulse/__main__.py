from pathlib import Path
import argparse,json
from .pipeline import connect,fetch,load_zones,ingest,audit,source_url,ZONE_URL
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
    a=p.parse_args()
    if a.command=='run':
        zone=a.raw/'taxi_zone_lookup.csv'
        if not a.offline:fetch(ZONE_URL,zone,a.refresh)
        with connect(a.db) as db:
            load_zones(db,zone)
            for month in a.months:
                url=source_url(month);f=a.raw/Path(url).name
                if not a.offline:fetch(url,f,a.refresh)
                print(month,ingest(db,f,month,a.replace,batch_size=a.batch_size))
            result=audit(db);render(db,a.out,result)
    else:
        if not a.db.exists():p.error('Warehouse does not exist')
        with connect(a.db) as db:result=audit(db)
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
