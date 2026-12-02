"""Static compatibility guard for the POMP NET feature surface.

This intentionally checks source contracts only. It does not claim that public
TLS, an Xray process, or a VPN client connection has been verified.
"""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def module_tree(filename):
    return ast.parse((ROOT / filename).read_text(encoding="utf-8"))


def function_names(tree):
    return {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def route_paths(tree):
    paths = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            func = decorator.func
            if (isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "app"
                    and func.attr in {"get", "post", "put", "delete", "websocket"}
                    and decorator.args
                    and isinstance(decorator.args[0], ast.Constant)
                    and isinstance(decorator.args[0].value, str)):
                paths.add(decorator.args[0].value)
    return paths


class PompNetFeatureContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main = module_tree("main.py")

    def test_panel_http_and_subscription_routes_remain_registered(self):
        expected = {
            "/", "/health", "/api/system", "/api/backup", "/api/restore",
            "/sub/{uuid}", "/sub/{uuid}/clash", "/sub/{uuid}/singbox",
            "/sub-group/{uuid_key}", "/sub-group/{uuid_key}/clash",
            "/sub-group/{uuid_key}/singbox", "/sub-all",
            "/api/captcha", "/api/login", "/api/logout", "/api/me",
            "/api/change-credentials", "/api/telegram/status",
            "/api/telegram/settings", "/stats", "/api/activity",
            "/api/connections", "/api/links", "/api/links/{uid}/renew",
            "/api/links/{uid}/reset", "/api/links/{uid}",
            "/api/links/export", "/api/inbounds", "/api/inbounds/sync", "/api/xray/status", "/api/subs", "/api/subs/{sub_id}",
            "/api/subs/{sub_id}/links", "/p/{uuid_key}",
            "/api/public/sub/{uuid_key}", "/login", "/dashboard",
        }
        missing = expected - route_paths(self.main)
        self.assertFalse(missing, f"Missing required routes: {sorted(missing)}")

    def test_core_helpers_and_export_generators_remain(self):
        expected = {
            "load_state", "save_state", "hash_password", "verify_password",
            "require_auth", "get_host", "generate_config_link",
            "generate_clash_meta_yaml", "generate_singbox_json",
            "subscription_single", "sub_group_subscription",
            "subscription_all", "make_link", "renew_link_helper",
            "reset_link_usage_helper", "create_link", "update_link",
            "renew_link", "reset_link_usage", "export_links",
            "create_sub", "assign_link_to_sub", "public_sub_data",
        }
        missing = expected - function_names(self.main)
        self.assertFalse(missing, f"Missing required core functions: {sorted(missing)}")

    def test_protocol_and_support_modules_keep_required_handlers(self):
        contracts = {
            "relay_vless.py": {
                "parse_vless_header", "parse_trojan_header",
                "relay_ws_to_tcp", "relay_tcp_to_ws", "websocket_tunnel",
            },
            "xhttp_siz10.py": {
                "ensure_reaper", "xhttp_downlink", "packet_up_upload",
                "stream_up_upload",
            },
            "speed_limit.py": {
                "consume", "throttle", "reset_bucket",
                "record_ip_active", "get_active_ips_for_uuid",
                "is_ip_within_limit",
            },
            "telegram_bot.py": {
                "start_bot", "stop_bot", "get_bot_status", "configure_bot",
            },
        }
        for filename, expected in contracts.items():
            with self.subTest(module=filename):
                missing = expected - function_names(module_tree(filename))
                self.assertFalse(missing, f"{filename} missing: {sorted(missing)}")

    def test_real_inbound_inventory_and_sync_are_authenticated_routes(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('async def api_inbounds(', source)
        self.assertIn('async def api_inbounds_sync(', source)
        core = (ROOT / "xray_core.py").read_text(encoding="utf-8")
        self.assertIn('def build_inbound_inventory(', core)
        self.assertIn('"managed_by": "xray-core"', core)
        self.assertIn('def _link_is_eligible(', core)

    def test_runtime_capability_endpoint_is_explicit_about_unverified_network(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("/api/runtime/capabilities", source)
        self.assertIn('"external_connectivity_verified": False', source)
        self.assertIn('"udp_443": bool(hysteria2_running and hysteria2_public_port == 443)', source)
        self.assertIn('"external_connectivity_verified": False', source)

    def test_runtime_capabilities_distinguish_all_upstream_protocol_modes(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        for protocol in ("vless-ws", "vmess-ws", "trojan-ws", "xhttp-packet-up", "xhttp-stream-up",
                         "vmess", "vless-reality", "hysteria2", "tuic"):
            self.assertIn('"'+protocol+'"', source)
        pages = (ROOT / "pages.py").read_text(encoding="utf-8")
        for label in ("XHTTP · packet-up", "XHTTP · stream-up", "VLESS · WebSocket",
                      "VMess / WS", "Trojan · WebSocket"):
            self.assertIn(label, pages)
        self.assertIn("Xray Core را داخل کانتینر نصب و مدیریت می‌کند", pages)
        self.assertIn('"vmess": True', source)
        core = (ROOT / "xray_core.py").read_text(encoding="utf-8")
        self.assertIn('"pompnet-vmess-ws"', core)
        self.assertIn('"pompnet-vless-grpc"', core)
        self.assertIn('"pompnet-vless-reality"', core)
        self.assertIn('GRPC_SERVICE_NAME', core)
        self.assertIn('REALITY_PRIVATE_KEY', core)
        self.assertIn('reverse_proxy h2c://app:10005', (ROOT / "Caddyfile").read_text(encoding="utf-8"))
        vmess_link = __import__("main").generate_config_link("11111111-2222-4333-8444-555555555555", "vpn.example", protocol="vmess-ws")
        import base64, json
        vmess_payload = json.loads(base64.b64decode(vmess_link.removeprefix("vmess://")))
        self.assertEqual(vmess_payload["path"], "/xray/vmess")
        self.assertEqual(vmess_payload["tls"], "tls")

    def test_pompnet_brand_is_used_in_generated_configs_and_storage(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('pompnet_mohammad_state.json', source)
        self.assertIn('LEGACY_DATA_FILE', source)
        self.assertIn('POMP NET MOHAMMAD', source)
        self.assertNotIn('SUPER JINX', source)

    def test_user_facing_pages_do_not_expose_legacy_product_brand(self):
        pages = (ROOT / "pages.py").read_text(encoding="utf-8")
        self.assertIn('POMP NET MOHAMMAD', pages)
        self.assertNotIn('محمد پمپ نت', pages)
        self.assertNotIn('Technamooz', pages)

    def test_news_and_support_card_are_locked_at_api_and_restore_layers(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('بخش اخبار قفل است', source)
        self.assertIn('شماره کارت قفل است', source)
        self.assertIn('"read_only": True', source)
        restore = source[source.index('async def restore_backup'):source.index('# ── Subscriptions')]
        self.assertNotIn('"news": NEWS', restore)
        self.assertNotIn('support_card_number', restore)
        self.assertIn('"news_restored": False', restore)
        self.assertIn('"support_card_restored": False', restore)

    def test_locked_controls_are_not_rendered_in_admin_panel(self):
        pages = (ROOT / "pages.py").read_text(encoding="utf-8")
        self.assertNotIn('id="news-form"', pages)
        self.assertNotIn('data-news-edit', pages)
        self.assertNotIn('data-news-delete', pages)
        self.assertNotIn('id="support-card-input"', pages)
        self.assertNotIn('saveSupportCard()', pages)
        self.assertIn('آرشیو رسمی فقط‌خواندنی', pages)
        self.assertIn('شماره کارت قفل‌شده', pages)

    def test_password_visibility_controls_cover_panel_password_inputs(self):
        pages = (ROOT / "pages.py").read_text(encoding="utf-8")
        for field in ("bootstrap-password", "setup-password", "setup-password-confirm",
                      "password", "ns-pw", "tg-token", "cred-current", "cred-new", "lock-pw"):
            self.assertIn(f'id="{field}"', pages, f"Missing password field {field}")
        for field in ("bootstrap-password", "setup-password", "setup-password-confirm",
                      "ns-pw", "tg-token", "cred-current", "cred-new"):
            self.assertIn(f"toggleFieldPassword('{field}',this)", pages,
                          f"Missing show/hide control for {field}")
        self.assertIn("function toggleFieldPassword(fieldId, button)", pages)
        self.assertIn("ti-eye-off", pages)


if __name__ == "__main__":
    unittest.main()
