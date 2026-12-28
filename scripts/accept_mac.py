"""Exercise a verified internal Mac build with disposable synthetic libraries."""
import argparse
from contextlib import contextmanager
import csv
import hashlib
from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time

if __package__:
    from . import package_mac as package
else:
    import package_mac as package


ROOT = Path(__file__).resolve().parents[1]
API = "/api/v1/"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class Workspace:
    def __init__(self, port):
        self.port = port
        self.headers = {"Origin": f"http://127.0.0.1:{port}"}
        require(json.loads(self.request("/health")) == {"status": "ok"}, "Service not ready")
        require(b"OpenMarketKit" in self.request("/"), "Missing workspace")
        for asset in (ROOT / "ui").glob("*.js"):
            require(self.request("/" + asset.name) == asset.read_bytes(), "Unexpected UI asset")
        session = json.loads(self.request(API + "session/bootstrap"))
        require(not session["connected"] and not session["fixture"], "Expected an offline user session")
        self.headers["X-CSRF-Token"] = session["csrf_token"]

    def request(self, path, body=None, status=200, headers=None):
        client = HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            client.request("GET" if body is None else "POST", path, body, self.headers | (headers or {}))
            response = client.getresponse()
            require(response.status == status, f"{path} returned HTTP {response.status}, expected {status}")
            if path == API + "session/bootstrap":
                cookie = response.getheader("Set-Cookie", "").split(";", 1)[0]
                require(cookie.startswith("omk_native_session="), "Missing native session")
                self.headers["Cookie"] = cookie
            return response.read()
        finally:
            client.close()

    def post(self, route, data=None):
        return json.loads(self.request(API + route, json.dumps(data).encode() if data else b"",
                                       headers={"Content-Type": "application/json"}))


def ready_port(stream):
    deadline = time.monotonic() + 60
    line = b""
    while not line.endswith(b"\n"):
        remaining = deadline - time.monotonic()
        require(remaining > 0 and select.select([stream], [], [], remaining)[0], "Startup timeout")
        chunk = os.read(stream.fileno(), 128)
        require(chunk and len(line) + len(chunk) <= 128, "Missing or oversized readiness message")
        line += chunk
    ready = re.fullmatch(rb"READY http://127\.0\.0\.1:([1-9][0-9]{0,4})\n", line)
    require(ready and int(ready[1]) <= 65535, "Invalid readiness message")
    return int(ready[1])


@contextmanager
def workspace(worker, home):
    home.mkdir(mode=0o700, exist_ok=True)
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "PYTHONTZPATH": ""}
    with subprocess.Popen([worker], cwd=home, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as child:
        try:
            yield Workspace(ready_port(child.stdout))
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=30)
            except subprocess.TimeoutExpired:
                child.kill()
                raise
        require(child.returncode == 0, "Unclean shutdown")


def example(worker, home):
    with workspace(worker, home) as app:
        require(app.post("imports/list") == [], "Expected a fresh home")
        app.post("imports/example")
        catalog = app.post("imports/list")
        ids = {entry["source"]: entry["id"] for entry in catalog}
        pair = dict(baseline=ids["Synthetic A"], candidate=ids["Synthetic B"])
        health = app.post("options/health", {"id": pair["baseline"]})
        require(health["selected"] == 8 and health["outcomes"] == dict(
            observed=5, empty=1, denied=1, interrupted=1), "Unexpected coverage")
        prices = app.post("options/health", {"id": ids["Synthetic prices only"]})
        require(prices["selected"] is None, "Inferred expected coverage from prices")
        report = app.post("options/compare", pair)
        counts = report["counts"]
        require((report["overlap"], counts["Added"], counts["Revised"], counts["Unpriced"])
                == (8, 1, 1, 2), "Unexpected comparison")
        revised, = [row for row in report["rows"] if row["status"] == "Revised"]
        require([bar["close"] for bar in revised["bars"]] == ["6.10", "6.15"], "Unexpected revision")
        recipe = app.post("options/comparison-export", dict(pair, format="recipe",
                                                            revision=report["revision"]))["content"]
    with workspace(worker, home) as app:
        require(app.post("imports/list") == catalog, "Saved example changed across restart")
        replay = app.post("options/comparison-replay", dict(pair, recipe=json.dumps(recipe)))
        require(replay == report, "Replay differs from original")
        app.post("session/disconnect")
        app.request(API + "session/status", status=403)


