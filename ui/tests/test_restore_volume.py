"""Restore only into a new private home from stopped synthetic backups."""
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from drift_data.option_import import reopen, save_examples
from test_download_store import result_fixture
from ui.download_store import DownloadError, publish_download, read_download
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
