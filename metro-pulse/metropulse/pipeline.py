from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen, Request
import hashlib, json, re, sqlite3, tempfile
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pyarrow as pa

ROOT=Path(__file__).resolve().parents[1]
BASE='https://d37ci6vzurychx.cloudfront.net'
ZONE_URL=BASE+'/misc/taxi_zone_lookup.csv'
CONTRACT='green-v1'
COLUMNS=['lpep_pickup_datetime','lpep_dropoff_datetime','PULocationID','DOLocationID','trip_distance','total_amount']
MONTH_RE=re.compile(r'^[0-9]{4}-(0[1-9]|1[0-2])$')
@dataclass(frozen=True)
class Batch:
    month:str
    accepted:list
    rejected:list
    raw_rows:int

def valid_month(month:str)->str:
    if not MONTH_RE.fullmatch(month):raise ValueError('Month must be YYYY-MM')
    return month

def source_url(month:str)->str:
    return BASE+'/trip-data/green_tripdata_'+valid_month(month)+'.parquet'

def hash_file(path:Path)->str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def fetch(url:str,path:Path,refresh=False):
    if path.exists() and not refresh:return
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        temp=Path(tmp.name)
        try:
            with urlopen(Request(url,headers={'User-Agent':'MetroPulse research dataset fetch'}),timeout=90) as response:
                for chunk in iter(lambda:response.read(1024*1024),b''):tmp.write(chunk)
            tmp.flush()
            if temp.stat().st_size==0:raise ValueError('Empty source file')
        except BaseException:
            temp.unlink(missing_ok=True);raise
    temp.replace(path)

def connect(path:Path)->sqlite3.Connection:
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=30,isolation_level=None)
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript((ROOT/'sql/schema.sql').read_text())
    return db

def load_zones(db:sqlite3.Connection,path:Path):
    sha=hash_file(path)
    old=db.execute("SELECT sha256 FROM dimension_manifest WHERE name='taxi_zones'").fetchone()
    if old:
        if old[0]!=sha:raise ValueError('Zone lookup changed; rebuild warehouse with a separately reviewed dimension version')
        return
    df=pd.read_csv(path).fillna('Unknown')
    required=['LocationID','Borough','Zone','service_zone']
    if not set(required)<=set(df):raise ValueError('Zone schema mismatch')
    ids=pd.to_numeric(df.LocationID,errors='raise')
    if ids.duplicated().any() or (ids<=0).any() or (ids%1!=0).any():raise ValueError('Invalid zone dimension key')
    db.execute('BEGIN IMMEDIATE')
    try:
        db.executemany('INSERT INTO dim_zone VALUES(?,?,?,?)',[(int(r.LocationID),str(r.Borough),str(r.Zone),str(r.service_zone)) for r in df.itertuples()])
        db.execute("INSERT INTO dimension_manifest VALUES('taxi_zones',?)",(sha,))
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK');raise

def validate_schema(file:pq.ParquetFile):
    schema=file.schema_arrow
    missing=set(COLUMNS)-set(schema.names)
    if missing:raise ValueError(f'Schema missing required columns: {sorted(missing)}')
    for c in COLUMNS[:2]:
        typ=schema.field(c).type
        if not pa.types.is_timestamp(typ) or typ.tz is not None:raise ValueError(f'Expected NYC local naive timestamp: {c}')
    for c in COLUMNS[2:]:
        typ=schema.field(c).type
        if not (pa.types.is_integer(typ) or pa.types.is_floating(typ) or pa.types.is_decimal(typ)):
            raise ValueError(f'Expected numeric field: {c}')

def classify(df:pd.DataFrame,month:str,zone_ids:set[int],offset:int=0)->Batch:
    valid_month(month)
    p=pd.to_datetime(df.lpep_pickup_datetime,errors='coerce');d=pd.to_datetime(df.lpep_dropoff_datetime,errors='coerce')
    duration=(d-p).dt.total_seconds()
    dist=pd.to_numeric(df.trip_distance,errors='coerce')
    total=pd.to_numeric(df.total_amount,errors='coerce')
    reason=np.full(len(df),'',dtype=object)
    def mark(mask,label):
        reason[(reason=='')&np.asarray(mask,dtype=bool)]=label
    mark(p.isna()|d.isna(),'invalid_timestamp')
    mark(p.dt.strftime('%Y-%m').ne(month),'pickup_outside_partition')
    mark(~duration.between(60,14400),'duration_out_of_range')
    mark(~df.PULocationID.isin(zone_ids)|~df.DOLocationID.isin(zone_ids),'unknown_zone')
    mark(~dist.between(0.000001,200),'distance_out_of_range')
    mark(~total.between(0,1000),'total_out_of_range')
    cents=(total*100).round()
    mark((total*100-cents).abs()>0.00001,'non_cent_amount')
    accepted=[];rejected=[]
    for i in range(len(df)):
        if reason[i]:
            rejected.append((month,offset+i,str(reason[i])))
        else:
            accepted.append((month,offset+i,p.iloc[i].strftime('%Y-%m-%d %H:%M:%S'),d.iloc[i].strftime('%Y-%m-%d %H:%M:%S'),
               int(df.PULocationID.iloc[i]),int(df.DOLocationID.iloc[i]),int(round(duration.iloc[i])),float(dist.iloc[i]),int(cents.iloc[i])))
    return Batch(month,accepted,rejected,len(df))

