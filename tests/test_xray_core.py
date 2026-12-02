import unittest
from datetime import datetime, timedelta, timezone

from xray_core import build_inbound_inventory, build_xray_config


class XrayCoreConfigTests(unittest.TestCase):
    def setUp(self):
        self.vless_uid = "11111111-2222-4333-8444-555555555555"
        self.vmess_uid = "55555555-2222-4333-8444-555555555555"
        self.trojan_uid = "22222222-2222-4333-8444-555555555555"
        self.disabled_uid = "33333333-2222-4333-8444-555555555555"
        self.xhttp_uid = "44444444-2222-4333-8444-555555555555"

    def test_active_vless_and_trojan_users_are_rendered(self):
        links = {
            self.vless_uid: {"active": True, "protocol": "vless-ws"},
            self.trojan_uid: {"active": True, "protocol": "trojan-ws"},
            self.disabled_uid: {"active": False, "protocol": "vless-ws"},
            self.xhttp_uid: {"active": True, "protocol": "xhttp-stream-up"},
        }
        config = build_xray_config(links)
        self.assertEqual(len(config["inbounds"]), 4)
        vless = next(x for x in config["inbounds"] if x["protocol"] == "vless")
        trojan = next(x for x in config["inbounds"] if x["protocol"] == "trojan")
        self.assertEqual(vless["settings"]["clients"][0]["id"], self.vless_uid)
        self.assertEqual(trojan["settings"]["clients"][0]["password"], self.trojan_uid)
        self.assertEqual(vless["listen"], "127.0.0.1")
        self.assertEqual(vless["port"], 10000)
        self.assertEqual(trojan["port"], 10001)
        xhttp = next(x for x in config["inbounds"] if x["tag"] == "pompnet-xhttp-stream-up")
        self.assertEqual(xhttp["port"], 10003)
        self.assertEqual(xhttp["streamSettings"]["network"], "xhttp")
        self.assertEqual(xhttp["streamSettings"]["xhttpSettings"]["mode"], "stream-up")
        api = next(x for x in config["inbounds"] if x["tag"] == "api")
        self.assertEqual(api["port"], 10085)
        self.assertEqual(api["listen"], "127.0.0.1")
        self.assertEqual(config["api"]["services"], ["StatsService"])
        self.assertTrue(config["policy"]["levels"]["0"]["statsUserUplink"])
        self.assertTrue(config["policy"]["levels"]["0"]["statsUserDownlink"])

    def test_vmess_ws_user_creates_native_xray_listener(self):
        config = build_xray_config({self.vmess_uid: {"active": True, "protocol": "vmess-ws"}})
        inbound = next(x for x in config["inbounds"] if x["tag"] == "pompnet-vmess-ws")
        self.assertEqual(inbound["protocol"], "vmess")
        self.assertEqual(inbound["listen"], "0.0.0.0")
        self.assertEqual(inbound["port"], 10004)
        self.assertEqual(inbound["streamSettings"]["network"], "ws")
        self.assertEqual(inbound["streamSettings"]["wsSettings"]["path"], "/xray/vmess")
        self.assertEqual(inbound["settings"]["clients"][0]["id"], self.vmess_uid)
        self.assertEqual(inbound["settings"]["clients"][0]["alterId"], 0)

    def test_vless_grpc_user_creates_native_xray_listener(self):
        config = build_xray_config({self.vless_uid: {"active": True, "protocol": "vless-grpc"}})
        inbound = next(x for x in config["inbounds"] if x["tag"] == "pompnet-vless-grpc")
        self.assertEqual(inbound["protocol"], "vless")
        self.assertEqual(inbound["listen"], "0.0.0.0")
        self.assertEqual(inbound["port"], 10005)
        self.assertEqual(inbound["streamSettings"]["network"], "grpc")
        self.assertEqual(inbound["streamSettings"]["grpcSettings"]["serviceName"], "pompnet-grpc")
        self.assertEqual(inbound["settings"]["clients"][0]["id"], self.vless_uid)

    def test_vless_reality_requires_keys_and_builds_native_listener(self):
        import xray_core
        names = ("REALITY_PRIVATE_KEY", "REALITY_SERVER_NAME", "REALITY_SHORT_ID", "REALITY_LISTEN_PORT")
        old = {name: getattr(xray_core, name) for name in names}
        try:
            xray_core.REALITY_PRIVATE_KEY = "private-test-key"
            xray_core.REALITY_SERVER_NAME = "www.microsoft.com"
            xray_core.REALITY_SHORT_ID = "a1b2c3d4"
            xray_core.REALITY_LISTEN_PORT = 8443
            config = build_xray_config({self.vless_uid: {"active": True, "protocol": "vless-reality"}})
            inbound = next(x for x in config["inbounds"] if x["tag"] == "pompnet-vless-reality")
            self.assertEqual(inbound["port"], 8443)
            self.assertEqual(inbound["streamSettings"]["network"], "raw")
            self.assertEqual(inbound["streamSettings"]["security"], "reality")
            self.assertEqual(inbound["streamSettings"]["realitySettings"]["privateKey"], "private-test-key")
            self.assertEqual(inbound["settings"]["clients"][0]["flow"], "xtls-rprx-vision")
        finally:
            for name, value in old.items():
                setattr(xray_core, name, value)

    def test_disabled_users_are_not_in_core(self):
        self.assertEqual(
            build_xray_config({self.disabled_uid: {"active": False, "protocol": "vless-ws"}})["inbounds"],
            [],
        )

    def test_expired_and_exhausted_users_are_not_written_to_xray(self):
        expired = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        links = {
            self.vless_uid: {"active": True, "protocol": "vless-ws", "expires_at": expired},
            self.trojan_uid: {"active": True, "protocol": "trojan-ws", "limit_bytes": 100, "used_bytes": 100},
        }
        self.assertEqual(build_xray_config(links)["inbounds"], [])

    def test_panel_generated_random_uuid_format_is_accepted(self):
        generated_format_uid = "abcdef01-2345-6789-abcd-0123456789ab"
        config = build_xray_config({
            generated_format_uid: {"active": True, "protocol": "vless-ws"}
        })
        self.assertEqual(config["inbounds"][0]["settings"]["clients"][0]["id"], generated_format_uid)

    def test_invalid_uuid_is_never_added_to_core(self):
        config = build_xray_config({"not-a-uuid": {"active": True, "protocol": "vless-ws"}})
        self.assertEqual(config["inbounds"], [])

    def test_stats_parser_returns_per_user_upload_and_download_counters(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import json
        from xray_core import read_xray_user_traffic

        payload = {"stat": [
            {"name": "user>>>pompnet-" + self.xhttp_uid + ">>>traffic>>>uplink", "value": "123"},
            {"name": "user>>>pompnet-" + self.xhttp_uid + ">>>traffic>>>downlink", "value": "456"},
            {"name": "inbound>>>pompnet-xhttp-packet-up>>>traffic>>>uplink", "value": "999"},
        ]}
        with patch("xray_core.shutil.which", return_value="/usr/local/bin/xray"), \
             patch("xray_core.Path.exists", return_value=True), \
             patch("xray_core.subprocess.run", return_value=SimpleNamespace(
                 returncode=0, stdout=json.dumps(payload), stderr=""
             )):
            totals = read_xray_user_traffic()
        self.assertEqual(totals[self.xhttp_uid], {"uplink": 123, "downlink": 456})

    def test_native_xray_usage_accounting_includes_vmess_and_all_native_transports(self):
        from xray_core import NATIVE_USAGE_PROTOCOLS

        self.assertEqual(NATIVE_USAGE_PROTOCOLS, {
            "vmess-ws", "xhttp-packet-up", "xhttp-stream-up",
            "vless-grpc", "vless-reality",
        })

    def test_inventory_lists_real_xray_listeners_for_all_supported_transports(self):
        links = {
            self.vless_uid: {"active": True, "protocol": "vless-ws"},
            self.vmess_uid: {"active": True, "protocol": "vmess-ws"},
            self.trojan_uid: {"active": True, "protocol": "trojan-ws"},
            self.xhttp_uid: {"active": True, "protocol": "xhttp-packet-up"},
            self.disabled_uid: {"active": False, "protocol": "xhttp-stream-up"},
            "66666666-2222-4333-8444-555555555555": {"active": True, "protocol": "vless-grpc"},
        }
        inventory = build_inbound_inventory(links)
        self.assertEqual({x["tag"] for x in inventory["inbounds"]}, {
            "pompnet-vless-ws", "pompnet-vmess-ws", "pompnet-trojan-ws",
            "pompnet-xhttp-packet-up", "pompnet-vless-grpc"
        })
        grpc = next(x for x in inventory["inbounds"] if x["tag"] == "pompnet-vless-grpc")
        self.assertEqual(grpc["transport"], "grpc")
        self.assertEqual(grpc["path"], "/pompnet-grpc")
        packet = next(x for x in inventory["inbounds"] if x["tag"] == "pompnet-xhttp-packet-up")
        self.assertEqual(packet["active_users"], 1)
        self.assertEqual(packet["port"], 10002)
        self.assertEqual(packet["transport"], "xhttp")
        self.assertEqual(packet["mode"], "packet-up")
        self.assertEqual(packet["managed_by"], "xray-core")
        self.assertEqual(inventory["application_transports"], [])



if __name__ == "__main__":
    unittest.main()
