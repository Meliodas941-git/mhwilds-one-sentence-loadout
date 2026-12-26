#!/usr/bin/env python3
"""Read-only MH Wilds target loadout search.

v5.1.0（原生 ID 主键与多语言无关输出；保留 v5.0.0 确认闸门、最新配装 3–5 套多选、技能相性与太刀纳刀3/耗耐力武器舒适偏好）:
- 修正机械武器附加技能语义：groupSkill=组合技能（armor.json groupBonus，如霸主之魂），
  seriesSkill=系列技能（armor.json setBonus，如巨戟龙的默示录/黑蚀龙之力）。
- 机械附加技能不再固定一个 pair：按武器类型×物理/属性候选池生成多个合法变体，
  复用同一批防具/护石/孔位分别计算实际套装发动、必带缺口、加权技能与余孔输出，
  综合分最高的变体作为 rank 1；显式指定 groupSkill/seriesSkill 时强制使用指定组合。
- 复原词条改为按分支候选池动态评分（EX/Ⅲ 混合、属性 EX 堆叠），逐条校验
  EX≤2 与分类总数上限，不再写死单一模板。
- 光束搜索与最终排序加入 preferred 顺序权重、playstyle 权重和实际套装技能分；
  太刀权重校正为怨恨、逆袭高于连击。
- 全部机械额外技能/复原词条仍标记 inferred，不触发 REFramework dump，不冒充实机鉴定。
- 兜底开关、R8 护石池、set_bonus_weight、全槽按打法补珠逻辑保持。
- 覆盖 weapons.json 中全部 14 种武器类型、属性与异常状态。
- 搜索结果可直接交给 build_loadout_json.py 导出 wilds-mod-loadout-1。
- 默认快速档（fast）秒级输出，完整全量搜索可设 searchMode="thorough" 或 deepSearch=true。

Usage:
  python build_loadout_search.py request.json --output result.json
  python build_loadout_search.py request.json --export-review-dir review/
"""
from __future__ import annotations

import argparse
import heapq
import json
import os
import re
import sys
import time
from collections import defaultdict
from functools import lru_cache
from itertools import product
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from enumerate_decorations import (  # noqa: E402
    build_slot_options,
    enumerate_plans,
    norm as deco_norm,
)
from loadout_defaults import (  # noqa: E402
    make_default_subweapon,
    subweapon_warning,
    with_transcended_slots,
)
from display_i18n import (  # noqa: E402
    english_skill_aliases,
    is_english,
    normalize_lang,
    translate_obj,
)

DATA_DIR = SCRIPT_DIR.parent / "data"
PARTS = ["head", "body", "arms", "waist", "legs"]
SKILL_VERSION = "5.1.0"
OVERCAP_PENALTY_PER_LEVEL = 15.0
ARTIAN_FOCUS_LABELS = {"attack": "攻击", "affinity": "会心", "attribute": "属性"}
ARTIAN_FOCUS_ALIASES = {
    "attack": "attack", "攻击": "attack", "攻击激化": "attack", "攻击激化类型": "attack",
    "affinity": "affinity", "会心": "affinity", "会心激化": "affinity", "会心激化类型": "affinity",
    "attribute": "attribute", "属性": "attribute", "属性激化": "attribute", "属性激化类型": "attribute",
}
ARTIAN_FOCUS_AFFINITY = {"attack": -10.0, "affinity": 15.0, "attribute": 0.0}

ELEMENT_CHINESE = {
    "fire": "火",
    "water": "水",
    "ice": "冰",
    "thunder": "雷",
    "dragon": "龙",
    "poison": "毒",
    "paralysis": "麻痹",
    "sleep": "睡眠",
    "blast": "爆破",
}
ELEMENT_ALIASES = {
    deco_norm(v): k for k, v in ELEMENT_CHINESE.items()
}
ELEMENT_ALIASES.update({
    "火属性": "fire", "水属性": "water", "冰属性": "ice", "雷属性": "thunder", "龙属性": "dragon",
    "毒属性": "poison", "麻痹属性": "paralysis", "睡眠属性": "sleep", "爆破属性": "blast",
    "火": "fire", "水": "water", "冰": "ice", "雷": "thunder", "龙": "dragon",
    "毒": "poison", "麻痹": "paralysis", "睡眠": "sleep", "爆破": "blast",
})
ELEMENT_DAMAGE_TYPES = {"fire", "water", "ice", "thunder", "dragon"}
STATUS_TYPES = {"poison", "paralysis", "sleep", "blast"}

# --- test.10: 玩法/弹药分支（机械词条不再单凭有没有属性来判断） ---
def _style_key(value: Any) -> str:
    """Normalize a playstyle / ammo token for alias lookup."""
    return re.sub(r"[\s_\-]+", "", deco_norm(str(value or "")).lower())


_STYLE_ALIAS_PAIRS = {
    # 物理 / 攻击激化 / 物理弹种
    "physical": "physical", "raw": "physical", "attack": "physical",
    "物理": "physical", "物理流": "physical", "攻击": "physical", "攻击流": "physical",
    "normal": "physical", "normalammo": "physical", "normalbullet": "physical",
    "通常": "physical", "通常弹": "physical", "通常箭": "physical",
    "pierce": "physical", "piercing": "physical", "pierceammo": "physical",
    "贯通": "physical", "贯通弹": "physical", "贯穿": "physical", "贯穿弹": "physical",
    "龙之箭": "physical",
    "spread": "physical", "spreadammo": "physical", "散弹": "physical",
    "散弹·刚射": "physical", "刚射": "physical",
    "校服": "physical", "校服流": "physical", "怨恨流": "physical", "拔刀流": "physical",
    "速射": "physical",
    # 属性流向
    "elemental": "elemental", "element": "elemental", "attribute": "elemental",
    "属性": "elemental", "属性流": "elemental", "属性弹": "elemental",
    "elementalammo": "elemental", "属性箭": "elemental", "属性瓶": "elemental",
    # 异常状态 / 状态弹：明确时仍视为需进一步判断（不直接当属性流）
    "status": "status", "statusammo": "status", "statusbullet": "status",
    "异常": "status", "异常流": "status", "状态": "status", "异常弹": "status",
    "状态弹": "status", "麻痹弹": "status", "毒弹": "status", "睡眠弹": "status",
    "爆破弹": "status", "减气弹": "status",
}
ARTIAN_PLAYSTYLE_ALIASES = {_style_key(k): v for k, v in _STYLE_ALIAS_PAIRS.items()}

# Free-text query detection deliberately uses specific tokens.  Bare 「属性」 is
# not enough because 「麻痹属性」 also contains that word.
_QUERY_AMMO_STYLE_TOKENS = [
    ("通常弹", "normal"), ("通常箭", "normal"), ("normalammo", "normal"),
    ("通常弹·通常箭强化", "normal"),
    ("贯穿弹", "pierce"), ("贯通弹", "pierce"), ("龙之箭", "pierce"),
    ("pierce", "pierce"),
    ("散弹", "spread"), ("刚射", "spread"), ("spread", "spread"),
    ("属性弹", "elemental"), ("属性瓶", "elemental"), ("elementalammo", "elemental"),
    ("异常弹", "status"), ("状态弹", "status"), ("statusammo", "status"),
    ("贯通流", "pierce"), ("通常弹流", "normal"), ("速射", "normal"),
]
_QUERY_PLAYSTYLE_TOKENS = [
    ("校服", "physical"), ("怨恨流", "physical"), ("拔刀流", "physical"),
    ("物理流", "physical"), ("属性流", "elemental"),
]
_QUERY_FOCUS_TOKENS = [
    ("攻击激化", "attack"), ("会心激化", "affinity"), ("属性激化", "attribute"),
]


def normalize_artian_playstyle(value: Any) -> str | None:
    if value is None:
        return None
    key = _style_key(value)
    return ARTIAN_PLAYSTYLE_ALIASES.get(key)


def parse_ammo_type(value: Any) -> str | None:
    """Return canonical ammo kind (normal/pierce/spread/elemental/status)."""
    if value is None:
        return None
    key = _style_key(value)
    return {
        "normal": "normal", "normalammo": "normal", "normalbullet": "normal",
        "通常": "normal", "通常弹": "normal", "通常箭": "normal", "通常弹流": "normal",
        "pierce": "pierce", "piercing": "pierce", "pierceammo": "pierce",
        "贯通": "pierce", "贯通弹": "pierce", "贯通流": "pierce", "贯穿": "pierce", "贯穿弹": "pierce", "龙之箭": "pierce",
        "spread": "spread", "spreadammo": "spread", "散弹": "spread",
        "散弹·刚射": "spread", "刚射": "spread", "速射": "normal",
        "elemental": "elemental", "element": "elemental", "attribute": "elemental",
        "属性": "elemental", "属性流": "elemental", "属性弹": "elemental",
        "elementalammo": "elemental", "属性箭": "elemental", "属性瓶": "elemental",
        "status": "status", "statusammo": "status", "statusbullet": "status",
        "异常": "status", "异常流": "status", "状态": "status", "异常弹": "status",
        "状态弹": "status", "麻痹弹": "status", "毒弹": "status", "睡眠弹": "status",
        "爆破弹": "status", "减气弹": "status",
    }.get(key)


def parse_artian_focus(value: Any) -> str | None:
    """Parse an explicit focus value without applying a default."""
    if value is None:
        return None
    key = _style_key(value)
    return {
        "attack": "attack", "攻击": "attack", "攻击激化": "attack", "攻击激化类型": "attack",
        "attackfocus": "attack",
        "affinity": "affinity", "会心": "affinity", "会心激化": "affinity", "会心激化类型": "affinity",
        "affinityfocus": "affinity",
        "attribute": "attribute", "属性": "attribute", "属性激化": "attribute", "属性激化类型": "attribute",
        "elementfocus": "attribute", "attributefocus": "attribute",
    }.get(key)


def _request_skill_names(request: dict[str, Any], required: dict[str, int] | None = None,
                         preferred: dict[str, int] | None = None) -> list[str]:
    names: list[str] = []
    for key in ("requiredSkills", "preferredSkills"):
        for ref in request.get(key) or []:
            if isinstance(ref, dict):
                raw = ref.get("name") or ref.get("skill")
            else:
                raw = ref
            if raw:
                names.append(str(raw))
    names.extend(str(x) for x in (required or {}).keys())
    names.extend(str(x) for x in (preferred or {}).keys())
    return names


def infer_artian_playstyle_from_skills(names: list[str]) -> tuple[str | None, str | None, str | None]:
    """Infer (playstyle, ammoType, focus) from explicit skills when possible."""
    compact = [_style_key(x) for x in names]
    for token, ammo in (
        ("通常弹·通常箭强化", "normal"), ("通常弹", "normal"), ("通常箭", "normal"),
        ("贯穿弹", "pierce"), ("贯通弹", "pierce"), ("龙之箭", "pierce"),
        ("散弹", "spread"), ("刚射", "spread"),
    ):
        if any(_style_key(token) in x for x in compact):
            return ammo, ammo, "attack"
    if any("属性弹" in x for x in compact):
        return "elemental", "elemental", "attribute"
    if any(("属性攻击强化" in x) or ("会心击属性" in x) for x in compact):
        return "elemental", None, "attribute"
    return None, None, None


def _query_playstyle_signals(request: dict[str, Any]) -> tuple[str | None, str | None, str | None]:
    raw = request.get("query")
    if not isinstance(raw, str) or not raw.strip():
        return None, None, None
    compact = _style_key(raw)
    ammo = None
    for token, value in _QUERY_AMMO_STYLE_TOKENS:
        if _style_key(token) in compact:
            ammo = value
            break
    style = ammo
    if style is None:
        for token, value in _QUERY_PLAYSTYLE_TOKENS:
            if _style_key(token) in compact:
                style = value
                break
    focus = None
    for token, value in _QUERY_FOCUS_TOKENS:
        if _style_key(token) in compact:
            focus = value
            break
    return style, ammo, focus


def resolve_artian_branch_plan(
    weapon_type: str | None,
    element: str | None,
    request: dict[str, Any],
    required: dict[str, int] | None = None,
    preferred: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Resolve physical/elemental branch from playstyle/ammo/focus first.

    Priority: explicit branch/focus > explicit playstyle/ammoType > query/skill
    inference > element presence (ambiguous: evaluate both pools).  ``element``
    only labels the weapon and never by itself locks restoration to elemental.
    """
    request = request if isinstance(request, dict) else {}
    artian_req = request.get("artian") if isinstance(request.get("artian"), dict) else {}

    raw_style = (
        request.get("playstyle") or request.get("combatStyle") or request.get("buildStyle")
        or artian_req.get("playstyle") or artian_req.get("combatStyle")
    )
    raw_ammo = (
        request.get("ammoType") or request.get("ammo") or request.get("ammoTypeKey")
        or artian_req.get("ammoType") or artian_req.get("ammo")
    )
    raw_branch = request.get("artianBranch") or request.get("combatBranch") or artian_req.get("branch")
    explicit_focus_raw = request.get("focus") or artian_req.get("focus")
    explicit_focus = parse_artian_focus(explicit_focus_raw)
    explicit_focus_from_field = explicit_focus is not None

    # Query inference is lower priority than explicit fields.
    q_style, q_ammo, q_focus = _query_playstyle_signals(request)
    if not explicit_focus:
        if q_focus:
            explicit_focus = q_focus
    skill_style, skill_ammo, skill_focus = infer_artian_playstyle_from_skills(
        _request_skill_names(request, required, preferred)
    )

    style_branch = None
    style_value = None
    ammo_kind = None
    style_source = None
    if raw_branch:
        branch_norm = _style_key(raw_branch)
        if branch_norm in {"physical", "物理"}:
            style_branch, style_value, style_source = "physical", "physical", "request.branch"
        elif branch_norm in {"elemental", "属性"}:
            style_branch, style_value, style_source = "elemental", "elemental", "request.branch"
        elif branch_norm in {"status", "异常"}:
            style_branch, style_value, style_source = "status", "status", "request.branch"

    if style_branch is None and raw_style:
        norm_style_branch = normalize_artian_playstyle(raw_style)
        if norm_style_branch:
            style_branch = norm_style_branch
            style_value = parse_ammo_type(raw_style) or norm_style_branch
            style_source = "request.playstyle"

    if style_branch is None and raw_ammo:
        norm_ammo_branch = normalize_artian_playstyle(raw_ammo)
        if norm_ammo_branch:
            style_branch = norm_ammo_branch
            ammo_kind = parse_ammo_type(raw_ammo) or norm_ammo_branch
            style_value = ammo_kind
            style_source = "request.ammoType"

    if style_branch is None and q_style:
        style_branch = normalize_artian_playstyle(q_style)
        style_value = q_ammo or q_style
        ammo_kind = q_ammo or parse_ammo_type(q_style)
        style_source = "query"
    elif style_branch is None and q_ammo:
        style_branch = normalize_artian_playstyle(q_ammo)
        style_value = q_ammo
        ammo_kind = parse_ammo_type(q_ammo) or q_ammo
        style_source = "query"

    if style_branch is None and skill_style:
        style_branch = normalize_artian_playstyle(skill_style)
        style_value = skill_ammo or style_branch
        ammo_kind = parse_ammo_type(skill_ammo or skill_style)
        style_source = "inferred_from_skills"

    # Focus is the explicit activation intent. attack/attribute are unambiguous.
    focus_branch = "physical" if explicit_focus == "attack" else (
        "elemental" if explicit_focus == "attribute" else None
    )
    conflict = None
    if focus_branch and style_branch in {"physical", "elemental"} and focus_branch != style_branch:
        conflict = (
            f"ARTIAN_STYLE_FOCUS_CONFLICT: playstyle/ammoType={style_source}:{style_value} "
            f"与 focus={explicit_focus} 不一致，按显式激化 focus={explicit_focus} 选择 {focus_branch} 分支。"
        )

    if focus_branch:
        branches = [focus_branch]
        source = "request.focus" if explicit_focus_from_field else "query.focus"
    elif style_branch in {"physical", "elemental"}:
        branches = [style_branch]
        source = style_source or "playstyle"
    elif style_branch == "status":
        branches = ["physical", "elemental"]
        source = (style_source or "playstyle") + ":status_ambiguous"
    elif element:
        branches = ["physical", "elemental"]
        source = "ambiguous_element_evaluate_both"
    else:
        branches = ["physical"]
        source = "default_no_element"

    ambiguous = len(branches) > 1
    branch_details = []
    for branch in branches:
        if explicit_focus:
            focus = explicit_focus
        else:
            focus = "attribute" if branch == "elemental" else "attack"
        branch_details.append({"branch": branch, "focus": focus})

    # Policy / jewel-priority branch: explicit single branch wins; for the
    # ambiguous two-branch case keep legacy element-based policy selection.
    if len(branches) == 1:
        policy_branch = branches[0]
    else:
        policy_branch = "elemental" if element else "physical"

    return {
        "branches": branches,
        "branchDetails": branch_details,
        "ambiguous": ambiguous,
        "policyBranch": policy_branch,
        "source": source,
        "playstyle": style_value,
        "ammoType": ammo_kind or style_value,
        "focus": explicit_focus,
        "focusSource": "explicit" if explicit_focus_from_field else ("query" if q_focus else "default"),
        "element": element,
        "conflictWarning": conflict,
        "explicit": bool(explicit_focus_from_field or style_source in {"request.branch", "request.playstyle", "request.ammoType"}),
        "note": (
            "物理/属性分支按玩法/弹种/激化与技能推断；element 只作为属性标签，不再单独决定复原/附加技能池。"
            "无法判定时同时评估物理与属性两池并以完整配装综合分选优。"
        ),
    }

WEAPON_TYPE_ALIASES = {
    "大剑": "gs", "gs": "gs", "greatsword": "gs", "great sword": "gs",
    "太刀": "ls", "ls": "ls", "longsword": "ls", "long sword": "ls",
    "双刀": "db", "双剑": "db", "db": "db", "dual": "db", "dualblades": "db", "dual blades": "db",
    "片手剑": "sns", "片手": "sns", "sns": "sns", "swordandshield": "sns",
    "sword&shield": "sns", "swordshield": "sns",
    "大锤": "hammer", "锤": "hammer", "hammer": "hammer",
    "狩猎笛": "hh", "笛子": "hh", "hh": "hh", "huntinghorn": "hh", "hunting horn": "hh",
    "长枪": "lance", "lance": "lance",
    "铳枪": "gl", "gl": "gl", "gunlance": "gl",
    "斩击斧": "sa", "斩斧": "sa", "sa": "sa", "switchaxe": "sa", "switch axe": "sa",
    "盾斧": "cb", "充能斧": "cb", "cb": "cb", "chargeblade": "cb", "charge blade": "cb",
    "操虫棍": "ig", "虫棍": "ig", "ig": "ig", "insectglaive": "ig", "insect glaive": "ig",
    "弓": "bow", "bow": "bow",
    "轻弩": "lbg", "lbg": "lbg", "lightbowgun": "lbg", "light bowgun": "lbg",
    "重弩": "hbg", "hbg": "hbg", "heavybowgun": "hbg", "heavy bowgun": "hbg",
}
WEAPON_LABELS = {
    "gs": "大剑", "ls": "太刀", "db": "双刀", "sns": "片手剑",
    "hammer": "大锤", "hh": "狩猎笛", "lance": "长枪", "gl": "铳枪",
    "sa": "斩击斧", "cb": "盾斧", "ig": "操虫棍", "bow": "弓",
    "lbg": "轻弩", "hbg": "重弩",
}
WEAPON_LABELS_EN = {
    "gs": "Great Sword", "ls": "Long Sword", "db": "Dual Blades", "sns": "Sword & Shield",
    "hammer": "Hammer", "hh": "Hunting Horn", "lance": "Lance", "gl": "Gunlance",
    "sa": "Switch Axe", "cb": "Charge Blade", "ig": "Insect Glaive", "bow": "Bow",
    "lbg": "Light Bowgun", "hbg": "Heavy Bowgun",
}
ELEMENT_LABELS_EN = {
    "fire": "Fire", "water": "Water", "ice": "Ice", "thunder": "Thunder",
    "dragon": "Dragon", "poison": "Poison", "paralysis": "Paralysis",
    "sleep": "Sleep", "blast": "Blast",
}


def strip_leading_ordinal(value: Any) -> str:
    """Remove export ordering prefixes like '12 ', '07_', '03.' from a display name.

    Mid-name numbers such as '太刀·校服2.0' and '1.0舒适' are preserved.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    cleaned = re.sub(r"^\s*\d+\s*(?:(?:[_\-\s、:：·]+)|(?:\.(?!\d)))\s*", "", text)
    return cleaned.strip() or text


def make_loadout_name(candidate: dict[str, Any], request: dict[str, Any]) -> str:
    """Build a descriptive loadout name without an ordinal prefix.

    WildsLoadoutsManager writes the top-level ``name`` verbatim into the
    in-game loadout slot name, so names must not contain export sequence
    numbers such as '01' or '12'.
    """
    explicit = request.get("name") or request.get("loadoutName") or request.get("title")
    if explicit:
        cleaned = strip_leading_ordinal(explicit)
        if cleaned:
            return cleaned
    english = is_english(request.get("_displayLanguage") or request.get("language"))
    weapon_type = resolve_weapon_type(request.get("weaponTypeKey") or request.get("weaponType"), {})
    element = request.get("element")
    if isinstance(element, str):
        element = ELEMENT_ALIASES.get(deco_norm(element), element.lower())
    if english:
        weapon_label = WEAPON_LABELS_EN.get(weapon_type, "")
        element_label = f"{ELEMENT_LABELS_EN[element]} " if element in ELEMENT_LABELS_EN else ""
        stage_label = "Endgame Build" if str(request.get("stage") or "endgame").lower() == "endgame" else "Build"
        if weapon_label:
            return f"{element_label}{weapon_label} {stage_label}".strip()
        weapon_name = str((candidate.get("weapon") or {}).get("name") or "").strip()
        if weapon_name:
            return f"{weapon_name} {stage_label}"
        return "MHWilds Build"
    weapon_label = WEAPON_LABELS.get(weapon_type, "")
    element_cn = ELEMENT_CHINESE.get(element, "")
    element_label = f"{element_cn}属性" if element_cn else ""
    stage_label = "终盘毕业" if str(request.get("stage") or "endgame").lower() == "endgame" else "配装"
    if weapon_label:
        return f"{element_label}{weapon_label}{stage_label}".strip()
    weapon_name = str((candidate.get("weapon") or {}).get("name") or "").strip()
    if weapon_name:
        return f"{weapon_name}{stage_label}"
    return "MHWilds配装"


def load_json(name: str) -> Any:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=8192)
def _norm_name_text(text: str) -> str:
    text = text.strip().replace("　", "")
    text = re.sub(r"\s+", "", text)
    return text.replace("・", "·").replace("•", "·").replace("【", "[").replace("】", "]")


