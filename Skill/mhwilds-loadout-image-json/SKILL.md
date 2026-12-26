---
name: mhwilds-loadout-image-json
description: 将《怪物猎人：荒野》的终盘目标、配装截图或技能需求转换为 WildsLoadoutsManager v5.0 可直接导入的配装 JSON。v5.0.0 起所有“生成/来一套/来几套配装”请求都先出候选；默认先由 Agent 并行联网速搜近期配装分享并直接输出网页速览候选（快，不先跑本地脚本）；用户选定网页候选即视为确认，直接用本地快照补全、校验并导出 JSON 到 Mod 读取目录 reframework\data\WildsLoadouts（不再二次确认）；用户指定/修改技能需求时先用本地快照补全生成完整候选，展示后再等待选择/确认导出；单套也走同一流程。默认终盘毕业优先生成巨戟机械武器（14 类武器基底 + weaponTypeId + artian 字段）与 R8 鉴定护石候选；机械玩法分支按 playstyle/ammoType/artian.focus/查询/技能推断（element 仅作属性标签；无法判定时各分支独立跑护石→防具/孔位→装饰珠→复原词条→机械 pair 全流程并按完整配装综合分选优），输出实际发动的套装/组合技能摘要 activatedBonuses 与技能溢出 overCap/罚分明细，装饰珠枚举做等价去重与支配剪枝，支持指定必带/偏好技能、太刀怨恨/逆袭权重、打法优先级余孔补珠、套装权重、护石兜底与严格校验；终盘防具按 R5/R6 限界突破后孔位配装，未指定副武器时物理默认护锁刃笛·加拉哈德、属性默认断崖金属风琴并补满合法武器珠（主武器撞车自动换备选笛，可显式覆盖或关闭）；增加 skillRules 技能互斥/绑定（巧击不与怨恨共存、怨恨绑定逆袭）、太刀基线必出纳刀术3、双刀/操虫棍/弓体术与跑者低优先级舒适偏好，并支持用 requiredSkills/preferredSkills/forbiddenSkills 显式指定技能；权重表是可直接修改的启发式；安装后可生成候选与 JSON，不要求、不触发 REFramework dump。新增「最新配装 3–5 套多选」模式；v5.0.0 将确认闸门统一到单套、多套、最新检索和截图还原流程；v5.1.0 导出自动附带原生 ID 主键（nativeIdSchema），Mod 按游戏原生枚举 ID 绑定武器、防具、珠子、护石与机械词条，不依赖界面语言名称，中文、英文及其他游戏语言客户端均可导入，旧 v5.0.0 名称型 JSON 继续兼容；v5.1.0 增加英文显示层（data/display_names_en.json），英文提问时候选、review 与导出 JSON 的装备/技能/珠子/护石/机械词条显示名全英文，内部仍用中文规范键与原生 ID 查询校验。
---

# MHWilds Loadout Image to JSON (v5.1.0)

作者：@Meliodas哒

把“终盘毕业 / 指定武器类型 / 指定技能”或配装截图，直接转成 WildsLoadoutsManager **v5.0**（沿用 `wilds-mod-loadout-1` 字段；自动附带原生 ID，语言无关）可直接导入的 JSON。

## 数据来源与离线校验声明（必须遵守）

- **数据来源与署名**：本 Skill 的图鉴快照与配装数据来自 **B站 UP主「微笑の星灵」** 维护的猎人工坊 **mhdatalab**。
  - mhdatalab 配装器：https://mhdatalab.com/wilds/set-builder
  - 数据基址：https://mhdatalab.com/db/wilds/
- **英文显示名映射**：`data/display_names_en.json` 的英文装备/技能/珠子/护石/防具系列名对齐自 **MH Wilds API（https://wilds.mhdb.io，mhdb-wilds-data）** 的英文/简体中文数据（按中文名、武器类型+原生 rawId、技能等级名逐项核对）；机械词条英文采用社区/游戏界面通用术语（Attack/Affinity/Element Infusion、Attack Boost I/II/III/EX、Attack/Affinity/Element Focus、Sharpness/Ammo Boost）。该表**仅用于显示**，不改变配装数值、技能规则、校验或原生 ID 快照，也不联网刷新。
- **离线校验、不依赖网页**：Skill 的配装校验并不依赖某个网页，而是用 Skill 内自带的本地脚本 `scripts/validate_loadout.py`，对照打包在 `data/` 里的本地快照数据做离线校验，不联网。
- Skill 的本地脚本不自动联网：默认候选阶段由 Agent 的搜索工具联网速搜近期分享（只读公开网页摘要），本地搜索、导出与校验脚本不联网；只有用户显式运行 `scripts/fetch_mhdatalab_data.py` 刷新快照时才会联网。向用户介绍本 Skill、撰写简介或发布说明时，必须保留对 B站 UP主「微笑の星灵」与 mhdatalab 的署名。
- 完整声明、数据条款与再分发说明见 `NOTICE.md`。

## 免责声明（必须向使用者传达）

- 本 Skill 只生成、校验并导出配装 JSON，**不直接修改游戏存档，不调用、不注入游戏进程**。
- 生成的装备/技能/珠子/护石数据限制在游戏正常合法范围内（不生成非法数值装备）；即使 JSON 被手动改动，**非法装备也无法通过 WildsLoadoutsManager 的写入前校验，会被拒绝写入**。但使用者通过 WildsLoadoutsManager 等工具写入存档仍属于**修改存档行为**，可能违反游戏服务条款并存在**封号风险**；“数据合法”不等于官方允许修改存档。
- 在回复中介绍导入步骤时，必须提醒使用者：**写入前自行备份存档**，优先使用空槽位并在游戏内预览确认；因使用本工具造成的存档损坏、账号处罚或其他损失由使用者自行承担，若不接受该风险请不要导入 JSON。
- 不要声称本 Skill 或配套 Mod 已获得 CAPCOM 授权、不会封号或使用绝对安全；完整声明见 `NOTICE.md`。

## 最高优先级：先候选，选定/确认后导出 JSON（v5.0.0；v5.1.0 体验修订）

无论用户说的是“生成太刀配装”“来个双刀配装”“给我 3 套”“按这张图做一套”，还是只给武器名/技能需求，**都不能在第一次回复时直接交付最终 JSON 文件或导入路径**。

默认流程（v5.1.0 行为修订，不改版本号）：

1. **默认先网页速搜候选**：用户只给武器/套数或说“最新/热门配装”时，Agent 并行联网速搜最近 30 天分享，直接输出网页速览候选（方案名、来源、武器/属性、套装/技能方向）；**此阶段不跑本地搜索/构建脚本、不导出 JSON**，缺失的珠子/护石/词条标“待本地补全”，不要编造。候选项结尾按提问语言使用固定说明：
   - 中文：**你选第1套或第2套，或者直接说“第1套加/去掉某技能”“改成其他属性”，我再走本地快照补全生成完整技能表并校验，直接导出 JSON 到 Mod 读取目录 `reframework\data\WildsLoadouts`。**
   - English: **Pick option 1 or 2, or say “remove X from option 1” / “change the element”; I’ll complete it with the local snapshot, validate it, and export the JSON directly to the mod read directory `reframework\data\WildsLoadouts`.**（选项数量按实际候选调整；不要把结尾写成“明确确认后才导出”或“确认前不导出”。）
2. **用户选定网页候选 = 确认，直接本地补全并导出**：用户说“要第 N 套/按这套/第一套/option N”时，视作用户已确认，直接对该套用本地快照跑 `build_loadout_options.py --min-options 1 --propose-only` 补全，再立即 `--select N --confirmed --output <Mod读取目录>/<文件名>.json` 导出并校验；回复完整生效技能、关键警告与导出路径，**不要再次询问“确认第 N 套吗”**。目标目录为 Mod 读取目录 `reframework\data\WildsLoadouts`（按当前环境的实际游戏/Mod 安装位置定位；若当前环境无法访问用户本机目录，先导出校验再同步/提示放入该目录）。
3. **用户指定/修改技能需求时才本地补全**：用户直接给技能/属性/护石要求，或要求调整某套候选时，用本地快照跑 `build_loadout_options.py --propose-only`（单套加 `--min-options 1`），展示完整合法技能与关键警告，等待用户选择；用户回复“第 N 套/就这套/确认”即视为确认，直接导出到 Mod 读取目录，不再二次确认。
4. **单套也走同一流程**：单套网页候选被选定后同样直接本地补全、校验并导出；不要因为只有一套就跳过本地校验或重复询问确认。

禁止把“脚本内部已经能导出”当成“可以直接交付”；脚本能力不等于用户确认。

## 最重要：默认行为（5.0.0）

