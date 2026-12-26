#!/usr/bin/env python3
"""v0.5.4-test.7 regression tests: R8 charms, slot filling and set weights."""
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

import build_loadout_search as search  # noqa: E402
import validate_loadout as validator  # noqa: E402


def load_data(name: str):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


class R8CharmRuleUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = load_data("random_charm_rules.json")
        cls.skills = load_data("skills.json")["skills"]
        cls.alias = search.build_skill_alias(cls.skills)
        cls.max_levels = {n: v.get("maxLevel", 1) for n, v in cls.skills.items()}
        cls.charms = load_data("charms.json")["charms"]

    def test_r8_reference_combo_matches_official_template(self):
        # 参考校服护石：攻击2 + 拔刀术【技】1 + 挑战者1，3×1 级孔
        tpl = search.match_r8_template(
            [("攻击", 2), ("拔刀术【技】", 1), ("挑战者", 1)],
            self.rules, self.alias, slot_points=13,
        )
        self.assertIsNotNone(tpl)
        self.assertEqual(tpl["slotPoints"], 13)
        self.assertEqual(tpl["skillPoints"], [2, 1, 10])

    def test_r8_invalid_pool_combo_rejected(self):
        tpl = search.match_r8_template(
            [("攻击", 3), ("超会心", 1), ("挑战者", 1)],
            self.rules, self.alias, slot_points=13,
        )
        self.assertIsNone(tpl)

    def test_generated_r8_charms_use_mod_fields_and_max_slots(self):
        charms = search.generate_r8_random_charms(
            self.rules, self.charms, {"弱点特效": 5}, {"攻击": 5, "超会心": 5},
            12, self.max_levels, self.alias, {"攻击": 45, "超会心": 60, "挑战者": 44},
        )
        self.assertEqual(len(charms), 12)
        for charm in charms:
            self.assertTrue(charm["isRandom"])
            self.assertTrue(charm["random"])
            self.assertEqual(charm["charmRank"], 8)
            self.assertEqual(charm["charmTypeId"], 192)
            self.assertEqual(charm["slotLevels"], [1, 1, 1])
            self.assertEqual([s["slotType"] for s in charm["slots"]], ["weapon", "armor", "armor"])
            self.assertGreaterEqual(len(charm["skills"]), 1)
            self.assertLessEqual(len(charm["skills"]), 3)
            self.assertIsNotNone(search.match_r8_template(
                [(s["name"], s["level"]) for s in charm["skills"]],
                self.rules, self.alias, slot_points=13,
            ))

    def test_highest_production_charms_are_fixed_r8(self):
        picked = search.highest_production_charms(
            self.charms, {"弱点特效": 3}, {"攻击": 5}, 10, self.alias,
        )
        self.assertTrue(picked)
        self.assertTrue(all(not c.get("isRandom") for c in picked))
        self.assertTrue(all(int(c.get("rarity") or 0) == 8 for c in picked))


class PlaystyleAndSetWeightUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skills = load_data("skills.json")["skills"]
        cls.max_levels = {n: v.get("maxLevel", 1) for n, v in cls.skills.items()}
        cls.decorations = load_data("decorations.json")["decorations"]

    def test_playstyle_table_covers_all_weapons_and_branches(self):
        table = load_data("playstyle_jewel_priority.json")["weapons"]
        for wt in ("gs", "ls", "db", "sns", "hammer", "hh", "lance", "gl", "sa", "cb", "ig", "bow", "lbg", "hbg"):
            self.assertIn(wt, table)
            for branch in ("physical", "elemental"):
                entry = table[wt][branch]
                for tier in ("core", "output_tier1", "comfort", "survival"):
                    self.assertIsInstance(entry[tier], list)
                    self.assertTrue(entry[tier])
        ls_weights = search.flatten_jewel_priority(load_data("playstyle_jewel_priority.json"), "ls", "physical", None)
        self.assertGreater(ls_weights["超会心"], ls_weights["纳刀术"])
        self.assertGreater(ls_weights["纳刀术"], ls_weights["防御"])
        dragon_weights = search.flatten_jewel_priority(load_data("playstyle_jewel_priority.json"), "ls", "elemental", "dragon")
        self.assertGreater(dragon_weights["龙属性攻击强化"], 0)

    def test_remaining_slots_filled_by_weapon_priority_not_survival_first(self):
        slot_layout = [
            {"source": "weapon", "part": None, "slotIndex": 0, "level": 3, "slotType": "weapon"},
            {"source": "armor", "part": "head", "slotIndex": 0, "level": 1, "slotType": "armor"},
        ]
        decos = [
            {"id": 1, "name": "攻击珠Ⅲ【3】", "slotLevel": 3, "allowedOn": "weapon",
             "skills": [{"name": "攻击", "level": 3}], "source": "mhdatalab", "verified": True},
            {"id": 131, "name": "防御珠【1】", "slotLevel": 1, "allowedOn": "armor",
             "skills": [{"name": "防御", "level": 1}], "source": "mhdatalab", "verified": True},
            {"id": 113, "name": "缓冲珠【1】", "slotLevel": 1, "allowedOn": "armor",
             "skills": [{"name": "缓冲", "level": 1}], "source": "mhdatalab", "verified": True},
        ]
        weights = {"攻击": 45.0, "缓冲": 17.0, "防御": 9.0}
        assignments = search.fill_remaining_decorations(
            [], slot_layout, decos, {}, self.max_levels, weights,
        )
        self.assertEqual(len(assignments), 2)
        self.assertEqual(assignments[0]["slot_index"], 0)
        self.assertEqual(assignments[0]["decoration"]["name"], "攻击珠Ⅲ【3】")
        self.assertEqual(assignments[1]["slot_index"], 1)
        # 舒适（缓冲）优先于生存（防御）
        self.assertEqual(assignments[1]["decoration"]["name"], "缓冲珠【1】")

    def test_remaining_fill_respects_skill_cap_and_slot_type(self):
        slot_layout = [
            {"source": "weapon", "part": None, "slotIndex": 0, "level": 1, "slotType": "weapon"},
            {"source": "armor", "part": "head", "slotIndex": 0, "level": 1, "slotType": "armor"},
        ]
        decos = [
            {"id": 1, "name": "攻击珠【1】", "slotLevel": 1, "allowedOn": "weapon",
             "skills": [{"name": "攻击", "level": 1}], "source": "mhdatalab", "verified": True},
            {"id": 131, "name": "防御珠【1】", "slotLevel": 1, "allowedOn": "armor",
             "skills": [{"name": "防御", "level": 1}], "source": "mhdatalab", "verified": True},
        ]
        weights = {"攻击": 45.0, "防御": 9.0}
        # 攻击已满 5 级：武器孔不能继续塞攻击；防具孔也不能装武器珠
        assignments = search.fill_remaining_decorations(
            [], slot_layout, decos, {"攻击": 5}, self.max_levels, weights,
        )
        self.assertEqual(len(assignments), 1)
        self.assertEqual(assignments[0]["slot_index"], 1)
        self.assertEqual(assignments[0]["decoration"]["name"], "防御珠【1】")

    def test_set_bonus_weight_scales_score(self):
        rules = [{"skillId": 7, "pieces": 3, "weight": 2.0}]
        base = search.set_policy_score({7: 3}, rules)
        self.assertEqual(base, 2.0)
        self.assertEqual(search.set_policy_score({7: 3}, rules, 2.5), 5.0)
        self.assertEqual(search.set_policy_score({7: 1}, rules, 2.5), base * 0.12 * 2.5)

    def test_prepare_state_does_not_double_count_seeded_weapon_set_pieces(self):
        armor_doc = load_data("armor.json")
        skills_doc = load_data("skills.json")
        series_by_id = {s["id"]: s for s in armor_doc.get("series", []) if s.get("id") is not None}
        series_skill_by_id = {e["id"]: e for e in skills_doc.get("series", {}).values() if e.get("id") is not None}
        alias = search.build_skill_alias(skills_doc["skills"])
        mech_doc = load_data("artian_mechanical_bases.json")
        weapon, err = search.build_mechanical_weapon("ls", None, {"artian": {}}, mech_doc)
        self.assertIsNone(err)
        seeded = {int(k): 1 for k in range(1, 50)}  # 模拟束搜索已带入初始计数
        item = {
            "state": {
                "pieces": {part: None for part in search.PARTS},
                "skills": {},
                "series": {},
                "bonusCounts": seeded,
                "score": 0.0,
            },
            "score": 0.0,
        }
        search.prepare_state(item, {}, series_by_id, series_skill_by_id, alias, weapon)
        counts = item.get("bonusCounts") or {}
        self.assertTrue(counts)
        # 只应有该武器两条发动技能各 1 件，不能把 seeded 的 1 再加一遍
        self.assertTrue(all(v == 1 for v in counts.values()), counts)

    def test_artian_group_and_series_skills_count_one_piece_each(self):
        mech_doc = load_data("artian_mechanical_bases.json")
        weapon, err = search.build_mechanical_weapon("ls", None, {"artian": {}}, mech_doc)
        self.assertIsNone(err)
        contrib = weapon["artian"]["weaponSetContribution"]
        self.assertEqual(contrib["countingPolicy"], "verified_template")
        names = {x["name"] for x in contrib["series"]}
        self.assertEqual(names, {"巨戟龙的默示录", "霸主之魂"})
        self.assertTrue(all(x["pieces"] == 1 for x in contrib["series"]))
        # 默认动态复原词条池中，物理近战评分最高的是会心Ⅲ混合候选（EX+Ⅲ），应通过校验
        self.assertEqual(weapon["artianSpec"]["reinforcement"][-1], "会心率强化Ⅲ")
        self.assertEqual(weapon["artianSpec"]["groupSkill"], "霸主之魂")
        self.assertEqual(weapon["artianSpec"]["seriesSkill"], "巨戟龙的默示录")
        self.assertTrue(weapon["artianSpec"]["restorationSelection"].get("evaluated"))


