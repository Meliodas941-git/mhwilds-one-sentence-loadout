#!/usr/bin/env python3
"""Merge a read-only REFramework GameDataDump into the local Skill data tables.

The dump stores the game's own enum IDs (language-independent) alongside the
localized names from the game language used while exporting.  This importer
adds native ID fields to the existing mhdatalab snapshot without removing any
existing name-based field, so old v5.0.0 JSON remains valid.

Usage:
  python scripts/import_native_id_dump.py /path/to/GameDataDump_latest.json
  python scripts/import_native_id_dump.py /path/to/dump.json --output data/native_ids.json
"""
from __future__ import annotations

import argparse
import json
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DUMP_SCHEMA = "mhwilds-native-id-language-dump-1"
MAP_SCHEMA = "mhwilds-native-id-map-1"
ARMOR_PARTS = ["head", "body", "arms", "waist", "legs"]


def norm_text(value: Any) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    text = "".join(text.split())
    return text.replace("・", "·").replace("•", "·").replace("／", "/").replace("【", "[").replace("】", "]")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_dump(path: Path) -> dict[str, Any]:
    dump = read_json(path)
    if dump.get("schema") != DUMP_SCHEMA:
        raise SystemExit(f"unexpected dump schema: {dump.get('schema')!r}")
    if dump.get("errors"):
        raise SystemExit(f"dump contains errors: {dump['errors']}")
    if dump.get("counts", {}).get("skills", 0) < 200:
        raise SystemExit("dump looks incomplete (skills count < 200)")
    return dump


def make_compact_map(dump: dict[str, Any]) -> dict[str, Any]:
    """Return the compact ID map shipped with the Skill."""
    return {
        "schema": MAP_SCHEMA,
        "source": {
            "schema": dump.get("schema"),
            "exporterVersion": dump.get("exporterVersion"),
            "generatedAt": dump.get("generatedAt"),
            "languageName": dump.get("languageName"),
            "languageId": dump.get("languageId"),
            "readOnly": bool(dump.get("readOnly")),
        },
        "counts": dump.get("counts") or {},
        "weaponTypes": dump.get("weaponTypes") or [],
        "weaponAttributes": dump.get("weaponAttributes") or [],
        "armorParts": dump.get("armorParts") or [],
        "skills": dump.get("skills") or [],
        "weapons": dump.get("weapons") or [],
        "armors": dump.get("armors") or [],
        "decorations": dump.get("decorations") or [],
        "charms": dump.get("charms") or [],
        "artian": dump.get("artian") or {},
    }


def merge_skills(data_dir: Path, dump: dict[str, Any]) -> dict[str, Any]:
    path = data_dir / "skills.json"
    doc = read_json(path)
    skills = doc.get("skills") or {}
    by_fixed: dict[int, list[dict]] = defaultdict(list)
    by_name: dict[str, list[dict]] = defaultdict(list)
    for entry in dump.get("skills") or []:
        if "fixedId" in entry:
            by_fixed[int(entry["fixedId"])].append(entry)
        by_name[str(entry.get("name") or "")].append(entry)
        for level_name in entry.get("levelNames") or []:
            by_name[str(level_name)].append(entry)

    mapped = 0
    for canonical, record in skills.items():
        if not isinstance(record, dict):
            continue
        fixed = record.get("gameId")
        candidates = by_fixed.get(fixed, []) if isinstance(fixed, int) else []
        if len(candidates) != 1:
            candidates = [c for c in by_name.get(canonical, []) if "fixedId" in c]
        if len(candidates) != 1:
            raise SystemExit(f"cannot map skill {canonical!r} (gameId={fixed!r})")
        native = candidates[0]
        record["nativeId"] = int(native["id"])
        record["nativeFixedId"] = int(native["fixedId"])
        if native.get("levelNames") and not record.get("nativeLevelNames"):
            record["nativeLevelNames"] = list(native.get("levelNames") or [])
        mapped += 1
    if mapped != len(skills):
        raise SystemExit(f"skill mapping incomplete: {mapped}/{len(skills)}")
    doc["nativeIdPolicy"] = (
        "nativeId 为 app.HunterDef.Skill 枚举 ID；旧 gameId 保留为游戏 fixedId，"
        "名称仍作为显示与旧 JSON 兼容键。"
    )
    write_json(path, doc)
    return {"mapped": mapped}


