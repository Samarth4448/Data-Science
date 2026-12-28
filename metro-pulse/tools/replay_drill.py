"""Run isolated synthetic version upgrade/recovery through the actual CLI."""
from pathlib import Path
import tempfile
import subprocess
import sys
import sqlite3
import json
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from metropulse.archive import RawArchive
from metropulse.pipeline import validate_schema, hash_file

def main():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);raw=root/'raw';raw.mkdir()
        (raw/'taxi_zone_lookup.csv').write_text('LocationID,Borough,Zone,service_zone\n1,Queens,A,Boro\n2,Brooklyn,B,Boro\n')
        name='green_tripdata_2024-01.parquet'
        db=root/'drill.sqlite';out=root/'reports'
        def create(n, bad=False):
            f=pd.DataFrame({'lpep_pickup_datetime':pd.to_datetime(['2024-01-15 08:00:00']*n),
                'lpep_dropoff_datetime':pd.to_datetime(['2024-01-15 08:20:00']*n),
                'PULocationID':[1]*n,'DOLocationID':[2]*n,'trip_distance':[-1. if bad else 4.2]*n,
                'total_amount':[22.34]*n})
            pq.write_table(pa.Table.from_pandas(f,preserve_index=False),raw/name)
        def cli(*args, expected=0):
            p=subprocess.run([sys.executable,'-m','metropulse','run','--offline','--months','2024-01','--raw',str(raw),'--db',str(db),'--out',str(out),*args],capture_output=True,text=True)
            if expected==0 and p.returncode:raise RuntimeError(p.stderr)
            if expected!=0 and p.returncode==0:raise AssertionError('Expected failure')
            return p
        def snapshot():
            with sqlite3.connect(db) as conn:
                source=conn.execute('SELECT sha256,raw_rows,accepted_rows,reject_rows FROM source_partition').fetchone()
                facts=conn.execute('SELECT count(*),sum(total_cents) FROM fact_trip').fetchone()
            return {'hash':source[0],'raw':source[1],'accepted':source[2],'rejected':source[3],'total_cents':facts[1]}
        archive=RawArchive(raw);validate=lambda p:validate_schema(pq.ParquetFile(p))
        create(10);cli();a=snapshot()
        create(12);b_path=archive.import_local(name,validate)
        cli('--source-version',f'2024-01={b_path.name}',expected=1)
        assert snapshot()==a
        cli('--source-version',f'2024-01={b_path.name}','--replace');b=snapshot()
        assert b['accepted']==12 and b['hash']==b_path.name
        create(13,True);bad_path=archive.import_local(name,validate)
        failed=cli('--source-version',f'2024-01={bad_path.name}','--replace',expected=1)
        assert 'acceptance gate failed' in failed.stderr and snapshot()==b
        cli('--source-version',f"2024-01={a['hash']}",'--replace');replay=snapshot()
        assert replay==a
        cli();assert snapshot()==a
        assert len(archive.versions(name))==3
        assert hash_file(archive.get(name,a['hash']))==a['hash']
        print(json.dumps({'data':'synthetic isolated replay drill','original':a,'revised':b,
            'failed_candidate_hash':bad_path.name,'failed_candidate_rows':13,
            'state_after_failed_replacement':b,'restored':replay,'retained_versions':3,
            'unreviewed_change_rejected':True,'bad_replacement_rejected':True,
            'exact_manifest_and_totals_restored':True,'final_rerun_idempotent':True},indent=2))
if __name__=='__main__':main()
