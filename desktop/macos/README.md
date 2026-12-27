# Mac launcher design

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
For integration, place it in Contents/Resources and name it in CFBundleIconFile.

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
