import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class RailwayPortImportTests(unittest.TestCase):
    def run_import(self, port):
        with tempfile.TemporaryDirectory() as data_dir:
            env = os.environ.copy()
            env["PORT"] = port
            env["DATA_DIR"] = data_dir
            env["ADMIN_USERNAME"] = "ci-admin"
            env["ADMIN_PASSWORD"] = "CI-Only-Test-Password-123"
            env["SECRET_KEY"] = "ci-only-secret-key-never-use-in-production"
            result = subprocess.run(
                [sys.executable, "-c", "import main; print(main.CONFIG['port'])"],
                cwd=ROOT,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            return result

    def test_literal_unexpanded_port_does_not_crash_app_import(self):
        result = self.run_import("$PORT")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip().endswith("8080"), result.stdout)

    def test_valid_host_port_override_is_ignored_for_fixed_panel_port(self):
        result = self.run_import("49152")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip().endswith("8080"), result.stdout)

    def test_out_of_range_port_uses_safe_import_fallback(self):
        result = self.run_import("70000")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip().endswith("8080"), result.stdout)


if __name__ == "__main__":
    unittest.main()
