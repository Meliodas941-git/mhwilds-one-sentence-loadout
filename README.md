# 一句话配装 · MH Wilds
### One-Sentence Loadout · Monster Hunter Wilds

作者：**@Meliodas哒**<br>
*Author: **@Meliodas哒***

本仓库收录配套发布的两部分：`Skill/` 与 `Mod/`。<br>
*This repository contains the two paired release parts: `Skill/` and `Mod/`.*

- **Mod（游戏内）**：把配装 JSON 导入《怪物猎人：荒野》的个人配装预设。<br>
  *Mod (in-game): imports loadout JSON into Monster Hunter Wilds personal loadout slots.*
- **Skill（游戏外，可选）**：给支持 Agent Skill 的 AI Agent 使用，把一句话需求、配装截图或技能需求转成可导入 JSON。Skill 不是游戏内模组，不装进 REFramework，也不出现在 Mod 管理器里。<br>
  *Skill (outside the game, optional): used by Agent Skill-capable AI assistants to turn a one-sentence request, build screenshot, or skill requirement list into importable JSON. It is not an in-game mod and does not run inside REFramework or the Mod Manager.*

## 近期更新
**What's New**

- **v5.1.0 全语言适配（Skill v5.1.0 + Mod v5.0.0）**：导入链路改用游戏原生 ID 主键，中文、英文及其他游戏界面语言客户端都能导入；英文提问时候选、review 与导出 JSON 的显示名全部英文，中文提问保持中文。<br>
  *Native-ID language independence (Skill v5.1.0 + Mod v5.0.0): imports now use native game enum IDs and work on Chinese, English, and other game UI languages. English requests get fully English display names across candidates, reviews, and exported JSON; Chinese requests stay Chinese.*
- **默认先网页速搜候选，选定即直接导出**：只给武器/套数时先输出近期网页速览候选（2–5 套，默认 3 套）；选第 N 套即视为确认，本地快照补全、校验并直接导出到 `reframework\data\WildsLoadouts`，不再二次确认。<br>
  *Web-first candidates, direct export on selection: weapon/count-only requests first show 2–5 recent web candidates (3 by default). Selecting option N confirms it: the Skill completes it with local snapshots, validates it, and exports directly to `reframework\data\WildsLoadouts` without a second confirmation.*
