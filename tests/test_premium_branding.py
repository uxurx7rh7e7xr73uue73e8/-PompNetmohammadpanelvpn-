"""Branding and generated VPN remarks must be distinct and real."""
import os
import unittest

os.environ.setdefault("ADMIN_USERNAME", "ci-admin")
os.environ.setdefault("ADMIN_PASSWORD", "CI-Only-Test-Password-123")
os.environ.setdefault("SECRET_KEY", "ci-only-secret-key-never-use-in-production")
os.environ.setdefault("DATA_DIR", "/tmp/pompnet-branding-test-data")

import main
import pages


class PremiumBrandingTests(unittest.TestCase):
    def setUp(self):
        self.old_links = dict(main.LINKS)
        main.LINKS.clear()

    def tearDown(self):
        main.LINKS.clear()
        main.LINKS.update(self.old_links)

    def test_generated_client_names_are_premium_and_unique(self):
        names = [main.generate_config_label() for _ in range(40)]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all("MOHAMMAD POMP NET" in name for name in names))
        self.assertTrue(all(" • " in name for name in names))
        premium_marks = ("👑", "🪐", "⚡", "💎", "🛡️", "🔮", "🌌", "🛰️", "🦅", "♛")
        self.assertTrue(all(name.startswith(premium_marks) for name in names))

    def test_blank_label_is_generated_by_real_link_creation(self):
        import asyncio
        uid, link = asyncio.run(main.make_link(label=""))
        self.assertTrue(link["label"].startswith(("👑", "🪐", "⚡", "💎", "🛡️", "🔮", "🌌", "🛰️", "🦅", "♛")))
        self.assertIn("MOHAMMAD POMP NET", link["label"])
        self.assertEqual(main.LINKS[uid]["label"], link["label"])

    def test_each_panel_surface_uses_a_distinct_brand_mark(self):
        logos = {
            pages.POMP_LOGIN_LOGO_URI,
            pages.POMP_SIDEBAR_LOGO_URI,
            pages.POMP_MOBILE_LOGO_URI,
            pages.POMP_SUB_LOGO_URI,
        }
        self.assertEqual(len(logos), 4)
        self.assertIn("__POMP_MOBILE_MARK_URI__", pages.DASHBOARD_HTML)
        self.assertIn(pages.POMP_SUB_LOGO_URI, pages.get_public_page_html("test-key"))

    def test_login_and_dashboard_keep_the_pomp_net_identity(self):
        self.assertIn("POMP NET", pages.LOGIN_HTML)
        self.assertIn("POMP NET", pages.DASHBOARD_HTML)


if __name__ == "__main__":
    unittest.main()
