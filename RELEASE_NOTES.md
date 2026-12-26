# v5.1.0 发布说明 / Release Notes

> 配套版本 / Companion versions：Skill **v5.1.0** · Mod **v5.0.0**

## 中文

本次更新把导入链路改成真正不绑定中文名称的「原生 ID 主键」方案：配套 Mod v5.0.0 与 Skill v5.1.0 更新后，中文、英文及其他游戏界面语言都能导入新版 JSON。

### 新增与调整

1. **原生 ID 主键（全语言）**
   - 武器：`weaponTypeId + nativeId`（不再用装备名当主键，也不会把同名不同 ID 的武器替换错）。
   - 防具：`nativeSeriesId + nativePartId`；固定护石：`nativeTypeId + nativeLevel`；随机护石：`skillRefs` 原生技能 ID；装饰品：`decoIds`（`ACCESSORY_ID`）。
   - 机械武器：`performanceType / artianSkillType / groupSkillId / seriesSkillId / productionIds / reinforcementIds / elementKey` 直接写入词条与属性。
   - 本地化名称只用于显示；英文、中文或其他客户端不再靠中文名称匹配。
2. **Skill 自动导出原生字段**
   - 新增 `scripts/import_native_id_dump.py`、`scripts/native_ids.py` 与 `data/native_ids.json`（schema `mhwilds-native-id-map-1`），所有数据表保留旧字段并补充原生字段。
   - `build_loadout_json.py` 导出前自动填充 `nativeIdSchema: "mhwilds-native-id-1"` 与装备/珠子/护石/机械 ID；`validate_loadout.py` 校验 ID 一致性，旧 JSON 不因缺原生字段报错。
   - 搜索请求支持 `weaponTypeId` 与 `requiredSkills` 的 `{nativeId, level}` / 裸整数 ID。
3. **Mod v5.0.0**
   - 导入、护石编码、缺失装备生成、装饰品/属性珠替换、机械词条写入全部原生 ID 优先；修正原生属性武器珠互换表。
   - 移除本地化名称必须相等的旧校验，英文客户端不会因名称翻译不同而回滚。
   - 保留 v4.9.2 的只读写入预览、R5/R6 限界突破、默认副武器防撞、中英双语面板等能力；旧 v5.0.0 名称型 JSON 保留兼容回退（需名称与当前界面语言一致）。
4. **测试与验证**
   - Skill 回归测试 139 项全部通过（含原生 ID 映射/导出/校验、英文界面 Lua mock 回归）。
   - Mod 通过 Lua 语法检查与离线英文界面模拟回归；**尚未完成英文/多语言客户端实机写入验证**，请先在空槽位只读预览并备份存档。
5. **发布包**
   - Skill：`Skill/mhwilds-loadout-image-json-skill-v5.1.0.zip`（解压得到 `mhwilds-loadout-image-json`）。
   - Mod：`Mod/WildsLoadoutsManager-v5.0.0.zip`（解压覆盖到游戏根目录，保留 `reframework/autorun` 层级）。

### 使用提醒

- 请同时更新 Skill 与 Mod：新版 Skill 导出的 JSON 优先走原生 ID，旧 Mod 不认识这些字段；旧 v5.0.0 JSON 在新 Mod 中仍可回退读取。
- R8 护石、机械附加技能与复原词条仍属于模板候选，导入前请在游戏内核对。
- 写入前备份存档，优先空槽位并在 Mod 只读预览确认；写入合法装备仍属于修改存档行为，可能违反游戏服务条款并存在封号风险。

## English

This release moves the import pipeline to native game enum IDs so the paired Mod v5.0.0 and Skill v5.1.0 work on Chinese, English, and other game UI languages without matching localized names.

### Changes

1. **Native-ID primary keys (all languages)**
   - Weapons: `weaponTypeId + nativeId` (names are no longer matching keys, so same-name variants cannot be swapped).
   - Armor: `nativeSeriesId + nativePartId`; fixed charms: `nativeTypeId + nativeLevel`; random charms: `skillRefs` native skill IDs; decorations: `decoIds` (`ACCESSORY_ID`).
   - Artian weapons: `performanceType / artianSkillType / groupSkillId / seriesSkillId / productionIds / reinforcementIds / elementKey` write rolls and element directly.
   - Localized names are display-only; English, Chinese, and other clients no longer rely on Chinese names.
2. **Skill exports native fields automatically**
   - Added `scripts/import_native_id_dump.py`, `scripts/native_ids.py`, and `data/native_ids.json` (schema `mhwilds-native-id-map-1`); all data tables keep legacy fields and add native fields.
   - `build_loadout_json.py` fills `nativeIdSchema: "mhwilds-native-id-1"` plus equipment/decoration/charm/Artian IDs before export; `validate_loadout.py` checks ID consistency and still accepts legacy JSON without native fields.
   - Search requests accept `weaponTypeId` and `{nativeId, level}` / bare integer IDs in `requiredSkills`.
3. **Mod v5.0.0**
   - Import, charm code generation, missing-item generation, decoration/element-jewel swaps, and Artian roll writes are native-ID-first; fixed the native element jewel swap table.
   - Removed strict localized-name equality checks after generation/rewrite, so English clients do not roll back because names differ.
   - Keeps v4.9.2 read-only write preview, R5/R6 limit break, collision-safe default sub-weapon, and bilingual panel; legacy v5.0.0 name-based JSON remains a fallback (names must match the current UI language).
