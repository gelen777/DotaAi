"""Картинки предметов: скачиваются один раз с сервера Steam и хранятся в кэше на диске."""
import os
import threading
import tkinter as tk
import urllib.request

from paths import CACHE_DIR, log

ICON_DIR = os.path.join(CACHE_DIR, "icons")
CDN = "https://cdn.cloudflare.steamstatic.com"


class IconCache:
    def __init__(self, od, scale=2):
        self.od = od
        self.scale = scale       # 88x64 → 44x32
        self.images = {}         # key -> PhotoImage (создаются только в главном потоке)
        self.pending = set()
        self.failed = set()
        os.makedirs(ICON_DIR, exist_ok=True)

    def _url(self, key):
        img = (self.od.items.get(key) or {}).get("img")
        if img:
            return CDN + img.split("?")[0]
        return f"{CDN}/apps/dota2/images/dota_react/items/{key}.png"

    def _download(self, key):
        path = os.path.join(ICON_DIR, key + ".png")
        try:
            req = urllib.request.Request(self._url(key), headers={"User-Agent": "dota-ai-assistant"})
            with urllib.request.urlopen(req, timeout=8) as r:
                data = r.read()
            if data[:8] == b"\x89PNG\r\n\x1a\n":
                with open(path + ".tmp", "wb") as f:
                    f.write(data)
                os.replace(path + ".tmp", path)
            else:
                self.failed.add(key)
        except Exception as e:
            log(f"[иконка] {key}: {e}")
            self.failed.add(key)
        finally:
            self.pending.discard(key)

    def get(self, key):
        """PhotoImage или None (пока качается / нет сети). Вызывать из главного потока."""
        key = key.replace("item_", "")
        if key in self.images:
            return self.images[key]
        path = os.path.join(ICON_DIR, key + ".png")
        if os.path.exists(path):
            try:
                img = tk.PhotoImage(file=path)
                if self.scale > 1:
                    img = img.subsample(self.scale, self.scale)
                self.images[key] = img
                return img
            except tk.TclError:
                os.remove(path)
        if key not in self.pending and key not in self.failed:
            self.pending.add(key)
            threading.Thread(target=self._download, args=(key,), daemon=True).start()
        return None
