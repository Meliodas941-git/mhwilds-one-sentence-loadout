# mhwilds-loadout-image-json · v5.1.0

作者：@Meliodas哒

《怪物猎人：荒野》配装 JSON 生成 Skill（配合 **WildsLoadoutsManager v5.0** 使用（JSON 仍为 `wilds-mod-loadout-1` 格式，并自动附带原生 ID，支持中文/英文及其他游戏界面语言））。

## 免责声明（请先阅读）

- 本 Skill 只生成、校验并导出配装 JSON，**不会直接写入游戏存档，也不会修改游戏进程**。
- 但如果你使用 WildsLoadoutsManager 或其他工具把生成的 JSON 写入游戏，**写入存档属于修改存档行为**；该行为可能违反游戏服务条款，并存在**封号风险**。
- 本 Skill 生成的装备、技能、珠子与护石数据均限制在游戏正常合法范围内，**不提供非法数值或超出游戏规则的装备**；即使 JSON 被手动改动，**非法装备也无法通过 Wilds Loadouts Manager 的写入前校验，会被拒绝写入**。但“装备数据合法”不等于“修改存档行为被官方允许”。
- 写入前请**自行备份存档**，优先使用空槽位导入并在游戏内预览确认。因使用本工具造成的存档损坏、账号处罚或其他损失，由使用者自行承担。
- 若你不同意自行备份存档并承担修改存档的风险，请不要导入生成的 JSON。

## 简介

