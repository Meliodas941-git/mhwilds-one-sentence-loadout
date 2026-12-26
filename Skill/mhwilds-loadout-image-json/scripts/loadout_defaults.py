#!/usr/bin/env python3
"""Shared defaults for endgame armor limit-break slots and default sub-weapon horn.

MH Wilds (TU4) lets Rarity 5/6 high-rank armor go through 限界突破 (limit break):
- R5: the first 3 decoration slots gain +1 level (capped at 3; a missing slot is added as Lv1).
- R6: the first 2 decoration slots gain +1 level (capped at 3; a missing slot is added as Lv1).
- R7/R8: no decoration-slot change.
If a slot is already Lv3 it stays Lv3, which is why the game says "已有Lv3时强化的槽位会变少".

Default sub-weapon for builds that do not specify one:
- physical / attack / affinity Artian builds: 护锁刃笛·加拉哈德 (id 46, [3,3,1])
- elemental / attribute Artian builds: 断崖金属风琴 (id 40, Ice 50, [3,2,1])
- if the main weapon is already that default horn, use the alt horn below.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

BRANCH_LABELS = {"physical": "物理", "elemental": "属性"}


def limit_break_slots(slots: list[int] | None, rarity: int | None) -> list[int]:
    """Return decoration slots after full limit-break enhancement.

    R5 upgrades first three slot positions, R6 first two; each position below Lv3 goes
    up by one, and a missing position is added as Lv1. Positions at Lv3 stay unchanged.
    """
    base = [int(s) for s in (slots or []) if int(s) > 0]
    try:
        rarity_int = int(rarity) if rarity is not None else 0
    except (TypeError, ValueError):
        rarity_int = 0
    upgrade_count = 3 if rarity_int == 5 else 2 if rarity_int == 6 else 0
    if upgrade_count <= 0:
        return list(base)
    out = base + [0] * max(0, upgrade_count - len(base))
    for idx in range(upgrade_count):
        if out[idx] < 3:
            out[idx] += 1
    return [s for s in out if s > 0]


def with_transcended_slots(piece: dict[str, Any]) -> dict[str, Any]:
    """Return a shallow copy of an armor piece with full limit-break slots applied."""
    copied = dict(piece)
    trans = piece.get("slotsTranscended")
    if not trans:
        trans = limit_break_slots(piece.get("slots") or [], piece.get("rarity"))
    copied["slots"] = list(trans)
    return copied


# Preferred full-fill decoration templates. Each list is ordered by slot position.
DEFAULT_SUBWEAPON_TEMPLATES: dict[str, dict[str, Any]] = {
    "physical": {
        "id": 46,
        "nativeId": 45,
        "name": "护锁刃笛·加拉哈德",
        "slots": [3, 3, 1],
        "decos": ["攻击珠Ⅲ【3】", "超心珠Ⅲ【3】", "攻击珠【1】"],
        "decoIds": [2, 8, 0],
        "note": "物理/攻击/会心激化默认副武器：自带吹笛名人Lv2；补攻击4+超会心3。",
    },
    "elemental": {
        "id": 40,
        "nativeId": 39,
        "name": "断崖金属风琴",
        "slots": [3, 2, 1],
        "decos": ["鼓笛·攻击珠【3】", "攻击珠Ⅱ【2】", "攻击珠【1】"],
        "decoIds": [233, 1, 0],
        "note": "属性激化默认副武器（冻峰龙冰笛最终强化，冰50）：补吹笛名人Lv2+攻击4。",
    },
    "physical_alt": {
        "id": 75,
        "nativeId": 74,
        "name": "锁刃笛·加拉哈德",
        "slots": [3, 2, 1],
        "decos": ["攻击珠Ⅲ【3】", "攻击珠Ⅱ【2】", "攻击珠【1】"],
        "decoIds": [2, 1, 0],
        "note": "主武器已是护锁刃笛时的物理备选：自带击晕2+吹笛2，补攻击6。",
    },
    "elemental_alt": {
        "id": 84,
        "nativeId": 83,
        "name": "雷笛雷电角",
        "slots": [3, 2, 1],
        "decos": ["鼓笛·击晕珠【3】", "攻击珠Ⅱ【2】", "攻击珠【1】"],
        "decoIds": [236, 1, 0],
        "note": "主武器已是断崖金属风琴时的属性备选：补吹笛2+击晕3+攻击3。",
    },
}

# Ordered fallbacks; never select a horn that has the same name/type as the main weapon.
DEFAULT_SUBWEAPON_CANDIDATES: dict[str, list[str]] = {
    "physical": ["physical", "physical_alt", "elemental_alt", "elemental"],
    "elemental": ["elemental", "elemental_alt", "physical_alt", "physical"],
}

# Weapon-only elemental attack decorations by weapon element/status type.
# Only names verified in data/decorations.json with allowedOn == "weapon" belong here.
ELEMENT_DECO_TABLE: dict[str, dict[int, str]] = {
    "fire": {3: "火炎珠Ⅲ【3】", 2: "火炎珠Ⅱ【2】", 1: "火炎珠【1】"},
    "water": {3: "流水珠Ⅲ【3】", 2: "流水珠Ⅱ【2】", 1: "流水珠【1】"},
    "thunder": {3: "雷光珠Ⅲ【3】", 2: "雷光珠Ⅱ【2】", 1: "雷光珠【1】"},
    "ice": {3: "冰结珠Ⅲ【3】", 2: "冰结珠Ⅱ【2】", 1: "冰结珠【1】"},
    "dragon": {3: "破龙珠Ⅲ【3】", 2: "破龙珠Ⅱ【2】", 1: "破龙珠【1】"},
    "poison": {3: "毒珠Ⅲ【3】", 2: "毒珠Ⅱ【2】", 1: "毒珠【1】"},
    "paralysis": {3: "麻痹珠Ⅲ【3】", 2: "麻痹珠Ⅱ【2】", 1: "麻痹珠【1】"},
    "sleep": {3: "睡眠珠Ⅲ【3】", 2: "睡眠珠Ⅱ【2】", 1: "睡眠珠【1】"},
    "blast": {3: "爆破珠Ⅲ【3】", 2: "爆破珠Ⅱ【2】", 1: "爆破珠【1】"},
}
ELEMENT_TEXT_MAP = {
    "火": "fire", "水": "water", "雷": "thunder", "冰": "ice", "龙": "dragon",
    "毒": "poison", "麻痹": "paralysis", "睡眠": "sleep", "爆破": "blast",
}
ELEMENT_NAMES = {
    "fire": "火属性", "water": "水属性", "thunder": "雷属性", "ice": "冰属性", "dragon": "龙属性",
    "poison": "毒属性", "paralysis": "麻痹属性", "sleep": "睡眠属性", "blast": "爆破属性",
}

# Fallback generic weapon decorations when a preferred bead is absent from the snapshot.
_GENERIC_WEAPON_DECOS = {
    3: ["攻击珠Ⅲ【3】", "超心珠Ⅲ【3】", "达人珠Ⅲ【3】"],
    2: ["攻击珠Ⅱ【2】", "超心珠Ⅱ【2】"],
    1: ["攻击珠【1】", "超心珠【1】"],
}


def _load_json(name: str) -> dict[str, Any]:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def _branch_from_text(value: Any) -> str | None:
    text = str(value or "").lower()
    if not text:
        return None
    if any(k in text for k in ("elemental", "attribute", "属性激化", "属性流", "属性弹", "属性瓶", "属性双刀", "属性配装")):
        return "elemental"
    if any(k in text for k in ("physical", "raw", "攻击激化", "会心激化", "物理", "通常弹", "贯通弹", "散弹")):
        return "physical"
    return None


def resolve_subweapon_branch(review: dict[str, Any], main_weapon: dict[str, Any] | None = None) -> str:
    """Infer physical/elemental branch for picking the default sub-weapon."""
    weapon = main_weapon if main_weapon is not None else (review.get("weapon") or {})
    meta = review.get("meta") or {}

    # 1) Explicit machine-readable branch fields.
    for candidate in (
        review.get("subWeaponBranch"),
        meta.get("subWeaponBranch"),
        meta.get("searchBranch"),
        review.get("searchBranch"),
        review.get("branch"),
        (weapon.get("artianSpec") or {}).get("branch"),
        (weapon.get("artian") or {}).get("branch"),
    ):
        branch = _branch_from_text(candidate)
        if branch:
            return branch

    # 2) Artian performance string: "…属性类型 · 属性激化类型" vs "… · 攻击/会心激化类型".
    artian = weapon.get("artian") or {}
    for candidate in (
        artian.get("performance"),
        (weapon.get("artianSpec") or {}).get("performance"),
    ):
        branch = _branch_from_text(candidate)
        if branch:
            return branch
    artian_spec = weapon.get("artianSpec") or {}
    focus = str(artian_spec.get("focus") or "").lower()
    if focus in ("attribute", "elemental"):
        return "elemental"
    if focus in ("attack", "affinity", "physical"):
        return "physical"

    # 3) Playstyle / ammo / element hints on the request/review.
    for candidate in (
        review.get("playstyle"),
        review.get("ammoType"),
        review.get("weaponStyle"),
        meta.get("playstyle"),
        meta.get("ammoType"),
        meta.get("query"),
        review.get("query"),
    ):
        branch = _branch_from_text(candidate)
        if branch:
            return branch

    # 4) An elemental build usually relies on 会心击【属性】 or 〇属性攻击强化.
    analysis = review.get("analysis") or {}
    totals = analysis.get("skillTotals") or {}
    if any(k in totals for k in ("会心击【属性】", "火属性攻击强化", "水属性攻击强化", "雷属性攻击强化", "冰属性攻击强化", "龙属性攻击强化")):
        if "会心击【属性】" in totals:
            return "elemental"

    # 5) Fallback: physical.
    return "physical"


def _normalize_slots(slots: Any) -> list[int]:
    out: list[int] = []
    for item in slots or []:
        if isinstance(item, (list, tuple)) and item:
            item = item[0]
        try:
            level = int(item)
        except (TypeError, ValueError):
            continue
        if level > 0:
            out.append(level)
    return out


def _norm_name(value: Any) -> str:
    return str(value or "").strip()


ELEMENT_NAME_TOKEN = {
    "fire": "火炎", "water": "流水", "thunder": "雷光", "ice": "冰结", "dragon": "破龙",
    "poison": "毒", "paralysis": "麻痹", "sleep": "睡眠", "blast": "爆破",
}
ARTIAN_ELEMENT_CYCLE = ["fire", "water", "thunder", "ice", "dragon"]


def _element_from_text(text: Any) -> str | None:
    value = str(text or "")
    if not value:
        return None
    for zh in ("麻痹", "睡眠", "爆破", "毒", "火", "水", "雷", "冰", "龙"):
        if zh in value:
            token = ELEMENT_TEXT_MAP.get(zh)
            if token:
                return token
    return None


def _weapon_performance(record: dict[str, Any] | None) -> Any:
    record = record or {}
    art = record.get("artian")
    if isinstance(art, dict) and art.get("performance"):
        return art.get("performance")
    spec = record.get("artianSpec")
    if isinstance(spec, dict) and spec.get("performance"):
        return spec.get("performance")
    return record.get("performance")


def _weapon_element(record: dict[str, Any] | None, performance: Any = None) -> str | None:
    """Return weapon element/status key, preferring explicit Artian performance text."""
    record = record or {}
    text = performance if performance is not None else _weapon_performance(record)
    if text:
        elem = _element_from_text(text)
        if elem:
            return elem
    for elem in record.get("element") or []:
        if isinstance(elem, dict):
            etype = str(elem.get("type") or "").strip().lower()
            if etype in ELEMENT_DECO_TABLE:
                return etype
            elem_text = _element_from_text(etype)
            if elem_text:
                return elem_text
        elif isinstance(elem, str) and elem.strip():
            elem_text = _element_from_text(elem) or elem.strip().lower()
            if elem_text in ELEMENT_DECO_TABLE:
                return elem_text
    return _element_from_text(record.get("name"))


def weapons_conflict(main_weapon: dict[str, Any] | None, sub_weapon: dict[str, Any] | None) -> bool:
    """True when main and sub are the same weapon.

    For Artian weapons the same base model armed with a DIFFERENT element is a
    different weapon (e.g. main 龙属性 永别破镜之钥 + sub 火属性 永别破镜之钥).
    Same name/id without two distinct known elements is always a conflict.
    """
    if not isinstance(main_weapon, dict) or not isinstance(sub_weapon, dict):
        return False
    main_name, sub_name = _norm_name(main_weapon.get("name")), _norm_name(sub_weapon.get("name"))
    same_name = bool(main_name and sub_name and main_name == sub_name)
    same_id = False
    main_id, sub_id = main_weapon.get("id"), sub_weapon.get("id")
    if main_id is not None and sub_id is not None and main_id == sub_id:
        main_type = main_weapon.get("weaponTypeKey") or main_weapon.get("weaponType")
        sub_type = sub_weapon.get("weaponTypeKey") or sub_weapon.get("weaponType")
        same_id = bool(main_type and sub_type and main_type == sub_type)
    if not (same_name or same_id):
        return False
    main_art = main_weapon.get("artian") if isinstance(main_weapon.get("artian"), dict) else main_weapon.get("artianSpec")
    sub_art = sub_weapon.get("artian") if isinstance(sub_weapon.get("artian"), dict) else sub_weapon.get("artianSpec")
    if isinstance(main_art, dict) and isinstance(sub_art, dict):
        main_elem = _weapon_element(main_weapon)
        sub_elem = _weapon_element(sub_weapon)
        if main_elem and sub_elem and main_elem != sub_elem:
            return False
    return True


def _elementize_bead(bead: Any, target_element: str | None, decos_by_name: dict[str, dict[str, Any]]) -> Any:
    """Swap a weapon jewel's element prefix/suffix to target element when the counterpart exists."""
    name = _norm_name(bead)
    if not name or not target_element:
        return bead
    info = decos_by_name.get(name)
    if not info or info.get("allowedOn") != "weapon":
        return bead
    target_token = ELEMENT_NAME_TOKEN.get(target_element)
    if not target_token:
        return bead
    if target_token in name:
        return bead
    for elem in ARTIAN_ELEMENT_CYCLE:
        token = ELEMENT_NAME_TOKEN.get(elem)
        if not token or token not in name:
            continue
        candidate = name.replace(token, target_token, 1)
        cand_info = decos_by_name.get(candidate)
        if cand_info and cand_info.get("allowedOn") == "weapon" and cand_info.get("slotLevel") == info.get("slotLevel"):
            return candidate
        break
    return bead


