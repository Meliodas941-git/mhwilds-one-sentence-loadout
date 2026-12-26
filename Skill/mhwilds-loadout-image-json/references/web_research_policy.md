# 联网研究与本地验证边界（测试版）

## 1. Agent 默认先联网速搜候选，但不能把网页直接当成可导入方案

当用户提出“某属性武器终盘配装”“某武器怎么配”“来两套某武器配装”等需求时：

1. **默认先网页速搜候选（快）**：用 Agent 搜索工具并行发起 2–4 个 query（中文 + 英文/日文），最多 2 轮、只读摘要；凑够用户要求套数（默认 3、最多 5，要 2 套给 2 套）立即停止，直接输出方案名、来源（平台/标题/日期/链接）、武器/属性、套装/护石方向与网页可见核心技能；缺失标“网页未列/待本地补全”，禁止编造。此阶段不运行本地搜索/构建脚本、不导出 JSON。
2. **用户选定或指定/修改技能后才本地补全**：把选定方向/修改要求、来源 URL、页面标题、原始说法和技能/武器名称整理到请求的 `research.sources` 与 `research.webClaims`。
3. 运行 `scripts/build_loadout_search.py`（或 `build_loadout_options.py --propose-only`），用本地 mhdatalab 数据核对并补全：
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

检索结果在默认流程中可直接作为“网页速览候选”输出：用户选定或指定/修改技能后，完整候选必须由本地搜索器补全计算并校验；用户选定某套即视为确认，直接校验并导出到 Mod 读取目录 `reframework\data\WildsLoadouts`，不再二次确认。

## 6. 默认网页速搜候选 + 本地补全、选定即导出（v5.1.0 行为修订，不改版本号）

- **默认网页速搜候选**：用户只给武器/套数或说“最新/近期/热门配装”时，Agent 并行速搜最近 30 天分享（不足目标套数可放宽 90 天并注明），最多 2 轮只读摘要，凑够即停。直接输出网页速览候选：真实来源（平台/标题/URL/日期，未知写“未知/未提供”，不得编造）、武器/属性、套装/护石与可见核心技能，缺失标“待本地补全”。此阶段不跑本地脚本、不导出 JSON，也不得声称逐件复刻或已通过本地校验。
  - 候选说明结尾固定口径（中英按提问语言）：
    - 中文：你选第1套或第2套，或者直接说“第1套加/去掉某技能”“改成其他属性”，我再走本地快照补全生成完整技能表并校验，直接导出 JSON 到 Mod 读取目录 `reframework\data\WildsLoadouts`。
    - English: Pick option 1 or 2, or say “remove X from option 1” / “change the element”; I’ll complete it with the local snapshot, validate it, and export the JSON directly to the mod read directory `reframework\data\WildsLoadouts`.
- **用户选定网页候选 = 确认，直接补全并导出**：用户说“要第 N 套/按这套/第一套/option N”后，整理成单套（或多套）bundle，每套带真实 `source` 与 request，用 `scripts/build_loadout_options.py --propose-only`（单套 `--min-options 1`，多套按用户要求套数设置 `--min-options`）完成本地补全与 review，随即用 `--pack-dir <pack> --select N --confirmed --output <Mod读取目录>/<文件名>.json` 从 review 导出并复验（`--confirmed` 表示用户选择即确认，由 Agent 自动传入），不再二次追问确认。分享只作为方向参考：珠子、护石、机械词条由本地快照搜索/校验补齐，`inferred` 模板不得说成实机鉴定。
- **用户指定/修改技能需求**：直接给技能/属性/护石要求或要求修改某套候选时，用 `build_loadout_options.py --propose-only` 生成并逐套列出完整生效技能与警告，等待用户选择；用户回复“第 N 套/就这套/确认”后，按上一条直接导出并校验到 Mod 读取目录，不再二次确认。
- **目标目录**：Mod 读取目录 `reframework\data\WildsLoadouts`。当前环境可直接访问用户目录时直接写入；若处于隔离环境，先完成导出校验，再同步/告知最终文件与目标路径。脚本仍保留 `--confirmed` 防误导出闸门，但 Agent 在用户选定/确认后自动传入。若不足要求数量的有效/不重复方案，调整 request 重跑，不展示无效方案。
