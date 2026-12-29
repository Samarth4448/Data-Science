from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen, Request
import csv, hashlib, json, re, sqlite3, tempfile
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from .schema_contract import COLUMNS, schema_evidence, compare_schemas
from .migrations import migrate
from .integrity import digest_rows, partition_digests

ROOT=Path(__file__).resolve().parents[1]
BASE='https://d37ci6vzurychx.cloudfront.net'
ZONE_URL=BASE+'/misc/taxi_zone_lookup.csv'
CONTRACT='green-v1'
MONTH_RE=re.compile(r'^[0-9]{4}-(0[1-9]|1[0-2])$')
@dataclass(frozen=True)
class Batch:
    month:str
    accepted:list
    rejected:list
    raw_rows:int

def valid_month(month:str)->str:
    if not MONTH_RE.fullmatch(month) or month.startswith('0000'):raise ValueError('Month must be YYYY-MM with a valid year')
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
    # Disk-backed temporary staging limits Python memory to one Arrow batch.
    db.execute('PRAGMA temp_store=FILE')
    try:
        migrate(db)
        return db
    except BaseException:
        db.close()
        raise

def load_zones(db:sqlite3.Connection,path:Path):
    sha=hash_file(path)
    with path.open(encoding='utf-8-sig',newline='') as handle:
        header=next(csv.reader(handle),[])
    if len(header)!=len(set(header)):raise ValueError('Duplicate zone columns')
    df=pd.read_csv(path).fillna('Unknown')
    required=['LocationID','Borough','Zone','service_zone']
    if not set(required)<=set(df):raise ValueError('Zone schema mismatch')
    ids=pd.to_numeric(df.LocationID,errors='raise')
    if df.empty or ids.duplicated().any() or (~np.isfinite(ids)).any() or (ids<=0).any() or (ids%1!=0).any():
        raise ValueError('Invalid or empty zone dimension key')
    expected=sorted((int(r.LocationID),str(r.Borough),str(r.Zone),str(r.service_zone)) for r in df.itertuples())
    digest=digest_rows(expected)[1]
    db.execute('BEGIN IMMEDIATE')
    try:
        if hash_file(path)!=sha:raise ValueError('Zone source changed while reading')
        old=db.execute("SELECT sha256 FROM dimension_manifest WHERE name='taxi_zones'").fetchone()
        if old:
            if old[0]!=sha:raise ValueError('Zone lookup changed; rebuild warehouse with a separately reviewed dimension version')
            if digest_rows(db.execute('SELECT * FROM dim_zone ORDER BY zone_id'))!=(len(expected),digest):
                raise ValueError('Zone dimension content mismatch')
        else:
            if db.execute('SELECT 1 FROM dim_zone LIMIT 1').fetchone():raise ValueError('Unmanifested zone dimension')
            db.executemany('INSERT INTO dim_zone VALUES(?,?,?,?)',expected)
            db.execute("INSERT INTO dimension_manifest VALUES('taxi_zones',?)",(sha,))
        if digest_rows(db.execute('SELECT * FROM dim_zone ORDER BY zone_id'))!=(len(expected),digest):raise ValueError('Zone dimension content mismatch')
        stored=db.execute("SELECT source_sha,rows_sha FROM dimension_integrity WHERE name='taxi_zones'").fetchone()
        if not stored:db.execute("INSERT INTO dimension_integrity VALUES('taxi_zones',?,?)",(sha,digest))
        elif stored!=(sha,digest):raise ValueError('Zone evidence mismatch')
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK');raise

def validate_schema(file:pq.ParquetFile):
    evidence=schema_evidence(file.schema_arrow)
    if not evidence['compatible']:
        raise ValueError('; '.join(evidence['errors']))
    return evidence


def store_schema(db, month, sha, evidence):
    db.execute('INSERT INTO partition_schema VALUES(?,?,?,?)',
               (month,sha,evidence['fingerprint'],json.dumps(evidence,sort_keys=True)))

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

