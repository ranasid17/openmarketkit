"""Exercise the acceptance gates without Mac tools or network access."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import accept_mac as checks


class AcceptanceTests(unittest.TestCase):
    @patch.object(checks.select, "select", return_value=([True], [], []))
    @patch.object(checks.os, "read")
    def test_only_complete_canonical_loopback_address(self, read, select):
        stream = Mock()
        read.side_effect = [b"READY http://127.", b"0.0.1:65535\n"]
        self.assertEqual(checks.ready_port(stream), 65535)
        for message in [b"", b"x" * 129, b"READY https://localhost:80\n",
                        b"READY http://127.0.0.1:080\n", b"READY http://127.0.0.1:65536\n",
                        b"READY http://127.0.0.1:80/path\n", b"READY http://127.0.0.2:80\n"]:
            with self.subTest(message=message), self.assertRaises(RuntimeError):
                read.side_effect = [message, b""]
                checks.ready_port(stream)
        select.return_value = ([], [], [])
        with self.assertRaisesRegex(RuntimeError, "timeout"):
            checks.ready_port(stream)

    @patch.object(checks, "workspace")
    @patch.object(checks.package, "verify")
    def test_bad_receipt_or_changed_copy_never_starts_worker(self, verify, workspace):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root / "volume").mkdir()
        data = json.dumps({"volume_sha256": "b" * 64}).encode()
        (root / checks.package.RECEIPT).write_bytes(data)
        revision = "a" * 40
        with self.assertRaisesRegex(RuntimeError, "Receipt changed"):
            checks.accept(root, revision, "c" * 64)
        digest = hashlib.sha256(data).hexdigest()
        with self.assertRaisesRegex(RuntimeError, "Invalid staged copy"):
            checks.accept(root, revision, digest)
        verify.assert_called_with(root, revision, digest)
        workspace.assert_not_called()
