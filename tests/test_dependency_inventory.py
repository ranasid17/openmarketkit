"""Validate the hash-locked installation and GitHub dependency inventory."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("dependency_inventory", ROOT / "scripts/check_dependency_inventory.py")
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)
HASH = "--hash=sha256:" + "a" * 64


class DependencyInventoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lock = self.root / "requirements.txt"
        self.lock.write_text(f"wheel==0.46.2 {HASH}\njsonschema==4.25.1 {HASH}\nextra_lib==1.0 {HASH}\n")
        self.project = self.root / "pyproject.toml"
        self.project.write_text('[build-system]\nrequires = ["wheel==0.46.2"]\n[project]\ndependencies = ["jsonschema==4.25.1"]\n')

    def test_matching_inventory_and_installed_versions(self):
        versions = {"wheel": "0.46.2", "jsonschema": "4.25.1", "extra-lib": "1.0"}
        with patch.object(inventory, "version", side_effect=versions.__getitem__):
            self.assertEqual(inventory.check(self.root, installed=True), versions)

    def test_metadata_only_build_upgrade_rejected(self):
        self.project.write_text(self.project.read_text().replace("0.46.2", "0.46.3"))
        with self.assertRaisesRegex(ValueError, "Project pin differs"):
            inventory.check(self.root)

    def test_lock_only_runtime_upgrade_rejected(self):
        self.lock.write_text(self.lock.read_text().replace("4.25.1", "4.25.2"))
        with self.assertRaisesRegex(ValueError, "Project pin differs"):
            inventory.check(self.root)

    def test_unsupported_transitive_entries_are_never_silently_omitted(self):
        original = self.lock.read_text()
        for entry in ("other==1", f"other>=1 {HASH}", f"other==1.* {HASH}",
                      f"other==1 {HASH[:-1]}", f"other==1 {HASH} --hash=sha256:bad", "-r extra.txt"):
            with self.subTest(entry=entry), self.assertRaisesRegex(ValueError, "SHA-256"):
                self.lock.write_text(original + entry + "\n")
                inventory.check(self.root)

    def test_comment_cannot_hide_a_transitive_pin_from_submission(self):
        lock = self.lock.read_text().replace("extra_lib", "  # note \\\nextra_lib")
        self.lock.write_text(lock)
        with self.assertRaisesRegex(ValueError, "comment continuation"):
            inventory.check(self.root)
        scripts = self.root / "scripts"
        scripts.mkdir()
        for name in ("check_dependency_inventory.py", "submit_dependency_inventory.py"):
            shutil.copyfile(ROOT / "scripts" / name, scripts / name)
        result = subprocess.run([sys.executable, str(scripts / "submit_dependency_inventory.py")],
                                capture_output=True, text=True,
                                env={"GITHUB_SHA": "a" * 40, "GITHUB_RUN_ID": "1", "GITHUB_REPOSITORY": "org/repo"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("comment continuation", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_duplicate_dependency_rejected_after_canonicalization(self):
        self.lock.write_text(self.lock.read_text() + f"Extra.Lib==1.0 {HASH}\n")
        with self.assertRaisesRegex(ValueError, "Duplicate locked dependency"):
            inventory.check(self.root)

    def test_old_installed_build_tool_rejected(self):
        with patch.object(inventory, "version", return_value="0.45.1"):
            with self.assertRaisesRegex(ValueError, "Installed dependency differs"):
                inventory.check(self.root, installed=True)

    def test_missing_installed_dependency_rejected(self):
        with patch.object(inventory, "version", side_effect=inventory.PackageNotFoundError):
            with self.assertRaisesRegex(ValueError, "not installed"):
                inventory.check(self.root, installed=True)

    def test_submission_covers_the_single_installation_lock(self):
        self.assertFalse((ROOT / "requirements.lock").exists())
        output = subprocess.check_output(
            [sys.executable, str(ROOT / "scripts/submit_dependency_inventory.py")],
            env={"PYTHONPATH": str(ROOT / "tests/offline_guard"),
                 "GITHUB_SHA": "a" * 40, "GITHUB_RUN_ID": "1", "GITHUB_REPOSITORY": "org/repo"},
        )
        manifests = json.loads(output)["manifests"]
        self.assertEqual(set(manifests), {"requirements.txt"})
        manifest = manifests["requirements.txt"]
        self.assertEqual(manifest["file"]["source_location"], "requirements.txt")
        resolved = manifest["resolved"]
        self.assertEqual({name: item["package_url"] for name, item in resolved.items()},
                         {name: f"pkg:pypi/{name}@{pin}" for name, pin in inventory.check(ROOT).items()})
        self.assertEqual(resolved["pyarrow"]["relationship"], "direct")
        self.assertEqual(resolved["wheel"]["scope"], "development")
        self.assertEqual(resolved["numpy"]["relationship"], "indirect")
