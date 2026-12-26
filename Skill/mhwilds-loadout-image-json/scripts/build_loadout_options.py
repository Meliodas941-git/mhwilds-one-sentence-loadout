#!/usr/bin/env python3
"""Build 3-5 latest loadout options and export a chosen option instantly.

Two modes:
  1. Build:  python build_loadout_options.py bundle.json --output-dir out/latest_pack
     Runs the normal search -> review -> export -> validate pipeline for every
     option, in parallel, and pre-builds option_01.json ... option_05.json.
  2. Select: python build_loadout_options.py --pack-dir out/latest_pack --select 2
     Copies the already validated option JSON to an export path (no search is
     re-run, so selecting an option takes well under a second).

Bundle format (JSON):
{
  "query": "双刀最新配装",
  "researchedAt": "2026-12-26",
  "searchWindowDays": 30,
  "options": [
    {
      "name": "龙属性双刀 · 属性会心流",
      "source": {"platform": "B站", "title": "...", "url": "https://...", "published": "2026-12-24"},
      "note": "参考近期分享思路，用本地快照生成校验",
      "request": { ... normal build_loadout_search request ... }
    }
  ]
}
"""
from __future__ import annotations

import argparse
import concurrent.futures
import copy
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from display_i18n import is_english, load_skills_meta_en, normalize_lang

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
DATA_DIR = SKILL_ROOT / "data"
SEARCH_SCRIPT = SCRIPT_DIR / "build_loadout_search.py"
EXPORT_SCRIPT = SCRIPT_DIR / "build_loadout_json.py"
VALIDATE_SCRIPT = SCRIPT_DIR / "validate_loadout.py"

SKILL_VERSION = "0.5.4-test.17"
OPTIONS_FORMAT = "mhwilds-loadout-options-1"
MIN_OPTIONS = 3
MAX_OPTIONS = 5
CONFIRMATION_FORMAT = "mhwilds-loadout-confirmation-1"


class OptionsError(Exception):
    """Raised when a bundle or an existing option pack is invalid."""


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def clean_display_name(value: Any) -> str:
    """Remove a leading sequence ordinal such as '01_' or '2. '."""
    text = str(value or "").strip()
    cleaned = re.sub(r"^\s*\d+\s*(?:(?:[_\-\s、:：·]+)|(?:\.(?!\d)))\s*", "", text)
    return cleaned.strip() or text


def safe_filename(value: str, fallback: str = "loadout") -> str:
    text = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", str(value or "")).strip(" ._")
    text = re.sub(r"\s+", "_", text)
    return (text[:48] or fallback)


def python_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def run_python(script: Path, args: list[str], timeout: int = 300) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=str(SKILL_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=python_env(),
        timeout=timeout,
    )


def normalize_source(raw: Any, index: int) -> dict[str, Any]:
    if isinstance(raw, dict):
        source = {k: v for k, v in raw.items() if v not in (None, "")}
    elif raw:
        source = {"note": str(raw)}
    else:
        source = {}
    source.setdefault("platform", "未注明")
    source["optionIndex"] = index
    return source


def enrich_request(raw_request: Any, option_name: str, source: dict[str, Any], researched_at: str) -> dict[str, Any]:
    if not isinstance(raw_request, dict):
        raise OptionsError(f"方案「{option_name}」的 request 必须是 JSON 对象")
    request = copy.deepcopy(raw_request)
    request["name"] = clean_display_name(option_name)

    research = request.get("research")
    research = copy.deepcopy(research) if isinstance(research, dict) else {}
    sources = list(research.get("sources") or [])
    if source.get("url") or source.get("title") or source.get("note"):
        src = dict(source)
        src.pop("optionIndex", None)
        if researched_at and not src.get("retrievedAt"):
            src["retrievedAt"] = researched_at
        sources.append(src)
    if sources:
        research["sources"] = sources
        research["enabled"] = True
    request["research"] = research
    return request


def load_skills_meta() -> dict[str, Any]:
    return read_json(DATA_DIR / "skills.json").get("skills", {})