1. **本地补全阶段的终盘默认机械武器 + 玩法分支驱动**：`stage=endgame/final`、未指定具体武器、未关闭机械时，自动生成**巨戟机械武器理想模板**；先用 `playstyle` / `ammoType` / `artian.focus` / 查询关键词 / 技能推断玩法分支，再按该分支的附加技能候选池生成多个合法 `groupSkill/seriesSkill` 变体，复用同一批防具/护石/孔位分别计算实际套装发动、必带缺口、加权技能与余孔输出，综合分最高的变体作为 rank 1。`element` 只作属性标签（如 `麻痹属性 + 攻击激化 + 通常弹` 仍走物理分支）；无法唯一判定（如只给 `element=龙` 未写玩法/激化）时同时评估物理与属性两套附加技能/复原词条候选。常规固定武器保留为对照。无需用户先提 `artian`。
2. **默认 R8 鉴定护石（B 方案）**：默认 `charmPolicy="r8_random"`，从 `data/random_charm_rules.json` 的 R8 盛世护石技能池/孔模板枚举候选：`charmRank=8`、`charmTypeId=192`、`slotLevels=[1,1,1]`（武器1 + 防具1 + 防具1）、`random=true/custom=true`。护石与武器/防具共同分摊技能、护石槽参与珠子装箱；导入前需游戏内核对实机护石。固定生产护石兜底：请求写 `charmPolicy="highest_production"`（或 `preferProductionCharm=true`），优先最高稀有度 R8 生产护石。
3. **余孔必补珠（打法优先级）**：硬性必带缺口满足后，所有剩余合法孔按 `data/playstyle_jewel_priority.json` 的当前武器玩法分支（物理/属性）权重贪心补满：**武器打法核心输出 → 次级输出 → 舒适 → 生存**；不突破技能上限，武器孔/防具孔/护石孔类型不可混装。输出 `fullSlotCoverage`、`unfilledSlots` 与 `DECORATIONS_REMAINING_FILLED`。该分支优先由 `playstyle/ammoType/focus` 推断，element 单独存在时沿用属性策略作为首选但机械候选仍双分支评估。
4. **套装权重可调 + 字段语义固定**：`set_bonus_weight`（0–3，默认 1.0）接入防具束搜索与候选评分；机械武器的 **`groupSkill` 是组合技能**（`armor.json groupBonus`，如霸主之魂），**`seriesSkill` 是系列技能**（`armor.json setBonus`，如巨戟龙的默示录/黑蚀龙之力），各按 1 件计入模板套装搜索（`countingPolicy=verified_template`），实际发动以游戏内显示为准。
5. **复原词条按玩法分支动态评分**：不再写死单一模板，也不再只按 `element` 是否有值选池；`data/artian_mechanical_bases.json` 的 `restorationVariants` 按近战/弓/弩×物理/属性维护合法候选池，但分支由 `playstyle` / `ammoType` / `focus` / 查询/技能推断决定（如麻痹通常弹 + 攻击激化 → `gunner_physical`，不选属性强化）。逐条校验 EX≤2 与分类总数上限（攻击 5 / 属性 4 / 会心 3 / 锋利度·装填 2），再按 `restorationScoringWeights` 选近似面板收益最高者；支持 EX+Ⅲ 混合与属性 EX 堆叠。分支不明确时同时评估两池，以完整配装综合分选优；显式 `artian.reinforcement` 仍最高优先。
6. **不触发、不要求 dump**：安装 skill 后可跑本地脚本生成候选；用户选定/确认后直接导出并校验，写入 Mod 读取目录 `reframework\data\WildsLoadouts`，得到可导入 JSON。不要要求用户先做 REFramework dump 或提供游戏截图。只有显式 `verifyDump=true` / `核对游戏 dump` 才提示需另行提供 dump 核对，默认路径完全无 dump。
7. **仍诚实标注边界**：机械 `weapon.artian.inferred=true` 表示“内置理想词条模板/自动候选评分”，自动附加技能 pair 与动态复原词条都不是实机随机鉴定记录；R8 护石是“按官方技能池/孔模板枚举的理论合法组合”，不是实机鉴定记录；`meta.ready_to_import=true` 表示“通过本地快照与 mod v4.7 字段校验，可直接尝试导入”，不等于 14 类全部实机实测。
8. **只读本地 + 离线校验 + 导入前提醒**：脚本默认不联网、不写游戏存档、不调用 WildsLoadouts；校验由 `scripts/validate_loadout.py` 读取随包 `data/` 内的本地快照完成，不依赖任何网页；导入前备份存档，先用空槽位导入并在游戏内预览，确认后再保存。
9. **默认副武器与主副冲突保护（test.14）**：未指定副武器时，物理/攻击/会心激化默认 `slotIndex=7` **护锁刃笛·加拉哈德**（id 46，孔 [3,3,1]，`攻击珠Ⅲ【3】/超心珠Ⅲ【3】/攻击珠【1】`）；属性激化默认 **断崖金属风琴**（冻峰龙冰笛最终强化，id 40，冰 50，孔 [3,2,1]，`鼓笛·攻击珠【3】/攻击珠Ⅱ【2】/攻击珠【1】`）。**完全相同的武器（同名且同属性，或同 id/类型）绝不允许主副重复**：主武器与候选笛同名时按候选链换下一把不冲突的笛（物理→`锁刃笛·加拉哈德`，属性→`雷笛雷电角`）；显式 `subWeapon` 与主武器相同也会被替换。**同基底 Artian 机械武器但属性不同（如主武器 龙属性 永别破镜之钥 + 副武器 火属性 永别破镜之钥）属于合法不同武器**：支持 `subWeaponPreference:"different_element"`，默认按 火→水→雷→冰→龙→火 的顺序把主武器同基底复制为下一属性并设 `inferred=true`，也可用 `subWeaponElement` 指定副武器属性；副武器珠子会镜像主武器孔位/珠子，并把属性珠替换为对应属性武器珠（含 `破龙·昂扬珠→火炎·昂扬珠` 这类组合珠，其他武器珠保留）。显式同基底不同属性副武器也会保留，并被自动替换错误的属性珠。显式非笛副武器按自身属性补合法武器珠（火/水/雷/冰/龙/毒/麻痹/睡眠/爆破）。任何副武器珠子都强制 `allowedOn=weapon` 且等级不超过孔位，传入的防具珠/超等级珠会被剔除并替换；`validate_loadout.py` 的 `SUBWEAPON_DUPLICATES_MAIN` 只在“同名且同属性/同 id 类型”时报错。`subWeaponPolicy:"none"` 可关闭默认副武器；副武器技能不计入主配装技能合计。
10. **终盘限界突破孔位（test.14）**：`stage=endgame/final` 时护甲按 TU4 限界突破后孔位搜索和装珠：R5 前 3 槽各 +1（封顶 3、缺槽补 Lv1），R6 前 2 槽同样处理，R7/R8 不变；`data/armor.json` 的 `slotsTranscended` 保存该派生孔位。要按基础未突破孔位出装可传 `transcendArmor: false`（或 `armorSlots: "base"`）。`validate_loadout.py` 对防具同时接受基础孔位与限界突破孔位。
11. **权重可改、技能可指定（test.15）**：`data/skill_policies.json`（`mandatorySkills` / `requiredOrStronglyRecommended` / `preferred` / `setBonuses` / `skillRules`）与 `data/playstyle_jewel_priority.json`（`core` / `output_tier1` / `output_tier2` / `comfort` / `survival`）都是可编辑的启发式，不是官方唯一答案。用户/Agent 单次需求优先用 `requiredSkills`（硬需求）、`preferredSkills`（排序偏好）、`forbiddenSkills`（排除）和 `set_bonus_weight` 指定；需要长期改规则时再编辑上述表并跑 `tests/` 与离线校验。**不要因为默认权重不合口味就声称配装不合法**；先区分“用户指定技能”与“启发式权重”。
12. **test.15 技能相性与基线**：`skillRules.mutuallyExclusive` 声明「巧击 ↔ 怨恨」互斥（默认保留怨恨，排除巧击）；`skillRules.boundPairs` 让「怨恨 → 逆袭」成为绑定偏好；`weaponTypes.ls.mandatorySkills` 让太刀即使用户指定了其他技能也必带**纳刀术3**（用户显式 `forbiddenSkills: ["纳刀术"]` 时按用户排除并告警）。双刀、操虫棍、弓将**体术/跑者**放在低优先级舒适偏好；余孔在核心/输出技能满足后优先补体术/跑者，不设硬门槛；这些武器不再用纳刀术作为舒适填充。
13. **默认网页速搜候选 + 选定即导出（v5.1.0 行为修订，不改版本号）**：所有未指定详细技能需求的配装请求（包括单套/两套等“来一套/来两套某武器配装”以及“最新/近期/热门配装”）默认先用 Agent 的搜索工具**并行速搜**近期分享，直接输出网页速览候选：方案名、来源、武器/属性、套装/技能方向；**此阶段不运行本地 `build_loadout_search.py` / `build_loadout_options.py`，不导出 JSON**。用户选定某套（视为确认）后，直接用本地快照补全生成完整候选，校验并导出 JSON 到 Mod 读取目录 `reframework\data\WildsLoadouts`，不再二次确认；用户明确指定/修改技能需求时，才用 `--propose-only` 展示本地完整候选，收到用户选择/确认后直接导出。网页速搜限 1–2 轮并行搜索，只读摘要，凑够候选立即停。详见下文「默认网页速搜候选 + 本地补全模式」。
14. **原生 ID 与多语言无关（v5.1.0）**：导出 JSON 自动附带 `nativeIdSchema: "mhwilds-native-id-1"`，Mod 导入/生成优先只用游戏原生枚举 ID：武器按 `weaponTypeId + nativeId`、防具按 `nativeSeriesId + nativePartId`、固定护石按 `nativeTypeId + nativeLevel`、随机护石按 `skillRefs[{id,level}]`、珠子按 `decoIds`（装饰品 `ACCESSORY_ID`）、机械词条按 `performanceType/artianSkillType/groupSkillId/seriesSkillId/productionIds/reinforcementIds/elementKey`。中文、英文及任何游戏界面语言都不依赖本地化名称匹配；本地化名称仅用于显示，旧 v5.0.0 名称型 JSON 走兼容回退。搜索请求也支持用 `weaponTypeId` 与 `requiredSkills` 里的 `{nativeId, level}` 或裸技能 ID 表示，避免必须写中文技能名。
15. **英文显示层（v5.1.0）**：当用户用英文提问（如 “show me three new Long Sword builds”）时，在 bundle/request 写 `"language": "en"`，或给 `build_loadout_options.py` / `build_loadout_search.py` 加 `--lang en`。此时 `options_summary.md`、`options.json`、review JSON 与最终导出 JSON 的**显示名称全部英文**（武器、防具、护石、珠子、技能、套装/组合技能名、机械 `performance/production/reinforcement` 及 analysis 技能键）；`skillText` 使用 `Name Lv. N` 英文格式。内部查找、技能互斥/权重、校验与原生 ID 仍用中文规范键和 ID；请求里的英文技能名（如 `Weakness Exploit`、`Critical Boost`、`Attack Boost`）和英文武器名（如 `Long Sword`、`Dual Blades`、`Sword & Shield`）会自动解析到规范技能/武器类型。英文提问时方案名（option name）也应写成英文。中文提问不要传 `language=en`，保持默认中文。底层 `build_loadout_json.py` 支持 `--lang en/zh/auto`（默认 auto 按 review 装备名自动判断），`validate_loadout.py` 同时接受中文规范名与英文显示名；旧中文 JSON 不受影响。