def _main_weapon_decos(review: dict[str, Any], main_weapon: dict[str, Any]) -> list[str | None]:
    """Recover main-weapon decos from review.weapon, built weapon, or rank-1 assignments."""
    lists = [
        main_weapon.get("decos") or [],
        (review.get("weapon") or {}).get("decos") or [],
    ]
    merged: list[str | None] = [None, None, None]
    for idx in range(3):
        for lst in lists:
            if idx < len(lst) and isinstance(lst[idx], str) and lst[idx].strip():
                merged[idx] = lst[idx].strip()
                break
    if any(merged):
        return merged
    plans = [p for p in (review.get("decoration_assignments") or []) if isinstance(p, dict)]
    plan = next((p for p in plans if p.get("rank") == 1), plans[0] if plans else None)
    slots: list[str | None] = [None, None, None]
    found = False
    for item in (plan or {}).get("assignments") or []:
        if not isinstance(item, dict):
            continue
        ref = item.get("slotRef") or {}
        if ref.get("source") != "weapon":
            continue
        try:
            idx = int(ref.get("slotIndex"))
        except (TypeError, ValueError):
            continue
        if not 0 <= idx <= 2:
            continue
        bead = item.get("decoration")
        if isinstance(bead, str):
            name = bead.strip()
        elif isinstance(bead, dict):
            name = str(bead.get("name") or "").strip()
        else:
            name = ""
        if name:
            slots[idx] = name
            found = True
    return slots if found else []


