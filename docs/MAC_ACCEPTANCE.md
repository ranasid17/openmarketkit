# Accept an internal Mac candidate

Use only your own trusted build. Run the maintainer check first. A passing
result still leaves [clean Mac acceptance](https://github.com/ranasid17/openmarketkit/issues/167)
open. Keep the build internal and leave all Mac security protections enabled.

## Maintainer check

Follow the [build instructions](../desktop/macos/README.md). Keep the entire
output folder. Use the build Python and work from the checkout containing the
acceptance script and matching runtime sources. Supply the full build commit
and receipt SHA-256 saved separately at build time. Do not take those values
from a folder you are trying to verify.

```sh
"$py" scripts/accept_mac.py "$out" "$revision" "$receipt_sha"
```

The check verifies the receipt, image, staged tree, signatures, architecture
and revision. The builder already compared a read-only mount with staging.
This command runs a verified temporary copy of the staged worker outside the
checkout. It uses disposable homes, a system-only PATH and synthetic data.
It does not run Finder or test a download's quarantine attributes.

- Start offline without a key. Check the UI scripts, the eight selected
  contract-days in A, five prices, one empty response, one denial and one
  interruption. Confirm unknown expected coverage for prices alone.
- Check one added price, one close revised from 6.10 to 6.15 and two remaining
  gaps. Restart, verify the saved IDs and replay the exported recipe. Disconnect
  and reject the old session.
- Create a synthetic library with the current source tools. Preview and
  activate a backup using the [migration helper](MAC_RUNTIME.md). Verify the
  interrupted checkpoint, stock CSV row count and original Parquet and ZIP
  bytes through the packaged service. Reject a malformed ZIP and preview
  and save the valid one. Check that both source and backup are unchanged.

For historical upgrades, separately run `"$py" scripts/rehearse_upgrade.py`
with the beta.3 and beta.4 tags available. This uses source and synthetic
providers. Keep these results separate from the packaged worker and host tests.

## Clean Apple Silicon Mac checklist

Use the same approved internal download and record its SHA-256 independently.
Use a clean test Mac without Docker, separately installed Python or developer
tools. Perform ordinary setup through Finder without Terminal or credentials.
Use synthetic data only. Mark each item **pass**, **blocked**, **fail** or
**not run**. A skipped or blocked item is still open.

1. Record the full revision, DMG and receipt hashes, Mac model family, macOS
   version and build, browser version, delivery method and ad-hoc signing.
   Confirm the filename and checksum before opening. Record actual security
   prompts and device restrictions. Stop on a mismatch or block. Never remove
   quarantine, disable protections or replace an existing app.
2. Drag the app to Applications, eject the image and launch the copy. Check
   the icon, welcome, menu, browser handoff, loopback address, reopen,
   Copy Address, Show Data Folder and Quit confirmation. Verify one listener,
   clean shutdown and saved work after restart. Check the recovery path
   after startup failure on a disposable profile.
3. Repeat the offline findings above in the browser. Test a private synthetic
   CSV and a verified ZIP. Reproduce the same findings on the second machine
   with the recipe and separately supplied synthetic inputs. Check what
   remains visible after disconnect and who can access the library and exports.
4. Separately exercise the guided stock and ETF download, raw and split-adjusted
   prices, CSV, Parquet and options ZIP with controlled fixtures. Interrupt,
   resume and cancel work. Record how each fixture was supplied. The production
   worker has no fixture switch. If a packaged scenario cannot be exercised,
   mark it blocked and retain source results separately. Never use a real key.
5. In a separate migration rehearsal before first launch, use the
   [stopped preview procedure](MAC_RUNTIME.md#optional-migration-from-a-stopped-drift-preview)
   on a private copy. The optional migration helper requires a maintainer
   environment. Record that separately from ordinary setup. Check IDs, counts,
   byte parity and explicit resume. Quit, return to the old preview on its
   untouched volume and verify rollback. Keep each library separate.
6. Quit and remove only the app. Verify the library remains private and intact.
   Reinstall the same build and verify saved work. Record unresolved differences
   before inviting anyone to the [five-user exercise](https://github.com/ranasid17/openmarketkit/issues/168).

Record the host summary, outcome per step, expected and actual results,
blockers and retest revision in #167. Omit usernames, paths, keys, cookies,
private files, raw logs and personal identifiers. Recheck the exact integrated
candidate after merges. A new build has its own receipt and hashes.
