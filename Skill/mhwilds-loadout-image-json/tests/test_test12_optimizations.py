#!/usr/bin/env python3
"""test.12 regression: activated bonuses, overcap penalty, branch-isolated search, pruning."""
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
import validate_loadout as validator  # noqa: E402


class Test12DecorationPruningTests(unittest.TestCase):
    def test_lower_slot_equivalent_deco_dominates_higher_slot(self):
        candidates = [
            (1, {"name": "攻击珠【2】", "id": 2, "slotLevel": 2, "skills": [{"name": "攻击", "level": 1}]}, {"攻击": 1}),
            (1, {"name": "攻击珠【1】", "id": 1, "slotLevel": 1, "skills": [{"name": "攻击", "level": 1}]}, {"攻击": 1}),
        ]
        pruned = deco._prune_option_candidates(candidates, ["攻击"])
        self.assertEqual([row[1]["name"] for row in pruned], ["攻击珠【1】"])

    def test_multi_gap_gain_is_not_pruned_by_single_gap_lower_slot(self):
        candidates = [
            (2, {"name": "双技能珠", "id": 2, "slotLevel": 2, "skills": [{"name": "攻击", "level": 1}, {"name": "看破", "level": 1}]}, {"攻击": 1, "看破": 1}),
            (1, {"name": "攻击珠【1】", "id": 1, "slotLevel": 1, "skills": [{"name": "攻击", "level": 1}]}, {"攻击": 1}),
        ]
        pruned = deco._prune_option_candidates(candidates, ["攻击", "看破"])
        self.assertEqual({row[1]["name"] for row in pruned}, {"双技能珠", "攻击珠【1】"})

    def test_equivalent_deco_with_extra_irrelevant_skill_is_pruned(self):
        candidates = [
            (1, {"name": "纯攻击珠", "id": 3, "slotLevel": 1, "skills": [{"name": "攻击", "level": 1}]}, {"攻击": 1}),
            (1, {"name": "攻击防御珠", "id": 4, "slotLevel": 1, "skills": [{"name": "攻击", "level": 1}, {"name": "防御", "level": 1}]}, {"攻击": 1, "防御": 1}),
        ]
        pruned = deco._prune_option_candidates(candidates, ["攻击"])
        self.assertEqual([row[1]["name"] for row in pruned], ["纯攻击珠"])

    def test_identical_gain_signature_merged_by_tie_break(self):
        candidates = [
            (1, {"name": "攻击珠B", "id": 20, "slotLevel": 1, "skills": [{"name": "攻击", "level": 1}]}, {"攻击": 1}),
            (1, {"name": "攻击珠A", "id": 10, "slotLevel": 1, "skills": [{"name": "攻击", "level": 1}]}, {"攻击": 1}),
        ]
        pruned = deco._prune_option_candidates(candidates, ["攻击"])
        self.assertEqual([row[1]["id"] for row in pruned], [10])


