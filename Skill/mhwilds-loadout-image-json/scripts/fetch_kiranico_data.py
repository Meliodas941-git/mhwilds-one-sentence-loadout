#!/usr/bin/env python3
"""Fetch and parse Kiranico Chinese database pages into skill data tables.

This script is intentionally stdlib-only. It produces:
  data/decorations.json   珠子名称 / 孔位 / 技能（等级由名称与描述推断）
  data/skills.json        技能名、别名、已核实上限；未核实上限保持 null
  data/charms.json        护石名称与描述中的技能（随机属性/等级需游戏内核对）
  data/armor.json         防具系列名称（单件孔位/技能仍需详情页或 REFramework dump）
  data/weapons.json       已抓取的武器名称（当前仅大剑分类，见 coverage）
  data/sources.json       来源 URL、抓取时间、原始页面 sha256

重要边界：
- Kiranico 列表页不提供游戏内数字物品 ID，所有 id 一律为 null。
- 珠子技能等级：单技能珠由名称中的 Ⅰ/Ⅱ/Ⅲ 推断；双技能珠描述只给技能名，
  两个技能均按 Lv1 记录，confidence=inferred_name_rule，需游戏内复核。
- 护石的随机技能、等级、孔位、稀有度无法从列表页获得，保持 null。
- 防具单件的孔位/技能、武器的孔位/属性同样需要详情页或 REFramework 扫描。

Usage:
  python fetch_kiranico_data.py                 # 下载并解析（需要网络）
  python fetch_kiranico_data.py --html-dir /tmp # 离线解析已下载的页面
  python fetch_kiranico_data.py --only decorations,skills
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://mhwilds.kiranico.com/zh/data"
PAGES = {
    "decorations": f"{BASE}/decorations",
    "skills": f"{BASE}/skills",
    "charms": f"{BASE}/charms",
    "armor-series": f"{BASE}/armor-series",
    "weapons": f"{BASE}/weapons",
}
# 武器页默认只返回大剑分类；其他武器类型的 URL 需从页面筛选器获取后用
# --url 或扩展 WEAPON_TYPE_URLS 补充，不要凭猜测拼接。
WEAPON_TYPE_LABEL = "大剑（列表页默认分类）"

ROMAN = {"Ⅰ": 1, "Ⅱ": 2, "Ⅲ": 3, "I": 1, "II": 2, "III": 3}

ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
LINK_RE = re.compile(
    r'href="/zh/data/([a-z0-9-]+)/([a-z0-9-]+)"[^>]*>\s*<span>([^<]+)</span>',
    re.S,
)
ANY_LINK_RE = re.compile(
    r'href="/zh/data/([a-z0-9-]+)/([a-z0-9-]+)"[^>]*>\s*<span>([^<]+)</span>',
    re.S,
)
TAG_RE = re.compile(r"<[^>]+>")


def strip_tags(html: str) -> str:
    text = TAG_RE.sub("", html)
    return re.sub(r"\s+", "", text)


def fetch(url: str, cache_dir: Path) -> tuple[str, str]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    slug = url.rstrip("/").split("/")[-1]
    cache = cache_dir / f"{slug}.html"
    if cache.exists() and cache.stat().st_size > 1000:
        return cache.read_text(encoding="utf-8", errors="ignore"), cache
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
    cache.write_bytes(raw)
    return raw.decode("utf-8", errors="ignore"), cache


def parse_rows(html: str) -> list[list[str]]:
    """Return each table row as a list of cell texts."""
    rows = []
    for row in ROW_RE.findall(html):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if not cells:
            continue
        rows.append([strip_tags(c) for c in cells])
    return rows


def parse_linked_names(html: str, section: str) -> list[dict]:
    """Extract (slug, name) pairs from /zh/data/<section>/<slug> links."""
    out = []
    for m in ANY_LINK_RE.finditer(html):
        if m.group(1) != section:
            continue
        out.append({"slug": m.group(2), "name": m.group(3).strip()})
    # de-dupe by slug, keep first occurrence
    seen = set()
    unique = []
    for item in out:
        if item["slug"] in seen:
            continue
        seen.add(item["slug"])
        unique.append(item)
    return unique


def split_skill_text(desc: str) -> list[str]:
    """'发动攻击守势技能和火属性攻击强化技能的装饰品。' -> ['攻击守势','火属性攻击强化']"""
    text = desc.strip()
    text = re.sub(r"^发动", "", text)
    text = re.sub(r"技能的装饰品。?$", "", text)
    if not text:
        return []
    parts = re.split(r"和|、", text)
    result = []
    for p in parts:
        p = p.strip()
        p = re.sub(r"技能$", "", p)  # 每个技能名后的“技能”字样
        if p:
            result.append(p)
    return result


def parse_slot(name: str) -> int | None:
    m = re.search(r"【\s*(\d+)\s*】", name)
    return int(m.group(1)) if m else None


def parse_roman_level(name: str) -> int | None:
    # 名称中【孔位】之前的罗马数字表示单技能珠等级，如 攻击珠Ⅱ【2】
    head = re.split(r"【", name)[0]
    for token, level in ROMAN.items():
        if token in head:
            return level
    return None


def parse_decorations(html: str, source_url: str, fetched_at: str) -> list[dict]:
    result = []
    for raw_row in ROW_RE.findall(html):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", raw_row, re.S)
        if len(cells) < 2:
            continue
        name = strip_tags(cells[0]).strip()
        desc = strip_tags(cells[1]).strip()
        if "珠" not in name:
            continue
        skills = split_skill_text(desc)
        if not skills:
            continue
        slot = parse_slot(name)
        roman = parse_roman_level(name)
        skill_entries = []
        for idx, skill_name in enumerate(skills):
            if len(skills) == 1:
                level = roman if roman is not None else 1
                level_source = "name_roman" if roman is not None else "default_single_jewel"
            else:
                # 双技能珠描述不写等级；按公开数据库常见规则记 Lv1，需复核
                level = 1
                level_source = "dual_jewel_default_lv1"
            skill_entries.append({
                "name": skill_name,
                "level": level,
                "levelSource": level_source,
            })
        slug_m = re.search(r'href="/zh/data/decorations/([a-z0-9-]+)"', raw_row)
        result.append({
            "name": name,
            "id": None,
            "slug": slug_m.group(1) if slug_m else None,
            "slotLevel": slot,
            "rarity": None,
            "skills": skill_entries,
            "description": desc,
            "source": "kiranico_zh",
            "sourceUrl": source_url,
            "fetchedAt": fetched_at,
            "verified": False,
        })
    return result


def parse_skills(html: str, source_url: str, fetched_at: str) -> dict[str, dict]:
    """Return canonical skill -> {aliases, maxLevel, category, source...}."""
    skills: dict[str, dict] = {}
    for row in parse_rows(html):
        if len(row) < 2:
            continue
        name = row[0].strip()
        desc = row[1].strip()
        if not name or name in {"技能名称", "名称"}:
            continue
        skills[name] = {
            "aliases": [name],
            "maxLevel": None,
            "category": None,
            "description": desc,
            "source": "kiranico_zh",
            "sourceUrl": source_url,
            "fetchedAt": fetched_at,
            "verified": False,
        }
    return skills


def parse_charms(html: str, source_url: str, fetched_at: str) -> list[dict]:
    result = []
    for raw_row in ROW_RE.findall(html):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", raw_row, re.S)
        if len(cells) < 2:
            continue
        name = strip_tags(cells[0]).strip()
        desc = strip_tags(cells[1]).strip()
        if "护石" not in name:
            continue
        skills = [{"name": s, "level": None, "levelSource": "unknown"}
                  for s in split_skill_text(desc)]
        slug_m = re.search(r'href="/zh/data/charms/([a-z0-9-]+)"', raw_row)
        result.append({
            "name": name,
            "id": None,
            "slug": slug_m.group(1) if slug_m else None,
            "rarity": None,
            "skills": skills,
            "slots": None,
            "randomSkills": None,
            "description": desc,
            "source": "kiranico_zh",
            "sourceUrl": source_url,
            "fetchedAt": fetched_at,
            "verified": False,
        })
    return result


def parse_armor_series(html: str, source_url: str, fetched_at: str) -> list[dict]:
    items = parse_linked_names(html, "armor-series")
    return [{
        "name": it["name"],
        "id": None,
        "slug": it["slug"],
        "pieces": [],
        "source": "kiranico_zh",
        "sourceUrl": source_url,
        "fetchedAt": fetched_at,
        "verified": False,
        "note": "仅系列名称；单件装备名、孔位、技能需详情页或 REFramework dump 补全。",
    } for it in items]


def parse_weapons(html: str, source_url: str, fetched_at: str) -> list[dict]:
    items = parse_linked_names(html, "weapons")
    return [{
        "name": it["name"],
        "id": None,
        "slug": it["slug"],
        "weaponType": WEAPON_TYPE_LABEL,
        "rarity": None,
        "slots": None,
        "skills": [],
        "source": "kiranico_zh",
        "sourceUrl": source_url,
        "fetchedAt": fetched_at,
        "verified": False,
        "note": "列表页仅含默认武器分类；其他分类需从页面筛选器获取 URL 后补充。",
    } for it in items]


def load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def merge_skills(existing: dict, fetched: dict) -> tuple[dict, list[str]]:
    """Keep screenshot-verified maxLevel/category; add new names with null caps."""
    merged = dict(existing)
    added = []
    for name, info in fetched.items():
        if name in merged:
            cur = merged[name]
            # 保留已核实的 maxLevel/category/aliases，只补描述与来源
            cur.setdefault("aliases", [name])
            if name not in cur["aliases"]:
                cur["aliases"].append(name)
            cur.setdefault("description", info.get("description"))
            cur.setdefault("source", info.get("source"))
            cur.setdefault("sourceUrl", info.get("sourceUrl"))
            cur.setdefault("fetchedAt", info.get("fetchedAt"))
        else:
            merged[name] = info
            added.append(name)
    return merged, added


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="【已弃用】Kiranico 抓取脚本，仅用于历史审计。当前数据源为 mhdatalab。")
    ap.add_argument("--html-dir", default="", help="离线 HTML 缓存目录（默认 data/sources/html）")
    ap.add_argument("--only", default="", help="逗号分隔：decorations,skills,charms,armor-series,weapons")
    ap.add_argument("--allow-legacy-overwrite", action="store_true",
                    help="确认要覆盖当前 mhdatalab 派生表时才加；默认拒绝运行")
    args = ap.parse_args()

    data_dir = Path(__file__).resolve().parent.parent / "data"

    # 安全护栏：v0.3.0 起主来源是 mhdatalab，默认禁止旧脚本覆盖派生表。
    sources_path = data_dir / "sources.json"
    if sources_path.exists() and not args.allow_legacy_overwrite:
        try:
            primary = json.loads(sources_path.read_text(encoding="utf-8")).get("primarySource", {})
            if isinstance(primary, dict) and primary.get("name") == "mhdatalab":
                print(
                    "已拒绝运行：当前 data/ 是 mhdatalab 派生表，Kiranico 数据有已知错误，"
                    "覆盖会回退数据质量。\n"
                    "旧表已备份在 data/legacy_kiranico/。如确需重新抓取 Kiranico 做审计，"
                    "请显式加 --allow-legacy-overwrite（建议先备份 data/）。",
                    file=sys.stderr,
                )
                return 2
        except (json.JSONDecodeError, OSError):
            pass

    cache_dir = Path(args.html_dir) if args.html_dir else data_dir / "sources" / "html"
    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    only = set(x.strip() for x in args.only.split(",") if x.strip())

    sources_manifest = load_json(data_dir / "sources.json", {"version": "0.2.0", "pages": {}})
    summary = {}

    def page(name: str):
        if only and name not in only:
            return None, None, None
        html, cache_path = fetch(PAGES[name], cache_dir)
        sha = hashlib.sha256(Path(cache_path).read_bytes()).hexdigest()
        sources_manifest["pages"][name] = {
            "url": PAGES[name],
            "fetchedAt": fetched_at,
            "sha256": sha,
            "cacheFile": str(Path(cache_path).relative_to(data_dir.parent)) if cache_path.is_relative_to(data_dir.parent) else cache_path.name,
        }
        return html, PAGES[name], fetched_at

    if not only or "decorations" in only:
        html, url, ts = page("decorations")
        if html is not None:
            decos = parse_decorations(html, url, ts)
            write_json(data_dir / "decorations.json", {
                "version": "0.2.0",
                "note": "珠子名称/孔位/技能来自 Kiranico 中文列表页；id、稀有度未提供，保持 null。双技能珠等级按 Lv1 推断，需游戏内复核。",
                "source": "kiranico_zh",
                "sourceUrl": url,
                "fetchedAt": ts,
                "count": len(decos),
                "decorations": decos,
            })
            summary["decorations"] = len(decos)
            summary["_deco_skills"] = sorted({
                s["name"] for d in decos for s in d["skills"]
            })

    if not only or "skills" in only:
        html, url, ts = page("skills")
        if html is not None:
            fetched_skills = parse_skills(html, url, ts)
            # 珠子/护石描述里出现、但技能列表页未单列的名称，也作为名称种子并入
            for deco in summary.get("_deco_skills", []):
                fetched_skills.setdefault(deco, {
                    "aliases": [deco],
                    "maxLevel": None,
                    "category": None,
                    "description": None,
                    "source": "kiranico_decoration_description",
                    "sourceUrl": PAGES["decorations"],
                    "fetchedAt": ts,
                    "verified": False,
                })
            existing_doc = load_json(data_dir / "skills.json", {"skills": {}, "series": {}})
            merged, added = merge_skills(existing_doc.get("skills", {}), fetched_skills)
            existing_doc["version"] = "0.2.0"
            existing_doc["note"] = (
                "maxLevel 仅在截图/实机核实后填写；Kiranico 列表页不提供技能上限，"
                "未核实项保持 null。series 为系列技能，阈值需实机复核。"
            )
            existing_doc["skills"] = merged
            write_json(data_dir / "skills.json", existing_doc)
            summary["skills_total"] = len(merged)
            summary["skills_added"] = len(added)

    if not only or "charms" in only:
        html, url, ts = page("charms")
        if html is not None:
            charms = parse_charms(html, url, ts)
            write_json(data_dir / "charms.json", {
                "version": "0.2.0",
                "note": "护石名称与描述技能来自 Kiranico；随机技能、等级、孔位、稀有度、id 需游戏内/Charm Editor/REFramework dump 补全。",
                "source": "kiranico_zh",
                "sourceUrl": url,
                "fetchedAt": ts,
                "count": len(charms),
                "charms": charms,
            })
            summary["charms"] = len(charms)

    if not only or "armor-series" in only:
        html, url, ts = page("armor-series")
        if html is not None:
            series = parse_armor_series(html, url, ts)
            armor_doc = load_json(data_dir / "armor.json", {"armor": []})
            armor_doc["version"] = "0.2.0"
            armor_doc["note"] = (
                "armor 为单件装备（id/孔位/技能需详情页或 REFramework dump）；"
                "series 为 Kiranico 防具系列名称种子，仅用于名称归一化，不代表单件孔位。"
            )
            armor_doc["series"] = series
            write_json(data_dir / "armor.json", armor_doc)
            summary["armor_series"] = len(series)

    if not only or "weapons" in only:
        html, url, ts = page("weapons")
        if html is not None:
            weapons = parse_weapons(html, url, ts)
            write_json(data_dir / "weapons.json", {
                "version": "0.2.0",
                "note": "当前仅抓取 Kiranico 武器列表默认分类（大剑）；其他武器类型需补 URL。id/孔位/属性需详情页或 REFramework dump。",
                "source": "kiranico_zh",
                "sourceUrl": url,
                "fetchedAt": ts,
                "coverage": WEAPON_TYPE_LABEL,
                "count": len(weapons),
                "weapons": weapons,
            })
            summary["weapons"] = len(weapons)

    # 终态补全：护石描述中的技能名若未进入技能表，也作为名称种子并入
    skills_path = data_dir / "skills.json"
    if skills_path.exists() and not only:
        doc = load_json(skills_path, {"skills": {}, "series": {}})
        before = len(doc.get("skills", {}))
        charm_names = set()
        charm_path = data_dir / "charms.json"
        if charm_path.exists():
            for c in load_json(charm_path, {"charms": []}).get("charms", []):
                for s in c.get("skills", []):
                    charm_names.add(s["name"])
        for name in charm_names:
            doc["skills"].setdefault(name, {
                "aliases": [name],
                "maxLevel": None,
                "category": None,
                "description": None,
                "source": "kiranico_charm_description",
                "sourceUrl": PAGES["charms"],
                "fetchedAt": fetched_at,
                "verified": False,
            })
        if len(doc.get("skills", {})) != before:
            write_json(skills_path, doc)
            summary["skills_total"] = len(doc["skills"])

    summary.pop("_deco_skills", None)
    sources_manifest["updatedAt"] = fetched_at
    write_json(data_dir / "sources.json", sources_manifest)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