def _target_element_for_sub(review: dict[str, Any], main_element: str | None) -> str:
    explicit = review.get("subWeaponElement") or (review.get("meta") or {}).get("subWeaponElement")
    if explicit:
        raw = str(explicit).strip().lower()
        mapped = ELEMENT_TEXT_MAP.get(raw) or raw
        if mapped in ARTIAN_ELEMENT_CYCLE:
            return mapped
    if main_element in ARTIAN_ELEMENT_CYCLE:
        return ARTIAN_ELEMENT_CYCLE[(ARTIAN_ELEMENT_CYCLE.index(main_element) + 1) % len(ARTIAN_ELEMENT_CYCLE)]
    return "fire"


def _element_preferred_decos(slots: list[int], element: str | None) -> list[str | None]:
    if not element:
        return [None] * len(slots)
    table = ELEMENT_DECO_TABLE.get(element)
    if not table:
        return [None] * len(slots)
    out: list[str | None] = []
    for level in slots:
        bead = table.get(level)
        if bead is None:
            for cand_level in sorted(table, reverse=True):
                if cand_level <= level:
                    bead = table[cand_level]
                    break
        out.append(bead)
    return out


def _pick_decorations(
    slots: list[int],
    preferred: list[str | None],
    decos_by_name: dict[str, dict[str, Any]],
    provided: list[Any] | None = None,
) -> tuple[list[str | None], list[str | None]]:
    """Fill weapon slots with weapon-only decorations that fit each slot level.

    Returns (picks, rejected). `provided` entries are kept only when they are valid
    weapon decorations for that slot; armor decorations / over-level beads are rejected
    and replaced from `preferred` -> generic weapon beads.
    """
    picks: list[str | None] = [None] * len(slots)
    rejected: list[str | None] = []
    used: set[str] = set()

    def accepts(bead: Any, slot_level: int) -> tuple[str | None, str | None]:
        name = _norm_name(bead)
        if not name:
            return None, None
        info = decos_by_name.get(name)
        if not info:
            return name, "NOT_IN_DATABASE"
        if info.get("allowedOn") != "weapon":
            return name, "NOT_WEAPON_ONLY"
        try:
            bead_level = int(info.get("slotLevel") or 0)
        except (TypeError, ValueError):
            bead_level = 0
        if bead_level <= 0 or bead_level > slot_level:
            return name, "LEVEL_TOO_HIGH"
        return name, None

    provided = list(provided or [])
    for idx, slot_level in enumerate(slots):
        if idx < len(provided):
            name, why = accepts(provided[idx], slot_level)
            if name and why is None:
                picks[idx] = name
                used.add(name)
            elif name and why is not None:
                rejected.append(name)
    for idx, slot_level in enumerate(slots):
        if picks[idx] is not None:
            continue
        candidates: list[Any] = []
        if idx < len(preferred) and preferred[idx]:
            candidates.append(preferred[idx])
        candidates.extend(_GENERIC_WEAPON_DECOS.get(slot_level, []))
        for bead in candidates:
            name, why = accepts(bead, slot_level)
            if not name or why is not None or name in used:
                continue
            picks[idx] = name
            used.add(name)
            break
    return picks, rejected


