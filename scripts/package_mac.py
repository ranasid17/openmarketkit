"""Build or verify the internal Apple Silicon OpenMarketKit application and DMG."""
import argparse
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile

if __package__:
    from . import build_mac_runtime as runtime, mac_probe_receipt as receipt
else:
    import build_mac_runtime as runtime
    import mac_probe_receipt as receipt

MAC = runtime.ROOT / "desktop/macos"
NAME = "OpenMarketKit"
VERSION = "0.2.0-rc.3"
APP = NAME + ".app"
ICON = NAME + ".icns"
IMAGE = f"{NAME}-{VERSION}-arm64.dmg"
RECEIPT = "mac-receipt.json"
KIND = "OpenMarketKit internal Mac application v1"
BUNDLE_ID = "org.openmarketkit.desktop"
METADATA = {
    "CFBundleDisplayName": NAME,
    "CFBundleName": NAME,
    "CFBundleIdentifier": BUNDLE_ID,
    "CFBundleExecutable": NAME,
    "CFBundleIconFile": ICON,
    "CFBundlePackageType": "APPL",
    "CFBundleShortVersionString": VERSION.split("-")[0],
    "CFBundleVersion": "3",
    "OpenMarketKitVersion": VERSION,
    "LSUIElement": True,
}
NOTICE = f"""OpenMarketKit {VERSION} · internal Apple Silicon build

This is a local test build with an ad-hoc signature and no notarization.
Keep macOS protections enabled. Do not redistribute.

Copy OpenMarketKit.app to Applications, eject the image and open the copy.
The grid in the menu bar opens the browser workspace or quits the service.
Choose Import → Try synthetic example to explore offline without a provider key.
Your files stay in ~/Library/Application Support/OpenMarketKit after you quit.
"""


def check_layout(app, commit):
    contents = app / "Contents"
    if app.name != APP or app.is_symlink() or contents.is_symlink():
        raise ValueError("Unexpected application bundle")
    info = plistlib.loads((contents / "Info.plist").read_bytes())
    for key, value in dict(METADATA, OpenMarketKitRevision=commit).items():
        if info.get(key) != value:
            raise ValueError(f"Unexpected {key} in application metadata")
    for folder in ("MacOS", "Resources", "Frameworks"):
        if not (contents / folder).is_dir() or (contents / folder).is_symlink():
            raise ValueError(f"Missing bundle directory {folder}")
    resources = contents / "Resources"
    for name in (ICON, "certifi/cacert.pem", "ui/index.html", "drift_data/contracts/registry.json"):
        if not (resources / name).is_file() or not (resources / name).stat().st_size:
            raise ValueError(f"Missing application resource {name}")
    for name in (NAME, runtime.BINARY):
        binary = contents / "MacOS" / name
        if binary.is_symlink() or not binary.is_file() or not os.access(binary, os.X_OK):
            raise ValueError(f"Missing executable {name}")
        if subprocess.check_output(["/usr/bin/lipo", "-archs", binary], text=True).strip() != "arm64":
            raise ValueError(f"Expected Apple Silicon executable {name}")
    return contents / "MacOS" / runtime.BINARY


def smoke(worker):
    with tempfile.TemporaryDirectory() as home:
        test = Path(home) / "check"
        subprocess.run(["xcrun", "swiftc", MAC / "Worker.swift", MAC / "tests/BundledWorker.swift",
                        "-o", test], check=True)
        env = {"HOME": home, "PATH": "/usr/bin:/bin", "PYTHONTZPATH": ""}
        subprocess.run([test, worker], env=env, cwd=home, check=True, timeout=190)


def assemble(output, commit):
    volume = output / "volume"
    volume.mkdir()
    app = volume / APP
    contents = app / "Contents"
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        icon = Path(tmp) / ICON
        subprocess.run(["sh", MAC / "build-icon.sh", icon], check=True)
        frozen = Path(tmp) / "dist"
        runtime.freeze(frozen, entry=runtime.ROOT / "scripts/mac_worker.py", bundle_id=BUNDLE_ID, icon=icon)
        (frozen / f"{runtime.BINARY}.app").rename(app)
    subprocess.run(["sh", MAC / "build-launcher.sh", contents / "MacOS" / NAME], check=True)
    plist = contents / "Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info.update(METADATA, OpenMarketKitRevision=commit)
    plist.write_bytes(plistlib.dumps(info))
    worker = check_layout(app, commit)
    # PyInstaller signed the worker as the main executable. Seal it as a helper first.
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", "--identifier",
                    BUNDLE_ID + ".worker", worker], check=True)
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", app], check=True)
    receipt.signature(worker)
    receipt.signature(app)
    smoke(worker)
    shutil.copyfile(runtime.ROOT / "LICENSE", volume / "LICENSE")
    (volume / "README.txt").write_text(NOTICE)
    receipt.make_image(output, IMAGE, NAME)


def package(destination):
    return receipt.package(destination, runtime.ROOT, APP, IMAGE, assemble, runtime.inventory,
                           filename=RECEIPT, kind=KIND)


def verify(output, commit, digest):
    output = output.absolute()
    receipt.validate(output, IMAGE, commit, digest, filename=RECEIPT, kind=KIND)
    app = output / "volume" / APP
    receipt.signature(check_layout(app, commit))
    receipt.signature(app)
    subprocess.run(["/usr/bin/hdiutil", "verify", output / IMAGE], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--verify", nargs=2, metavar=("COMMIT", "RECEIPT_SHA256"))
    args = parser.parse_args()
    if args.verify:
        verify(args.destination, *args.verify)
        print(f"Verified internal {NAME} {VERSION}")
    else:
        print(package(args.destination))