> **test.11 修订**：保留 test.10 的玩法分支与系列/组合技能综合评分；修复 `scripts/enumerate_decorations.py` 在纯防具孔辅助珠场景下展开大量零贡献珠、耗尽搜索节点误报硬缺口无法覆盖的问题，并新增组合/系列技能实际发动回归断言。

> **test.12 修订**：① 输出 `activatedBonuses`（组合/系列技能名、当前/阈值件数、实际发动技能与贡献装备，机械武器以 `机械武器(groupSkill)` / `机械武器(seriesSkill)` 标记）；② 分支不明确时每个分支拥有独立技能种子、套装规则、护石候选、`armor_pool` 与珠子/复原/机械 pair 评估，最终按完整配装 `finalCompositeScore` 选优并输出 `evaluatedBranches` / `branchSearchConfigs`；③ 技能有效分只算 `min(level,maxLevel)`，每溢出 1 级扣 15 分并输出 `overCap` / `overCapPenalty` 与 `SKILL_OVER_CAP_PENALTY` 警告；④ 装饰珠枚举合并等价候选并按孔级/缺口增益/无关技能做支配剪枝；⑤ 查询关键词新增校服、速射、刚射、通常弹流、贯通流、怨恨流、拔刀流；⑥ `validate_loadout.py` 校验 `activatedBonuses` / `overCap` / `overCapPenalty` / `evaluatedBranches`。

> **test.14 修订**：① 终盘防具改用 R5/R6 限界突破后孔位（`slotsTranscended`），解决旧配装按突破孔位写珠但 Mod 只升到基础孔位导致高等级珠被游戏拒绝、显示为空的问题；② 未指定副武器时自动补默认笛子与合法武器珠（物理→护锁刃笛·加拉哈德；属性→断崖金属风琴），支持 `subWeapon` 显式覆盖与 `subWeaponPolicy="none"` 关闭；③ 主副武器同名冲突保护：显式/默认副武器与主武器同名时一律改选不冲突的笛子，新增 `subWeaponPreference:"different_element"` 可选同类型不同属性 R8 武器并按该武器属性补属性武器珠；任何副武器传入的防具珠/超孔珠均剔除并替换为合法武器珠；④ 导出 `subWeapon`（slotIndex 7）及 `source="subWeapon"` 的珠子分配，`validate_loadout.py` 新增 `SUBWEAPON_DUPLICATES_MAIN` 并校验 id/名称/类型/孔位/珠子但不把副武器技能计入主配装技能合计，兼容 R5/R6 基础与突破两种防具孔位；⑤ 复原词条按游戏实机原名表加等级白名单（属性强化仅 Ⅰ/Ⅱ/EX、锋利度/装填强化仅 Ⅰ/EX），移除非法的「属性强化Ⅲ」候选与变体，validator 拒绝游戏内不存在的等级。配套 Mod v4.9.1 删除“复制主武器到 slot7”兜底并内置 `allowedOn`/孔级静态校验。test.14 时测试共 120 项。

> **test.15 修订**：① 新增 `skill_policies.json#skillRules`，支持技能互斥与绑定对：巧击与怨恨冲突（默认保留怨恨并排除巧击），怨恨自动绑定逆袭偏好；冲突技能不会再从防具、护石或珠子引入；② `weaponTypes.ls.mandatorySkills` 太刀物理/属性基线必出纳刀术3，即使用户同时指定其他技能也会加入；③ 双刀/操虫棍/弓把体术、跑者加入软偏好与舒适余孔前段（输出技能满足后优先补，低优先级、不设硬门槛，避免抢输出），并移除这些武器舒适层的纳刀术填充；④ 权重仍是启发式，README/SKILL.md 明示使用者与 Agent 可自行改权重，并可用 `requiredSkills` / `preferredSkills` / `forbiddenSkills` 显式指定技能；⑤ 新增 `SKILL_CONFLICT_RESOLVED` / `SKILL_CONFLICT_EXPLICIT` / `SKILL_SYNERGY_ADDED` / `SKILL_SYNERGY_BLOCKED` / `MANDATORY_SKILL_ADDED` / `MANDATORY_SKILL_EXCLUDED` 审计警告。测试共 127 项（历史记录）。

> **test.16 修订**：新增 `scripts/build_loadout_options.py`（最新配装 3–5 套多选）。输入一个包含 3–5 个 `options` 的 bundle JSON；每套可带来源（平台/标题/链接/发布日期/备注）和标准搜索 `request`。脚本并行完成 `search → review`，输出 `options.json` 与 `options_summary.md`（每套完整生效技能列表，按技能上限封顶）。核心装备相同的方案会被去重并报 `DUPLICATE_OPTION_REMOVED`；不足要求套数时 `ok=false`。v5.0.0 起候选阶段不再直接写最终导入 JSON，必须确认后才导出。

> **test.17 修订**：把“先展示技能、用户确认后才导出 JSON”统一为所有生成/来一套/多套请求的默认闸门。`build_loadout_options.py` 新增 `--propose-only`、`--min-options`、`--confirmed`、`--confirmation-note`；候选阶段只写 review JSON、技能摘要和 `status=proposed/awaitingConfirmation=true`，不写最终导入 JSON。`--select` 在 `confirmationRequired=true` 且未带 `--confirmed` 时拒绝导出；确认后从 review 导出、复验、回写 `confirmed/status/json/sha256`。单套请求可用 `--min-options 1`，多套按用户要求 2–5 套设置 `--min-options`（现行为见「默认网页速搜候选 + 本地补全模式」，不改版本号）。

> **v5.1.0 原生 ID 修订**：① 新增 `scripts/import_native_id_dump.py` 与 `data/native_ids.json`（schema `mhwilds-native-id-map-1`），并给 `skills/weapons/armor/decorations/charms/artian_mechanical_bases` 数据表补齐原生字段；② `scripts/native_ids.py` 与 `build_loadout_json.py` 在导出前自动填充 `nativeIdSchema`、武器装备 `nativeId/nativeRawId/nativeTypeId/decoIds`、防具 `nativeSeriesId/nativePartId/nativeGenders/decoIds`、护石 `nativeTypeId/nativeLevel` 或 `skillRefs`、机械 `performanceType/elementKey/groupSkillId/seriesSkillId/artianSkillType/productionIds/reinforcementIds`；③ `validate_loadout.py` 校验原生字段与旧字段一致性，旧 JSON 不因缺少原生字段报错；④ `build_loadout_search.py` 支持 `weaponTypeId` 与 `requiredSkills` 的 `{nativeId, level}`/裸整数 ID；⑤ Mod v5.0.0 导入、生成、预览、装饰品/属性珠替换、机械词条写入和护石编码优先走原生 ID，名称仅显示与旧 JSON 回退；⑥ 新增原生 ID 与英文界面 Lua mock 回归测试。


### 何时不用默认机械

- 用户明确说“不要机械/素材过渡/指定具体武器”→ 按常规武器或指定武器处理（`constraints.weaponName`、`preferMechanical=false`、`artian.mode="none"`）。
- 用户提供截图/已确认实例并要求按图还原 → 走截图/实例流程，不覆盖其真实词条。
- 游戏版本更新导致表过期 → 由用户触发更新 `data/`，不要在生成配装时自动 dump 或联网抓取。

## 默认网页速搜候选 + 本地补全模式（v5.1.0 行为修订，不改版本号）

**默认路径**：用户只给武器类型/套数（如“来两套盾斧配装”“来个太刀配装”）或说“最新/近期/热门配装”时，先用 Agent 的搜索工具**并行速搜**近期分享，直接输出网页候选；**不要先跑本地搜索脚本**。网页候选阶段要快，目标是先看近期流派，不追求补齐每颗珠子、护石与词条。

### 1. 默认网页速搜候选（快，不跑本地脚本）

- **触发**：任何未指定详细技能需求的配装请求（单套或多套）。默认检索**最近 30 天**的分享/攻略；近 30 天凑不够目标套数时放宽到 90 天，并在回复标明“已放宽”。
- **快搜规则**：
  - 一轮并行发起 2–4 个搜索 query（中文 + 英文/日文；可用 B站、NGA、贴吧、Reddit、YouTube、GameWith、mhwildsbuild 等站点词），**最多 2 轮**；不要按候选逐套串行搜索，不要边搜一套边跑本地脚本。
  - 默认只读搜索摘要，不逐页 `web_fetch` 长文；只有摘要缺核心装备且页面明显是首发/最新攻略时，最多补读 1 个页面。
  - 拿到用户要求数量的不同流派候选就立即停止（用户要 2 套给 2 套，未指定默认 3 套，最多 5 套）；不同流派按属性/物理/舒适/套装特化/多用途区分，不要只换一颗珠子就算一套。