- **默认先网上速搜候选（v5.1.0 行为修订，不改版本号）**：用户只说武器类型/套数（如“来两套盾斧配装”）或说“最新/近期/热门配装”时，Agent 先用搜索工具并行速搜最近 30 天分享，直接输出网页速览候选（方案名、来源、武器/属性、套装/技能方向）；网页阶段不跑本地脚本、不导出 JSON，只读摘要、最多 2 轮，凑够候选立即停。候选项结尾中英统一为“选第 N 套/按这套，或说明要改的技能 → 本地快照补全、校验并直接导出 JSON 到 Mod 读取目录 `reframework\data\WildsLoadouts`”。
- **选定即导出（v5.1.0 体验修订）**：用户从网页候选或本地候选中选定第 N 套（“要第1套/按这套/option 1”）即视为确认；Agent 直接本地补全、校验并导出到 Mod 读取目录 `reframework\data\WildsLoadouts`，不再二次询问确认。用户提出具体技能/修改要求的首次本地补全会先展示完整候选，收到选择后直接导出。
- **首次先候选（v5.0.0 保留）**：无论“生成太刀配装”“来个双刀配装”还是“给我 3–5 套”，第一次回复都不直接交付最终 JSON；只给武器/套数时默认先网页速搜输出候选（见上条），用户选定或指定/修改技能后才本地补全。
- **原生 ID、多语言无关（v5.1.0）**：导出 JSON 自动带 `nativeIdSchema: "mhwilds-native-id-1"`。Mod 按游戏原生枚举 ID 绑定武器（`weaponTypeId+nativeId`）、防具（`nativeSeriesId+nativePartId`）、固定护石（`nativeTypeId+nativeLevel`）、随机护石（`skillRefs`）、珠子（`decoIds`）和机械词条（`performanceType/elementKey/artianSkillType/groupSkillId/seriesSkillId/productionIds/reinforcementIds`）；中文、英文或其他语言客户端都不再用本地化名称做匹配键。旧 v5.0.0 名称型 JSON 保留兼容回退。搜索请求也支持 `weaponTypeId` 与 `requiredSkills` 的 `{nativeId, level}`/裸整数 ID。
- **英文提问全英文显示（v5.1.0）**：英文请求（bundle/request 写 `"language": "en"` 或命令加 `--lang en`）的候选汇总、review 和导出 JSON 中，武器/防具/护石/珠子/技能/套装技能/机械词条显示名全部英文；请求里可直接用 `Long Sword`、`Dual Blades`、`Weakness Exploit`、`Critical Boost` 等英文名。中文请求默认中文，内部仍用中文规范键与原生 ID 搜索/校验/写入；`validate_loadout.py` 同时接受中英文显示名。英文候选说明同样写明选定后直接校验并导出到 `reframework\data\WildsLoadouts`。
- **终盘默认机械毕业**：说“太刀终盘毕业 / 龙属性双刀终盘 / 带弱特3超心3的毕业装”，默认优先生成**巨戟机械武器理想模板**（14 类真实基底名 + `weaponTypeId` + 3×3 孔位 + mod v4.7 `artian` 字段），常规固定武器作为对照。
- **选择后直接导出 JSON**：本地只读搜索 → 候选 review/技能摘要 → 用户选定/确认 → 导出 `wilds-mod-loadout-1` 到 Mod 读取目录 `reframework\data\WildsLoadouts` → 校验通过后交付；**不要求、不触发 REFramework dump**。默认 `searchMode="fast"`，终盘机械搜索为秒级（单分支默认 4 个变体约 4–5 秒；双分支最多 8 个变体）；`searchMode="thorough"` 可恢复完整候选宽度。
- **可指定技能**：`requiredSkills` 硬需求、`preferredSkills` 偏好、`forbiddenSkills` 排除；也可显式指定机械词条、护石路线与套装权重。未指定时自动套用 14 类武器启发式策略。
- **权重不是官方唯一答案，可自行改进**：`data/skill_policies.json` 与 `data/playstyle_jewel_priority.json` 中的技能顺序、权重、套装偏好和冲突/绑定规则都是可编辑启发式。使用者或 Agent 可按自己的打法、怪物和舒适度直接改权重表，再跑 `tests/` 回归；单次请求优先用请求字段覆盖，长期规则再改数据表。
- **技能相性与太刀基础（test.15）**：`skillRules` 声明「巧击 ↔ 怨恨」互斥（默认保留怨恨并排除巧击），「怨恨 → 逆袭」作为绑定偏好；太刀物理/属性策略把**纳刀术 3**设为必出；双刀、操虫棍、弓把**体术/跑者**放在低优先级舒适偏好，输出技能满足后优先用于舒适余孔；这些武器不再用纳刀术作舒适填充。
- **默认 R8 鉴定护石（B 方案）**：默认 `charmPolicy="r8_random"`，按 `data/random_charm_rules.json` 严格枚举/校验 R8 盛世护石技能池与孔模板（3 个 1 级孔 = 武器1 + 防具1 + 防具1），护石技能与孔位共同参与配装；固定生产护石兜底 `charmPolicy="highest_production"`。
- **余孔按打法补满**：必带缺口满足后，所有剩余合法孔按 `data/playstyle_jewel_priority.json` 的当前武器玩法分支优先级填充：**核心输出 → 次级输出 → 舒适 → 生存**，且不超技能上限；分支同样优先进 `playstyle/ammoType/focus` 推断。
- **套装权重可调**：`set_bonus_weight`（0–3，默认 1.0）进入束搜索和候选评分；机械武器 `groupSkill`（组合技能，如霸主之魂）/ `seriesSkill`（系列技能，如黑蚀龙之力、巨戟龙的默示录）各按 1 件计入套装搜索。
- **机械附加技能动态选择**：`data/artian_attached_skills.json` 仍按 14 类武器 × 物理/属性维护候选池，但分支由玩法/弹种/激化解析（无法判定时两池都评估）；每个分支取前 4 个合法 pair（`artian.maxAttachedSkillVariants` 可调 1–8），复用同一批防具/护石/孔位分别计算实际套装发动、必带缺口、加权技能分与余孔输出，按 `finalCompositeScore` 取最高者为 rank 1；显式指定 pair 时强制使用并校验分类。
- **复原词条按分支动态评分**：`data/artian_mechanical_bases.json` 的 `restorationVariants` 支持 EX+Ⅲ 混合与属性 EX 堆叠，逐条校验 EX≤2 与分类总数上限，再按分支选池、近战/弓/弩权重评分；按游戏实机 Artian Bonus 原名表限定可用等级：属性强化仅 Ⅰ/Ⅱ/EX，锋利度/装填强化仅 Ⅰ/EX（不存在属性强化Ⅲ、锋利度/装填强化Ⅱ/Ⅲ），候选与显式输入、validator 均按 `restorationRules.gradeWhitelist` 校验；物理近战与物理弩不再因为带异常/属性标签而落到属性强化池；显式 `reinforcement` 仍可强制覆盖。
- **装饰珠枚举剪枝（test.11/test.12）**：`scripts/enumerate_decorations.py` 的 `search()` 只展开对当前技能缺口有正贡献的珠子并预计算技能映射；test.12 进一步合并等价候选并按孔级/缺口增益/无关技能做支配剪枝，纯防具孔辅助珠/大量无关可选珠不会耗尽节点、误报「硬缺口无法覆盖」；独立 CLI 也透传 `slotTypes`，避免武器珠进入防具孔。
- **test.12 可审计性与分支独立搜索**：候选与 review 输出 `activatedBonuses`（实际发动的系列/组合技能、阈值、贡献件及机械武器标记）与 `overCap`/`overCapPenalty`（有效技能分封顶、溢出每级扣 15 分）；分支不明确时物理/属性各自独立生成护石、套装规则、防具池与珠子配置后再按完整配装综合分选优，输出 `evaluatedBranches`/`branchSearchConfigs`；查询词库新增校服、速射、刚射、通常弹流、贯通流、怨恨流、拔刀流。
- **默认副武器与主副冲突保护（test.14）**：未指定副武器时，物理配装默认 `slotIndex=7` **护锁刃笛·加拉哈德**（`攻击珠Ⅲ【3】/超心珠Ⅲ【3】/攻击珠【1】`）；属性配装默认 **断崖金属风琴**（冰50，`鼓笛·攻击珠【3】/攻击珠Ⅱ【2】/攻击珠【1】`）；主武器撞名时按候选链换下一把不冲突的笛。显式 `subWeapon` 与主武器完全相同会自动替换；**同基底 Artian 但不同属性允许作为副武器**（如 龙属性+火属性 永别破镜之钥）。`subWeaponPreference:"different_element"` 默认把主武器同基底复制为下一属性（火→水→雷→冰→龙→火，`subWeaponElement` 可指定），镜像主武器孔位/珠子并把属性珠（含组合珠）替换为副武器属性珠；显式同基底不同属性副武器也会自动替换错误属性珠；显式非笛副武器按自身属性补属性珠；副武器传入的防具珠/超孔珠会被剔除并补为合法武器珠。`validate_loadout.py` 的 `SUBWEAPON_DUPLICATES_MAIN` 仅拦截同名且同属性或同 id/类型；可 `subWeaponPolicy:"none"` 关闭默认；副武器技能不计入主技能合计。
- **终盘限界突破孔位（test.14）**：`data/armor.json` 派生 `slotsTranscended`（R5 前 3 槽、R6 前 2 槽各 +1，封顶 3/缺槽补 Lv1，R7/R8 不变）；终盘搜索按突破孔位配装，`validate_loadout.py` 同时接受基础孔位与突破孔位；要基础孔位可传 `transcendArmor: false`。
- **可定制的权重与边界（test.15 提醒）**：默认技能顺序和套装权重是基于当前快照的**启发式**，会随版本、怪物和打法变化；发现不合适的组合时，使用者或 Agent 应优先用 `requiredSkills` / `preferredSkills` / `forbiddenSkills` 精确指定，再考虑调整 `skill_policies.json` / `playstyle_jewel_priority.json` 的权重或 `skillRules` 的互斥/绑定表。任何自动生成的配装都应结合实机护石、机械词条与个人手感复核。
- **支持截图/手动配装**：仍保留截图识别、珠子候选枚举、护石/孔位核对与校验链路（手动导出也会默认补副武器笛子）。
- **诚实标注边界**：`artian.inferred=true` 表示模板化词条/自动候选评分，不是实机随机鉴定记录；R8 护石是技能池/孔模板枚举的理论合法组合；默认不 dump，数据表随游戏更新由用户手动刷新。

