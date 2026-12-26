# 声明与数据来源

作者：**@Meliodas哒**

## 0. 数据来源署名与离线校验（重要）

本 Skill 的图鉴快照与配装数据来自 **B站 UP主「微笑の星灵」** 维护的猎人工坊 **mhdatalab**：

- B站 UP主：**微笑の星灵**（猎人工坊作者，网站 mhdatalab.com）
- mhdatalab 配装器：https://mhdatalab.com/wilds/set-builder
- 数据基址：https://mhdatalab.com/db/wilds/

**Skill 的配装校验并不依赖某个网页，也不联网**：由 Skill 内自带的本地脚本 `scripts/validate_loadout.py` 直接读取随 Skill 打包在 `data/` 里的本地快照数据，完成离线校验。生成、导出与校验流程均不访问网页；只有用户主动运行 `scripts/fetch_mhdatalab_data.py` 刷新快照时才会联网。

感谢 B站 UP主「微笑の星灵」和猎人工坊 mhdatalab 提供的数据与配装器。完整的数据来源、条款与再分发说明见第 3 节。

`data/display_names_en.json` 的英文显示名称对齐自 **MH Wilds API（https://wilds.mhdb.io，mhdb-wilds-data）** 的英文/简体中文装备与技能数据；该表仅用于界面显示名的英文本地化，不用于数值、规则或校验；机械词条英文使用游戏/社区通用术语。游戏内名称与素材权利归 CAPCOM 所有。

## 1. 代码原创性

本 Skill 的全部 Python 脚本、JSON 结构、模板与文档均为独立编写，**没有复制或反编译 WildsLoadouts、REFramework 或任何第三方模组的源代码**，也没有把第三方模组的 Lua 文件、`reframework/` 目录或游戏资源打包进本压缩包。

脚本默认完全离线：读取随包 `data/` 中的本地快照或用户自行提供的导出 JSON 做本地解析、合并与校验；不自动访问网页，不调用、不修改游戏进程，也不内置任何游戏内内存读取逻辑。

WildsLoadouts 是独立的第三方模组，其许可、源码与更新以原作者发布渠道为准。本 Skill 不包含该模组，也不声称与其存在隶属或背书关系。

## 2. 游戏素材与商标

《怪物猎人：荒野》（Monster Hunter Wilds）、游戏名称、装备/技能/珠子名称、图标、数值与所有游戏素材的著作权、商标权归 CAPCOM CO., LTD. 或其合法权利人所有。

本 Skill 仅在“识别用户截图、整理配装数据”的必要范围内引用名称与文本，不包含游戏本体、贴图、模型、音频或任何受版权保护的素材文件。

## 3. 公开数据库来源

### 3.1 主来源：mhdatalab（v0.3.0 起）

`data/` 中的珠子、技能、防具、护石、武器等派生表，以及 `data/raw/mhdatalab/` 下的原始 JSON 快照，来自 mhdatalab《怪物猎人：荒野》配装数据库：

- 配装器：https://mhdatalab.com/wilds/set-builder
- 数据基址：`https://mhdatalab.com/db/wilds/`（按目录版本哈希请求，响应为 Brotli 压缩，`curl --compressed` 或等价方式解压）
- 站点署名：猎人工坊，作者为 **B站 UP主「微笑の星灵」**（据其“关于网站”页）；自述数据来源为“解包、官方设定集与玩家实测”。

抓取时间、请求头、ETag、Last-Modified、解压后字节数与 sha256 记录在 `data/sources.json` 与 `data/raw/mhdatalab/fetch_manifest.json`。原始响应体按服务器结构原样保存（不改名、不裁剪），`scripts/build_mhdatalab_tables.py` 仅派生消费脚本所需的归一化表。需要刷新时由用户主动运行 `scripts/fetch_mhdatalab_data.py`，脚本不做后台轮询或高频抓取。

**条款与再分发说明（保守口径）**：截至 2026-12-24，站点 `robots.txt` 未设置抓取禁止，站点提供“使用条款”（`/about-us`）与“关于网站”（`/about-site`）页面；但在可静态获取的前端文本中未发现明确授予“批量抓取并再分发数据库”的许可。本 Skill 仅在用户主动刷新时下载、在本地保留快照用于审计与离线重建，不把 mhdatalab 数据当作可自由再许可的开放数据集。若其使用条款限制自动化抓取、商用或再分发，请遵守最新条款；如条款要求署名、禁止镜像或限制用途，应以站点最新声明为准。

### 3.2 历史来源：Kiranico（已弃用）