- **直接输出网页候选**（不生成 bundle、不运行 `build_loadout_options.py` / `build_loadout_search.py` / `validate_loadout.py`）：
  1. **方案名** + 来源（平台、标题、发布日期、链接；缺失写“未知/未提供”，**禁止编造日期或链接**）；
  2. **武器/属性/瓶种/机械激化方向**（网页摘要可见部分）；
  3. **防具套装/护石方向与核心技能**（只写网页能确认的内容；缺失处标“网页未列/待本地补全”，**不得编造完整技能、珠子或词条**）；
  4. 一句定位（输出/舒适/多用途等）。
- **边界**：这是“网页速览候选”，只作为近期流派/技能方向参考；不要声称逐件复刻原帖，也不要说它已通过本地合法性校验。
- **没搜到**：明确告诉用户未找到可靠近期分享，询问是否按本地快照生成；用户同意或一开始就要求本地生成时，才走下面本地补全步骤，并把 `source` 写为 `{"platform": "本地生成", "note": "未检索到可引用的近期分享"}`，**不得伪造来源**。
- **英文提问**：网页候选摘要直接用英文；后续本地补全时继续写 `"language": "en"` 或加 `--lang en`。

### 2. 用户选定/指定或修改技能后才本地补全，选定后直接导出

**仅在这些情况运行本地搜索/构建脚本**：用户说“要第 N 套/按这套/第一套/option N”，或明确指定/增删技能、改属性/流派、换护石/套装/珠子优先级，或一开始就带具体技能要求（如“炮术3 炮弹装填2 的盾斧”）。

- 把用户选中的网页方向或修改后的要求写入 bundle/request；参考来源填入 `source`，`note` 写“参考近期分享思路，本地快照补全/校验”。指定/修改的技能写入 `requiredSkills` / `preferredSkills` / `forbiddenSkills`；核心硬需求 2–4 条即可，其余放 `preferredSkills`。
- 一次并行生成本地完整候选（单套 `--min-options 1`，多套按用户要求套数设置，2–5 套；未指定默认 3 套），先用 `--propose-only` 完成补全和审查，再按以下分支处理：
  - **用户选定网页候选（“要第 N 套/按这套/第一套/option N”）**：视为已确认，立即执行 `--select N --confirmed --output <Mod读取目录>/<文件名>.json` 导出并复验，回复完整技能、警告与导出路径；不要再次询问确认。
  - **用户指定/修改技能后的首次本地补全**：逐套列出完整生效技能、警告与“选定即导出”说明；用户回复“第 N 套/就这套/确认”后直接执行 `--select N --confirmed --output <Mod读取目录>/<文件名>.json` 导出并复验，不再二次确认。
- **导出目录**：Mod 读取目录 `reframework\data\WildsLoadouts`。若当前环境能直接访问用户本机/游戏目录，导出到该目录；若当前环境与用户本机隔离，先完成本地导出与校验，再同步到该目录或明确告知最终文件与目标路径。
- 本地候选必须逐套列出：方案名与来源、武器（含机械词条）、防具/护石方向、**完整生效技能**、关键警告（机械附加技能/R8 护石/珠子为模板候选）；`ok: true` 且达到要求套数才可呈现。
- 用户继续改技能 → 改 bundle/request 重跑 `--propose-only`；展示调整后的方案，用户选择/确认后直接导出到 Mod 读取目录。

### 3. 写 bundle JSON（`latest_bundle.json`）

每个 option 的 `request` 使用与普通搜索请求相同的字段；用 `element`、`playstyle`、`artian.focus`、`requiredSkills`、`preferredSkills`、`forbiddenSkills`、`charmPolicy`、`set_bonus_weight`、`preferMechanical` 等把各套区别拉开。脚本会自动把 `source` 并入请求的 `research.sources`。最小结构：

```json
{
  "query": "双刀最新配装",
  "researchedAt": "2026-12-26",
  "searchWindowDays": 30,
  "options": [
    {
      "name": "龙属性双刀 · 属性会心流",
      "source": {"platform": "B站", "title": "…", "url": "https://…", "published": "2026-12-24"},
      "note": "参考近期分享思路，本地快照生成/校验",
      "request": {
        "weaponType": "双刀", "element": "龙", "playstyle": "elemental", "stage": "endgame",
        "requiredSkills": [{"name": "弱点特效", "level": 5}, {"name": "会心击【属性】", "level": 3}],
        "preferredSkills": ["连击", "攻击", "超会心"]
      }
    },
    {"name": "物理双刀 · 校服流", "source": {"platform": "NGA", "title": "…", "url": "https://…", "published": "2026-12-20"}, "request": {"weaponType": "双刀", "playstyle": "physical", "stage": "endgame", "requiredSkills": [{"name": "弱点特效", "level": 5}, {"name": "超会心", "level": 3}]}},
    {"name": "雷属性双刀 · 舒适生存向", "source": {"platform": "本地生成"}, "request": {"weaponType": "双刀", "element": "雷", "playstyle": "elemental", "stage": "endgame", "preferredSkills": ["体术", "跑者", "快吃", "回避性能"]}}
  ]
}
```

- 本地补全多套请求的 `options` 写 **2–5 个**（默认 3 套；用户要 2 套就写 2 个并传 `--min-options 2`）；单套请求写 1 个并在命令中加 `--min-options 1`。
- 每套 `name` 不带 `01_` 等序号前缀（导出 JSON 的顶层 `name` 会直接用作游戏内存档名）。
- **语言字段**：中文请求默认中文，不用写；英文请求在 bundle 顶层写 `"language": "en"`（或在命令加 `--lang en`），option 的 `name/note`、请求里的技能名和武器名都可直接写英文（如 `Long Sword`、`Dual Blades`、`Weakness Exploit`、`Critical Boost`）。`--lang` 优先于 bundle 字段。
- 需要更快可给每个 request 写 `constraints`（如 `maxWeapons: 2, maxCharms: 6, maxDecorationPlans: 2`）；批量脚本默认已按方案数并行（最多 5 个 worker），一般不用手动指定 `--jobs`。

> **v5.1.0 体验修订（不改版本号）**：网页速览候选的固定结尾改为“选第 N 套/按这套，或说明要改的技能 → 本地快照补全生成完整技能表并校验，直接导出 JSON 到 Mod 读取目录 `reframework\data\WildsLoadouts`”；用户从网页候选或本地候选中选择第 N 套即视为确认，Agent 直接传 `--confirmed --output ...` 导出并复验，不再二次追问确认。用户提出具体技能/修改要求的首次本地补全仍先展示完整候选，收到选择后直接导出。`--propose-only` / `--confirmed` 脚本闸门保留用于候选阶段防误导出。

### 4. 一次批量生成候选（用户选定前不导出最终 JSON）

```bash
python scripts/build_loadout_options.py latest_bundle.json \
  --output-dir out/latest_pack \
  --propose-only
```

本地补全英文请求在 bundle 顶层写 `"language": "en"`，或加 `--lang en`（效果相同）：

```bash
python scripts/build_loadout_options.py latest_bundle.json \
  --output-dir out/latest_pack \
  --jobs 3 \
  --propose-only \
  --lang en
```

单套请求加 `--min-options 1`：

```bash
python scripts/build_loadout_options.py single_bundle.json \
  --output-dir out/single_pack \
  --min-options 1 \
  --propose-only
```

`--propose-only` 会并行对每套跑 `build_loadout_search.py → review 生成/分析`，但不运行最终 `build_loadout_json.py` 导出。产物：

- `out/latest_pack/options.json`：机读汇总（`ok`、`confirmationRequired`、`language`、`options[].index/name/source/weapon/armor/charm/skills/skillLevels/skillText/reviewJson/status/awaitingConfirmation`、`failed`、`warnings`）。
- `out/latest_pack/options_summary.md`：可直接照着回复用户的可读汇总（编号 + 完整技能列表 + 选定即导出的说明）；`language=en` 时标题、标签与显示名均为英文。
- `out/latest_pack/review/...json`：每套候选的 review 数据，选定/确认后用于导出；`language=en` 时其中的武器/防具/护石/技能/珠子/机械词条显示名也已英文，内部仍保留原生 ID 与规范结构。

必须看到 `ok: true` 且 `optionCount` 达到本次要求（多套按用户要求 2–5 套、单套 1 套）才可呈现给用户。若 `failed` 非空或出现 `DUPLICATE_OPTION_REMOVED`（某两套核心装备相同，已被去重）导致不足：调整对应 request（换武器/属性/核心技能/套装权重/护石路线）后重跑；**不要展示无效或重复方案**。

### 5. 一次回复候选，逐套列出完整技能

按 `options.json` 的 `index`（1…N）排版，每套包含：

1. **方案名**与来源（平台 + 标题 + 发布日期；本地生成就写“本地生成”）。
2. **武器**（含机械 `performance` 如“龙属性类型 · 属性激化类型”可简写）、防具/护石方向与一句定位（输出/舒适/易成型等）。
3. **完整技能列表**：直接使用该套的 `skillText` / `skills`（已经是按 `maxLevel` 封顶后的实际生效等级；不要把超上限 raw 等级当有效等级贴出）。英文请求时 `skillText` 已是英文 `Name Lv. N`，直接用英文回复，不要改回中文。
4. 说明选定后直接导出。中文示例：**回复「第N套」后，我会直接校验并导出 JSON 到 Mod 读取目录 `reframework\data\WildsLoadouts`，不再二次确认；也可以直接说调整哪些技能/武器/护石。** 英文示例：**Reply with the option number (for example, “option 1”); I will validate it and export the JSON directly to the mod read directory `reframework\data\WildsLoadouts` without asking for a second confirmation.** 若这次本地候选就是用户已选定网页候选后生成的，则按第 6 节直接导出，不再停在候选阶段。

