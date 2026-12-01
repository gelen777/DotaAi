"""База знаний помощника: контр-предметы, сокращения имён героев, таймеры карты.

Всё здесь можно править под текущий патч — это обычные словари Python.
"""

# --- Контр-предметы против вражеских героев -------------------------------
# ключ — внутреннее имя героя без префикса npc_dota_hero_
# значение — список (предмет, почему он помогает)
COUNTERS = {
    "phantom_assassin": [("item_monkey_king_bar", "MKB пробивает уклонение"),
                         ("item_ghost", "Ghost Scepter спасает от критов"),
                         ("item_ward_sentry", "сентри против Blur на карте")],
    "riki": [("item_ward_sentry", "видеть невидимость"), ("item_dust", "пыль в драке"),
             ("item_gem", "Gem — постоянный обзор невидимых")],
    "bounty_hunter": [("item_ward_sentry", "видеть невидимость"), ("item_dust", "пыль в драке")],
    "clinkz": [("item_ward_sentry", "видеть невидимость"), ("item_dust", "пыль в драке"),
               ("item_ghost", "Ghost Scepter от физ. урона")],
    "nyx_assassin": [("item_ward_sentry", "видеть Vendetta"), ("item_dust", "пыль в драке")],
    "templar_assassin": [("item_ward_sentry", "сентри против Meld/ловушек"),
                         ("item_dust", "пыль против Meld")],
    "weaver": [("item_ward_sentry", "видеть Shukuchi"), ("item_orchid", "сайленс не даёт уйти")],
    "slark": [("item_abyssal_blade", "оглушение сквозь Dark Pact"),
              ("item_sheepstick", "Hex — надёжный контроль")],
    "huskar": [("item_spirit_vessel", "режет регенерацию"),
               ("item_heavens_halberd", "Disarm против атак"),
               ("item_eternal_shroud", "магический резист")],
    "necrolyte": [("item_spirit_vessel", "режет лечение"), ("item_eternal_shroud", "маг. резист")],
    "alchemist": [("item_spirit_vessel", "режет регенерацию"),
                  ("item_heavens_halberd", "Disarm")],
    "anti_mage": [("item_orchid", "сайленс против Blink"), ("item_sheepstick", "Hex"),
                  ("item_abyssal_blade", "оглушение")],
    "troll_warlord": [("item_ghost", "Ghost Scepter против Battle Trance"),
                      ("item_heavens_halberd", "Disarm"), ("item_force_staff", "разорвать дистанцию")],
    "ursa": [("item_ghost", "Ghost Scepter"), ("item_force_staff", "отпрыгнуть"),
             ("item_heavens_halberd", "Disarm")],
    "life_stealer": [("item_ghost", "Ghost Scepter"), ("item_heavens_halberd", "Disarm"),
                     ("item_force_staff", "отпрыгнуть")],
    "juggernaut": [("item_ghost", "Ghost Scepter против Omnislash"),
                   ("item_force_staff", "разорвать дистанцию")],
    "sniper": [("item_blink", "быстро запрыгнуть"), ("item_force_staff", "сократить дистанцию"),
               ("item_ward_observer", "обзор, чтобы найти его")],
    "drow_ranger": [("item_blink", "запрыгнуть"), ("item_ghost", "Ghost Scepter")],
    "axe": [("item_force_staff", "выдернуть союзника из Call"),
            ("item_cyclone", "Eul — уйти от прыжка")],
    "legion_commander": [("item_sphere", "Linken's блокирует Duel"),
                         ("item_lotus_orb", "Lotus Orb на союзника")],
    "doom_bringer": [("item_sphere", "Linken's блокирует Doom"), ("item_lotus_orb", "Lotus Orb")],
    "lion": [("item_black_king_bar", "BKB от контроля"), ("item_sphere", "Linken's")],
    "lina": [("item_black_king_bar", "BKB от бурста"), ("item_sphere", "Linken's от ульты")],
    "zuus": [("item_pipe", "Pipe против маг. урона"), ("item_black_king_bar", "BKB")],
    "skywrath_mage": [("item_black_king_bar", "BKB"), ("item_pipe", "Pipe"),
                      ("item_orchid", "сайленс")],
    "storm_spirit": [("item_orchid", "сайленс против Ball Lightning"),
                     ("item_sheepstick", "Hex")],
    "queenofpain": [("item_orchid", "сайленс против Blink"), ("item_sheepstick", "Hex")],
    "ember_spirit": [("item_orchid", "сайленс"), ("item_sheepstick", "Hex")],
    "puck": [("item_orchid", "сайленс"), ("item_sheepstick", "Hex")],
    "invoker": [("item_black_king_bar", "BKB"), ("item_pipe", "Pipe"), ("item_orchid", "сайленс")],
    "tinker": [("item_orchid", "сайленс"), ("item_sheepstick", "Hex"), ("item_pipe", "Pipe")],
    "faceless_void": [("item_force_staff", "держать дистанцию"),
                      ("item_aeon_disk", "Aeon Disk от бурста")],
    "phantom_lancer": [("item_mjollnir", "цепная молния по иллюзиям"),
                       ("item_bfury", "сплэш по иллюзиям"), ("item_shivas_guard", "АоЕ урон")],
    "naga_siren": [("item_mjollnir", "по иллюзиям"), ("item_bfury", "сплэш"),
                   ("item_shivas_guard", "АоЕ урон")],
    "chaos_knight": [("item_ghost", "Ghost Scepter"), ("item_heavens_halberd", "Disarm"),
                     ("item_crimson_guard", "блок урона иллюзий")],
    "meepo": [("item_bfury", "сплэш по клонам"), ("item_shivas_guard", "АоЕ урон"),
              ("item_mjollnir", "цепная молния")],
    "broodmother": [("item_bfury", "сплэш по паукам"), ("item_mjollnir", "молния по паукам")],
    "bristleback": [("item_silver_edge", "Break отключает Bristleback"),
                    ("item_spirit_vessel", "режет регенерацию")],
    "spectre": [("item_silver_edge", "Break отключает Dispersion")],
    "windrunner": [("item_monkey_king_bar", "MKB против Windrun")],
    "pudge": [("item_force_staff", "выдернуть союзника"), ("item_glimmer_cape", "спасти союзника")],
    "earthshaker": [("item_black_king_bar", "BKB от контроля"), ("item_force_staff", "раздвинуться")],
    "medusa": [("item_diffusal_blade", "жжёт ману = её щит")],
    "skeleton_king": [("item_diffusal_blade", "без маны нет Reincarnation"),
                      ("item_spirit_vessel", "режет лечение")],
}

