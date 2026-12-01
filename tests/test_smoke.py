import os
import unittest

os.environ.setdefault("ADMIN_USERNAME", "ci-admin")
os.environ.setdefault("ADMIN_PASSWORD", "CI-Only-Test-Password-123")
os.environ.setdefault("SECRET_KEY", "ci-only-secret-key-never-use-in-production")
os.environ.setdefault("DATA_DIR", "/tmp/pompnet-ci-data")

from fastapi.testclient import TestClient
from main import app


class PanelSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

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
        self.assertIn('value="admin"', response.text)
        self.assertNotIn('value="Technamooz"', response.text)

    def test_login_art_asset_is_served(self):
        response = self.client.get("/assets/pompnet-login.svg")
        self.assertEqual(response.status_code, 200)
        self.assertIn("image/svg+xml", response.headers.get("content-type", ""))
        self.assertIn("<svg", response.text)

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
