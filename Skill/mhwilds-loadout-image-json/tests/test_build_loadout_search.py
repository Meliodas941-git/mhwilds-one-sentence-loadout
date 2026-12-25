#!/usr/bin/env python3
"""Regression tests for the Wilds loadout search and decoration packing."""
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
import enumerate_decorations as deco  # noqa: E402


def load_data(name: str):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


class SearchDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.weapons_doc = load_data("weapons.json")
        cls.armor_doc = load_data("armor.json")
        cls.skills_doc = load_data("skills.json")
        cls.weapons = cls.weapons_doc["weapons"]
        cls.series_by_id = {
            s["id"]: s
            for s in cls.armor_doc.get("series", [])
            if isinstance(s, dict) and s.get("id") is not None
        }
        cls.series_skill_by_id = {
            e["id"]: e
            for e in cls.skills_doc.get("series", {}).values()
            if isinstance(e, dict) and e.get("id") is not None
        }
        cls.max_levels = {
            name: skill.get("maxLevel", 1)
            for name, skill in cls.skills_doc.get("skills", {}).items()
            if isinstance(skill, dict)
        }

    def test_weapon_type_alias_accepts_string_map(self):
        self.assertEqual(search.resolve_weapon_type("双刀", self.weapons_doc["weaponTypes"]), "db")
        self.assertEqual(search.resolve_weapon_type("轻弩", self.weapons_doc["weaponTypes"]), "lbg")

    def test_ranged_status_is_delivery_not_innate_value(self):
        bow = next(
            w for w in self.weapons
            if w.get("weaponTypeKey") == "bow"
            and any(s.get("type") == "poison" for s in w.get("statusSources", []))
        )
        entries = search.weapon_element_entries(bow)
        poison = next(e for e in entries if e["type"] == "poison")
        self.assertEqual(poison["delivery"], "coating")
        self.assertIsNone(poison["value"])
        self.assertFalse(search.has_innate_element(bow, "poison"))
        self.assertIsNone(search.element_skill_name("poison", has_innate_value=False))
        self.assertEqual(search.element_skill_name("poison", innate_only=False), "毒属性强化")

        lbg = next(
            w for w in self.weapons
            if w.get("weaponTypeKey") == "lbg"
            and any(s.get("type") == "paralysis" for s in w.get("statusSources", []))
        )
        self.assertEqual(search.weapon_element_entries(lbg)[0]["delivery"], "ammo")

    def test_innate_status_uses_status_skill(self):
        melee = next(
            w for w in self.weapons
            if w.get("weaponTypeKey") in {"db", "gs", "ls"}
            and any(e.get("type") == "poison" and e.get("value") is not None for e in w.get("element", []))
        )
        self.assertTrue(search.has_innate_element(melee, "poison"))
        self.assertEqual(
            search.element_skill_name("poison", has_innate_value=True),
            "毒属性强化",
        )

    def test_dynamic_preference_only_for_innate_element_or_status(self):
        fire = next(
            w for w in self.weapons
            if any(e.get("type") == "fire" and e.get("value") is not None
                   for e in w.get("element", []))
        )
        targets = search.dynamic_preferred_targets(fire, {}, {}, self.max_levels)
        self.assertEqual(targets["火属性攻击强化"], self.max_levels["火属性攻击强化"])

        bow = next(
            w for w in self.weapons
            if w.get("weaponTypeKey") == "bow"
            and any(s.get("type") == "poison" for s in w.get("statusSources", []))
        )
        targets = search.dynamic_preferred_targets(bow, {}, {}, self.max_levels)
        self.assertNotIn("毒属性强化", targets)

    def test_set_bonus_highest_tier_supersedes_lower_tier(self):
        # 黑蚀龙α series id is a negative database snapshot id.
        series_id = -2086657152
        registry = search.build_bonus_registry(self.series_by_id)
        activated, validation, warnings = search.build_series_context(
            {"bonusCounts": {180: 4}},
            registry,
            self.series_skill_by_id,
        )
        self.assertEqual(activated.get("黑蚀一体Ⅱ"), 2)
        self.assertNotIn("黑蚀一体Ⅰ", activated)
        row = validation["setBonuses"][0]
        by_pieces = {t["requiredPieces"]: t for t in row["thresholds"]}
        self.assertTrue(by_pieces[2]["activated"])
        self.assertTrue(by_pieces[2]["superseded"])
        self.assertTrue(by_pieces[4]["selected"])
        self.assertFalse(by_pieces[4]["superseded"])
        self.assertEqual(warnings, [])

    def test_fixed_charm_slots_are_not_available(self):
        weapon = {"slots": [3, 2]}
        layout = search.build_slot_layout(weapon, [None] * 5, {"slots": None})
        self.assertEqual([x["level"] for x in layout], [3, 2])
        self.assertTrue(all(x["source"] != "charm" for x in layout))


class SetBonusAndPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.armor = load_data("armor.json")["armor"]
        cls.armor_doc = load_data("armor.json")
        cls.series_by_id = {
            s["id"]: s for s in cls.armor_doc.get("series", [])
            if isinstance(s, dict) and s.get("id") is not None
        }
        cls.skills_doc = load_data("skills.json")
        cls.series_skill_by_id = {
            e["id"]: e for e in cls.skills_doc.get("series", {}).values()
            if isinstance(e, dict) and e.get("id") is not None
        }
        cls.policy = load_data("skill_policies.json")

    def test_armor_bonus_markers_are_split_from_real_skills(self):
        piece = next(p for p in self.armor if p.get("name") == "锁刃龙头盔γ")
        self.assertEqual([s["name"] for s in piece["skills"]], ["弱点特效"])
        ids = {m["skillId"] for m in piece["bonusMarkers"]}
        self.assertEqual(ids, {188, 181})
        total_markers = sum(len(p.get("bonusMarkers") or []) for p in self.armor)
        self.assertEqual(total_markers, 920)

    def test_gog_wildcard_markers_count_two_series(self):
        head = next(p for p in self.armor if p.get("name") == "巨戟龙头盔α")
        waist = next(p for p in self.armor if p.get("name") == "巨戟龙腰甲β")
        self.assertEqual(set(search.piece_bonus_ids(head)), {222, 186})
        self.assertEqual(set(search.piece_bonus_ids(waist)), {222, 183})
        # 巨戟头盔α counts toward 白炽龙之力 (186), 腰甲β toward 泡狐龙之力 (183).
        # Two 巨戟 pieces activate 宣战呼应Ⅰ, while each wildcard is only 1 piece.
        counts = {}
        for piece in (head, waist):
            for bonus_id in search.piece_bonus_ids(piece):
                counts[bonus_id] = counts.get(bonus_id, 0) + 1
        self.assertEqual(counts, {222: 2, 186: 1, 183: 1})
        registry = search.build_bonus_registry(self.series_by_id)
        activated, validation, warnings = search.build_series_context(
            {"bonusCounts": counts}, registry, self.series_skill_by_id, [head, None, None, waist, None],
        )
        self.assertEqual(activated.get("宣战呼应Ⅰ"), 1)
        self.assertNotIn("超回复力Ⅰ", activated)
        self.assertNotIn("泡沫之舞Ⅰ", activated)
        self.assertEqual(warnings, [])

    def test_alpha_beta_pieces_share_bonus_skill_id(self):
        head_a = next(p for p in self.armor if p.get("name") == "黑蚀龙头盔α")
        body_b = next(p for p in self.armor if p.get("name") == "黑蚀龙铠甲β")
        self.assertIn(180, search.piece_bonus_ids(head_a))
        self.assertIn(180, search.piece_bonus_ids(body_b))
        registry = search.build_bonus_registry(self.series_by_id)
        activated, validation, warnings = search.build_series_context(
            {"bonusCounts": {180: 2}}, registry, self.series_skill_by_id,
            [head_a, body_b, None, None, None],
        )
        self.assertEqual(activated.get("黑蚀一体Ⅰ"), 1)
        self.assertNotIn("黑蚀一体Ⅱ", activated)
        joined = " ".join(r.get("seriesName") or "" for r in validation["setBonuses"][0]["contributors"])
        self.assertIn("黑蚀龙α", joined)
        self.assertIn("黑蚀龙β", joined)

    def test_slot_type_blocks_weapon_deco_in_armor_slot(self):
        deco_doc = load_data("decorations.json")["decorations"]
        weapon_deco = next(d for d in deco_doc if d.get("allowedOn") == "weapon" and d.get("slotLevel") == 3)
        armor_deco = next(d for d in deco_doc if d.get("allowedOn") == "armor" and d.get("slotLevel") == 3)
        self.assertTrue(deco.slot_fits(weapon_deco, 3, "weapon"))
        self.assertFalse(deco.slot_fits(weapon_deco, 3, "armor"))
        self.assertTrue(deco.slot_fits(armor_deco, 3, "armor"))
        self.assertFalse(deco.slot_fits(armor_deco, 3, "weapon"))
        layout = search.build_slot_layout({"slots": [3]}, [{"slots": [3]}] + [None] * 4, {"slots": None})
        self.assertEqual([x["slotType"] for x in layout], ["weapon", "armor"])

    def test_all_14_weapon_policies_cover_both_branches_and_names_resolve(self):
        weapon_types = load_data("weapons.json")["weaponTypes"]
        self.assertEqual(len(weapon_types), 14)
        self.assertEqual(len(self.policy["weaponTypes"]), 14)
        skill_names = set(self.skills_doc["skills"])
        series_names = set(self.skills_doc["series"])
        for key in weapon_types:
            wt = self.policy["weaponTypes"].get(key)
            self.assertIsNotNone(wt, key)
            for branch in ("physical", "elemental"):
                br = wt.get(branch)
                self.assertIsInstance(br, dict, f"{key}.{branch}")
                self.assertTrue(br.get("requiredOrStronglyRecommended"), f"{key}.{branch} required")
                self.assertTrue(br.get("preferred"), f"{key}.{branch} preferred")
                self.assertTrue(br.get("setBonuses"), f"{key}.{branch} setBonuses")
                for entry in br["requiredOrStronglyRecommended"] + br["preferred"]:
                    name = entry["name"] if isinstance(entry, dict) else entry
                    if name != "{elementSkill}":
                        self.assertIn(name, skill_names, f"{key}.{branch}: {name}")
                for rule in br["setBonuses"]:
                    self.assertIn(rule["name"], series_names, f"{key}.{branch}: {rule['name']}")
        cb_sets = {r["name"] for r in self.policy["weaponTypes"]["cb"]["elemental"]["setBonuses"]}
        self.assertTrue({"霸主之魂", "黑蚀龙之力", "巨戟龙的默示录"} <= cb_sets)
        self.assertEqual(self.policy["weaponTypes"]["cb"]["elemental"].get("weaponFilters"), {"phial": "element"})

    def test_compile_set_policy_applies_cb_elemental_rules(self):
        warnings = []
        rules = search.compile_set_policy(
            self.policy, "cb", "elemental", self.skills_doc["series"], warnings,
        )
        self.assertEqual(warnings, [])
        pairs = {(r["name"], r["pieces"]) for r in rules}
        self.assertTrue({("霸主之魂", 3), ("黑蚀龙之力", 2), ("黑蚀龙之力", 4), ("巨戟龙的默示录", 2), ("巨戟龙的默示录", 4)} <= pairs)
        counts = {r["skillId"]: r["pieces"] for r in rules}
        self.assertGreater(search.set_policy_score(counts, rules), 0)


class ArtianModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.templates = load_data("artian_build_templates.json")
        cls.armor_doc = load_data("armor.json")
        cls.skills_doc = load_data("skills.json")
        cls.series_by_id = {
            s["id"]: s for s in cls.armor_doc.get("series", [])
            if isinstance(s, dict) and s.get("id") is not None
        }
        cls.series_skill_by_id = {
            e["id"]: e for e in cls.skills_doc.get("series", {}).values()
            if isinstance(e, dict) and e.get("id") is not None
        }

    def test_artian_numeric_bonuses_are_not_skill_points(self):
        weapon = {
            "attack": 180,
            "element": [],
            "skills": [],
            "artian": {
                "productionBonuses": {"elementBoost": 20, "attackBoost": [5, 5, 5]},
                "restorationBonuses": {
                    "elementBoostEx": 50,
                    "attackBoostEx": [12, 50],
                    "affinityBoostEx": 10,
                },
                "performanceTypes": ["fire", "elementActivation"],
            },
        }
        score, breakdown = search.artian_score(weapon)
        self.assertEqual(breakdown["productionAttack"], 15)
        self.assertEqual(breakdown["productionElement"], 20)
        self.assertEqual(breakdown["restorationAttackEx"], 62)
        self.assertEqual(breakdown["restorationElementEx"], 50)
        self.assertEqual(breakdown["restorationAffinityEx"], 10)
        self.assertGreater(score, 0)
        self.assertEqual(search.weapon_skill_map(weapon, {}), {})

    def test_artian_template_requires_fire_performance_and_values(self):
        weapon = {
            "weaponTypeKey": "cb",
            "artian": {
                "productionBonuses": {"elementBoost": 20, "attackBoost": 15},
                "restorationBonuses": {
                    "elementBoostEx": 50,
                    "attackBoostEx": [12, 50],
                    "affinityBoostEx": 10,
                },
                "performanceTypes": ["fire", "elementActivation"],
            },
        }
        matched, warnings, details = search.artian_template_matches(weapon, self.templates, "fire")
        self.assertTrue(matched, warnings)
        self.assertEqual(details["production"]["elementBoost"]["actual"], 20)

        bad = dict(weapon)
        bad["artian"] = dict(weapon["artian"])
        bad["artian"]["performanceTypes"] = ["physical"]
        matched, warnings, _ = search.artian_template_matches(bad, self.templates, "fire")
        self.assertFalse(matched)
        self.assertTrue(any("ARTIAN_PERFORMANCE_TYPE_MISSING" in x for x in warnings))

    def test_unverified_artian_set_contribution_is_not_counted(self):
        weapon = {
            "artian": {
                "weaponSetContribution": {
                    "countingPolicy": "unverified",
                    "series": [{"name": "黑蚀龙之力", "pieces": 1}],
                }
            }
        }
        state = {"pieces": {p: None for p in search.PARTS}, "bonusCounts": {}}
        item = {"state": state}
        prepared = search.prepare_state(
            item, {}, self.series_by_id, self.series_skill_by_id, {}, weapon,
        )
        self.assertTrue(any("ARTIAN_WEAPON_SET_CONTRIBUTION_UNVERIFIED" in w for w in prepared["seriesWarnings"]))
        self.assertEqual(prepared["seriesValidation"]["setBonuses"], [])

    def test_verified_artian_set_contribution_adds_one_piece(self):
        weapon = {
            "artian": {
                "weaponSetContribution": {
                    "countingPolicy": "verified",
                    "series": [{"name": "黑蚀龙之力", "pieces": 1}],
                }
            }
        }
        state = {"pieces": {p: None for p in search.PARTS}, "bonusCounts": {}}
        item = {"state": state}
        prepared = search.prepare_state(
            item, {}, self.series_by_id, self.series_skill_by_id, {}, weapon,
        )
        black_id = 180
        self.assertEqual(prepared["seriesValidation"]["setBonuses"][0]["currentPieces"], 1)
        self.assertEqual(prepared["seriesValidation"]["setBonuses"][0]["bonusSkillId"], black_id)

    def test_web_artian_claims_become_reviewable_template_patch(self):
        warnings = []
        claim = {
            "sourceUrl": "https://example.test/artian",
            "weaponType": "太刀",
            "branch": "属性",
            "claim": "属性太刀推荐属性增强、属性强化EX和属性激化类型",
            "productionBonuses": {"属性增强": 20, "基础攻击力增强": 15},
            "restorationBonuses": {"属性强化EX": 50, "会心率强化EX": 10},
            "performanceTypes": ["龙属性类型", "属性激化类型"],
            "setContributions": [
                {"name": "黑蚀龙之力", "pieces": 1, "countingPolicy": "unverified"}
            ],
        }
        patch = search.artian_claim_to_template_patch(
            claim,
            load_data("weapons.json")["weaponTypes"],
            self.series_skill_by_id,
            warnings,
            self.series_by_id,
        )
        self.assertIsNotNone(patch)
        self.assertEqual(patch["weaponType"], "ls")
        self.assertEqual(patch["branch"], "elemental")
        self.assertEqual(patch["productionBonusTargets"]["elementBoost"]["preferredMin"], 20)
        self.assertEqual(patch["restorationBonusTargets"]["elementBoostEx"]["preferredMin"], 50)
        self.assertEqual(set(patch["performanceTypes"]), {"dragon", "elementActivation"})
        self.assertTrue(any("ARTIAN_WEB_CLAIM_SET_NEEDS_GAME_CHECK" in w for w in warnings))

        merged = search.merge_artian_template_patches(self.templates, [patch])
        ls_elemental = merged["weaponTypes"]["ls"]["elemental"]
        self.assertEqual(ls_elemental["productionBonusTargets"]["elementBoost"]["preferredMin"], 20)
        self.assertIn("dragon", ls_elemental["performanceTypes"])
        self.assertEqual(merged["status"], "web_suggested_local_unverified")

    def test_ideal_artian_template_is_generic_by_weapon_type(self):
        ideal = search.artian_ideal_template("ls", "dragon", self.templates)
        self.assertEqual(ideal["weaponClass"], "gogmazios_artian")
        self.assertEqual(ideal["mode"], "ideal_template")
        self.assertFalse(ideal["concreteWeaponGenerated"])
        self.assertFalse(ideal["importableWeaponInstance"])
        self.assertIn("龙属性类型", ideal["performanceTypes"])
        self.assertIn("属性激化类型", ideal["performanceTypes"])
        self.assertTrue(any(x["key"] == "elementBoost" for x in ideal["productionBonusTargets"]))
        self.assertTrue(any(x["key"] == "elementBoostEx" for x in ideal["restorationBonusTargets"]))
        self.assertEqual(ideal["setContributionPolicy"]["countingPolicy"], "verified_template")

        physical = search.artian_ideal_template("cb", None, self.templates)
        self.assertEqual(physical["branch"], "physical")
        self.assertEqual(physical["performanceTypes"], ["龙属性类型", "攻击激化类型"])
        self.assertEqual(physical["performance"], "龙属性类型 · 攻击激化类型")
        self.assertEqual(len(physical["productionSlotNames"]), 3)
        self.assertEqual(len(physical["reinforcementSlotNames"]), 5)
        self.assertIn("attackBoost", [x["key"] for x in physical["productionBonusTargets"]])

    def test_review_payload_contains_complete_ideal_artian_weapon(self):
        ideal = search.artian_ideal_template("db", "ice", self.templates)
        candidate = {
            "weapon": {
                "id": 45,
                "name": "断崖金属双剑",
                "rarity": 8,
                "attack": 210,
                "affinity": 0,
                "element": [{"type": "ice", "value": 30}],
                "slots": [3, 2, 1],
            },
            "armor": [],
            "charm": None,
            "skillTotals": {},
            "decorationPlans": [],
            "warnings": [],
        }
        request = {
            "weaponType": "双刀",
            "element": "ice",
            "artian": {"generateIdealTemplate": True},
        }
        payload = search.build_review_payload(candidate, request)
        weapon = payload["weapon"]
        self.assertEqual(weapon["instanceMode"], "ideal_template")
        self.assertEqual(weapon["name"], "永别破镜之钥")
        self.assertEqual(weapon["weaponTypeId"], 2)
        self.assertIsInstance(weapon["id"], int)
        self.assertEqual(weapon["slots"], [3, 3, 3])
        artian = weapon["artian"]
        self.assertEqual(artian["performance"], "冰属性类型 · 属性激化类型")
        self.assertEqual(artian["production"], ["基础攻击力增强"] * 3)
        self.assertEqual(len(artian["reinforcement"]), 5)
        self.assertEqual(artian["groupSkill"], "霸主之魂")
        self.assertEqual(artian["seriesSkill"], "巨戟龙的默示录")
        self.assertEqual(artian["attachedSkillSelection"]["groupSkill"], "霸主之魂")
        self.assertEqual(artian["attachedSkillSelection"]["seriesSkill"], "巨戟龙的默示录")
        self.assertIn("inferred", artian["attachedSkillSelection"])
        self.assertTrue(artian["inferred"])
        self.assertIn("idealArtianTemplateRolls", payload["meta"]["inferred_fields"])
        self.assertEqual(payload["meta"]["missing_fields"], [])
        self.assertTrue(payload["meta"]["ready_to_import"])
        self.assertTrue(payload["meta"]["user_confirmed_inference"])
        self.assertIn("无需 REFramework dump", str(payload["meta"].get("confirmation_note")))

    def test_invalid_web_artian_fields_warn_but_do_not_crash(self):
        warnings = []
        patch = search.artian_claim_to_template_patch(
            {
                "weaponType": "太刀",
                "branch": "属性",
                "productionBonuses": {"未知词条": "abc"},
                "performanceTypes": ["未知类型"],
            },
            load_data("weapons.json")["weaponTypes"],
            self.series_skill_by_id,
            warnings,
            self.series_by_id,
        )
        self.assertIsNotNone(patch)
        self.assertIn("production:未知词条", patch["unresolved"])
        self.assertIn("performance:未知类型", patch["unresolved"])
        self.assertTrue(any("ARTIAN_WEB_CLAIM_BONUS_UNRESOLVED" in w for w in warnings))
        self.assertTrue(any("ARTIAN_WEB_CLAIM_PERFORMANCE_UNRESOLVED" in w for w in warnings))