# --- Короткие и русские названия ------------------------------------------
ALIASES = {
    "am": "anti_mage", "антимаг": "anti_mage", "pa": "phantom_assassin", "фантомка": "phantom_assassin",
    "sf": "nevermore", "сф": "nevermore", "шадоу финд": "nevermore", "shadow fiend": "nevermore",
    "qop": "queenofpain", "квопа": "queenofpain", "queen of pain": "queenofpain",
    "zeus": "zuus", "зевс": "zuus", "od": "obsidian_destroyer", "outworld destroyer": "obsidian_destroyer",
    "np": "furion", "natures prophet": "furion", "nature's prophet": "furion", "фурион": "furion",
    "wk": "skeleton_king", "wraith king": "skeleton_king", "ls": "life_stealer", "lifestealer": "life_stealer",
    "wr": "windrunner", "windranger": "windrunner", "ck": "chaos_knight", "tb": "terrorblade",
    "es": "earthshaker", "ta": "templar_assassin", "cm": "crystal_maiden", "кмка": "crystal_maiden",
    "ns": "night_stalker", "kotl": "keeper_of_the_light", "ss": "shadow_shaman", "sk": "sand_king",
    "tw": "tusk", "clock": "rattletrap", "clockwerk": "rattletrap", "timber": "shredder",
    "timbersaw": "shredder", "io": "wisp", "doom": "doom_bringer", "magnus": "magnataur",
    "necro": "necrolyte", "necrophos": "necrolyte", "underlord": "abyssal_underlord",
    "bh": "bounty_hunter", "bb": "bristleback", "pl": "phantom_lancer", "naga": "naga_siren",
    "storm": "storm_spirit", "ember": "ember_spirit", "void": "faceless_void", "войд": "faceless_void",
    "легион": "legion_commander", "lc": "legion_commander", "пудж": "pudge", "акс": "axe",
    "снайпер": "sniper", "дров": "drow_ranger", "drow": "drow_ranger", "урса": "ursa", "сларк": "slark",
    "рики": "riki", "хускар": "huskar", "лион": "lion", "лина": "lina", "инвокер": "invoker",
    "тинкер": "tinker", "пак": "puck", "мипо": "meepo", "медуза": "medusa", "джагер": "juggernaut",
    "jugg": "juggernaut", "troll": "troll_warlord", "тролль": "troll_warlord", "alch": "alchemist",
    "алхимик": "alchemist", "sky": "skywrath_mage", "скай": "skywrath_mage", "spectre": "spectre",
    "спектра": "spectre", "brood": "broodmother", "бруда": "broodmother", "nyx": "nyx_assassin",
    "клинкз": "clinkz", "вивер": "weaver", "веавер": "weaver",
}

# --- Таймеры карты (секунды игрового времени) -----------------------------
# (название, первое появление, интервал). Меняются от патча к патчу — правьте в config.json.
DEFAULT_TIMERS = [
    ("Баунти-руны", 0, 180),
    ("Пауэр-руна", 360, 120),
    ("Руны мудрости", 420, 420),
    ("Лотосы", 180, 180),
]

# расходники, которые не стоит предлагать как «следующую вещь» в мидгейме
CONSUMABLES = {
    "tango", "flask", "clarity", "ward_observer", "ward_sentry", "tpscroll", "smoke_of_deceit",
    "dust", "enchanted_mango", "faerie_fire", "branches", "blood_grenade", "ward_dispenser",
    "tome_of_knowledge", "cheese", "aegis", "refresher_shard",
}


def prettify(internal: str) -> str:
    """npc_dota_hero_phantom_assassin -> Phantom Assassin; item_black_king_bar -> Black King Bar"""
    for p in ("npc_dota_hero_", "item_"):
        if internal.startswith(p):
            internal = internal[len(p):]
    return internal.replace("_", " ").title()
