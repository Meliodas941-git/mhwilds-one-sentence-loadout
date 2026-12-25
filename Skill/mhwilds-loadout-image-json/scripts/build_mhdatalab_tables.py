#!/usr/bin/env python3
"""Build normalized lookup tables from the mhdatalab raw snapshot.

The raw JSON under data/raw/mhdatalab is kept byte-for-byte (original server
structure). This script only derives the normalized tables consumed by
normalize_names.py / enumerate_decorations.py / calculate_skill_points.py /
validate_loadout.py / build_loadout_json.py.

Usage:
  python build_mhdatalab_tables.py

It is idempotent: it overwrites the derived data/*.json and data/sources.json
but never modifies data/raw/mhdatalab.

Provenance / confidence:
  - Every record carries source="mhdatalab", the raw snapshot path, the data
    URL, fetchedAt and verified=true (meaning "parsed from this snapshot").
  - verified=true does NOT mean the numeric id was confirmed against the live
    game or the WildsLoadouts mod. Before importing, cross-check ids with a
    REFramework dump or in-game screen for the exact game/mod version.
  - Genuine missing fields are recorded per record (missingFields) and
    aggregated in data/data_quality.json. The agent must surface those
    warnings to the user instead of silently filling them.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "mhdatalab"
DATA = ROOT / "data"
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
from loadout_defaults import limit_break_slots  # noqa: E402

SITE = "https://mhdatalab.com"
SET_BUILDER = "https://mhdatalab.com/wilds/set-builder"
# Version hashes come from the site's fetchJson directory map.
VERSION_HASH = {
    "decorations": "48c1af2b",
    "skill": "4ded1f13",
    "equipment": "968bef1e",
    "weapon": "bde5b159",
    "item": "494f02ae",
}
# ETag / Last-Modified captured from response headers (HEAD/GET).
HTTP_META = {
    "decorations/decorations.json": {
        "etag": '"48c1af2bffdeb51257daf26b83e42dd2"',
        "lastModified": "Wed, 23 Dec 2026 17:27:51 GMT",
        "compressedBytes": 8671,
    },
    "skill/skills.json": {
        "etag": '"cee7d5bda94e8fee2417d847ffc89a6c"',
        "lastModified": "Wed, 23 Dec 2026 17:27:51 GMT",
        "compressedBytes": 13793,
    },
    "equipment/armor.json": {
        "etag": '"d78373ace3ea56b0589977cab8dbc7be"',
        "lastModified": "Wed, 23 Dec 2026 17:27:51 GMT",
        "compressedBytes": 71528,
    },
    "weapon/gs.json": {
        "etag": '"c3b25149730357667517c9b29f39c491"',
        "lastModified": "Wed, 23 Dec 2026 17:27:51 GMT",
        "compressedBytes": 13879,
    },
}

WEAPON_TYPES = {
    "gs": "大剑", "ls": "太刀", "db": "双刀", "sns": "片手剑",
    "hammer": "大锤", "hh": "狩猎笛", "lance": "长枪", "gl": "铳枪",
    "sa": "斩击斧", "cb": "盾斧", "ig": "操虫棍", "bow": "弓",
    "lbg": "轻弩", "hbg": "重弩",
}

PART_MAP = {
    "head": "head",
    "chest": "body",
    "arm": "arms",
    "waist": "waist",
    "leg": "legs",
    "legs": "legs",
}

STATUS_TYPES = {"poison", "paralysis", "sleep", "blast"}

FETCHED_AT = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def weapon_status_sources(w: dict) -> list[dict]:
    """Collect status delivery methods without inventing an innate status value.

    Melee weapons usually expose status through ``element``. Ranged weapons may
    instead expose poison/paralysis/sleep/blast through coatings or ammo kinds.
    """
    sources: list[dict] = []
    for coating in w.get("coatings") or []:
        if isinstance(coating, dict) and coating.get("type") in STATUS_TYPES:
            sources.append({
                "type": coating.get("type"),
                "delivery": "coating",
                "level": coating.get("level"),
                "capacity": coating.get("capacity"),
                "raw": coating,
            })
    for ammo in w.get("ammo") or []:
        if isinstance(ammo, dict) and ammo.get("kind") in STATUS_TYPES:
            sources.append({
                "type": ammo.get("kind"),
                "delivery": "ammo",
                "level": ammo.get("level"),
                "capacity": ammo.get("capacity"),
                "rapid": ammo.get("rapid"),
                "raw": ammo,
            })
    return sources


def load(rel: str):
    return json.loads((RAW / rel).read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def data_url(rel: str) -> str:
    """Build the versioned URL for a raw file.

    rel is relative to data/raw/mhdatalab, e.g. decorations/decorations.json.
    The directory hash is looked up from the first path segment.
    """
    parts = rel.split("/")
    dir_key = parts[0] if len(parts) > 1 else "decorations"
    # decorations.json sits at db/wilds/decorations/decorations.json
    if dir_key == "decorations":
        dir_key = "decorations"
    v = VERSION_HASH.get(dir_key)
    url = f"{SITE}/db/wilds/{rel}"
    if v:
        url += f"?v={v}"
    return url


def provenance(rel: str) -> dict:
    p = RAW / rel
    meta = HTTP_META.get(rel, {})
    return {
        "source": "mhdatalab",
        "sourceUrl": SET_BUILDER,
        "dataUrl": data_url(rel),
        "rawSnapshot": f"data/raw/mhdatalab/{rel}",
        "fetchedAt": FETCHED_AT,
        "contentEncoding": "br",
        "etag": meta.get("etag"),
        "lastModified": meta.get("lastModified"),
        "compressedBytes": meta.get("compressedBytes"),
        "decompressedBytes": p.stat().st_size if p.exists() else None,
        "sha256": sha256_file(p) if p.exists() else None,
        "verified": True,
        "idPolicy": (
            "数字 id、孔位、技能等级均来自 mhdatalab 原始快照；"
            "导入 WildsLoadouts 前仍建议用 REFramework dump 或实机核对游戏/模组版本。"
        ),
    }


def skill_refs(skills, level_source: str):
    out = []
    for s in skills or []:
        if not isinstance(s, dict):
            continue
        name = s.get("name")
        level = s.get("level")
        item = {
            "name": name,
            "level": level,
            "levelSource": level_source,
            "skillId": s.get("id"),
        }
        if name is None or level is None:
            item["missing"] = ["name" if name is None else "level"]
        out.append(item)
    return out


def split_armor_skills(skills, bonus_skill_ids: set[int], skill_category: dict[int, str | None]):
    """Separate real per-piece skills from series/group bonus markers.

    mhdatalab armor pieces list the series' setBonus / groupBonus skill id
    inside ``skills`` as a marker (level is always 1). Those entries are NOT
    per-piece skills: they must never be added to normal skill totals.
    Gogmazios alpha/beta pieces additionally carry one foreign set marker each
    (e.g. 巨戟龙头盔α -> 白炽龙之脉动), which makes that piece count as one
    piece toward the other series' threshold. Both kinds stay in
    ``bonusMarkers`` so the search can count them without inflating skills.
    """
    regular = []
    markers = []
    for s in skills or []:
        if not isinstance(s, dict):
            continue
        sid = s.get("id")
        category = skill_category.get(sid) if sid is not None else None
        if sid in bonus_skill_ids or category in ("set", "group"):
            markers.append({
                "skillId": sid,
                "rawSkillName": s.get("name"),
                "level": s.get("level"),
                "category": category,
                "role": "series_bonus_marker",
            })
        else:
            regular.append(s)
    return regular, markers


def piece_bonus_markers(markers: list[dict], set_bonus: dict | None, group_bonus: dict | None):
    """Ensure a piece always carries its own set/group marker plus wildcard markers."""
    out = list(markers)
    seen = {m.get("skillId") for m in out}
    for bonus, kind in ((set_bonus, "set"), (group_bonus, "group")):
        if isinstance(bonus, dict) and bonus.get("skillId") is not None and bonus.get("skillId") not in seen:
            out.append({
                "skillId": bonus.get("skillId"),
                "rawSkillName": bonus.get("skillName"),
                "level": 1,
                "category": kind,
                "role": "series_bonus_marker",
            })
            seen.add(bonus.get("skillId"))
    return out


def missing_for(**fields) -> list[str]:
    return [k for k, v in fields.items() if v is None or v == "" or v == []]


def build_decorations():
    raw = load("decorations.json")
    records = []
    missing_summary = {"id": 0, "slotLevel": 0, "rarity": 0, "skillLevel": 0, "skillName": 0}
    for d in raw:
        skills = skill_refs(d.get("skills"), "mhdatalab_decoration_skill")
        for s in skills:
            if s.get("level") is None:
                missing_summary["skillLevel"] += 1
            if not s.get("name"):
                missing_summary["skillName"] += 1
        missing = missing_for(
            id=d.get("id"), slotLevel=d.get("size"), rarity=d.get("rarity")
        )
        if d.get("id") is None:
            missing_summary["id"] += 1
        if d.get("size") is None:
            missing_summary["slotLevel"] += 1
        if d.get("rarity") is None:
            missing_summary["rarity"] += 1
        records.append({
            "name": d.get("name"),
            "id": d.get("id"),
            "slug": None,
            "slotLevel": d.get("size"),
            "rarity": d.get("rarity"),
            "price": d.get("price"),
            "iconColor": d.get("iconColor"),
            "allowedOn": d.get("allowedOn"),
            "skills": skills,
            "description": d.get("description"),
            "missingFields": missing,
            **{k: v for k, v in provenance("decorations.json").items() if k not in ("source",)},
            "source": "mhdatalab",
        })
    payload = {
        "version": "0.3.0",
        "note": (
            "珠子名称、数字 id、孔位(size)、稀有度与技能等级均来自 mhdatalab 原始数据；"
            "双技能珠的每个技能等级为真实值，不再按 Lv1 推断。"
            "枚举候选仍属推测，必须用户确认；id 导入前建议实机/dump 复核。"
        ),
        "count": len(records),
        "dataQuality": {
            "total": len(records),
            "withId": sum(r["id"] is not None for r in records),
            "withSlotLevel": sum(r["slotLevel"] is not None for r in records),
            "withRarity": sum(r["rarity"] is not None for r in records),
            "dualSkill": sum(len(r["skills"]) > 1 for r in records),
            "missing": missing_summary,
            "warnings": [
                {
                    "code": "DATABASE_ID_NOT_GAME_VERIFIED",
                    "severity": "warning",
                    "message": "mhdatalab 提供的数字 id 尚未与当前游戏/模组版本的 REFramework dump 核对；导入前需确认。",
                    "requires_confirmation": True,
                }
            ],
        },
        **provenance("decorations.json"),
        "decorations": records,
    }
    return payload


def build_skills():
    raw = load("skill/skills.json")
    skills: dict[str, dict] = {}
    series: dict[str, dict] = {}
    level_name_index: dict[str, str] = {}

    def add_skill(key: str, entry: dict):
        if key and key not in skills:
            skills[key] = entry

    for s in raw:
        name = s.get("name")
        category = s.get("category")
        levels = []
        for lv in s.get("levels", []) or []:
            levels.append({
                "level": lv.get("level"),
                "name": lv.get("name"),
                "description": lv.get("description"),
                "setPiecesRequired": lv.get("setPiecesRequired"),
            })
        base = {
            "id": s.get("id"),
            "gameId": s.get("gameId"),
            "aliases": [],
            "maxLevel": s.get("maxLevel"),
            "category": category,
            "description": s.get("description"),
            "levels": levels,
            "source": "mhdatalab",
            "verified": True,
            "missingFields": missing_for(maxLevel=s.get("maxLevel")),
        }
        if name:
            add_skill(name, base)

        # 套装/组合技能：截图显示的是每级技能名（如 大力士Ⅰ），
        # 父级名（辟兽之力）是系列名。两者都要能归一化。
        if category in ("set", "group"):
            thresholds = []
            for lv in levels:
                lv_name = lv.get("name")
                req = lv.get("setPiecesRequired")
                if lv_name:
                    level_name_index[lv_name] = name
                    # 每级技能作为独立可匹配条目（maxLevel=1）
                    add_skill(lv_name, {
                        "id": s.get("id"),
                        "gameId": s.get("gameId"),
                        "aliases": [],
                        "maxLevel": 1,
                        "category": category,
                        "description": lv.get("description"),
                        "parentSeries": name,
                        "setPiecesRequired": req,
                        "level": lv.get("level"),
                        "source": "mhdatalab",
                        "verified": True,
                        "missingFields": [],
                    })
                    thresholds.append({
                        "pieces": req,
                        "skill": lv_name,
                        "level": lv.get("level"),
                    })
            if name:
                series[name] = {
                    "id": s.get("id"),
                    "aliases": [lv.get("name") for lv in levels if lv.get("name")],
                    "kind": category,
                    "thresholds": thresholds,
                    "source": "mhdatalab",
                    "verified": True,
                }

    # 合并旧 Kiranico 系列（若 mhdatalab 未覆盖），保留但标记未核实。
    legacy_path = DATA / "legacy_kiranico" / "skills.json"
    legacy_series_count = 0
    if legacy_path.exists():
        legacy = json.loads(legacy_path.read_text(encoding="utf-8"))
        for name, item in (legacy.get("series") or {}).items():
            if name not in series:
                series[name] = {
                    "id": None,
                    "aliases": item.get("aliases", []),
                    "kind": "legacy_kiranico",
                    "thresholds": item.get("thresholds", []),
                    "source": "kiranico_zh",
                    "verified": False,
                    "note": "旧 Kiranico 系列数据，mhdatalab 未提供对应条目；阈值需实机复核。",
                }
                legacy_series_count += 1

    payload = {
        "version": "0.3.0",
        "note": (
            "技能名、maxLevel、各级描述、套装/组合阈值来自 mhdatalab。"
            "set/group 技能的每级名称（如 大力士Ⅰ）已作为独立可匹配条目，"
            "父级系列名（如 辟兽之力）保留在 series。"
        ),
        "count": len(skills),
        "seriesCount": len(series),
        "dataQuality": {
            "totalSkills": len(skills),
            "totalSeries": len(series),
            "setSkills": sum(1 for s in raw if s.get("category") == "set"),
            "groupSkills": sum(1 for s in raw if s.get("category") == "group"),
            "maxLevelNull": sum(1 for s in raw if s.get("maxLevel") is None),
            "legacySeriesMerged": legacy_series_count,
            "warnings": [
                {
                    "code": "SERIES_THRESHOLD_CROSS_CHECK",
                    "severity": "info",
                    "message": "套装/组合阈值来自 mhdatalab；若游戏版本更新导致技能调整，需以实机或 dump 复核。",
                    "requires_confirmation": False,
                }
            ],
        },
        **provenance("skill/skills.json"),
        "skills": skills,
        "series": series,
    }
    return payload


def build_armor():
    raw = load("equipment/armor.json")
    raw_skills = load("skill/skills.json")
    skill_category = {
        s.get("id"): s.get("category") for s in raw_skills if isinstance(s, dict)
    }
    bonus_skill_ids = set()
    for ser in raw:
        for key in ("setBonus", "groupBonus"):
            bonus = ser.get(key)
            if isinstance(bonus, dict) and bonus.get("skillId") is not None:
                bonus_skill_ids.add(bonus.get("skillId"))
    pieces_out = []
    series_out = []
    missing = {"id": 0, "slots": 0, "skills": 0, "part": 0}
    marker_stats = {"piecesWithBonusMarkers": 0, "totalMarkers": 0, "wildcardMarkers": 0}
    for ser in raw:
        series_id = ser.get("id")
        set_bonus = ser.get("setBonus") if isinstance(ser.get("setBonus"), dict) else None
        group_bonus = ser.get("groupBonus") if isinstance(ser.get("groupBonus"), dict) else None
        own_bonus_ids = {
            b.get("skillId") for b in (set_bonus, group_bonus)
            if isinstance(b, dict) and b.get("skillId") is not None
        }
        for p in ser.get("pieces", []) or []:
            part_raw = p.get("partType")
            part = PART_MAP.get(part_raw)
            if part is None:
                missing["part"] += 1
            if p.get("id") is None:
                missing["id"] += 1
            if not p.get("slots"):
                missing["slots"] += 1
            if not p.get("skills"):
                missing["skills"] += 1
            regular_skills, raw_markers = split_armor_skills(
                p.get("skills"), bonus_skill_ids, skill_category
            )
            markers = piece_bonus_markers(raw_markers, set_bonus, group_bonus)
            if markers:
                marker_stats["piecesWithBonusMarkers"] += 1
                marker_stats["totalMarkers"] += len(markers)
                marker_stats["wildcardMarkers"] += sum(
                    1 for m in markers if m.get("skillId") not in own_bonus_ids
                )
            pieces_out.append({
                "name": p.get("name"),
                "id": p.get("id"),
                "slug": None,
                "part": part,
                "partType": part_raw,
                "seriesName": ser.get("setName"),
                "seriesId": series_id,
                "rarity": p.get("rarity"),
                "slots": p.get("slots") or [],
                "slotsTranscended": (
                    limit_break_slots(p.get("slots") or [], p.get("rarity"))
                    if p.get("rarity") in (5, 6) else list(p.get("slots") or [])
                ),
                "skills": skill_refs(regular_skills, "mhdatalab_armor_skill"),
                "bonusMarkers": markers,
                "defenseBase": p.get("defenseBase"),
                "defenseMax": p.get("defenseMax"),
                "resistances": p.get("resistances"),
                "craftCost": p.get("craftCost"),
                "missingFields": missing_for(
                    id=p.get("id"), part=part, name=p.get("name")
                ),
                "source": "mhdatalab",
                "verified": True,
            })
        series_out.append({
            "name": ser.get("setName"),
            "id": series_id,
            "slug": None,
            "rarity": ser.get("rarity"),
            "isOneSet": ser.get("isOneSet"),
            "pieces": [
                {
                    "id": p.get("id"),
                    "name": p.get("name"),
                    "part": PART_MAP.get(p.get("partType")),
                    "slots": p.get("slots") or [],
                    "skills": skill_refs(
                        split_armor_skills(p.get("skills"), bonus_skill_ids, skill_category)[0],
                        "mhdatalab_armor_skill",
                    ),
                    "bonusMarkers": piece_bonus_markers(
                        split_armor_skills(p.get("skills"), bonus_skill_ids, skill_category)[1],
                        set_bonus,
                        group_bonus,
                    ),
                }
                for p in ser.get("pieces", []) or []
            ],
            "setBonus": ser.get("setBonus"),
            "groupBonus": ser.get("groupBonus"),
            "source": "mhdatalab",
            "verified": True,
        })
    payload = {
        "version": "0.4.0",
        "note": (
            "armor 为单件防具（714 件），含真实 id、部位、孔位、技能等级、防御与抗性；"
            "skills 仅保留单件普通技能，mhdatalab 原始 skills 中的套装/组合技能 ID 标记已分离到 "
            "bonusMarkers（不参与普通技能合计）；巨戟龙α/β 的单件额外系列标记（每件各对应另一个系列，"
            "作为该系列 1 件计数）也保留在 bonusMarkers。series 为防具系列及其套装/组合奖励。"
            "孔位为空数组表示该件无孔，不是缺失。"
        ),
        "count": len(pieces_out),
        "seriesCount": len(series_out),
        "dataQuality": {
            "pieces": len(pieces_out),
            "series": len(series_out),
            "piecesWithSlots": sum(1 for x in pieces_out if x["slots"]),
            "piecesWithSkills": sum(1 for x in pieces_out if x["skills"]),
            "bonusMarkers": marker_stats,
            "missing": missing,
            "warnings": [
                {
                    "code": "DATABASE_ID_NOT_GAME_VERIFIED",
                    "severity": "warning",
                    "message": "防具数字 id 来自 mhdatalab；导入前需用 REFramework dump/实机核对。",
                    "requires_confirmation": True,
                }
            ],
        },
        **provenance("equipment/armor.json"),
        "armor": pieces_out,
        "series": series_out,
    }
    return payload


def build_charms():
    # mhdatalab 的 amulets.json 是固定护石；charms.json 是饰品/挂件（仅 id/name/sortId），
    # 不是护石，保留在 raw，不写入 charms 表。
    raw = load("equipment/amulets.json")
    records = []
    for a in raw:
        skills = skill_refs(a.get("skills"), "mhdatalab_amulet_skill")
        records.append({
            "name": a.get("name"),
            "id": a.get("id"),
            "slug": None,
            "rarity": a.get("rarity"),
            "charmLevel": a.get("level"),
            "isRandom": a.get("isRandom"),
            "skills": skills,
            # 固定护石在该数据源中没有 slots 字段；这是“不适用/未提供”，不是解析丢失。
            "slots": None,
            "slotPolicy": "fixed_amulet_no_slots_field",
            "randomSkills": None,
            "description": a.get("description"),
            "upgradeTo": a.get("upgradeTo"),
            "missingFields": [],
            "source": "mhdatalab",
            "verified": True,
        })
    payload = {
        "version": "0.3.0",
        "note": (
            "护石来自 mhdatalab equipment/amulets.json（固定护石，187 条），含真实 id、"
            "技能与等级。固定护石无孔位字段；随机护石的技能池/孔位模板见 "
            "random_charm_rules.json，其 skillPoints 编码尚未完全解码，不能据此自动判定。"
            "equipment/charms.json 是饰品/挂件名称表（170 条），不是护石。"
        ),
        "count": len(records),
        "dataQuality": {
            "total": len(records),
            "withId": sum(r["id"] is not None for r in records),
            "withSkills": sum(bool(r["skills"]) for r in records),
            "fixedWithoutSlotsField": len(records),
            "warnings": [
                {
                    "code": "CHARM_SLOTS_NOT_AVAILABLE",
                    "severity": "info",
                    "message": "固定护石在 mhdatalab 中没有孔位字段；若截图显示护石孔位，需以截图/实机或随机护石规则为准，不要臆造孔位。",
                    "requires_confirmation": False,
                },
                {
                    "code": "RANDOM_CHARM_DECODE_UNVERIFIED",
                    "severity": "warning",
                    "message": "随机护石 skillPoints 的编码未完全确认；随机技能/孔位组合需游戏内或 REFramework dump 核实。",
                    "requires_confirmation": True,
                },
            ],
        },
        **provenance("equipment/amulets.json"),
        "charms": records,
    }
    return payload


def build_random_charm_rules():
    raw = load("equipment/random_amulet_rules.json")
    skill_pools = raw.get("skillPools", {})
    # 给技能池补名称，便于人工核对；不改变原始数值结构。
    skills = {s["id"]: s.get("name") for s in load("skill/skills.json")}
    enriched_pools = {}
    for pid, pool in skill_pools.items():
        entry = dict(pool)
        entry["skills"] = [
            {**sk, "name": sk.get("name") or skills.get(sk.get("id"))}
            for sk in pool.get("skills", [])
        ]
        enriched_pools[pid] = entry
    payload = {
        "version": "0.3.0",
        "note": (
            "随机护石规则原样保留自 mhdatalab（amulets/templates/skillPools/slotLayouts）。"
            "skillPoints 为编码数组，当前未完全确认其与技能 id/等级的对应关系，"
            "不要在未核实前自动解码为具体技能；slotLayouts 已可直接用于孔位模板参考。"
        ),
        "dataUrl": data_url("equipment/random_amulet_rules.json"),
        "rawSnapshot": "data/raw/mhdatalab/equipment/random_amulet_rules.json",
        "fetchedAt": FETCHED_AT,
        "contentEncoding": "br",
        "sha256": sha256_file(RAW / "equipment/random_amulet_rules.json"),
        "skillPools": enriched_pools,
        "slotLayouts": raw.get("slotLayouts"),
        "amulets": raw.get("amulets"),
        "exchanges": raw.get("exchanges"),
        "decodingStatus": "skillPoints_encoding_unverified",
    }
    return payload


def build_weapons():
    records = []
    missing = {"id": 0, "slots": 0, "skills": 0}
    for key, zh in WEAPON_TYPES.items():
        arr = load(f"weapon/{key}.json")
        for w in arr:
            if w.get("id") is None:
                missing["id"] += 1
            if not w.get("slots"):
                missing["slots"] += 1
            if not w.get("skills"):
                missing["skills"] += 1
            records.append({
                "name": w.get("name"),
                "id": w.get("id"),
                "slug": None,
                "weaponType": zh,
                "weaponTypeKey": key,
                "rarity": w.get("rarity"),
                "attack": w.get("attack"),
                "affinity": w.get("affinity"),
                "defense": w.get("defense"),
                "element": w.get("element"),
                "statusSources": weapon_status_sources(w),
                "ammo": w.get("ammo"),
                "coatings": w.get("coatings"),
                "specialAmmo": w.get("specialAmmo"),
                "bowgun": w.get("bowgun"),
                "phial": w.get("phial"),
                "shelling": w.get("shelling"),
                "kinsectLevel": w.get("kinsectLevel"),
                "melodyId": w.get("melodyId"),
                "echoWaveId": w.get("echoWaveId"),
                "echoBubbleId": w.get("echoBubbleId"),
                "slots": w.get("slots") or [],
                "skills": skill_refs(w.get("skills"), "mhdatalab_weapon_skill"),
                "description": w.get("description"),
                "isFinal": w.get("isFinal"),
                "missingFields": missing_for(id=w.get("id"), name=w.get("name")),
                "source": "mhdatalab",
                "verified": True,
            })
    payload = {
        "version": "0.3.0",
        "note": (
            "覆盖 14 种武器类型，含真实 id、孔位、攻击/会心/防御/属性与技能。"
            "武器孔位为空数组表示该武器无孔；武器技能多为派生/属性技能，截图未显示时不要臆造。"
        ),
        "coverage": "14 种武器类型：" + "、".join(WEAPON_TYPES.values()),
        "weaponTypes": WEAPON_TYPES,
        "count": len(records),
        "dataQuality": {
            "total": len(records),
            "withId": sum(r["id"] is not None for r in records),
            "withSlots": sum(bool(r["slots"]) for r in records),
            "withSkills": sum(bool(r["skills"]) for r in records),
            "withStatusSources": sum(bool(r["statusSources"]) for r in records),
            "missing": missing,
            "warnings": [
                {
                    "code": "DATABASE_ID_NOT_GAME_VERIFIED",
                    "severity": "warning",
                    "message": "武器数字 id 来自 mhdatalab；导入前需用 REFramework dump/实机核对。",
                    "requires_confirmation": True,
                }
            ],
        },
        **provenance("weapon/gs.json"),
        "weapons": records,
    }
    # 武器是分类型文件，补充各文件哈希。
    payload["rawFiles"] = {
        f"weapon/{k}.json": {
            "dataUrl": data_url(f"weapon/{k}.json"),
            "sha256": sha256_file(RAW / f"weapon/{k}.json"),
            "decompressedBytes": (RAW / f"weapon/{k}.json").stat().st_size,
            "count": len(load(f"weapon/{k}.json")),
        }
        for k in WEAPON_TYPES
    }
    return payload


def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def build_sources(quality: dict):
    files = [
        "decorations.json",
        "skill/skills.json",
        "skill/skills_detail.json",
        "skill/meal_skills.json",
        "equipment/armor.json",
        "equipment/armor_upgrade.json",
        "equipment/amulets.json",
        "equipment/random_amulet_rules.json",
        "equipment/charms.json",
        "equipment/specialized_tools.json",
        "item/items.json",
    ] + [f"weapon/{k}.json" for k in WEAPON_TYPES]
    current = []
    for rel in files:
        p = RAW / rel
        if not p.exists():
            continue
        meta = HTTP_META.get(rel, {})
        current.append({
            "path": f"data/raw/mhdatalab/{rel}",
            "url": data_url(rel),
            "versionHash": VERSION_HASH.get(rel.split("/")[0]),
            "encoding": "br",
            "etag": meta.get("etag"),
            "lastModified": meta.get("lastModified"),
            "compressedBytes": meta.get("compressedBytes"),
            "decompressedBytes": p.stat().st_size,
            "sha256": sha256_file(p),
            "fetchedAt": FETCHED_AT,
        })
    legacy = None
    legacy_sources = DATA / "legacy_kiranico" / "sources.json"
    if legacy_sources.exists():
        legacy = json.loads(legacy_sources.read_text(encoding="utf-8"))
    return {
        "version": "0.3.0",
        "primarySource": {
            "name": "mhdatalab",
            "setBuilder": SET_BUILDER,
            "baseUrl": SITE,
            "fetchedAt": FETCHED_AT,
            "requestHeaders": {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
                "Accept": "application/json,*/*",
                "Accept-Encoding": "br",
                "Accept-Language": "zh-CN,zh;q=0.9",
            },
            "note": "响应体为 Brotli 压缩，curl --compressed 或等价解压后保存；raw 目录保留服务器原始 JSON 结构。",
        },
        "files": current,
        "dataQualitySummary": quality,
        "supersededSources": legacy,
    }


def main():
    # 备份旧 Kiranico 归一化表（仅首次）。
    legacy_dir = DATA / "legacy_kiranico"
    legacy_dir.mkdir(exist_ok=True)
    for name in ["decorations.json", "skills.json", "armor.json", "charms.json", "weapons.json", "sources.json"]:
        src = DATA / name
        dst = legacy_dir / name
        if src.exists() and not dst.exists():
            dst.write_bytes(src.read_bytes())

    outputs = {
        "decorations.json": build_decorations(),
        "skills.json": build_skills(),
        "armor.json": build_armor(),
        "charms.json": build_charms(),
        "random_charm_rules.json": build_random_charm_rules(),
        "weapons.json": build_weapons(),
    }
    quality = {}
    for name, obj in outputs.items():
        write_json(DATA / name, obj)
        quality[name] = obj.get("dataQuality", {})
        print(f"wrote data/{name}: {obj.get('count', obj.get('seriesCount', ''))}")

    write_json(DATA / "sources.json", build_sources(quality))
    print("wrote data/sources.json")
    print("done at", FETCHED_AT)


if __name__ == "__main__":
    main()
