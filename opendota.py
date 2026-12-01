"""Клиент публичного API OpenDota (бесплатно, без ключа) с кэшем на диске.

Если интернета нет — помощник продолжает работать на встроенной базе знаний.
"""
import json
import os
import time
import urllib.request

from paths import CACHE_DIR, log

BASE = "https://api.opendota.com/api"
CACHE_TTL = 24 * 3600  # сутки


class OpenDota:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.heroes = {}        # internal ("anti_mage") -> {id, localized_name}
        self.hero_by_id = {}    # id -> internal
        self.items = {}         # key ("blink") -> {dname, cost}
        self.item_ids = {}      # "1" -> "blink"
        os.makedirs(CACHE_DIR, exist_ok=True)

    # ---------- низкий уровень ----------
    def _get(self, path: str):
        cache_file = os.path.join(CACHE_DIR, path.strip("/").replace("/", "_") + ".json")
        if os.path.exists(cache_file) and time.time() - os.path.getmtime(cache_file) < CACHE_TTL:
            with open(cache_file, encoding="utf-8") as f:
                return json.load(f)
        if not self.enabled:
            return None
        try:
            req = urllib.request.Request(BASE + path, headers={"User-Agent": "dota-ai-assistant"})
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read().decode("utf-8"))
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(data, f)
            return data
        except Exception as e:  # нет сети / API лежит — пользуемся старым кэшем, если он есть
            log(f"[OpenDota] {path}: {e}")
            if os.path.exists(cache_file):
                with open(cache_file, encoding="utf-8") as f:
                    return json.load(f)
            return None

    # ---------- справочники ----------
    def load_constants(self):
        heroes = self._get("/constants/heroes") or {}
        for h in heroes.values():
            internal = h["name"].replace("npc_dota_hero_", "")
            self.heroes[internal] = {"id": h["id"], "localized_name": h["localized_name"],
                                    "roles": h.get("roles") or []}
            self.hero_by_id[h["id"]] = internal
        items = self._get("/constants/items") or {}
        for key, it in items.items():
            self.items[key] = {"dname": it.get("dname") or key, "cost": it.get("cost") or 0,
                               "assembled": bool(it.get("components")), "img": it.get("img")}
        self.item_ids = self._get("/constants/item_ids") or {}
        return bool(self.heroes)

    def item_name(self, key: str) -> str:
        key = key.replace("item_", "")
        return self.items.get(key, {}).get("dname") or key.replace("_", " ").title()

    def item_cost(self, key: str) -> int:
        return self.items.get(key.replace("item_", ""), {}).get("cost", 0)

    def is_assembled(self, key: str) -> bool:
        """Собранный предмет (есть компоненты). Если справочника нет — считаем собранным."""
        it = self.items.get(key.replace("item_", ""))
        return True if it is None else it.get("assembled", True)

    def hero_roles(self, internal: str) -> list:
        return self.heroes.get(internal.replace("npc_dota_hero_", ""), {}).get("roles", [])

    def hero_name(self, internal: str) -> str:
        internal = internal.replace("npc_dota_hero_", "")
        if internal in self.heroes:
            return self.heroes[internal]["localized_name"]
        from knowledge import HEROES
        return HEROES[internal][0] if internal in HEROES else internal.replace("_", " ").title()

    # ---------- статистика по герою ----------
    def item_popularity(self, internal: str):
        """{'start_game_items': [...keys], 'early_game_items': [...], ...} — по убыванию популярности"""
        h = self.heroes.get(internal.replace("npc_dota_hero_", ""))
        if not h:
            return {}
        raw = self._get(f"/heroes/{h['id']}/itemPopularity") or {}
        out = {}
        for phase, counts in raw.items():
            ranked = sorted(counts.items(), key=lambda kv: -kv[1])
            out[phase] = [self.item_ids.get(str(i), str(i)) for i, _ in ranked]
        return out

    def matchups(self, internal: str):
        """{enemy_internal: winrate моего героя против него}"""
        h = self.heroes.get(internal.replace("npc_dota_hero_", ""))
        if not h:
            return {}
        res = {}
        for m in self._get(f"/heroes/{h['id']}/matchups") or []:
            if m.get("games_played", 0) >= 20:
                res[self.hero_by_id.get(m["hero_id"], str(m["hero_id"]))] = m["wins"] / m["games_played"]
        return res
