import unittest
from datetime import datetime, timedelta, timezone

from singbox_core import _eligible, build_singbox_config


class SingBoxProtocolConfigTests(unittest.TestCase):
    def setUp(self):
        self.hy2 = "11111111-2222-4333-8444-555555555555"
        self.tuic = "22222222-2222-4333-8444-555555555555"
        self.disabled = "33333333-2222-4333-8444-555555555555"

    def test_native_hysteria2_and_tuic_inbounds_use_real_panel_users(self):
        config = build_singbox_config({
            self.hy2: {"active": True, "protocol": "hysteria2"},
            self.tuic: {"active": True, "protocol": "tuic"},
            self.disabled: {"active": False, "protocol": "hysteria2"},
        })
        hy2 = next(x for x in config["inbounds"] if x["type"] == "hysteria2")
        tuic = next(x for x in config["inbounds"] if x["type"] == "tuic")
        self.assertEqual(hy2["listen_port"], 8444)
        self.assertEqual(hy2["users"], [{"name": "pompnet-" + self.hy2, "password": self.hy2}])
        self.assertEqual(tuic["listen_port"], 8445)
        self.assertEqual(tuic["users"], [{"name": "pompnet-" + self.tuic, "uuid": self.tuic, "password": self.tuic}])
        self.assertEqual(hy2["tls"]["alpn"], ["h3"])
        self.assertFalse(tuic["zero_rtt_handshake"])

    def test_expired_and_exhausted_users_are_not_added(self):
        expired = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        config = build_singbox_config({
            self.hy2: {"active": True, "protocol": "hysteria2", "expires_at": expired},
            self.tuic: {"active": True, "protocol": "tuic", "limit_bytes": 100, "used_bytes": 100},
            "66666666-2222-4333-8444-555555555555": {"active": True, "protocol": "hysteria2", "limit_bytes": 1000, "used_bytes": 1},
        })
        self.assertEqual(config["inbounds"], [])

    def test_users_with_any_unenforced_quota_ip_or_speed_limit_fail_closed(self):
        base = {"active": True, "protocol": "hysteria2"}
        self.assertTrue(_eligible(dict(base)))
        self.assertFalse(_eligible({**base, "limit_bytes": 1000}))
        self.assertFalse(_eligible({**base, "ip_limit": 1}))
        self.assertFalse(_eligible({**base, "speed_limit_bytes": 1024}))
        self.assertFalse(_eligible({**base, "limit_bytes": 1000, "used_bytes": 0}))

    def test_config_has_no_listener_without_supported_user(self):
        config = build_singbox_config({self.disabled: {"active": False, "protocol": "tuic"}})
        self.assertEqual(config["inbounds"], [])


if __name__ == "__main__":
    unittest.main()
