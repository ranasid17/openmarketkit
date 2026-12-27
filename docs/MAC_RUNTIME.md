# Mac workspace service

This is the local service for the Apple Silicon launcher. A standalone
installer and launcher integration are separate work. The existing Docker
and command-line server entry points are unchanged.

For a source check, install the project's locked Python 3.15 and UI
dependencies as in offline CI. From the repository root use a disposable
home so this check never opens an existing library.

```sh
home=$(mktemp -d) && HOME="$home" python -m ui.native
```

A successful child prints one line, `READY http://127.0.0.1:<port>`, after
the server binds. Open that exact address, verify the offline example,
then type `QUIT` and press Return in the terminal. Restart with the same
temporary home to check saved data. No provider key is needed. This test
creates a private library in `Library/Application Support/OpenMarketKit`
under the chosen home. Keep that directory local and outside cloud sync.

## Launcher contract

Launch as a child with dedicated standard input and output pipes. The
service has no public shutdown URL and takes no credentials or network
configuration on the command line. Parse the exact ready line and check
`GET /health` on that loopback port before opening the workspace. Never
reuse an address from a previous launch. No ready line means the workspace
did not start. Check for another running copy or an unsafe application
folder. Never share personal paths, keys or library contents in a report.

Closing the browser tab leaves the service running. Close the child's
input pipe to quit. A write to that pipe (normally `QUIT` plus a newline)
also requests shutdown. The child clears the session, signals the worker,
drains active requests and waits for the worker to stop. This can take
time during a provider call. Wait for process exit before starting again.

## Private storage and interrupted work

The app holds an exclusive lock beside the library for the lifetime of
the service. A second copy exits. Quit the previous copy and wait for it
to finish. Never remove the lock file to force a restart. The operating
system releases the lock if the owning process exits unexpectedly.

On startup the service checks ownership, file types and permissions,
rejecting redirects and shared writable entries. It checks the library
format and requires its jobs database on subsequent starts. A startup
failure leaves the library in place. Keep the whole folder together,
including SQLite journals. Preserve a stopped backup before attempting
recovery. Do not replace a failed library with an empty one.

Reopen saved imports offline after a restart. A stock download interrupted
by termination is recorded as interrupted. Review its progress and reconnect
to explicitly resume. The service never reconnects or requests another
page on its own. A fresh launch receives a new session even after a crash.

## Optional migration from a stopped Drift preview

Use this maintainer workflow **before the first native launch**. A new
installation needs no Docker. For migration, use only your own trusted
backup from the matching Docker Desktop account. Back up the entire
`drift-web_downloads` volume, including journals and hidden files. Exported
CSVs or ZIPs cannot restore job progress. Do not use cloud-synced folders
or send the backup to a maintainer. Allow space for a second full copy.

### Create a private backup on the old machine

Disconnect, stop the old service and quit any other writers. Retain its
original preview folder. If the Stop launcher removed the container, use
the matching preview's Compose file to recreate **only the stopped container**
with the original image already present. From that folder, run these steps
one at a time, stopping on any error.

```sh
docker volume inspect drift-web_downloads
docker compose -p drift-web -f compose.yaml create --no-build --pull never web
docker compose -p drift-web -f compose.yaml ps --all
docker ps --filter volume=drift-web_downloads
```

Confirm the volume exists, the preview service is stopped and the last
command lists no running containers using that volume. Copy the contents
of the stopped container's workspace into a newly created private folder.

```sh
backup=$(mktemp -d "$HOME/Drift-backup.XXXXXXXX")
container=$(docker compose -p drift-web -f compose.yaml ps --all --quiet web)
docker cp "${container}:/workspace/." "$backup"
printf '%s\n' "$backup"
```

Check that the copy contains `downloads/v1/jobs/jobs.sqlite3` directly below
the backup root. Use the default copy ownership, without `-a`, so the Mac
account owns the files. Keep the backup root private (0700). The helper
rejects redirected paths, linked files, special files, entries owned by
another account and group- or world-writable entries. Use a physical path.
On a failed copy, leave the source alone and repeat into a new directory.

### Preview and activate without Docker

From this repository with the same Python and UI dependencies as above,
use the physical backup directory printed in the previous step.

```sh
python -m ui.restore_volume "$backup"
```

Preview stages a private copy, compares file hashes and validates the copied
databases, cataloged stock datasets, option jobs, saved imports and stock
checkpoints. It prints counts and a fingerprint. Check them against the
old workspace. The fingerprint detects changes since preview. It cannot
prove that a backup contained every original file. If the counts differ,
stop. To install, replace PREVIEW_FINGERPRINT with the exact printed value.

```sh
python -m ui.restore_volume "$backup" --activate PREVIEW_FINGERPRINT
```

Activation repeats verification and renames the staged copy into place.
Any existing native library blocks this workflow. Never remove one to
force activation. Start offline and check saved IDs, coverage, exports
and interrupted jobs before reconnecting. Keep the backup and original
volume until satisfied. Nothing resumes automatically.

### Recovery

If interrupted, check for a native folder first. An interruption after
the rename can leave a fully installed copy. Do not retry against it.
Unfinished hidden `.omk-restore-*` folders may contain private data and are
never activated on startup. For rollback, quit the native app and open
the matching old preview against its original volume. Preserve the new
library separately. Work done after migration is absent from the old copy.

With the beta.3 and beta.4 tags available, `python scripts/rehearse_upgrade.py`
checks synthetic backups, native activation, explicit checkpoint resume,
matching exports and rollback. It does not exercise Docker's copy step.
