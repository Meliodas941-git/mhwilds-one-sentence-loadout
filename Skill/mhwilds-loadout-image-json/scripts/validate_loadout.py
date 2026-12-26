#!/usr/bin/env python3
"""Validate WildsLoadouts JSON against the bundled mhdatalab snapshot.

Usage:
  python validate_loadout.py loadout.json

Checks:
  - format/version/meta and inferred/confirmed consistency;
  - weapon, five armor parts and charm against local database names/IDs;
  - exact slot layouts (count and levels);
  - decoration existence, slot level, weapon/armor slot type and duplicate use;
  - skill totals from database equipment + decorations against maxLevel;
  - flat weapon/armor/charm deco mirrors against decoration_assignments.

Exit code: 0 if no error; 1 if validation errors exist. Warnings do not fail
unless an inferred field is marked ready_to_import without confirmation.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from loadout_defaults import weapons_conflict
from native_ids import SCHEMA as NATIVE_ID_SCHEMA, load_indexes as load_native_indexes, norm as native_norm
from display_i18n import canonicalize_obj

REQUIRED_TOP_LEVEL = {"format", "version", "meta"}
VALID_SOURCES = {
    "image", "text", "database", "inferred", "unknown",
    "mhdatalab", "mhdatalab_snapshot", "ideal_template",
    "ideal_template_web_suggested_local_unverified",
    "web_suggested", "user_screenshot_and_web_suggested",
    "weapon", "armor", "charm", "subWeapon", "default_subweapon_template",
    "r8_random_inferred", "playstyle_priority_fill",
    "artian_attached_skills_candidate", "artian_restoration_candidate",
    "user_request",
}
ARMOR_PARTS = ("head", "body", "arms", "waist", "legs")
PART_INDEX = {name: index for index, name in enumerate(ARMOR_PARTS)}

# WildsLoadoutsManager v4.7 ApplyArtianSpec accepted names.
ARTIAN_PRODUCTION_NAMES = {"基础攻击力增强", "会心率增强", "属性增强"}
ARTIAN_RESTORATION_BASES = ("基础攻击力强化", "会心率强化", "锋利度/装填强化", "锋利度／装填强化", "属性强化")
ARTIAN_RESTORATION_GRADES = ("EX", "Ⅰ", "Ⅱ", "Ⅲ", "I", "II", "III")
# Community-observed Gogmazios Artian restoration limits (see data/artian_mechanical_bases.json).
DEFAULT_ARTIAN_RESTORATION_RULES = {
    "maxExPerCategory": 2,
    "maxCountPerCategory": {
        "基础攻击力强化": 5,
        "属性强化": 4,
        "会心率强化": 3,
        "锋利度/装填强化": 2,
    },
    # 游戏内实际存在的复原词条等级（2026-12-25 实机 Artian Bonus 名称表）：
    # 属性强化没有Ⅲ，锋利度／装填强化只有Ⅰ与EX。
    "gradeWhitelist": {
        "基础攻击力强化": ["Ⅰ", "Ⅱ", "Ⅲ", "EX"],
        "会心率强化": ["Ⅰ", "Ⅱ", "Ⅲ", "EX"],
        "属性强化": ["Ⅰ", "Ⅱ", "EX"],
        "锋利度/装填强化": ["Ⅰ", "EX"],
    },
}


def normalize_part(value) -> str | None:
    if isinstance(value, int) and 0 <= value <= 4:
        return ARMOR_PARTS[value]
    if isinstance(value, str):
        key = value.strip().lower()
        if key in PART_INDEX:
            return key
    return None


def normalize_restoration_name(value: str) -> str:
    return value.strip().replace("／", "/")


def add_error(errors: list[dict], code: str, message: str) -> None:
    errors.append({"code": code, "severity": "error", "message": message})


def add_warning(warnings: list[dict], code: str, message: str, requires_confirmation: bool = False) -> None:
    warnings.append({
        "code": code,
        "severity": "warning",
        "message": message,
        "requires_confirmation": requires_confirmation,
    })


def walk_sources(value, path: str, errors: list[dict], inferred_paths: list[str]) -> None:
    if isinstance(value, dict):
        source = value.get("source")
        if source is not None and source not in VALID_SOURCES:
            add_error(errors, "INVALID_SOURCE", f"{path}: 非法 source={source}")
        if source == "inferred":
            inferred_paths.append(path)
        for key, child in value.items():
            if key == "source":
                continue
            walk_sources(child, f"{path}.{key}", errors, inferred_paths)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            walk_sources(child, f"{path}[{index}]", errors, inferred_paths)


def validate_meta(payload: dict, errors: list[dict], warnings: list[dict], inferred_paths: list[str]) -> None:
    meta = payload.get("meta")
    if not isinstance(meta, dict):
        add_error(errors, "META_MISSING", "缺少 meta 字段，无法记录信息完整度和确认状态。")
        return

    ready = meta.get("ready_to_import")
    confirmed = meta.get("user_confirmed_inference")
    inferred_fields = meta.get("inferred_fields", [])
    missing_fields = meta.get("missing_fields", [])

    if not isinstance(ready, bool):
        add_error(errors, "INVALID_READY_TO_IMPORT", "meta.ready_to_import 必须是布尔值。")
    if ready is True and (inferred_fields or inferred_paths) and not confirmed:
        add_error(
            errors,
            "INFERRED_NOT_CONFIRMED",
            "存在推测字段（meta 声明或 source=inferred），但 user_confirmed_inference 不是 true；禁止标记可导入。",
        )
    if ready is True and missing_fields:
        add_error(
            errors,
            "MISSING_FIELDS_NOT_RESOLVED",
            f"仍有缺失字段却标记 ready_to_import=true：{missing_fields}",
        )
    if ready is False:
        add_warning(
            warnings,
            "NOT_READY_TO_IMPORT",
            "当前方案未确认可导入；需要补图、人工修改或明确确认候选推测值。",
            requires_confirmation=True,
        )


def load_database() -> dict | None:
    data_dir = Path(__file__).resolve().parent.parent / "data"
    names = ("weapons", "armor", "charms", "decorations", "skills")
    paths = {name: data_dir / f"{name}.json" for name in names}
    if not all(path.is_file() for path in paths.values()):
        return None
    try:
        db = {}
        for name, path in paths.items():
            db[name] = json.loads(path.read_text(encoding="utf-8"))
        return db
    except (OSError, json.JSONDecodeError):
        return None


def normalize_slots(raw) -> list[int]:
    result: list[int] = []
    for item in raw or []:
        if isinstance(item, dict):
            level = item.get("level", item.get("slotLevel"))
        else:
            level = item
        if isinstance(level, int):
            result.append(level)
    return result


def skill_pairs(raw) -> list[tuple[str, int]]:
    result: list[tuple[str, int]] = []
    for item in raw or []:
        if isinstance(item, dict) and isinstance(item.get("name"), str) and isinstance(item.get("level"), int):
            result.append((item["name"], item["level"]))
    return result


def add_skill_totals(totals: dict[str, int], skills) -> None:
    for name, level in skill_pairs(skills):
        totals[name] = totals.get(name, 0) + level


def find_by_id_name(items: list[dict], item: dict, extra: dict | None = None) -> dict | None:
    item_id = item.get("id")
    item_name = item.get("name")
    if item_id is None or not isinstance(item_name, str) or not item_name:
        return None
    matches = [
        record for record in items
        if isinstance(record, dict) and record.get("id") == item_id and record.get("name") == item_name
    ]
    if extra:
        filtered = [record for record in matches if all(record.get(k) == v for k, v in extra.items())]
        if filtered:
            return filtered[0]
    return matches[0] if len(matches) == 1 else None


def load_mechanical_type_ids() -> dict[str, int]:
    path = Path(__file__).resolve().parent.parent / "data" / "artian_mechanical_bases.json"
    if not path.is_file():
        return {}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return {str(k): int(v) for k, v in (doc.get("weaponTypeIds") or {}).items()}
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return {}


def load_artian_restoration_rules() -> dict:
    """Load restoration count limits from data, falling back to bundled defaults."""
    rules = {
        "maxExPerCategory": DEFAULT_ARTIAN_RESTORATION_RULES["maxExPerCategory"],
        "maxCountPerCategory": dict(DEFAULT_ARTIAN_RESTORATION_RULES["maxCountPerCategory"]),
        "gradeWhitelist": {k: list(v) for k, v in DEFAULT_ARTIAN_RESTORATION_RULES["gradeWhitelist"].items()},
    }
    path = Path(__file__).resolve().parent.parent / "data" / "artian_mechanical_bases.json"
    if not path.is_file():
        return rules
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        raw = doc.get("restorationRules")
        if not isinstance(raw, dict):
            return rules
        max_ex = raw.get("maxExPerCategory")
        if isinstance(max_ex, int) and max_ex >= 0:
            rules["maxExPerCategory"] = max_ex
        counts = raw.get("maxCountPerCategory")
        if isinstance(counts, dict):
            parsed = {}
            for key, value in counts.items():
                if isinstance(key, str) and isinstance(value, int) and value >= 0:
                    parsed[normalize_restoration_name(key)] = value
            if parsed:
                rules["maxCountPerCategory"] = parsed
        whitelist = raw.get("gradeWhitelist")
        if isinstance(whitelist, dict):
            parsed_wl = {}
            for key, values in whitelist.items():
                if isinstance(key, str) and isinstance(values, list):
                    grades = [str(v) for v in values if isinstance(v, str) and v.strip()]
                    if grades:
                        parsed_wl[normalize_restoration_name(key)] = grades
            if parsed_wl:
                rules["gradeWhitelist"] = parsed_wl
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        pass
    return rules


def load_random_charm_rules() -> dict:
    path = Path(__file__).resolve().parent.parent / "data" / "random_charm_rules.json"
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _norm_skill_name(value) -> str:
    if value is None:
        return ""
    text = str(value).strip().replace("　", "")
    text = "".join(text.split())
    return text.replace("・", "·").replace("•", "·").replace("【", "[").replace("】", "]")


def _skill_alias_from_db(db: dict | None) -> dict[str, str]:
    alias: dict[str, str] = {}
    skills = ((db or {}).get("skills") or {}).get("skills") or {}
    for canonical, entry in skills.items():
        alias[_norm_skill_name(canonical)] = canonical
        if isinstance(entry, dict):
            for alt in entry.get("aliases") or []:
                alias[_norm_skill_name(alt)] = canonical
    return alias


def _r8_template_defs(rules: dict, slot_points: int | None = None) -> list[dict]:
    amulets = rules.get("amulets") or {}
    amulet = amulets.get("212") or amulets.get(212)
    if not isinstance(amulet, dict):
        amulet = next(
            (a for a in amulets.values() if isinstance(a, dict) and int(a.get("rarity") or 0) == 8),
            {},
        )
    seen = set()
    result = []
    for tpl in amulet.get("templates") or []:
        if not isinstance(tpl, dict):
            continue
        pts = tuple(int(x) for x in (tpl.get("skillPoints") or []))
        sp = int(tpl.get("slotPoints") or 0)
        if slot_points is not None and sp != slot_points:
            continue
        if not pts or (pts, sp) in seen:
            continue
        seen.add((pts, sp))
        result.append({"id": tpl.get("id"), "skillPoints": list(pts), "slotPoints": sp})
    result.sort(key=lambda t: (-int(t["slotPoints"]), t["skillPoints"]))
    return result


def _match_r8_skill_pools(
    skills: list[tuple[str, int]],
    skill_points: list[int],
    rules: dict,
    alias: dict[str, str],
) -> bool:
    pools = rules.get("skillPools") or {}
    slots = [i for i, p in enumerate(skill_points) if int(p) != 0]
    if len(skills) > len(slots):
        return False
    options: dict[int, dict[str, int]] = {}
    for i in slots:
        pool = pools.get(str(skill_points[i])) or {}
        available: dict[str, int] = {}
        for raw in pool.get("skills") or []:
            if not isinstance(raw, dict):
                continue
            name = alias.get(_norm_skill_name(raw.get("name"))) or raw.get("name")
            level = raw.get("level")
            if isinstance(name, str) and isinstance(level, int):
                available[name] = level
        options[i] = available
    used: set[int] = set()

    def bt(index: int) -> bool:
        if index == len(skills):
            return True
        name, level = skills[index]
        for slot_index in slots:
            if slot_index in used:
                continue
            if options.get(slot_index, {}).get(name) != level:
                continue
            used.add(slot_index)
            if bt(index + 1):
                return True
            used.remove(slot_index)
        return False

    return bt(0)


def validate_r8_random_charm(
    charm: dict,
    record: dict | None,
    db: dict | None,
    errors: list[dict],
    warnings: list[dict],
    totals: dict[str, int],
    slot_sources: dict,
) -> bool:
    """按 R8 盛世护石规则严格校验并登记技能/槽位；返回 True 表示已处理。"""
    rules = load_random_charm_rules()
    if not rules:
        add_warning(warnings, "RANDOM_CHARM_RULES_MISSING", "缺少 random_charm_rules.json，无法校验随机护石技能池/模板。")
        return False
    if record is not None and int(record.get("rarity") or 0) != 8:
        add_error(errors, "R8_CHARM_RARITY_INVALID", f"随机护石稀有度不是 R8：{record.get('rarity')}")
    if charm.get("random") is not True and charm.get("isRandom") is not True:
        add_error(errors, "R8_CHARM_RANDOM_FLAG_MISSING", "随机护石 JSON 必须标记 random=true（mod v4.7 字段）。")
    charm_rank = charm.get("charmRank", charm.get("rarity"))
    if charm_rank != 8:
        add_error(errors, "R8_CHARM_RANK_INVALID", f"R8 鉴定护石 charmRank 必须为 8，当前={charm_rank!r}。")
    if not isinstance(charm.get("charmTypeId"), int):
        add_error(errors, "R8_CHARM_TYPE_ID_INVALID", f"随机护石缺少整数 charmTypeId（盛世护石应为 192），当前={charm.get('charmTypeId')!r}。")

    # 解析声明技能（技能名: 等级）
    declared: list[tuple[str, int]] = []
    alias = _skill_alias_from_db(db)
    raw_names = charm.get("skillNames")
    if isinstance(raw_names, dict):
        for k, v in raw_names.items():
            try:
                lv = int(v)
            except (TypeError, ValueError):
                lv = 0
            if lv > 0:
                declared.append((str(k), lv))
    elif isinstance(charm.get("skills"), list):
        for entry in charm.get("skills") or []:
            if isinstance(entry, dict) and isinstance(entry.get("name"), str) and isinstance(entry.get("level"), int):
                declared.append((entry["name"], entry["level"]))
    if isinstance(charm.get("skills"), list):
        list_declared = skill_pairs(charm.get("skills"))
        if declared and list_declared and sorted((n, l) for n, l in declared) != sorted(list_declared):
            add_error(errors, "R8_CHARM_SKILLS_MISMATCH", f"charm.skillNames 与 charm.skills 不一致：{declared} vs {list_declared}")
    if not declared:
        add_error(errors, "R8_CHARM_SKILLS_MISSING", "随机护石必须声明 1–3 个 skillNames 技能。")
        return True
    if len(declared) > 3:
        add_error(errors, "R8_CHARM_SKILLS_TOO_MANY", f"随机护石最多 3 个技能，当前 {len(declared)} 个。")
    if len({n for n, _ in declared}) != len(declared):
        add_error(errors, "R8_CHARM_SKILLS_DUPLICATE", f"随机护石技能重复：{declared}")
    canonical_declared = [
        (alias.get(_norm_skill_name(name)) or name, level) for name, level in declared
    ]

    # 解析孔位模板（11/12/13 对应 slotLayouts）
    layouts = rules.get("slotLayouts") or {}
    levels: list[int] | None = None
    raw_levels = charm.get("slotLevels")
    if isinstance(raw_levels, list) and all(isinstance(x, int) for x in raw_levels):
        levels = list(raw_levels)
    else:
        raw_slots = charm.get("slots")
        if isinstance(raw_slots, list) and raw_slots:
            inferred = []
            for raw in raw_slots:
                if isinstance(raw, dict) and isinstance(raw.get("level"), int):
                    inferred.append(raw["level"])
                elif isinstance(raw, int):
                    inferred.append(raw)
            if inferred:
                levels = inferred
    if not levels:
        add_error(errors, "R8_CHARM_SLOTS_MISSING", "R8 随机护石缺少 slotLevels（应为 [1,1,1] 或合法 R8 槽位布局）。")
        return True
    matched_layout = None
    for key in ("11", "12", "13"):
        items = layouts.get(key) or layouts.get(int(key)) or []
        if not isinstance(items, list) or not items:
            continue
        if [int(x.get("level") or 0) for x in items if isinstance(x, dict)] == levels:
            matched_layout = (int(key), items)
            break
    if matched_layout is None:
        add_error(errors, "R8_CHARM_SLOT_VIOLATION", f"slotLevels={levels} 不是 R8 盛世护石合法孔位模板（仅允许 11/12/13 对应布局）。")
        return True
    slot_points, layout_items = matched_layout
    kinds = [
        x.get("kind") if x.get("kind") in ("weapon", "armor") else "armor"
        for x in layout_items if isinstance(x, dict)
    ]
    # 如果显式给了 slots，核对类型/等级一致
    raw_slots = charm.get("slots")
    if isinstance(raw_slots, list):
        if len(raw_slots) != len(levels):
            add_error(errors, "R8_CHARM_SLOT_VIOLATION", f"charm.slots 数量与 slotLevels 不一致：{raw_slots} vs {levels}")
        else:
            for i, raw in enumerate(raw_slots):
                if isinstance(raw, dict):
                    if raw.get("level") is not None and int(raw.get("level")) != levels[i]:
                        add_error(errors, "R8_CHARM_SLOT_VIOLATION", f"charm.slots[{i}] 等级与 slotLevels 不一致。")
                    stype = raw.get("slotType") or raw.get("kind")
                    if stype is not None and stype != kinds[i]:
                        add_error(errors, "R8_CHARM_SLOT_VIOLATION", f"charm.slots[{i}] 类型应为 {kinds[i]}，当前={stype}。")

    # 技能池/模板精确匹配
    matched_tpl = None
    for tpl in _r8_template_defs(rules, slot_points):
        pts = tpl["skillPoints"]
        if sum(1 for p in pts if p) < len(canonical_declared):
            continue
        if _match_r8_skill_pools(canonical_declared, pts, rules, alias):
            matched_tpl = tpl
            break
    if matched_tpl is None:
        add_error(
            errors, "R8_CHARM_TEMPLATE_VIOLATION",
            f"护石技能 {canonical_declared} 与 R8 盛世护石技能池/模板不匹配（slotPoints={slot_points}）；"
            "不是合法 R8 鉴定护石组合。",
        )
    else:
        add_warning(
            warnings, "R8_RANDOM_CHARM_VALIDATED",
            f"R8 盛世护石技能 {canonical_declared} 与孔位 {levels} 命中官方技能池模板 "
            f"{matched_tpl['skillPoints']} / slotPoints={matched_tpl['slotPoints']}；仍建议游戏内核对实机护石。",
        )

    # 登记护石槽位（武器1 + 防具1 + 防具1；slotLevels 决定数量）与技能合计
    for index, (level, kind) in enumerate(zip(levels, kinds)):
        slot_sources[("charm", None, index)] = {
            "level": level,
            "slotType": kind,
            "source": "charm",
            "part": None,
            "slotIndex": index,
        }
    for name, level in canonical_declared:
        totals[name] = totals.get(name, 0) + level
    return True


def validate_equipment(payload: dict, errors: list[dict], warnings: list[dict], db: dict | None) -> tuple[dict[str, int], dict]:
    totals: dict[str, int] = {}
    slot_sources: dict[tuple[str, str | None, int], dict] = {}

    weapons = db["weapons"]["weapons"] if db else []
    armors = db["armor"]["armor"] if db else []
    charms = db["charms"]["charms"] if db else []

    weapon = payload.get("weapon")
    if not isinstance(weapon, dict) or not weapon.get("name"):
        add_error(errors, "MISSING_REQUIRED_EQUIPMENT", "缺少 weapon 或 weapon.name。")
    else:
        if weapon.get("id") is None:
            add_error(errors, "EQUIPMENT_ID_MISSING", "weapon 缺少数据库 id。")
        slots = normalize_slots(weapon.get("slots"))
        for index, level in enumerate(slots):
            slot_sources[("weapon", None, index)] = {
                "level": level, "slotType": "weapon", "source": "weapon", "part": None, "slotIndex": index,
            }
        if db:
            record = find_by_id_name(weapons, weapon)
            if not record:
                add_error(errors, "EQUIPMENT_NOT_IN_DATABASE", f"武器未在数据库匹配到 id+名称：{weapon.get('id')} / {weapon.get('name')}")
            else:
                db_slots = normalize_slots(record.get("slots"))
                if slots != db_slots:
                    add_error(errors, "WEAPON_SLOT_MISMATCH", f"武器孔位与数据库不一致：JSON={slots}，DB={db_slots}")
                if weapon.get("weaponType") or weapon.get("weaponTypeKey"):
                    if weapon.get("weaponType") not in (None, record.get("weaponType")) or weapon.get("weaponTypeKey") not in (None, record.get("weaponTypeKey")):
                        add_error(errors, "WEAPON_TYPE_MISMATCH", f"武器类型与数据库不一致：{weapon.get('weaponType') or weapon.get('weaponTypeKey')}")
                weapon_type_id = weapon.get("weaponTypeId")
                if weapon_type_id is not None:
                    type_ids = load_mechanical_type_ids()
                    expected = type_ids.get(record.get("weaponTypeKey"))
                    if not isinstance(weapon_type_id, int):
                        add_error(errors, "INVALID_WEAPON_TYPE_ID", f"weaponTypeId 必须是整数：{weapon_type_id!r}")
                    elif expected is not None and weapon_type_id != expected:
                        add_error(
                            errors, "WEAPON_TYPE_ID_MISMATCH",
                            f"weaponTypeId 与武器类型不一致：JSON={weapon_type_id}，期望 {record.get('weaponTypeKey')}={expected}",
                        )
                add_skill_totals(totals, record.get("skills"))
                if weapon.get("skills") and skill_pairs(weapon.get("skills")) != skill_pairs(record.get("skills")):
                    add_error(errors, "WEAPON_SKILL_MISMATCH", "weapon.skills 与数据库不一致。")

    sub_weapon = payload.get("subWeapon")
    if sub_weapon is not None:
        if not isinstance(sub_weapon, dict) or not sub_weapon.get("name"):
            add_error(errors, "INVALID_SUBWEAPON", "subWeapon 必须是含 name 的对象。")
        else:
            main_weapon = payload.get("weapon") if isinstance(payload.get("weapon"), dict) else {}
            if weapons_conflict(main_weapon, sub_weapon):
                add_error(
                    errors, "SUBWEAPON_DUPLICATES_MAIN",
                    f"副武器「{sub_weapon.get('name')}」与主武器是同一把武器（同名且属性相同，或同 id/类型）；"
                    "请改用不同属性的同基底/同类型武器或狩猎笛，不能写两把完全相同的武器。",
                )
            if sub_weapon.get("id") is None:
                add_error(errors, "EQUIPMENT_ID_MISSING", "subWeapon 缺少数据库 id。")
            sub_slots = normalize_slots(sub_weapon.get("slots"))
            for index, level in enumerate(sub_slots):
                slot_sources[("subWeapon", None, index)] = {
                    "level": level, "slotType": "weapon", "source": "subWeapon", "part": None, "slotIndex": index,
                }
            if db:
                record = find_by_id_name(weapons, sub_weapon)
                if not record:
                    add_error(errors, "SUBWEAPON_NOT_IN_DATABASE", f"副武器未在数据库匹配到 id+名称：{sub_weapon.get('id')} / {sub_weapon.get('name')}")
                else:
                    db_slots = normalize_slots(record.get("slots"))
                    if sub_slots != db_slots:
                        add_error(errors, "SUBWEAPON_SLOT_MISMATCH", f"副武器孔位与数据库不一致：JSON={sub_slots}，DB={db_slots}")
                    if sub_weapon.get("weaponType") not in (None, record.get("weaponType")) or sub_weapon.get("weaponTypeKey") not in (None, record.get("weaponTypeKey")):
                        add_error(errors, "SUBWEAPON_TYPE_MISMATCH", f"副武器类型与数据库不一致：{sub_weapon.get('weaponType') or sub_weapon.get('weaponTypeKey')}")
                    sub_type_id = sub_weapon.get("weaponTypeId")
                    if sub_type_id is not None:
                        type_ids = load_mechanical_type_ids()
                        expected = type_ids.get(record.get("weaponTypeKey"))
                        if not isinstance(sub_type_id, int):
                            add_error(errors, "INVALID_WEAPON_TYPE_ID", f"subWeapon.weaponTypeId 必须是整数：{sub_type_id!r}")
                        elif expected is not None and sub_type_id != expected:
                            add_error(
                                errors, "SUBWEAPON_TYPE_ID_MISMATCH",
                                f"subWeapon.weaponTypeId 与武器类型不一致：JSON={sub_type_id}，期望 {record.get('weaponTypeKey')}={expected}",
                            )
            add_warning(warnings, "SUBWEAPON_SKILLS_NOT_COUNTED", "副武器（slot7）仅作备用，不参与主配装技能合计校验。")

    armor = payload.get("armor")
    if not isinstance(armor, list) or not armor:
        add_error(errors, "MISSING_REQUIRED_EQUIPMENT", "缺少 armor 数组。")
    else:
        seen_parts: set[str] = set()
        for index, piece in enumerate(armor):
            if not isinstance(piece, dict):
                add_error(errors, "INVALID_ARMOR", f"armor[{index}] 必须是对象。")
                continue
            raw_part = piece.get("part")
            part = normalize_part(raw_part)
            if part is None:
                add_error(errors, "INVALID_ARMOR_PART", f"armor[{index}] part 无效：{raw_part!r}（应为 head/body/arms/waist/legs 或 0..4）")
                continue
            if part in seen_parts:
                add_error(errors, "DUPLICATE_ARMOR_PART", f"防具部位重复：{part}")
            seen_parts.add(part)
            if not piece.get("name"):
                add_error(errors, "EQUIPMENT_NAME_MISSING", f"armor[{index}] 缺少名称。")
                continue
            if piece.get("id") is None:
                add_error(errors, "EQUIPMENT_ID_MISSING", f"armor[{index}]（{piece.get('name')}）缺少数据库 id。")
            slots = normalize_slots(piece.get("slots"))
            for slot_index, level in enumerate(slots):
                slot_sources[("armor", part, slot_index)] = {
                    "level": level, "slotType": "armor", "source": "armor", "part": part, "slotIndex": slot_index,
                }
            if db:
                record = find_by_id_name(armors, piece, {"part": part})
                if not record:
                    add_error(
                        errors,
                        "EQUIPMENT_NOT_IN_DATABASE",
                        f"防具未在数据库匹配到 id+名称+部位：{piece.get('id')} / {piece.get('name')} / {part}",
                    )
                else:
                    db_slots = normalize_slots(record.get("slots"))
                    trans_slots = normalize_slots(record.get("slotsTranscended"))
                    allowed_slot_layouts = [db_slots]
                    if trans_slots and trans_slots != db_slots:
                        allowed_slot_layouts.append(trans_slots)
                    if slots not in allowed_slot_layouts:
                        add_error(
                            errors, "ARMOR_SLOT_MISMATCH",
                            f"防具孔位与数据库不一致 {piece.get('name')}：JSON={slots}，DB基础={db_slots}，DB限界突破={trans_slots}",
                        )
                    add_skill_totals(totals, record.get("skills"))
        missing = set(ARMOR_PARTS) - seen_parts
        if missing:
            add_error(errors, "MISSING_ARMOR_PARTS", f"防具部位不完整：{sorted(missing)}")

    charm = payload.get("charm")
    if not isinstance(charm, dict) or not charm.get("name"):
        add_error(errors, "MISSING_REQUIRED_EQUIPMENT", "缺少 charm 或 charm.name。")
    else:
        if charm.get("id") is None:
            add_error(errors, "EQUIPMENT_ID_MISSING", "charm 缺少数据库 id。")
        record = None
        is_random_charm = bool(charm.get("random") or charm.get("isRandom"))
        if db:
            record = find_by_id_name(charms, charm)
            if not record:
                add_error(errors, "EQUIPMENT_NOT_IN_DATABASE", f"护石未在数据库匹配到 id+名称：{charm.get('id')} / {charm.get('name')}")
            elif record.get("isRandom"):
                is_random_charm = True
            else:
                declared = skill_pairs(charm.get("skills"))
                if not declared and isinstance(charm.get("skillNames"), dict):
                    try:
                        declared = [(str(k), int(v)) for k, v in charm["skillNames"].items()]
                    except (TypeError, ValueError):
                        declared = []
                expected = skill_pairs(record.get("skills"))
                if declared and sorted(declared) != sorted(expected):
                    add_error(errors, "CHARM_SKILL_MISMATCH", f"护石技能与数据库不一致：JSON={declared}，DB={expected}")
                add_skill_totals(totals, record.get("skills"))
        handled_random = False
        if is_random_charm:
            handled_random = validate_r8_random_charm(
                charm, record, db, errors, warnings, totals, slot_sources,
            )
        # Optional charm slots for validator coverage (fixed charms normally have slots=null).
        if not handled_random:
            charm_slots_raw = charm.get("slots")
            if isinstance(charm_slots_raw, list):
                for slot_index, raw in enumerate(charm_slots_raw):
                    if isinstance(raw, dict):
                        level = raw.get("level", raw.get("slotLevel"))
                        stype = raw.get("slotType") or raw.get("allowedOn")
                    else:
                        level = raw
                        stype = None
                    if isinstance(level, int):
                        slot_sources[("charm", None, slot_index)] = {
                            "level": level, "slotType": stype, "source": "charm", "part": None, "slotIndex": slot_index,
                        }

    return totals, slot_sources


def validate_assignments(
    payload: dict, errors: list[dict], warnings: list[dict], totals: dict[str, int],
    slot_sources: dict, db: dict | None,
) -> None:
    assignments = payload.get("decoration_assignments")
    if assignments is None:
        assignments = []
    if not isinstance(assignments, list):
        add_error(errors, "INVALID_DECORATION_ASSIGNMENTS", "decoration_assignments 必须是数组。")
        return

    decorations = db["decorations"]["decorations"] if db else []
    used_slots: set[tuple[str, str | None, int]] = set()
    per_slot: dict[tuple[str, str | None, int], str] = {}

    for index, entry in enumerate(assignments):
        if not isinstance(entry, dict):
            add_error(errors, "INVALID_DECORATION_ASSIGNMENT", f"decoration_assignments[{index}] 必须是对象。")
            continue
        ref = entry.get("slotRef") if isinstance(entry.get("slotRef"), dict) else {}
        deco = entry.get("decoration") if isinstance(entry.get("decoration"), dict) else {}
        source = ref.get("source")
        raw_part = ref.get("part")
        part = normalize_part(raw_part) if source == "armor" else None
        slot_index = ref.get("slotIndex")
        if source == "armor" and part is None:
            add_error(errors, "INVALID_SLOT_REFERENCE", f"decoration_assignments[{index}] 的 armor part 无效：{raw_part!r}")
            continue
        key = (source, part, slot_index)
        if source not in ("weapon", "armor", "charm", "subWeapon") or not isinstance(slot_index, int):
            add_error(errors, "INVALID_SLOT_REFERENCE", f"decoration_assignments[{index}] 的 slotRef 无效：{ref}")
            continue
        if key in used_slots:
            add_error(errors, "DUPLICATE_SLOT_ASSIGNMENT", f"同一孔位被重复分配：{key}")
        used_slots.add(key)
        slot = slot_sources.get(key)
        if not slot:
            add_error(errors, "SLOT_REFERENCE_NOT_FOUND", f"slotRef 指向不存在的孔位：{key}")
            continue
        if ref.get("level") != slot.get("level"):
            add_error(errors, "SLOT_REFERENCE_LEVEL_MISMATCH", f"slotRef.level 与实际孔位不一致 {key}：{ref.get('level')} != {slot.get('level')}")
        if slot.get("slotType") and ref.get("slotType") != slot.get("slotType"):
            add_error(errors, "SLOT_TYPE_MISMATCH", f"slotRef.slotType 与孔位来源不一致 {key}：{ref.get('slotType')} != {slot.get('slotType')}")

        if not deco.get("name"):
            add_error(errors, "DECORATION_NAME_MISSING", f"decoration_assignments[{index}] 缺少珠子名称。")
            continue
        if deco.get("id") is None:
            add_error(errors, "DECORATION_ID_MISSING", f"珠子缺少数据库 id：{deco.get('name')}")
        record = find_by_id_name(decorations, deco) if db else None
        if db and not record:
            add_error(errors, "DECORATION_NOT_IN_DATABASE", f"珠子未在数据库匹配到 id+名称：{deco.get('id')} / {deco.get('name')}")
        elif record:
            if not isinstance(record.get("slotLevel"), int) or record.get("slotLevel") > slot.get("level"):
                add_error(errors, "DECORATION_SLOT_INCOMPATIBLE", f"珠子 {deco.get('name')} 需要 {record.get('slotLevel')} 孔，实际为 {slot.get('level')} 孔。")
            slot_type = slot.get("slotType")
            allowed = record.get("allowedOn")
            if allowed in ("weapon", "armor") and slot_type in ("weapon", "armor") and allowed != slot_type:
                add_error(errors, "DECORATION_SLOT_INCOMPATIBLE", f"珠子 {deco.get('name')} 只能装在 {allowed} 孔，实际为 {slot_type} 孔。")
            if source != "subWeapon":
                add_skill_totals(totals, record.get("skills"))

        per_slot[(source, part, slot_index)] = deco.get("name")

    def check_flat(label: str, decos, source: str, part: str | None) -> None:
        raw = decos if isinstance(decos, list) else []
        if any(isinstance(d, dict) for d in raw):
            # Legacy convenience mirror: compact object list, compared as an ordered list.
            flat = [d.get("name") for d in raw if isinstance(d, dict)]
            expected = [name for (s, p, _i), name in per_slot.items() if s == source and (source != "armor" or p == part)]
            if flat != expected:
                add_error(errors, "FLAT_DECOS_MISMATCH", f"{label}.decos 与 decoration_assignments 不一致：{flat}")
            return
        # WildsLoadouts mod shape: fixed-index array of strings/null aligned to slotIndex.
        if not isinstance(decos, list):
            add_error(errors, "FLAT_DECOS_MISMATCH", f"{label}.decos 必须是数组。")
            return
        if len(raw) > 3:
            add_error(errors, "FLAT_DECOS_MISMATCH", f"{label}.decos 超过 3 个槽位：{len(raw)}")
        for value in raw:
            if value is not None and not isinstance(value, str):
                add_error(errors, "FLAT_DECOS_MISMATCH", f"{label}.decos 元素必须是字符串或 null：{value!r}")
        actual_map = {
            i: value.strip() for i, value in enumerate(raw)
            if isinstance(value, str) and value.strip()
        }
        expected_map = {
            i: name for (s, p, i), name in per_slot.items()
            if s == source and (source != "armor" or p == part) and isinstance(i, int)
        }
        if actual_map != expected_map:
            add_error(
                errors, "FLAT_DECOS_MISMATCH",
                f"{label}.decos 按 slotIndex 对齐后与 decoration_assignments 不一致：JSON={actual_map}，期望={expected_map}",
            )

    weapon = payload.get("weapon") if isinstance(payload.get("weapon"), dict) else {}
    check_flat("weapon", weapon.get("decos") or [], "weapon", None)
    sub_weapon = payload.get("subWeapon") if isinstance(payload.get("subWeapon"), dict) else None
    if sub_weapon is not None:
        check_flat("subWeapon", sub_weapon.get("decos") or [], "subWeapon", None)
    armor = payload.get("armor") if isinstance(payload.get("armor"), list) else []
    for piece in armor:
        if not isinstance(piece, dict):
            continue
        part = normalize_part(piece.get("part"))
        check_flat(f"armor[{part or piece.get('part')}]", piece.get("decos") or [], "armor", part)
    charm = payload.get("charm") if isinstance(payload.get("charm"), dict) else {}
    check_flat("charm", charm.get("decos") or [], "charm", None)


def validate_skill_caps(totals: dict[str, int], errors: list[dict], db: dict | None, warnings: list[dict] | None = None) -> None:
    if not db:
        return
    skills = db["skills"].get("skills") or {}
    for name, level in sorted(totals.items()):
        record = skills.get(name)
        if not isinstance(record, dict):
            add_error(errors, "SKILL_NOT_IN_DATABASE", f"技能不在数据库：{name}")
            continue
        cap = record.get("maxLevel")
        if isinstance(cap, int) and level > cap:
            message = (
                f"技能点数超过上限：{name} {level}/{cap}；游戏内按 {cap}/{cap} 生效，"
                "超出部分属于配方浪费但不影响 JSON 导入。"
            )
            if warnings is not None:
                add_warning(warnings, "SKILL_LEVEL_OVER_CAP", message)
            else:
                add_error(errors, "SKILL_LEVEL_EXCEEDED", message)


def validate_artian(payload: dict, errors: list[dict], db: dict | None = None) -> None:
    weapon = payload.get("weapon") if isinstance(payload.get("weapon"), dict) else {}
    artian = weapon.get("artian")
    if artian is None:
        return
    if not isinstance(artian, dict):
        add_error(errors, "INVALID_ARTIAN_FIELDS", "weapon.artian 必须是对象。")
        return
    # ---- WildsLoadoutsManager v4.7 ApplyArtianSpec fields ----
    mod_keys = {"performance", "production", "reinforcement", "groupSkill", "seriesSkill", "gogma"}
    has_mod_field = any(key in artian for key in mod_keys)
    if has_mod_field:
        performance = artian.get("performance")
        if not isinstance(performance, str) or "·" not in performance:
            add_error(
                errors, "INVALID_ARTIAN_FIELDS",
                "weapon.artian.performance 必须是「X属性类型 · Y激化类型」格式字符串。",
            )
        production = artian.get("production")
        if not isinstance(production, list) or len(production) != 3:
            add_error(errors, "INVALID_ARTIAN_FIELDS", "weapon.artian.production 必须恰好 3 项。")
        else:
            for value in production:
                if not isinstance(value, str) or value.strip() not in ARTIAN_PRODUCTION_NAMES:
                    add_error(errors, "INVALID_ARTIAN_FIELDS", f"weapon.artian.production 含非法词条：{value!r}")
        reinforcement = artian.get("reinforcement")
        if not isinstance(reinforcement, list) or len(reinforcement) != 5:
            add_error(errors, "INVALID_ARTIAN_FIELDS", "weapon.artian.reinforcement 必须恰好 5 项。")
        else:
            rules = load_artian_restoration_rules()
            max_ex = rules["maxExPerCategory"]
            max_counts = rules["maxCountPerCategory"]
            ex_counts: dict[str, int] = {}
            category_counts: dict[str, int] = {}
            for value in reinforcement:
                if not isinstance(value, str):
                    add_error(errors, "INVALID_ARTIAN_FIELDS", f"weapon.artian.reinforcement 必须是字符串：{value!r}")
                    continue
                name = normalize_restoration_name(value)
                base = next((b for b in ARTIAN_RESTORATION_BASES if name.startswith(normalize_restoration_name(b))), None)
                grade = name[len(normalize_restoration_name(base)):] if base else ""
                if not base or grade not in ARTIAN_RESTORATION_GRADES:
                    add_error(errors, "INVALID_ARTIAN_FIELDS", f"weapon.artian.reinforcement 含非法词条：{value!r}")
                    continue
                canonical = normalize_restoration_name(base)
                grade_canonical = {"I": "Ⅰ", "II": "Ⅱ", "III": "Ⅲ"}.get(grade, grade)
                allowed_grades = rules.get("gradeWhitelist", {}).get(canonical)
                if allowed_grades and grade_canonical not in allowed_grades:
                    add_error(
                        errors, "ARTIAN_GRADE_NOT_IN_GAME",
                        f"weapon.artian.reinforcement 含游戏内不存在的等级：{value!r}；"
                        f"「{base}」只有 {'/'.join(allowed_grades)}。",
                    )
                    continue
                category_counts[canonical] = category_counts.get(canonical, 0) + 1
                if grade == "EX":
                    ex_counts[canonical] = ex_counts.get(canonical, 0) + 1
            for base, count in ex_counts.items():
                if count > max_ex:
                    add_error(
                        errors,
                        "ARTIAN_EX_COUNT_EXCEEDED",
                        f"weapon.artian.reinforcement 中「{base}EX」共 {count} 条，超过上限 {max_ex}（同词条 EX 最多 {max_ex} 条）。",
                    )
            for base, count in category_counts.items():
                cap = max_counts.get(base)
                if isinstance(cap, int) and count > cap:
                    add_error(
                        errors,
                        "ARTIAN_CATEGORY_COUNT_EXCEEDED",
                        f"weapon.artian.reinforcement 中「{base}」共 {count} 条，超过该类词条数量上限 {cap}。",
                    )
        group_skill = artian.get("groupSkill")
        series_skill = artian.get("seriesSkill")
        if not isinstance(group_skill, str) or not group_skill.strip():
            add_error(errors, "ARTIAN_GROUP_SKILL_INVALID", "weapon.artian.groupSkill 必须是非空字符串（组合技能，如霸主之魂）。")
        if not isinstance(series_skill, str) or not series_skill.strip():
            add_error(errors, "ARTIAN_SERIES_SKILL_INVALID", "weapon.artian.seriesSkill 必须是非空字符串（系列技能，如巨戟龙的默示录）。")
        if db and isinstance(group_skill, str) and isinstance(series_skill, str) and group_skill.strip() and series_skill.strip():
            group_names: set[str] = set()
            series_names: set[str] = set()
            for series in (db.get("armor") or {}).get("series") or []:
                if not isinstance(series, dict):
                    continue
                group_bonus = series.get("groupBonus")
                if isinstance(group_bonus, dict) and group_bonus.get("skillName"):
                    group_names.add(str(group_bonus["skillName"]))
                set_bonus = series.get("setBonus")
                if isinstance(set_bonus, dict) and set_bonus.get("skillName"):
                    series_names.add(str(set_bonus["skillName"]))
            if group_skill.strip() not in group_names:
                if group_skill.strip() in series_names:
                    message = (
                        f"weapon.artian.groupSkill={group_skill!r} 是系列技能（setBonus），"
                        "字段语义写反；groupSkill 必须是组合技能（groupBonus，如霸主之魂）。"
                    )
                else:
                    message = (
                        f"weapon.artian.groupSkill={group_skill!r} 不在 armor.json groupBonus 合法组合技能表中。"
                    )
                add_error(errors, "ARTIAN_GROUP_SKILL_INVALID", message)
            if series_skill.strip() not in series_names:
                if series_skill.strip() in group_names:
                    message = (
                        f"weapon.artian.seriesSkill={series_skill!r} 是组合技能（groupBonus），"
                        "字段语义写反；seriesSkill 必须是系列技能（setBonus，如巨戟龙的默示录/黑蚀龙之力）。"
                    )
                else:
                    message = (
                        f"weapon.artian.seriesSkill={series_skill!r} 不在 armor.json setBonus 合法系列技能表中。"
                    )
                add_error(errors, "ARTIAN_SERIES_SKILL_INVALID", message)
        attached_selection = artian.get("attachedSkillSelection")
        if isinstance(attached_selection, dict):
            if attached_selection.get("groupSkill") not in (None, group_skill):
                add_error(errors, "ARTIAN_ATTACHED_SKILL_MISMATCH", "artian.attachedSkillSelection.groupSkill 与 artian.groupSkill 不一致。")
            if attached_selection.get("seriesSkill") not in (None, series_skill):
                add_error(errors, "ARTIAN_ATTACHED_SKILL_MISMATCH", "artian.attachedSkillSelection.seriesSkill 与 artian.seriesSkill 不一致。")
            if attached_selection.get("inferred") is False and artian.get("inferred") is True:
                add_error(errors, "ARTIAN_ATTACHED_SKILL_INFERRED_MISMATCH", "attachedSkillSelection.inferred=false 但 artian.inferred=true，状态矛盾。")
        if "gogma" in artian and not isinstance(artian.get("gogma"), bool):
            add_error(errors, "INVALID_ARTIAN_FIELDS", "weapon.artian.gogma 必须是布尔值。")
        if "inferred" in artian and not isinstance(artian.get("inferred"), bool):
            add_error(errors, "INVALID_ARTIAN_FIELDS", "weapon.artian.inferred 必须是布尔值。")
        # 无需 dump：允许跨类别重复/全 EX，但同词条 EX 数量与各类别总条数受限（见 data/artian_mechanical_bases.json）。
        return

    # ---- Legacy planner-only fields (kept for backward compatibility) ----
    perf = artian.get("performanceTypes")
    if perf is not None:
        if not isinstance(perf, list):
            add_error(errors, "INVALID_ARTIAN_FIELDS", "weapon.artian.performanceTypes 必须是数组。")
        elif len([x for x in perf if x is not None]) != len(set(x for x in perf if x is not None)):
            add_error(errors, "ARTIAN_DUPLICATE_ENTRY", "weapon.artian.performanceTypes 存在重复条目。")
    for field in ("productionBonuses", "restorationBonuses"):
        value = artian.get(field)
        if value is not None and not isinstance(value, (dict, list)):
            add_error(errors, "INVALID_ARTIAN_FIELDS", f"weapon.artian.{field} 必须是对象或数组。")
        if isinstance(value, list):
            keys = [x.get("name") or x.get("key") or x.get("id") for x in value if isinstance(x, dict)]
            keys = [k for k in keys if k is not None]
            if len(keys) != len(set(keys)):
                add_error(errors, "ARTIAN_DUPLICATE_ENTRY", f"weapon.artian.{field} 存在重复条目。")


def validate_search_analysis(payload: dict, errors: list[dict]) -> None:
    """Validate optional test.12 search metadata: activatedBonuses / overCap / evaluatedBranches."""
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    if "evaluatedBranches" in meta:
        branches = meta.get("evaluatedBranches")
        if not isinstance(branches, list) or any(not isinstance(b, str) or not b for b in branches):
            add_error(errors, "INVALID_EVALUATED_BRANCHES", "meta.evaluatedBranches 必须是非空字符串数组。")
    if meta.get("searchBranch") is not None and not isinstance(meta.get("searchBranch"), str):
        add_error(errors, "INVALID_SEARCH_BRANCH", "meta.searchBranch 必须是字符串或 null。")
    analysis = payload.get("analysis")
    if not isinstance(analysis, dict):
        return
    if "activatedBonuses" in analysis:
        bonuses = analysis.get("activatedBonuses")
        if not isinstance(bonuses, list):
            add_error(errors, "INVALID_ACTIVATED_BONUSES", "analysis.activatedBonuses 必须是数组。")
        else:
            for index, entry in enumerate(bonuses):
                path = f"analysis.activatedBonuses[{index}]"
                if not isinstance(entry, dict):
                    add_error(errors, "INVALID_ACTIVATED_BONUSES", f"{path} 必须是对象。")
                    continue
                if not isinstance(entry.get("bonusName"), str) or not entry.get("bonusName"):
                    add_error(errors, "INVALID_ACTIVATED_BONUSES", f"{path}.bonusName 必须是非空字符串。")
                if entry.get("kind") not in ("series", "group"):
                    add_error(errors, "INVALID_ACTIVATED_BONUSES", f"{path}.kind 必须是 series 或 group。")
                current = entry.get("currentPieces")
                required = entry.get("requirePieces")
                if not isinstance(required, int) or required <= 0:
                    add_error(errors, "INVALID_ACTIVATED_BONUSES", f"{path}.requirePieces 必须是正整数。")
                if not isinstance(current, int) or (isinstance(required, int) and current < required):
                    add_error(errors, "INVALID_ACTIVATED_BONUSES", f"{path}.currentPieces 必须达到 requirePieces。")
                if "contributors" in entry and not isinstance(entry.get("contributors"), list):
                    add_error(errors, "INVALID_ACTIVATED_BONUSES", f"{path}.contributors 必须是数组。")
                if "activatedSkills" in entry and not isinstance(entry.get("activatedSkills"), (list, dict)):
                    add_error(errors, "INVALID_ACTIVATED_BONUSES", f"{path}.activatedSkills 必须是数组或技能→等级对象。")
    over_cap = analysis.get("overCap")
    penalty = analysis.get("overCapPenalty")
    if over_cap is not None:
        if not isinstance(over_cap, list):
            add_error(errors, "INVALID_OVER_CAP", "analysis.overCap 必须是数组。")
        else:
            penalty_sum = 0.0
            for index, entry in enumerate(over_cap):
                path = f"analysis.overCap[{index}]"
                if not isinstance(entry, dict):
                    add_error(errors, "INVALID_OVER_CAP", f"{path} 必须是对象。")
                    continue
                raw_level = entry.get("rawLevel")
                max_level = entry.get("maxLevel")
                over_level = entry.get("overLevel")
                if not all(isinstance(v, int) for v in (raw_level, max_level, over_level)):
                    add_error(errors, "INVALID_OVER_CAP", f"{path}.rawLevel/maxLevel/overLevel 必须是整数。")
                    continue
                if max_level <= 0 or raw_level <= max_level or over_level != raw_level - max_level:
                    add_error(errors, "INVALID_OVER_CAP", f"{path} 溢出等级与 rawLevel/maxLevel 不一致。")
                entry_penalty = entry.get("penalty")
                if not isinstance(entry_penalty, (int, float)) or entry_penalty < 0:
                    add_error(errors, "INVALID_OVER_CAP", f"{path}.penalty 必须是非负数。")
                else:
                    penalty_sum += float(entry_penalty)
            if penalty is not None:
                if not isinstance(penalty, (int, float)) or penalty < 0:
                    add_error(errors, "INVALID_OVER_CAP", "analysis.overCapPenalty 必须是非负数。")
                elif abs(float(penalty) - penalty_sum) > 1e-6:
                    add_error(errors, "INVALID_OVER_CAP", "analysis.overCapPenalty 与溢出条目 penalty 之和不一致。")
    elif penalty is not None and (not isinstance(penalty, (int, float)) or penalty < 0):
        add_error(errors, "INVALID_OVER_CAP", "analysis.overCapPenalty 必须是非负数。")



def validate_native_ids(payload: dict, errors: list[dict]) -> None:
    """Validate optional native game IDs; old v5.0.0 JSON without them stays valid."""
    schema = payload.get("nativeIdSchema")
    if schema is not None and schema != NATIVE_ID_SCHEMA:
        add_error(errors, "INVALID_NATIVE_ID_SCHEMA", f"nativeIdSchema 必须是 {NATIVE_ID_SCHEMA}。")
    native_fields_used = schema is not None
    idx = load_native_indexes()
    art = idx["artian"]

    def check_int(value: object) -> bool:
        return isinstance(value, int) and not isinstance(value, bool)

    def validate_weapon_native(weapon: dict, path: str) -> None:
        nonlocal native_fields_used
        if not isinstance(weapon, dict):
            return
        if "nativeId" in weapon:
            native_fields_used = True
            nid = weapon.get("nativeId")
            tid = weapon.get("weaponTypeId")
            if not check_int(nid) or not check_int(tid):
                add_error(errors, "INVALID_NATIVE_WEAPON_ID", f"{path}.nativeId/weaponTypeId 必须为整数。")
            else:
                record = idx["weapon_by_native"].get((tid, nid))
                if not record:
                    add_error(errors, "UNKNOWN_NATIVE_WEAPON_ID", f"{path}.nativeId={nid} 不存在于武器类型 {tid} 的原生 ID 表。")
                elif check_int(weapon.get("id")) and int(weapon["id"]) != int(record.get("id")):
                    add_error(errors, "NATIVE_WEAPON_ID_MISMATCH",
                              f"{path}.nativeId={nid} 对应数据库 id={record.get('id')}，与 id={weapon.get('id')} 不一致。")
        validate_deco_ids(weapon, path)
        artian = weapon.get("artian")
        if not isinstance(artian, dict,):
            return
        has_native = any(k in artian for k in (
            "performanceType", "productionIds", "reinforcementIds",
            "groupSkillId", "seriesSkillId", "artianSkillType",
        ))
        if not has_native:
            return
        native_fields_used = True
        pt = artian.get("performanceType")
        if pt is not None:
            perf_types = {int(r.get("performanceType")) for r in art["performance_rows"]}
            if not check_int(pt) or int(pt) not in perf_types:
                add_error(errors, "UNKNOWN_ARTIAN_PERFORMANCE_TYPE", f"{path}.artian.performanceType 必须是原生 PERFORMANCE_TYPE 枚举。")
        pids = artian.get("productionIds")
        if pids is not None:
            if not isinstance(pids, list) or len(pids) != 3 or any(not check_int(x) or x not in (1, 2, 3) for x in pids):
                add_error(errors, "INVALID_ARTIAN_PRODUCTION_IDS", f"{path}.artian.productionIds 必须是 3 个 1..3 的原生 BONUS_ID。")
        rids = artian.get("reinforcementIds")
        if rids is not None:
            if not isinstance(rids, list) or len(rids) != 5 or any(not check_int(x) or not 4 <= x <= 16 for x in rids):
                add_error(errors, "INVALID_ARTIAN_REINFORCEMENT_IDS", f"{path}.artian.reinforcementIds 必须是 5 个 4..16 的原生 BONUS_ID。")
        gid, sid, atype = artian.get("groupSkillId"), artian.get("seriesSkillId"), artian.get("artianSkillType")
        if any(v is not None for v in (gid, sid, atype)):
            if not all(check_int(v) for v in (gid, sid, atype)):
                add_error(errors, "INVALID_ARTIAN_SKILL_IDS", f"{path}.artian 的 groupSkillId/seriesSkillId/artianSkillType 必须同时为整数。")
            else:
                row = art["group_by_type"].get(atype)
                if not row or int(row.get("seriesSkillId")) != gid or int(row.get("groupSkillId")) != sid:
                    add_error(errors, "UNKNOWN_ARTIAN_SKILL_IDS",
                              f"{path}.artian 的原生附加技能 ID 组合不在合法表中。")
                elif artian.get("groupSkill") and artian.get("seriesSkill"):
                    if str(row.get("seriesSkillName")) != str(artian.get("groupSkill")) or str(row.get("groupSkillName")) != str(artian.get("seriesSkill")):
                        add_error(errors, "ARTIAN_SKILL_NAME_ID_MISMATCH", f"{path}.artian 的技能名称与原生 ID 不一致。")

    def validate_deco_ids(container: dict, path: str) -> None:
        nonlocal native_fields_used
        if "decoIds" not in container:
            return
        native_fields_used = True
        ids = container.get("decoIds")
        decos = container.get("decos") if isinstance(container.get("decos"), list) else []
        if not isinstance(ids, list) or len(ids) != 3:
            add_error(errors, "INVALID_DECO_IDS", f"{path}.decoIds 必须是长度 3 的数组。")
            return
        for i, did in enumerate(ids):
            name = decos[i] if i < len(decos) else None
            if did is None:
                if name not in (None, ""):
                    add_error(errors, "DECO_ID_MISSING", f"{path}.decoIds[{i}] 为空，但 decos[{i}]={name!r} 非空。")
                continue
            if not check_int(did) or int(did) not in idx["deco_by_id"]:
                add_error(errors, "UNKNOWN_NATIVE_DECO_ID", f"{path}.decoIds[{i}]={did!r} 不存在于原生装饰品表。")
                continue
            if name in (None, ""):
                add_error(errors, "DECO_ID_WITHOUT_NAME", f"{path}.decoIds[{i}]={did} 缺少兼容显示用的 decos[{i}]。")
            elif isinstance(name, str):
                rec = idx["deco_by_id"][int(did)]
                if native_norm(name) != native_norm(rec.get("name")):
                    add_error(errors, "DECO_NAME_ID_MISMATCH",
                              f"{path}.decoIds[{i}]={did}（{rec.get('name')}）与 decos[{i}]={name} 不一致。")

    validate_weapon_native(payload.get("weapon"), "weapon")
    if payload.get("subWeapon") is not None:
        validate_weapon_native(payload.get("subWeapon"), "subWeapon")

    armor = payload.get("armor")
    if isinstance(armor, list):
        for i, piece in enumerate(armor):
            if not isinstance(piece, dict):
                continue
            path = f"armor[{i}]"
            validate_deco_ids(piece, path)
            if "nativeSeriesId" in piece or "nativePartId" in piece:
                native_fields_used = True
                series = piece.get("nativeSeriesId")
                part = piece.get("nativePartId")
                if not check_int(series) or not check_int(part) or not 0 <= part <= 4:
                    add_error(errors, "INVALID_NATIVE_ARMOR_ID", f"{path}.nativeSeriesId/nativePartId 必须为整数（part 0..4）。")
                elif (series, part) not in idx["armor_native_keys"]:
                    add_error(errors, "UNKNOWN_NATIVE_ARMOR_ID", f"{path} 的原生系列/部位 ID 不在防具表中。")
                if check_int(piece.get("part")) and int(piece["part"]) != part:
                    add_error(errors, "ARMOR_PART_ID_MISMATCH", f"{path}.nativePartId={part} 与 part={piece['part']} 不一致。")
    charm = payload.get("charm")
    if isinstance(charm, dict):
        validate_deco_ids(charm, "charm")
        is_random = bool(charm.get("random") or charm.get("isRandom"))
        if not is_random and ("nativeTypeId" in charm or "nativeLevel" in charm):
            native_fields_used = True
            tid, lv = charm.get("nativeTypeId"), charm.get("nativeLevel")
            if not check_int(tid) or not check_int(lv):
                add_error(errors, "INVALID_NATIVE_CHARM_ID", "charm.nativeTypeId/nativeLevel 必须为整数。")
            else:
                rec = idx["charm_by_native"].get((tid, lv))
                if not rec:
                    add_error(errors, "UNKNOWN_NATIVE_CHARM_ID", f"charm 原生护石 ID {tid}/{lv} 不存在。")
                elif check_int(charm.get("id")) and int(charm["id"]) != int(rec.get("id")):
                    add_error(errors, "NATIVE_CHARM_ID_MISMATCH", f"charm.nativeTypeId={tid} 对应数据库 id={rec.get('id')}。")
        refs = charm.get("skillRefs")
        if refs is not None:
            native_fields_used = True
            if not isinstance(refs, list):
                add_error(errors, "INVALID_CHARM_SKILL_REFS", "charm.skillRefs 必须是数组。")
            else:
                names = charm.get("skillNames") if isinstance(charm.get("skillNames"), dict) else {}
                for i, ref in enumerate(refs):
                    if not isinstance(ref, dict) or not check_int(ref.get("id")) or not check_int(ref.get("level")) or ref["level"] <= 0:
                        add_error(errors, "INVALID_CHARM_SKILL_REF", f"charm.skillRefs[{i}] 需要 id/level 正整数。")
                        continue
                    sid, lv = int(ref["id"]), int(ref["level"])
                    canon = idx["skill_by_native"].get(sid)
                    if not canon:
                        add_error(errors, "UNKNOWN_NATIVE_SKILL_ID", f"charm.skillRefs[{i}].id={sid} 不存在于原生技能表。")
                        continue
                    if lv > int(canon["record"].get("maxLevel") or 0):
                        add_error(errors, "CHARM_SKILL_LEVEL_OVER_CAP", f"charm.skillRefs[{i}] 等级 {lv} 超过技能上限。")
                    ref_name = ref.get("name") or canon["name"]
                    if names and ref_name in names and int(names[ref_name]) != lv:
                        add_error(errors, "CHARM_SKILL_REF_MISMATCH", f"charm.skillRefs[{i}] 与 skillNames[{ref_name}] 等级不一致。")

    assignments = payload.get("decoration_assignments")
    if isinstance(assignments, list):
        for i, plan in enumerate(assignments):
            if not isinstance(plan, dict):
                continue
            for j, item in enumerate(plan.get("assignments") or []):
                if not isinstance(item, dict):
                    continue
                deco = item.get("decoration")
                if not isinstance(deco, dict) or deco.get("nativeId") is None:
                    continue
                native_fields_used = True
                did = deco.get("nativeId")
                if not check_int(did) or int(did) not in idx["deco_by_id"]:
                    add_error(errors, "UNKNOWN_NATIVE_DECO_ID", f"decoration_assignments[{i}].assignments[{j}].decoration.nativeId 无效。")
                elif check_int(deco.get("id")) and int(deco["id"]) != did:
                    add_error(errors, "DECO_ASSIGNMENT_ID_MISMATCH", f"decoration_assignments[{i}].assignments[{j}] 的 id/nativeId 不一致。")

def validate_payload(payload: dict, db: dict | None = None, load_db: bool = True) -> tuple[list[dict], list[dict]]:
    # Validation always runs against canonical zh-CN keys.  English display
    # payloads are mapped back on a copy; native IDs and structure stay intact.
    payload = canonicalize_obj(payload)
    errors: list[dict] = []
    warnings: list[dict] = []
    inferred_paths: list[str] = []

    missing_top = REQUIRED_TOP_LEVEL - set(payload)
    if missing_top:
        add_error(errors, "TOP_LEVEL_FIELDS_MISSING", f"缺少顶层字段：{sorted(missing_top)}")
    if payload.get("format") != "wilds-mod-loadout-1":
        add_error(errors, "INVALID_FORMAT", "format 必须是 wilds-mod-loadout-1。")
    if payload.get("version") != 4:
        add_error(errors, "INVALID_VERSION", "当前目标 version 为 4。")

    walk_sources(payload, "$", errors, inferred_paths)
    validate_meta(payload, errors, warnings, inferred_paths)
    validate_search_analysis(payload, errors)
    if db is None and load_db:
        db = load_database()
    if db is None:
        add_warning(warnings, "DATABASE_UNAVAILABLE", "未找到本地派生数据表，跳过装备/孔位/珠子/技能上限核对。")
        return errors, warnings

    totals, slot_sources = validate_equipment(payload, errors, warnings, db)
    validate_assignments(payload, errors, warnings, totals, slot_sources, db)
    validate_skill_caps(totals, errors, db, warnings)
    validate_artian(payload, errors, db)
    validate_native_ids(payload, errors)
    if payload.get("meta", {}).get("ready_to_import") is True:
        add_warning(
            warnings, "DATABASE_SNAPSHOT_CHECKED",
            "已按内置 mhdatalab 快照与 mod v4.7 字段规则校验通过；不要求 REFramework dump，导入前请备份存档并在空槽预览。",
        )
    return errors, warnings


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    path = Path(sys.argv[1])
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({
            "ok": False,
            "errors": [{"code": "INVALID_JSON", "severity": "error", "message": str(exc)}],
            "warnings": [],
        }, ensure_ascii=False, indent=2))
        return 1
    errors, warnings = validate_payload(payload)
    meta_warnings = payload.get("meta", {}).get("warnings", []) if isinstance(payload.get("meta"), dict) else []
    result = {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings + (meta_warnings if isinstance(meta_warnings, list) else []),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())