## 数据来源、署名与离线校验

- 数据来源：**B站 UP主「微笑の星灵」** 维护的猎人工坊 **mhdatalab**。
  - mhdatalab 配装器：https://mhdatalab.com/wilds/set-builder
  - 数据基址：https://mhdatalab.com/db/wilds/
- **英文显示名**：`data/display_names_en.json` 对齐自 **MH Wilds API（https://wilds.mhdb.io，mhdb-wilds-data）** 的中英文装备/技能名；仅用于显示，不改变数值快照、规则或校验；机械词条英文采用游戏/社区通用术语。
- **配装校验不依赖某个网页，也不联网**：由 Skill 内自带的本地脚本 `scripts/validate_loadout.py` 对照随 Skill 打包在 `data/` 里的本地快照数据做离线校验。
- Skill 的本地脚本不自动联网：默认网页候选由 Agent 的搜索工具完成（只读公开摘要）；本地搜索、导出与校验脚本不联网，只有用户主动运行 `scripts/fetch_mhdatalab_data.py` 刷新快照时才会联网。
- 感谢 B站 UP主「微笑の星灵」和猎人工坊 mhdatalab；完整声明、条款与再分发说明见 `NOTICE.md`。

## 安装（通用 Agent Skill）

把 `mhwilds-loadout-image-json/` 整个目录放进任一支持 Agent Skills 的 Agent 技能目录即可（目录内必须有 `SKILL.md`，`scripts/`、`data/`、`tests/`、`examples/`、`templates/` 保持相对位置）：

