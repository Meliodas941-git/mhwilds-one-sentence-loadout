#!/usr/bin/env python3
"""Native-ID helpers shared by the MHWilds loadout Skill scripts.

The JSON exported to WildsLoadoutsManager carries both:
- native game enum IDs (language-independent, preferred by the Mod on import), and
- localized names from the bundled zh-CN snapshot (display / legacy fallback).

Old v5.0.0 JSON files without native ID fields remain valid; the Mod falls back
to name matching for those files.
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SCHEMA = "mhwilds-native-id-1"
ELEMENT_KEY_BY_NAME = {
    "无属性类型": None,
    "火属性类型": "fire",
    "水属性类型": "water",
    "雷属性类型": "thunder",
    "冰属性类型": "ice",
    "龙属性类型": "dragon",
    "毒属性类型": "poison",
    "麻痹属性类型": "paralysis",
    "睡眠属性类型": "sleep",
    "爆破属性类型": "blast",
}


def norm(value: Any) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    text = "".join(text.split())
    return text.replace("・", "·").replace("•", "·").replace("／", "/").replace("【", "[").replace("】", "]")


def _read(name: str, data_dir: Path) -> Any:
    return json.loads((data_dir / name).read_text(encoding="utf-8"))


def _base_artian_indexes(artian_doc: dict[str, Any]) -> dict[str, Any]:
    native = artian_doc.get("native") or {}
    bonus_by_norm: dict[str, int] = {}
    bonus_by_id: dict[int, str] = {}
    for row in native.get("bonuses") or []:
        bid = int(row["id"])
        bonus_by_id[bid] = str(row.get("name") or "")
        bonus_by_norm[norm(row.get("name"))] = bid
    perf_rows = list(native.get("performanceTypes") or [])
    skill_groups = list(native.get("skillGroups") or [])
    group_by_pair = {
        (str(r.get("seriesSkillName")), str(r.get("groupSkillName"))): r
        for r in skill_groups
    }
    group_by_ids = {
        (int(r.get("seriesSkillId")), int(r.get("groupSkillId"))): r
        for r in skill_groups
    }
    group_by_type = {int(r.get("artianSkillType")): r for r in skill_groups}
    return {
        "bonus_by_norm": bonus_by_norm,
        "bonus_by_id": bonus_by_id,
        "performance_rows": perf_rows,
        "skill_groups": skill_groups,
        "group_by_pair": group_by_pair,
        "group_by_ids": group_by_ids,
        "group_by_type": group_by_type,
    }


def load_indexes(data_dir: Path | None = None) -> dict[str, Any]:
    data_dir = Path(data_dir) if data_dir else DATA_DIR
    skills_doc = _read("skills.json", data_dir)
    weapons_doc = _read("weapons.json", data_dir)
    armor_doc = _read("armor.json", data_dir)
    deco_doc = _read("decorations.json", data_dir)
    charms_doc = _read("charms.json", data_dir)
    artian_doc = _read("artian_mechanical_bases.json", data_dir)

    skill_entries = skills_doc.get("skills") or {}
    skills_by_native: dict[int, list[tuple[str, dict]]] = {}
    skill_name_to_native: dict[str, int] = {}
    for canonical, record in skill_entries.items():
        nid = record.get("nativeId")
        if isinstance(nid, int):
            skills_by_native.setdefault(nid, []).append((canonical, record))
            skill_name_to_native[canonical] = nid
    for alias_entry in skill_entries.values():
        if not isinstance(alias_entry, dict) or not isinstance(alias_entry.get("nativeId"), int):
            continue
        for alt in alias_entry.get("aliases") or []:
            skill_name_to_native.setdefault(str(alt), alias_entry["nativeId"])
    skill_by_native: dict[int, dict[str, Any]] = {}
    for nid, rows in skills_by_native.items():
        # Parent/series entries (no parentSeries) are the canonical names for a
        # native ID; level-specific aliases share the same native ID.
        rows_sorted = sorted(rows, key=lambda pair: (1 if pair[1].get("parentSeries") else 0, pair[0]))
        canonical, record = rows_sorted[0]
        skill_by_native[nid] = {"name": canonical, "record": record}

    weapons = weapons_doc.get("weapons") or []
    weapon_by_type_raw: dict[tuple[int, int], dict] = {}
    weapon_by_native: dict[tuple[int, int], dict] = {}
    weapon_by_name_type: dict[tuple[str, int], dict] = {}
    weapon_types = weapons_doc.get("weaponTypes") or {}
    key_to_type_id = {str(k): int(v) for k, v in (artian_doc.get("weaponTypeIds") or {}).items()}
    for w in weapons:
        wtype = w.get("weaponTypeKey")
        tid = key_to_type_id.get(str(wtype))
        if tid is None:
            continue
        weapon_by_type_raw[(tid, int(w.get("id")))] = w
        if isinstance(w.get("nativeId"), int):
            weapon_by_native[(tid, int(w["nativeId"]))] = w
        weapon_by_name_type[(norm(w.get("name")), tid)] = w

    armors = armor_doc.get("armor") or []
    armor_by_id = {a.get("id"): a for a in armors if isinstance(a, dict)}
    armor_native_keys = {
        (int(a["nativeSeriesId"]), int(a["nativePartId"]))
        for a in armors
        if isinstance(a, dict) and isinstance(a.get("nativeSeriesId"), int) and isinstance(a.get("nativePartId"), int)
    }
    armor_by_name: dict[tuple[str, str], list[dict]] = {}
    for a in armors:
        if isinstance(a, dict):
            armor_by_name.setdefault((norm(a.get("name")), str(a.get("part"))), []).append(a)

    decorations = deco_doc.get("decorations") or []
    deco_by_name = {norm(d.get("name")): d for d in decorations if isinstance(d, dict)}
    deco_by_id = {int(d.get("id")): d for d in decorations if isinstance(d, dict) and isinstance(d.get("id"), int)}

    charms = charms_doc.get("charms") or []
    charm_by_id = {c.get("id"): c for c in charms if isinstance(c, dict)}
    charm_by_name = {norm(c.get("name")): c for c in charms if isinstance(c, dict)}
    charm_by_native = {
        (int(c["nativeTypeId"]), int(c["nativeLevel"])): c
        for c in charms
        if isinstance(c, dict) and isinstance(c.get("nativeTypeId"), int) and isinstance(c.get("nativeLevel"), int)
    }

    return {
        "data_dir": data_dir,
        "skills_doc": skills_doc,
        "skills": skill_entries,
        "skill_by_native": skill_by_native,
        "skills_by_native": skills_by_native,
        "skill_name_to_native": skill_name_to_native,
        "weapons_doc": weapons_doc,
        "weapon_by_type_raw": weapon_by_type_raw,
        "weapon_by_native": weapon_by_native,
        "weapon_by_name_type": weapon_by_name_type,
        "weapon_types": weapon_types,
        "key_to_type_id": key_to_type_id,
        "armor_by_id": armor_by_id,
        "armor_by_name": armor_by_name,
        "armor_native_keys": armor_native_keys,
        "deco_by_name": deco_by_name,
        "deco_by_id": deco_by_id,
        "charm_by_id": charm_by_id,
        "charm_by_name": charm_by_name,
        "charm_by_native": charm_by_native,
        "artian_doc": artian_doc,
        "artian": _base_artian_indexes(artian_doc),
    }


def _weapon_record(payload_weapon: dict[str, Any], idx: dict[str, Any]) -> dict[str, Any] | None:
    tid = payload_weapon.get("weaponTypeId")
    raw_id = payload_weapon.get("id")
    if isinstance(tid, int) and isinstance(raw_id, int):
        record = idx["weapon_by_type_raw"].get((tid, raw_id))
        if record:
            return record
    native_id = payload_weapon.get("nativeId")
    if isinstance(tid, int) and isinstance(native_id, int):
        record = idx["weapon_by_native"].get((tid, native_id))
        if record:
            return record
    if isinstance(tid, int) and isinstance(payload_weapon.get("name"), str):
        record = idx["weapon_by_name_type"].get((norm(payload_weapon["name"]), tid))
        if record:
            return record
    return None


def enrich_weapon(payload_weapon: dict[str, Any], idx: dict[str, Any]) -> None:
    record = _weapon_record(payload_weapon, idx)
    if not record:
        return
    payload_weapon.setdefault("nativeId", int(record["nativeId"]))
    payload_weapon.setdefault("nativeRawId", int(record.get("nativeRawId", record.get("id"))))
    payload_weapon.setdefault("weaponTypeId", int(record.get("nativeWeaponTypeId",
                                                              idx["key_to_type_id"].get(record.get("weaponTypeKey")))))
    artian = payload_weapon.get("artian")
    if isinstance(artian, dict):
        enrich_artian(artian, idx)


def enrich_artian(artian: dict[str, Any], idx: dict[str, Any]) -> None:
    art = idx["artian"]
    # --- performance type ---
    pt = artian.get("performanceType")
    if not isinstance(pt, int):
        perf = str(artian.get("performance") or "")
        parts = [p.strip() for p in perf.replace("・", "·").split("·") if p.strip()]
        base_name = parts[0] if parts else ""
        focus_text = " ".join(parts[1:]) if len(parts) > 1 else str(artian.get("focus") or "")
        want_bonus = 3 if ("属性激化" in focus_text or str(artian.get("focus")) in ("attribute", "elemental")) else 0
        gogma = bool(artian.get("gogma", True))
        rows = [
            r for r in art["performance_rows"]
            if str(r.get("name")) == base_name and int(r.get("bonusId") or 0) == want_bonus
            and ((19 <= int(r.get("id", -1)) <= 37) if gogma else (0 <= int(r.get("id", -1)) <= 18))
        ]
        if len(rows) == 1:
            artian["performanceType"] = int(rows[0]["performanceType"])
            artian.setdefault("performanceRowId", int(rows[0]["id"]))
    # Element key is only a semantic helper for the Mod's different-element
    # sub-weapon rule; localization never relies on it.
    base_name = str(artian.get("performance") or "").split("·")[0].strip()
    elem_key = ELEMENT_KEY_BY_NAME.get(base_name)
    if elem_key:
        artian["elementKey"] = elem_key
    # --- production / reinforcement ---
    production = artian.get("production")
    if isinstance(production, list) and not isinstance(artian.get("productionIds"), list):
        ids = [art["bonus_by_norm"].get(norm(n)) for n in production]
        if all(isinstance(i, int) for i in ids):
            artian["productionIds"] = ids
    reinforcement = artian.get("reinforcement")
    if isinstance(reinforcement, list) and not isinstance(artian.get("reinforcementIds"), list):
        ids = [art["bonus_by_norm"].get(norm(n)) if n else 0 for n in reinforcement]
        if all(isinstance(i, int) for i in ids):
            artian["reinforcementIds"] = ids
    # --- skill pair ---
    row = None
    group_name = artian.get("groupSkill")
    series_name = artian.get("seriesSkill")
    if isinstance(group_name, str) and isinstance(series_name, str):
        row = art["group_by_pair"].get((group_name, series_name))
    if row is None:
        gid = artian.get("groupSkillId")
        sid = artian.get("seriesSkillId")
        if isinstance(gid, int) and isinstance(sid, int):
            row = art["group_by_ids"].get((gid, sid))
    if row is None and isinstance(artian.get("artianSkillType"), int):
        row = art["group_by_type"].get(artian["artianSkillType"])
    if row:
        # JSON groupSkill = groupBonus = dump seriesSkill*;
        # JSON seriesSkill = setBonus = dump groupSkill*.
        artian["groupSkillId"] = int(row["seriesSkillId"])
        artian["seriesSkillId"] = int(row["groupSkillId"])
        artian["artianSkillType"] = int(row["artianSkillType"])
        artian.setdefault("groupSkill", row.get("seriesSkillName"))
        artian.setdefault("seriesSkill", row.get("groupSkillName"))


def enrich_armor(payload_armor: list[dict[str, Any]], idx: dict[str, Any]) -> None:
    for piece in payload_armor:
        if not isinstance(piece, dict):
            continue
        record = idx["armor_by_id"].get(piece.get("id"))
        if not record:
            rows = idx["armor_by_name"].get((norm(piece.get("name")), str(piece.get("part"))), [])
            record = rows[0] if len(rows) == 1 else None
        if record:
            piece.setdefault("nativeSeriesId", int(record["nativeSeriesId"]))
            piece.setdefault("nativePartId", int(record["nativePartId"]))
            piece.setdefault("nativeGenders", list(record.get("nativeGenders") or []))


def _charm_skill_pairs(charm: dict[str, Any]) -> list[tuple[str, int]]:
    result: list[tuple[str, int]] = []
    raw_names = charm.get("skillNames")
    if isinstance(raw_names, dict):
        for name, value in raw_names.items():
            try:
                level = int(value)
            except (TypeError, ValueError):
                continue
            if level > 0:
                result.append((str(name), level))
        return result
    raw_skills = charm.get("skills")
    if isinstance(raw_skills, list):
        for entry in raw_skills:
            if isinstance(entry, dict) and entry.get("name"):
                try:
                    level = int(entry.get("level") or 0)
                except (TypeError, ValueError):
                    level = 0
                if level > 0:
                    result.append((str(entry["name"]), level))
    elif isinstance(raw_skills, dict):
        for name, value in raw_skills.items():
            try:
                level = int(value)
            except (TypeError, ValueError):
                continue
            if level > 0:
                result.append((str(name), level))
    return result


def enrich_charm(charm: dict[str, Any], idx: dict[str, Any]) -> None:
    if not isinstance(charm, dict):
        return
    # Native skill refs take precedence over name-based skillNames.
    refs: list[dict[str, Any]] = []
    raw_refs = charm.get("skillRefs")
    if isinstance(raw_refs, list):
        for entry in raw_refs:
            if not isinstance(entry, dict):
                continue
            sid = entry.get("id", entry.get("nativeId"))
            try:
                level = int(entry.get("level") or 0)
            except (TypeError, ValueError):
                level = 0
            if isinstance(sid, int) and level > 0:
                canonical = idx["skill_by_native"].get(sid, {}).get("name") or entry.get("name")
                refs.append({"id": sid, "name": canonical, "level": level})
    if not refs:
        for name, level in _charm_skill_pairs(charm):
            sid = idx["skill_name_to_native"].get(name)
            if isinstance(sid, int):
                refs.append({"id": sid, "name": name, "level": level})
    if refs:
        charm["skillRefs"] = refs
        # Populate skillNames too for old Mods / validators, using the canonical
        # bundled display name when available.
        charm["skillNames"] = {entry["name"]: entry["level"] for entry in refs}
    if charm.get("random") or charm.get("isRandom"):
        return
    record = idx["charm_by_id"].get(charm.get("id"))
    if not record and charm.get("name"):
        record = idx["charm_by_name"].get(norm(charm["name"]))
    if record:
        charm.setdefault("nativeTypeId", int(record["nativeTypeId"]))
        charm.setdefault("nativeLevel", int(record["nativeLevel"]))


def enrich_decos(container: dict[str, Any], idx: dict[str, Any]) -> None:
    if not isinstance(container, dict):
        return
    decos = container.get("decos")
    if not isinstance(decos, list):
        return
    existing_ids = container.get("decoIds")
    ids: list[int | None] = []
    for index in range(3):
        prior = existing_ids[index] if isinstance(existing_ids, list) and index < len(existing_ids) else None
        if isinstance(prior, int):
            ids.append(prior)
            continue
        value = decos[index] if index < len(decos) else None
        if isinstance(value, str) and value.strip():
            record = idx["deco_by_name"].get(norm(value))
            ids.append(int(record["id"]) if record else None)
        elif isinstance(value, dict):
            did = value.get("nativeId", value.get("id"))
            ids.append(int(did) if isinstance(did, int) else None)
        else:
            ids.append(None)
    container["decoIds"] = ids


def enrich_loadout(payload: dict[str, Any], data_dir: Path | None = None) -> dict[str, Any]:
    idx = load_indexes(data_dir)
    weapon = payload.get("weapon")
    if isinstance(weapon, dict):
        enrich_weapon(weapon, idx)
        enrich_decos(weapon, idx)
    sub = payload.get("subWeapon")
    if isinstance(sub, dict):
        enrich_weapon(sub, idx)
        enrich_decos(sub, idx)
    armor = payload.get("armor")
    if isinstance(armor, list):
        enrich_armor(armor, idx)
        for piece in armor:
            enrich_decos(piece, idx)
    charm = payload.get("charm")
    if isinstance(charm, dict):
        enrich_charm(charm, idx)
        enrich_decos(charm, idx)
    assignments = payload.get("decoration_assignments")
    if isinstance(assignments, list):
        for entry in assignments:
            if not isinstance(entry, dict):
                continue
            deco = entry.get("decoration")
            if isinstance(deco, dict):
                record = None
                if isinstance(deco.get("nativeId"), int):
                    record = idx["deco_by_id"].get(deco["nativeId"])
                if record is None and isinstance(deco.get("name"), str):
                    record = idx["deco_by_name"].get(norm(deco["name"]))
                if record is not None:
                    deco.setdefault("nativeId", int(record["id"]))
                    deco.setdefault("id", int(record["id"]))
    payload["nativeIdSchema"] = SCHEMA
    return payload


def native_to_canonical_skill(native_id: int, data_dir: Path | None = None) -> str | None:
    idx = load_indexes(data_dir)
    entry = idx["skill_by_native"].get(int(native_id))
    return str(entry["name"]) if entry else None


def canonical_skill_to_native(name: str, data_dir: Path | None = None) -> int | None:
    idx = load_indexes(data_dir)
    return idx["skill_name_to_native"].get(name)