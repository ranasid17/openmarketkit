"""Emit GitHub dependency submission JSON from the verified installation lock."""
import datetime
import json
import os
from pathlib import Path
from check_dependency_inventory import LOCK, check, project_pins

root = Path(__file__).resolve().parents[1]
direct = project_pins(root)
resolved = {}
for name, version in check(root).items():
    resolved[name] = {
        "package_url": f"pkg:pypi/{name}@{version}",
        "relationship": "direct" if name in direct else "indirect",
        "scope": "development" if name in {"setuptools", "wheel", "packaging"} else "runtime",
    }
print(json.dumps({
    "version": 0, "sha": os.environ["GITHUB_SHA"], "ref": "refs/heads/main",
    "job": {"id": os.environ["GITHUB_RUN_ID"], "correlator": "drift-hash-lock-baseline"},
    "detector": {"name": "drift-hash-lock", "version": "1", "url": "https://github.com/" + os.environ["GITHUB_REPOSITORY"]},
    "scanned": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "manifests": {LOCK: {"name": LOCK, "file": {"source_location": LOCK}, "resolved": resolved}},
}))