def _lookup_weapon(
    weapons: list[dict[str, Any]],
    *,
    name: str | None = None,
    weapon_id: int | None = None,
    weapon_type_key: str | None = None,
) -> dict[str, Any] | None:
    # Weapon ids are only unique within a weapon type, so always prefer an exact name match;
    # never fall back to another weapon type that happens to share the same numeric id.
    if name:
        matches = [w for w in weapons if w.get("name") == name]
        if weapon_type_key:
            typed = [w for w in matches if w.get("weaponTypeKey") == weapon_type_key]
            if typed:
                matches = typed
        if matches:
            return matches[0]
        return None
    if weapon_id is not None:
        for weapon in weapons:
            if weapon.get("id") == weapon_id and weapon.get("weaponTypeKey") == (weapon_type_key or "hh"):
                return weapon
    return None


def _build_horn_from_template(
    key: str,
    branch: str,
    weapons: list[dict[str, Any]],
    type_ids: dict[str, int],
    decos_by_name: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    template = DEFAULT_SUBWEAPON_TEMPLATES[key]
    record = _lookup_weapon(weapons, name=template["name"], weapon_id=template.get("id"))
    if record is None:
        record = {"id": template["id"], "name": template["name"], "weaponType": "狩猎笛", "weaponTypeKey": "hh", "rarity": 8, "slots": template["slots"]}
    slots = _normalize_slots(record.get("slots") or template["slots"])
    decos, _ = _pick_decorations(slots, template["decos"], decos_by_name)
    return {
        "slotIndex": 7,
        "name": record.get("name") or template["name"],
        "weaponType": record.get("weaponType") or "狩猎笛",
        "weaponTypeId": type_ids.get(record.get("weaponTypeKey")) or 5,
        "slots": slots,
        "decos": decos,
        "id": record.get("id"),
        "nativeId": record.get("nativeId", template.get("nativeId")),
        "nativeRawId": record.get("nativeRawId", record.get("id")),
        "rarity": record.get("rarity"),
        "decoIds": list(template.get("decoIds") or []) + [None] * (3 - len(template.get("decoIds") or [])),
        "source": "default_subweapon_template",
        "branch": branch,
        "note": template["note"],
        "auto": True,
        "selection": "default_horn",
    }


def _pick_default_horn(
    main_weapon: dict[str, Any],
    branch: str,
    weapons: list[dict[str, Any]],
    type_ids: dict[str, int],
    decos_by_name: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    for key in DEFAULT_SUBWEAPON_CANDIDATES.get(branch, DEFAULT_SUBWEAPON_CANDIDATES["physical"]):
        candidate = _build_horn_from_template(key, branch, weapons, type_ids, decos_by_name)
        if not weapons_conflict(main_weapon, candidate):
            return candidate
    # Extremely defensive fallback: use any other horn-shaped record not conflicting with main.
    for record in weapons:
        if record.get("weaponTypeKey") == "hh" and not weapons_conflict(main_weapon, record):
            slots = _normalize_slots(record.get("slots"))
            decos, _ = _pick_decorations(slots, [], decos_by_name)
            return {
                "slotIndex": 7, "name": record.get("name"), "weaponType": record.get("weaponType") or "狩猎笛",
                "weaponTypeId": type_ids.get("hh") or 5, "slots": slots, "decos": decos,
                "id": record.get("id"), "nativeId": record.get("nativeId"), "rarity": record.get("rarity"),
                "decoIds": [decos_by_name.get(n, {}).get("id") if n else None for n in decos[:3]],
                "source": "default_subweapon_template", "branch": branch,
                "note": "备用副武器狩猎笛（避免与主武器同名）。", "auto": True, "selection": "default_horn",
            }
    return _build_horn_from_template(DEFAULT_SUBWEAPON_CANDIDATES.get(branch, ["physical"])[0], branch, weapons, type_ids, decos_by_name)


def _pick_artian_different_element(
    review: dict[str, Any],
    main_weapon: dict[str, Any],
    target_element: str,
    decos_by_name: dict[str, dict[str, Any]],
    weapons: list[dict[str, Any]],
    type_ids: dict[str, int],
) -> dict[str, Any] | None:
    """Clone main Artian weapon with a different element and re-element its weapon jewels."""
    art = main_weapon.get("artian")
    if not isinstance(art, dict) or not art.get("performance"):
        return None
    slots = _normalize_slots(main_weapon.get("slots"))
    if not slots:
        return None
    perf = str(art.get("performance") or "")
    zh = next((k for k, v in ELEMENT_TEXT_MAP.items() if v == target_element), "火")
    parts = perf.split("·", 1)
    head = parts[0].strip()
    if "属性" in head:
        first = re.sub(r"[火水雷冰龙]属性(?:类型)?", f"{zh}属性类型", head)
        if "属性" not in first:
            first = f"{zh}属性类型"
    else:
        first = f"{zh}属性类型"
    tail = parts[1].strip() if len(parts) > 1 and parts[1].strip() else "属性激化类型"
    new_perf = f"{first} · {tail}"
    sub_art = copy.deepcopy(art)
    sub_art["performance"] = new_perf
    sub_art["inferred"] = True

    main_decos = _main_weapon_decos(review, main_weapon)
    preferred = _element_preferred_decos(slots, target_element)
    mirrored = [_elementize_bead(x, target_element, decos_by_name) for x in main_decos[: len(slots)]]
    if len(mirrored) < len(slots):
        mirrored.extend(preferred[len(mirrored):])
    provided = [x for x in mirrored if isinstance(x, str) and x.strip()]
    decos, rejected = _pick_decorations(slots, preferred, decos_by_name, provided)

    ref = _lookup_weapon(weapons, name=main_weapon.get("name"), weapon_type_key=main_weapon.get("weaponTypeKey"))
    weapon_type = main_weapon.get("weaponType") or (ref or {}).get("weaponType")
    type_key = main_weapon.get("weaponTypeKey") or (ref or {}).get("weaponTypeKey")
    type_id = main_weapon.get("weaponTypeId") or type_ids.get(type_key) or (type_ids.get("hh") if weapon_type == "狩猎笛" else None)
    out: dict[str, Any] = {
        "slotIndex": 7,
        "name": main_weapon.get("name") or (ref or {}).get("name"),
        "weaponType": weapon_type,
        "weaponTypeId": type_id,
        "slots": slots,
        "decos": decos,
        "id": main_weapon.get("id") if main_weapon.get("id") is not None else (ref or {}).get("id"),
        "rarity": main_weapon.get("rarity") or (ref or {}).get("rarity"),
        "artian": sub_art,
        "source": "default_subweapon_template",
        "branch": "elemental",
        "element": target_element,
        "note": (
            f"与主武器同基底机械武器、不同属性（{ELEMENT_NAMES.get(target_element, target_element)}）的副武器："
            f"镜像主武器孔位/珠子并把属性珠替换为对应属性珠 {' / '.join([d for d in decos if d])}。"
        ),
        "auto": True,
        "selection": "different_element_same_type",
        "sameBaseDifferentElement": True,
    }
    if rejected:
        out["rejectedDecos"] = rejected
    return out


def _pick_different_element_same_type(
    main_weapon: dict[str, Any],
    weapons: list[dict[str, Any]],
    type_ids: dict[str, int],
    decos_by_name: dict[str, dict[str, Any]],
    target_element: str | None = None,
) -> dict[str, Any] | None:
    """Fallback for non-Artian mains: R8 same-type weapon with another element."""
    main_record = _lookup_weapon(weapons, name=main_weapon.get("name"))
    type_key = main_weapon.get("weaponTypeKey") or main_weapon.get("weaponType") or (main_record or {}).get("weaponTypeKey")
    main_element = _weapon_element(main_weapon) or _weapon_element(main_record)
    if not type_key and main_record:
        type_key = main_record.get("weaponTypeKey")
    if not type_key:
        return None
    preferred: list[tuple[int, int, dict[str, Any], str]] = []
    fallback: list[tuple[int, int, dict[str, Any], str]] = []
    for record in weapons:
        if record.get("weaponTypeKey") != type_key:
            continue
        if weapons_conflict(main_weapon, record):
            continue
        if int(record.get("rarity") or 0) != 8:
            continue
        elem = _weapon_element(record)
        if not elem or elem == main_element:
            continue
        slots = _normalize_slots(record.get("slots"))
        if not slots:
            continue
        score = len(slots) * 10 + sum(slots) + int(record.get("attack") or 0) // 100
        item = (score, int(record.get("attack") or 0), record, elem)
        (preferred if target_element and elem == target_element else fallback).append(item)
    candidates = preferred or fallback
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    _, _, record, elem = candidates[0]
    slots = _normalize_slots(record.get("slots"))
    preferred_decos = _element_preferred_decos(slots, elem)
    decos, rejected = _pick_decorations(slots, preferred_decos, decos_by_name)
    out: dict[str, Any] = {
        "slotIndex": 7,
        "name": record.get("name"),
        "weaponType": record.get("weaponType") or main_weapon.get("weaponType"),
        "weaponTypeId": type_ids.get(record.get("weaponTypeKey")) or main_weapon.get("weaponTypeId"),
        "slots": slots,
        "decos": decos,
        "id": record.get("id"),
        "nativeId": record.get("nativeId", template.get("nativeId")),
        "nativeRawId": record.get("nativeRawId", record.get("id")),
        "rarity": record.get("rarity"),
        "decoIds": list(template.get("decoIds") or []) + [None] * (3 - len(template.get("decoIds") or [])),
        "source": "default_subweapon_template",
        "branch": "elemental",
        "element": elem,
        "note": f"与主武器同类型但不同属性的副武器（{ELEMENT_NAMES.get(elem, elem)}）：按该武器属性补合法武器珠 {' / '.join([d for d in decos if d])}。",
        "auto": True,
        "selection": "different_element_same_type",
    }
    if rejected:
        out["rejectedDecos"] = rejected
    return out


def make_default_subweapon(
    review: dict[str, Any],
    main_weapon: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Build the sub-weapon payload from a review/request.

    Rules (test.14):
    - no explicit sub: physical -> default horn; elemental -> default ice horn;
      main weapon collision cascades to another horn.
    - `subWeaponPreference: "different_element"`: for Artian mains clone the same base
      model with another element (default next element in 火→水→雷→冰→龙→火, override
      with `subWeaponElement`), mirror main weapon jewels and swap element jewels to
      that element; for non-Artian mains pick an R8 same-type different-element weapon.
    - explicit sub colliding with the exact same main weapon (same element) is replaced
      by the branch default horn; same-name Artian with a DIFFERENT element is allowed.
    - all weapon/subWeapon jewels are validated against allowedOn=weapon and slot level;
      armor-only or over-level beads are rejected and replaced with valid weapon beads.
    Returns None when `subWeaponPolicy: "none"` / `subWeapon: false` or missing weapon data.
    """
    policy = str(review.get("subWeaponPolicy") or (review.get("meta") or {}).get("subWeaponPolicy") or "").lower()
    if review.get("subWeapon") is False or policy in ("none", "off", "disabled", "false", "0"):
        return None
    weapon = main_weapon if main_weapon is not None else (review.get("weapon") or {})
    raw = review.get("subWeapon")
    if not weapon and not raw:
        return None

    weapons_doc = _load_json("weapons.json")
    weapons = weapons_doc.get("weapons") or []
    type_ids = _load_json("artian_mechanical_bases.json").get("weaponTypeIds") or {"hh": 5}
    decos_doc = _load_json("decorations.json")
    decos_by_name = {d.get("name"): d for d in (decos_doc.get("decorations") or []) if d.get("name")}
    branch = resolve_subweapon_branch(review, weapon)
    meta = review.get("meta") or {}
    preference = str(
        review.get("subWeaponPreference") or meta.get("subWeaponPreference") or review.get("subWeaponMode") or meta.get("subWeaponMode") or ""
    ).strip().lower()
    wants_different_element = preference in (
        "different_element", "different-element", "different_element_same_type", "same_type", "same-type",
    )

    # 1) Explicit sub-weapon: honor it unless it collides with main; repair its decorations.
    if isinstance(raw, dict) and raw.get("name"):
        from_template_node = raw.get("source") == "default_subweapon_template"
        auto_from_review = bool(from_template_node or raw.get("auto"))
        raw_art = raw.get("artian") if isinstance(raw.get("artian"), dict) else None
        raw_perf = raw_art.get("performance") if raw_art else raw.get("performance")
        record = _lookup_weapon(
            weapons, name=raw.get("name"),
            weapon_id=raw.get("id") if raw.get("id") is not None else None,
            weapon_type_key=raw.get("weaponTypeKey"),
        )

        sub_identity = dict(record) if record is not None else dict(raw)
        if raw_art:
            sub_identity["artian"] = raw_art
        elif raw_perf:
            sub_identity["performance"] = raw_perf
        # Collision guard: same exact weapon (same element too) is never allowed.
        if record is not None and weapons_conflict(weapon, sub_identity):
            replacement = _pick_default_horn(weapon, branch, weapons, type_ids, decos_by_name)
            replacement["replacedDuplicate"] = raw.get("name")
            replacement["note"] = (
                f"副武器「{raw.get('name')}」与主武器相同，已改用默认笛子「{replacement['name']}」避免主副武器重复；"
                + str(replacement.get("note") or "")
            )
            return replacement

        if record is None:
            slots = _normalize_slots(raw.get("slots") or [])
            elem = _element_from_text(raw_perf) or _element_from_text(raw.get("element"))
            raw_decos = list(raw.get("decos") or [])
            if elem:
                raw_decos = [_elementize_bead(x, elem, decos_by_name) for x in raw_decos]
                preferred = _element_preferred_decos(slots, elem)
            else:
                preferred = []
            decos, rejected = (
                _pick_decorations(slots, preferred, decos_by_name, raw_decos) if slots else (raw_decos, [])
            )
            out = {
                "slotIndex": 7,
                "name": raw.get("name"),
                "weaponType": raw.get("weaponType") or "狩猎笛",
                "weaponTypeId": raw.get("weaponTypeId") or 5,
                "slots": slots,
                "decos": decos,
                "id": raw.get("id"),
                "rarity": raw.get("rarity"),
                "source": "default_subweapon_template",
                "branch": "explicit",
                "note": "显式指定副武器；未在本地武器库匹配到，保留显式字段。",
                "auto": auto_from_review,
                "selection": "default_horn" if auto_from_review else "explicit",
                **({"artian": copy.deepcopy(raw_art)} if raw_art else {}),
                **({"element": elem} if elem else {}),
                **({"rejectedDecos": rejected} if rejected else {}),
            }
            return out
        slots = _normalize_slots(raw.get("slots") or record.get("slots") or [])
        is_horn = record.get("weaponTypeKey") == "hh"
        raw_decos = list(raw.get("decos") or [])
        same_base = _norm_name(raw.get("name")) == _norm_name(weapon.get("name"))
        sub_elem = None if is_horn else (_weapon_element(record, raw_perf) or _weapon_element(record))
        if is_horn:
            preferred = DEFAULT_SUBWEAPON_TEMPLATES.get(branch, DEFAULT_SUBWEAPON_TEMPLATES["physical"]).get("decos", [])
            provided = raw_decos
        elif sub_elem:
            raw_decos = [_elementize_bead(x, sub_elem, decos_by_name) for x in raw_decos]
            preferred = _element_preferred_decos(slots, sub_elem)
            provided = raw_decos
            main_decos = _main_weapon_decos(review, weapon) if same_base else []
            if main_decos:
                mirrored = [_elementize_bead(x, sub_elem, decos_by_name) for x in main_decos[: len(slots)]]
                preferred = mirrored + preferred[len(mirrored):]
                if not raw_decos:
                    provided = [x for x in mirrored if isinstance(x, str) and x.strip()]
        else:
            preferred = []
            provided = raw_decos
        decos, rejected = _pick_decorations(slots, preferred, decos_by_name, provided)
        same_base_diff_element = bool(
            not is_horn and same_base and sub_elem and sub_elem != _weapon_element(weapon)
        )
        out = {
            "slotIndex": 7,
            "name": record.get("name") or raw.get("name"),
            "weaponType": record.get("weaponType") or raw.get("weaponType") or "狩猎笛",
            "weaponTypeId": type_ids.get(record.get("weaponTypeKey")) or raw.get("weaponTypeId") or 5,
            "slots": slots,
            "decos": decos,
            "id": record.get("id") if record.get("id") is not None else raw.get("id"),
            "rarity": record.get("rarity") or raw.get("rarity"),
            "source": "default_subweapon_template",
            "branch": branch,
            "note": raw.get("note") if from_template_node and raw.get("note") else (
                "显式指定副武器；珠子已校验为武器专用珠并按该武器属性/孔位补齐。" if not is_horn else
                "显式指定副武器狩猎笛；珠子已校验为笛子可用武器珠并按孔位补齐。"
            ),
            "auto": auto_from_review,
            "selection": raw.get("selection") if auto_from_review and raw.get("selection") else ("default_horn" if auto_from_review else "explicit"),
            **({"replacedDuplicate": raw.get("replacedDuplicate")} if auto_from_review and raw.get("replacedDuplicate") else {}),
            **({"element": sub_elem} if sub_elem else {}),
            **({"artian": copy.deepcopy(raw_art)} if raw_art else {}),
            **({"sameBaseDifferentElement": True} if same_base_diff_element else {}),
            **({"rejectedDecos": rejected} if rejected else {}),
        }
        return out

    # 2) No explicit sub-weapon.
    if wants_different_element:
        main_elem = _weapon_element(weapon)
        target_elem = _target_element_for_sub(review, main_elem)
        art_diff = _pick_artian_different_element(review, weapon, target_elem, decos_by_name, weapons, type_ids)
        if art_diff is not None:
            return art_diff
        diff = _pick_different_element_same_type(weapon, weapons, type_ids, decos_by_name, target_elem)
        if diff is not None:
            return diff
    # Default horn, cascading to another horn when the main weapon collides.
    return _pick_default_horn(weapon, branch, weapons, type_ids, decos_by_name)


def subweapon_warning(sub_weapon: dict[str, Any]) -> str:
    branch_label = BRANCH_LABELS.get(str(sub_weapon.get("branch")), "物理" if sub_weapon.get("branch") != "elemental" else "属性")
    decos = [d for d in (sub_weapon.get("decos") or []) if d]
    if sub_weapon.get("replacedDuplicate"):
        return (
            f"SUBWEAPON_COLLISION_REPLACED: 副武器「{sub_weapon.get('replacedDuplicate')}」与主武器相同，"
            f"已自动改用默认笛子「{sub_weapon.get('name')}」并补合法武器珠 {' / '.join(decos)}；"
            "主副武器不会写入同一把武器。"
        )
    if sub_weapon.get("selection") == "different_element_same_type":
        if sub_weapon.get("sameBaseDifferentElement"):
            perf = (sub_weapon.get("artian") or {}).get("performance") or ""
            return (
                f"DEFAULT_SUBWEAPON_DIFFERENT_ELEMENT: 未指定副武器，按偏好把主武器同基底机械武器改为不同属性的副武器"
                f"「{sub_weapon.get('name')}」（{ELEMENT_NAMES.get(sub_weapon.get('element'), sub_weapon.get('element'))}，{perf}），"
                f"已镜像主武器孔位/珠子并把属性珠替换为对应属性珠 {' / '.join(decos)}；"
                "这是模板建议，可在游戏内自行更换；可用 subWeaponElement 指定副武器属性。"
            )
        return (
            f"DEFAULT_SUBWEAPON_DIFFERENT_ELEMENT: 未指定副武器，按偏好选用与主武器同类型但不同属性的"
            f"「{sub_weapon.get('name')}」并补该武器属性珠 {' / '.join(decos)}；这是模板建议，可在游戏内自行更换。"
        )
    return (
        f"DEFAULT_SUBWEAPON_HORN_ADDED: 未指定副武器，按{branch_label}配装默认补充副武器"
        f"「{sub_weapon.get('name')}」并补合法珠子 {' / '.join(decos)}；"
        "这是模板建议，可在游戏内自行更换；传 subWeaponPolicy=\"none\" 可关闭。"
    )
