#!/usr/bin/env python3
"""Native-ID map / enrichment / language-independent search input regression tests."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import build_loadout_search as search  # noqa: E402
import native_ids  # noqa: E402
import validate_loadout as validator  # noqa: E402

FAST = {"maxCandidates": 1, "maxWeapons": 1, "maxCharms": 2, "maxDecorationPlans": 1, "beamWidth": 150, "maxArmorStates": 250}


class NativeIdDataTest(unittest.TestCase):
    def test_map_schema_and_counts(self) -> None:
        doc = json.loads((ROOT / "data" / "native_ids.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["schema"], "mhwilds-native-id-map-1")
        counts = doc["counts"]
        self.assertEqual(counts["skills"], 222)
        self.assertEqual(counts["weapons"], 1188)
        self.assertEqual(counts["armors"], 1448)
        self.assertEqual(counts["decorations"], 361)
        self.assertEqual(counts["charms"], 187)

    def test_all_tables_carry_native_fields(self) -> None:
        skills = json.loads((ROOT / "data" / "skills.json").read_text(encoding="utf-8"))["skills"]
        self.assertTrue(all(isinstance(v.get("nativeId"), int) for v in skills.values()))
        self.assertEqual(skills["攻击"]["nativeId"], 1)
        self.assertEqual(skills["超会心"]["nativeId"], 3)
        self.assertEqual(skills["拔刀术【技】"]["nativeId"], 30)
        weapons = json.loads((ROOT / "data" / "weapons.json").read_text(encoding="utf-8"))["weapons"]
        self.assertTrue(all(isinstance(w.get("nativeId"), int) and isinstance(w.get("nativeWeaponTypeId"), int) for w in weapons))
        armor = json.loads((ROOT / "data" / "armor.json").read_text(encoding="utf-8"))["armor"]
        self.assertTrue(all(isinstance(a.get("nativeSeriesId"), int) and isinstance(a.get("nativePartId"), int) for a in armor))
        decos = json.loads((ROOT / "data" / "decorations.json").read_text(encoding="utf-8"))["decorations"]
        self.assertTrue(all(d.get("nativeId") == d.get("id") for d in decos))
        charms = json.loads((ROOT / "data" / "charms.json").read_text(encoding="utf-8"))["charms"]
        self.assertTrue(all(isinstance(c.get("nativeTypeId"), int) and isinstance(c.get("nativeLevel"), int) for c in charms))

    def test_enrich_example_idempotent_and_valid(self) -> None:
        raw = json.loads((ROOT / "examples" / "final_endgame_ls_mechanical.json").read_text(encoding="utf-8"))
        out = copy.deepcopy(raw)
        native_ids.enrich_loadout(out)
        self.assertEqual(out["nativeIdSchema"], "mhwilds-native-id-1")
        self.assertEqual(out["weapon"]["nativeId"], 90)
        self.assertEqual(out["weapon"]["nativeRawId"], 91)
        self.assertEqual(out["weapon"]["weaponTypeId"], 3)
        self.assertEqual(out["weapon"]["decoIds"], [2, 206, 7])
        art = out["weapon"]["artian"]
        self.assertEqual((art["performanceType"], art["elementKey"]), (29, "dragon"))
        self.assertEqual((art["groupSkillId"], art["seriesSkillId"], art["artianSkillType"]), (206, 197, 91))
        self.assertEqual(art["productionIds"], [1, 1, 1])
        self.assertEqual(art["reinforcementIds"], [15, 15, 16, 10, 13])
        self.assertTrue(all(isinstance(a["nativeSeriesId"], int) and isinstance(a["nativePartId"], int) for a in out["armor"]))
        self.assertEqual([r["id"] for r in out["charm"]["skillRefs"]], [3, 30, 1])
        self.assertEqual(out["charm"]["decoIds"], [6, 190, 84])
        errs, _ = validator.validate_payload(out)
        self.assertEqual(errs, [])
        # Legacy v5.0.0 JSON without native fields still validates.
        errs_legacy, _ = validator.validate_payload(copy.deepcopy(raw))
        self.assertEqual(errs_legacy, [])

    def test_validate_rejects_inconsistent_native_fields(self) -> None:
        out = json.loads((ROOT / "examples" / "final_endgame_ls_mechanical.json").read_text(encoding="utf-8"))
        native_ids.enrich_loadout(out)
        bad = copy.deepcopy(out)
        bad["weapon"]["nativeId"] = 99999  # inconsistent with nativeRawId / name
        errs, _ = validator.validate_payload(bad)
        self.assertTrue(any("native" in str(e).lower() or "原生" in str(e) for e in errs), errs)
        bad2 = copy.deepcopy(out)
        bad2["weapon"]["decoIds"] = [2, 206, 99999]
        errs2, _ = validator.validate_payload(bad2)
        self.assertTrue(any("99999" in str(e) or "native" in str(e).lower() or "装饰" in str(e) for e in errs2), errs2)

    def test_parse_skill_ref_native_ids(self) -> None:
        skills = json.loads((ROOT / "data" / "skills.json").read_text(encoding="utf-8"))["skills"]
        alias = search.build_skill_alias(skills)
        self.assertEqual(search.parse_skill_ref({"nativeId": 1, "level": 3}, alias), ("攻击", 3))
        self.assertEqual(search.parse_skill_ref({"nativeId": 3, "level": 1}, alias), ("超会心", 1))
        self.assertEqual(search.parse_skill_ref(1, alias), ("攻击", None))
        self.assertEqual(search.parse_skill_ref({"nativeId": 99999, "level": 1}, alias), (None, 1))

    def test_search_with_weapon_type_id_and_native_required_skills(self) -> None:
        request = {
            "query": "native id regression",
            "weaponTypeId": 3,
            "stage": "endgame",
            "requiredSkills": [{"nativeId": 1, "level": 3}, {"nativeId": 3, "level": 2}],
            "constraints": dict(FAST),
        }
        with tempfile.TemporaryDirectory() as td:
            req = Path(td) / "request.json"
            out = Path(td) / "result.json"
            review = Path(td) / "review"
            req.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "build_loadout_search.py"), str(req),
                 "--output", str(out), "--export-review-dir", str(review)],
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + "\n" + proc.stderr)
            result = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(result.get("candidates"), result.keys())
            first = result["candidates"][0]
            self.assertEqual(first["weapon"].get("weaponTypeId"), 3)
            totals = first.get("skillTotals") or {}
            if isinstance(totals, dict):
                got = {k: (v.get("level") if isinstance(v, dict) else v) for k, v in totals.items()}
            else:
                got = {x.get("skill") or x.get("name"): x.get("level") for x in totals}
            self.assertGreaterEqual(int(got.get("攻击") or 0), 3, got)
            self.assertGreaterEqual(int(got.get("超会心") or 0), 2, got)
            self.assertTrue(any(review.glob("review_*.json")))


if __name__ == "__main__":
    unittest.main()