def summarize_skills(
    skill_totals: dict[str, Any],
    skills_meta: dict[str, Any],
    lang: str = "zh",
) -> tuple[list[dict[str, Any]], dict[str, int], str]:
    rows: list[dict[str, Any]] = []
    effective: dict[str, int] = {}
    for name, raw_value in (skill_totals or {}).items():
        try:
            raw_level = int(raw_value)
        except (TypeError, ValueError):
            continue
        if raw_level <= 0:
            continue
        max_level = int((skills_meta.get(name) or {}).get("maxLevel") or 0)
        effective_level = min(raw_level, max_level) if max_level > 0 else raw_level
        if effective_level <= 0:
            continue
        effective[name] = effective_level
        rows.append({
            "name": name,
            "level": effective_level,
            "maxLevel": max_level or effective_level,
            "rawLevel": raw_level,
        })
    rows.sort(key=lambda row: (-row["level"], row["name"]))
    if is_english(lang):
        text = ", ".join(f"{row['name']} Lv. {row['level']}" for row in rows)
    else:
        text = "、".join(f"{row['name']}{row['level']}" for row in rows)
    return rows, effective, text


def warning_codes(warnings: Any) -> list[str]:
    codes: list[str] = []
    if not isinstance(warnings, list):
        return codes
    for item in warnings:
        if isinstance(item, dict):
            code = item.get("code") or item.get("severity")
        else:
            text = str(item)
            code = text.split(":", 1)[0].strip() if ":" in text else text.strip()
        if code and code not in codes:
            codes.append(code)
    return codes


