#!/usr/bin/env python3
"""Calculate target skill points and remaining gaps.

Usage:
  python calculate_skill_points.py review.json output.json

The input may contain target_skills and confirmed skill contributions from
armor, charm, weapon and decorations. Missing contributions are not guessed.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path


def add_contributions(target: dict[str, int], contributions: list[dict]) -> None:
    for item in contributions or []:
        name = item.get("name")
        level = item.get("level")
        if name and isinstance(level, int):
            target[name] = target.get(name, 0) + level


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    payload = json.loads(input_path.read_text(encoding="utf-8"))

    target = dict(payload.get("target_skills", {}))
    contributions: list[dict] = []
    for section in ("weapon", "armor", "charm", "decorations"):
        value = payload.get(section)
        if isinstance(value, dict):
            contributions.extend(value.get("skills", []))
            contributions.extend(value.get("skillNames", []))
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    contributions.extend(item.get("skills", []))
                    contributions.extend(item.get("skillNames", []))

    provided: dict[str, int] = defaultdict(int)
    add_contributions(provided, contributions)

    gaps: dict[str, int] = {}
    for skill, required in target.items():
        remaining = required - provided.get(skill, 0)
        if remaining > 0:
            gaps[skill] = remaining

    result = {
        "target_skills": target,
        "provided_skill_points": dict(provided),
        "remaining_skill_points": gaps,
        "warnings": payload.get("warnings", []),
    }
    if not payload.get("target_skills"):
        result["warnings"].append({
            "code": "TARGET_SKILLS_MISSING",
            "severity": "warning",
            "message": "没有目标技能等级，无法计算技能缺口。",
            "requires_confirmation": True,
        })

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
