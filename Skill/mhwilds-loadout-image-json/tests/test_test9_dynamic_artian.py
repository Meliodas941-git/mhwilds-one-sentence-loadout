#!/usr/bin/env python3
"""test.8/test.9 regression: dynamic Artian attached skills and restoration."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "scripts"))

import build_loadout_search as search  # noqa: E402
import validate_loadout as validator  # noqa: E402


def load_data(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class Test9DataAndSelectionTests(unittest.TestCase):
    def test_candidate_pools_are_complete_and_legal(self):
        armor = load_data("armor.json")
        set_names = {
            s["setBonus"]["skillName"] for s in armor["series"]
            if isinstance(s.get("setBonus"), dict)
        }
        group_names = {
            s["groupBonus"]["skillName"] for s in armor["series"]
            if isinstance(s.get("groupBonus"), dict)
        }
        mech = load_data("artian_mechanical_bases.json")
        self.assertIn(mech["defaults"]["groupSkill"], group_names)
        self.assertIn(mech["defaults"]["seriesSkill"], set_names)
        self.assertNotEqual(mech["defaults"]["groupSkill"], mech["defaults"]["seriesSkill"])

        attached = load_data("artian_attached_skills.json")
        weapon_types = load_data("weapons.json")["weaponTypes"]
        self.assertEqual(set(attached["weaponCandidates"]), set(weapon_types))
        for wt in weapon_types:
            for branch in ("physical", "elemental"):
                candidates = attached["weaponCandidates"][wt][branch]
                self.assertGreaterEqual(len(candidates), 2, f"{wt}/{branch} 候选过少")
                for cand in candidates:
                    self.assertIn(cand["groupSkill"], group_names)
                    self.assertIn(cand["seriesSkill"], set_names)
                    self.assertEqual(
                        search.validate_artian_attached_pair(
                            cand["groupSkill"], cand["seriesSkill"]
                        ),
                        [],
                    )
        for family, variants in mech["restorationVariants"].items():
            self.assertGreaterEqual(len(variants), 2, family)
            for variant in variants:
                self.assertEqual(
                    search.validate_restoration_slots(variant["slots"], mech),
                    [],
                    f"{family}/{variant['id']}",
                )

    def test_all_14_weapons_physical_elemental_build_legal_artian(self):
        mech = load_data("artian_mechanical_bases.json")
        weapon_types = load_data("weapons.json")["weaponTypes"]
        db = validator.load_database()
        request = {"artian": {"maxAttachedSkillVariants": 4}}
        for wt in weapon_types:
            for element in (None, "火"):
                variants, _ = search.resolve_artian_attached_variants(wt, element, request)
                self.assertGreaterEqual(len(variants), 2, f"{wt}/{element}")
                restoration = search.select_artian_restoration_variant(wt, element, mech)
                self.assertEqual(search.validate_restoration_slots(restoration["slots"], mech), [])
                for variant in variants:
                    ideal = {
                        "variantId": variant["id"],
                        "groupSkill": variant["groupSkill"],
                        "seriesSkill": variant["seriesSkill"],
                        "attachedSkillSelection": variant,
                        "restorationSelection": restoration,
                    }
                    weapon, err = search.build_mechanical_weapon(wt, element, request, mech, ideal=ideal)
                    self.assertIsNotNone(weapon, f"{wt}/{element}: {err}")
                    spec = weapon["artianSpec"]
                    self.assertEqual(spec["groupSkill"], variant["groupSkill"])
                    self.assertEqual(spec["seriesSkill"], variant["seriesSkill"])
                    self.assertEqual(spec["reinforcement"], restoration["slots"])
                    errors: list[dict] = []
                    validator.validate_artian({"weapon": {"artian": spec}}, errors, db)
                    self.assertEqual(errors, [], f"{wt}/{element}/{variant['id']}")

    def test_auto_variants_and_explicit_override(self):
        variants, info = search.resolve_artian_attached_variants("ls", None, {"artian": {}})
        self.assertEqual(info["selectionMode"], "auto")
        self.assertTrue(info["inferred"])
        self.assertGreaterEqual(len(variants), 2)
        self.assertTrue(all(search.validate_artian_attached_pair(v["groupSkill"], v["seriesSkill"]) == [] for v in variants))
        self.assertEqual(variants[0]["groupSkill"], "霸主之魂")

        explicit_request = {
            "artian": {"groupSkill": "霸主之魂", "seriesSkill": "巨戟龙的默示录"}
        }
        forced, forced_info = search.resolve_artian_attached_variants("ls", None, explicit_request)
        self.assertEqual(forced_info["selectionMode"], "explicit")
        self.assertEqual(len(forced), 1)
        self.assertEqual(forced[0]["groupSkill"], "霸主之魂")
        self.assertEqual(forced[0]["seriesSkill"], "巨戟龙的默示录")
        self.assertEqual(forced[0]["status"], "user_specified")
        self.assertEqual(forced[0]["source"], "user_request")

    def test_reversed_or_unknown_attached_skills_rejected(self):
        reversed_request = {
            "artian": {"groupSkill": "巨戟龙的默示录", "seriesSkill": "霸主之魂"}
        }
        with self.assertRaises(ValueError) as ctx:
            search.resolve_artian_attached_variants("ls", None, reversed_request)
        self.assertIn("ARTIAN_GROUP_SKILL_INVALID", str(ctx.exception))
        self.assertIn("ARTIAN_SERIES_SKILL_INVALID", str(ctx.exception))

        unknown_request = {"artian": {"groupSkill": "霸主之魂", "seriesSkill": "不存在的系列"}}
        with self.assertRaises(ValueError):
            search.resolve_artian_attached_variants("ls", None, unknown_request)

    def test_restoration_dynamic_score_and_explicit_validation(self):
        mech = load_data("artian_mechanical_bases.json")
        chosen = search.select_artian_restoration_variant("ls", None, mech)
        self.assertEqual(chosen["selectionMode"], "dynamic_scored")
        self.assertTrue(chosen["inferred"])
        legal_scores = [x["score"] for x in chosen["evaluated"] if x["legal"]]
        self.assertEqual(chosen["score"], max(legal_scores))
        self.assertEqual(search.validate_restoration_slots(chosen["slots"], mech), [])

        explicit_slots = [
            "基础攻击力强化EX", "基础攻击力强化EX", "会心率强化EX",
            "属性强化EX", "属性强化EX",
        ]
        explicit = search.resolve_artian_reinforcement_slots(
            "ls", None, {"artian": {"reinforcement": explicit_slots}}, mech
        )
        self.assertEqual(explicit["selectionMode"], "explicit")
        self.assertEqual(explicit["slots"], explicit_slots)

        bad_slots = [
            "基础攻击力强化EX", "基础攻击力强化EX", "基础攻击力强化EX",
            "会心率强化EX", "锋利度/装填强化EX",
        ]
        with self.assertRaises(ValueError) as ctx:
            search.resolve_artian_reinforcement_slots(
                "ls", None, {"artian": {"reinforcement": bad_slots}}, mech
            )
        self.assertIn("ARTIAN_RESTORATION_EX_LIMIT", str(ctx.exception))

    def test_ls_weights_put_resentment_and_counter_before_combos(self):
        policy = load_data("skill_policies.json")
        playstyle = load_data("playstyle_jewel_priority.json")
        for branch in ("physical", "elemental"):
            preferred = policy["weaponTypes"]["ls"][branch]["preferred"]
            self.assertLess(preferred.index("怨恨"), preferred.index("连击"))
            self.assertLess(preferred.index("逆袭"), preferred.index("连击"))
            jewel_priority = playstyle["weapons"]["ls"][branch]["output_tier1"]
            self.assertLess(jewel_priority.index("怨恨"), jewel_priority.index("连击"))
            self.assertLess(jewel_priority.index("逆袭"), jewel_priority.index("连击"))
            weights = search.compile_skill_weights(
                {}, {name: 1 for name in preferred},
                search.flatten_jewel_priority(playstyle, "ls", branch, None),
            )
            self.assertGreater(weights["怨恨"], weights["逆袭"])
            self.assertGreater(weights["逆袭"], weights["连击"])


class Test9ValidatorTests(unittest.TestCase):
    def _artian(self, group: str, series: str) -> dict:
        return {
            "gogma": True,
            "performance": "龙属性类型 · 攻击激化类型",
            "production": ["基础攻击力增强"] * 3,
            "groupSkill": group,
            "seriesSkill": series,
            "reinforcement": [
                "锋利度/装填强化EX", "基础攻击力强化EX", "基础攻击力强化EX",
                "会心率强化EX", "基础攻击力强化Ⅲ",
            ],
            "inferred": True,
        }

    def test_validator_rejects_reversed_semantics_with_database(self):
        db = validator.load_database()
        errors: list[dict] = []
        payload = {"weapon": {"artian": self._artian("巨戟龙的默示录", "霸主之魂")}}
        validator.validate_artian(payload, errors, db)
        codes = {e["code"] for e in errors}
        self.assertIn("ARTIAN_GROUP_SKILL_INVALID", codes)
        self.assertIn("ARTIAN_SERIES_SKILL_INVALID", codes)

    def test_validator_accepts_correct_oriented_pair(self):
        db = validator.load_database()
        errors: list[dict] = []
        payload = {"weapon": {"artian": self._artian("霸主之魂", "巨戟龙的默示录")}}
        validator.validate_artian(payload, errors, db)
        self.assertEqual(errors, [])

    def test_validator_rejects_unknown_series_skill(self):
        db = validator.load_database()
        errors: list[dict] = []
        payload = {"weapon": {"artian": self._artian("霸主之魂", "不存在的系列")}}
        validator.validate_artian(payload, errors, db)
        self.assertIn("ARTIAN_SERIES_SKILL_INVALID", {e["code"] for e in errors})


class Test9EndToEndTests(unittest.TestCase):
    def test_search_evaluates_variants_and_selects_highest_final_score(self):
        request = {
            "query": "test.9 太刀机械动态附加技能回归",
            "weaponType": "太刀",
            "stage": "endgame",
            "artian": {"maxAttachedSkillVariants": 3},
            "constraints": {
                "beamWidth": 120,
                "topPiecesPerPart": 8,
                "maxArmorStates": 80,
                "maxCharms": 4,
                "maxCandidates": 1,
                "maxDecorationPlans": 1,
            },
        }
        with tempfile.TemporaryDirectory() as td:
            req_path = Path(td) / "request.json"
            out_path = Path(td) / "result.json"
            req_path.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "build_loadout_search.py"),
                 str(req_path), "--output", str(out_path)],
                capture_output=True, text=True, timeout=180,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            result = json.loads(out_path.read_text(encoding="utf-8"))
        candidate = result["candidates"][0]
        self.assertEqual(candidate["rank"], 1)
        self.assertTrue(candidate["weapon"]["isMechanicalDefault"])
        ev = result["artianAttachedSkillEvaluation"]
        self.assertEqual(ev["selectionMode"], "auto")
        self.assertEqual(len(ev["evaluatedPairs"]), 3)
        self.assertTrue(ev["inferred"])
        selected_rows = [row for row in ev["evaluatedPairs"] if row.get("selected")]
        self.assertEqual(len(selected_rows), 1)
        selected = selected_rows[0]
        self.assertEqual(selected["id"], candidate["weapon"]["variantId"])
        self.assertEqual(selected["id"], ev["selectedVariantId"])
        self.assertEqual(selected["groupSkill"], candidate["weapon"]["artianSpec"]["groupSkill"])
        self.assertEqual(selected["seriesSkill"], candidate["weapon"]["artianSpec"]["seriesSkill"])
        for row in ev["evaluatedPairs"]:
            self.assertIsNotNone(row.get("finalCompositeScore"))
            self.assertLessEqual(
                float(row["finalCompositeScore"]),
                float(selected["finalCompositeScore"]),
            )
        self.assertTrue(any("ARTIAN_ATTACHED_SKILL_INFERRED" in w for w in result["warnings"]))
        self.assertTrue(any("ARTIAN_RESTORATION_DYNAMIC_SELECTED" in w for w in result["warnings"]))
        self.assertIn("skillTotalsBeforeDecorations", candidate)
        self.assertEqual(result["version"], "0.5.4-test.14")


if __name__ == "__main__":
    unittest.main(verbosity=2)