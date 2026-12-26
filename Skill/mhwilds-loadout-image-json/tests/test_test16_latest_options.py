#!/usr/bin/env python3
"""test.16: latest-build 3-5 option pack + instant selection export."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import build_loadout_options as options_mod  # noqa: E402


FAST_CONSTRAINTS = {
    "maxCandidates": 1,
    "maxWeapons": 1,
    "maxCharms": 2,
    "maxDecorationPlans": 1,
    "beamWidth": 200,
    "maxArmorStates": 300,
}


def fast_request(weapon_type: str, **extra):
    request = {
        "query": f"{weapon_type}最新配装",
        "weaponType": weapon_type,
        "stage": "endgame",
        "constraints": dict(FAST_CONSTRAINTS),
    }
    request.update(extra)
    return request


def sample_bundle() -> dict:
    return {
        "query": "最新配装三选一",
        "researchedAt": "2026-12-26",
        "searchWindowDays": 30,
        "options": [
            {
                "name": "太刀 · 物理校服",
                "source": {
                    "platform": "示例平台",
                    "title": "近期太刀配装分享",
                    "url": "https://example.test/ls",
                    "published": "2026-12-24",
                },
                "note": "参考近期分享思路，用本地快照生成校验",
                "request": fast_request("太刀", playstyle="physical"),
            },
            {
                "name": "龙属性双刀 · 属性会心",
                "source": {
                    "platform": "示例平台",
                    "title": "近期双刀配装分享",
                    "url": "https://example.test/db",
                    "published": "2026-12-25",
                },
                "request": fast_request("双刀", element="龙", playstyle="elemental"),
            },
            {
                "name": "弓 · 物理连射",
                "source": {
                    "platform": "示例平台",
                    "title": "近期弓配装分享",
                    "url": "https://example.test/bow",
                    "published": "2026-12-23",
                },
                "request": fast_request("弓", playstyle="physical"),
            },
        ],
    }


class LatestOptionsTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "build_loadout_options.py"), *map(str, args)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )

    def test_summarize_skills_caps_effective_levels(self):
        meta = {"弱点特效": {"maxLevel": 5}, "超会心": {"maxLevel": 5}, "攻击": {"maxLevel": 5}}
        rows, effective, text = options_mod.summarize_skills(
            {"弱点特效": 7, "超会心": 4, "攻击": 0}, meta,
        )
        self.assertEqual(effective, {"弱点特效": 5, "超会心": 4})
        self.assertEqual(next(r for r in rows if r["name"] == "弱点特效")["rawLevel"], 7)
        self.assertIn("弱点特效5", text)
        self.assertNotIn("攻击0", text)

    def test_bundle_option_count_is_limited_to_3_5(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for count in (2, 6):
                bundle = sample_bundle()
                bundle["options"] = [
                    {"name": f"方案{i}", "request": fast_request("太刀")} for i in range(count)
                ]
                path = root / f"bundle_{count}.json"
                path.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
                proc = self.run_cli(path, "--output-dir", root / f"pack_{count}")
                self.assertEqual(proc.returncode, 1)
                self.assertIn("一次只能生成 3–5 套方案", proc.stdout)

    def test_build_three_proposals_require_confirmation_before_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle_path = root / "bundle.json"
            bundle_path.write_text(json.dumps(sample_bundle(), ensure_ascii=False), encoding="utf-8")
            pack_dir = root / "pack"
            proc = self.run_cli(
                bundle_path,
                "--output-dir",
                pack_dir,
                "--jobs",
                "3",
                "--propose-only",
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            pack = json.loads((pack_dir / "options.json").read_text(encoding="utf-8"))
            self.assertTrue(pack["ok"])
            self.assertTrue(pack["confirmationRequired"])
            self.assertTrue(pack["proposeOnly"])
            self.assertEqual(pack["optionCount"], 3)
            self.assertEqual(len(pack["options"]), 3)
            self.assertTrue((pack_dir / "options_summary.md").exists())

            for option in pack["options"]:
                self.assertTrue(option["valid"])
                self.assertEqual(option["status"], "proposed")
                self.assertTrue(option["awaitingConfirmation"])
                self.assertTrue(option["skills"])
                self.assertTrue(option["skillText"])
                self.assertTrue(option["reviewJson"])
                self.assertEqual(option["json"], "")
                self.assertFalse((pack_dir / f"option_{option['index']:02d}.json").exists())
                self.assertIn(option["weapon"]["name"], (pack_dir / "options_summary.md").read_text(encoding="utf-8"))
                review = json.loads((pack_dir / option["reviewJson"]).read_text(encoding="utf-8"))
                self.assertEqual(review["weapon"]["name"], option["weapon"]["name"])

            # Without explicit confirmation, export must be refused.
            exported = root / "chosen_02.json"
            proc = self.run_cli("--pack-dir", pack_dir, "--select", "2", "--output", exported)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("仍待确认", proc.stdout)
            self.assertFalse(exported.exists())

            # After confirmation, review JSON is exported and validated.
            proc = self.run_cli(
                "--pack-dir",
                pack_dir,
                "--select",
                "2",
                "--confirmed",
                "--confirmation-note",
                "用户确认第2套",
                "--output",
                exported,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads(proc.stdout)
            self.assertTrue(result["ok"])
            self.assertTrue(result["confirmed"])
            self.assertEqual(result["selectedIndex"], 2)
            self.assertEqual(result["name"], "龙属性双刀 · 属性会心")
            self.assertEqual(Path(result["exportedJson"]).resolve(), exported.resolve())
            self.assertLess(result["elapsedMs"], 2000)
            selected_doc = json.loads(exported.read_text(encoding="utf-8"))
            self.assertEqual(selected_doc["format"], "wilds-mod-loadout-1")
            self.assertEqual(selected_doc["name"], "龙属性双刀 · 属性会心")

            updated_pack = json.loads((pack_dir / "options.json").read_text(encoding="utf-8"))
            selected_option = updated_pack["options"][1]
            self.assertEqual(selected_option["status"], "exported")
            self.assertFalse(selected_option["awaitingConfirmation"])
            self.assertTrue(selected_option["confirmed"])
            self.assertTrue(selected_option["json"])
            cached_doc = json.loads((pack_dir / selected_option["json"]).read_text(encoding="utf-8"))
            self.assertEqual(selected_doc, cached_doc)

            # invalid selection is rejected clearly
            proc = self.run_cli("--pack-dir", pack_dir, "--select", "9", "--confirmed")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("没有第 9 套", proc.stdout)

    def test_single_option_uses_min_options_one_and_confirmation_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = sample_bundle()
            bundle["options"] = [bundle["options"][0]]
            bundle_path = root / "single.json"
            bundle_path.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
            pack_dir = root / "single_pack"
            proc = self.run_cli(
                bundle_path,
                "--output-dir",
                pack_dir,
                "--jobs",
                "1",
                "--min-options",
                "1",
                "--propose-only",
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            pack = json.loads((pack_dir / "options.json").read_text(encoding="utf-8"))
            self.assertTrue(pack["ok"])
            self.assertEqual(pack["optionCount"], 1)
            self.assertEqual(pack["minOptions"], 1)
            self.assertTrue(pack["confirmationRequired"])

            exported = root / "single.json"
            proc = self.run_cli("--pack-dir", pack_dir, "--select", "1", "--output", exported)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("仍待确认", proc.stdout)

            proc = self.run_cli(
                "--pack-dir",
                pack_dir,
                "--select",
                "1",
                "--confirmed",
                "--output",
                exported,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertTrue(exported.exists())

    def test_summary_selection_copy_is_bilingual_and_targets_mod_directory(self):
        base_option = {
            "index": 1,
            "name": "测试方案",
            "source": {"platform": "示例平台"},
            "skillText": "连击5",
            "awaitingConfirmation": True,
        }
        zh_pack = {
            "language": "zh",
            "confirmationRequired": True,
            "options": [base_option],
        }
        zh_text = options_mod.render_summary_markdown(zh_pack)
        self.assertIn(r"reframework\data\WildsLoadouts", zh_text)
        self.assertIn("不再二次确认", zh_text)
        self.assertNotIn("确认后回复", zh_text)

        en_pack = {
            "language": "en",
            "confirmationRequired": True,
            "options": [{**base_option, "name": "Test Build", "skillText": "Burst Lv. 5"}],
        }
        en_text = options_mod.render_summary_markdown(en_pack)
        self.assertIn(r"reframework\data\WildsLoadouts", en_text)
        self.assertIn("without asking for a second confirmation", en_text)
        self.assertIn("mod read directory", en_text)

    def test_duplicate_core_gear_is_removed_and_pack_not_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = sample_bundle()
            for option in bundle["options"]:
                option["request"] = fast_request("太刀", playstyle="physical")
            bundle_path = root / "dup.json"
            bundle_path.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
            pack_dir = root / "pack"
            proc = self.run_cli(bundle_path, "--output-dir", pack_dir, "--jobs", "3")
            self.assertEqual(proc.returncode, 1)
            pack = json.loads((pack_dir / "options.json").read_text(encoding="utf-8"))
            self.assertFalse(pack["ok"])
            self.assertEqual(pack["optionCount"], 1)
            self.assertTrue(any("DUPLICATE_OPTION_REMOVED" in w for w in pack["warnings"]))


if __name__ == "__main__":
    unittest.main()