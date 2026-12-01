"""Встроенный советник: работает без ключа и без интернета-ИИ.

Смотрит на ваш матч (время, фарм, смерти, предметы, золото) и на героев противника
и выдаёт 3–5 самых важных советов на ближайшие минуты.
"""
from engine import fmt_time

INVIS = {"riki", "bounty_hunter", "clinkz", "nyx_assassin", "weaver", "templar_assassin",
         "mirana", "invoker", "treant", "sand_king", "broodmother", "slark"}
MAGIC = {"lina", "lion", "zuus", "skywrath_mage", "leshrac", "lich", "queenofpain", "tinker",
         "necrolyte", "invoker", "storm_spirit", "puck", "death_prophet", "jakiro", "pugna"}
HEAL = {"huskar", "necrolyte", "alchemist", "omniknight", "dazzle", "oracle", "abaddon",
        "life_stealer", "morphling", "troll_warlord", "wisp", "chen", "warlock"}
ILLUSION = {"phantom_lancer", "naga_siren", "chaos_knight", "terrorblade", "meepo",
            "broodmother", "spectre"}
BURST_PHYS = {"phantom_assassin", "juggernaut", "ursa", "troll_warlord", "sven",
              "lycan", "slark", "faceless_void", "life_stealer"}
CONTROL = {"lion", "shadow_shaman", "axe", "legion_commander", "enigma", "magnataur",
           "earthshaker", "tidehunter", "bane", "faceless_void", "doom_bringer", "sand_king"}


ICON_WORDS = [("свиток телепорта", "tpscroll"), ("сентри", "ward_sentry"), ("Spirit Vessel", "spirit_vessel"),
              ("BKB", "black_king_bar"), ("Mjollnir", "mjollnir"), ("Ghost Scepter", "ghost"),
              ("Aegis", "aegis"), ("Pipe", "pipe")]


def _with_icon(text):
    """Если совет про конкретный предмет — показываем его картинку."""
    for word, key in ICON_WORDS:
        if word in text:
            return (key, text)
    return text


def _has(owned, *keys):
    return any(k in owned for k in keys)


def advise(adv) -> list:
    st = adv.state or {}
    m, p, h = st.get("map") or {}, st.get("player") or {}, st.get("hero") or {}
    if not h.get("name"):
        return ["Зайдите в матч — советы появятся, когда игра начнёт передавать данные."]
    clock = m.get("clock_time", 0)
    minute = max(clock, 0) // 60
    gold, gpm = p.get("gold", 0), p.get("gpm", 0)
    k, d, a = p.get("kills", 0), p.get("deaths", 0), p.get("assists", 0)
    lh = p.get("last_hits")
    owned, has_tp = adv._inventory()
    enemies = set(adv.enemies)
    roles = adv.od.hero_roles(adv.my_hero) if adv.my_hero else []
    core = "Carry" in roles or not roles or "Support" not in roles
    tips = []  # (приоритет, текст) — чем меньше число, тем важнее

    # --- выживание ---
    if h.get("alive") is False and minute >= 25:
        bb = h.get("buyback_cost", 0)
        if gold >= bb and h.get("buyback_cooldown", 0) == 0:
            tips.append((0, f"Мёртв на {fmt_time(clock)}: выкупайся, только если идёт драка за базу или Рошана"))
    if d >= 3 and d > k + a // 2:
        tips.append((1, f"Много смертей ({k}/{d}/{a}): держись ближе к команде, не ходи один без обзора"))
    if clock > 0 and not has_tp:
        tips.append((1, "Купи свиток телепорта — без него не успеешь на защиту и в драки"))

    # --- фарм ---
    if core and lh is not None and 8 <= minute <= 15 and lh < minute * 5:
        tips.append((2, f"Мало добиваний ({lh} к {minute} мин): цель ~{minute * 6}. "
                        "Не пропускай пачки крипов, фарми лес между волнами"))
    elif core and minute >= 12 and gpm and gpm < 400:
        tips.append((2, f"GPM {gpm} — низкий для кора. Фарми дальние линии и лес, в драки — по таймингам"))
    if gold >= 2500 and h.get("alive") is not False:
        tips.append((2, f"У тебя {gold} золота — не копи, превращай в предмет (смерть заберёт часть)"))

    # --- против врагов ---
    if enemies & INVIS and not _has(owned, "ward_sentry", "dust", "gem"):
        names = ", ".join(adv.od.hero_name(e) for e in enemies & INVIS)
        tips.append((1, f"Невидимые у врага ({names}): носи сентри или пыль, иначе тебя будут ловить"))
    if len(enemies & MAGIC) >= 2 and not _has(owned, "black_king_bar", "pipe", "eternal_shroud"):
        tips.append((2, "У врага много магического урона — подумай о BKB (кор) или Pipe/Eternal Shroud"))
    if enemies & HEAL and not _has(owned, "spirit_vessel", "eye_of_skadi", "shivas_guard"):
        names = ", ".join(adv.od.hero_name(e) for e in enemies & HEAL)
        tips.append((2, f"Сильное лечение у {names}: Spirit Vessel или Skadi/Shiva's срежут хил"))
    if enemies & ILLUSION and not _has(owned, "mjollnir", "bfury", "shivas_guard", "radiance"):
        tips.append((3, "Иллюзии/клоны у врага: нужен урон по площади (Mjollnir, Battle Fury, Shiva's)"))
    if len(enemies & BURST_PHYS) >= 2 and not _has(owned, "ghost", "blade_mail", "assault", "shivas_guard"):
        tips.append((3, "Много физ. урона у врага: Ghost Scepter / Blade Mail / броня спасут в драке"))
    if len(enemies & CONTROL) >= 2 and core and not _has(owned, "black_king_bar") and minute >= 15:
        tips.append((1, "У врага много контроля — BKB становится обязательным предметом"))

    # --- фаза игры ---
    if 0 <= minute < 10:
        tips.append((4, "Лайнинг: следи за рунами, бери баунти на 3:00/6:00, не тяни волну под вражескую башню"))
    elif 10 <= minute < 20:
        tips.append((4, "Мидгейм: ломайте башни группой после выигранной драки, ставьте варды у тормента/Рошана"))
    elif minute >= 30:
        tips.append((3, "Лейт: не ходи без союзников, держи деньги на байбэк, бейтесь вокруг Рошана"))
    if 18 <= minute <= 40 and k + a >= d * 2:
        tips.append((3, "Команда в форме — смотри на Рошана: Aegis даст безопасный проход на хайграунд"))

    # --- матчап ---
    mu = adv._matchups()
    hard = sorted((mu[e], e) for e in enemies if e in mu)
    if hard and hard[0][0] < 0.47:
        tips.append((2, f"Опаснее всех для тебя {adv.od.hero_name(hard[0][1])} — не дерись с ним один на один"))

    tips.sort(key=lambda t: t[0])
    out = [_with_icon(t) for _, t in tips[:5]]
    return out or ["Всё идёт ровно: фарми, держи обзор и следи за таймингами рун."]
