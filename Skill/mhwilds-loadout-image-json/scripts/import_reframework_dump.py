#!/usr/bin/env python3
"""Merge a REFramework / WildsLoadouts dump into the skill data tables.

Usage:
  python import_reframework_dump.py dump.json [dump2.json ...] [--kind auto|armor|weapon|charm|decoration] [--force] [--report report.json]

设计目标：
- 兼容多种导出结构：顶层数组，或含 armor/weapons/charms/decorations/items/
  equipment 等数组的对象；字段名兼容 name/Name/itemName、id/ID/itemId、
  slots/slotLevels/holes、skills/skillNames 等常见写法。
- 只“补空”，不覆盖已核实字段；加 --force 才会覆盖。
- 按归一化名称匹配；匹配不到则新增（id 可能为 null），并在报告里列出。
- 不执行任何游戏写入，不调用 REFramework；仅做本地 JSON 合并。

注意：不同 REFramework 扫描脚本的字段名可能不同。若报告里大量
unresolved，把原始 dump 的字段结构（脱敏后）发给 Agent，再补适配规则。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

KIND_FILES = {
    "armor": ("armor.json", "armor"),
    "weapon": ("weapons.json", "weapons"),
    "charm": ("charms.json", "charms"),
    "decoration": ("decorations.json", "decorations"),
}
PART_ALIASES = {
    "head": "head", "头盔": "head", "头": "head",
    "body": "body", "胸": "body", "身体": "body", "铠甲": "body",
    "arms": "arms", "腕": "arms", "手": "arms", "臂": "arms",
    "waist": "waist", "腰": "waist",
    "legs": "legs", "腿": "legs", "脚": "legs",
}


def norm(value: str | None) -> str:
    if value is None:
        return ""
    value = str(value).strip().replace("　", "")
    value = re.sub(r"\s+", "", value)
    return value.replace("・", "·").replace("•", "·")


def first_present(obj: dict, keys: list[str]):
    for key in keys:
        if key in obj and obj[key] not in (None, "", []):
            return obj[key]
    return None


def extract_name(item: dict) -> str | None:
    value = first_present(item, ["name", "Name", "itemName", "equipName", "label", "title"])
    return str(value).strip() if value else None


def extract_id(item: dict):
    value = first_present(item, ["id", "ID", "itemId", "equipId", "objectId", "item_id", "equip_id"])
    if isinstance(value, (int, str)) and str(value).strip() != "":
        try:
            return int(value)
        except (TypeError, ValueError):
            return str(value)
    return None


def extract_slots(item: dict) -> list[int] | None:
    raw = first_present(item, ["slots", "slotLevels", "holes", "slot", "holeLevels", "decorations"])
    if raw is None:
        return None
    if isinstance(raw, int):
        return [raw]
    if isinstance(raw, list):
        out = []
        for entry in raw:
            if isinstance(entry, int):
                out.append(entry)
            elif isinstance(entry, dict):
                level = first_present(entry, ["level", "slotLevel", "size", "rank", "value"])
                if isinstance(level, int):
                    out.append(level)
        return out or None
    return None


def extract_skills(item: dict) -> list[dict]:
    raw = first_present(item, ["skills", "skillNames", "skillList", "skill", "skill_points", "skillPoints"])
    if raw is None:
        return []
    if isinstance(raw, dict):
        raw = [{"name": k, "level": v} for k, v in raw.items()]
    if isinstance(raw, str):
        raw = [raw]
    result = []
    for entry in raw:
        if isinstance(entry, str):
            result.append({"name": entry, "level": None})
        elif isinstance(entry, dict):
            name = first_present(entry, ["name", "skillName", "label", "id"])
            level = first_present(entry, ["level", "points", "value", "rank"])
            if name:
                result.append({"name": str(name), "level": level if isinstance(level, int) else None})
    return result


def extract_part(item: dict) -> str | None:
    raw = first_present(item, ["part", "slot", "equipType", "type", "category", "bodyPart"])
    if raw is None:
        return None
    text = norm(str(raw)).lower()
    for alias, canonical in PART_ALIASES.items():
        if alias in text:
            return canonical
    return None


CONTAINER_KEYS = {
    "armor": ["armor", "armors", "armorSet", "equipment", "equipments"],
    "weapon": ["weapons", "weapon", "mainWeapon", "subWeapon", "equipment", "equipments"],
    "charm": ["charms", "charm", "equipment", "equipments"],
    "decoration": ["decorations", "deco", "jewels", "equipment", "equipments"],
}


def looks_like_item(obj: dict) -> bool:
    return bool(extract_name(obj)) and (
        extract_id(obj) is not None or extract_slots(obj) is not None or extract_skills(obj)
    )


def collect_items(payload):
    """Yield (item_dict, container_hint) for every recognizable item."""
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                yield item, "root"
        return
    if not isinstance(payload, dict):
        return
    # 顶层本身就是单个装备对象
    if looks_like_item(payload):
        yield payload, "root-object"
    for key, value in payload.items():
        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    yield item, key
        elif isinstance(value, dict) and looks_like_item(value):
            yield value, key


def classify(item: dict, hint: str) -> str | None:
    """Return armor/weapon/charm/decoration, or None when uncertain."""
    explicit = first_present(item, ["type", "kind", "category", "equipType", "itemType"])
    if explicit:
        text = norm(str(explicit)).lower()
        for kind in ("decoration", "charm", "armor", "weapon"):
            if kind in text or {"deco": "decoration", "jewel": "decoration"}.get(text, "") == kind:
                return kind
    name = extract_name(item) or ""
    if "珠" in name:
        return "decoration"
    if "护石" in name:
        return "charm"
    if extract_part(item):
        return "armor"
    if hint in CONTAINER_KEYS["armor"]:
        return "armor"
    if hint in CONTAINER_KEYS["weapon"]:
        return "weapon"
    if hint in CONTAINER_KEYS["charm"]:
        return "charm"
    if hint in CONTAINER_KEYS["decoration"]:
        return "decoration"
    return None


def merge_into_table(table: dict, kind: str, items: list[dict], source_file: str,
                     force: bool, report: dict) -> None:
    list_key = KIND_FILES[kind][1]
    rows = table.setdefault(list_key, [])
    index = {norm(row.get("name")): row for row in rows if isinstance(row, dict) and row.get("name")}

    for raw in items:
        if not isinstance(raw, dict):
            continue
        name = extract_name(raw)
        if not name:
            report["skipped_no_name"].append({"source": source_file, "keys": list(raw.keys())[:8]})
            continue
        key = norm(name)
        existing = index.get(key)
        record = existing or {"name": name}
        changes = []

        def fill(field: str, value, *, overwrite: bool = False):
            if value is None:
                return
            if record.get(field) in (None, "", []):
                record[field] = value
                changes.append(field)
            elif overwrite and record.get(field) != value:
                record[field] = value
                changes.append(field)

        fill("id", extract_id(raw), overwrite=force)
        fill("slots", extract_slots(raw), overwrite=force)
        skills = extract_skills(raw)
        if skills:
            # 技能按名称合并，保留已有等级
            merged_skills = {norm(s.get("name")): s for s in record.get("skills", []) if isinstance(s, dict)}
            for s in skills:
                sk = merged_skills.get(norm(s.get("name")))
                if sk is None:
                    merged_skills[norm(s["name"])] = s
                    changes.append("skills")
                elif s.get("level") is not None and (sk.get("level") is None or force):
                    sk["level"] = s["level"]
                    changes.append("skills.level")
            record["skills"] = list(merged_skills.values())
        if kind == "armor":
            part = extract_part(raw)
            if part:
                fill("part", part, overwrite=force)
        if kind == "weapon":
            fill("weaponType", first_present(raw, ["weaponType", "type", "category"]), overwrite=force)
        if kind == "charm":
            fill("randomSkills", first_present(raw, ["randomSkills", "random_skills"]), overwrite=force)

        record.setdefault("source", "reframework_dump")
        record.setdefault("sourceFile", source_file)
        record["lastImportedAt"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        record["verified"] = True

        if existing is None:
            rows.append(record)
            index[key] = record
            report["added"].append({"kind": kind, "name": name, "id": record.get("id"), "fields": changes})
        elif changes:
            report["updated"].append({"kind": kind, "name": name, "fields": changes})
        else:
            report["unchanged"].append({"kind": kind, "name": name})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dumps", nargs="+")
    ap.add_argument("--kind", choices=["auto", "armor", "weapon", "charm", "decoration"], default="auto")
    ap.add_argument("--force", action="store_true", help="覆盖已有非空字段（默认只补空）")
    ap.add_argument("--report", default="")
    args = ap.parse_args()

    data_dir = Path(__file__).resolve().parent.parent / "data"
    report = {
        "added": [], "updated": [], "unchanged": [],
        "skipped_no_name": [], "unclassified": [], "files": [],
    }
    tables: dict[str, dict] = {}

    def table_for(kind: str) -> dict:
        if kind not in tables:
            table_file, list_key = KIND_FILES[kind]
            if (data_dir / table_file).exists():
                tables[kind] = json.loads((data_dir / table_file).read_text(encoding="utf-8"))
            else:
                tables[kind] = {"version": "0.3.0", list_key: []}
        return tables[kind]

    for dump_path in args.dumps:
        path = Path(dump_path)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            report["files"].append({"file": str(path), "error": str(exc)})
            continue

        for item, hint in collect_items(payload):
            kind = args.kind if args.kind != "auto" else classify(item, hint)
            if kind is None:
                report["unclassified"].append({
                    "source": path.name,
                    "name": extract_name(item),
                    "hint": hint,
                    "keys": list(item.keys())[:12],
                })
                continue
            merge_into_table(table_for(kind), kind, [item], path.name, args.force, report)

    for kind, table in tables.items():
        table["version"] = "0.3.0"
        table["lastImportedAt"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        table_file, _ = KIND_FILES[kind]
        (data_dir / table_file).write_text(
            json.dumps(table, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    if args.report:
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: len(v) for k, v in report.items() if isinstance(v, list)}, ensure_ascii=False))
    if report["skipped_no_name"] or report["unclassified"]:
        print("WARNING: 存在未识别条目，见报告 skipped_no_name / unclassified", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
