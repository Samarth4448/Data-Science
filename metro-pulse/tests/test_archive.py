import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from metropulse.archive import RawArchive
from metropulse.pipeline import hash_file

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.archive=RawArchive(self.root)
        self.name='green.parquet'
        self.url='https://example.invalid/green.parquet'
        self.legacy=self.root/self.name
        self.legacy.write_bytes(b'version A')
        self.validate=lambda p: None
    def tearDown(self):self.tmp.cleanup()
    def resolve(self,**kw):return self.archive.resolve(self.name,self.url,self.validate,**kw)
    def test_upgrade_and_replay_two_versions(self):
        a=self.resolve(offline=True)
        self.legacy.write_bytes(b'version B')
        with patch('metropulse.archive.fetch',side_effect=lambda url,p,refresh:p.write_bytes(b'version B')):
            b=self.resolve(refresh=True)
        self.assertNotEqual(a.name,b.name)
        self.assertEqual(self.resolve(offline=True,manifest_sha=a.name).read_bytes(),b'version A')
        self.assertEqual(self.resolve(offline=True,version=b.name).read_bytes(),b'version B')
        self.assertEqual(len(self.archive.versions(self.name)),2)
        with self.assertRaisesRegex(ValueError,'Multiple archived'):self.resolve(offline=True)
    def test_corrupt_archive_fails_closed(self):
        p=self.resolve(offline=True)
        p.write_bytes(b'corrupted')
        with self.assertRaisesRegex(ValueError,'checksum mismatch'):self.resolve(offline=True,manifest_sha=p.name)
    def test_failed_refresh_keeps_previous_bytes(self):
        a=self.resolve(offline=True)
        def reject(p):raise ValueError('bad schema')
        with patch('metropulse.archive.fetch',side_effect=lambda url,p,refresh:p.write_bytes(b'bad bytes')):
            with self.assertRaisesRegex(ValueError,'bad schema'):
                self.archive.resolve(self.name,self.url,reject,refresh=True)
        self.assertEqual(self.archive.versions(self.name),[a.name])
        self.assertEqual(a.read_bytes(),b'version A')
        self.assertFalse(list(a.parent.glob('.staging-*')))
    def test_partial_download_cleanup(self):
        a=self.resolve(offline=True)
        def fail(url,p,refresh):
            p.write_bytes(b'partial')
            raise OSError('network interruption')
        with patch('metropulse.archive.fetch',side_effect=fail):
            with self.assertRaisesRegex(OSError,'network interruption'):self.resolve(refresh=True)
        self.assertEqual(self.archive.versions(self.name),[a.name])
        self.assertFalse(list(a.parent.glob('.staging-*')))
    def test_missing_warehouse_pin_never_silently_uses_new_bytes(self):
        with self.assertRaisesRegex(FileNotFoundError,'Warehouse-pinned'):
            self.resolve(offline=True,manifest_sha='0'*64)
    def test_legacy_hash_migration(self):
        a=self.resolve(offline=True,manifest_sha=hash_file(self.legacy))
        self.assertEqual(a.name,hash_file(self.legacy))
        self.assertEqual(a.read_bytes(),self.legacy.read_bytes())
    def test_identical_refresh_deduplicates(self):
        a=self.resolve(offline=True)
        with patch('metropulse.archive.fetch',side_effect=lambda url,p,refresh:p.write_bytes(b'version A')):
            self.assertEqual(self.resolve(refresh=True),a)
        self.assertEqual(self.archive.versions(self.name),[a.name])
    def test_path_and_conflict_validation(self):
        with self.assertRaises(ValueError):self.archive.get('../outside','0'*64)
        with self.assertRaises(ValueError):self.archive.get(self.name,'../outside')
        with self.assertRaises(ValueError):self.resolve(offline=True,refresh=True)