- 完整中英文更新说明见 [`RELEASE_NOTES.md`](RELEASE_NOTES.md) 与 [Releases](https://github.com/Meliodas941-git/mhwilds-one-sentence-loadout/releases)。<br>
  *See [`RELEASE_NOTES.md`](RELEASE_NOTES.md) and [Releases](https://github.com/Meliodas941-git/mhwilds-one-sentence-loadout/releases) for full bilingual release notes.*

## 目录
**Contents**

- `Skill/mhwilds-loadout-image-json/` — Skill 完整源码（v5.1.0），包含本地数据快照、离线校验、搜索与导出脚本，把配装截图 / 终盘目标 / 技能需求转换为 WildsLoadoutsManager v5.0 可导入 JSON。<br>
  *Full Skill source (v5.1.0), including local data snapshots, offline validation, search and export scripts. Converts screenshots, endgame goals, or skill requirements into JSON importable by WildsLoadoutsManager v5.0.*
- `Skill/mhwilds-loadout-image-json-skill-v5.1.0.zip` — Skill 发布包（解压得到同名顶层文件夹）。<br>
  *Skill release package (extracts to a top-level folder of the same name).*
- `Mod/WildsLoadoutsManager-v5.0.0/` — REFramework 模组脚本与说明（中文 / English 双语界面）。<br>
  *REFramework mod scripts, install notes, and notices (bilingual Chinese / English UI; native-ID-first import).*
- `Mod/WildsLoadoutsManager-v5.0.0.zip` — Mod 发布包（保留 `reframework/autorun` 层级，不含示例 JSON）。<br>
  *Mod release package (preserves the `reframework/autorun` hierarchy; contains no sample JSON).*

## 功能要点
**Highlights**

- 终盘默认生成巨戟机械武器理想模板与 R8 鉴定护石候选，所有孔位自动补珠，并用本地快照离线校验。<br>
  *Endgame builds default to ideal Gogma Artian weapon templates and R8 appraisal charm candidates, fill all available slots, and validate offline against local snapshots.*

- **原生 ID、全语言可用（v5.1.0）**：Skill 自动导出的 JSON 带 `nativeIdSchema: "mhwilds-native-id-1"`；Mod 按游戏原生枚举 ID 匹配武器、防具、固定/随机护石、装饰珠与机械词条，中文、英文及其他游戏界面语言都不再依赖本地化名称；旧 v5.0.0 名称型 JSON 保留兼容回退。<br>
  *Native-ID-first for every game language (v5.1.0): exported JSON includes `nativeIdSchema: "mhwilds-native-id-1"`, and the Mod matches weapons, armor, fixed/random charms, decorations, and Artian rolls by native game enum IDs. Chinese, English, and other game UI languages no longer depend on localized names; legacy v5.0.0 name-based JSON remains supported as a fallback.*
- 默认权重是可编辑的启发式，不是官方唯一答案；单次请求可用 `requiredSkills` / `preferredSkills` / `forbiddenSkills` / `set_bonus_weight` 指定技能与权重。<br>
  *Default weights are editable heuristics, not an official single answer. A single request can specify skills and weights with `requiredSkills` / `preferredSkills` / `forbiddenSkills` / `set_bonus_weight`.*
- 也可以直接修改 `data/skill_policies.json` 与 `data/playstyle_jewel_priority.json`，再重跑 `tests/` 与离线校验。<br>
  *You can also edit `data/skill_policies.json` and `data/playstyle_jewel_priority.json` directly, then rerun `tests/` and offline validation.*
- 技能相性规则：巧击与怨恨互斥（默认保留怨恨）、怨恨绑定逆袭；太刀基线必出纳刀术 3；双刀 / 操虫棍 / 弓在输出技能满足后优先用余孔补体术 / 跑者。<br>
  *Skill compatibility rules: Adrenaline Rush and Resentment are mutually exclusive (Resentment is kept by default), Resentment prefers Counterstrike, Long Sword always includes Quick Sheath 3, and Dual Blades / Insect Glaive / Bow prioritize Constitution and Marathon Runner in remaining slots after core damage skills are satisfied.*
- **默认网页速搜候选，选定即直接导出**：用户只给武器/套数时，Agent 先并行速搜近期分享并输出网页速览候选（2–5 套，未指定默认 3 套）；用户选定第 N 套即视为确认，直接本地快照补全、校验并导出 JSON 到 Mod 读取目录 `reframework\data\WildsLoadouts`，不再二次确认。用户指定/修改技能时先本地补全并展示完整候选，收到选择后直接导出。<br>
  *Web-first candidates, direct export on selection: for weapon/count-only requests, the Agent quickly researches recent shares and presents 2–5 web candidates (3 by default). Selecting option N counts as confirmation: the Skill completes it with local snapshots, validates it, and exports the JSON directly to the mod read directory `reframework\data\WildsLoadouts` without asking for a second confirmation. Explicit skill edits are completed locally and shown in full first, then exported directly after the user selects an option.*
- **英文提问全英文显示（v5.1.0）**：英文请求的候选、review 与导出 JSON 中，武器/防具/护石/珠子/技能/机械词条显示名全部英文；内部仍使用原生 ID 与中文规范键搜索/校验，中文请求保持中文显示。<br>
  *English display for English requests (v5.1.0): candidates, review files, and exported JSON use English display names for weapons, armor, charms, decorations, skills, and Artian rolls, while internal search and validation still use native IDs and canonical keys. Chinese requests remain in Chinese.*

## 快速使用
**Quick Start**

在支持 Agent Skill 的 AI Agent 中安装 `mhwilds-loadout-image-json`，然后用一句自然语言描述需求即可：<br>
*Install `mhwilds-loadout-image-json` in an Agent Skill-capable AI assistant, then describe what you want in one sentence:*

> 生成打王锁刃龙的太刀配装，伤害优先。
>
> 来两套盾斧配装
>
> *Generate a damage-first Long Sword build for Arch-Tempered Arkveld.*
>
> *Show me three new Long Sword builds.*

只给武器/套数时默认先速搜近期网页候选；选第 N 套即视为确认，会直接本地补全、校验并导出到 `reframework\data\WildsLoadouts`，也可以直接说“第 1 套加/去掉某技能”或“改成其他属性”。<br>
*For weapon/count-only requests, the Skill first researches recent web candidates; selecting option N counts as confirmation and exports directly to `reframework\data\WildsLoadouts` after local completion and validation. You can also say “remove X from option 1” or “change the element”.*

想改权重或指定技能时，可以修改 Skill 的 `README.md` / `SKILL.md` 中的说明与 `data/` 权重表；本地校验完全离线，不调用 REFramework dump，也不读写存档。<br>
*To adjust weights or require specific skills, follow the Skill's `README.md` / `SKILL.md` and edit the tables under `data/`. Local validation is fully offline: it does not run a REFramework dump and never reads or writes your save.*

## 安装
**Installation**

**Mod**
- 手动安装：解压 `WildsLoadoutsManager-v5.0.0.zip` 到游戏根目录（保留 `reframework/autorun` 目录层级），覆盖后重启游戏。<br>
  *Manual: extract `WildsLoadoutsManager-v5.0.0.zip` into the game root directory, preserving the `reframework/autorun` hierarchy, then restart the game.*
- Fluffy Mod Manager：直接导入压缩包并启用，不要把散文件放进 Mods 目录。<br>
  *Fluffy Mod Manager: import the ZIP and enable it; do not copy loose files into the Mods folder.*
- 环境要求：REFramework + CatLib（通常随 AllInOneEditor 安装；本 Mod 不内置 CatLib，缺少会加载失败）。<br>
  *Requirements: REFramework + CatLib (usually installed with AllInOneEditor; CatLib is not bundled and the mod will fail to load without it).*
- 导入前：请备份存档，优先使用空槽位导入并在游戏内预览确认。<br>
  *Before importing: back up your save, use an empty slot first, and preview the result in game.*

**Skill**
- 把 `mhwilds-loadout-image-json` 文件夹整个放进 Agent 的技能目录（或导入发布 ZIP），不需要放进游戏目录。<br>
  *Place the whole `mhwilds-loadout-image-json` folder into your Agent's skills directory (or import the release ZIP). It does not belong in the game directory.*

## 免责声明
**Disclaimer**

- 本工具及其生成的装备、技能、珠子与护石数据均限制在游戏正常合法范围内，不提供非法数值或超出游戏规则的装备。<br>
  *This tool and the equipment, skill, decoration, and charm data it generates stay within the game's normal legal limits; no illegal stats or gear outside the game's rules are provided.*
- **非法装备无法通过 Wilds Loadouts Manager 的写入前校验，会被拒绝写入存档**。<br>
  ***Illegal equipment fails Wilds Loadouts Manager's pre-write validation and cannot be written to the save.***
- 但写入合法装备仍属于**修改存档行为**，可能违反游戏服务条款并存在**封号风险**；“数据合法”不等于官方允许修改存档。<br>
  *However, writing legal equipment is still **save modification** and may violate the game's terms of service with a **risk of account suspension**. Legal data does not mean save modification is permitted by the developer.*
- 写入前请**自行备份存档**，优先使用空槽位并在游戏内预览确认；因使用本工具造成的存档损坏、账号处罚或其他损失由使用者自行承担。若不同意，请不要使用本工具或导入生成的 JSON。<br>
  *Back up your save yourself before writing, use an empty slot first, and confirm the in-game preview. You assume all risks for save corruption, account penalties, or other loss caused by using this tool. If you do not agree, do not use the tool or import generated JSON.*

## 数据来源与声明
**Data Source & Disclaimer**

图鉴快照与配装数据来自 B站 UP主「微笑の星灵」维护的猎人工坊 **mhdatalab**：<br>
*Bestiary snapshots and loadout data come from **mhdatalab**, maintained by Bilibili creator 微笑の星灵 (Hunter's Workshop):*

- 配装器 / Set builder：https://mhdatalab.com/wilds/set-builder
- 数据基址 / Database base：https://mhdatalab.com/db/wilds/

Skill 的本地搜索、导出与校验脚本完全离线，由 `scripts/validate_loadout.py` 对照 `data/` 内本地快照执行；默认网页候选由 Agent 的搜索工具读取公开摘要，仅当用户主动运行 `scripts/fetch_mhdatalab_data.py` 刷新快照时本地脚本才联网。<br>
*The Skill's local search, export, and validation scripts are fully offline: `scripts/validate_loadout.py` checks against local snapshots under `data/`. Default web candidates come from the Agent's web-search tool reading public snippets; local scripts access the network only when the user explicitly runs `scripts/fetch_mhdatalab_data.py` to refresh snapshots.*

《怪物猎人：荒野》名称、装备 / 技能 / 珠子名称与数值等著作权、商标权归 CAPCOM CO., LTD. 或其合法权利人所有。本工具非 CAPCOM 官方产品，也不代表 REFramework、CatLib 或任何第三方模组的官方立场。<br>
*Monster Hunter Wilds names, equipment / skill / decoration names, and values are copyright and trademarks of CAPCOM CO., LTD. or their respective rights holders. This is an unofficial fan tool and is not affiliated with CAPCOM, REFramework, CatLib, or any third-party mod.*

代码部分采用 MIT 许可，见 `LICENSE`；该许可不覆盖游戏素材、第三方模组代码或公开数据库内容。完整声明见 [Skill NOTICE](Skill/mhwilds-loadout-image-json/NOTICE.md) 与 [Mod NOTICE](Mod/WildsLoadoutsManager-v5.0.0/NOTICE.md)。<br>
*Code is licensed under MIT; see `LICENSE`. This license does not cover game assets, third-party mod code, or public database content. See the [Skill NOTICE](Skill/mhwilds-loadout-image-json/NOTICE.md) and [Mod NOTICE](Mod/WildsLoadoutsManager-v5.0.0/NOTICE.md) for full notices.*