def merge_weapons(data_dir: Path, dump: dict[str, Any]) -> dict[str, Any]:
    path = data_dir / "weapons.json"
    doc = read_json(path)
    weapons = doc.get("weapons") or []
    by_key: dict[tuple[str, int], dict] = {}
    for entry in dump.get("weapons") or []:
        key = (str(entry.get("weaponTypeKey")), int(entry.get("rawId")))
        if key in by_key:
            raise SystemExit(f"duplicate native weapon key: {key}")
        by_key[key] = entry
    mapped = 0
    for weapon in weapons:
        key = (str(weapon.get("weaponTypeKey")), int(weapon.get("id")))
        native = by_key.get(key)
        if not native:
            raise SystemExit(f"cannot map weapon {key} {weapon.get('name')!r}")
        weapon["nativeId"] = int(native["id"])
        weapon["nativeRawId"] = int(native["rawId"])
        weapon["nativeWeaponTypeId"] = int(native["weaponTypeId"])
        mapped += 1
    if mapped != len(weapons):
        raise SystemExit(f"weapon mapping incomplete: {mapped}/{len(weapons)}")
    doc["nativeIdPolicy"] = (
        "nativeId 为 0-based 游戏武器枚举 ID（Mod 写入 FreeVal1）；id 保留为 mhdatalab "
        "1-based rawId，名称仅用于显示与旧 JSON 兼容。"
    )
    write_json(path, doc)
    return {"mapped": mapped}


def merge_armors(data_dir: Path, dump: dict[str, Any]) -> dict[str, Any]:
    path = data_dir / "armor.json"
    doc = read_json(path)
    armors = doc.get("armor") or []
    by_name_part: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for entry in dump.get("armors") or []:
        by_name_part[(str(entry.get("name") or ""), int(entry.get("partId")))].append(entry)
    part_index = {name: idx for idx, name in enumerate(ARMOR_PARTS)}
    mapped = 0
    for armor in armors:
        name = str(armor.get("name") or "")
        part_id = part_index.get(str(armor.get("part")))
        candidates = by_name_part.get((name, part_id), [])
        if not candidates:
            raise SystemExit(f"cannot map armor {armor.get('name')!r} part={armor.get('part')!r}")
        # A few names exist in two story/HR series (e.g. 希望面具).  Prefer the
        # candidate whose seriesId matches the existing mhdatalab row when possible;
        # otherwise keep the lowest seriesId (the base/story series).
        chosen = None
        if armor.get("seriesId") is not None:
            for cand in candidates:
                if int(cand.get("seriesId")) == int(armor.get("seriesId")):
                    chosen = cand
                    break
        if chosen is None:
            chosen = min(candidates, key=lambda c: int(c.get("seriesId")))
        armor["nativeSeriesId"] = int(chosen["seriesId"])
        armor["nativePartId"] = int(chosen["partId"])
        armor["nativeGenders"] = sorted({int(c.get("gender")) for c in candidates
                                         if int(c.get("seriesId")) == int(chosen["seriesId"])})
        mapped += 1
    if mapped != len(armors):
        raise SystemExit(f"armor mapping incomplete: {mapped}/{len(armors)}")
    doc["nativeIdPolicy"] = (
        "nativeSeriesId/nativePartId 为游戏 cEquipWork FreeVal0/FreeVal1 枚举；"
        "nativeGenders 为适用性别。旧 id 仍为 mhdatalab 数据 ID，名称仅用于显示与旧 JSON 兼容。"
    )
    write_json(path, doc)
    return {"mapped": mapped}


