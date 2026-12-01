"""Движок анализа: получает состояние игры из GSI и выдаёт подсказки."""
import difflib
import re

from knowledge import CONSUMABLES, COUNTERS, DEFAULT_TIMERS, HEROES, prettify


def fmt_time(sec: int) -> str:
    sign = "-" if sec < 0 else ""
    sec = abs(int(sec))
    return f"{sign}{sec // 60}:{sec % 60:02d}"


# ---------------------------------------------------------------- распознавание героев
MULTIWORD = ["анти маг", "арк варден", "лон друид", "кристал мейден", "дарк сир", "дарк виллоу",
             "дез профет", "драгон найт", "ерс спирит", "элдер титан", "фейслес войд", "natures prophet",
             "квин оф пейн", "праймал бист", "сенд кинг", "санд кинг", "шадоу демон", "шадоу финд",
             "тимбер сав", "врейт кинг", "скелетон кинг", "спирит брейкер", "шторм спирит", "войд спирит",
             "войд спирт", "вич доктор", "манки кинг", "найт сталкер", "фантом ассасин", "фантом лансер",
             "аутворлд девоурер", "outworld devourer"]


def normalize(text: str) -> str:
    t = text.lower().replace("ё", "е").replace("'", "").replace("’", "").replace("`", "")
    t = re.sub(r"[-_.]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _build_names():
    names = {}
    for internal, (english, aliases) in HEROES.items():
        for ph in MULTIWORD:
            aliases = aliases.replace(ph, ph.replace(" ", "_"))
        variants = [english, internal] + [a.replace("_", " ") for a in aliases.split()]
        for v in variants:
            names.setdefault(normalize(v), internal)
    return names


NAMES = _build_names()
MAX_WORDS = max(len(k.split()) for k in NAMES)


def parse_heroes(text: str):
    """«урса акс бара лион рубик», «Ursa, Axe, Spirit Breaker», «войд, шадоу финд» → внутренние имена.
    Понимает пробелы, запятые, переносы строк, русские/английские названия, сленг и опечатки."""
    tokens = [t for t in re.split(r"[,;/\n\s]+", normalize(text.replace(",", " , "))) if t]
    found, unknown, i = [], [], 0
    singles = [k for k in NAMES if " " not in k]
    multis = [k for k in NAMES if " " in k]
    while i < len(tokens):
        hit = None
        for span in range(min(MAX_WORDS, len(tokens) - i), 0, -1):  # сначала самые длинные совпадения
            phrase = " ".join(tokens[i:i + span])
            if phrase in NAMES:
                hit = (NAMES[phrase], span)
                break
        if not hit and i + 1 < len(tokens):  # опечатка в названии из двух слов
            m = difflib.get_close_matches(" ".join(tokens[i:i + 2]), multis, n=1, cutoff=0.85)
            if m:
                hit = (NAMES[m[0]], 2)
        if not hit:  # опечатка в одном слове
            m = difflib.get_close_matches(tokens[i], singles, n=1, cutoff=0.75 if len(tokens[i]) > 3 else 0.9)
            if m:
                hit = (NAMES[m[0]], 1)
        if hit:
            if hit[0] not in found:
                found.append(hit[0])
            i += hit[1]
        else:
            unknown.append(tokens[i])
            i += 1
    return found, unknown


class Advisor:
    def __init__(self, od, timers=None, timer_warn=20):
        self.od = od
        self.timers = timers or DEFAULT_TIMERS
        self.timer_warn = timer_warn
        self.state = {}
        self.enemies = []          # внутренние имена
        self.my_hero = None
        self._pop_cache = {}
        self._mu_cache = {}

    # ---------- ввод ----------
    def update(self, gsi: dict):
        self.state = gsi or {}
        name = (self.state.get("hero") or {}).get("name")
        if name:
            self.my_hero = name.replace("npc_dota_hero_", "")

    def resolve_hero(self, text: str):
        found, unknown = parse_heroes(text)
        return found[0] if found and not unknown else None

    def set_enemies(self, text: str):
        found, unknown = parse_heroes(text)
        self.enemies = found[:5]
        return found, unknown

    # ---------- анализ ----------
    def _inventory(self):
        items = self.state.get("items") or {}
        owned = set()
        has_tp = False
        for slot, it in items.items():
            n = (it or {}).get("name", "empty")
            if n == "empty":
                continue
            owned.add(n.replace("item_", ""))
            if n == "item_tpscroll" or slot.startswith("teleport"):
                has_tp = True
        return owned, has_tp

    def _popularity(self):
        if self.my_hero not in self._pop_cache:
            self._pop_cache[self.my_hero] = self.od.item_popularity(self.my_hero) if self.my_hero else {}
        return self._pop_cache[self.my_hero]

    def _matchups(self):
        if self.my_hero not in self._mu_cache:
            self._mu_cache[self.my_hero] = self.od.matchups(self.my_hero) if self.my_hero else {}
        return self._mu_cache[self.my_hero]

    def analyze(self):
        """Возвращает словарь секций: {заголовок: [строки]}"""
        out = {}
        m = self.state.get("map") or {}
        p = self.state.get("player") or {}
        h = self.state.get("hero") or {}
        clock = m.get("clock_time", 0)
        gold = p.get("gold", 0)
        owned, has_tp = self._inventory()

        # --- состояние героя ---
        st = []
        if self.my_hero:
            st.append(f"{self.od.hero_name(self.my_hero)} ур.{h.get('level', '?')} | "
                      f"{fmt_time(clock)} | золото {gold} | GPM {p.get('gpm', 0)}")
        if h and h.get("alive") is False:
            bb_cost, bb_cd = h.get("buyback_cost", 0), h.get("buyback_cooldown", 0)
            line = f"Мёртв, респаун {h.get('respawn_seconds', 0)} c."
            if bb_cd > 0:
                line += f" Байбэк на КД ({bb_cd} c)."
            elif gold >= bb_cost:
                line += f" Байбэк доступен ({bb_cost})."
            else:
                line += f" На байбэк не хватает {bb_cost - gold}."
            st.append(line)
        elif h:
            hp = h.get("health_percent", 100)
            if hp <= 30:
                st.append(f"⚠ HP {hp}% — отходи или лечись")
            if h.get("mana_percent", 100) <= 15:
                st.append(f"⚠ Мана {h.get('mana_percent')}%")
            if clock > 0 and not has_tp:
                st.append("⚠ Нет свитка телепорта — купи TP")
            if h.get("buyback_cost") and clock > 25 * 60 and gold < h["buyback_cost"]:
                st.append(f"Копи на байбэк: нужно {h['buyback_cost']}")
        if st:
            out["Состояние"] = st

        # --- следующие вещи по статистике OpenDota ---
        pop = self._popularity()
        if pop:
            if clock < 0:
                phases = ["start_game_items"]
            elif clock < 10 * 60:
                phases = ["early_game_items", "mid_game_items"]
            elif clock < 25 * 60:
                phases = ["mid_game_items", "late_game_items"]
            else:
                phases = ["late_game_items", "mid_game_items"]
            recs = []
            for ph in phases:
                for key in pop.get(ph, []):
                    if key in owned or key in recs or key.startswith("recipe"):
                        continue
                    if ph != "start_game_items" and key in CONSUMABLES:
                        continue
                    if self.od.item_cost(key) <= 0:
                        continue
                    # в середине и конце игры — только готовые вещи, а не их части
                    if ph in ("mid_game_items", "late_game_items") and not self.od.is_assembled(key):
                        continue
                    recs.append(key)
            lines = []
            for key in recs[:4]:
                cost = self.od.item_cost(key)
                need = cost - gold
                lines.append((key, f"{self.od.item_name(key)} ({cost})" +
                              (" — хватает золота ✔" if need <= 0 else f" — не хватает {need}")))
            if lines:
                out["Вещи (популярная сборка)"] = lines

        # --- против врагов ---
        if self.enemies:
            lines = []
            mu = self._matchups()
            danger = sorted(((mu[e], e) for e in self.enemies if e in mu))
            if danger and danger[0][0] < 0.48:
                wr, e = danger[0]
                lines.append(f"Самый неудобный: {self.od.hero_name(e)} (ваш винрейт {wr:.0%})")
            items_needed = {}
            for e in self.enemies:
                for item, why in COUNTERS.get(e, []):
                    key = item.replace("item_", "")
                    if key in owned:
                        continue
                    items_needed.setdefault(key, []).append((self.od.hero_name(e), why))
            # сначала вещи, которые закрывают сразу нескольких врагов
            for key, reasons in sorted(items_needed.items(), key=lambda kv: -len(kv[1]))[:5]:
                who = ", ".join(r[0] for r in reasons)
                lines.append((key, f"{self.od.item_name(key)} — против {who}: {reasons[0][1]}"))
            no_data = [self.od.hero_name(e) for e in self.enemies if e not in COUNTERS]
            if no_data:
                lines.append("Нет в базе: " + ", ".join(no_data) + " (F10 — спросить ИИ)")
            out["Против врагов"] = lines
        else:
            out["Против врагов"] = ["F7 — ввести героев противника"]

        # --- таймеры ---
        tl = []
        if clock >= -90:
            for name, first, interval in self.timers:
                if clock < first:
                    nxt = first
                else:
                    nxt = first + ((clock - first) // interval + 1) * interval
                left = nxt - clock
                if left <= self.timer_warn:
                    tl.append(f"⏰ {name} через {left} c ({fmt_time(nxt)})")
        if tl:
            out["Таймеры"] = tl
        return out

    def summary_for_ai(self) -> str:
        """Короткое текстовое описание ситуации для ИИ-советника."""
        m = self.state.get("map") or {}
        p = self.state.get("player") or {}
        h = self.state.get("hero") or {}
        owned, _ = self._inventory()
        return (
            f"Мой герой: {self.od.hero_name(self.my_hero) if self.my_hero else 'неизвестно'}, "
            f"уровень {h.get('level')}, время {fmt_time(m.get('clock_time', 0))}, "
            f"золото {p.get('gold')}, K/D/A {p.get('kills')}/{p.get('deaths')}/{p.get('assists')}, "
            f"GPM {p.get('gpm')}, предметы: {', '.join(sorted(owned)) or 'нет'}. "
            f"Враги: {', '.join(self.od.hero_name(e) for e in self.enemies) or 'не указаны'}."
        )
