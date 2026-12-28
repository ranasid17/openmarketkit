"""Reject altered artifacts, stale checkouts and unsafe links without mounting."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import mac_probe_receipt as receipt


class ProbeReceiptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.volume = self.root / "volume"
        self.volume.mkdir()
        self.worker = self.volume / "worker"
        self.worker.write_bytes(b"fixture")
        self.worker.chmod(0o755)
        self.image = self.root / "sample.dmg"
        self.image.write_bytes(b"image")
        self.sha = "b" * 40
        self.record = receipt.record(self.root, self.image.name, self.sha, {"test": "1.0"})
        self.sidecar = self.root / receipt.RECEIPT
        self.sidecar.write_text(json.dumps(self.record))
        self.digest = receipt.sha256(self.sidecar)

    def validate(self):
        receipt.validate(self.root, self.image.name, self.sha, self.digest)

    def test_matching_build_and_commit_required(self):
        self.validate()
        self.sha = "c" * 40
        with self.assertRaisesRegex(ValueError, "revision"):
            self.validate()

    def test_rejects_modified_image_even_with_replaced_receipt(self):
        self.image.write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.validate()
        self.record["image_sha256"] = receipt.sha256(self.image)
        self.sidecar.write_text(json.dumps(self.record))
        with self.assertRaisesRegex(ValueError, "digest"):
            self.validate()

    def test_rejects_partial_loss_of_execute_permissions(self):
        self.worker.chmod(0o700)
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.validate()

    def test_rejects_modified_executable_mode_and_outside_link(self):
        self.worker.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.validate()
        self.worker.unlink()
        self.worker.symlink_to(Path("..") / self.image.name)
        with self.assertRaisesRegex(ValueError, "leaves volume"):
            self.validate()

    def test_rejects_dirty_checkout(self):
        with patch.object(receipt.subprocess, "check_output", side_effect=[self.sha, "?? untracked.py"]):
            with self.assertRaisesRegex(ValueError, "clean"):
                receipt.revision(self.root)

    def test_detaches_readonly_image_on_verification_error(self):
        with patch.object(receipt.subprocess, "run") as command:
            with self.assertRaisesRegex(ValueError, "differ"):
                receipt.check_image_copy(self.image, "invalid", "app")
            attach, detach = command.call_args_list
            self.assertIn("-readonly", attach.args[0])
            self.assertIn("detach", detach.args[0])

    def test_rejects_other_signing_identities(self):
        with patch.object(receipt.subprocess, "run"), \
                patch.object(receipt.subprocess, "check_output", return_value="Other signature"):
            with self.assertRaisesRegex(ValueError, "ad-hoc"):
                receipt.signature(self.volume)
