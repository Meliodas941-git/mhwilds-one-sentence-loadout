#!/usr/bin/env python3
"""Normalize MHWilds skill names and report unresolved names.

Usage:
  python normalize_names.py input.json output.json

The input should be a raw recognition JSON. The script does not invent IDs.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def normalize_text(value: str | None) -> str:
    if value is None:
        return ""
    value = value.strip()
    value = value.replace("　", " ")
    value = re.sub(r"\s+", "", value)
    value = value.replace("・", "·").replace("•", "·")
    return value


def load_skill_aliases(data_dir: Path) -> dict[str, str]:
    path = data_dir / "skills.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    aliases: dict[str, str] = {}
    for canonical, item in data.get("skills", {}).items():
        aliases[normalize_text(canonical)] = canonical
        for alias in item.get("aliases", []):
            aliases[normalize_text(alias)] = canonical
    for canonical, item in data.get("series", {}).items():
        aliases[normalize_text(canonical)] = canonical
        for alias in item.get("aliases", []):
            aliases[normalize_text(alias)] = canonical
    return aliases


def normalize_skill_entry(entry: dict, aliases: dict[str, str], warnings: list[dict]) -> dict:
    raw_name = entry.get("name")
    normalized = normalize_text(raw_name)
    canonical = aliases.get(normalized)
    result = dict(entry)
    result["raw_name"] = raw_name
    result["normalized_name"] = normalized
    if canonical:
        result["name"] = canonical
        result["name_match"] = "exact_or_alias"
    else:
        result["name_match"] = "unresolved"
        warnings.append({
            "code": "SKILL_NAME_UNRESOLVED",
            "severity": "warning",
            "message": f"技能名未能匹配：{raw_name}",
            "requires_confirmation": True,
        })
    return result


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    data_dir = Path(__file__).resolve().parent.parent / "data"
    aliases = load_skill_aliases(data_dir)

    payload = json.loads(input_path.read_text(encoding="utf-8"))
    warnings = list(payload.get("warnings", []))

    payload["skills"] = [
        normalize_skill_entry(item, aliases, warnings)
        for item in payload.get("skills", [])
    ]
    payload["series_skills"] = [
        normalize_skill_entry(item, aliases, warnings)
        for item in payload.get("series_skills", [])
    ]
    payload["warnings"] = warnings
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
