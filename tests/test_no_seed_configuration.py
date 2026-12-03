"""A fresh deployment must not invent a customer or seed a fake VPN config."""
import os
import unittest
from unittest.mock import AsyncMock, patch

os.environ.setdefault("ADMIN_USERNAME", "ci-admin")
os.environ.setdefault("ADMIN_PASSWORD", "CI-Only-Test-Password-123")
os.environ.setdefault("SECRET_KEY", "ci-only-secret-key-never-use-in-production")
os.environ.setdefault("DATA_DIR", "/tmp/pompnet-no-seed-test-data")

import main


class NoSeedConfigurationTests(unittest.IsolatedAsyncioTestCase):
    async def test_startup_loads_real_state_without_creating_a_default_client(self):
        old = {
            "http_client": main.http_client,
            "singbox_task": main._SINGBOX_RETRY_TASK,
            "xray_task": main._XRAY_STATS_TASK,
        }
        sentinel = object()
        try:
            with patch.object(main, "load_state", new_callable=AsyncMock) as load_state, \
                 patch.object(main, "ensure_default_link", new_callable=AsyncMock) as seed_link, \
                 patch.object(main, "sync_native_engines", return_value={
                     "xray": {"running": False},
                     "singbox": {"running": False},
                 }), \
                 patch.object(main.httpx, "AsyncClient", return_value=object()), \
                 patch.object(main.asyncio, "create_task", return_value=sentinel), \
                 patch("xhttp_siz10.ensure_reaper"):
                await main.startup()

            load_state.assert_awaited_once()
            seed_link.assert_not_awaited()
        finally:
            main.http_client = old["http_client"]
            main._SINGBOX_RETRY_TASK = old["singbox_task"]
            main._XRAY_STATS_TASK = old["xray_task"]


if __name__ == "__main__":
    unittest.main()