- 豆包 / 本地 Agent：`.../.doubao/agent_mode/workspace/.user_skills/`
- WorkBuddy 等其他 Agent：放入该产品的自定义 skills 目录（或直接导入 zip 包）
- 无需安装依赖；需要系统 Python 3.10+（只用标准库）
- 不依赖豆包专有工具；脚本是纯本地命令行

> 给其他 Agent 做安装测试时，不要预先替它安装/复制到它的技能目录；让它自己从 zip 安装后运行。

## 直接使用（推荐）

在 skill 目录下运行：

```bash
# 1. 搜索并生成候选 review（不直接交付最终 JSON）
python scripts/build_loadout_search.py examples/request_endgame_ls_mechanical.json \
  --output out/search.json --export-review-dir out/review

# 2. 向用户展示技能/装备方向；用户选定候选或明确确认后，从 rank 1 review 导出到 Mod 读取目录
python scripts/build_loadout_json.py out/review/review_01_91.json out/01_太刀终盘毕业.json

# 3. 校验（ok=true 且 errors=[] 才交付）
python scripts/validate_loadout.py out/01_太刀终盘毕业.json
```

默认先由 Agent 网页速搜输出候选；用户选定某套即视为确认，直接本地补全、校验并导出到 Mod 读取目录 `reframework\data\WildsLoadouts`；用户指定/修改技能时才先用 `build_loadout_options.py --propose-only` 做本地补全（单套加 `--min-options 1`），展示完整候选，收到用户选择后再直接导出。候选阶段未选定/确认时不要执行最终导出。

请求示例：

```json
{
  "query": "龙属性双刀终盘毕业",
  "weaponType": "双刀",
  "element": "龙",
  "playstyle": "elemental",
  "stage": "endgame",
  "requiredSkills": [
    {"name": "弱点特效", "level": 3},
    {"name": "超会心", "level": 3}
  ],
  "preferredSkills": ["连击"],
  "charmPolicy": "r8_random",
  "set_bonus_weight": 1.0,
  "constraints": {"maxCandidates": 3, "maxWeapons": 3, "maxCharms": 24, "maxDecorationPlans": 4}
}
```

默认快速档无需配置；想更全的备选可写 `{"searchMode": "thorough"}`（恢复 `maxCharms=24 / beamWidth=1200 / maxArmorStates=3000 / maxCandidates=12`），或进一步调小单项：`{"beamWidth": 150, "topPiecesPerPart": 8, "maxArmorStates": 200, "maxCharms": 3, "maxDecorationPlans": 1}`。

### 默认网页速搜候选 + 本地补全、选定即导出（v5.1.0 行为修订，不改版本号）

0. **默认先网页速搜候选（快）**：用户只给武器/套数或说“最新/近期/热门配装”时，Agent 并行发起 2–4 个搜索 query（中文 + 英文/日文），最多 2 轮、只读摘要，凑够目标套数（用户要 2 套给 2 套，未指定默认 3 套，最多 5 套）立即停；直接输出方案名、来源（平台/标题/日期/链接）、武器/属性、套装/护石与核心技能方向，缺失标“网页未列/待本地补全”。此阶段**不运行本地脚本、不导出 JSON**，不得编造日期、技能或珠子。未搜到可靠分享时说明情况，用户同意后再本地生成并标 `source: 本地生成`。
   - 候选说明结尾用固定口径（中英按提问语言）：
     - 中文：**你选第1套或第2套，或者直接说“第1套加/去掉某技能”“改成其他属性”，我再走本地快照补全生成完整技能表并校验，直接导出 JSON 到 Mod 读取目录 `reframework\data\WildsLoadouts`。**
     - English: **Pick option 1 or 2, or say “remove X from option 1” / “change the element”; I’ll complete it with the local snapshot, validate it, and export the JSON directly to the mod read directory `reframework\data\WildsLoadouts`.**（选项数量按实际候选调整）