此时用户要求调整时，修改 bundle/request 后重新跑 `--propose-only`。

### 6. 用户选择/明确确认后直接导出到 Mod 读取目录

用户说“第 N 套/要第 N 套/就这套/确认/导出第 N 套/option N”等明确选择后，直接执行（`--confirmed` 表示“用户选择即确认”，由 Agent 在选择后自动传入，不要再追问一次）：

```bash
python scripts/build_loadout_options.py --pack-dir out/latest_pack \
  --select N \
  --confirmed \
  --confirmation-note "用户选择第N套，直接导出" \
  --output "<mod读取目录>/<文件名>.json"
```

- **目标目录**：写入 Mod 读取目录 `reframework\data\WildsLoadouts`（例如 Windows 下解析到用户游戏/Mod 根目录中的该子目录）。若当前环境能直接访问该目录就直接写进去；若不能访问，则先完成导出与校验，再同步/交付最终 JSON 并说明目标路径。
- **不再二次确认**：用户从网页候选或本地候选里选第 N 套，就已经是确认；直接导出、复验、回写 `options.json` 的 `confirmed/status/json/sha256`，然后回复完整生效技能、关键警告和导出路径。
- 若 `--select` 失败或 validator 不通过，不得把失败结果当成功交付；调整 request 重跑或说明失败原因。
- 每次交付仍须提醒：写入前自行备份存档、优先空槽导入并在游戏内预览；R8 护石、机械附加技能与复原词条为模板候选，需在游戏内核对。用户改选另一套时，对新的编号重复 `--select --confirmed --output ...`。

## 自定义权重与指定技能（使用者 / Agent 都应知道）

默认权重只是启发式基线，不是官方唯一解。遇到不合适的技能组合或打法偏好时，按以下顺序处理：

1. **单次请求优先**：`requiredSkills` 必带（对象 `{name, level}` 或技能名）、`preferredSkills` 排序偏好、`forbiddenSkills` 排除、`set_bonus_weight`（0–3）调整套装权重。示例：`"requiredSkills":[{"name":"纳刀术","level":3}]`、`"forbiddenSkills":["巧击"]`。
2. **显式指定机械/护石**：`artian.focus`（攻击/会心/属性激化）、`artian.maxAttachedSkillVariants`、`artian.groupSkill`、`artian.seriesSkill`、`artian.reinforcement`；`charmPolicy` 可切 `r8_random` / `highest_production`。
3. **长期改权重**：编辑 `data/skill_policies.json` 的 `preferred` / `setBonuses` / `skillRules` / `mandatorySkills`，或 `data/playstyle_jewel_priority.json` 的分层顺序，或机械候选/复原评分表。**不要改 `data/weapons.json` 等 mhdatalab 原始快照来“改权重”**。
4. **改完必须验证**：运行 `python -m unittest discover -s tests -p "test_*.py" -v`；再跑一次真实请求的 search → propose-only → confirmed export → validate（必须 `ok: true`、`errors: []`）。向用户说明改了什么、仍有哪些 inferred 边界。

## 单套本地补全流程（用户指定/修改技能或选定网页候选后；选定后直接导出）

单套请求默认也先网页速搜候选；只有用户指定/修改技能、选定某套或明确要求本地生成时，才跑本地流程。推荐优先使用 `build_loadout_options.py --min-options 1 --propose-only`，由脚本统一生成 review 和技能摘要；若用户已选定网页候选（如“要第 1 套”），完成后立即执行 `--select 1 --confirmed --output <Mod读取目录>/<文件名>.json` 导出并校验，不再二次确认。若用户是刚提出具体技能/修改要求，则展示本地完整候选，收到用户选择/确认后直接导出。下面的 search/review/export 是底层步骤。

### 1) 写请求 JSON

```json
{
  "query": "太刀终盘毕业",
  "weaponType": "太刀",
  "element": "龙",
  "playstyle": "elemental",
  "stage": "endgame",
  "requiredSkills": [
    {"name": "弱点特效", "level": 3},
    {"name": "超会心", "level": 3}
  ],
  "preferredSkills": ["怨恨", "逆袭", "攻击", "连击"],
  "charmPolicy": "r8_random",
  "set_bonus_weight": 1.0,
  "constraints": {
    "maxCandidates": 3,
    "maxWeapons": 3,
    "maxCharms": 24,
    "maxDecorationPlans": 4
  }
}
```

- `charmPolicy`：默认 `r8_random`（R8 盛世护石鉴定护石，B 方案）；需要固定生产护石兜底时写 `highest_production`（或 `preferProductionCharm: true`）。
- `set_bonus_weight`：0–3，默认 `1.0`；调高更偏向 `skill_policies.json` 中的套装/组合技能，调低回到纯技能/孔位评分。超出范围会截断并告警。
- `verifyDump`：默认 `false`（不触发 dump）；仅显式设为 `true` 时追加“请提供 dump 核对”的 warning。

- `weaponType` / `weaponTypeKey`：中文或缩写均可（`太刀/ls`、`双刀/db`、`轻弩/lbg`、`弓/bow`…）。
- `element`：可选；`fire/water/ice/thunder/dragon` 或 `poison/paralysis/sleep/blast`（中文亦可）。它决定武器属性标签与 `X属性类型`，**不再单独决定机械词条分支**。
- `playstyle` / `ammoType`（可选，推荐给弩/弓/异常武器写明）：`physical/raw/normal/pierce/spread/elemental/attribute/status` 或中文 `物理流/攻击流/通常弹/贯通弹/散弹/属性弹/属性瓶/异常弹/麻痹弹` 等。`playstyle` 与 `ammoType` 都接受别名；`ammoType` 也可写 `normal/pierce/spread/elemental/status`。
- `artian.focus`（可选）：`攻击激化` / `会心激化` / `属性激化`（或 `attack/affinity/attribute`），优先级高于查询推断，用于机械激化类型与分支判定。
- `artian.branch`（可选）：强制 `physical` / `elemental` 分支；一般不需要写。与 `playstyle/ammoType` 或 `focus` 冲突时会给出 `ARTIAN_STYLE_FOCUS_CONFLICT` 并遵循显式 focus（attack/attribute）分支。
- `requiredSkills`：硬需求；可对象 `{name, level}` 或字符串（仅给名时按 maxLevel 推断并告警）。
- `preferredSkills`：排序偏好，不强制；光束/最终评分会按 `skill_policies.json` 的 preferred 顺序与 `playstyle_jewel_priority.json` 权重给分。
- `forbiddenSkills`：排除技能。
- `constraints`：`maxWeapons/maxCharms/beamWidth/topPiecesPerPart/maxArmorStates/maxCandidates/maxDecorationPlans`、`searchMode` 等。默认 `searchMode="fast"`（`maxCharms=16 / beamWidth=800 / maxArmorStates=2000 / maxCandidates=6`）；需要更宽备选时写 `searchMode="thorough"`（`24 / 1200 / 3000 / 12`）或直接覆盖单项。
- 机械附加技能/复原词条（一般不用手动写）：`artian: {maxAttachedSkillVariants, branch, groupSkill, seriesSkill, reinforcement, performance, production, focus, confirmedInstance}`。
  - 默认自动模式：先按请求/查询/技能解析玩法分支（见上），再从 `data/artian_attached_skills.json` 对应武器×物理/属性候选池取前 `maxAttachedSkillVariants`（默认 4，上限 8）个合法 pair 分别评分；无法唯一判定时对 physical 与 elemental 两池分别取候选（每池最多 4），全部一起评分；rank 1 为综合分最高者，全部标记 `inferred=true`。
  - 显式指定 `groupSkill`/`seriesSkill`：强制使用指定 pair（省略一侧时用该分支最高优先级候选补齐），并校验 `groupSkill∈groupBonus`、`seriesSkill∈setBonus`；写反或未知名称会直接拒绝构建。
  - 显式指定 `reinforcement`：逐条校验 5 条词条合法性与 EX/分类数量上限，并覆盖所有分支；不指定则按玩法分支从 `restorationVariants` 动态评分选择（branch 不明确时两池各选最优并随完整配装评分）。
- 关闭机械：`preferMechanical: false` 或 `constraints.preferMechanical: false`。
- 副武器：默认按物理/属性自动配笛子与珠子；显式指定用 `subWeapon: {"name": "护锁刃笛·加拉哈德", "decos": [...]}`（可只写 name），关闭默认写 `subWeaponPolicy: "none"`。
- 防具孔位：终盘默认限界突破孔位；需要基础孔位写 `transcendArmor: false` 或 `armorSlots: "base"`。
- `research`：可选；不联网。需要联网攻略时由 Agent 先检索并填入 `research.webClaims`。

### 2) 搜索并导出 review

```bash
python scripts/build_loadout_search.py request.json \
  --output search-result.json \
  --export-review-dir review
# 英文请求加 --lang en（或在 request 写 "language": "en"）：
python scripts/build_loadout_search.py request.json \
  --output search-result.json \
  --export-review-dir review \
  --lang en
```

`search-result.json` 中主候选（rank 1）即为综合评分最高的机械变体（有可识别 weaponType 时）；`artianAttachedSkillEvaluation` 保留所有变体的 pre/final 评分与选中 pair，`candidates[].skillTotals` 是**装入珠子后的最终技能**，`skillTotalsBeforeDecorations` 才是防具/护石/武器/套装基础技能。`warnings` 会含 `GOG_ARTIAN_TEMPLATE_DEFAULT`、`ARTIAN_TEMPLATE_SEED_USED`、`ARTIAN_ATTACHED_SKILL_*` 与 `ARTIAN_RESTORATION_*`。`review/review_01_<id>.json` 已标 `ready_to_import=true`、`user_confirmed_inference=true`，表示数据结构可进入导出；对话中若用户已选定网页候选或明确确认，则直接导出并汇报完整技能与警告；若只是用户提出技能要求后的首次本地补全，仍需先展示完整候选，收到用户选择/确认后直接导出。