class Test12OvercapAndBonusSummaryTests(unittest.TestCase):
    def test_overcap_penalty_empty_is_zero(self):
        self.assertEqual(search.overcap_penalty_from_entries(None), 0.0)
        self.assertEqual(search.overcap_penalty_from_entries([]), 0.0)
        self.assertEqual(search.overcap_penalty_from_entries([{"rawLevel": 3, "maxLevel": 3}]), 0.0)

    def test_overcap_penalty_charges_each_level_beyond_cap(self):
        entries = [
            {"skill": "会心击【属性】", "rawLevel": 4, "maxLevel": 3},
            {"skill": "攻击", "rawLevel": 7, "maxLevel": 5},
        ]
        self.assertEqual(search.overcap_penalty_from_entries(entries), 45.0)
        self.assertEqual(search.OVERCAP_PENALTY_PER_LEVEL, 15.0)

    def test_activated_bonuses_summary_includes_weapon_markers_and_skips_inactive(self):
        validation = {
            "setBonuses": [
                {
                    "kind": "set", "rawSkillName": "黑蚀龙之力", "currentPieces": 2,
                    "activatedSkills": {"黑蚀一体Ⅰ": 1},
                    "contributors": [{"pieceName": "女王腰甲α"}],
                    "thresholds": [{"requiredPieces": 2, "skillName": "黑蚀一体Ⅰ", "skillLevel": 1, "selected": True}],
                },
                {
                    "kind": "set", "rawSkillName": "未发动系列", "currentPieces": 1,
                    "activatedSkills": {}, "contributors": [], "thresholds": [],
                },
            ],
            "groupBonuses": [
                {
                    "kind": "group", "rawSkillName": "霸主之魂", "currentPieces": 4,
                    "activatedSkills": {"毅力【果断】": 1},
                    "contributors": [{"pieceName": "锁刃龙头盔γ"}],
                    "thresholds": [{"requiredPieces": 3, "skillName": "毅力【果断】", "skillLevel": 1, "selected": True}],
                },
            ],
        }
        weapon = {"artianSpec": {"groupSkill": "霸主之魂", "seriesSkill": "黑蚀龙之力"}}
        summary = search.build_activated_bonuses_summary(validation, weapon)
        self.assertEqual([row["bonusName"] for row in summary], ["霸主之魂", "黑蚀龙之力"])
        self.assertEqual([row["kind"] for row in summary], ["group", "series"])
        self.assertIn("机械武器(groupSkill)", summary[0]["contributors"])
        self.assertIn("机械武器(seriesSkill)", summary[1]["contributors"])
        self.assertEqual(summary[1]["activatedSkills"], {"黑蚀一体Ⅰ": 1})
        self.assertEqual(summary[1]["requirePieces"], 2)

    def test_activated_bonuses_summary_empty_input(self):
        self.assertEqual(search.build_activated_bonuses_summary(None, {}), [])
        self.assertEqual(search.build_activated_bonuses_summary({}, {}), [])


    def test_elemental_flow_search_caps_skill_level_and_applies_penalty(self):
        request = {
            "weaponType": "双刀", "element": "龙", "playstyle": "属性流", "stage": "endgame",
            "constraints": {
                "maxCandidates": 1, "maxCharms": 3,
                "maxArmorStates": 150, "beamWidth": 150, "maxDecorationPlans": 1,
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
        entries = candidate.get("overCap") or []
        overflow = [e for e in entries if e.get("skill") == "龙属性攻击强化"]
        self.assertTrue(overflow, entries)
        entry = overflow[0]
        self.assertEqual(entry["rawLevel"], 5)
        self.assertEqual(entry["maxLevel"], 3)
        self.assertEqual(entry["overLevel"], 2)
        self.assertEqual(entry["penalty"], 30.0)
        self.assertEqual(candidate["overCapPenalty"], 30.0)
        # 有效技能点封顶：最终 skillTotals 只按 maxLevel=3 计。
        self.assertEqual(candidate["skillTotals"].get("龙属性攻击强化"), 3)
        self.assertTrue(any("SKILL_OVER_CAP_PENALTY" in w for w in candidate.get("warnings") or []))


class Test12KeywordExpansionTests(unittest.TestCase):
    def test_physical_style_keywords_resolve_physical(self):
        for query in ("太刀 校服 终盘", "太刀 怨恨流 终盘", "太刀 拔刀流 终盘"):
            plan = search.resolve_artian_branch_plan("ls", None, {"query": query})
            self.assertEqual(plan["branches"], ["physical"], query)
            self.assertEqual(plan["source"], "query", query)
            self.assertEqual(plan["playstyle"], "physical", query)

    def test_normal_and_pierce_flow_keywords_resolve_ammo(self):
        normal = search.resolve_artian_branch_plan("lbg", None, {"query": "轻弩 通常弹流 终盘"})
        self.assertEqual(normal["branches"], ["physical"])
        self.assertEqual(normal["ammoType"], "normal")
        rapid = search.resolve_artian_branch_plan("lbg", None, {"query": "轻弩 速射 终盘"})
        self.assertEqual(rapid["ammoType"], "normal")
        pierce = search.resolve_artian_branch_plan("lbg", None, {"query": "轻弩 贯通流 终盘"})
        self.assertEqual(pierce["ammoType"], "pierce")
        self.assertEqual(pierce["branches"], ["physical"])

    def test_elemental_ammo_keyword_beats_rapid_token(self):
        plan = search.resolve_artian_branch_plan("lbg", "dragon", {"query": "轻弩 属性弹速射 终盘"})
        self.assertEqual(plan["ammoType"], "elemental")
        self.assertEqual(plan["branches"], ["elemental"])

    def test_new_aliases_parse_normalizers(self):
        self.assertEqual(search.normalize_artian_playstyle("校服"), "physical")
        self.assertEqual(search.normalize_artian_playstyle("怨恨流"), "physical")
        self.assertEqual(search.normalize_artian_playstyle("拔刀流"), "physical")
        self.assertEqual(search.parse_ammo_type("通常弹流"), "normal")
        self.assertEqual(search.parse_ammo_type("贯通流"), "pierce")
        self.assertEqual(search.parse_ammo_type("速射"), "normal")


class Test12AmbiguousBranchEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        td = Path(cls.tmp.name)
        request = {
            "weaponType": "双刀",
            "element": "龙",
            "stage": "endgame",
            "constraints": {
                "maxCandidates": 3,
                "maxCharms": 4,
                "maxArmorStates": 250,
                "beamWidth": 250,
                "maxDecorationPlans": 2,
            },
        }
        req_path = td / "request.json"
        out_path = td / "result.json"
        review_dir = td / "review"
        req_path.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
        proc = subprocess.run(
            [
                sys.executable, str(ROOT / "scripts" / "build_loadout_search.py"),
                str(req_path), "--output", str(out_path),
                "--export-review-dir", str(review_dir),
            ],
            capture_output=True, text=True, timeout=240,
        )
        if proc.returncode != 0:
            raise AssertionError(proc.stderr)
        cls.result = json.loads(out_path.read_text(encoding="utf-8"))
        cls.review_paths = sorted(review_dir.glob("review_*.json"))
        cls.reviews = [json.loads(p.read_text(encoding="utf-8")) for p in cls.review_paths]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_branches_have_independent_configs_and_full_pair_evaluation(self):
        result = self.result
        self.assertEqual(result["version"], "0.5.4-test.15")
        self.assertEqual(set(result["filters"]["evaluatedBranches"]), {"physical", "elemental"})
        configs = result["filters"]["branchSearchConfigs"]
        self.assertIn("龙属性攻击强化", configs["elemental"]["requiredSkills"])
        self.assertNotIn("龙属性攻击强化", configs["physical"]["requiredSkills"])
        self.assertIn("弱点特效", configs["physical"]["requiredSkills"])
        self.assertGreater(configs["physical"]["charmCandidateCount"], 0)
        self.assertGreater(configs["elemental"]["charmCandidateCount"], 0)
        ev = result["artianAttachedSkillEvaluation"]
        pair_branches = {p["branch"] for p in ev["evaluatedPairs"]}
        self.assertEqual(pair_branches, {"physical", "elemental"})
        scored = [p for p in ev["evaluatedPairs"] if p.get("finalCompositeScore") is not None]
        best = max(scored, key=lambda p: float(p["finalCompositeScore"]))
        selected = [p for p in scored if p.get("selected")]
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["id"], best["id"])
        rank1 = result["candidates"][0]
        self.assertEqual(rank1.get("searchBranch"), best["branch"])
        self.assertTrue(any("ARTIAN_BRANCH_SEPARATE_SEARCH" in w for w in result["warnings"]))

    def test_review_meta_analysis_and_final_validation(self):
        self.assertTrue(self.reviews)
        review = self.reviews[0]
        self.assertEqual(set(review["meta"]["evaluatedBranches"]), {"physical", "elemental"})
        self.assertEqual(review["meta"]["searchBranch"], self.result["candidates"][0].get("searchBranch"))
        analysis = review["analysis"]
        self.assertIn("activatedBonuses", analysis)
        self.assertIn("overCap", analysis)
        self.assertIn("overCapPenalty", analysis)
        self.assertTrue(analysis["activatedBonuses"])
        for bonus in analysis["activatedBonuses"]:
            self.assertIn(bonus["kind"], ("group", "series"))
            self.assertGreaterEqual(bonus["currentPieces"], bonus["requirePieces"])
            self.assertIn("bonusName", bonus)
        final_path = Path(self.tmp.name) / "final.json"
        proc = subprocess.run(
            [
                sys.executable, str(ROOT / "scripts" / "build_loadout_json.py"),
                str(self.review_paths[0]), str(final_path),
            ],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        final_payload = json.loads(final_path.read_text(encoding="utf-8"))
        errors, _warnings = validator.validate_payload(final_payload)
        self.assertEqual(errors, [])
        self.assertEqual(final_payload["meta"]["evaluatedBranches"] and set(final_payload["meta"]["evaluatedBranches"]), {"physical", "elemental"})


class Test12ValidatorAnalysisTests(unittest.TestCase):
    def test_validator_accepts_consistent_analysis_fields(self):
        errors = []
        validator.validate_search_analysis({
            "meta": {
                "evaluatedBranches": ["physical", "elemental"],
                "searchBranch": "physical",
            },
            "analysis": {
                "activatedBonuses": [{
                    "bonusName": "霸主之魂", "kind": "group",
                    "currentPieces": 4, "requirePieces": 3,
                    "activatedSkill": "毅力【果断】", "activatedLevel": 1,
                    "activatedSkills": {"毅力【果断】": 1},
                    "contributors": ["锁刃龙头盔γ", "机械武器(groupSkill)"],
                }],
                "overCap": [{
                    "skill": "会心击【属性】", "rawLevel": 4, "maxLevel": 3,
                    "overLevel": 1, "penalty": 15.0,
                }],
                "overCapPenalty": 15.0,
            },
        }, errors)
        self.assertEqual(errors, [])

    def test_validator_rejects_bad_overcap_and_activated_bonus(self):
        errors = []
        validator.validate_search_analysis({
            "meta": {"evaluatedBranches": "physical", "searchBranch": 3},
            "analysis": {
                "activatedBonuses": [{
                    "bonusName": "坏组合", "kind": "other",
                    "currentPieces": 1, "requirePieces": 3,
                    "activatedSkills": 5,
                }],
                "overCap": [{"skill": "攻击", "rawLevel": 4, "maxLevel": 3, "overLevel": 2, "penalty": 15.0}],
                "overCapPenalty": 30.0,
            },
        }, errors)
        codes = {e["code"] for e in errors}
        self.assertIn("INVALID_EVALUATED_BRANCHES", codes)
        self.assertIn("INVALID_SEARCH_BRANCH", codes)
        self.assertIn("INVALID_ACTIVATED_BONUSES", codes)
        self.assertIn("INVALID_OVER_CAP", codes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
