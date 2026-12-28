# OpenMarketKit on Apple Silicon

**Internal test plan.** There is no public DMG or open volunteer session.
These steps describe the planned `OpenMarketKit-0.2.0-rc.3-arm64.dmg`.
The old Drift ZIP starts a separate Docker workspace.

## Before you open the disk image

Use an Apple Silicon Mac, a private local account and a browser. For a first-use
test, choose a clean account with no existing library. The app includes its
runtime. You do not need Docker, Python, Xcode, Command Line Tools or a
Massive key for this exercise. Stop if asked to install extra tools.

Already have data? Quit any running copy and keep a private backup first.
If you want to bring over a Drift Docker library, read the
[optional migration steps](MAC_RUNTIME.md#optional-migration-from-a-stopped-drift-preview)
**before the first launch**. The app starts a separate library by default.

Use only the exact build verified by the maintainer. Check its filename and
SHA-256 against the value supplied separately. If you already use Terminal,
run this from the directory containing the image.

```sh
shasum -a 256 OpenMarketKit-0.2.0-rc.3-arm64.dmg
```

A match checks the file against that reference. The ad-hoc signature cannot
identify the publisher and the build is not notarized. **Stop** if the source
or checksum is uncertain, Gatekeeper blocks the app or your device restricts
installation. Leave Mac and workplace protections in place.

## Install and open

1. Double-click the DMG in Finder. Drag **OpenMarketKit.app** to Applications.
   Stop if Finder would replace an existing copy. Eject the disk image.
2. Open **OpenMarketKit** from Applications. Look for a grid with a tilted
   square in the menu bar. At the welcome message choose **Open Workspace**.
3. Check for **Running on this Mac** and a workspace in your browser at
   `http://127.0.0.1` with a port number. The address can change on each
   launch. Use **Open Workspace** from the grid to return. If browser handoff
   fails, choose **Copy Address** and paste it into a browser on this Mac.

Closing the tab leaves the service running. Choose **Quit OpenMarketKit…**
from the grid and confirm **Quit**. This disconnects the session and can
interrupt downloads. Wait for the grid to disappear before reopening.

## Five-minute exercise

Start when the workspace appears. Work offline without a provider key or help.
Use the built-in example to answer these questions.

- Which prices are missing in A, and what explains each gap?
- What changed from A to B?
- What can you tell about coverage from the prices-only file?

Say when you have your first finding. Quit the app, open it again offline
and check that you can find the same evidence. Stop whenever you wish.

## After the exercise

You can skip the file test. On your own Mac, privately try a daily options
CSV or Drift options ZIP that you have permission to use and store.
Under **Import**, choose **Preview files** and review the rows. Choose
**Save dataset** only if you agree to retain a local copy, including the
original and rejected rows. Check **Saved data**. Keep all files private.

Give verbal feedback only. The maintainer records anonymous timings and
outcomes and shares only group results. Where did you get stuck? Did you find
a real discrepancy or replace a manual check? You can decline a separate check-in
about repeat use in 30 days. Share no names, identifiers, keys, paths,
screenshots, files or logs. Leave screen sharing off.

## Recovery and rollback

- If the workspace is unavailable, close any other copy, check that your
  data folder is private and writable, then choose **Retry** in the alert
  or **Retry Startup** from the menu bar grid.
  If it still fails or saved data looks wrong, stop. Keep the folder intact.
  Never remove lock files or start over with an empty library.
- While running, use **Show Data Folder**. If startup fails, use Finder’s
  **Go → Go to Folder** and enter
  `~/Library/Application Support/OpenMarketKit`. After quitting, back up
  the entire folder, including hidden files and database journals, to a
  private location outside cloud sync. Keep exports private too.
- To uninstall, quit and move only **OpenMarketKit.app** from Applications
  to the Trash. The library stays on the Mac. To return to Drift, use the
  matching old preview with its untouched Docker volume. Changes made in
  the Mac app will stay in the separate Mac library. Keep both copies.
  See [recovery guidance](MAC_RUNTIME.md#recovery) and
  [known limits](UI_LIMITATIONS.md).
