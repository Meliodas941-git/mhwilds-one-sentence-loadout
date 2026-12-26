# 联网研究与本地验证边界（测试版）

## 1. Agent 可以先联网，但不能把网页直接当成可导入方案

当用户提出“某属性武器终盘配装”“某武器怎么配”等目标驱动需求时，Agent 可以：

1. 先检索当前版本的配装思路、武器候选、技能优先级和常见珠子。
2. 把来源 URL、页面标题、原始说法和技能/武器名称整理到请求的 `research.sources` 与 `research.webClaims`。
3. 运行 `scripts/build_loadout_search.py`，用本地 mhdatalab 数据核对：
   - 武器类型、属性、稀有度、`isFinal`、面板、孔位、武器技能；
   - 防具名称、部位、技能等级、孔位、防御；
   - 固定护石技能；
   - 技能是否存在、最高等级、是否超过上限；
   - 技能缺口和可用孔位。
4. 输出多套候选，并明确哪些来自网页建议、哪些已被本地数据验证、哪些只是模板化词条（不要求 dump）。

## 2. 证据等级

| 标记 | 含义 |
|---|---|
| `web_suggested` | 来自网页/社区/视频的配装思路，尚未被本地数据或实机验证 |
| `local_verified` | 名称、等级、孔位、ID 等已在本地 mhdatalab 表中匹配；不代表游戏内实例 ID 已验证 |
| `inferred` | Agent 根据规则、属性克制或经验推断，需要用户确认 |
| `needs_game_check` | 需要 REFramework dump、截图、实机装备箱或存档检查 |

## 2.1 机械武器词条研究结构

Agent 联网研究巨戟变异/Artian 机械武器时，不要只把“属性增强、属性激化”等词写成普通技能名。应把结构化说法放入 `research.webClaims[].artian`：

```json
{
  "sourceUrl": "https://example.test/artian",
  "weaponType": "太刀",
  "branch": "elemental",
  "claim": "龙属性机械太刀优先属性增强、属性强化EX、龙属性类型和属性激化类型。",
  "productionBonuses": {
    "属性增强": 20,
    "基础攻击力增强": 15
  },
  "restorationBonuses": {
    "属性强化EX": 50,
    "会心率强化EX": 10
  },
  "performanceTypes": ["龙属性类型", "属性激化类型"],
  "setContributions": [
    {"name": "黑蚀龙之力", "pieces": 1, "countingPolicy": "unverified"}
  ]
}
```

搜索器会：

- 把中文词条名归一化为 `elementBoost`、`attackBoost`、`elementBoostEx`、`affinityBoostEx` 等内部字段；
- 把“龙属性类型/属性激化类型”归一化为 `dragon`、`elementActivation`；
- 校验套装名和 `skillId`；
- 生成 `research.artianClaims` 和 `research.artianTemplateDraft`。

`artianTemplateDraft` 只是内存中的合并草稿，不会自动覆盖 `data/artian_build_templates.json`。网页数值默认是软偏好；只有 `required=true` 且经人工复核后，才应作为硬过滤条件。

用户没有武器详情图时，**0.5.4-test.12 默认终盘流程会自动走玩法分支驱动的动态机械模板**（playstyle/ammoType/focus/技能/查询推断分支；无法判定时物理/属性各分支独立跑护石、防具/孔位、装饰珠、复原词条与机械 pair 全流程，再按完整配装综合分选优，并输出 activatedBonuses/overCap 审计摘要），无需再显式写 `artian`。也可显式指定：

```json
{
  "artian": {
    "mode": "ideal_template",
    "generateIdealTemplate": true,
    "weaponClass": "gogmazios_artian"
  }
}
```

搜索器会按 `weaponType` 和属性/异常分支输出 `artianIdealTemplate` 与可直接导出的武器节点，包含：

- 真实数据库基底 `name`、`id`、`weaponTypeId`、`slots=[3,3,3]`；
- mod v4.7 `artian.performance`（如 `"龙属性类型 · 属性激化类型"`）、`production`（3 项）、`reinforcement`（5 项，按玩法分支从 `restorationVariants` 动态评分）、`groupSkill`（组合技能，如霸主之魂）、`seriesSkill`（系列技能，如黑蚀龙之力/巨戟龙的默示录）、`branch/focus/playstyle`（test.10 玩法分支审计字段）、`inferred=true`；自动附加技能候选见 `data/artian_attached_skills.json`；element 只作标签，不单独决定分支；
- 搜索用数值映射（不折算成普通技能点）；
- 未验证套装贡献边界（不把武器擅自计入套装件数）。

