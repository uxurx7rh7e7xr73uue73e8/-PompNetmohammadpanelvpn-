import json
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

    def test_docker_and_railway_configuration_preserve_safe_entrypoint(self):
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        railway = json.loads((ROOT / "railway.json").read_text(encoding="utf-8"))
        self.assertIn('ENTRYPOINT ["/app/docker-entrypoint.sh"]', dockerfile)
        self.assertEqual(railway["deploy"]["startCommand"], "sh ./docker-entrypoint.sh")
        self.assertEqual(railway["deploy"]["healthcheckPath"], "/health")
        self.assertIn("EXPOSE 8080", dockerfile)

    def test_always_binds_fixed_panel_port_8080(self):
        for port_value in (None, "8080", "49152", "$PORT", "70000"):
            with self.subTest(port=port_value):
                result, args = self.run_entrypoint(port_value)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    args,
                    ["-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"],
                )
                self.assertIn("0.0.0.0:8080", result.stdout)



if __name__ == "__main__":
    unittest.main()
