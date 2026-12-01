----------------------------------------------------------------------------
-- ИИ-бот для лобби: умная закупка предметов.
-- Работает поверх стандартного ИИ Valve (движение, драки, способности),
-- заменяя только логику покупок на сборки из bots/builds.lua.
--
-- Включение: Лобби → Настройки → Bots → "Local Dev Script" (для Radiant и/или Dire).
-- Выключение: выбрать "Default Bots".
----------------------------------------------------------------------------

local Builds = require(GetScriptDirectory() .. "/builds")

local state = {}   -- по PlayerID: { queue = {...}, fails = 0 }

-- раскладываем сборный предмет на компоненты (рецепты тоже покупаются как компоненты)
local function Expand(item, out)
	local comps = GetItemComponents(item)
	if comps == nil or #comps == 0 or comps[1] == nil or #comps[1] == 0 then
		table.insert(out, item)
		return
	end
	for _, c in ipairs(comps[1]) do
		Expand(c, out)
	end
end

local function HasItem(bot, name)
	for i = 0, 15 do
		local it = bot:GetItemInSlot(i)
		if it ~= nil and it:GetName() == name then return true end
	end
	return false
end

local function BuildFor(bot)
	local name = bot:GetUnitName()
	if Builds.heroes[name] ~= nil then return Builds.heroes[name] end
	local attr = bot:GetPrimaryAttribute()
	if attr == ATTRIBUTE_AGILITY then return Builds.agility end
	if attr == ATTRIBUTE_INTELLECT then return Builds.intellect end
	return Builds.strength
end

local function Init(bot)
	local q = {}
	for _, item in ipairs(BuildFor(bot)) do
		if not HasItem(bot, item) then Expand(item, q) end
	end
	return { queue = q, fails = 0 }
end

function ItemPurchaseThink()
	local bot = GetBot()
	if bot == nil or bot:IsIllusion() then return end

	local id = bot:GetPlayerID()
	if state[id] == nil then state[id] = Init(bot) end
	local s = state[id]
	if #s.queue == 0 then return end

	local nextItem = s.queue[1]
	local cost = GetItemCost(nextItem)
	bot:SetNextItemPurchaseValue(cost)
	if bot:GetGold() < cost then return end

	local result = bot:ActionImmediate_PurchaseItem(nextItem)
	if result == PURCHASE_ITEM_SUCCESS then
		table.remove(s.queue, 1)
		s.fails = 0
	else
		-- не удалось (секретная лавка, предмет недоступен и т.п.) — отложить в конец очереди
		s.fails = s.fails + 1
		if s.fails > 30 then
			table.remove(s.queue, 1)
			table.insert(s.queue, nextItem)
			s.fails = 0
		end
	end
end