def core_signature(doc: dict[str, Any]) -> str:
    """Signature of core equipment; deco-only changes are not separate builds."""
    weapon = doc.get("weapon") or {}
    artian = weapon.get("artian") or {}
    charm = doc.get("charm") or {}
    payload = {
        "weapon": weapon.get("id") or weapon.get("name"),
        "artian": {
            "performance": artian.get("performance"),
            "groupSkill": artian.get("groupSkill"),
            "seriesSkill": artian.get("seriesSkill"),
            "reinforcement": artian.get("reinforcement") or [],
        },
        "armor": [piece.get("id") or piece.get("name") for piece in (doc.get("armor") or [])],
        "charm": {
            "id": charm.get("id"),
            "name": charm.get("name"),
            "skills": sorted((charm.get("skillNames") or {}).items()),
        },
    }
    return hashlib.sha1(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def build_one_option(
    index: int,
    option: dict[str, Any],
    pack_dir: Path,
    researched_at: str,
    skills_meta: dict[str, Any],
    propose_only: bool = False,
    lang: str = "zh",
) -> dict[str, Any]:
    started = time.perf_counter()
    name = clean_display_name(option.get("name") or f"方案{index}")
    source = normalize_source(option.get("source"), index)
    result: dict[str, Any] = {
        "originalIndex": index,
        "name": name,
        "source": {k: v for k, v in source.items() if k != "optionIndex"},
        "note": option.get("note") or "",
        "valid": False,
        "status": "proposed" if propose_only else "exported",
        "awaitingConfirmation": propose_only,
        "errors": [],
        "warnings": [],
        "reviewJson": "",
        "json": "",
        "sha256": "",
    }

    try:
        request = enrich_request(option.get("request"), name, source, researched_at)
    except OptionsError as exc:
        result["errors"].append(str(exc))
        return result

    req_rel = Path("requests") / f"option_{index:02d}_request.json"
    search_rel = Path("search") / f"option_{index:02d}_search.json"
    review_rel = Path("review") / f"option_{index:02d}"
    final_rel = Path(f"option_{index:02d}.json")
    write_json(pack_dir / req_rel, request)

    try:
        proc = run_python(SEARCH_SCRIPT, [
            str(pack_dir / req_rel),
            "--output", str(pack_dir / search_rel),
            "--export-review-dir", str(pack_dir / review_rel),
            "--review-limit", "1",
            "--lang", lang,
        ])
    except subprocess.TimeoutExpired:
        result["errors"].append("SEARCH_TIMEOUT: 配装搜索超时")
        return result
    if proc.returncode != 0 or not (pack_dir / search_rel).exists():
        detail = (proc.stderr or proc.stdout or "").strip()[-800:]
        result["errors"].append(f"SEARCH_FAILED: {detail or '搜索脚本失败'}")
        return result

    review_files = sorted((pack_dir / review_rel).glob("review_01_*.json"))
    if not review_files:
        result["errors"].append("NO_CANDIDATE: 搜索未生成可导出的候选方案")
        return result
    review_path = review_files[0]
    review = read_json(review_path)
    result["reviewJson"] = review_path.relative_to(pack_dir).as_posix()

    if propose_only:
        weapon = review.get("weapon") or {}
        artian = weapon.get("artian") or {}
        charm = review.get("charm") or {}
        analysis = review.get("analysis") or {}
        skills, effective, skill_text = summarize_skills(analysis.get("skillTotals") or {}, skills_meta, lang)
        review_warnings = warning_codes((review.get("meta") or {}).get("warnings"))
        result.update({
            "valid": True,
            "status": "proposed",
            "awaitingConfirmation": True,
            "ready_to_import": bool((review.get("meta") or {}).get("ready_to_import", True)),
            "skills": skills,
            "skillLevels": effective,
            "skillText": skill_text,
            "weapon": {
                "name": weapon.get("name"),
                "weaponTypeId": weapon.get("weaponTypeId"),
                "artian": {
                    "performance": artian.get("performance"),
                    "groupSkill": artian.get("groupSkill"),
                    "seriesSkill": artian.get("seriesSkill"),
                    "reinforcement": artian.get("reinforcement") or [],
                } if artian else None,
            },
            "armor": [piece.get("name") for piece in (review.get("armor") or [])],
            "charm": {"name": charm.get("name"), "skills": charm.get("skillNames") or []},
            "finalCompositeScore": analysis.get("finalCompositeScore"),
            "warnings": review_warnings,
            "json": "",
            "sha256": "",
            "buildMs": round((time.perf_counter() - started) * 1000, 1),
        })
        return result

    proc = run_python(EXPORT_SCRIPT, [str(review_path), str(pack_dir / final_rel), "--lang", lang])
    if proc.returncode != 0 or not (pack_dir / final_rel).exists():
        detail = (proc.stderr or proc.stdout or "").strip()[-800:]
        result["errors"].append(f"EXPORT_FAILED: {detail or '导出脚本失败'}")
        return result

    proc = run_python(VALIDATE_SCRIPT, [str(pack_dir / final_rel)])
    try:
        validation = json.loads(proc.stdout)
    except json.JSONDecodeError:
        validation = {"ok": False, "errors": [{"code": "VALIDATOR_OUTPUT", "message": proc.stdout[-400:]}], "warnings": []}
    if not validation.get("ok"):
        result["errors"].extend(
            f"{err.get('code', 'VALIDATION_ERROR')}: {err.get('message', '')}".strip()
            for err in validation.get("errors", [])
        )
        result["warnings"] = warning_codes(validation.get("warnings"))
        result["json"] = final_rel.as_posix()
        return result

    doc = read_json(pack_dir / final_rel)
    weapon = doc.get("weapon") or {}
    artian = weapon.get("artian") or {}
    charm = doc.get("charm") or {}
    analysis = doc.get("analysis") or {}
    skills, effective, skill_text = summarize_skills(analysis.get("skillTotals") or {}, skills_meta, lang)

    result.update({
        "valid": True,
        "status": "exported",
        "awaitingConfirmation": False,
        "ready_to_import": bool((doc.get("meta") or {}).get("ready_to_import", True)),
        "reviewJson": review_path.relative_to(pack_dir).as_posix(),
        "skills": skills,
        "skillLevels": effective,
        "skillText": skill_text,
        "weapon": {
            "name": weapon.get("name"),
            "weaponTypeId": weapon.get("weaponTypeId"),
            "artian": {
                "performance": artian.get("performance"),
                "groupSkill": artian.get("groupSkill"),
                "seriesSkill": artian.get("seriesSkill"),
                "reinforcement": artian.get("reinforcement") or [],
            } if artian else None,
        },
        "armor": [piece.get("name") for piece in (doc.get("armor") or [])],
        "charm": {"name": charm.get("name"), "skills": charm.get("skillNames") or {}},
        "finalCompositeScore": analysis.get("finalCompositeScore"),
        "warnings": warning_codes(validation.get("warnings")) + [
            code for code in warning_codes((doc.get("meta") or {}).get("warnings")) if code not in warning_codes(validation.get("warnings"))
        ],
        "json": final_rel.as_posix(),
        "sha256": sha256_file(pack_dir / final_rel),
        "buildMs": round((time.perf_counter() - started) * 1000, 1),
    })
    return result


def render_summary_markdown(pack: dict[str, Any]) -> str:
    english = is_english(pack.get("language"))
    if english:
        lines = [f"# Latest Loadout Options ({len(pack.get('options') or [])} builds)", ""]
        if pack.get("query"):
            lines.append(f"- Request: {pack['query']}")
        if pack.get("researchedAt"):
            lines.append(f"- Researched: {pack['researchedAt']}")
        if pack.get("searchWindowDays"):
            lines.append(f"- Search window: last {pack['searchWindowDays']} days")
        lines.append("")
        for option in pack.get("options") or []:
            lines.append(f"## {option['index']}. {option['name']}")
            source = option.get("source") or {}
            source_bits = [str(source.get(k)) for k in ("platform", "title", "published", "url") if source.get(k)]
            if source_bits:
                lines.append(f"- Source: {' | '.join(source_bits)}")
            if option.get("note"):
                lines.append(f"- Note: {option['note']}")
            weapon = option.get("weapon") or {}
            if weapon.get("name"):
                artian = weapon.get("artian") or {}
                extra = f" ({artian['performance']})" if artian.get("performance") else ""
                lines.append(f"- Weapon: {weapon['name']}{extra}")
            if option.get("armor"):
                lines.append(f"- Armor: {' / '.join(str(x) for x in option['armor'])}")
            if option.get("charm", {}).get("name"):
                lines.append(f"- Charm: {option['charm']['name']}")
            lines.append(f"- Skills: {option.get('skillText') or '(none)'}")
            if option.get("awaitingConfirmation"):
                lines.append("- Status: local candidate; after you choose this option, I will validate it and export the JSON directly to the mod read directory `reframework\\data\\WildsLoadouts`.")
            lines.append("")
        if pack.get("confirmationRequired"):
            lines.append("Choose a build, or ask to adjust its skills, weapon, charm, element, or playstyle.")
            lines.append("Reply with the option number (for example, \"option 1\"); I will validate it and export the JSON directly to the mod read directory `reframework\\data\\WildsLoadouts` without asking for a second confirmation.")
        else:
            lines.append("Reply with the option number to export its loadout JSON.")
        return "\n".join(lines) + "\n"

    lines = [f"# 最新配装可选方案（{len(pack.get('options') or [])} 套）", ""]
    if pack.get("query"):
        lines.append(f"- 需求：{pack['query']}")
    if pack.get("researchedAt"):
        lines.append(f"- 调研时间：{pack['researchedAt']}")
    if pack.get("searchWindowDays"):
        lines.append(f"- 检索时间范围：最近 {pack['searchWindowDays']} 天")
    lines.append("")
    for option in pack.get("options") or []:
        lines.append(f"## {option['index']}. {option['name']}")
        source = option.get("source") or {}
        source_bits = [str(source.get(k)) for k in ("platform", "title", "published", "url") if source.get(k)]
        if source_bits:
            lines.append(f"- 来源：{'｜'.join(source_bits)}")
        if option.get("note"):
            lines.append(f"- 说明：{option['note']}")
        weapon = option.get("weapon") or {}
        if weapon.get("name"):
            artian = weapon.get("artian") or {}
            extra = ""
            if artian.get("performance"):
                extra = f"（{artian['performance']}）"
            lines.append(f"- 武器：{weapon['name']}{extra}")
        if option.get("armor"):
            lines.append(f"- 防具：{' / '.join(str(x) for x in option['armor'])}")
        if option.get("charm", {}).get("name"):
            lines.append(f"- 护石：{option['charm']['name']}")
        lines.append(f"- 技能：{option.get('skillText') or '（无）'}")
        if option.get("awaitingConfirmation"):
            lines.append("- 状态：本地候选；你选择第N套后，我会直接校验并导出 JSON 到 Mod 读取目录 `reframework\\data\\WildsLoadouts`，不再二次确认。")
        lines.append("")
    if pack.get("confirmationRequired"):
        lines.append("请选择方案，也可直接要求调整技能、武器、护石、属性/流派。")
        lines.append("回复「第N套」后，我会直接校验并导出 JSON 到 Mod 读取目录 `reframework\\data\\WildsLoadouts`，不再二次确认。")
    else:
        lines.append("回复「第N套」即可导出对应配装 JSON。")
    return "\n".join(lines) + "\n"


def build_pack(
    bundle_path: Path,
    output_dir: Path,
    jobs: int | None,
    min_options: int = MIN_OPTIONS,
    propose_only: bool = False,
    lang: str | None = None,
) -> dict[str, Any]:
    bundle = read_json(bundle_path)
    if not isinstance(bundle, dict):
        raise OptionsError("bundle 必须是 JSON 对象")
    options = bundle.get("options")
    if not isinstance(options, list):
        raise OptionsError("bundle.options 必须是数组")
    if not (1 <= min_options <= MAX_OPTIONS):
        raise OptionsError(f"min_options 必须在 1–{MAX_OPTIONS} 之间")
    if not (min_options <= len(options) <= MAX_OPTIONS):
        raise OptionsError(f"一次只能生成 {min_options}–{MAX_OPTIONS} 套方案，当前为 {len(options)} 套")

    researched_at = str(bundle.get("researchedAt") or dt.date.today().isoformat())
    display_lang = normalize_lang(
        lang if lang is not None else (bundle.get("language") or bundle.get("displayLanguage") or "zh")
    )
    skills_meta = load_skills_meta_en() if is_english(display_lang) else load_skills_meta()
    output_dir.mkdir(parents=True, exist_ok=True)

    worker_count = jobs if jobs and jobs > 0 else min(len(options), max(1, os.cpu_count() or 1))
    started = time.perf_counter()
    results: list[dict[str, Any] | None] = [None] * len(options)
    with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count) as executor:
        future_map = {
            executor.submit(
                build_one_option,
                idx,
                option,
                output_dir,
                researched_at,
                skills_meta,
                propose_only,
                display_lang,
            ): idx
            for idx, option in enumerate(options, 1)
        }
        for future in concurrent.futures.as_completed(future_map):
            idx = future_map[future]
            try:
                results[idx - 1] = future.result()
            except Exception as exc:  # defensive: keep the other options usable
                results[idx - 1] = {
                    "originalIndex": idx,
                    "name": clean_display_name(options[idx - 1].get("name") or f"方案{idx}") if isinstance(options[idx - 1], dict) else f"方案{idx}",
                    "source": {},
                    "note": "",
                    "valid": False,
                    "status": "error",
                    "awaitingConfirmation": False,
                    "errors": [f"BUILD_EXCEPTION: {exc}"],
                    "warnings": [],
                    "reviewJson": "",
                    "json": "",
                    "sha256": "",
                }

    built = [row for row in results if row is not None]
    unique: list[dict[str, Any]] = []
    signatures: dict[str, int] = {}
    warnings: list[str] = []
    for row in built:
        if not row.get("valid"):
            continue
        signature = row.get("_signature")
        try:
            source_rel = row.get("json") or row.get("reviewJson")
            if not source_rel:
                raise OptionsError("缺少 JSON 或 review JSON")
            doc = read_json(output_dir / source_rel)
            signature = core_signature(doc)
        except Exception:
            signature = row.get("sha256") or row.get("reviewJson")
        if signature in signatures:
            duplicate_message = (
                f"DUPLICATE_OPTION_REMOVED: 方案「{row['name']}」与第{signatures[signature]}套核心装备相同，"
                "已去重；请调整该方案的技能/武器/套装约束后重跑。"
            )
            warnings.append(duplicate_message)
            row["duplicateOf"] = signatures[signature]
            row["valid"] = False
            row["errors"] = [duplicate_message]
            continue
        signatures[signature] = len(unique) + 1
        row.pop("_signature", None)
        unique.append(row)

    for display_index, row in enumerate(unique, 1):
        row["index"] = display_index

    valid_count = len(unique)
    ok = valid_count == len(options) and valid_count >= min_options
    confirmation_required = bool(propose_only)
    pack = {
        "format": OPTIONS_FORMAT,
        "skillVersion": SKILL_VERSION,
        "ok": ok,
        "usable": valid_count >= min_options,
        "confirmationRequired": confirmation_required,
        "proposeOnly": propose_only,
        "minOptions": min_options,
        "query": bundle.get("query") or "",
        "researchedAt": researched_at,
        "searchWindowDays": bundle.get("searchWindowDays"),
        "createdAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "optionCount": valid_count,
        "requestedCount": len(options),
        "language": display_lang,
        "buildMs": round((time.perf_counter() - started) * 1000, 1),
        "warnings": warnings,
        "options": unique,
        "failed": [row for row in built if not row.get("valid")],
    }
    write_json(output_dir / "options.json", pack)
    (output_dir / "options_summary.md").write_text(render_summary_markdown(pack), encoding="utf-8")
    return pack


