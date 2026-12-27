import json,sqlite3,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from metropulse.pipeline import connect,load_zones,ingest,audit,classify,source_url,hash_file
from metropulse.report import render

def fixture(n=10, bad=False):
    return pd.DataFrame(dict(lpep_pickup_datetime=pd.to_datetime(['2024-01-15 08:00:00']*n),
      lpep_dropoff_datetime=pd.to_datetime(['2024-01-15 08:20:00']*n),PULocationID=[1]*n,
      DOLocationID=[2]*n,trip_distance=[-2. if bad else 4.2]*n,total_amount=[22.34]*n))

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.zone=self.root/'zone.csv'
        self.zone.write_text('LocationID,Borough,Zone,service_zone\n1,Queens,A,Boro\n2,Brooklyn,B,Boro\n')
        self.db=connect(self.root/'warehouse.sqlite'); load_zones(self.db,self.zone)
        self.source=self.root/'green.parquet'
    def tearDown(self):
        self.db.close();self.tmp.cleanup()
    def write(self,df):pq.write_table(pa.Table.from_pandas(df,preserve_index=False),self.source)
    def test_contract_required_schema(self):
        self.write(fixture().drop(columns=['total_amount']))
        with self.assertRaisesRegex(ValueError,'missing required'):ingest(self.db,self.source,'2024-01')
        self.assertEqual(audit(self.db)['partitions'],0)
    def test_schema_wrong_numeric_type(self):
        f=fixture();f['trip_distance']='four'
        self.write(f)
        with self.assertRaisesRegex(ValueError,'Expected numeric'):ingest(self.db,self.source,'2024-01')
    def test_reject_precedence(self):
        f=fixture(5); f.loc[0,'lpep_pickup_datetime']=pd.NaT; f.loc[1,'lpep_pickup_datetime']=pd.Timestamp('2024-02-01')
        f.loc[2,'PULocationID']=999;f.loc[3,'trip_distance']=-1.; f.loc[4,'total_amount']=-3.
        b=classify(f,'2024-01',{1,2})
        self.assertEqual([x[2] for x in b.rejected],['invalid_timestamp','pickup_outside_partition','unknown_zone','distance_out_of_range','total_out_of_range'])
    def test_incremental_idempotence(self):
        self.write(fixture())
        self.assertEqual(ingest(self.db,self.source,'2024-01'),'loaded')
        snapshot=self.db.execute('SELECT * FROM source_partition').fetchall()
        self.assertEqual(ingest(self.db,self.source,'2024-01'),'unchanged')
        self.assertEqual(self.db.execute('SELECT * FROM source_partition').fetchall(),snapshot)
        self.assertEqual(audit(self.db)['accepted_rows'],10)
    def test_replacement_requires_review_and_is_atomic(self):
        self.write(fixture(8));ingest(self.db,self.source,'2024-01')
        old=self.db.execute('SELECT * FROM source_partition').fetchall()
        self.write(fixture(10,bad=True))
        with self.assertRaisesRegex(ValueError,'require --replace'):ingest(self.db,self.source,'2024-01')
        with self.assertRaisesRegex(ValueError,'acceptance gate'):ingest(self.db,self.source,'2024-01',replace=True)
        self.assertEqual(self.db.execute('SELECT * FROM source_partition').fetchall(),old)
        self.assertEqual(audit(self.db)['accepted_rows'],8)
        self.write(fixture(12));self.assertEqual(ingest(self.db,self.source,'2024-01',replace=True),'replaced')
        self.assertEqual(audit(self.db)['accepted_rows'],12)
    def test_partition_isolation(self):
        self.write(fixture(8));ingest(self.db,self.source,'2024-01')
        f=fixture(7);f.lpep_pickup_datetime+=pd.Timedelta(days=31);f.lpep_dropoff_datetime+=pd.Timedelta(days=31)
        self.write(f);ingest(self.db,self.source,'2024-02')
        self.write(fixture(9));ingest(self.db,self.source,'2024-01',replace=True)
        self.assertEqual(audit(self.db)['accepted_rows'],16)
        self.assertEqual(self.db.execute("SELECT accepted_rows FROM source_partition WHERE month='2024-02'").fetchone()[0],7)
    def test_zone_fingerprint_change(self):
        self.zone.write_text(self.zone.read_text()+'3,Bronx,C,Boro\n')
        with self.assertRaisesRegex(ValueError,'Zone lookup changed'):load_zones(self.db,self.zone)
    def test_integrity_reconciliation_catches_mutation(self):
        self.write(fixture());ingest(self.db,self.source,'2024-01')
        self.db.execute('DELETE FROM fact_trip WHERE row_id=0')
        with self.assertRaisesRegex(ValueError,'reconciliation'):audit(self.db)
    def test_decimal_cents_and_marts(self):
        self.write(fixture());ingest(self.db,self.source,'2024-01')
        r=audit(self.db);self.assertEqual(r['total_cents'],22340)
        self.assertEqual(r['gate'],'PASS')
        self.assertEqual(self.db.execute('SELECT sum(trips),sum(total_cents) FROM mart_zone_hour').fetchone(),(10,22340))
    def test_dashboard_contains_summary_without_raw_records(self):
        self.write(fixture());ingest(self.db,self.source,'2024-01')
        out=self.root/'report';render(self.db,out,audit(self.db))
        self.assertEqual(json.loads((out/'summary.json').read_text())['accepted_rows'],10)
        doc=(out/'dashboard.html').read_text()
        self.assertIn('MetroPulse',doc);self.assertNotIn('/*__DATA__*/',doc);self.assertNotIn('2024-01-15 08:00:00',doc)
    def test_multi_batch_offsets_and_rejects(self):
        f=fixture(13);f.loc[[1,4],'trip_distance']=-1.
        self.write(f)
        with patch('metropulse.pipeline.classify', wraps=classify) as classified:
            ingest(self.db,self.source,'2024-01',batch_size=3)
            self.assertEqual([len(c.args[0]) for c in classified.call_args_list],[3,3,3,3,1])
            self.assertEqual([c.args[3] for c in classified.call_args_list],[0,3,6,9,12])
        self.assertEqual(self.db.execute('SELECT row_id FROM rejected_trip ORDER BY row_id').fetchall(),[(1,),(4,)])
        self.assertEqual(audit(self.db)['accepted_rows'],11)
        self.assertEqual(self.db.execute("SELECT name FROM sqlite_temp_master WHERE name LIKE 'stage_%'").fetchall(),[])
    def test_replacement_rolls_back_on_final_insert_failure(self):
        self.write(fixture(8));ingest(self.db,self.source,'2024-01',batch_size=2)
        old=self.db.execute('SELECT * FROM source_partition').fetchall()
        facts=self.db.execute('SELECT * FROM fact_trip ORDER BY row_id').fetchall()
        self.db.execute("CREATE TRIGGER block_late_insert BEFORE INSERT ON fact_trip WHEN NEW.row_id=5 BEGIN SELECT RAISE(ABORT,'injected final write failure'); END")
        self.write(fixture(12))
        with self.assertRaisesRegex(sqlite3.IntegrityError,'injected final write failure'):
            ingest(self.db,self.source,'2024-01',replace=True,batch_size=3)
        self.assertEqual(self.db.execute('SELECT * FROM source_partition').fetchall(),old)
        self.assertEqual(self.db.execute('SELECT * FROM fact_trip ORDER BY row_id').fetchall(),facts)
        self.assertEqual(self.db.execute("SELECT name FROM sqlite_temp_master WHERE name LIKE 'stage_%'").fetchall(),[])
        self.assertEqual(audit(self.db)['accepted_rows'],8)
        self.db.execute('DROP TRIGGER block_late_insert')
        self.assertEqual(ingest(self.db,self.source,'2024-01',replace=True,batch_size=3),'replaced')
        self.assertEqual(audit(self.db)['accepted_rows'],12)
    def test_failed_middle_batch_leaves_no_stage_or_partition_change(self):
        self.write(fixture(8));ingest(self.db,self.source,'2024-01',batch_size=2)
        old=self.db.execute('SELECT * FROM source_partition').fetchall()
        self.write(fixture(12))
        def fail_middle(df,month,ids,offset):
            if offset==6:raise RuntimeError('injected classification failure')
            return classify(df,month,ids,offset)
        with patch('metropulse.pipeline.classify',side_effect=fail_middle):
            with self.assertRaisesRegex(RuntimeError,'classification failure'):
                ingest(self.db,self.source,'2024-01',replace=True,batch_size=3)
        self.assertEqual(self.db.execute('SELECT * FROM source_partition').fetchall(),old)
        self.assertEqual(self.db.execute("SELECT name FROM sqlite_temp_master WHERE name LIKE 'stage_%'").fetchall(),[])
        self.assertEqual(audit(self.db)['accepted_rows'],8)
    def test_invalid_batch_size(self):
        self.write(fixture())
        with self.assertRaisesRegex(ValueError,'Batch size'):ingest(self.db,self.source,'2024-01',batch_size=0)
    def test_disk_backed_staging_enabled(self):
        self.assertEqual(self.db.execute('PRAGMA temp_store').fetchone(),(1,))
    def test_month_path_validation(self):
        with self.assertRaises(ValueError):source_url('../secret')
