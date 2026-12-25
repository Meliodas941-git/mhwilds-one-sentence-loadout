#!/usr/bin/env python3
"""test.10 regression: playstyle/ammo/focus-driven Artian branch selection."""
from __future__ import annotations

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


class Test10BranchPlanTests(unittest.TestCase):
    def test_paralysis_normal_lbg_query_resolves_physical(self):
        request = {
            "query": "麻痹属性 攻击激化 通常弹轻弩 终盘",
            "weaponType": "轻弩",
            "element": "麻痹",
            "stage": "endgame",
        }
        plan = search.resolve_artian_branch_plan("lbg", "paralysis", request)
        self.assertEqual(plan["branches"], ["physical"])
        self.assertEqual(plan["policyBranch"], "physical")
        self.assertEqual(plan["focus"], "attack")
        self.assertEqual(plan["playstyle"], "normal")
        self.assertFalse(plan["ambiguous"])
        self.assertIn("query.focus", plan["source"])

    def test_explicit_ammo_type_beats_element_presence(self):
        request = {
            "query": "终盘轻弩",
            "weaponType": "轻弩",
            "element": "麻痹",
            "ammoType": "通常弹",
            "stage": "endgame",
        }
        plan = search.resolve_artian_branch_plan("lbg", "paralysis", request)
        self.assertEqual(plan["branches"], ["physical"])
        self.assertEqual(plan["ammoType"], "normal")
        self.assertEqual(plan["focusSource"], "default")

    def test_element_only_is_ambiguous_and_evaluates_both(self):
        request = {"query": "龙属性太刀终盘", "weaponType": "太刀", "element": "龙"}
        plan = search.resolve_artian_branch_plan("ls", "dragon", request)
        self.assertEqual(plan["branches"], ["physical", "elemental"])
        self.assertTrue(plan["ambiguous"])
        self.assertEqual(plan["policyBranch"], "elemental")
        self.assertEqual(
            [d["focus"] for d in plan["branchDetails"]],
            ["attack", "attribute"],
        )

    def test_explicit_focus_attribute_selects_elemental(self):
        request = {
            "query": "麻痹轻弩",
            "weaponType": "轻弩",
            "element": "麻痹",
            "artian": {"focus": "属性激化"},
        }
        plan = search.resolve_artian_branch_plan("lbg", "paralysis", request)
        self.assertEqual(plan["branches"], ["elemental"])
        self.assertEqual(plan["focus"], "attribute")

    def test_skill_inference_sets_branch(self):
        request = {
            "query": "轻弩终盘",
            "weaponType": "轻弩",
            "element": "麻痹",
            "requiredSkills": [{"name": "通常弹·通常箭强化", "level": 1}],
        }
        plan = search.resolve_artian_branch_plan(
            "lbg", "paralysis", request, {"通常弹·通常箭强化": 1}, {},
        )
        self.assertEqual(plan["branches"], ["physical"])
        self.assertEqual(plan["source"], "inferred_from_skills")

        elem_req = {
            "query": "双刀终盘",
            "weaponType": "双刀",
            "element": "龙",
            "requiredSkills": [{"name": "龙属性攻击强化", "level": 3}],
        }
        elem_plan = search.resolve_artian_branch_plan("db", "dragon", elem_req, {"龙属性攻击强化": 3}, {})
        self.assertEqual(elem_plan["branches"], ["elemental"])


