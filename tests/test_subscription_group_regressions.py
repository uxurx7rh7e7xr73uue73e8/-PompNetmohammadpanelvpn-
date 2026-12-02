"""Regression tests for large subscription groups and atomic membership updates."""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SubscriptionGroupRegressionTests(unittest.TestCase):
    def test_group_capacity_is_consistent_and_not_the_old_ten_item_limit(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        capacity = next(
            node.value.value for node in tree.body
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "MAX_SUB_LINKS"
                    for target in node.targets)
            and isinstance(node.value, ast.Constant)
        )
        self.assertEqual(capacity, 500)
        self.assertIn("len(requested) > MAX_SUB_LINKS", source)
        self.assertIn("len(group_link_ids) >= MAX_SUB_LINKS", source)
        self.assertIn("len(lids) >= MAX_SUB_LINKS", source)
        self.assertNotRegex(source, r"list\(sub\.get\(['\"]link_ids['\"], \[\]\)\)\[:10\]")

    def test_ui_select_all_respects_server_capacity(self):
        source = (ROOT / "pages.py").read_text(encoding="utf-8")
        self.assertIn("lmodalLinks.filter(l=>!lmodalInSub.has(l.uuid)).slice(0,remaining)", source)
        self.assertIn("500-available.length", source)

    def test_ui_uses_single_atomic_group_patch_without_racing_link_patches(self):
        source = (ROOT / "pages.py").read_text(encoding="utf-8")
        start = source.index("async function saveSubLinks()")
        end = source.index("async function loadSubsPage()", start)
        body = source[start:end]
        self.assertIn("authF('/api/subs/'+currentSubId", body)
        self.assertIn("updates both SUBS.link_ids and LINKS.sub_id", body)
        self.assertNotIn("Promise.all(lmodalLinks.map", body)
        self.assertNotIn("authF('/api/links/'+l.uuid", body)


if __name__ == "__main__":
    unittest.main()
