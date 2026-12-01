import unittest
from xray_core import build_nginx_map, build_xray_config

UID1 = "12345678-1234-5678-1234-567812345678"
UID2 = "22345678-1234-5678-1234-567812345678"
UID3 = "32345678-1234-5678-1234-567812345678"


class XrayCoreConfigTests(unittest.TestCase):
    def test_builds_real_vless_trojan_and_xhttp_inbounds(self):
        links = {
            UID1: {"protocol": "vless-ws", "active": True},
            UID2: {"protocol": "trojan-ws", "active": True},
            UID3: {"protocol": "xhttp-packet-up", "active": True},
        }
        config, routes = build_xray_config(links, port_start=22000)
        self.assertEqual(len([x for x in config["inbounds"] if x.get("tag") != "api-in"]), 3)
        self.assertTrue(any(x.get("tag") == "api-in" for x in config["inbounds"]))
        self.assertIn("StatsService", config["api"]["services"])
        self.assertEqual([x["protocol"] for x in config["inbounds"] if x.get("tag") != "api-in"], ["vless", "trojan", "vless"])
        self.assertEqual(config["inbounds"][0]["settings"]["clients"][0]["id"], UID1)
        self.assertEqual(config["inbounds"][1]["settings"]["clients"][0]["password"], UID2)
        self.assertEqual(config["inbounds"][2]["streamSettings"]["network"], "xhttp")
        self.assertEqual(config["inbounds"][2]["streamSettings"]["xhttpSettings"]["mode"], "packet-up")
        self.assertEqual(routes[f"/ws/{UID1}"], 22000)
        self.assertEqual(routes[f"/ws/{UID2}"], 22001)
        self.assertEqual(routes[f"/xhttp-siz10/packet-up/{UID3}"], 22002)

    def test_inactive_expired_and_exhausted_users_are_not_provisioned(self):
        links = {
            UID1: {"protocol": "vless-ws", "active": False},
            UID2: {"protocol": "vless-ws", "active": True, "limit_bytes": 100, "used_bytes": 100},
            UID3: {"protocol": "vless-ws", "active": True, "expires_at": "2000-01-01T00:00:00+00:00"},
        }
        config, routes = build_xray_config(links)
        self.assertEqual([x.get("tag") for x in config["inbounds"]], ["api-in"])
        self.assertEqual(routes, {})

    def test_nginx_map_contains_uuid_specific_routes(self):
        _, routes = build_xray_config({UID1: {"protocol": "vless-ws", "active": True}}, 23000)
        mapping = build_nginx_map(routes)
        self.assertIn(f'"/ws/{UID1}" 127.0.0.1:23000;', mapping)
        self.assertIn("map $uri $pompnet_xray_backend", mapping)


if __name__ == "__main__":
    unittest.main()
