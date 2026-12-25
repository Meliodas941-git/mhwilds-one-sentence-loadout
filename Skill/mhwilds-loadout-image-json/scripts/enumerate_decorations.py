#!/usr/bin/env python3
"""Enumerate decoration combinations that cover remaining skill gaps.

Usage:
  python enumerate_decorations.py review.json output.json

输入 review.json 建议包含：
  - remaining_skill_points: {技能名: 还需点数}（由 calculate_skill_points.py 计算）
  - available_slots: [孔位等级, ...]（仅列“空孔”；已确认珠子占用的孔不要重复列）

行为与边界：
  - 只做“候选枚举”，不代表截图里实际装了这些珠子；每个方案都带
    DECORATIONS_INFERRED 警告，requires_confirmation=true。
  - 数据库珠子 id 为 null 时，方案无法直接导入游戏，必须人工确认或用
    REFramework dump 补 id 后再导出。
  - 找不到能覆盖缺口的组合时，给出 DECORATION_CANNOT_COVER /
    DECORATION_SKILL_NOT_FOUND 警告，不编造珠子。
  - 搜索有节点上限和方案上限，避免孔位很多时组合爆炸；结果按
    占用孔数、技能溢出、无关技能点排序。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

MAX_NODES = 300_000
MAX_PLANS = 60


def norm(value: str | None) -> str:
    if value is None:
        return ""
    value = str(value).strip().replace("　", "")
    value = re.sub(r"\s+", "", value)
    return value.replace("・", "·").replace("•", "·")


def load_decorations(data_dir: Path) -> list[dict[str, Any]]:
    path = data_dir / "decorations.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("decorations", [])


def slot_fits(deco: dict[str, Any], slot_level: int, slot_type: str | None = None) -> bool:
    """Check decoration size and weapon/armor slot compatibility.

    ``slot_type`` is "weapon" or "armor". mhdatalab decorations carry
    ``allowedOn`` = "weapon" | "armor"; a weapon decoration cannot go into an
    armor slot even when the slot level is high enough. None/"unknown" skips
    the restriction (old callers).
    """
    required = deco.get("slotLevel") or deco.get("slot") or deco.get("requiredSlot")
    if not isinstance(required, int) or required > slot_level:
        return False
    allowed = deco.get("allowedOn")
    if slot_type in ("weapon", "armor") and allowed in ("weapon", "armor") and allowed != slot_type:
        return False
    return True


def deco_skill_map(deco: dict[str, Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    for skill in deco.get("skills", []):
        if isinstance(skill, dict):
            name = norm(skill.get("name"))
            level = skill.get("level")
            if name and isinstance(level, int):
                out[name] = out.get(name, 0) + level
        elif isinstance(skill, str):
            out[norm(skill)] = out.get(norm(skill), 0) + 1
    return out


def score_plan(assignments: list[dict[str, Any]], gaps: dict[str, int]) -> tuple[int, int, int]:
    """返回 (占用孔数, 缺口技能溢出, 无关技能点)，越小越优。"""
    provided: dict[str, int] = {}
    for a in assignments:
        for name, level in a["_skill_map"].items():
            provided[name] = provided.get(name, 0) + level
    waste = 0
    irrelevant = 0
    for name, need in gaps.items():
        over = provided.get(name, 0) - need
        if over > 0:
            waste += over
    for name, level in provided.items():
        if name not in gaps:
            irrelevant += level
    used = sum(1 for a in assignments if a.get("decoration"))
    return used, waste, irrelevant


def _prune_option_candidates(
    candidates: list[tuple[int, dict[str, Any], dict[str, int]]],
    gap_names: list[str],
) -> list[tuple[int, dict[str, Any], dict[str, int]]]:
    """合并等价珠子并按孔级/增益/无关技能做支配剪枝。

    同一孔位内，如果珠子 A 的孔级不高于 B、所有缺口技能增益逐项不低于 B、
    且无关技能点数不多于 B，则 B 被 A 支配；等价珠子则保留 tie-break 更优者。
    """
    if len(candidates) <= 1:
        return candidates
    entries = []
    for gain, deco, smap in candidates:
        vec = tuple(int(smap.get(name, 0)) for name in gap_names)
        slot_level = deco.get("slotLevel")
        slot_level = int(slot_level) if isinstance(slot_level, int) and slot_level > 0 else 99
        irrelevant = sum(
            int(level) for name, level in smap.items() if name not in gap_names
        )
        raw_id = deco.get("id")
        tie = (raw_id if isinstance(raw_id, int) else 10**12, str(deco.get("name") or ""))
        entries.append({
            "raw": (gain, deco, smap),
            "vec": vec,
            "slot": slot_level,
            "irrelevant": irrelevant,
            "tie": tie,
        })
    kept = []
    for i, entry in enumerate(entries):
        dominated = False
        for j, other in enumerate(entries):
            if i == j:
                continue
            if other["slot"] > entry["slot"]:
                continue
            if any(other["vec"][k] < entry["vec"][k] for k in range(len(gap_names))):
                continue
            if other["irrelevant"] > entry["irrelevant"]:
                continue
            strictly_better = (
                other["slot"] < entry["slot"]
                or other["vec"] != entry["vec"]
                or other["irrelevant"] < entry["irrelevant"]
                or other["tie"] < entry["tie"]
            )
            if strictly_better:
                dominated = True
                break
        if not dominated:
            kept.append(entry)
    kept.sort(key=lambda e: (
        -sum(e["vec"]),
        e["slot"],
        e["irrelevant"],
        e["tie"],
    ))
    return [e["raw"] for e in kept]


def search(
    slots: list[int],
    options_by_slot: list[list[dict[str, Any]]],
    gaps: dict[str, int],
    max_nodes: int = MAX_NODES,
    max_plans: int = MAX_PLANS,
    slot_types: list[str | None] | None = None,
) -> list[list[dict[str, Any]]]:
    """有界 DFS：每个孔可留空或选一颗适配珠子，返回覆盖缺口的方案。"""
    gap_names = list(gaps.keys())
    # 每个孔位只保留对缺口有正贡献的珠子，并预排序/预计算技能映射。
    # 否则纯防具孔辅助珠场景会把大量无关武器珠/无关防具珠也展开成搜索分支，
    # 迅速耗尽 max_nodes 并误报「硬缺口无法覆盖」。
    max_gain = []
    option_candidates: list[list[tuple[int, dict[str, Any], dict[str, int]]]] = []
    for options in options_by_slot:
        gain = {name: 0 for name in gap_names}
        candidates: list[tuple[int, dict[str, Any], dict[str, int]]] = []
        for deco in options:
            smap = deco_skill_map(deco)
            relevant = {name: smap.get(name, 0) for name in gap_names if smap.get(name, 0) > 0}
            if not relevant:
                continue  # 对当前缺口零贡献：跳过，避免无效分支耗尽节点
            for name, level in relevant.items():
                if level > gain[name]:
                    gain[name] = level
            candidates.append((sum(relevant.values()), deco, smap))
        candidates = _prune_option_candidates(candidates, gap_names)
        candidates.sort(key=lambda x: x[0], reverse=True)
        max_gain.append(gain)
        option_candidates.append(candidates)

    results: list[list[dict[str, Any]]] = []
    seen: set[tuple[str, ...]] = set()
    nodes = 0

    def dfs(index: int, provided: dict[str, int], chosen: list[dict[str, Any]]) -> None:
        nonlocal nodes
        nodes += 1
        if nodes > max_nodes or len(results) >= max_plans:
            return
        if index == len(slots):
            if all(provided.get(n, 0) >= gaps[n] for n in gap_names):
                key = tuple(sorted(a["decoration"]["name"] for a in chosen if a.get("decoration")))
                if key not in seen:
                    seen.add(key)
                    results.append([dict(a) for a in chosen])
            return

        # 剪枝：剩余孔位即使全选最优珠子也补不齐缺口
        for name in gap_names:
            if provided.get(name, 0) + sum(max_gain[i][name] for i in range(index, len(slots))) < gaps[name]:
                return

        # 先尝试留空（减少占用），再尝试对缺口有贡献的珠子；已按贡献降序预排
        dfs(index + 1, provided, chosen)
        if len(results) >= max_plans:
            return
        for _, deco, smap in option_candidates[index]:
            new_provided = dict(provided)
            for name, level in smap.items():
                new_provided[name] = new_provided.get(name, 0) + level
            chosen.append({
                "slot_index": index,
                "slot_level": slots[index],
                "decoration": {
                    "name": deco.get("name"),
                    "id": deco.get("id"),
                    "slug": deco.get("slug"),
                    "slotLevel": deco.get("slotLevel"),
                    "allowedOn": deco.get("allowedOn"),
                    "skills": deco.get("skills", []),
                    "source": "inferred",
                    "confidence": 0.5,
                    "databaseSource": deco.get("source"),
                    "databaseVerified": bool(deco.get("verified")),
                },
                "_skill_map": smap,
            })
            dfs(index + 1, new_provided, chosen)
            chosen.pop()

    dfs(0, {n: 0 for n in gap_names}, [])
    return results


def build_slot_options(
    slots: list[int],
    decorations: list[dict[str, Any]],
    options_cache: dict[Any, list[dict[str, Any]]] | None = None,
    slot_types: list[str | None] | None = None,
) -> list[list[dict[str, Any]]]:
    cache = options_cache if options_cache is not None else {}
    result: list[list[dict[str, Any]]] = []
    for index, level in enumerate(slots):
        slot_type = slot_types[index] if slot_types and index < len(slot_types) else None
        if slot_type not in ("weapon", "armor"):
            slot_type = None
        key = (level, slot_type)
        if key not in cache:
            cache[key] = [d for d in decorations if slot_fits(d, level, slot_type)]
        result.append(cache[key])
    return result


def enumerate_plans(
    gaps: dict[str, int],
    slots: list[int],
    decorations: list[dict[str, Any]],
    max_nodes: int = MAX_NODES,
    max_plans: int = MAX_PLANS,
    options_by_slot: list[list[dict[str, Any]]] | None = None,
    slot_types: list[str | None] | None = None,
) -> dict[str, Any]:
    """枚举缺口珠子方案。输入技能名可以是中文 canonical 名，内部会归一化。"""
    warnings: list[dict[str, Any]] = []
    norm_gaps: dict[str, int] = {}
    for name, need in gaps.items():
        if isinstance(need, int) and need > 0:
            norm_gaps[norm(name)] = need

    candidates: list[dict[str, Any]] = []

    if not decorations:
        warnings.append({
            "code": "DECORATION_DATABASE_EMPTY",
            "severity": "warning",
            "message": "珠子数据库为空；无法枚举真实珠子。请先运行 scripts/build_mhdatalab_tables.py 从 mhdatalab 原始快照生成 data/decorations.json，或由 Agent 从游戏数据/截图补充。",
            "requires_confirmation": True,
        })
    elif not norm_gaps:
        warnings.append({
            "code": "NO_DECORATION_NEED",
            "severity": "info",
            "message": "当前没有剩余技能点需求；仍需人工核对孔位、珠子和装饰品。",
        })
    elif not slots:
        warnings.append({
            "code": "SLOT_LAYOUT_MISSING",
            "severity": "warning",
            "message": "存在技能缺口但没有可用空孔位（available_slots 为空）；无法枚举珠子。请补拍装备孔位或用 REFramework dump 导入。",
            "requires_confirmation": True,
        })
    else:
        all_deco_skills = {n for d in decorations for n in deco_skill_map(d)}
        missing_skills = [n for n in norm_gaps if n not in all_deco_skills]
        if missing_skills:
            warnings.append({
                "code": "DECORATION_SKILL_NOT_FOUND",
                "severity": "warning",
                "message": f"以下缺口技能在珠子库中没有对应珠子：{missing_skills}；可能是技能名未归一化、数据库未覆盖，或该技能无法靠珠子获得。",
                "requires_confirmation": True,
            })

        if options_by_slot is None:
            options_by_slot = build_slot_options(slots, decorations, None, slot_types)
        raw_plans = search(slots, options_by_slot, norm_gaps, max_nodes, max_plans, slot_types)
        if not raw_plans:
            warnings.append({
                "code": "DECORATION_CANNOT_COVER",
                "severity": "warning",
                "message": "在当前孔位与珠子库下，没有能覆盖全部技能缺口的组合；请核对孔位、已装珠子、技能缺口或数据库完整性。",
                "requires_confirmation": True,
            })
        else:
            ranked = []
            for assignments in raw_plans:
                used, waste, irrelevant = score_plan(assignments, norm_gaps)
                ranked.append((used, waste, irrelevant, assignments))
            ranked.sort(key=lambda x: (x[0], x[1], x[2]))

            for rank, (used, waste, irrelevant, assignments) in enumerate(ranked, 1):
                deco_list = [a["decoration"] for a in assignments if a.get("decoration")]
                has_null_id = any(d.get("id") is None for d in deco_list)
                plan_warnings = [{
                    "code": "DECORATIONS_INFERRED",
                    "severity": "warning",
                    "message": "珠子为按技能缺口与孔位枚举的候选，不是截图实测；必须由用户确认或补拍珠子页/导入游戏 dump 后才能写入。",
                    "requires_confirmation": True,
                }]
                if has_null_id:
                    plan_warnings.append({
                        "code": "DECORATION_ID_MISSING",
                        "severity": "warning",
                        "message": "候选珠子缺少数字 ID；在补 ID 前不能直接导入 WildsLoadouts。即使 ID 来自 mhdatalab，导入前仍建议用 REFramework dump 或实机核对游戏/模组版本。",
                        "requires_confirmation": True,
                    })
                candidates.append({
                    "plan_id": f"deco-plan-{rank:02d}",
                    "rank": rank,
                    "used_slots": used,
                    "skill_waste": waste,
                    "irrelevant_skill_points": irrelevant,
                    "assignments": [
                        {k: v for k, v in a.items() if k != "_skill_map"}
                        for a in assignments
                    ],
                    "decorations": deco_list,
                    "warnings": plan_warnings,
                })

    return {
        "candidate_plans": candidates,
        "warnings": warnings,
        "ready_to_import": False,
        "user_confirmed_inference": False,
        "enumeration_notes": {
            "database": "data/decorations.json",
            "slot_count": len(slots),
            "gap_skills": list(norm_gaps.keys()),
            "max_nodes": max_nodes,
            "max_plans": max_plans,
            "id_policy": "mhdatalab 提供的数字 ID 原样保留；若某条缺 ID 则保持 null，不编造，且导入前需游戏内/dump 复核。",
        },
    }


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    data_dir = Path(__file__).resolve().parent.parent / "data"
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    decorations = load_decorations(data_dir)

    gaps = payload.get("remaining_skill_points", {}) or {}
    slots = payload.get("available_slots", []) or []
    raw_slot_types = payload.get("slotTypes") or payload.get("slot_types")
    slot_types = raw_slot_types if isinstance(raw_slot_types, list) else None
    result = enumerate_plans(gaps, slots, decorations, slot_types=slot_types)
    result["warnings"] = list(payload.get("warnings", [])) + result["warnings"]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {output_path}; candidates={len(result['candidate_plans'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
