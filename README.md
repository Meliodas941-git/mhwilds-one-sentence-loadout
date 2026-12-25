# 一句话配装 · MH Wilds

作者：**@Meliodas哒**

本仓库只收录配套发布的两部分：`Skill/` 与 `Mod/`。

## 目录

- `Skill/mhwilds-loadout-image-json/` — DSH Skill 完整源码（v0.5.4-test.14），把配装截图 / 终盘目标 / 技能需求转换为 WildsLoadoutsManager v4.9 可导入 JSON；自带本地快照与离线校验脚本。
- `Skill/mhwilds-loadout-image-json-skill-v0.5.4-test.14.zip` — Skill 发布包（解压得到同名顶层文件夹）。
- `Mod/WildsLoadoutsManager-v4.9.2/` — REFramework 模组脚本与说明（中文 / English 双语界面）。
- `Mod/WildsLoadoutsManager-v4.9.2.zip` — Mod 发布包（保留 `reframework/autorun` 层级，不含示例 JSON）。

## 安装

- **Mod 手动安装**：解压 `WildsLoadoutsManager-v4.9.2.zip` 到游戏根目录（保留 `reframework/autorun` 目录层级），覆盖后重启游戏。
- **Fluffy Mod Manager**：直接导入压缩包并启用，不要把散文件放进 Mods 目录。
- **环境要求**：REFramework + CatLib（通常随 AllInOneEditor 安装；本 Mod 不内置 CatLib，缺少会加载失败）。
- **Skill 安装**：把 `mhwilds-loadout-image-json` 文件夹整个放进 Agent 的技能目录。
- **导入前**：请备份存档，优先使用空槽位导入并在游戏内预览确认。

## 数据来源与声明

图鉴快照与配装数据来自 B站 UP主「微笑の星灵」维护的猎人工坊 **mhdatalab**：

- 配装器：https://mhdatalab.com/wilds/set-builder
- 数据基址：https://mhdatalab.com/db/wilds/

Skill 的配装校验完全离线，由 `scripts/validate_loadout.py` 对照 `data/` 内本地快照执行；仅当用户主动运行 `scripts/fetch_mhdatalab_data.py` 刷新快照时才联网。

《怪物猎人：荒野》名称、装备/技能/珠子名称与数值等著作权、商标权归 CAPCOM CO., LTD. 或其合法权利人所有。本工具非 CAPCOM 官方产品，也不代表 REFramework、CatLib 或任何第三方模组的官方立场。

代码部分采用 MIT 许可，见 `LICENSE`；该许可不覆盖游戏素材、第三方模组代码或公开数据库内容。完整声明见 `Skill/mhwilds-loadout-image-json/NOTICE.md` 与 `Mod/WildsLoadoutsManager-v4.9.2/NOTICE.md`。
