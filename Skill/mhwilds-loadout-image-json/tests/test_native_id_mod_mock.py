#!/usr/bin/env python3
"""Offline Lua mock regression for the Wilds Loadouts Manager native-ID import path.

Runs the real Mod Lua chunk in a mocked REFramework environment whose UI
localization is English-only: the game never returns Chinese names.  Plans that
use native IDs must still resolve box items, decorations, Artian fields, charms
and element-jewel swaps, and malformed native IDs must be rejected.
"""
from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parent.parent
MOD_LUA = REPO_ROOT / "Mod" / "WildsLoadoutsManager-v5.0.0" / "reframework" / "autorun" / "WildsLoadoutsManager.lua"
HARNESS = Path(__file__).resolve().parent / "native_id_mod_mock.lua"


@unittest.skipUnless(shutil.which("lua"), "lua interpreter is not installed")
@unittest.skipUnless(MOD_LUA.exists(), "Mod repository is not next to the Skill checkout")
class NativeIdModMockTest(unittest.TestCase):
    def test_english_ui_native_id_paths(self) -> None:
        proc = subprocess.run(
            ["lua", str(HARNESS), str(MOD_LUA)],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + "\n" + proc.stderr)
        self.assertIn("ALL MOCK TESTS PASSED", proc.stdout)
        self.assertIn("ResolvePlan ID-only ok", proc.stdout)
        self.assertIn("wrong-kind deco rejected", proc.stdout)
        self.assertIn("FixSubWeaponElementDecos ok", proc.stdout)
        self.assertIn("CreateBoxEntry localized-name mismatch ok", proc.stdout)


if __name__ == "__main__":
    unittest.main()
