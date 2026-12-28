"""Verify exact wheel pins, project metadata and optionally installed versions."""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import re
import sys
import tomllib


LOCK = "requirements.txt"
PIN = re.compile(r"([\w.-]+)==([\w.+!-]+)")
HASH = re.compile(r"--hash=sha256:[0-9a-f]{64}")


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def project_pins(root):
    project = tomllib.loads((root / "pyproject.toml").read_text())
    pins = {}
    for requirement in project["build-system"]["requires"] + project["project"]["dependencies"]:
        match = PIN.fullmatch(requirement)
        if not match:
            raise ValueError(f"Expected an exact project pin: {requirement}")
        name = canonical(match[1])
        if name in pins and pins[name] != match[2]:
            raise ValueError(f"Conflicting project pin: {requirement}")
        pins[name] = match[2]
    return pins


def check(root, installed=False):
    # Before bootstrap we have only the standard library. Accept the repository's
    # exact-pin format only, so an unsupported line cannot disappear from submission.
    raw = (root / LOCK).read_text()
    # pip treats full-line comments as separate even when they end in a
    # backslash. Joining one to the next line would hide a dependency.
    if any(line.lstrip().startswith("#") and line.endswith("\\") for line in raw.splitlines()):
        raise ValueError(f"Unexpected comment continuation in {LOCK}")
    locked = raw.replace("\\\n", " ")
    pins = {}
    for line in locked.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        requirement, *hashes = line.split()
        match = PIN.fullmatch(requirement)
        if not match or not hashes or not all(HASH.fullmatch(item) for item in hashes):
            raise ValueError(f"Expected an exact pin with SHA-256 hashes in {LOCK}: {requirement}")
        name = canonical(match[1])
        if name in pins:
            raise ValueError(f"Duplicate locked dependency: {name}")
        pins[name] = match[2]
    if not pins:
        raise ValueError("Empty dependency lock")
    for name, pin in project_pins(root).items():
        if pins.get(name) != pin:
            raise ValueError(f"Project pin differs from installation lock: {name}=={pin}")
    if installed:
        for name, pin in pins.items():
            try:
                actual = version(name)
            except PackageNotFoundError:
                raise ValueError(f"Locked dependency is not installed: {name}") from None
            if actual != pin:
                raise ValueError(f"Installed dependency differs from lock: {name} expected {pin}, found {actual}")
    return pins


def main():
    root = Path(__file__).resolve().parents[1]
    if sys.argv[1:] not in ([], ["--installed"]):
        raise SystemExit("Usage: python scripts/check_dependency_inventory.py [--installed]")
    try:
        check(root, installed=sys.argv[1:] == ["--installed"])
    except ValueError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