class R6EndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.tmp_path = Path(cls.tmp.name)
        cls.request = {
            "query": "test.6 太刀终盘回归",
            "weaponType": "太刀",
            "stage": "endgame",
            "set_bonus_weight": 1.2,
            "constraints": {
                "maxWeapons": 1,
                "beamWidth": 280,
                "topPiecesPerPart": 10,
                "maxArmorStates": 320,
                "maxCandidates": 2,
                "maxCharms": 16,
                "maxDecorationPlans": 2,
            },
        }
        cls.result, cls.review_paths, cls.final_payload = cls._run_search(
            cls.tmp_path / "default",
            cls.request,
        )

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def _run_search(cls, base: Path, request: dict):
        base.mkdir(parents=True, exist_ok=True)
        req_path = base / "request.json"
        out_path = base / "search.json"
        review_dir = base / "review"
        req_path.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_loadout_search.py"),
             str(req_path), "--output", str(out_path),
             "--export-review-dir", str(review_dir)],
            capture_output=True, text=True, timeout=180,
        )
        assert proc.returncode == 0, proc.stderr
        result = json.loads(out_path.read_text(encoding="utf-8"))
        review_paths = sorted(review_dir.glob("review_*.json"))
        assert review_paths, "no review exported"
        final_path = base / "final.json"
        proc2 = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_loadout_json.py"),
             str(review_paths[0]), str(final_path)],
            capture_output=True, text=True, timeout=60,
        )
        assert proc2.returncode == 0, proc2.stderr
        payload = json.loads(final_path.read_text(encoding="utf-8"))
        return result, review_paths, payload

    def test_search_defaults_to_r8_charm_and_full_slot_fill(self):
        self.assertEqual(self.result["version"], "0.5.4-test.16")
        self.assertEqual(self.result["filters"]["charmPolicy"], "r8_random")
        self.assertAlmostEqual(self.result["filters"]["setBonusWeight"], 1.2)
        candidate = self.result["candidates"][0]
        charm = candidate["charm"]
        self.assertTrue(charm["isRandom"])
        self.assertEqual(charm["charmRank"], 8)
        self.assertEqual(charm["charmTypeId"], 192)
        self.assertEqual(charm["slotLevels"], [1, 1, 1])
        self.assertEqual([s["slotType"] for s in charm["slots"]], ["weapon", "armor", "armor"])
        self.assertTrue(candidate["fullSlotCoverage"])
        self.assertEqual(candidate["unfilledSlots"], [])
        self.assertTrue(candidate["decorationCovered"])
        assignments = candidate["decorationPlans"][0]["assignments"]
        self.assertEqual(len(assignments), len(candidate["slotLayout"]))
        self.assertTrue(any("R8_RANDOM_CHARM_INFERRED" in w for w in candidate["warnings"]))
        self.assertTrue(any("DECORATIONS_REMAINING_FILLED" in w for w in candidate["warnings"]))
        self.assertLessEqual(len(candidate["slotLayout"]), 15)

    def test_exported_final_json_passes_validation_with_r8_charm(self):
        errors, warnings = validator.validate_payload(copy.deepcopy(self.final_payload), load_db=True)
        self.assertEqual(errors, [])
        self.assertTrue(any(w["code"] == "R8_RANDOM_CHARM_VALIDATED" for w in warnings))
        charm = self.final_payload["charm"]
        self.assertTrue(charm["random"])
        self.assertEqual(charm["charmRank"], 8)
        self.assertEqual(charm["charmTypeId"], 192)
        self.assertEqual(charm["slotLevels"], [1, 1, 1])
        self.assertEqual(charm["slotCode"], "1111")
        self.assertTrue(charm["skillNames"])
        # 护石 3 个孔都实际装珠（decos 三格均非空）
        self.assertEqual(len(charm["decos"]), 3)
        self.assertTrue(all(isinstance(x, str) and x for x in charm["decos"]))

    def test_validator_rejects_r8_pool_violation(self):
        payload = copy.deepcopy(self.final_payload)
        payload["charm"]["skillNames"] = {"攻击": 3, "超会心": 1, "挑战者": 1}
        errors, _warnings = validator.validate_payload(payload, load_db=True)
        self.assertTrue(any(e["code"] == "R8_CHARM_TEMPLATE_VIOLATION" for e in errors))

    def test_validator_rejects_r8_slot_violation(self):
        payload = copy.deepcopy(self.final_payload)
        payload["charm"]["slotLevels"] = [2, 1, 1]
        errors, _warnings = validator.validate_payload(payload, load_db=True)
        self.assertTrue(any(e["code"] == "R8_CHARM_SLOT_VIOLATION" for e in errors))

    def test_production_charm_fallback_route(self):
        request = copy.deepcopy(self.request)
        request["charmPolicy"] = "highest_production"
        request["constraints"].update({"maxCandidates": 1, "maxCharms": 6, "beamWidth": 220, "maxArmorStates": 240})
        result, _reviews, payload = self._run_search(self.tmp_path / "production", request)
        self.assertEqual(result["filters"]["charmPolicy"], "highest_production")
        candidate = result["candidates"][0]
        charm = candidate["charm"]
        self.assertFalse(charm.get("isRandom"))
        self.assertFalse(charm.get("random"))
        self.assertEqual(charm.get("rarity"), 8)
        self.assertTrue(any("HIGHEST_PRODUCTION_CHARM_FALLBACK" in w for w in result["warnings"]))
        errors, _warnings = validator.validate_payload(copy.deepcopy(payload), load_db=True)
        self.assertEqual(errors, [])
        self.assertFalse(payload["charm"]["random"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