1. **用户选定网页候选 = 确认，直接补全并导出；指定/修改技能才先本地展示**：把选定方向或修改后的技能要求整理成 bundle（每套可带 `source.platform/title/url/published` 与标准 `request`；参考网页来源原样保留，`note` 写“参考近期分享思路，本地快照补全/校验”）。单套请求写 1 个 option，并在构建时加 `--min-options 1`：

```json
{
  "query": "双刀两套近期配装",
  "researchedAt": "2026-12-26",
  "searchWindowDays": 30,
  "options": [
    {"name": "龙属性双刀 · 属性会心流", "source": {"platform": "B站", "title": "…", "url": "https://…", "published": "2026-12-24"}, "request": {"weaponType": "双刀", "element": "龙", "playstyle": "elemental", "stage": "endgame", "requiredSkills": [{"name": "弱点特效", "level": 5}]}},
    {"name": "物理双刀 · 校服流", "source": {"platform": "NGA", "title": "…", "url": "https://…", "published": "2026-12-20"}, "request": {"weaponType": "双刀", "playstyle": "physical", "stage": "endgame"}},
    {"name": "雷属性双刀 · 舒适生存向", "source": {"platform": "本地生成"}, "request": {"weaponType": "双刀", "element": "雷", "playstyle": "elemental", "stage": "endgame", "preferredSkills": ["体术", "跑者", "快吃"]}}
  ]
}
```

2. 本地补全阶段一次并行生成候选，但不导出最终 JSON（默认按方案数并行，最多 5 个 worker，一般无需手动 `--jobs`；多套按用户要求 2–5 套设置 `--min-options`）：

```bash
python scripts/build_loadout_options.py latest_bundle.json \
  --output-dir out/latest_pack \
  --propose-only
```

单套请求改为：

```bash
python scripts/build_loadout_options.py single_bundle.json \
  --output-dir out/single_pack \
  --min-options 1 \
  --propose-only
```

产物：`out/latest_pack/options.json`（机读汇总，含 `confirmationRequired`、`status=proposed`、`awaitingConfirmation`）、`options_summary.md`（每套编号 + 完整生效技能列表 + “选定即直接导出”说明）、`review/...json`。候选阶段不会生成最终导入 JSON。`ok: true` 且达到要求套数才可展示；重复核心装备会报 `DUPLICATE_OPTION_REMOVED`，不足套数需调整 request 重跑。若是用户已选定网页候选后生成，随即进入下一步直接导出；若是用户刚提出技能修改后的首次本地补全，则先展示完整候选，等用户选第 N 套/确认后再导出。

3. 用户选定/确认第 N 套后，直接导出并复验到 Mod 读取目录（`--confirmed` 表示“用户选择即确认”，由 Agent 自动传入，不再追问第二次确认）：

```bash
python scripts/build_loadout_options.py --pack-dir out/latest_pack \
  --select 2 \
  --confirmed \
  --confirmation-note "用户选择第2套，直接导出" \
  --output "<游戏/Mod根目录>/reframework/data/WildsLoadouts/02_龙属性双刀.json"
```

未带 `--confirmed` 时脚本仍会拒绝直接导出，用于保护候选阶段；用户选择后 Agent 自动带该参数。导出后会回写 `options.json` 的 `confirmed/status/json/sha256`，并从 review 生成最终 JSON；不会重新运行搜索。技能列表已按 `maxLevel` 封顶为实际生效等级；护石、机械附加技能与复原词条仍是模板候选，导入前请自行备份存档并在空槽预览。

### 常用开关

