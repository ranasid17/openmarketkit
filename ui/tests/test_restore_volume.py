"""Restore only into a new private home from stopped synthetic backups."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from drift_data.option_import import reopen, save_examples
from jobs_demo import CREDENTIAL, REQUEST, bars, fixture_worker, wait_for
from test_download_store import result_fixture
from test_provider_adapter import FakeAdapter, reference
from ui import library
from ui.download_store import DownloadError, publish_download, read_download, verify_download
from ui.jobs import JobWorker
from ui.native_store import JOBS, library_path, library_slot, open_library
from ui.restore_volume import _inventory, restore


class RestoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='OMK restore 私 ')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        self.backup = self.home / 'backup'
        self.backup.mkdir(mode=0o700)
        with JobWorker(self.backup):
            self.saved = save_examples(self.backup)
        self.root = library_path()

    def test_preview_activate_and_refuse_second_restore(self):
        key, _ = publish_download(self.backup, result_fixture())
        before = _inventory(self.backup)
        preview = restore(self.backup)
        self.assertFalse(self.root.exists())
        self.assertEqual(preview['fingerprint'], before)
        self.assertEqual((preview['imports'], preview['datasets']), (3, 1))
        result = restore(self.backup, activate=before)
        self.assertEqual(result, dict(preview, activated=True))
        with library_slot() as root, open_library(root) as jobs:
            self.assertEqual(jobs.pending(), [])
            self.assertEqual(reopen(root, self.saved)[1]['prices'], 5)
            self.assertEqual(read_download(root, key)['row_count'], 5)
        with self.assertRaises(FileExistsError):
            restore(self.backup, activate=before)
        self.assertEqual(_inventory(self.backup), before)

    def test_corrupt_job_database_or_parquet_never_activates(self):
        key, _ = publish_download(self.backup, result_fixture())
        (self.backup / 'downloads/v1/datasets' / key / 'bars.parquet').write_bytes(b'broken')
        with self.assertRaises(DownloadError):
            restore(self.backup, activate=_inventory(self.backup))
        (self.backup / JOBS).write_bytes(b'broken')
        with self.assertRaises(sqlite3.DatabaseError):
            restore(self.backup, activate=_inventory(self.backup))
        self.assertFalse(self.root.exists())

    def completed_job(self):
        with fixture_worker(self.backup, FakeAdapter([reference(), bars(2)])) as worker:
            job = worker.submit(REQUEST, 'fixture-restore-coverage', CREDENTIAL)
            status = wait_for(worker, job, {'completed'})
        self.assertEqual(restore(self.backup)['datasets'], 1)
        return status['dataset_id']

    def assert_rejected(self):
        before = _inventory(self.backup)
        for activate in (None, before):
            with self.assertRaises((ValueError, sqlite3.DatabaseError)):
                restore(self.backup, activate=activate)
            self.assertFalse(self.root.exists())
            self.assertEqual(_inventory(self.backup), before)

    def test_removed_download_stays_hidden_after_activation(self):
        key = self.completed_job()
        library.remove(self.backup, key)
        preview = restore(self.backup)
        self.assertEqual(preview['datasets'], 0)
        restore(self.backup, activate=preview['fingerprint'])
        self.assertEqual(library.catalog(self.root)['items'], [])
        with self.assertRaises(library.DatasetNotFound):
            library.dataset(self.root, key)
        retained = verify_download(self.root / 'downloads/v1/datasets' / key)
        self.assertEqual(retained['dataset_id'], key)

    def test_removed_download_still_requires_verified_evidence(self):
        key = self.completed_job()
        library.remove(self.backup, key)
        files = self.backup / 'downloads/v1/datasets' / key
        manifest = files / 'manifest.json'
        original = manifest.read_bytes()
        manifest.write_text(json.dumps(dict(json.loads(original), dataset_id='0' * 64)))
        self.assert_rejected()
        manifest.write_bytes(original)
        (files / 'bars.parquet').unlink()
        self.assert_rejected()

    def test_removed_download_still_requires_matching_job_coverage(self):
        key = self.completed_job()
        library.remove(self.backup, key)
        with closing(sqlite3.connect(self.backup / JOBS)) as db, db:
            db.execute("UPDATE jobs SET coverage='{}'")
        self.assert_rejected()

    def test_completed_job_coverage_must_match_verified_dataset(self):
        self.completed_job()
        for value in ('{', '{}'):
            with closing(sqlite3.connect(self.backup / JOBS)) as db, db:
                db.execute('UPDATE jobs SET coverage=?', (value,))
            self.assert_rejected()

    def test_missing_job_coverage_column_blocks_activation(self):
        self.completed_job()
        with closing(sqlite3.connect(self.backup / JOBS)) as db, db:
            db.execute('ALTER TABLE jobs DROP COLUMN coverage')
        self.assert_rejected()

    def test_interrupted_first_publish_without_catalog_can_retry(self):
        result = result_fixture()
        with patch('ui.download_store.os.rename', side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):
                publish_download(self.backup, result)
        preview = restore(self.backup)
        self.assertEqual(preview['datasets'], 0)
        restore(self.backup, activate=preview['fingerprint'])
        with library_slot() as root, open_library(root):
            key, _ = publish_download(root, result)
            self.assertEqual(read_download(root, key)['row_count'], 5)

    def test_missing_catalog_with_download_files_blocks_activation(self):
        publish_download(self.backup, result_fixture())
        (self.backup / 'downloads/v1/catalog.sqlite3').unlink()
        self.assert_rejected()

    def test_completed_job_alone_requires_a_catalog(self):
        self.completed_job()
        downloads = self.backup / 'downloads/v1'
        (downloads / 'catalog.sqlite3').unlink()
        for name in ('datasets', 'attempts'):
            (downloads / name).rename(self.home / name)
        self.assert_rejected()

    def test_changed_backup_and_interrupted_activation(self):
        preview = restore(self.backup)
        (self.backup / 'extra').write_bytes(b'data')
        with self.assertRaises(ValueError):
            restore(self.backup, activate=preview['fingerprint'])
        before = _inventory(self.backup)
        with patch.object(Path, 'rename', side_effect=OSError('interrupted')), self.assertRaises(OSError):
            restore(self.backup, activate=before)
        self.assertFalse(self.root.exists())
        self.assertEqual(list(self.root.parent.glob('.omk-restore-*')), [])
        self.assertEqual(_inventory(self.backup), before)

    def test_refuse_redirects_and_public_backup(self):
        link = self.home / 'link'
        link.symlink_to(self.backup)
        with self.assertRaises(ValueError):
            restore(link)
        self.backup.chmod(0o755)
        with self.assertRaises(ValueError):
            restore(self.backup)
        self.backup.chmod(0o700)
        (self.backup / 'redirect').symlink_to(self.home)
        with self.assertRaises(ValueError):
            restore(self.backup)
        self.assertFalse(self.root.exists())
