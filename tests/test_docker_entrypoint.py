import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = ROOT / "docker-entrypoint.sh"


class DockerEntrypointTests(unittest.TestCase):
    def run_entrypoint(self, port_marker=None):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            capture = temp / "python-args.txt"
            fake_python = temp / "python"
            fake_python.write_text(
                '#!/bin/sh\nprintf "%s\\n" "$@" > "$POMP_CAPTURE"\n',
                encoding="utf-8",
            )
            fake_python.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = f"{temp}:{env.get('PATH', '')}"
            env["POMP_CAPTURE"] = str(capture)
            env.pop("PORT", None)
            if port_marker is not None:
                env["PORT"] = port_marker
            result = subprocess.run(
                ["sh", str(ENTRYPOINT)],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            args = capture.read_text(encoding="utf-8").splitlines() if capture.exists() else []
            return result, args

    def test_uses_default_port_when_host_does_not_inject_port(self):
        result, args = self.run_entrypoint()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(args, ["-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"])
        self.assertIn("0.0.0.0:8080", result.stdout)

    def test_uses_railway_injected_port(self):
        result, args = self.run_entrypoint("49152")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(args[-2:], ["--port", "49152"])
        self.assertIn("0.0.0.0:49152", result.stdout)

    def test_rejects_shell_expression_instead_of_expanding_it(self):
        result, args = self.run_entrypoint("$PORT")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid PORT", result.stderr)
        self.assertEqual(args, [])

    def test_rejects_out_of_range_port(self):
        result, args = self.run_entrypoint("70000")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("outside the valid TCP port range", result.stderr)
        self.assertEqual(args, [])


if __name__ == "__main__":
    unittest.main()