def select_option(
    pack_dir: Path,
    selected: int,
    output: Path | None,
    confirmed: bool = False,
    confirmation_note: str = "",
) -> dict[str, Any]:
    started = time.perf_counter()
    options_path = pack_dir / "options.json"
    if not options_path.exists():
        raise OptionsError(f"找不到 {options_path}，请先运行批量生成模式")
    pack = read_json(options_path)
    options = pack.get("options") or []
    if not (1 <= selected <= len(options)):
        raise OptionsError(f"没有第 {selected} 套；当前可选范围为 1–{len(options)}")
    option = options[selected - 1]

    if pack.get("confirmationRequired") and not confirmed and not option.get("confirmed"):
        raise OptionsError(
            "该方案仍待确认；请先展示技能/装备供用户确认，收到明确确认后再带 --confirmed 导出。"
        )

    final_rel = option.get("json") or ""
    final_path = pack_dir / final_rel if final_rel else None
    if final_path and final_path.exists():
        expected_hash = option.get("sha256")
        if expected_hash and sha256_file(final_path) != expected_hash:
            final_path = None
    else:
        final_path = None

    if final_path is None:
        review_rel = option.get("reviewJson") or ""
        if not review_rel:
            raise OptionsError(f"第 {selected} 套缺少 review JSON，无法导出；请重新生成候选。")
        review_path = pack_dir / review_rel
        if not review_path.exists():
            raise OptionsError(f"第 {selected} 套的 review JSON 不存在：{review_path}")
        confirmed_dir = pack_dir / "confirmed"
        confirmed_dir.mkdir(parents=True, exist_ok=True)
        final_rel = Path("confirmed") / f"option_{selected:02d}.json"
        final_path = pack_dir / final_rel
        proc = run_python(EXPORT_SCRIPT, [
            str(review_path), str(final_path),
            "--lang", normalize_lang(pack.get("language") or "zh"),
        ])
        if proc.returncode != 0 or not final_path.exists():
            raise OptionsError(f"第 {selected} 套导出失败：{proc.stderr[-800:]}")
        option["json"] = final_rel.as_posix()
        option["sha256"] = sha256_file(final_path)
        option["status"] = "exported"
        option["awaitingConfirmation"] = False

    if confirmed:
        option["confirmed"] = True
        option["confirmedAt"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        option["confirmationNote"] = confirmation_note or (
            "User confirmed the skills/equipment direction"
            if is_english(pack.get("language")) else "用户已确认技能/装备方向"
        )
        pack["options"][selected - 1] = option
        write_json(options_path, pack)

    if output is None:
        dest = pack_dir / "selected" / f"{selected:02d}_{safe_filename(option['name'], f'option_{selected:02d}')}.json"
    else:
        dest = output
    dest = dest.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest != final_path.resolve():
        shutil.copyfile(final_path, dest)

    proc = run_python(VALIDATE_SCRIPT, [str(dest)])
    try:
        validation = json.loads(proc.stdout)
    except json.JSONDecodeError:
        validation = {"ok": False, "errors": [{"code": "VALIDATOR_OUTPUT", "message": proc.stdout[-400:]}], "warnings": []}
    if not validation.get("ok"):
        raise OptionsError("选中方案导出后校验失败：" + "; ".join(
            f"{e.get('code')}: {e.get('message')}" for e in validation.get("errors", [])
        ))

    return {
        "ok": True,
        "selectedIndex": selected,
        "name": option.get("name"),
        "exportedJson": str(dest),
        "reviewJson": str((pack_dir / option.get("reviewJson", "")).resolve()) if option.get("reviewJson") else "",
        "skills": option.get("skills") or [],
        "skillText": option.get("skillText") or "",
        "weapon": option.get("weapon"),
        "armor": option.get("armor") or [],
        "charm": option.get("charm"),
        "source": option.get("source") or {},
        "warnings": option.get("warnings") or [],
        "confirmed": bool(option.get("confirmed")),
        "elapsedMs": round((time.perf_counter() - started) * 1000, 1),
        "note": (
            "Exported and validated directly after the user selected this option; no re-search was run. Back up your save and preview in an empty slot before importing."
            if is_english(pack.get("language")) else
            "已按用户选择直接导出并校验 JSON；未重新搜索。导入前请自行备份存档并在空槽预览。"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build 3-5 latest loadout options; export a chosen option instantly.")
    parser.add_argument("bundle", nargs="?", help="bundle JSON with 3-5 option requests (build mode)")
    parser.add_argument("--output-dir", default="out/latest_pack", help="pack directory for build mode")
    parser.add_argument("--jobs", type=int, default=None, help="parallel search workers (default: one per option, up to 5)")
    parser.add_argument("--min-options", type=int, default=MIN_OPTIONS, help="minimum accepted options (1 for a single requested build)")
    parser.add_argument("--propose-only", action="store_true", help="only create review candidates and skill summaries; do not export final JSON")
    parser.add_argument("--pack-dir", help="existing pack directory for --select")
    parser.add_argument("--select", type=int, help="1-based option number to export")
    parser.add_argument("--confirmed", action="store_true", help="confirm the selected candidate before exporting")
    parser.add_argument("--confirmation-note", default="", help="optional user confirmation note")
    parser.add_argument("--output", help="output JSON path for --select")
    parser.add_argument("--lang", choices=["zh", "en"], default=None,
                        help="display language for candidate summaries and exported names (default: bundle.language or zh)")
    args = parser.parse_args()

    try:
        if args.select is not None:
            if not args.pack_dir:
                raise OptionsError("--select 需要同时提供 --pack-dir")
            result = select_option(
                Path(args.pack_dir),
                args.select,
                Path(args.output) if args.output else None,
                confirmed=args.confirmed,
                confirmation_note=args.confirmation_note,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0

        if not args.bundle:
            parser.error("需要 bundle JSON，或使用 --pack-dir + --select")
        pack = build_pack(
            Path(args.bundle),
            Path(args.output_dir),
            args.jobs,
            min_options=args.min_options,
            propose_only=args.propose_only,
            lang=args.lang,
        )
        summary = {
            "ok": pack["ok"],
            "usable": pack["usable"],
            "confirmationRequired": pack["confirmationRequired"],
            "proposeOnly": pack["proposeOnly"],
            "packDir": str(Path(args.output_dir).resolve()),
            "optionsJson": str((Path(args.output_dir) / "options.json").resolve()),
            "summaryMarkdown": str((Path(args.output_dir) / "options_summary.md").resolve()),
            "optionCount": pack["optionCount"],
            "requestedCount": pack["requestedCount"],
            "buildMs": pack["buildMs"],
            "options": [
                {
                    "index": row["index"],
                    "name": row["name"],
                    "status": row.get("status"),
                    "awaitingConfirmation": row.get("awaitingConfirmation"),
                    "reviewJson": row.get("reviewJson"),
                    "weapon": (row.get("weapon") or {}).get("name"),
                    "armor": row.get("armor") or [],
                    "charm": row.get("charm"),
                    "skillText": row.get("skillText"),
                    "source": row.get("source"),
                }
                for row in pack["options"]
            ],
            "warnings": pack["warnings"],
            "failed": [
                {"name": row.get("name"), "errors": row.get("errors")}
                for row in pack["failed"]
            ],
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if pack["ok"] else 1
    except OptionsError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())