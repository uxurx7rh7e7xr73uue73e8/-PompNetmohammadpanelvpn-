import os
import unittest

os.environ.setdefault("ADMIN_USERNAME", "ci-admin")
os.environ.setdefault("ADMIN_PASSWORD", "CI-Only-Test-Password-123")
os.environ.setdefault("SECRET_KEY", "ci-only-secret-key-never-use-in-production")
os.environ.setdefault("DATA_DIR", "/tmp/pompnet-ci-data")

from fastapi.testclient import TestClient
from main import app, PROTOCOLS, generate_config_link, generate_config_label, LINKS


class PanelSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_admin_bootstrap_uses_configured_password_and_reports_setup_state(self):
        from main import AUTH, ADMIN_USERNAME, ADMIN_PASSWORD, verify_password

        self.assertEqual(ADMIN_USERNAME, os.environ.get("ADMIN_USERNAME", "ADMIN_tanel9990"))
        self.assertTrue(ADMIN_PASSWORD)
        self.assertTrue(verify_password(ADMIN_PASSWORD, AUTH["password_hash"]))
        self.assertGreaterEqual(len(ADMIN_PASSWORD), 12)
        self.assertFalse(self.client.get("/api/auth-status").json()["setup_required"])

    def test_first_run_setup_saves_a_permanent_password_hash(self):
        from main import AUTH, LOGIN_CAPTCHAS, hash_password, verify_password
        from unittest.mock import AsyncMock, patch
        original = dict(AUTH)
        captcha_id = "ci-first-run-setup"
        LOGIN_CAPTCHAS[captcha_id] = ("A2BCD", __import__("time").time() + 60)
        try:
            AUTH["password_hash"] = ""
            with patch("main.save_state", new=AsyncMock()):
                response = self.client.post("/api/setup-admin", json={
                    "username": "ci-first-owner",
                    "password": "CI-First-Run-Password-123",
                    "confirm_password": "CI-First-Run-Password-123",
                    "captcha_id": captcha_id,
                    "captcha_code": "A2BCD",
                })
            self.assertEqual(response.status_code, 200, response.text)
            self.assertTrue(verify_password("CI-First-Run-Password-123", AUTH["password_hash"]))
            self.assertEqual(AUTH["username"], "ci-first-owner")
            self.assertFalse(self.client.get("/api/auth-status").json()["setup_required"])
        finally:
            AUTH.clear()
            AUTH.update(original)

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
        self.assertIn('id="username" value=""', response.text)
        self.assertNotIn('value="ADMIN_tanel9990"', response.text)
        self.assertNotIn('value="Technamooz"', response.text)

    def test_login_first_run_welcome_gate_and_setup_form_are_present(self):
        from pages import LOGIN_HTML
        self.assertIn('id="welcome-gate"', LOGIN_HTML)
        self.assertIn('id="enter-panel-btn"', LOGIN_HTML)
        self.assertIn('id="setup-form"', LOGIN_HTML)
        self.assertIn('/api/setup-admin', LOGIN_HTML)
        self.assertIn('id="login-form" hidden', LOGIN_HTML)

    def test_login_branding_and_manual_username_entry(self):
        from pages import LOGIN_HTML

        self.assertIn("محمد پمپ نت", LOGIN_HTML)
        self.assertIn('id="username" value=""', LOGIN_HTML)
        self.assertNotIn('value="ADMIN_tanel9990"', LOGIN_HTML)
        self.assertIn("دسترسی اختصاصی مدیر", LOGIN_HTML)
        self.assertNotIn('onclick="fillDefaults()"', LOGIN_HTML)

    def test_dashboard_owner_banner_and_subscription_credit_are_present(self):
        from pages import DASHBOARD_HTML, get_public_page_html

        self.assertIn("pomp-owner-banner", DASHBOARD_HTML)
        self.assertIn("کدنویسی شده توسط تیم", DASHBOARD_HTML)
        self.assertIn("مالک رسمی تیم", DASHBOARD_HTML)
        public_page = get_public_page_html("test-sub-key")
        self.assertIn("sub-owner-credit", public_page)
        self.assertIn("آقا محمد", public_page)

    def test_new_dashboard_modules_and_branding_are_present(self):
        from pages import LOGIN_HTML, DASHBOARD_HTML

        self.assertIn("دسترسی اختصاصی مدیر", LOGIN_HTML)
        self.assertIn('data-pg="support-project"', DASHBOARD_HTML)
        self.assertIn('data-pg="representatives"', DASHBOARD_HTML)
        self.assertIn('data-pg="news"', DASHBOARD_HTML)
        self.assertIn("آینده را با کیفیت می‌سازیم", DASHBOARD_HTML)
        self.assertIn("POMP_SUPPORT_CARD_NUMBER", DASHBOARD_HTML)
        self.assertIn("loadRepresentatives", DASHBOARD_HTML)

    def test_representative_and_support_api_routes_are_registered(self):
        from main import app

        paths = {route.path for route in app.routes}
        self.assertIn("/api/support-info", paths)
        self.assertIn("/api/representatives", paths)
        self.assertIn("/api/representatives/{rep_id}", paths)

    def test_representative_records_can_be_created_updated_and_deleted(self):
        from main import app, require_auth

        app.dependency_overrides[require_auth] = lambda: "ci-admin"
        try:
            created = self.client.post("/api/representatives", json={
                "name": "CI Test Representative",
                "phone": "0000000000",
                "city": "Test City",
                "commission": 12.5,
                "note": "temporary smoke-test record",
            })
            self.assertEqual(created.status_code, 200)
            rep_id = created.json()["representative"]["id"]

            listed = self.client.get("/api/representatives")
            self.assertEqual(listed.status_code, 200)
            self.assertTrue(any(item["id"] == rep_id for item in listed.json()["representatives"]))

            updated = self.client.patch(f"/api/representatives/{rep_id}", json={"status": "active"})
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.json()["representative"]["status"], "active")

            deleted = self.client.delete(f"/api/representatives/{rep_id}")
            self.assertEqual(deleted.status_code, 200)
        finally:
            app.dependency_overrides.pop(require_auth, None)

    def test_news_management_routes_are_registered_and_protected(self):
        from main import app, require_auth
        paths = {route.path for route in app.routes}
        self.assertIn('/api/admin/news', paths)
        self.assertIn('/api/admin/news/{news_id}', paths)
        self.assertIn('/api/representatives/{rep_id}/credentials', paths)
        self.assertIn('/api/representative/login', paths)
        self.assertIn('/representative/login', paths)
        self.assertIn('/representative', paths)
        app.dependency_overrides[require_auth] = lambda: 'ci-admin'
        try:
            archive = self.client.get('/api/admin/news')
            self.assertEqual(archive.status_code, 200)
            self.assertTrue(archive.json().get('read_only'))
            self.assertEqual(self.client.post('/api/admin/news', json={'title':'CI News Test','content':'This is a test announcement.'}).status_code, 403)
            self.assertEqual(self.client.patch('/api/admin/news/pompnet-news-free-not-for-sale', json={'title':'changed'}).status_code, 403)
            self.assertEqual(self.client.delete('/api/admin/news/pompnet-news-free-not-for-sale').status_code, 403)
            public_titles = [x['title'] for x in self.client.get('/api/news').json()['news']]
            self.assertIn('POMP NET MOHAMMAD رایگان است؛ نه برای فروش', public_titles)
        finally:
            app.dependency_overrides.pop(require_auth, None)

    def test_representative_account_is_independent_and_password_hash_is_hidden(self):
        from main import app, require_auth, REPRESENTATIVES
        app.dependency_overrides[require_auth] = lambda: 'ci-admin'
        rep_id = None
        try:
            created = self.client.post('/api/representatives', json={'name':'CI Partner','commission':5})
            self.assertEqual(created.status_code, 200)
            rep_id = created.json()['representative']['id']
            self.client.patch('/api/representatives/' + rep_id, json={'status':'active'})
            provisioned = self.client.post('/api/representatives/' + rep_id + '/credentials', json={'username':'ci_partner'})
            self.assertEqual(provisioned.status_code, 200)
            credentials = provisioned.json()
            self.assertTrue(credentials['temporary_password'])
            listed = self.client.get('/api/representatives').json()['representatives']
            self.assertNotIn('password_hash', next(x for x in listed if x['id'] == rep_id))
            app.dependency_overrides.pop(require_auth, None)
            login = self.client.post('/api/representative/login', json={'username':credentials['username'],'password':credentials['temporary_password']})
            self.assertEqual(login.status_code, 200)
            me = self.client.get('/api/representative/me')
            self.assertEqual(me.status_code, 200)
            self.assertEqual(me.json()['representative']['id'], rep_id)
        finally:
            app.dependency_overrides.pop(require_auth, None)
            if rep_id: REPRESENTATIVES.pop(rep_id, None)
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

    def test_browser_subscription_link_opens_branded_portal_but_client_gets_profile(self):
        uid = "sub-browser-portal-test"
        original = LINKS.get(uid)
        LINKS[uid] = {
            "label": "POMP NET PORTAL TEST", "active": True, "created_at": "2026-01-01T00:00:00",
            "used_bytes": 0, "limit_bytes": 1024 * 1024, "expires_at": None,
            "protocol": "vless-ws", "fingerprint": "chrome", "alpn": "http/1.1",
            "port": 443, "clean_ip": "", "ip_limit": 0, "speed_limit_bytes": 0,
        }
        try:
            browser = self.client.get(f"/sub/{uid}", headers={"accept": "text/html"}, follow_redirects=False)
            self.assertEqual(browser.status_code, 307)
            self.assertEqual(browser.headers.get("location"), f"/portal/{uid}")
            client = self.client.get(f"/sub/{uid}", headers={"accept": "text/plain"})
            self.assertEqual(client.status_code, 200)
            self.assertTrue(client.text)
        finally:
            if original is None:
                LINKS.pop(uid, None)
            else:
                LINKS[uid] = original

    def test_single_subscription_is_live_protocol_aware_and_not_cached(self):
        import base64
        uid = "sub-live-test-0001"
        original = LINKS.get(uid)
        LINKS[uid] = {
            "label": "POMP NET LIVE TEST", "active": True, "created_at": "2026-01-01T00:00:00",
            "used_bytes": 1234, "limit_bytes": 1024 * 1024, "expires_at": None,
            "protocol": "trojan-ws", "fingerprint": "chrome", "alpn": "http/1.1",
            "port": 443, "clean_ip": "", "ip_limit": 0, "speed_limit_bytes": 0,
        }
        try:
            response = self.client.get(f"/sub/{uid}", headers={"host": "panel.example.com"})
            self.assertEqual(response.status_code, 200)
            decoded = base64.b64decode(response.text).decode()
            self.assertTrue(decoded.startswith("trojan://"))
            self.assertIn("Cache-Control", response.headers)
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertIn("profile-web-page-url", response.headers)
        finally:
            if original is None:
                LINKS.pop(uid, None)
            else:
                LINKS[uid] = original

    def test_single_subscription_rejects_disabled_or_expired_links(self):
        from datetime import datetime, timedelta, timezone
        uid = "sub-live-test-0002"
        original = LINKS.get(uid)
        base = {
            "label": "POMP NET TEST", "active": True, "created_at": "2026-01-01T00:00:00",
            "used_bytes": 0, "limit_bytes": 0, "expires_at": None,
            "protocol": "vless-ws", "fingerprint": "chrome", "alpn": "http/1.1",
            "port": 443, "clean_ip": "", "ip_limit": 0, "speed_limit_bytes": 0,
        }
        try:
            LINKS[uid] = {**base, "active": False}
            self.assertEqual(self.client.get(f"/sub/{uid}").status_code, 404)
            LINKS[uid] = {**base, "expires_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()}
            self.assertEqual(self.client.get(f"/sub/{uid}").status_code, 404)
        finally:
            if original is None:
                LINKS.pop(uid, None)
            else:
                LINKS[uid] = original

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
