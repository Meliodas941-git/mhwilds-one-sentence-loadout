#!/usr/bin/env python3
"""Regression tests for database-backed loadout validation."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_loadout as validator  # noqa: E402


def base_payload() -> dict:
    return {
        "format": "wilds-mod-loadout-1",
        "version": 4,
        "meta": {
            "input_level": "L4_database_candidate_unconfirmed",
            "confidence": "database_candidate_unconfirmed",
            "ready_to_import": False,
            "user_confirmed_inference": False,
            "inferred_fields": ["decorationAssignments"],
            "missing_fields": ["confirmedCharmSlots"],
            "warnings": [],
        },
        "weapon": {
            "id": 69,
            "name": "乌鸦of悬挂者",
            "rarity": 8,
            "slots": [3, 2, 1],
            "decos": [
                {"id": 28, "name": "破龙珠Ⅱ【2】", "slotLevel": 2, "source": "inferred", "verified": False},
                {"id": 27, "name": "破龙珠【1】", "slotLevel": 1, "source": "inferred", "verified": False},
            ],
            "source": "mhdatalab",
            "verified": False,
        },
        "armor": [
            {"part": "head", "id": 847, "name": "女王耳饰α", "rarity": 8, "slots": [3, 1, 1], "decos": [], "source": "mhdatalab"},
            {"part": "body", "id": 737, "name": "冻峰龙铠甲γ", "rarity": 8, "slots": [2, 2], "decos": [], "source": "mhdatalab"},
            {"part": "arms", "id": 733, "name": "狱焰蛸腕甲γ", "rarity": 8, "slots": [3, 1, 1], "decos": [], "source": "mhdatalab"},
            {"part": "waist", "id": 850, "name": "女王腰甲α", "rarity": 8, "slots": [], "decos": [], "source": "mhdatalab"},
            {"part": "legs", "id": 735, "name": "狱焰蛸护腿γ", "rarity": 8, "slots": [2], "decos": [], "source": "mhdatalab"},
        ],
        "charm": {
            "id": 23,
            "name": "痛击护石Ⅲ",
            "rarity": 8,
            "slots": None,
            "skills": [{"name": "弱点特效", "level": 3}],
            "decos": [],
            "source": "mhdatalab",
            "verified": False,
        },
        "decoration_assignments": [
            {
                "slotRef": {"source": "weapon", "part": None, "slotIndex": 1, "level": 2, "slotType": "weapon"},
                "decoration": {"id": 28, "name": "破龙珠Ⅱ【2】", "slotLevel": 2, "source": "inferred", "verified": False},
            },
            {
                "slotRef": {"source": "weapon", "part": None, "slotIndex": 2, "level": 1, "slotType": "weapon"},
                "decoration": {"id": 27, "name": "破龙珠【1】", "slotLevel": 1, "source": "inferred", "verified": False},
            },
        ],
    }


def artian_payload(reinforcement: list[str]) -> dict:
    payload = base_payload()
    payload["weapon"] = {
        "slotIndex": 0,
        "id": 91,
        "name": "斩罪武具次元刀",
        "weaponType": "太刀",
        "weaponTypeKey": "ls",
        "weaponTypeId": 3,
        "rarity": 8,
        "slots": [3, 3, 3],
        "decos": [None, None, None],
        "artian": {
            "gogma": True,
            "performance": "龙属性类型 · 攻击激化类型",
            "production": ["基础攻击力增强"] * 3,
            "groupSkill": "霸主之魂",
            "seriesSkill": "巨戟龙的默示录",
            "reinforcement": reinforcement,
            "inferred": True,
        },
    }
    payload["decoration_assignments"] = []
    payload["meta"]["ready_to_import"] = True
    payload["meta"]["user_confirmed_inference"] = True
    payload["meta"]["missing_fields"] = []
    return payload


class ValidateLoadoutTests(unittest.TestCase):
    def test_valid_database_export_passes(self):
        errors, warnings = validator.validate_payload(base_payload(), load_db=True)
        self.assertEqual(errors, [])
        self.assertTrue(any(w.get("code") == "NOT_READY_TO_IMPORT" for w in warnings))

    def test_weapon_slot_mismatch_detected(self):
        payload = base_payload()
        payload["weapon"]["slots"] = [3, 3, 1]
        errors, _ = validator.validate_payload(payload)
        self.assertIn("WEAPON_SLOT_MISMATCH", {e["code"] for e in errors})

    def test_armor_decoration_with_weapon_only_bead_detected(self):
        payload = base_payload()
        payload["weapon"]["decos"] = [payload["weapon"]["decos"][0]]
        payload["decoration_assignments"][1] = {
            "slotRef": {"source": "armor", "part": "head", "slotIndex": 1, "level": 1, "slotType": "armor"},
            "decoration": {"id": 27, "name": "破龙珠【1】", "slotLevel": 1, "source": "inferred", "verified": False},
        }
        payload["armor"][0]["decos"] = [{"id": 27, "name": "破龙珠【1】", "slotLevel": 1}]
        errors, _ = validator.validate_payload(payload)
        codes = {e["code"] for e in errors}
        self.assertIn("DECORATION_SLOT_INCOMPATIBLE", codes)

    def test_decoration_slot_level_mismatch_detected(self):
        payload = base_payload()
        payload["decoration_assignments"][0]["slotRef"]["level"] = 3
        errors, _ = validator.validate_payload(payload)
        codes = {e["code"] for e in errors}
        self.assertIn("SLOT_REFERENCE_LEVEL_MISMATCH", codes)

    def test_flat_decos_divergence_detected(self):
        payload = base_payload()
        payload["weapon"]["decos"] = payload["weapon"]["decos"][:1]
        errors, _ = validator.validate_payload(payload)
        self.assertIn("FLAT_DECOS_MISMATCH", {e["code"] for e in errors})

    def test_inferred_ready_without_confirmation_detected(self):
        payload = base_payload()
        payload["meta"]["ready_to_import"] = True
        payload["meta"]["missing_fields"] = []
        errors, _ = validator.validate_payload(payload)
        codes = {e["code"] for e in errors}
        self.assertIn("INFERRED_NOT_CONFIRMED", codes)

    def test_skill_cap_exceeded_detected(self):
        errors = []
        validator.validate_skill_caps({"攻击": 6}, errors, validator.load_database())
        self.assertIn("SKILL_LEVEL_EXCEEDED", {e["code"] for e in errors})

    def test_duplicate_slot_assignment_detected(self):
        payload = base_payload()
        payload["decoration_assignments"][1]["slotRef"] = copy.deepcopy(payload["decoration_assignments"][0]["slotRef"])
        errors, _ = validator.validate_payload(payload)
        self.assertIn("DUPLICATE_SLOT_ASSIGNMENT", {e["code"] for e in errors})

    def test_aligned_mod_flat_decos_pass(self):
        payload = base_payload()
        payload["weapon"]["decos"] = [None, "破龙珠Ⅱ【2】", "破龙珠【1】"]
        errors, _ = validator.validate_payload(payload)
        self.assertEqual(errors, [])

    def test_mod_artian_fields_pass_without_dump_warning(self):
        payload = base_payload()
        payload["weapon"] = {
            "slotIndex": 0,
            "id": 91,
            "name": "斩罪武具次元刀",
            "weaponType": "太刀",
            "weaponTypeKey": "ls",
            "weaponTypeId": 3,
            "rarity": 8,
            "slots": [3, 3, 3],
            "decos": [None, None, None],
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
        }
        payload["decoration_assignments"] = []
        payload["meta"]["ready_to_import"] = True
        payload["meta"]["user_confirmed_inference"] = True
        payload["meta"]["missing_fields"] = []
        errors, warnings = validator.validate_payload(payload)
        self.assertEqual(errors, [])
        codes = {w.get("code") for w in warnings}
        self.assertNotIn("DATABASE_ID_NOT_GAME_VERIFIED", codes)
        self.assertIn("DATABASE_SNAPSHOT_CHECKED", codes)

    def test_mod_artian_bad_reinforcement_count_detected(self):
        payload = base_payload()
        payload["weapon"]["artian"] = {
            "gogma": True,
            "performance": "龙属性类型 · 攻击激化类型",
            "production": ["基础攻击力增强"] * 3,
            "groupSkill": "霸主之魂",
            "seriesSkill": "巨戟龙的默示录",
            "reinforcement": ["属性强化EX"],
        }
        errors, _ = validator.validate_payload(payload)
        self.assertIn("INVALID_ARTIAN_FIELDS", {e["code"] for e in errors})

    def test_artian_three_same_ex_detected(self):
        payload = artian_payload([
            "基础攻击力强化EX",
            "基础攻击力强化EX",
            "基础攻击力强化EX",
            "会心率强化EX",
            "锋利度/装填强化EX",
        ])
        errors, _ = validator.validate_payload(payload)
        codes = {e["code"] for e in errors}
        self.assertIn("ARTIAN_EX_COUNT_EXCEEDED", codes)
        self.assertNotIn("ARTIAN_CATEGORY_COUNT_EXCEEDED", codes)

    def test_artian_five_element_entries_detected(self):
        payload = artian_payload([
            "属性强化EX",
            "属性强化EX",
            "属性强化Ⅱ",
            "属性强化Ⅱ",
            "属性强化Ⅱ",
        ])
        errors, _ = validator.validate_payload(payload)
        codes = {e["code"] for e in errors}
        self.assertIn("ARTIAN_CATEGORY_COUNT_EXCEEDED", codes)
        self.assertNotIn("ARTIAN_EX_COUNT_EXCEEDED", codes)

    def test_artian_all_ex_cross_category_passes(self):
        payload = artian_payload([
            "基础攻击力强化EX",
            "基础攻击力强化EX",
            "会心率强化EX",
            "会心率强化EX",
            "属性强化EX",
        ])
        errors, _ = validator.validate_payload(payload)
        self.assertEqual(errors, [])

    def test_all_shipped_restoration_templates_pass_limits(self):
        doc = __import__("json").loads(
            (ROOT / "data" / "artian_mechanical_bases.json").read_text(encoding="utf-8")
        )
        self.assertEqual(doc["restorationRules"]["maxExPerCategory"], 2)
        for branch, reinforcement in doc["defaults"]["reinforcement"].items():
            with self.subTest(branch=branch):
                errors: list[dict] = []
                validator.validate_artian(artian_payload(reinforcement), errors)
                self.assertEqual(errors, [])


class ArtianGameGradeTests(unittest.TestCase):
    def test_attribute_grade_iii_rejected(self):
        payload = artian_payload(["属性强化EX", "属性强化EX", "属性强化Ⅲ", "属性强化Ⅱ", "锋利度/装填强化EX"])
        errors, _ = validator.validate_payload(payload)
        self.assertIn("ARTIAN_GRADE_NOT_IN_GAME", {e["code"] for e in errors})

    def test_sharpness_grade_ii_rejected(self):
        payload = artian_payload(["基础攻击力强化EX", "基础攻击力强化EX", "会心率强化EX", "锋利度/装填强化Ⅱ", "基础攻击力强化Ⅲ"])
        errors, _ = validator.validate_payload(payload)
        self.assertIn("ARTIAN_GRADE_NOT_IN_GAME", {e["code"] for e in errors})

    def test_attribute_grade_ii_and_sharpness_ex_pass(self):
        payload = artian_payload(["属性强化EX", "属性强化EX", "属性强化Ⅱ", "属性强化Ⅱ", "锋利度/装填强化EX"])
        errors, _ = validator.validate_payload(payload)
        self.assertEqual(errors, [])

    def test_all_shipped_variants_use_game_existing_grades(self):
        doc = __import__("json").loads(
            (ROOT / "data" / "artian_mechanical_bases.json").read_text(encoding="utf-8")
        )
        for family, variants in doc["restorationVariants"].items():
            for variant in variants:
                with self.subTest(family=family, variant=variant.get("id")):
                    errors: list[dict] = []
                    validator.validate_artian(artian_payload(variant["slots"]), errors)
                    self.assertNotIn("ARTIAN_GRADE_NOT_IN_GAME", {e["code"] for e in errors})
                    self.assertNotIn("ARTIAN_RESTORATION_INVALID", {e["code"] for e in errors})
                    self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()