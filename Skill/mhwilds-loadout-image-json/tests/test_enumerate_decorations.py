#!/usr/bin/env python3
"""Regression tests for decoration enumeration pruning."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import enumerate_decorations as deco  # noqa: E402


class DecorationSearchPruningTests(unittest.TestCase):
    def test_zero_contribution_decorations_are_skipped(self):
        # 模拟纯防具孔辅助珠场景：大量对缺口零贡献的珠子不应展开成搜索节点。
        irrelevant = [{
            "name": f"无关珠{i}",
            "id": 1000 + i,
            "slotLevel": 1,
            "allowedOn": "armor",
            "skills": [{"name": "防御", "level": 1}],
        } for i in range(250)]
        useful = [{
            "name": "攻击珠【1】",
            "id": 1,
            "slotLevel": 1,
            "allowedOn": "armor",
            "skills": [{"name": "攻击", "level": 1}],
        }]
        decorations = irrelevant + useful
        slots = [1] * 6
        options = deco.build_slot_options(slots, decorations, None, ["armor"] * 6)
        plans = deco.search(
            slots, options, {"攻击": 2},
            max_nodes=80, max_plans=1, slot_types=["armor"] * 6,
        )
        self.assertEqual(len(plans), 1)
        self.assertEqual(len(plans[0]), 2)
        self.assertTrue(all(a["decoration"]["name"] == "攻击珠【1】" for a in plans[0]))

    def test_enumerate_plans_does_not_false_negative_on_irrelevant_options(self):
        decorations = [{
            "name": f"无关珠{i}",
            "id": 2000 + i,
            "slotLevel": 1,
            "allowedOn": "armor",
            "skills": [{"name": "防御", "level": 1}],
        } for i in range(250)] + [{
            "name": "攻击珠【1】",
            "id": 1,
            "slotLevel": 1,
            "allowedOn": "armor",
            "skills": [{"name": "攻击", "level": 1}],
        }]
        result = deco.enumerate_plans(
            {"攻击": 2}, [1] * 6, decorations,
            max_nodes=80, max_plans=5, slot_types=["armor"] * 6,
        )
        codes = [w.get("code") for w in result["warnings"] if isinstance(w, dict)]
        self.assertNotIn("DECORATION_CANNOT_COVER", codes)
        self.assertTrue(result["candidate_plans"])

    def test_slot_type_filter_keeps_weapon_only_jewel_out_of_armor_slot(self):
        decorations = [{
            "name": "攻击珠【1】",
            "id": 1,
            "slotLevel": 1,
            "allowedOn": "weapon",
            "skills": [{"name": "攻击", "level": 1}],
        }]
        result = deco.enumerate_plans(
            {"攻击": 1}, [1], decorations, slot_types=["armor"],
        )
        self.assertEqual(result["candidate_plans"], [])
        codes = [w.get("code") for w in result["warnings"] if isinstance(w, dict)]
        self.assertIn("DECORATION_CANNOT_COVER", codes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