| 需求 | 写法 |
|---|---|
| 默认终盘机械（推荐） | 不写 `artian`，`stage="endgame"`，不指定具体武器 |
| 有属性/异常机械模板 | 传 `element`（如 `龙`/`dragon`）；仅作标签，建议同时写玩法/激化 |
| 指定玩法/弹种分支 | `playstyle: "normal"` / `"elemental"`，或 `ammoType: "通常弹"` / `"属性弹"`；中文别名均可 |
| 指定机械激化类型 | `artian: {focus: "攻击激化"}` / `"会心激化"` / `"属性激化"`（或 `attack/affinity/attribute`） |
| 强制机械候选分支 | `artian: {branch: "physical"}` 或 `"elemental"`（一般不必写；与 focus 冲突时告警并按显式 focus） |
| 指定必带技能 | `requiredSkills: [{"name":"弱点特效","level":3},{"name":"纳刀术","level":3}]` |
| 指定偏好技能 | `preferredSkills: ["怨恨","逆袭","体术"]`（软偏好，不强制） |
| 排除技能 | `forbiddenSkills: ["巧击"]`（防具/护石/珠子都不会再引入） |
| 指定具体常规武器 | `constraints.weaponName`（或 `weaponNameContains`） |
| 关闭默认机械 | `preferMechanical: false` 或 `constraints.preferMechanical: false` |
| 覆盖机械附加技能/复原词条 | `artian: {maxAttachedSkillVariants, groupSkill, seriesSkill, reinforcement, performance, production}` |
| 显式指定组合/系列技能 | `artian: {groupSkill:"霸主之魂", seriesSkill:"黑蚀龙之力"}`（groupSkill 必须为组合技能，seriesSkill 必须为系列技能；非法/写反会拒绝构建） |
| 只调机械变体评估数量 | `artian: {maxAttachedSkillVariants: 4}`（1–8；默认 4） |
| 显式指定复原词条 | `artian: {reinforcement:["攻击强化EX", ...]}`（5 条，校验 EX≤2 与分类上限） |
| 护石路线（默认 R8 鉴定） | `charmPolicy: "r8_random"`；固定生产护石兜底 `charmPolicy: "highest_production"`（或 `preferProductionCharm: true`） |
| 调节套装技能权重 | `set_bonus_weight: 1.0`（范围 0–3；调高更偏套装/组合技能） |
| 搜索速度 | 默认 `searchMode: "fast"`（约 8 秒）；更全备选 `searchMode: "thorough"` |
| 手动核对 dump | 默认不触发；仅显式 `verifyDump: true` 时追加提示，仍需另给 dump |
| 素材过渡/非终盘 | `stage: "progression"`（或 `includeNonFinal: true`） |

### 自定义权重与指定技能（使用者 / Agent 都可改）

- **单次请求覆盖（优先）**：在 request JSON 中写 `requiredSkills`（必带）、`preferredSkills`（偏好顺序）、`forbiddenSkills`（排除）、`set_bonus_weight`（0–3）；不要为了单次需求改整个 Skill 的数据表。
- **长期规则调整**：
  - `data/skill_policies.json`：`weaponTypes.<武器>.<分支>.requiredOrStronglyRecommended` / `preferred` / `setBonuses`，`weaponTypes.ls.mandatorySkills`（太刀必出纳刀术3），以及 `skillRules.mutuallyExclusive` / `boundPairs`。
  - `data/playstyle_jewel_priority.json`：`weapons.<武器>.<分支>.core` → `output_tier1` → `output_tier2` → `comfort` → `survival` 的余孔补珠优先级。
  - `data/artian_attached_skills.json` / `data/artian_mechanical_bases.json`：机械附加技能候选池与复原词条候选/评分权重。
- **改完必须验证**：改权重或技能名后运行 `python -m unittest discover -s tests -p "test_*.py" -v`，再用一个真实请求跑 `build_loadout_search.py` → `build_loadout_json.py` → `validate_loadout.py`（必须 `ok: true`、`errors: []`）。不要把默认权重当成官方唯一答案。

### 导出格式（mod v5.0 读取的 wilds-mod-loadout-1 格式）

```json
{
  "format": "wilds-mod-loadout-1",
  "version": 4,
  "name": "龙属性双刀终盘毕业",
  "meta": {
    "ready_to_import": true,
    "user_confirmed_inference": true,
    "missing_fields": [],
    "warnings": []
  },
  "weapon": {
    "slotIndex": 0,
    "name": "永别破镜之钥",
    "weaponTypeId": 2,
    "slots": [3, 3, 3],
    "decos": [null, null, "超心珠Ⅲ【3】"],
    "artian": {
      "gogma": true,
      "performance": "龙属性类型 · 属性激化类型",
      "production": ["基础攻击力增强", "基础攻击力增强", "基础攻击力增强"],
      "groupSkill": "霸主之魂",
      "seriesSkill": "巨戟龙的默示录",
      "reinforcement": ["属性强化EX", "属性强化EX", "属性强化Ⅱ", "属性强化Ⅱ", "锋利度/装填强化EX"],
      "inferred": true
    }
  },
  "armor": [{"slotIndex": 1, "part": 0, "name": "…", "upgrade": "max", "slots": [3, 1], "decos": [null, null, null]}],
  "charm": {
    "slotIndex": 6,
    "name": "盛世护石",
    "random": true,
    "custom": true,
    "charmRank": 8,
    "charmTypeId": 192,
    "slotLevels": [1, 1, 1],
    "slotCode": "1111",
    "skillNames": {"攻击": 2, "拔刀术【技】": 1, "挑战者": 1},
    "decos": ["超心珠【1】", "速纳珠【1】", "耐龙珠【1】"]
  }
}
```

