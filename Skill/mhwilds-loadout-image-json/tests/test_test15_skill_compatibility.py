#!/usr/bin/env python3
"""test.15 regression: skill conflict/synergy rules, LS 纳刀3, stamina comfort skills."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "scripts"))

import build_loadout_search as search  # noqa: E402


def load_data(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class Test15SkillPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = load_data("skill_policies.json")
        cls.playstyle = load_data("playstyle_jewel_priority.json")

    def test_conflict_and_bound_pair_rules_exist(self):
        rules = self.policy.get("skillRules") or {}
        conflicts = rules.get("mutuallyExclusive") or []
        self.assertTrue(any(
            set(rule.get("skills") or []) == {"巧击", "怨恨"}
            and rule.get("prefer") == "怨恨"
            for rule in conflicts
        ))
        pairs = rules.get("boundPairs") or []
        self.assertTrue(any(
            rule.get("skill") == "怨恨" and rule.get("partner") == "逆袭"
            for rule in pairs
        ))

    def test_ls_must_have_nakatsuchi_3_and_drops_kyogeki(self):
        ls = self.policy["weaponTypes"]["ls"]
        mandatory = {
            (entry.get("name") if isinstance(entry, dict) else entry):
            (entry.get("level") if isinstance(entry, dict) else None)
            for entry in ls.get("mandatorySkills") or []
        }
        self.assertEqual(mandatory.get("纳刀术"), 3)
        for branch in ("physical", "elemental"):
            pol = ls[branch]
            self.assertNotIn("巧击", pol["preferred"], branch)
            jewel = self.playstyle["weapons"]["ls"][branch]
            self.assertIn("纳刀术", jewel["core"], branch)
            self.assertNotIn("巧击", jewel["output_tier1"], branch)
            # 怨恨路线仍优先绑定逆袭
            self.assertLess(pol["preferred"].index("怨恨"), pol["preferred"].index("逆袭"), branch)

    def test_stamina_weapons_get_conditioned_tetsu_runner_preferences(self):
        for weapon in ("db", "ig"):
            for branch in ("physical", "elemental"):
                pol = self.policy["weaponTypes"][weapon][branch]
                comfort = self.playstyle["weapons"][weapon][branch]["comfort"]
                for skill in ("体术", "跑者"):
                    self.assertIn(skill, pol["preferred"], f"{weapon}.{branch}")
                    self.assertIn(skill, comfort, f"{weapon}.{branch}")
                self.assertLess(comfort.index("体术"), comfort.index("缓冲"), f"{weapon}.{branch}")
                self.assertLess(comfort.index("跑者"), comfort.index("缓冲"), f"{weapon}.{branch}")
                self.assertNotIn("纳刀术", comfort, f"{weapon}.{branch}")
        for branch in ("physical", "elemental"):
            self.assertIn("跑者", self.policy["weaponTypes"]["bow"][branch]["preferred"], branch)
            comfort = self.playstyle["weapons"]["bow"][branch]["comfort"]
            for skill in ("体术", "跑者"):
                self.assertIn(skill, comfort, branch)
            self.assertNotIn("纳刀术", comfort, branch)

    def test_apply_rules_drops_conflict_and_adds_bound_partner(self):
        max_levels = {"巧击": 5, "怨恨": 5, "逆袭": 3}
        required = {}
        preferred = {"怨恨": 5, "巧击": 5, "连击": 5}
        forbidden: set[str] = set()
        warnings: list[str] = []
        search.apply_skill_compatibility_rules(
            required, preferred, forbidden, self.policy, max_levels, warnings,
        )
        self.assertNotIn("巧击", preferred)
        self.assertIn("巧击", forbidden)
        self.assertEqual(preferred.get("逆袭"), 3)
        self.assertTrue(any(w.startswith("SKILL_CONFLICT_RESOLVED") for w in warnings))
        self.assertTrue(any(w.startswith("SKILL_SYNERGY_ADDED") for w in warnings))

    def test_ls_mandatory_nakatsuchi_3_applies_even_when_user_specifies_other_skills(self):
        max_levels = {"纳刀术": 3, "攻击": 5}
        required = {"攻击": 5}
        preferred: dict[str, int] = {}
        forbidden: set[str] = set()
        warnings: list[str] = []
        search.apply_weapon_mandatory_skills(
            "ls", required, preferred, forbidden, self.policy, max_levels, warnings,
        )
        self.assertEqual(required.get("纳刀术"), 3)
        self.assertEqual(required.get("攻击"), 5)
        self.assertTrue(any(w.startswith("MANDATORY_SKILL_ADDED") for w in warnings))

    def test_apply_rules_preserves_explicit_double_hard_requirement_with_warning(self):
        max_levels = {"巧击": 5, "怨恨": 5, "逆袭": 3}
        required = {"巧击": 5, "怨恨": 5}
        preferred = {}
        forbidden: set[str] = set()
        warnings: list[str] = []
        search.apply_skill_compatibility_rules(
            required, preferred, forbidden, self.policy, max_levels, warnings,
        )
        self.assertIn("巧击", required)
        self.assertIn("怨恨", required)
        self.assertTrue(any(w.startswith("SKILL_CONFLICT_EXPLICIT") for w in warnings))


class Test15EndToEndTests(unittest.TestCase):
    def test_ls_endgame_search_has_nakatsuchi_3_counterstrike_and_no_kyogeki(self):
        request = {
            "query": "生成打王锁刃龙的太刀配装，伤害优先。",
            "weaponType": "太刀",
            "playstyle": "physical",
            "stage": "endgame",
            "charmPolicy": "r8_random",
            "constraints": {
                "maxCandidates": 1,
                "maxCharms": 8,
                "maxArmorStates": 600,
                "beamWidth": 400,
                "maxDecorationPlans": 2,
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
        self.assertEqual(result["version"], "0.5.4-test.16")
        self.assertIn("巧击", result["filters"].get("forbiddenSkills") or [])
        cand = result["candidates"][0]
        skills = cand["skillTotals"]
        self.assertEqual(skills.get("纳刀术"), 3)
        self.assertGreaterEqual(skills.get("怨恨") or 0, 1)
        self.assertGreaterEqual(skills.get("逆袭") or 0, 1)
        self.assertNotIn("巧击", skills)
        self.assertTrue(cand.get("fullSlotCoverage"))


if __name__ == "__main__":
    unittest.main()
