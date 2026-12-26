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