class DecorationPackingTests(unittest.TestCase):
    def test_packs_skill_gap_and_keeps_inference_warning(self):
        decorations = [{
            "name": "攻击珠【3】",
            "id": 999,
            "slotLevel": 3,
            "skills": [{"name": "攻击", "level": 2}],
            "source": "mhdatalab",
            "verified": True,
        }]
        result = deco.enumerate_plans({"攻击": 2}, [3], decorations)
        self.assertFalse(result["ready_to_import"])
        self.assertFalse(result["user_confirmed_inference"])
        self.assertEqual(len(result["candidate_plans"]), 1)
        plan = result["candidate_plans"][0]
        self.assertEqual(plan["used_slots"], 1)
        assignment = plan["assignments"][0]
        self.assertEqual(assignment["decoration"]["name"], "攻击珠【3】")
        self.assertEqual(assignment["decoration"]["skills"][0]["name"], "攻击")
        self.assertTrue(any(w["code"] == "DECORATIONS_INFERRED" for w in plan["warnings"]))

    def test_missing_slot_layout_warns(self):
        decorations = [{
            "name": "攻击珠【1】",
            "id": 1,
            "slotLevel": 1,
            "skills": [{"name": "攻击", "level": 1}],
        }]
        result = deco.enumerate_plans({"攻击": 1}, [], decorations)
        self.assertTrue(any(w["code"] == "SLOT_LAYOUT_MISSING" for w in result["warnings"]))
        self.assertEqual(result["candidate_plans"], [])


