"""Verify a stopped Drift volume copy offline, then optionally activate it."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

from drift_data.option_import import catalog, reopen
from drift_data.provider.dispatch import read_dispatch
from drift_data.storage.store import Store, canonical, digest, _sync_dir
from ui.download_store import read_download, verify_download
from ui.jobs import TRANSITIONS
from ui.library import identifier
from ui.native_store import JOBS, MARKER, _owned, check_tree, library_path, library_slot, open_library
from ui.options import describe


def _raise(error):
    raise error


def _inventory(source, target=None):
    """Hash every file, optionally copying it into a new private directory."""
    records = {}
    for parent, folders, files, fd in os.fwalk(source, onerror=_raise):
        relative = Path(parent).relative_to(source)
        for name in folders:
            _owned(os.stat(name, dir_fd=fd, follow_symlinks=False), folder=True)
            records[str(relative / name)] = None
            if target:
                (target / relative / name).mkdir(mode=0o700)
        for name in files:
            _owned(os.stat(name, dir_fd=fd, follow_symlinks=False))
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            with os.fdopen(os.open(name, flags, dir_fd=fd), 'rb') as handle:
                info = os.fstat(handle.fileno())
                _owned(info)
                checksum = hashlib.sha256()
                if target:
                    path = target / relative / name
                    with path.open('xb') as output:
                        os.fchmod(output.fileno(), 0o600)
                        for block in iter(lambda: handle.read(1024 * 1024), b''):
                            checksum.update(block)
                            output.write(block)
                        output.flush()
                        os.fsync(output.fileno())
                    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
                else:
                    checksum = hashlib.file_digest(handle, 'sha256')
                records[str(relative / name)] = checksum.hexdigest()
    return hashlib.sha256(canonical(records)).hexdigest()


def _check_database(path, tables):
    with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        schema = set(db.execute("SELECT type, name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"))
        if ({name for kind, name in schema if kind == 'table'} != tables
                or any(kind not in ('table', 'index') for kind, _ in schema)
                or db.execute('PRAGMA user_version').fetchone()[0] != 0
                or db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]
                or db.execute('PRAGMA foreign_key_check').fetchone()):
            raise ValueError('Unsupported or incomplete database')


def verify(root):
    """Use normal readers on the private copy, never on the original backup."""
    check_tree(root)
    downloads = root / 'downloads/v1'
    if (root / MARKER).exists() or {path.name for path in downloads.parent.iterdir()} != {'v1'}:
        raise ValueError('Expected a Drift volume')
    _check_database(root / JOBS, {'jobs', 'pages', 'batches'})
    counts = dict(datasets=0, imports=0, options=0, interrupted=0)
    coverage_hashes = {}
    stock_catalog = downloads / 'catalog.sqlite3'
    has_catalog = stock_catalog.exists()
    if has_catalog:
        _check_database(stock_catalog, {'datasets'})
        with closing(sqlite3.connect(stock_catalog)) as db:
            for key, in db.execute('SELECT id FROM datasets'):
                coverage_hashes[key] = read_download(root, key)['coverage_hash']
                counts['datasets'] += 1
    else:
        # A first publish can fail before either rename or catalog creation.
        for name in ('datasets', 'attempts'):
            folder = downloads / name
            if folder.exists() and any(folder.iterdir()):
                raise ValueError('Missing download catalog')
    if (root / 'option-imports').exists():
        _check_database(root / 'option-imports/library.sqlite3', {'imports', 'evidence'})
        for item in catalog(root):
            reopen(root, item['id'])
            counts['imports'] += 1
    if (root / 'catalog.sqlite3').exists() or (root / 'options').exists():
        _check_database(root / 'catalog.sqlite3', {'objects'})
        store = Store(root)
        for path in (root / 'options/jobs').glob('*'):
            describe(store, path.name, detail=True)
            counts['options'] += 1
    read_dispatch(root)
    with open_library(root) as worker, worker._db() as db:
        for row in db.execute('SELECT * FROM jobs'):
            if row['state'] not in TRANSITIONS:
                raise ValueError('Unknown job state')
            worker._checkpoint(db, row)
            status = worker.status(row['id'])
            if row['state'] == 'completed':
                key = identifier(status['dataset_id'])
                if key not in coverage_hashes and has_catalog:
                    # Removing a download unpublishes it but keeps its job and
                    # files. Verify those privately without recreating a row.
                    retained = verify_download(downloads / 'datasets' / key)
                    if retained.get('dataset_id') != key:
                        raise ValueError('Retained download identity mismatch')
                    coverage_hashes[key] = retained['coverage_hash']
                if coverage_hashes.get(key) != digest(canonical(status['coverage'])):
                    raise ValueError('Completed job does not match a verified download')
            counts['interrupted'] += row['state'] == 'interrupted'
    return counts


def restore(source, *, activate=None):
    source = source.absolute()
    root = library_path().resolve()
    if (source != source.resolve(strict=True) or source.is_relative_to(root)
            or any(parent.exists() and parent.samefile(source) for parent in (root, *root.parents))):
        raise ValueError('Use a separate physical backup directory')
    _owned(source.lstat(), folder=True, private=True)
    with library_slot() as destination:
        if destination.exists() or destination.is_symlink():
            raise FileExistsError('A library already exists')
        with tempfile.TemporaryDirectory(dir=destination.parent, prefix='.omk-restore-') as temp:
            stage = Path(temp) / 'copy'
            stage.mkdir(mode=0o700)
            fingerprint = _inventory(source, stage)
            if (fingerprint != _inventory(stage) or fingerprint != _inventory(source)
                    or (activate is not None and activate != fingerprint)):
                raise ValueError('Backup changed or copy failed')
            counts = verify(stage)
            if activate is not None:
                for folder, _, _ in os.walk(stage, topdown=False, onerror=_raise):
                    _sync_dir(folder)
                stage.rename(destination)
                _sync_dir(destination.parent)
            return dict(counts, fingerprint=fingerprint, activated=activate is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backup', type=Path)
    parser.add_argument('--activate', metavar='PREVIEW_FINGERPRINT')
    args = parser.parse_args()
    os.umask(0o077)
    try:
        result = restore(args.backup, activate=args.activate)
    except Exception:
        # Library readers may include private paths and market data in errors.
        print('Restore could not be confirmed. Check backup, permissions, space and destination.',
              file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
