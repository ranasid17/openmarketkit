# OpenMarketKit for Apple Silicon

## Build the internal application

Use a clean, committed checkout on an Apple Silicon Mac with Command Line Tools,
Git and a shared-library CPython 3.15.2. The installed app includes its own
runtime. Only the build machine needs Python. The commands below use uv to
provision the interpreter and a fresh environment outside the checkout.
Run them from the repository root.

```sh
work=$(mktemp -d)
uv python install 3.15.2 --install-dir "$work/python" --no-bin
"$work/python/cpython-3.15.2-macos-aarch64-none/bin/python3.15" -m venv "$work/build"
py="$work/build/bin/python"
"$py" -m pip install --only-binary=:all: --require-hashes -r requirements.lock -r ui/requirements-ui.lock -r scripts/requirements-macos.lock
"$py" -m pip check
out="$work/Mac build"
"$py" scripts/package_mac.py "$out"
```

If Swift fails resolving `Bundle.main`, check for noncanonical temporary and
compiler cache paths. A retry with physical paths succeeded on the internal
build host. The cause is unconfirmed. Reuse the environment above and choose
a fresh output directory.

```sh
work=$(cd "$work" && pwd -P)
mkdir -p "$work/tmp" "$work/cache"
out="$work/Mac retry"
TMPDIR="$work/tmp" CLANG_MODULE_CACHE_PATH="$work/cache" "$py" scripts/package_mac.py "$out"
```

Only provisioning requires internet access. Choose a new output directory
for each build. The builder checks pinned dependencies, generates the Finder
icon, compiles the launcher and freezes the real `ui.native` service. It embeds
the full Git revision and candidate version in the app, signs the helper and
app ad hoc, and checks both signatures. A temporary Swift test runs the same
worker controller as the launcher against the bundled service twice. This
checks loopback health, EOF shutdown and restart with a disposable home.
It does not open a browser or use a provider key.

The builder verifies the disk image, mounts it read-only, checks it against
staging and detaches it. Save the printed revision and receipt SHA-256
separately. Keep the whole output directory together, including
`volume/OpenMarketKit.app`, `OpenMarketKit-0.2.0-rc.4-arm64.dmg` and
`mac-receipt.json`. The receipt includes the image SHA-256, a digest of
the staged tree and the pinned build dependencies.

Set `revision` and `receipt_sha` to the independently saved values to recheck
the build without mounting the DMG or running any bundled executable.

```sh
"$py" scripts/package_mac.py "$out" --verify "$revision" "$receipt_sha"
```

Use only trusted local builds. Ad-hoc signatures and hashes do not identify
a publisher. This internal image has no notarization. Keep system protections
enabled and record any Gatekeeper warning. Do not distribute it. A successful
build leaves Finder, browser handoff and clean-host acceptance to the installed
checks below. Run the [offline acceptance checks](../../docs/MAC_ACCEPTANCE.md)
and record the clean-host results separately. For the dependency probe see
[Mac packaging experiment](../../docs/MAC_PACKAGING.md).

## Mac launcher design

The OpenMarketKit mark is a square grid with a tilted orange tile (#F47B32).
Use the [light-background SVG](../../docs/brand/openmarketkit-light.svg) on white
and the [dark-background SVG](../../docs/brand/openmarketkit-dark.svg) on navy.
The two center shapes swap navy (#134972) and sky (#81AECF). On dark surfaces,
replace navy with #F6FBFF and keep the other colors unchanged.

Finder uses the light mark on a white tile. The menu bar uses a monochrome
template with an open center so macOS controls contrast against the wallpaper
and selection. Keep the 100-unit coordinates in Brand.swift aligned with both
SVGs. The square in the upper right rotates 19 degrees clockwise.

Use standard Mac fonts, labels, separators, buttons and keyboard shortcuts.
Keep the service state and action names in words even when an icon or tint is
present. Reserve light blue and #517a9a for non-text accents. Keep the native
controls focused on opening, finding and stopping the local workspace.

## Build the icon

On a Mac with Command Line Tools, from the repository root, run

```sh
sh desktop/macos/build-icon.sh /tmp/OpenMarketKit.icns
sh desktop/macos/tests/icon.sh
```

The test decodes the generated file and checks the dimensions and alpha
channel of all ten Finder sizes. Review the 16 and 512 point versions in
light and dark appearance. Keep the generated file outside the source tree.
The builder installs it as Contents/Resources/OpenMarketKit.icns.

## Menu bar preview

Run `sh desktop/macos/tests/menu.sh` from the repository root in a logged-in
Mac session. This checks AppKit menu items, enabled states, shortcuts and
action dispatch without touching a library. For an interactive preview run
`sh desktop/macos/tests/menu.sh --preview` and find the grid with the tilted
square in the menu bar. Verify the mark in light and dark appearance and navigate
the menu with the keyboard. The status and actions also have text labels for
VoiceOver. Standard system menu styling preserves contrast and focus.

The menu starts with only Quit enabled. A simulated service makes the workspace
and folder actions available after one second. Both show a preview notice.
Quit stops the preview and removes its icon. The preview does not open a
browser, create data or start a server. Keep it out of the distributed bundle.

## Build and test the launcher

```sh
sh desktop/macos/build-launcher.sh /tmp/OpenMarketKit
sh desktop/macos/tests/worker.sh
sh desktop/macos/tests/menu.sh
```

This builds the menu bar executable for the current Mac. Use a clean test
profile for integration. The launcher expects an application bundle with a
stable identifier, short version and these two executables.

- Contents/MacOS/OpenMarketKit is the launcher and CFBundleExecutable.
- Contents/MacOS/omk-worker is the frozen native service.

The launcher starts the worker without arguments or a shell. The child writes
one ASCII line, `READY http://127.0.0.1:<port>` followed by a line feed,
on its private stdout pipe after listening. The launcher accepts only that
loopback address and a canonical decimal port from 1 through 65535. Reserve
stdout for this handshake. Keep credentials out of arguments and output.
The worker owns ~/Library/Application Support/OpenMarketKit.

Before enabling the workspace, the launcher checks GET /health on that
address. It requires HTTP 200 and the JSON object {"status":"ok"}. The
ephemeral check rejects redirects and uses no cookies, stored credentials
or cache. The same 60 second startup deadline covers both checks.

On malformed readiness, failed health check, timeout or Quit,
the launcher closes the child's stdin. The child must stop safely on EOF,
including when the launcher crashes. The launcher waits for exit and shows a
longer wait message after 30 seconds. It never starts a replacement while
the old worker is still stopping. A wedged worker can delay exit indefinitely.

Worker checks launch temporary child processes that exercise split messages,
invalid endpoints, timeout, unexpected exit, retries, repeated start and EOF.
A developer-only fixture uses the Command Line Tools Python to listen on a
temporary loopback port and simulate healthy and failing HTTP responses.
These checks do not start the real server or open a browser.

### Installed checks for integration

1. Launch from Finder. Verify that the first-run message explains local
   browsing and the menu bar. Try Later, then Open Workspace.
2. Close the browser tab. Reopen the app through Finder and verify a single
   menu item and the same workspace address. Check Show Data Folder.
3. Test a browser handoff failure. Copy Address should copy only the current
   loopback URL. Verify the next startup skips the welcome message.
4. In a disposable build omit the worker, then test a worker that exits
   unexpectedly. Check the recovery message and Retry Startup.
5. Cancel Quit once, confirm it once and check that the process, local
   listener and menu bar item exit. Verify saved test data on restart.
