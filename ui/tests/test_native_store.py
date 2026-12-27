"""Native library isolation, process ownership and offline recovery."""
from contextlib import closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import unittest
from unittest.mock import patch

from test_native import NativeProcess
from jobs_demo import bars, crash, CREDENTIAL, FakeAdapter, fixture_worker, wait_for
from ui.download_store import read_download
from ui.jobs import JobError, JobWorker
from ui.native_store import JOBS, library_slot, MARKER, open_library


class LibraryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.enterContext(patch.dict(os.environ, HOME=temp.name))

    def test_single_owner_and_unsafe_lock(self):
        with library_slot() as root:
            with self.assertRaises(BlockingIOError), library_slot():
                self.fail('Second owner')
        lock = root.parent / '.OpenMarketKit.lock'
        lock.unlink()
        lock.symlink_to(self.home / 'other')
        with self.assertRaises(OSError), library_slot():
            self.fail('Redirected lock')
        self.assertFalse((self.home / 'other').exists())

    def test_existing_database_must_match_before_recovery(self):
        with library_slot() as root:
            with open_library(root):
                pass
            database = root / JOBS
            marker = root / MARKER

            def snapshot():
                return {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}

            def reject_unchanged():
                before = snapshot()
                with self.assertRaisesRegex(JobError, 'INVALID_JOB_STORE'), open_library(root):
                    self.fail('Unexpected database accepted')
                self.assertEqual(snapshot(), before)

            with closing(sqlite3.connect(database)) as db, db:
                db.execute("INSERT INTO jobs(id, token_hash, descriptor, state) VALUES ('a','b',X'00','running')")
                db.execute('DROP TABLE pages')
            reject_unchanged()
            database.write_bytes(b'')
            reject_unchanged()
            marker.unlink()
            with closing(sqlite3.connect(database)) as db:
                db.execute('CREATE TABLE unrelated (value TEXT)')
            reject_unchanged()

    def test_adopt_legacy_worker_store_without_reinitializing(self):
        with library_slot() as root:
            root.mkdir(mode=0o700)
            # A1 used the standard worker directly, without a version marker.
            with JobWorker(root):
                pass
            database = root / JOBS
            before = database.read_bytes()
            self.assertFalse((root / MARKER).exists())
            with open_library(root) as worker:
                self.assertEqual(worker.pending(), [])
            self.assertEqual(database.read_bytes(), before)
            self.assertTrue((root / MARKER).exists())

    def test_version_missing_database_and_invalid_entries(self):
        with library_slot() as root:
            with open_library(root):
                self.assertEqual(stat.S_IMODE(root.stat().st_mode), 0o700)

            def reject():
                with self.assertRaises(ValueError), open_library(root):
                    self.fail('Unsafe or unsupported library')

            marker = root / MARKER
            content = marker.read_bytes()
            marker.write_bytes(b'future version')
            reject()
            marker.write_bytes(content)
            for path in (root / 'option-imports', root / 'downloads/v1/jobs/jobs.sqlite3-journal'):
                path.symlink_to(self.home)
                reject()
                path.unlink()
            link = root / 'alias'
            os.link(marker, link)
            reject()
            link.unlink()
            root.chmod(0o755)
            reject()
            root.chmod(0o700)
            (root / JOBS).unlink()
            reject()
            self.assertFalse((root / JOBS).exists())


class NativeRecoveryTests(NativeProcess, unittest.TestCase):
    def ready(self):
        child = self.start()
        url = child.stdout.readline().decode().strip().removeprefix('READY ')
        self.assertTrue(url.startswith('http://127.0.0.1:'))
        client = HTTPConnection('127.0.0.1', int(url.rsplit(':', 1)[1]), timeout=5)
        self.addCleanup(client.close)
        client.request('GET', '/api/v1/session/bootstrap')
        response = client.getresponse()
        cookie = response.getheader('Set-Cookie').split(';')[0]
        headers = {'Cookie': cookie, 'Origin': url, 'X-CSRF-Token': json.load(response)['csrf_token']}

        def request(method, path):
            client.request(method, '/api/v1/' + path, headers=headers)
            data = client.getresponse()
            self.assertEqual(data.status, 200)
            return json.load(data)

        return child, request

    def test_crash_restart_and_explicit_resume(self):
        first, request = self.ready()
        saved = request('POST', 'imports/example')['id']
        competitor = self.start()
        out, errors = competitor.communicate(timeout=10)
        self.assertEqual((competitor.returncode, out), (1, b''))
        self.assertNotIn(bytes(self.home), errors)
        first.kill()
        first.wait(timeout=5)
        self.assertEqual(crash(self.library), 23)
        second, request = self.ready()
        self.assertIn(saved, [item['id'] for item in request('POST', 'imports/list')])
        pending, = request('GET', 'jobs')['items']
        self.assertEqual((pending['state'], pending['completed_pages']), ('interrupted', 1))
        second.communicate(timeout=10)
        self.assertEqual(second.returncode, 0)
        adapter = FakeAdapter([bars(6)])
        with fixture_worker(self.library, adapter) as worker:
            job = pending['job_id']
            self.assertEqual(adapter.urls, [])
            worker.resume(job, CREDENTIAL)
            result = wait_for(worker, job, {'completed'})
            self.assertEqual(len(adapter.urls), 1)
            self.assertEqual(read_download(self.library, result['dataset_id'])['row_count'], 2)
