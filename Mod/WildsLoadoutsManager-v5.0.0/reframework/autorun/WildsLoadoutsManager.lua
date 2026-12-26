-- WildsLoadoutsManager.lua
-- Monster Hunter Wilds REFramework loadout importer for MHWilds-Build-Planner HTML exports.
-- Depends on CatLib (already installed with AllInOneEditor).
-- Reads JSON plans from: reframework/data/WildsLoadouts/*.json
-- Writes the selected in-game equipment loadout slot (uses equipment already in the hunter's equipment box).

local Core = require("_CatLib")
local CONST = require("_CatLib.const")
local mod = Core.NewMod("Wilds Loadouts")
mod.EnableCJKFont(18)

local json = json
local imgui = imgui
local log = log
local string = string
local table = table
local ipairs = ipairs
local pairs = pairs
local pcall = pcall
local tostring = tostring
local tonumber = tonumber
local io = io

-- REFramework 的 io/json 根目录是 reframework/data；DATA_DIR 必须是相对该目录的路径。
local DATA_DIR = "WildsLoadouts"
local DATA_DIR_OS = "reframework\\data\\WildsLoadouts"

-- Bilingual UI (Chinese / English), persisted in WildsLoadouts/_ui_lang.txt
local uiLang = "zh"
local SLOT_NAME_EN = {
    ["武器"] = "Weapon", ["副武器"] = "Sub-weapon", ["护石"] = "Charm",
    ["头部"] = "Head", ["胸部"] = "Chest", ["腕部"] = "Arms", ["腰部"] = "Waist", ["腿部"] = "Legs",
}
local function T(zh, en)
    if uiLang == "en" then return en end
    return zh
end
local function SlotL(s)
    if uiLang == "en" then return SLOT_NAME_EN[s] or s end
    return s
end
local UI_LANG_FILE = "WildsLoadouts/_ui_lang.txt"
local function LoadUiLang()
    local ok, f = pcall(io.open, UI_LANG_FILE, "r")
    if ok and f then
        local v = f:read("*l")
        pcall(function() f:close() end)
        if v == "en" or v == "zh" then uiLang = v end
    end
end
local function SaveUiLang()
    local ok, f = pcall(io.open, UI_LANG_FILE, "w")
    if ok and f then
        f:write((uiLang == "en" and "en" or "zh") .. "\n")
        pcall(function() f:close() end)
    end
end
LoadUiLang()
log.info("[WildsLoadouts] version 5.0.0 loaded (native-ID-first import for any game UI language; legacy v5.0.0 name compatibility; read-only plan preview; R5/R6 full limit-break armor; collision-safe default sub-weapon; per-element weapon decos; static deco type/slot validation; bilingual Chinese/English UI)")

local Get_WeaponData = Core.TypeMethod("app.WeaponUtil", "getWeaponData(app.savedata.cEquipWork)")
local Get_AmuletData = Core.TypeMethod("app.AmuletUtil", "getAmuletData(app.savedata.cEquipWork)")
local Get_WeaponTypeNameGuid = nil
pcall(function()
    Get_WeaponTypeNameGuid = sdk.find_type_definition("app.WeaponUtil"):get_method("getWeaponTypeName(app.WeaponDef.TYPE)")
end)

-- Armor data accessor: try known signature, then scan methods named getArmorData.
local Get_ArmorData = nil
local armor_init_error = nil
local function InitArmorDataFunc()
    if Get_ArmorData then return true end
    local ok, fn = pcall(function() return Core.TypeMethod("app.ArmorUtil", "getArmorData(app.savedata.cEquipWork)") end)
    if ok and fn then Get_ArmorData = fn; return true end
    local td = sdk.find_type_definition("app.ArmorUtil")
    if not td then armor_init_error = "app.ArmorUtil type not found"; return false end
    local names = {}
    local methods = td:get_methods()
    for i = 0, methods:get_size() - 1 do
        local m = methods:get_element(i)
        local mn = m:get_name()
        names[#names + 1] = mn
        if mn == "getArmorData" or mn == "GetArmorData" then
            Get_ArmorData = m
            return true
        end
    end
    armor_init_error = "getArmorData not found. app.ArmorUtil methods: " .. table.concat(names, ", ")
    return false
end

local function Localized(guid)
    if not guid then return nil end
    local ok, text = pcall(Core.GetLocalizedText, guid)
    if ok and text then return text end
    return nil
end

local function Norm(s)
    if type(s) ~= "string" then return "" end
    s = string.gsub(s, "^%s+", "")
    s = string.gsub(s, "%s+$", "")
    return s
end

-- v4.9.1: decoration allowedOn/slotLevel snapshot from Skill data/decorations.json.
-- Used to reject armor decorations in weapon slots and wrong-level beads before touching the save.
local DECO_RULES = {
    ["体术珠【1】"] = { kind = "armor", level = 1 },
    ["全开珠【3】"] = { kind = "armor", level = 3 },
    ["冰结·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·初弹珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·利刃珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·守势珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·射法珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·属会珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·强壁珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·昂扬珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·积弹珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·速变珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结·集中珠【3】"] = { kind = "weapon", level = 3 },
    ["冰结珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["冰结珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["冰结珠【1】"] = { kind = "weapon", level = 1 },
    ["击晕珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["击晕珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["击晕珠【1】"] = { kind = "weapon", level = 1 },
    ["刚刃珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["刚刃珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["刚刃珠【1】"] = { kind = "weapon", level = 1 },
    ["初弹·冰结珠【3】"] = { kind = "weapon", level = 3 },
    ["初弹·射法珠【3】"] = { kind = "weapon", level = 3 },
    ["初弹·流水珠【3】"] = { kind = "weapon", level = 3 },
    ["初弹·火炎珠【3】"] = { kind = "weapon", level = 3 },
    ["初弹·破龙珠【3】"] = { kind = "weapon", level = 3 },
    ["初弹·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["初弹·雷光珠【3】"] = { kind = "weapon", level = 3 },
    ["初弹珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["初弹珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["初弹珠【1】"] = { kind = "weapon", level = 1 },
    ["利刃·冰结珠【3】"] = { kind = "weapon", level = 3 },
    ["利刃·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["利刃·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["利刃·流水珠【3】"] = { kind = "weapon", level = 3 },
    ["利刃·火炎珠【3】"] = { kind = "weapon", level = 3 },
    ["利刃·破龙珠【3】"] = { kind = "weapon", level = 3 },
    ["利刃·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["利刃·雷光珠【3】"] = { kind = "weapon", level = 3 },
    ["利刃珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["利刃珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["利刃珠【1】"] = { kind = "weapon", level = 1 },
    ["刺击珠【3】"] = { kind = "armor", level = 3 },
    ["加护珠【1】"] = { kind = "armor", level = 1 },
    ["匠珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["匠珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["匠珠【1】"] = { kind = "weapon", level = 1 },
    ["友爱珠【1】"] = { kind = "armor", level = 1 },
    ["反攻珠【3】"] = { kind = "armor", level = 3 },
    ["嗜菇珠【2】"] = { kind = "armor", level = 2 },
    ["回避珠【2】"] = { kind = "armor", level = 2 },
    ["地学珠【1】"] = { kind = "armor", level = 1 },
    ["增弹·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["增弹·拔刀珠【3】"] = { kind = "weapon", level = 3 },
    ["增弹·攻击珠【3】"] = { kind = "weapon", level = 3 },
    ["增弹·达人珠【3】"] = { kind = "weapon", level = 3 },
    ["增弹·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["增弹珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["增弹珠【1】"] = { kind = "weapon", level = 1 },
    ["夺气珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["夺气珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["夺气珠【1】"] = { kind = "weapon", level = 1 },
    ["威吓珠【1】"] = { kind = "armor", level = 1 },
    ["守势·冰结珠【3】"] = { kind = "weapon", level = 3 },
    ["守势·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["守势·流水珠【3】"] = { kind = "weapon", level = 3 },
    ["守势·火炎珠【3】"] = { kind = "weapon", level = 3 },
    ["守势·破龙珠【3】"] = { kind = "weapon", level = 3 },
    ["守势·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["守势·雷光珠【3】"] = { kind = "weapon", level = 3 },
    ["守势珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["守势珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["守势珠【1】"] = { kind = "weapon", level = 1 },
    ["射法珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["射法珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["射法珠【1】"] = { kind = "weapon", level = 1 },
    ["属会·冰结珠【3】"] = { kind = "weapon", level = 3 },
    ["属会·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["属会·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["属会·射法珠【3】"] = { kind = "weapon", level = 3 },
    ["属会·流水珠【3】"] = { kind = "weapon", level = 3 },
    ["属会·火炎珠【3】"] = { kind = "weapon", level = 3 },
    ["属会·破龙珠【3】"] = { kind = "weapon", level = 3 },
    ["属会·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["属会·雷光珠【3】"] = { kind = "weapon", level = 3 },
    ["属会珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["属会珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["属会珠【1】"] = { kind = "weapon", level = 1 },
    ["底力珠【2】"] = { kind = "armor", level = 2 },
    ["强壁·冰结珠【3】"] = { kind = "weapon", level = 3 },
    ["强壁·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["强壁·流水珠【3】"] = { kind = "weapon", level = 3 },
    ["强壁·火炎珠【3】"] = { kind = "weapon", level = 3 },
    ["强壁·破龙珠【3】"] = { kind = "weapon", level = 3 },
    ["强壁·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["强壁·雷光珠【3】"] = { kind = "weapon", level = 3 },
    ["强壁珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["强壁珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["强壁珠【1】"] = { kind = "weapon", level = 1 },
    ["强弹珠【3】"] = { kind = "weapon", level = 3 },
    ["强毒·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["强毒·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["强毒·射法珠【3】"] = { kind = "weapon", level = 3 },
    ["强毒·拔刀珠【3】"] = { kind = "weapon", level = 3 },
    ["强毒·攻击珠【3】"] = { kind = "weapon", level = 3 },
    ["强毒·达人珠【3】"] = { kind = "weapon", level = 3 },
    ["强毒·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["强毒珠【2】"] = { kind = "weapon", level = 2 },
    ["强走珠【1】"] = { kind = "armor", level = 1 },
    ["强跳珠【1】"] = { kind = "armor", level = 1 },
    ["心眼珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["心眼珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["心眼珠【1】"] = { kind = "weapon", level = 1 },
    ["快吃珠【1】"] = { kind = "armor", level = 1 },
    ["急袭珠【2】"] = { kind = "armor", level = 2 },
    ["打磨·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["打磨·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["打磨·拔刀珠【3】"] = { kind = "weapon", level = 3 },
    ["打磨·攻击珠【3】"] = { kind = "weapon", level = 3 },
    ["打磨·达人珠【3】"] = { kind = "weapon", level = 3 },
    ["打磨·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["打磨珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["打磨珠【1】"] = { kind = "weapon", level = 1 },
    ["抗狂珠【1】"] = { kind = "armor", level = 1 },
    ["拔刀珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["拔刀珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["拔刀珠【1】"] = { kind = "weapon", level = 1 },
    ["拔打·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["拔打·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["拔打·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["拔打珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["拔打珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["拔打珠【1】"] = { kind = "weapon", level = 1 },
    ["持续珠【1】"] = { kind = "armor", level = 1 },
    ["挑战珠【3】"] = { kind = "armor", level = 3 },
    ["攻击珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["攻击珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["攻击珠【1】"] = { kind = "weapon", level = 1 },
    ["攻势珠【3】"] = { kind = "armor", level = 3 },
    ["散弹珠【3】"] = { kind = "weapon", level = 3 },
    ["整备珠【2】"] = { kind = "armor", level = 2 },
    ["无伤珠【2】"] = { kind = "armor", level = 2 },
    ["无食珠【1】"] = { kind = "armor", level = 1 },
    ["早复珠【1】"] = { kind = "armor", level = 1 },
    ["早气珠【2】"] = { kind = "armor", level = 2 },
    ["昂扬·冰结珠【3】"] = { kind = "weapon", level = 3 },
    ["昂扬·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["昂扬·流水珠【3】"] = { kind = "weapon", level = 3 },
    ["昂扬·火炎珠【3】"] = { kind = "weapon", level = 3 },
    ["昂扬·破龙珠【3】"] = { kind = "weapon", level = 3 },
    ["昂扬·雷光珠【3】"] = { kind = "weapon", level = 3 },
    ["昂扬珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["昂扬珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["昂扬珠【1】"] = { kind = "weapon", level = 1 },
    ["标本珠【1】"] = { kind = "armor", level = 1 },
    ["植学珠【1】"] = { kind = "armor", level = 1 },
    ["毒珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["毒珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["毒珠【1】"] = { kind = "weapon", level = 1 },
    ["毒瓶珠【2】"] = { kind = "weapon", level = 2 },
    ["治愈珠【1】"] = { kind = "armor", level = 1 },
    ["沼渡珠【1】"] = { kind = "armor", level = 1 },
    ["流水·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·初弹珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·利刃珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·守势珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·射法珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·属会珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·强壁珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·昂扬珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·积弹珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·速变珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["流水·集中珠【3】"] = { kind = "weapon", level = 3 },
    ["流水珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["流水珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["流水珠【1】"] = { kind = "weapon", level = 1 },
    ["浑身珠【2】"] = { kind = "armor", level = 2 },
    ["火炎·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·初弹珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·利刃珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·守势珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·射法珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·属会珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·强壁珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·昂扬珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·积弹珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·速变珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎·集中珠【3】"] = { kind = "weapon", level = 3 },
    ["火炎珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["火炎珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["火炎珠【1】"] = { kind = "weapon", level = 1 },
    ["炮术珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["炮术珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["炮术珠【1】"] = { kind = "weapon", level = 1 },
    ["爆师珠【1】"] = { kind = "armor", level = 1 },
    ["爆瓶珠【2】"] = { kind = "weapon", level = 2 },
    ["爆破珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["爆破珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["爆破珠【1】"] = { kind = "weapon", level = 1 },
    ["特会·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["特会·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["特会·射法珠【3】"] = { kind = "weapon", level = 3 },
    ["特会·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["特会珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["特会珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["特会珠【1】"] = { kind = "weapon", level = 1 },
    ["特射珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["特射珠【1】"] = { kind = "weapon", level = 1 },
    ["猎手珠【1】"] = { kind = "armor", level = 1 },
    ["环境珠【1】"] = { kind = "armor", level = 1 },
    ["疲瓶珠【2】"] = { kind = "weapon", level = 2 },
    ["痛击珠【3】"] = { kind = "armor", level = 3 },
    ["痹瓶珠【3】"] = { kind = "weapon", level = 3 },
    ["登壁珠【1】"] = { kind = "armor", level = 1 },
    ["眠瓶珠【3】"] = { kind = "weapon", level = 3 },
    ["睡眠珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["睡眠珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["睡眠珠【1】"] = { kind = "weapon", level = 1 },
    ["破龙·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·初弹珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·利刃珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·守势珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·射法珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·属会珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·强壁珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·昂扬珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·积弹珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·速变珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙·集中珠【3】"] = { kind = "weapon", level = 3 },
    ["破龙珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["破龙珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["破龙珠【1】"] = { kind = "weapon", level = 1 },
    ["积弹·冰结珠【3】"] = { kind = "weapon", level = 3 },
    ["积弹·射法珠【3】"] = { kind = "weapon", level = 3 },
    ["积弹·流水珠【3】"] = { kind = "weapon", level = 3 },
    ["积弹·火炎珠【3】"] = { kind = "weapon", level = 3 },
    ["积弹·破龙珠【3】"] = { kind = "weapon", level = 3 },
    ["积弹·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["积弹·雷光珠【3】"] = { kind = "weapon", level = 3 },
    ["积弹珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["积弹珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["积弹珠【1】"] = { kind = "weapon", level = 1 },
    ["缓冲珠【1】"] = { kind = "armor", level = 1 },
    ["耐冰珠【1】"] = { kind = "armor", level = 1 },
    ["耐冲珠【1】"] = { kind = "armor", level = 1 },
    ["耐毒珠【1】"] = { kind = "armor", level = 1 },
    ["耐水珠【1】"] = { kind = "armor", level = 1 },
    ["耐火珠【1】"] = { kind = "armor", level = 1 },
    ["耐爆珠【1】"] = { kind = "armor", level = 1 },
    ["耐眠珠【1】"] = { kind = "armor", level = 1 },
    ["耐绝珠【1】"] = { kind = "armor", level = 1 },
    ["耐缚珠【1】"] = { kind = "armor", level = 1 },
    ["耐臭珠【1】"] = { kind = "armor", level = 1 },
    ["耐裂珠【1】"] = { kind = "armor", level = 1 },
    ["耐防珠【1】"] = { kind = "armor", level = 1 },
    ["耐雷珠【1】"] = { kind = "armor", level = 1 },
    ["耐震珠【1】"] = { kind = "armor", level = 1 },
    ["耐麻珠【1】"] = { kind = "armor", level = 1 },
    ["耐龙珠【1】"] = { kind = "armor", level = 1 },
    ["节食珠【1】"] = { kind = "armor", level = 1 },
    ["蓄击·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["蓄击·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["蓄击·拔刀珠【3】"] = { kind = "weapon", level = 3 },
    ["蓄击·攻击珠【3】"] = { kind = "weapon", level = 3 },
    ["蓄击·达人珠【3】"] = { kind = "weapon", level = 3 },
    ["蓄击珠【2】"] = { kind = "weapon", level = 2 },
    ["蓄幅·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["蓄幅·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["蓄幅珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["蓄幅珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["蓄幅珠【1】"] = { kind = "weapon", level = 1 },
    ["贯穿珠【3】"] = { kind = "weapon", level = 3 },
    ["超心珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["超心珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["超心珠【1】"] = { kind = "weapon", level = 1 },
    ["跳跃珠【2】"] = { kind = "armor", level = 2 },
    ["转福珠【2】"] = { kind = "armor", level = 2 },
    ["达人珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["达人珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["达人珠【1】"] = { kind = "weapon", level = 1 },
    ["达艺珠【3】"] = { kind = "weapon", level = 3 },
    ["连击珠【3】"] = { kind = "armor", level = 3 },
    ["适应珠【1】"] = { kind = "armor", level = 1 },
    ["逆上珠【2】"] = { kind = "armor", level = 2 },
    ["逆袭珠【2】"] = { kind = "armor", level = 2 },
    ["速变·冰结珠【3】"] = { kind = "weapon", level = 3 },
    ["速变·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["速变·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["速变·流水珠【3】"] = { kind = "weapon", level = 3 },
    ["速变·火炎珠【3】"] = { kind = "weapon", level = 3 },
    ["速变·破龙珠【3】"] = { kind = "weapon", level = 3 },
    ["速变·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["速变·雷光珠【3】"] = { kind = "weapon", level = 3 },
    ["速变珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["速变珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["速变珠【1】"] = { kind = "weapon", level = 1 },
    ["速射珠【3】"] = { kind = "weapon", level = 3 },
    ["速纳珠【1】"] = { kind = "armor", level = 1 },
    ["重击珠【2】"] = { kind = "armor", level = 2 },
    ["钝器珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["钝器珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["钝器珠【1】"] = { kind = "weapon", level = 1 },
    ["钻研珠【1】"] = { kind = "armor", level = 1 },
    ["铁壁珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["铁壁珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["铁壁珠【1】"] = { kind = "weapon", level = 1 },
    ["闪光珠【1】"] = { kind = "armor", level = 1 },
    ["防御珠【1】"] = { kind = "armor", level = 1 },
    ["防音珠【2】"] = { kind = "armor", level = 2 },
    ["防风珠【1】"] = { kind = "armor", level = 1 },
    ["集中·冰结珠【3】"] = { kind = "weapon", level = 3 },
    ["集中·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["集中·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["集中·射法珠【3】"] = { kind = "weapon", level = 3 },
    ["集中·流水珠【3】"] = { kind = "weapon", level = 3 },
    ["集中·火炎珠【3】"] = { kind = "weapon", level = 3 },
    ["集中·破龙珠【3】"] = { kind = "weapon", level = 3 },
    ["集中·雷光珠【3】"] = { kind = "weapon", level = 3 },
    ["集中珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["集中珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["集中珠【1】"] = { kind = "weapon", level = 1 },
    ["雷光·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·初弹珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·利刃珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·守势珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·射法珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·属会珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·强壁珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·昂扬珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·积弹珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·速变珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·铁壁珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光·集中珠【3】"] = { kind = "weapon", level = 3 },
    ["雷光珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["雷光珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["雷光珠【1】"] = { kind = "weapon", level = 1 },
    ["飞燕·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["飞燕·拔刀珠【3】"] = { kind = "weapon", level = 3 },
    ["飞燕·攻击珠【3】"] = { kind = "weapon", level = 3 },
    ["飞燕·达人珠【3】"] = { kind = "weapon", level = 3 },
    ["飞燕珠【2】"] = { kind = "weapon", level = 2 },
    ["飞跃珠【1】"] = { kind = "armor", level = 1 },
    ["麻痹珠Ⅱ【2】"] = { kind = "weapon", level = 2 },
    ["麻痹珠Ⅲ【3】"] = { kind = "weapon", level = 3 },
    ["麻痹珠【1】"] = { kind = "weapon", level = 1 },
    ["鼓笛·击晕珠【3】"] = { kind = "weapon", level = 3 },
    ["鼓笛·匠珠【3】"] = { kind = "weapon", level = 3 },
    ["鼓笛·拔刀珠【3】"] = { kind = "weapon", level = 3 },
    ["鼓笛·攻击珠【3】"] = { kind = "weapon", level = 3 },
    ["鼓笛·达人珠【3】"] = { kind = "weapon", level = 3 },
    ["鼓笛珠【2】"] = { kind = "weapon", level = 2 },
}


-- Native-ID decoration rules (generated from data/decorations.json; language-independent).
local DECO_RULES_BY_ID = {
    [0] = { kind = "weapon", level = 1 }, -- 攻击珠【1】
    [1] = { kind = "weapon", level = 2 }, -- 攻击珠Ⅱ【2】
    [2] = { kind = "weapon", level = 3 }, -- 攻击珠Ⅲ【3】
    [3] = { kind = "weapon", level = 1 }, -- 达人珠【1】
    [4] = { kind = "weapon", level = 2 }, -- 达人珠Ⅱ【2】
    [5] = { kind = "weapon", level = 3 }, -- 达人珠Ⅲ【3】
    [6] = { kind = "weapon", level = 1 }, -- 超心珠【1】
    [7] = { kind = "weapon", level = 2 }, -- 超心珠Ⅱ【2】
    [8] = { kind = "weapon", level = 3 }, -- 超心珠Ⅲ【3】
    [9] = { kind = "weapon", level = 1 }, -- 属会珠【1】
    [10] = { kind = "weapon", level = 2 }, -- 属会珠Ⅱ【2】
    [11] = { kind = "weapon", level = 3 }, -- 属会珠Ⅲ【3】
    [12] = { kind = "weapon", level = 3 }, -- 达艺珠【3】
    [15] = { kind = "weapon", level = 1 }, -- 火炎珠【1】
    [16] = { kind = "weapon", level = 2 }, -- 火炎珠Ⅱ【2】
    [17] = { kind = "weapon", level = 3 }, -- 火炎珠Ⅲ【3】
    [18] = { kind = "weapon", level = 1 }, -- 流水珠【1】
    [19] = { kind = "weapon", level = 2 }, -- 流水珠Ⅱ【2】
    [20] = { kind = "weapon", level = 3 }, -- 流水珠Ⅲ【3】
    [21] = { kind = "weapon", level = 1 }, -- 雷光珠【1】
    [22] = { kind = "weapon", level = 2 }, -- 雷光珠Ⅱ【2】
    [23] = { kind = "weapon", level = 3 }, -- 雷光珠Ⅲ【3】
    [24] = { kind = "weapon", level = 1 }, -- 冰结珠【1】
    [25] = { kind = "weapon", level = 2 }, -- 冰结珠Ⅱ【2】
    [26] = { kind = "weapon", level = 3 }, -- 冰结珠Ⅲ【3】
    [27] = { kind = "weapon", level = 1 }, -- 破龙珠【1】
    [28] = { kind = "weapon", level = 2 }, -- 破龙珠Ⅱ【2】
    [29] = { kind = "weapon", level = 3 }, -- 破龙珠Ⅲ【3】
    [30] = { kind = "weapon", level = 1 }, -- 毒珠【1】
    [31] = { kind = "weapon", level = 2 }, -- 毒珠Ⅱ【2】
    [32] = { kind = "weapon", level = 3 }, -- 毒珠Ⅲ【3】
    [33] = { kind = "weapon", level = 1 }, -- 麻痹珠【1】
    [34] = { kind = "weapon", level = 2 }, -- 麻痹珠Ⅱ【2】
    [35] = { kind = "weapon", level = 3 }, -- 麻痹珠Ⅲ【3】
    [36] = { kind = "weapon", level = 1 }, -- 睡眠珠【1】
    [37] = { kind = "weapon", level = 2 }, -- 睡眠珠Ⅱ【2】
    [38] = { kind = "weapon", level = 3 }, -- 睡眠珠Ⅲ【3】
    [39] = { kind = "weapon", level = 1 }, -- 爆破珠【1】
    [40] = { kind = "weapon", level = 2 }, -- 爆破珠Ⅱ【2】
    [41] = { kind = "weapon", level = 3 }, -- 爆破珠Ⅲ【3】
    [42] = { kind = "weapon", level = 1 }, -- 匠珠【1】
    [43] = { kind = "weapon", level = 2 }, -- 匠珠Ⅱ【2】
    [44] = { kind = "weapon", level = 3 }, -- 匠珠Ⅲ【3】
    [45] = { kind = "weapon", level = 1 }, -- 利刃珠【1】
    [46] = { kind = "weapon", level = 2 }, -- 利刃珠Ⅱ【2】
    [47] = { kind = "weapon", level = 3 }, -- 利刃珠Ⅲ【3】
    [48] = { kind = "weapon", level = 1 }, -- 刚刃珠【1】
    [49] = { kind = "weapon", level = 2 }, -- 刚刃珠Ⅱ【2】
    [50] = { kind = "weapon", level = 3 }, -- 刚刃珠Ⅲ【3】
    [51] = { kind = "weapon", level = 1 }, -- 心眼珠【1】
    [52] = { kind = "weapon", level = 2 }, -- 心眼珠Ⅱ【2】
    [53] = { kind = "weapon", level = 3 }, -- 心眼珠Ⅲ【3】
    [54] = { kind = "weapon", level = 1 }, -- 射法珠【1】
    [55] = { kind = "weapon", level = 2 }, -- 射法珠Ⅱ【2】
    [56] = { kind = "weapon", level = 3 }, -- 射法珠Ⅲ【3】
    [57] = { kind = "weapon", level = 1 }, -- 钝器珠【1】
    [58] = { kind = "weapon", level = 2 }, -- 钝器珠Ⅱ【2】
    [59] = { kind = "weapon", level = 3 }, -- 钝器珠Ⅲ【3】
    [61] = { kind = "weapon", level = 1 }, -- 集中珠【1】
    [62] = { kind = "weapon", level = 2 }, -- 集中珠Ⅱ【2】
    [63] = { kind = "weapon", level = 3 }, -- 集中珠Ⅲ【3】
    [64] = { kind = "weapon", level = 1 }, -- 昂扬珠【1】
    [65] = { kind = "weapon", level = 2 }, -- 昂扬珠Ⅱ【2】
    [66] = { kind = "weapon", level = 3 }, -- 昂扬珠Ⅲ【3】
    [67] = { kind = "armor", level = 1 }, -- 强走珠【1】
    [68] = { kind = "armor", level = 1 }, -- 体术珠【1】
    [69] = { kind = "weapon", level = 1 }, -- 铁壁珠【1】
    [70] = { kind = "weapon", level = 2 }, -- 铁壁珠Ⅱ【2】
    [71] = { kind = "weapon", level = 3 }, -- 铁壁珠Ⅲ【3】
    [72] = { kind = "weapon", level = 1 }, -- 强壁珠【1】
    [73] = { kind = "weapon", level = 2 }, -- 强壁珠Ⅱ【2】
    [74] = { kind = "weapon", level = 3 }, -- 强壁珠Ⅲ【3】
    [75] = { kind = "weapon", level = 1 }, -- 守势珠【1】
    [76] = { kind = "weapon", level = 2 }, -- 守势珠Ⅱ【2】
    [77] = { kind = "weapon", level = 3 }, -- 守势珠Ⅲ【3】
    [78] = { kind = "weapon", level = 1 }, -- 拔刀珠【1】
    [79] = { kind = "weapon", level = 2 }, -- 拔刀珠Ⅱ【2】
    [80] = { kind = "weapon", level = 3 }, -- 拔刀珠Ⅲ【3】
    [81] = { kind = "weapon", level = 1 }, -- 拔打珠【1】
    [82] = { kind = "weapon", level = 2 }, -- 拔打珠Ⅱ【2】
    [83] = { kind = "weapon", level = 3 }, -- 拔打珠Ⅲ【3】
    [84] = { kind = "armor", level = 1 }, -- 速纳珠【1】
    [85] = { kind = "weapon", level = 1 }, -- 击晕珠【1】
    [86] = { kind = "weapon", level = 2 }, -- 击晕珠Ⅱ【2】
    [87] = { kind = "weapon", level = 3 }, -- 击晕珠Ⅲ【3】
    [88] = { kind = "weapon", level = 1 }, -- 夺气珠【1】
    [89] = { kind = "weapon", level = 2 }, -- 夺气珠Ⅱ【2】
    [90] = { kind = "weapon", level = 3 }, -- 夺气珠Ⅲ【3】
    [91] = { kind = "weapon", level = 2 }, -- 鼓笛珠【2】
    [92] = { kind = "weapon", level = 1 }, -- 炮术珠【1】
    [93] = { kind = "weapon", level = 2 }, -- 炮术珠Ⅱ【2】
    [94] = { kind = "weapon", level = 3 }, -- 炮术珠Ⅲ【3】
    [95] = { kind = "weapon", level = 1 }, -- 增弹珠【1】
    [96] = { kind = "weapon", level = 2 }, -- 增弹珠Ⅱ【2】
    [97] = { kind = "weapon", level = 1 }, -- 特射珠【1】
    [98] = { kind = "weapon", level = 2 }, -- 特射珠Ⅱ【2】
    [99] = { kind = "weapon", level = 3 }, -- 强弹珠【3】
    [100] = { kind = "weapon", level = 3 }, -- 贯穿珠【3】
    [101] = { kind = "weapon", level = 3 }, -- 散弹珠【3】
    [102] = { kind = "weapon", level = 3 }, -- 速射珠【3】
    [105] = { kind = "weapon", level = 1 }, -- 打磨珠【1】
    [106] = { kind = "weapon", level = 2 }, -- 打磨珠Ⅱ【2】
    [107] = { kind = "weapon", level = 1 }, -- 速变珠【1】
    [108] = { kind = "weapon", level = 2 }, -- 速变珠Ⅱ【2】
    [109] = { kind = "weapon", level = 3 }, -- 速变珠Ⅲ【3】
    [110] = { kind = "weapon", level = 1 }, -- 蓄幅珠【1】
    [111] = { kind = "weapon", level = 2 }, -- 蓄幅珠Ⅱ【2】
    [112] = { kind = "weapon", level = 3 }, -- 蓄幅珠Ⅲ【3】
    [113] = { kind = "armor", level = 1 }, -- 缓冲珠【1】
    [114] = { kind = "weapon", level = 2 }, -- 毒瓶珠【2】
    [115] = { kind = "weapon", level = 3 }, -- 痹瓶珠【3】
    [116] = { kind = "weapon", level = 3 }, -- 眠瓶珠【3】
    [117] = { kind = "weapon", level = 2 }, -- 爆瓶珠【2】
    [118] = { kind = "weapon", level = 2 }, -- 飞燕珠【2】
    [119] = { kind = "weapon", level = 1 }, -- 特会珠【1】
    [120] = { kind = "weapon", level = 2 }, -- 特会珠Ⅱ【2】
    [121] = { kind = "weapon", level = 3 }, -- 特会珠Ⅲ【3】
    [122] = { kind = "weapon", level = 2 }, -- 蓄击珠【2】
    [123] = { kind = "armor", level = 3 }, -- 挑战珠【3】
    [124] = { kind = "armor", level = 2 }, -- 无伤珠【2】
    [125] = { kind = "armor", level = 2 }, -- 逆上珠【2】
    [126] = { kind = "armor", level = 3 }, -- 痛击珠【3】
    [127] = { kind = "armor", level = 3 }, -- 全开珠【3】
    [128] = { kind = "armor", level = 2 }, -- 浑身珠【2】
    [129] = { kind = "armor", level = 2 }, -- 早气珠【2】
    [131] = { kind = "armor", level = 1 }, -- 防御珠【1】
    [132] = { kind = "armor", level = 1 }, -- 加护珠【1】
    [133] = { kind = "armor", level = 1 }, -- 治愈珠【1】
    [134] = { kind = "armor", level = 1 }, -- 早复珠【1】
    [135] = { kind = "armor", level = 1 }, -- 快吃珠【1】
    [136] = { kind = "armor", level = 2 }, -- 防音珠【2】
    [137] = { kind = "armor", level = 1 }, -- 防风珠【1】
    [138] = { kind = "armor", level = 1 }, -- 耐震珠【1】
    [139] = { kind = "armor", level = 2 }, -- 回避珠【2】
    [140] = { kind = "armor", level = 2 }, -- 跳跃珠【2】
    [141] = { kind = "armor", level = 1 }, -- 耐火珠【1】
    [142] = { kind = "armor", level = 1 }, -- 耐水珠【1】
    [143] = { kind = "armor", level = 1 }, -- 耐雷珠【1】
    [144] = { kind = "armor", level = 1 }, -- 耐冰珠【1】
    [145] = { kind = "armor", level = 1 }, -- 耐龙珠【1】
    [146] = { kind = "armor", level = 1 }, -- 耐毒珠【1】
    [147] = { kind = "armor", level = 1 }, -- 耐麻珠【1】
    [148] = { kind = "armor", level = 1 }, -- 耐眠珠【1】
    [149] = { kind = "armor", level = 1 }, -- 耐绝珠【1】
    [151] = { kind = "armor", level = 1 }, -- 耐爆珠【1】
    [152] = { kind = "armor", level = 1 }, -- 沼渡珠【1】
    [153] = { kind = "armor", level = 1 }, -- 植学珠【1】
    [154] = { kind = "armor", level = 1 }, -- 地学珠【1】
    [155] = { kind = "armor", level = 2 }, -- 重击珠【2】
    [156] = { kind = "armor", level = 1 }, -- 爆师珠【1】
    [157] = { kind = "armor", level = 2 }, -- 嗜菇珠【2】
    [158] = { kind = "armor", level = 1 }, -- 持续珠【1】
    [159] = { kind = "armor", level = 1 }, -- 友爱珠【1】
    [160] = { kind = "armor", level = 1 }, -- 节食珠【1】
    [161] = { kind = "armor", level = 2 }, -- 底力珠【2】
    [162] = { kind = "armor", level = 1 }, -- 耐冲珠【1】
    [163] = { kind = "armor", level = 1 }, -- 强跳珠【1】
    [164] = { kind = "armor", level = 1 }, -- 无食珠【1】
    [165] = { kind = "armor", level = 1 }, -- 飞跃珠【1】
    [166] = { kind = "armor", level = 1 }, -- 登壁珠【1】
    [167] = { kind = "armor", level = 2 }, -- 逆袭珠【2】
    [168] = { kind = "armor", level = 3 }, -- 攻势珠【3】
    [169] = { kind = "armor", level = 2 }, -- 转福珠【2】
    [170] = { kind = "armor", level = 3 }, -- 连击珠【3】
    [171] = { kind = "armor", level = 3 }, -- 反攻珠【3】
    [172] = { kind = "armor", level = 2 }, -- 急袭珠【2】
    [173] = { kind = "armor", level = 1 }, -- 耐裂珠【1】
    [174] = { kind = "armor", level = 1 }, -- 耐防珠【1】
    [176] = { kind = "armor", level = 1 }, -- 耐臭珠【1】
    [178] = { kind = "armor", level = 1 }, -- 猎手珠【1】
    [179] = { kind = "armor", level = 1 }, -- 环境珠【1】
    [180] = { kind = "armor", level = 1 }, -- 闪光珠【1】
    [181] = { kind = "armor", level = 1 }, -- 标本珠【1】
    [182] = { kind = "armor", level = 2 }, -- 整备珠【2】
    [183] = { kind = "armor", level = 1 }, -- 威吓珠【1】
    [184] = { kind = "armor", level = 1 }, -- 适应珠【1】
    [185] = { kind = "armor", level = 1 }, -- 钻研珠【1】
    [186] = { kind = "armor", level = 1 }, -- 耐缚珠【1】
    [187] = { kind = "armor", level = 3 }, -- 刺击珠【3】
    [190] = { kind = "armor", level = 1 }, -- 抗狂珠【1】
    [191] = { kind = "weapon", level = 1 }, -- 积弹珠【1】
    [192] = { kind = "weapon", level = 2 }, -- 积弹珠Ⅱ【2】
    [193] = { kind = "weapon", level = 3 }, -- 积弹珠Ⅲ【3】
    [194] = { kind = "weapon", level = 1 }, -- 初弹珠【1】
    [195] = { kind = "weapon", level = 2 }, -- 初弹珠Ⅱ【2】
    [196] = { kind = "weapon", level = 3 }, -- 初弹珠Ⅲ【3】
    [206] = { kind = "weapon", level = 3 }, -- 利刃·匠珠【3】
    [207] = { kind = "weapon", level = 3 }, -- 利刃·铁壁珠【3】
    [208] = { kind = "weapon", level = 3 }, -- 利刃·击晕珠【3】
    [215] = { kind = "weapon", level = 3 }, -- 集中·匠珠【3】
    [216] = { kind = "weapon", level = 3 }, -- 集中·击晕珠【3】
    [217] = { kind = "weapon", level = 3 }, -- 集中·射法珠【3】
    [221] = { kind = "weapon", level = 3 }, -- 昂扬·匠珠【3】
    [225] = { kind = "weapon", level = 3 }, -- 强壁·匠珠【3】
    [226] = { kind = "weapon", level = 3 }, -- 强壁·铁壁珠【3】
    [230] = { kind = "weapon", level = 3 }, -- 守势·匠珠【3】
    [231] = { kind = "weapon", level = 3 }, -- 守势·铁壁珠【3】
    [233] = { kind = "weapon", level = 3 }, -- 鼓笛·攻击珠【3】
    [234] = { kind = "weapon", level = 3 }, -- 鼓笛·达人珠【3】
    [235] = { kind = "weapon", level = 3 }, -- 鼓笛·匠珠【3】
    [236] = { kind = "weapon", level = 3 }, -- 鼓笛·击晕珠【3】
    [237] = { kind = "weapon", level = 3 }, -- 鼓笛·拔刀珠【3】
    [238] = { kind = "weapon", level = 3 }, -- 增弹·攻击珠【3】
    [239] = { kind = "weapon", level = 3 }, -- 增弹·达人珠【3】
    [240] = { kind = "weapon", level = 3 }, -- 增弹·匠珠【3】
    [241] = { kind = "weapon", level = 3 }, -- 增弹·铁壁珠【3】
    [242] = { kind = "weapon", level = 3 }, -- 增弹·拔刀珠【3】
    [243] = { kind = "weapon", level = 3 }, -- 打磨·攻击珠【3】
    [244] = { kind = "weapon", level = 3 }, -- 打磨·达人珠【3】
    [245] = { kind = "weapon", level = 3 }, -- 打磨·匠珠【3】
    [246] = { kind = "weapon", level = 3 }, -- 打磨·铁壁珠【3】
    [247] = { kind = "weapon", level = 3 }, -- 打磨·击晕珠【3】
    [248] = { kind = "weapon", level = 3 }, -- 打磨·拔刀珠【3】
    [251] = { kind = "weapon", level = 3 }, -- 速变·匠珠【3】
    [252] = { kind = "weapon", level = 3 }, -- 速变·铁壁珠【3】
    [253] = { kind = "weapon", level = 3 }, -- 速变·击晕珠【3】
    [257] = { kind = "weapon", level = 3 }, -- 蓄幅·匠珠【3】
    [258] = { kind = "weapon", level = 3 }, -- 蓄幅·击晕珠【3】
    [262] = { kind = "weapon", level = 3 }, -- 积弹·铁壁珠【3】
    [263] = { kind = "weapon", level = 3 }, -- 积弹·射法珠【3】
    [266] = { kind = "weapon", level = 3 }, -- 初弹·铁壁珠【3】
    [267] = { kind = "weapon", level = 3 }, -- 初弹·射法珠【3】
    [268] = { kind = "weapon", level = 3 }, -- 飞燕·攻击珠【3】
    [269] = { kind = "weapon", level = 3 }, -- 飞燕·达人珠【3】
    [270] = { kind = "weapon", level = 3 }, -- 飞燕·匠珠【3】
    [271] = { kind = "weapon", level = 3 }, -- 飞燕·拔刀珠【3】
    [272] = { kind = "weapon", level = 3 }, -- 蓄击·攻击珠【3】
    [273] = { kind = "weapon", level = 3 }, -- 蓄击·达人珠【3】
    [274] = { kind = "weapon", level = 3 }, -- 蓄击·匠珠【3】
    [275] = { kind = "weapon", level = 3 }, -- 蓄击·击晕珠【3】
    [276] = { kind = "weapon", level = 3 }, -- 蓄击·拔刀珠【3】
    [279] = { kind = "weapon", level = 3 }, -- 属会·匠珠【3】
    [280] = { kind = "weapon", level = 3 }, -- 属会·铁壁珠【3】
    [281] = { kind = "weapon", level = 3 }, -- 属会·击晕珠【3】
    [282] = { kind = "weapon", level = 3 }, -- 属会·射法珠【3】
    [286] = { kind = "weapon", level = 3 }, -- 特会·匠珠【3】
    [287] = { kind = "weapon", level = 3 }, -- 特会·铁壁珠【3】
    [288] = { kind = "weapon", level = 3 }, -- 特会·击晕珠【3】
    [289] = { kind = "weapon", level = 3 }, -- 特会·射法珠【3】
    [296] = { kind = "weapon", level = 3 }, -- 拔打·匠珠【3】
    [297] = { kind = "weapon", level = 3 }, -- 拔打·铁壁珠【3】
    [298] = { kind = "weapon", level = 3 }, -- 拔打·击晕珠【3】
    [302] = { kind = "weapon", level = 3 }, -- 火炎·匠珠【3】
    [303] = { kind = "weapon", level = 3 }, -- 火炎·铁壁珠【3】
    [304] = { kind = "weapon", level = 3 }, -- 火炎·击晕珠【3】
    [305] = { kind = "weapon", level = 3 }, -- 火炎·射法珠【3】
    [309] = { kind = "weapon", level = 3 }, -- 流水·匠珠【3】
    [310] = { kind = "weapon", level = 3 }, -- 流水·铁壁珠【3】
    [311] = { kind = "weapon", level = 3 }, -- 流水·击晕珠【3】
    [312] = { kind = "weapon", level = 3 }, -- 流水·射法珠【3】
    [316] = { kind = "weapon", level = 3 }, -- 雷光·匠珠【3】
    [317] = { kind = "weapon", level = 3 }, -- 雷光·铁壁珠【3】
    [318] = { kind = "weapon", level = 3 }, -- 雷光·击晕珠【3】
    [319] = { kind = "weapon", level = 3 }, -- 雷光·射法珠【3】
    [323] = { kind = "weapon", level = 3 }, -- 冰结·匠珠【3】
    [324] = { kind = "weapon", level = 3 }, -- 冰结·铁壁珠【3】
    [325] = { kind = "weapon", level = 3 }, -- 冰结·击晕珠【3】
    [326] = { kind = "weapon", level = 3 }, -- 冰结·射法珠【3】
    [330] = { kind = "weapon", level = 3 }, -- 破龙·匠珠【3】
    [331] = { kind = "weapon", level = 3 }, -- 破龙·铁壁珠【3】
    [332] = { kind = "weapon", level = 3 }, -- 破龙·击晕珠【3】
    [333] = { kind = "weapon", level = 3 }, -- 破龙·射法珠【3】
    [335] = { kind = "weapon", level = 2 }, -- 强毒珠【2】
    [336] = { kind = "weapon", level = 3 }, -- 强毒·攻击珠【3】
    [337] = { kind = "weapon", level = 3 }, -- 强毒·达人珠【3】
    [338] = { kind = "weapon", level = 3 }, -- 强毒·匠珠【3】
    [339] = { kind = "weapon", level = 3 }, -- 强毒·铁壁珠【3】
    [340] = { kind = "weapon", level = 3 }, -- 强毒·击晕珠【3】
    [341] = { kind = "weapon", level = 3 }, -- 强毒·射法珠【3】
    [342] = { kind = "weapon", level = 3 }, -- 强毒·拔刀珠【3】
    [343] = { kind = "weapon", level = 2 }, -- 疲瓶珠【2】
    [344] = { kind = "weapon", level = 3 }, -- 火炎·利刃珠【3】
    [345] = { kind = "weapon", level = 3 }, -- 火炎·集中珠【3】
    [346] = { kind = "weapon", level = 3 }, -- 火炎·昂扬珠【3】
    [347] = { kind = "weapon", level = 3 }, -- 火炎·强壁珠【3】
    [348] = { kind = "weapon", level = 3 }, -- 火炎·守势珠【3】
    [349] = { kind = "weapon", level = 3 }, -- 火炎·速变珠【3】
    [350] = { kind = "weapon", level = 3 }, -- 火炎·积弹珠【3】
    [351] = { kind = "weapon", level = 3 }, -- 火炎·初弹珠【3】
    [352] = { kind = "weapon", level = 3 }, -- 火炎·属会珠【3】
    [354] = { kind = "weapon", level = 3 }, -- 流水·利刃珠【3】
    [355] = { kind = "weapon", level = 3 }, -- 流水·集中珠【3】
    [356] = { kind = "weapon", level = 3 }, -- 流水·昂扬珠【3】
    [357] = { kind = "weapon", level = 3 }, -- 流水·强壁珠【3】
    [358] = { kind = "weapon", level = 3 }, -- 流水·守势珠【3】
    [359] = { kind = "weapon", level = 3 }, -- 流水·速变珠【3】
    [360] = { kind = "weapon", level = 3 }, -- 流水·积弹珠【3】
    [361] = { kind = "weapon", level = 3 }, -- 流水·初弹珠【3】
    [362] = { kind = "weapon", level = 3 }, -- 流水·属会珠【3】
    [364] = { kind = "weapon", level = 3 }, -- 雷光·利刃珠【3】
    [365] = { kind = "weapon", level = 3 }, -- 雷光·集中珠【3】
    [366] = { kind = "weapon", level = 3 }, -- 雷光·昂扬珠【3】
    [367] = { kind = "weapon", level = 3 }, -- 雷光·强壁珠【3】
    [368] = { kind = "weapon", level = 3 }, -- 雷光·守势珠【3】
    [369] = { kind = "weapon", level = 3 }, -- 雷光·速变珠【3】
    [370] = { kind = "weapon", level = 3 }, -- 雷光·积弹珠【3】
    [371] = { kind = "weapon", level = 3 }, -- 雷光·初弹珠【3】
    [372] = { kind = "weapon", level = 3 }, -- 雷光·属会珠【3】
    [374] = { kind = "weapon", level = 3 }, -- 冰结·利刃珠【3】
    [375] = { kind = "weapon", level = 3 }, -- 冰结·集中珠【3】
    [376] = { kind = "weapon", level = 3 }, -- 冰结·昂扬珠【3】
    [377] = { kind = "weapon", level = 3 }, -- 冰结·强壁珠【3】
    [378] = { kind = "weapon", level = 3 }, -- 冰结·守势珠【3】
    [379] = { kind = "weapon", level = 3 }, -- 冰结·速变珠【3】
    [380] = { kind = "weapon", level = 3 }, -- 冰结·积弹珠【3】
    [381] = { kind = "weapon", level = 3 }, -- 冰结·初弹珠【3】
    [382] = { kind = "weapon", level = 3 }, -- 冰结·属会珠【3】
    [384] = { kind = "weapon", level = 3 }, -- 破龙·利刃珠【3】
    [385] = { kind = "weapon", level = 3 }, -- 破龙·集中珠【3】
    [386] = { kind = "weapon", level = 3 }, -- 破龙·昂扬珠【3】
    [387] = { kind = "weapon", level = 3 }, -- 破龙·强壁珠【3】
    [388] = { kind = "weapon", level = 3 }, -- 破龙·守势珠【3】
    [389] = { kind = "weapon", level = 3 }, -- 破龙·速变珠【3】
    [390] = { kind = "weapon", level = 3 }, -- 破龙·积弹珠【3】
    [391] = { kind = "weapon", level = 3 }, -- 破龙·初弹珠【3】
    [392] = { kind = "weapon", level = 3 }, -- 破龙·属会珠【3】
    [394] = { kind = "weapon", level = 3 }, -- 利刃·火炎珠【3】
    [395] = { kind = "weapon", level = 3 }, -- 利刃·流水珠【3】
    [396] = { kind = "weapon", level = 3 }, -- 利刃·雷光珠【3】
    [397] = { kind = "weapon", level = 3 }, -- 利刃·冰结珠【3】
    [398] = { kind = "weapon", level = 3 }, -- 利刃·破龙珠【3】
    [399] = { kind = "weapon", level = 3 }, -- 集中·火炎珠【3】
    [400] = { kind = "weapon", level = 3 }, -- 集中·流水珠【3】
    [401] = { kind = "weapon", level = 3 }, -- 集中·雷光珠【3】
    [402] = { kind = "weapon", level = 3 }, -- 集中·冰结珠【3】
    [403] = { kind = "weapon", level = 3 }, -- 集中·破龙珠【3】
    [404] = { kind = "weapon", level = 3 }, -- 昂扬·火炎珠【3】
    [405] = { kind = "weapon", level = 3 }, -- 昂扬·流水珠【3】
    [406] = { kind = "weapon", level = 3 }, -- 昂扬·雷光珠【3】
    [407] = { kind = "weapon", level = 3 }, -- 昂扬·冰结珠【3】
    [408] = { kind = "weapon", level = 3 }, -- 昂扬·破龙珠【3】
    [409] = { kind = "weapon", level = 3 }, -- 强壁·火炎珠【3】
    [410] = { kind = "weapon", level = 3 }, -- 强壁·流水珠【3】
    [411] = { kind = "weapon", level = 3 }, -- 强壁·雷光珠【3】
    [412] = { kind = "weapon", level = 3 }, -- 强壁·冰结珠【3】
    [413] = { kind = "weapon", level = 3 }, -- 强壁·破龙珠【3】
    [414] = { kind = "weapon", level = 3 }, -- 守势·火炎珠【3】
    [415] = { kind = "weapon", level = 3 }, -- 守势·流水珠【3】
    [416] = { kind = "weapon", level = 3 }, -- 守势·雷光珠【3】
    [417] = { kind = "weapon", level = 3 }, -- 守势·冰结珠【3】
    [418] = { kind = "weapon", level = 3 }, -- 守势·破龙珠【3】
    [419] = { kind = "weapon", level = 3 }, -- 速变·火炎珠【3】
    [420] = { kind = "weapon", level = 3 }, -- 速变·流水珠【3】
    [421] = { kind = "weapon", level = 3 }, -- 速变·雷光珠【3】
    [422] = { kind = "weapon", level = 3 }, -- 速变·冰结珠【3】
    [423] = { kind = "weapon", level = 3 }, -- 速变·破龙珠【3】
    [424] = { kind = "weapon", level = 3 }, -- 积弹·火炎珠【3】
    [425] = { kind = "weapon", level = 3 }, -- 积弹·流水珠【3】
    [426] = { kind = "weapon", level = 3 }, -- 积弹·雷光珠【3】
    [427] = { kind = "weapon", level = 3 }, -- 积弹·冰结珠【3】
    [428] = { kind = "weapon", level = 3 }, -- 积弹·破龙珠【3】
    [429] = { kind = "weapon", level = 3 }, -- 初弹·火炎珠【3】
    [430] = { kind = "weapon", level = 3 }, -- 初弹·流水珠【3】
    [431] = { kind = "weapon", level = 3 }, -- 初弹·雷光珠【3】
    [432] = { kind = "weapon", level = 3 }, -- 初弹·冰结珠【3】
    [433] = { kind = "weapon", level = 3 }, -- 初弹·破龙珠【3】
    [434] = { kind = "weapon", level = 3 }, -- 属会·火炎珠【3】
    [435] = { kind = "weapon", level = 3 }, -- 属会·流水珠【3】
    [436] = { kind = "weapon", level = 3 }, -- 属会·雷光珠【3】
    [437] = { kind = "weapon", level = 3 }, -- 属会·冰结珠【3】
    [438] = { kind = "weapon", level = 3 }, -- 属会·破龙珠【3】
}

-- For the "same Artian base, different element" sub-weapon rule: swap one damage element deco for another.
local ELEMENT_DECO_SWAP_BY_ID = {
    fire = {
        [18] = 15,
        [19] = 16,
        [20] = 17,
        [21] = 15,
        [22] = 16,
        [23] = 17,
        [24] = 15,
        [25] = 16,
        [26] = 17,
        [27] = 15,
        [28] = 16,
        [29] = 17,
        [309] = 302,
        [310] = 303,
        [311] = 304,
        [312] = 305,
        [316] = 302,
        [317] = 303,
        [318] = 304,
        [319] = 305,
        [323] = 302,
        [324] = 303,
        [325] = 304,
        [326] = 305,
        [330] = 302,
        [331] = 303,
        [332] = 304,
        [333] = 305,
        [354] = 344,
        [355] = 345,
        [356] = 346,
        [357] = 347,
        [358] = 348,
        [359] = 349,
        [360] = 350,
        [361] = 351,
        [362] = 352,
        [364] = 344,
        [365] = 345,
        [366] = 346,
        [367] = 347,
        [368] = 348,
        [369] = 349,
        [370] = 350,
        [371] = 351,
        [372] = 352,
        [374] = 344,
        [375] = 345,
        [376] = 346,
        [377] = 347,
        [378] = 348,
        [379] = 349,
        [380] = 350,
        [381] = 351,
        [382] = 352,
        [384] = 344,
        [385] = 345,
        [386] = 346,
        [387] = 347,
        [388] = 348,
        [389] = 349,
        [390] = 350,
        [391] = 351,
        [392] = 352,
        [395] = 394,
        [396] = 394,
        [397] = 394,
        [398] = 394,
        [400] = 399,
        [401] = 399,
        [402] = 399,
        [403] = 399,
        [405] = 404,
        [406] = 404,
        [407] = 404,
        [408] = 404,
        [410] = 409,
        [411] = 409,
        [412] = 409,
        [413] = 409,
        [415] = 414,
        [416] = 414,
        [417] = 414,
        [418] = 414,
        [420] = 419,
        [421] = 419,
        [422] = 419,
        [423] = 419,
        [425] = 424,
        [426] = 424,
        [427] = 424,
        [428] = 424,
        [430] = 429,
        [431] = 429,
        [432] = 429,
        [433] = 429,
        [435] = 434,
        [436] = 434,
        [437] = 434,
        [438] = 434,
    },
    water = {
        [15] = 18,
        [16] = 19,
        [17] = 20,
        [21] = 18,
        [22] = 19,
        [23] = 20,
        [24] = 18,
        [25] = 19,
        [26] = 20,
        [27] = 18,
        [28] = 19,
        [29] = 20,
        [302] = 309,
        [303] = 310,
        [304] = 311,
        [305] = 312,
        [316] = 309,
        [317] = 310,
        [318] = 311,
        [319] = 312,
        [323] = 309,
        [324] = 310,
        [325] = 311,
        [326] = 312,
        [330] = 309,
        [331] = 310,
        [332] = 311,
        [333] = 312,
        [344] = 354,
        [345] = 355,
        [346] = 356,
        [347] = 357,
        [348] = 358,
        [349] = 359,
        [350] = 360,
        [351] = 361,
        [352] = 362,
        [364] = 354,
        [365] = 355,
        [366] = 356,
        [367] = 357,
        [368] = 358,
        [369] = 359,
        [370] = 360,
        [371] = 361,
        [372] = 362,
        [374] = 354,
        [375] = 355,
        [376] = 356,
        [377] = 357,
        [378] = 358,
        [379] = 359,
        [380] = 360,
        [381] = 361,
        [382] = 362,
        [384] = 354,
        [385] = 355,
        [386] = 356,
        [387] = 357,
        [388] = 358,
        [389] = 359,
        [390] = 360,
        [391] = 361,
        [392] = 362,
        [394] = 395,
        [396] = 395,
        [397] = 395,
        [398] = 395,
        [399] = 400,
        [401] = 400,
        [402] = 400,
        [403] = 400,
        [404] = 405,
        [406] = 405,
        [407] = 405,
        [408] = 405,
        [409] = 410,
        [411] = 410,
        [412] = 410,
        [413] = 410,
        [414] = 415,
        [416] = 415,
        [417] = 415,
        [418] = 415,
        [419] = 420,
        [421] = 420,
        [422] = 420,
        [423] = 420,
        [424] = 425,
        [426] = 425,
        [427] = 425,
        [428] = 425,
        [429] = 430,
        [431] = 430,
        [432] = 430,
        [433] = 430,
        [434] = 435,
        [436] = 435,
        [437] = 435,
        [438] = 435,
    },
    thunder = {
        [15] = 21,
        [16] = 22,
        [17] = 23,
        [18] = 21,
        [19] = 22,
        [20] = 23,
        [24] = 21,
        [25] = 22,
        [26] = 23,
        [27] = 21,
        [28] = 22,
        [29] = 23,
        [302] = 316,
        [303] = 317,
        [304] = 318,
        [305] = 319,
        [309] = 316,
        [310] = 317,
        [311] = 318,
        [312] = 319,
        [323] = 316,
        [324] = 317,
        [325] = 318,
        [326] = 319,
        [330] = 316,
        [331] = 317,
        [332] = 318,
        [333] = 319,
        [344] = 364,
        [345] = 365,
        [346] = 366,
        [347] = 367,
        [348] = 368,
        [349] = 369,
        [350] = 370,
        [351] = 371,
        [352] = 372,
        [354] = 364,
        [355] = 365,
        [356] = 366,
        [357] = 367,
        [358] = 368,
        [359] = 369,
        [360] = 370,
        [361] = 371,
        [362] = 372,
        [374] = 364,
        [375] = 365,
        [376] = 366,
        [377] = 367,
        [378] = 368,
        [379] = 369,
        [380] = 370,
        [381] = 371,
        [382] = 372,
        [384] = 364,
        [385] = 365,
        [386] = 366,
        [387] = 367,
        [388] = 368,
        [389] = 369,
        [390] = 370,
        [391] = 371,
        [392] = 372,
        [394] = 396,
        [395] = 396,
        [397] = 396,
        [398] = 396,
        [399] = 401,
        [400] = 401,
        [402] = 401,
        [403] = 401,
        [404] = 406,
        [405] = 406,
        [407] = 406,
        [408] = 406,
        [409] = 411,
        [410] = 411,
        [412] = 411,
        [413] = 411,
        [414] = 416,
        [415] = 416,
        [417] = 416,
        [418] = 416,
        [419] = 421,
        [420] = 421,
        [422] = 421,
        [423] = 421,
        [424] = 426,
        [425] = 426,
        [427] = 426,
        [428] = 426,
        [429] = 431,
        [430] = 431,
        [432] = 431,
        [433] = 431,
        [434] = 436,
        [435] = 436,
        [437] = 436,
        [438] = 436,
    },
    ice = {
        [15] = 24,
        [16] = 25,
        [17] = 26,
        [18] = 24,
        [19] = 25,
        [20] = 26,
        [21] = 24,
        [22] = 25,
        [23] = 26,
        [27] = 24,
        [28] = 25,
        [29] = 26,
        [302] = 323,
        [303] = 324,
        [304] = 325,
        [305] = 326,
        [309] = 323,
        [310] = 324,
        [311] = 325,
        [312] = 326,
        [316] = 323,
        [317] = 324,
        [318] = 325,
        [319] = 326,
        [330] = 323,
        [331] = 324,
        [332] = 325,
        [333] = 326,
        [344] = 374,
        [345] = 375,
        [346] = 376,
        [347] = 377,
        [348] = 378,
        [349] = 379,
        [350] = 380,
        [351] = 381,
        [352] = 382,
        [354] = 374,
        [355] = 375,
        [356] = 376,
        [357] = 377,
        [358] = 378,
        [359] = 379,
        [360] = 380,
        [361] = 381,
        [362] = 382,
        [364] = 374,
        [365] = 375,
        [366] = 376,
        [367] = 377,
        [368] = 378,
        [369] = 379,
        [370] = 380,
        [371] = 381,
        [372] = 382,
        [384] = 374,
        [385] = 375,
        [386] = 376,
        [387] = 377,
        [388] = 378,
        [389] = 379,
        [390] = 380,
        [391] = 381,
        [392] = 382,
        [394] = 397,
        [395] = 397,
        [396] = 397,
        [398] = 397,
        [399] = 402,
        [400] = 402,
        [401] = 402,
        [403] = 402,
        [404] = 407,
        [405] = 407,
        [406] = 407,
        [408] = 407,
        [409] = 412,
        [410] = 412,
        [411] = 412,
        [413] = 412,
        [414] = 417,
        [415] = 417,
        [416] = 417,
        [418] = 417,
        [419] = 422,
        [420] = 422,
        [421] = 422,
        [423] = 422,
        [424] = 427,
        [425] = 427,
        [426] = 427,
        [428] = 427,
        [429] = 432,
        [430] = 432,
        [431] = 432,
        [433] = 432,
        [434] = 437,
        [435] = 437,
        [436] = 437,
        [438] = 437,
    },
    dragon = {
        [15] = 27,
        [16] = 28,
        [17] = 29,
        [18] = 27,
        [19] = 28,
        [20] = 29,
        [21] = 27,
        [22] = 28,
        [23] = 29,
        [24] = 27,
        [25] = 28,
        [26] = 29,
        [302] = 330,
        [303] = 331,
        [304] = 332,
        [305] = 333,
        [309] = 330,
        [310] = 331,
        [311] = 332,
        [312] = 333,
        [316] = 330,
        [317] = 331,
        [318] = 332,
        [319] = 333,
        [323] = 330,
        [324] = 331,
        [325] = 332,
        [326] = 333,
        [344] = 384,
        [345] = 385,
        [346] = 386,
        [347] = 387,
        [348] = 388,
        [349] = 389,
        [350] = 390,
        [351] = 391,
        [352] = 392,
        [354] = 384,
        [355] = 385,
        [356] = 386,
        [357] = 387,
        [358] = 388,
        [359] = 389,
        [360] = 390,
        [361] = 391,
        [362] = 392,
        [364] = 384,
        [365] = 385,
        [366] = 386,
        [367] = 387,
        [368] = 388,
        [369] = 389,
        [370] = 390,
        [371] = 391,
        [372] = 392,
        [374] = 384,
        [375] = 385,
        [376] = 386,
        [377] = 387,
        [378] = 388,
        [379] = 389,
        [380] = 390,
        [381] = 391,
        [382] = 392,
        [394] = 398,
        [395] = 398,
        [396] = 398,
        [397] = 398,
        [399] = 403,
        [400] = 403,
        [401] = 403,
        [402] = 403,
        [404] = 408,
        [405] = 408,
        [406] = 408,
        [407] = 408,
        [409] = 413,
        [410] = 413,
        [411] = 413,
        [412] = 413,
        [414] = 418,
        [415] = 418,
        [416] = 418,
        [417] = 418,
        [419] = 423,
        [420] = 423,
        [421] = 423,
        [422] = 423,
        [424] = 428,
        [425] = 428,
        [426] = 428,
        [427] = 428,
        [429] = 433,
        [430] = 433,
        [431] = 433,
        [432] = 433,
        [434] = 438,
        [435] = 438,
        [436] = 438,
        [437] = 438,
    },
}

local function GetEquipParam(save)
    local ok, equip = pcall(function() return save:get_Equip() end)
    if ok and equip then return equip end
    return save._Equip
end

local function GetMySets(equip)
    local ok, sets = pcall(function() return equip:get_EquipMySet() end)
    if ok and sets then return sets end
    return equip._EquipMySet
end

local function SetIntAt(arr, i, v)
    local ok = pcall(function() arr:set_Item(i, v) end)
    if not ok then pcall(function() arr[i] = v end) end
end

local function WorkCategory(work)
    local ok, c = pcall(function() return work:get_Category() end)
    if ok and c ~= nil then return c end
    return work.Category or -1
end

local function GetArmorName(work)
    if not InitArmorDataFunc() then return nil end
    local ok, data = pcall(function() return Get_ArmorData:call(nil, work) end)
    if not ok or not data then return nil end
    local ok2, nm = pcall(function() return data._Name end)
    if not ok2 or not nm then return nil end
    return Localized(nm)
end

local function GetWeaponName(work)
    local ok, data = pcall(function() return Get_WeaponData:call(nil, work) end)
    if not ok or not data then return nil end
    local ok2, nm = pcall(function() return data._Name end)
    if not ok2 or not nm then return nil end
    return Localized(nm)
end

local function GetCharmName(work)
    local ok, data = pcall(function() return Get_AmuletData:call(nil, work) end)
    if not ok or not data then return nil end
    local ok2, nm = pcall(function() return data._Name end)
    if not ok2 or not nm then return nil end
    return Localized(nm)
end

local function GetWeaponTypeName(typeId)
    if not Get_WeaponTypeNameGuid then return nil end
    local ok, guid = pcall(function() return Get_WeaponTypeNameGuid:call(nil, typeId) end)
    if not ok or not guid then return nil end
    return Localized(guid)
end

-- Full weapon catalog from VariousDataManager (so missing weapons can be created)
local weaponCatalog = nil
local weaponCatalogById = nil
local function NativeIdKey(a, b)
    if a == nil or b == nil then return nil end
    local na, nb = tonumber(a), tonumber(b)
    if na == nil or nb == nil then return nil end
    return tostring(math.floor(na)) .. ":" .. tostring(math.floor(nb))
end
local weapon_init_error = nil
local WEAPON_KEYS = {
    "Bow", "ChargeAxe", "GunLance", "Hammer", "HeavyBowgun", "Lance", "LightBowgun",
    "LongSword", "Rod", "ShortSword", "SlashAxe", "Tachi", "TwinSword", "Whistle",
}
local KEY_TO_WEAPON_TYPE = {
    Bow = CONST.WeaponType.Bow,
    ChargeAxe = CONST.WeaponType.ChargeBlade,
    GunLance = CONST.WeaponType.Gunlance,
    Hammer = CONST.WeaponType.Hammer,
    HeavyBowgun = CONST.WeaponType.HeavyBowgun,
    Lance = CONST.WeaponType.Lance,
    LightBowgun = CONST.WeaponType.LightBowgun,
    LongSword = CONST.WeaponType.GreatSword,
    Rod = CONST.WeaponType.InsectGlaive,
    ShortSword = CONST.WeaponType.SwordShield,
    SlashAxe = CONST.WeaponType.SwitchAxe,
    Tachi = CONST.WeaponType.LongSword,
    TwinSword = CONST.WeaponType.DualBlades,
    Whistle = CONST.WeaponType.HuntingHorn,
}
local function InitWeaponCatalog()
    if weaponCatalog then return true end
    weaponCatalog = {}
    weaponCatalogById = {}
    local ok = pcall(function()
        local mgr = Core.GetVariousDataManager()
        local ed = mgr and mgr._Setting and mgr._Setting._EquipDatas
        if not ed then error(T("VariousDataManager 未就绪", "VariousDataManager is not ready")) end
        for _, key in ipairs(WEAPON_KEYS) do
            local tbl = ed["_Weapon" .. key]
            local vals = tbl and tbl._Values
            if vals then
                Core.ForEach(vals, function(data)
                    local nm = Localized(data._Name)
                    local raw = data["_" .. key]
                    if nm and nm ~= "" and raw ~= nil then
                        local id = raw
                        local okFix, fixed = pcall(Core.FixedToEnum, "app.WeaponDef." .. key .. "Id", raw)
                        if okFix and fixed ~= nil then id = fixed end
                        local typeId = KEY_TO_WEAPON_TYPE[key]
                        local crit = tonumber(data._Critical)
                        local entry = { typeId = typeId, weaponId = id, typeName = GetWeaponTypeName(typeId), key = key, name = nm, critical = crit }
                        local n = Norm(nm)
                        if weaponCatalog[n] == nil then weaponCatalog[n] = {} end
                        local dup = false
                        for _, e in ipairs(weaponCatalog[n]) do
                            if e.typeId == typeId and e.weaponId == id then dup = true; break end
                        end
                        if not dup then table.insert(weaponCatalog[n], entry) end
                        local idKey = NativeIdKey(typeId, id)
                        if idKey and weaponCatalogById[idKey] == nil then weaponCatalogById[idKey] = entry end
                    end
                end)
            end
        end
    end)
    if not ok then weapon_init_error = T("武器数据库扫描失败", "Weapon database scan failed") end
    return next(weaponCatalog) ~= nil
end

-- Accessory ID -> localized name
local decoByName = {}
local decoNameById = {}
local deco_init_error = nil
local function InitDecoMap()
    if next(decoByName) ~= nil then return true end
    local ok = pcall(function()
        local td = sdk.find_type_definition("app.EquipDef.ACCESSORY_ID")
        local max = td:get_field("MAX"):get_data()
        local nameFn = sdk.find_type_definition("app.EquipDef"):get_method("Name(app.EquipDef.ACCESSORY_ID)")
        for id = 0, max - 1 do
            local ok2, guid = pcall(function() return nameFn:call(nil, id) end)
            if ok2 and guid then
                local nm = Localized(guid)
                if nm and nm ~= "" then
                    local n = Norm(nm)
                    decoNameById[id] = nm
                    if decoByName[n] == nil then decoByName[n] = id end
                end
            end
        end
    end)
    if not ok then deco_init_error = "InitDecoMap failed" end
    return next(decoByName) ~= nil
end

-- Equipment box indexes
local BoxIndex = { weapons = {}, armors = {}, charms = {}, charmList = {}, free = {}, templates = { weaponByType = {}, armorByGender = {}, charm = nil, randomCharm = nil } }
local box_scan_info = T("未扫描", "Not scanned")
local function RawCategoryGender(work)
    local ok, v = pcall(function() return work.Category_Gender end)
    if ok then return v end
    return nil
end

local GetHunterGender
local function ScanBox()
    BoxIndex = { weapons = {}, weaponsById = {}, armors = {}, armorsById = {}, charms = {}, charmsById = {}, charmList = {}, free = {}, templates = { weaponByType = {}, armorByGender = {}, charm = nil, randomCharm = nil } }
    local mgr = Core.GetSaveDataManager()
    if not mgr then box_scan_info = T("等待存档载入", "Waiting for save data"); return false end
    local save = mgr:getCurrentUserSaveData()
    if not save then box_scan_info = T("等待存档载入", "Waiting for save data"); return false end
    local equip = GetEquipParam(save)
    if not equip then box_scan_info = T("无法读取 _Equip", "Cannot read _Equip"); return false end
    local box = equip._EquipBox
    BoxIndex.equip = equip
    BoxIndex.box = box
    BoxIndex.hunterGender = GetHunterGender(save)
    local count = box:get_Count()
    local nw, na, nc, fail = 0, 0, 0, 0
    for j = 0, count - 1 do
        local work = box:get_Item(j)
        if work then
            local raw = RawCategoryGender(work)
            local cat = WorkCategory(work)
            if raw == 141 or (cat ~= 0 and cat ~= 1 and cat ~= 2) then
                BoxIndex.free[#BoxIndex.free + 1] = j
            elseif cat == 1 then
                if BoxIndex.templates.weaponByType[work.FreeVal0] == nil then BoxIndex.templates.weaponByType[work.FreeVal0] = j end
                local wkey = NativeIdKey(work.FreeVal0, work.FreeVal1)
                if wkey then
                    if not BoxIndex.weaponsById[wkey] then BoxIndex.weaponsById[wkey] = {} end
                    table.insert(BoxIndex.weaponsById[wkey], {
                        idx = j,
                        typeId = work.FreeVal0,
                        weaponId = tonumber(work.FreeVal1),
                        typeName = GetWeaponTypeName(work.FreeVal0),
                    })
                end
                local nm = GetWeaponName(work)
                if nm and nm ~= "" then
                    local key = Norm(nm)
                    if not BoxIndex.weapons[key] then BoxIndex.weapons[key] = {} end
                    table.insert(BoxIndex.weapons[key], {
                        idx = j,
                        typeId = work.FreeVal0,
                        weaponId = tonumber(work.FreeVal1),
                        typeName = GetWeaponTypeName(work.FreeVal0),
                        name = nm,
                    })
                    nw = nw + 1
                else
                    fail = fail + 1
                end
            elseif cat == 0 then
                local g = raw == 1 and 1 or 0
                if BoxIndex.templates.armorByGender[g] == nil then BoxIndex.templates.armorByGender[g] = j end
                local akey = NativeIdKey(work.FreeVal0, work.FreeVal1)
                if akey then
                    if not BoxIndex.armorsById[akey] then BoxIndex.armorsById[akey] = {} end
                    table.insert(BoxIndex.armorsById[akey], { idx = j, catGender = g })
                end
                local nm = GetArmorName(work)
                if nm and nm ~= "" then
                    local key = Norm(nm)
                    local existing = BoxIndex.armors[key]
                    if existing == nil or (existing.catGender ~= g and g == (BoxIndex.hunterGender or 0)) then
                        BoxIndex.armors[key] = { idx = j, catGender = g, name = nm }
                    end
                    na = na + 1
                else
                    fail = fail + 1
                end
            elseif cat == 2 then
                if BoxIndex.templates.charm == nil then BoxIndex.templates.charm = j end
                local ckey = NativeIdKey(work.FreeVal0, work.FreeVal1)
                if ckey and BoxIndex.charmsById[ckey] == nil then BoxIndex.charmsById[ckey] = j end
                local nm = GetCharmName(work)
                if nm and nm ~= "" then
                    local key = Norm(nm)
                    if BoxIndex.charms[key] == nil then BoxIndex.charms[key] = j end
                    if BoxIndex.charmList[key] == nil then BoxIndex.charmList[key] = {} end
                    table.insert(BoxIndex.charmList[key], j)
                    local f0 = tonumber(work.FreeVal0) or -1
                    if BoxIndex.templates.randomCharm == nil and f0 >= 189 and f0 <= 192 and (tonumber(work.FreeVal1) or -1) == 1 then
                        BoxIndex.templates.randomCharm = j
                    end
                    nc = nc + 1
                else
                    fail = fail + 1
                end
            end
        end
    end
    if uiLang == "en" then
        box_scan_info = string.format("Weapons %d / Armor %d / Charms %d, free slots %d, name parse failures %d", nw, na, nc, #BoxIndex.free, fail)
    else
        box_scan_info = string.format("武器 %d / 防具 %d / 护石 %d，空位 %d，名称解析失败 %d", nw, na, nc, #BoxIndex.free, fail)
    end
    return true
end

-- Temporary cEquipWork manipulation used to resolve names for missing gear.
local SetIntArray
local function ResetTempWork(tmp)
    pcall(function()
        tmp.Category_Gender = 141
        tmp.FreeVal0 = 0; tmp.FreeVal1 = 0; tmp.FreeVal2 = 0
        tmp.FreeVal3 = 0; tmp.FreeVal4 = 0; tmp.FreeVal5 = 0
        tmp.GrindingNum = 0; tmp.BonusByCreating = 0; tmp.BonusByGrinding = 0
        SetIntArray(tmp.EquipmentAccessoryIdArray, { -1, -1, -1 }, 3)
        SetIntArray(tmp.BowgunCustomizeId, { -1, -1, -1, -1 }, 4)
    end)
end

local function SetTempArmorWork(tmp, catGender, series, part)
    tmp.Category_Gender = catGender
    tmp.FreeVal0 = series
    tmp.FreeVal1 = part
    tmp.FreeVal2 = 0; tmp.FreeVal3 = 0; tmp.FreeVal4 = 0; tmp.FreeVal5 = 0
    tmp.GrindingNum = 0; tmp.BonusByCreating = 0; tmp.BonusByGrinding = 0
    SetIntArray(tmp.EquipmentAccessoryIdArray, { -1, -1, -1 }, 3)
    SetIntArray(tmp.BowgunCustomizeId, { -1, -1, -1, -1 }, 4)
end

local function SetTempCharmWork(tmp, typeId, level)
    tmp.Category_Gender = 21
    tmp.FreeVal0 = typeId
    tmp.FreeVal1 = level
    tmp.FreeVal2 = 0; tmp.FreeVal3 = 0; tmp.FreeVal4 = 0; tmp.FreeVal5 = 0
    tmp.GrindingNum = 0; tmp.BonusByCreating = 0; tmp.BonusByGrinding = 0
    SetIntArray(tmp.EquipmentAccessoryIdArray, { -1, -1, -1 }, 3)
    SetIntArray(tmp.BowgunCustomizeId, { -1, -1, -1, -1 }, 4)
end

SetIntArray = function(obj, values, length)
    if not obj then return false end
    local ok = true
    for i = 0, length - 1 do
        local v = values[i + 1]
        if v == nil then v = -1 end
        local okSet = pcall(function() obj:set_Item(i, v) end)
        if not okSet then
            okSet = pcall(function() obj[i] = v end)
        end
        if not okSet then ok = false end
    end
    return ok
end

local function CopyIntArray(dst, src, length)
    if not src then return end
    for i = 0, length - 1 do
        local ok, v = pcall(function() return src:get_Item(i) end)
        if not ok or v == nil then ok, v = pcall(function() return src[i] end) end
        if ok and v ~= nil then
            local okS = pcall(function() dst:set_Item(i, v) end)
            if not okS then pcall(function() dst[i] = v end) end
        end
    end
end

local function GetIntArrayValue(obj, i)
    if not obj then return nil end
    local ok, v = pcall(function() return obj:get_Item(i) end)
    if not ok or v == nil then ok, v = pcall(function() return obj[i] end) end
    if ok then return v end
    return nil
end

local function GetEquippedBoxIndex(slot)
    local equip = BoxIndex.equip
    if not equip then return nil end
    local arr = nil
    local ok = pcall(function() arr = equip._EquipIndex.Index end)
    if not ok or not arr then return nil end
    local val = GetIntArrayValue(arr, slot)
    if type(val) == "number" and val >= 0 then return val end
    return nil
end

local function CharmRankToTypeId(rank)
    if rank == 5 then return 189 end
    if rank == 6 then return 190 end
    if rank == 7 then return 191 end
    if rank == 8 then return 192 end
    return nil
end

local function CharmCodesKey(a, b, c)
    return tostring(math.floor(tonumber(a) or 0)) .. "," ..
           tostring(math.floor(tonumber(b) or 0)) .. "," ..
           tostring(math.floor(tonumber(c) or 0))
end

local function CharmCodesMultisetKey(a, b, c)
    local t = { math.floor(tonumber(a) or 0), math.floor(tonumber(b) or 0), math.floor(tonumber(c) or 0) }
    table.sort(t, function(x, y) return x > y end)
    return tostring(t[1]) .. "," .. tostring(t[2]) .. "," .. tostring(t[3])
end

local function ContainsNumber(list, v)
    for _, x in ipairs(list or {}) do
        if x == v then return true end
    end
    return false
end

-- 按游戏 _RandomAmuletPtTable 的“有序技能槽位”排列 3 个技能编码。
-- 游戏随机护石表里 (SkillPt_01, SkillPt_02, SkillPt_03) 有固定顺序：
-- 例如 R8/孔位1111 接受 2,1,10，所以 攻击Lv2/弱特Lv1/强化持续Lv1 必须写成
-- 2001/1024/1063/1111。若按数值倒序写成 2001/1063/1024/1111，
-- 装备箱能看到技能，但应用配装时游戏会把这枚护石丢弃/不装备。
local function OrderAndValidateCharmCodes(typeId, codes, allowUnlisted)
    if not typeId or not codes then return nil, T("缺少护石类型或编码", "Missing charm type or code") end
    local okRun, ordered, why = pcall(function()
        local mgr = Core.GetVariousDataManager()
        local settings = mgr and mgr._Setting
        if not settings then return nil, T("VariousDataManager 尚未载入", "VariousDataManager is not loaded") end

        local skillPtByCode, skillRows = {}, 0
        Core.ForEach(settings._RandomAmuletLotSkillTable._Values, function(row)
            skillRows = skillRows + 1
            local okE, enumVal = pcall(Core.FixedToEnum, "app.HunterDef.Skill", row._SkillType)
            if okE and enumVal ~= nil then
                local lv = math.floor(tonumber(row._SkillLv) or 0)
                local sid = math.floor(tonumber(enumVal) or -1)
                if sid >= 0 then
                    local sv = lv * 1000 + sid
                    local pt = math.floor(tonumber(row._SkillPt) or 0)
                    skillPtByCode[sv] = skillPtByCode[sv] or {}
                    if not ContainsNumber(skillPtByCode[sv], pt) then
                        skillPtByCode[sv][#skillPtByCode[sv] + 1] = pt
                    end
                end
            end
        end)
        if skillRows == 0 then return nil, T("游戏随机护石技能表为空", "Game random-charm skill table is empty") end

        local slotPtByCode, slotRows = {}, 0
        Core.ForEach(settings._RandomAmuletAccSlot._Values, function(row)
            slotRows = slotRows + 1
            local ok1, t1 = pcall(Core.FixedToEnum, "app.EquipDef.ACCESSORY_TYPE", row._SlotType01)
            local ok2, l1 = pcall(Core.FixedToEnum, "app.EquipDef.SlotLevel", row._SlotLevel01)
            local ok3, l2 = pcall(Core.FixedToEnum, "app.EquipDef.SlotLevel", row._SlotLevel02)
            local ok4, l3 = pcall(Core.FixedToEnum, "app.EquipDef.SlotLevel", row._SlotLevel03)
            if ok1 and ok2 and ok3 and ok4 and l1 ~= nil and tonumber(l1) > 0 then
                local a = math.floor(tonumber(l1) or 0)
                local b = math.floor(tonumber(l2) or 0)
                local c = math.floor(tonumber(l3) or 0)
                local sv = a * 1000 + b * 100 + c * 10
                if tonumber(t1) == 0 then
                    if sv == 1000 then sv = sv + 3 else sv = sv + 1 end
                end
                slotPtByCode[sv] = math.floor(tonumber(row._SlotPt) or 0)
            end
        end)
        if slotRows == 0 then return nil, T("游戏护石孔位表为空", "Game random-charm slot table is empty") end
        local targetSlotPt = slotPtByCode[math.floor(tonumber(codes[4]) or -1)]
        if targetSlotPt == nil then
            return nil, T(string.format("游戏护石孔位表不包含孔位编码 %s", tostring(codes[4])),
                string.format("Game random-charm slot table does not contain slot code %s", tostring(codes[4])))
        end

        local rows, typeRows = {}, 0
        Core.ForEach(settings._RandomAmuletPtTable._Values, function(row)
            typeRows = typeRows + 1
            local amuletRaw = row._AmuletType
            if amuletRaw ~= nil and type(amuletRaw) ~= "number" then
                local okV, v = pcall(function() return amuletRaw._Value end)
                if okV and v ~= nil then amuletRaw = v end
            end
            local okA, amuletType = pcall(Core.FixedToEnum, "app.ArmorDef.AmuletType", amuletRaw)
            if okA and tonumber(amuletType) == tonumber(typeId) then
                rows[#rows + 1] = {
                    math.floor(tonumber(row._SkillPt_01) or 0),
                    math.floor(tonumber(row._SkillPt_02) or 0),
                    math.floor(tonumber(row._SkillPt_03) or 0),
                    math.floor(tonumber(row._SlotPt) or 0),
                }
            end
        end)
        if typeRows == 0 then return nil, T("游戏随机护石类型表为空", "Game random-charm type table is empty") end

        local input = {
            math.floor(tonumber(codes[1]) or 0),
            math.floor(tonumber(codes[2]) or 0),
            math.floor(tonumber(codes[3]) or 0),
        }
        local candPts = {}
        local hasUnlisted = false
        for i = 1, 3 do
            local v = input[i]
            if v == 0 then
                candPts[i] = { 0 }
            else
                local pts = skillPtByCode[v]
                if (not pts or #pts == 0) and allowUnlisted then
                    -- 自定义护石允许使用随机池之外的技能（只要 Skill 枚举存在）。
                    hasUnlisted = true
                    candPts[i] = {}
                elseif not pts or #pts == 0 then
                    return nil, T(string.format("游戏随机护石技能表不包含编码 %d", v),
                        string.format("Game random-charm skill table does not contain code %d", v))
                else
                    candPts[i] = pts
                end
            end
        end
        if hasUnlisted then
            return {
                input[1], input[2], input[3],
                math.floor(tonumber(codes[4]) or 0),
            }, T("自定义护石含非随机池技能，跳过技能顺序校验", "Custom charm contains skills outside the random pool; skill order check skipped")
        end

        local perms = {
            { 1, 2, 3 }, { 1, 3, 2 }, { 2, 1, 3 },
            { 2, 3, 1 }, { 3, 1, 2 }, { 3, 2, 1 },
        }
        local legalLabels = {}
        for _, row in ipairs(rows) do
            if row[4] == targetSlotPt then
                legalLabels[#legalLabels + 1] = string.format("[%d,%d,%d]", row[1], row[2], row[3])
                for _, perm in ipairs(perms) do
                    local okPerm = true
                    for pos = 1, 3 do
                        local ci = perm[pos]
                        local v = input[ci]
                        local need = row[pos]
                        if v == 0 then
                            if need ~= 0 then okPerm = false; break end
                        else
                            if need <= 0 or not ContainsNumber(candPts[ci], need) then okPerm = false; break end
                        end
                    end
                    if okPerm then
                        return {
                            input[perm[1]], input[perm[2]], input[perm[3]],
                            math.floor(tonumber(codes[4]) or 0),
                        }, string.format("技能槽位点数[%d,%d,%d] 孔位点 %d", row[1], row[2], row[3], targetSlotPt)
                    end
                end
            end
        end
        return nil, string.format("游戏护石表不接受 类型 %s / 技能 %s,%s,%s / 孔位 %s(点 %d)；合法顺序：%s",
            tostring(typeId), tostring(input[1]), tostring(input[2]), tostring(input[3]),
            tostring(codes[4]), targetSlotPt, #legalLabels > 0 and table.concat(legalLabels, " ") or "无")
    end)
    if not okRun then return nil, "护石表校验异常：" .. tostring(ordered) end
    return ordered, why
end

-- v4.0/v4.1：允许 JSON 直接写 slotLevels（例如 [2,1]），运行时从游戏的
-- _RandomAmuletAccSlot 表反查真实的“孔位编码”（如 1111 / 2101），而不是 _SlotPt。
local function ResolveCharmSlotCodeFromLevels(levels)
    if type(levels) ~= "table" then return nil end
    local a = math.floor(tonumber(levels[1]) or 0)
    local b = math.floor(tonumber(levels[2]) or 0)
    local c = math.floor(tonumber(levels[3]) or 0)
    local mgr = Core.GetVariousDataManager()
    local settings = mgr and mgr._Setting
    if not settings or not settings._RandomAmuletAccSlot then return nil end
    local targetCode = nil
    local ok = pcall(function()
        Core.ForEach(settings._RandomAmuletAccSlot._Values, function(row)
            local ok1, t1 = pcall(Core.FixedToEnum, "app.EquipDef.ACCESSORY_TYPE", row._SlotType01)
            local ok2, l1 = pcall(Core.FixedToEnum, "app.EquipDef.SlotLevel", row._SlotLevel01)
            local ok3, l2 = pcall(Core.FixedToEnum, "app.EquipDef.SlotLevel", row._SlotLevel02)
            local ok4, l3 = pcall(Core.FixedToEnum, "app.EquipDef.SlotLevel", row._SlotLevel03)
            if ok1 and ok2 and ok3 and ok4 then
                local x = math.floor(tonumber(l1) or 0)
                local y = math.floor(tonumber(l2) or 0)
                local z = math.floor(tonumber(l3) or 0)
                if x == a and y == b and z == c then
                    local sv = x * 1000 + y * 100 + z * 10
                    if tonumber(t1) == 0 then
                        if sv == 1000 then sv = sv + 3 else sv = sv + 1 end
                    end
                    -- 与 OrderAndValidateCharmCodes 的 slotPtByCode 键保持一致：选 ACCESSORY_TYPE=0 的那行优先。
                    local want = (tonumber(t1) == 0)
                    if want or targetCode == nil then targetCode = sv end
                end
            end
        end)
    end)
    if ok and targetCode then return targetCode end
    return nil
end

-- 前向声明：NormSkillName 会在技能枚举初始化时调用文本归一化，
-- 而完整的 NormArtianText 定义位于 Artian 工具区，必须先声明局部变量。
local NormArtianText

local skillEnumByName = nil
local function NormSkillName(s)
    if type(s) ~= "string" then return "" end
    s = NormArtianText(s)
    return s
end

local function EnsureSkillEnumMap()
    if skillEnumByName then return skillEnumByName end
    skillEnumByName = {}
    if Core.GetSkillName then
        for id = 1, 600 do
            local ok, nm = pcall(Core.GetSkillName, id)
            if ok and type(nm) == "string" and nm ~= "" then
                local k = NormSkillName(nm)
                if k ~= "" and skillEnumByName[k] == nil then skillEnumByName[k] = id end
                local k2 = string.gsub(k, "[【】%[%]()（）]", "")
                if k2 ~= "" and skillEnumByName[k2] == nil then skillEnumByName[k2] = id end
            end
        end
    end
    return skillEnumByName
end

local function ResolveSkillIdByName(name)
    local map = EnsureSkillEnumMap()
    local k = NormSkillName(name)
    local id = map[k]
    if id == nil then id = map[string.gsub(k, "[【】%[%]()（）]", "")] end
    return id
end

local function BuildCharmCodes(piece, typeId)
    local codes = {}
    local allowUnlisted = (piece.custom == true)
    -- Native skillRefs are authoritative: [{id=<native app.HunterDef.Skill enum>, level=N}, ...].
    -- This path has no localized-name dependency and works on any game language.
    if type(piece.skillRefs) == "table" and #piece.skillRefs > 0 then
        local n = 0
        for _, ref in ipairs(piece.skillRefs) do
            n = n + 1
            if n > 3 then return nil, "护石技能超过 3 个" end
            local sid = type(ref) == "table" and tonumber(ref.id or ref.nativeId) or nil
            local lv = type(ref) == "table" and tonumber(ref.level) or nil
            if not sid or not lv or lv <= 0 then
                return nil, "护石 skillRefs 编码无效"
            end
            codes[n] = math.floor(lv) * 1000 + math.floor(sid)
        end
        for i = n + 1, 3 do codes[i] = 0 end
    -- 旧版兼容：按本地化名称查 app.HunterDef.Skill 枚举（英文游戏内仅对英文名有效）。
    elseif type(piece.skillNames) == "table" then
        local n = 0
        for nm, lv in pairs(piece.skillNames) do
            n = n + 1
            if n > 3 then return nil, "护石技能超过 3 个" end
            lv = tonumber(lv)
            local sid = ResolveSkillIdByName(nm)
            if not sid or not lv or lv <= 0 then
                return nil, string.format("游戏技能表找不到护石技能「%s」", tostring(nm))
            end
            log.info(string.format("[WildsLoadouts] 护石技能解析：%s Lv%d -> 技能枚举 %d，编码 %d",
                tostring(nm), math.floor(lv), sid, math.floor(lv) * 1000 + sid))
            codes[n] = math.floor(lv) * 1000 + sid
        end
        for i = n + 1, 3 do codes[i] = 0 end
    -- 旧格式兼容：用配装规划器同一套 0 基技能编号。
    elseif type(piece.skills) == "table" then
        local n = 0
        for k, v in pairs(piece.skills) do
            n = n + 1
            if n > 3 then return nil, "护石技能超过 3 个" end
            local sid = tonumber(k)
            local lv = tonumber(v)
            if sid == nil or lv == nil or sid < 0 or lv <= 0 then return nil, "护石技能编码无效" end
            codes[n] = math.floor(lv) * 1000 + math.floor(sid) + 1
        end
        for i = n + 1, 3 do codes[i] = 0 end
    elseif type(piece.skillCodes) == "table" then
        for i = 1, 3 do
            local v = tonumber(piece.skillCodes[i])
            if v == nil then return nil, "护石 skillCodes 不完整" end
            codes[i] = math.floor(v)
        end
    else
        return nil, "护石缺少 skillNames/skills/skillCodes"
    end
    local sc = piece.slotCode
    if sc == nil then sc = piece.slotCodeNumber end
    if sc == nil and type(piece.slotLevels) == "table" then
        sc = ResolveCharmSlotCodeFromLevels(piece.slotLevels)
        if sc == nil then return nil, "slotLevels 在游戏护石孔位表里找不到对应编码" end
    end
    if type(sc) == "string" then sc = tonumber(sc) end
    if type(sc) ~= "number" then return nil, "护石缺少孔位编码" end
    codes[4] = math.floor(sc)
    -- 关键：按游戏护石表的槽位顺序重排技能，否则护石虽可见但无法装备。
    return OrderAndValidateCharmCodes(typeId, codes, allowUnlisted)
end

local function CharmWorkMatches(work, typeId, codes)
    if not work or not typeId or not codes then return false end
    local ok, f0 = pcall(function() return work.FreeVal0 end)
    if not ok or tonumber(f0) ~= typeId then return false end
    local ok1, f1 = pcall(function() return work.FreeVal1 end)
    if not ok1 or tonumber(f1) ~= 1 then return false end
    local bc = work.BowgunCustomizeId
    if not bc then return false end
    local g1 = GetIntArrayValue(bc, 0)
    local g2 = GetIntArrayValue(bc, 1)
    local g3 = GetIntArrayValue(bc, 2)
    local g4 = GetIntArrayValue(bc, 3)
    if type(g1) ~= "number" or type(g2) ~= "number" or type(g3) ~= "number" or type(g4) ~= "number" then return false end
    if tonumber(g4) ~= codes[4] then return false end
    return CharmCodesKey(g1, g2, g3) == CharmCodesKey(codes[1], codes[2], codes[3])
end

-- 技能相同但槽位顺序不同（例如旧版写成 2001/1063/1024，正确应为 2001/1024/1063）。
local function CharmMultisetMatches(work, typeId, codes)
    if not work or not typeId or not codes then return false end
    local ok, f0 = pcall(function() return work.FreeVal0 end)
    if not ok or tonumber(f0) ~= typeId then return false end
    local ok1, f1 = pcall(function() return work.FreeVal1 end)
    if not ok1 or tonumber(f1) ~= 1 then return false end
    local bc = work.BowgunCustomizeId
    if not bc then return false end
    local g1 = GetIntArrayValue(bc, 0)
    local g2 = GetIntArrayValue(bc, 1)
    local g3 = GetIntArrayValue(bc, 2)
    local g4 = GetIntArrayValue(bc, 3)
    if type(g1) ~= "number" or type(g2) ~= "number" or type(g3) ~= "number" or type(g4) ~= "number" then return false end
    if tonumber(g4) ~= codes[4] then return false end
    return CharmCodesMultisetKey(g1, g2, g3) == CharmCodesMultisetKey(codes[1], codes[2], codes[3])
end

local function FindRandomCharm(box, name, typeId, codes)
    if not box or not typeId or not codes then return nil end
    local eqIdx = GetEquippedBoxIndex(6)
    if eqIdx then
        local w = box:get_Item(eqIdx)
        if w and CharmWorkMatches(w, typeId, codes) then
            return eqIdx
        end
    end
    if type(name) == "string" and BoxIndex.charmList then
        local list = BoxIndex.charmList[Norm(name)]
        if list then
            for _, idx in ipairs(list) do
                local w = box:get_Item(idx)
                if w and CharmWorkMatches(w, typeId, codes) then return idx end
            end
        end
    end
    -- Native-ID path: random charms are uniquely identified by typeId + codes;
    -- scan the box regardless of the current UI language.
    local count = box:get_Count()
    for j = 0, count - 1 do
        local w = box:get_Item(j)
        if w and CharmWorkMatches(w, typeId, codes) then return j end
    end
    return nil
end

-- 上一版把 0 基技能编号直接写进存档，生成了技能枚举小 1 的异常随机护石
-- （例如 攻击2/弱特1/强化持续1 写成 2000/1062/1023）。若箱子里还留着该异常
-- 护石，优先原地修复，避免它继续留在装备箱里触发技能界面崩溃。
local function RepairLegacyRandomCharm(box, name, typeId, codes, dryRun)
    if not box or not typeId or not codes then return nil end
    local legacy = { 0, 0, 0, codes[4] }
    for i = 1, 3 do
        local v = tonumber(codes[i]) or 0
        if v <= 0 then return nil end
        legacy[i] = v - 1
    end
    local count = box:get_Count()
    for j = 0, count - 1 do
        local w = box:get_Item(j)
        if w and CharmWorkMatches(w, typeId, legacy) then
            if dryRun then return j end
            local ok = pcall(function()
                SetIntArray(w.BowgunCustomizeId, codes, 4)
            end)
            if ok then return j end
        end
    end
    return nil
end

-- 只读查找：技能相同但技能槽位顺序不同的既有护石（供预览与正式写入前判断）。
local function FindWrongOrderRandomCharm(box, name, typeId, codes)
    if not box or not typeId or not codes then return nil end
    local target = Norm(name)
    local count = box:get_Count()
    for j = 0, count - 1 do
        local cw = box:get_Item(j)
        if cw and RawCategoryGender(cw) == 21 and tonumber(cw.FreeVal0) == tonumber(typeId)
            and (tonumber(cw.FreeVal1) or -1) == 1
            and CharmMultisetMatches(cw, typeId, codes)
            and not CharmWorkMatches(cw, typeId, codes) then
            return j
        end
    end
    return nil
end

-- ===== v3.6：随机护石不再写入装备箱空位，而是复用并改写一枚闲置的同稀有度护石 =====
-- 游戏会拒绝装备"直接塞进空位"的新随机护石（箱中可见，但应用后消失）。
-- Talisman Editor / Charm Editor 都是在已有随机护石条目上原地改技能；这里采用同样做法，
-- 并先用游戏自己的 _RandomAmuletPtTable / _RandomAmuletLotSkillTable / _RandomAmuletAccSlot 校验。
local MANAGED_CHARMS = nil
local MANAGED_CHARM_FILE = "WildsLoadouts/_managed_charms.txt"

local function CharmStateKey(typeId, codes)
    return tostring(typeId) .. ":" .. CharmCodesKey(codes[1], codes[2], codes[3]) .. ":" .. tostring(codes[4])
end

local function LoadManagedCharms()
    if MANAGED_CHARMS then return MANAGED_CHARMS end
    MANAGED_CHARMS = {}
    local ok, f = pcall(io.open, MANAGED_CHARM_FILE, "r")
    if ok and f then
        for line in f:lines() do
            local idx, key = line:match("^(%d+)|(.+)$")
            if idx and key then MANAGED_CHARMS[tonumber(idx)] = key end
        end
        pcall(function() f:close() end)
    end
    return MANAGED_CHARMS
end

local function SaveManagedCharms()
    local ok, f = pcall(io.open, MANAGED_CHARM_FILE, "w")
    if not ok or not f then return end
    for idx, key in pairs(MANAGED_CHARMS or {}) do
        f:write(string.format("%d|%s\n", idx, key))
    end
    pcall(function() f:close() end)
end

local function ValidateRandomCharmAgainstGame(typeId, codes)
    local ordered, why = OrderAndValidateCharmCodes(typeId, codes, true)
    if not ordered then
        return false, why
    end
    if math.floor(tonumber(codes[1]) or 0) ~= ordered[1]
        or math.floor(tonumber(codes[2]) or 0) ~= ordered[2]
        or math.floor(tonumber(codes[3]) or 0) ~= ordered[3] then
        return false, string.format("技能槽位顺序不合法：应为 %s/%s/%s/%s（%s）",
            tostring(ordered[1]), tostring(ordered[2]), tostring(ordered[3]), tostring(ordered[4]), tostring(why))
    end
    return true, why
end

local function CollectCharmReferences(equip)
    local refs = {}
    local function add(idx)
        idx = tonumber(idx)
        if idx and idx >= 0 then refs[idx] = (refs[idx] or 0) + 1 end
    end
    pcall(function() add(equip._EquipIndex.Index:get_Item(6)) end)
    pcall(function()
        local sets = equip._EquipMySet
        for s = 0, sets:get_Count() - 1 do
            local st = sets:get_Item(s)
            if st and st._MysetParam and st._MysetParam.IsEmpty == 0 then
                add(st._MysetParam._EquipIndex.Index:get_Item(6))
            end
        end
    end)
    return refs
end

local function RetargetCharmReferences(equip, oldIdx, newIdx)
    local moved = 0
    pcall(function()
        local arr = equip._EquipIndex.Index
        if tonumber(arr:get_Item(6)) == oldIdx then SetIntAt(arr, 6, newIdx); moved = moved + 1 end
    end)
    pcall(function()
        local sets = equip._EquipMySet
        for s = 0, sets:get_Count() - 1 do
            local st = sets:get_Item(s)
            if st and st._MysetParam and st._MysetParam.IsEmpty == 0 then
                local arr = st._MysetParam._EquipIndex.Index
                if tonumber(arr:get_Item(6)) == oldIdx then SetIntAt(arr, 6, newIdx); moved = moved + 1 end
            end
        end
    end)
    return moved
end

local function PickCharmDonor(box, equip, typeId, codes)
    local refs = CollectCharmReferences(equip)
    local best, bestScore = nil, 1e9
    local count = box:get_Count()
    for j = 0, count - 1 do
        local w = box:get_Item(j)
        if w and RawCategoryGender(w) == 21 and tonumber(w.FreeVal0) == tonumber(typeId)
            and (tonumber(w.FreeVal1) or -1) == 1 and not CharmWorkMatches(w, typeId, codes) then
            local score = (refs[j] or 0) * 100
            local acc = w.EquipmentAccessoryIdArray
            local empty = true
            for k = 0, 2 do
                local v = GetIntArrayValue(acc, k)
                if v and tonumber(v) >= 0 then empty = false; break end
            end
            if empty then score = score - 1 end
            if score < bestScore then bestScore = score; best = j end
        end
    end
    return best, refs
end

-- 返回：箱格索引, 错误, 提示文本, 回滚备份
local function CreateOrReuseRandomCharm(data)
    local box, equip = BoxIndex.box, BoxIndex.equip
    if not box or not equip then return nil, T("装备箱尚未扫描", "Equipment box has not been scanned") end
    local typeId, codes = data.typeId, data.codes
    local valid, vmsg = ValidateRandomCharmAgainstGame(typeId, codes)
    -- 这里的表探针只做诊断：实测它会把箱中真实存在的同款 R8 护石（如 2001/1030/1059/1111）也判为不匹配，
    -- 说明读取到的游戏表字段格式与预期不同。不能因此阻止写入；真正能否装备由载体是否为游戏原生随机护石决定。
    if valid == false then
        log.info(string.format("[WildsLoadouts] 随机护石表探针未匹配（仅记录，不阻止写入）：%s", tostring(vmsg)))
    elseif valid == true then
        log.info(string.format("[WildsLoadouts] 随机护石表探针匹配：%s", tostring(vmsg)))
    else
        log.info(string.format("[WildsLoadouts] 随机护石表探针跳过：%s", tostring(vmsg)))
    end

    local key = CharmStateKey(typeId, codes)
    local managed = LoadManagedCharms()
    for idx, k in pairs(managed) do
        if k == key then
            local w = box:get_Item(idx)
            if w and RawCategoryGender(w) == 21 and CharmWorkMatches(w, typeId, codes) then
                local nm = GetCharmName(w) or data.name or ""
                log.info(string.format("[WildsLoadouts] 复用已托管的随机护石载体：箱格 %d", idx + 1))
                return idx, nil, T("已复用装备箱第 " .. tostring(idx + 1) .. " 格的" .. tostring(nm),
                    "Reused " .. tostring(nm) .. " in equipment box slot " .. tostring(idx + 1)), nil
            end
            managed[idx] = nil
        end
    end

    -- 先找箱中已有的同名护石：
    -- 1) 顺序已正确 -> 直接复用，不再消耗别的载体；
    -- 2) 技能相同但槽位顺序错误（旧版倒序写入）-> 原地改顺序，原地修复而不新增副本。
    local fixIdx = nil
    local totalBox = box:get_Count()
    for j = 0, totalBox - 1 do
        local cw = box:get_Item(j)
        if cw and RawCategoryGender(cw) == 21 and tonumber(cw.FreeVal0) == tonumber(typeId)
            and (tonumber(cw.FreeVal1) or -1) == 1 and CharmMultisetMatches(cw, typeId, codes) then
            local cname = GetCharmName(cw) or data.name or ""
            if CharmWorkMatches(cw, typeId, codes) then
                managed[j] = key
                SaveManagedCharms()
                log.info(string.format("[WildsLoadouts] 复用已有的正确随机护石：箱格 %d", j + 1))
                return j, nil, T("已复用装备箱第 " .. tostring(j + 1) .. " 格的" .. tostring(cname),
                    "Reused " .. tostring(cname) .. " in equipment box slot " .. tostring(j + 1)), nil
            end
            fixIdx = j
            break
        end
    end
    if fixIdx ~= nil then
        local fw = box:get_Item(fixIdx)
        local fbackup = { idx = fixIdx, bow = {}, acc = {} }
        for k = 0, 3 do fbackup.bow[k + 1] = GetIntArrayValue(fw.BowgunCustomizeId, k) end
        for k = 0, 2 do fbackup.acc[k + 1] = GetIntArrayValue(fw.EquipmentAccessoryIdArray, k) end
        local okFix = pcall(function()
            SetIntArray(fw.BowgunCustomizeId, codes, 4)
        end)
        if okFix then
            managed[fixIdx] = key
            SaveManagedCharms()
            log.info(string.format("[WildsLoadouts] 原地修正护石技能槽位顺序：箱格 %d -> %s/%s/%s/%s",
                fixIdx + 1, tostring(codes[1]), tostring(codes[2]), tostring(codes[3]), tostring(codes[4])))
            return fixIdx, nil, T(string.format("已原地修正装备箱第 %d 格护石的技能槽位顺序为 %s/%s/%s",
                fixIdx + 1, tostring(codes[1]), tostring(codes[2]), tostring(codes[3])),
                string.format("Fixed skill slot order of the charm in equipment box slot %d to %s/%s/%s",
                fixIdx + 1, tostring(codes[1]), tostring(codes[2]), tostring(codes[3]))), fbackup
        end
    end

    -- 注意：不能仅凭"当前装备栏索引等于这个护石"就信任它。
    -- 旧版生成的异常护石可能仍挂在 _EquipIndex 上但游戏实际不认，必须改写/迁移到受管载体。
    local donor, refs = PickCharmDonor(box, equip, typeId, codes)
    if donor == nil then
        return nil, T("装备箱中没有可改写的闲置同稀有度随机护石；请先保留至少一枚未使用的同类随机护石",
            "No idle random charm of the same rarity is available to rewrite; keep at least one unused random charm of the same type")
    end
    local w = box:get_Item(donor)
    if not w then return nil, T("找不到用于改写护石的箱格", "Could not find an equipment box slot to rewrite the charm into") end
    local backup = { idx = donor, bow = {}, acc = {} }
    for k = 0, 3 do backup.bow[k + 1] = GetIntArrayValue(w.BowgunCustomizeId, k) end
    for k = 0, 2 do backup.acc[k + 1] = GetIntArrayValue(w.EquipmentAccessoryIdArray, k) end
    local ok = pcall(function()
        SetIntArray(w.BowgunCustomizeId, codes, 4)
        SetIntArray(w.EquipmentAccessoryIdArray, { -1, -1, -1 }, 3)
    end)
    if not ok then return nil, T("改写已有随机护石失败", "Failed to rewrite the existing random charm") end

    if not CharmWorkMatches(w, typeId, codes) then
        SetIntArray(w.BowgunCustomizeId, backup.bow, 4)
        SetIntArray(w.EquipmentAccessoryIdArray, backup.acc, 3)
        return nil, T("改写后护石编码校验失败", "Charm code check failed after rewriting")
    end
    managed[donor] = key
    log.info(string.format("[WildsLoadouts] 复用并改写随机护石载体：箱格 %d 类型 %s 等级 %s 编码 %s/%s/%s/%s（原条目引用数 %d）",
        donor + 1, tostring(w.FreeVal0), tostring(w.FreeVal1),
        tostring(GetIntArrayValue(w.BowgunCustomizeId, 0)), tostring(GetIntArrayValue(w.BowgunCustomizeId, 1)),
        tostring(GetIntArrayValue(w.BowgunCustomizeId, 2)), tostring(GetIntArrayValue(w.BowgunCustomizeId, 3)),
        refs[donor] or 0))

    -- 之前直接生成在空位上的异常护石（例如第 453 格）复制护石编码相同但游戏不认。
    -- 把引用它的配装槽全部改指向新的合法载体，然后清空这个旧条目，避免玩家再误选。
    local cleaned, noteExtra = {}, {}
    local count = box:get_Count()
    for j = count - 1, 0, -1 do
        if j ~= donor then
            local ow = box:get_Item(j)
            if ow and RawCategoryGender(ow) == 21 and tonumber(ow.FreeVal0) == tonumber(typeId) and CharmWorkMatches(ow, typeId, codes) then
                local moved = RetargetCharmReferences(equip, j, donor)
                ResetTempWork(ow)
                managed[j] = nil
                table.insert(BoxIndex.free, j)
                table.sort(BoxIndex.free)
                cleaned[#cleaned + 1] = j + 1
                if moved > 0 then noteExtra[#noteExtra + 1] = T(string.format("已把 %d 处旧引用改指向新护石", moved),
                    string.format("redirected %d old reference(s) to the new charm", moved)) end
            end
        end
    end
    SaveManagedCharms()

    local note
    if uiLang == "en" then
        note = string.format("No new charm was created in a free slot; instead an idle %s in equipment box slot %d was reused and its skills/slots rewritten",
            tostring(data.name or nm), donor + 1)
        if (refs[donor] or 0) > 0 then
            note = note .. string.format(" (this entry was referenced by %d loadout(s)/equipment; they now point to this charm)", refs[donor])
        end
        if #cleaned > 0 then
            note = note .. "; cleaned old invalid random charm(s) in box slot(s) " .. table.concat(cleaned, ", ")
            if #noteExtra > 0 then note = note .. " (" .. table.concat(noteExtra, "; ") .. ")" end
        end
    else
        note = string.format("未向空位生成新护石，而是复用装备箱第 %d 格闲置的%s并改写技能/孔位", donor + 1, tostring(data.name or nm))
        if (refs[donor] or 0) > 0 then
            note = note .. string.format("（该条目原被 %d 个配装/装备引用，已一并改用此护石）", refs[donor])
        end
        if #cleaned > 0 then
            note = note .. "；已清理旧异常随机护石：箱格 " .. table.concat(cleaned, "、") .. "（" .. table.concat(noteExtra, "，") .. "）"
        end
    end
    return donor, nil, note, backup
end

local allowGenerate = true
local armorCatalog = nil
local charmCatalog = nil
local gen_info = "物品库尚未扫描"

local function GetFreeTempWork()
    local idx = BoxIndex.free[#BoxIndex.free]
    local box = BoxIndex.box
    if not idx or not box then return nil end
    return box:get_Item(idx), idx
end

GetHunterGender = function(save)
    local ok, g = pcall(function() return save._CharacterEdit_Hunter.GenderIdentity end)
    if ok and (g == 0 or g == 1) then return g end
    return 0
end

local function ProbeArmorName(tmp, catGender, series, part)
    if not tmp then return nil end
    local ok = pcall(SetTempArmorWork, tmp, catGender, series, part)
    if not ok then ResetTempWork(tmp); return nil end
    local nm = GetArmorName(tmp)
    ResetTempWork(tmp)
    return nm
end

local function LookupArmorForGenerate(name, series, part, hunterGender, allowNameMismatch)
    local target = Norm(name)
    if series and part ~= nil then
        local tmp = GetFreeTempWork()
        if tmp then
            local pref = hunterGender == 1 and 1 or 0
            local order = { pref, 1 - pref }
            local fallback = nil
            for _, cg in ipairs(order) do
                local nm = ProbeArmorName(tmp, cg, series, part)
                if nm and nm ~= "" and (allowNameMismatch or Norm(nm) == target) then
                    return { series = series, part = part, catGender = cg, name = nm }
                elseif nm and nm ~= "" and fallback == nil then
                    fallback = { series = series, part = part, catGender = cg, name = nm }
                end
            end
            -- 即使本地化名称有细微差异，只要有一侧能解析出护具数据就采用
            if fallback then return fallback end
        end
    end
    -- 旧版导出没有 series：扫描全部系列/部位建立名称表
    if armorCatalog == nil then
        armorCatalog = {}
        local tmp = GetFreeTempWork()
        if tmp then
            for cg = 0, 1 do
                for s = 1, 245 do
                    for p = 0, 4 do
                        local nm = ProbeArmorName(tmp, cg, s, p)
                        if nm and nm ~= "" then
                            local n = Norm(nm)
                            if armorCatalog[n] == nil then armorCatalog[n] = {} end
                            local dup = false
                            for _, e in ipairs(armorCatalog[n]) do
                                if e.series == s and e.part == p and e.catGender == cg then dup = true; break end
                            end
                            if not dup then
                                armorCatalog[n][#armorCatalog[n] + 1] = { series = s, part = p, catGender = cg, name = nm }
                            end
                        end
                    end
                end
            end
        end
    end
    local list = armorCatalog and armorCatalog[target]
    if list and #list > 0 then
        local pref = hunterGender == 1 and 1 or 0
        for _, e in ipairs(list) do if e.catGender == pref then return e end end
        return list[1]
    end
    return nil
end

local function LookupCharmForGenerateById(typeId, level)
    local tmp = GetFreeTempWork()
    if not tmp then return nil end
    local ok = pcall(SetTempCharmWork, tmp, typeId, level)
    local nm = ok and GetCharmName(tmp) or nil
    ResetTempWork(tmp)
    if not ok or not nm or nm == "" then return nil end
    return { typeId = typeId, level = level, name = nm }
end

local function LookupCharmForGenerate(name)
    local target = Norm(name)
    local tmp = GetFreeTempWork()
    if not tmp then return nil end
    if charmCatalog == nil then
        charmCatalog = {}
        for f0 = 0, 220 do
            for lv = 0, 5 do
                local ok = pcall(SetTempCharmWork, tmp, f0, lv)
                if ok then
                    local nm = GetCharmName(tmp)
                    if nm and nm ~= "" then
                        local n = Norm(nm)
                        if charmCatalog[n] == nil then
                            charmCatalog[n] = { typeId = f0, level = lv, name = nm }
                        end
                    end
                end
            end
        end
        ResetTempWork(tmp)
    end
    return charmCatalog[target]
end

-- ===== v4.0: Artian / Gogma weapon affix support =====
-- v4.1：统一词条/技能名的比较键。去掉空格（含全角空格/不换行空格）、
-- 全角符号、罗马数字和分隔符差异，避免「属性强化EX / 属性强化 EX / 属性强化ＥＸ」
-- 以及「锋利度/装填强化EX / 锋利度／装填强化EX」无法匹配。
function NormArtianText(s)
    if type(s) ~= "string" then return "" end
    s = string.gsub(s, "%s+", "")
    s = string.gsub(s, "\227\128\128", "") -- U+3000
    s = string.gsub(s, "\194\160", "")     -- NBSP
    s = string.gsub(s, "\239\188\143", "/") -- fullwidth solidus
    s = string.gsub(s, "\239\188\165", "E") -- fullwidth E
    s = string.gsub(s, "\239\188\184", "X") -- fullwidth X
    s = string.gsub(s, "\226\133\160", "I")
    s = string.gsub(s, "\226\133\161", "II")
    s = string.gsub(s, "\226\133\162", "III")
    s = string.gsub(s, "\226\133\163", "IV")
    s = string.gsub(s, "類型", "类型")
    s = string.gsub(s, "屬性", "属性")
    s = string.gsub(s, "攻擊", "攻击")
    s = string.gsub(s, "會心", "会心")
    s = string.gsub(s, "強化", "强化")
    s = string.gsub(s, "劍", "剑")
    s = string.gsub(s, "龍", "龙")
    s = string.gsub(s, "麻痺", "麻痹")
    s = string.gsub(s, "斬", "斩")
    s = string.gsub(s, "鋒", "锋")
    s = string.gsub(s, "裝填", "装填")
    s = string.gsub(s, "彈藥", "弹药")
    -- v4.7：不能把这些符号和中文一起放进字符类 []：Lua 按字节匹配，
    -- 中间的 UTF-8 字节（如 0x80/0xBB）会误删「激」「类」等汉字的尾字节。
    s = string.gsub(s, "·", "")
    s = string.gsub(s, "•", "")
    s = string.gsub(s, "・", "")
    s = string.gsub(s, "/", "")
    s = string.gsub(s, "%-", "")
    s = string.gsub(s, "_", "")
    -- "类型" is optional in both the game enum name and the screenshot label
    s = string.gsub(s, "类型", "")
    s = string.upper(s)
    return s
end

local function NormBonusName(s)
    if type(s) ~= "string" then return "" end
    s = string.gsub(s, "[+＋]%s*%d+%s*$", "")
    return NormArtianText(s)
end

local function LooseBonusKey(s)
    local v = NormArtianText(s)
    -- 一些版本本地化用「斩味」「装填」「会心」而非「锋利度」「弹药」「会心率」；再允许省略「强化」二字。
    v = string.gsub(v, "基础攻击力", "攻击力")
    v = string.gsub(v, "会心率", "会心")
    v = string.gsub(v, "锋利度", "斩味")
    v = string.gsub(v, "弹药", "装填")
    v = string.gsub(v, "强化", "")
    return v
end

local function DesiredArtianFocus(perf)
    if type(perf) ~= "string" then return nil end
    -- v4.7：实机日志显示 NormArtianText 处理后未能命中「属性激化」，focus 变成 nil，
    -- 导致显式 ID 表根本没进入。这里直接对原始性能字符串做纯文本匹配，绕过归一化。
    if string.find(perf, "属性激化", 1, true) then return "attribute" end
    if string.find(perf, "会心激化", 1, true) or string.find(perf, "会心", 1, true) then return "affinity" end
    if string.find(perf, "攻击激化", 1, true) or string.find(perf, "攻击", 1, true) then return "attack" end
    local t = NormArtianText(perf)
    if t:find("属性激化", 1, true) then return "attribute" end
    if t:find("会心激化", 1, true) then return "affinity" end
    if t:find("攻击激化", 1, true) then return "attack" end
    return nil
end

-- v4.6：实机日志显示同名巨戟武器的 weaponCatalog 候选数量不固定为 3，
-- 之前按“排序后取第 3 个”的分支没有命中，仍落到错误变体（铳枪 83 / 狩猎笛 85）。
-- 这里直接用全武器数据表核对出的内部枚举 ID（数据库 id - 1）：
-- attack=攻击激化(-10%会心, 高攻) / affinity=会心激化(+15%会心, 低攻) / attribute=属性激化(0%会心, 中攻)。
local GOGMA_VARIANT_IDS = {
    ["暗黑舞姬音响"] = { attack = 85, affinity = 86, attribute = 87 },
    ["代价的深渊齿轮"] = { attack = 84, affinity = 85, attribute = 86 },
    ["堕世之泪双重螺旋"] = { attack = 85, affinity = 86, attribute = 87 },
    ["禁戒牢狱汪克尔"] = { attack = 85, affinity = 86, attribute = 87 },
    ["荆冠受难英魂灭尽"] = { attack = 85, affinity = 86, attribute = 87 },
    ["破灭祷词之凿"] = { attack = 94, affinity = 95, attribute = 96 },
    ["天涯圣枪摩天楼"] = { attack = 84, affinity = 85, attribute = 86 },
    ["亡国的丘比特之足"] = { attack = 90, affinity = 91, attribute = 98 },
    ["忘却之碑英勇大剑"] = { attack = 86, affinity = 87, attribute = 88 },
    ["邪念征服锯刃"] = { attack = 79, affinity = 80, attribute = 81 },
    ["永别破镜之钥"] = { attack = 89, affinity = 90, attribute = 91 },
    ["预兆先知创世纪"] = { attack = 83, affinity = 84, attribute = 85 },
    ["斩罪武具次元刀"] = { attack = 90, affinity = 91, attribute = 98 },
    ["战栗统治抓取者"] = { attack = 79, affinity = 80, attribute = 81 },
}

local function LookupWeaponForGenerate(name, typeName, typeId, artian, quiet, nativeId)
    if not InitWeaponCatalog() then return nil end
    -- Native ID is authoritative and language-independent.  Name/focus
    -- heuristics below are only the legacy fallback for old v5.0.0 JSON.
    if type(typeId) == "number" and type(nativeId) == "number" and weaponCatalogById then
        local byId = weaponCatalogById[NativeIdKey(typeId, nativeId)]
        if byId then return byId end
    end
    local list = weaponCatalog[Norm(name or "")]
    if not list or #list == 0 then return nil end
    local candidates = {}
    local hasFilter = false
    if type(typeId) == "number" then
        hasFilter = true
        for _, e in ipairs(list) do
            if e.typeId == typeId then candidates[#candidates + 1] = e end
        end
    end
    if #candidates == 0 and typeName and typeName ~= "" then
        hasFilter = true
        local tn = Norm(typeName)
        for _, e in ipairs(list) do
            if Norm(e.typeName or "") == tn then candidates[#candidates + 1] = e end
        end
    end
    if #candidates == 0 and hasFilter then
        local found = {}
        for _, e in ipairs(list) do found[#found + 1] = string.format("%s(%s)", tostring(e.typeId), tostring(e.typeName or "?")) end
        log.error(string.format("[WildsLoadouts] 武器类型不匹配：%s 请求 typeId=%s typeName=%s，数据库同名条目是 %s",
            tostring(name), tostring(typeId), tostring(typeName), table.concat(found, ",")))
        return nil
    end
    if #candidates == 0 then candidates = list end
    local perf = (type(artian) == "table") and artian.performance or nil
    local focus = DesiredArtianFocus(perf)
    if type(artian) == "table" and not quiet then
        local ids = {}
        for i, e in ipairs(candidates) do ids[i] = tostring(e.weaponId) end
        log.info(string.format("[WildsLoadouts] 武器变体诊断：%s 候选%d个[%s] focus=%s perf=%s gogma=%s",
            tostring(name), #candidates, table.concat(ids, ","), tostring(focus), tostring(perf), tostring(artian.gogma)))
    end
    if focus then
        -- 首选：直接查名称对应的内部枚举 ID 表；即使游戏 catalog 有重复/漏项也能写对 FreeVal1。
        local variant = GOGMA_VARIANT_IDS[Norm(name)] or GOGMA_VARIANT_IDS[name]
        local targetId = variant and variant[focus] or nil
        if targetId then
            for _, e in ipairs(candidates) do
                if tonumber(e.weaponId) == targetId then
                    if not quiet then log.info(string.format("[WildsLoadouts] 机械变体选择：%s focus=%s -> 武器ID %s（表匹配）",
                        tostring(name), tostring(focus), tostring(targetId))) end
                    return e
                end
            end
            local base = candidates[1] or list[1]
            if base then
                local synth = {}
                for k, v in pairs(base) do synth[k] = v end
                synth.weaponId = targetId
                if not quiet then log.info(string.format("[WildsLoadouts] 机械变体选择：%s focus=%s -> 武器ID %s（表匹配，候选表无此ID，用基底字段合成）",
                    tostring(name), tostring(focus), tostring(targetId))) end
                return synth
            end
        end
        -- 次选：恰好 3 个候选时按内部 ID 升序映射。
        local ordered = {}
        for _, e in ipairs(candidates) do ordered[#ordered + 1] = e end
        table.sort(ordered, function(a, b)
            return (tonumber(a.weaponId) or 0) < (tonumber(b.weaponId) or 0)
        end)
        if #ordered == 3 then
            local picked = nil
            if focus == "attack" then picked = ordered[1]
            elseif focus == "affinity" then picked = ordered[2]
            elseif focus == "attribute" then picked = ordered[3] end
            if picked then
                if not quiet then log.info(string.format("[WildsLoadouts] 机械变体选择：%s focus=%s -> 武器ID %s（候选 ID %s/%s/%s）",
                    tostring(name), tostring(focus), tostring(picked.weaponId),
                    tostring(ordered[1].weaponId), tostring(ordered[2].weaponId), tostring(ordered[3].weaponId))) end
                return picked
            end
        end
        for _, e in ipairs(candidates) do
            local c = tonumber(e.critical)
            if c ~= nil then
                if focus == "attribute" and c == 0 then return e end
                if focus == "affinity" and c > 0 then return e end
                if focus == "attack" and c < 0 then return e end
            end
        end
    end
    return candidates[1]
end

local artianTablesReady = nil
local artianInitError = nil
local artianPerfGogma = {}
local artianBonusByName = {}
local artianBonusByLoose = {}
local artianSkillPair = {}
local artianSkillPairById = {}

local function EnsureArtianTables()
    if artianTablesReady ~= nil then return artianTablesReady end
    artianTablesReady = false
    local ok, err = pcall(function()
        local mgr = Core.GetVariousDataManager()
        local settings = mgr and mgr._Setting
        local ed = settings and settings._EquipDatas
        local setting = ed and ed._ArtianDataSetting
        if not setting then error("ArtianDataSetting 未载入") end
        local BonusNameFn = Core.TypeMethod("app.ArtianUtil", "Name(app.ArtianDef.BONUS_ID)")
        local loadedNames = {}
        for id = 0, 64 do
            local okn, guid = pcall(function() return BonusNameFn:call(nil, id) end)
            if okn and guid then
                local nm = Localized(guid)
                if nm and nm ~= "" then
                    local exact = NormBonusName(nm)
                    if exact ~= "" and artianBonusByName[exact] == nil then
                        artianBonusByName[exact] = id
                        local loose = LooseBonusKey(nm)
                        if loose ~= "" and artianBonusByLoose[loose] == nil then
                            artianBonusByLoose[loose] = id
                        end
                        loadedNames[#loadedNames + 1] = string.format("%d=%s", id, nm)
                    end
                end
            end
        end
        table.sort(loadedNames, function(a, b)
            local ia, ib = tonumber(a:match("^(%d+)=")) or 0, tonumber(b:match("^(%d+)=")) or 0
            return ia < ib
        end)
        log.info("[WildsLoadouts] 机械加成原名：" .. table.concat(loadedNames, " | "))
        Core.ForEach(setting._PerformanceData._Values, function(d)
            local idx = tonumber(d._Index)
            if idx and idx >= 19 and idx <= 37 then
                local okp, pt = pcall(function() return d:get_PerformanceType() end)
                if not okp then pt = d._PerformanceType end
                local okb, bid = pcall(function() return d:get_BonusId() end)
                if not okb then bid = d._BonusId end
                local nm = Localized(d._Name)
                if nm and nm ~= "" then
                    -- 记录纯元素名和带 · 激化类型的完整名，兼容截图里的写法
                    artianPerfGogma[NormArtianText(nm)] = pt
                    if bid and tonumber(bid) > 0 then
                        local okn, g = pcall(function() return BonusNameFn:call(nil, bid) end)
                        if okn and g then
                            local bn = Localized(g)
                            if bn and bn ~= "" then
                                artianPerfGogma[NormArtianText(nm .. " · " .. bn)] = pt
                            end
                        end
                    end
                end
            end
        end)
        Core.ForEach(setting._ArtianSkillGroup._Values, function(d)
            local oks, s = pcall(function() return d:get_SeriesSkillId() end)
            local okg, g = pcall(function() return d:get_GroupSkillId() end)
            local oka, a = pcall(function() return d:get_ArtianSkillType() end)
            if oks and okg and oka and s ~= nil and g ~= nil and a ~= nil then
                local aNum = tonumber(a) or 0
                local pairKey = NativeIdKey(s, g) -- series skill id | group skill id
                if pairKey then artianSkillPairById[pairKey] = aNum end
                local sn = Core.GetSkillName and Core.GetSkillName(s) or nil
                local gn = Core.GetSkillName and Core.GetSkillName(g) or nil
                if sn and gn then
                    artianSkillPair[NormArtianText(sn) .. "|" .. NormArtianText(gn)] = aNum
                    -- 也记录反向，防止不同版本字段命名差异
                    artianSkillPair[NormArtianText(gn) .. "|" .. NormArtianText(sn)] = aNum
                end
            end
        end)
        if next(artianPerfGogma) == nil then error("机械武器性能类型表为空") end
        if next(artianBonusByName) == nil then error("机械武器加成表为空") end
    end)
    if not ok then
        artianInitError = tostring(err)
        log.error("[WildsLoadouts] 机械词条表初始化失败：" .. artianInitError)
    else
        artianTablesReady = true
        log.info("[WildsLoadouts] 机械词条表已载入：性能 " .. tostring((function() local n=0 for _ in pairs(artianPerfGogma) do n=n+1 end return n end)()) ..
            "，加成 " .. tostring((function() local n=0 for _ in pairs(artianBonusByName) do n=n+1 end return n end)()) ..
            "，技能组合 " .. tostring((function() local n=0 for _ in pairs(artianSkillPair) do n=n+1 end return n end)()) )
    end
    return artianTablesReady
end

local function FixedBonusId(id)
    if id == nil then id = 0 end
    local ok, v = pcall(Core.EnumToFixed, "app.ArtianDef.BONUS_ID", id)
    if ok and type(v) == "number" then return v end
    return id
end

local function BuildArtianFields(spec)
    if type(spec) ~= "table" then return nil, T("缺少机械词条", "Missing Artian rolls") end
    if not EnsureArtianTables() then return nil, T("机械词条表未就绪：", "Artian roll tables are not ready: ") .. tostring(artianInitError) end
    local pt = type(spec.performanceType) == "number" and math.floor(spec.performanceType) or nil
    if pt == nil then
        local perf = NormArtianText(spec.performance)
        pt = artianPerfGogma[perf]
        if pt == nil then
            -- 允许只写元素名，按开头部分匹配
            for k, v in pairs(artianPerfGogma) do
                if perf ~= "" and (k:find(perf, 1, true) or perf:find(k, 1, true)) then pt = v; break end
            end
        end
    end
    if pt == nil then
        return nil, T(string.format("找不到机械性能类型「%s」", tostring(spec.performance)), string.format("Artian performance type \"%s\" was not found", tostring(spec.performance)))
    end
    local okp, fixedPerf = pcall(Core.EnumToFixed, "app.ArtianDef.PERFORMANCE_TYPE", pt)
    if not okp or fixedPerf == nil then return nil, "性能类型枚举转换失败" end

    local aSkill = 0
    if type(spec.artianSkillType) == "number" and spec.artianSkillType > 0 then
        aSkill = math.floor(spec.artianSkillType)
    elseif type(spec.groupSkillId) == "number" and type(spec.seriesSkillId) == "number" then
        -- JSON groupSkillId = groupBonus (game SeriesSkillId), seriesSkillId = setBonus (game GroupSkillId).
        local key = NativeIdKey(spec.groupSkillId, spec.seriesSkillId)
        aSkill = key and artianSkillPairById[key] or 0
    end
    if aSkill == 0 and spec.groupSkill and spec.seriesSkill then
        local k1 = NormArtianText(spec.seriesSkill) .. "|" .. NormArtianText(spec.groupSkill)
        local k2 = NormArtianText(spec.groupSkill) .. "|" .. NormArtianText(spec.seriesSkill)
        aSkill = artianSkillPair[k1] or artianSkillPair[k2] or 0
        if aSkill == 0 then
            return nil, T(string.format("找不到发动技能组合「%s / %s」", tostring(spec.groupSkill), tostring(spec.seriesSkill)),
            string.format("Artian group/series skill pair \"%s / %s\" was not found", tostring(spec.groupSkill), tostring(spec.seriesSkill)))
        end
    end
    -- v4.9：兼容旧 Skill 模板里游戏实际不存在的最高等级名称（游戏只有属性强化Ⅰ/Ⅱ/EX、锋利度／装填强化Ⅰ/EX）。
    local ARTIAN_BONUS_COMPAT = {
        ["属性强化Ⅲ"] = "属性强化Ⅱ",
        ["属性强化3"] = "属性强化Ⅱ",
        ["属性强化III"] = "属性强化Ⅱ",
        ["锋利度/装填强化Ⅲ"] = "锋利度／装填强化EX",
        ["锋利度/装填强化Ⅱ"] = "锋利度／装填强化Ⅰ",
        ["锋利度/装填强化2"] = "锋利度／装填强化Ⅰ",
        ["锋利度/装填强化3"] = "锋利度／装填强化EX",
        ["锋利度/装填强化III"] = "锋利度／装填强化EX",
    }
    local function bonusId(nm)
        local id = artianBonusByName[NormBonusName(nm)] or artianBonusByName[NormArtianText(nm)]
        if id == nil then id = artianBonusByLoose[LooseBonusKey(nm)] end
        if id == nil then
            local compat = ARTIAN_BONUS_COMPAT[Norm(nm)]
            if compat then
                id = artianBonusByName[NormBonusName(compat)] or artianBonusByName[NormArtianText(compat)]
                if id ~= nil then
                    log.info(string.format("[WildsLoadouts] 兼容旧配装词条：%s -> %s（游戏内不存在原词条）", tostring(nm), tostring(compat)))
                end
            end
        end
        if id == nil then return nil end
        return id
    end
    local prod = type(spec.production) == "table" and spec.production or {}
    local prodIds = type(spec.productionIds) == "table" and spec.productionIds or nil
    local function prodAt(i)
        if prodIds and type(prodIds[i]) == "number" then return math.floor(prodIds[i]) end
        local nm = prod[i]
        if nm == nil then return 0 end
        local id = bonusId(nm)
        if id == nil then return nil, T(string.format("找不到生产加成「%s」", tostring(nm)), string.format("Production bonus \"%s\" was not found", tostring(nm))) end
        return id
    end
    local c1, e1 = prodAt(1); if c1 == nil then return nil, e1 end
    local c2, e2 = prodAt(2); if c2 == nil then return nil, e2 end
    local c3, e3 = prodAt(3); if c3 == nil then return nil, e3 end
    local a1, a2, a3 = aSkill % 10, math.floor(aSkill / 10) % 10, math.floor(aSkill / 100) % 10
    local r = FixedBonusId(c3) + a3 * 10
    r = r * 1000 + FixedBonusId(c2) + a2 * 10
    r = r * 1000 + FixedBonusId(c1) + a1 * 10

    local rein = type(spec.reinforcement) == "table" and spec.reinforcement or {}
    local reinIds = type(spec.reinforcementIds) == "table" and spec.reinforcementIds or nil
    local ids = {}
    for k = 1, 5 do
        if reinIds and type(reinIds[k]) == "number" then
            ids[k] = math.floor(reinIds[k])
        else
            local nm = rein[k]
            if nm == nil or nm == "" then
                ids[k] = 0
            else
                local id = bonusId(nm)
                if id == nil then return nil, T(string.format("找不到复原加成「%s」", tostring(nm)), string.format("Restoration bonus \"%s\" was not found", tostring(nm))) end
                ids[k] = id
            end
        end
    end
    local g, num = 0, 0
    for k = 5, 1, -1 do g = g * 1000 + FixedBonusId(ids[k]) end
    for k = 1, 5 do
        if FixedBonusId(ids[k]) > 0 then num = k end
    end
    return {
        fixedPerf = fixedPerf,
        freeVal5 = (spec.gogma == false) and 0 or 1,
        skillId = aSkill,
        bonusCreating = r,
        bonusGrinding = g,
        grindingNum = num,
    }
end

local function ApplyArtianSpec(work, spec, name, typeId, nativeId)
    if type(spec) ~= "table" or not work then return true end
    local fields, ferr = BuildArtianFields(spec)
    if not fields then return false, ferr end
    local info = LookupWeaponForGenerate(name, nil, typeId, spec, false, nativeId)
    if not info then
        return false, T(string.format("找不到「%s」对应类型 %s 的机械武器数据库记录", tostring(name), tostring(typeId)),
            string.format("No Artian weapon database entry for \"%s\" with type %s", tostring(name), tostring(typeId)))
    end
    if tonumber(info.typeId) ~= tonumber(typeId) then
        return false, string.format("武器类型不一致：方案类型 %s，数据库记录类型 %s", tostring(typeId), tostring(info.typeId))
    end
    work.FreeVal0 = tonumber(typeId)
    work.FreeVal1 = tonumber(info.weaponId)
    work.FreeVal2 = fields.fixedPerf
    work.FreeVal5 = fields.freeVal5
    work.BonusByCreating = fields.bonusCreating
    work.BonusByGrinding = fields.bonusGrinding
    work.GrindingNum = fields.grindingNum
    return true
end

-- 仅当箱中武器已经完全符合方案词条/变体/巨戟状态时，才复用该箱格；
-- 否则生成独立的复制品，避免把旧配装共用的同名武器原地改掉。
local function ArtianSpecMatches(work, spec, name, typeId, nativeId)
    if not work or type(spec) ~= "table" then return false end
    local fields = BuildArtianFields(spec)
    if not fields then return false end
    local info = LookupWeaponForGenerate(name, nil, typeId, spec, true, nativeId)
    if not info then return false end
    return tonumber(work.FreeVal0) == tonumber(typeId)
        and tonumber(work.FreeVal1) == tonumber(info.weaponId)
        and tonumber(work.FreeVal2) == tonumber(fields.fixedPerf)
        and tonumber(work.FreeVal5) == tonumber(fields.freeVal5)
        and tonumber(work.BonusByCreating) == tonumber(fields.bonusCreating)
        and tonumber(work.BonusByGrinding) == tonumber(fields.bonusGrinding)
        and tonumber(work.GrindingNum) == tonumber(fields.grindingNum)
end

-- 防具满级档位（由存档中同稀有度满级防具反查 + TU4 限界突破上限）：
-- R5/R6 在 HR100+ 限界突破后孔位才会扩展（R5 前 3 槽、R6 前 2 槽各 +1，封顶 3/缺槽补 Lv1）；
-- 必须同时写满突破后的 FreeVal2 与 FreeVal5=1，否则游戏按未突破孔位拒绝高等级珠子。
local ARMOR_MAX_UPGRADE = {
    [5] = { f2 = 43800, f5 = 1 },
    [6] = { f2 = 82200, f5 = 1 },
    [7] = { f2 = 121000, f5 = 1 },
    [8] = { f2 = 115000, f5 = 1 },
}

local function GetArmorMaxUpgrade(rarity)
    local r = tonumber(rarity)
    if not r then return nil end
    return ARMOR_MAX_UPGRADE[r]
end

local function ApplyArmorMaxUpgrade(work, rarity)
    local up = GetArmorMaxUpgrade(rarity)
    if not up or not work then return false end
    local ok = pcall(function()
        work.FreeVal2 = up.f2
        work.FreeVal3 = 0
        work.FreeVal4 = 0
        work.FreeVal5 = up.f5
    end)
    return ok
end

local COPY_SCALAR_FIELDS = {
    "FreeVal2", "FreeVal3", "FreeVal4", "FreeVal5", "GrindingNum", "BonusByCreating", "BonusByGrinding",
}
local PART_BIT_FIELD = { [0] = "_HelmBit", [1] = "_BodyBit", [2] = "_ArmBit", [3] = "_WaistBit", [4] = "_LegBit" }

local function SetBitfield(bitObj, bitIndex)
    if not bitObj or type(bitIndex) ~= "number" or bitIndex < 0 then return false end
    local vals = bitObj._Value
    if not vals then return false end
    local word = math.floor(bitIndex / 32)
    local off = bitIndex % 32
    local ok, cur = pcall(function() return vals:get_Item(word) end)
    if not ok then ok, cur = pcall(function() return vals[word] end) end
    if not ok or cur == nil then return false end
    local pow = 2 ^ off
    local rem = cur % (pow * 2)
    local newVal = cur
    if rem < pow then newVal = cur + pow end
    if newVal == cur then return true end
    local okSet = pcall(function() vals:set_Item(word, newVal) end)
    if not okSet then okSet = pcall(function() vals[word] = newVal end) end
    return okSet
end

local function MarkGeneratedOwned(kind, data)
    local equip = BoxIndex.equip
    if not equip then return end
    if kind == "weapon" then
        local wp = equip._WeaponFlagParam
        if wp then
            SetBitfield(wp["_" .. data.key .. "CheckedBit"], data.weaponId)
            SetBitfield(wp["_" .. data.key .. "CreateBit"], data.weaponId)
        end
    elseif kind == "armor" then
        local param = data.catGender == 1 and equip._ArmorFemaleFlagParam or equip._ArmorMaleFlagParam
        local bf = PART_BIT_FIELD[data.part]
        if param and bf then
            pcall(function()
                SetBitfield(param._ArmorCheckedParam[bf], data.series)
                SetBitfield(param._ArmorCreatedParam[bf], data.series)
            end)
        end
    end
end

local function FindArmorUpgradeTemplate(box, series)
    if not box or not series then return nil end
    local count = box:get_Count()
    local best, bestScore = nil, -1
    for j = 0, count - 1 do
        local w = box:get_Item(j)
        if w then
            local raw = RawCategoryGender(w)
            local cat = WorkCategory(w)
            if (raw == 0 or raw == 1 or cat == 0) and tonumber(w.FreeVal0) == series then
                local f2 = tonumber(w.FreeVal2) or 0
                local f5 = tonumber(w.FreeVal5) or 0
                local score = f2 + f5
                if score > bestScore then
                    bestScore = score
                    best = {
                        FreeVal2 = f2,
                        FreeVal3 = tonumber(w.FreeVal3) or 0,
                        FreeVal4 = tonumber(w.FreeVal4) or 0,
                        FreeVal5 = f5,
                    }
                end
            end
        end
    end
    if best and best.FreeVal2 and best.FreeVal2 > 0 then return best end
    return nil
end

local function CreateBoxEntry(kind, data)
    local box = BoxIndex.box
    local tpl = BoxIndex.templates
    if not box or not tpl then return nil, T("装备箱尚未扫描", "Equipment box has not been scanned") end
    local idx = table.remove(BoxIndex.free, 1)
    if idx == nil then return nil, T("装备箱已满，没有空位生成新装备", "Equipment box is full; no free slot to generate new equipment") end
    local dst = box:get_Item(idx)
    local isArtianWeapon = (kind == "weapon" and type(data.artian) == "table")
    local tplIdx = nil
    if kind == "weapon" then
        if isArtianWeapon then
            -- 机械/巨戟：只有箱里存在同为机械且转化状态相同的同类成品时才复制模板；
            -- 否则直接按原生生成布局在空槽造基底，再由 ApplyArtianSpec 写全部词条。
            local wantGogma = data.artian.gogma ~= false
            local wantF5 = wantGogma and 1 or 0
            local count = box:get_Count()
            for j = 0, count - 1 do
                local w = box:get_Item(j)
                if w and WorkCategory(w) == 1 and tonumber(w.FreeVal0) == data.typeId then
                    local bc = tonumber(w.BonusByCreating) or 0
                    local f5 = tonumber(w.FreeVal5) or 0
                    if bc > 0 and f5 == wantF5 then tplIdx = j; break end
                end
            end
        else
            -- 普通武器也必须使用同类型模板；禁止回退到任意类型（否则可能拿大剑模板造双刀）
            tplIdx = tpl.weaponByType[data.typeId]
        end
    elseif kind == "armor" then
        tplIdx = tpl.armorByGender[data.catGender] or next(tpl.armorByGender)
    elseif kind == "charm" then
        tplIdx = tpl.charm
    elseif kind == "randomCharm" then
        tplIdx = tpl.randomCharm or tpl.charm
    end
    local src = tplIdx and box:get_Item(tplIdx) or nil
    local function rollback()
        ResetTempWork(dst)
        table.insert(BoxIndex.free, 1, idx)
    end
    if not src and not isArtianWeapon then rollback(); return nil, T("没有可用于复制字段的同类模板装备", "No same-type template equipment is available to copy fields from") end
    local ok, err = pcall(function()
        -- copy template defaults (arrays + scalar fields)
        SetIntArray(dst.EquipmentAccessoryIdArray, { -1, -1, -1 }, 3)
        SetIntArray(dst.BowgunCustomizeId, { -1, -1, -1, -1 }, 4)
        if src then
            for _, f in ipairs(COPY_SCALAR_FIELDS) do pcall(function() dst[f] = src[f] end) end
        end
        if kind == "weapon" then
            dst.Category_Gender = 13
            dst.FreeVal0 = data.typeId
            dst.FreeVal1 = data.weaponId
            if isArtianWeapon then
                -- 没有可复制的同类机械武器模板时，直接按原生生成结果的字段布局写入一个机械基底：
                -- 样本来自真实制造：app.ArtianUtil.createArtianWeapon() -> cEquipParam.addEquipBoxArtianWeapon()
                -- 返回的新槽位 cEquipWork：Category_Gender=13, FreeVal3=0, FreeVal4=0,
                -- FreeVal2/FreeVal5/BonusByCreating/BonusByGrinding/GrindingNum 由 ApplyArtianSpec 填。
                dst.FreeVal2 = 0; dst.FreeVal3 = 0; dst.FreeVal4 = 0; dst.FreeVal5 = 0
                dst.GrindingNum = 0; dst.BonusByCreating = 0; dst.BonusByGrinding = 0
                SetIntArray(dst.EquipmentAccessoryIdArray, { -1, -1, -1 }, 3)
                SetIntArray(dst.BowgunCustomizeId, { -1, -1, -1, -1 }, 4)
                local aok, aerr = ApplyArtianSpec(dst, data.artian, data.name, data.typeId, data.weaponId)
                if not aok then error("机械武器词条写入失败：" .. tostring(aerr)) end
                log.info(string.format("[WildsLoadouts] 生成机械基底武器：箱格 %d（%s模板）类型 %s 武器ID %s 性能f2=%s 巨戟f5=%s 生产bc=%s 复原bg=%s 复原数gn=%s 名称 %s",
                    idx + 1, src and "复制同类" or "空槽直接生成", tostring(dst.FreeVal0), tostring(dst.FreeVal1),
                    tostring(dst.FreeVal2), tostring(dst.FreeVal5), tostring(dst.BonusByCreating),
                    tostring(dst.BonusByGrinding), tostring(dst.GrindingNum), tostring(GetWeaponName(dst))))
            else
                -- 非机械普通武器：清掉强化字段，但保留同类型的固定默认值
                dst.FreeVal2 = 0; dst.FreeVal4 = 0; dst.FreeVal5 = 0
                dst.GrindingNum = 0; dst.BonusByCreating = 0; dst.BonusByGrinding = 0
                if tpl.weaponByType[data.typeId] then pcall(function() dst.FreeVal3 = src.FreeVal3 end) else dst.FreeVal3 = 0 end
                SetIntArray(dst.EquipmentAccessoryIdArray, { -1, -1, -1 }, 3)
                SetIntArray(dst.BowgunCustomizeId, { -1, -1, -1, -1 }, 4)
            end
        elseif kind == "armor" then
            dst.Category_Gender = data.catGender
            dst.FreeVal0 = data.series
            dst.FreeVal1 = data.part
            -- 防具的强化/突破数据在 FreeVal2/FreeVal5 中；新生成的同系列防具要沿用
            -- 玩家已有同系列防具的强化档位，否则未强化(0)会与截图配装的防御力不一致。
            if data.maxUpgrade and GetArmorMaxUpgrade(data.rarity) then
                local up = GetArmorMaxUpgrade(data.rarity)
                dst.FreeVal2 = up.f2; dst.FreeVal3 = 0; dst.FreeVal4 = 0; dst.FreeVal5 = up.f5
            else
                local up = FindArmorUpgradeTemplate(box, data.series)
                if up then
                    dst.FreeVal2 = up.FreeVal2; dst.FreeVal3 = up.FreeVal3; dst.FreeVal4 = up.FreeVal4; dst.FreeVal5 = up.FreeVal5
                else
                    dst.FreeVal2 = 0; dst.FreeVal3 = 0; dst.FreeVal4 = 0; dst.FreeVal5 = 0
                end
            end
            dst.GrindingNum = 0; dst.BonusByCreating = 0; dst.BonusByGrinding = 0
            SetIntArray(dst.EquipmentAccessoryIdArray, { -1, -1, -1 }, 3)
            SetIntArray(dst.BowgunCustomizeId, { -1, -1, -1, -1 }, 4)
        elseif kind == "charm" or kind == "randomCharm" then
            dst.Category_Gender = 21
            dst.FreeVal0 = data.typeId
            dst.FreeVal1 = data.level or (kind == "randomCharm" and 1 or 0)
            dst.FreeVal2 = 0; dst.FreeVal3 = 0; dst.FreeVal4 = 0; dst.FreeVal5 = 0
            dst.GrindingNum = 0; dst.BonusByCreating = 0; dst.BonusByGrinding = 0
            SetIntArray(dst.EquipmentAccessoryIdArray, { -1, -1, -1 }, 3)
            if kind == "randomCharm" then
                SetIntArray(dst.BowgunCustomizeId, data.codes or { -1, -1, -1, -1 }, 4)
            else
                SetIntArray(dst.BowgunCustomizeId, { -1, -1, -1, -1 }, 4)
            end
        end
    end)
    if not ok then rollback(); return nil, tostring(err) end
    -- verify the game can resolve the generated entry
    local nm = nil
    if kind == "weapon" then nm = GetWeaponName(dst)
    elseif kind == "armor" then nm = GetArmorName(dst)
    elseif kind == "charm" or kind == "randomCharm" then nm = GetCharmName(dst) end
    -- Localized display names can legitimately differ from the bundled zh-CN
    -- name (e.g. an English client).  Verify the generated entry resolves to a
    -- non-empty localized name; native IDs/codes above are the identity check.
    if not nm or nm == "" then
        rollback()
        return nil, T("生成后游戏无法解析装备名称（原生 ID 或编码无效）", "Game could not resolve the generated equipment name (invalid native ID or code)")
    end
    if kind == "randomCharm" then
        local bc = dst.BowgunCustomizeId
        log.info(string.format("[WildsLoadouts] 生成随机护石：箱格 %d 类型 %s 等级 %s 编码 %s/%s/%s/%s 名称 %s",
            idx + 1, tostring(dst.FreeVal0), tostring(dst.FreeVal1),
            tostring(GetIntArrayValue(bc, 0)), tostring(GetIntArrayValue(bc, 1)),
            tostring(GetIntArrayValue(bc, 2)), tostring(GetIntArrayValue(bc, 3)), tostring(nm)))
    elseif kind == "armor" then
        log.info(string.format("[WildsLoadouts] 生成防具：箱格 %d 系列 %s 部位 %s 强化值 %s 突破 %s 名称 %s",
            idx + 1, tostring(dst.FreeVal0), tostring(dst.FreeVal1), tostring(dst.FreeVal2), tostring(dst.FreeVal5), tostring(nm)))
    end
    MarkGeneratedOwned(kind, data)
    return idx
end

local function EnsureDecoAccessories(pieces)
    local equip = BoxIndex.equip
    if not equip then return false, T("无法读取装备数据", "Cannot read equipment data") end
    local need = {}
    for _, piece in ipairs(pieces) do
        if piece and piece.decos then
            for k = 1, 3 do
                local id = piece.decos[k]
                if type(id) == "number" and id >= 0 then need[id] = (need[id] or 0) + 1 end
            end
        end
    end
    if next(need) == nil then return true, nil, {} end
    local ab = equip._AccessoryBox
    if not ab or not ab.get_Count then return false, T("无法读取装饰品箱", "Cannot read decoration box"), {} end
    local count = ab:get_Count()
    local existing = {}
    local free = {}
    for i = 0, count - 1 do
        local e = ab:get_Item(i)
        if e then
            if e.ID ~= nil and e.ID >= 0 and (e.Num or 0) > 0 then
                existing[e.ID] = i
            else
                free[#free + 1] = i
            end
        end
    end
    local changes = {}
    local function rollbackChanges()
        for _, c in ipairs(changes) do
            local e = ab:get_Item(c.idx)
            if e then pcall(function() e.ID = c.oldID; e.Num = c.oldNum end) end
        end
    end
    for id, cnt in pairs(need) do
        local idx = existing[id]
        if idx then
            local e = ab:get_Item(idx)
            local oldNum = e.Num or 0
            if oldNum < cnt then
                changes[#changes + 1] = { idx = idx, oldID = e.ID, oldNum = oldNum }
                pcall(function() e.Num = cnt end)
            end
        elseif #free > 0 then
            local fi = table.remove(free, 1)
            local e = ab:get_Item(fi)
            local oldID, oldNum = e.ID, e.Num
            local ok = pcall(function() e.ID = id; e.Num = cnt end)
            if not ok then
                rollbackChanges()
                return false, T(string.format("写入装饰品 %d 失败", id), string.format("Failed to add decoration %d", id)), {}
            end
            changes[#changes + 1] = { idx = fi, oldID = oldID, oldNum = oldNum }
            existing[id] = fi
            SetBitfield(equip._AccessoryCheckedFlag, id)
        else
            rollbackChanges()
            return false, T("装饰品箱没有空位，无法补齐方案所需珠子", "Decoration box has no free slot to add the decorations required by this loadout"), {}
        end
    end
    return true, nil, changes, rollbackChanges
end

local function ResolveDecoId(id, errors, where)
    local rid = tonumber(id)
    if rid == nil then
        errors[#errors + 1] = T(string.format("%s：装饰品 nativeId 无效「%s」", where, tostring(id)),
            string.format("%s: invalid decoration nativeId \"%s\"", SlotL(tostring(where)), tostring(id)))
        return -1
    end
    rid = math.floor(rid)
    if decoNameById[rid] == nil then
        errors[#errors + 1] = T(string.format("%s：装饰品原生 ID %d 不在 ACCESSORY_ID 表中", where, rid),
            string.format("%s: decoration native ID %d was not found in ACCESSORY_ID", SlotL(tostring(where)), rid))
        return -1
    end
    return rid
end

local function ResolveDeco(gemName, errors, where)
    if gemName == nil or gemName == false or gemName == "" then return -1 end
    local key = Norm(gemName)
    local id = decoByName[key]
    if id == nil then
        -- try removing trailing whitespace / full width differences
        for k, v in pairs(decoByName) do
            if Norm(k) == key then id = v; break end
        end
    end
    if id == nil then
        errors[#errors + 1] = T(string.format("%s：装备箱/珠子表找不到装饰品「%s」", where, tostring(gemName)),
            string.format("%s: decoration \"%s\" was not found in the decoration table", SlotL(tostring(where)), tostring(gemName)))
        return -1
    end
    return id
end

-- v5.0.0 预览用：只读检查装饰品箱，计算需要新增/补足哪些珠子以及占用多少空位。
local function BuildDecoPlan(pieces)
    local plan = { ok = true, items = {}, missingTotal = 0, newSlots = 0, free = 0 }
    local equip = BoxIndex.equip
    if not equip then plan.ok = false; plan.err = T("无法读取装备数据", "Cannot read equipment data"); return plan end
    local need = {}
    for _, piece in ipairs(pieces) do
        if piece and piece.decos then
            for k = 1, 3 do
                local id = piece.decos[k]
                if type(id) == "number" and id >= 0 then need[id] = (need[id] or 0) + 1 end
            end
        end
    end
    if next(need) == nil then return plan end
    local ab = equip._AccessoryBox
    if not ab or not ab.get_Count then plan.ok = false; plan.err = T("无法读取装饰品箱", "Cannot read decoration box"); return plan end
    local count = ab:get_Count()
    local existing = {}
    local freeCount = 0
    for i = 0, count - 1 do
        local e = ab:get_Item(i)
        if e then
            if e.ID ~= nil and e.ID >= 0 and (e.Num or 0) > 0 then
                local ex = existing[e.ID]
                if ex == nil then existing[e.ID] = { idx = i, num = tonumber(e.Num) or 0 }
                else ex.num = ex.num + (tonumber(e.Num) or 0) end
            else
                freeCount = freeCount + 1
            end
        end
    end
    plan.free = freeCount
    local absent = 0
    for id, cnt in pairs(need) do
        local ex = existing[id]
        local have = ex and ex.num or 0
        if have < cnt then
            local delta = cnt - have
            plan.missingTotal = plan.missingTotal + delta
            local nm = decoNameById[id] or tostring(id)
            if ex then
                plan.items[#plan.items + 1] = { name = nm, need = cnt, have = have, delta = delta, kind = "stack" }
            else
                absent = absent + 1
                plan.items[#plan.items + 1] = { name = nm, need = cnt, have = 0, delta = delta, kind = "new" }
            end
        end
    end
    plan.newSlots = absent
    if absent > freeCount then
        plan.ok = false
        plan.err = T(string.format("装饰品箱空位不足：需要新增 %d 种珠子，但只有 %d 个空位", absent, freeCount),
            string.format("Not enough free slots in the decoration box: %d new decoration types needed, but only %d free slots", absent, freeCount))
    end
    table.sort(plan.items, function(a, b) return a.name < b.name end)
    return plan
end

-- v4.9: 方案未指定 subWeapon 时，自动补默认副武器狩猎笛（与 Skill test.13 一致）。
-- 物理/攻击/会心激化：护锁刃笛·加拉哈德；属性激化：断崖金属风琴；主武器撞车自动换备选笛。
local DEFAULT_SUBWEAPON_HORNS = {
    physical = {
        name = "护锁刃笛·加拉哈德", nativeId = 45, weaponTypeId = 5, rarity = 8, slots = { 3, 3, 1 },
        decos = { "攻击珠Ⅲ【3】", "超心珠Ⅲ【3】", "攻击珠【1】" }, decoIds = { 2, 8, 0 },
    },
    elemental = {
        name = "断崖金属风琴", nativeId = 39, weaponTypeId = 5, rarity = 8, slots = { 3, 2, 1 },
        decos = { "鼓笛·攻击珠【3】", "攻击珠Ⅱ【2】", "攻击珠【1】" }, decoIds = { 233, 1, 0 },
    },
    physical_alt = {
        name = "锁刃笛·加拉哈德", nativeId = 74, weaponTypeId = 5, rarity = 8, slots = { 3, 2, 1 },
        decos = { "攻击珠Ⅲ【3】", "攻击珠Ⅱ【2】", "攻击珠【1】" }, decoIds = { 2, 1, 0 },
    },
    elemental_alt = {
        name = "雷笛雷电角", nativeId = 83, weaponTypeId = 5, rarity = 8, slots = { 3, 2, 1 },
        decos = { "鼓笛·击晕珠【3】", "攻击珠Ⅱ【2】", "攻击珠【1】" }, decoIds = { 236, 1, 0 },
    },
}

local function DetectSubWeaponBranchText(value)
    if type(value) ~= "string" then return nil end
    local t = string.lower(value)
    if string.find(t, "elemental", 1, true) or string.find(t, "attribute", 1, true)
        or string.find(t, "属性激化", 1, true) or string.find(t, "属性流", 1, true)
        or string.find(t, "属性弹", 1, true) or string.find(t, "属性瓶", 1, true)
        or string.find(t, "属性双刀", 1, true) or string.find(t, "属性配装", 1, true) then
        return "elemental"
    end
    if string.find(t, "physical", 1, true) or string.find(t, "raw", 1, true)
        or string.find(t, "攻击激化", 1, true) or string.find(t, "会心激化", 1, true)
        or string.find(t, "物理", 1, true) or string.find(t, "通常弹", 1, true)
        or string.find(t, "贯通弹", 1, true) or string.find(t, "散弹", 1, true) then
        return "physical"
    end
    return nil
end

local function ResolveSubWeaponBranch(plan)
    local weapon = type(plan.weapon) == "table" and plan.weapon or {}
    local meta = type(plan.meta) == "table" and plan.meta or {}
    local artian = type(weapon.artian) == "table" and weapon.artian or {}
    local spec = type(weapon.artianSpec) == "table" and weapon.artianSpec or {}
    local candidates = {
        plan.subWeaponBranch, meta.subWeaponBranch, meta.searchBranch,
        plan.searchBranch, plan.branch, spec.branch, artian.branch,
        artian.performance, spec.performance,
        plan.playstyle, plan.ammoType, meta.playstyle, meta.ammoType,
    }
    for _, v in ipairs(candidates) do
        local b = DetectSubWeaponBranchText(v)
        if b then return b end
    end
    local focus = string.lower(tostring(spec.focus or artian.focus or ""))
    if focus == "attribute" or focus == "elemental" then return "elemental" end
    if focus == "attack" or focus == "affinity" or focus == "physical" then return "physical" end
    return "physical"
end

local function DisablesDefaultSubWeapon(plan)
    if type(plan) ~= "table" then return true end
    if plan.subWeapon == false then return true end
    local policy = plan.subWeaponPolicy
    if policy == nil and type(plan.meta) == "table" then policy = plan.meta.subWeaponPolicy end
    if policy == nil then return false end
    local p = string.lower(tostring(policy))
    return p == "none" or p == "off" or p == "disabled" or p == "false" or p == "0"
end

-- v4.9.1: candidate cascade guarantees the default sub horn never has the same name as main.
local DEFAULT_SUBWEAPON_CANDIDATES = {
    physical = { "physical", "physical_alt", "elemental_alt", "elemental" },
    elemental = { "elemental", "elemental_alt", "physical_alt", "physical" },
}

local function BuildDefaultSubWeaponPiece(plan, force)
    if type(plan) ~= "table" then return nil end
    if not force and DisablesDefaultSubWeapon(plan) then return nil end
    local branch = ResolveSubWeaponBranch(plan)
    local main = type(plan.weapon) == "table" and plan.weapon or {}
    local mainName = Norm(main.name or "")
    local mainNative = tonumber(main.nativeId)
    local keys = DEFAULT_SUBWEAPON_CANDIDATES[branch] or DEFAULT_SUBWEAPON_CANDIDATES.physical
    local tpl = nil
    for _, key in ipairs(keys) do
        local cand = DEFAULT_SUBWEAPON_HORNS[key]
        local sameNative = cand and mainNative ~= nil and tonumber(cand.nativeId) == mainNative
            and tonumber(main.weaponTypeId or -1) == tonumber(cand.weaponTypeId)
        if cand and not sameNative and Norm(cand.name) ~= mainName then tpl = cand; break end
    end
    if not tpl then tpl = DEFAULT_SUBWEAPON_HORNS[branch] end
    local decos, decoIds = {}, {}
    for i = 1, 3 do
        decos[i] = tpl.decos[i]
        decoIds[i] = tpl.decoIds and tpl.decoIds[i] or nil
    end
    return {
        name = tpl.name,
        nativeId = tpl.nativeId,
        weaponTypeId = tpl.weaponTypeId,
        rarity = tpl.rarity,
        slots = tpl.slots,
        decos = decos,
        decoIds = decoIds,
        source = "default_subweapon_template",
        branch = branch,
    }
end

-- v4.9.1: Artian base model with a DIFFERENT element is a distinct weapon
-- (e.g. main 龙属性 永别破镜之钥 + sub 火属性 永别破镜之钥 is allowed).
local ELEMENT_TOKENS = { fire = "火炎", water = "流水", thunder = "雷光", ice = "冰结", dragon = "破龙" }
local ELEMENT_ORDER = { "fire", "water", "thunder", "ice", "dragon" }

local function WeaponElementKey(piece)
    if type(piece) ~= "table" then return nil end
    local art = type(piece.artian) == "table" and piece.artian or nil
    if art and type(art.elementKey) == "string" and art.elementKey ~= "" then
        return string.lower(art.elementKey)
    end
    -- Native PERFORMANCE_TYPE fallback: 21..38 alternate element/status with
    -- no-bonus and bonus rows (20 = no element, Gogma group).
    if art and type(art.performanceType) == "number" then
        local pt = math.floor(art.performanceType)
        if pt == 20 then return nil end
        local mapByOffset = { "fire", "water", "thunder", "ice", "dragon", "poison", "paralysis", "sleep", "blast" }
        if pt >= 21 and pt <= 38 then
            return mapByOffset[math.floor((pt - 21) / 2) + 1]
        elseif pt >= 1 and pt <= 18 then
            return mapByOffset[math.floor((pt - 1) / 2) + 1]
        end
    end
    local text = ""
    if art and art.performance ~= nil then
        text = tostring(art.performance)
    elseif piece.performance ~= nil then
        text = tostring(piece.performance)
    end
    if text == "" then return nil end
    if string.find(text, "火", 1, true) then return "fire" end
    if string.find(text, "水", 1, true) then return "water" end
    if string.find(text, "雷", 1, true) then return "thunder" end
    if string.find(text, "冰", 1, true) then return "ice" end
    if string.find(text, "龙", 1, true) then return "dragon" end
    return nil
end

local function SameWeaponIdentity(a, b)
    if type(a) ~= "table" or type(b) ~= "table" then return false end
    local an, bn = Norm(a.name or ""), Norm(b.name or "")
    local same = false
    if a.weaponTypeId ~= nil and b.weaponTypeId ~= nil and tonumber(a.weaponTypeId) == tonumber(b.weaponTypeId) then
        if a.nativeId ~= nil and b.nativeId ~= nil and tonumber(a.nativeId) == tonumber(b.nativeId) then
            same = true
        elseif a.id ~= nil and b.id ~= nil and tonumber(a.id) == tonumber(b.id) then
            same = true
        end
    end
    if not same and an ~= "" and an == bn then same = true end
    if not same then return false end
    if type(a.artian) == "table" and type(b.artian) == "table" then
        local ae, be = WeaponElementKey(a), WeaponElementKey(b)
        if ae and be and ae ~= be then return false end
    end
    return true
end

-- v4.9.1: when a sub-weapon is the same Artian base with another element but its decos were
-- copied from the main weapon, swap element jewels (including combo jewels) to the sub element.
local function FixSubWeaponElementDecos(piece)
    if type(piece) ~= "table" or type(piece.artian) ~= "table" then return piece end
    local target = WeaponElementKey(piece)
    if not target or not ELEMENT_TOKENS[target] then return piece end
    local targetTok = ELEMENT_TOKENS[target]
    local srcDecos = type(piece.decos) == "table" and piece.decos or {}
    local srcIds = type(piece.decoIds) == "table" and piece.decoIds or nil
    local slots = type(piece.slots) == "table" and piece.slots or {}
    local newDecos, newIds = {}, {}
    local changed = false
    for i = 1, 3 do
        local bead = srcDecos[i]
        local bid = srcIds and tonumber(srcIds[i]) or nil
        newDecos[i] = bead
        newIds[i] = bid
        local swappedId = nil
        if bid ~= nil and ELEMENT_DECO_SWAP_BY_ID[target] then
            swappedId = ELEMENT_DECO_SWAP_BY_ID[target][math.floor(bid)]
        end
        if swappedId ~= nil and swappedId ~= bid then
            newIds[i] = swappedId
            newDecos[i] = decoNameById[swappedId] or bead
            changed = true
        elseif type(bead) == "string" then
            -- Legacy v5.0.0 JSON fallback (names only).
            local info = DECO_RULES[Norm(bead)]
            local slotLevel = nil
            if slots[i] ~= nil then
                if type(slots[i]) == "table" then slotLevel = tonumber(slots[i][1])
                else slotLevel = tonumber(slots[i]) end
            end
            if info and info.kind == "weapon" and (slotLevel == nil or tonumber(info.level) <= slotLevel) then
                if not string.find(bead, targetTok, 1, true) then
                    for _, key in ipairs(ELEMENT_ORDER) do
                        local tok = ELEMENT_TOKENS[key]
                        if key ~= target and string.find(bead, tok, 1, true) then
                            local cand = string.gsub(bead, tok, targetTok, 1)
                            local ci = DECO_RULES[Norm(cand)]
                            if ci and ci.kind == "weapon" and tonumber(ci.level) == tonumber(info.level) then
                                newDecos[i] = cand
                                changed = true
                            end
                            break
                        end
                    end
                end
            end
        end
    end
    if not changed then return piece end
    local copy = {}
    for k, v in pairs(piece) do copy[k] = v end
    copy.decos = newDecos
    if srcIds then copy.decoIds = newIds end
    return copy
end
local function ResolvePlan(plan, previewMode)
    local errors, warnings = {}, {}
    local resolved = { pieces = {} }
    if type(plan) ~= "table" or plan.format ~= "wilds-mod-loadout-1" then
        return nil, { T("不是 wilds-mod-loadout-1 格式的方案文件", "Not a wilds-mod-loadout-1 loadout JSON file") }
    end
    if not InitDecoMap() then
        warnings[#warnings + 1] = T("装饰品名称表初始化失败：", "Failed to initialize decoration table: ") .. tostring(deco_init_error)
    end
    local effectiveSub = type(plan.subWeapon) == "table" and plan.subWeapon or nil
    local autoSub = false
    -- v4.9.1: never write the main weapon into slot 7. Duplicate explicit sub is replaced by
    -- a different default horn (cascade skips every horn whose name matches the main weapon).
    if effectiveSub ~= nil and SameWeaponIdentity(plan.weapon, effectiveSub) then
        local oldSubName = tostring(effectiveSub.name)
        local replacement = BuildDefaultSubWeaponPiece(plan, true)
        if replacement then
            effectiveSub = replacement
            autoSub = true
            warnings[#warnings + 1] = T(
                string.format("副武器「%s」与主武器相同，已自动改用默认笛子「%s」并写入合法武器珠：%s / %s / %s（不会复制主武器）",
                    oldSubName, tostring(effectiveSub.name),
                    tostring(effectiveSub.decos[1]), tostring(effectiveSub.decos[2]), tostring(effectiveSub.decos[3])),
                string.format("Sub-weapon \"%s\" duplicates the main weapon; switched to default horn \"%s\" with valid weapon decorations: %s / %s / %s (the main weapon will not be copied)",
                    oldSubName, tostring(effectiveSub.name),
                    tostring(effectiveSub.decos[1]), tostring(effectiveSub.decos[2]), tostring(effectiveSub.decos[3])))
        else
            warnings[#warnings + 1] = T(string.format("副武器「%s」与主武器相同，但无法生成替代笛子，已跳过副武器写入（不会复制主武器）", oldSubName),
                string.format("Sub-weapon \"%s\" duplicates the main weapon, and no replacement horn could be generated; sub-weapon write skipped (the main weapon will not be copied)", oldSubName))
            effectiveSub = nil
        end
    elseif effectiveSub == nil and not DisablesDefaultSubWeapon(plan) then
        effectiveSub = BuildDefaultSubWeaponPiece(plan)
        if effectiveSub then
            autoSub = true
            warnings[#warnings + 1] = T(
                string.format("方案未提供副武器，已自动补默认笛子「%s」（%s分支）并写入合法武器珠：%s / %s / %s",
                    tostring(effectiveSub.name), tostring(effectiveSub.branch),
                    tostring(effectiveSub.decos[1]), tostring(effectiveSub.decos[2]), tostring(effectiveSub.decos[3])),
                string.format("No sub-weapon provided; added default horn \"%s\" (%s branch) with valid weapon decorations: %s / %s / %s",
                    tostring(effectiveSub.name), tostring(effectiveSub.branch),
                    tostring(effectiveSub.decos[1]), tostring(effectiveSub.decos[2]), tostring(effectiveSub.decos[3])))
        end
    end
    if autoSub and not allowGenerate and not previewMode then
        local byNative = effectiveSub.nativeId ~= nil and BoxIndex.weaponsById
            and BoxIndex.weaponsById[NativeIdKey(effectiveSub.weaponTypeId, effectiveSub.nativeId)] or nil
        local hasHorn = byNative or (BoxIndex.weapons and BoxIndex.weapons[Norm(effectiveSub.name)])
        if not hasHorn or #hasHorn == 0 then
            warnings[#warnings + 1] = T(
                string.format("默认副武器「%s」不在装备箱且自动生成已关闭，跳过默认副武器", tostring(effectiveSub.name)),
                string.format("Default sub-weapon \"%s\" is not in the equipment box and auto-generation is off; default sub-weapon skipped", tostring(effectiveSub.name)))
            effectiveSub = nil
        end
    end
    if effectiveSub ~= nil then
        local beforeSub = effectiveSub
        effectiveSub = FixSubWeaponElementDecos(effectiveSub)
        if effectiveSub ~= beforeSub then
            warnings[#warnings + 1] = T(
                string.format("副武器「%s」为不同属性机械武器，已将属性武器珠自动替换为对应属性珠：%s / %s / %s",
                    tostring(effectiveSub.name), tostring(effectiveSub.decos[1]),
                    tostring(effectiveSub.decos[2]), tostring(effectiveSub.decos[3])),
                string.format("Sub-weapon \"%s\" is an Artian weapon of a different element; elemental weapon decorations replaced with matching ones: %s / %s / %s",
                    tostring(effectiveSub.name), tostring(effectiveSub.decos[1]),
                    tostring(effectiveSub.decos[2]), tostring(effectiveSub.decos[3])))
        end
    end
    local function resolvePiece(piece, slotName, partHint)
        local hasNativeIdentity = type(piece) == "table" and (
            tonumber(piece.nativeId) ~= nil or tonumber(piece.nativeSeriesId) ~= nil
            or tonumber(piece.nativeTypeId) ~= nil or tonumber(piece.charmTypeId) ~= nil
        )
        if type(piece) ~= "table" or (type(piece.name) ~= "string" and not hasNativeIdentity) then
            errors[#errors + 1] = T(slotName .. "：方案缺少装备", SlotL(slotName) .. ": missing equipment in loadout")
            return nil
        end
        local displayName = type(piece.name) == "string" and piece.name
            or ("#" .. tostring(piece.nativeId or piece.nativeSeriesId or piece.nativeTypeId or "?"))
        local name = type(piece.name) == "string" and Norm(piece.name) or ""
        local entry = { name = displayName, decos = {}, decoNames = {}, raw = piece }
        local nativeWeaponId = tonumber(piece.nativeId)
        local hunterGender = BoxIndex.hunterGender or 0
        if piece.slotIndex == 0 or piece.slotIndex == 7 or slotName == "武器" or slotName == "副武器" then
            local isSub = (piece.slotIndex == 7 or slotName == "副武器")
            local wantType = type(piece.weaponTypeId) == "number" and math.floor(piece.weaponTypeId) or nil
            local list = name ~= "" and BoxIndex.weapons[name] or nil
            local idList = (wantType ~= nil and nativeWeaponId ~= nil)
                and BoxIndex.weaponsById[NativeIdKey(wantType, nativeWeaponId)] or nil
            local wantArtian = type(piece.artian) == "table"
            local pick = nil
            local function weaponMatchesCandidate(bw, cand, ctype)
                if not bw or not cand then return false end
                if wantArtian then
                    return ArtianSpecMatches(bw, piece.artian, piece.name or "", ctype, nativeWeaponId)
                end
                return true
            end
            -- 先匹配当前正在装备的武器。机械武器必须“词条也一致”才复用，否则会新建独立副本。
            local eqIdx = GetEquippedBoxIndex(isSub and 7 or 0)
            if eqIdx then
                local w = BoxIndex.box and BoxIndex.box:get_Item(eqIdx) or nil
                if w and WorkCategory(w) == 1 then
                    local wType = tonumber(w.FreeVal0)
                    local typeOk = (wantType == nil) or (wType == wantType)
                    local idOk = true
                    if nativeWeaponId ~= nil then
                        idOk = typeOk and tonumber(w.FreeVal1) == nativeWeaponId
                    end
                    local nameOk = true
                    if nativeWeaponId == nil then
                        nameOk = name ~= "" and Norm(GetWeaponName(w) or "") == name
                    end
                    local specOk = (not wantArtian) or ArtianSpecMatches(w, piece.artian, piece.name or "", wType, nativeWeaponId)
                    if typeOk and idOk and nameOk and specOk then
                        pick = { idx = eqIdx, typeId = wType, weaponId = tonumber(w.FreeVal1), typeName = GetWeaponTypeName(wType) }
                    end
                end
            end
            -- Native-ID path: only reuse a box item with the exact type + native ID;
            -- never substitute another same-named variant.
            if pick == nil and nativeWeaponId ~= nil and wantType ~= nil then
                if idList and #idList > 0 then
                    for _, cand in ipairs(idList) do
                        local w = BoxIndex.box and BoxIndex.box:get_Item(cand.idx) or nil
                        if weaponMatchesCandidate(w, cand, cand.typeId) then pick = cand; break end
                    end
                end
            -- Legacy v5.0.0 fallback: match by localized name from the JSON.
            elseif pick == nil and list and #list > 0 then
                if wantArtian then
                    for _, cand in ipairs(list) do
                        if wantType == nil or tonumber(cand.typeId) == wantType then
                            local w = BoxIndex.box and BoxIndex.box:get_Item(cand.idx) or nil
                            if w and ArtianSpecMatches(w, piece.artian, piece.name or "", cand.typeId) then
                                pick = cand; break
                            end
                        end
                    end
                elseif wantType ~= nil then
                    for _, cand in ipairs(list) do
                        if tonumber(cand.typeId) == wantType then pick = cand; break end
                    end
                    if pick == nil then
                        local found = {}
                        for _, cand in ipairs(list) do found[#found + 1] = string.format("%s(%s)", tostring(cand.typeId), tostring(cand.typeName or "?")) end
                        errors[#errors + 1] = T(
                            string.format("%s：武器「%s」要求类型 ID %s，但装备箱同名条目类型为 %s",
                                slotName, displayName, tostring(wantType), table.concat(found, ",")),
                            string.format("%s: weapon \"%s\" requires type ID %s, but the same-named item in the equipment box has type %s",
                                SlotL(slotName), displayName, tostring(wantType), table.concat(found, ",")))
                        return nil
                    end
                elseif piece.weaponType and piece.weaponType ~= "" then
                    for _, cand in ipairs(list) do
                        if Norm(cand.typeName or "") == Norm(piece.weaponType) then pick = cand; break end
                    end
                    if pick == nil then
                        local found = {}
                        for _, cand in ipairs(list) do found[#found + 1] = string.format("%s(%s)", tostring(cand.typeId), tostring(cand.typeName or "?")) end
                        errors[#errors + 1] = T(
                            string.format("%s：武器「%s」要求类型「%s」，但装备箱同名条目类型为 %s",
                                slotName, displayName, tostring(piece.weaponType), table.concat(found, ",")),
                            string.format("%s: weapon \"%s\" requires type \"%s\", but the same-named item in the equipment box has type %s",
                                SlotL(slotName), displayName, tostring(piece.weaponType), table.concat(found, ",")))
                        return nil
                    end
                else
                    pick = list[1]
                end
            end
            if pick ~= nil then
                local bw = BoxIndex.box and BoxIndex.box:get_Item(pick.idx) or nil
                if bw and GetWeaponName(bw) and GetWeaponName(bw) ~= "" then entry.name = GetWeaponName(bw) end
                if piece.weaponType and pick.typeName and Norm(pick.typeName) ~= Norm(piece.weaponType)
                    and piece.weaponTypeId == nil then
                    warnings[#warnings + 1] = T(string.format("武器「%s」类型为 %s，方案写的是 %s", displayName, pick.typeName, piece.weaponType),
                        string.format("Weapon \"%s\" has type %s, while the loadout specifies %s", displayName, pick.typeName, piece.weaponType))
                end
                entry.boxIdx = pick.idx
                entry.weaponTypeId = pick.typeId
                entry.nativeId = tonumber(bw and bw.FreeVal1) or tonumber(pick.weaponId) or nativeWeaponId
                entry.artian = piece.artian
            elseif allowGenerate or previewMode then
                local info = LookupWeaponForGenerate(piece.name or "", piece.weaponType, piece.weaponTypeId, piece.artian, false, nativeWeaponId)
                if not info then
                    errors[#errors + 1] = T(
                        string.format("%s：游戏武器数据库里找不到「%s」%s", slotName, displayName,
                            weapon_init_error and ("（" .. weapon_init_error .. "）") or ""),
                        string.format("%s: weapon \"%s\" was not found in the game weapon database %s", SlotL(slotName), displayName,
                            weapon_init_error and ("(" .. weapon_init_error .. ")") or ""))
                    return nil
                end
                if previewMode and wantArtian then
                    local af, aerr = BuildArtianFields(piece.artian)
                    if not af then
                        errors[#errors + 1] = T(string.format("%s「%s」机械词条无效：%s", slotName, displayName, tostring(aerr)),
                            string.format("%s \"%s\": invalid Artian rolls: %s", SlotL(slotName), displayName, tostring(aerr)))
                    end
                end
                local wdata = {}
                for k, v in pairs(info) do wdata[k] = v end
                wdata.artian = piece.artian
                entry.pending = { kind = "weapon", data = wdata }
                entry.weaponTypeId = wdata.typeId
                entry.weaponId = wdata.weaponId
                entry.nativeId = tonumber(wdata.weaponId) or nativeWeaponId
                entry.name = wdata.name or entry.name
                entry.artian = piece.artian
            else
                if wantArtian and (list and #list > 0 or idList and #idList > 0) then
                    errors[#errors + 1] = T(string.format("武器「%s」在装备箱中没有词条完全一致的机械实例，且自动生成已关闭", displayName),
                        string.format("Weapon \"%s\" has no fully matching Artian instance in the equipment box, and auto-generation is off", displayName))
                else
                    errors[#errors + 1] = T(string.format("武器「%s」不在装备箱中（自动生成已关闭）", displayName),
                        string.format("Weapon \"%s\" is not in the equipment box (auto-generation is off)", displayName))
                end
                return nil
            end
            entry.category = 1
        elseif piece.slotIndex == 6 or slotName == "护石" then
            if piece.random or piece.custom then
                local typeId = tonumber(piece.charmTypeId) or CharmRankToTypeId(tonumber(piece.charmRank))
                local codes, charmErr = BuildCharmCodes(piece, typeId)
                if not typeId or not codes then
                    errors[#errors + 1] = T(string.format("随机护石「%s」编码无效：%s", displayName, tostring(charmErr or "缺少 charmRank/skills/slotCode")),
                        string.format("Random charm \"%s\": invalid encoding: %s", displayName, tostring(charmErr or "missing charmRank/skills/slotCode")))
                    return nil
                end
                local matched = FindRandomCharm(BoxIndex.box, name, typeId, codes)
                local repairedFromLegacy = false
                if matched == nil then
                    if previewMode then
                        local dryIdx = RepairLegacyRandomCharm(BoxIndex.box, name, typeId, codes, true)
                        if dryIdx ~= nil then matched = dryIdx; repairedFromLegacy = true end
                    else
                        matched = RepairLegacyRandomCharm(BoxIndex.box, name, typeId, codes)
                        if matched ~= nil then
                            repairedFromLegacy = true
                            print("[WildsLoadouts] 已原地修复旧版异常随机护石编码，箱子索引 " .. tostring(matched))
                        end
                    end
                end
                if matched ~= nil then
                    local cw = BoxIndex.box and BoxIndex.box:get_Item(matched) or nil
                    local cname = cw and GetCharmName(cw) or nil
                    if cname and cname ~= "" then entry.name = cname end
                    entry.nativeTypeId = typeId
                end
                if previewMode then
                    -- 预览只读：判断现有随机护石是复用、原地修顺序还是需要改写闲置载体，不触碰存档。
                    if matched ~= nil then
                        entry.boxIdx = matched
                        entry.previewCharm = { mode = repairedFromLegacy and "reorder" or "reuse", idx = matched, requiresGenerate = false }
                    else
                        local orderIdx = FindWrongOrderRandomCharm(BoxIndex.box, name, typeId, codes)
                        if orderIdx ~= nil then
                            entry.previewCharm = { mode = "reorder", idx = orderIdx, requiresGenerate = true }
                            entry.pending = { kind = "randomCharm", data = { name = piece.name or "", typeId = typeId, level = 1, codes = codes, matched = nil } }
                        else
                            local donor = PickCharmDonor(BoxIndex.box, BoxIndex.equip, typeId, codes)
                            if donor ~= nil then
                                entry.previewCharm = { mode = "rewrite", idx = donor, requiresGenerate = true }
                                entry.pending = { kind = "randomCharm", data = { name = piece.name or "", typeId = typeId, level = 1, codes = codes, matched = nil } }
                            else
                                entry.previewCharm = { mode = "none", requiresGenerate = true }
                                errors[#errors + 1] = T(string.format("随机护石「%s」：箱内没有可复用的同款护石，也没有可改写的闲置同稀有度随机护石", displayName),
                                    string.format("Random charm \"%s\": no matching charm to reuse and no idle same-rarity random charm to rewrite", displayName))
                            end
                        end
                    end
                elseif allowGenerate then
                    -- v3.6：随机护石不再直接用"同编码的既有/新生成条目"（可能是之前塞进空位、游戏拒绝装备的异常护石）；
                    -- 统一交给 CreateOrReuseRandomCharm：托管载体 -> 当前装备 -> 改写闲置同稀有度护石，并清理异常副本。
                    entry.pending = { kind = "randomCharm", data = { name = piece.name or "", typeId = typeId, level = 1, codes = codes, matched = matched } }
                elseif matched ~= nil then
                    entry.boxIdx = matched
                else
                    errors[#errors + 1] = T(string.format("随机护石「%s」不在装备箱中（自动生成已关闭）", displayName),
                        string.format("Random charm \"%s\" is not in the equipment box (auto-generation is off)", displayName))
                    return nil
                end
            else
                local nativeTypeId = tonumber(piece.nativeTypeId)
                local nativeLevel = tonumber(piece.nativeLevel)
                local idx = nil
                if nativeTypeId ~= nil and nativeLevel ~= nil then
                    idx = BoxIndex.charmsById[NativeIdKey(nativeTypeId, nativeLevel)]
                    if idx ~= nil then
                        local bw = BoxIndex.box and BoxIndex.box:get_Item(idx) or nil
                        local cname = bw and GetCharmName(bw) or nil
                        if cname and cname ~= "" then entry.name = cname end
                    end
                else
                    local eqIdx = GetEquippedBoxIndex(6)
                    if eqIdx and BoxIndex.box then
                        local w = BoxIndex.box:get_Item(eqIdx)
                        if w and name ~= "" and Norm(GetCharmName(w) or "") == name then idx = eqIdx end
                    end
                    if idx == nil and name ~= "" then idx = BoxIndex.charms[name] end
                end
                if idx ~= nil then
                    entry.boxIdx = idx
                elseif allowGenerate or previewMode then
                    local info = nil
                    if nativeTypeId ~= nil and nativeLevel ~= nil then
                        info = LookupCharmForGenerateById(nativeTypeId, nativeLevel)
                    else
                        info = LookupCharmForGenerate(name)
                    end
                    if not info then
                        errors[#errors + 1] = T(string.format("护石「%s」在固定护石数据库里找不到", displayName),
                            string.format("Fixed charm \"%s\" was not found in the charm database", displayName))
                        return nil
                    end
                    entry.pending = { kind = "charm", data = info }
                    entry.name = info.name or entry.name
                else
                    errors[#errors + 1] = T(string.format("护石「%s」不在装备箱中（自动生成已关闭）", displayName),
                        string.format("Charm \"%s\" is not in the equipment box (auto-generation is off)", displayName))
                    return nil
                end
            end
            entry.category = 2
        else
            local nativeSeriesId = tonumber(piece.nativeSeriesId)
            local nativePartId = tonumber(piece.nativePartId)
            local series = nativeSeriesId or tonumber(piece.series)
            local part = nativePartId or tonumber(piece.part)
            if part == nil and partHint ~= nil then part = partHint end
            local existing = nil
            if nativeSeriesId ~= nil and nativePartId ~= nil then
                local list = BoxIndex.armorsById[NativeIdKey(nativeSeriesId, nativePartId)]
                if list then
                    for _, cand in ipairs(list) do
                        if tonumber(cand.catGender) == tonumber(hunterGender) then existing = cand; break end
                    end
                    if existing == nil then existing = list[1] end
                end
            end
            if existing == nil and name ~= "" then existing = BoxIndex.armors[name] end
            local wantMax = (piece.upgrade == "max" or piece.upgrade == 2 or piece.upgrade == "2")
            local rarity = tonumber(piece.rarity)
            if existing then
                entry.boxIdx = existing.idx
                local bw = BoxIndex.box and BoxIndex.box:get_Item(existing.idx) or nil
                if bw and GetArmorName(bw) and GetArmorName(bw) ~= "" then entry.name = GetArmorName(bw) end
                if bw then
                    entry.nativeSeriesId = tonumber(bw.FreeVal0)
                    entry.nativePartId = tonumber(bw.FreeVal1)
                end
                if bw and wantMax and GetArmorMaxUpgrade(rarity) then
                    local up = GetArmorMaxUpgrade(rarity)
                    if tonumber(bw.FreeVal2) ~= up.f2 or tonumber(bw.FreeVal5) ~= up.f5 then
                        if previewMode then
                            entry.previewAction = T("将更新现有防具强化至满级/限界突破", "Will upgrade this armor to max / limit break")
                        elseif ApplyArmorMaxUpgrade(bw, rarity) then
                            log.info(string.format("[WildsLoadouts] 防具升满：箱格 %d 系列 %s 部位 %s 强化值 %s 突破 %s 名称 %s",
                                existing.idx + 1, tostring(bw.FreeVal0), tostring(bw.FreeVal1), tostring(bw.FreeVal2), tostring(bw.FreeVal5), tostring(entry.name)))
                        end
                    end
                elseif bw and (tonumber(bw.FreeVal2) or 0) == 0 and (tonumber(bw.FreeVal5) or 0) == 0 then
                    -- 旧版 v3.2/v3.3 生成的防具 FreeVal2/FreeVal5 为 0（未强化）；重新导入时若箱中已有该防具，
                    -- 原地补上同系列已有防具的强化档位，避免复用旧的未强化条目导致防御力与截图不符。
                    local up = FindArmorUpgradeTemplate(BoxIndex.box, tonumber(bw.FreeVal0))
                    if up then
                        if previewMode then
                            entry.previewAction = T("将修正现有防具的强化档位", "Will correct this armor's upgrade level")
                        else
                            local ok = pcall(function()
                                bw.FreeVal2 = up.FreeVal2; bw.FreeVal3 = up.FreeVal3; bw.FreeVal4 = up.FreeVal4; bw.FreeVal5 = up.FreeVal5
                            end)
                            if ok then
                                log.info(string.format("[WildsLoadouts] 修正现有防具强化：箱格 %d 系列 %s 部位 %s 强化值 %s 突破 %s 名称 %s",
                                    existing.idx + 1, tostring(bw.FreeVal0), tostring(bw.FreeVal1), tostring(bw.FreeVal2), tostring(bw.FreeVal5), tostring(entry.name)))
                            end
                        end
                    end
                end
            elseif allowGenerate or previewMode then
                local useIds = (nativeSeriesId ~= nil and nativePartId ~= nil)
                local info = LookupArmorForGenerate(piece.name or "", series, part, hunterGender, useIds)
                if not info then
                    errors[#errors + 1] = T(string.format("%s「%s」在游戏防具数据库里找不到", slotName, displayName),
                        string.format("%s \"%s\" was not found in the game armor database", SlotL(slotName), displayName))
                    return nil
                end
                local adata = {}
                for k, v in pairs(info) do adata[k] = v end
                adata.maxUpgrade = wantMax
                adata.rarity = rarity
                adata.name = info.name or piece.name or displayName
                entry.pending = { kind = "armor", data = adata }
                entry.name = adata.name
            else
                errors[#errors + 1] = T(string.format("%s「%s」不在装备箱中（自动生成已关闭）", slotName, displayName),
                    string.format("%s \"%s\" is not in the equipment box (auto-generation is off)", SlotL(slotName), displayName))
                return nil
            end
            entry.category = 0
        end
        -- decorations: prefer native ACCESSORY_ID; localized names are display/legacy only.
        local decos = piece.decos or {}
        local decoIds = type(piece.decoIds) == "table" and piece.decoIds or nil
        local expectedDecoKind = nil
        if entry.category == 0 then expectedDecoKind = "armor"
        elseif entry.category == 1 then expectedDecoKind = "weapon" end
        local slotCaps = piece.slots
        if entry.category == 2 and piece.slotLevels ~= nil then slotCaps = piece.slotLevels end
        entry.slotCaps = slotCaps
        entry.decoIds = {}
        for k = 1, 3 do
            local g = decos[k]
            local rawId = decoIds and decoIds[k] or nil
            if type(g) == "table" then
                if rawId == nil then rawId = g.nativeId or g.id end
                g = g.name or g.decoName
            end
            local rid = nil
            if type(rawId) == "number" then
                rid = ResolveDecoId(rawId, errors, slotName)
                entry.decoIds[k] = rid
                entry.decoNames[k] = (rid >= 0 and decoNameById[rid]) or g
            elseif g == nil or g == false or g == "" then
                entry.decoIds[k] = nil
                entry.decoNames[k] = g
            else
                rid = ResolveDeco(g, errors, slotName)
                entry.decoIds[k] = rid >= 0 and rid or nil
                entry.decoNames[k] = (rid >= 0 and decoNameById[rid]) or g
            end
            entry.decos[k] = (rid ~= nil and rid >= 0) and rid or -1
            if rid ~= nil and rid >= 0 then
                local rule = DECO_RULES_BY_ID[rid] or (type(g) == "string" and DECO_RULES[Norm(g)] or nil)
                local shown = entry.decoNames[k] or tostring(g)
                if rule then
                    if expectedDecoKind ~= nil and rule.kind ~= expectedDecoKind then
                        errors[#errors + 1] = T(string.format(
                            "%s：装饰品「%s」只能装在%s孔，不能插入%s槽位（第 %d 槽）",
                            slotName, shown,
                            rule.kind == "weapon" and "武器" or "防具",
                            expectedDecoKind == "weapon" and "武器" or "防具", k),
                            string.format("%s: decoration \"%s\" only fits %s slots and cannot be inserted into a %s slot (slot %d)",
                            SlotL(slotName), shown,
                            rule.kind == "weapon" and "weapon" or "armor",
                            expectedDecoKind == "weapon" and "weapon" or "armor", k))
                    end
                    local capRaw = nil
                    if type(slotCaps) == "table" then
                        capRaw = slotCaps[k]
                        if type(capRaw) == "table" then capRaw = capRaw[1] end
                    end
                    local cap = tonumber(capRaw)
                    if cap ~= nil and rule.level > cap then
                        errors[#errors + 1] = T(string.format(
                            "%s：装饰品「%s」需要 Lv%d 孔，但第 %d 槽只有 Lv%d",
                            slotName, shown, rule.level, k, cap),
                            string.format("%s: decoration \"%s\" requires a Lv%d slot, but slot %d is only Lv%d",
                            SlotL(slotName), shown, rule.level, k, cap))
                    end
                end
            end
        end
        return entry
    end
    resolved.weapon = resolvePiece(plan.weapon, "武器")
    if resolved.weapon then resolved.weapon.slotIndex = 0 end
    if type(effectiveSub) == "table" then
        resolved.subWeapon = resolvePiece(effectiveSub, "副武器")
        if resolved.subWeapon then resolved.subWeapon.slotIndex = 7 end
    end
    resolved.armor = {}
    local armorNames = { "头部", "胸部", "腕部", "腰部", "腿部" }
    if type(plan.armor) == "table" then
        for i = 1, 5 do
            local e = resolvePiece(plan.armor[i], armorNames[i], i - 1)
            if e then e.slotIndex = i end
            resolved.armor[i] = e
        end
    else
        errors[#errors + 1] = T("方案缺少防具列表", "Loadout is missing the armor list")
    end
    resolved.charm = resolvePiece(plan.charm, "护石")
    if resolved.charm then resolved.charm.slotIndex = 6 end
    if #errors > 0 then return nil, errors, warnings end
    -- check that enough empty box slots exist before touching anything
    local pendingCount = 0
    if resolved.weapon.pending then pendingCount = pendingCount + 1 end
    if resolved.subWeapon and resolved.subWeapon.pending then pendingCount = pendingCount + 1 end
    for i = 1, 5 do if resolved.armor[i].pending then pendingCount = pendingCount + 1 end end
    if resolved.charm.pending and resolved.charm.pending.kind ~= "randomCharm" then pendingCount = pendingCount + 1 end
    if pendingCount > #BoxIndex.free then
        errors[#errors + 1] = T(string.format("装备箱只剩 %d 个空位，本方案需要生成 %d 件缺失装备", #BoxIndex.free, pendingCount),
            string.format("Equipment box has only %d free slots, but this loadout needs to generate %d missing pieces", #BoxIndex.free, pendingCount))
        return nil, errors, warnings
    end
    return resolved, nil, warnings
end

-- ===== v5.0.0：选中方案后的只读写入预览 =====
-- 不写装备箱、不写配装槽、不写存档；只根据当前装备箱/装饰品箱/护石状态，
-- 显示写入后的目标配装，以及哪些装备、护石、珠子需要生成或补入。
local function PreviewJoinList(list, sep)
    if type(list) ~= "table" then return T("无", "None") end
    local parts = {}
    for i = 1, #list do
        if list[i] ~= nil and list[i] ~= "" then parts[#parts + 1] = tostring(list[i]) end
    end
    if #parts == 0 then return T("无", "None") end
    return table.concat(parts, sep or " / ")
end

local function PreviewDecoText(entry)
    local names = entry and entry.decoNames or {}
    local parts = {}
    for k = 1, 3 do
        local n = names[k]
        if n == nil or n == false or n == "" then parts[#parts + 1] = T("空", "Empty")
        else parts[#parts + 1] = tostring(n) end
    end
    return table.concat(parts, " / ")
end

local function PreviewPieceStatus(entry, kind)
    if kind == "charm" and entry.previewCharm then
        local pc = entry.previewCharm
        if pc.mode == "reuse" then
            return T(string.format("【已有】复用装备箱第 %d 格的现有随机护石", (pc.idx or 0) + 1),
                string.format("[Owned] Reuse existing random charm in equipment box slot %d", (pc.idx or 0) + 1))
        elseif pc.mode == "reorder" then
            return T(string.format("【调整】原地修正装备箱第 %d 格随机护石的技能排序/旧编码%s",
                (pc.idx or 0) + 1, pc.requiresGenerate and "（需开启自动生成）" or ""),
                string.format("[Adjust] Fix skill order/old encoding of random charm in equipment box slot %d%s",
                (pc.idx or 0) + 1, pc.requiresGenerate and " (auto-generation required)" or ""))
        elseif pc.mode == "rewrite" then
            return T(string.format("【需调整】改写装备箱第 %d 格闲置随机护石（不占空位，需开启自动生成）", (pc.idx or 0) + 1),
                string.format("[Adjust] Rewrite idle random charm in equipment box slot %d (no free slot needed; auto-generation required)", (pc.idx or 0) + 1))
        else
            return T("【缺少载体】没有可复用或可改写的随机护石", "[No carrier] No random charm available to reuse or rewrite")
        end
    end
    if entry.pending then
        if entry.pending.kind == "weapon" then
            return T("【需生成】在装备箱空位生成武器", "[Generate] Create weapon in a free equipment box slot")
        elseif entry.pending.kind == "armor" then
            local mu = entry.pending.data and entry.pending.data.maxUpgrade
            return T("【需生成】在装备箱空位生成防具" .. (mu and "（满强化/限界突破）" or ""),
                "[Generate] Create armor in a free equipment box slot" .. (mu and " (max upgrade / limit break)" or ""))
        elseif entry.pending.kind == "charm" then
            return T("【需生成】在装备箱空位生成固定护石", "[Generate] Create fixed charm in a free equipment box slot")
        elseif entry.pending.kind == "randomCharm" then
            return T("【需调整】改写闲置随机护石（不占空位）", "[Adjust] Rewrite an idle random charm (no free slot needed)")
        end
        return T("【需生成】", "[Generate]")
    end
    local st = T(string.format("【已有】复用装备箱第 %d 格", (entry.boxIdx or 0) + 1),
        string.format("[Owned] Reuse equipment box slot %d", (entry.boxIdx or 0) + 1))
    if entry.previewAction then st = st .. T("；", "; ") .. tostring(entry.previewAction) end
    return st
end

local function PreviewPieceLineKind(entry, kind)
    if entry.pending then return "warn" end
    if kind == "charm" and entry.previewCharm then
        if entry.previewCharm.mode ~= "reuse" then return "warn" end
    end
    if entry.previewAction then return "warn" end
    return "normal"
end

local function AppendPreviewPiece(lines, label, entry, kind)
    if not entry then return end
    local piece = entry.raw or {}
    local status = PreviewPieceStatus(entry, kind)
    local lineKind = PreviewPieceLineKind(entry, kind)
    local function add(text, k) lines[#lines + 1] = { text = text, kind = k or "normal" } end
    if kind == "weapon" then
        local typeId = entry.weaponTypeId or piece.weaponTypeId
        local typeLabel = piece.weaponType or GetWeaponTypeName(typeId) or (typeId and (T("类型ID ", "Type ID ") .. tostring(typeId))) or T("武器", "Weapon")
        add(T(string.format("%s：%s（%s） %s", label, tostring(entry.name), tostring(typeLabel), status),
            string.format("%s: %s (%s) %s", label, tostring(entry.name), tostring(typeLabel), status)), lineKind)
        add(T("    珠子：", "    Decorations: ") .. PreviewDecoText(entry), "normal")
        local art = piece.artian
        if type(art) == "table" then
            local gogma = art.gogma == false and T("非巨戟", "Non-Gogma") or T("巨戟", "Gogma")
            add(T(string.format("    机械：%s；%s%s", tostring(art.performance or "?"), gogma,
                art.inferred and "；词条含推断" or ""),
                string.format("    Artian: %s; %s%s", tostring(art.performance or "?"), gogma,
                art.inferred and "; some rolls are inferred" or "")), "normal")
            add(T("    生产：", "    Production: ") .. PreviewJoinList(art.production, " / "), "normal")
            add(T("    复原：", "    Restoration: ") .. PreviewJoinList(art.reinforcement, " / "), "normal")
            if art.groupSkill or art.seriesSkill then
                add(T(string.format("    武器技能：%s + %s", tostring(art.groupSkill or "-"), tostring(art.seriesSkill or "-")),
                    string.format("    Weapon skills: %s + %s", tostring(art.groupSkill or "-"), tostring(art.seriesSkill or "-"))), "normal")
            end
        end
    elseif kind == "armor" then
        local rar = tonumber(piece.rarity)
        local namePart = tostring(entry.name)
        if rar then namePart = namePart .. string.format("（R%d）", rar) end
        add(T(string.format("%s：%s %s", label, namePart, status),
            string.format("%s: %s %s", label, namePart, status)), lineKind)
        add(T("    珠子：", "    Decorations: ") .. PreviewDecoText(entry), "normal")
    elseif kind == "charm" then
        local tag = (piece.random or piece.custom) and T("随机护石", "Random charm") or T("护石", "Charm")
        add(T(string.format("护石：%s（%s） %s", tostring(entry.name), tag, status),
            string.format("Charm: %s (%s) %s", tostring(entry.name), tag, status)), lineKind)
        if type(piece.skillNames) == "table" then
            local names = {}
            for sk, lv in pairs(piece.skillNames) do
                names[#names + 1] = string.format("%s %s", tostring(sk), tostring(lv))
            end
            table.sort(names)
            if #names > 0 then add(T("    护石技能：", "    Charm skills: ") .. table.concat(names, " / "), "normal") end
        end
        if type(piece.slotLevels) == "table" then
            local lv = {}
            for i = 1, #piece.slotLevels do lv[#lv + 1] = tostring(piece.slotLevels[i]) end
            if #lv > 0 then add(T("    孔位：", "    Slots: ") .. table.concat(lv, " / "), "normal") end
        elseif piece.slotCode ~= nil then
            add(T("    孔位编码：", "    Slot code: ") .. tostring(piece.slotCode), "normal")
        end
        add(T("    珠子：", "    Decorations: ") .. PreviewDecoText(entry), "normal")
    end
end

local function BuildPlanPreview(data, slotLabel)
    local result = { lines = {}, ok = false, canWrite = false, requiresAutoGen = false }
    local function add(text, kind) result.lines[#result.lines + 1] = { text = text, kind = kind or "normal" } end
    if type(data) ~= "table" then
        add(T("错误：方案为空或 JSON 解析失败", "Error: loadout is empty or JSON parsing failed"), "error")
        return result
    end
    add(T("【写入预览 · 只读，不修改存档】", "[Write Preview - Read-only, save will not be modified]"), "header")
    add(T("【免责声明】写入前请自行备份存档；非法装备无法通过本工具校验、会被拒绝写入；数据在游戏合法范围内，但修改存档仍可能违反游戏条款并存在封号风险。",
        "[Disclaimer] Back up your save before writing. Illegal equipment fails validation and cannot be written; data stays within normal in-game limits, but modifying the save may still violate the game's terms and carries a ban risk."), "warn")
    if slotLabel and slotLabel ~= "" then add(T("目标配装槽：", "Target loadout slot: ") .. tostring(slotLabel), "header") end
    add(T("方案：", "Loadout: ") .. tostring(data.name or T("未命名", "Unnamed")), "header")
    if not ScanBox() then
        add(T("错误：", "Error: ") .. tostring(box_scan_info), "error")
        return result
    end
    local resolved, errors, warnings = ResolvePlan(data, true)
    if not resolved then
        add(T("方案存在错误，当前不能写入：", "The loadout has errors and cannot be written:"), "error")
        for _, e in ipairs(errors or {}) do add("  - " .. tostring(e), "error") end
        return result
    end
    local allPieces = { resolved.weapon }
    if resolved.subWeapon then table.insert(allPieces, resolved.subWeapon) end
    for i = 1, 5 do if resolved.armor[i] then table.insert(allPieces, resolved.armor[i]) end end
    if resolved.charm then table.insert(allPieces, resolved.charm) end
    local decoPlan = BuildDecoPlan(allPieces)
    if not decoPlan.ok then
        errors = errors or {}
        errors[#errors + 1] = decoPlan.err
    end
    local genNames, adjustNames = {}, {}
    local needAutoGen = false
    local function scanReq(label, piece, kindHint)
        if not piece then return end
        if piece.pending and piece.pending.kind ~= "randomCharm" then
            needAutoGen = true
            genNames[#genNames + 1] = T(string.format("%s「%s」", label, tostring(piece.name)),
                string.format("%s \"%s\"", label, tostring(piece.name)))
        end
        if kindHint == "charm" and piece.previewCharm then
            local pc = piece.previewCharm
            if pc.mode == "reorder" or pc.mode == "rewrite" then
                adjustNames[#adjustNames + 1] = T(string.format("护石「%s」（%s箱格 %d）", tostring(piece.name),
                    pc.mode == "rewrite" and "改写" or "原地修正", (pc.idx or 0) + 1),
                    string.format("Charm \"%s\" (%s box slot %d)", tostring(piece.name),
                    pc.mode == "rewrite" and "rewrite" or "in-place fix", (pc.idx or 0) + 1))
            end
            if pc.requiresGenerate then needAutoGen = true end
        end
    end
    scanReq(T("主武器", "Weapon"), resolved.weapon, "weapon")
    if resolved.subWeapon then scanReq(T("副武器", "Sub-weapon"), resolved.subWeapon, "weapon") end
    local armorLabels = { T("头部", "Head"), T("胸部", "Chest"), T("腕部", "Arms"), T("腰部", "Waist"), T("腿部", "Legs") }
    for i = 1, 5 do scanReq(armorLabels[i], resolved.armor[i], "armor") end
    scanReq(T("护石", "Charm"), resolved.charm, "charm")

    if #genNames > 0 then
        add(T("需生成装备/护石：", "Equipment/charms to generate: ") .. table.concat(genNames, T("、", ", ")), "warn")
    else
        add(T("需生成装备/护石：无", "Equipment/charms to generate: none"), "normal")
    end
    if #adjustNames > 0 then add(T("需调整现有护石：", "Existing charms to adjust: ") .. table.concat(adjustNames, T("、", ", ")), "warn") end
    if decoPlan.ok and decoPlan.missingTotal > 0 then
        add(T(string.format("需补装饰品：%d 种 %d 个（新占 %d 个空位，当前空位 %d）",
            #decoPlan.items, decoPlan.missingTotal, decoPlan.newSlots, decoPlan.free),
            string.format("Decorations to add: %d types, %d pieces (uses %d new slots; %d free now)",
            #decoPlan.items, decoPlan.missingTotal, decoPlan.newSlots, decoPlan.free)), "warn")
    elseif decoPlan.ok then
        add(T("需补装饰品：无，现有数量足够", "Decorations to add: none, current stock is sufficient"), "normal")
    end
    if needAutoGen and not allowGenerate then
        add(T("注意：当前未开启“自动生成”，以上需生成/改写项无法写入；请先勾选上方自动生成。",
            "Note: Auto-generation is currently OFF, so the items above cannot be written. Enable auto-generation above first."), "error")
    end
    for _, w in ipairs(warnings or {}) do add(T("提示：", "Note: ") .. tostring(w), "warn") end
    for _, e in ipairs(errors or {}) do add(T("错误：", "Error: ") .. tostring(e), "error") end

    add(T("──────── 配装内容 ────────", "──────── Loadout contents ────────"), "header")
    AppendPreviewPiece(result.lines, T("主武器", "Weapon"), resolved.weapon, "weapon")
    if resolved.subWeapon then
        AppendPreviewPiece(result.lines, T("副武器", "Sub-weapon"), resolved.subWeapon, "weapon")
    else
        add(T("副武器：无可用副武器（将保持原槽位不变）", "Sub-weapon: none available (existing slot will stay unchanged)"), "warn")
    end
    for i = 1, 5 do AppendPreviewPiece(result.lines, armorLabels[i], resolved.armor[i], "armor") end
    if resolved.charm then AppendPreviewPiece(result.lines, T("护石", "Charm"), resolved.charm, "charm") end

    add(T("──────── 装饰品箱补充明细 ────────", "──────── Decoration box additions ────────"), "header")
    if decoPlan.ok and #decoPlan.items > 0 then
        for _, it in ipairs(decoPlan.items) do
            if it.kind == "new" then
                add(T(string.format("  + %s ×%d（背包没有，新增占用 1 个空位）", it.name, it.delta),
                    string.format("  + %s x%d (none in stock; uses 1 new slot)", it.name, it.delta)), "warn")
            else
                add(T(string.format("  + %s ×%d（现有 %d，需 %d）", it.name, it.delta, it.have, it.need),
                    string.format("  + %s x%d (have %d, need %d)", it.name, it.delta, it.have, it.need)), "warn")
            end
        end
        add(T(string.format("  装饰品箱空位：%d；本次新增占用 %d 个", decoPlan.free, decoPlan.newSlots),
            string.format("  Decoration box free slots: %d; this loadout uses %d new slots", decoPlan.free, decoPlan.newSlots)), "normal")
    elseif decoPlan.ok then
        add(T("  所有需要的装饰品数量都已足够，无需补充。", "  All required decorations are already in stock; nothing to add."), "normal")
    end

    result.ok = (#(errors or {}) == 0)
    result.requiresAutoGen = needAutoGen
    result.canWrite = result.ok and (not (needAutoGen and not allowGenerate))
    return result
end

local lastResult = nil
local lastResultIsError = false
local function SetResult(err, msg, detail)
    lastResultIsError = err and true or false
    lastResult = { lines = {} }
    if msg then lastResult.lines[#lastResult.lines + 1] = msg end
    if detail then
        for _, line in ipairs(detail) do lastResult.lines[#lastResult.lines + 1] = line end
    end
    log.info("[WildsLoadouts] " .. table.concat(lastResult.lines, " | "))
end

local function ApplyPlanInner(plan, targetIdx)
    local mgr = Core.GetSaveDataManager()
    if not mgr then SetResult(true, T("等待存档载入", "Waiting for save data")); return end
    local save = mgr:getCurrentUserSaveData()
    if not save then SetResult(true, T("等待存档载入", "Waiting for save data")); return end
    log.info(string.format("[WildsLoadouts] 开始写入：UI 显示槽位=%d，内部索引=%d，方案=%s",
        targetIdx + 1, targetIdx, tostring(plan and plan.name)))
    local equip = GetEquipParam(save)
    if not equip then error(T("get_Equip 返回空", "get_Equip returned nil")) end
    local box = equip._EquipBox
    if not box then error(T("equip._EquipBox 为空", "equip._EquipBox is nil")) end
    local mysets = GetMySets(equip)
    if not mysets then error(T("GetMySets 返回空", "GetMySets returned nil")) end
    local myset = mysets:get_Item(targetIdx)
    if not myset then SetResult(true, T("找不到目标配装槽", "Target loadout slot not found")); return end
    log.info("[WildsLoadouts] 步骤：已定位目标配装槽，扫描装备箱…")

    if not ScanBox() then SetResult(true, box_scan_info); return end
    log.info("[WildsLoadouts] 步骤：装备箱扫描完成，解析方案…")
    local resolved, errors, warnings = ResolvePlan(plan)
    if not resolved then
        SetResult(true, T(string.format("「%s」载入失败，未修改存档：", tostring(plan.name)),
            string.format("\"%s\" failed to load; save was not modified:", tostring(plan.name))), errors)
        return
    end
    log.info("[WildsLoadouts] 步骤：方案解析完成，检查装饰品…")

    -- ensure required decorations exist in the accessory box
    local allPieces = { resolved.weapon }
    if resolved.subWeapon then table.insert(allPieces, resolved.subWeapon) end
    for i = 1, 5 do table.insert(allPieces, resolved.armor[i]) end
    table.insert(allPieces, resolved.charm)
    local accOk, accErr, accChanges, accRollback = EnsureDecoAccessories(allPieces)
    if not accOk then
        SetResult(true, T(string.format("「%s」装饰品配置失败，未修改配装：%s", tostring(plan.name), tostring(accErr)),
            string.format("\"%s\": decoration setup failed; loadout was not modified: %s", tostring(plan.name), tostring(accErr))))
        return
    end
    log.info("[WildsLoadouts] 步骤：装饰品就绪，生成本次缺失装备…")

    -- create missing equipment in free equipment-box slots
    local generatedIdx = {}
    local charmBackups = {}
    local function rollbackGenerated()
        for _, gi in ipairs(generatedIdx) do
            ResetTempWork(box:get_Item(gi))
            table.insert(BoxIndex.free, 1, gi)
        end
        for _, b in ipairs(charmBackups) do
            local w = box:get_Item(b.idx)
            if w then
                SetIntArray(w.BowgunCustomizeId, b.bow, 4)
                SetIntArray(w.EquipmentAccessoryIdArray, b.acc, 3)
            end
        end
        if #charmBackups > 0 then
            local managed = LoadManagedCharms()
            for _, b in ipairs(charmBackups) do managed[b.idx] = nil end
            SaveManagedCharms()
        end
    end
    for _, piece in ipairs(allPieces) do
        if piece and piece.pending then
            -- 随机护石走专门的载体复用/改写流程，不占用空位，避免游戏拒绝装备新塞入的随机护石。
            local idx, gerr, note, backup, isRandomCharm
            if piece.pending.kind == "randomCharm" then
                idx, gerr, note, backup = CreateOrReuseRandomCharm(piece.pending.data)
                isRandomCharm = true
            else
                idx, gerr = CreateBoxEntry(piece.pending.kind, piece.pending.data)
            end
            if not idx then
                rollbackGenerated()
                if accRollback then accRollback() end
                SetResult(true, T(string.format("「%s」生成装备失败，未修改配装：%s", tostring(plan.name), tostring(gerr)),
                    string.format("\"%s\": equipment generation failed; loadout was not modified: %s", tostring(plan.name), tostring(gerr))))
                return
            end
            piece.boxIdx = idx
            if backup then charmBackups[#charmBackups + 1] = backup end
            if isRandomCharm then
                warnings = warnings or {}
                warnings[#warnings + 1] = note or T("已复用装备箱第 " .. tostring(idx + 1) .. " 格的随机护石",
                    "Reused random charm in equipment box slot " .. tostring(idx + 1))
            else
                generatedIdx[#generatedIdx + 1] = idx
                warnings = warnings or {}
                warnings[#warnings + 1] = T(string.format("装备箱中没有「%s」，已生成到箱子第 %d 格", tostring(piece.name), idx + 1),
                    string.format("\"%s\" was not in the equipment box; generated in box slot %d", tostring(piece.name), idx + 1))
            end
        end
    end
    log.info("[WildsLoadouts] 步骤：缺失装备处理完成，开始写入配装槽…")

    local works = myset._MysetEquipWork
    local indexArr = myset._MysetParam._EquipIndex.Index
    local setCount = indexArr:get_Count()
    local function applyPiece(piece)
        local slot = piece.slotIndex
        local bw = box:get_Item(piece.boxIdx)
        local work = works:get_Item(slot)
        local ok, err = pcall(function()
            if piece.category == 1 then
                local boxType = tonumber(bw.FreeVal0)
                local expectedType = tonumber(piece.weaponTypeId) or boxType
                if expectedType == nil or boxType ~= expectedType then
                    error(T(string.format("武器类型校验失败：方案要求 %s，箱中物品类型 %s（箱格 %d）",
                            tostring(expectedType), tostring(boxType), piece.boxIdx + 1),
                            string.format("Weapon type check failed: loadout expects %s, box item type is %s (box slot %d)",
                            tostring(expectedType), tostring(boxType), piece.boxIdx + 1)))
                end
                local boxName = GetWeaponName(bw)
                local expectedNative = tonumber(piece.nativeId)
                if expectedNative ~= nil then
                    if tonumber(bw.FreeVal1) ~= expectedNative then
                        error(T(string.format("武器原生 ID 校验失败：方案 %s，箱中物品 %s（箱格 %d）",
                                tostring(expectedNative), tostring(bw.FreeVal1), piece.boxIdx + 1),
                                string.format("Weapon native ID check failed: loadout %s, box item %s (box slot %d)",
                                tostring(expectedNative), tostring(bw.FreeVal1), piece.boxIdx + 1)))
                    end
                elseif Norm(boxName or "") ~= Norm(piece.name or "") then
                    error(T(string.format("武器名称校验失败：方案「%s」，箱中物品「%s」（箱格 %d）",
                            tostring(piece.name), tostring(boxName), piece.boxIdx + 1),
                            string.format("Weapon name check failed: loadout \"%s\", box item \"%s\" (box slot %d)",
                            tostring(piece.name), tostring(boxName), piece.boxIdx + 1)))
                end
                if piece.artian then
                    local aok, aerr = ApplyArtianSpec(bw, piece.artian, piece.name, expectedType, piece.nativeId)
                    if not aok then error(T("机械武器词条写入失败：" .. tostring(aerr), "Failed to write Artian weapon rolls: " .. tostring(aerr))) end
                end
            end
            work.Category = piece.category
            work.FreeVal0 = bw.FreeVal0
            work.FreeVal1 = bw.FreeVal1
            work.IsNone = 0
            -- 真实存档里武器/护石的 InsectEquipId=-1、防具为 1；InsectId 都是 0。
            work.InsectId = 0
            if piece.category == 0 then
                work.InsectEquipId = 1
                local g = 0
                pcall(function() g = bw.Category_Gender == 1 and 1 or 0 end)
                work.GenderType = g
            else
                work.InsectEquipId = -1
                work.GenderType = -1
            end
            SetIntArray(work.EquipmentAccessoryIdArray, piece.decos, 3)
            if piece.category == 1 or piece.category == 2 then
                CopyIntArray(work.BowgunCustomizeId, bw.BowgunCustomizeId, 4)
            else
                SetIntArray(work.BowgunCustomizeId, { -1, -1, -1, -1 }, 4)
            end
            -- 随机护石在装备箱里的条目也会记录当前镶嵌的珠子；同步写入，避免 loadout 与箱中护石状态不一致。
            if piece.category == 2 then
                pcall(function() SetIntArray(bw.EquipmentAccessoryIdArray, piece.decos, 3) end)
            end
            SetIntAt(indexArr, slot, piece.boxIdx)
            if piece.category == 1 then
                log.info(string.format("[WildsLoadouts] 写入武器槽位 %d：箱格 %d 类型 %s 武器ID %s 方案名称 %s 箱中名称 %s 珠子 %s/%s/%s",
                    slot, piece.boxIdx + 1, tostring(work.FreeVal0), tostring(work.FreeVal1),
                    tostring(piece.name), tostring(GetWeaponName(bw)),
                    tostring(GetIntArrayValue(work.EquipmentAccessoryIdArray, 0)),
                    tostring(GetIntArrayValue(work.EquipmentAccessoryIdArray, 1)),
                    tostring(GetIntArrayValue(work.EquipmentAccessoryIdArray, 2))))
            end
        end)
        if not ok then error(T(string.format("写入槽位 %d 失败：%s", slot, tostring(err)), string.format("Failed to write slot %d: %s", slot, tostring(err)))) end
    end

    local ok, err = pcall(function()
        applyPiece(resolved.weapon)
        if resolved.subWeapon then applyPiece(resolved.subWeapon) end
        for i = 1, 5 do applyPiece(resolved.armor[i]) end
        applyPiece(resolved.charm)

        -- slot 7 (secondary weapon): resolved.subWeapon is handled above.
        -- v4.9.1: NEVER copy the main weapon into slot 7 when no sub-weapon is resolved.
        -- Leave the existing slot 7 untouched and report it in warnings instead.
        if not resolved.subWeapon then
            warnings = warnings or {}
            warnings[#warnings + 1] = T("方案没有可写入的副武器，副武器槽保持原样（不会复制主武器）",
                "No sub-weapon to write; the sub-weapon slot is left unchanged (the main weapon is not copied)")
        end

        -- slot 8 (special equipment / mantle): keep existing; if empty copy from first non-empty set
        local existingSpecial = indexArr:get_Item(8)
        if (existingSpecial == nil or existingSpecial < 0) and setCount > 8 then
            for k = 0, mysets:get_Count() - 1 do
                if k ~= targetIdx then
                    local donor = mysets:get_Item(k)
                    local dParam = donor._MysetParam
                    if dParam and dParam.IsEmpty == 0 and dParam.MysetName ~= "" then
                        local dIdx = dParam._EquipIndex.Index
                        local dSpecial = dIdx:get_Item(8)
                        if dSpecial and dSpecial >= 0 then
                            local dw = donor._MysetEquipWork:get_Item(8)
                            local tw = works:get_Item(8)
                            tw.Category = dw.Category
                            tw.FreeVal0 = dw.FreeVal0
                            tw.FreeVal1 = dw.FreeVal1
                            tw.GenderType = dw.GenderType
                            tw.IsNone = dw.IsNone
                            tw.InsectEquipId = dw.InsectEquipId
                            tw.InsectId = dw.InsectId
                            CopyIntArray(tw.EquipmentAccessoryIdArray, dw.EquipmentAccessoryIdArray, 3)
                            CopyIntArray(tw.BowgunCustomizeId, dw.BowgunCustomizeId, 4)
                            SetIntAt(indexArr, 8, dSpecial)
                            break
                        end
                    end
                end
            end
        end

        myset._MysetParam.IsEmpty = 0
        pcall(function() myset._MysetParam.MysetName = tostring(plan.name or "Planner") end)
    end)
    if not ok then
        rollbackGenerated()
        if accRollback then accRollback() end
        SetResult(true, T("写入存档时出错：" .. tostring(err), "Error while writing to save: " .. tostring(err)))
        return
    end
    pcall(function()
        local cw = works:get_Item(6)
        local bc = cw.BowgunCustomizeId
        log.info(string.format("[WildsLoadouts] 写入配装护石槽：Category=%s FreeVal0=%s FreeVal1=%s InsectId=%s Bowgun=%s/%s/%s/%s",
            tostring(cw.Category), tostring(cw.FreeVal0), tostring(cw.FreeVal1), tostring(cw.InsectId),
            tostring(GetIntArrayValue(bc, 0)), tostring(GetIntArrayValue(bc, 1)),
            tostring(GetIntArrayValue(bc, 2)), tostring(GetIntArrayValue(bc, 3))))
    end)
    local lines = {}
    lines[#lines + 1] = T(string.format("已写入配装槽 %d「%s」→「%s」", targetIdx + 1, myset._MysetParam.MysetName or "?", plan.name or "方案"),
        string.format("Written to loadout slot %d \"%s\" -> \"%s\"", targetIdx + 1, myset._MysetParam.MysetName or "?", plan.name or "Loadout"))
    if warnings then
        for _, w in ipairs(warnings) do
            lines[#lines + 1] = T("提示：", "Note: ") .. w
        end
    end
    lines[#lines + 1] = T("请按 Esc 关闭菜单，离开帐篷/重新打开装备配装界面查看；随后正常存档即可保留。",
        "Press Esc to close this menu, leave the tent / reopen the equipment loadout screen to verify, then save normally to keep it.")
    SetResult(false, nil, lines)
end

local function ApplyPlan(plan, targetIdx)
    local ok, err = pcall(ApplyPlanInner, plan, targetIdx)
    if not ok then
        SetResult(true, T("写入过程发生 Lua 异常（请先不要保存存档）：" .. tostring(err),
            "Lua error during write (please do NOT save the game yet): " .. tostring(err)))
    end
end

-- UI state
local selectedSlot = 0
local planFiles = {}
local selectedPlan = 0
local scanFilesError = nil

-- 新版 REFramework 推荐用 fs.glob；返回路径相对 reframework/data。
local function scanFilesFs()
    if type(fs) ~= "table" or type(fs.glob) ~= "function" then
        return nil, T("fs.glob 不可用", "fs.glob unavailable")
    end
    local ok, files = pcall(fs.glob, DATA_DIR .. [[\\.*\.json]])
    if not ok or type(files) ~= "table" then
        return nil, tostring(files)
    end
    local names = {}
    for _, p in ipairs(files) do
        if type(p) == "string" then
            local f = p:match("([^\\/]+)$") or p
            if f:lower():match("%.json$") then
                names[#names + 1] = f
            end
        end
    end
    return names
end

-- REFramework 的 Lua 环境可能禁用 io.popen；用 Win32 FindFirstFileW 兜底枚举 JSON。
local function scanFilesFfi()
    local ok, ffi = pcall(require, "ffi")
    if not ok or not ffi then return nil, T("ffi 不可用", "ffi unavailable") end
    local cdefOk = pcall(function()
        ffi.cdef[[
            typedef struct _FILETIME {
                uint32_t dwLowDateTime;
                uint32_t dwHighDateTime;
            } FILETIME;
            typedef struct _WIN32_FIND_DATAW {
                uint32_t dwFileAttributes;
                FILETIME ftCreationTime;
                FILETIME ftLastAccessTime;
                FILETIME ftLastWriteTime;
                uint32_t nFileSizeHigh;
                uint32_t nFileSizeLow;
                uint32_t dwReserved0;
                uint32_t dwReserved1;
                wchar_t cFileName[260];
                wchar_t cAlternateFileName[14];
            } WIN32_FIND_DATAW;
            void* FindFirstFileW(const wchar_t* lpFileName, WIN32_FIND_DATAW* lpFindFileData);
            int FindNextFileW(void* hFindFile, WIN32_FIND_DATAW* lpFindFileData);
            int FindClose(void* hFindFile);
            int MultiByteToWideChar(uint32_t CodePage, uint32_t dwFlags, const char* lpMultiByteStr, int cbMultiByte, wchar_t* lpWideCharStr, int cchWideChar);
            int WideCharToMultiByte(uint32_t CodePage, uint32_t dwFlags, const wchar_t* lpWideCharStr, int cchWideChar, char* lpMultiByteStr, int cbMultiByte, const char* lpDefaultChar, void* lpUsedDefaultChar);
        ]]
    end)
    if not cdefOk then return nil, T("ffi.cdef 初始化失败", "ffi.cdef initialization failed") end

    local loadOk, k32 = pcall(ffi.load, "kernel32")
    if not loadOk or not k32 then return nil, T("kernel32 不可用", "kernel32 unavailable") end

    local function utf8_to_wide(s)
        local n = k32.MultiByteToWideChar(65001, 0, s, -1, nil, 0)
        if n <= 0 then return nil end
        local buf = ffi.new("wchar_t[?]", n)
        k32.MultiByteToWideChar(65001, 0, s, -1, buf, n)
        return buf
    end

    local function wide_to_utf8(w)
        local n = k32.WideCharToMultiByte(65001, 0, w, -1, nil, 0, nil, nil)
        if n <= 0 then return nil end
        local buf = ffi.new("char[?]", n)
        k32.WideCharToMultiByte(65001, 0, w, -1, buf, n, nil, nil)
        return ffi.string(buf)
    end

    local pattern = DATA_DIR_OS .. "\\*.json"
    local wpattern = utf8_to_wide(pattern)
    if not wpattern then return nil, T("路径编码失败", "Path encoding failed") end

    local fd = ffi.new("WIN32_FIND_DATAW[1]")
    local h = k32.FindFirstFileW(wpattern, fd)
    if h == ffi.cast("void*", -1) then
        return {}, T("目录中没有 JSON 或目录不可访问", "No JSON files in the folder, or the folder is inaccessible")
    end

    local entries = {}
    repeat
        local name = wide_to_utf8(fd[0].cFileName)
        local attr = tonumber(fd[0].dwFileAttributes) or 0
        local isDir = math.floor(attr / 16) % 2 == 1
        if name and name ~= "." and name ~= ".." and not isDir and name:lower():match("%.json$") then
            local ft = fd[0].ftLastWriteTime
            entries[#entries + 1] = {
                name = name,
                time = (tonumber(ft.dwHighDateTime) or 0) * 4294967296 + (tonumber(ft.dwLowDateTime) or 0),
            }
        end
    until k32.FindNextFileW(h, fd) == 0
    k32.FindClose(h)

    table.sort(entries, function(a, b) return a.time > b.time end)
    local names = {}
    for _, e in ipairs(entries) do names[#names + 1] = e.name end
    return names
end

local function ScanFiles()
    planFiles = {}
    scanFilesError = nil
    local ioError = nil

    local fsFiles, fsErr = scanFilesFs()
    if fsFiles then
        for _, f in ipairs(fsFiles) do planFiles[#planFiles + 1] = f end
    else
        ioError = fsErr
    end

    if #planFiles == 0 then
        local cmd = 'dir /b /o-d "' .. DATA_DIR_OS .. '\\*.json" 2>nul'
        local ok, pipe = pcall(io.popen, cmd, "r")
        if ok and pipe then
            for line in pipe:lines() do
                local f = string.gsub(line, "\r", "")
                if f ~= "" then planFiles[#planFiles + 1] = f end
            end
            pcall(function() pipe:close() end)
        elseif not ioError then
            ioError = T("io.popen 不可用", "io.popen unavailable")
        end
    end

    if #planFiles == 0 then
        local ffiFiles, ffiErr = scanFilesFfi()
        if ffiFiles then
            for _, f in ipairs(ffiFiles) do planFiles[#planFiles + 1] = f end
        elseif not ioError then
            ioError = ffiErr
        end
    end

    if #planFiles == 0 then
        -- fallback: index.json written by planner's "export all"
        local idxOk, idx = pcall(json.load_file, DATA_DIR .. "\\index.json")
        if idxOk and type(idx) == "table" then
            local list = idx.files or idx
            if type(list) == "table" then
                for _, f in ipairs(list) do
                    if type(f) == "string" then planFiles[#planFiles + 1] = f end
                end
            end
        end
    end

    if #planFiles == 0 then
        scanFilesError = ioError or T("目录为空：" .. DATA_DIR_OS, "Folder is empty: " .. DATA_DIR_OS)
    end
    if selectedPlan > #planFiles then selectedPlan = 0 end
end
pcall(ScanFiles)

local planCache = {}
local function ReadJsonFile(file)
    local rel = DATA_DIR .. "\\" .. file
    if type(fs) == "table" and type(fs.read) == "function" then
        local readOk, text = pcall(fs.read, rel)
        if readOk and type(text) == "string" then
            local decode = json.decode or json.parse
            if decode then
                local decodeOk, data = pcall(decode, text)
                if decodeOk and type(data) == "table" then return data end
            end
        end
    end
    local ok, data = pcall(json.load_file, rel)
    if ok and type(data) == "table" then return data end
    return nil, T("JSON 读取失败：", "Failed to read JSON: ") .. rel
end

local function LoadPlanFile(file)
    local data, err = ReadJsonFile(file)
    if not data then return nil, err end
    return data
end

local slotNamesCache = nil
local slotNamesVersion = 0
local function GetSlotCombo()
    local names = {}
    local mgr = Core.GetSaveDataManager()
    local save = mgr and mgr:getCurrentUserSaveData() or nil
    local equip = GetEquipParam(save)
    local mysets = equip and GetMySets(equip) or nil
    if mysets then
        for i = 0, mysets:get_Count() - 1 do
            local s = mysets:get_Item(i)
            local p = s and s._MysetParam
            local nm = p and p.MysetName or ""
            if p and p.IsEmpty ~= 0 or nm == "" then nm = T("(空)", "(Empty)") end
            names[#names + 1] = string.format("%d. %s", i + 1, nm)
        end
    end
    return names
end

local previewPlan = nil
local previewKey = nil
local boxRevision = 0
local planRevision = 0
local showPreview = true

mod.Menu(function()
    imgui.text(T("荒野配装导入 · Wilds Loadouts v5.0.0", "Wilds Loadouts Manager · v5.0.0"))
    imgui.same_line()
    if imgui.button(uiLang == "zh" and "English" or "中文") then
        uiLang = (uiLang == "zh") and "en" or "zh"
        SaveUiLang()
        planCache = {}
        previewKey = nil
        previewPlan = nil
        pcall(ScanFiles)
        pcall(ScanBox)
        boxRevision = boxRevision + 1
        planRevision = planRevision + 1
    end
    imgui.separator()
    imgui.text_colored(T("免责声明：写入前请自行备份存档。", "Disclaimer: Back up your save before writing."), 0xFF50B4FF)
    imgui.text_colored(T("数据均在游戏正常合法范围内，不提供非法装备；非法装备无法通过本工具校验、会被拒绝写入。但修改存档仍可能违反游戏条款并存在封号风险，使用风险由使用者自行承担。",
        "Data stays within normal in-game limits and no illegal gear is provided; illegal equipment fails validation and cannot be written. Modifying the save may still violate the game's terms and carries a ban risk; use at your own risk."), 0xFF50B4FF)
    imgui.text(T("方案目录：", "Loadout folder: ") .. DATA_DIR_OS)
    if imgui.button(T("重新扫描方案文件", "Rescan loadout files")) then
        pcall(ScanFiles)
        planCache = {}
        planRevision = planRevision + 1
        previewKey = nil
        previewPlan = nil
    end
    imgui.same_line()
    if imgui.button(T("重新扫描装备箱", "Rescan equipment box")) then
        pcall(ScanBox)
        boxRevision = boxRevision + 1
        previewKey = nil
    end
    imgui.text(T("装备箱：", "Equipment box: ") .. tostring(box_scan_info))
    if armor_init_error then
        imgui.text_colored(armor_init_error, 0xFF50B4FF)
    end
    local genChanged, genNew = imgui.checkbox(T("装备箱缺少装备时自动生成（参考 loadout_share）", "Auto-generate missing equipment in the equipment box (like loadout_share)"), allowGenerate)
    if genChanged then
        if type(genNew) == "boolean" then allowGenerate = genNew else allowGenerate = not allowGenerate end
        previewKey = nil
    end
    if allowGenerate then
        imgui.text(T("缺失的武器/固定或随机护石/防具会占用装备箱空位生成；主/副武器与随机护石会优先复制当前装备的同名物品。",
            "Missing weapons, fixed/random charms and armor are created in free equipment box slots; the main/sub weapon and random charms prefer copying an existing same-named item from your current equipment."))
        imgui.text(T("机械/巨戟武器没有同类模板时，会直接在空槽生成基底，再写入方案里的性能、巨戟转化、生产与复原词条。",
            "If no Artian/Gogma template exists, a base weapon is created in a free slot and then given the performance, Gogma conversion, production and restoration rolls from the loadout."))
    end
    local showChanged, showNew = imgui.checkbox(T("选中方案后显示写入预览（只读，不修改存档）", "Show a write preview for the selected loadout (read-only, does not modify the save)"), showPreview)
    if showChanged then
        if type(showNew) == "boolean" then showPreview = showNew else showPreview = not showPreview end
        previewKey = nil
    end

    if #planFiles == 0 then
        imgui.text_colored(scanFilesError or T("没有方案文件", "No loadout files"), 0xFF50B4FF)
        imgui.text(T("请到配装器「方案库」点击「导出Mod / 导出全部Mod」，", "In the loadout planner's Loadout Library, click \"Export Mod / Export All Mods\","))
        imgui.text(T("选择本目录：游戏目录\\", "and choose this folder: game folder\\") .. DATA_DIR_OS)
    else
        local labels = {}
        for i, f in ipairs(planFiles) do
            local data = planCache[f]
            if data == nil then
                local loaded = ReadJsonFile(f)
                data = loaded or false
                planCache[f] = data
            end
            if data then
                labels[#labels + 1] = string.format("%s  [%s]", tostring(data.name or T("未命名", "Unnamed")), f)
            else
                labels[#labels + 1] = T("[无效JSON] ", "[Invalid JSON] ") .. f
            end
        end
        -- REFramework 的 imgui.combo 使用 Lua 1-based 索引；内部方案/槽位仍保持 0-based。
        local changed, idx = imgui.combo(T("方案", "Loadout"), selectedPlan + 1, labels)
        if changed and idx then
            selectedPlan = math.max(0, idx - 1)
            previewKey = nil
        end

        local slotLabels = GetSlotCombo()
        if #slotLabels > 0 then
            local changed2, sidx = imgui.combo(T("目标配装槽", "Target loadout slot"), selectedSlot + 1, slotLabels)
            if changed2 and sidx then
                selectedSlot = math.max(0, sidx - 1)
                previewKey = nil
            end
        else
            imgui.text(T("等待存档载入……", "Waiting for save data..."))
            local slotChanged, newSlot = imgui.slider_int(T("目标槽位(数字，1-140)", "Target slot (number, 1-140)"), selectedSlot, 0, 139)
            if slotChanged then
                selectedSlot = math.max(0, math.floor(tonumber(newSlot) or selectedSlot))
                previewKey = nil
            end
        end

        local selectedFile = planFiles[selectedPlan + 1]
        local canAct = selectedFile and planCache[selectedFile] ~= false
        local previewAllowsWrite = true
        local previewMsg = nil
        if showPreview then
            if canAct then
                local slotLabel = slotLabels[selectedSlot + 1] or T(string.format("槽位 %d", selectedSlot + 1), string.format("Slot %d", selectedSlot + 1))
                local key = table.concat({ tostring(selectedFile), tostring(selectedPlan), tostring(selectedSlot),
                    tostring(allowGenerate), tostring(boxRevision), tostring(planRevision), tostring(uiLang) }, "|")
                if previewKey ~= key or previewPlan == nil then
                    local loaded, lerr = LoadPlanFile(selectedFile)
                    if loaded then
                        planCache[selectedFile] = loaded
                        previewPlan = BuildPlanPreview(loaded, slotLabel)
                    else
                        previewPlan = {
                            lines = { { text = T("错误：", "Error: ") .. tostring(lerr or T("JSON 读取失败", "Failed to read JSON")), kind = "error" } },
                            ok = false, canWrite = false, requiresAutoGen = false,
                        }
                    end
                    previewKey = key
                end
                imgui.separator()
                for _, ln in ipairs(previewPlan.lines or {}) do
                    if ln.kind == "error" then
                        imgui.text_colored(ln.text, 0xFF5A5AFF)
                    elseif ln.kind == "warn" then
                        imgui.text_colored(ln.text, 0xFF50B4FF)
                    else
                        imgui.text(ln.text)
                    end
                end
                imgui.separator()
                if not previewPlan.ok then
                    previewAllowsWrite = false
                    previewMsg = T("预览存在错误，已禁止写入。", "The preview has errors; writing is disabled.")
                elseif previewPlan.requiresAutoGen and not allowGenerate then
                    previewAllowsWrite = false
                    previewMsg = T("有需要生成/改写的物品：请先勾选上方“自动生成”。", "Some items need to be generated/rewritten: enable Auto-generate above first.")
                end
            else
                previewAllowsWrite = false
                imgui.separator()
                imgui.text_colored(T("预览：方案 JSON 读取失败，无法解析。", "Preview: failed to read/parse the loadout JSON."), 0xFF5A5AFF)
            end
        end

        local canWriteNow = canAct and previewAllowsWrite
        if not canWriteNow then imgui.begin_disabled() end
        if imgui.button(T("确认写入目标配装槽", "Write to target loadout slot")) then
            local data, err = LoadPlanFile(selectedFile)
            if not data then
                SetResult(true, err or T("读取方案失败", "Failed to read loadout"))
            else
                ApplyPlan(data, selectedSlot)
            end
            previewKey = nil
            boxRevision = boxRevision + 1
        end
        if not canWriteNow then imgui.end_disabled() end
        if previewMsg then imgui.text_colored(previewMsg, 0xFF50B4FF) end
    end

    imgui.separator()
    imgui.text(T("结果：", "Result:"))
    if lastResult then
        for _, line in ipairs(lastResult.lines) do
            if lastResultIsError then
                imgui.text_colored(line, 0xFF5A5AFF)
            else
                imgui.text(line)
            end
        end
    else
        imgui.text(T("尚未执行。", "Not run yet."))
    end
    imgui.separator()
    imgui.text(T("说明：上方预览只显示将要写入的配装与需要生成的物品，不修改存档；点击“确认写入目标配装槽”才会写入。",
        "Note: the preview above only shows what will be written and which items will be generated; it does not modify your save. Nothing is written until you click \"Write to target loadout slot\"."))
    imgui.text(T("开启自动生成后，缺失的武器/防具/固定或随机护石会自动写入装备箱空位；",
        "With Auto-generate enabled, missing weapons/armor/fixed or random charms are created in free equipment box slots;"))
    imgui.text(T("生成后仍需重新打开装备箱/配装界面让游戏刷新列表。防具等级与装饰品孔以游戏内为准。",
        "after generation, reopen the equipment box / loadout screen so the game refreshes its lists. Armor levels and decoration slots are as shown in game."))
    imgui.text(T("随机护石会按技能码与孔位匹配现有护石；找不到时可按编码生成，也可以手动装备后再导入其他部位。",
        "Random charms are matched to existing charms by skill codes and slots; if none match, one can be generated from the code, or you can equip it manually first and then import the other pieces."))
    imgui.separator()
    imgui.text("作者：@Meliodas哒")
end)