### 3) 用户选择/确认后直接导出 mod v5.0 最终 JSON（使用 wilds-mod-loadout-1 格式）

选定网页候选或确认本地候选后即可直接执行本步，并把文件输出到 Mod 读取目录 `reframework\data\WildsLoadouts`：

```bash
python scripts/build_loadout_json.py review/review_01_91.json out/01_太刀终盘毕业.json
# 英文请求 / 英文 review 导出英文显示名：
python scripts/build_loadout_json.py review/review_01_91.json out/long_sword_endgame.json --lang en
```

若走 `build_loadout_options.py` 单套流程，则使用 `--select 1 --confirmed --output <Mod读取目录>/<文件名>.json`，脚本会自动完成等价导出、复验和确认回写；用户已经选定第 1 套时不要再追问确认。

导出会生成 mod 真正读取的结构：

- 顶层：`format: "wilds-mod-loadout-1"`、`version: 4`、`name`（无 `01_` 等排序前缀；英文请求自动生成 `Dragon Dual Blades Endgame Build` 这类英文名）、`nativeIdSchema: "mhwilds-native-id-1"`（多语言主键标记）。`--lang en` 时下面所有显示名/技能键/机械词条名与 `analysis` 技能键均为英文；`--lang` 省略时 `build_loadout_json.py` 按 review 装备名自动判断中/英。
- `weapon`：`slotIndex: 0`、`name`、`weaponTypeId`（0–13）、`slots`、`decos`（固定 3 格字符串/null，按槽位序号对齐）、`nativeId/nativeRawId`、`decoIds`；机械武器带 `artian` 对象。
- `artian`：`gogma`、`performance`、`production`（3 项）、**`groupSkill`（组合技能，如霸主之魂）**、**`seriesSkill`（系列技能，如巨戟龙的默示录/黑蚀龙之力）**、`reinforcement`（5 项）、`inferred`（最终 mod JSON 保持 v4.7 既有字段）；以及原生字段 `performanceType`、`performanceRowId`、`elementKey`、`artianSkillType`、`groupSkillId`、`seriesSkillId`、`productionIds`、`reinforcementIds`。搜索结果 `weapon.artianSpec` 与审查载荷 `weapon.artian` 另含玩法分支审计信息 `branch`、`focus`、`playstyle`、`variantId`、`attachedSkillSelection`、`restorationSelection`。
- `subWeapon`（test.14，`slotIndex: 7`）：默认副武器笛子，含 `name/weaponTypeId/slots/decos/id/rarity/source/branch/note`；`subWeaponPolicy="none"` 时省略。珠子分配 `slotRef.source="subWeapon"`，不参与主配装技能合计。
- `armor`：按头/胸/腕/腰/腿顺序，`slotIndex: 1..5`、`part: 0..4`、`upgrade: "max"`、`decos` 固定 3 格字符串/null、`nativeSeriesId/nativePartId/nativeGenders`、`decoIds`；终盘搜索使用限界突破后 `slots`（R5/R6）。
- `charm`：`slotIndex: 6`、`name`、`skillNames` 映射 `{技能名: 等级}`、`decos` 3 格、`decoIds`；固定护石带 `nativeTypeId/nativeLevel`，随机/自定义护石带 `skillRefs:[{id, name, level}]`（原生 `app.HunterDef.Skill` ID，导入时优先于名称）。R8 鉴定护石额外输出 mod v4.7 字段：`random: true`、`custom: true`、`charmRank: 8`、`charmTypeId: 192`、`slotLevels: [1,1,1]`、`slotCode: "1111"`；固定生产护石为 `random: false`、`charmRank/rarity`，无孔位数据时 `decos` 填 null。
- 珠子 `decos` 固定 3 格字符串/null，按 `slotIndex` 对齐；余孔会按打法优先级补满，`analysis.fullSlotCoverage` 与 `analysis.unfilledSlots` 可审计。
- 额外保留 `decoration_assignments` / `analysis` 供审计，mod 忽略。

### 4) 校验（必须通过后再交付）

```bash
python scripts/validate_loadout.py out/01_太刀终盘毕业.json
```

- `ok: true` 且 `errors: []` 才可交付。`validate_loadout.py` 会自动把英文显示名校验收敛回中文规范键再核对，因此英文导出 JSON 也能离线校验通过。
- 校验覆盖：format/version、武器/副武器/防具/护石与快照 name+id、武器/副武器 `weaponTypeId`、副武器孔位与珠子（`SUBWEAPON_*` 错误码）、R5/R6 防具基础或限界突破孔位均接受、孔位数量/等级、珠子孔级与武器/防具/护石孔型（R8 护石槽第 1 个为武器孔、后 2 个为防具孔）、`decos` 按 slotIndex 与 `decoration_assignments` 对齐、机械 `artian` 字段（performance 格式、production×3、reinforcement×5 合法词条、**同词条 EX≤2 与分类总数上限：攻击 5 / 属性 4 / 会心 3 / 锋利度·装填 2**、**`groupSkill` 必须属于 `armor.json groupBonus`、`seriesSkill` 必须属于 `setBonus`，写反/未知分别报 `ARTIAN_GROUP_SKILL_INVALID` / `ARTIAN_SERIES_SKILL_INVALID`**）、**R8 护石技能池/等级/孔模板严格匹配（错误码 `R8_CHARM_TEMPLATE_VIOLATION` / `R8_CHARM_SLOT_VIOLATION`）**、护石技能计入总技能上限。
- 复原词条规则来自 `data/artian_mechanical_bases.json` 的 `restorationRules`（社区观测口径）：允许 5 条全 EX，但必须分布在不同类别且每类 EX 不超 2（例如 攻击EX×2 + 会心EX×2 + 属性EX×1 合法；攻击EX×3 非法）。
- 超上限技能点（例如 4/3）按游戏内封顶 3/3 生效，只记 `SKILL_LEVEL_OVER_CAP` warning，不阻断导入。
- 通过校验会给 `DATABASE_SNAPSHOT_CHECKED` warning（本地快照校验通过；无需 dump）。不要再输出“必须 REFramework dump”一类阻断要求。

## 14 类巨戟机械基底与 weaponTypeId

数据文件：`data/artian_mechanical_bases.json`（基底名与 `data/weapons.json` 中真实记录匹配，均带 3×3 孔位；按会心/属性方向选变体）。

| key | weaponTypeId | 基底名 |
|---|---|---|
| gs | 0 | 忘却之碑英勇大剑 |
| sns | 1 | 破灭祷词之凿 |
| db | 2 | 永别破镜之钥 |
| ls | 3 | 斩罪武具次元刀 |
| hammer | 4 | 禁戒牢狱汪克尔 |
| hh | 5 | 暗黑舞姬音响 |
| lance | 6 | 天涯圣枪摩天楼 |
| gl | 7 | 预兆先知创世纪 |
| sa | 8 | 邪念征服锯刃 |
| cb | 9 | 代价的深渊齿轮 |
| ig | 10 | 堕世之泪双重螺旋 |
| bow | 11 | 亡国的丘比特之足 |
| lbg | 13 | 荆冠受难英魂灭尽 |
| hbg | 12 | 战栗统治抓取者 |

> `lbg` 基底以 `data/artian_mechanical_bases.json` 为准。

### 动态理想模板与候选池（0.5.4-test.15）

- `production`：默认 `["基础攻击力增强","基础攻击力增强","基础攻击力增强"]`。
- **语义固定**：`groupSkill` = 组合技能（`armor.json groupBonus`，如 `霸主之魂`）；`seriesSkill` = 系列技能（`armor.json setBonus`，如 `黑蚀龙之力`、`巨戟龙的默示录`）。字段不再写反，显式指定时也会校验分类。
- **玩法分支优先于 element**：
  - 明确 `artian.focus=攻击激化` → physical；`属性激化` → elemental（标记 `focus` 可覆盖 playstyle/ammoType 冲突并告警）。
  - 明确 `playstyle/ammoType` → 物理类（`normal` 通常弹、`pierce` 贯通、`spread` 散弹、`raw/physical`）走 physical；`elemental/attribute` 或 `属性弹/属性瓶` 走 elemental；`status/异常弹` 标为待判定。
  - 查询关键词（如“麻痹 攻击激化 通常弹轻弩”）与 required/preferred 技能（如“通常弹·通常箭强化” / “属性攻击强化、会心击【属性】”）可自动推断分支。
  - 只给 `element`、未给玩法和激化时：同时评估 physical 与 elemental 两池（每池默认取前 4 个 pair），**test.12 起两分支各自独立生成护石候选、套装规则、珠子权重与 `armor_pool`，再分别评估复原词条与机械 pair**，最终按完整配装 `finalCompositeScore` 选优，并输出 `ARTIAN_BRANCH_AMBIGUOUS_BOTH`、`ARTIAN_BRANCH_SEPARATE_SEARCH`、`evaluatedBranches` 与 `branchSearchConfigs`。
  - 查询关键词补充：`校服`/`怨恨流`/`拔刀流`→物理；`通常弹流`/`速射`→通常弹；`贯通流`→贯通弹；`刚射`/`散弹`→散弹；`属性弹` 优先于 `速射`。
  - `element` 只作为武器属性标签：例如 `element=麻痹` + `攻击激化` + `通常弹` → performance `麻痹属性类型 · 攻击激化类型`，但 `artianSpec.branch=physical`，复原走 `gunner_physical`，不选属性强化。
