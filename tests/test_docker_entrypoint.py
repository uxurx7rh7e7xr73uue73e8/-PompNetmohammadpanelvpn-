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
        self.assertIn("RUN chmod 0755 /app/docker-entrypoint.sh", dockerfile)
        self.assertNotIn("cat > /app/docker-entrypoint.sh", dockerfile)
        self.assertEqual(railway["deploy"]["startCommand"], "sh ./docker-entrypoint.sh")
        self.assertEqual(railway["deploy"]["healthcheckPath"], "/health")
        self.assertIn("EXPOSE 8080", dockerfile)

    def test_caddy_routes_native_xhttp_to_private_xray_ports(self):
        caddy = (ROOT / "Caddyfile").read_text(encoding="utf-8")
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("handle /xhttp-packet-up*", caddy)
        self.assertIn("reverse_proxy h2c://app:10002", caddy)
        self.assertIn("handle /xhttp-stream-up*", caddy)
        self.assertIn("reverse_proxy h2c://app:10003", caddy)
        self.assertIn('      - "10002"', compose)
        self.assertIn('      - "10003"', compose)
        self.assertNotIn('"10002:10002"', compose)
        self.assertNotIn('"10003:10003"', compose)

    def test_uses_valid_host_port_and_falls_back_safely(self):
        cases = ((None, "8080"), ("8080", "8080"), ("49152", "49152"), ("$PORT", "8080"), ("70000", "8080"), ("0", "8080"), ("abc", "8080"))
        for port_value, expected_port in cases:
            with self.subTest(port=port_value):
                result, args = self.run_entrypoint(port_value)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    args,
                    ["-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", expected_port],
                )
                self.assertIn(f"0.0.0.0:{expected_port}", result.stdout)



if __name__ == "__main__":
    unittest.main()