4. **Tests and verification**
   - All 139 Skill regression tests pass (including native-ID mapping/export/validation and an English-UI Lua mock regression).
   - Mod passes Lua syntax checks and the offline English-UI mock regression; **real in-game write verification on English/other clients is still pending**. Preview an empty slot and back up your save first.
5. **Packages**
   - Skill: `Skill/mhwilds-loadout-image-json-skill-v5.1.0.zip` (extracts to `mhwilds-loadout-image-json`).
   - Mod: `Mod/WildsLoadoutsManager-v5.0.0.zip` (extract into the game root, preserving `reframework/autorun`).

### Important notes

- Update both Skill and Mod: new Skill exports use native fields that older Mods do not understand; old v5.0.0 JSON still falls back on the new Mod.
- R8 charms, Artian attached skills, and restoration rolls remain template candidates and must be checked in-game.
- Back up your save before writing, use an empty slot, and confirm the Mod's read-only preview first. Writing legal equipment is still save modification and may violate the game's terms of service, with a risk of account suspension.

---

# v5.0.0 发布说明 / Release Notes

## 中文

本次更新把「先看候选、确认后导出」统一为所有配装请求的默认流程，并增强最新配装的多套选择体验。

### 新增与调整

1. **统一确认闸门**
   - 无论你说“生成太刀配装”“来个双刀配装”“给我 3 套”，还是按截图还原，都会先展示候选方案。
   - 候选内容包括：武器、机械词条方向、防具/护石方向、完整生效技能、来源、警告和待确认状态。
   - 可以继续增删技能、更换属性/流派、调整武器、护石、套装或珠子优先级。
   - 只有明确确认、指定套号或要求导出后，才会生成最终 JSON 并执行离线校验。

2. **多套候选一次生成**
   - 支持一次整理 3–5 套不同流派的近期配装思路。
   - 每套记录来源平台、标题、链接、发布日期和核心说法。
   - 多套方案可并行预生成，选号后直接从已生成的 review 导出，不需要重新搜索。
   - 重复核心装备会被识别并去重；不足要求套数时不会强行交付无效方案。

3. **单套请求也走同一流程**
   - 即使只生成一套，也不会在第一次回复时直接交付 JSON。
   - 单套请求同样先展示技能与装备方向，确认后再导出。

4. **保留既有能力**
   - 终盘默认巨戟机械武器理想模板、R8 鉴定护石候选、限界突破孔位、副武器保护、余孔补珠和离线校验。
   - 巧击/怨恨互斥、怨恨绑定逆袭、太刀纳刀术 3 基线、双刀/操虫棍/弓的体术与跑者舒适偏好继续保留。
   - 本地数据快照来自 B 站 UP 主「微笑の星灵」维护的猎人工坊 mhdatalab。

5. **测试与打包**
   - 当前回归测试：132 项全部通过。
   - Skill 发布包：`mhwilds-loadout-image-json-skill-v5.0.0.zip`。
   - 配套 Mod：WildsLoadoutsManager v4.9.2。

### 使用提醒

- R8 护石、机械附加技能和复原词条属于模板候选，导入前仍需在游戏内核对。
- 写入存档前请备份存档，优先使用空槽位导入，并在 Mod 的只读预览中确认。
- 写入合法装备仍属于修改存档行为，可能违反游戏服务条款并存在封号风险。

## English

This release unifies the confirm-before-export workflow across every loadout request and improves multi-option recent-build selection.

### Changes

1. **Unified confirmation gate**
   - “Generate a Long Sword build”, “give me Dual Blades”, “show me 3 builds”, and screenshot restoration all present candidates first.
   - Each candidate shows the weapon, Artian direction, armor/charm direction, active skills, sources, warnings, and confirmation status.
   - You can still add or remove skills, change element/playstyle, or adjust weapons, charms, set bonuses, and decoration priorities.
   - The final JSON is generated and validated only after explicit confirmation or option selection.

2. **Generate multiple candidates at once**
   - Research and organize 3–5 distinct recent playstyles.
   - Each option includes the source platform, title, URL, publication date, and core idea.
   - Candidates can be generated in parallel. After selecting an option, the final JSON is exported from the prepared review without searching again.
   - Duplicate core gear is detected and removed; invalid or insufficient options are not delivered.

3. **Single builds use the same workflow**
   - Even a one-build request does not deliver JSON on the first response.
   - Skills and gear direction are shown first, and export happens only after confirmation.

4. **Existing features remain**
   - Endgame Gogma Artian ideal templates, R8 appraisal charm candidates, transcendence slots, sub-weapon protection, remaining-slot decoration filling, and offline validation remain available.
   - Adrenaline Rush/Resentment incompatibility, Resentment → Counterstrike preference, Long Sword Quick Sheath 3 baseline, and Dual Blades/Insect Glaive/Bow comfort preferences remain.
   - Local data snapshots come from mhdatalab maintained by Bilibili creator 微笑の星灵.

5. **Tests and packages**
   - All 132 regression tests pass.
   - Skill package: `mhwilds-loadout-image-json-skill-v5.0.0.zip`.
   - Companion mod: WildsLoadoutsManager v4.9.2.

### Important notes

- R8 charms, Artian attached skills, and restoration rolls are template candidates and must be checked in-game.
- Back up your save before writing. Use an empty slot and confirm the read-only preview in the Mod first.
- Writing legal equipment is still save modification and may violate the game's terms of service, with a risk of account suspension.
