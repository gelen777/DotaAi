"""Пути и настройки. Работает и из исходников, и из собранного DotaAI.exe.

RES_DIR  — встроенные файлы (бот, шаблон GSI). В .exe они распаковываются во временную папку.
DATA_DIR — изменяемые данные пользователя: config.json, кэш OpenDota.
           Windows: %APPDATA%\\DotaAI, иначе ~/.dota_ai
"""
import copy
import json
import os
import secrets
import sys

FROZEN = getattr(sys, "frozen", False)
RES_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))

if os.environ.get("DOTA_AI_DATA"):
    DATA_DIR = os.environ["DOTA_AI_DATA"]
elif sys.platform == "win32":
    DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "DotaAI")
else:
    DATA_DIR = os.path.join(os.path.expanduser("~"), ".dota_ai")
os.makedirs(DATA_DIR, exist_ok=True)

CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
CACHE_DIR = os.path.join(DATA_DIR, "cache")

DEFAULT_CONFIG = {
    "installed": False,
    "dota_path": "",
    "install_bots": True,
    "gsi_port": 3000,
    "gsi_token": "",
    "use_opendota": True,
    "anthropic_api_key": "",
    "ai_model": "claude-haiku-5-5",
    "hotkeys": {"toggle_overlay": "f8", "toggle_assistant": "f9", "enemies": "f7", "ask_ai": "f10"},
    "overlay": {"x": 20, "y": 120, "width": 430, "height": 440, "opacity": 0.85, "font_size": 10},
    "timer_warning_seconds": 20,
    "timers": [["Баунти-руны", 0, 180], ["Пауэр-руна", 360, 120],
               ["Руны мудрости", 420, 420], ["Лотосы", 180, 180]],
    "autostart_assistant": True,
}


def _merge(base, extra):
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load_config():
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                _merge(cfg, json.load(f))
        except (OSError, ValueError):
            pass
    if not cfg["gsi_token"]:
        cfg["gsi_token"] = "dota_ai_" + secrets.token_hex(6)
    return cfg


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def resource(*parts):
    return os.path.join(RES_DIR, *parts)
