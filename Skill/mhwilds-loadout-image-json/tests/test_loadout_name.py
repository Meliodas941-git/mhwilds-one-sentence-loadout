#!/usr/bin/env python3
"""Regression tests for loadout display names without export ordinals."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_loadout_search as search  # noqa: E402


class LoadoutNameTests(unittest.TestCase):
    def test_strip_leading_ordinal_patterns(self):
        self.assertEqual(search.strip_leading_ordinal("12 铳枪·龙属性巨戟毕业"), "铳枪·龙属性巨戟毕业")
        self.assertEqual(search.strip_leading_ordinal("07_太刀_校服2.0"), "太刀_校服2.0")
        self.assertEqual(search.strip_leading_ordinal("03. 弓·贯通属性通用"), "弓·贯通属性通用")

    def test_mid_name_numbers_are_preserved(self):
        self.assertEqual(search.strip_leading_ordinal("07 太刀·校服2.0"), "太刀·校服2.0")
        self.assertEqual(search.strip_leading_ordinal("1.0舒适"), "1.0舒适")

    def test_generated_name_has_no_sequence_prefix(self):
        request = {"weaponTypeKey": "db", "element": "dragon", "stage": "endgame"}
        self.assertEqual(search.make_loadout_name({"weapon": {}}, request), "龙属性双刀终盘毕业")

    def test_explicit_name_ordinal_is_stripped(self):
        request = {"weaponTypeKey": "gl", "element": "dragon", "name": "12 铳枪·龙属性巨戟毕业"}
        self.assertEqual(search.make_loadout_name({"weapon": {}}, request), "铳枪·龙属性巨戟毕业")

    def test_review_payload_contains_clean_name(self):
        request = {"weaponTypeKey": "db", "element": "dragon", "stage": "endgame"}
        review = search.build_review_payload(
            {"weapon": {"id": 69, "name": "乌鸦of悬挂者"}, "armor": [], "charm": None},
            request,
        )
        self.assertEqual(review["name"], "龙属性双刀终盘毕业")

    def test_build_final_json_strips_ordinal(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            review_path = tmp_path / "review.json"
            output_path = tmp_path / "final.json"
            review_path.write_text(
                json.dumps({
                    "name": "12 铳枪·龙属性巨戟毕业",
                    "meta": {},
                    "weapon": {"name": "预兆先知创世纪"},
                    "armor": [],
                    "charm": {},
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "build_loadout_json.py"), str(review_path), str(output_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["name"], "铳枪·龙属性巨戟毕业")


if __name__ == "__main__":
    unittest.main()