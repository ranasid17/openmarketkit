"""Check the integrated build contract without running Apple tools or a service."""
import io
import json
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

from scripts import mac_worker, package_mac as package


class MacApplicationTests(unittest.TestCase):
    commit = "a" * 40

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = self.root / "volume" / package.APP
        contents = self.app / "Contents"
        for name in ("Frameworks", "MacOS", "Resources"):
            (contents / name).mkdir(parents=True)
        for name in ("OpenMarketKit", "omk-worker"):
            executable = contents / "MacOS" / name
            executable.write_bytes(b"binary")
            executable.chmod(0o755)
        for name in ("OpenMarketKit.icns", "certifi/cacert.pem", "ui/index.html",
                     "drift_data/contracts/registry.json"):
            item = contents / "Resources" / name
            item.parent.mkdir(exist_ok=True, parents=True)
            item.write_bytes(b"asset")
        info = dict(package.METADATA, OpenMarketKitRevision=self.commit)
        (contents / "Info.plist").write_bytes(plistlib.dumps(info))

    @patch.object(package.subprocess, "check_output", return_value="arm64")
    def test_requires_both_executables_revision_and_icon(self, lipo):
        worker = package.check_layout(self.app, self.commit)
        self.assertEqual(worker.name, "omk-worker")
        self.assertEqual([c.args[0][-1].name for c in lipo.call_args_list], ["OpenMarketKit", "omk-worker"])
        with self.assertRaisesRegex(ValueError, "Revision"):
            package.check_layout(self.app, "b" * 40)
        worker.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "omk-worker"):
            package.check_layout(self.app, self.commit)
        (self.app / "Contents/Resources/OpenMarketKit.icns").unlink()
        with self.assertRaisesRegex(ValueError, "icns"):
            package.check_layout(self.app, self.commit)

    def test_verification_checks_both_signatures_without_launch_or_mount(self):
        (self.root / package.IMAGE).write_bytes(b"image")
        record = package.receipt.record(self.root, package.IMAGE, self.commit, {}, kind=package.KIND)
        path = self.root / package.RECEIPT
        path.write_text(json.dumps(record))
        with patch.object(package.subprocess, "check_output", return_value="arm64"), \
                patch.object(package.receipt, "signature") as signature, \
                patch.object(package.subprocess, "run") as run:
            package.verify(self.root, self.commit, package.receipt.sha256(path))
        self.assertEqual([c.args[0] for c in signature.call_args_list],
                         [self.app / "Contents/MacOS/omk-worker", self.app])
        run.assert_called_once_with(["/usr/bin/hdiutil", "verify", self.root / package.IMAGE], check=True)

    def test_probe_receipt_cannot_verify_application(self):
        (self.root / package.IMAGE).write_bytes(b"image")
        record = package.receipt.record(self.root, package.IMAGE, self.commit, {})
        path = self.root / package.RECEIPT
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "mismatch"):
            package.verify(self.root, self.commit, package.receipt.sha256(path))

    def test_changed_revision_discards_staged_output(self):
        target = self.root / "new build"
        with patch.object(package.receipt, "revision", side_effect=[self.commit, "b" * 40]), \
                patch.object(package, "assemble"), patch.object(package.runtime, "inventory"), \
                patch.object(package.receipt, "record"), patch.object(package.receipt, "check_image_copy"):
            with self.assertRaisesRegex(ValueError, "changed"):
                package.package(target)
        self.assertFalse(target.exists())

    def test_zip_dispatch_rejects_extra_arguments_and_bounds_input(self):
        args = ["omk-worker", "-m", "drift_data.option_import"]
        with patch.object(mac_worker.sys, "argv", args + ["extra"]), self.assertRaises(SystemExit):
            mac_worker.main()
        with patch.object(mac_worker.sys, "argv", args), patch("sys.stdin") as source, \
                patch("sys.stdout") as output, patch("drift_data.option_export.MAX_BYTES", 3), \
                patch("drift_data.option_import._bundle", return_value=[{}, {}]) as decode:
            source.buffer = io.BytesIO(b"12345")
            self.assertEqual(mac_worker.main(), 0)
            decode.assert_called_once_with(b"1234")
            output.buffer.write.assert_called_once_with(b"[{},{}]")