- 顶层 `nativeIdSchema: "mhwilds-native-id-1"` 表示原生 ID 已填充；`name` 已去掉 `01_`/`12 ` 等排序前缀（文件名可带序号用于排序）。
- 原生字段：`weapon.nativeId/nativeRawId/weaponTypeId/decoIds`；`armor[].nativeSeriesId/nativePartId/nativeGenders/decoIds`；`charm.nativeTypeId/nativeLevel`（固定）或 `charm.skillRefs`（随机/自定义）+ `charm.decoIds`；机械 `artian.performanceType/elementKey/performanceRowId/artianSkillType/groupSkillId/seriesSkillId/productionIds/reinforcementIds`；`decoration_assignments[].decoration.nativeId`。这些 ID 是 Mod 的主匹配键，名称仅用于显示与旧 JSON 兼容；导出由 `scripts/native_ids.py` 自动完成，无需手工填写。
- 防具按头/胸/腕/腰/腿输出 `part: 0..4`、`slotIndex: 1..5`。
- `decos` 是固定 3 格字符串/null，按每件装备的 `slotIndex` 对齐写入；额外保留 `decoration_assignments` 供审计。
- R8 鉴定护石输出 `random:true`、`custom:true`、`charmRank:8`、`charmTypeId:192`、`slotLevels:[1,1,1]`、`slotCode:"1111"` 与 `skillNames` 映射；固定生产护石为 `random:false`、`charmRank/rarity` 与 `skillNames`。
- 余孔已按打法优先级补珠，`analysis.fullSlotCoverage` / `analysis.unfilledSlots` 可核对；搜索结果 `skillTotals` 为装珠后的最终技能，`skillTotalsBeforeDecorations` 为装珠前技能。
- `artian.groupSkill` = 组合技能（`armor.json groupBonus`），`artian.seriesSkill` = 系列技能（`armor.json setBonus`）；原生字段 `groupSkillId/seriesSkillId` 语义与之一致；机械附加 pair 与复原词条若为自动选择均标 `inferred:true`、`gameVerified:false`，需在游戏内重抽核对。玩法分支审计字段 `branch/focus/playstyle` 保存在搜索结果 `weapon.artianSpec` 与审查载荷 `weapon.artian` 与 `artianAttachedSkillEvaluation` 中，最终 mod JSON 保持 v4.7 既有字段。

## 校验说明

`validate_loadout.py` 检查：格式/版本、装备 name+id 与快照一致、武器 `weaponTypeId`、孔位/珠子孔级与武器/防具/护石孔型、`decos` 与分配表对齐、`artian` 词条（performance 格式、production×3、reinforcement×5 合法名、**同词条 EX≤2 与分类总数上限：攻击 5 / 属性 4 / 会心 3 / 锋利度·装填 2**、**`groupSkill` 必须为 groupBonus / `seriesSkill` 必须为 setBonus，写反或未知分别报 `ARTIAN_GROUP_SKILL_INVALID` / `ARTIAN_SERIES_SKILL_INVALID`**）、`attachedSkillSelection`/`restorationSelection` 与主字段一致性（`ARTIAN_ATTACHED_SKILL_MISMATCH` / `ARTIAN_ATTACHED_SKILL_INFERRED_MISMATCH`）、**R8 护石技能池/等级/孔模板严格校验（`R8_CHARM_TEMPLATE_VIOLATION` / `R8_CHARM_SLOT_VIOLATION`）**、护石技能计入总上限。