- **附加技能动态候选**：`data/artian_attached_skills.json` 按 14 类武器 × 物理/属性建立合法候选池（pool 结构保留，分支由上述规则解析；含 `status`、`source`、`priority`、`evidence` 与 `branchSelection` 说明）。默认按分支取优先级前 4 个 pair（可用 `artian.maxAttachedSkillVariants` 调到最多 8），分别用同一批防具/护石/孔位计算实际 bonusCounts→套装技能、必带缺口、加权技能分、余孔输出与最终 `finalCompositeScore`，最高者为 rank 1。所有自动候选标记 `inferred=true`、`gameVerified=false`，导入前需在游戏内重抽核对。
- **复原词条动态评分**：`data/artian_mechanical_bases.json` 的 `restorationVariants` 覆盖 `melee/bow/gunner × physical/elemental`，如物理近战支持 `攻击EX×2+会心EX+锋利/装填EX+会心Ⅲ` 等高分会心 EX+Ⅲ 混合；属性分支支持 `属性EX×2+属性Ⅱ×2+锋利/装填EX` 等属性 4 条上限方案（游戏只有属性强化Ⅰ/Ⅱ/EX、锋利度/装填强化Ⅰ/EX，不存在属性强化Ⅲ，候选按 `restorationRules.gradeWhitelist` 校验）。`restorationScoringWeights` 按近战/弓/弩分支给 `attack/affinity/element/sharpnessOrReload` 近似面板权重，得最高分者入选；每条候选都校验 EX≤2 与分类总数上限。输出 `restorationSelections` 保留各分支评估，`restoration` 为 rank 1 实际使用的词条。
- **太刀权重校正（test.8/9/15）**：`skill_policies.json` 与 `playstyle_jewel_priority.json` 中太刀（物理与属性）把 `怨恨`、`逆袭` 排在 `连击` 前；`mandatorySkills` 固定纳刀术3；`skillRules` 确保巧击不会再与怨恨同装；`compile_skill_weights` 把 preferred 顺序与 playstyle 权重合并进束搜索和最终评分，珠子补孔顺序也按同一权重。
- **套装摘要与溢出罚分（test.12）**：候选与 review `analysis` 输出 `activatedBonuses`（仅列实际达到阈值且有发动技能的系列/组合技能，含贡献件与机械武器标记）；技能有效分按 `min(level,maxLevel)` 计算，每溢出 1 级扣 15 分，输出 `overCap`（skill/rawLevel/maxLevel/overLevel/penalty）与 `overCapPenalty`。`build_loadout_json.py` 会把这些分析字段和 `meta.evaluatedBranches/searchBranch` 带入最终 JSON。
- 以上均为内置目标模板/候选评分，`inferred: true`；不代表真实随机鉴定结果。机械 `groupSkill` / `seriesSkill` 各按 1 件计入套装搜索（`countingPolicy=verified_template`），最终是否发动仍以游戏内显示为准。

## 截图 / 手动配装模式（保留）

当用户提供装备/护石/珠子截图或文本而非目标搜索时：

1. 按 `templates/raw_recognition.json` 记录字段与来源（`image/text/database/inferred/unknown`）。
2. 名称归一化：`scripts/normalize_names.py`、`data/skills.json`；无法匹配不要猜，写入 `unresolved_names`。
3. 缺珠子/孔位时可用 `scripts/enumerate_decorations.py` 或搜索器枚举候选，保留 `source=inferred` 与 `DECORATIONS_INFERRED`。test.11 起 `search()` 会跳过对当前缺口零贡献的珠子候选并预计算技能映射，纯防具孔辅助珠场景不会因展开无关珠子耗尽节点而误报 `DECORATION_CANNOT_COVER`。
4. 固定生产护石在快照中无孔位（`slots=null`），不要臆造固定护石孔；目标搜索模式默认 R8 鉴定护石，按 `data/random_charm_rules.json` 严格匹配技能池/孔模板生成，截图还原模式则以用户图中实际护石技能/孔位为准并如实记录来源。
5. 同样用 `build_loadout_json.py` 导出 + `validate_loadout.py` 校验；用户提供已确认实例时按其真实词条覆盖 `artian`，将 `inferred` 改为 `false`。
6. 手动/截图 review 如无 `subWeapon` 且未写 `subWeaponPolicy="none"`，`build_loadout_json.py` 也会按物理/属性自动补默认副武器笛子（物理/属性推断规则同上）；原截图 R6 防具已按限界突破孔位数珠子时，校验同时接受基础与突破孔位。

## 搜索/排序口径

- 武器：按 weaponType、属性/异常、`isFinal`、策略特征过滤；筛完为空会放宽并告警。
- 防具束搜索：按必带/偏好技能、防御、孔位、`set_bonus_weight` 加权的套装评分；初始 `bonusCounts` 含首选机械变体的 `groupSkill/seriesSkill` 各 1 件（`groupSkill` 走 groupBonus，`seriesSkill` 走 setBonus）。`compile_skill_weights` 把 preferred 顺序权重和 playstyle 权重合并入束搜索与 final skill score；默认 `searchMode="fast"` 用预计算未来部位上限 + 缓存防具状态提速；零候选先切 `searchMode="thorough"` 或增大 `beamWidth/topPiecesPerPart/maxArmorStates`，不要解释为“没有配装”。
- 护石：默认生成并评估 R8 盛世护石鉴定候选（技能池精确匹配：每个技能等级必须落在对应池；孔模板合法且默认最高 3×1 孔），不同技能组合分别保留；`charmPolicy="highest_production"` 时只选固定生产护石并优先 R8/高等级。
- 机械附加技能多变量评估：为每个合法 pair 生成独立 `variantId`（保留真实数据库武器 id），复用同一批 `armor_pool` 分别重算实际 bonusCounts→系列/组合技能、`setScore`、加权技能分、必带/preferred 缺口与余孔输出；所有机械变体各物化一个最佳状态，装珠后用 `finalCompositeScore = setScore + finalSkillScore + weaponScore` 排序，最高分变体进入 rank 1（其余变体记录在 `artianAttachedSkillEvaluation.evaluatedPairs`，不重复占输出候选）。`materializedCandidate` 的 `skillTotals` 为装入珠子后的最终技能。
- 套装/组合技能：按 `bonusSkillId` 计数（α/β 混穿可累计；跨系列标记单独计；机械武器 `groupSkill`(groupBonus) 与 `seriesSkill`(setBonus) 各计 1 件）；实际发动以游戏内显示为准。
- 复原词条：按玩法分支决定候选池（physical/elemental），先校验候选合法（EX≤2、分类总数上限），再按 `restorationScoringWeights[family]` 计算近似面板分，最高者入选；多分支时每个分支各自选最优后再随完整配装评分；显式 `artian.reinforcement` 强制使用并做同样校验。输出 `restorationSelection` / `restorationSelections` 记录分支、选择模式、评分和候选评估摘要。
- 珠子装箱：带 `slotType`（weapon/armor）过滤，先 DFS 覆盖必带缺口，再按 `playstyle_jewel_priority.json` 贪心填满余孔（核心输出→次级输出→舒适→生存），不超技能上限；`DECORATIONS_INFERRED` / `DECORATIONS_REMAINING_FILLED` 提示模板候选。
- 候选排序（test.12）：先看要求是否可由装备或珠子满足（`requiredMet or decorationCovered`），再优先 `isMechanicalDefault`；随后按装珠后剩余必带缺口、**完整配装 `finalCompositeScore`（已扣溢出罚分）**、preferred 缺口、`setScore`、防御排序。机械多 variant 中只在最终输出保留最高分 pair，因此默认终盘 rank 1 是综合评分最优的机械模板；双分支也按同一完整配装综合分选优。
- 装饰珠枚举（test.12）：`search()` 跳过零贡献候选后，合并等价候选并按「孔级不更高、缺口增益逐项不低于、无关技能点数不多于」做支配剪枝；护石/武器/防具孔类型过滤保持不变。
- 机械搜索数值（`productionBonuses/restorationBonuses` 映射）只用于排序，不折算成普通技能点；套装技能贡献作为模板件数参与搜索，不冒充实机验证。

## 常用警告代码

