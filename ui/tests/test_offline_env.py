"""Check child environments without launching an app or a real browser."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from ui.tests import jobs_demo, test_example, test_native, test_service
from ui.tests.offline_env import child_environment

HERE = Path(__file__).resolve().parent
KEYS = {'MASSIVE_API_KEY': 'synthetic-current', 'POLYGON_API_KEY': 'synthetic-legacy'}


class OfflineEnvironmentTests(unittest.TestCase):
    def test_python_launchers(self):
        class StopLaunch(Exception):
            pass

        def inspect_launch(*args, env=None, **kwargs):
            # Never pass a whole environment mapping to an assertion.
            self.assertTrue(env is not None and not KEYS.keys() & env.keys())
            self.assertEqual(env.get('UI_TEST_MARKER'), 'preserved')
            raise StopLaunch

        class Service(test_service.ServiceTest):
            pass

        native = test_native.NativeServiceTests()
        native.setUp()
        self.addCleanup(native.doCleanups)
        with (tempfile.TemporaryDirectory() as root,
              patch.dict(os.environ, KEYS, UI_TEST_MARKER='preserved'),
              patch.object(subprocess, 'Popen', side_effect=inspect_launch),
              patch.object(test_example, 'make_server')):
            try:
                with self.assertRaises(StopLaunch):
                    Service.setUpClass()
            finally:
                Service.workspace.cleanup()
            with self.assertRaises(StopLaunch):
                native.start()
            with self.assertRaises(StopLaunch):
                jobs_demo.crash(root)
            with self.assertRaises(StopLaunch):
                test_example.ExampleTest().walk(Path(root), '')
            self.assertTrue(all(name in os.environ for name in KEYS))

    def test_browser_scripts_scrub_before_loading_launchers(self):
        for path in HERE.glob('*.cjs'):
            if path.name != 'offline_env.cjs':
                with self.subTest(script=path.name):
                    first_import = next(line for line in path.read_text().splitlines() if 'require(' in line)
                    self.assertEqual(first_import, "require('./offline_env.cjs');")

    @unittest.skipUnless(shutil.which('node'), 'Node required for browser child environment check')
    def test_node_children(self):
        script = """
            process.env.MASSIVE_API_KEY = 'synthetic-current';
            process.env.POLYGON_API_KEY = 'synthetic-legacy';
            process.env.UI_TEST_MARKER = 'preserved';
            require('./offline_env.cjs');
            const {execFileSync} = require('node:child_process');
            execFileSync(process.execPath, ['-e', `
                if ('MASSIVE_API_KEY' in process.env || 'POLYGON_API_KEY' in process.env ||
                    process.env.UI_TEST_MARKER !== 'preserved') process.exit(1);
            `]);
        """
        subprocess.run(['node', '-e', script], env=child_environment(), cwd=HERE, check=True, timeout=15)
