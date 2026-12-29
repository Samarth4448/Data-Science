import json, sqlite3, tempfile, unittest
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq
from metropulse.pipeline import connect, load_zones, ingest, audit, hash_file
from metropulse.schema_contract import schema_evidence, compare_schemas
from test_pipeline import fixture

class SchemaContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.path=self.root/'db.sqlite'
        self.file=self.root/'data.parquet'
        self.zone=self.root/'zones.csv'
        self.zone.write_text('LocationID,Borough,Zone,service_zone\n1,Queens,A,Boro\n2,Brooklyn,B,Boro\n')
        self.base=pa.Table.from_pandas(fixture(),preserve_index=False)
        pq.write_table(self.base,self.file)
    def tearDown(self):self.tmp.cleanup()
    def evidence(self, table):return schema_evidence(table.schema)
    def test_additive_and_reordered(self):
        extra=self.base.append_column('vendor_note',pa.array(['x']*10))
        reordered=extra.select(list(reversed(extra.column_names)))
        a=compare_schemas(self.evidence(self.base),self.evidence(reordered))
        self.assertEqual(a['status'],'COMPATIBLE_DRIFT')
        self.assertEqual(a['added'],['vendor_note'])
        self.assertFalse(a['changed'])
    def test_required_type_drift(self):
        i=self.base.schema.get_field_index('PULocationID')
        candidate=self.base.set_column(i,'PULocationID',self.base.column(i).cast(pa.int32()))
        self.assertEqual(compare_schemas(self.evidence(self.base),self.evidence(candidate))['status'],'REVIEW')
    def test_missing_and_duplicate(self):
        missing=self.base.drop(['total_amount'])
        duplicate=self.base.append_column('total_amount',self.base['total_amount'])
        for candidate in [missing,duplicate]:
            self.assertEqual(compare_schemas(self.evidence(self.base),self.evidence(candidate))['status'],'BLOCK')
    def test_metadata_ignored(self):
        other=self.base.replace_schema_metadata({b'custom':b'value'})
        self.assertEqual(self.evidence(self.base)['fingerprint'],self.evidence(other)['fingerprint'])
    def test_migrate_legacy_and_backfill_no_rewrite(self):
        with connect(self.path) as db:
            load_zones(db,self.zone);ingest(db,self.file,'2024-01')
            prior=db.execute('SELECT * FROM source_partition').fetchall()
            rows=db.execute('SELECT * FROM fact_trip').fetchall()
            db.execute('DROP TABLE partition_schema');db.execute('DROP TABLE partition_integrity');db.execute('DROP TABLE dimension_integrity');db.execute('PRAGMA user_version=0');db.execute('PRAGMA application_id=0')
        db.close()
        with connect(self.path) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],2)
            load_zones(db,self.zone)
            self.assertEqual(audit(db)['schema_evidence_missing'],1)
            self.assertEqual(ingest(db,self.file,'2024-01'),'unchanged')
            self.assertEqual(audit(db)['schema_evidence_missing'],0)
            self.assertEqual(db.execute('SELECT * FROM source_partition').fetchall(),prior)
            self.assertEqual(db.execute('SELECT * FROM fact_trip').fetchall(),rows)
            self.assertEqual(db.execute('SELECT source_sha FROM partition_schema').fetchone()[0],hash_file(self.file))
        db.close()
    def test_metadata_rolls_back_with_failed_replace(self):
        with connect(self.path) as db:
            load_zones(db,self.zone);ingest(db,self.file,'2024-01')
            original=db.execute('SELECT * FROM partition_schema').fetchall()
            db.execute("CREATE TRIGGER fail_fact BEFORE INSERT ON fact_trip BEGIN SELECT RAISE(ABORT,'failure'); END")
            pq.write_table(self.base.append_column('vendor_note',pa.array(['x']*10)),self.file)
            with self.assertRaises(sqlite3.IntegrityError):ingest(db,self.file,'2024-01',replace=True)
            self.assertEqual(db.execute('SELECT * FROM partition_schema').fetchall(),original)
            self.assertEqual(audit(db)['schema_evidence_missing'],0)
        db.close()
    def test_metadata_tampering_detected(self):
        with connect(self.path) as db:
            load_zones(db,self.zone);ingest(db,self.file,'2024-01')
            db.execute("UPDATE partition_schema SET fingerprint=?",('0'*64,))
            with self.assertRaisesRegex(ValueError,'Schema evidence reconciliation'):audit(db)
        db.close()
    def test_future_version_fails_without_changes(self):
        db=sqlite3.connect(self.path);db.execute('PRAGMA user_version=999');db.close()
        with self.assertRaisesRegex(ValueError,'newer'):connect(self.path)
        db=sqlite3.connect(self.path);self.assertEqual(db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0],0);db.close()