class Test10RestorationAndTemplateTests(unittest.TestCase):
    def test_restoration_pool_follows_branch_not_element(self):
        physical = search.select_artian_restoration_variant("lbg", "paralysis", branch="physical", focus="attack")
        self.assertEqual(physical["family"], "gunner_physical")
        self.assertEqual(physical["branch"], "physical")
        self.assertEqual(physical["focus"], "attack")
        self.assertFalse(any("属性强化" in slot for slot in physical["slots"]))
        self.assertEqual(search.validate_restoration_slots(physical["slots"]), [])

        elemental = search.select_artian_restoration_variant("lbg", "paralysis", branch="elemental", focus="attribute")
        self.assertEqual(elemental["family"], "gunner_elemental")
        self.assertEqual(elemental["branch"], "elemental")
        self.assertTrue(any("属性强化" in slot for slot in elemental["slots"]))

    def test_template_keeps_paralysis_label_but_attack_activation_and_physical_restoration(self):
        templates = load_data("artian_build_templates.json")
        ideal = search.artian_ideal_template(
            "lbg", "paralysis", templates, branch="physical", focus="attack", playstyle="normal",
        )
        self.assertEqual(ideal["branch"], "physical")
        self.assertEqual(ideal["focus"], "attack")
        self.assertEqual(ideal["performance"], "麻痹属性类型 · 攻击激化类型")
        self.assertEqual(ideal["performanceTypes"], ["麻痹属性类型", "攻击激化类型"])
        self.assertFalse(any("属性强化" in x for x in ideal["reinforcementSlotNames"]))
        self.assertEqual(ideal["restorationSelection"]["family"], "gunner_physical")

    def test_attached_variants_use_requested_branch_pool(self):
        variants, info = search.resolve_artian_attached_variants(
            "lbg", "paralysis", {"artian": {"maxAttachedSkillVariants": 2}},
            branch="physical", focus="attack", playstyle="normal",
        )
        self.assertEqual(info["branch"], "physical")
        self.assertGreaterEqual(len(variants), 2)
        self.assertTrue(all(v["branch"] == "physical" for v in variants))
        self.assertTrue(all(v["focus"] == "attack" for v in variants))
        self.assertTrue(all(v["id"].startswith("lbg_physical_") for v in variants))


class Test10EndToEndTests(unittest.TestCase):
    def test_search_selects_physical_lbg_normal_build(self):
        request = {
            "query": "麻痹属性 攻击激化 通常弹轻弩 终盘",
            "weaponType": "轻弩",
            "element": "麻痹",
            "stage": "endgame",
            "requiredSkills": [
                {"name": "速射强化", "level": 1},
                {"name": "通常弹·通常箭强化", "level": 1},
                {"name": "弱点特效", "level": 3},
            ],
            "constraints": {
                "beamWidth": 120,
                "topPiecesPerPart": 8,
                "maxArmorStates": 80,
                "maxCharms": 3,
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
        self.assertEqual(result["version"], "0.5.4-test.15")
        self.assertEqual(result["filters"]["artianBranchPlan"]["branches"], ["physical"])
        candidate = result["candidates"][0]
        weapon = candidate["weapon"]
        spec = weapon["artianSpec"]
        self.assertEqual(spec["branch"], "physical")
        self.assertEqual(spec["focus"], "attack")
        self.assertIn("攻击激化类型", spec["performance"])
        self.assertIn("麻痹属性类型", spec["performance"])
        self.assertEqual(spec["groupSkill"], "霸主之魂")
        self.assertTrue(all("属性强化" not in x for x in spec["reinforcement"]))
        ev = result["artianAttachedSkillEvaluation"]
        self.assertEqual(ev["branches"], ["physical"])
        self.assertEqual(ev["selectedBranch"], "physical")
        self.assertEqual(ev["restoration"]["family"], "gunner_physical")
        self.assertFalse(ev["restoration"]["inferred"] is False)
        self.assertTrue(any("ARTIAN_BRANCH_RESOLVED" in w for w in result["warnings"]))
        # test.10 仍须考虑并实际发动组合技能/系列技能。
        series_validation = candidate["seriesValidation"]
        set_bonuses = series_validation.get("setBonuses") or []
        group_bonuses = series_validation.get("groupBonuses") or []
        self.assertTrue(any(b.get("activatedSkills") for b in set_bonuses))
        self.assertTrue(any(
            b.get("rawSkillName") == "霸主之魂" and b.get("activatedSkills")
            for b in group_bonuses
        ))
        self.assertIn("万雷轰鸣Ⅰ", candidate["skillTotals"])
        # Mod payload orientation remains valid after adding branch metadata.
        errors: list[dict] = []
        db = validator.load_database()
        validator.validate_artian({"weapon": {"artian": spec}}, errors, db)
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
