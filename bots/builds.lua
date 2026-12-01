----------------------------------------------------------------------------
-- Сборки для ИИ-бота. Правьте как хотите: порядок = порядок покупки.
-- Имена предметов — внутренние (item_...). Сборные предметы бот сам
-- раскладывает на компоненты.
----------------------------------------------------------------------------
local Builds = {}

Builds.agility = {
	"item_tango", "item_flask", "item_quelling_blade", "item_branches",
	"item_magic_wand", "item_power_treads", "item_maelstrom",
	"item_black_king_bar", "item_manta", "item_butterfly", "item_satanic",
}

Builds.strength = {
	"item_tango", "item_flask", "item_quelling_blade",
	"item_magic_wand", "item_phase_boots", "item_blink",
	"item_black_king_bar", "item_heart", "item_assault",
}

Builds.intellect = {
	"item_tango", "item_flask", "item_clarity",
	"item_magic_wand", "item_arcane_boots", "item_glimmer_cape",
	"item_force_staff", "item_aether_lens", "item_sheepstick",
}

-- Отдельные сборки для конкретных героев (ключ — npc_dota_hero_...)
Builds.heroes = {
	npc_dota_hero_phantom_assassin = {
		"item_tango", "item_flask", "item_quelling_blade", "item_magic_wand",
		"item_power_treads", "item_bfury", "item_black_king_bar",
		"item_desolator", "item_satanic", "item_abyssal_blade",
	},
	npc_dota_hero_sniper = {
		"item_tango", "item_flask", "item_branches", "item_magic_wand",
		"item_power_treads", "item_maelstrom", "item_dragon_lance",
		"item_black_king_bar", "item_monkey_king_bar", "item_satanic",
	},
	npc_dota_hero_axe = {
		"item_tango", "item_flask", "item_quelling_blade", "item_magic_wand",
		"item_phase_boots", "item_blink", "item_blade_mail",
		"item_black_king_bar", "item_heart",
	},
	npc_dota_hero_lina = {
		"item_tango", "item_flask", "item_clarity", "item_magic_wand",
		"item_power_treads", "item_maelstrom", "item_black_king_bar",
		"item_ultimate_scepter", "item_greater_crit",
	},
}

return Builds