v0.2.0 及更早的种子数据来自 Kiranico 中文数据库（`https://mhwilds.kiranico.com/zh/data`）。因该来源存在数字 ID 缺失、双技能珠等级缺失、单件防具孔位/技能为空、护石技能名误取描述句等问题，v0.3.0 起不再用于枚举与校验。旧表保留在 `data/legacy_kiranico/` 仅作审计；`scripts/fetch_kiranico_data.py` 标记为弃用，不应覆盖当前 mhdatalab 派生表。

### 3.3 数据可能随版本变化

mhdatalab 的数字 ID、技能等级、套装阈值、孔位与武器词条均可能随游戏版本更新而变化。`verified=true` 仅表示“已从该快照解析”，不表示已与当前游戏或 WildsLoadouts 模组版本核对。随机护石规则已整理在 `data/random_charm_rules.json`（技能池编号、R8 孔模板与词条点数模板），但 R8 鉴定护石仍是理论合法组合，不能证明实机鉴定结果；固定护石仍无孔位字段（以 `slots=null` 标记）。v0.5.4-test.12 默认用玩法分支驱动的动态机械模板（playstyle/ammoType/focus 推断物理/属性分支；无法判定时各分支独立跑护石/防具/珠子/复原/机械 pair 全流程并按完整配装综合分选优；动态附加技能与复原词条评分）+ R8 随机护石候选 + 打法优先级余孔补珠直接生成配装 JSON（不要求 REFramework dump），输出 `activatedBonuses` 与 `overCap` 审计摘要，`artian.inferred=true` 与 R8 护石 warning 明确标注模板边界；数据表过期时由用户触发刷新。

## 3.4 存档修改、备份与封号风险

本 Skill 本身只生成、导出和校验配装 JSON，不直接读写游戏存档，也不修改游戏进程。但使用者若通过 WildsLoadoutsManager 或其他第三方工具把生成的 JSON 写入游戏存档，该行为属于**修改存档**：可能违反游戏的服务条款、用户协议或反作弊规则，并存在**账号封禁、存档损坏或其他处罚的风险**。

本 Skill 的目标是在游戏规则内生成合法的装备、技能、珠子与护石组合，不生成非法数值或超出正常游戏限制的装备；即使 JSON 被手动改动，**非法装备也无法通过 WildsLoadoutsManager 的写入前校验，会被拒绝写入存档**。但**数据合法不代表修改存档行为被官方允许，也不代表没有封号风险**。使用者应在写入前**自行备份存档**，优先使用空槽位导入并在游戏内预览核对；因使用本 Skill、配套 Mod 或生成的 JSON 导致的存档损坏、账号处罚或其他损失，由使用者自行承担。若不同意自行备份存档并承担相关风险，请不要导入生成的 JSON。

## 4. 数据准确性

本 Skill 不保证数据库条目、技能上限、珠子等级、套装阈值或任何数字 ID 与当前游戏版本完全一致。即使条目来自 mhdatalab 且带有 ID，导入前仍建议备份存档并在游戏内空槽预览核对。所有珠子枚举与机械模板结果均属于基于本地快照的候选，因直接导入造成的存档或装备问题由使用者自行承担。

## 4.1 目标驱动搜索与联网研究

`data/skill_policies.json`（0.3.0-test）是可编辑的配装经验规则，不是 CAPCOM 或 mhdatalab 提供的官方技能优先级，也不代表唯一正确配装。其 14 种武器分支与套装权重由 Agent 于 2026-12-24 参考公开攻略页面（GameWith「最強装備・おすすめ装備まとめ」「チャージアックスの最強装備」、Game8 Charge Blade Builds 等）归纳为启发式排序规则；只保留玩法思路与技能/套装名称，不复制页面正文、图片或数据表。mhdatalab 的派生数据仍受第 3 节说明约束，不因本 Skill 采用 MIT 许可而转为开放再许可。搜索脚本只做本地武器/防具/护石组合、套装阈值计算、技能缺口计算、珠子孔位装箱与巨戟机械模板生成；不调用、不修改 WildsLoadouts，也不写入游戏存档。`data/artian_mechanical_bases.json` 的基底名与 `weaponTypeId` 来自 2026-12-24 本地快照及游戏 `_CatLib/const.lua` 枚举；`restorationVariants` 与 `data/artian_attached_skills.json` 的候选池是社区观测/公开攻略归纳的合法目标模板（附来源与 `gameVerified=false`），不是随机鉴定概率表。

## 5. 许可

代码部分采用 MIT 许可，见 `LICENSE`。该许可不覆盖游戏素材、第三方模组代码或公开数据库内容。
