-- Mock harness for WildsLoadoutsManager native-ID paths. Run: lua native_mod_mock.lua <mod.lua>
local mod_path = arg[1]
local f = assert(io.open(mod_path, "r")); local src = f:read("*a"); f:close()
local function arr(init)
  local t = {}; for i,v in ipairs(init or {}) do t[i-1] = v end
  return setmetatable({}, {__index=function(_,k) if k=="get_Item" or k=="set_Item" then return function(self,a,b) if k=="get_Item" then return t[a] else t[a]=b end end end return t[k] end, __newindex=function(_,k,v) t[k]=v end})
end
local function work(o)
  o = o or {}
  o.EquipmentAccessoryIdArray = o.EquipmentAccessoryIdArray or arr({-1,-1,-1})
  o.BowgunCustomizeId = o.BowgunCustomizeId or arr({-1,-1,-1,-1})
  return o
end
local function computeWeaponName(w)
  if w._MockWeaponName then return w._MockWeaponName end
  return "Weapon_"..tostring(w.FreeVal0).."_"..tostring(w.FreeVal1)
end
local function computeArmorName(w)
  if w.Category_Gender == 141 then return nil end
  return "Armor_"..tostring(w.FreeVal0).."_"..tostring(w.FreeVal1).."_"..tostring(w.Category_Gender or 0)
end
local function computeCharmName(w)
  if w.Category_Gender == 141 then return nil end
  if w._MockCharmName then return w._MockCharmName end
  if (tonumber(w.FreeVal0) or 0) >= 189 then
    local a = w.BowgunCustomizeId:get_Item(0) or -1; local b = w.BowgunCustomizeId:get_Item(1) or -1; local c = w.BowgunCustomizeId:get_Item(2) or -1; local d = w.BowgunCustomizeId:get_Item(3) or -1
    if a <= 0 then return "English Fixed Charm "..tostring(w.FreeVal0).." L"..tostring(w.FreeVal1) end
    return "English Random Charm "..tostring(w.FreeVal0).." "..tostring(a).."/"..tostring(b).."/"..tostring(c).."/"..tostring(d)
  end
  return "English Fixed Charm "..tostring(w.FreeVal0).." L"..tostring(w.FreeVal1)
end
local function makeMethodCaller(cls, sign)
  return { call = function(_, ctx, x, y)
    if cls == "app.WeaponUtil" then return { _Name = computeWeaponName(x) } end
    if cls == "app.ArmorUtil" then return { _Name = computeArmorName(x) } end
    if cls == "app.AmuletUtil" then return { _Name = computeCharmName(x) } end
    if cls == "app.ArtianUtil" then
      if sign and sign:find("BONUS_ID",1,true) then return "Bonus_"..tostring(x) end
      return "Name_"..tostring(x)
    end
    return nil
  end }
end