| 代码 | 级别 | 含义 |
|---|---|---|
| `GOG_ARTIAN_TEMPLATE_DEFAULT` | info | 终盘默认已使用巨戟机械理想模板，常规武器保留对照 |
| `ARTIAN_TEMPLATE_SEED_USED` | info | 已生成 mod v4.7 `artian` 模板字段；非实机随机鉴定记录 |
| `ARTIAN_IDEAL_TEMPLATE_DEFAULT` | info | review meta 中标注默认机械模板来源与边界 |
| `ARTIAN_BRANCH_SEPARATE_SEARCH` | info | test.12 双分支已分别独立完成护石/防具/孔位/珠子/复原/机械 pair 全流程评估 |
| `DEFAULT_SUBWEAPON_HORN_ADDED` | info | 未指定副武器，已按物理/属性补默认笛子并补合法武器珠（模板建议，可覆盖或关闭） |
| `SUBWEAPON_SKILLS_NOT_COUNTED` | info | 副武器（slot7）仅备用，不参与主配装技能合计校验 |
| `SUBWEAPON_SLOT_MISMATCH` / `SUBWEAPON_NOT_IN_DATABASE` / `SUBWEAPON_TYPE_ID_MISMATCH` | error | 副武器孔位/数据库/类型 ID 与快照不符 |
| `SKILL_OVER_CAP_PENALTY` | warning | 技能原始点数超过上限，已按每级 15 分扣分并输出 overCap 明细 |
| `GOG_ARTIAN_TEMPLATE_NOT_USED` | info | 指定了武器/关闭机械/非终盘，本次未使用默认机械 |
| `ARTIAN_DEFAULT_WEAPON_TYPE_REQUIRED` | warning | 未给可识别 weaponType，无法确定机械基底 |
| `ARTIAN_BASE_UNRESOLVED` / `ARTIAN_BASE_NOT_IN_DATABASE` | warning | 基底映射缺失或快照中找不到基底名 |
| `ARTIAN_BRANCH_RESOLVED` | info | 已按 playstyle/ammoType/focus/查询/技能推断为单一机械分支（physical/elemental） |
| `ARTIAN_BRANCH_AMBIGUOUS_BOTH` | warning | 分支不明确，已同时评估物理与属性两套附加技能/复原词条候选并以完整配装综合分选优 |
| `ARTIAN_STYLE_FOCUS_CONFLICT` | warning | playstyle/ammoType 与显式 focus 冲突，已按显式 focus 选分支 |
| `ARTIAN_ATTACHED_SKILL_AUTO_CANDIDATES` | info | 已按玩法分支候选池生成多个合法附加技能 pair 并复用同一批防具/护石/孔位评估 |
| `ARTIAN_ATTACHED_SKILL_INFERRED` | warning | 自动附加技能 pair 为模板候选（inferred），需游戏内重抽核对 |
| `ARTIAN_ATTACHED_SKILL_SELECTED` | info | rank 1 机械附件 pair 及各变体综合评分结果 |
| `ARTIAN_ATTACHED_SKILL_EXPLICIT` | info | 已强制使用请求指定的附加技能 pair（分类校验通过） |
| `ARTIAN_RESTORATION_DYNAMIC_SELECTED` | info | 复原词条已从对应玩法分支候选池动态评分选择（inferred；多分支时逐分支记录） |
| `ARTIAN_RESTORATION_EXPLICIT` | info | 已使用请求指定的 5 条复原词条并通过规则校验 |
| `ARTIAN_RESTORATION_INVALID` / `ARTIAN_RESTORATION_UNKNOWN` / `ARTIAN_RESTORATION_GRADE_INVALID` | error | 复原词条数量/名称/等级非法 |
| `ARTIAN_RESTORATION_EX_LIMIT` / `ARTIAN_RESTORATION_COUNT_LIMIT` | error | 复原候选违反同类 EX≤2 或分类总数上限 |
| `ARTIAN_GROUP_SKILL_INVALID` / `ARTIAN_SERIES_SKILL_INVALID` | error | groupSkill 不是 groupBonus 组合技能或 seriesSkill 不是 setBonus 系列技能（含字段写反） |
| `ARTIAN_BUILD_REJECTED` | error | 显式机械 pair/复原词条校验失败，脚本拒绝写入输出 |
| `ARTIAN_ATTACHED_SKILL_MISMATCH` / `ARTIAN_ATTACHED_SKILL_INFERRED_MISMATCH` | error | artian 主字段与 attachedSkillSelection 审计字段不一致或 inferred 状态矛盾 |
| `DECORATIONS_INFERRED` | warning | 珠子为按缺口/孔位枚举/余孔补珠的模板候选 |
| `DECORATIONS_REMAINING_FILLED` | info | 硬性缺口满足后已按武器打法优先级补满余孔 |
| `DECORATION_EMPTY_SLOTS` | warning | 仍有合法孔位没有不超上限的珠子可补 |
| `R8_RANDOM_CHARM_INFERRED` | warning | 当前护石是 R8 技能池/孔模板生成的鉴定护石候选，非实机鉴定记录 |
| `R8_RANDOM_CHARM_VALIDATED` | warning | 校验通过：R8 技能组合命中官方技能池模板且槽位合法 |
| `R8_CHARM_TEMPLATE_VIOLATION` | error | 随机护石技能/等级不匹配 R8 技能池模板 |
| `R8_CHARM_SLOT_VIOLATION` | error | 随机护石槽位等级/类型不匹配 R8 孔模板 |
| `HIGHEST_PRODUCTION_CHARM_FALLBACK` | info | 已切换到最高等级固定生产护石兜底路线 |
| `SET_BONUS_WEIGHT_CLAMPED` | warning | `set_bonus_weight` 超出 0–3，已截断 |
| `DUMP_CHECK_REQUESTED` | warning | 显式请求核对 dump；本 skill 默认不运行 dump |
| `CHARM_SLOTS_NOT_AVAILABLE` | warning | 固定生产护石表无孔位，未计入护石孔 |
| `SERIES_BONUS_VALIDATED` | info | 套装/组合技能已按本地阈值计算 |
| `WEB_RESEARCH_SKIPPED` | info | 本地脚本未联网；网页速搜候选由 Agent 的搜索工具完成 |
| `POLICY_SEED_USED` / `POLICY_SET_SEED_USED` | info | 用户未指定技能时用了启发式策略预填 |
| `MANDATORY_SKILL_ADDED` / `MANDATORY_SKILL_EXCLUDED` | info/warning | 已加入武器基线必出技能（太刀纳刀术3），或用户显式排除了该基线技能 |
| `SKILL_CONFLICT_RESOLVED` / `SKILL_CONFLICT_EXPLICIT` | info/warning | 已自动移除互斥偏好并禁止再引入；或用户把互斥技能都设为硬需求，需人工取舍 |
| `SKILL_SYNERGY_ADDED` / `SKILL_SYNERGY_BLOCKED` | info/warning | 已自动加入绑定偏好（如怨恨→逆袭）；或绑定技能已被用户排除 |
| `REQUIRED_LEVEL_INFERRED` | warning | 必带技能只给名未给等级，按 maxLevel 处理 |
| `SKILL_LEVEL_OVER_CAP` | warning | 技能点超过上限，游戏内按上限生效；不阻断导入 |
| `DECORATION_SLOT_INCOMPATIBLE` | error | 珠子孔级或武器/防具孔型不匹配 |
| `WEAPON_TYPE_ID_MISMATCH` | error | weaponTypeId 与武器类型不符 |
| `INVALID_ARTIAN_FIELDS` | error | artian performance/production/reinforcement 等字段非法 |
| `ARTIAN_EX_COUNT_EXCEEDED` | error | 同一复原词条的 EX 超过 2 条（如 攻击EX×3） |
| `ARTIAN_CATEGORY_COUNT_EXCEEDED` | error | 同一类复原词条总数超过上限：攻击 5 / 属性 4 / 会心 3 / 锋利度·装填 2 |
| `FLAT_DECOS_MISMATCH` | error | `decos` 与 `decoration_assignments` 按 slotIndex 不一致 |
| `INFERRED_NOT_CONFIRMED` / `MISSING_FIELDS_NOT_RESOLVED` | error | 未确认或有缺失却标记 ready_to_import=true |
| `DATABASE_SNAPSHOT_CHECKED` | warning | 已按内置快照与 mod 字段规则校验通过；无需 dump |

## 数据与更新（仅在用户要求时）

- 内置数据：`data/weapons.json`（1188 把）、`data/armor.json`（714 件/194 系列）、`data/decorations.json`（361 珠）、`data/charms.json`（187 固定护石）、`data/skills.json`（246 条技能/42 系列）、`data/skill_policies.json`（14 类武器启发式 + 太刀 test.8/9 权重）、`data/playstyle_jewel_priority.json`（14 类武器×物理/属性余孔珠子优先级 + 太刀怨恨/逆袭排序，test.10 分支说明）、`data/random_charm_rules.json`（R8 随机护石技能池/孔模板）、`data/artian_attached_skills.json`（14×2 附加技能 pair 候选池，groupBonus/setBonus 分类校验，含 `branchSelection` test.10 说明）、`data/artian_build_templates.json`、`data/artian_weapon_overrides.json`、`data/artian_mechanical_bases.json`（含 `defaults` 正确语义、`restorationVariants`、`restorationScoringWeights`、`restorationRules`，test.10 分支说明）。
- mhdatalab 快照抓取时间 2026-12-24；原始压缩响应保存在 `data/raw/mhdatalab/`。
- 游戏更新后由用户触发刷新（不要在生成配装时自动做）：

```bash
python scripts/fetch_mhdatalab_data.py --build
python scripts/fetch_mhdatalab_data.py --only decorations,weapon/gs
python scripts/fetch_mhdatalab_data.py --discover --build
```

- 若新版本改动巨戟机械基底名、weaponTypeId 或词条名，手动更新 `data/artian_mechanical_bases.json` 后重跑测试。
- `scripts/import_reframework_dump.py` 仅为可选手动补表工具；默认流程**不需要**也不调用 dump。
- 旧 Kiranico 脚本仅审计历史，不用于枚举。

## 边界

- 本 Skill：目标搜索、截图/文本结构化、名称归一化、技能缺口、珠子装箱、机械模板、校验、JSON 导出。
- WildsLoadoutsManager v5.0 Lua mod（v5.0 原生 ID 优先；v4.9 起写入 R5/R6 限界突破并自动补默认副武器笛）：扫描 `reframework/data/WildsLoadouts/*.json`，解析并导入/生成装备、珠子、护石；它读取本 Skill 导出的字段结构。
- 本 Skill 不写存档、不保证每个词条组合是实机随机鉴定所得；版本更新/实机差异由用户导入前备份并在游戏内核对。
- 所有默认技能顺序、套装权重、余孔优先级与机械评分权重均为可编辑启发式；用户或 Agent 可用请求字段显式指定技能，也可按实战环境修改权重表并重新测试。

安装、打包与使用示例见 `README.md`；数据来源与版权声明见 `NOTICE.md`。