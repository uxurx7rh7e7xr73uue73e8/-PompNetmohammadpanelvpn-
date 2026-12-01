import os
import unittest

os.environ.setdefault("ADMIN_USERNAME", "ci-admin")
os.environ.setdefault("ADMIN_PASSWORD", "CI-Only-Test-Password-123")
os.environ.setdefault("SECRET_KEY", "ci-only-secret-key-never-use-in-production")
os.environ.setdefault("DATA_DIR", "/tmp/pompnet-ci-data")

from fastapi.testclient import TestClient
from main import (app, PROTOCOLS, generate_config_link, generate_config_label, LINKS,
                  is_link_allowed, generate_clash_meta_yaml, generate_singbox_json, IRAN_TZ)
from datetime import datetime, timedelta


class PanelSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health_endpoint(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json().get("status"), "ok")

    def test_login_page_has_brand_and_creator_credit(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn("POMP NET MOHAMMAD", response.text)
        self.assertIn("کدنویسی شده توسط", response.text)
        self.assertIn("آقا محمد", response.text)
        self.assertIn('value="ADMIN_tanel9990"', response.text)
        self.assertNotIn('value="Technamooz"', response.text)

    def test_auto_config_names_are_distinctive_and_collision_checked(self):
        original = dict(LINKS)
        try:
            LINKS.clear()
            first = generate_config_label()
            LINKS["existing-test-id"] = {"label": first}
            second = generate_config_label()
            self.assertTrue(first.startswith("👑 POMP NET • "))
            self.assertTrue(second.startswith("👑 POMP NET • "))
            self.assertNotEqual(first, second)
        finally:
            LINKS.clear()
            LINKS.update(original)
    def test_login_art_asset_is_served(self):
        response = self.client.get("/assets/pompnet-login.svg")
        self.assertEqual(response.status_code, 200)
        self.assertIn("image/svg+xml", response.headers.get("content-type", ""))
        self.assertIn("<svg", response.text)

    def test_dashboard_uses_only_pomp_net_brand_and_contacts(self):
        from pages import DASHBOARD_HTML

        dashboard = DASHBOARD_HTML.lower()
        self.assertNotIn("technamooz", dashboard)
        self.assertNotIn("amirparsa", dashboard)
        self.assertNotIn("x.com/technamooz", dashboard)
        self.assertNotIn("technamooz.ir", dashboard)
        self.assertIn("chat.whatsapp.com/fj15hgxzpjc4mvmd e3fkbn".replace(" ", ""), dashboard)
        self.assertIn("https://t.me/pompnet", dashboard)
        self.assertIn("https://github.com/uxurx7rh7e7xr73uue73e8", dashboard)

    def test_demo_route_is_disabled_by_default(self):
        response = self.client.get("/demo", follow_redirects=False)
        self.assertEqual(response.status_code, 404)

    def test_demo_route_uses_real_login_when_enabled(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {"POMP_DEMO_MODE": "1"}):
            response = self.client.get("/demo", follow_redirects=False)
        self.assertEqual(response.status_code, 307)
        self.assertEqual(response.headers.get("location"), "/login")

    def test_subscription_routes_are_registered(self):
        paths = {route.path for route in app.routes}
        self.assertIn("/sub/{uuid}", paths)
        self.assertIn("/portal/{uuid}", paths)

    def test_all_real_protocol_handlers_are_registered(self):
        paths = {route.path for route in app.routes}
        self.assertEqual(
            set(PROTOCOLS),
            {"vless-ws", "trojan-ws", "xhttp-packet-up", "xhttp-stream-up"},
        )
        self.assertIn("/ws/{uuid}", paths)
        self.assertIn("/trojan/{uuid}", paths)
        self.assertIn("/xhttp-siz10/{mode}/{uuid}/{session_id}", paths)
        self.assertIn("/xhttp-siz10/packet-up/{uuid}/{session_id}/{seq}", paths)
        self.assertIn("/xhttp-siz10/stream-up/{uuid}/{session_id}", paths)


    def test_expiry_volume_and_disabled_state_are_enforced(self):
        base = {"active": True, "expires_at": None, "limit_bytes": 100, "used_bytes": 99}
        self.assertTrue(is_link_allowed(base))
        self.assertFalse(is_link_allowed({**base, "used_bytes": 100}))
        self.assertFalse(is_link_allowed({**base, "active": False}))
        expired_at = (datetime.now(IRAN_TZ) - timedelta(days=1)).isoformat()
        self.assertFalse(is_link_allowed({**base, "expires_at": expired_at}))

    def test_clash_and_singbox_exports_cover_all_supported_protocols(self):
        uid = "12345678-1234-5678-1234-567812345678"
        entries = [
            (uid, {"label": f"POMP-{protocol}", "protocol": protocol, "port": 443,
                   "fingerprint": "chrome", "clean_ip": ""})
            for protocol in PROTOCOLS
        ]
        clash = generate_clash_meta_yaml(entries, "panel.example.com")
        singbox = generate_singbox_json(entries, "panel.example.com")
        for protocol in PROTOCOLS:
            self.assertIn(f"POMP-{protocol}", clash)
            self.assertIn(f"POMP-{protocol}", str(singbox))
        self.assertEqual(len(singbox["outbounds"]) - 3, len(PROTOCOLS))

    def test_protocol_links_use_public_tls_port_and_expected_transport(self):
        from urllib.parse import parse_qs, urlsplit

        uid = "12345678-1234-5678-1234-567812345678"
        expected = {
            "vless-ws": ("vless", "ws", f"/ws/{uid}"),
            "trojan-ws": ("trojan", "ws", f"/ws/{uid}"),
            "xhttp-packet-up": ("vless", "xhttp", f"/xhttp-siz10/packet-up/{uid}"),
            "xhttp-stream-up": ("vless", "xhttp", f"/xhttp-siz10/stream-up/{uid}"),
        }
        for protocol, (scheme, transport, path) in expected.items():
            with self.subTest(protocol=protocol):
                link = generate_config_link(uid, "panel.example.com", protocol=protocol)
                parsed = urlsplit(link)
                query = parse_qs(parsed.query)
                self.assertEqual(parsed.scheme, scheme)
                self.assertEqual(parsed.port, 443)
                self.assertEqual(query.get("type", [None])[0], transport)
                self.assertEqual(query.get("path", [None])[0], path)
                self.assertIn("POMP", parsed.fragment.upper())


if __name__ == "__main__":
    unittest.main(verbosity=2)
