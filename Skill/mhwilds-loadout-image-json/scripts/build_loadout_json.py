#!/usr/bin/env python3
"""Build a WildsLoadoutsManager v4.7 (wilds-mod-loadout-1) JSON from a review file.

Usage:
  python build_loadout_json.py review.json output.json

The output follows the exact shape the mod reads:
- weapon: slotIndex 0, name, weaponTypeId (0-13), optional artian object, decos[3] (string/null)
- subWeapon (optional): slotIndex 7 default hunting horn (physical: 护锁刃笛·加拉哈德; elemental: 断崖金属风琴),
  with legal full-fill weapon decorations; omitted only when review sets subWeaponPolicy="none"
- armor: five pieces in head/body/arms/waist/legs order, slotIndex 1..5, part 0..4,
  decos[3] aligned to each slot Index
- charm: slotIndex 6, name, decos[3], skillNames map

Templates / inferred decoration plans are materialized directly (no REFramework
dump required).  meta.ready_to_import is true when the review file explicitly
confirms inferred fields and has no blocking missing fields or error warnings.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from native_ids import enrich_loadout
from display_i18n import (
    canonicalize_obj,
    detect_obj_language,
    is_english,
    normalize_lang,
    translate_obj,
    weapon_en,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PARTS = ["head", "body", "arms", "waist", "legs"]
PART_INDEX = {name: idx for idx, name in enumerate(PARTS)}

from loadout_defaults import (  # noqa: E402
    make_default_subweapon,
    subweapon_warning,
)


def load_json(name: str, default: Any = None) -> Any:
    path = DATA_DIR / name
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def strip_leading_ordinal(value: object) -> str:
    """Remove export ordering prefixes like '12 ', '07_', '03.' from a display name."""
    text = str(value or "").strip()
    if not text:
        return ""
    cleaned = re.sub(r"^\s*\d+\s*(?:(?:[_\-\s、:：·]+)|(?:\.(?!\d)))\s*", "", text)
    return cleaned.strip() or text


def resolve_loadout_name(review: dict, lang: str = "zh") -> str:
    raw = review.get("name") or review.get("loadoutName") or review.get("title")
    if raw:
        return strip_leading_ordinal(raw) or ("MHWilds Build" if is_english(lang) else "MHWilds配装")
    weapon = review.get("weapon") or {}
    weapon_name = str(weapon.get("name") or "").strip()
    if is_english(lang):
        en_name = weapon_en(
            weapon_name,
            weapon_type_key=weapon.get("weaponTypeKey"),
            weapon_type_id=weapon.get("weaponTypeId"),
            weapon_id=weapon.get("id"),
            native_raw_id=weapon.get("nativeRawId"),
        )
        return f"{en_name} Build" if en_name else "MHWilds Build"
    if weapon_name:
        return f"{weapon_name}配装"
    return "MHWilds配装"


def empty_deco_slots() -> list[str | None]:
    return [None, None, None]


def put_deco(container: dict[str, Any], index: Any, bead_name: Any) -> None:
    if not isinstance(bead_name, str) or not bead_name.strip():
        return
    try:
        slot_index = int(index)
    except (TypeError, ValueError):
        return
    if slot_index < 0 or slot_index > 2:
        return
    decos = container.setdefault("decos", empty_deco_slots())
    while len(decos) < 3:
        decos.append(None)
    decos[slot_index] = bead_name.strip()


def normalize_deco_name(item: dict[str, Any]) -> str | None:
    bead = item.get("decoration")
    if isinstance(bead, str):
        return bead.strip() or None
    if isinstance(bead, dict):
        name = bead.get("name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    return None


def resolve_weapon_type_id(weapon: dict[str, Any], type_ids: dict[str, int], weapons_by_name: dict[str, dict]) -> int | None:
    direct = weapon.get("weaponTypeId")
    if isinstance(direct, int):
        return direct
    key = weapon.get("weaponTypeKey")
    if key in type_ids:
        return type_ids[key]
    ref = weapons_by_name.get(str(weapon.get("name") or ""))
    if ref:
        ref_key = ref.get("weaponTypeKey")
        if ref_key in type_ids:
            return type_ids[ref_key]
    return None


def build_artian_payload(weapon: dict[str, Any]) -> dict[str, Any] | None:
    spec = weapon.get("artianSpec") or weapon.get("artian")
    if not isinstance(spec, dict):
        return None
    performance = spec.get("performance")
    production = spec.get("production") or spec.get("productionSlotNames")
    reinforcement = spec.get("reinforcement") or spec.get("reinforcementSlotNames")
    group_skill = spec.get("groupSkill")
    series_skill = spec.get("seriesSkill")
    if not (performance and isinstance(production, list) and isinstance(reinforcement, list) and group_skill and series_skill):
        return None
    payload = {
        "gogma": bool(spec.get("gogma", True)),
        "performance": performance,
        "production": list(production),
        "groupSkill": group_skill,
        "seriesSkill": series_skill,
        "reinforcement": list(reinforcement),
        "inferred": bool(spec.get("inferred", True)),
    }
    return payload


def build_weapon(review_weapon: dict[str, Any], type_ids: dict[str, int], weapons_by_name: dict[str, dict]) -> dict[str, Any]:
    weapon = dict(review_weapon or {})
    out: dict[str, Any] = {
        "slotIndex": 0,
        "name": weapon.get("name"),
        "weaponTypeId": resolve_weapon_type_id(weapon, type_ids, weapons_by_name),
        "slots": weapon.get("slots") or [],
        "decos": empty_deco_slots(),
    }
    if weapon.get("id") is not None:
        out["id"] = weapon.get("id")
    if weapon.get("rarity") is not None:
        out["rarity"] = weapon.get("rarity")
    artian = build_artian_payload(weapon)
    if artian:
        out["artian"] = artian
    return out


def build_armor(review_armor: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered: list[tuple[int, dict[str, Any]]] = []
    for piece in review_armor or []:
        if not isinstance(piece, dict):
            continue
        raw_part = piece.get("part")
        if isinstance(raw_part, int) and 0 <= raw_part <= 4:
            idx = raw_part
        else:
            idx = PART_INDEX.get(str(raw_part or "").strip().lower(), len(ordered))
        ordered.append((idx, piece))
    ordered.sort(key=lambda pair: pair[0])
    result: list[dict[str, Any]] = []
    for slot_idx, (part_idx, piece) in enumerate(ordered, start=1):
        part_idx = min(max(part_idx, 0), 4)
        item: dict[str, Any] = {
            "slotIndex": slot_idx,
            "name": piece.get("name"),
            "part": part_idx,
            "upgrade": piece.get("upgrade") or "max",
            "slots": piece.get("slots") or [],
            "decos": empty_deco_slots(),
        }
        if piece.get("id") is not None:
            item["id"] = piece.get("id")
        if piece.get("rarity") is not None:
            item["rarity"] = piece.get("rarity")
        result.append(item)
    return result


def build_charm(review_charm: dict[str, Any]) -> dict[str, Any]:
    charm = dict(review_charm or {})
    name = charm.get("name")
    skill_names: dict[str, int] = {}
    raw_skill_names = charm.get("skillNames")
    if isinstance(raw_skill_names, dict):
        for k, v in raw_skill_names.items():
            try:
                lv = int(v)
            except (TypeError, ValueError):
                continue
            if lv > 0:
                skill_names[str(k)] = lv
    elif isinstance(charm.get("skills"), list):
        for entry in charm.get("skills") or []:
            if not isinstance(entry, dict):
                continue
            sk_name = entry.get("name")
            try:
                lv = int(entry.get("level") or 0)
            except (TypeError, ValueError):
                lv = 0
            if sk_name and lv > 0:
                skill_names[str(sk_name)] = lv
    elif isinstance(charm.get("skills"), dict):
        for k, v in charm["skills"].items():
            try:
                lv = int(v)
            except (TypeError, ValueError):
                continue
            if lv > 0:
                skill_names[str(k)] = lv

    is_random = bool(charm.get("random") or charm.get("isRandom"))
    if is_random:
        # mod v4.7 随机护石格式：以 mod 既经验证的字段为准
        out: dict[str, Any] = {
            "slotIndex": 6,
            "name": name,
            "decos": empty_deco_slots(),
            "random": True,
            "custom": bool(charm.get("custom", True)),
            "skillNames": skill_names,
        }
        charm_rank = charm.get("charmRank") or charm.get("rarity") or 8
        try:
            charm_rank = int(charm_rank)
        except (TypeError, ValueError):
            charm_rank = 8
        out["charmRank"] = charm_rank
        out["rarity"] = int(charm.get("rarity") or charm_rank)
        try:
            out["charmTypeId"] = int(charm.get("charmTypeId") or 192)
        except (TypeError, ValueError):
            out["charmTypeId"] = 192
        slot_levels = charm.get("slotLevels")
        if not isinstance(slot_levels, list):
            slot_levels = [
                s.get("level") for s in (charm.get("slots") or [])
                if isinstance(s, dict) and isinstance(s.get("level"), int)
            ]
        if not slot_levels:
            slot_levels = [1, 1, 1]
        slot_levels = [int(x) for x in slot_levels if isinstance(x, int) or str(x).isdigit()]
        out["slotLevels"] = slot_levels
        slot_code = charm.get("slotCode")
        if not isinstance(slot_code, str) or not slot_code:
            slot_code = "".join(str(x) for x in slot_levels)
            if len(slot_levels) == 3:
                slot_code = "1111"  # mod v4.7 已验证的 3×1 级孔编码
        out["slotCode"] = slot_code
        if charm.get("id") is not None:
            out["id"] = charm.get("id")
        return out

    out = {
        "slotIndex": 6,
        "name": name,
        "decos": empty_deco_slots(),
        "random": False,
        "skillNames": skill_names,
    }
    if charm.get("rarity") is not None:
        out["charmRank"] = charm.get("rarity")
        out["rarity"] = charm.get("rarity")
    if charm.get("id") is not None:
        out["id"] = charm.get("id")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a WildsLoadoutsManager loadout JSON from a review file.")
    parser.add_argument("input", help="review JSON path")
    parser.add_argument("output", help="output loadout JSON path")
    parser.add_argument("--lang", choices=["auto", "zh", "en"], default="auto",
                        help="display language for names in the exported JSON (default: auto-detect from review)")
    args = parser.parse_args()
    input_path = Path(args.input)
    output_path = Path(args.output)
    raw_review = json.loads(input_path.read_text(encoding="utf-8"))
    display_lang = (
        detect_obj_language(raw_review) if args.lang == "auto" else normalize_lang(args.lang)
    )
    review = canonicalize_obj(raw_review)

    mechanical_doc = load_json("artian_mechanical_bases.json", {}) or {}
    type_ids = {k: int(v) for k, v in (mechanical_doc.get("weaponTypeIds") or {}).items()}
    weapons_doc = load_json("weapons.json", {}) or {}
    weapons_by_name = {
        str(w.get("name")): w for w in (weapons_doc.get("weapons") or []) if isinstance(w, dict) and w.get("name")
    }
    decorations_doc = load_json("decorations.json", {}) or {}
    deco_by_name = {
        str(d.get("name")): d for d in (decorations_doc.get("decorations") or [])
        if isinstance(d, dict) and d.get("name")
    }

    meta = review.get("meta", {}) or {}
    inferred = meta.get("inferred_fields", [])
    missing = meta.get("missing_fields", [])
    confirmed = bool(meta.get("user_confirmed_inference"))
    warnings = list(meta.get("warnings", []) or [])
    inferred = list(inferred) if isinstance(inferred, list) else []
    has_error = any(isinstance(w, dict) and w.get("severity") == "error" for w in warnings)
    ready = confirmed and not missing and not has_error

    weapon = build_weapon(review.get("weapon", {}) or {}, type_ids, weapons_by_name)
    sub_weapon = make_default_subweapon(review, weapon)
    raw_sub = review.get("subWeapon")
    explicit_sub = (
        isinstance(raw_sub, dict)
        and bool(raw_sub.get("name"))
        and not bool(sub_weapon and sub_weapon.get("auto"))
        and raw_sub.get("source") != "default_subweapon_template"
    )
    if sub_weapon is not None and not explicit_sub:
        if "defaultSubWeaponHorn" not in inferred:
            inferred.append("defaultSubWeaponHorn")
        if not any(any(k in str(w) for k in ("DEFAULT_SUBWEAPON_HORN_ADDED", "SUBWEAPON_COLLISION_REPLACED", "DEFAULT_SUBWEAPON_DIFFERENT_ELEMENT")) for w in warnings):
            warnings.append(subweapon_warning(sub_weapon))
    armor = build_armor(review.get("armor", []) or [])
    charm = build_charm(review.get("charm", {}) or {})

    # Materialize the first decoration plan into slot assignments aligned to
    # each piece's decos[slotIndex] array (string or null for an empty slot).
    assignments: list[dict[str, Any]] = []
    plan = next(
        (p for p in (review.get("decoration_assignments") or []) if isinstance(p, dict) and p.get("rank") == 1),
        None,
    )
    if plan is None:
        plans = [p for p in (review.get("decoration_assignments") or []) if isinstance(p, dict)]
        plan = plans[0] if plans else None

    for item in (plan or {}).get("assignments") or []:
        if not isinstance(item, dict):
            continue
        bead_name = normalize_deco_name(item)
        if not bead_name:
            continue
        ref = item.get("slotRef") or {}
        source = str(ref.get("source") or "").lower()
        if source == "subweapon":
            continue  # regenerated from the resolved subWeapon node below
        slot_index = ref.get("slotIndex")
        ref_deco = item.get("decoration") if isinstance(item.get("decoration"), dict) else {}
        db_deco = deco_by_name.get(bead_name) or {}
        assignments.append({
            "slotRef": ref,
            "decoration": {
                "id": ref_deco.get("id", db_deco.get("id")),
                "name": bead_name,
                "slotLevel": ref_deco.get("slotLevel", db_deco.get("slotLevel")),
                "skills": ref_deco.get("skills") or db_deco.get("skills") or [],
                "allowedOn": ref_deco.get("allowedOn", db_deco.get("allowedOn")),
                "source": "inferred",
                "verified": False,
            },
        })
        if source == "weapon":
            put_deco(weapon, slot_index, bead_name)
        elif source == "charm":
            put_deco(charm, slot_index, bead_name)
        elif source == "armor":
            raw_part = ref.get("part")
            if isinstance(raw_part, int):
                target_part = raw_part
            else:
                target_part = PART_INDEX.get(str(raw_part or "").strip().lower())
            if target_part is not None:
                for piece in armor:
                    if piece.get("part") == target_part:
                        put_deco(piece, slot_index, bead_name)
                        break

    if sub_weapon is not None:
        sub_slots = list(sub_weapon.get("slots") or [])
        sub_deco_list = list(sub_weapon.get("decos") or [])
        sub_weapon["decos"] = empty_deco_slots()
        for idx, bead_name in enumerate(sub_deco_list):
            if not isinstance(bead_name, str) or not bead_name.strip():
                continue
            bead_name = bead_name.strip()
            put_deco(sub_weapon, idx, bead_name)
            db_deco = deco_by_name.get(bead_name) or {}
            slot_level = sub_slots[idx] if idx < len(sub_slots) else db_deco.get("slotLevel")
            assignments.append({
                "slotRef": {
                    "source": "subWeapon", "part": None, "slotIndex": idx,
                    "level": slot_level, "slotType": "weapon",
                },
                "decoration": {
                    "id": db_deco.get("id"),
                    "name": bead_name,
                    "slotLevel": db_deco.get("slotLevel"),
                    "skills": db_deco.get("skills") or [],
                    "allowedOn": db_deco.get("allowedOn"),
                    "source": "inferred",
                    "verified": False,
                },
            })

    output: dict[str, Any] = {
        "format": "wilds-mod-loadout-1",
        "version": 4,
        "name": resolve_loadout_name(review, display_lang),
        "meta": {
            "input_level": meta.get("input_level", "L0"),
            "confidence": meta.get("confidence", "unknown"),
            "ready_to_import": ready,
            "direct_template": True,
            "requires_dump": False,
            "user_confirmed_inference": confirmed,
            "confirmation_note": meta.get("confirmation_note"),
            "confirmed_fields": meta.get("confirmed_fields", []),
            "inferred_fields": inferred,
            "missing_fields": missing,
            "warnings": warnings,
            **({"evaluatedBranches": meta["evaluatedBranches"]} if "evaluatedBranches" in meta else {}),
            **({"searchBranch": meta["searchBranch"]} if "searchBranch" in meta else {}),
        },
        "weapon": weapon,
        **({"subWeapon": sub_weapon} if sub_weapon is not None else {}),
        "armor": armor,
        "charm": charm,
    }
    if sub_weapon is not None:
        output["meta"]["subWeaponBranch"] = sub_weapon.get("branch")
        if "meta" in output and inferred != meta.get("inferred_fields", []):
            output["meta"]["inferred_fields"] = inferred
        if any(any(k in str(w) for k in ("DEFAULT_SUBWEAPON_HORN_ADDED", "SUBWEAPON_COLLISION_REPLACED", "DEFAULT_SUBWEAPON_DIFFERENT_ELEMENT")) for w in warnings):
            output["meta"]["warnings"] = warnings

    if assignments:
        output["decoration_assignments"] = assignments
    if review.get("analysis"):
        output["analysis"] = review["analysis"]
    if review.get("searchContext"):
        output["searchContext"] = review["searchContext"]

    enrich_loadout(output)
    if is_english(display_lang):
        output = translate_obj(output, "en")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {output_path}; ready_to_import={ready}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())