def merge_decorations(data_dir: Path, dump: dict[str, Any]) -> dict[str, Any]:
    path = data_dir / "decorations.json"
    doc = read_json(path)
    decorations = doc.get("decorations") or []
    by_id = {int(x["id"]): x for x in dump.get("decorations") or []}
    mapped = 0
    for deco in decorations:
        did = int(deco.get("id"))
        native = by_id.get(did)
        if not native:
            raise SystemExit(f"cannot map decoration id={did} name={deco.get('name')!r}")
        deco["nativeId"] = did
        mapped += 1
    if mapped != len(decorations):
        raise SystemExit(f"decoration mapping incomplete: {mapped}/{len(decorations)}")
    doc["nativeIdPolicy"] = (
        "nativeId 为 app.EquipDef.ACCESSORY_ID 枚举，与现有数字 id 相同；"
        "名称仅用于显示与旧 JSON 兼容。"
    )
    write_json(path, doc)
    return {"mapped": mapped}


def merge_charms(data_dir: Path, dump: dict[str, Any]) -> dict[str, Any]:
    path = data_dir / "charms.json"
    doc = read_json(path)
    charms = doc.get("charms") or []
    by_name: dict[str, list[dict]] = defaultdict(list)
    for entry in dump.get("charms") or []:
        by_name[str(entry.get("name") or "")].append(entry)
    mapped = 0
    for charm in charms:
        candidates = by_name.get(str(charm.get("name") or ""), [])
        if len(candidates) != 1:
            raise SystemExit(f"cannot map charm {charm.get('name')!r}: {len(candidates)} candidates")
        native = candidates[0]
        charm["nativeTypeId"] = int(native.get("typeId"))
        charm["nativeLevel"] = int(native.get("level"))
        mapped += 1
    if mapped != len(charms):
        raise SystemExit(f"charm mapping incomplete: {mapped}/{len(charms)}")
    doc["nativeIdPolicy"] = (
        "nativeTypeId/nativeLevel 为 cEquipWork FreeVal0/FreeVal1 枚举；"
        "旧 id 仍为 mhdatalab 数据 ID，名称仅用于显示与旧 JSON 兼容。"
    )
    write_json(path, doc)
    return {"mapped": mapped}