def ingest(db:sqlite3.Connection,path:Path,month:str,replace=False,
           minimum_acceptance=.80,batch_size=20000,allow_schema_review=False)->str:
    """Stage one bounded Arrow batch at a time; publish only after every gate."""
    valid_month(month)
    if not 0<=minimum_acceptance<=1:raise ValueError('Acceptance threshold must be in [0,1]')
    if type(batch_size) is not int or not 1<=batch_size<=200000:
        raise ValueError('Batch size must be an integer in [1,200000]')
    sha=hash_file(path)
    source_bytes=path.stat().st_size
    old=db.execute('SELECT sha256,contract_version FROM source_partition WHERE month=?',(month,)).fetchone()
    same=old==(sha,CONTRACT)
    if old and not same and not replace:raise ValueError(f'{month}: source or contract changed; require --replace after review')
    file=pq.ParquetFile(path);evidence=validate_schema(file)
    if old and not same:
        prior=db.execute('SELECT source_sha,evidence_json FROM partition_schema WHERE month=?',(month,)).fetchone()
        if not prior or prior[0]!=old[0]:raise ValueError('Backfill the committed source schema before replacing this legacy partition')
        drift=compare_schemas(json.loads(prior[1]),evidence)
        if drift['status']=='BLOCK':raise ValueError('Incompatible schema replacement')
        if drift['status']=='REVIEW' and not allow_schema_review:
            raise ValueError('Required schema drift; explicit --allow-schema-review needed after review')
    # A previously sealed partition can be checked without classifying it again.
    # Older unsealed partitions must replay the original source before sealing.
    if same:
        db.execute('BEGIN IMMEDIATE')
        try:
            if db.execute('SELECT sha256,contract_version FROM source_partition WHERE month=?',(month,)).fetchone()!=old:
                raise ValueError('Concurrent partition change; rerun')
            stored=db.execute('SELECT source_sha,fingerprint,evidence_json FROM partition_schema WHERE month=?',(month,)).fetchone()
            integrity=db.execute('SELECT source_sha,fact_sha,reject_sha FROM partition_integrity WHERE month=?',(month,)).fetchone()
            if hash_file(path)!=sha:raise ValueError('Source changed while inspecting schema')
            if stored and (stored[:2]!=(sha,evidence['fingerprint']) or json.loads(stored[2])!=evidence):
                raise ValueError('Schema evidence mismatch')
            if integrity:
                f,r=partition_digests(db,month)
                if integrity!=(sha,f[1],r[1]):raise ValueError('Partition integrity digest mismatch')
                counts=db.execute('SELECT raw_rows,accepted_rows,reject_rows,source_bytes FROM source_partition WHERE month=?',(month,)).fetchone()
                if counts!=(f[0]+r[0],f[0],r[0],source_bytes):raise ValueError('Partition reconciliation gate failed')
                if f[0]/counts[0]<minimum_acceptance:raise ValueError('Acceptance gate failed for sealed source')
                if not stored:store_schema(db,month,sha,evidence)
                db.execute('COMMIT')
                return 'unchanged'
            db.execute('COMMIT')
        except BaseException:
            db.execute('ROLLBACK');raise
    dimension_state=digest_rows(db.execute('SELECT * FROM dim_zone ORDER BY zone_id'))
    ids={row[0] for row in db.execute('SELECT zone_id FROM dim_zone')}
    if not ids:raise ValueError('Load zone dimension first')
    # Temporary tables live on the connection, not the authoritative warehouse.
    # The stage transaction writes only TEMP tables; the final transaction alone
    # obtains the main database's write lock. Cleanup runs on every exit.
    db.execute('CREATE TEMP TABLE stage_accept (month TEXT NOT NULL,row_id INTEGER PRIMARY KEY,pickup_at TEXT,dropoff_at TEXT,pu_zone INTEGER,do_zone INTEGER,duration_sec INTEGER,distance_mi REAL,total_cents INTEGER)')
    try:
        db.execute('CREATE TEMP TABLE stage_reject (month TEXT NOT NULL,row_id INTEGER PRIMARY KEY,reason TEXT)')
        offset=ok_n=bad_n=0
        db.execute('BEGIN')
        try:
            for raw in file.iter_batches(batch_size=batch_size,columns=list(COLUMNS)):
                batch=classify(raw.to_pandas(),month,ids,offset)
                db.executemany('INSERT INTO stage_accept VALUES(?,?,?,?,?,?,?,?,?)',batch.accepted)
                db.executemany('INSERT INTO stage_reject VALUES(?,?,?)',batch.rejected)
                offset+=batch.raw_rows;ok_n+=len(batch.accepted);bad_n+=len(batch.rejected)
            if sha!=hash_file(path):raise ValueError('Source changed while reading')
            if offset!=file.metadata.num_rows or offset!=ok_n+bad_n or offset==0:raise ValueError('Row reconciliation failed')
            staged=[db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('stage_accept','stage_reject')]
            if staged!=[ok_n,bad_n]:raise ValueError('Staged row counts mismatch')
            if db.execute('SELECT 1 FROM stage_accept a JOIN stage_reject r USING(row_id) LIMIT 1').fetchone():
                raise ValueError('Staged fact/reject overlap')
            if db.execute('SELECT 1 FROM (SELECT row_id FROM stage_accept UNION ALL SELECT row_id FROM stage_reject) WHERE row_id<0 OR row_id>=? LIMIT 1',(offset,)).fetchone():
                raise ValueError('Staged row identity out of range')
            if ok_n/offset<minimum_acceptance:raise ValueError(f'{month}: acceptance gate failed: {ok_n}/{offset}')
            expected=partition_digests(db,month,staged=True)
            db.execute('COMMIT')
        except BaseException:
            db.execute('ROLLBACK');raise
        # Recheck manifest under write lock; failed inserts restore prior partition.
        db.execute('BEGIN IMMEDIATE')
        try:
            if db.execute('SELECT sha256,contract_version FROM source_partition WHERE month=?',(month,)).fetchone()!=old:
                raise ValueError('Concurrent partition change; rerun')
            if old and not same and db.execute('SELECT source_sha,evidence_json FROM partition_schema WHERE month=?',(month,)).fetchone()!=prior:
                raise ValueError('Concurrent schema evidence change; rerun')
            if hash_file(path)!=sha or path.stat().st_size!=source_bytes:raise ValueError('Source changed before publication')
            if digest_rows(db.execute('SELECT * FROM dim_zone ORDER BY zone_id'))!=dimension_state:raise ValueError('Zone dimension changed during staging')
            if same:
                # Seal legacy data only after independently replaying its pinned bytes.
                count=db.execute('SELECT raw_rows,accepted_rows,reject_rows,source_bytes FROM source_partition WHERE month=?',(month,)).fetchone()
                if count!=(offset,ok_n,bad_n,source_bytes) or partition_digests(db,month)!=expected:
                    raise ValueError('Legacy partition does not match source replay')
                stored=db.execute('SELECT source_sha,fingerprint,evidence_json FROM partition_schema WHERE month=?',(month,)).fetchone()
                if not stored:store_schema(db,month,sha,evidence)
                elif stored[:2]!=(sha,evidence['fingerprint']) or json.loads(stored[2])!=evidence:
                    raise ValueError('Schema evidence mismatch')
                old_integrity=db.execute('SELECT source_sha,fact_sha,reject_sha FROM partition_integrity WHERE month=?',(month,)).fetchone()
                expected_seal=(sha,expected[0][1],expected[1][1])
                if not old_integrity:
                    db.execute('INSERT INTO partition_integrity VALUES(?,?,?,?)',(month,*expected_seal))
                elif old_integrity!=expected_seal:raise ValueError('Partition integrity digest mismatch')
            else:
                db.execute('DELETE FROM source_partition WHERE month=?',(month,))
                db.execute('INSERT INTO source_partition VALUES(?,?,?,?,?,?,?,?,?)',(month,sha,source_url(month),source_bytes,offset,ok_n,bad_n,datetime.now(timezone.utc).isoformat(),CONTRACT))
                store_schema(db,month,sha,evidence)
                db.execute('INSERT INTO fact_trip SELECT * FROM stage_accept')
                db.execute('INSERT INTO rejected_trip SELECT * FROM stage_reject')
                if partition_digests(db,month)!=expected:
                    raise ValueError('Persisted partition content mismatch')
                db.execute('INSERT INTO partition_integrity VALUES(?,?,?,?)',(month,sha,expected[0][1],expected[1][1]))
            db.execute('COMMIT')
        except BaseException:
            db.execute('ROLLBACK');raise
        return 'unchanged' if same else 'replaced' if old else 'loaded'
    finally:
        db.execute('DROP TABLE IF EXISTS temp.stage_reject')
        db.execute('DROP TABLE IF EXISTS temp.stage_accept')

