#!/usr/bin/env python3
"""Tests for test.14: limit-break armor slots and default sub-weapon hunting horn."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import loadout_defaults as defaults  # noqa: E402
import validate_loadout as validator  # noqa: E402


def sample_review() -> dict:
    review = {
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
    return review


def export_review(review: dict) -> dict:
    with tempfile.TemporaryDirectory() as td:
        review_path = Path(td) / "review.json"
        final_path = Path(td) / "final.json"
        review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_loadout_json.py"), str(review_path), str(final_path)],
            capture_output=True, text=True, timeout=60,
        )
        if proc.returncode != 0:
            raise AssertionError(proc.stderr)
        return json.loads(final_path.read_text(encoding="utf-8"))


class LimitBreakSlotTests(unittest.TestCase):
    def test_known_transcended_layouts(self):
        self.assertEqual(defaults.limit_break_slots([2, 1, 1], 6), [3, 2, 1])  # 护火龙腕甲β
        self.assertEqual(defaults.limit_break_slots([2, 2, 1], 6), [3, 3, 1])  # 火龙护腿β
        self.assertEqual(defaults.limit_break_slots([2], 6), [3, 1])  # 护雷颚龙头盔β
        self.assertEqual(defaults.limit_break_slots([3], 6), [3, 1])  # 泡狐龙护腿β
        self.assertEqual(defaults.limit_break_slots([2, 1], 5), [3, 2, 1])
        self.assertEqual(defaults.limit_break_slots([3, 3, 1], 5), [3, 3, 2])
        self.assertEqual(defaults.limit_break_slots([3, 2, 1], 8), [3, 2, 1])

    def test_armor_table_has_transcended_slots(self):
        doc = json.loads((ROOT / "data" / "armor.json").read_text(encoding="utf-8"))
        armor = {a["name"]: a for a in doc["armor"]}
        self.assertEqual(armor["护火龙腕甲β"]["slotsTranscended"], [3, 2, 1])
        self.assertEqual(armor["护雷颚龙头盔β"]["slotsTranscended"], [3, 1])
        self.assertEqual(armor["海龙头盔β"]["slotsTranscended"], [3, 2, 1])


class DefaultSubweaponTests(unittest.TestCase):
    def test_physical_default_is_gallows_horn(self):
        review = sample_review()
        sub = defaults.make_default_subweapon(review, review["weapon"])
        self.assertEqual(sub["name"], "护锁刃笛·加拉哈德")
        self.assertEqual(sub["id"], 46)
        self.assertEqual(sub["weaponTypeId"], 5)
        self.assertEqual(sub["slots"], [3, 3, 1])
        self.assertEqual(sub["decos"], ["攻击珠Ⅲ【3】", "超心珠Ⅲ【3】", "攻击珠【1】"])
        self.assertEqual(sub["branch"], "physical")

    def test_elemental_default_is_ice_horn(self):
        review = sample_review()
        review["weapon"]["artian"]["performance"] = "龙属性类型 · 属性激化类型"
        sub = defaults.make_default_subweapon(review, review["weapon"])
        self.assertEqual(sub["name"], "断崖金属风琴")
        self.assertEqual(sub["id"], 40)
        self.assertEqual(sub["slots"], [3, 2, 1])
        self.assertEqual(sub["decos"], ["鼓笛·攻击珠【3】", "攻击珠Ⅱ【2】", "攻击珠【1】"])
        self.assertEqual(sub["branch"], "elemental")

    def test_main_horn_uses_alt_default(self):
        review = sample_review()
        review["weapon"] = {"name": "护锁刃笛·加拉哈德", "id": 46, "weaponType": "狩猎笛", "weaponTypeKey": "hh", "weaponTypeId": 5, "rarity": 8, "slots": [3, 3, 1], "artian": {"performance": "龙属性类型 · 攻击激化类型"}}
        sub = defaults.make_default_subweapon(review, review["weapon"])
        self.assertEqual(sub["name"], "锁刃笛·加拉哈德")
        self.assertEqual(sub["id"], 75)

        review["weapon"] = {"name": "断崖金属风琴", "id": 40, "weaponType": "狩猎笛", "weaponTypeKey": "hh", "weaponTypeId": 5, "rarity": 8, "slots": [3, 2, 1], "artian": {"performance": "龙属性类型 · 属性激化类型"}}
        sub = defaults.make_default_subweapon(review, review["weapon"])
        self.assertEqual(sub["name"], "雷笛雷电角")
        self.assertEqual(sub["id"], 84)

    def test_policy_none_disables_default(self):
        review = sample_review()
        review["subWeaponPolicy"] = "none"
        self.assertIsNone(defaults.make_default_subweapon(review, review["weapon"]))
        payload = export_review(review)
        self.assertNotIn("subWeapon", payload)


class SubweaponExportValidationTests(unittest.TestCase):
    def test_export_physical_and_elemental_with_validation(self):
        for performance, expected_name in (
            ("龙属性类型 · 攻击激化类型", "护锁刃笛·加拉哈德"),
            ("龙属性类型 · 属性激化类型", "断崖金属风琴"),
        ):
            with self.subTest(performance=performance):
                review = sample_review()
                review["weapon"]["artian"]["performance"] = performance
                payload = export_review(review)
                self.assertEqual(payload["subWeapon"]["name"], expected_name)
                self.assertEqual(payload["subWeapon"]["slotIndex"], 7)
                self.assertEqual(payload["subWeapon"]["weaponTypeId"], 5)
                self.assertTrue(all(isinstance(d, str) for d in payload["subWeapon"]["decos"]))
                sub_assign = [a for a in payload["decoration_assignments"] if a["slotRef"]["source"] == "subWeapon"]
                self.assertEqual(len(sub_assign), len(payload["subWeapon"]["slots"]))
                errors, _ = validator.validate_payload(payload)
                self.assertEqual(errors, [])

    def test_export_with_transcended_r6_armor_slots(self):
        review = sample_review()
        # 护火龙腕甲β R6：基础 [2,1,1] -> 限界突破 [3,2,1]；旧配装写法应通过校验。
        review["armor"][2] = {
            "part": "arms", "id": 381, "name": "护火龙腕甲β", "rarity": 6,
            "upgrade": "max", "slots": [3, 2, 1], "decos": [],
        }
        review["decoration_assignments"][0]["assignments"].extend([
            {
                "slotRef": {"source": "armor", "part": "arms", "slotIndex": 0, "level": 3, "slotType": "armor"},
                "decoration": {"name": "痛击珠【3】"},
            },
            {
                "slotRef": {"source": "armor", "part": "arms", "slotIndex": 1, "level": 2, "slotType": "armor"},
                "decoration": {"name": "浑身珠【2】"},
            },
            {
                "slotRef": {"source": "armor", "part": "arms", "slotIndex": 2, "level": 1, "slotType": "armor"},
                "decoration": {"name": "抗狂珠【1】"},
            },
        ])
        payload = export_review(review)
        self.assertEqual(payload["subWeapon"]["name"], "护锁刃笛·加拉哈德")
        errors, _ = validator.validate_payload(payload)
        self.assertEqual(errors, [])

    def test_wrong_subweapon_slot_deco_rejected(self):
        review = sample_review()
        review["subWeapon"] = {"name": "断崖金属风琴", "decos": ["攻击珠Ⅲ【3】", "攻击珠Ⅱ【2】", "攻击珠【1】"]}
        # 断崖金属风琴是 [3,2,1]；若写 3/3/1 会被校验判为副武器孔位不符。
        review["subWeapon"]["slots"] = [3, 3, 1]
        payload = export_review(review)
        errors, _ = validator.validate_payload(payload)
        self.assertIn("SUBWEAPON_SLOT_MISMATCH", {e["code"] for e in errors})


class SubweaponCollisionAndDecoTests(unittest.TestCase):
    def _weapon_deco_db(self):
        doc = json.loads((ROOT / "data" / "decorations.json").read_text(encoding="utf-8"))
        return {d["name"]: d for d in doc["decorations"]}

    def test_explicit_sub_same_as_main_replaced_by_horn(self):
        review = sample_review()
        review["subWeapon"] = {"name": "斩罪武具次元刀"}
        payload = export_review(review)
        self.assertEqual(payload["weapon"]["name"], "斩罪武具次元刀")
        self.assertEqual(payload["subWeapon"]["name"], "护锁刃笛·加拉哈德")
        self.assertNotEqual(payload["subWeapon"]["name"], payload["weapon"]["name"])
        self.assertTrue(payload["subWeapon"].get("replacedDuplicate"))
        self.assertIn("SUBWEAPON_COLLISION_REPLACED", " ".join(map(str, payload["meta"]["warnings"])))
        errors, _ = validator.validate_payload(payload)
        self.assertEqual(errors, [])

    def test_explicit_same_default_horn_cascades_to_alt(self):
        review = sample_review()
        review["weapon"] = {
            "id": 46, "name": "护锁刃笛·加拉哈德", "weaponType": "狩猎笛", "weaponTypeKey": "hh",
            "weaponTypeId": 5, "rarity": 8, "slots": [3, 3, 1],
            "artian": {"performance": "龙属性类型 · 攻击激化类型"},
        }
        review["subWeapon"] = {"name": "护锁刃笛·加拉哈德"}
        sub = defaults.make_default_subweapon(review, review["weapon"])
        self.assertEqual(sub["name"], "锁刃笛·加拉哈德")
        self.assertNotEqual(sub["name"], review["weapon"]["name"])
        self.assertEqual(sub["replacement"] if "replacement" in sub else sub["replacedDuplicate"], "护锁刃笛·加拉哈德")

    def test_explicit_same_ice_horn_cascades_to_thunder_horn(self):
        review = sample_review()
        review["weapon"] = {
            "id": 40, "name": "断崖金属风琴", "weaponType": "狩猎笛", "weaponTypeKey": "hh",
            "weaponTypeId": 5, "rarity": 8, "slots": [3, 2, 1],
            "artian": {"performance": "龙属性类型 · 属性激化类型"},
        }
        review["subWeapon"] = {"name": "断崖金属风琴"}
        sub = defaults.make_default_subweapon(review, review["weapon"])
        self.assertEqual(sub["name"], "雷笛雷电角")
        self.assertNotEqual(sub["name"], "断崖金属风琴")

    def test_explicit_different_element_weapon_gets_its_element_decos(self):
        review = sample_review()
        review["weapon"] = {
            "id": 92, "name": "永别破镜之钥", "weaponType": "双刀", "weaponTypeKey": "db",
            "weaponTypeId": 2, "rarity": 8, "slots": [3, 3, 3],
            "artian": {
                "gogma": True, "performance": "龙属性类型 · 属性激化类型",
                "production": ["基础攻击力增强"] * 3,
                "groupSkill": "霸主之魂", "seriesSkill": "黑蚀龙之力",
                "reinforcement": ["属性强化EX", "属性强化EX", "属性强化Ⅱ", "属性强化Ⅱ", "锋利度/装填强化EX"],
                "inferred": True,
            },
        }
        review["subWeapon"] = {"name": "断崖金属双剑"}
        payload = export_review(review)
        sub = payload["subWeapon"]
        self.assertEqual(sub["name"], "断崖金属双剑")
        self.assertEqual(sub["slots"], [3, 2, 1])
        self.assertEqual(sub["decos"], ["冰结珠Ⅲ【3】", "冰结珠Ⅱ【2】", "冰结珠【1】"])
        self.assertEqual(sub["element"], "ice")
        db = self._weapon_deco_db()
        for name in sub["decos"]:
            self.assertEqual(db[name]["allowedOn"], "weapon")
        errors, _ = validator.validate_payload(payload)
        self.assertEqual(errors, [])

    def test_different_element_preference_clones_artian_base_and_swaps_element_jewel(self):
        review = sample_review()
        review["weapon"] = {
            "id": 92, "name": "永别破镜之钥", "weaponType": "双刀", "weaponTypeKey": "db",
            "weaponTypeId": 2, "rarity": 8, "slots": [3, 3, 3],
            "artian": {
                "gogma": True, "performance": "龙属性类型 · 属性激化类型",
                "production": ["基础攻击力增强"] * 3,
                "groupSkill": "霸主之魂", "seriesSkill": "黑蚀龙之力",
                "reinforcement": ["属性强化EX", "属性强化EX", "属性强化Ⅱ", "属性强化Ⅱ", "锋利度/装填强化EX"],
                "inferred": True,
            },
        }
        review["weapon"]["decos"] = ["超心珠Ⅲ【3】", "破龙·昂扬珠【3】", "刚刃珠Ⅲ【3】"]
        review["decoration_assignments"][0]["assignments"] = [
            {"slotRef": {"source": "weapon", "part": None, "slotIndex": 0, "level": 3, "slotType": "weapon"}, "decoration": {"name": "超心珠Ⅲ【3】"}},
            {"slotRef": {"source": "weapon", "part": None, "slotIndex": 1, "level": 3, "slotType": "weapon"}, "decoration": {"name": "破龙·昂扬珠【3】"}},
            {"slotRef": {"source": "weapon", "part": None, "slotIndex": 2, "level": 3, "slotType": "weapon"}, "decoration": {"name": "刚刃珠Ⅲ【3】"}},
        ]
        review["subWeaponPreference"] = "different_element"
        sub = defaults.make_default_subweapon(review, review["weapon"])
        self.assertEqual(sub["selection"], "different_element_same_type")
        self.assertEqual(sub["name"], "永别破镜之钥")
        self.assertEqual(sub["weaponType"], "双刀")
        self.assertEqual(sub["element"], "fire")
        self.assertEqual(sub["artian"]["performance"], "火属性类型 · 属性激化类型")
        self.assertTrue(sub["artian"]["inferred"])
        self.assertEqual(sub["decos"], ["超心珠Ⅲ【3】", "火炎·昂扬珠【3】", "刚刃珠Ⅲ【3】"])
        self.assertTrue(sub["sameBaseDifferentElement"])
        payload = export_review(review)
        self.assertEqual(payload["subWeapon"]["decos"], ["超心珠Ⅲ【3】", "火炎·昂扬珠【3】", "刚刃珠Ⅲ【3】"])
        self.assertEqual(payload["subWeapon"]["artian"]["performance"], "火属性类型 · 属性激化类型")
        errors, _ = validator.validate_payload(payload)
        self.assertEqual(errors, [])

    def test_explicit_same_base_different_element_allowed_and_re_elementized(self):
        review = sample_review()
        review["weapon"] = {
            "id": 92, "name": "永别破镜之钥", "weaponType": "双刀", "weaponTypeKey": "db",
            "weaponTypeId": 2, "rarity": 8, "slots": [3, 3, 3],
            "artian": {
                "gogma": True, "performance": "龙属性类型 · 属性激化类型",
                "production": ["基础攻击力增强"] * 3,
                "groupSkill": "霸主之魂", "seriesSkill": "黑蚀龙之力",
                "reinforcement": ["属性强化EX", "属性强化EX", "属性强化Ⅱ", "属性强化Ⅱ", "锋利度/装填强化EX"],
                "inferred": True,
            },
        }
        review["decoration_assignments"][0]["assignments"] = [
            {"slotRef": {"source": "weapon", "part": None, "slotIndex": 0, "level": 3, "slotType": "weapon"}, "decoration": {"name": "超心珠Ⅲ【3】"}},
            {"slotRef": {"source": "weapon", "part": None, "slotIndex": 1, "level": 3, "slotType": "weapon"}, "decoration": {"name": "破龙·昂扬珠【3】"}},
            {"slotRef": {"source": "weapon", "part": None, "slotIndex": 2, "level": 3, "slotType": "weapon"}, "decoration": {"name": "刚刃珠Ⅲ【3】"}},
        ]
        review["subWeapon"] = {
            "name": "永别破镜之钥",
            "artian": dict(review["weapon"]["artian"], performance="火属性类型 · 属性激化类型", inferred=True),
            "slots": [3, 3, 3],
            "decos": ["超心珠Ⅲ【3】", "破龙·昂扬珠【3】", "刚刃珠Ⅲ【3】"],
        }
        self.assertFalse(defaults.weapons_conflict(review["weapon"], review["subWeapon"]))
        self.assertTrue(defaults.weapons_conflict(
            review["weapon"], dict(review["weapon"], slotIndex=7)
        ))
        payload = export_review(review)
        sub = payload["subWeapon"]
        self.assertEqual(sub["name"], "永别破镜之钥")
        self.assertEqual(sub["artian"]["performance"], "火属性类型 · 属性激化类型")
        self.assertEqual(sub["decos"], ["超心珠Ⅲ【3】", "火炎·昂扬珠【3】", "刚刃珠Ⅲ【3】"])
        self.assertTrue(sub.get("sameBaseDifferentElement"))
        errors, _ = validator.validate_payload(payload)
        self.assertEqual(errors, [])

    def test_armor_deco_in_horn_slot_is_replaced_with_weapon_deco(self):
        review = sample_review()
        review["weapon"]["artian"]["performance"] = "龙属性类型 · 属性激化类型"
        review["subWeapon"] = {"name": "断崖金属风琴", "decos": ["痛击珠【3】", "攻击珠Ⅱ【2】", "攻击珠【1】"]}
        payload = export_review(review)
        sub = payload["subWeapon"]
        self.assertNotIn("痛击珠【3】", sub["decos"])
        self.assertIn("痛击珠【3】", sub.get("rejectedDecos", []))
        self.assertEqual(sub["decos"][0], "鼓笛·攻击珠【3】")
        db = self._weapon_deco_db()
        for idx, level in enumerate(sub["slots"]):
            bead = sub["decos"][idx]
            self.assertEqual(db[bead]["allowedOn"], "weapon")
            self.assertLessEqual(db[bead]["slotLevel"], level)
        errors, _ = validator.validate_payload(payload)
        self.assertEqual(errors, [])

    def test_validator_rejects_duplicate_subweapon_even_if_external_json(self):
        review = sample_review()
        payload = export_review(review)
        payload["subWeapon"] = json.loads(json.dumps(payload["weapon"], ensure_ascii=False))
        payload["subWeapon"]["slotIndex"] = 7
        errors, _ = validator.validate_payload(payload)
        self.assertIn("SUBWEAPON_DUPLICATES_MAIN", {e["code"] for e in errors})


if __name__ == "__main__":
    unittest.main()