def merge_artian(data_dir: Path, dump: dict[str, Any]) -> dict[str, Any]:
    path = data_dir / "artian_mechanical_bases.json"
    doc = read_json(path)
    artian = dump.get("artian") or {}
    bonus_by_norm: dict[str, int] = {}
    bonus_by_id: dict[int, str] = {}
    for bonus in artian.get("bonuses") or []:
        bid = int(bonus["id"])
        bonus_by_id[bid] = str(bonus.get("name") or "")
        bonus_by_norm[norm_text(bonus.get("name"))] = bid

    # 3 variants per Artian base are distinguished by native affinity: -10 attack,
    # +15 affinity, 0 attribute.
    weapons_by_type_name: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for w in dump.get("weapons") or []:
        weapons_by_type_name[(str(w.get("weaponTypeKey")), str(w.get("name")))].append(w)
    base_native_ids: dict[str, dict[str, int]] = {}
    for key, base_name in (doc.get("bases") or {}).items():
        rows = weapons_by_type_name.get((key, str(base_name)), [])
        ids: dict[str, int] = {}
        for row in rows:
            crit = float(row.get("critical") or 0)
            if crit < 0:
                ids["attack"] = int(row["id"])
            elif crit > 0:
                ids["affinity"] = int(row["id"])
            else:
                ids["attribute"] = int(row["id"])
        if not all(k in ids for k in ("attack", "affinity", "attribute")):
            raise SystemExit(f"cannot map Artian base variants for {key}={base_name!r}: {rows}")
        base_native_ids[key] = ids

    groups = artian.get("skillGroups") or []
    # JSON semantics: groupSkill = groupBonus (dump seriesSkill*), seriesSkill = setBonus (dump groupSkill*).
    groups_by_pair: dict[tuple[str, str], dict] = {}
    for row in groups:
        pair = (str(row.get("seriesSkillName")), str(row.get("groupSkillName")))
        groups_by_pair[pair] = row

    def enrich_variant(variant: dict) -> None:
        ids: list[int] = []
        for name in variant.get("slots") or []:
            bid = bonus_by_norm.get(norm_text(name))
            if bid is None:
                raise SystemExit(f"cannot map restoration slug {name!r}")
            ids.append(bid)
        variant["slotIds"] = ids

    for key, variants in (doc.get("restorationVariants") or {}).items():
        for variant in variants or []:
            enrich_variant(variant)

    defaults = doc.get("defaults") or {}
    default_group = str(defaults.get("groupSkill") or "")
    default_series = str(defaults.get("seriesSkill") or "")
    default_row = groups_by_pair.get((default_group, default_series))
    if default_row:
        defaults["groupSkillId"] = int(default_row.get("seriesSkillId"))
        defaults["seriesSkillId"] = int(default_row.get("groupSkillId"))
        defaults["artianSkillType"] = int(default_row.get("artianSkillType"))
    if not defaults.get("productionIds"):
        prod_ids = []
        for name in defaults.get("production") or []:
            bid = bonus_by_norm.get(norm_text(name))
            if bid is None:
                raise SystemExit(f"cannot map default production bonus {name!r}")
            prod_ids.append(bid)
        defaults["productionIds"] = prod_ids

    for variant_key in ("melee_elemental", "melee_physical", "bow_elemental", "bow_physical",
                        "gunner_elemental", "gunner_physical"):
        names = (defaults.get("reinforcement") or {}).get(variant_key)
        if isinstance(names, list):
            defaults.setdefault("reinforcementIds", {})[variant_key] = [
                bonus_by_norm[norm_text(n)] for n in names
            ]

    doc["baseNativeIds"] = base_native_ids
    doc["native"] = {
        "bonuses": artian.get("bonuses") or [],
        "performanceTypes": artian.get("performanceTypes") or [],
        "skillGroups": groups,
    }
    doc["nativeSemantics"] = {
        "groupSkill": "组合技能 groupBonus；对应 dump skillGroups.seriesSkillName/seriesSkillId",
        "seriesSkill": "系列技能 setBonus；对应 dump skillGroups.groupSkillName/groupSkillId",
        "artianSkillType": "Mod artianSkillPair 的编码值（app.ArtianDef.ARTIAN_SKILL_TYPE）",
        "performanceType": "app.ArtianDef.PERFORMANCE_TYPE 原生枚举",
    }
    doc["version"] = "0.3.0-test.18-native-id"
    write_json(path, doc)
    return {"bases": len(base_native_ids), "performanceTypes": len(doc["native"]["performanceTypes"]),
            "skillGroups": len(groups)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge native REFramework GameDataDump into Skill data")
    parser.add_argument("dump", help="path to GameDataDump_latest.json")
    parser.add_argument("--output", default=str(DATA_DIR / "native_ids.json"),
                        help="compact native ID map output path")
    args = parser.parse_args()
    dump_path = Path(args.dump)
    dump = load_dump(dump_path)
    compact = make_compact_map(dump)
    write_json(Path(args.output), compact)
    summary = {
        "native_ids": str(Path(args.output)),
        "skills": merge_skills(DATA_DIR, dump),
        "weapons": merge_weapons(DATA_DIR, dump),
        "armors": merge_armors(DATA_DIR, dump),
        "decorations": merge_decorations(DATA_DIR, dump),
        "charms": merge_charms(DATA_DIR, dump),
        "artian": merge_artian(DATA_DIR, dump),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())