该模式生成的是“结构化理想模板 + 真实基底记录”，可直接导出导入文件；`inferred=true` 必须保留，不得声称是实机随机鉴定记录或已实机验证全部 14 类随机词条。

网页称机械武器计入套装件数时，即使套装名已在本地匹配，也仍保持 `countingPolicy=unverified`。只有用户提供截图、实机确认或手动覆盖 `artian_weapon_overrides.json` 后，才把套装计数作为已验证内容。

## 3. 必须告知用户的情况

- 网页说法与本地数据冲突：列出冲突项，不要静默覆盖。
- 技能名无法匹配：保留原始网页写法并警告 `WEB_CLAIM_SKILL_UNRESOLVED`。
- 武器名无法匹配：警告 `WEB_CLAIM_WEAPON_UNRESOLVED`，不要猜成另一件武器。
- 网页只给了技能名但没有珠子/护石/孔位：明确说明“技能方向已记录，但孔位和珠子方案未验证”。
- 固定护石没有孔位字段：不能假设护石可以插珠；若用户提供护石截图或 dump，再核对。
- 随机护石规则未完全解码：不能声称可以生成某个随机护石成品。
- 套装/组合技能的件数与技能名以本地 mhdatalab 派生表为准；网页归纳的流派和套装偏好只进入 `skill_policies.json` 的启发式权重，会输出 `POLICY_SET_SEED_USED`，不是已实测结论。策略里无法匹配的套装会输出 `POLICY_SET_UNRESOLVED`，不要当作已生效。

## 4. 禁止事项

- 不要因为网页推荐就擅自覆盖用户的硬约束或已确认实例。
- 不要把 mhdatalab 快照 ID 说成实机已验证实例 ID；本地快照校验通过用 `DATABASE_SNAPSHOT_CHECKED` 表述，不要求 dump。
- 不要在未确认武器、防具、护石和珠子来源时调用 WildsLoadouts 或写存档。
- 不要把社区配装的“毕业”“必带”表述当成游戏强制规则；应区分硬约束、偏好和可选生存技能。
- 不要把攻略里的套装件数直接照搬成结果：默认机械模板不把武器擅自计入套装件数，输出会保留 `ARTIAN_WEAPON_SET_CONTRIBUTION_UNVERIFIED` 边界。

## 5. 建议的联网检索词

- `怪物猎人荒野 龙属性 双刀 配装`
- `MH Wilds dragon dual blades build`
- `怪物猎人荒野 双刀 属性会心 龙属性攻击强化`
- 具体武器名 + `配装` / `build`

检索结果只用于发现候选和技能优先级；最终候选必须由本地搜索器计算，并由用户确认。

## 6. 最新配装 3–5 套多选与确认闸门（test.17）

- 用户说“找最新配装 / 最近热门配装 / 给我 3 套或 5 套选”时，Agent 先检索近期分享：默认最近 30 天；不足 3 套不同流派时放宽到 90 天并注明。必须记录真实 `source.url`、`published`（未知写 `"unknown"`，不得编造）与检索日期 `researchedAt`。
- 整理成 3–5 套核心装备/技能思路不同的方案，写入 bundle 的 `options`，每套的 `request` 走正常本地搜索流程。分享只作为方向参考：珠子、护石、机械词条必须由本地快照搜索/校验补齐，不得声称逐件复刻或把 `inferred` 模板说成实机鉴定。
- 用 `scripts/build_loadout_options.py --propose-only` 一次并行生成候选（`options.json` / `options_summary.md` / review JSON）；逐套向用户列出完整生效技能（按技能上限封顶），等待用户调整或明确确认。单套请求也使用 `--min-options 1 --propose-only`。
- 用户明确选择第 N 套并确认后，才用 `--pack-dir <pack> --select N --confirmed --confirmation-note "<确认内容>" --output <path>` 从 review 导出并复验；未带 `--confirmed` 不得交付最终 JSON。若仍不足要求数量的有效/不重复方案，调整 request 重跑，不展示无效方案。
