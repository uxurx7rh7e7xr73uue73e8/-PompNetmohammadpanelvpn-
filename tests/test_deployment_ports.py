"""Deployment port contract for the VPS Docker Compose topology."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DeploymentPortTests(unittest.TestCase):
    def test_panel_is_published_on_tcp_8080(self):
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        env = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn('"\u0024{PANEL_HTTP_PORT:-8080}:8080/tcp"', compose)
        self.assertIn('PORT: "8080"', compose)
        self.assertIn("PANEL_HTTP_PORT=8080", env)

    def test_tls_and_vpn_transport_ports_are_distinct(self):
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        caddy = (ROOT / "Caddyfile").read_text(encoding="utf-8")
        self.assertIn('"443:443"', compose)
        self.assertIn('"\u0024{HYSTERIA2_PUBLIC_PORT:-443}:\u0024{HYSTERIA2_LISTEN_PORT:-8444}/udp"', compose)
        self.assertIn('"\u0024{TUIC_PUBLIC_PORT:-8445}:\u0024{TUIC_LISTEN_PORT:-8445}/udp"', compose)
        self.assertIn("reverse_proxy app:8080", caddy)


if __name__ == "__main__":
    unittest.main()
