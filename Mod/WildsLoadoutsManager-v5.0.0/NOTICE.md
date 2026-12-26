# WildsLoadoutsManager v5.0.0 · 声明与数据来源

作者：**@Meliodas哒**

## 1. 工具性质

WildsLoadoutsManager 是《怪物猎人：荒野》的第三方 REFramework 配装导入工具：读取 `reframework/data/WildsLoadouts/*.json`，先显示只读写入预览，经用户确认后把配装写入游戏内个人组合槽位。

本工具为爱好者独立编写，**不是 CAPCOM 官方产品**，也不代表 CAPCOM、REFramework、CatLib 或任何第三方模组的官方立场。

v5.0.0 起，Mod 导入与生成优先使用游戏原生枚举 ID（武器类型/武器 ID、防具系列/部位 ID、装饰品 `ACCESSORY_ID`、护石类型/等级与技能 ID、机械性能类型/加成与技能组合 ID）匹配装备与词条；中文、英文及其他游戏界面语言的本地化名称仅用于显示。旧 v5.0.0 及更早的名称型 JSON 仍保留兼容回退。原生 ID 映射由配套 Skill 依据游戏数据导出（`data/native_ids.json`）生成并随 JSON 附带。

## 2. 第三方依赖与商标

- **REFramework**：脚本运行依赖，原作者 praydog；请从其官方发布渠道获取最新版本。
- **CatLib（必需依赖）**：本脚本加载时执行 `require("_CatLib")` / `require("_CatLib.const")`，用于读取游戏数据与枚举。CatLib 通常随 AllInOneEditor 安装，本压缩包不包含 CatLib；未安装 CatLib 时脚本无法加载。界面支持中文 / English 切换，语言记录保存在 `reframework/data/WildsLoadouts/_ui_lang.txt`。
- **Monster Hunter Wilds**：游戏本体、名称、装备/技能/珠子名称、数值与所有游戏素材的著作权、商标权归 CAPCOM CO., LTD. 或其合法权利人所有。
- 本压缩包只包含模组脚本与说明文档，不包含游戏本体、游戏资源、REFramework 或 CatLib 的源码文件。

## 3. 配装数据来源与署名（重要）

配套 Skill（`mhwilds-loadout-image-json`）生成与校验配装 JSON 所使用的图鉴快照、配装器数据，来自 **B站 UP主「微笑の星灵」** 维护的猎人工坊 **mhdatalab**：

- B站 UP主：**微笑の星灵**（猎人工坊作者，网站 mhdatalab.com）
- mhdatalab 配装器：https://mhdatalab.com/wilds/set-builder
- 数据基址：https://mhdatalab.com/db/wilds/

**Skill 的配装校验并不依赖某个网页，也不联网**：由 Skill 内自带的本地脚本 `scripts/validate_loadout.py` 对照随 Skill 打包在 `data/` 里的本地快照数据做离线校验。只有用户主动运行 Skill 的数据刷新脚本（`scripts/fetch_mhdatalab_data.py`）时才会联网。

WildsLoadoutsManager 本身不联网，也不包含 mhdatalab 的数据库快照。感谢 B站 UP主「微笑の星灵」和猎人工坊 mhdatalab 提供的数据与配装器。

## 4. 许可与再分发

- 本模组脚本与说明文档由作者 **@Meliodas哒** 独立编写；未经作者许可，请勿将本模组整体或改写版本冒充为原创发布。
- mhdatalab 的派生数据、游戏素材与第三方模组代码不因本模组而改变各自的许可；相关使用条款以原作者/站点最新声明为准。

## 5. 存档修改、备份与封号风险免责声明

- 本 Mod 只负责把配装 JSON 写入游戏，不提供或生成非法数值装备；目标装备、技能、珠子与护石数据均限制在游戏正常合法范围内。
- **非法装备无法通过 Wilds Loadouts Manager 的写入前校验，会被拒绝写入存档**：写入前会对照游戏内防具/武器/护石数据库与装饰品表解析并校验，缺失或超出规则的装备不会写入。
- **写入合法装备仍属于修改存档行为**，可能违反游戏服务条款、用户协议或反作弊规则，并存在**账号封禁、存档损坏或其他处罚风险**；“装备数据合法”不等于官方允许修改存档。
- 导入会改写所选个人组合槽位并可能生成或改写装备箱、护石等数据。使用前请**自行备份存档**，优先使用空槽位导入并在游戏内预览确认；若预览出现错误提示请不要继续写入。
- 游戏版本更新可能改变装备、技能、珠子或槽位行为，本 Mod 不保证所有数据与未来版本一致。
- 因使用本 Mod 导致的存档改动、装备异常、账号处罚或其他损失由使用者自行承担；作者不对游戏账号或存档数据作任何明示或暗示的担保。若不同意自行备份存档并承担上述风险，请不要使用本 Mod。