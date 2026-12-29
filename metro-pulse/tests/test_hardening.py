"""Regression tests from prepublication audit; no network or employer data."""
import json, sqlite3, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import pyarrow as pa
import pyarrow.parquet as pq
from metropulse.pipeline import connect,load_zones,ingest,audit
from metropulse.report import render
from metropulse.migrations import APP_ID
from test_pipeline import fixture

class HardeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.dbpath=self.root/'db.sqlite'; self.raw=self.root/'raw.parquet';self.zone=self.root/'zone.csv'
        self.zone.write_text('LocationID,Borough,Zone,service_zone\n1,Queens,A,Boro\n2,Brooklyn,B,Boro\n')
        self.db=connect(self.dbpath);load_zones(self.db,self.zone)
    def tearDown(self):
        self.db.close();self.tmp.cleanup()
    def write(self,df):pq.write_table(pa.Table.from_pandas(df,preserve_index=False),self.raw)
    def load(self):
        self.write(fixture());ingest(self.db,self.raw,'2024-01')
    def test_offsetting_money_corruption_detected(self):
        self.load()
        self.db.execute('UPDATE fact_trip SET total_cents=total_cents+100 WHERE row_id=0')
        self.db.execute('UPDATE fact_trip SET total_cents=total_cents-100 WHERE row_id=1')
        self.assertEqual(self.db.execute('SELECT sum(total_cents) FROM fact_trip').fetchone()[0],22340)
        with self.assertRaisesRegex(ValueError,'integrity digest mismatch'):audit(self.db)
    def test_reject_reason_mutation_detected(self):
        f=fixture();f.loc[0,'trip_distance']=-1
        self.write(f);ingest(self.db,self.raw,'2024-01')
        self.db.execute("UPDATE rejected_trip SET reason='invalid_timestamp'")
        with self.assertRaisesRegex(ValueError,'integrity digest mismatch'):audit(self.db)
    def test_zone_name_mutation_detected(self):
        self.load();self.db.execute("UPDATE dim_zone SET zone_name='changed' WHERE zone_id=1")
        with self.assertRaisesRegex(ValueError,'Dimension integrity digest mismatch'):audit(self.db)
        with self.assertRaisesRegex(ValueError,'Zone dimension content mismatch'):load_zones(self.db,self.zone)
    def test_legacy_corruption_not_blessed_by_backfill(self):
        self.load();self.db.execute('DELETE FROM partition_integrity')
        self.assertEqual(audit(self.db)['gate'],'INCOMPLETE')
        self.db.execute('UPDATE fact_trip SET total_cents=total_cents+1 WHERE row_id=0')
        with self.assertRaisesRegex(ValueError,'Legacy partition does not match source replay'):
            ingest(self.db,self.raw,'2024-01')
        self.assertEqual(self.db.execute('SELECT count(*) FROM partition_integrity').fetchone()[0],0)
    def test_v1_migration_and_exact_backfill(self):
        self.load()
        expected=self.db.execute('SELECT * FROM fact_trip').fetchall()
        self.db.execute('DROP TABLE partition_integrity');self.db.execute('DROP TABLE dimension_integrity')
        self.db.execute('PRAGMA user_version=1');self.db.execute('PRAGMA application_id=0');self.db.close()
        self.db=connect(self.dbpath)
        self.assertEqual(self.db.execute('PRAGMA user_version').fetchone()[0],2)
        self.assertEqual(self.db.execute('PRAGMA application_id').fetchone()[0],APP_ID)
        self.assertEqual(audit(self.db)['gate'],'INCOMPLETE')
        load_zones(self.db,self.zone);ingest(self.db,self.raw,'2024-01')
        self.assertEqual(audit(self.db)['gate'],'PASS')
        self.assertEqual(self.db.execute('SELECT * FROM fact_trip').fetchall(),expected)
    def test_unrelated_database_not_modified(self):
        other=self.root/'other.sqlite'
        with sqlite3.connect(other) as db:
            db.execute('CREATE TABLE customer(id INTEGER)')
        before=other.read_bytes()
        with self.assertRaisesRegex(ValueError,'Unrecognized'):connect(other)
        self.assertEqual(other.read_bytes(),before)
    def test_malformed_metadata_migration_rolls_back(self):
        self.db.execute('DROP TABLE partition_integrity')
        self.db.close()
        before=self.dbpath.read_bytes()
        with self.assertRaisesRegex(ValueError,'Unrecognized'):connect(self.dbpath)
        self.assertEqual(self.dbpath.read_bytes(),before)
        self.db=sqlite3.connect(self.dbpath)
    def test_trigger_that_alters_values_rejected(self):
        self.load()
        before=self.db.execute('SELECT * FROM partition_integrity').fetchall()
        self.db.execute("CREATE TRIGGER corrupt AFTER INSERT ON fact_trip WHEN NEW.row_id=0 BEGIN UPDATE fact_trip SET total_cents=total_cents+1 WHERE month=NEW.month AND row_id=NEW.row_id; END")
        self.write(fixture(11))
        with self.assertRaisesRegex(ValueError,'Persisted partition content mismatch'):ingest(self.db,self.raw,'2024-01',replace=True)
        self.assertEqual(self.db.execute('SELECT * FROM partition_integrity').fetchall(),before)
        self.assertEqual(audit(self.db)['accepted_rows'],10)
    def test_atomic_rollback_keeps_schema_and_integrity(self):
        self.load(); prior=self.db.execute('SELECT * FROM partition_integrity').fetchall()
        self.db.execute("CREATE TRIGGER fail AFTER INSERT ON partition_integrity BEGIN SELECT RAISE(ABORT,'seal failed'); END")
        self.write(fixture(11))
        with self.assertRaises(sqlite3.IntegrityError):ingest(self.db,self.raw,'2024-01',replace=True)
        self.assertEqual(self.db.execute('SELECT * FROM partition_integrity').fetchall(),prior)
        self.assertEqual(audit(self.db)['gate'],'PASS')
    def test_sealed_same_hash_requires_threshold(self):
        f=fixture();f.loc[0,'trip_distance']=-1;self.write(f);ingest(self.db,self.raw,'2024-01')
        with self.assertRaisesRegex(ValueError,'Acceptance gate failed'):ingest(self.db,self.raw,'2024-01',minimum_acceptance=.95)
    def test_csv_headers_replace_stale_rejects(self):
        f=fixture();f.loc[0,'trip_distance']=-1;self.write(f);ingest(self.db,self.raw,'2024-01')
        out=self.root/'out';render(self.db,out,audit(self.db))
        self.assertIn('distance_out_of_range',(out/'reject_reasons.csv').read_text())
        self.write(fixture());ingest(self.db,self.raw,'2024-01',replace=True)
        render(self.db,out,audit(self.db))
        self.assertEqual((out/'reject_reasons.csv').read_text().strip(),'month,reason,rows')
        self.assertIn('fact_sha',(out/'partition_integrity.csv').read_text())
    def test_duplicate_zone_columns_fail(self):
        self.zone.write_text('LocationID,Borough,Zone,service_zone,Zone\n1,Queens,A,Boro,B\n')
        with self.assertRaisesRegex(ValueError,'Duplicate zone columns'):load_zones(self.db,self.zone)
    def test_unverified_missing_schema_is_incomplete(self):
        self.load();self.db.execute('DELETE FROM partition_schema')
        self.assertEqual(audit(self.db)['gate'],'INCOMPLETE')
        ingest(self.db,self.raw,'2024-01')
        self.assertEqual(audit(self.db)['gate'],'PASS')
    def test_required_schema_drift_needs_explicit_review(self):
        self.load();prior=self.db.execute('SELECT * FROM partition_schema').fetchall()
        df=fixture(11);df['PULocationID']=df['PULocationID'].astype('int32');self.write(df)
        with self.assertRaisesRegex(ValueError,'explicit --allow-schema-review'):
            ingest(self.db,self.raw,'2024-01',replace=True)
        self.assertEqual(self.db.execute('SELECT * FROM partition_schema').fetchall(),prior)
        self.assertEqual(ingest(self.db,self.raw,'2024-01',replace=True,allow_schema_review=True),'replaced')
        self.assertEqual(audit(self.db)['accepted_rows'],11)
    def test_legacy_replacement_requires_prior_schema_backfill(self):
        self.load();self.db.execute('DELETE FROM partition_schema');self.write(fixture(11))
        with self.assertRaisesRegex(ValueError,'Backfill the committed source schema'):
            ingest(self.db,self.raw,'2024-01',replace=True)
    def test_report_render_failure_preserves_existing_files(self):
        self.load();out=self.root/'out';render(self.db,out,audit(self.db))
        previous={f.name:f.read_bytes() for f in out.iterdir()}
        with patch('metropulse.report._render',side_effect=RuntimeError('injected render error')):
            with self.assertRaisesRegex(RuntimeError,'injected'):render(self.db,out,audit(self.db))
        self.assertEqual({f.name:f.read_bytes() for f in out.iterdir()},previous)
    def test_invalid_month_year_and_bool_batch_rejected(self):
        self.write(fixture())
        with self.assertRaisesRegex(ValueError,'valid year'):ingest(self.db,self.raw,'0000-01')
        with self.assertRaisesRegex(ValueError,'Batch size'):ingest(self.db,self.raw,'2024-01',batch_size=True)
    def test_empty_warehouse_has_no_pass_claim(self):
        self.assertEqual(audit(self.db)['gate'],'INCOMPLETE')