class EndToEndSearchTests(unittest.TestCase):
    def test_dragon_db_decoration_coverage(self):
        request = {
            "query": "龙属性双刀终盘回归",
            "weaponType": "双刀",
            "element": "龙",
            "stage": "endgame",
            "constraints": {
                "maxWeapons": 3,
                "beamWidth": 300,
                "topPiecesPerPart": 10,
                "maxArmorStates": 500,
                "maxCandidates": 1,
            },
        }
        with tempfile.TemporaryDirectory() as td:
            request_path = Path(td) / "request.json"
            output_path = Path(td) / "result.json"
            request_path.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "build_loadout_search.py"),
                 str(request_path), "--output", str(output_path)],
                capture_output=True,
                text=True,
                timeout=180,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            result = json.loads(output_path.read_text(encoding="utf-8"))

        self.assertGreaterEqual(result["counts"]["candidates"], 1)
        candidate = result["candidates"][0]
        self.assertTrue(candidate["decorationCovered"])
        self.assertEqual(candidate["decorationRemainingAfterBestPlan"], {})
        self.assertTrue(candidate["weapon"].get("isMechanicalDefault"))
        self.assertEqual(candidate["weapon"].get("weaponTypeId"), 2)
        # 未指定玩法/激化时物理与属性分支都会独立评估，按完整配装综合分选优；
        # 龙属性标签保持不变，激化类型可能是属性或攻击。
        self.assertIn(
            candidate["weapon"].get("artianSpec", {}).get("performance"),
            {"龙属性类型 · 属性激化类型", "龙属性类型 · 攻击激化类型"},
        )
        self.assertTrue(any("DECORATIONS_INFERRED" in w for w in candidate["warnings"]))
        self.assertTrue(result["ready_to_import"])
        self.assertEqual(result["version"], "0.5.4-test.15")
        self.assertTrue(any("GOG_ARTIAN_TEMPLATE_DEFAULT" in w for w in result["warnings"]))
        self.assertEqual(result["artianAttachedSkillEvaluation"].get("selectionMode"), "auto")
        self.assertTrue(result["artianAttachedSkillEvaluation"].get("inferred"))
        self.assertTrue(result["artianAttachedSkillEvaluation"].get("evaluatedPairs"))
        self.assertTrue(any("ARTIAN_ATTACHED_SKILL_INFERRED" in w for w in result["warnings"]))
        self.assertFalse(any("REFramework dump" in w and "无需" not in w for w in result["warnings"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