- 复原规则写在 `data/artian_mechanical_bases.json` 的 `restorationRules`（社区观测口径）：全 EX 合法，但必须分布在不同类别且同词条 EX 最多 2。例如 攻击EX×2 + 会心EX×2 + 属性EX×1 通过；攻击EX×3 报 `ARTIAN_EX_COUNT_EXCEEDED`，属性共 5 条报 `ARTIAN_CATEGORY_COUNT_EXCEEDED`。test.10 起 `restorationVariants` 全部通过该规则，并由 `restorationScoringWeights` 动态评分。
- 通过时输出 `DATABASE_SNAPSHOT_CHECKED`（本地快照校验通过；无需 dump）。
- 技能点超上限（如 4/3）只告警 `SKILL_LEVEL_OVER_CAP`；游戏内按 3/3 生效，不阻断导入。
- 常见错误：`WEAPON_TYPE_ID_MISMATCH`、`INVALID_ARTIAN_FIELDS`、`ARTIAN_GROUP_SKILL_INVALID`、`ARTIAN_SERIES_SKILL_INVALID`、`ARTIAN_ATTACHED_SKILL_MISMATCH`、`ARTIAN_EX_COUNT_EXCEEDED`、`ARTIAN_CATEGORY_COUNT_EXCEEDED`、`FLAT_DECOS_MISMATCH`、`DECORATION_SLOT_INCOMPATIBLE`、`INFERRED_NOT_CONFIRMED`。

## 测试

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

当前 146 项测试（含中英双语“选定即导出到 Mod 读取目录”候选说明、英文显示层名称覆盖/中英往返/英文技能与武器别名/英文导出+校验，以及原生 ID 映射/导出填充/校验、`weaponTypeId` 与 `requiredSkills` 原生 ID 搜索、英文界面 Lua mock 回归，以及 14 类武器默认机械基底名称/ID、review→mod 导出→校验、`artian` 字段与对齐 `decos` 校验、复原词条 EX/分类数量上限与游戏内等级白名单、R8 技能池/槽位校验、余孔打法补珠、`set_bonus_weight` 与生产护石兜底、动态附加技能/玩法分支/剪枝/溢出罚分/双分支独立搜索端到端、限界突破孔位派生、默认副武器与主副同名冲突替换、不同属性同类型副武器及属性武器珠、防具珠剔除、`subWeapon` 导出与校验、巧击/怨恨互斥、怨恨绑定逆袭、太刀纳刀术 3 基线必出、双刀/操虫棍/弓体术与跑者舒适偏好、权重与技能自定义说明、最新配装 3–5 套多选 bundle 校验、完整技能列表封顶、重复核心装备去重、`--select N` 预生成 JSON 秒级导出与非法套数拦截，以及 v5.0.0 单套/多套确认闸门、`--propose-only` 不交付 JSON、未确认拒绝导出、确认后回写状态与 SHA256）。

## 打包内容

- `SKILL.md`：Agent 执行规范（默认机械、无 dump 流程、先网页候选/选定即导出、最新配装多选、字段结构、14 类基底表）。
- `scripts/`：`build_loadout_search.py`、`build_loadout_options.py`、`build_loadout_json.py`、`validate_loadout.py`、`display_i18n.py`、`enumerate_decorations.py`、`normalize_names.py`、`import_reframework_dump.py`、数据抓取/派生脚本等。
- `data/`：mhdatalab（B站 UP主「微笑の星灵」/ 猎人工坊）2026-12-24 派生本地快照 + `display_names_en.json`（英文显示名映射）+ `artian_mechanical_bases.json`（test.10 复原候选池/评分权重）/ `artian_attached_skills.json`（test.10 武器×物理属性附加技能候选池 + branchSelection）/ `artian_build_templates.json` / `skill_policies.json` / `playstyle_jewel_priority.json` / `random_charm_rules.json` 等。
- `examples/`：请求与导出示例（旧示例仅供参考，以 5.0.0 脚本输出与确认闸门为准）。
- `tests/`：回归测试。
- `templates/`、`references/`：截图识别模板与联网研究/数据政策。

## 数据更新

游戏更新后由用户触发，不在生成配装时自动抓取或 dump：

```bash
python scripts/fetch_mhdatalab_data.py --build
# 若巨戟基底名/weaponTypeId/词条变化，再更新 data/artian_mechanical_bases.json 并跑测试
```

## 与 Mod 的关系

- Skill 只读本地表并生成/校验 `wilds-mod-loadout-1` JSON，不写存档、不调用游戏。
- WildsLoadoutsManager v5.0 读取 `reframework/data/WildsLoadouts/*.json` 导入装备、珠子和护石（优先使用原生 ID，名称仅显示/旧 JSON 兼容）；导入前请备份存档，先在空槽预览。
- 数据来源：B站 UP主「微笑の星灵」/ 猎人工坊 mhdatalab；署名、离线校验说明与版权声明见 `NOTICE.md`。