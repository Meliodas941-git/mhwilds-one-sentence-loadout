#!/usr/bin/env python3
"""Integration test: review -> mod v4.7 JSON -> validate_loadout."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_loadout as validator  # noqa: E402


def sample_review() -> dict:
    return {
        "name": "01_太刀终盘毕业",
        "meta": {
            "input_level": "L4_user_requested_database_template",
            "confidence": "database_template_with_inferred_rolls",
            "ready_to_import": True,
            "user_confirmed_inference": True,
            "confirmation_note": "无需 REFramework dump",
            "inferred_fields": ["decorationAssignments", "idealArtianTemplateRolls"],
            "missing_fields": [],
            "warnings": ["ARTIAN_IDEAL_TEMPLATE_DEFAULT: test"],
        },
        "weapon": {
            "id": 91,
            "name": "斩罪武具次元刀",
            "weaponType": "太刀",
            "weaponTypeKey": "ls",
            "weaponTypeId": 3,
            "rarity": 8,
            "slots": [3, 3, 3],
            "decos": [],
            "artian": {
                "gogma": True,
                "performance": "龙属性类型 · 攻击激化类型",
                "production": ["基础攻击力增强"] * 3,
                "groupSkill": "霸主之魂",
                "seriesSkill": "巨戟龙的默示录",
                "reinforcement": [
                    "锋利度/装填强化EX",
                    "基础攻击力强化EX",
                    "基础攻击力强化EX",
                    "会心率强化EX",
                    "基础攻击力强化Ⅲ",
                ],
                "inferred": True,
            },
        },
        "armor": [
            {"part": "head", "id": 731, "name": "狱焰蛸头盔γ", "rarity": 8, "slots": [1, 1, 1], "decos": []},
            {"part": "body", "id": 682, "name": "纯洁龙铠α", "rarity": 8, "slots": [1], "decos": []},
            {"part": "arms", "id": 703, "name": "千刃龙腕甲α", "rarity": 7, "slots": [2], "decos": []},
            {"part": "waist", "id": 724, "name": "煌雷龙腰甲γ", "rarity": 8, "slots": [], "decos": []},
            {"part": "legs", "id": 730, "name": "波衣龙护腿γ", "rarity": 8, "slots": [3, 1, 1], "decos": []},
        ],
        "charm": {
            "id": 23,
            "name": "痛击护石Ⅲ",
            "rarity": 8,
            "skills": [{"name": "弱点特效", "level": 3}],
            "decos": [],
        },
        "decoration_assignments": [{
            "planId": "p1",
            "rank": 1,
            "assignments": [{
                "slotRef": {
                    "source": "weapon", "part": None, "slotIndex": 2,
                    "level": 3, "slotType": "weapon",
                },
                "decoration": {"name": "超心珠Ⅲ【3】"},
            }],
        }],
    }


class ModExportTests(unittest.TestCase):
    def test_review_exports_mod_compatible_json(self):
        with tempfile.TemporaryDirectory() as td:
            review_path = Path(td) / "review.json"
            final_path = Path(td) / "final.json"
            review_path.write_text(json.dumps(sample_review(), ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "build_loadout_json.py"),
                 str(review_path), str(final_path)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(final_path.read_text(encoding="utf-8"))

        self.assertEqual(payload["format"], "wilds-mod-loadout-1")
        self.assertEqual(payload["name"], "太刀终盘毕业")
        weapon = payload["weapon"]
        self.assertEqual(weapon["slotIndex"], 0)
        self.assertEqual(weapon["weaponTypeId"], 3)
        self.assertEqual(weapon["decos"], [None, None, "超心珠Ⅲ【3】"])
        self.assertEqual(weapon["artian"]["production"], ["基础攻击力增强"] * 3)
        self.assertEqual([piece["slotIndex"] for piece in payload["armor"]], [1, 2, 3, 4, 5])
        self.assertEqual([piece["part"] for piece in payload["armor"]], [0, 1, 2, 3, 4])
        for piece in payload["armor"]:
            self.assertEqual(len(piece["decos"]), 3)
            self.assertTrue(all(d is None or isinstance(d, str) for d in piece["decos"]))
        charm = payload["charm"]
        self.assertEqual(charm["slotIndex"], 6)
        self.assertEqual(charm["skillNames"], {"弱点特效": 3})
        self.assertEqual(len(charm["decos"]), 3)

        errors, warnings = validator.validate_payload(payload)
        self.assertEqual(errors, [])
        self.assertTrue(any(w.get("code") == "DATABASE_SNAPSHOT_CHECKED" for w in warnings))
        self.assertFalse(any(w.get("code") == "DATABASE_ID_NOT_GAME_VERIFIED" for w in warnings))


if __name__ == "__main__":
    unittest.main()