def restore(worker, temp):
    home = temp / "Restored home"
    home.mkdir(mode=0o700)
    source = temp / "Original"
    source.mkdir(mode=0o700)
    backup = temp / "Backup"

    def offline(*args):
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin",
               "PYTHONPATH": "tests/offline_guard:src:.:tests:ui/tests"}
        return json.loads(subprocess.check_output([sys.executable, *args], cwd=ROOT, env=env, timeout=90))

    fixture = offline("scripts/rehearse_upgrade.py", "create", source)
    digest = package.receipt.volume_digest
    original = digest(source)
    shutil.copytree(source, backup)
    command = ("-m", "ui.restore_volume", backup)
    preview = offline(*command)
    require((preview["datasets"], preview["options"], preview["interrupted"]) == (1, 1, 1),
            "Unexpected restore preview")
    require(offline(*command, "--activate", preview["fingerprint"])["activated"], "Restore failed")
    with workspace(worker, home) as app:
        stock = API + "datasets/" + fixture["stock"]
        rows = csv.DictReader(io.StringIO(app.request(stock + "/csv").decode("utf-8-sig")))
        require(len(list(rows)) == fixture["rows"], "CSV row count mismatch")
        parquet = app.request(stock + "/parquet")
        bundle = app.request(API + "options/" + fixture["job"] + "/parquet")
        for key, data in (("parquet", parquet), ("bundle", bundle)):
            require(hashlib.sha256(data).hexdigest() == fixture[key], f"Changed {key} bytes")
        checkpoint = json.loads(app.request(API + "jobs/" + fixture["checkpoint"]))
        require(checkpoint["state"] == "interrupted", "Missing checkpoint")
        headers = {"Content-Type": "application/octet-stream", "X-Import-Kind": "bundle"}
        app.request(API + "imports/preview", b"invalid", 400, headers)
        review = json.loads(app.request(API + "imports/preview", bundle, headers=headers))
        headers.update({"X-Review": review["review"], "X-Expires": str(review["expires"])})
        saved = json.loads(app.request(API + "imports/save", bundle, headers=headers))
        require(saved["id"] == review["id"], "Imported the wrong bundle")
    require(digest(source) == digest(backup) == original, "Restore modified the source or backup")


def accept(output, revision, receipt_sha256):
    package.verify(output, revision, receipt_sha256)
    with tempfile.TemporaryDirectory(prefix="Mac acceptance ") as directory:
        temp = Path(directory).resolve()
        copy = temp / "Test Applications"
        shutil.copytree(output / "volume", copy, symlinks=True)
        receipt = (output / package.RECEIPT).read_bytes()
        require(hashlib.sha256(receipt).hexdigest() == receipt_sha256, "Receipt changed")
        manifest = json.loads(receipt)
        require(package.receipt.volume_digest(copy) == manifest["volume_sha256"], "Invalid staged copy")
        app = copy / package.APP
        package.receipt.signature(app)
        worker = package.check_layout(app, revision)
        example(worker, temp / "First home")
        restore(worker, temp)
        print("Passed offline example, restart, replay, disconnect, restore, exports and ZIP import")
        print("Internal worker only. Clean Finder installation and security prompts remain untested.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("revision")
    parser.add_argument("receipt_sha256")
    args = parser.parse_args()
    accept(args.output.absolute(), args.revision, args.receipt_sha256)
