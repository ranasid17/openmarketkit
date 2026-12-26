"""Internal Mac probe integrity checks. No Developer ID, credentials or publication."""
import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess
import tempfile

RECEIPT = "probe-receipt.json"


def revision(root):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    commit = git("rev-parse", "--verify", "HEAD")
    if not re.fullmatch("[0-9a-f]{40}", commit) or git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Build from a clean, committed checkout")
    return commit


def sha256(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular artifact")
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def volume_digest(root):
    """Cover files, executable flags, directory names and internal PyInstaller links."""
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Invalid volume directory")
    records = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            target = path.readlink()
            if target.is_absolute() or not path.resolve(strict=True).is_relative_to(root.resolve()):
                raise ValueError("Bundle link leaves volume")
            records.append((relative, "link", str(target)))
        elif stat.S_ISDIR(mode):
            records.append((relative, "dir"))
        elif stat.S_ISREG(mode):
            records.append((relative, "file", bool(mode & 0o111), sha256(path)))
        else:
            raise ValueError("Unexpected volume entry")
    return hashlib.sha256(json.dumps(records, separators=(",", ":")).encode()).hexdigest()


def signature(app):
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "--deep", "--all-architectures", app],
                   check=True)
    details = subprocess.check_output(["/usr/bin/codesign", "--display", "--verbose=2", app],
                                      stderr=subprocess.STDOUT, text=True)
    if "Signature=adhoc" not in details.splitlines():
        raise ValueError("Expected an ad-hoc signature")


def check_image_copy(image, expected_volume, app_name):
    """Mount only the image we just created. Later receipt checks never mount artifacts."""
    mount = Path(tempfile.mkdtemp())
    try:
        subprocess.run(["/usr/bin/hdiutil", "attach", "-readonly", "-nobrowse", "-noautoopen",
                        "-mountpoint", mount, image], check=True)
        try:
            if volume_digest(mount) != expected_volume:
                raise ValueError("Disk image contents differ from staging")
            signature(mount / app_name)
        finally:
            subprocess.run(["/usr/bin/hdiutil", "detach", mount], check=True)
    finally:
        if mount.exists() and not mount.is_mount():
            mount.rmdir()


def record(output, image_name, commit, dependencies):
    return {
        "kind": "OpenMarketKit internal Mac probe v1",
        "revision": commit,
        "architecture": "arm64",
        "signature": "adhoc",
        "dependencies": dependencies,
        "image": image_name,
        "image_sha256": sha256(output / image_name),
        "volume_sha256": volume_digest(output / "volume"),
    }


def validate(output, image_name, commit, trusted_hash):
    receipt = output / RECEIPT
    if not re.fullmatch("[0-9a-f]{40}", commit) or sha256(receipt) != trusted_hash:
        raise ValueError("Check the full commit and independently retained receipt digest")
    data = json.loads(receipt.read_text())
    if data != record(output, image_name, commit, data["dependencies"]):
        raise ValueError("Probe revision or artifact mismatch")
