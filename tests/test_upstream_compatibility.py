"""Regression guard: keep every callable from the upstream Technamooz main.py.

The production implementation may extend or rebrand these callables, but must
not silently drop upstream panel behavior during future integrations.
This is a source-level compatibility check, not an external VPN connectivity test.
"""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_MAIN_CALLABLES = {
    "_load_or_create_secret", "load_state", "save_state", "log_activity",
    "hash_password", "verify_password", "login_rate_limited",
    "record_login_failure", "create_session", "is_valid_session",
    "destroy_session", "require_auth", "startup", "shutdown", "get_host",
    "generate_uuid", "now_ir", "generate_config_link", "vless_link_for_link",
    "uptime", "parse_size_to_bytes", "parse_speed_to_bytes", "is_link_expired",
    "is_link_allowed", "fmt_bytes", "unique_ips_for_uuid", "is_ip_allowed",
    "client_ip", "ensure_default_link", "remove_link", "create_sub_group",
    "remove_sub_group", "set_link_sub", "set_link_active",
    "generate_clash_meta_yaml", "generate_singbox_json", "root", "health",
    "system_info", "download_backup", "restore_backup", "subscription_single",
    "sub_group_subscription", "subscription_all", "get_captcha", "api_login",
    "api_logout", "api_me", "change_credentials", "telegram_status",
    "telegram_settings", "get_stats", "get_activity", "get_connections",
    "make_link", "reset_link_usage_helper", "renew_link_helper", "create_link",
    "list_links", "update_link", "renew_link", "reset_link_usage",
    "delete_link", "export_links", "create_sub", "list_subs", "patch_sub",
    "delete_sub", "assign_link_to_sub", "public_sub_page", "public_sub_data",
    "login_page", "dashboard",
}



UPSTREAM_MAIN_ROUTES = {
    "/", "/health", "/api/system", "/api/backup", "/api/restore",
    "/sub/{uuid}", "/sub/{uuid}/clash", "/sub/{uuid}/singbox",
    "/sub-group/{uuid_key}", "/sub-group/{uuid_key}/clash",
    "/sub-group/{uuid_key}/singbox", "/sub-all",
    "/api/captcha", "/api/login", "/api/logout", "/api/me",
    "/api/change-credentials", "/api/telegram/status",
    "/api/telegram/settings", "/stats", "/api/activity",
    "/api/connections", "/api/links", "/api/links/{uid}/renew",
    "/api/links/{uid}/reset", "/api/links/{uid}", "/api/links/export",
    "/api/subs", "/api/subs/{sub_id}", "/api/subs/{sub_id}/links",
    "/p/{uuid_key}", "/api/public/sub/{uuid_key}", "/login", "/dashboard",
}


def module_route_paths(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    paths = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue
            if not isinstance(decorator.func.value, ast.Name) or decorator.func.value.id != "app":
                continue
            if decorator.func.attr not in {"get", "post", "put", "patch", "delete", "websocket"}:
                continue
            if decorator.args and isinstance(decorator.args[0], ast.Constant):
                if isinstance(decorator.args[0].value, str):
                    paths.add(decorator.args[0].value)
    return paths


def module_function_names(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.name for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


class UpstreamCompatibilityTests(unittest.TestCase):
    def test_all_upstream_main_callables_are_preserved(self):
        actual = module_function_names(ROOT / "main.py")
        missing = UPSTREAM_MAIN_CALLABLES - actual
        self.assertFalse(
            missing,
            "Upstream Technamooz callables were removed: " + ", ".join(sorted(missing)),
        )


    def test_all_upstream_http_and_websocket_routes_are_preserved(self):
        actual = module_route_paths(ROOT / "main.py")
        missing = UPSTREAM_MAIN_ROUTES - actual
        self.assertFalse(
            missing,
            "Upstream Technamooz routes were removed: " + ", ".join(sorted(missing)),
        )

    def test_docker_build_uses_pinned_upstream_then_pompnet_overlay(self):
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn(
            "ARG TECHNAMOOZ_BASE_COMMIT=ea66728bc6192579188a1d49993b990f444be2c9",
            dockerfile,
        )
        self.assertIn(
            "https://github.com/technamooz/Panel_Technamooz_VPN.git",
            dockerfile,
        )
        self.assertIn('git checkout --detach "${TECHNAMOOZ_BASE_COMMIT}"', dockerfile)
        self.assertIn("COPY . /app", dockerfile)
        self.assertIn("/usr/share/pompnet/UPSTREAM_LICENSE", dockerfile)

    def test_upstream_module_files_remain_in_the_application_root(self):
        required = {
            "main.py", "pages.py", "relay_vless.py", "speed_limit.py",
            "telegram_bot.py", "xhttp_siz10.py", "requirements.txt",
        }
        missing = sorted(name for name in required if not (ROOT / name).is_file())
        self.assertFalse(missing, "Missing upstream application modules: " + ", ".join(missing))


if __name__ == "__main__":
    unittest.main()