def audit(db:sqlite3.Connection)->dict:
    # All counts, views and seals must describe the same committed snapshot.
    if db.in_transaction:return _audit(db)
    db.execute('BEGIN')
    try:
        result=_audit(db)
        db.execute('COMMIT')
        return result
    except BaseException:
        db.execute('ROLLBACK');raise

def _audit(db:sqlite3.Connection)->dict:
    if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('SQLite quick_check failed')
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
    metadata_missing=db.execute('SELECT count(*) FROM source_partition s LEFT JOIN partition_schema p USING(month) WHERE p.month IS NULL').fetchone()[0]
    for month,sha,fingerprint,encoded,expected_sha in db.execute('SELECT p.month,p.source_sha,p.fingerprint,p.evidence_json,s.sha256 FROM partition_schema p JOIN source_partition s USING(month)'):
        e=json.loads(encoded)
        calculated=hashlib.sha256(json.dumps(e['fields'],separators=(',',':'),sort_keys=True).encode()).hexdigest()
        if sha!=expected_sha or fingerprint!=e['fingerprint'] or fingerprint!=calculated or e.get('compatible') is not True or e.get('errors')!=[] or e.get('extra_fields')!=sorted({f['name'] for f in e['fields']}-set(COLUMNS)):
            raise ValueError('Schema evidence reconciliation failed: '+month)
    integrity_missing=db.execute('SELECT count(*) FROM source_partition s LEFT JOIN partition_integrity p USING(month) WHERE p.month IS NULL').fetchone()[0]
    for month,source_sha,fact_sha,reject_sha,manifest_sha in db.execute('SELECT p.*,s.sha256 FROM partition_integrity p JOIN source_partition s USING(month)'):
        actual=partition_digests(db,month)
        if source_sha!=manifest_sha or (fact_sha,reject_sha)!=(actual[0][1],actual[1][1]):
            raise ValueError('Partition integrity digest mismatch: '+month)
    dim_missing=db.execute('SELECT count(*) FROM dimension_manifest m LEFT JOIN dimension_integrity d USING(name) WHERE d.name IS NULL').fetchone()[0]
    if db.execute("SELECT 1 FROM dim_zone LIMIT 1").fetchone() and not db.execute("SELECT 1 FROM dimension_manifest WHERE name='taxi_zones'").fetchone():
        raise ValueError('Unmanifested zone dimension')
    for name,sha,rows_sha,manifest_sha in db.execute('SELECT d.*,m.sha256 FROM dimension_integrity d JOIN dimension_manifest m USING(name)'):
        if name!='taxi_zones' or sha!=manifest_sha or rows_sha!=digest_rows(db.execute('SELECT * FROM dim_zone ORDER BY zone_id'))[1]:
            raise ValueError('Dimension integrity digest mismatch')
    return dict(schema_evidence_missing=metadata_missing,partition_integrity_missing=integrity_missing,dimension_integrity_missing=dim_missing,
                raw_rows=counts[0],accepted_rows=counts[1],rejected_rows=counts[2],partitions=counts[3],total_cents=facts[1],
                gate='INCOMPLETE' if metadata_missing or integrity_missing or dim_missing or counts[3]==0 else 'PASS')