def norm_name(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return _norm_name_text(value)
    return _norm_name_text(str(value))


def build_skill_alias(skills: dict[str, dict[str, Any]]) -> dict[str, str]:
    alias: dict[str, str] = {}
    # Parent/series names are canonical for a native ID; level-specific names
    # share the same native ID and must not overwrite the canonical entry.
    ordered = sorted(skills.items(), key=lambda kv: (1 if kv[1].get("parentSeries") else 0, kv[0]))
    for canonical, entry in ordered:
        alias[norm_name(canonical)] = canonical
        for alt in entry.get("aliases") or []:
            alias[norm_name(alt)] = canonical
        native_id = entry.get("nativeId")
        if isinstance(native_id, int):
            alias[f"#nativeid:{native_id}"] = canonical
    # English display names are accepted as input aliases too (display layer
    # never changes the canonical Chinese keys used for search).
    for en_norm, canonical in english_skill_aliases().items():
        alias.setdefault(en_norm, canonical)
    return alias


def resolve_skill(value: Any, skill_alias: dict[str, str]) -> str | None:
    if value is None:
        return None
    return skill_alias.get(norm_name(value))


def parse_skill_ref(ref: Any, skill_alias: dict[str, str]) -> tuple[str | None, int | None]:
    if isinstance(ref, dict):
        name = ref.get("name") or ref.get("skill")
        level = ref.get("level")
        native_id = ref.get("nativeId")
        if native_id is None and name is None and isinstance(ref.get("id"), int):
            native_id = ref.get("id")
        canonical = None
        if isinstance(native_id, int):
            canonical = skill_alias.get(f"#nativeid:{native_id}")
            if canonical is None and ref.get("name"):
                canonical = resolve_skill(ref.get("name"), skill_alias)
        else:
            canonical = resolve_skill(name, skill_alias)
        return canonical, int(level) if isinstance(level, int) else None
    if isinstance(ref, int) and not isinstance(ref, bool):
        return skill_alias.get(f"#nativeid:{ref}"), None
    text = str(ref)
    match = re.search(r"[Ll]v?\s*([0-9]+)$", text)
    level = int(match.group(1)) if match else None
    name = text[:match.start()].strip() if match else text
    return resolve_skill(name, skill_alias), level


def resolve_weapon_type(value: Any, weapon_types: dict[str, Any]) -> str | None:
    if not value:
        return None
    raw_key = norm_name(value)
    key = raw_key.lower()
    if key in weapon_types:
        return key
    for weapon_key, meta in weapon_types.items():
        meta_name = meta.get("name") if isinstance(meta, dict) else meta
        if norm_name(meta_name).lower() == key:
            return weapon_key
    for alias_key, weapon_key in WEAPON_TYPE_ALIASES.items():
        if norm_name(alias_key).lower() == key:
            return weapon_key
    return None


def weapon_element_entries(weapon: dict[str, Any]) -> list[dict[str, Any]]:
    """Return innate elements and ranged status delivery methods.

    ``value=None`` means the database only proves that a coating/ammo can deliver
    the status; it does not prove an innate status attack value.
    """
    result: list[dict[str, Any]] = []
    for element in weapon.get("element") or []:
        if isinstance(element, dict) and element.get("type"):
            result.append({
                "type": str(element["type"]).lower(),
                "value": element.get("value"),
                "hidden": bool(element.get("hidden")),
                "delivery": "element",
            })
        elif isinstance(element, str):
            result.append({
                "type": element.lower(),
                "value": None,
                "hidden": False,
                "delivery": "element",
            })
    for source in weapon.get("statusSources") or []:
        if isinstance(source, dict) and source.get("type"):
            result.append({
                "type": str(source["type"]).lower(),
                "value": None,
                "hidden": False,
                "delivery": source.get("delivery") or "status_source",
                "level": source.get("level"),
                "capacity": source.get("capacity"),
            })
    ammo_element_kinds = {
        "flaming": "fire", "water": "water", "freeze": "ice",
        "thunder": "thunder", "dragon": "dragon",
    }
    seen_elements = {item["type"] for item in result}
    for ammo in weapon.get("ammo") or []:
        if not isinstance(ammo, dict):
            continue
        mapped = ammo_element_kinds.get(str(ammo.get("kind") or "").lower())
        if mapped and mapped not in seen_elements:
            seen_elements.add(mapped)
            result.append({
                "type": mapped,
                "value": None,
                "hidden": False,
                "delivery": "ammo",
                "level": ammo.get("level"),
                "capacity": ammo.get("capacity"),
                "rapid": bool(ammo.get("rapid")),
            })
    return result


def weapon_elements(weapon: dict[str, Any]) -> list[str]:
    return [item["type"] for item in weapon_element_entries(weapon)]


def has_innate_element(weapon: dict[str, Any], element: str) -> bool:
    return any(
        item.get("type") == element and item.get("delivery") == "element"
        and item.get("value") is not None
        for item in weapon_element_entries(weapon)
    )


def element_skill_name(
    element: str,
    innate_only: bool = True,
    has_innate_value: bool = True,
) -> str | None:
    chinese = ELEMENT_CHINESE.get(element)
    if not chinese:
        return None
    if innate_only and element in {"poison", "paralysis", "sleep", "blast"} and not has_innate_value:
        # Ranged coating/ammo availability is not the same as an innate status
        # value. Do not force 毒属性强化/麻痹属性强化 for coating-only weapons.
        return None
    if element in {"fire", "water", "ice", "thunder", "dragon"}:
        return f"{chinese}属性攻击强化"
    return f"{chinese}属性强化"


def dynamic_preferred_targets(
    weapon: dict[str, Any],
    required: dict[str, int],
    preferred: dict[str, int],
    max_levels: dict[str, int],
) -> dict[str, int]:
    """Add innate element/status skills as soft targets for a selected weapon."""
    targets = dict(preferred)
    for entry in weapon_element_entries(weapon):
        if entry.get("delivery") != "element" or entry.get("value") is None:
            continue
        skill = element_skill_name(entry.get("type"), has_innate_value=True)
        if not skill or skill in required:
            continue
        target = int(max_levels.get(skill) or 1)
        targets[skill] = max(int(targets.get(skill) or 0), target)
    return targets


def artian_bonus_map(weapon: dict[str, Any]) -> dict[str, Any]:
    """Normalize confirmed Artian production/restoration bonuses."""
    instance = weapon.get("artian") if isinstance(weapon.get("artian"), dict) else {}
    production = instance.get("productionBonuses") if isinstance(instance.get("productionBonuses"), dict) else {}
    restoration = instance.get("restorationBonuses") if isinstance(instance.get("restorationBonuses"), dict) else {}
    performance = instance.get("performanceTypes") or []
    if isinstance(performance, str):
        performance = [performance]
    set_contrib = instance.get("weaponSetContribution") if isinstance(instance.get("weaponSetContribution"), dict) else {}
    return {
        "instance": instance,
        "production": production,
        "restoration": restoration,
        "performanceTypes": [norm_name(x) for x in performance if x is not None],
        "weaponSetContribution": set_contrib,
        "verified": bool(instance.get("verified")),
        "countingPolicy": set_contrib.get("countingPolicy"),
    }


def numeric_bonus_total(source: dict[str, Any], keys: list[str]) -> float:
    total = 0.0
    for key in keys:
        value = source.get(key)
        if isinstance(value, (int, float)):
            total += float(value)
        elif isinstance(value, list):
            total += sum(float(x) for x in value if isinstance(x, (int, float)))
    return total


def artian_score(weapon: dict[str, Any]) -> tuple[float, dict[str, float]]:
    artian = artian_bonus_map(weapon)
    production = artian["production"]
    restoration = artian["restoration"]
    attack = numeric_bonus_total(production, ["attackBoost", "baseAttackBoost", "attack"])
    element = numeric_bonus_total(production, ["elementBoost", "attributeBoost", "element"])
    affinity = numeric_bonus_total(production, ["affinityBoost", "affinity"])
    attack_ex = numeric_bonus_total(restoration, ["attackBoostEx", "baseAttackBoostEx"])
    element_ex = numeric_bonus_total(restoration, ["elementBoostEx", "attributeBoostEx"])
    affinity_ex = numeric_bonus_total(restoration, ["affinityBoostEx", "affinityEx"])
    score = attack * 0.05 + element * 0.15 + affinity * 0.2
    score += attack_ex * 0.05 + element_ex * 0.15 + affinity_ex * 0.2
    return score, {
        "productionAttack": attack,
        "productionElement": element,
        "productionAffinity": affinity,
        "restorationAttackEx": attack_ex,
        "restorationElementEx": element_ex,
        "restorationAffinityEx": affinity_ex,
    }


def weapon_score(weapon: dict[str, Any]) -> float:
    attack = float(weapon.get("attack") or 0)
    affinity = float(weapon.get("affinity") or 0)
    element_value = 0.0
    for element in weapon.get("element") or []:
        if isinstance(element, dict):
            element_value += float(element.get("value") or 0)
    slots = sum(int(x or 0) for x in weapon.get("slots") or [])
    status_sources = len(weapon.get("statusSources") or [])
    skill_points = 0.0
    for skill in weapon.get("skills") or []:
        if isinstance(skill, dict):
            skill_points += float(skill.get("level") or 0)
    artian_score_value, _ = artian_score(weapon)
    return (
        attack * 0.05 + affinity * 0.2 + element_value * 0.15
        + status_sources * 1.5 + slots * 2 + skill_points * 3
        + artian_score_value
    )


def armor_skill_map(
    piece: dict[str, Any] | None,
    skill_alias: dict[str, str] | None = None,
) -> dict[str, int]:
    out: dict[str, int] = {}
    if not piece:
        return out
    for skill in piece.get("skills") or []:
        if isinstance(skill, dict) and skill.get("name") and isinstance(skill.get("level"), int):
            name = resolve_skill(skill.get("name"), skill_alias or {}) or skill["name"]
            out[name] = out.get(name, 0) + skill["level"]
    return out


def charm_skill_map(
    charm: dict[str, Any] | None,
    skill_alias: dict[str, str] | None = None,
) -> dict[str, int]:
    out: dict[str, int] = {}
    if not charm:
        return out
    for skill in charm.get("skills") or []:
        if isinstance(skill, dict) and skill.get("name") and isinstance(skill.get("level"), int):
            name = resolve_skill(skill.get("name"), skill_alias or {}) or skill["name"]
            out[name] = out.get(name, 0) + skill["level"]
    return out


def weapon_skill_map(weapon: dict[str, Any], skill_alias: dict[str, str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for skill in weapon.get("skills") or []:
        if isinstance(skill, dict):
            canonical = resolve_skill(skill.get("name"), skill_alias)
            level = skill.get("level")
            if canonical and isinstance(level, int):
                out[canonical] = out.get(canonical, 0) + level
    return out


def artian_set_contributions(weapon: dict[str, Any]) -> list[dict[str, Any]]:
    artian = artian_bonus_map(weapon)
    contrib = artian["weaponSetContribution"]
    raw = contrib.get("series") if isinstance(contrib.get("series"), list) else []
    result = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = item.get("name") or item.get("skillName")
        pieces = item.get("pieces") or item.get("count") or 1
        if name and isinstance(pieces, int):
            result.append({
                "name": name,
                "pieces": pieces,
                "countingPolicy": contrib.get("countingPolicy") or "unverified",
                "evidence": contrib.get("evidence") or artian["instance"].get("evidence"),
                "source": artian["instance"].get("source"),
            })
    return result


def add_skill_map(target: dict[str, int], source: dict[str, int]) -> None:
    for name, level in source.items():
        target[name] = target.get(name, 0) + level


def weapon_trait_value(weapon: dict[str, Any], field: str) -> Any:
    value = weapon.get(field)
    if isinstance(value, dict):
        return value.get("type") or value.get("name") or value.get("level")
    return value


def resolve_artian_focus(
    value: Any,
    element: str | None,
    branch: str | None = None,
) -> str:
    """Resolve the Gogmazios focus from explicit value, playstyle branch, element.

    test.10: a physical branch keeps 攻击激化 even when the weapon carries an
    element/status label (e.g. 麻痹属性 + 通常弹).  Only Elemental branches
    default to 属性激化.
    """
    if value:
        parsed = parse_artian_focus(value)
        if parsed:
            return parsed
        key = norm_name(value).lower()
        if key in ARTIAN_FOCUS_ALIASES:
            return ARTIAN_FOCUS_ALIASES[key]
    if branch == "physical":
        return "attack"
    if branch == "elemental":
        return "attribute"
    if element:
        return "attribute"
    return "attack"


def artian_performance_label(element: str | None, focus: str) -> str:
    element_key = element if element in ELEMENT_CHINESE else "dragon"
    focus_key = focus if focus in ARTIAN_FOCUS_LABELS else "attack"
    return f"{ELEMENT_CHINESE[element_key]}属性类型 · {ARTIAN_FOCUS_LABELS[focus_key]}激化类型"


def artian_family_key(
    weapon_type: str | None,
    element: str | None,
    branch: str | None = None,
) -> str:
    if weapon_type == "bow":
        family = "bow"
    elif weapon_type in {"lbg", "hbg"}:
        family = "gunner"
    else:
        family = "melee"
    resolved_branch = branch if branch in {"physical", "elemental"} else (
        "elemental" if element in ELEMENT_CHINESE else "physical"
    )
    return f"{family}_{resolved_branch}"


def artian_branch(element: str | None) -> str:
    """Legacy element-only branch; new callers should use resolve_artian_branch_plan."""
    return "elemental" if element in ELEMENT_CHINESE else "physical"


@lru_cache(maxsize=1)
def armor_bonus_name_maps() -> dict[str, dict[str, int]]:
    """Return name->skillId maps split by the authoritative bonus category."""
    armor_doc = load_json("armor.json")
    set_skills: dict[str, int] = {}
    group_skills: dict[str, int] = {}
    for series in armor_doc.get("series") or []:
        if not isinstance(series, dict):
            continue
        set_bonus = series.get("setBonus")
        if isinstance(set_bonus, dict) and set_bonus.get("skillId") is not None and set_bonus.get("skillName"):
            set_skills[str(set_bonus["skillName"])] = int(set_bonus["skillId"])
        group_bonus = series.get("groupBonus")
        if isinstance(group_bonus, dict) and group_bonus.get("skillId") is not None and group_bonus.get("skillName"):
            group_skills[str(group_bonus["skillName"])] = int(group_bonus["skillId"])
    return {"seriesSkills": set_skills, "groupSkills": group_skills}


def validate_artian_attached_pair(group_skill: Any, series_skill: Any) -> list[str]:
    """Validate the mod-format pair against groupBonus/setBonus categories."""
    maps = armor_bonus_name_maps()
    group_skill = str(group_skill or "").strip()
    series_skill = str(series_skill or "").strip()
    errors: list[str] = []
    if not group_skill or group_skill not in maps["groupSkills"]:
        errors.append(
            f"ARTIAN_GROUP_SKILL_INVALID: groupSkill={group_skill!r} 必须是 armor.json groupBonus 中的组合技能"
            f"（如霸主之魂），不能填系列技能；合法示例: {', '.join(list(maps['groupSkills'])[:5])}"
        )
    if not series_skill or series_skill not in maps["seriesSkills"]:
        errors.append(
            f"ARTIAN_SERIES_SKILL_INVALID: seriesSkill={series_skill!r} 必须是 armor.json setBonus 中的系列技能"
            f"（如巨戟龙的默示录/黑蚀龙之力），不能填组合技能；合法示例: {', '.join(list(maps['seriesSkills'])[:5])}"
        )
    return errors


def artian_ideal_template(
    weapon_type: str | None,
    element: str | None,
    template: dict[str, Any],
    research_patches: list[dict[str, Any]] | None = None,
    focus: str | None = None,
    mechanical_doc: dict[str, Any] | None = None,
    group_skill: str | None = None,
    series_skill: str | None = None,
    reinforcement_slots: list[str] | None = None,
    attached_skill_meta: dict[str, Any] | None = None,
    restoration_meta: dict[str, Any] | None = None,
    branch: str | None = None,
    playstyle: str | None = None,
) -> dict[str, Any]:
    """Build a Gogmazios/Artian ideal template plan.

    test.9 accepts per-variant attached skills and scored restoration slots;
    defaults are only a fallback when no candidate pool is available.  The
    template describes target rolls only; it never pretends to be a random
    in-game identification result.
    """
    branch = branch if branch in {"physical", "elemental"} else artian_branch(element)
    merged = template
    if research_patches:
        merged = merge_artian_template_patches(template, research_patches)
    common = merged.get("common") or {}
    branch_doc = ((merged.get("weaponTypes") or {}).get(weapon_type or "") or {}).get(branch) or {}
    production = {
        **(common.get("productionBonusTargets") or {}),
        **(branch_doc.get("productionBonusTargets") or {}),
    }
    restoration = {
        **(common.get("restorationBonusTargets") or {}),
        **(branch_doc.get("restorationBonusTargets") or {}),
    }

    def compact_targets(raw: dict[str, Any]) -> list[dict[str, Any]]:
        result = []
        for key, rule in raw.items():
            if not isinstance(rule, dict):
                continue
            result.append({
                "key": key,
                "preferredMin": rule.get("preferredMin") or rule.get("min"),
                "required": bool(rule.get("required")),
                "reason": rule.get("reason"),
            })
        return result

    mech = mechanical_doc if isinstance(mechanical_doc, dict) else load_json("artian_mechanical_bases.json")
    defaults = mech.get("defaults") or {}
    focus_key = resolve_artian_focus(focus, element, branch)
    performance = artian_performance_label(element, focus_key)
    family = artian_family_key(weapon_type, element, branch)
    production_slots = list(defaults.get("production") or [
        "基础攻击力增强", "基础攻击力增强", "基础攻击力增强",
    ])
    if not reinforcement_slots:
        selected_restoration = select_artian_restoration_variant(
            weapon_type, element, mech, branch=branch, focus=focus_key,
        )
        reinforcement_slots = selected_restoration.get("slots") or []
        restoration_meta = restoration_meta or selected_restoration
    reinforcement_slots = list(reinforcement_slots or (defaults.get("reinforcement") or {}).get(family) or [])
    if len(production_slots) != 3:
        production_slots = ["基础攻击力增强"] * 3
    if len(reinforcement_slots) != 5:
        reinforcement_slots = [
            "基础攻击力强化EX", "基础攻击力强化EX", "会心率强化EX",
            "锋利度/装填强化EX", "基础攻击力强化Ⅲ",
        ]

    performance_labels = [part.strip() for part in performance.split("·") if part.strip()]
    performance_keys = ["element", {
        "attack": "attackActivation",
        "affinity": "affinityActivation",
        "attribute": "elementActivation",
    }[focus_key]]

    resolved_group = str(group_skill or defaults.get("groupSkill") or "霸主之魂").strip()
    resolved_series = str(series_skill or defaults.get("seriesSkill") or "巨戟龙的默示录").strip()
    pair_errors = validate_artian_attached_pair(resolved_group, resolved_series)
    if pair_errors:
        raise ValueError("; ".join(pair_errors))
    attached_meta = dict(attached_skill_meta or {})
    attached_meta.setdefault("groupSkill", resolved_group)
    attached_meta.setdefault("seriesSkill", resolved_series)
    attached_meta.setdefault("groupSkillId", armor_bonus_name_maps()["groupSkills"].get(resolved_group))
    attached_meta.setdefault("seriesSkillId", armor_bonus_name_maps()["seriesSkills"].get(resolved_series))
    attached_meta.setdefault("status", "automatic_candidate")
    attached_meta.setdefault("source", "artian_attached_skills_candidate")
    attached_meta.setdefault("legalInDatabase", True)
    attached_meta.setdefault("gameVerified", False)
    attached_meta.setdefault("inferred", True)

    # These are target attached-skill candidates; the pair is counted as one
    # template piece in search, never presented as an in-game identified roll.
    candidate_skills = [
        {
            "name": resolved_group,
            "kind": "groupSkill",
            "table": "armor.json#groupBonus",
            "source": attached_meta.get("source"),
            "status": attached_meta.get("status"),
            "countingPolicy": "template_candidate",
        },
        {
            "name": resolved_series,
            "kind": "seriesSkill",
            "table": "armor.json#setBonus",
            "source": attached_meta.get("source"),
            "status": attached_meta.get("status"),
            "countingPolicy": "template_candidate",
        },
    ]
    if focus_key == "attribute":
        candidate_skills.insert(0, {
            "name": "属性激化类型",
            "source": "user_screenshot_and_web_suggested",
            "kind": "performanceType",
        })

    return {
        "mode": "ideal_template",
        "weaponType": weapon_type,
        "branch": branch,
        "playstyle": playstyle,
        "element": element,
        "weaponClass": "gogmazios_artian",
        "focus": focus_key,
        "performance": performance,
        "performanceTypes": performance_labels,
        "performanceTypeKeys": performance_keys,
        "productionSlotNames": production_slots,
        "reinforcementSlotNames": reinforcement_slots,
        "groupSkill": resolved_group,
        "seriesSkill": resolved_series,
        "productionBonusTargets": compact_targets(production),
        "restorationBonusTargets": compact_targets(restoration),
        "candidateWeaponSkills": candidate_skills,
        "attachedSkillSelection": attached_meta,
        "restorationSelection": restoration_meta or {},
        "setContributionPolicy": {
            "countingPolicy": "verified_template",
            "note": "机械武器 groupSkill 按组合技能 1 件、seriesSkill 按系列技能 1 件计入模板套装搜索；实际发动与随机鉴定仍需在游戏内核对。",
        },
        "notes": branch_doc.get("notes") or [],
        "evidenceLevel": "builtin_template_mod_v4_7",
        "concreteWeaponGenerated": False,
        "importableWeaponInstance": False,
    }


def artian_template_matches(
    weapon: dict[str, Any],
    template: dict[str, Any] | None,
    element: str | None,
) -> tuple[bool, list[str], dict[str, Any]]:
    if not template:
        return True, [], {}
    artian = artian_bonus_map(weapon)
    if not artian["instance"]:
        return True, ["ARTIAN_INSTANCE_MISSING: 该武器没有已确认的机械生产/复原词条；模板只用于提示目标方向，不能视为已满足。"], {}
    failures=[]; details={"production":{},"restoration":{},"performanceTypes":artian["performanceTypes"]}
    branch = (weapon.get("artianSpec") or {}).get("branch") or (
        "elemental" if element in ELEMENT_DAMAGE_TYPES or element in STATUS_TYPES else "physical"
    )
    branch_template=(template.get("weaponTypes") or {}).get(weapon.get("weaponTypeKey"),{}).get(branch)
    common=template.get("common") or {}
    production_targets={**(common.get("productionBonusTargets") or {}), **((branch_template or {}).get("productionBonusTargets") or {})}
    restoration_targets={**(common.get("restorationBonusTargets") or {}), **((branch_template or {}).get("restorationBonusTargets") or {})}
    for key,rule in production_targets.items():
        if not isinstance(rule,dict): continue
        minimum=rule.get("preferredMin") or rule.get("min")
        actual=numeric_bonus_total(artian["production"],[key])
        details["production"][key]={"actual":actual,"preferredMin":minimum}
        if isinstance(minimum,(int,float)) and actual<minimum and rule.get("required") is True:
            failures.append(f"ARTIAN_PRODUCTION_BONUS_BELOW_TARGET: {key}={actual}, target>={minimum}")
    for key,rule in restoration_targets.items():
        if not isinstance(rule,dict): continue
        minimum=rule.get("preferredMin") or rule.get("min")
        actual=numeric_bonus_total(artian["restoration"],[key])
        details["restoration"][key]={"actual":actual,"preferredMin":minimum}
        if isinstance(minimum,(int,float)) and actual<minimum and rule.get("required") is True:
            failures.append(f"ARTIAN_RESTORATION_BONUS_BELOW_TARGET: {key}={actual}, target>={minimum}")
    required_types=(branch_template or {}).get("performanceTypes") or []
    if required_types:
        normalized=[norm_name(x) for x in required_types]
        if not any(x in artian["performanceTypes"] for x in normalized):
            failures.append("ARTIAN_PERFORMANCE_TYPE_MISSING: 需要 "+",".join(required_types)+"，实际="+",".join(artian["performanceTypes"]))
    return not failures, failures, details


ARTIAN_PRODUCTION_KEYS = {
    "基础攻击力增强": "attackBoost",
    "会心率增强": "affinityBoost",
    "属性增强": "elementBoost",
}
ARTIAN_RESTORATION_KEYS = {
    "基础攻击力强化Ⅰ": "attackBoostEx",
    "会心率强化Ⅰ": "affinityBoostEx",
    "锋利度/装填强化Ⅰ": "sharpnessOrReloadBoostEx",
    "属性强化Ⅰ": "elementBoostEx",
    "基础攻击力强化Ⅱ": "attackBoostEx",
    "会心率强化Ⅱ": "affinityBoostEx",
    "属性强化Ⅱ": "elementBoostEx",
    "基础攻击力强化Ⅲ": "attackBoostEx",
    "会心率强化Ⅲ": "affinityBoostEx",
    "基础攻击力强化EX": "attackBoostEx",
    "会心率强化EX": "affinityBoostEx",
    "锋利度/装填强化EX": "sharpnessOrReloadBoostEx",
    "属性强化EX": "elementBoostEx",
}
ARTIAN_BONUS_APPROX_VALUES = {
    "基础攻击力强化Ⅰ": 5, "会心率强化Ⅰ": 2, "锋利度/装填强化Ⅰ": 5, "属性强化Ⅰ": 10,
    "基础攻击力强化Ⅱ": 10, "会心率强化Ⅱ": 5, "属性强化Ⅱ": 20,
    "基础攻击力强化Ⅲ": 15, "会心率强化Ⅲ": 8,
    "基础攻击力强化EX": 50, "会心率强化EX": 10, "锋利度/装填强化EX": 12, "属性强化EX": 50,
}
ARTIAN_PRODUCTION_APPROX_VALUES = {
    "基础攻击力增强": 5,
    "会心率增强": 5,
    "属性增强": 10,
}
ARTIAN_RESTORATION_CATEGORY_RULES = (
    ("基础攻击力强化", "基础攻击力强化", "attack"),
    ("会心率强化", "会心率强化", "affinity"),
    ("属性强化", "属性强化", "element"),
    ("锋利度/装填强化", "锋利度/装填强化", "sharpnessOrReload"),
)


def validate_restoration_slots(
    slots: list[str] | None,
    mechanical_doc: dict[str, Any] | None = None,
) -> list[str]:
    """Validate five restoration slots against count and EX-per-category limits."""
    mech = mechanical_doc if isinstance(mechanical_doc, dict) else load_json("artian_mechanical_bases.json")
    rules = mech.get("restorationRules") or {}
    max_ex = int(rules.get("maxExPerCategory") or 2)
    max_counts = rules.get("maxCountPerCategory") or {}
    errors: list[str] = []
    if not isinstance(slots, list) or len(slots) != 5 or not all(isinstance(x, str) and x for x in slots):
        return ["ARTIAN_RESTORATION_INVALID: reinforcement 必须是 5 个非空词条名。"]
    ex_counts: dict[str, int] = defaultdict(int)
    total_counts: dict[str, int] = defaultdict(int)
    for raw_name in slots:
        name = raw_name.strip()
        matched = None
        for prefix, category, _key in ARTIAN_RESTORATION_CATEGORY_RULES:
            if name.startswith(prefix):
                matched = (category, name[len(prefix):])
                break
        if matched is None or name not in ARTIAN_BONUS_APPROX_VALUES:
            errors.append(f"ARTIAN_RESTORATION_UNKNOWN: 未识别复原词条 {name!r}。")
            continue
        category, suffix = matched
        if suffix not in {"Ⅰ", "Ⅱ", "Ⅲ", "EX"}:
            errors.append(f"ARTIAN_RESTORATION_GRADE_INVALID: 词条 {name!r} 的等级后缀必须是 Ⅰ/Ⅱ/Ⅲ/EX。")
            continue
        whitelist = rules.get("gradeWhitelist") or {}
        allowed = whitelist.get(category)
        if isinstance(allowed, list) and allowed and suffix not in allowed:
            errors.append(
                f"ARTIAN_RESTORATION_GRADE_INVALID: 游戏内不存在词条 {name!r}；「{category}」只有 {'/'.join(allowed)}。"
            )
            continue
        total_counts[category] += 1
        if suffix == "EX":
            ex_counts[category] += 1
    for category, count in ex_counts.items():
        if count > max_ex:
            errors.append(f"ARTIAN_RESTORATION_EX_LIMIT: {category} 有 {count} 条 EX，超过同类 EX≤{max_ex}。")
    for category, count in total_counts.items():
        limit = max_counts.get(category)
        if isinstance(limit, (int, float)) and count > int(limit):
            errors.append(f"ARTIAN_RESTORATION_COUNT_LIMIT: {category} 有 {count} 条，超过上限 {int(limit)}。")
    return errors


def score_restoration_slots(
    slots: list[str],
    weapon_type: str | None,
    element: str | None,
    mechanical_doc: dict[str, Any] | None = None,
) -> float:
    """Approximate panel-value score using branch weights from the data table."""
    mech = mechanical_doc if isinstance(mechanical_doc, dict) else load_json("artian_mechanical_bases.json")
    family_prefix = artian_family_key(weapon_type, element).split("_", 1)[0]
    weights = ((mech.get("restorationScoringWeights") or {}).get(family_prefix) or {})
    total = 0.0
    for raw_name in slots:
        name = raw_name.strip()
        value = float(ARTIAN_BONUS_APPROX_VALUES.get(name) or 0.0)
        key = None
        for prefix, _category, weight_key in ARTIAN_RESTORATION_CATEGORY_RULES:
            if name.startswith(prefix):
                key = weight_key
                break
        total += value * float(weights.get(key or "", 0.0))
    return round(total, 4)


def select_artian_restoration_variant(
    weapon_type: str | None,
    element: str | None,
    mechanical_doc: dict[str, Any] | None = None,
    branch: str | None = None,
    focus: str | None = None,
) -> dict[str, Any]:
    """Pick the highest-scoring legal restoration candidate for this playstyle branch.

    ``branch`` (physical/elemental) should come from the combat playstyle,
    ammo type or explicit focus — not merely from whether ``element`` exists.
    When omitted, falls back to the legacy element-based family for callers
    that have no playstyle context.
    """
    mech = mechanical_doc if isinstance(mechanical_doc, dict) else load_json("artian_mechanical_bases.json")
    family = artian_family_key(weapon_type, element, branch)
    defaults = mech.get("defaults") or {}
    fallback_slots = list((defaults.get("reinforcement") or {}).get(family) or [
        "基础攻击力强化EX", "基础攻击力强化EX", "会心率强化EX",
        "锋利度/装填强化EX", "基础攻击力强化Ⅲ",
    ])
    evaluated: list[dict[str, Any]] = []
    for index, raw in enumerate(mech.get("restorationVariants", {}).get(family) or []):
        if not isinstance(raw, dict):
            continue
        slots = list(raw.get("slots") or [])
        errors = validate_restoration_slots(slots, mech)
        score = score_restoration_slots(slots, weapon_type, element, mech) if not errors else None
        evaluated.append({
            "variantId": raw.get("id") or f"{family}_variant_{index + 1}",
            "slots": slots,
            "score": score,
            "legal": not errors,
            "errors": errors,
            "status": raw.get("status") or "database_legal_candidate",
            "source": "artian_restoration_candidate",
            "sourceDetail": raw.get("source") or "artian_mechanical_bases.json#restorationVariants",
            "gameVerified": bool(raw.get("gameVerified", False)),
            "note": raw.get("note"),
        })
    valid = [item for item in evaluated if item.get("legal") and item.get("score") is not None]
    if valid:
        valid.sort(key=lambda item: (-float(item["score"]), evaluated.index(item)))
        chosen = dict(valid[0])
        chosen.update({
            "family": family,
            "branch": family.rsplit("_", 1)[-1],
            "focus": focus,
            "selectionMode": "dynamic_scored",
            "inferred": True,
            "evaluated": evaluated,
            "note": "按玩法分支候选池与面板权重对合法复原词条做近似评分；不是实机随机鉴定结果。",
        })
        return chosen
    score = score_restoration_slots(fallback_slots, weapon_type, element, mech)
    return {
        "variantId": f"{family}_fallback_default",
        "slots": fallback_slots,
        "score": score,
        "legal": not validate_restoration_slots(fallback_slots, mech),
        "errors": validate_restoration_slots(fallback_slots, mech),
        "status": "fallback_default",
        "source": "inferred",
        "sourceDetail": "artian_mechanical_bases.json#defaults.reinforcement",
        "gameVerified": False,
        "family": family,
        "branch": family.rsplit("_", 1)[-1],
        "focus": focus,
        "selectionMode": "fallback_default",
        "inferred": True,
        "evaluated": evaluated,
        "note": "候选池为空或全部非法，已回退内置默认模板；需核对数据表。",
    }


def resolve_artian_reinforcement_slots(
    weapon_type: str | None,
    element: str | None,
    request: dict[str, Any],
    mechanical_doc: dict[str, Any] | None = None,
    branch: str | None = None,
    focus: str | None = None,
) -> dict[str, Any]:
    """Resolve explicit request.reinforcement or dynamically score candidates."""
    mech = mechanical_doc if isinstance(mechanical_doc, dict) else load_json("artian_mechanical_bases.json")
    artian_req = request.get("artian") if isinstance(request.get("artian"), dict) else {}
    explicit = artian_req.get("reinforcement")
    if explicit is not None:
        errors = validate_restoration_slots(explicit, mech)
        if errors:
            raise ValueError("; ".join(errors))
        slots = [str(x).strip() for x in explicit]
        return {
            "variantId": "user_explicit",
            "slots": slots,
            "score": score_restoration_slots(slots, weapon_type, element, mech),
            "legal": True,
            "errors": [],
            "status": "user_specified",
            "source": "user_request",
            "sourceDetail": "request.artian.reinforcement",
            "gameVerified": False,
            "family": artian_family_key(weapon_type, element, branch),
            "branch": branch or artian_branch(element),
            "focus": focus,
            "selectionMode": "explicit",
            "inferred": False,
            "evaluated": [],
            "note": "用户显式指定的复原词条；已通过 EX/总数规则校验。",
        }
    return select_artian_restoration_variant(
        weapon_type, element, mech, branch=branch, focus=focus,
    )


def resolve_artian_attached_variants(
    weapon_type: str | None,
    element: str | None,
    request: dict[str, Any],
    branch: str | None = None,
    playstyle: str | None = None,
    focus: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return legal (groupSkill, seriesSkill) variants for the weapon branch.

    Auto mode returns the priority-ordered candidates from
    ``artian_attached_skills.json``.  Explicit request values force that pair
    (missing side is completed from the best candidate) and reject names that
    are not in the authoritative ``armor.json`` category table.
    """
    if not weapon_type:
        raise ValueError("ARTIAN_WEAPON_TYPE_REQUIRED: 动态附加技能候选需要 weaponType。")
    if branch not in {"physical", "elemental"}:
        plan = resolve_artian_branch_plan(weapon_type, element, request)
        branch = plan["branches"][0] if len(plan.get("branches") or []) == 1 else artian_branch(element)
    doc = load_json("artian_attached_skills.json")
    selection_doc = doc.get("selection") or {}
    artian_req = request.get("artian") if isinstance(request.get("artian"), dict) else {}
    explicit_group = str(artian_req.get("groupSkill") or "").strip()
    explicit_series = str(artian_req.get("seriesSkill") or "").strip()
    confirmed_instance = bool(artian_req.get("confirmedInstance", False))
    pool_raw = (((doc.get("weaponCandidates") or {}).get(weapon_type) or {}).get(branch) or [])
    pool: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for index, raw in enumerate(pool_raw):
        if not isinstance(raw, dict):
            continue
        errors = validate_artian_attached_pair(raw.get("groupSkill"), raw.get("seriesSkill"))
        if errors:
            skipped.append({"id": raw.get("id"), "errors": errors})
            continue
        pool.append({
            "id": raw.get("id") or f"{weapon_type}_{branch}_{index + 1}",
            "groupSkill": str(raw.get("groupSkill")),
            "seriesSkill": str(raw.get("seriesSkill")),
            "groupSkillId": armor_bonus_name_maps()["groupSkills"].get(raw.get("groupSkill")),
            "seriesSkillId": armor_bonus_name_maps()["seriesSkills"].get(raw.get("seriesSkill")),
            "priority": float(raw.get("priority") or 0.0),
            "status": raw.get("status") or "database_legal_candidate",
            "source": "artian_attached_skills_candidate",
            "sourceDetail": raw.get("source") or "artian_attached_skills.json",
            "legalInDatabase": True,
            "gameVerified": bool(raw.get("gameVerified", False)),
            "evidence": raw.get("evidence") or "",
            "branch": branch,
            "playstyle": playstyle,
            "focus": focus,
            "inferred": not confirmed_instance,
        })
    pool.sort(key=lambda item: (-item["priority"], item["id"]))
    if not pool:
        defaults = load_json("artian_mechanical_bases.json").get("defaults") or {}
        fallback = {
            "id": f"{weapon_type}_{branch}_fallback_default",
            "groupSkill": defaults.get("groupSkill") or "霸主之魂",
            "seriesSkill": defaults.get("seriesSkill") or "巨戟龙的默示录",
            "priority": 0.0,
            "status": "fallback_default",
            "source": "inferred",
            "sourceDetail": "artian_mechanical_bases.json#defaults",
            "legalInDatabase": True,
            "gameVerified": False,
            "evidence": "候选池为空，回退默认语义 pair；需核对数据表。",
            "branch": branch,
            "playstyle": playstyle,
            "focus": focus,
            "inferred": True,
        }
        errors = validate_artian_attached_pair(fallback["groupSkill"], fallback["seriesSkill"])
        if errors:
            raise ValueError("; ".join(errors))
        fallback["groupSkillId"] = armor_bonus_name_maps()["groupSkills"].get(fallback["groupSkill"])
        fallback["seriesSkillId"] = armor_bonus_name_maps()["seriesSkills"].get(fallback["seriesSkill"])
        pool = [fallback]

    if explicit_group or explicit_series:
        base = pool[0]
        group = explicit_group or base["groupSkill"]
        series = explicit_series or base["seriesSkill"]
        errors = validate_artian_attached_pair(group, series)
        if errors:
            raise ValueError("; ".join(errors))
        variant = {
            "id": f"{weapon_type}_{branch}_user_explicit",
            "groupSkill": group,
            "seriesSkill": series,
            "groupSkillId": armor_bonus_name_maps()["groupSkills"].get(group),
            "seriesSkillId": armor_bonus_name_maps()["seriesSkills"].get(series),
            "priority": 1000.0,
            "status": "user_specified",
            "source": "user_request",
            "sourceDetail": "request.artian",
            "legalInDatabase": True,
            "gameVerified": confirmed_instance,
            "evidence": "用户显式指定；名称与 groupBonus/setBonus 分类已验证。",
            "branch": branch,
            "playstyle": playstyle,
            "focus": focus,
            "inferred": not confirmed_instance,
        }
        info = {
            "selectionMode": "explicit",
            "inferred": not confirmed_instance,
            "requestedGroupSkill": explicit_group or None,
            "requestedSeriesSkill": explicit_series or None,
            "maxVariants": 1,
            "branch": branch,
            "playstyle": playstyle,
            "focus": focus,
            "poolSize": len(pool),
            "evaluatedPairs": [{
                "id": variant["id"],
                "groupSkill": group,
                "seriesSkill": series,
                "status": variant["status"],
                "branch": branch,
            }],
            "invalidPoolEntries": skipped,
            "note": "已强制使用请求指定的附加技能 pair；省略的一侧由该武器分支最高优先级候选补齐。",
        }
        return [variant], info

    try:
        max_variants = int(artian_req.get(
            "maxAttachedSkillVariants",
            selection_doc.get("maxVariantsDefault", 4),
        ))
    except (TypeError, ValueError):
        max_variants = int(selection_doc.get("maxVariantsDefault", 4))
    limit = int(selection_doc.get("maxVariantsLimit", 8))
    max_variants = max(1, min(max_variants, limit))
    variants = [dict(item) for item in pool[:max_variants]]
    info = {
        "selectionMode": "auto",
        "inferred": True,
        "requestedGroupSkill": None,
        "requestedSeriesSkill": None,
        "maxVariants": max_variants,
        "branch": branch,
        "playstyle": playstyle,
        "focus": focus,
        "poolSize": len(pool),
        "evaluatedPairs": [
            {
                "id": v["id"],
                "groupSkill": v["groupSkill"],
                "seriesSkill": v["seriesSkill"],
                "status": v["status"],
                "priority": v["priority"],
                "branch": branch,
            }
            for v in variants
        ],
        "invalidPoolEntries": skipped,
        "note": "自动模式按候选优先级取前 N 个合法 pair，共享受同一批防具/护石/孔位分别评分，综合分最高者为 rank 1；全部标记 inferred，导入前需在游戏内重抽核对。",
    }
    return variants, info


def build_artian_mod_spec(
    weapon_type: str | None,
    element: str | None,
    request: dict[str, Any],
    ideal: dict[str, Any] | None,
    mechanical_doc: dict[str, Any] | None = None,
    branch: str | None = None,
    focus: str | None = None,
) -> dict[str, Any]:
    """Build the exact ``weapon.artian`` object consumed by the loadout mod."""
    mech = mechanical_doc if isinstance(mechanical_doc, dict) else load_json("artian_mechanical_bases.json")
    defaults = mech.get("defaults") or {}
    artian_req = request.get("artian") if isinstance(request.get("artian"), dict) else {}
    ideal = ideal or {}
    branch = branch or (ideal.get("branch") if ideal.get("branch") in {"physical", "elemental"} else None)
    focus = resolve_artian_focus(focus or artian_req.get("focus") or ideal.get("focus"), element, branch)
    performance = artian_req.get("performance") or ideal.get("performance") or artian_performance_label(element, focus)

    production = artian_req.get("production")
    if not (isinstance(production, list) and len(production) == 3 and all(isinstance(x, str) and x for x in production)):
        production = list(ideal.get("productionSlotNames") or defaults.get("production") or [])
    if len(production) != 3:
        production = ["基础攻击力增强"] * 3

    restoration_variant: dict[str, Any]
    reinforcement = artian_req.get("reinforcement")
    if isinstance(reinforcement, list) and len(reinforcement) == 5 and all(isinstance(x, str) and x for x in reinforcement):
        errors = validate_restoration_slots(reinforcement, mech)
        if errors:
            raise ValueError("; ".join(errors))
        reinforcement = [x.strip() for x in reinforcement]
        restoration_variant = {
            "variantId": "user_explicit",
            "slots": reinforcement,
            "legal": True,
            "status": "user_specified",
            "source": "user_request",
            "sourceDetail": "request.artian.reinforcement",
            "family": artian_family_key(weapon_type, element, branch),
            "branch": branch or artian_branch(element),
            "focus": focus,
            "selectionMode": "explicit",
            "inferred": False,
        }
    elif isinstance(ideal.get("restorationSelection"), dict) and ideal["restorationSelection"].get("slots"):
        restoration_variant = dict(ideal["restorationSelection"])
        reinforcement = list(restoration_variant["slots"])
    else:
        restoration_variant = select_artian_restoration_variant(
            weapon_type, element, mech, branch=branch, focus=focus,
        )
        reinforcement = list(restoration_variant.get("slots") or [])
    if len(reinforcement) != 5:
        raise ValueError("ARTIAN_RESTORATION_INVALID: 复原词条候选解析后不是 5 条，拒绝生成不完整武器。")
    errors = validate_restoration_slots(reinforcement, mech)
    if errors:
        raise ValueError("; ".join(errors))

    group_skill = str(artian_req.get("groupSkill") or ideal.get("groupSkill") or defaults.get("groupSkill") or "霸主之魂").strip()
    series_skill = str(artian_req.get("seriesSkill") or ideal.get("seriesSkill") or defaults.get("seriesSkill") or "巨戟龙的默示录").strip()
    pair_errors = validate_artian_attached_pair(group_skill, series_skill)
    if pair_errors:
        raise ValueError("; ".join(pair_errors))
    attached_meta = dict(ideal.get("attachedSkillSelection") or {})
    attached_meta.update({
        "groupSkill": group_skill,
        "seriesSkill": series_skill,
        "groupSkillId": armor_bonus_name_maps()["groupSkills"].get(group_skill),
        "seriesSkillId": armor_bonus_name_maps()["seriesSkills"].get(series_skill),
    })
    if artian_req.get("groupSkill") or artian_req.get("seriesSkill"):
        attached_meta.setdefault("status", "user_specified")
        attached_meta.setdefault("source", "user_request")
        attached_meta.setdefault("sourceDetail", "request.artian")
    attached_meta.setdefault("status", "automatic_candidate")
    attached_meta.setdefault("source", "artian_attached_skills_candidate")
    attached_meta["legalInDatabase"] = True
    attached_meta["gameVerified"] = bool(artian_req.get("confirmedInstance", False))
    attached_meta["inferred"] = not bool(artian_req.get("confirmedInstance", False))

    return {
        "gogma": bool(artian_req.get("gogma", True)),
        "performance": str(performance),
        "production": production,
        "groupSkill": group_skill,
        "seriesSkill": series_skill,
        "reinforcement": reinforcement,
        "branch": branch,
        "focus": focus,
        "playstyle": ideal.get("playstyle") or attached_meta.get("playstyle"),
        "inferred": not bool(artian_req.get("confirmedInstance", False)),
        "variantId": str(ideal.get("variantId") or attached_meta.get("id") or "default"),
        "attachedSkillStatus": attached_meta.get("status"),
        "attachedSkillSource": attached_meta.get("source"),
        "attachedSkillSelection": attached_meta,
        "restorationSelection": {
            **{k: v for k, v in restoration_variant.items() if k != "evaluated"},
            "evaluatedCount": len(restoration_variant.get("evaluated") or []),
            "evaluated": restoration_variant.get("evaluated") or [],
        },
    }


def artian_search_bonus_map(spec: dict[str, Any]) -> dict[str, Any]:
    """Translate mod-format bonus names into numeric search scoring metadata."""
    production: dict[str, float] = {}
    restoration: dict[str, float] = {}
    for name in spec.get("production") or []:
        key = ARTIAN_PRODUCTION_KEYS.get(name)
        if key:
            production[key] = production.get(key, 0.0) + ARTIAN_PRODUCTION_APPROX_VALUES.get(name, 0.0)
    for name in spec.get("reinforcement") or []:
        key = ARTIAN_RESTORATION_KEYS.get(name)
        if key:
            restoration[key] = restoration.get(key, 0.0) + ARTIAN_BONUS_APPROX_VALUES.get(name, 0.0)
    performance = str(spec.get("performance") or "")
    # v0.5.4-test.6: mod v4.7 的 groupSkill / seriesSkill 是武器自带的两条
    # 套装发动技能，各提供 1 件套装计数。它们是模板目标值（inferred），
    # 但搜索与技能合计必须把它们算进去，否则会漏掉黑蚀/霸主等混搭套装。
    series = []
    for field in ("groupSkill", "seriesSkill"):
        name = spec.get(field)
        if isinstance(name, str) and name.strip():
            series.append({"name": name.strip(), "pieces": 1, "field": field})
    return {
        "productionBonuses": production,
        "restorationBonuses": restoration,
        "performanceTypes": [norm_name(part) for part in performance.split("·") if part.strip()],
        "weaponSetContribution": {
            "countingPolicy": "verified_template",
            "series": series,
            "note": "机械武器 groupSkill（组合技能）与 seriesSkill（系列技能）各按 1 件计入模板套装搜索；最终以游戏内实际发动为准。",
        },
        "verified": False,
        "source": "ideal_template",
    }


def build_mechanical_weapon(
    weapon_type: str | None,
    element: str | None,
    request: dict[str, Any],
    mechanical_doc: dict[str, Any] | None = None,
    ideal: dict[str, Any] | None = None,
    weapons: list[dict[str, Any]] | None = None,
    branch: str | None = None,
    focus: str | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Build a concrete mod-v4.7-compatible Gogmazios weapon from the snapshot."""
    mech = mechanical_doc if isinstance(mechanical_doc, dict) else load_json("artian_mechanical_bases.json")
    if weapon_type not in (mech.get("weaponTypeIds") or {}) or weapon_type not in (mech.get("bases") or {}):
        return None, f"ARTIAN_BASE_UNRESOLVED: 没有 {weapon_type or '未知类型'} 的巨戟机械基底映射。"
    base_name = (mech.get("bases") or {}).get(weapon_type)
    records = [
        w for w in (weapons if weapons is not None else load_json("weapons.json").get("weapons", []))
        if w.get("weaponTypeKey") == weapon_type and w.get("name") == base_name
    ]
    if not records:
        return None, f"ARTIAN_BASE_NOT_IN_DATABASE: 武器表找不到巨戟机械基底「{base_name}」。"

    branch = branch or ((ideal or {}).get("branch") if (ideal or {}).get("branch") in {"physical", "elemental"} else None)
    focus = resolve_artian_focus(
        focus or ((request.get("artian") or {}).get("focus") if isinstance(request.get("artian"), dict) else None) or (ideal or {}).get("focus"),
        element, branch,
    )
    target_affinity = ARTIAN_FOCUS_AFFINITY.get(focus, 0.0)
    record = next((w for w in records if float(w.get("affinity") or 0.0) == target_affinity), records[0])
    weapon = dict(record)
    weapon["weaponTypeKey"] = weapon_type
    weapon["weaponTypeId"] = int((mech.get("weaponTypeIds") or {})[weapon_type])
    weapon["isMechanicalDefault"] = True
    weapon["weaponClass"] = "gogmazios_artian"
    weapon["instanceMode"] = "ideal_template"
    weapon["verifiedInstance"] = False
    weapon["source"] = "ideal_template"
    if element in ELEMENT_CHINESE:
        weapon["element"] = [{
            "type": element,
            "value": 20 if element in ELEMENT_DAMAGE_TYPES else 12,
            "hidden": False,
            "source": "ideal_template",
        }]
    else:
        weapon["element"] = []
    spec = build_artian_mod_spec(weapon_type, element, request, ideal, mech, branch=branch, focus=focus)
    weapon["artianSpec"] = spec
    weapon["artian"] = artian_search_bonus_map(spec)
    variant_id = str(spec.get("variantId") or (ideal or {}).get("variantId") or "default")
    weapon["variantId"] = variant_id
    weapon["searchKey"] = variant_id
    weapon["attachedSkillSelection"] = spec.get("attachedSkillSelection") or {}
    weapon["restorationSelection"] = spec.get("restorationSelection") or {}
    return weapon, None


def mechanical_weapon_to_review_node(weapon: dict[str, Any]) -> dict[str, Any]:
    """Serialize a mechanical candidate as a review/final weapon node."""
    spec = weapon.get("artianSpec") or {}
    return {
        "id": weapon.get("id"),
        "name": weapon.get("name"),
        "weaponType": weapon.get("weaponType"),
        "weaponTypeKey": weapon.get("weaponTypeKey"),
        "weaponTypeId": weapon.get("weaponTypeId"),
        "rarity": weapon.get("rarity"),
        "attack": weapon.get("attack"),
        "affinity": weapon.get("affinity"),
        "slots": weapon.get("slots") or [],
        "decos": [],
        "source": "ideal_template",
        "verified": False,
        "weaponClass": "gogmazios_artian",
        "instanceMode": "ideal_template",
        "variantId": weapon.get("variantId"),
        "attachedSkillSelection": weapon.get("attachedSkillSelection") or {},
        "restorationSelection": weapon.get("restorationSelection") or {},
        "performanceTypes": [part.strip() for part in str(spec.get("performance") or "").split("·") if part.strip()],
        "artian": spec,
    }


def select_weapons(
    weapons: list[dict[str, Any]],
    weapon_type: str | None,
    element: str | None,
    stage: str,
    include_non_final: bool,
    max_weapons: int,
    warnings: list[str],
    constraints: dict[str, Any],
    weapon_filters: dict[str, Any] | None = None,
    artian_template: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    weapon_ids = {int(x) for x in constraints.get("weaponIds") or [] if str(x).isdigit()}
    name_contains = constraints.get("weaponNameContains")
    exact_name = constraints.get("weaponName")
    min_attack = constraints.get("minAttack")
    min_affinity = constraints.get("minAffinity")
    min_rarity = constraints.get("minRarity")
    max_rarity = constraints.get("maxRarity")

    filtered: list[dict[str, Any]] = []
    for weapon in weapons:
        if weapon_type and weapon.get("weaponTypeKey") != weapon_type:
            continue
        elements = weapon_elements(weapon)
        if element and element not in elements:
            continue
        if weapon_ids and int(weapon.get("id") or -1) not in weapon_ids:
            continue
        if exact_name and norm_name(weapon.get("name")) != norm_name(exact_name):
            continue
        if name_contains and norm_name(name_contains) not in norm_name(weapon.get("name")):
            continue
        if min_attack is not None and float(weapon.get("attack") or 0) < float(min_attack):
            continue
        if min_affinity is not None and float(weapon.get("affinity") or 0) < float(min_affinity):
            continue
        if min_rarity is not None and int(weapon.get("rarity") or 0) < int(min_rarity):
            continue
        if max_rarity is not None and int(weapon.get("rarity") or 0) > int(max_rarity):
            continue
        if artian_template and constraints.get("requireArtianTemplateMatch"):
            matched, artian_warnings, _ = artian_template_matches(weapon, artian_template, element)
            if not matched:
                continue
            warnings.extend(artian_warnings)
        filtered.append(weapon)

    if weapon_filters and filtered and not (weapon_ids or exact_name or name_contains):
        trait_matched = [
            weapon for weapon in filtered
            if all(
                weapon_trait_value(weapon, field) in (allowed if isinstance(allowed, list) else [allowed])
                for field, allowed in weapon_filters.items()
            )
        ]
        if trait_matched:
            filtered = trait_matched
        else:
            warnings.append(
                "WEAPON_TRAIT_FILTER_RELAXED: 策略要求的武器特征过滤后无结果，已保留全部匹配武器："
                + json.dumps(weapon_filters, ensure_ascii=False)
            )

    if stage in {"endgame", "final"} and not include_non_final:
        final = [w for w in filtered if w.get("isFinal") is True]
        if stage == "final" or len(final) >= 3:
            filtered = final
        else:
            warnings.append(
                f"ENDGAME_FILTER_RELAXED: isFinal=true 的武器只有 {len(final)} 把，"
                "已放宽为全部匹配武器；isFinal 是数据库派生标记，不等于官方唯一毕业武器。"
            )

    filtered.sort(key=lambda w: (-weapon_score(w), int(w.get("id") or 0)))
    if max_weapons and max_weapons > 0:
        filtered = filtered[:max_weapons]
    return filtered


def score_piece(
    piece: dict[str, Any],
    required: dict[str, int],
    preferred: dict[str, int],
    forbidden: set[str],
    skill_alias: dict[str, str],
) -> float:
    skills = armor_skill_map(piece, skill_alias)
    score = 0.0
    for name, level in skills.items():
        canonical = resolve_skill(name, skill_alias) or name
        if canonical in forbidden:
            return -10_000.0
        if canonical in required:
            score += level * 100
        if canonical in preferred:
            score += level * 20
        score += level * 0.1
    score += sum(int(x or 0) for x in piece.get("slots") or []) * 2
    score += float(piece.get("defenseMax") or 0) * 0.05
    return score


def build_part_candidates(
    armor: list[dict[str, Any]],
    required: dict[str, int],
    preferred: dict[str, int],
    forbidden: set[str],
    top_pieces: int,
    per_part_limit: int,
    skill_alias: dict[str, str],
) -> dict[str, list[dict[str, Any]]]:
    by_part: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for piece in armor:
        part = piece.get("part")
        if part not in PARTS:
            continue
        score = score_piece(piece, required, preferred, forbidden, skill_alias)
        if score < 0:
            continue
        by_part[part].append(piece)

    result: dict[str, list[dict[str, Any]]] = {}
    for part in PARTS:
        items = sorted(by_part.get(part, []), key=lambda p: score_piece(
            p, required, preferred, forbidden, skill_alias
        ), reverse=True)
        result[part] = items[: max(top_pieces, per_part_limit)]
    return result


def future_max_by_part(
    part_candidates: dict[str, list[dict[str, Any]]],
    remaining_parts: list[str],
    prune_required: dict[str, int],
    skill_alias: dict[str, str],
    include_all: bool = False,
) -> dict[str, int]:
    """剩余各部位单个部位能给某技能提供的最大等级。

    include_all=True 时返回剩余候选里出现的所有技能（用于一次预计算，
    供 capped/overflow 风险检查复用）；默认只返回 prune_required 中的技能。
    """
    max_gain: dict[str, int] = {name: 0 for name in prune_required}
    for part in remaining_parts:
        for piece in part_candidates.get(part, []):
            for canonical, level in armor_skill_map(piece, skill_alias).items():
                if include_all or canonical in max_gain:
                    if level > max_gain.get(canonical, 0):
                        max_gain[canonical] = level
    return max_gain


def effective_skill_gain(
    current: dict[str, int],
    piece: dict[str, Any],
    required: dict[str, int],
    preferred: dict[str, int],
    max_levels: dict[str, int],
    skill_alias: dict[str, str],
) -> float:
    """Piece value counting only skill levels that still fit under maxLevel."""
    gain = 0.0
    for name, level in armor_skill_map(piece, skill_alias).items():
        before = int(current.get(name, 0))
        cap = max_levels.get(name)
        after = before + level
        effective = min(after, cap) if cap is not None else after
        gained = max(0, effective - before)
        if gained <= 0:
            continue
        weight = 40.0 if name in required else 15.0 if name in preferred else 0.2
        gain += gained * weight
    return gain


def beam_search(
    charm: dict[str, Any] | None,
    part_candidates: dict[str, list[dict[str, Any]]],
    required: dict[str, int],
    preferred: dict[str, int],
    max_levels: dict[str, int],
    beam_width: int,
    prune_required: dict[str, int] | None = None,
    skill_alias: dict[str, str] | None = None,
    set_rules: list[dict[str, Any]] | None = None,
    set_bonus_weight: float = 1.0,
    initial_bonus_counts: dict[int, int] | None = None,
    skill_weights: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    prune_required = prune_required if prune_required is not None else required
    skill_alias = skill_alias or {}
    set_rules = set_rules or []
    set_bonus_weight = float(set_bonus_weight)
    skill_weights = skill_weights or {}

    def _weight(name: str) -> float:
        if name in required:
            return 40.0
        if name in skill_weights:
            return float(skill_weights[name])
        if name in preferred:
            return 15.0
        return 0.2

    charm_skills = charm_skill_map(charm, skill_alias)
    initial_bonuses = {int(k): int(v) for k, v in (initial_bonus_counts or {}).items()}
    initial_set_score = set_policy_score(initial_bonuses, set_rules, set_bonus_weight)
    initial = {
        "pieces": {part: None for part in PARTS},
        "skills": dict(charm_skills),
        "series": {},
        "bonusCounts": initial_bonuses,
        "defense": 0,
        "setScore": initial_set_score,
        "score": initial_set_score,
    }
    for name, level in charm_skills.items():
        initial["score"] += level * (_weight(name) if name in required or name in preferred or name in skill_weights else 0.1)

    # 预计算每个部位的候选技能/套装计数，避免在束搜索内层循环重复解析 JSON 字段。
    # 进一步缓存每件装备的固定技能分与套装增量表；内层只评估转移分数，
    # 不提前为落选的候选复制 skills/series/bonusCounts 字典。
    base_profiles: dict[str, list[tuple[Any, ...]]] = {}
    for part_name in PARTS:
        profiles = []
        for piece in part_candidates.get(part_name, []):
            series_key = piece.get("seriesId")
            if series_key is None:
                series_key = piece.get("seriesName")
            skill_meta = []
            for canonical, level in armor_skill_map(piece, skill_alias).items():
                weight = _weight(canonical)
                skill_meta.append((canonical, level, max_levels.get(canonical), weight))
            skill_meta_tuple = tuple(skill_meta)
            # capped_ok 通过后每件装备的 effective gain 恒等于 level，因此技能分与当前 state 无关。
            flat_piece_score = sum(level * weight for _name, level, _cap, weight in skill_meta_tuple)
            req_adds = (
                {name: level for name, level, _cap, _w in skill_meta_tuple if name in prune_required}
                if prune_required else {}
            )
            profiles.append((
                piece,
                skill_meta_tuple,
                tuple(piece_bonus_ids(piece)),
                series_key,
                int(piece.get("defenseMax") or 0),
                flat_piece_score,
                req_adds,
            ))
        base_profiles[part_name] = profiles

    # 剩余部位可提供的技能上限只与“部位 + 候选池”有关，与当前 state 无关；
    # 提前按阶段算一次（旧实现每个 state×piece 都遍历剩余候选，12 万级重复计算）。
    future_by_stage: list[dict[str, int]] = []
    for part_index in range(len(PARTS)):
        remaining = PARTS[part_index + 1:]
        future_by_stage.append(
            future_max_by_part(
                part_candidates, remaining, prune_required, skill_alias, include_all=True,
            )
        )

    # 套装计分按新增 bonus id 增量计算；按 bonus id 预生成 count -> delta 表。
    rules_by_bonus: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for rule in set_rules:
        rules_by_bonus[rule["skillId"]].append(rule)

    def _rule_score(rule: dict[str, Any], count: int) -> float:
        weight = float(rule["weight"])
        if count >= int(rule["pieces"]):
            return weight
        return weight * 0.12 * count

    delta_tables: dict[int, tuple[float, ...]] = {}
    for bonus_id in rules_by_bonus:
        table = []
        for before in range(12):
            delta = 0.0
            for rule in rules_by_bonus.get(bonus_id, ()):
                delta += _rule_score(rule, before + 1) - _rule_score(rule, before)
            table.append(delta * set_bonus_weight)
        delta_tables[bonus_id] = tuple(table)

    states = [initial]
    for part_index, part in enumerate(PARTS):
        future = future_by_stage[part_index]
        future_get = future.get
        stage_profiles = []
        for base_profile in base_profiles.get(part, []):
            (
                piece,
                skill_meta,
                bonus_ids,
                series_key,
                piece_defense,
                flat_piece_score,
                req_adds,
            ) = base_profile
            risk_specs = tuple(
                (canonical, level, cap, future_get(canonical, 0))
                for canonical, level, cap, _w in skill_meta
                if cap is not None
            )
            delta_specs = tuple(
                (bonus_id, delta_tables[bonus_id])
                for bonus_id in bonus_ids
                if bonus_id in delta_tables
            )
            stage_profiles.append((
                piece,
                skill_meta,
                bonus_ids,
                series_key,
                piece_defense,
                flat_piece_score,
                req_adds,
                risk_specs,
                delta_specs,
            ))

        # 每个 state 的“现有技能在剩余部位潜在溢出”基线只算一次，
        # 每个候选只按该装备实际改动的 2–4 个技能做增量修正。
        base_overflow_risks: list[int] = []
        for state in states:
            state_skills = state["skills"]
            risk = 0
            for skill_name, skill_level in state_skills.items():
                cap = max_levels.get(skill_name)
                if cap is not None:
                    overflow = skill_level + future_get(skill_name, 0) - cap
                    if overflow > 0:
                        risk += overflow
            base_overflow_risks.append(risk)

        candidates: list[tuple[float, int, int, float]] = []
        append_candidate = candidates.append
        for state_idx, state in enumerate(states):
            current_skills = state["skills"]
            skills_get = current_skills.get
            current_bonus = state.get("bonusCounts") or {}
            bonus_get = current_bonus.get
            state_score = state["score"]
            risk_base = base_overflow_risks[state_idx]
            for piece_idx, profile in enumerate(stage_profiles):
                (
                    _piece,
                    skill_meta,
                    _bonus_ids,
                    _series_key,
                    _piece_defense,
                    flat_piece_score,
                    req_adds,
                    risk_specs,
                    delta_specs,
                ) = profile

                capped_ok = True
                for canonical, level, cap, _weight in skill_meta:
                    if cap is not None and skills_get(canonical, 0) + level > cap:
                        capped_ok = False
                        break
                if not capped_ok:
                    continue

                if prune_required:
                    impossible = False
                    for req_name, target in prune_required.items():
                        add = req_adds.get(req_name, 0)
                        if skills_get(req_name, 0) + add + future_get(req_name, 0) < target:
                            impossible = True
                            break
                    if impossible:
                        continue

                overflow_risk = risk_base
                for canonical, level, cap, future_level in risk_specs:
                    before = skills_get(canonical, 0)
                    old_over = before + future_level - cap
                    new_over = old_over + level
                    if new_over > 0:
                        overflow_risk += new_over - (old_over if old_over > 0 else 0)

                set_delta = 0.0
                for bonus_id, delta_table in delta_specs:
                    before = bonus_get(bonus_id, 0)
                    if before < len(delta_table):
                        set_delta += delta_table[before]
                    else:
                        for rule in rules_by_bonus.get(bonus_id, ()):
                            set_delta += (
                                _rule_score(rule, before + 1) - _rule_score(rule, before)
                            ) * set_bonus_weight

                score = state_score + flat_piece_score + set_delta - overflow_risk * 1000
                append_candidate((score, state_idx, piece_idx, set_delta))

        # 先按轻量元组选出 top beam，再只为入选状态物化字典。
        top = heapq.nlargest(beam_width, candidates, key=lambda item: item[0])
        next_states: list[dict[str, Any]] = []
        for score, state_idx, piece_idx, set_delta in top:
            current = states[state_idx]
            (
                piece,
                skill_meta,
                bonus_ids,
                series_key,
                piece_defense,
                _flat_piece_score,
                _req_adds,
                _risk_specs,
                _delta_specs,
            ) = stage_profiles[piece_idx]
            current_skills = current["skills"]
            new_skills = dict(current_skills)
            for canonical, level, _cap, _weight in skill_meta:
                new_skills[canonical] = new_skills.get(canonical, 0) + level
            current_series = current["series"]
            if series_key is not None:
                new_series = dict(current_series)
                new_series[series_key] = new_series.get(series_key, 0) + 1
            else:
                new_series = current_series
            current_bonus = current.get("bonusCounts") or {}
            if bonus_ids:
                new_bonus_counts = dict(current_bonus)
                for bonus_id in bonus_ids:
                    new_bonus_counts[bonus_id] = new_bonus_counts.get(bonus_id, 0) + 1
            else:
                new_bonus_counts = current_bonus
            next_states.append({
                "pieces": {**current["pieces"], part: piece.get("id")},
                "skills": new_skills,
                "series": new_series,
                "bonusCounts": new_bonus_counts,
                "defense": current["defense"] + piece_defense,
                "setScore": current.get("setScore", 0.0) + set_delta,
                "score": score,
            })
        states = next_states

    final: list[dict[str, Any]] = []
    for state in states:
        if all(state["skills"].get(name, 0) >= target for name, target in prune_required.items()):
            final.append(state)
    return final


def charm_candidates(
    charms: list[dict[str, Any]],
    required: dict[str, int],
    preferred: dict[str, int],
    max_charms: int,
    skill_alias: dict[str, str] | None = None,
    forbidden: set[str] | None = None,
) -> list[dict[str, Any]]:
    if forbidden:
        charms = [
            c for c in charms
            if not any(name in forbidden for name in charm_skill_map(c, skill_alias))
        ]
    if not required and not preferred:
        return charms[:max_charms]
    scored = []
    for charm in charms:
        skills = charm_skill_map(charm, skill_alias)
        score = 0.0
        for name, level in skills.items():
            if name in required:
                score += level * 40
            if name in preferred:
                score += level * 15
            score += level * 0.1
        scored.append((score, charm))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [charm for _, charm in scored[:max_charms]]


def highest_production_charms(
    charms: list[dict[str, Any]],
    required: dict[str, int],
    preferred: dict[str, int],
    max_charms: int,
    skill_alias: dict[str, str] | None = None,
    forbidden: set[str] | None = None,
) -> list[dict[str, Any]]:
    """兜底路线：只选固定生产护石，并优先最高稀有度 R8 与高 charmLevel。"""
    fixed = [c for c in charms if not c.get("isRandom")]
    if not fixed:
        fixed = list(charms)
    if forbidden:
        fixed = [
            c for c in fixed
            if not any(name in forbidden for name in charm_skill_map(c, skill_alias))
        ]
    r8 = [c for c in fixed if int(c.get("rarity") or 0) >= 8]
    pool = r8 or fixed
    scored = []
    for charm in pool:
        skills = charm_skill_map(charm, skill_alias)
        score = 0.0
        for name, level in skills.items():
            if name in required:
                score += level * 40
            elif name in preferred:
                score += level * 15
            else:
                score += level * 0.2
        score += float(charm.get("charmLevel") or 0) * 0.05
        scored.append((score, int(charm.get("charmLevel") or 0), int(charm.get("id") or 0), charm))
    scored.sort(key=lambda x: (-x[0], -x[1], -x[2]))
    return [charm for *_, charm in scored[:max_charms]]


def load_playstyle_priorities() -> dict[str, Any]:
    path = DATA_DIR / "playstyle_jewel_priority.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"weapons": {}}


def flatten_jewel_priority(
    playstyle: dict[str, Any],
    weapon_type: str | None,
    branch: str | None,
    element: str | None = None,
) -> dict[str, float]:
    """Flatten the weapon-specific priority table into {skillName: weight}.

    core/output_tier1/output_tier2 > comfort > survival。元素武器会额外把
    当前元素对应的“X属性攻击强化”放到核心权重，避免拿到不匹配属性的珠子。
    """
    entry = ((playstyle.get("weapons") or {}).get(weapon_type or "") or {}).get(branch or "physical") or {}
    weights: dict[str, float] = {}
    for tier, base in (
        ("core", 60.0),
        ("output_tier1", 46.0),
        ("output_tier2", 31.0),
        ("comfort", 17.0),
        ("survival", 9.0),
    ):
        for index, name in enumerate(entry.get(tier) or []):
            if not isinstance(name, str) or not name:
                continue
            if name == "{elementSkill}":
                continue
            value = max(base - min(index, 12) * 0.9, base * 0.55)
            weights[name] = max(weights.get(name, 0.0), value)
    if branch == "elemental" and element in ELEMENT_CHINESE:
        element_skill = f"{ELEMENT_CHINESE[element]}属性攻击强化"
        weights[element_skill] = max(weights.get(element_skill, 0.0), 62.0)
    return weights


def compile_skill_weights(
    required: dict[str, int],
    preferred: dict[str, int],
    playstyle_weights: dict[str, float] | None = None,
) -> dict[str, float]:
    """Compile ordered preferred/playstyle priorities into beam/final scores."""
    weights: dict[str, float] = {}
    for name in required:
        weights[name] = 40.0
    for index, name in enumerate(preferred):
        if name in required:
            continue
        weight = max(15.0 - index * 0.35, 9.0)
        play_weight = float((playstyle_weights or {}).get(name) or 0.0)
        if play_weight >= 30.0:
            # Keep beam weights on a comparable scale to required=40 while
            # preserving the explicit ordering inside output_tier1.
            weight = max(weight, min(20.0, play_weight * 0.36))
        weights[name] = max(weights.get(name, 0.0), weight)
    for name, raw_weight in (playstyle_weights or {}).items():
        if name in weights:
            continue
        play_weight = float(raw_weight or 0.0)
        if play_weight >= 31.0:
            weights[name] = min(16.0, play_weight * 0.30)
    return weights


def apply_weapon_mandatory_skills(
    weapon_type: str | None,
    required: dict[str, int],
    preferred: dict[str, int],
    forbidden: set[str],
    policy: dict[str, Any],
    max_levels: dict[str, int],
    warnings: list[str] | None = None,
) -> None:
    """Apply per-weapon baseline skills that are required even when the user names other skills.

    Example: 太刀 baseline 纳刀术3. These are stored under
    `weaponTypes.<type>.mandatorySkills` and remain overridable only by an
    explicit `forbiddenSkills` entry (with a warning).
    """
    if not weapon_type or not isinstance(policy, dict):
        return
    wtype_policy = (policy.get("weaponTypes") or {}).get(weapon_type)
    if not isinstance(wtype_policy, dict):
        return
    for entry in wtype_policy.get("mandatorySkills") or []:
        if isinstance(entry, dict):
            name = entry.get("name") or entry.get("skill")
            level = entry.get("level")
        else:
            name = entry
            level = None
        if not isinstance(name, str) or not name:
            continue
        target = int(level) if isinstance(level, int) and level > 0 else int(max_levels.get(name) or 1)
        if name in forbidden:
            if warnings is not None:
                warnings.append(
                    f"MANDATORY_SKILL_EXCLUDED: {weapon_type} 通常必出 {name}，但请求显式排除了它；已按用户排除。"
                )
            continue
        before = int(required.get(name) or 0)
        if target > before:
            required[name] = target
            preferred.pop(name, None)
            if warnings is not None:
                warnings.append(
                    f"MANDATORY_SKILL_ADDED: {weapon_type} 基线必出 {name} Lv{target}，已加入硬需求。"
                )


def apply_skill_compatibility_rules(
    required: dict[str, int],
    preferred: dict[str, int],
    forbidden: set[str],
    policy: dict[str, Any],
    max_levels: dict[str, int],
    warnings: list[str] | None = None,
) -> None:
    """Apply declared skill conflicts and bound pairs to the active targets.

    Policy rules are data-driven (`skill_policies.json#skillRules`) so future
    corrections do not require hard-coding weapon branches in the search loop.
    Soft preferences are resolved automatically; explicit hard requirements are
    preserved and reported instead of silently contradicting the user.
    """
    rules = policy.get("skillRules") if isinstance(policy, dict) else None
    if not isinstance(rules, dict):
        return

    def add_warning(message: str) -> None:
        if warnings is not None and message not in warnings:
            warnings.append(message)

    for rule in rules.get("mutuallyExclusive") or []:
        if not isinstance(rule, dict):
            continue
        pair = [str(x) for x in (rule.get("skills") or []) if x]
        if len(pair) != 2:
            continue
        a, b = pair
        if a not in required and a not in preferred and b not in required and b not in preferred:
            continue
        if a in required and b in required:
            add_warning(
                f"SKILL_CONFLICT_EXPLICIT: {a} 与 {b} 互斥，但两者均被设为硬需求；"
                "请移除其中一个后重新生成。"
            )
            continue
        keep = str(rule.get("prefer") or b)
        if keep not in pair:
            keep = b
        drop = b if keep == a else a
        if drop in required:
            # 用户显式硬需求优先保留；若另一个仅来自软偏好则移除。
            if keep in preferred and keep not in required:
                preferred.pop(keep, None)
                forbidden.add(keep)
                add_warning(
                    f"SKILL_CONFLICT_RESOLVED: {a} 与 {b} 互斥，已保留硬需求 {drop}，"
                    f"移除非硬需求 {keep} 并禁止再用。"
                )
            continue
        dropped_preference = drop in preferred
        if dropped_preference:
            preferred.pop(drop, None)
        # 保留技能存在时，冲突技能无论是否出现在偏好中都要禁止后续装备/珠子再引入。
        if keep in required or keep in preferred or dropped_preference:
            forbidden.add(drop)
        if dropped_preference:
            add_warning(
                f"SKILL_CONFLICT_RESOLVED: {a} 与 {b} 互斥，已移除非首选偏好 {drop}，"
                f"保留 {keep} 并禁止再用 {drop}。"
            )

    for rule in rules.get("boundPairs") or []:
        if not isinstance(rule, dict):
            continue
        trigger = str(rule.get("skill") or "")
        partner = str(rule.get("partner") or "")
        if not trigger or not partner:
            continue
        if trigger not in required and trigger not in preferred:
            continue
        if partner in forbidden:
            add_warning(f"SKILL_SYNERGY_BLOCKED: {trigger} 通常绑定 {partner}，但 {partner} 已被排除。")
            continue
        if partner not in required and partner not in preferred:
            level = int(max_levels.get(partner) or 1)
            preferred[partner] = max(int(preferred.get(partner) or 0), level)
            add_warning(f"SKILL_SYNERGY_ADDED: {trigger} 通常绑定 {partner}，已自动加入偏好 {partner}。")


def r8_template_defs(rules: dict[str, Any], only_max_slots: bool = True) -> list[dict[str, Any]]:
    amulets = rules.get("amulets") or {}
    amulet = amulets.get("212") or amulets.get(212)
    if not isinstance(amulet, dict):
        amulet = next(
            (
                a for a in amulets.values()
                if isinstance(a, dict) and int(a.get("rarity") or 0) == 8
            ),
            {},
        )
    templates = amulet.get("templates") or []
    max_slot = max(
        (int(t.get("slotPoints") or 0) for t in templates if isinstance(t, dict)),
        default=13,
    )
    if only_max_slots:
        filtered = [t for t in templates if int(t.get("slotPoints") or 0) == max_slot]
    else:
        filtered = list(templates)
    seen = set()
    result = []
    for tpl in filtered:
        if not isinstance(tpl, dict):
            continue
        pts = tuple(int(x) for x in (tpl.get("skillPoints") or []))
        slot_points = int(tpl.get("slotPoints") or 0)
        key = (pts, slot_points)
        if not pts or key in seen:
            continue
        seen.add(key)
        result.append({
            "id": tpl.get("id"),
            "skillPoints": list(pts),
            "slotPoints": slot_points,
        })
    # 固定按技能池组合稳定排序，保证相同输入输出稳定
    result.sort(key=lambda t: (t["slotPoints"], t["skillPoints"]))
    return result


def _r8_skill_assignment(
    skill_items: list[tuple[str, int]],
    skill_points: list[int],
    skill_pools: dict[str, Any],
    skill_alias: dict[str, str] | None = None,
) -> list[tuple[int, str, int]] | None:
    slots = [i for i, p in enumerate(skill_points) if int(p) != 0]
    if len(skill_items) > len(slots):
        return None
    options: dict[int, dict[str, int]] = {}
    for i in slots:
        pool = skill_pools.get(str(skill_points[i])) or {}
        available: dict[str, int] = {}
        for raw in pool.get("skills") or []:
            if not isinstance(raw, dict):
                continue
            canonical = resolve_skill(raw.get("name"), skill_alias or {}) or raw.get("name")
            level = raw.get("level")
            if canonical and isinstance(level, int):
                available[canonical] = level
        options[i] = available
    used: set[int] = set()

    def backtrack(index: int, assigned: list[tuple[int, str, int]]) -> list[tuple[int, str, int]] | None:
        if index == len(skill_items):
            return list(assigned)
        name, level = skill_items[index]
        for slot_index in slots:
            if slot_index in used:
                continue
            if options.get(slot_index, {}).get(name) != level:
                continue
            used.add(slot_index)
            assigned.append((slot_index, name, level))
            found = backtrack(index + 1, assigned)
            if found:
                return found
            assigned.pop()
            used.remove(slot_index)
        return None

    return backtrack(0, [])


def match_r8_template(
    skill_items: list[tuple[str, int]],
    rules: dict[str, Any],
    skill_alias: dict[str, str] | None = None,
    slot_points: int | None = None,
) -> dict[str, Any] | None:
    """Return the R8 random-charm template matching these exact skills, or None."""
    templates = r8_template_defs(rules, only_max_slots=False)
    if slot_points is not None:
        templates = [t for t in templates if int(t["slotPoints"]) == int(slot_points)]
    # 优先匹配槽位更高的模板（同为合法时保持确定性）
    templates = sorted(templates, key=lambda t: (-int(t["slotPoints"]), t["skillPoints"]))
    for tpl in templates:
        pts = tpl["skillPoints"]
        if sum(1 for p in pts if p) < len(skill_items):
            continue
        if _r8_skill_assignment(skill_items, pts, rules.get("skillPools") or {}, skill_alias):
            return tpl
    return None


def generate_r8_random_charms(
    rules: dict[str, Any],
    charms: list[dict[str, Any]],
    required: dict[str, int],
    preferred: dict[str, int],
    max_charms: int,
    max_levels: dict[str, int],
    skill_alias: dict[str, str],
    playstyle_weights: dict[str, float] | None = None,
    element: str | None = None,
    branch: str | None = None,
    forbidden: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Generate R8 盛世护石鉴定候选（按官方技能池/孔模板枚举，inferred）。

    B 方案默认路线：优先最高稀有度 R8 鉴定护石，孔位固定用 R8 最高模板
    slotPoints=13（武器1 + 防具1 + 防具1），并严格按技能池与等级匹配。
    """
    templates = r8_template_defs(rules, only_max_slots=True)
    if not templates:
        return []
    base_charm = next((c for c in charms if int(c.get("id") or 0) == 212), None)
    if base_charm is None:
        base_charm = next(
            (c for c in charms if c.get("name") == "盛世护石" and c.get("isRandom")),
            {"id": 212, "name": "盛世护石", "rarity": 8, "charmLevel": 1, "isRandom": True},
        )
    weights: dict[str, float] = {}
    for name, level in (required or {}).items():
        weights[name] = max(weights.get(name, 0.0), 60.0 + min(int(level), 5) * 4.0)
    for name, level in (preferred or {}).items():
        weights[name] = max(weights.get(name, 0.0), 30.0 + min(int(level), 5) * 3.0)
    for name, weight in (playstyle_weights or {}).items():
        weights[name] = max(weights.get(name, 0.0), float(weight))
    if branch != "physical" and element in ELEMENT_CHINESE:
        element_skill = f"{ELEMENT_CHINESE[element]}属性攻击强化"
        weights[element_skill] = max(weights.get(element_skill, 0.0), 62.0)

    pool_options: dict[str, list[tuple[str, int, float]]] = {}
    for key, pool in (rules.get("skillPools") or {}).items():
        if not isinstance(pool, dict):
            continue
        options = []
        for raw in pool.get("skills") or []:
            if not isinstance(raw, dict):
                continue
            canonical = resolve_skill(raw.get("name"), skill_alias) or raw.get("name")
            level = raw.get("level")
            if not canonical or not isinstance(level, int):
                continue
            if forbidden and canonical in forbidden:
                continue
            cap = max_levels.get(canonical)
            if cap is not None and level > cap:
                continue
            score = float(weights.get(canonical, 0.5)) * (1.0 + min(level, 4) * 0.08)
            options.append((canonical, level, score))
        options.sort(key=lambda x: (-x[2], -x[1], x[0]))
        pool_options[str(key)] = options[:12]

    scored: list[tuple[float, tuple[tuple[str, int], ...], list[tuple[str, int]], dict[str, Any]]] = []
    seen: set[tuple[tuple[str, int], ...]] = set()
    for tpl in templates:
        pts = tpl["skillPoints"]
        slot_indexes = [i for i, p in enumerate(pts) if p != 0]
        option_lists = [pool_options.get(str(pts[i])) or [] for i in slot_indexes]
        if any(not opts for opts in option_lists):
            continue
        for combo in product(*option_lists):
            names = [c[0] for c in combo]
            if len(set(names)) != len(names):
                continue
            key = tuple(sorted((c[0], c[1]) for c in combo))
            if key in seen:
                continue
            seen.add(key)
            score = sum(c[2] for c in combo)
            scored.append((score, key, [(c[0], c[1]) for c in combo], tpl))
    scored.sort(key=lambda x: (-x[0], x[1]))
    if not scored:
        return []

    layout = (rules.get("slotLayouts") or {}).get(str(templates[0]["slotPoints"])) or [
        {"kind": "weapon", "level": 1},
        {"kind": "armor", "level": 1},
        {"kind": "armor", "level": 1},
    ]
    slots = [
        {
            "level": int(item.get("level") or 1),
            "slotType": item.get("kind") if item.get("kind") in ("weapon", "armor") else "armor",
        }
        for item in layout
        if isinstance(item, dict)
    ]
    slot_levels = [s["level"] for s in slots]
    slot_code = "".join(str(x) for x in slot_levels) + ("1" if len(slot_levels) == 3 else "")
    charm_type_id = int(base_charm.get("charmTypeId") or 192)

    result: list[dict[str, Any]] = []
    for score, _key, skills_ordered, tpl in scored[:max_charms]:
        skill_names = {name: level for name, level in skills_ordered}
        result.append({
            **{k: v for k, v in base_charm.items() if k not in ("skills", "slots")},
            "id": int(base_charm.get("id") or 212),
            "name": base_charm.get("name") or "盛世护石",
            "rarity": 8,
            "charmRank": 8,
            "charmTypeId": charm_type_id,
            "isRandom": True,
            "random": True,
            "custom": True,
            "source": "r8_random_inferred",
            "slotPolicy": "r8_random_generated_template",
            "slots": slots,
            "slotLevels": slot_levels,
            "slotCode": slot_code,
            "skills": [{"name": name, "level": level} for name, level in skills_ordered],
            "skillNames": skill_names,
            "r8Template": {
                "id": tpl.get("id"),
                "skillPoints": tpl.get("skillPoints"),
                "slotPoints": tpl.get("slotPoints"),
            },
            "inferred": True,
            "generationScore": round(float(score), 4),
        })
    return result


def fill_remaining_decorations(
    existing_assignments: list[dict[str, Any]],
    slot_layout: list[dict[str, Any]],
    decorations: list[dict[str, Any]],
    current_skills: dict[str, int],
    max_levels: dict[str, int],
    priority_weights: dict[str, float],
    skill_alias: dict[str, str] | None = None,
    required_unmet: dict[str, int] | None = None,
    forbidden: set[str] | None = None,
) -> list[dict[str, Any]]:
    """按武器打法优先级贪心填满所有剩余合法孔，不突破技能上限。

    只在空孔上追加珠子；不覆盖已用于硬缺口的枚举方案。权重顺序：
    required 未覆盖 > core > output_tier1 > output_tier2 > comfort > survival > 其余合法珠子。
    """
    skill_alias = skill_alias or {}
    required_unmet = required_unmet or {}
    occupied = {
        a.get("slot_index") for a in existing_assignments
        if isinstance(a.get("slot_index"), int)
    }
    free_indices = [i for i in range(len(slot_layout)) if i not in occupied]
    # 高等级孔先选，避免 3 孔被低价值 1 级珠占用
    free_indices.sort(key=lambda i: (-int(slot_layout[i].get("level") or 0), i))
    new_assignments: list[dict[str, Any]] = []

    def deco_skill_entries(deco: dict[str, Any]) -> list[tuple[str, int]]:
        entries = []
        for sk in deco.get("skills") or []:
            if not isinstance(sk, dict):
                continue
            name = resolve_skill(sk.get("name"), skill_alias) or sk.get("name")
            level = sk.get("level")
            if isinstance(name, str) and isinstance(level, int) and level > 0:
                entries.append((name, level))
        return entries

    for slot_index in free_indices:
        slot = slot_layout[slot_index]
        level = int(slot.get("level") or 0)
        slot_type = slot.get("slotType")
        if level <= 0:
            continue
        best = None
        for deco in decorations:
            deco_level = deco.get("slotLevel")
            if not isinstance(deco_level, int) or deco_level > level or deco_level <= 0:
                continue
            allowed = deco.get("allowedOn")
            if slot_type in ("weapon", "armor") and allowed in ("weapon", "armor") and allowed != slot_type:
                continue
            entries = deco_skill_entries(deco)
            if not entries:
                continue
            if forbidden and any(name in forbidden for name, _amount in entries):
                continue
            value = 0.0
            valid = True
            for name, amount in entries:
                before = int(current_skills.get(name, 0))
                cap = max_levels.get(name)
                after = before + amount
                if cap is not None and after > cap:
                    valid = False
                    break
                missing = int(required_unmet.get(name, 0))
                if missing > 0:
                    weight = 120.0 + min(missing, 3) * 15.0 + float(priority_weights.get(name, 0.0))
                elif name in priority_weights:
                    weight = float(priority_weights[name])
                else:
                    weight = 0.5
                # 若技能已接近上限，按可实际生效等级计分
                effective = amount if cap is None else min(amount, max(0, cap - before))
                value += effective * weight
            if not valid:
                continue
            # tie-break: 更贴合技能的珠子优先，随后按槽级与 id 稳定排序
            score_key = (round(value, 6), deco_level, -int(deco.get("id") or 0))
            if value > 0 and (best is None or score_key > best[0]):
                best = (score_key, deco, entries)
        if best is None:
            continue
        _score_key, deco, entries = best
        for name, amount in entries:
            current_skills[name] = min(
                int(current_skills.get(name, 0)) + amount,
                int(max_levels.get(name, current_skills.get(name, 0) + amount)),
            )
            if name in required_unmet:
                required_unmet[name] = max(0, int(required_unmet.get(name, 0)) - amount)
        new_assignments.append({
            "slot_index": slot_index,
            "slotRef": slot,
            "decoration": {
                "id": deco.get("id"),
                "name": deco.get("name"),
                "slug": deco.get("slug"),
                "slotLevel": deco.get("slotLevel"),
                "allowedOn": deco.get("allowedOn"),
                "skills": deco.get("skills") or [],
                "source": deco.get("source"),
                "databaseVerified": bool(deco.get("verified")),
            },
            "skill": entries[0][0],
            "level": entries[0][1],
            "score": round(float(best[0][0]), 4),
            "source": "playstyle_priority_fill",
        })
    return new_assignments


def build_armor_lookup(armor: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    return {int(piece["id"]): piece for piece in armor if piece.get("id") is not None}


def resolve_bonus_skill(
    bonus: dict[str, Any],
    rank: dict[str, Any],
    series_skill_by_id: dict[Any, dict[str, Any]],
) -> tuple[str | None, bool]:
    skill_id = bonus.get("skillId")
    entry = series_skill_by_id.get(skill_id) if skill_id is not None else None
    required_pieces = rank.get("setPiecesRequired") or rank.get("pieces")
    skill_level = rank.get("skillLevel") or rank.get("level")
    if entry:
        thresholds = entry.get("thresholds") or []
        exact = [
            t for t in thresholds
            if t.get("pieces") == required_pieces
            and (skill_level is None or t.get("level") == skill_level)
        ]
        if exact and exact[0].get("skill"):
            return exact[0]["skill"], False
        by_pieces = [t for t in thresholds if t.get("pieces") == required_pieces]
        if by_pieces and by_pieces[0].get("skill"):
            return by_pieces[0]["skill"], False
    return bonus.get("skillName"), True


def piece_bonus_ids(piece: dict[str, Any] | None) -> list[int]:
    """Series/group bonus ids a piece counts toward (own bonus + wildcard markers)."""
    if not piece:
        return []
    ids = []
    for marker in piece.get("bonusMarkers") or []:
        if isinstance(marker, dict) and isinstance(marker.get("skillId"), int):
            ids.append(marker["skillId"])
    return sorted(set(ids))


def build_bonus_registry(series_by_id: dict[Any, dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Merge series metadata by bonus skill id (alpha/beta/other sets share one id)."""
    registry: dict[int, dict[str, Any]] = {}
    for series in series_by_id.values():
        for key, kind in (("setBonus", "set"), ("groupBonus", "group")):
            bonus = series.get(key)
            if not isinstance(bonus, dict) or bonus.get("skillId") is None:
                continue
            gid = bonus["skillId"]
            entry = registry.setdefault(gid, {
                "skillId": gid,
                "kind": kind,
                "rawSkillName": bonus.get("skillName"),
                "ranks": bonus.get("ranks") or [],
                "seriesNames": [],
            })
            if series.get("name") and series["name"] not in entry["seriesNames"]:
                entry["seriesNames"].append(series["name"])
            if not entry.get("ranks") and bonus.get("ranks"):
                entry["ranks"] = bonus.get("ranks")
    return registry


def compile_set_policy(
    policy: dict[str, Any],
    weapon_type: str | None,
    branch: str | None,
    series_skills: dict[str, dict[str, Any]],
    warnings: list[str],
) -> list[dict[str, Any]]:
    """Compile heuristic set-bonus preferences into [{skillId,pieces,weight}] rules."""
    by_name: dict[str, dict[str, Any]] = {}
    for name, entry in series_skills.items():
        if isinstance(entry, dict) and entry.get("id") is not None:
            by_name[norm_name(name)] = entry
            for alt in entry.get("aliases") or []:
                by_name.setdefault(norm_name(alt), entry)

    ordered: dict[tuple[str, int], dict[str, Any]] = {}
    sources = [("generic", (policy.get("generic") or {}).get("setBonuses"))]
    wtype = (policy.get("weaponTypes") or {}).get(weapon_type) if weapon_type else None
    if isinstance(wtype, dict):
        sources.append((weapon_type, wtype.get("setBonuses")))
        if branch:
            sub = wtype.get(branch)
            if isinstance(sub, dict):
                sources.append((f"{weapon_type}.{branch}", sub.get("setBonuses")))
    for source, rules in sources:
        if not isinstance(rules, list):
            continue
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            name = rule.get("name")
            pieces = rule.get("pieces")
            weight = rule.get("weight")
            if not name or not isinstance(pieces, int) or not isinstance(weight, (int, float)):
                warnings.append(f"POLICY_SET_INVALID: {source}: {rule}")
                continue
            entry = by_name.get(norm_name(name))
            if not entry:
                warnings.append(f"POLICY_SET_UNRESOLVED: {name} (source={source})")
                continue
            ordered[(name, pieces)] = {
                "name": name,
                "skillId": entry.get("id"),
                "pieces": pieces,
                "weight": float(weight),
                "role": rule.get("role") or "optional",
                "reason": rule.get("reason"),
                "source": source,
            }
    return list(ordered.values())


def set_policy_score(
    counts: dict[int, int],
    set_rules: list[dict[str, Any]],
    set_bonus_weight: float = 1.0,
) -> float:
    total = 0.0
    for rule in set_rules:
        count = int(counts.get(rule["skillId"], 0))
        pieces = int(rule["pieces"])
        weight = float(rule["weight"])
        if count >= pieces:
            total += weight
        else:
            # Small progress signal so the beam keeps promising partial sets;
            # full weight is only awarded once the threshold is actually met.
            total += weight * 0.12 * count
    return total * float(set_bonus_weight)


def build_series_context(
    state: dict[str, Any],
    bonus_registry: dict[int, dict[str, Any]],
    series_skill_by_id: dict[Any, dict[str, Any]],
    armor_parts: list[dict[str, Any] | None] | None = None,
) -> tuple[dict[str, int], dict[str, Any], list[str]]:
    """Compute activated set/group skills from per-bonus piece counts.

    Counts are keyed by bonus skillId, so alpha + beta pieces of one monster
    combine, different monsters sharing a group bonus combine, and 巨戟龙
    armor's wildcard marker counts as one piece toward the listed series.
    """
    warnings: list[str] = []
    activated: dict[str, int] = {}
    set_rows: list[dict[str, Any]] = []
    group_rows: list[dict[str, Any]] = []
    counts = state.get("bonusCounts") or {}

    for gid, count in counts.items():
        meta = bonus_registry.get(gid)
        if not meta:
            warnings.append(f"SERIES_METADATA_MISSING: bonusSkillId={gid}")
            continue
        count = int(count)
        kind = meta.get("kind") or "set"
        bonus = {
            "skillId": gid,
            "skillName": meta.get("rawSkillName"),
            "ranks": meta.get("ranks") or [],
        }
        contributors = []
        for piece in armor_parts or []:
            if not piece:
                continue
            for marker in piece.get("bonusMarkers") or []:
                if isinstance(marker, dict) and marker.get("skillId") == gid:
                    contributors.append({
                        "part": piece.get("part"),
                        "pieceId": piece.get("id"),
                        "pieceName": piece.get("name"),
                        "seriesName": piece.get("seriesName"),
                        "rawMarkerName": marker.get("rawSkillName"),
                    })
        row = {
            "bonusSkillId": gid,
            "kind": kind,
            "rawSkillName": meta.get("rawSkillName"),
            "seriesNames": meta.get("seriesNames") or [],
            "currentPieces": count,
            "contributors": contributors,
            "thresholds": [],
            "activatedSkills": {},
        }
        active_thresholds: list[dict[str, Any]] = []
        for rank in bonus.get("ranks") or []:
            required_pieces = rank.get("setPiecesRequired") or rank.get("pieces")
            skill_level = rank.get("skillLevel") or rank.get("level")
            skill_name, fallback = resolve_bonus_skill(bonus, rank, series_skill_by_id)
            is_active = isinstance(required_pieces, int) and count >= required_pieces
            threshold = {
                "requiredPieces": required_pieces,
                "skillLevel": skill_level,
                "skillName": skill_name,
                "activated": is_active,
                "selected": False,
                "superseded": False,
                "nameFallback": fallback,
            }
            row["thresholds"].append(threshold)
            if is_active:
                active_thresholds.append(threshold)
                if fallback:
                    code = "GROUP_SKILL_NAME_FALLBACK" if kind == "group" else "SERIES_SKILL_NAME_FALLBACK"
                    warnings.append(
                        f"{code}: {meta.get('rawSkillName')} (skillId={gid}) 未在 skills.json 阈值中"
                        f"精确匹配，已回退到原始技能名 {skill_name}；导入前需核对。"
                    )
        max_required = max(
            (t.get("requiredPieces") for t in active_thresholds if isinstance(t.get("requiredPieces"), int)),
            default=None,
        )
        for threshold in active_thresholds:
            is_selected = threshold.get("requiredPieces") == max_required
            threshold["selected"] = is_selected
            threshold["superseded"] = not is_selected
            if is_selected and threshold.get("skillName"):
                skill_name = threshold["skillName"]
                level = int(threshold.get("skillLevel") or 1)
                row["activatedSkills"][skill_name] = level
                activated[skill_name] = activated.get(skill_name, 0) + level
        if kind == "group":
            group_rows.append(row)
        else:
            set_rows.append(row)

    validation = {
        "setBonuses": set_rows,
        "groupBonuses": group_rows,
        "activatedSkills": activated,
        "verified": True,
        "countingPolicy": (
            "按 bonusMarkers 的 skillId 计数：同怪 α/β 合并；同组组合技能合并；"
            "巨戟龙α/β 单件的额外系列标记计为对应系列 1 件；未触发时不计入技能。"
        ),
        "note": "套装/组合技能由本地 mhdatalab 阈值计算；实际发动以游戏内显示为准。",
    }
    return activated, validation, warnings


def build_skill_breakdown(
    weapon: dict[str, Any],
    armor_parts: list[dict[str, Any] | None],
    charm: dict[str, Any] | None,
    series_skills: dict[str, int],
    skill_alias: dict[str, str],
    max_levels: dict[str, int],
    armor_skills: dict[str, int] | None = None,
    charm_skills: dict[str, int] | None = None,
    weapon_skills: dict[str, int] | None = None,
) -> dict[str, Any]:
    if armor_skills is None:
        armor_skills = {}
        for piece in armor_parts:
            add_skill_map(armor_skills, armor_skill_map(piece, skill_alias))
    if charm_skills is None:
        charm_skills = charm_skill_map(charm, skill_alias)
    if weapon_skills is None:
        weapon_skills = weapon_skill_map(weapon, skill_alias)

    raw: dict[str, int] = {}
    for source in (armor_skills, charm_skills, weapon_skills, series_skills):
        add_skill_map(raw, source)

    capped: dict[str, int] = {}
    over_cap: list[dict[str, Any]] = []
    for name, level in raw.items():
        cap = max_levels.get(name)
        if cap is not None and level > cap:
            over_level = level - cap
            over_cap.append({
                "skill": name,
                "rawLevel": level,
                "maxLevel": cap,
                "overLevel": over_level,
                "penalty": round(over_level * OVERCAP_PENALTY_PER_LEVEL, 4),
            })
            capped[name] = cap
        else:
            capped[name] = level

    return {
        "armor": armor_skills,
        "charm": charm_skills,
        "weapon": weapon_skills,
        "series": series_skills,
        "raw": raw,
        "capped": capped,
        "overCap": over_cap,
    }


def build_slot_layout(
    weapon: dict[str, Any],
    armor_parts: list[dict[str, Any] | None],
    charm: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    layout: list[dict[str, Any]] = []
    for index, level in enumerate(weapon.get("slots") or []):
        if isinstance(level, int):
            layout.append({
                "source": "weapon",
                "part": None,
                "slotIndex": index,
                "level": level,
                "slotType": "weapon",
            })
    for part, piece in zip(PARTS, armor_parts):
        if not piece:
            continue
        for index, level in enumerate(piece.get("slots") or []):
            if isinstance(level, int):
                layout.append({
                    "source": "armor",
                    "part": part,
                    "slotIndex": index,
                    "level": level,
                    "slotType": "armor",
                })
    if charm and isinstance(charm.get("slots"), list):
        for index, raw in enumerate(charm.get("slots") or []):
            if isinstance(raw, dict):
                level = raw.get("level") if isinstance(raw.get("level"), int) else raw.get("slotLevel")
                stype = raw.get("slotType") or raw.get("type") or raw.get("allowedOn")
                if stype not in ("weapon", "armor"):
                    stype = None
            else:
                level = raw
                stype = None
            if isinstance(level, int):
                layout.append({
                    "source": "charm",
                    "part": None,
                    "slotIndex": index,
                    "level": level,
                    "slotType": stype,
                    "slotTypeInferred": stype is None,
                })
    return layout


def gap_map(skills: dict[str, int], targets: dict[str, int]) -> dict[str, int]:
    return {
        name: max(0, target - skills.get(name, 0))
        for name, target in targets.items()
        if target > skills.get(name, 0)
    }


def decoration_options_for_gap(
    gap_name: str,
    gap_level: int,
    decoration_by_skill: dict[str, list[dict[str, Any]]],
    limit: int = 20,
) -> list[dict[str, Any]]:
    beads = decoration_by_skill.get(norm_name(gap_name), [])
    result = []
    for bead in beads[:limit]:
        result.append({
            "id": bead.get("id"),
            "name": bead.get("name"),
            "slug": bead.get("slug"),
            "slotLevel": bead.get("slotLevel"),
            "skills": bead.get("skills") or [],
            "source": bead.get("source"),
            "databaseVerified": bool(bead.get("verified")),
        })
    return result


def build_bonus_name_lookup(
    series_by_id: dict[Any, dict[str, Any]],
    series_skill_by_id: dict[Any, dict[str, Any]],
) -> dict[str, int]:
    """一次性把机械武器 groupSkill/seriesSkill 名称映射到 bonus skillId。"""
    lookup: dict[str, int] = {}
    for entry in series_skill_by_id.values():
        if not isinstance(entry, dict) or entry.get("id") is None or not entry.get("name"):
            continue
        key = norm_name(entry.get("name"))
        if key not in lookup:
            lookup[key] = int(entry["id"])
    for series in series_by_id.values():
        for bonus in (series.get("setBonus"), series.get("groupBonus")):
            if not isinstance(bonus, dict) or bonus.get("skillId") is None or not bonus.get("skillName"):
                continue
            key = norm_name(bonus.get("skillName"))
            if key not in lookup:
                lookup[key] = int(bonus["skillId"])
    return lookup


def build_series_activation_cache(
    bonus_registry: dict[int, dict[str, Any]],
    series_skill_by_id: dict[Any, dict[str, Any]],
):
    """按 (bonusSkillId, count) 缓存套装技能结果，避免每个防具状态重算阈值行。"""
    cache: dict[tuple[int, int], tuple[tuple[tuple[str, int], ...], tuple[str, ...]]] = {}

    def evaluate(bonus_counts: dict[int, int]) -> tuple[dict[str, int], list[str]]:
        activated: dict[str, int] = {}
        warnings: list[str] = []
        for gid, raw_count in (bonus_counts or {}).items():
            count = int(raw_count)
            if not bonus_registry.get(gid):
                warnings.append(f"SERIES_METADATA_MISSING: bonusSkillId={gid}")
                continue
            key = (int(gid), count)
            cached = cache.get(key)
            if cached is None:
                skills, _validation, row_warnings = build_series_context(
                    {"bonusCounts": {gid: count}},
                    bonus_registry,
                    series_skill_by_id,
                    armor_parts=[],
                )
                cached = (tuple(skills.items()), tuple(row_warnings))
                cache[key] = cached
            for skill_name, level in cached[0]:
                activated[skill_name] = activated.get(skill_name, 0) + int(level)
            warnings.extend(cached[1])
        return activated, warnings

    return evaluate


def slot_level_total(
    weapon: dict[str, Any] | None,
    armor_parts: list[dict[str, Any] | None] | None,
    charm: dict[str, Any] | None,
) -> int:
    """只计算孔位等级总和，供排序用；完整 slotLayout 仅在选择后水合。"""
    total = 0
    for level in (weapon or {}).get("slots") or []:
        if isinstance(level, int):
            total += level
    for piece in armor_parts or []:
        if not piece:
            continue
        for level in piece.get("slots") or []:
            if isinstance(level, int):
                total += level
    if charm and isinstance(charm.get("slots"), list):
        for raw in charm.get("slots") or []:
            if isinstance(raw, dict):
                level = raw.get("level") if isinstance(raw.get("level"), int) else raw.get("slotLevel")
            else:
                level = raw
            if isinstance(level, int):
                total += level
    return total


def prepare_state(
    item: dict[str, Any],
    armor_lookup: dict[int, dict[str, Any]],
    series_by_id: dict[Any, dict[str, Any]],
    series_skill_by_id: dict[Any, dict[str, Any]],
    skill_alias: dict[str, str],
    weapon: dict[str, Any] | None = None,
    bonus_registry: dict[int, dict[str, Any]] | None = None,
    bonus_id_by_name: dict[str, int] | None = None,
    artian_contribs: list[dict[str, Any]] | None = None,
    series_activation_cache=None,
    build_validation: bool = True,
) -> dict[str, Any]:
    state = item["state"]
    armor_parts = item.get("armorParts")
    if armor_parts is None:
        armor_parts = []
        for part in PARTS:
            piece_id = state["pieces"].get(part)
            armor_parts.append(armor_lookup.get(piece_id) if piece_id is not None else None)
        item["armorParts"] = armor_parts

    armor_skills = item.get("armorSkills")
    if armor_skills is None:
        armor_skills = {}
        for piece in armor_parts:
            add_skill_map(armor_skills, armor_skill_map(piece, skill_alias))
        item["armorSkills"] = armor_skills

    charm_skills = item.get("charmSkills")
    if charm_skills is None:
        charm_skills = charm_skill_map(item.get("charm"), skill_alias)
        item["charmSkills"] = charm_skills

    # 从零按实际防具件 + 当前武器贡献重算，避免把束搜索的初始机械计数重复累加；
    # 也让同一 armor_pool 评估常规武器时不会误带机械武器的套装件数。
    base_bonus_counts = item.get("_baseBonusCounts")
    if base_bonus_counts is None:
        base_bonus_counts = {}
        for piece in armor_parts:
            if not piece:
                continue
            for bonus_id in piece_bonus_ids(piece):
                base_bonus_counts[bonus_id] = base_bonus_counts.get(bonus_id, 0) + 1
        item["_baseBonusCounts"] = base_bonus_counts
    bonus_counts = dict(base_bonus_counts)

    if artian_contribs is None:
        artian_contribs = artian_set_contributions(weapon or {}) if weapon else []
    artian_warnings: list[str] = []
    for contrib in artian_contribs:
        if contrib.get("countingPolicy") not in ("verified", "verified_template"):
            artian_warnings.append(
                f"ARTIAN_WEAPON_SET_CONTRIBUTION_UNVERIFIED: 机械武器发动技能/套装贡献“{contrib.get('name')}”未计入套装件数；本次只展示，不增加 bonusCounts。"
            )
            continue
        cname = contrib.get("name")
        entry_id = None
        if bonus_id_by_name is not None:
            entry_id = bonus_id_by_name.get(norm_name(cname))
        else:
            entry = next(
                (e for e in series_skill_by_id.values()
                 if isinstance(e, dict) and norm_name(e.get("name")) == norm_name(cname)),
                None,
            )
            if entry is not None:
                entry_id = entry.get("id")
            if entry_id is None:
                entry = next(
                    (
                        {"id": bonus.get("skillId"), "name": bonus.get("skillName")}
                        for series in series_by_id.values()
                        for bonus in (series.get("setBonus"), series.get("groupBonus"))
                        if isinstance(bonus, dict)
                        and norm_name(bonus.get("skillName")) == norm_name(cname)
                        and bonus.get("skillId") is not None
                    ),
                    None,
                )
                if entry is not None:
                    entry_id = entry.get("id")
        if entry_id is None:
            artian_warnings.append(f"ARTIAN_SET_SERIES_UNRESOLVED: 机械武器套装“{cname}”无法在本地套装表匹配，未计入件数。")
            continue
        bonus_counts[int(entry_id)] = bonus_counts.get(int(entry_id), 0) + int(contrib.get("pieces") or 1)

    if series_activation_cache is not None and not build_validation:
        series_skills, series_warnings = series_activation_cache(bonus_counts)
        series_validation: dict[str, Any] = {}
    else:
        series_state = dict(state)
        series_state["bonusCounts"] = bonus_counts
        series_skills, series_validation, series_warnings = build_series_context(
            series_state,
            bonus_registry if bonus_registry is not None else build_bonus_registry(series_by_id),
            series_skill_by_id,
            armor_parts,
        )
    item["armorParts"] = armor_parts
    item["armorSkills"] = armor_skills
    item["charmSkills"] = charm_skills
    item["armorDefense"] = item.get("armorDefense")
    if item["armorDefense"] is None:
        item["armorDefense"] = sum(int(p.get("defenseMax") or 0) for p in armor_parts if p)
    item["bonusCounts"] = bonus_counts
    item["seriesSkills"] = series_skills
    item["seriesValidation"] = series_validation
    item["seriesWarnings"] = series_warnings + artian_warnings
    item["artianContributions"] = artian_contribs
    return item


def overcap_penalty_from_entries(entries: list[dict[str, Any]] | None) -> float:
    """每个超出技能上限的原始等级扣固定分，且有效技能分只按上限等级计算。"""
    total = 0.0
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        raw = entry.get("rawLevel")
        cap = entry.get("maxLevel")
        if isinstance(raw, int) and isinstance(cap, int) and raw > cap:
            total += (raw - cap) * OVERCAP_PENALTY_PER_LEVEL
    return round(total, 4)


def build_activated_bonuses_summary(
    series_validation: dict[str, Any] | None,
    weapon: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """把已发动的系列/组合技能整理为人可读摘要（含贡献件与武器标记）。"""
    validation = series_validation if isinstance(series_validation, dict) else {}
    spec = (weapon or {}).get("artianSpec") or {}
    rows = list(validation.get("setBonuses") or []) + list(validation.get("groupBonuses") or [])
    summary: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        activated = row.get("activatedSkills") or {}
        if not activated:
            continue
        selected_threshold = next(
            (t for t in (row.get("thresholds") or []) if isinstance(t, dict) and t.get("selected")),
            None,
        ) or next(
            (t for t in (row.get("thresholds") or []) if isinstance(t, dict) and t.get("activated")),
            None,
        ) or {}
        activated_skill = selected_threshold.get("skillName") or next(iter(activated.keys()), None)
        activated_level = selected_threshold.get("skillLevel") or activated.get(activated_skill, 1)
        contributors = [
            c.get("pieceName")
            for c in (row.get("contributors") or [])
            if isinstance(c, dict) and c.get("pieceName")
        ]
        kind = row.get("kind") or "set"
        bonus_name = row.get("rawSkillName")
        if kind == "group" and spec.get("groupSkill") == bonus_name:
            contributors.append("机械武器(groupSkill)")
        if kind == "set" and spec.get("seriesSkill") == bonus_name:
            contributors.append("机械武器(seriesSkill)")
        summary.append({
            "bonusName": bonus_name,
            "kind": "group" if kind == "group" else "series",
            "currentPieces": row.get("currentPieces"),
            "requirePieces": selected_threshold.get("requiredPieces"),
            "activatedSkill": activated_skill,
            "activatedLevel": activated_level,
            "activatedSkills": dict(activated),
            "contributors": contributors,
        })
    summary.sort(key=lambda x: (0 if x.get("kind") == "group" else 1, str(x.get("bonusName") or "")))
    return summary


def build_weapon_context(
    weapon: dict[str, Any],
    element: str | None,
    required: dict[str, int],
    preferred: dict[str, int],
    max_levels: dict[str, int],
    skill_alias: dict[str, str],
) -> dict[str, Any]:
    """同一把武器跨全部防具状态不变的字段只算一次。"""
    return {
        "skillMap": weapon_skill_map(weapon, skill_alias),
        "weaponScore": weapon_score(weapon),
        "artian": artian_bonus_map(weapon),
        "artianScoreBreakdown": artian_score(weapon)[1],
        "artianSetContributions": artian_set_contributions(weapon),
        "preferredTargets": dynamic_preferred_targets(weapon, required, preferred, max_levels),
        "elementSkill": (
            element_skill_name(element, has_innate_value=has_innate_element(weapon, element))
            if element else None
        ),
    }


def evaluate_weapon_state(
    weapon: dict[str, Any],
    item: dict[str, Any],
    charm: dict[str, Any] | None,
    required: dict[str, int],
    preferred: dict[str, int],
    max_levels: dict[str, int],
    element: str | None,
    decoration_by_skill: dict[str, list[dict[str, Any]]],
    skill_alias: dict[str, str],
    skill_weights: dict[str, float] | None = None,
    set_rules: list[dict[str, Any]] | None = None,
    set_bonus_weight: float = 1.0,
    weapon_context: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    armor_parts = item["armorParts"]
    if any(piece is None for piece in armor_parts):
        return None

    ctx = weapon_context or {}
    breakdown = build_skill_breakdown(
        weapon, armor_parts, charm, item["seriesSkills"], skill_alias, max_levels,
        armor_skills=item.get("armorSkills"),
        charm_skills=item.get("charmSkills"),
        weapon_skills=ctx.get("skillMap"),
    )
    skills = breakdown["capped"]
    required_gaps = gap_map(skills, required)
    preferred_targets = ctx.get("preferredTargets")
    if preferred_targets is None:
        preferred_targets = dynamic_preferred_targets(weapon, required, preferred, max_levels)
    preferred_gaps = gap_map(skills, preferred_targets)
    defense = item.get("armorDefense")
    if defense is None:
        defense = sum(int(p.get("defenseMax") or 0) for p in armor_parts)
    actual_set_score = set_policy_score(
        item.get("bonusCounts") or {},
        set_rules or [],
        set_bonus_weight,
    )
    effective_weights = skill_weights or {name: 40.0 for name in required}
    weighted_skill_score = round(sum(
        level * float(effective_weights.get(name, 0.0))
        for name, level in skills.items()
    ), 4)
    over_cap_entries = breakdown.get("overCap") or []
    over_cap_penalty = overcap_penalty_from_entries(over_cap_entries)
    weapon_score_value = ctx["weaponScore"] if "weaponScore" in ctx else weapon_score(weapon)
    composite_score = round(
        actual_set_score + weighted_skill_score + weapon_score_value - over_cap_penalty,
        4,
    )

    return {
        "weapon": weapon,
        "state": item["state"],
        "charm": charm,
        "armorParts": armor_parts,
        "seriesValidation": item.get("seriesValidation") or {},
        "seriesWarnings": item["seriesWarnings"],
        "skillContributions": breakdown,
        "skills": skills,
        "requiredGaps": required_gaps,
        "preferredGaps": preferred_gaps,
        "preferredTargets": preferred_targets,
        "slotLayout": [],
        "availableSlots": [],
        "availableSlotTotal": slot_level_total(weapon, armor_parts, charm),
        "defenseMax": defense,
        "armorSearchScore": item.get("score", 0.0),
        "setScore": round(actual_set_score, 4),
        "skillScore": weighted_skill_score,
        "overCap": over_cap_entries,
        "overCapPenalty": over_cap_penalty,
        "weaponScore": weapon_score_value,
        "compositeScore": composite_score,
        "artian": ctx["artian"] if "artian" in ctx else artian_bonus_map(weapon),
        "artianScoreBreakdown": (
            ctx["artianScoreBreakdown"] if "artianScoreBreakdown" in ctx else artian_score(weapon)[1]
        ),
        "artianSetContributions": (
            ctx["artianSetContributions"] if "artianSetContributions" in ctx else artian_set_contributions(weapon)
        ),
        "artianVariantId": weapon.get("variantId"),
        "artianAttachedSkillSelection": weapon.get("attachedSkillSelection") or {},
        "bonusCounts": item.get("bonusCounts") or {},
        "elementSkill": (
            ctx["elementSkill"] if "elementSkill" in ctx
            else (
                element_skill_name(element, has_innate_value=has_innate_element(weapon, element))
                if element else None
            )
        ),
        "decorationOptions": [],
    }


def hydrate_compact_for_materialize(
    compact: dict[str, Any],
    decoration_by_skill: dict[str, list[dict[str, Any]]],
    bonus_registry: dict[int, dict[str, Any]],
    series_skill_by_id: dict[Any, dict[str, Any]],
    required: dict[str, int],
    preferred: dict[str, int],
    max_levels: dict[str, int],
) -> None:
    """只对最终入选候选补齐读取完整校验/孔位/珠子枚举信息。"""
    weapon = compact["weapon"]
    armor_parts = compact.get("armorParts") or []
    charm = compact.get("charm")
    if not compact.get("slotLayout"):
        slot_layout = build_slot_layout(weapon, armor_parts, charm)
        compact["slotLayout"] = slot_layout
        compact["availableSlots"] = [x["level"] for x in slot_layout]
        compact["availableSlotTotal"] = sum(compact["availableSlots"])
    if not compact.get("seriesValidation"):
        _skills, validation, _warnings = build_series_context(
            {"bonusCounts": compact.get("bonusCounts") or {}},
            bonus_registry,
            series_skill_by_id,
            armor_parts,
        )
        compact["seriesValidation"] = validation
    if not compact.get("preferredTargets"):
        compact["preferredTargets"] = dynamic_preferred_targets(weapon, required, preferred, max_levels)
    compact["decorationOptions"] = [
        {
            "skill": name,
            "requiredLevel": level,
            "beads": decoration_options_for_gap(name, level, decoration_by_skill),
        }
        for name, level in (compact.get("requiredGaps") or {}).items()
    ]


def compact_sort_key(c: dict[str, Any]) -> tuple[Any, ...]:
    return (
        0 if not c["requiredGaps"] else 1,
        0 if c["weapon"].get("isMechanicalDefault") else 1,
        sum(c["requiredGaps"].values()),
        sum(c["preferredGaps"].values()),
        -float(c.get("compositeScore", c["armorSearchScore"] + c["weaponScore"])),
        -float(c.get("setScore", 0.0)),
        -float(c.get("skillScore", 0.0)),
        -c["defenseMax"],
        -int(c.get("availableSlotTotal", sum(c.get("availableSlots") or []))),
    )


def materialize_candidate(
    compact: dict[str, Any],
    rank: int,
    required: dict[str, int],
    preferred: dict[str, int],
    max_levels: dict[str, int],
    decorations: list[dict[str, Any]],
    slot_options_cache: dict[int, list[dict[str, Any]]],
    enumerate_decorations: bool,
    max_decoration_plans: int,
    decoration_node_limit: int,
    series_by_id: dict[Any, dict[str, Any]],
    skill_alias: dict[str, str],
    element: str | None = None,
    playstyle_weights: dict[str, float] | None = None,
    skill_weights: dict[str, float] | None = None,
    forbidden: set[str] | None = None,
) -> dict[str, Any]:
    weapon = compact["weapon"]
    state = compact["state"]
    charm = compact["charm"]
    armor_parts = compact["armorParts"]
    skills = compact["skills"]
    required_gaps = compact["requiredGaps"]
    preferred_gaps = compact["preferredGaps"]
    slot_layout = compact["slotLayout"]
    available_slots = compact["availableSlots"]

    warnings: list[str] = list(compact.get("seriesWarnings") or [])
    decoration_plans: list[dict[str, Any]] = []
    decoration_warnings: list[dict[str, Any]] = []
    final_skills = dict(skills)
    decoration_remaining: dict[str, int] = {}

    slot_types = [x.get("slotType") for x in slot_layout]
    decoration_request = {
        "remaining_skill_points": required_gaps,
        "available_slots": available_slots,
        "slotTypes": slot_types,
        "slotLayout": slot_layout,
        "slotAware": True,
        "enumerated": False,
        "note": (
            "孔位为武器+防具+用户确认的护石孔；固定护石表无 slots 字段，不把护石孔计入。"
            "武器孔只接受 allowedOn=weapon 的珠子，防具孔只接受 allowedOn=armor 的珠子。"
        ),
    }

    decoration_request["fullSlotFill"] = True
    decoration_request["playstylePriorityApplied"] = bool(playstyle_weights)
    base_plan: dict[str, Any] | None = None
    forbidden_set = set(forbidden or ())

    def deco_blocked_by_forbidden(deco: dict[str, Any]) -> bool:
        if not forbidden_set:
            return False
        for sk in deco.get("skills") or []:
            if not isinstance(sk, dict):
                continue
            name = resolve_skill(sk.get("name"), skill_alias) or sk.get("name")
            if name in forbidden_set:
                return True
        return False

    if required_gaps and enumerate_decorations:
        options_by_slot = build_slot_options(
            available_slots, decorations, slot_options_cache, slot_types
        )
        if forbidden_set:
            options_by_slot = [
                [d for d in opts if not deco_blocked_by_forbidden(d)]
                for opts in options_by_slot
            ]
        deco_result = enumerate_plans(
            required_gaps,
            available_slots,
            decorations,
            max_nodes=decoration_node_limit,
            max_plans=max_decoration_plans,
            options_by_slot=options_by_slot,
            slot_types=slot_types,
        )
        decoration_warnings = deco_result.get("warnings", [])
        decoration_plans = deco_result.get("candidate_plans", [])
        decoration_request["enumerated"] = True
        decoration_request["candidatePlanCount"] = len(decoration_plans)
        decoration_request["enumerationNotes"] = deco_result.get("enumeration_notes", {})

        for plan in decoration_plans:
            for assignment in plan.get("assignments") or []:
                idx = assignment.get("slot_index")
                if isinstance(idx, int) and 0 <= idx < len(slot_layout):
                    assignment["slotRef"] = slot_layout[idx]

        if decoration_plans:
            base_plan = decoration_plans[0]
        else:
            wrong_type = []
            armor_deco_skills = {
                norm_name(s.get("name"))
                for d in decorations if d.get("allowedOn") == "armor"
                for s in (d.get("skills") or []) if isinstance(s, dict)
            }
            weapon_deco_skills = {
                norm_name(s.get("name"))
                for d in decorations if d.get("allowedOn") == "weapon"
                for s in (d.get("skills") or []) if isinstance(s, dict)
            }
            for gap_name in required_gaps:
                key = norm_name(gap_name)
                if key in weapon_deco_skills and key not in armor_deco_skills and not any(t == "weapon" for t in slot_types):
                    wrong_type.append(gap_name)
                if key in armor_deco_skills and key not in weapon_deco_skills and not any(t == "armor" for t in slot_types):
                    wrong_type.append(gap_name)
            if wrong_type:
                warnings.append(
                    "DECORATION_SLOT_TYPE_MISMATCH: 缺口技能 "
                    + "、".join(sorted(set(wrong_type)))
                    + " 只有武器孔或只有防具孔可用的珠子，但当前对应类型孔位不足或不存在；"
                    "不能用另一类槽位的珠子替代。"
                )
            warnings.append(
                "DECORATION_CANNOT_COVER: 当前孔位与珠子库没有覆盖全部硬缺口的方案；"
                "请核对孔位、已装珠子、技能名或数据库完整性。"
            )
    elif required_gaps:
        warnings.append(
            "DECORATIONS_NOT_FILLED: 已输出缺口、孔位和珠子来源，但未执行装箱枚举；"
            "可使用 enumerate_decorations.py 或开启 enumerateDecorations。"
        )
    else:
        base_plan = {
            "plan_id": "deco-plan-01",
            "rank": 1,
            "used_slots": 0,
            "skill_waste": 0,
            "irrelevant_skill_points": 0,
            "assignments": [],
            "decorations": [],
            "warnings": [],
        }
        decoration_plans = [base_plan]
        decoration_request["enumerated"] = True
        decoration_request["candidatePlanCount"] = 1

    fill_assignments: list[dict[str, Any]] = []
    unfilled_slots: list[dict[str, Any]] = []
    raw_skill_base = dict((compact.get("skillContributions") or {}).get("raw") or skills)

    def build_overcap_entries(assignments: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        raw_levels = dict(raw_skill_base)
        for assignment in assignments or []:
            for skill in (assignment.get("decoration") or {}).get("skills") or []:
                canonical = resolve_skill(skill.get("name"), skill_alias) or skill.get("name")
                level = skill.get("level")
                if canonical and isinstance(level, int):
                    raw_levels[canonical] = raw_levels.get(canonical, 0) + level
        entries: list[dict[str, Any]] = []
        for name, raw_level in raw_levels.items():
            cap = max_levels.get(name)
            if cap is not None and raw_level > cap:
                over_level = raw_level - cap
                entries.append({
                    "skill": name,
                    "rawLevel": raw_level,
                    "maxLevel": cap,
                    "overLevel": over_level,
                    "penalty": round(over_level * OVERCAP_PENALTY_PER_LEVEL, 4),
                })
        return entries

    final_overcap_entries = build_overcap_entries(None)
    final_overcap_penalty = overcap_penalty_from_entries(final_overcap_entries)
    final_skill_score = round(sum(
        level * float((skill_weights or {}).get(name, 0.0))
        for name, level in skills.items()
    ), 4)
    final_set_score = round(float(compact.get("setScore", 0.0)), 4)
    final_composite_score = round(
        final_set_score + final_skill_score + float(compact.get("weaponScore", 0.0))
        - final_overcap_penalty,
        4,
    )
    if base_plan is not None:
        final_skills = dict(skills)
        for assignment in base_plan.get("assignments") or []:
            for skill in (assignment.get("decoration") or {}).get("skills") or []:
                canonical = resolve_skill(skill.get("name"), skill_alias) or skill.get("name")
                level = skill.get("level")
                if canonical and isinstance(level, int):
                    final_skills[canonical] = final_skills.get(canonical, 0) + level
        for name in list(final_skills):
            cap = max_levels.get(name)
            if cap is not None:
                final_skills[name] = min(final_skills[name], cap)

        required_unmet = gap_map(final_skills, required)
        fill_assignments = fill_remaining_decorations(
            base_plan.get("assignments") or [],
            slot_layout,
            decorations,
            final_skills,
            max_levels,
            playstyle_weights or {},
            skill_alias,
            required_unmet,
            forbidden=forbidden_set,
        )
        if fill_assignments:
            base_plan.setdefault("assignments", []).extend(fill_assignments)
            base_plan["decorations"] = [
                a["decoration"] for a in base_plan["assignments"] if a.get("decoration")
            ]
            base_plan["fullSlotFilled"] = True

        final_skills = dict(skills)
        for assignment in base_plan.get("assignments") or []:
            for skill in (assignment.get("decoration") or {}).get("skills") or []:
                canonical = resolve_skill(skill.get("name"), skill_alias) or skill.get("name")
                level = skill.get("level")
                if canonical and isinstance(level, int):
                    final_skills[canonical] = final_skills.get(canonical, 0) + level
        for name in list(final_skills):
            cap = max_levels.get(name)
            if cap is not None:
                final_skills[name] = min(final_skills[name], cap)
        decoration_remaining = gap_map(final_skills, required)
        final_overcap_entries = build_overcap_entries(base_plan.get("assignments") or [])
        final_overcap_penalty = overcap_penalty_from_entries(final_overcap_entries)
        if final_overcap_entries:
            warnings.append(
                "SKILL_OVER_CAP_PENALTY: 技能点溢出 "
                + "、".join(
                    f"{entry['skill']} {entry['rawLevel']}/{entry['maxLevel']}（溢出{entry['overLevel']}级）"
                    for entry in final_overcap_entries
                )
                + f"，已按每级 {OVERCAP_PENALTY_PER_LEVEL:g} 分扣分（合计 {final_overcap_penalty:g}）；"
                "溢出等级不计入有效技能分。"
            )
        final_skill_score = round(sum(
            level * float((skill_weights or {}).get(name, 0.0))
            for name, level in final_skills.items()
        ), 4)
        final_set_score = round(float(compact.get("setScore", 0.0)), 4)
        final_composite_score = round(
            final_set_score + final_skill_score + float(compact.get("weaponScore", 0.0))
            - final_overcap_penalty,
            4,
        )

        occupied_final = {
            a.get("slot_index") for a in base_plan.get("assignments") or []
            if isinstance(a.get("slot_index"), int)
        }
        unfilled_slots = [
            slot_layout[i]
            for i in range(len(slot_layout))
            if i not in occupied_final and int(slot_layout[i].get("level") or 0) > 0
        ]
        base_plan["unfilledSlots"] = unfilled_slots
        base_plan["filledSlotCount"] = len(occupied_final)
        base_plan["availableSlotCount"] = len(slot_layout)
        decoration_request["candidatePlanCount"] = len(decoration_plans)
        decoration_request["filledSlotCount"] = len(occupied_final)
        decoration_request["unfilledSlots"] = unfilled_slots
        decoration_request["fullSlotCoverage"] = not unfilled_slots
        if fill_assignments:
            warnings.append(
                "DECORATIONS_REMAINING_FILLED: 硬性必带技能满足后，余孔已按当前武器打法优先级"
                "（核心输出→次级输出→舒适→生存）补珠，且未突破技能上限；珠子为模板候选，"
                "导入前请备份存档并在空槽预览。"
            )
        if unfilled_slots and not decoration_remaining:
            warnings.append(
                "DECORATION_EMPTY_SLOTS: 仍有 " + str(len(unfilled_slots))
                + " 个合法孔位没有可补且不超过上限的珠子（可能对应技能全满或无可用珠子）。"
            )
        if decoration_remaining and base_plan.get("assignments") is not None:
            warnings.append(
                "DECORATIONS_INFERRED: 珠子方案由技能缺口、孔位与本地珠子表枚举得到；"
                "属于模板候选，导入前请备份存档并在空槽预览。"
            )
        elif not decoration_remaining:
            warnings.append(
                "DECORATIONS_INFERRED: 珠子方案由技能缺口/余孔优先级与本地珠子表生成；"
                "属于模板候选，导入前请备份存档并在空槽预览。"
            )
    elif final_overcap_entries:
        warnings.append(
            "SKILL_OVER_CAP_PENALTY: 技能点溢出 "
            + "、".join(
                f"{entry['skill']} {entry['rawLevel']}/{entry['maxLevel']}（溢出{entry['overLevel']}级）"
                for entry in final_overcap_entries
            )
            + f"，已按每级 {OVERCAP_PENALTY_PER_LEVEL:g} 分扣分（合计 {final_overcap_penalty:g}）；"
            "溢出等级不计入有效技能分。"
        )

    if charm and charm.get("slots") is None:
        warnings.append(
            "CHARM_SLOTS_NOT_AVAILABLE: 固定生产护石表无 slots 字段；本次未把护石孔计入珠子装箱，"
            "导入后如需可手动补珠。"
        )
    if charm and (charm.get("isRandom") or charm.get("random")):
        warnings.append(
            "R8_RANDOM_CHARM_INFERRED: 当前护石为按 R8 鉴定护石技能池/孔模板生成的盛世护石候选"
            "（攻击/拔刀技/挑战者等组合及 3 个 1 级槽为理论合法组合，随机鉴定不可被本地证明）；"
            "导入前务必在游戏内核对护石实际技能与孔位。"
        )

    if element and not has_innate_element(weapon, element):
        warnings.append(
            f"STATUS_DELIVERY_NOT_INNATE: {element} 武器只证明可通过弹/瓶等方式施加异常，"
            "数据库没有内置异常积蓄值；不要把它当成自带异常属性攻击强化。"
        )

    series_counts = {}
    for sid, count in (state.get("series") or {}).items():
        series = series_by_id.get(sid)
        series_counts[series.get("name") if series else str(sid)] = count

    return {
        "rank": rank,
        "weapon": {
            "id": weapon.get("id"),
            "name": weapon.get("name"),
            "weaponType": weapon.get("weaponType"),
            "weaponTypeKey": weapon.get("weaponTypeKey"),
            "weaponTypeId": weapon.get("weaponTypeId"),
            "isMechanicalDefault": bool(weapon.get("isMechanicalDefault")),
            "weaponClass": weapon.get("weaponClass"),
            "instanceMode": weapon.get("instanceMode"),
            "variantId": weapon.get("variantId") or compact.get("artianVariantId"),
            "artianSpec": weapon.get("artianSpec"),
            "attachedSkillSelection": compact.get("artianAttachedSkillSelection") or weapon.get("attachedSkillSelection") or {},
            "restorationSelection": weapon.get("restorationSelection") or {},
            "rarity": weapon.get("rarity"),
            "attack": weapon.get("attack"),
            "affinity": weapon.get("affinity"),
            "element": weapon.get("element") or [],
            "elementEntries": weapon_element_entries(weapon),
            "statusSources": weapon.get("statusSources") or [],
            "phial": weapon.get("phial"),
            "shelling": weapon.get("shelling"),
            "kinsectLevel": weapon.get("kinsectLevel"),
            "melodyId": weapon.get("melodyId"),
            "echoWaveId": weapon.get("echoWaveId"),
            "echoBubbleId": weapon.get("echoBubbleId"),
            "slots": weapon.get("slots") or [],
            "skills": weapon.get("skills") or [],
            "artian": compact.get("artian"),
            "artianScoreBreakdown": compact.get("artianScoreBreakdown"),
            "artianSetContributions": compact.get("artianSetContributions"),
            "isFinal": weapon.get("isFinal"),
        },
        "armor": [
            {
                "part": piece.get("part"),
                "id": piece.get("id"),
                "name": piece.get("name"),
                "rarity": piece.get("rarity"),
                "slots": piece.get("slots") or [],
                "skills": piece.get("skills") or [],
                "bonusMarkers": piece.get("bonusMarkers") or [],
                "defenseMax": piece.get("defenseMax"),
                "seriesName": piece.get("seriesName"),
                "seriesId": piece.get("seriesId"),
            }
            for piece in armor_parts
        ],
        "charm": None if not charm else {
            "id": charm.get("id"),
            "name": charm.get("name"),
            "rarity": charm.get("rarity"),
            "skills": charm.get("skills") or [],
            "slots": charm.get("slots"),
            "slotLevels": charm.get("slotLevels"),
            "slotCode": charm.get("slotCode"),
            "slotPolicy": charm.get("slotPolicy"),
            "isRandom": charm.get("isRandom"),
            "random": charm.get("random"),
            "custom": charm.get("custom"),
            "charmRank": charm.get("charmRank"),
            "charmTypeId": charm.get("charmTypeId"),
            "r8Template": charm.get("r8Template"),
            "inferred": charm.get("inferred"),
        },
        "skillTotals": final_skills,
        "skillTotalsBeforeDecorations": skills,
        "skillContributions": compact["skillContributions"],
        "requiredSkillGaps": required_gaps,
        "preferredSkillGaps": preferred_gaps,
        "preferredTargets": compact.get("preferredTargets", preferred),
        "decorationRemainingAfterBestPlan": decoration_remaining,
        "availableSlots": available_slots,
        "slotLayout": slot_layout,
        "defenseMax": compact["defenseMax"],
        "seriesPieceCounts": series_counts,
        "bonusPieceCounts": {
            str(bonus_id): count for bonus_id, count in (compact.get("bonusCounts") or state.get("bonusCounts") or {}).items()
        },
        "seriesValidation": compact["seriesValidation"],
        "activatedBonuses": build_activated_bonuses_summary(compact.get("seriesValidation"), weapon),
        "decorationRequest": decoration_request,
        "decorationOptions": compact["decorationOptions"],
        "decorationPlans": decoration_plans,
        "decorationWarnings": decoration_warnings,
        "skillOverCap": final_overcap_entries,
        "overCap": final_overcap_entries,
        "overCapPenalty": final_overcap_penalty,
        "requiredMet": not required_gaps,
        "decorationCovered": not decoration_remaining and bool(decoration_plans) and (not required_gaps or bool(base_plan)),
        "fullSlotCoverage": bool(base_plan is not None and not unfilled_slots),
        "unfilledSlots": unfilled_slots,
        "armorSearchScore": compact["armorSearchScore"],
        "setScore": final_set_score,
        "skillScore": compact.get("skillScore", 0.0),
        "finalSkillScore": final_skill_score,
        "finalCompositeScore": final_composite_score,
        "weaponScore": compact["weaponScore"],
        "artianVariantId": compact.get("artianVariantId") or weapon.get("variantId"),
        "artianAttachedSkillSelection": compact.get("artianAttachedSkillSelection") or weapon.get("attachedSkillSelection") or {},
        "evidence": {
            "database": "mhdatalab",
            "databaseVerified": True,
            "gameVerified": False,
            "importReady": True,
            "idPolicy": "mhdatalab snapshot id + bundled weaponTypeId; 经 build_loadout_json.py 导出后可导入 mod；无需 REFramework dump",
        },
        "warnings": sorted(set(warnings)),
    }


def build_ideal_artian_weapon(
    candidate: dict[str, Any],
    ideal: dict[str, Any] | None,
    request: dict[str, Any],
) -> dict[str, Any] | None:
    """Build a concrete review weapon node for the default ideal template.

    Uses a real database base record (id/name/weaponTypeId/3×3 slots) plus the
    mod-v4.7 ``weapon.artian`` field.  The result is a template-configured
    weapon, not a recorded in-game random identification roll, but it is
    structurally importable and does not require a dump.
    """
    if not ideal or not request.get("artian", {}).get("generateIdealTemplate"):
        return None
    source_weapon = candidate.get("weapon") or {}
    weapon_type = source_weapon.get("weaponTypeKey") or resolve_weapon_type(
        request.get("weaponTypeKey") or request.get("weaponType"), {}
    )
    element = request.get("element")
    if isinstance(element, str):
        element = ELEMENT_ALIASES.get(norm_name(element), element.lower())
        if element not in ELEMENT_CHINESE:
            element = None
    mech, error = build_mechanical_weapon(weapon_type, element, request, ideal=ideal)
    if error:
        return None
    return mechanical_weapon_to_review_node(mech) if mech else None


def build_review_payload(candidate: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
    mechanical_doc = load_json("artian_mechanical_bases.json")
    source_weapon = candidate.get("weapon") or {}
    source_weapon_resolved = dict(source_weapon)
    if not source_weapon_resolved.get("weaponTypeKey"):
        resolved_key = resolve_weapon_type(source_weapon_resolved.get("weaponType"), {})
        if resolved_key:
            source_weapon_resolved["weaponTypeKey"] = resolved_key
    weapon_type_key = source_weapon_resolved.get("weaponTypeKey")

    ideal = request.get("_artianIdealTemplate")
    if ideal is None and request.get("artian", {}).get("generateIdealTemplate"):
        # Direct callers (tests/agents) may only pass the request; derive the
        # template here instead of requiring main()'s internal context key.
        element = request.get("element")
        if isinstance(element, str):
            element = ELEMENT_ALIASES.get(norm_name(element), element.lower())
            if element not in ELEMENT_CHINESE:
                element = None
        direct_plan = resolve_artian_branch_plan(weapon_type_key, element, request)
        direct_details = direct_plan.get("branchDetails") or [{"branch": None, "focus": None}]
        direct_branch = next(
            (bd for bd in direct_details if bd.get("branch") == direct_plan.get("policyBranch")),
            direct_details[0],
        )
        ideal = artian_ideal_template(
            weapon_type_key, element, load_json("artian_build_templates.json"),
            mechanical_doc=mechanical_doc,
            branch=direct_branch.get("branch"),
            focus=direct_branch.get("focus"),
            playstyle=direct_plan.get("playstyle"),
        )

    is_mechanical = bool(source_weapon_resolved.get("isMechanicalDefault") or source_weapon_resolved.get("artianSpec"))
    weapon_payload: dict[str, Any]
    if is_mechanical:
        weapon_payload = mechanical_weapon_to_review_node(source_weapon_resolved)
    else:
        ideal_weapon = build_ideal_artian_weapon(candidate, ideal, request) if ideal else None
        if ideal_weapon:
            weapon_payload = ideal_weapon
            is_mechanical = True
        else:
            weapon_payload = {
                "id": source_weapon_resolved.get("id"),
                "name": source_weapon_resolved.get("name"),
                "weaponType": source_weapon_resolved.get("weaponType"),
                "weaponTypeKey": weapon_type_key,
                "weaponTypeId": (mechanical_doc.get("weaponTypeIds") or {}).get(weapon_type_key),
                "rarity": source_weapon_resolved.get("rarity"),
                "slots": source_weapon_resolved.get("slots") or [],
                "decos": [],
                "source": "mhdatalab",
                "verified": False,
            }

    inferred_fields = [
        "decorationAssignments",
        "seriesActivation",
        "mhdatalabSnapshotIds",
        "skillGapCalculation",
    ]
    optional_unverified_fields: list[str] = []
    if is_mechanical:
        inferred_fields.extend([
            "idealArtianTemplateRolls",
            "idealArtianPerformanceType",
            "idealArtianGroupSkillPair",
            "artianAttachedSkillDynamicSelection",
            "artianRestorationDynamicSelection",
        ])
        optional_unverified_fields.extend([
            "artianRandomInstanceNotVerified",
            "artianSetContribution",
        ])
    if candidate.get("charm") and candidate["charm"].get("slots") is None:
        optional_unverified_fields.append("fixedCharmSlotLayout")
    if candidate.get("charm") and (candidate["charm"].get("isRandom") or candidate["charm"].get("random")):
        if "r8RandomCharmInferredTemplate" not in optional_unverified_fields:
            optional_unverified_fields.append("r8RandomCharmInferredTemplate")
        if "r8RandomCharm" not in inferred_fields:
            inferred_fields.append("r8RandomCharm")

    warnings = list(candidate.get("warnings", []))
    if is_mechanical:
        warnings.append(
            "ARTIAN_IDEAL_TEMPLATE_DEFAULT: 终盘未指定武器，已默认生成巨戟机械武器理想模板"
            "（真实数据库基底 name/id/weaponTypeId/3×3 孔位 + mod artian 字段）；"
            "词条为内置目标模板，不是实机随机鉴定记录，导入后可在游戏内核对面板。"
        )
        attached_selection = (weapon_payload.get("artian") or {}).get("attachedSkillSelection") or {}
        if attached_selection.get("inferred", True) or (weapon_payload.get("artian") or {}).get("inferred", True):
            warnings.append(
                "ARTIAN_ATTACHED_SKILL_INFERRED: 机械附加技能 pair（groupSkill=组合技能 / seriesSkill=系列技能）"
                f"为 {attached_selection.get('status', 'template_candidate')} 模板候选，inferred=true；"
                "导入前需在游戏内重抽/核对。"
            )
    warnings = list(dict.fromkeys(warnings))

    # test.14: 未指定副武器时补默认狩猎笛（物理=护锁刃笛·加拉哈德；属性=断崖金属风琴），
    # 若主武器就是默认笛则换备选笛；副武器珠子按合法武器珠模板补满。
    request_sub = request.get("subWeapon")
    if isinstance(request_sub, str) and request_sub.strip():
        request_sub = {"name": request_sub.strip()}
    first_deco_plan = next(
        (p for p in (candidate.get("decorationPlans") or []) if isinstance(p, dict) and p.get("rank") == 1),
        next((p for p in (candidate.get("decorationPlans") or []) if isinstance(p, dict)), None),
    )
    sub_review = {
        "meta": {"searchBranch": candidate.get("searchBranch"), "subWeaponPolicy": request.get("subWeaponPolicy")},
        "playstyle": request.get("playstyle") or (request.get("constraints") or {}).get("playstyle"),
        "ammoType": request.get("ammoType") or (request.get("constraints") or {}).get("ammoType"),
        "subWeaponPolicy": request.get("subWeaponPolicy") or (request.get("constraints") or {}).get("subWeaponPolicy"),
        "subWeaponPreference": request.get("subWeaponPreference") or (request.get("constraints") or {}).get("subWeaponPreference"),
        "subWeaponElement": request.get("subWeaponElement") or (request.get("constraints") or {}).get("subWeaponElement"),
        "weapon": weapon_payload,
        "decoration_assignments": [{
            "rank": 1,
            "assignments": list(first_deco_plan.get("assignments") or []),
        }] if first_deco_plan else [],
        "analysis": {"skillTotals": candidate.get("skillTotals") or {}},
    }
    if isinstance(request_sub, dict) and request_sub.get("name"):
        sub_review["subWeapon"] = request_sub
    sub_weapon = make_default_subweapon(sub_review, weapon_payload)
    explicit_sub = isinstance(sub_review.get("subWeapon"), dict) and not bool(sub_weapon and sub_weapon.get("auto"))
    if sub_weapon is not None and not explicit_sub:
        warnings.append(subweapon_warning(sub_weapon))
        if "defaultSubWeaponHorn" not in inferred_fields:
            inferred_fields.append("defaultSubWeaponHorn")

    return {
        "name": make_loadout_name(candidate, request),
        "meta": {
            "input_level": "L4_user_requested_database_template" if is_mechanical else "L4_database_candidate_template",
            "confidence": "database_template_with_inferred_rolls" if is_mechanical else "database_candidate_template",
            "ready_to_import": True,
            "user_confirmed_inference": True,
            "confirmation_note": (
                "Generated directly from the bundled snapshot / Gogma Artian ideal template; no REFramework dump required. "
                "Decorations, fixed-charm slots and Artian rolls are template candidates — back up your save and preview in an empty slot before importing."
                if is_english(request.get("_displayLanguage")) else
                "按用户请求由内置数据表/巨戟机械理想模板直接生成；无需 REFramework dump。"
                "珠子、固定护石孔位与机械词条属于模板候选，导入前请备份存档并在空槽预览。"
            ),
            "inferred_fields": inferred_fields,
            "missing_fields": [],
            "optional_unverified_fields": optional_unverified_fields,
            "warnings": warnings,
            "evaluatedBranches": request.get("_evaluatedBranches") or [],
            "searchBranch": candidate.get("searchBranch"),
            **({"subWeaponBranch": sub_weapon.get("branch")} if sub_weapon is not None else {}),
        },
        "weapon": weapon_payload,
        **({"subWeapon": sub_weapon} if sub_weapon is not None else {}),
        "armor": [
            {
                "part": piece.get("part"),
                "id": piece.get("id"),
                "name": piece.get("name"),
                "rarity": piece.get("rarity"),
                "upgrade": "max",
                "slots": piece.get("slots") or [],
                "decos": [],
                "source": "mhdatalab",
                "verified": False,
            }
            for piece in candidate.get("armor", [])
        ],
        "charm": {
            "id": candidate["charm"].get("id") if candidate.get("charm") else None,
            "name": candidate["charm"].get("name") if candidate.get("charm") else None,
            "rarity": candidate["charm"].get("rarity") if candidate.get("charm") else None,
            "slots": candidate["charm"].get("slots") if candidate.get("charm") else None,
            "slotLevels": candidate["charm"].get("slotLevels") if candidate.get("charm") else None,
            "slotCode": candidate["charm"].get("slotCode") if candidate.get("charm") else None,
            "isRandom": candidate["charm"].get("isRandom") if candidate.get("charm") else False,
            "random": candidate["charm"].get("random") if candidate.get("charm") else False,
            "custom": candidate["charm"].get("custom") if candidate.get("charm") else False,
            "charmRank": candidate["charm"].get("charmRank") if candidate.get("charm") else None,
            "charmTypeId": candidate["charm"].get("charmTypeId") if candidate.get("charm") else None,
            "r8Template": candidate["charm"].get("r8Template") if candidate.get("charm") else None,
            "skillNames": [
                s.get("name") for s in (candidate["charm"].get("skills") or []) if isinstance(s, dict)
            ] if candidate.get("charm") else [],
            "skills": candidate["charm"].get("skills") if candidate.get("charm") else [],
            "decos": [],
            "source": ("r8_random_inferred" if candidate.get("charm") and candidate["charm"].get("isRandom") else "mhdatalab"),
            "verified": bool(candidate.get("charm") and not candidate["charm"].get("isRandom")),
        },
        "candidate_plans": candidate.get("decorationPlans", []),
        "decoration_assignments": [
            {
                "planId": plan.get("plan_id"),
                "rank": plan.get("rank"),
                "assignments": [
                    {
                        "slotRef": assignment.get("slotRef"),
                        "decoration": assignment.get("decoration"),
                    }
                    for assignment in plan.get("assignments") or []
                ],
            }
            for plan in candidate.get("decorationPlans") or []
        ],
        "analysis": {
            "skillTotals": candidate.get("skillTotals"),
            "skillContributions": candidate.get("skillContributions"),
            "requiredSkillGaps": candidate.get("requiredSkillGaps"),
            "preferredSkillGaps": candidate.get("preferredSkillGaps"),
            "preferredTargets": candidate.get("preferredTargets"),
            "seriesValidation": candidate.get("seriesValidation"),
            "activatedBonuses": candidate.get("activatedBonuses") or [],
            "overCap": candidate.get("overCap") or candidate.get("skillOverCap") or [],
            "overCapPenalty": candidate.get("overCapPenalty", 0.0),
            "slotLayout": candidate.get("slotLayout"),
            "availableSlots": candidate.get("availableSlots"),
            "defenseMax": candidate.get("defenseMax"),
            "decorationCovered": candidate.get("decorationCovered"),
            "fullSlotCoverage": candidate.get("fullSlotCoverage"),
            "unfilledSlots": candidate.get("unfilledSlots"),
            "artianVariantId": candidate.get("artianVariantId"),
            "artianAttachedSkillSelection": candidate.get("artianAttachedSkillSelection"),
            "setScore": candidate.get("setScore"),
            "finalSkillScore": candidate.get("finalSkillScore"),
            "finalCompositeScore": candidate.get("finalCompositeScore"),
        },
        "searchContext": {
            "format": "mhwilds-loadout-search-test",
            "version": SKILL_VERSION,
            "query": request.get("query"),
            "filters": request.get("filters"),
            "evaluatedBranches": request.get("_evaluatedBranches") or [],
            "defaultMechanical": is_mechanical,
        },
    }


ARTIAN_BONUS_ALIASES = {
    "属性增强": "elementBoost",
    "属性强化": "elementBoost",
    "属性强化ex": "elementBoostEx",
    "基础攻击力增强": "attackBoost",
    "攻击力增强": "attackBoost",
    "基础攻击力强化ex": "attackBoostEx",
    "攻击力强化ex": "attackBoostEx",
    "会心率增强": "affinityBoost",
    "会心率强化ex": "affinityBoostEx",
    "锋利度/装填强化ex": "sharpnessOrReloadBoostEx",
    "锋利度强化ex": "sharpnessOrReloadBoostEx",
    "装填强化ex": "sharpnessOrReloadBoostEx",
}

ARTIAN_PERFORMANCE_ALIASES = {
    "火属性类型": "fire",
    "水属性类型": "water",
    "冰属性类型": "ice",
    "雷属性类型": "thunder",
    "龙属性类型": "dragon",
    "属性激化类型": "elementActivation",
    "属性激化": "elementActivation",
}

ARTIAN_BRANCH_ALIASES = {
    "物理": "physical",
    "属性": "elemental",
    "异常": "status",
}


def normalize_artian_bonus_key(value: Any) -> str | None:
    if value is None:
        return None
    key = norm_name(value).lower()
    key = key.replace("ex", "ex")
    return ARTIAN_BONUS_ALIASES.get(key)


def normalize_artian_performance(value: Any) -> str | None:
    if value is None:
        return None
    key = norm_name(value)
    if key in ARTIAN_PERFORMANCE_ALIASES:
        return ARTIAN_PERFORMANCE_ALIASES[key]
    if key in {"fire", "water", "ice", "thunder", "dragon", "elementactivation"}:
        return key.replace("elementactivation", "elementActivation")
    return None


def normalize_artian_branch(value: Any) -> str | None:
    if value is None:
        return None
    key = norm_name(value).lower()
    return ARTIAN_BRANCH_ALIASES.get(key, key if key in {"physical", "elemental", "status"} else None)


def artian_claim_to_template_patch(
    claim: dict[str, Any],
    weapon_types: dict[str, Any],
    series_skills: dict[str, dict[str, Any]],
    warnings: list[str],
    series_by_id: dict[Any, dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Convert one structured web claim into a reviewable Artian template patch.

    The output is never applied automatically. It only records suggested values,
    source URLs, evidence level and unresolved fields.
    """
    weapon_type = resolve_weapon_type(
        claim.get("weaponType") or claim.get("weaponTypeKey") or claim.get("weapon"),
        weapon_types,
    )
    branch = normalize_artian_branch(claim.get("branch") or claim.get("buildBranch"))
    if not weapon_type:
        warnings.append(f"ARTIAN_WEB_CLAIM_WEAPON_TYPE_UNRESOLVED: {claim.get('weaponType') or claim.get('weaponTypeKey')}")
        return None
    if not branch:
        warnings.append(f"ARTIAN_WEB_CLAIM_BRANCH_UNRESOLVED: {claim.get('branch')}")
        return None

    patch: dict[str, Any] = {
        "weaponType": weapon_type,
        "branch": branch,
        "sourceUrl": claim.get("sourceUrl"),
        "sourceTitle": claim.get("sourceTitle"),
        "evidenceLevel": "web_suggested_local_unverified",
        "claim": claim.get("claim") or claim.get("text"),
        "productionBonusTargets": {},
        "restorationBonusTargets": {},
        "performanceTypes": [],
        "setContributions": [],
        "unresolved": [],
    }

    for raw_key, raw_value in (claim.get("productionBonuses") or {}).items():
        key = normalize_artian_bonus_key(raw_key)
        if not key:
            patch["unresolved"].append(f"production:{raw_key}")
            warnings.append(f"ARTIAN_WEB_CLAIM_BONUS_UNRESOLVED: {raw_key}")
            continue
        try:
            minimum = float(raw_value)
        except (TypeError, ValueError):
            patch["unresolved"].append(f"production:{raw_key}={raw_value}")
            warnings.append(f"ARTIAN_WEB_CLAIM_VALUE_INVALID: {raw_key}={raw_value}")
            continue
        patch["productionBonusTargets"][key] = {
            "preferredMin": minimum,
            "required": bool(claim.get("required", False)),
            "reason": claim.get("claim") or claim.get("text"),
            "sourceUrl": claim.get("sourceUrl"),
        }

    for raw_key, raw_value in (claim.get("restorationBonuses") or {}).items():
        key = normalize_artian_bonus_key(raw_key)
        if not key:
            patch["unresolved"].append(f"restoration:{raw_key}")
            warnings.append(f"ARTIAN_WEB_CLAIM_BONUS_UNRESOLVED: {raw_key}")
            continue
        try:
            minimum = float(raw_value)
        except (TypeError, ValueError):
            patch["unresolved"].append(f"restoration:{raw_key}={raw_value}")
            warnings.append(f"ARTIAN_WEB_CLAIM_VALUE_INVALID: {raw_key}={raw_value}")
            continue
        patch["restorationBonusTargets"][key] = {
            "preferredMin": minimum,
            "required": bool(claim.get("required", False)),
            "reason": claim.get("claim") or claim.get("text"),
            "sourceUrl": claim.get("sourceUrl"),
        }

    for raw_type in claim.get("performanceTypes") or []:
        performance = normalize_artian_performance(raw_type)
        if performance:
            patch["performanceTypes"].append(performance)
        else:
            patch["unresolved"].append(f"performance:{raw_type}")
            warnings.append(f"ARTIAN_WEB_CLAIM_PERFORMANCE_UNRESOLVED: {raw_type}")

    for raw_set in claim.get("setContributions") or []:
        if not isinstance(raw_set, dict):
            continue
        name = raw_set.get("name") or raw_set.get("skillName")
        canonical = next(
            (entry for entry in series_skills.values()
             if isinstance(entry, dict) and norm_name(entry.get("name")) == norm_name(name)),
            None,
        )
        if canonical is None:
            # skills.json 的 series 映射可能以套装名为键、值只含 id/thresholds；
            # armor.json 的 setBonus/groupBonus 才包含 skillName。
            canonical = next(
                (
                    {"id": bonus.get("skillId"), "name": bonus.get("skillName")}
                    for series in (series_by_id or {}).values()
                    if isinstance(series, dict)
                    for bonus in (series.get("setBonus"), series.get("groupBonus"))
                    if isinstance(bonus, dict)
                    and norm_name(bonus.get("skillName")) == norm_name(name)
                ),
                None,
            )
        item = {
            "name": name,
            "canonicalName": canonical.get("name") if canonical else None,
            "skillId": canonical.get("id") if canonical else None,
            "pieces": raw_set.get("pieces"),
            "countingPolicy": raw_set.get("countingPolicy") or "unverified",
            "sourceUrl": claim.get("sourceUrl"),
        }
        if not canonical:
            patch["unresolved"].append(f"set:{name}")
            warnings.append(f"ARTIAN_WEB_CLAIM_SET_UNRESOLVED: {name}")
        warnings.append(
            f"ARTIAN_WEB_CLAIM_SET_NEEDS_GAME_CHECK: 网页提到机械武器套装“{name}”，"
            "但网页不能替代截图/dump/实机验证；模板只记录建议，未确认前不自动计入套装件数。"
        )
        patch["setContributions"].append(item)

    return patch


def merge_artian_template_patches(
    template: dict[str, Any],
    patches: list[dict[str, Any]],
) -> dict[str, Any]:
    """Merge reviewable web patches into a draft template copy.

    Numeric targets use the maximum suggested minimum. A required=true claim
    can upgrade a soft target to hard, but never downgrades an existing hard
    target. This function does not write the source template file.
    """
    merged = json.loads(json.dumps(template, ensure_ascii=False))
    merged["version"] = f"{merged.get('version', '0.0.0')}+web-research-draft"
    merged["status"] = "web_suggested_local_unverified"
    merged.setdefault("researchPatches", [])

    for patch in patches:
        wt = patch.get("weaponType")
        branch = patch.get("branch")
        wtype = merged.setdefault("weaponTypes", {}).setdefault(wt, {})
        branch_doc = wtype.setdefault(branch, {})
        for group, target_group in (
            ("productionBonusTargets", "productionBonusTargets"),
            ("restorationBonusTargets", "restorationBonusTargets"),
        ):
            bucket = branch_doc.setdefault(target_group, {})
            for key, value in (patch.get(group) or {}).items():
                current = bucket.get(key) or {}
                current_min = current.get("preferredMin")
                new_min = value.get("preferredMin")
                if isinstance(new_min, (int, float)):
                    current["preferredMin"] = max(
                        float(current_min or 0), float(new_min)
                    )
                current["required"] = bool(current.get("required")) or bool(value.get("required"))
                current.setdefault("sources", [])
                if value.get("sourceUrl") and value["sourceUrl"] not in current["sources"]:
                    current["sources"].append(value["sourceUrl"])
                current["reason"] = value.get("reason") or current.get("reason")
                bucket[key] = current
        if patch.get("performanceTypes"):
            existing = branch_doc.setdefault("performanceTypes", [])
            for item in patch["performanceTypes"]:
                if item not in existing:
                    existing.append(item)
        if patch.get("setContributions"):
            branch_doc.setdefault("webSetContributions", []).extend(patch["setContributions"])
        merged["researchPatches"].append(patch)
    return merged


def validate_research(
    research: dict[str, Any],
    skill_alias: dict[str, str],
    weapons: list[dict[str, Any]],
    weapon_types: dict[str, Any],
    series_skills: dict[str, dict[str, Any]],
    warnings: list[str],
    series_by_id: dict[Any, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    claims = []
    artian_patches = []
    weapon_by_norm = {norm_name(w.get("name")): w for w in weapons}
    for claim in research.get("webClaims") or []:
        if not isinstance(claim, dict):
            continue
        skill_name = resolve_skill(claim.get("skill"), skill_alias)
        weapon_name = claim.get("weapon")
        weapon_match = weapon_by_norm.get(norm_name(weapon_name)) if weapon_name else None
        item = {
            "sourceUrl": claim.get("sourceUrl"),
            "claim": claim.get("claim") or claim.get("text"),
            "skillInput": claim.get("skill"),
            "skillCanonical": skill_name,
            "skillMatched": skill_name is not None,
            "weaponInput": weapon_name,
            "weaponCanonical": weapon_match.get("name") if weapon_match else None,
            "weaponMatched": weapon_match is not None,
            "evidenceLevel": "web_suggested_local_unverified",
        }
        if claim.get("skill") and not skill_name:
            warnings.append(f"WEB_CLAIM_SKILL_UNRESOLVED: {claim.get('skill')}")
        if weapon_name and not weapon_match:
            warnings.append(f"WEB_CLAIM_WEAPON_UNRESOLVED: {weapon_name}")
        claims.append(item)

        artian_claim = claim.get("artian") if isinstance(claim.get("artian"), dict) else claim
        if artian_claim.get("productionBonuses") or artian_claim.get("restorationBonuses") or artian_claim.get("performanceTypes") or artian_claim.get("setContributions"):
            patch = artian_claim_to_template_patch(
                artian_claim, weapon_types, series_skills, warnings, series_by_id,
            )
            if patch:
                artian_patches.append(patch)

    return {
        "enabled": bool(research.get("enabled")),
        "sources": research.get("sources") or [],
        "claims": claims,
        "artianClaims": artian_patches,
        "note": "联网结果只用于发现思路；必须用本地数据核对名称、等级、孔位和 ID，且不能替代实机/dump 验证。",
    }


def resolve_policy_entry_for_branch(entry: Any, element: str | None, skill_alias: dict[str, str]) -> tuple[str | None, str | None, int | None, str | None]:
    if isinstance(entry, dict):
        raw_name = entry.get("name") or entry.get("skill")
        level = entry.get("level")
        level = int(level) if isinstance(level, int) else None
    else:
        raw_name = entry
        level = None
    if raw_name == "{elementSkill}":
        if element in ELEMENT_DAMAGE_TYPES:
            return raw_name, element_skill_name(element, has_innate_value=True), level, None
        if element in STATUS_TYPES:
            return raw_name, None, level, "status_soft"
        return raw_name, None, level, "element_unresolved"
    return raw_name, resolve_skill(raw_name, skill_alias), level, None


def build_branch_search_config(
    branch: str,
    weapon_type: str | None,
    element: str | None,
    base_required: dict[str, int],
    base_preferred: dict[str, int],
    policy: dict[str, Any],
    weapon_types: dict[str, Any],
    skill_alias: dict[str, str],
    max_levels: dict[str, int],
    series_skills: dict[str, Any],
    playstyle_table: dict[str, Any],
    random_charm_rules: dict[str, Any],
    charms: list[dict[str, Any]],
    max_charms: int,
    charm_policy: str,
    warnings_out: list[str] | None = None,
    base_forbidden: set[str] | None = None,
) -> dict[str, Any]:
    """为指定机械玩法分支独立构建技能种子、套装规则、护石候选与珠子权重。"""
    local_warnings: list[str] = []
    required = dict(base_required)
    preferred = dict(base_preferred)
    forbidden = set(base_forbidden or ())
    wtype_policy = (policy.get("weaponTypes") or {}).get(weapon_type) if weapon_type else None
    branch_policy = wtype_policy.get(branch) if isinstance(wtype_policy, dict) else None
    policy_used = None
    if not required and not preferred and isinstance(branch_policy, dict):
        policy_used = {
            "weaponType": weapon_type,
            "label": wtype_policy.get("label") or (weapon_types.get(weapon_type) if isinstance(weapon_types.get(weapon_type), str) else None),
            "branch": branch,
            "status": policy.get("status"),
            "policyVersion": policy.get("version"),
            "skillPolicyApplied": True,
            "isolatedBranchConfig": True,
        }
        for entry in branch_policy.get("requiredOrStronglyRecommended") or []:
            raw_name, canonical, level, special = resolve_policy_entry_for_branch(entry, element, skill_alias)
            if special == "status_soft":
                local_warnings.append(
                    "POLICY_STATUS_SKILL_SOFT: 异常状态技能未设为全局硬门槛；仅当武器自带异常积蓄值时，候选级动态偏好才会加入对应技能。"
                )
                continue
            if special == "element_unresolved":
                local_warnings.append(f"POLICY_ELEMENT_SKILL_UNRESOLVED: {element}")
                continue
            if canonical:
                required[canonical] = max(
                    required.get(canonical, 0),
                    level if level is not None else max_levels.get(canonical, 1),
                )
            else:
                local_warnings.append(f"POLICY_SKILL_UNRESOLVED: {raw_name}")
        for entry in branch_policy.get("preferred") or []:
            raw_name, canonical, level, special = resolve_policy_entry_for_branch(entry, element, skill_alias)
            if special == "status_soft":
                continue
            if special == "element_unresolved":
                local_warnings.append(f"POLICY_ELEMENT_SKILL_UNRESOLVED: {element}")
                continue
            if canonical:
                preferred[canonical] = max(
                    preferred.get(canonical, 0),
                    level if level is not None else max_levels.get(canonical, 1),
                )
            else:
                local_warnings.append(f"POLICY_SKILL_UNRESOLVED: {raw_name}")
        local_warnings.append(
            f"POLICY_SEED_USED[{branch}]: 未显式指定技能，已用 skill_policies.json 该分支启发式规则预填；"
            "这些不是用户硬性要求，也不是官方配装结论。"
        )
    elif not required and not preferred:
        generic_policy = policy.get("generic") or {}
        for name in generic_policy.get("preferred") or []:
            canonical = resolve_skill(name, skill_alias)
            if canonical:
                preferred[canonical] = max_levels.get(canonical, 1)
            else:
                local_warnings.append(f"GENERIC_POLICY_SKILL_UNRESOLVED: {name}")
        if preferred:
            policy_used = {"scope": "generic", "status": policy.get("status"), "isolatedBranchConfig": True}
            local_warnings.append(
                f"GENERIC_POLICY_SEED_USED[{branch}]: 已加入通用输出偏好，这些不是硬性要求。"
            )
        else:
            local_warnings.append(
                f"NO_WEAPON_POLICY[{branch}]: 未提供技能且该武器分支没有内置启发式策略。"
            )
    apply_weapon_mandatory_skills(
        weapon_type, required, preferred, forbidden, policy, max_levels, local_warnings,
    )
    apply_skill_compatibility_rules(
        required, preferred, forbidden, policy, max_levels, local_warnings,
    )
    set_rules = compile_set_policy(policy, weapon_type, branch, series_skills, local_warnings)
    if set_rules and required and not any(w.startswith("POLICY_SET_SEED_USED") for w in local_warnings):
        local_warnings.append(
            f"POLICY_SET_SEED_USED[{branch}]: 已按该分支套用套装/组合技能偏好权重；这些权重来自当前版本攻略归纳的启发式。"
        )
    jewel_weights = flatten_jewel_priority(playstyle_table, weapon_type, branch, element)
    if forbidden:
        jewel_weights = {name: weight for name, weight in jewel_weights.items() if name not in forbidden}
    skill_weights = compile_skill_weights(required, preferred, jewel_weights)
    selected_charms: list[dict[str, Any]] = []
    effective_charm_policy = charm_policy
    if charm_policy == "r8_random":
        r8_charms = generate_r8_random_charms(
            random_charm_rules, charms, required, preferred, max_charms,
            max_levels, skill_alias, jewel_weights, element, branch=branch,
            forbidden=forbidden,
        )
        if r8_charms:
            selected_charms = r8_charms
        else:
            local_warnings.append(
                f"R8_RANDOM_CHARM_GENERATION_EMPTY[{branch}]: 该分支未能生成 R8 鉴定护石候选，已回退最高等级生产护石。"
            )
            effective_charm_policy = "highest_production_fallback"
            selected_charms = highest_production_charms(
                charms, required, preferred, max_charms, skill_alias, forbidden=forbidden,
            )
    else:
        selected_charms = highest_production_charms(
            charms, required, preferred, max_charms, skill_alias, forbidden=forbidden,
        )
    if warnings_out is not None:
        warnings_out.extend(local_warnings)
    return {
        "branch": branch,
        "required": required,
        "preferred": preferred,
        "forbidden": forbidden,
        "set_rules": set_rules,
        "jewel_weights": jewel_weights,
        "skill_weights": skill_weights,
        "charms": selected_charms,
        "charm_policy": effective_charm_policy,
        "branch_policy": branch_policy,
        "policy_used": policy_used,
        "weapon_filters": branch_policy.get("weaponFilters") if isinstance(branch_policy, dict) else None,
        "warnings": local_warnings,
    }


def build_armor_pool_for_config(
    armor: list[dict[str, Any]],
    required: dict[str, int],
    preferred: dict[str, int],
    forbidden: set[str],
    top_pieces: int,
    beam_width: int,
    max_levels: dict[str, int],
    prune_required: dict[str, int],
    skill_alias: dict[str, str],
    set_rules: list[dict[str, Any]],
    set_bonus_weight: float,
    mechanical_bonus_counts: dict[int, int],
    skill_weights: dict[str, float],
    charms: list[dict[str, Any]],
    max_armor_states: int,
    armor_lookup: dict[int, dict[str, Any]],
    series_by_id: dict[Any, dict[str, Any]],
    series_skill_by_id: dict[Any, dict[str, Any]],
    bonus_registry: dict[int, dict[str, Any]],
    series_activation_cache=None,
) -> list[dict[str, Any]]:
    """用某一分支的护石/权重/套装规则生成独立 armor_pool。"""
    part_candidates = build_part_candidates(
        armor, required, preferred, forbidden, top_pieces, 5, skill_alias,
    )
    armor_pool: list[dict[str, Any]] = []
    for charm in charms:
        states = beam_search(
            charm, part_candidates, required, preferred, max_levels, beam_width,
            prune_required, skill_alias, set_rules, set_bonus_weight,
            mechanical_bonus_counts, skill_weights=skill_weights,
        )
        for state in states:
            armor_pool.append({
                "state": state,
                "charm": charm,
                "score": state.get("score", 0.0),
            })
    armor_pool.sort(key=lambda x: x["score"], reverse=True)
    charm_keys: dict[int, tuple[Any, ...]] = {}
    seen_states: set[tuple[Any, ...]] = set()
    deduped: list[dict[str, Any]] = []
    for item in armor_pool:
        state = item["state"]
        charm_obj = item.get("charm")
        charm_key = None
        if charm_obj:
            charm_cache_key = id(charm_obj)
            charm_key = charm_keys.get(charm_cache_key)
            if charm_key is None:
                charm_key = (
                    charm_obj.get("id"),
                    tuple(sorted(charm_skill_map(charm_obj, skill_alias).items())),
                    tuple((s.get("slotType"), s.get("level")) for s in (charm_obj.get("slots") or []) if isinstance(s, dict)),
                )
                charm_keys[charm_cache_key] = charm_key
        state_pieces = state["pieces"]
        pieces_key = tuple(state_pieces.get(part) for part in PARTS)
        key = (pieces_key, charm_key)
        if key in seen_states:
            continue
        seen_states.add(key)
        deduped.append(item)
        if max_armor_states > 0 and len(deduped) >= max_armor_states:
            break
    for item in deduped:
        prepare_state(
            item, armor_lookup, series_by_id, series_skill_by_id, skill_alias,
            bonus_registry=bonus_registry,
            series_activation_cache=series_activation_cache,
            build_validation=series_activation_cache is None,
        )
    return deduped


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only MH Wilds target loadout search")
    parser.add_argument("request", help="request JSON path")
    parser.add_argument("--output", help="output JSON path; default prints to stdout")
    parser.add_argument("--max-candidates", type=int, default=None)
    parser.add_argument("--export-review-dir", help="write per-candidate review JSON files")
    parser.add_argument("--review-limit", type=int, default=0, help="only write the first N review files (0 = all)")
    parser.add_argument("--lang", choices=["zh", "en"], default=None,
                        help="display language for search/review output (default: request.language or zh)")
    args = parser.parse_args()

    request = json.loads(Path(args.request).read_text(encoding="utf-8"))
    display_lang = normalize_lang(
        args.lang if args.lang is not None else (request.get("language") or request.get("displayLanguage") or "zh")
    )
    request["_displayLanguage"] = display_lang
    warnings: list[str] = []

    weapons_doc = load_json("weapons.json")
    weapons = weapons_doc.get("weapons", [])
    weapon_types = weapons_doc.get("weaponTypes") or {}
    armor_doc = load_json("armor.json")
    armor = armor_doc.get("armor", [])
    series_by_id = {s.get("id"): s for s in armor_doc.get("series", []) if s.get("id") is not None}
    charms = load_json("charms.json").get("charms", [])
    decorations = load_json("decorations.json").get("decorations", [])
    skills_doc = load_json("skills.json")
    skills = skills_doc.get("skills", {})
    series_skills = skills_doc.get("series", {})
    series_skill_by_id = {
        entry.get("id"): entry for entry in series_skills.values() if entry.get("id") is not None
    }
    bonus_registry = build_bonus_registry(series_by_id)
    bonus_id_by_name = build_bonus_name_lookup(series_by_id, series_skill_by_id)
    series_activation_cache = build_series_activation_cache(bonus_registry, series_skill_by_id)
    max_levels = {name: int(entry.get("maxLevel") or 0) for name, entry in skills.items()}
    skill_alias = build_skill_alias(skills)

    random_charm_rules = {}
    random_charm_path = DATA_DIR / "random_charm_rules.json"
    if random_charm_path.exists():
        random_charm_rules = json.loads(random_charm_path.read_text(encoding="utf-8"))
    playstyle_table = load_playstyle_priorities()

    policy = {}
    policy_path = DATA_DIR / "skill_policies.json"
    if policy_path.exists():
        policy = json.loads(policy_path.read_text(encoding="utf-8"))

    artian_templates = {}
    artian_template_path = DATA_DIR / "artian_build_templates.json"
    if artian_template_path.exists():
        artian_templates = json.loads(artian_template_path.read_text(encoding="utf-8"))
    mechanical_doc = load_json("artian_mechanical_bases.json")
    artian_overrides = {}
    artian_override_path = DATA_DIR / "artian_weapon_overrides.json"
    if artian_override_path.exists():
        override_doc = json.loads(artian_override_path.read_text(encoding="utf-8"))
        for entry in override_doc.get("weapons") or []:
            if not isinstance(entry, dict):
                continue
            key = entry.get("weaponId") or entry.get("id") or norm_name(entry.get("weaponName") or entry.get("name"))
            if key is not None:
                artian_overrides[str(key)] = entry

    weapon_type = request.get("weaponTypeKey") or request.get("weaponType")
    weapon_type = resolve_weapon_type(weapon_type, weapon_types)
    if not weapon_type and isinstance(request.get("weaponTypeId"), int):
        for wkey, wid in (mechanical_doc.get("weaponTypeIds") or {}).items():
            if int(wid) == int(request["weaponTypeId"]):
                weapon_type = wkey
                break
    if request.get("weaponType") and not weapon_type:
        warnings.append(f"WEAPON_TYPE_UNRESOLVED: {request.get('weaponType')}")

    element = request.get("element")
    if element:
        element = ELEMENT_ALIASES.get(norm_name(element), str(element).lower())
        if element not in ELEMENT_CHINESE:
            warnings.append(f"ELEMENT_UNRESOLVED: {request.get('element')}")

    required: dict[str, int] = {}
    for ref in request.get("requiredSkills") or []:
        canonical, level = parse_skill_ref(ref, skill_alias)
        if not canonical:
            warnings.append(f"REQUIRED_SKILL_UNRESOLVED: {ref}")
            continue
        if level is None:
            level = max_levels.get(canonical, 1)
            warnings.append(
                f"REQUIRED_LEVEL_INFERRED: {canonical} 未指定等级，测试版按 maxLevel={level} 处理；"
                "若只要求“拥有该技能”，请显式传 level=1。"
            )
        required[canonical] = max(required.get(canonical, 0), level)

    preferred: dict[str, int] = {}
    for ref in request.get("preferredSkills") or []:
        canonical, level = parse_skill_ref(ref, skill_alias)
        if not canonical:
            warnings.append(f"PREFERRED_SKILL_UNRESOLVED: {ref}")
            continue
        preferred[canonical] = max(preferred.get(canonical, 0), level or max_levels.get(canonical, 1))

    user_required = dict(required)
    user_preferred = dict(preferred)

    forbidden: set[str] = set()
    for ref in request.get("forbiddenSkills") or []:
        canonical, _ = parse_skill_ref(ref, skill_alias)
        if canonical:
            forbidden.add(canonical)
        else:
            warnings.append(f"FORBIDDEN_SKILL_UNRESOLVED: {ref}")
    user_forbidden = set(forbidden)

    policy_used = None
    # test.10: 分支优先按玩法/弹种/激化/技能推断；element 只作标签。
    combat_plan = resolve_artian_branch_plan(
        weapon_type, element, request, required, preferred,
    )
    branch_name = combat_plan.get("policyBranch") or ("elemental" if element else "physical")
    if combat_plan.get("conflictWarning"):
        warnings.append(combat_plan["conflictWarning"])
    wtype_policy = (policy.get("weaponTypes") or {}).get(weapon_type) if weapon_type else None
    branch_policy = wtype_policy.get(branch_name) if isinstance(wtype_policy, dict) else None

    def resolve_policy_entry(entry: Any) -> tuple[str | None, str | None, int | None, str | None]:
        """Return (raw name, canonical skill, explicit level, special marker)."""
        if isinstance(entry, dict):
            raw_name = entry.get("name") or entry.get("skill")
            level = entry.get("level")
            level = int(level) if isinstance(level, int) else None
        else:
            raw_name = entry
            level = None
        if raw_name == "{elementSkill}":
            if element in ELEMENT_DAMAGE_TYPES:
                return raw_name, element_skill_name(element, has_innate_value=True), level, None
            if element in STATUS_TYPES:
                return raw_name, None, level, "status_soft"
            return raw_name, None, level, "element_unresolved"
        canonical = resolve_skill(raw_name, skill_alias)
        return raw_name, canonical, level, None

    set_rules = compile_set_policy(policy, weapon_type, branch_name, series_skills, warnings)

    if not required and not preferred and isinstance(branch_policy, dict):
        policy_used = {
            "weaponType": weapon_type,
            "label": wtype_policy.get("label") or (weapon_types.get(weapon_type) if isinstance(weapon_types.get(weapon_type), str) else None),
            "branch": branch_name,
            "status": policy.get("status"),
            "policyVersion": policy.get("version"),
            "setPolicies": len(set_rules),
            "skillPolicyApplied": True,
        }
        for entry in branch_policy.get("requiredOrStronglyRecommended") or []:
            raw_name, canonical, level, special = resolve_policy_entry(entry)
            if special == "status_soft":
                warnings.append(
                    "POLICY_STATUS_SKILL_SOFT: 异常状态技能未设为全局硬门槛；"
                    "仅当武器自带异常积蓄值时，候选级动态偏好才会加入对应技能。"
                )
                continue
            if special == "element_unresolved":
                warnings.append(f"POLICY_ELEMENT_SKILL_UNRESOLVED: {element}")
                continue
            if canonical:
                required[canonical] = max(
                    required.get(canonical, 0),
                    level if level is not None else max_levels.get(canonical, 1),
                )
            else:
                warnings.append(f"POLICY_SKILL_UNRESOLVED: {raw_name}")
        for entry in branch_policy.get("preferred") or []:
            raw_name, canonical, level, special = resolve_policy_entry(entry)
            if special == "status_soft":
                continue  # dynamic_preferred_targets handles innate status per weapon
            if special == "element_unresolved":
                warnings.append(f"POLICY_ELEMENT_SKILL_UNRESOLVED: {element}")
                continue
            if canonical:
                preferred[canonical] = max(
                    preferred.get(canonical, 0),
                    level if level is not None else max_levels.get(canonical, 1),
                )
            else:
                warnings.append(f"POLICY_SKILL_UNRESOLVED: {raw_name}")
        warnings.append(
            "POLICY_SEED_USED: 未显式指定技能，已用 skill_policies.json 的启发式规则预填；"
            "这些不是用户硬性要求，也不是官方配装结论。"
        )
        if set_rules:
            warnings.append(
                "POLICY_SET_SEED_USED: 已按武器分支套用套装/组合技能偏好权重；"
                "这些权重来自当前版本攻略归纳的启发式，不是官方唯一答案。"
            )
    elif not required and not preferred:
        generic_policy = policy.get("generic") or {}
        for name in generic_policy.get("preferred") or []:
            canonical = resolve_skill(name, skill_alias)
            if canonical:
                preferred[canonical] = max_levels.get(canonical, 1)
            else:
                warnings.append(f"GENERIC_POLICY_SKILL_UNRESOLVED: {name}")
        if preferred:
            policy_used = {"scope": "generic", "status": policy.get("status"), "setPolicies": len(set_rules)}
            warnings.append(
                "GENERIC_POLICY_SEED_USED: 未提供技能且该武器类型没有专属策略；"
                "已加入通用输出偏好，但这些不是硬性要求，也不代表官方毕业配装。"
            )
        else:
            warnings.append(
                "NO_WEAPON_POLICY: 未提供技能且该武器类型没有内置启发式策略；"
                "结果仅按攻击、属性、孔位、防御和通用技能点排序，不代表官方毕业配装。"
            )
    elif set_rules:
        policy_used = {
            "weaponType": weapon_type,
            "branch": branch_name,
            "status": policy.get("status"),
            "policyVersion": policy.get("version"),
            "setPolicies": len(set_rules),
            "skillPolicyApplied": False,
            "note": "用户已显式给出技能需求，仅套用套装偏好权重。",
        }
        warnings.append(
            "POLICY_SET_SEED_USED: 用户显式技能需求保持不变；仅按武器分支套用套装/组合技能偏好权重。"
        )

    apply_weapon_mandatory_skills(
        weapon_type, required, preferred, forbidden, policy, max_levels, warnings,
    )
    apply_skill_compatibility_rules(
        required, preferred, forbidden, policy, max_levels, warnings,
    )

    constraints = request.get("constraints") or {}
    search_mode_raw = str(
        constraints.get("searchMode")
        or request.get("searchMode")
        or ("thorough" if (constraints.get("deepSearch") or request.get("deepSearch")) else "fast")
    ).lower()
    search_mode = "thorough" if search_mode_raw in {"thorough", "full", "deep", "exact", "完整", "全量"} else "fast"
    deep_search = search_mode == "thorough"
    max_weapons = int(constraints.get("maxWeapons", 0))
    # fast（默认）在实测中保持与完整默认相同的 rank 1 结果，但耗时从约 114s 降到 8s 级；
    # 需要更宽候选/更多备选时可显式传 searchMode="thorough" 或覆盖下面任意参数。
    max_charms = int(constraints.get("maxCharms", 24 if deep_search else 16))
    beam_width = int(constraints.get("beamWidth", 1200 if deep_search else 800))
    top_pieces = int(constraints.get("topPiecesPerPart", 25))
    max_candidates = int(args.max_candidates or constraints.get("maxCandidates", 12 if deep_search else 6))
    per_weapon_keep = int(constraints.get("perWeaponKeep", 2))
    max_armor_states = int(constraints.get("maxArmorStates", 3000 if deep_search else 2000))
    include_non_final = bool(constraints.get("includeNonFinal", False))
    enumerate_decorations = bool(constraints.get("enumerateDecorations", True))
    max_decoration_plans = int(constraints.get("maxDecorationPlans", 12))
    decoration_node_limit = int(constraints.get("decorationNodeLimit", 300_000))

    # v0.5.4-test.6 护石 / 套装权重 / 兜底开关
    charm_policy_raw = (
        request.get("charmPolicy")
        or request.get("talismanPolicy")
        or constraints.get("charmPolicy")
        or constraints.get("talismanPolicy")
    )
    if charm_policy_raw is None:
        prefer_production = bool(
            request.get("preferProductionCharm")
            or constraints.get("preferProductionCharm")
        )
        charm_policy = "highest_production" if prefer_production else "r8_random"
    else:
        normalized_charm_policy = norm_name(charm_policy_raw).lower()
        if any(token in normalized_charm_policy for token in (
            "production", "生产", "fixed", "固定", "highest", "最高"
        )):
            charm_policy = "highest_production"
        elif any(token in normalized_charm_policy for token in (
            "r8", "random", "鉴定", "盛世", "随机"
        )):
            charm_policy = "r8_random"
        else:
            charm_policy = "r8_random"
            warnings.append(
                f"CHARM_POLICY_UNKNOWN: 未识别 charmPolicy={charm_policy_raw!r}，已回退默认 r8_random。"
            )
    set_bonus_weight_raw = request.get(
        "set_bonus_weight",
        request.get(
            "setBonusWeight",
            constraints.get("set_bonus_weight", constraints.get("setBonusWeight", 1.0)),
        ),
    )
    try:
        set_bonus_weight = float(set_bonus_weight_raw)
    except (TypeError, ValueError):
        set_bonus_weight = 1.0
        warnings.append(
            f"SET_BONUS_WEIGHT_INVALID: set_bonus_weight={set_bonus_weight_raw!r} 不是数字，已使用 1.0。"
        )
    if set_bonus_weight < 0.0 or set_bonus_weight > 3.0:
        warnings.append(
            f"SET_BONUS_WEIGHT_CLAMPED: set_bonus_weight={set_bonus_weight:g} 超出 0–3，已截断。"
        )
        set_bonus_weight = min(3.0, max(0.0, set_bonus_weight))
    verify_dump = bool(
        request.get("verifyDump")
        or constraints.get("verifyDump")
        or request.get("checkGameDump")
        or constraints.get("checkGameDump")
    )
    jewel_priority_weights = flatten_jewel_priority(
        playstyle_table, weapon_type, branch_name, element,
    )
    if forbidden:
        jewel_priority_weights = {
            name: weight for name, weight in jewel_priority_weights.items()
            if name not in forbidden
        }
    skill_weights = compile_skill_weights(required, preferred, jewel_priority_weights)

    selected_charms: list[dict[str, Any]] = []
    if charm_policy == "r8_random":
        r8_charms = generate_r8_random_charms(
            random_charm_rules, charms, required, preferred, max_charms,
            max_levels, skill_alias, jewel_priority_weights, element,
            branch=branch_name, forbidden=forbidden,
        )
        if r8_charms:
            selected_charms = r8_charms
        else:
            warnings.append(
                "R8_RANDOM_CHARM_GENERATION_EMPTY: 本地 random_charm_rules.json 未能生成 R8 鉴定护石候选，"
                "已回退最高等级生产护石。"
            )
            charm_policy = "highest_production_fallback"
            selected_charms = highest_production_charms(
                charms, required, preferred, max_charms, skill_alias, forbidden=forbidden,
            )
    else:
        selected_charms = highest_production_charms(
            charms, required, preferred, max_charms, skill_alias, forbidden=forbidden,
        )
        warnings.append(
            "HIGHEST_PRODUCTION_CHARM_FALLBACK: 已按 charmPolicy=highest_production 仅使用固定生产护石，"
            "优先最高稀有度 R8；固定护石表没有 slots 字段，护石孔不参与珠子装箱。"
        )

    weapon_filters = branch_policy.get("weaponFilters") if isinstance(branch_policy, dict) else None

    # test.12: 分支不明确（或显式多分支）时，每个机械分支拥有独立的
    # 技能种子、套装规则、护石候选与珠子权重，后续分别构建 armor_pool 并完整评分。
    branch_configs: dict[str, dict[str, Any]] = {
        branch_name: {
            "branch": branch_name,
            "required": required,
            "preferred": preferred,
            "forbidden": set(forbidden),
            "set_rules": set_rules,
            "jewel_weights": jewel_priority_weights,
            "skill_weights": skill_weights,
            "charms": selected_charms,
            "charm_policy": charm_policy,
            "branch_policy": branch_policy,
            "policy_used": policy_used,
            "weapon_filters": weapon_filters,
            "warnings": [],
        }
    }
    evaluated_branches = [branch_name]
    for candidate_branch in combat_plan.get("branches") or [combat_plan.get("focus") or branch_name]:
        if candidate_branch in branch_configs:
            continue
        branch_config = build_branch_search_config(
            candidate_branch,
            weapon_type,
            element,
            user_required,
            user_preferred,
            policy,
            weapon_types,
            skill_alias,
            max_levels,
            series_skills,
            playstyle_table,
            random_charm_rules,
            charms,
            max_charms,
            charm_policy,
            warnings_out=warnings,
            base_forbidden=user_forbidden,
        )
        branch_configs[candidate_branch] = branch_config
        evaluated_branches.append(candidate_branch)
    if len(evaluated_branches) > 1:
        warnings.append(
            "ARTIAN_BRANCH_SEPARATE_SEARCH: 已对 "
            + "、".join(evaluated_branches)
            + " 分支分别独立执行护石→防具/孔位→装饰珠→复原词条→机械附加技能全流程，并按完整配装综合分选优。"
        )

    merged_weapons = []
    for weapon in weapons:
        copy = dict(weapon)
        keys = [str(weapon.get("id"))]
        if weapon.get("name"):
            keys.append(norm_name(weapon.get("name")))
        override = next((artian_overrides[k] for k in keys if k in artian_overrides), None)
        if override:
            artian = dict(override)
            artian.setdefault("weaponName", weapon.get("name"))
            artian.setdefault("weaponTypeKey", weapon.get("weaponTypeKey"))
            copy["artian"] = artian
            for field in ("attack", "affinity", "element", "slots", "phial", "shelling", "ammo"):
                if field in override and override[field] is not None:
                    copy[field] = override[field]
        merged_weapons.append(copy)

    artian_req = request.get("artian") if isinstance(request.get("artian"), dict) else {}
    artian_mode = str(artian_req.get("mode") or "").lower()
    stage = str(request.get("stage", "endgame")).lower()
    transcend_armor = (
        request.get("transcendArmor", True) is not False
        and constraints.get("transcendArmor", True) is not False
        and str(request.get("armorSlots") or "").lower() not in {"base", "untranscended", "nolimitbreak"}
    )
    if stage in {"endgame", "final"} and transcend_armor:
        # TU4 限界突破：R5/R6 防具孔位扩展；终盘配装按满突破孔位搜索/装珠。
        armor = [with_transcended_slots(piece) for piece in armor]
    explicit_weapon = bool(
        constraints.get("weaponName")
        or constraints.get("weaponNameContains")
        or constraints.get("weaponIds")
    )
    disabled_mechanical = (
        request.get("preferMechanical") is False
        or request.get("useMechanical") is False
        or constraints.get("preferMechanical") is False
        or constraints.get("useMechanical") is False
        or artian_mode in {"none", "off", "disabled", "conventional", "fixed", "confirmed_instance"}
        or explicit_weapon
    )
    mechanical_default = (
        stage in {"endgame", "final"}
        and not disabled_mechanical
        and bool(weapon_type)
        and not include_non_final
    )
    explicit_ideal = (
        bool(artian_req.get("generateIdealTemplate"))
        or artian_mode == "ideal_template"
    ) and not explicit_weapon
    want_ideal_template = mechanical_default or explicit_ideal
    ideal_weapon_template = None
    ideal_by_variant: dict[str, dict[str, Any]] = {}
    mechanical_weapon = None
    mechanical_weapons: list[dict[str, Any]] = []
    attached_variant_info: dict[str, Any] = {}
    restoration_selection: dict[str, Any] = {}
    restoration_selections: list[dict[str, Any]] = []
    if want_ideal_template:
        if weapon_type:
            plan = combat_plan
            branches_list = list(plan.get("branchDetails") or [])
            if plan.get("ambiguous"):
                warnings.append(
                    "ARTIAN_BRANCH_AMBIGUOUS_BOTH: 未能从 playstyle/ammoType/focus/技能中唯一判断物理或属性分支，"
                    f"将同时评估 {', '.join(plan.get('branches') or [])} 两套附加技能与复原词条候选，并以完整配装综合分选优"
                    f"（source={plan.get('source')}）。可显式传 playstyle/ammoType/focus/artian.branch 缩小范围。"
                )
            else:
                warnings.append(
                    "ARTIAN_BRANCH_RESOLVED: 机械玩法分支判定为 "
                    f"{plan.get('branches')}（source={plan.get('source')}, playstyle={plan.get('playstyle')}, "
                    f"ammoType={plan.get('ammoType')}, focus={plan.get('focus')}）；"
                    "element 仅作属性标签，不再单独决定复原/附加技能池。"
                )

            evaluated_pairs_all: list[dict[str, Any]] = []
            invalid_entries_all: list[dict[str, Any]] = []
            total_pool = 0
            total_max = 0
            any_explicit_pair = False
            any_explicit_restoration = False
            for bd in branches_list:
                branch = bd["branch"]
                branch_focus = bd["focus"]
                try:
                    attached_variants, branch_variant_info = resolve_artian_attached_variants(
                        weapon_type, element, request,
                        branch=branch, playstyle=plan.get("playstyle"), focus=branch_focus,
                    )
                    restoration_for_branch = resolve_artian_reinforcement_slots(
                        weapon_type, element, request, mechanical_doc,
                        branch=branch, focus=branch_focus,
                    )
                except ValueError as exc:
                    print(f"ARTIAN_BUILD_REJECTED: {exc}", file=sys.stderr)
                    return 2
                total_pool += int(branch_variant_info.get("poolSize") or 0)
                total_max += int(branch_variant_info.get("maxVariants") or 0)
                if branch_variant_info.get("selectionMode") == "explicit":
                    any_explicit_pair = True
                if restoration_for_branch.get("selectionMode") == "explicit":
                    any_explicit_restoration = True
                restoration_for_branch = {
                    **restoration_for_branch,
                    "branch": branch,
                    "focus": branch_focus,
                    "branchSource": plan.get("source"),
                }
                restoration_selections.append(restoration_for_branch)
                if not restoration_selection:
                    restoration_selection = restoration_for_branch
                evaluated_pairs_all.extend(
                    {**row, "branch": branch, "focus": branch_focus}
                    for row in (branch_variant_info.get("evaluatedPairs") or [])
                )
                invalid_entries_all.extend(branch_variant_info.get("invalidPoolEntries") or [])

                for variant in attached_variants:
                    variant = dict(variant)
                    variant["branch"] = branch
                    variant["focus"] = branch_focus
                    variant_ideal = artian_ideal_template(
                        weapon_type, element, artian_templates,
                        focus=branch_focus,
                        mechanical_doc=mechanical_doc,
                        group_skill=variant["groupSkill"],
                        series_skill=variant["seriesSkill"],
                        reinforcement_slots=list(restoration_for_branch.get("slots") or []),
                        attached_skill_meta=variant,
                        restoration_meta=restoration_for_branch,
                        branch=branch,
                        playstyle=plan.get("playstyle"),
                    )
                    variant_ideal["variantId"] = variant["id"]
                    ideal_by_variant[variant["id"]] = variant_ideal
                    variant_weapon, mech_error = build_mechanical_weapon(
                        weapon_type, element, request, mechanical_doc, variant_ideal, merged_weapons,
                        branch=branch, focus=branch_focus,
                    )
                    if mech_error:
                        warnings.append(mech_error)
                        continue
                    if variant_weapon:
                        variant_weapon["variantId"] = variant["id"]
                        variant_weapon["searchKey"] = variant["id"]
                        variant_weapon["attachedSkillSelection"] = variant
                        variant_weapon["restorationSelection"] = restoration_for_branch
                        variant_weapon["artianBranch"] = branch
                        mechanical_weapons.append(variant_weapon)

            if evaluated_pairs_all:
                attached_variant_info = {
                    "selectionMode": "explicit" if any_explicit_pair else "auto",
                    "inferred": True,
                    "maxVariants": total_max,
                    "poolSize": total_pool,
                    "branches": [bd["branch"] for bd in branches_list],
                    "branchPlan": {
                        "source": plan.get("source"),
                        "playstyle": plan.get("playstyle"),
                        "ammoType": plan.get("ammoType"),
                        "focus": plan.get("focus"),
                        "ambiguous": plan.get("ambiguous"),
                        "note": plan.get("note"),
                    },
                    "evaluatedPairs": evaluated_pairs_all,
                    "invalidPoolEntries": invalid_entries_all,
                    "note": (
                        "按玩法/弹种/激化分支候选池生成附加技能 pair，并复用同一批防具/护石/孔位分别评分；"
                        "自动 pair 均标 inferred，导入前需在游戏内重抽核对。"
                    ),
                }

            if attached_variant_info.get("selectionMode") == "auto":
                warnings.append(
                    "ARTIAN_ATTACHED_SKILL_AUTO_CANDIDATES: 已按玩法分支候选池生成 "
                    f"{len(attached_variant_info.get('evaluatedPairs') or [])} 个附加技能候选"
                    f"（评估 {len(mechanical_weapons)} 个机械武器变体，分支={attached_variant_info.get('branches')}, "
                    f"候选池总计 {total_pool} 个），"
                    "将复用同一批防具/护石/孔位分别计算实际套装发动、必带缺口、加权技能与余孔输出，综合分最高者作为 rank 1。"
                    "groupSkill=组合技能（armor.json groupBonus），seriesSkill=系列技能（armor.json setBonus）。"
                )
                warnings.append(
                    "ARTIAN_ATTACHED_SKILL_INFERRED: 机械附加技能 pair 为自动选择的模板候选（inferred=true），"
                    "不等于实机随机鉴定结果；导入前需在游戏内重抽/核对 groupSkill 与 seriesSkill。"
                )
            elif attached_variant_info:
                first_variant = next(iter(mechanical_weapons), {})
                selection = first_variant.get("attachedSkillSelection") or {}
                warnings.append(
                    "ARTIAN_ATTACHED_SKILL_EXPLICIT: 已强制使用请求指定的机械附加技能 pair："
                    f"groupSkill={selection.get('groupSkill')}, seriesSkill={selection.get('seriesSkill')}；"
                    "名称已通过 groupBonus/setBonus 分类校验。"
                )
            if any_explicit_restoration:
                warnings.append(
                    "ARTIAN_RESTORATION_EXPLICIT: 已使用请求指定的 5 条复原词条并通过 EX≤2/分类总数上限校验。"
                )
            else:
                for selection in restoration_selections:
                    warnings.append(
                        "ARTIAN_RESTORATION_DYNAMIC_SELECTED: 复原词条已按玩法分支候选池自动评分选择："
                        f"branch={selection.get('branch')}, family={selection.get('family')}, "
                        f"{selection.get('variantId')} = {selection.get('slots')} "
                        f"(score={selection.get('score')}, 候选数={len(selection.get('evaluated') or [])}, inferred=true, "
                        f"branchSource={plan.get('source')})。"
                    )
            if mechanical_weapons:
                mechanical_weapon = mechanical_weapons[0]
                ideal_weapon_template = ideal_by_variant.get(mechanical_weapon.get("variantId"))
            else:
                warnings.append("ARTIAN_VARIANT_BUILD_EMPTY: 所有机械附加技能变体均未能生成可用武器，已退回常规武器候选。")
        else:
            warnings.append(
                "ARTIAN_DEFAULT_WEAPON_TYPE_REQUIRED: 未提供可识别的 weaponType，"
                "无法确定巨戟机械武器基底；请指定武器类型后重试。"
            )

    selected_weapons = select_weapons(
        merged_weapons, weapon_type, element, stage,
        include_non_final, max_weapons, warnings, constraints, weapon_filters,
        artian_template=artian_templates if (request.get("artian") or mechanical_default) else None,
    )
    if mechanical_weapons:
        base_names = set((mechanical_doc.get("bases") or {}).values())
        conventional = [w for w in selected_weapons if w.get("name") not in base_names]
        if max_weapons > 0:
            conventional = conventional[:max(0, max_weapons - len(mechanical_weapons))]
        else:
            conventional = conventional[:5]
        selected_weapons = mechanical_weapons + conventional
        reason = "终盘未指定武器" if mechanical_default else "已显式请求机械理想模板"
        warnings.append(
            f"GOG_ARTIAN_TEMPLATE_DEFAULT: {reason}，已生成 {len(mechanical_weapons)} 个巨戟机械武器附加技能变体并参与综合评分"
            f"（基底 {mechanical_weapon.get('name')} / weaponTypeId={mechanical_weapon.get('weaponTypeId')} / "
            f"{mechanical_weapon.get('artianSpec', {}).get('performance')}）；"
            "常规固定武器保留为对照，可用 preferMechanical=false 或 constraints.weaponName 关闭/指定。"
        )
    if not selected_weapons:
        warnings.append("NO_WEAPON_MATCH: 没有符合武器类型/属性/终盘/过滤条件的武器。")

    # 武器技能和套装技能可覆盖的硬要求，不参与防具束搜索的早期剪枝。
    weapon_provided: set[str] = set()
    for weapon in selected_weapons:
        weapon_provided.update(weapon_skill_map(weapon, skill_alias).keys())
    series_provided: set[str] = set()
    for entry in series_skills.values():
        for threshold in entry.get("thresholds") or []:
            if threshold.get("skill"):
                series_provided.add(resolve_skill(threshold.get("skill"), skill_alias) or threshold["skill"])

    armor_provided: set[str] = set()
    for piece in armor:
        armor_provided.update(armor_skill_map(piece, skill_alias).keys())
    for charm in (selected_charms or charms):
        armor_provided.update(charm_skill_map(charm, skill_alias).keys())
    decoration_by_skill: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for bead in decorations:
        for skill in bead.get("skills") or []:
            name = skill.get("name") if isinstance(skill, dict) else skill
            if name:
                decoration_by_skill[norm_name(name)].append(bead)

    armor_lookup = build_armor_lookup(armor)
    bonus_registry = build_bonus_registry(series_by_id)

    def mechanical_bonus_counts_for(weapon_obj: dict[str, Any]) -> dict[int, int]:
        counts: dict[int, int] = {}
        for contrib in artian_set_contributions(weapon_obj or {}):
            if contrib.get("countingPolicy") not in ("verified", "verified_template"):
                continue
            cname = contrib.get("name")
            entry = next(
                (e for e in series_skill_by_id.values()
                 if isinstance(e, dict) and norm_name(e.get("name")) == norm_name(cname)),
                None,
            )
            if entry is None:
                entry = next(
                    (
                        {"id": bonus.get("skillId"), "name": bonus.get("skillName")}
                        for series in series_by_id.values()
                        for bonus in (series.get("setBonus"), series.get("groupBonus"))
                        if isinstance(bonus, dict)
                        and norm_name(bonus.get("skillName")) == norm_name(cname)
                        and bonus.get("skillId") is not None
                    ),
                    None,
                )
            if entry and entry.get("id") is not None:
                bid = int(entry["id"])
                counts[bid] = counts.get(bid, 0) + int(contrib.get("pieces") or 1)
        return counts

    # 珠子可覆盖的缺口不参与防具束搜索的早期硬剪枝；最终仍由孔位装箱器
    # 判断是否真的能补齐。只有珠子库没有对应技能时，才要求防具/护石/套装提供。
    def prune_required_for_config(config: dict[str, Any]) -> dict[str, int]:
        arm_provided: set[str] = set()
        for piece in armor:
            arm_provided.update(armor_skill_map(piece, skill_alias).keys())
        for charm_obj in (config.get("charms") or charms):
            arm_provided.update(charm_skill_map(charm_obj, skill_alias).keys())
        return {
            name: target for name, target in config["required"].items()
            if name in arm_provided
            and name not in weapon_provided
            and name not in series_provided
            and not decoration_by_skill.get(norm_name(name))
        }

    _timing = bool(os.environ.get("MHWILDS_TIMING"))
    _t0 = time.perf_counter()
    base_config = branch_configs[branch_name]
    mechanical_bonus_counts = mechanical_bonus_counts_for(mechanical_weapon or {})
    prune_required = prune_required_for_config(base_config)
    armor_pool = build_armor_pool_for_config(
        armor,
        base_config["required"],
        base_config["preferred"],
        base_config["forbidden"],
        top_pieces,
        beam_width,
        max_levels,
        prune_required,
        skill_alias,
        base_config["set_rules"],
        set_bonus_weight,
        mechanical_bonus_counts,
        base_config["skill_weights"],
        base_config["charms"],
        max_armor_states,
        armor_lookup,
        series_by_id,
        series_skill_by_id,
        bonus_registry,
        series_activation_cache=series_activation_cache,
    )
    if _timing: print(f"[timing] beam+dedupe {len(armor_pool)} states: {time.perf_counter()-_t0:.2f}s", file=sys.stderr)
    _t1 = time.perf_counter()

    compact_by_weapon: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    evaluated_states = 0
    # 常规武器没有机械套装贡献，可直接复用已经准备好的防具状态；
    # 机械/自定义机械武器才需要按武器贡献重算一次（先跑常规，避免原地覆盖）。
    conventional_weapons = [w for w in selected_weapons if not artian_set_contributions(w)]
    artian_weapons = [w for w in selected_weapons if artian_set_contributions(w)]
    for weapon in conventional_weapons:
        weapon_ctx = build_weapon_context(
            weapon, element, required, preferred, max_levels, skill_alias,
        )
        for item in armor_pool:
            compact = evaluate_weapon_state(
                weapon, item, item["charm"], required, preferred, max_levels,
                element, decoration_by_skill, skill_alias,
                skill_weights=skill_weights, set_rules=set_rules,
                set_bonus_weight=set_bonus_weight,
                weapon_context=weapon_ctx,
            )
            if compact:
                compact_by_weapon[weapon.get("id")].append(compact)
                evaluated_states += 1
    mechanical_by_branch: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for weapon in artian_weapons:
        weapon_branch = weapon.get("artianBranch") or branch_name
        mechanical_by_branch[weapon_branch].append(weapon)
    branch_armor_pools: dict[str, list[dict[str, Any]]] = {branch_name: armor_pool}
    for weapon_branch, weapons_in_branch in mechanical_by_branch.items():
        config = branch_configs.get(weapon_branch) or base_config
        if weapon_branch == branch_name:
            pool = armor_pool
        else:
            if weapon_branch not in branch_armor_pools:
                branch_pool_t0 = time.perf_counter()
                branch_mech_counts = mechanical_bonus_counts_for(weapons_in_branch[0])
                branch_configs[weapon_branch] = config
                branch_armor_pools[weapon_branch] = build_armor_pool_for_config(
                    armor,
                    config["required"],
                    config["preferred"],
                    config["forbidden"],
                    top_pieces,
                    beam_width,
                    max_levels,
                    prune_required_for_config(config),
                    skill_alias,
                    config["set_rules"],
                    set_bonus_weight,
                    branch_mech_counts,
                    config["skill_weights"],
                    config["charms"],
                    max_armor_states,
                    armor_lookup,
                    series_by_id,
                    series_skill_by_id,
                    bonus_registry,
                    series_activation_cache=series_activation_cache,
                )
                if _timing:
                    print(
                        f"[timing] branch {weapon_branch} beam+dedupe {len(branch_armor_pools[weapon_branch])} states: "
                        f"{time.perf_counter()-branch_pool_t0:.2f}s",
                        file=sys.stderr,
                    )
            pool = branch_armor_pools[weapon_branch]
        if _timing:
            print(
                f"[timing] evaluate branch {weapon_branch}: {len(weapons_in_branch)} variants x {len(pool)} armor states",
                file=sys.stderr,
            )
        for weapon in weapons_in_branch:
            weapon_ctx = build_weapon_context(
                weapon, element, config["required"], config["preferred"], max_levels, skill_alias,
            )
            artian_contribs = weapon_ctx["artianSetContributions"]
            for item in pool:
                prepared_item = prepare_state(
                    item, armor_lookup, series_by_id, series_skill_by_id, skill_alias, weapon,
                    bonus_registry=bonus_registry,
                    bonus_id_by_name=bonus_id_by_name,
                    artian_contribs=artian_contribs,
                    series_activation_cache=series_activation_cache,
                    build_validation=False,
                )
                compact = evaluate_weapon_state(
                    weapon, prepared_item, prepared_item["charm"], config["required"],
                    config["preferred"], max_levels,
                    element, decoration_by_skill, skill_alias,
                    skill_weights=config["skill_weights"], set_rules=config["set_rules"],
                    set_bonus_weight=set_bonus_weight,
                    weapon_context=weapon_ctx,
                )
                if compact:
                    compact["_branchName"] = weapon_branch
                    compact_by_weapon[weapon.get("id")].append(compact)
                    evaluated_states += 1

    if _timing: print(f"[timing] evaluate {evaluated_states} weapon-armor states: {time.perf_counter()-_t1:.2f}s", file=sys.stderr)
    _t2 = time.perf_counter()
    variant_best_scores: dict[str, dict[str, Any]] = {}
    variant_best_compacts: dict[str, dict[str, Any]] = {}
    for items_for_weapon in compact_by_weapon.values():
        for compact in items_for_weapon:
            variant_id = compact.get("artianVariantId")
            if not variant_id or not compact.get("weapon", {}).get("isMechanicalDefault"):
                continue
            current_best_compact = variant_best_compacts.get(variant_id)
            if current_best_compact is None or compact_sort_key(compact) < compact_sort_key(current_best_compact):
                variant_best_compacts[variant_id] = compact
            score_snapshot = {
                "variantId": variant_id,
                "groupSkill": (compact.get("weapon", {}).get("artianSpec") or {}).get("groupSkill"),
                "seriesSkill": (compact.get("weapon", {}).get("artianSpec") or {}).get("seriesSkill"),
                "compositeScore": compact.get("compositeScore"),
                "setScore": compact.get("setScore"),
                "skillScore": compact.get("skillScore"),
                "requiredGapLevels": sum(compact.get("requiredGaps", {}).values()),
                "preferredGapLevels": sum(compact.get("preferredGaps", {}).values()),
                "bestPreDecorationArmorCharm": [p.get("name") for p in compact.get("armorParts") or []] + [
                    (compact.get("charm") or {}).get("name")
                ],
            }
            current = variant_best_scores.get(variant_id)
            if current is None or float(score_snapshot["compositeScore"] or 0.0) > float(current.get("compositeScore") or 0.0):
                variant_best_scores[variant_id] = score_snapshot

    per_weapon: list[dict[str, Any]] = []
    for weapon_id, items in compact_by_weapon.items():
        items.sort(key=compact_sort_key)
        per_weapon.extend(items[:max(1, per_weapon_keep)])

    per_weapon.sort(key=compact_sort_key)
    if max_candidates <= 0:
        max_candidates = 100
        warnings.append("MAX_CANDIDATES_LIMITED_TO_100: maxCandidates=0 表示不设全局上限，但为避免输出爆炸，本次最多保留 100 个。")

    selected_compact: list[dict[str, Any]] = []
    selected_weapon_ids: set[Any] = set()
    mechanical_compact = next(
        (c for c in per_weapon if c.get("weapon", {}).get("isMechanicalDefault")), None,
    )
    if mechanical_compact is not None:
        selected_compact.append(mechanical_compact)
        mechanical_weapon_db_id = mechanical_compact["weapon"].get("id")
        selected_weapon_ids.add(mechanical_weapon_db_id)
        # Materialize one best state per mechanical variant so the final
        # post-decoration comparison actually evaluates every legal pair.
        for variant_weapon in mechanical_weapons:
            variant_compact = variant_best_compacts.get(variant_weapon.get("variantId"))
            if variant_compact is None:
                continue
            if all(variant_compact is not existing for existing in selected_compact):
                selected_compact.append(variant_compact)
        other_budget = max(0, max_candidates - 1)
    else:
        other_budget = max_candidates
    other_unique_selected = 0
    for compact in per_weapon:
        if other_unique_selected >= other_budget:
            break
        weapon_id = compact["weapon"].get("id")
        if weapon_id not in selected_weapon_ids:
            selected_compact.append(compact)
            selected_weapon_ids.add(weapon_id)
            other_unique_selected += 1
    if mechanical_compact is None:
        for compact in per_weapon:
            if len(selected_compact) >= max_candidates:
                break
            if compact not in selected_compact:
                selected_compact.append(compact)

    if _timing: print(f"[timing] select candidates: {time.perf_counter()-_t2:.2f}s", file=sys.stderr)
    _t3 = time.perf_counter()
    slot_options_cache: dict[int, list[dict[str, Any]]] = {}
    candidates = []
    for index, compact in enumerate(selected_compact, 1):
        compact_branch = compact.get("_branchName") or branch_name
        config = branch_configs.get(compact_branch) or base_config
        hydrate_compact_for_materialize(
            compact, decoration_by_skill, bonus_registry, series_skill_by_id,
            config["required"], config["preferred"], max_levels,
        )
        candidate = materialize_candidate(
            compact, index, config["required"], config["preferred"], max_levels, decorations,
            slot_options_cache, enumerate_decorations, max_decoration_plans,
            decoration_node_limit, series_by_id, skill_alias, element,
            playstyle_weights=config["jewel_weights"],
            skill_weights=config["skill_weights"],
            forbidden=config.get("forbidden"),
        )
        candidate.setdefault("searchBranch", compact_branch)
        candidates.append(candidate)

    if _timing: print(f"[timing] materialize {len(candidates)} candidates: {time.perf_counter()-_t3:.2f}s", file=sys.stderr)
    _t4 = time.perf_counter()
    # test.12: 完整配装综合分优先。珠子能补齐的 pre-decoration 缺口不应压过
    # 更高 finalCompositeScore；先看最终缺口/覆盖率，再比完整配装综合分。
    candidates.sort(key=lambda c: (
        0 if (c["requiredMet"] or c["decorationCovered"]) else 1,
        0 if c.get("weapon", {}).get("isMechanicalDefault") else 1,
        sum((
            c["decorationRemainingAfterBestPlan"]
            if c.get("decorationRemainingAfterBestPlan") is not None
            else c["requiredSkillGaps"]
        ).values()),
        -float(c.get("finalCompositeScore", c["armorSearchScore"] + c["weaponScore"])),
        sum(c["preferredSkillGaps"].values()),
        -float(c.get("setScore", 0.0)),
        -c["defenseMax"],
    ))
    variant_final_scores: dict[str, dict[str, Any]] = {}
    for candidate in candidates:
        if not candidate.get("weapon", {}).get("isMechanicalDefault"):
            continue
        variant_id = candidate.get("artianVariantId")
        if not variant_id:
            continue
        snapshot = {
            "finalCompositeScore": candidate.get("finalCompositeScore"),
            "finalSkillScore": candidate.get("finalSkillScore"),
            "setScore": candidate.get("setScore"),
            "requiredGapLevelsAfterDecoration": sum(candidate.get("decorationRemainingAfterBestPlan", {}).values()),
            "armorNames": [p.get("name") for p in candidate.get("armor") or []],
            "charmName": (candidate.get("charm") or {}).get("name"),
        }
        current = variant_final_scores.get(variant_id)
        if current is None or float(snapshot.get("finalCompositeScore") or -1.0) > float(current.get("finalCompositeScore") or -1.0):
            variant_final_scores[variant_id] = snapshot
    # Keep only the highest-ranked mechanical variant for output; losing
    # variants remain documented in artianAttachedSkillEvaluation.
    compact_after_variant_compare: list[dict[str, Any]] = []
    kept_mechanical_variant = False
    for candidate in candidates:
        if candidate.get("weapon", {}).get("isMechanicalDefault"):
            if kept_mechanical_variant:
                continue
            kept_mechanical_variant = True
        compact_after_variant_compare.append(candidate)
    if max_candidates > 0:
        compact_after_variant_compare = compact_after_variant_compare[:max_candidates]
    candidates = compact_after_variant_compare
    for index, candidate in enumerate(candidates, 1):
        candidate["rank"] = index

    selected_mechanical_candidate = next(
        (c for c in candidates if c.get("weapon", {}).get("isMechanicalDefault")), None,
    )
    best_variant_id = (
        selected_mechanical_candidate.get("artianVariantId")
        if selected_mechanical_candidate else None
    )
    artian_attached_evaluation: dict[str, Any] = {}
    if attached_variant_info and mechanical_weapons:
        evaluated_pairs = []
        for pair in attached_variant_info.get("evaluatedPairs") or []:
            snapshot = variant_best_scores.get(pair["id"]) or {}
            final_snapshot = variant_final_scores.get(pair["id"]) or {}
            evaluated_pairs.append({
                **pair,
                "preDecorationCompositeScore": snapshot.get("compositeScore"),
                "preDecorationSetScore": snapshot.get("setScore"),
                "preDecorationSkillScore": snapshot.get("skillScore"),
                "finalCompositeScore": final_snapshot.get("finalCompositeScore"),
                "finalSkillScore": final_snapshot.get("finalSkillScore"),
                "setScore": final_snapshot.get("setScore", snapshot.get("setScore")),
                "requiredGapLevelsAfterDecoration": final_snapshot.get("requiredGapLevelsAfterDecoration"),
                "bestPreDecorationArmorCharm": snapshot.get("bestPreDecorationArmorCharm") or [],
                "materializedArmorNames": final_snapshot.get("armorNames") or [],
                "materializedCharmName": final_snapshot.get("charmName"),
            })
        evaluated_pairs.sort(key=lambda row: (
            -float(row.get("finalCompositeScore") if row.get("finalCompositeScore") is not None else -1.0),
            -float(row.get("preDecorationCompositeScore") or -1.0),
        ))
        for row in evaluated_pairs:
            row["selected"] = row.get("id") == best_variant_id
        best_selection = (
            selected_mechanical_candidate.get("artianAttachedSkillSelection")
            if selected_mechanical_candidate else {}
        ) or {}
        selected_weapon_node = (
            selected_mechanical_candidate.get("weapon") if selected_mechanical_candidate else {}
        ) or {}
        selected_restoration = (
            selected_weapon_node.get("restorationSelection")
            or (selected_weapon_node.get("artianSpec") or {}).get("restorationSelection")
            or restoration_selection
        ) or {}
        artian_attached_evaluation = {
            **attached_variant_info,
            "evaluatedPairs": evaluated_pairs,
            "selectedVariantId": best_variant_id,
            "selectedGroupSkill": best_selection.get("groupSkill"),
            "selectedSeriesSkill": best_selection.get("seriesSkill"),
            "selectedBranch": best_selection.get("branch"),
            "selectedPerformance": (selected_weapon_node.get("artianSpec") or {}).get("performance"),
            "selectedPlaystyle": best_selection.get("playstyle"),
            "selectedFocus": (selected_weapon_node.get("artianSpec") or {}).get("focus"),
            "selectedFinalCompositeScore": (
                selected_mechanical_candidate.get("finalCompositeScore")
                if selected_mechanical_candidate else None
            ),
            "selectedSetScore": (
                selected_mechanical_candidate.get("setScore")
                if selected_mechanical_candidate else None
            ),
            "selectedFinalSkillScore": (
                selected_mechanical_candidate.get("finalSkillScore")
                if selected_mechanical_candidate else None
            ),
            "restoration": {
                **{
                    k: v for k, v in selected_restoration.items()
                    if k != "evaluated"
                },
                "evaluatedCount": len(selected_restoration.get("evaluated") or []),
                "evaluatedCandidates": [
                    {
                        "variantId": item.get("variantId"),
                        "score": item.get("score"),
                        "legal": item.get("legal"),
                        "status": item.get("status"),
                    }
                    for item in selected_restoration.get("evaluated") or []
                ],
            },
            "restorationSelections": [
                {
                    **{k: v for k, v in selection.items() if k != "evaluated"},
                    "evaluatedCount": len(selection.get("evaluated") or []),
                }
                for selection in restoration_selections
            ],
            "scoringNote": (
                "同一批防具/护石/孔位下分别按武器附加技能计算实际 bonusCounts→套装技能、"
                "必带缺口、preferred/playstyle 加权技能分与防御/孔位；综合分最高者为 rank 1。"
                "compare 阶段用未装珠子前分数，最终候选再用余孔装箱后的 finalCompositeScore 排序。"
                "所有自动附加技能与动态复原词条均为 inferred 模板，不是实机鉴定。"
            ),
        }
        if selected_mechanical_candidate:
            warnings.append(
                "ARTIAN_ATTACHED_SKILL_SELECTED: rank 1 机械附加技能 pair = "
                f"groupSkill「{best_selection.get('groupSkill')}」+ seriesSkill「{best_selection.get('seriesSkill')}」"
                f"（variantId={best_variant_id}, finalCompositeScore={selected_mechanical_candidate.get('finalCompositeScore')}, "
                f"setScore={selected_mechanical_candidate.get('setScore')}）；已保留各候选变体评估摘要。"
            )
        selected_ideal = ideal_by_variant.get(best_variant_id) or ideal_weapon_template
        if selected_ideal:
            selected_ideal["selectedVariantId"] = best_variant_id
            ideal_weapon_template = selected_ideal

    if _timing: print(f"[timing] post-sort {time.perf_counter()-_t4:.2f}s; total {time.perf_counter()-_t0:.2f}s", file=sys.stderr)
    if request.get("research"):
        research = validate_research(
            request["research"], skill_alias, selected_weapons,
            weapon_types, series_skills, warnings, series_by_id,
        )
        if research.get("artianClaims"):
            draft_template = merge_artian_template_patches(
                artian_templates, research["artianClaims"],
            )
            research["artianTemplateDraft"] = draft_template
            research["artianTemplateDraftNote"] = (
                "这是网页研究合并出的内存草稿，未写入 data/artian_build_templates.json；"
                "需人工复核来源、数值、版本和实机证据后再保存。"
            )
            warnings.append(
                "ARTIAN_WEB_RESEARCH_DRAFTED: 已把网页机械词条说法整理为模板补丁草稿；"
                "未自动覆盖正式模板，也未把网页套装贡献视为已验证计数。"
            )
    else:
        research = {"enabled": False, "sources": [], "claims": [], "artianClaims": []}

    if any((c.get("charm") or {}).get("slots") is None and c.get("charm") for c in candidates):
        warnings.append("CHARM_SLOTS_NOT_AVAILABLE: 固定生产护石表无 slots 字段；本次未把护石孔计入珠子装箱，导入后如需可手动补珠。")
    if charm_policy == "r8_random" and any((c.get("charm") or {}).get("isRandom") for c in candidates):
        warnings.append("R8_RANDOM_CHARM_INFERRED: 已默认使用 R8 盛世护石鉴定护石候选（技能池/孔模板严格校验，但理论组合不等于实机鉴定结果）；导入前请在游戏内核对护石。")
    if verify_dump:
        warnings.append("DUMP_CHECK_REQUESTED: 已请求核对游戏 dump；本 skill 默认不运行 dump，请另行提供 REFramework dump 后再核对，当前结果仍基于本地 mhdatalab 快照。")
    if any(c.get("decorationPlans") for c in candidates):
        warnings.append("DECORATIONS_INFERRED: 已枚举珠子装箱方案；属于模板候选，导入前请备份存档并在空槽预览。")
    if any(c.get("seriesValidation", {}).get("setBonuses") for c in candidates):
        warnings.append("SERIES_BONUS_VALIDATED: 套装/组合技能已按本地阈值计算；实际发动以游戏内显示为准。")
    if not request.get("research"):
        warnings.append("WEB_RESEARCH_SKIPPED: 本次未联网补充攻略；已直接按内置表/策略生成，联网研究为可选。")
    artian_ideal = ideal_weapon_template
    if mechanical_weapon:
        warnings.append(
            "ARTIAN_TEMPLATE_SEED_USED: 已使用内置巨戟机械理想模板生成 mod v4.7 `artian` 字段"
            "（真实基底名/数据库 id/weaponTypeId/3×3 孔位）；词条为模板目标，不是实机随机鉴定记录。"
        )
    elif request.get("artian"):
        warnings.append(
            "ARTIAN_TEMPLATE_SEED_USED: 已按请求中的机械武器目标模板检查生产/复原词条与性能类型；"
            "机械模板输出为结构化目标。"
        )
        if artian_mode == "confirmed_instance" and not any(w.get("artian") for w in selected_weapons):
            warnings.append("ARTIAN_INSTANCE_MISSING: 请求了 confirmed_instance，但本次候选没有可用的机械实例覆盖；请检查 artian_weapon_overrides.json。")
    elif stage in {"endgame", "final"}:
        warnings.append(
            "GOG_ARTIAN_TEMPLATE_NOT_USED: 本次未使用默认巨戟机械模板"
            "（已指定武器/关闭 preferMechanical/仅过渡装，或缺少 weaponType）。"
        )

    # Attach after research validation so review payloads can emit the
    # complete mech/Artian weapon node.
    request["_artianIdealTemplate"] = artian_ideal
    request["_evaluatedBranches"] = evaluated_branches

    result = {
        "format": "mhwilds-loadout-search-test",
        "version": SKILL_VERSION,
        "ready_to_import": bool(candidates),
        "export_required": True,
        "export_note": "将任一 review JSON 交给 build_loadout_json.py 即可导出 mod v4.7 可导入的 wilds-mod-loadout-1 JSON；无需 REFramework dump。",
        "query": request.get("query"),
        "filters": {
            "weaponTypeKey": weapon_type,
            "weaponTypeInput": request.get("weaponTypeKey") or request.get("weaponType"),
            "element": element,
            "playstyle": combat_plan.get("playstyle"),
            "ammoType": combat_plan.get("ammoType"),
            "artianBranchPlan": {
                "branches": combat_plan.get("branches"),
                "source": combat_plan.get("source"),
                "focus": combat_plan.get("focus"),
                "policyBranch": combat_plan.get("policyBranch"),
                "ambiguous": combat_plan.get("ambiguous"),
            },
            "evaluatedBranches": evaluated_branches,
            "branchSearchConfigs": {
                b: {
                    "requiredSkills": cfg["required"],
                    "preferredSkills": cfg["preferred"],
                    "charmCandidateCount": len(cfg["charms"]),
                    "charmPolicy": cfg["charm_policy"],
                    "setRuleCount": len(cfg["set_rules"]),
                    "policyUsed": cfg["policy_used"],
                }
                for b, cfg in branch_configs.items()
            },
            "stage": request.get("stage", "endgame"),
            "includeNonFinal": include_non_final,
            "requiredSkills": required,
            "preferredSkills": preferred,
            "forbiddenSkills": sorted(forbidden),
            "policyUsed": policy_used,
            "constraints": constraints,
            "charmPolicy": charm_policy,
            "setBonusWeight": set_bonus_weight,
            "searchMode": search_mode,
            "verifyDump": verify_dump,
            "playstyleJewelPriority": "playstyle_jewel_priority.json",
            "skillWeightsApplied": True,
            "skillWeightTop": sorted(
                skill_weights.items(), key=lambda kv: (-kv[1], kv[0]),
            )[:12],
            "artianAttachedSkillSelection": {
                "selectionMode": attached_variant_info.get("selectionMode"),
                "maxVariants": attached_variant_info.get("maxVariants"),
                "poolSize": attached_variant_info.get("poolSize"),
                "branches": attached_variant_info.get("branches"),
            } if attached_variant_info else None,
            "defaultMechanical": mechanical_default,
        },
        "counts": {
            "weaponsMatched": len({w.get("id") for w in selected_weapons}),
            "weaponsScanned": len(weapons),
            "mechanicalVariantsGenerated": len(mechanical_weapons),
            "artianAttachedSkillVariantsEvaluated": len(variant_best_scores),
            "armorCharmStates": sum(len(pool) for pool in branch_armor_pools.values()),
            "evaluatedWeaponArmorStates": evaluated_states,
            "charmsEvaluated": sum(len(cfg["charms"]) for cfg in branch_configs.values()),
            "evaluatedBranches": len(evaluated_branches),
            "candidates": len(candidates),
        },
        "weapons": [],
        "candidates": candidates,
        "artianAttachedSkillEvaluation": artian_attached_evaluation,
        "artianIdealTemplate": artian_ideal,
        "research": research,
        "warnings": sorted(set(warnings)),
        "limitations": [
            "搜索结果只做本地只读组合计算，不写入存档、不调用 WildsLoadouts。",
            "套装/组合技能已按 mhdatalab 阈值和 skills.json 交叉计算；实际发动以游戏内显示为准。",
            "珠子装箱是按缺口、孔位和数据库珠子枚举的模板候选；导入前请备份存档并在空槽预览。",
            "固定护石无孔位字段；随机护石技能编码未完全解码，不能自动生成具体随机护石。",
            "巨戟机械武器使用内置理想模板（真实基底名/快照 id/weaponTypeId/3×3 孔位 + mod artian 字段），不是实机随机鉴定结果。",
            "机械附加技能与复原词条按玩法/弹种/激化分支选择：element 仅作属性标签；无法唯一判定分支时同时评估物理与属性候选，并以完整配装综合分选优。自动结果均为 inferred 模板，导入前需在游戏内重抽核对 groupSkill/seriesSkill 与词条。",
            "复原词条从对应玩法分支的合法候选池动态评分选择（EX≤2、分类总数上限逐条校验），不是实机随机鉴定结果。",
            "未提供技能且武器类型没有内置策略时，排序只代表数值/孔位/防御启发式，不代表官方毕业配装。",
        ],
    }
    seen_weapon_ids: set[Any] = set()
    for candidate in candidates:
        weapon_node = candidate.get("weapon") or {}
        weapon_db_id = weapon_node.get("id")
        if weapon_db_id in seen_weapon_ids:
            continue
        seen_weapon_ids.add(weapon_db_id)
        spec = weapon_node.get("artianSpec") or {}
        result["weapons"].append({
            "id": weapon_db_id,
            "name": weapon_node.get("name"),
            "rarity": weapon_node.get("rarity"),
            "weaponTypeKey": weapon_node.get("weaponTypeKey"),
            "weaponTypeId": weapon_node.get("weaponTypeId"),
            "isMechanicalDefault": bool(weapon_node.get("isMechanicalDefault")),
            "variantId": weapon_node.get("variantId"),
            "groupSkill": spec.get("groupSkill"),
            "seriesSkill": spec.get("seriesSkill"),
            "reinforcement": spec.get("reinforcement"),
            "attack": weapon_node.get("attack"),
            "affinity": weapon_node.get("affinity"),
            "element": weapon_node.get("element") or [],
            "slots": weapon_node.get("slots") or [],
            "skills": weapon_node.get("skills") or [],
            "isFinal": weapon_node.get("isFinal"),
        })

    if display_lang == "en":
        result = translate_obj(result, "en")
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {args.output}: {len(candidates)} candidates")
    else:
        print(text)

    if args.export_review_dir:
        review_dir = Path(args.export_review_dir)
        review_dir.mkdir(parents=True, exist_ok=True)
        review_candidates = candidates[: args.review_limit] if args.review_limit and args.review_limit > 0 else candidates
        for candidate in review_candidates:
            weapon_id = candidate.get("weapon", {}).get("id")
            path = review_dir / f"review_{candidate['rank']:02d}_{weapon_id}.json"
            review_payload = build_review_payload(candidate, request)
            if display_lang == "en":
                review_payload = translate_obj(review_payload, "en")
            path.write_text(
                json.dumps(review_payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        print(f"wrote {len(review_candidates)} review files to {review_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
