"""Runtime capability reporting must reflect live sing-box listeners, not binaries alone."""
import os
import unittest
from unittest.mock import patch

# Set the same isolated defaults as test_smoke before importing the app module.
os.environ.setdefault("ADMIN_USERNAME", "ci-admin")
os.environ.setdefault("ADMIN_PASSWORD", "CI-Only-Test-Password-123")
os.environ.setdefault("SECRET_KEY", "ci-only-secret-key-never-use-in-production")
os.environ.setdefault("DATA_DIR", "/tmp/pompnet-ci-runtime-data")

import main


class RuntimeCapabilityTests(unittest.IsolatedAsyncioTestCase):
    async def get_capabilities(self, singbox_status, env=None):
        environment = {"HYSTERIA2_PUBLIC_PORT": "443", "TUIC_PUBLIC_PORT": "8445"}
        if env:
            environment.update(env)
        with patch.dict(os.environ, environment, clear=False), \
             patch("xray_core.build_inbound_inventory", return_value={"inbounds": []}), \
             patch("xray_core.get_xray_status", return_value={"running": False, "installed": True, "managed_users": 0}), \
             patch("singbox_core.get_singbox_status", return_value=singbox_status):
            return await main.runtime_capabilities()

    async def test_udp_443_is_true_only_for_running_hysteria2_on_public_443(self):
        result = await self.get_capabilities({
            "installed": True, "running": True,
            "inbound_tags": ["pompnet-hysteria2"], "error": "",
        })
        self.assertTrue(result["protocols"]["hysteria2"])
        self.assertFalse(result["protocols"]["tuic"])
        self.assertTrue(result["udp_443"])
        self.assertTrue(result["udp_hysteria2_tuic"])

    async def test_tuic_on_8445_does_not_claim_hysteria2_udp_443(self):
        result = await self.get_capabilities({
            "installed": True, "running": True,
            "inbound_tags": ["pompnet-tuic"], "error": "",
        })
        self.assertFalse(result["protocols"]["hysteria2"])
        self.assertTrue(result["protocols"]["tuic"])
        self.assertFalse(result["udp_443"])
        self.assertTrue(result["udp_hysteria2_tuic"])

    async def test_installed_but_stopped_singbox_does_not_claim_udp_protocols(self):
        result = await self.get_capabilities({
            "installed": True, "running": False,
            "inbound_tags": ["pompnet-hysteria2", "pompnet-tuic"], "error": "TLS certificate missing",
        })
        self.assertFalse(result["protocols"]["hysteria2"])
        self.assertFalse(result["protocols"]["tuic"])
        self.assertFalse(result["udp_443"])
        self.assertFalse(result["udp_hysteria2_tuic"])
        self.assertTrue(result["udp_engine_installed"])

    async def test_hysteria2_on_non_443_public_port_does_not_claim_udp_443(self):
        result = await self.get_capabilities({
            "installed": True, "running": True,
            "inbound_tags": ["pompnet-hysteria2"], "error": "",
        }, {"HYSTERIA2_PUBLIC_PORT": "9443"})
        self.assertTrue(result["protocols"]["hysteria2"])
        self.assertFalse(result["udp_443"])
        self.assertEqual(result["hysteria2_public_port"], 9443)


if __name__ == "__main__":
    unittest.main()