-- Mock save data
local items = {}
local function add_item(o) o = work(o); items[#items+1] = o; return o end
local mainWeapon = add_item({ Category=1, Category_Gender=0, FreeVal0=13, FreeVal1=700, _MockWeaponName="English Twin Blades A", FreeVal2=0, FreeVal5=0 })
for p=0,4 do add_item({ Category=0, Category_Gender=0, FreeVal0=1, FreeVal1=p, FreeVal2=10, FreeVal5=0 }) end
local fixedCharm = add_item({ Category=2, Category_Gender=21, FreeVal0=192, FreeVal1=1 })
local freeSlot = add_item({ Category=-1, Category_Gender=141 })
local box = { get_Count=function() return #items end, get_Item=function(_,i) return items[i+1] end }
local equip = {
  _EquipBox = box,
  _EquipIndex = { Index = arr({-1,-1,-1,-1,-1,-1,-1,-1}) },
  _EquipMySet = {},
}
local save = { get_Equip=function() return equip end, _CharacterEdit_Hunter={GenderIdentity=0} }
local saveMgr = { getCurrentUserSaveData=function() return save end }

-- Mock VariousDataManager tables
local perfRows = {
  { _Index=28, get_PerformanceType=function() return 29 end, get_BonusId=function() return 1 end, _Name="Fire Attack EX" },
}
local skillRows = {
  { get_SeriesSkillId=function() return 206 end, get_GroupSkillId=function() return 197 end, get_ArtianSkillType=function() return 91 end },
}
local weaponRows = {
  { _Name="English Twin Blades A", _TwinSword=700, _Critical=-10 },
  { _Name="English Gogma TwinBlade ATK", _TwinSword=701, _Critical=-10 },
  { _Name="English Gogma TwinBlade AFF", _TwinSword=702, _Critical=15 },
  { _Name="English Gogma TwinBlade ELE", _TwinSword=703, _Critical=0 },
}
local function wtable(rows) return { _Values = rows } end
local ed = { _WeaponTwinSword = wtable(weaponRows), _ArtianDataSetting = {
  _PerformanceData = wtable(perfRows), _ArtianSkillGroup = wtable(skillRows),
}}
local mgr = { _Setting = { _EquipDatas = ed,
  _RandomAmuletLotSkillTable = wtable({ { _SkillType=3, _SkillLv=1, _SkillPt=1 }, { _SkillType=1, _SkillLv=1, _SkillPt=1 }, { _SkillType=30, _SkillLv=1, _SkillPt=1 } }),
  _RandomAmuletAccSlot = wtable({ { _SlotType01=0, _SlotLevel01=1, _SlotLevel02=1, _SlotLevel03=1, _SlotPt=1 } }),
  _RandomAmuletPtTable = wtable({ { _AmuletType=192, _SkillPt_01=1, _SkillPt_02=1, _SkillPt_03=1, _SlotPt=1 } }),
} }

local Core = {
  NewMod=function() return { EnableCJKFont=function() end, Menu=function() end } end,
  TypeMethod=function(cls, sign) return makeMethodCaller(cls, sign) end,
  GetLocalizedText=function(s) return s end,
  GetSkillName=function(id) return "Skill"..tostring(id) end,
  FixedToEnum=function(_, v) return v end,
  EnumToFixed=function(_, v) return v end,
  GetVariousDataManager=function() return mgr end,
  GetSaveDataManager=function() return saveMgr end,
  ForEach=function(tbl, cb) if type(tbl)=="table" then for _,v in pairs(tbl) do cb(v) end end end,
}
local sdk = { find_type_definition=function(name)
  if name == "app.EquipDef.ACCESSORY_ID" then return { get_field=function() return { get_data=function() return 400 end } end } end
  if name == "app.EquipDef" then return { get_method=function() return { call=function(_, _, id) return "DecoName_"..tostring(id) end } end } end
  if name == "app.WeaponUtil" then return { get_method=function() return makeMethodCaller("app.WeaponUtil", "") end } end
  if name == "app.ArmorUtil" then return { get_methods=function() return { get_size=function() return 0 end, get_element=function() return nil end } end } end
  return nil
end }
local env = setmetatable({
  require=function(n) if n=="_CatLib" then return Core elseif n=="_CatLib.const" then return { WeaponType={ Bow=1, ChargeBlade=2, Gunlance=3, Hammer=4, HeavyBowgun=5, Lance=6, LightBowgun=7, GreatSword=8, InsectGlaive=9, SwordShield=10, SwitchAxe=11, LongSword=12, DualBlades=13, HuntingHorn=14 } } end return {} end,
  json={ decode=function() end, encode=function() end }, imgui={}, log={ info=function() end, error=function() end, warn=function() end },
  sdk=sdk, reframework={}, re={},
}, { __index=_G })
env._G = env
local hook = "\nreturn { NativeIdKey=NativeIdKey, BuildArtianFields=BuildArtianFields, LookupWeaponForGenerate=LookupWeaponForGenerate, ResolveDecoId=ResolveDecoId, BuildCharmCodes=BuildCharmCodes, FixSubWeaponElementDecos=FixSubWeaponElementDecos, WeaponElementKey=WeaponElementKey, ScanBox=ScanBox, ResolvePlan=ResolvePlan, EnsureArtianTables=EnsureArtianTables, InitDecoMap=InitDecoMap, InitWeaponCatalog=InitWeaponCatalog, DECO_RULES_BY_ID=DECO_RULES_BY_ID, BoxIndex=function() return BoxIndex end, ApplyArtianSpec=ApplyArtianSpec, BuildDefaultSubWeaponPiece=BuildDefaultSubWeaponPiece, LookupArmorForGenerate=LookupArmorForGenerate, LookupCharmForGenerateById=LookupCharmForGenerateById, CreateBoxEntry=CreateBoxEntry }\n"
local chunk, err = load(src .. hook, "@WildsLoadoutsManager.lua", "t", env)
assert(chunk, err)
local M = chunk()
print("loaded ok")
assert(M.NativeIdKey(13, 700) == "13:700", "NativeIdKey")
assert(M.InitDecoMap(), "InitDecoMap")
assert(M.InitWeaponCatalog(), "InitWeaponCatalog")
-- print deco rules for sample ids
for _, id in ipairs({2,206,7,6,190,84}) do local r=M.DECO_RULES_BY_ID[id]; print("rule",id, r and (r.kind..":L"..tostring(r.level)) or "nil") end
-- Artian numeric-only (English game has no Chinese names matching)
assert(M.EnsureArtianTables(), "EnsureArtianTables")
local af, ae = M.BuildArtianFields({ performanceType=29, artianSkillType=91, productionIds={1,1,1}, reinforcementIds={15,15,16,10,13} })
assert(af, tostring(ae))
assert(af.fixedPerf == 29, "fixedPerf"); assert(af.skillId == 91, "skillId")
print("BuildArtianFields ok", af.bonusCreating, af.bonusGrinding, af.grindingNum)
-- Lookup weapon by native id even with English/no Chinese name
local info = M.LookupWeaponForGenerate("", nil, 13, nil, false, 700)
assert(info and info.weaponId == 700 and info.name == "English Twin Blades A", "lookup native weapon")
print("LookupWeaponForGenerate ok", info.name, info.weaponId)
assert(M.ScanBox(), "ScanBox")
print("ScanBox ok weapon", #(M.BoxIndex().weaponsById["13:700"] or {}), "armor", #(M.BoxIndex().armorsById["1:0"] or {}))
-- Resolve ID-only plan with English names
local plan = {
  format="wilds-mod-loadout-1", subWeapon=false,
  weapon={ slotIndex=0, name="English Twin Blades A", weaponType="Dual Blades", weaponTypeId=13, nativeId=700, rarity=8, slots={3,3,3}, decos={}, decoIds={} },
  armor={
    { slotIndex=1, name="Armor_1_0_0", nativeSeriesId=1, nativePartId=0, rarity=8 },
    { slotIndex=2, name="Armor_1_1_0", nativeSeriesId=1, nativePartId=1, rarity=8 },
    { slotIndex=3, name="Armor_1_2_0", nativeSeriesId=1, nativePartId=2, rarity=8 },
    { slotIndex=4, name="Armor_1_3_0", nativeSeriesId=1, nativePartId=3, rarity=8 },
    { slotIndex=5, name="Armor_1_4_0", nativeSeriesId=1, nativePartId=4, rarity=8 },
  },
  charm={ slotIndex=6, name="English Fixed Charm 192 L1", nativeTypeId=192, nativeLevel=1 },
}
local res, errs, warns = M.ResolvePlan(plan, true)
if not res then for _,e in ipairs(errs or {}) do print("ERR", e) end error("ResolvePlan failed") end
print("ResolvePlan ok", res.weapon.name, res.weapon.boxIdx, res.armor[1].name, res.charm.name, #warns)
-- Also test no names at all except native ids
local plan2 = {
  format="wilds-mod-loadout-1", subWeapon=false,
  weapon={ slotIndex=0, weaponTypeId=13, nativeId=700, slots={3,3,3}, decoIds={} },
  armor={
    { slotIndex=1, nativeSeriesId=1, nativePartId=0 }, { slotIndex=2, nativeSeriesId=1, nativePartId=1 },
    { slotIndex=3, nativeSeriesId=1, nativePartId=2 }, { slotIndex=4, nativeSeriesId=1, nativePartId=3 },
    { slotIndex=5, nativeSeriesId=1, nativePartId=4 },
  },
  charm={ slotIndex=6, nativeTypeId=192, nativeLevel=1 },
}
local res2, errs2 = M.ResolvePlan(plan2, true)
if not res2 then for _,e in ipairs(errs2 or {}) do print("ERR2", e) end error("ResolvePlan ID-only failed") end
print("ResolvePlan ID-only ok", res2.weapon.name, res2.armor[1].name, res2.charm.name)
-- Wrong/nonexistent native deco ID must error
local planBad = { format="wilds-mod-loadout-1", subWeapon=false, weapon={ slotIndex=0, weaponTypeId=13, nativeId=700, slots={3,3,3}, decoIds={99999} }, armor=plan.armor, charm=plan.charm }
local rb, eb = M.ResolvePlan(planBad, true)
assert(rb == nil and #eb > 0, "bad deco id should error")
print("bad deco rejected:", eb[1])

-- Native deco IDs round-trip and rule checks (no Chinese names in game UI)
local planD = {
  format="wilds-mod-loadout-1", subWeapon=false,
  weapon={ slotIndex=0, weaponTypeId=13, nativeId=700, slots={3,3,3}, decoIds={2,206,7} },
  armor={
    { slotIndex=1, nativeSeriesId=1, nativePartId=0, decoIds={190} }, { slotIndex=2, nativeSeriesId=1, nativePartId=1, decoIds={84} },
    { slotIndex=3, nativeSeriesId=1, nativePartId=2 }, { slotIndex=4, nativeSeriesId=1, nativePartId=3 }, { slotIndex=5, nativeSeriesId=1, nativePartId=4 },
  },
  charm={ slotIndex=6, nativeTypeId=192, nativeLevel=1 },
}
local rd, edd = M.ResolvePlan(planD, true)
if not rd then for _,e in ipairs(edd or {}) do print("ERRD", e) end error("ResolvePlan with native decos failed") end
assert(rd.weapon.decoIds[1]==2 and rd.weapon.decoIds[2]==206 and rd.weapon.decoIds[3]==7, "weapon deco ids")
assert(rd.armor[1].decoIds[1]==190 and rd.armor[2].decoIds[1]==84, "armor deco ids")
assert(rd.weapon.decoNames[1]=="DecoName_2", "localized deco name from native id")
print("native deco IDs ok", rd.weapon.decoNames[1], rd.armor[1].decoNames[1])
-- Wrong decoration kind must still be rejected by native ID
local planBadKind = { format="wilds-mod-loadout-1", subWeapon=false, weapon={ slotIndex=0, weaponTypeId=13, nativeId=700, slots={3,3,3}, decoIds={190} }, armor=plan.armor, charm=plan.charm }
local rk, ek = M.ResolvePlan(planBadKind, true)
assert(rk == nil and #ek > 0 and tostring(ek[1]):find("只能装",1,true), "wrong kind deco must error")
print("wrong-kind deco rejected:", ek[1])
-- Native Artian fields with English-only game UI
local aw = work({ Category=1, Category_Gender=0, FreeVal0=13, FreeVal1=703 })
local spec = { performanceType=29, artianSkillType=91, productionIds={1,1,1}, reinforcementIds={15,15,16,10,13}, elementKey="fire", groupSkillId=206, seriesSkillId=197 }
local okA, aerrA = M.ApplyArtianSpec(aw, spec, "", 13, 703)
assert(okA, tostring(aerrA))
assert(aw.FreeVal0==13 and aw.FreeVal1==703 and aw.FreeVal2==29 and aw.FreeVal5==1, "apply artian native")
print("ApplyArtianSpec native ok", aw.FreeVal2, aw.BonusByCreating, aw.BonusByGrinding, aw.GrindingNum)
-- element swap by native IDs: main fire jewel id 15 copied to water sub must become water id 18
local sub = { artian={ elementKey="water", performanceType=24 }, decos={ "火炎珠【1】", "流水珠【1】" }, decoIds={ 15, 18 }, slots={3,3,3} }
local fixed = M.FixSubWeaponElementDecos(sub)
assert(fixed.decoIds[1]==18, "15->18 water") -- id 15 is fire; target water map fire15=18
assert(fixed.decos[1]=="DecoName_18", "localized name updated")
print("FixSubWeaponElementDecos ok", fixed.decoIds[1], fixed.decos[1])
-- Element key from numeric performance type only (no Chinese performance string)
assert(M.WeaponElementKey({artian={performanceType=24}}) == "water", "element key numeric")
print("WeaponElementKey numeric ok")
-- Charm skillRefs use native IDs and localize-independent validation
local codes, cerr = M.BuildCharmCodes({ skillRefs={ {id=3, level=1}, {id=1, level=1}, {id=30, level=1} }, slotCode="1111", random=true, custom=true }, 192)
if not codes then print("CHARM ERR", cerr) end
assert(codes and #codes==4 and codes[4]==1111, "charm codes")
local vals = { codes[1], codes[2], codes[3] }; table.sort(vals)
assert(vals[3]==1030 and vals[2]==1003 and vals[1]==1001, "charm skill codes "..table.concat(vals,","))
print("BuildCharmCodes skillRefs ok", table.concat(codes,","))
-- Armor generate by ID even though probe returns English name, input name is localized differently/absent
local ai = M.LookupArmorForGenerate("", 1, 0, 0, true)
assert(ai and ai.series==1 and ai.part==0 and ai.name:find("Armor_1_0_0",1,true), "armor by id")
print("LookupArmorForGenerate ID ok", ai.name)
local ci = M.LookupCharmForGenerateById(192, 1)
assert(ci and ci.typeId==192 and ci.level==1 and ci.name:find("192",1,true), "charm by id")
print("LookupCharmForGenerateById ok", ci.name)
-- CreateBoxEntry must accept localized English name even when data.name is Chinese (old bug rolled back)
local idxGen, genErr = M.CreateBoxEntry("armor", { name="中文防具名", series=1, part=0, catGender=0, rarity=8, maxUpgrade=false })
assert(idxGen ~= nil, "CreateBoxEntry armor failed: "..tostring(genErr))
local generated = items[idxGen+1]
print("generated fields", idxGen, generated.FreeVal0, generated.FreeVal1, generated.Category, generated.Category_Gender)
print("CreateBoxEntry localized-name mismatch ok -> slot", idxGen+1, computeArmorName(generated))
print("ALL MOCK TESTS PASSED")