def ingest(db:sqlite3.Connection,path:Path,month:str,replace=False,minimum_acceptance=.80)->str:
    valid_month(month)
    if not 0<=minimum_acceptance<=1:raise ValueError('Acceptance threshold must be in [0,1]')
    sha=hash_file(path)
    old=db.execute('SELECT sha256,contract_version FROM source_partition WHERE month=?',(month,)).fetchone()
    if old==(sha,CONTRACT):return 'unchanged'
    if old and not replace:raise ValueError(f'{month}: source or contract changed; require --replace after review')
    file=pq.ParquetFile(path);validate_schema(file)
    ids={row[0] for row in db.execute('SELECT zone_id FROM dim_zone')}
    if not ids:raise ValueError('Load zone dimension first')
    accepted=[];rejected=[];offset=0
    for raw in file.iter_batches(batch_size=20000,columns=COLUMNS):
        batch=classify(raw.to_pandas(),month,ids,offset)
        accepted.extend(batch.accepted);rejected.extend(batch.rejected);offset+=batch.raw_rows
    if sha!=hash_file(path):raise ValueError('Source changed while reading')
    if offset!=file.metadata.num_rows or offset!=len(accepted)+len(rejected) or offset==0:raise ValueError('Row reconciliation failed')
    if len(accepted)/offset<minimum_acceptance:raise ValueError(f'{month}: acceptance gate failed: {len(accepted)}/{offset}')
    db.execute('BEGIN IMMEDIATE')
    try:
        # Recheck manifest under write lock, then replace only this partition.
        if db.execute('SELECT sha256,contract_version FROM source_partition WHERE month=?',(month,)).fetchone()!=old:
            raise ValueError('Concurrent partition change; rerun')
        db.execute('DELETE FROM source_partition WHERE month=?',(month,))
        db.execute('INSERT INTO source_partition VALUES(?,?,?,?,?,?,?,?,?)',(month,sha,source_url(month),path.stat().st_size,offset,len(accepted),len(rejected),datetime.now(timezone.utc).isoformat(),CONTRACT))
        db.executemany('INSERT INTO fact_trip VALUES(?,?,?,?,?,?,?,?,?)',accepted)
        db.executemany('INSERT INTO rejected_trip VALUES(?,?,?)',rejected)
        counts=[db.execute(f'SELECT count(*) FROM {t} WHERE month=?',(month,)).fetchone()[0] for t in ('fact_trip','rejected_trip')]
        if counts!=[len(accepted),len(rejected)]:raise ValueError('Persisted partition counts mismatch')
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK');raise
    return 'replaced' if old else 'loaded'

def audit(db:sqlite3.Connection)->dict:
    counts=db.execute('SELECT coalesce(sum(raw_rows),0),coalesce(sum(accepted_rows),0),coalesce(sum(reject_rows),0),count(*) FROM source_partition').fetchone()
    facts=db.execute('SELECT count(*),coalesce(sum(total_cents),0) FROM fact_trip').fetchone()
    rejects=db.execute('SELECT count(*) FROM rejected_trip').fetchone()[0]
    marts=db.execute('SELECT coalesce(sum(trips),0),coalesce(sum(total_cents),0) FROM mart_daily').fetchone()
    zone=db.execute('SELECT coalesce(sum(trips),0),coalesce(sum(total_cents),0) FROM mart_zone_hour').fetchone()
    od=db.execute('SELECT coalesce(sum(trips),0) FROM mart_od').fetchone()[0]
    if counts[0]!=counts[1]+counts[2] or counts[1]!=facts[0] or counts[2]!=rejects or facts!=marts or facts!=zone or od!=facts[0]:
        raise ValueError('Warehouse reconciliation gate failed')
    # Reconcile each partition rather than allowing opposite errors to cancel.
    for month,raw_n,ok_n,bad_n in db.execute('SELECT month,raw_rows,accepted_rows,reject_rows FROM source_partition'):
        a=db.execute('SELECT count(*) FROM fact_trip WHERE month=?',(month,)).fetchone()[0]
        b=db.execute('SELECT count(*) FROM rejected_trip WHERE month=?',(month,)).fetchone()[0]
        bad_id=db.execute('SELECT row_id FROM (SELECT row_id FROM fact_trip WHERE month=? UNION ALL SELECT row_id FROM rejected_trip WHERE month=?) WHERE row_id<0 OR row_id>=? LIMIT 1',(month,month,raw_n)).fetchone()
        if (a,b)!=(ok_n,bad_n) or bad_id:raise ValueError('Partition reconciliation gate failed: '+month)
    if db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('Foreign key gate failed')
    if db.execute('SELECT count(*) FROM fact_trip f JOIN rejected_trip r ON f.month=r.month AND f.row_id=r.row_id').fetchone()[0]:
        raise ValueError('Fact/reject overlap')
    return dict(raw_rows=counts[0],accepted_rows=counts[1],rejected_rows=counts[2],partitions=counts[3],total_cents=facts[1],gate='PASS')
