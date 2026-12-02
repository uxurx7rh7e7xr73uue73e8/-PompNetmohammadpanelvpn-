import unittest
from xray_core import build_xray_config

class XrayCoreConfigTests(unittest.TestCase):
    def test_active_vless_and_trojan_users_are_rendered(self):
        links = {
            "11111111-2222-4333-8444-555555555555":{"active":True,"protocol":"vless-ws"},
            "22222222-2222-4333-8444-555555555555":{"active":True,"protocol":"trojan-ws"},
            "33333333-2222-4333-8444-555555555555":{"active":False,"protocol":"vless-ws"},
            "44444444-2222-4333-8444-555555555555":{"active":True,"protocol":"xhttp-stream-up"},
        }
        config = build_xray_config(links)
        self.assertEqual(len(config["inbounds"]),2)
        vless = next(x for x in config["inbounds"] if x["protocol"]=="vless")
        trojan = next(x for x in config["inbounds"] if x["protocol"]=="trojan")
        self.assertEqual(vless["settings"]["clients"][0]["id"],"11111111-2222-4333-8444-555555555555")
        self.assertEqual(trojan["settings"]["clients"][0]["password"],"22222222-2222-4333-8444-555555555555")
        self.assertEqual(vless["listen"],"127.0.0.1")
    def test_disabled_users_are_not_in_core(self):
        self.assertEqual(build_xray_config({"11111111-2222-4333-8444-555555555555":{"active":False,"protocol":"vless-ws"}})["inbounds"],[])

if __name__ == "__main__": unittest.main()
