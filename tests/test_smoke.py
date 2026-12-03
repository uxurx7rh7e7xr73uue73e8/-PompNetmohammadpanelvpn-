import json
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

os.environ.setdefault("ADMIN_USERNAME", "ci-admin")
os.environ.setdefault("ADMIN_PASSWORD", "CI-Only-Test-Password-123")
os.environ.setdefault("SECRET_KEY", "ci-only-secret-key-never-use-in-production")
os.environ.setdefault("DATA_DIR", "/tmp/pompnet-ci-data")

from fastapi.testclient import TestClient
from main import app, PROTOCOLS, generate_config_link, generate_config_label, generate_clash_meta_yaml, generate_singbox_json, LINKS


class PanelSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_admin_bootstrap_uses_configured_or_generated_private_password(self):
        from main import AUTH, INITIAL_ADMIN_PASSWORD, ADMIN_USERNAME, verify_password

        self.assertEqual(ADMIN_USERNAME, os.environ.get("ADMIN_USERNAME", "ADMIN_tanel9990"))
        self.assertTrue(INITIAL_ADMIN_PASSWORD)
        self.assertTrue(verify_password(INITIAL_ADMIN_PASSWORD, AUTH["password_hash"]))
        self.assertGreaterEqual(len(INITIAL_ADMIN_PASSWORD), 12)

    def test_health_endpoint(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json().get("status"), "ok")

    def test_configured_public_domain_is_used_for_generated_links(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from main import get_host

        request = SimpleNamespace(headers={"host": "attacker.invalid:443"})
        with patch.dict(os.environ, {"PANEL_DOMAIN": "https://panel.pompnet.example:443"}):
            self.assertEqual(get_host(request), "panel.pompnet.example")

    def test_allowlisted_custom_domain_overrides_configured_fallback(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from main import get_host

        request = SimpleNamespace(headers={"host": "sub.pompnet.example:443"})
        with patch.dict(os.environ, {
            "PANEL_DOMAIN": "panel.pompnet.example",
            "ALLOWED_PUBLIC_HOSTS": "panel.pompnet.example,sub.pompnet.example",
        }):
            # ALLOWED_PUBLIC_HOSTS is loaded at process startup; verify the
            # runtime allow-list is honored without trusting arbitrary hosts.
            import main
            old_hosts = set(main.ALLOWED_PUBLIC_HOSTS)
            try:
                main.ALLOWED_PUBLIC_HOSTS = {"panel.pompnet.example", "sub.pompnet.example"}
                self.assertEqual(get_host(request), "sub.pompnet.example")
                attacker = SimpleNamespace(headers={"host": "attacker.invalid"})
                self.assertEqual(get_host(attacker), "panel.pompnet.example")
            finally:
                main.ALLOWED_PUBLIC_HOSTS = old_hosts

    def test_public_domain_normalizer_rejects_malformed_hosts(self):
        from main import _normalize_public_host

        self.assertEqual(_normalize_public_host("panel.example.com:443"), "panel.example.com")
        self.assertEqual(_normalize_public_host("https://panel.example.com/path"), "panel.example.com")
        self.assertEqual(_normalize_public_host("bad host.example"), "")
        self.assertEqual(_normalize_public_host(""), "")

    def test_optional_bootstrap_secret_is_supported_without_committing_it(self):
        from pathlib import Path
        source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
        self.assertIn('POMP_SETUP_PASSWORD = os.environ.get("POMP_SETUP_PASSWORD"', source)
        self.assertIn('ADMIN_PASSWORD or POMP_SETUP_PASSWORD or secrets.token_urlsafe(18)', source)
        self.assertIn('not ADMIN_PASSWORD and not POMP_SETUP_PASSWORD', source)

    def test_first_run_password_setup_is_server_side_and_persistent(self):
        import main
        from pathlib import Path
        from main import app, verify_password

        old_values = {
            "username": main.AUTH["username"],
            "password_hash": main.AUTH["password_hash"],
            "setup_completed": main.ADMIN_SETUP_COMPLETED,
            "data_dir": main.DATA_DIR,
            "data_file": main.DATA_FILE,
            "bootstrap_file": main.INITIAL_CREDENTIALS_FILE,
        }
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                main.DATA_DIR = Path(temp_dir)
                main.DATA_FILE = main.DATA_DIR / "technamooz_state.json"
                main.INITIAL_CREDENTIALS_FILE = main.DATA_DIR / "INITIAL_ADMIN_CREDENTIALS.txt"
                main.INITIAL_CREDENTIALS_FILE.write_text("one-time bootstrap", encoding="utf-8")
                main.AUTH["username"] = "bootstrap-admin"
                main.AUTH["password_hash"] = main.hash_password("One-Time-Bootstrap-Password")
                main.ADMIN_SETUP_COMPLETED = False

                response = self.client.post("/api/auth/initialize", json={
                    "bootstrap_password": "One-Time-Bootstrap-Password",
                    "username": "permanent-admin",
                    "new_password": "Permanent-Panel-Password-123",
                })
                self.assertEqual(response.status_code, 200, response.text)
                self.assertTrue(main.ADMIN_SETUP_COMPLETED)
                self.assertEqual(main.AUTH["username"], "permanent-admin")
                self.assertTrue(verify_password("Permanent-Panel-Password-123", main.AUTH["password_hash"]))
                self.assertFalse(main.INITIAL_CREDENTIALS_FILE.exists())
                saved = json.loads(main.DATA_FILE.read_text(encoding="utf-8"))
                self.assertTrue(saved["admin_setup_completed"])
                self.assertEqual(saved["username"], "permanent-admin")
                self.assertEqual(
                    self.client.post("/api/auth/initialize", json={
                        "bootstrap_password": "One-Time-Bootstrap-Password",
                        "username": "attacker",
                        "new_password": "Another-Panel-Password-123",
                    }).status_code,
                    409,
                )
        finally:
            main.AUTH["username"] = old_values["username"]
            main.AUTH["password_hash"] = old_values["password_hash"]
            main.ADMIN_SETUP_COMPLETED = old_values["setup_completed"]
            main.DATA_DIR = old_values["data_dir"]
            main.DATA_FILE = old_values["data_file"]
            main.INITIAL_CREDENTIALS_FILE = old_values["bootstrap_file"]


        from main import app
        from pages import LOGIN_HTML
        paths = {route.path for route in app.routes}
        self.assertIn('/api/auth/status', paths)
        self.assertIn('/api/auth/initialize', paths)
        self.assertIn('admin_setup_completed', (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8'))
        self.assertIn('INITIAL_CREDENTIALS_FILE.unlink', (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8'))
        self.assertIn('id="welcome-screen"', LOGIN_HTML)
        self.assertIn('id="setup-form"', LOGIN_HTML)
        self.assertIn("fetch('/api/auth/initialize'", LOGIN_HTML)
        self.assertIn("fetch('/api/login'", LOGIN_HTML)

    def test_login_returns_direct_credentials_form_after_first_setup(self):
        from unittest.mock import patch
        with patch("main.ADMIN_SETUP_COMPLETED", True):
            response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn('<section class="pomp-welcome" id="welcome-screen" hidden>', response.text)
        self.assertIn('<form id="login-form">', response.text)
        self.assertNotIn('<form id="login-form" hidden>', response.text)

    def test_login_shows_welcome_gate_before_first_setup(self):
        from unittest.mock import patch
        with patch("main.ADMIN_SETUP_COMPLETED", False):
            response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn('<section class="pomp-welcome" id="welcome-screen">', response.text)
        self.assertIn('<form id="login-form" hidden>', response.text)

    def test_login_page_has_brand_and_creator_credit(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn("POMP NET MOHAMMAD", response.text)
        self.assertIn("کدنویسی شده توسط", response.text)
        self.assertIn("آقا محمد", response.text)
        self.assertIn('id="welcome-screen"', response.text)
        self.assertIn('id="enter-panel-btn"', response.text)
        self.assertIn('id="setup-form"', response.text)
        self.assertIn("/api/auth/initialize", response.text)
        self.assertIn('id="username" value=""', response.text)
        self.assertNotIn('value="ADMIN_tanel9990"', response.text)
        self.assertNotIn('value="Technamooz"', response.text)

    def test_login_branding_and_manual_username_entry(self):
        from pages import LOGIN_HTML

        self.assertIn("POMP NET MOHAMMAD", LOGIN_HTML)
        self.assertIn('id="welcome-screen"', LOGIN_HTML)
        self.assertIn('id="enter-panel-btn"', LOGIN_HTML)
        self.assertIn('id="setup-form"', LOGIN_HTML)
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
        self.assertIn("POMP NET MOHAMMAD", DASHBOARD_HTML)
        self.assertIn("شماره کارت هنوز تنظیم نشده", DASHBOARD_HTML)
        self.assertIn("loadRepresentatives", DASHBOARD_HTML)
        for section in ("telegram", "support-project", "representatives", "news", "support", "inbounds"):
            self.assertIn('id="pg-' + section + '"', DASHBOARD_HTML)
        self.assertIn('id="tg-token"', DASHBOARD_HTML)
        self.assertIn('id="representative-form"', DASHBOARD_HTML)
        self.assertNotIn('id="news-form"', DASHBOARD_HTML)
        self.assertIn('id="support-card-number"', DASHBOARD_HTML)
        self.assertIn('آرشیو رسمی فقط‌خواندنی', DASHBOARD_HTML)
        self.assertIn('شماره کارت قفل‌شده', DASHBOARD_HTML)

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

    def test_news_api_is_locked_to_admin_and_public_feed_is_read_only(self):
        from main import app
        paths = {route.path for route in app.routes}
        self.assertIn('/api/admin/news', paths)
        self.assertIn('/api/admin/news/{news_id}', paths)
        # No admin cookie: every mutation/list endpoint must reject the caller.
        self.assertEqual(self.client.get('/api/admin/news').status_code, 401)
        self.assertEqual(self.client.post('/api/admin/news', json={'title':'Public injection','content':'This must not be accepted'}).status_code, 401)
        self.assertEqual(self.client.patch('/api/admin/news/not-real', json={'title':'Injected'}).status_code, 401)
        self.assertEqual(self.client.delete('/api/admin/news/not-real').status_code, 401)
        # The representative session is separate and cannot authorize admin news writes.
        from main import require_rep_auth
        app.dependency_overrides[require_rep_auth] = lambda: {'id':'rep-ci','permissions':['profile','news']}
        try:
            self.assertEqual(self.client.post('/api/admin/news', json={'title':'Representative injection','content':'Must be blocked'}).status_code, 401)
        finally:
            app.dependency_overrides.pop(require_rep_auth, None)

    def test_support_card_info_is_public_but_card_writes_are_locked_for_everyone(self):
        from main import app, require_auth
        public = self.client.get('/api/support-info')
        self.assertEqual(public.status_code, 200)
        self.assertIn('cardholder', public.json())
        self.assertEqual(self.client.post('/api/admin/support-card', json={'card_number':'1234567812345678'}).status_code, 401)
        app.dependency_overrides[require_auth] = lambda: 'ci-admin'
        try:
            saved = self.client.post('/api/admin/support-card', json={'card_number':'1234567812345678'})
            self.assertEqual(saved.status_code, 403)
            self.assertIn('قفل است', saved.json()['detail'])
        finally:
            app.dependency_overrides.pop(require_auth, None)

    def test_news_management_routes_are_registered_and_protected(self):
        from main import app, require_auth, NEWS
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
            before = dict(NEWS)
            created = self.client.post('/api/admin/news', json={'title':'CI News Test','category':'تست','content':'This must be blocked.'})
            self.assertEqual(created.status_code, 403)
            edited = self.client.patch('/api/admin/news/pompnet-news-free-not-for-sale', json={'title':'Injected title'})
            self.assertEqual(edited.status_code, 403)
            deleted = self.client.delete('/api/admin/news/pompnet-news-free-not-for-sale')
            self.assertEqual(deleted.status_code, 403)
            self.assertEqual(NEWS, before)
            from pathlib import Path
            source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
            self.assertIn('POMP NET MOHAMMAD رایگان است؛ نه برای فروش', source)
            self.assertIn('pompnet-news-free-not-for-sale', source)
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
            premium_marks = ("👑", "🪐", "⚡", "💎", "🛡️", "🔮", "🌌", "🛰️", "🦅", "♛")
            self.assertTrue(first.startswith(premium_marks))
            self.assertTrue(second.startswith(premium_marks))
            self.assertIn("MOHAMMAD POMP NET", first)
            self.assertIn("MOHAMMAD POMP NET", second)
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
        self.assertIn("https://t.me/novatunneli", dashboard)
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

    def test_password_protected_group_subscription_opens_portal_in_browser(self):
        from main import SUBS, hash_password
        key = "sub-group-browser-portal-test"
        original = SUBS.get("ci-group-browser-portal")
        SUBS["ci-group-browser-portal"] = {
            "uuid_key": key, "name": "POMP NET TEST", "link_ids": [],
            "password_hash": hash_password("CI-Group-Password-123"),
        }
        try:
            browser = self.client.get(f"/sub-group/{key}", headers={"accept": "text/html"}, follow_redirects=False)
            self.assertEqual(browser.status_code, 307)
            self.assertEqual(browser.headers.get("location"), f"/p/{key}")
            portal = self.client.get(f"/p/{key}")
            self.assertEqual(portal.status_code, 200)
            self.assertIn("POMP NET", portal.text)
        finally:
            if original is None:
                SUBS.pop("ci-group-browser-portal", None)
            else:
                SUBS["ci-group-browser-portal"] = original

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
            portal = self.client.get(f"/portal/{uid}")
            self.assertEqual(portal.status_code, 200)
            self.assertIn("POMP NET MOHAMMAD", portal.text)
            self.assertIn("POMP NET MOHAMMAD", portal.text)
            self.assertNotIn("JINX", portal.text.upper())
            self.assertIn("کپی لینک ساب", portal.text)
            import main
            old_allowed_hosts = set(main.ALLOWED_PUBLIC_HOSTS)
            main.ALLOWED_PUBLIC_HOSTS = old_allowed_hosts | {"panel.example.com"}
            try:
                data = self.client.get(f"/api/public/sub/{uid}", headers={"host": "panel.example.com"})
            finally:
                main.ALLOWED_PUBLIC_HOSTS = old_allowed_hosts
            self.assertEqual(data.status_code, 200)
            payload = data.json()
            self.assertTrue(payload.get("is_single"))
            self.assertEqual(payload["sub_url"], f"https://panel.example.com:443/sub/{uid}")
            self.assertEqual(payload["links"][0]["sub_url"], f"https://panel.example.com:443/sub/{uid}")
            self.assertEqual(len(payload.get("links", [])), 1)
            self.assertTrue(payload["links"][0]["vless_link"].startswith("vless://"))
            client = self.client.get(f"/sub/{uid}", headers={"accept": "text/plain"})
            self.assertEqual(client.status_code, 200)
            self.assertTrue(client.text)
        finally:
            if original is None:
                LINKS.pop(uid, None)
            else:
                LINKS[uid] = original

    def test_single_public_portal_marks_expired_config_inactive_and_hides_uri(self):
        from datetime import datetime, timedelta
        uid = "sub-expired-public-portal-test"
        original = LINKS.get(uid)
        LINKS[uid] = {
            "label": "EXPIRED POMP NET TEST", "active": True, "created_at": "2026-01-01T00:00:00",
            "used_bytes": 100, "limit_bytes": 1024, "expires_at": (datetime.now() - timedelta(days=1)).isoformat(),
            "protocol": "vless-ws", "fingerprint": "chrome", "alpn": "http/1.1",
            "port": 443, "clean_ip": "", "ip_limit": 0, "speed_limit_bytes": 0,
        }
        try:
            response = self.client.get(f"/api/public/sub/{uid}")
            self.assertEqual(response.status_code, 200)
            item = response.json()["links"][0]
            self.assertFalse(item["active"])
            self.assertEqual(item["vless_link"], "")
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
            {"vless-ws", "vmess-ws", "trojan-ws", "xhttp-packet-up", "xhttp-stream-up", "vless-grpc", "vless-reality", "hysteria2", "tuic"},
        )
        self.assertIn("/ws/{uuid}", paths)
        self.assertIn("/trojan/{uuid}", paths)
        self.assertIn("/xray/vless/{uid}", paths)
        self.assertIn("/xray/trojan/{uid}", paths)
        self.assertIn("/api/xray/status", paths)
        self.assertIn("/xhttp-siz10/{mode}/{uuid}/{session_id}", paths)
        self.assertIn("/xhttp-siz10/packet-up/{uuid}/{session_id}/{seq}", paths)
        self.assertIn("/xhttp-siz10/stream-up/{uuid}/{session_id}", paths)

    def test_protocol_links_use_public_tls_port_and_expected_transport(self):
        from urllib.parse import parse_qs, urlsplit

        uid = "12345678-1234-5678-1234-567812345678"
        expected = {
            "vless-ws": ("vless", "ws", f"/xray/vless/{uid}"),
            "trojan-ws": ("trojan", "ws", f"/xray/trojan/{uid}"),
            "xhttp-packet-up": ("vless", "xhttp", "/xhttp-packet-up"),
            "xhttp-stream-up": ("vless", "xhttp", "/xhttp-stream-up"),
        }
        expected["vmess-ws"] = ("vmess", "ws", "/xray/vmess")
        for protocol, (scheme, transport, path) in expected.items():
            if protocol == "vmess-ws":
                import base64
                payload = json.loads(base64.b64decode(generate_config_link(uid, "panel.example.com", protocol=protocol).removeprefix("vmess://")))
                self.assertEqual(payload["net"], "ws")
                self.assertEqual(payload["path"], path)
                self.assertEqual(payload["tls"], "tls")
                continue
            with self.subTest(protocol=protocol):
                link = generate_config_link(uid, "panel.example.com", protocol=protocol)
                parsed = urlsplit(link)
                query = parse_qs(parsed.query)
                self.assertEqual(parsed.scheme, scheme)
                self.assertEqual(parsed.port, 443)
                self.assertEqual(query.get("type", [None])[0], transport)
                self.assertEqual(query.get("path", [None])[0], path)
                self.assertIn("POMP", parsed.fragment.upper())

        grpc = generate_config_link(uid, "panel.example.com", protocol="vless-grpc")
        grpc_query = parse_qs(urlsplit(grpc).query)
        self.assertEqual(grpc_query.get("type", [None])[0], "grpc")
        self.assertEqual(grpc_query.get("serviceName", [None])[0], "pompnet-grpc")
        with patch.dict(os.environ, {
            "REALITY_PUBLIC_KEY": "public-test-key",
            "REALITY_SHORT_ID": "a1b2c3d4",
            "REALITY_SERVER_NAME": "www.microsoft.com",
            "REALITY_PUBLIC_PORT": "8443",
        }):
            reality = generate_config_link(uid, "panel.example.com", protocol="vless-reality")
        reality_url = urlsplit(reality)
        reality_query = parse_qs(reality_url.query)
        self.assertEqual(reality_url.port, 8443)
        self.assertEqual(reality_query.get("security", [None])[0], "reality")
        self.assertEqual(reality_query.get("pbk", [None])[0], "public-test-key")
        self.assertEqual(reality_query.get("sid", [None])[0], "a1b2c3d4")

    def test_hysteria2_and_tuic_clash_meta_profiles_use_native_protocols(self):
        from urllib.parse import urlsplit
        uid_hy2 = "11111111-2222-4333-8444-555555555555"
        uid_tuic = "22222222-2222-4333-8444-555555555555"
        yaml = generate_clash_meta_yaml([
            (uid_hy2, {"protocol": "hysteria2", "label": "HY2"}),
            (uid_tuic, {"protocol": "tuic", "label": "TUIC"}),
        ], "panel.example.com")
        self.assertIn("type: hysteria2", yaml)
        self.assertIn("port: 443", yaml)
        self.assertIn('password: "' + uid_hy2 + '"', yaml)
        self.assertIn("type: tuic", yaml)
        self.assertIn("port: 8445", yaml)
        self.assertIn('uuid: "' + uid_tuic + '"', yaml)
        self.assertIn("congestion-controller: bbr", yaml)
        self.assertNotIn("network: xhttp", yaml)
        hy2_link = generate_config_link(uid_hy2, "panel.example.com", protocol="hysteria2")
        tuic_link = generate_config_link(uid_tuic, "panel.example.com", protocol="tuic")
        self.assertEqual(urlsplit(hy2_link).scheme, "hysteria2")
        self.assertEqual(urlsplit(hy2_link).port, 443)
        self.assertEqual(urlsplit(tuic_link).scheme, "tuic")
        self.assertEqual(urlsplit(tuic_link).port, 8445)
        singbox = generate_singbox_json([
            (uid_hy2, {"protocol": "hysteria2", "label": "HY2"}),
            (uid_tuic, {"protocol": "tuic", "label": "TUIC"}),
        ], "panel.example.com")
        self.assertEqual(next(x for x in singbox["outbounds"] if x["type"] == "hysteria2")["server_port"], 443)
        self.assertEqual(next(x for x in singbox["outbounds"] if x["type"] == "tuic")["server_port"], 8445)

    def test_clash_and_singbox_subscriptions_use_xray_bridge_paths(self):
        uid = "12345678-1234-5678-1234-567812345678"
        links = [
            (uid, {"protocol": "vless-ws", "label": "VLESS"}),
            ("42345678-1234-5678-1234-567812345678", {"protocol": "vmess-ws", "label": "VMess"}),
            ("22345678-1234-5678-1234-567812345678", {"protocol": "trojan-ws", "label": "Trojan"}),
            ("32345678-1234-5678-1234-567812345678", {"protocol": "xhttp-packet-up", "label": "XHTTP"}),
        ]
        clash = generate_clash_meta_yaml(links, "panel.example.com")
        singbox = json.dumps(generate_singbox_json(links, "panel.example.com"))
        self.assertIn("/xray/vless/" + uid, clash)
        self.assertIn("/xray/vmess", clash)
        self.assertIn("/xray/trojan/" + links[2][0], clash)
        self.assertIn("/xray/vless/" + uid, singbox)
        self.assertIn("/xray/vmess", singbox)
        self.assertIn("/xray/trojan/" + links[2][0], singbox)
        self.assertIn("network: xhttp", clash)
        self.assertIn('path: "/xhttp-packet-up"', clash)
        self.assertNotIn(links[3][0], singbox)
        with patch.dict(os.environ, {
            "REALITY_PUBLIC_KEY": "public-test-key",
            "REALITY_SHORT_ID": "a1b2c3d4",
            "REALITY_SERVER_NAME": "www.microsoft.com",
            "REALITY_PUBLIC_PORT": "8443",
        }):
            extended = [
                (uid, {"protocol": "vless-grpc", "label": "gRPC"}),
                ("52345678-1234-5678-1234-567812345678", {"protocol": "vless-reality", "label": "REALITY"}),
            ]
            clash_extended = generate_clash_meta_yaml(extended, "panel.example.com")
            singbox_extended = json.dumps(generate_singbox_json(extended, "panel.example.com"))
        self.assertIn("grpc-service-name: pompnet-grpc", clash_extended)
        self.assertIn("reality-opts:", clash_extended)
        self.assertIn('"type": "grpc"', singbox_extended)
        self.assertIn('"public_key": "public-test-key"', singbox_extended)

    def test_vless_header_requires_the_uuid_bound_to_the_route(self):
        import asyncio
        from relay_vless import parse_vless_header

        expected_uuid = "12345678-1234-5678-1234-567812345678"
        uuid_bytes = bytes.fromhex(expected_uuid.replace("-", ""))
        domain = b"example.com"
        header = (
            b"\x00" + uuid_bytes + b"\x00" + b"\x01"
            + (443).to_bytes(2, "big") + b"\x02"
            + bytes([len(domain)]) + domain + b"payload"
        )
        parsed = asyncio.run(parse_vless_header(header, expected_uuid))
        self.assertEqual(parsed, (1, "example.com", 443, b"payload"))

        other_uuid = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
        with self.assertRaisesRegex(ValueError, "UUID mismatch"):
            asyncio.run(parse_vless_header(header, other_uuid))


    def test_captcha_answer_is_not_exposed_in_api_or_login_dom(self):
        api = self.client.get("/api/captcha")
        self.assertEqual(api.status_code, 200)
        payload = api.json()
        self.assertIn("captcha_id", payload)
        self.assertTrue(payload.get("captcha_image", "").startswith("data:image/svg+xml;base64,"))
        self.assertNotIn("captcha_code", payload)
        login = self.client.get("/login")
        self.assertEqual(login.status_code, 200)
        self.assertIn('id="captcha-image"', login.text)
        self.assertIn("data:image/svg+xml;base64,", login.text)
        self.assertNotIn("__CAPTCHA_IMAGE__", login.text)
        self.assertNotIn("__CAPTCHA_CODE__", login.text)

    def test_runtime_capabilities_are_explicit_and_do_not_claim_vpn_connectivity(self):
        from main import app, require_auth
        app.dependency_overrides[require_auth] = lambda: "ci-admin"
        try:
            response = self.client.get("/api/runtime/capabilities")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertTrue(data["handlers"]["vless-ws"])
            self.assertTrue(data["handlers"]["trojan-ws"])
            self.assertTrue(data["handlers"]["xhttp"])
            self.assertFalse(data["xray_core"])
            self.assertFalse(data["extended_protocols"])
            self.assertFalse(data["udp_443"])
            self.assertFalse(data["external_connectivity_verified"])
        finally:
            app.dependency_overrides.pop(require_auth, None)

    def test_representative_permissions_are_enforced_and_config_scope_isolated(self):
        from unittest.mock import AsyncMock, patch
        from main import app, require_rep_auth, LINKS
        original_links = dict(LINKS)
        try:
            LINKS.clear()
            LINKS["admin-owned-test-link"] = {
                "label": "Admin-owned", "active": True, "used_bytes": 0, "limit_bytes": 0,
                "expires_at": None, "protocol": "vless-ws", "port": 443,
            }
            rep = {"id": "rep-owner-a", "name": "Partner A", "status": "active",
                   "permissions": ["profile", "configs", "subscriptions", "reports"]}
            app.dependency_overrides[require_rep_auth] = lambda: rep
            with patch("main.save_state", new=AsyncMock()):
                created = self.client.post("/api/representative/links", json={
                    "label": "Partner A private config", "protocol": "vless-ws",
                    "limit_value": 5, "limit_unit": "GB", "expires_days": 30,
                })
                self.assertEqual(created.status_code, 200, created.text)
                own_id = created.json()["uuid"]
                self.assertEqual(LINKS[own_id]["owner_rep_id"], "rep-owner-a")
                listed = self.client.get("/api/representative/links")
                self.assertEqual(listed.status_code, 200)
                listed_ids = {x["uuid"] for x in listed.json()["links"]}
                self.assertEqual(listed_ids, {own_id})

                group = self.client.post("/api/representative/subs", json={"name": "Partner A group"})
                self.assertEqual(group.status_code, 200, group.text)
                sub_id = group.json()["sub_id"]
                linked = self.client.post("/api/representative/subs/" + sub_id + "/links",
                                           json={"link_id": own_id, "action": "add"})
                self.assertEqual(linked.status_code, 200, linked.text)
                self.assertEqual(LINKS[own_id]["sub_id"], sub_id)
                self.assertEqual(self.client.get("/api/representative/subs").json()["count"], 1)

                # A second representative cannot see or mutate the first representative's resources.
                app.dependency_overrides[require_rep_auth] = lambda: {
                    "id": "rep-owner-b", "name": "Partner B", "status": "active",
                    "permissions": ["profile", "configs", "subscriptions"],
                }
                self.assertEqual(self.client.get("/api/representative/links").json()["count"], 0)
                self.assertEqual(self.client.patch("/api/representative/links/" + own_id,
                                                   json={"active": False}).status_code, 404)
                self.assertEqual(self.client.delete("/api/representative/subs/" + sub_id).status_code, 404)

                # A representative without the relevant permission is rejected by the API, not just hidden in UI.
                app.dependency_overrides[require_rep_auth] = lambda: {
                    "id": "rep-no-config", "name": "Read only", "status": "active",
                    "permissions": ["profile", "news"],
                }
                self.assertEqual(self.client.get("/api/representative/links").status_code, 403)
                self.assertEqual(self.client.post("/api/representative/subs", json={"name": "No access"}).status_code, 403)
        finally:
            app.dependency_overrides.pop(require_rep_auth, None)
            LINKS.clear()
            LINKS.update(original_links)

    def test_backup_covers_representatives_news_and_card_without_exporting_bot_token(self):
        from unittest.mock import AsyncMock, patch
        from main import app, require_auth, LINKS, SUBS, REPRESENTATIVES, NEWS, BOT_SETTINGS
        snapshots = {
            "links": dict(LINKS), "subs": dict(SUBS),
            "representatives": dict(REPRESENTATIVES), "news": dict(NEWS),
            "telegram": dict(BOT_SETTINGS),
        }
        try:
            LINKS.clear(); LINKS["backup-link"] = {"label": "backup", "active": True}
            SUBS.clear(); SUBS["backup-sub"] = {"name": "backup group", "link_ids": []}
            REPRESENTATIVES.clear(); REPRESENTATIVES["backup-rep"] = {
                "id": "backup-rep", "name": "Partner", "password_hash": "pbkdf2-hash",
                "permissions": ["profile", "configs"],
            }
            NEWS.clear(); NEWS["backup-news"] = {"id": "backup-news", "title": "News", "published": True}
            BOT_SETTINGS["token"] = "never-export-this-token"
            app.dependency_overrides[require_auth] = lambda: "ci-admin"
            with patch("main.save_state", new=AsyncMock()), patch("main._get_support_card_number", return_value="1234567812345678"):
                backup = self.client.get("/api/backup")
                self.assertEqual(backup.status_code, 200)
                payload = backup.json()
                for key in ("links", "subs", "representatives", "news"):
                    self.assertIn(key, payload)
                self.assertNotIn("support_card_number", payload)
                self.assertNotIn("token", payload["telegram"])
                self.assertNotIn("never-export-this-token", backup.text)

                # Restore must never overwrite locked news, even if an old backup contains it.
                legacy = self.client.post("/api/restore", json={
                    "links": {"legacy-link": {"label": "legacy"}},
                    "subs": {},
                    "news": {"malicious-news": {"id": "malicious-news", "title": "Injected"}},
                    "support_card_number": "9999999999999999",
                })
                self.assertEqual(legacy.status_code, 200, legacy.text)
                self.assertIn("backup-rep", REPRESENTATIVES)
                self.assertIn("backup-news", NEWS)
                self.assertNotIn("malicious-news", NEWS)
                self.assertFalse(legacy.json()["news_restored"])
                self.assertFalse(legacy.json()["support_card_restored"])

                full = self.client.post("/api/restore", json=payload)
                self.assertEqual(full.status_code, 200, full.text)
                self.assertIn("backup-rep", REPRESENTATIVES)
                self.assertIn("backup-news", NEWS)
        finally:
            app.dependency_overrides.pop(require_auth, None)
            LINKS.clear(); LINKS.update(snapshots["links"])
            SUBS.clear(); SUBS.update(snapshots["subs"])
            REPRESENTATIVES.clear(); REPRESENTATIVES.update(snapshots["representatives"])
            NEWS.clear(); NEWS.update(snapshots["news"])
            BOT_SETTINGS.clear(); BOT_SETTINGS.update(snapshots["telegram"])

    def test_representative_portal_has_real_scoped_sections(self):
        from main import app, REP_SESSIONS, REP_SESSION_COOKIE
        from fastapi.testclient import TestClient
        token = "ci-rep-portal-session"
        REP_SESSIONS[token] = ("rep-portal-test", __import__("time").time() + 600)
        try:
            response = self.client.get("/representative", cookies={REP_SESSION_COOKIE: token})
            self.assertEqual(response.status_code, 200)
            self.assertIn('id="rep-config-form"', response.text)
            self.assertIn('id="rep-sub-form"', response.text)
            self.assertIn('/api/representative/links', response.text)
            self.assertIn('/api/representative/reports', response.text)
        finally:
            REP_SESSIONS.pop(token, None)


    def test_representative_can_change_password_and_revoke_other_sessions(self):
        from unittest.mock import AsyncMock, patch
        from main import app, require_rep_auth, REPRESENTATIVES, REP_SESSIONS, hash_password, verify_password
        rep_id = "rep-password-test"
        original = REPRESENTATIVES.get(rep_id)
        current_token = "rep-current-session"
        other_token = "rep-old-session"
        rep = {
            "id": rep_id, "name": "Password Test", "status": "active",
            "password_hash": hash_password("Current-Representative-Password"),
            "permissions": ["profile"],
        }
        REPRESENTATIVES[rep_id] = dict(rep)
        REP_SESSIONS[current_token] = (rep_id, __import__("time").time() + 600)
        REP_SESSIONS[other_token] = (rep_id, __import__("time").time() + 600)
        app.dependency_overrides[require_rep_auth] = lambda: dict(REPRESENTATIVES[rep_id])
        try:
            with patch("main.save_state", new=AsyncMock()):
                response = self.client.post(
                    "/api/representative/change-password",
                    cookies={"pompnet_rep_session": current_token},
                    json={
                        "current_password": "Current-Representative-Password",
                        "new_password": "New-Representative-Password-2026",
                    },
                )
                self.assertEqual(response.status_code, 200, response.text)
                self.assertTrue(verify_password(
                    "New-Representative-Password-2026",
                    REPRESENTATIVES[rep_id]["password_hash"],
                ))
                self.assertIn(current_token, REP_SESSIONS)
                self.assertNotIn(other_token, REP_SESSIONS)
        finally:
            app.dependency_overrides.pop(require_rep_auth, None)
            REP_SESSIONS.pop(current_token, None)
            REP_SESSIONS.pop(other_token, None)
            if original is None:
                REPRESENTATIVES.pop(rep_id, None)
            else:
                REPRESENTATIVES[rep_id] = original

    def test_admin_username_is_not_disclosed_before_authentication(self):
        response = self.client.get("/api/me")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["authenticated"])
        self.assertIsNone(response.json()["username"])


    def test_unsupported_protocol_is_rejected_instead_of_silently_becoming_vless(self):
        import asyncio
        from fastapi import HTTPException
        from main import make_link
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(make_link(label="unsupported protocol test", protocol="vmess"))
        self.assertEqual(ctx.exception.status_code, 400)

    def test_subscription_group_supports_up_to_five_hundred_configs(self):
        import asyncio
        from unittest.mock import AsyncMock, patch
        from fastapi import HTTPException
        from main import make_link, SUBS, LINKS, MAX_SUB_LINKS
        sub_id = "five-hundred-config-limit-test"
        original_sub = SUBS.get(sub_id)
        original_links = dict(LINKS)
        SUBS[sub_id] = {"name": "Capacity test", "link_ids": [f"existing-{i}" for i in range(MAX_SUB_LINKS)]}
        try:
            with patch("main.save_state", new=AsyncMock()):
                with self.assertRaises(HTTPException) as ctx:
                    asyncio.run(make_link(label="over-capacity config", sub_id=sub_id, protocol="vless-ws"))
                self.assertEqual(ctx.exception.status_code, 400)
                self.assertEqual(len(SUBS[sub_id]["link_ids"]), MAX_SUB_LINKS)
                self.assertFalse(any(x.get("label") == "over-capacity config" for x in LINKS.values()))
        finally:
            if original_sub is None:
                SUBS.pop(sub_id, None)
            else:
                SUBS[sub_id] = original_sub
            LINKS.clear()
            LINKS.update(original_links)

    def test_protocol_distribution_chart_uses_real_counts_not_fixed_demo_values(self):
        from pages import DASHBOARD_HTML
        self.assertIn("d.protocol_counts", DASHBOARD_HTML)
        self.assertNotIn("data:[55,35,10]", DASHBOARD_HTML)
        self.assertNotIn("'HTTP Proxy'", DASHBOARD_HTML)

    def test_stats_api_returns_actual_protocol_counts(self):
        from main import app, require_auth, LINKS
        original = dict(LINKS)
        try:
            LINKS.clear()
            LINKS["stats-vless"] = {"protocol": "vless-ws", "active": True, "used_bytes": 0}
            LINKS["stats-trojan"] = {"protocol": "trojan-ws", "active": True, "used_bytes": 0}
            app.dependency_overrides[require_auth] = lambda: "ci-admin"
            response = self.client.get("/stats")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["protocol_counts"], {"vless-ws": 1, "trojan-ws": 1})
        finally:
            app.dependency_overrides.pop(require_auth, None)
            LINKS.clear()
            LINKS.update(original)


    def test_admin_created_config_in_representative_group_inherits_owner_scope(self):
        import asyncio
        from unittest.mock import AsyncMock, patch
        from main import make_link, SUBS, LINKS
        sub_id = "rep-owned-group-admin-create-test"
        old_sub = SUBS.get(sub_id)
        old_links = dict(LINKS)
        SUBS[sub_id] = {"name": "Partner group", "owner_rep_id": "rep-owner-test", "link_ids": []}
        try:
            with patch("main.save_state", new=AsyncMock()):
                uid, link = asyncio.run(make_link(label="Admin created for rep", sub_id=sub_id))
                self.assertEqual(link["owner_rep_id"], "rep-owner-test")
                self.assertIn(uid, SUBS[sub_id]["link_ids"])
        finally:
            SUBS.pop(sub_id, None)
            if old_sub is not None:
                SUBS[sub_id] = old_sub
            LINKS.clear()
            LINKS.update(old_links)

    def test_link_update_rejects_unimplemented_protocol_and_invalid_port(self):
        from main import app, require_auth, LINKS
        old = LINKS.get("update-validation-test")
        LINKS["update-validation-test"] = {
            "label": "Validation", "active": True, "protocol": "vless-ws",
            "port": 443, "used_bytes": 0, "limit_bytes": 0, "expires_at": None,
        }
        app.dependency_overrides[require_auth] = lambda: "ci-admin"
        try:
            unsupported = self.client.patch("/api/links/update-validation-test", json={"protocol": "vmess"})
            self.assertEqual(unsupported.status_code, 400)
            invalid_port = self.client.patch("/api/links/update-validation-test", json={"port": 70000})
            self.assertEqual(invalid_port.status_code, 400)
        finally:
            app.dependency_overrides.pop(require_auth, None)
            if old is None:
                LINKS.pop("update-validation-test", None)
            else:
                LINKS["update-validation-test"] = old


    def test_telegram_settings_preserve_saved_token_and_store_it_privately(self):
        import os
        import tempfile
        from pathlib import Path
        from unittest.mock import AsyncMock, patch
        from main import app, require_auth, BOT_SETTINGS
        old_settings = dict(BOT_SETTINGS)
        class FakeResponse:
            is_success = True
            def json(self):
                return {"ok": True}
        class FakeClient:
            def __init__(self, *args, **kwargs):
                pass
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                return False
            async def get(self, url):
                self.url = url
                return FakeResponse()
        try:
            with tempfile.TemporaryDirectory() as folder:
                data_dir = Path(folder)
                token_file = data_dir / "telegram_bot_token.txt"
                BOT_SETTINGS["token"] = "previous-valid-token"
                BOT_SETTINGS["enabled"] = True
                BOT_SETTINGS["admin_ids"] = ""
                app.dependency_overrides[require_auth] = lambda: "ci-admin"
                with patch("main.DATA_DIR", data_dir), patch("main.TELEGRAM_TOKEN_FILE", token_file), \
                     patch("main.httpx.AsyncClient", FakeClient), patch("main.save_state", new=AsyncMock()), \
                     patch("telegram_bot.configure_bot", new=AsyncMock()):
                    response = self.client.post("/api/telegram/settings", json={
                        "token": "", "admin_ids": "123456", "enabled": True,
                    })
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertEqual(token_file.read_text(), "previous-valid-token")
                    self.assertEqual(os.stat(token_file).st_mode & 0o777, 0o600)
                    self.assertNotIn("previous-valid-token", response.text)
        finally:
            app.dependency_overrides.pop(require_auth, None)
            BOT_SETTINGS.clear()
            BOT_SETTINGS.update(old_settings)


    def test_password_visibility_controls_exist_for_panel_password_fields(self):
        from pages import LOGIN_HTML, DASHBOARD_HTML
        self.assertIn('togglePasswordVisibility()', LOGIN_HTML)
        self.assertIn('title="نمایش رمز"', LOGIN_HTML)
        self.assertIn('function installPasswordVisibilityControls()', DASHBOARD_HTML)
        self.assertIn('pn-password-reveal', DASHBOARD_HTML)
        self.assertIn('aria-label="نمایش رمز"', LOGIN_HTML)

if __name__ == "__main__":
    unittest.main(verbosity=2)
