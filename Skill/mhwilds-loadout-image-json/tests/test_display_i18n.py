#!/usr/bin/env python3
"""English display-name layer tests (v5.1.0 bilingual display output)."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import build_loadout_search as search  # noqa: E402
from display_i18n import (  # noqa: E402
    canonicalize_obj,
    load_display_maps,
    load_skills_meta_en,
    translate_obj,
)

CJK = re.compile(r"[\u4e00-\u9fff]")


class DisplayNameMapTests(unittest.TestCase):
    def test_map_covers_all_snapshot_entities(self):
        maps = load_display_maps()
        self.assertEqual(len(maps["skill_zh_to_en"]), 246)
        self.assertEqual(len(set(maps["skill_zh_to_en"].values())), 246)
        self.assertEqual(len(maps["armor_zh_to_en"]), 714)
        self.assertEqual(len(maps["deco_zh_to_en"]), 361)
        self.assertEqual(len(maps["charm_zh_to_en"]), 187)
        self.assertEqual(len(maps["series_zh_to_en"]), 183)
        total_weapons = sum(len(v) for v in maps["weapons_nested"].values())
        self.assertEqual(total_weapons, 1188)

    def test_skill_alias_and_weapon_type_accept_english(self):
        skills = search.load_json("skills.json")["skills"]
        alias = search.build_skill_alias(skills)
        self.assertEqual(search.resolve_skill("Weakness Exploit", alias), "弱点特效")
        self.assertEqual(search.resolve_skill("Critical Boost", alias), "超会心")
        self.assertEqual(search.resolve_skill("Attack Boost", alias), "攻击")
        self.assertEqual(search.resolve_weapon_type("Long Sword", {}), "ls")
        self.assertEqual(search.resolve_weapon_type("Dual Blades", {}), "db")
        self.assertEqual(search.resolve_weapon_type("Sword & Shield", {}), "sns")
        self.assertEqual(search.parse_artian_focus("Attack Focus"), "attack")
        self.assertEqual(search.parse_artian_focus("Element Focus"), "attribute")

    def test_english_auto_loadout_name(self):
        request = {"weaponTypeKey": "db", "element": "dragon", "stage": "endgame", "language": "en"}
        self.assertEqual(
            search.make_loadout_name({"weapon": {}}, request),
            "Dragon Dual Blades Endgame Build",
        )
        self.assertFalse(CJK.search(search.make_loadout_name({"weapon": {}}, request)))

    def test_roundtrip_keeps_canonical_data(self):
        review = json.loads((ROOT / "examples/review_endgame_ls_mechanical.json").read_text(encoding="utf-8"))
        localized = translate_obj(review, "en")
        self.assertEqual(localized["weapon"]["name"], "Headsman's Hamus")
        self.assertEqual(localized["weapon"]["artian"]["performance"], "Dragon Element · Attack Focus")
        self.assertEqual(localized["armor"][0]["name"], "Dahaad Shardhelm γ")
        self.assertIn("Weakness Exploit", localized["analysis"]["skillTotals"])
        self.assertEqual(canonicalize_obj(localized), review)

    def test_english_skill_meta_summary(self):
        meta = load_skills_meta_en()
        self.assertEqual(int(meta["Weakness Exploit"]["maxLevel"]), 5)
        self.assertEqual(int(meta["Critical Boost"]["maxLevel"]), 5)

    def test_export_english_names_and_validate(self):
        review = json.loads((ROOT / "examples/review_endgame_ls_mechanical.json").read_text(encoding="utf-8"))
        review["name"] = "Long Sword Endgame Build"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            review_path = tmp_path / "review.json"
            output_path = tmp_path / "out.json"
            review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "build_loadout_json.py"), str(review_path), str(output_path), "--lang", "en"],
                cwd=str(ROOT), capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            doc = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(doc["name"], "Long Sword Endgame Build")
            self.assertEqual(doc["weapon"]["name"], "Headsman's Hamus")
            self.assertEqual(doc["weapon"]["artian"]["groupSkill"], "Lord's Soul")
            self.assertEqual(doc["weapon"]["artian"]["performance"], "Dragon Element · Attack Focus")
            self.assertEqual(doc["charm"]["name"], "Golden Age Charm")
            for value in [doc["weapon"]["name"], doc["charm"]["name"], *[piece["name"] for piece in doc["armor"][:5]]]:
                self.assertFalse(CJK.search(value), value)
            self.assertTrue(all(not CJK.search(s) for s in doc["weapon"]["decos"] if s))
            self.assertTrue(all(not CJK.search(k) for k in doc["charm"]["skillNames"]))
            self.assertTrue(all(not CJK.search(k) for k in doc["analysis"]["skillTotals"]))
            self.assertIn("nativeIdSchema", doc)

            val = subprocess.run(
                [sys.executable, str(SCRIPTS / "validate_loadout.py"), str(output_path)],
                cwd=str(ROOT), capture_output=True, text=True,
            )
            self.assertEqual(val.returncode, 0, val.stdout + val.stderr)
            self.assertTrue(json.loads(val.stdout)["ok"])


if __name__ == "__main__":
    unittest.main()
