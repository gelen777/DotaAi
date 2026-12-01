"""Логика установки (без интерфейса): поиск Dota 2, GSI, бот, параметры запуска Steam, ярлыки."""
import glob
import os
import re
import shutil
import subprocess
import sys
import time

from paths import FROZEN, resource

DOTA_SUBDIR = os.path.join("steamapps", "common", "dota 2 beta")
LAUNCH_OPT = "-gamestateintegration"
BOT_MARKER = "dota_ai_bot.txt"
GSI_NAME = "gamestate_integration_ai_assistant.cfg"
APP_NAME = "Dota AI Assistant"


# ------------------------------------------------------------------ Steam / Dota
def steam_roots():
    roots = []
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                roots.append(winreg.QueryValueEx(k, "SteamPath")[0].replace("/", "\\"))
        except OSError:
            pass
        roots += [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]
    else:
        roots += [os.path.expanduser("~/.steam/steam"), os.path.expanduser("~/.local/share/Steam"),
                  os.path.expanduser("~/Library/Application Support/Steam")]
    extra = os.environ.get("DOTA_AI_STEAM")  # для тестов
    if extra:
        roots.insert(0, extra)
    seen, out = set(), []
    for r in roots:
        if os.path.isdir(r) and os.path.normcase(r) not in seen:
            seen.add(os.path.normcase(r))
            out.append(r)
    return out


def is_dota_dir(path):
    return bool(path) and os.path.isdir(os.path.join(path, "game", "dota"))


def normalize_dota_path(path):
    """Принимает папку 'dota 2 beta' или любую вложенную/родительскую — возвращает 'dota 2 beta'."""
    if not path:
        return None
    path = os.path.normpath(path)
    p = path
    for _ in range(4):  # выбрали game\dota или game — поднимаемся
        if is_dota_dir(p):
            return p
        p = os.path.dirname(p)
    for cand in (os.path.join(path, "dota 2 beta"), os.path.join(path, DOTA_SUBDIR),
                 os.path.join(path, "common", "dota 2 beta")):
        if is_dota_dir(cand):
            return cand
    return None


def find_dota():
    libs = []
    for root in steam_roots():
        libs.append(root)
        vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
        if os.path.exists(vdf):
            with open(vdf, encoding="utf-8", errors="ignore") as f:
                libs += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
    for lib in libs:
        d = os.path.join(lib, DOTA_SUBDIR)
        if is_dota_dir(d):
            return d
    return None


# ------------------------------------------------------------------ GSI и бот
def gsi_path(dota):
    return os.path.join(dota, "game", "dota", "cfg", "gamestate_integration", GSI_NAME)


def bots_path(dota):
    return os.path.join(dota, "game", "dota", "scripts", "vscripts", "bots")


def install_gsi(dota, cfg):
    with open(resource(GSI_NAME), encoding="utf-8") as f:
        text = f.read().replace("{PORT}", str(cfg["gsi_port"])).replace("{TOKEN}", cfg["gsi_token"])
    dst = gsi_path(dota)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(text)
    return dst


def install_bots(dota):
    dst = bots_path(dota)
    backup = None
    if os.path.isdir(dst):
        if os.path.exists(os.path.join(dst, BOT_MARKER)):
            shutil.rmtree(dst)  # наша прошлая версия — просто обновляем
        else:
            backup = dst + "_backup_" + time.strftime("%Y%m%d_%H%M%S")
            shutil.move(dst, backup)
    shutil.copytree(resource("bots"), dst)
    with open(os.path.join(dst, BOT_MARKER), "w", encoding="utf-8") as f:
        f.write("Установлено Dota AI Assistant. Удалите папку, чтобы вернуть стандартных ботов.\n")
    return dst, backup


def uninstall(dota):
    removed = []
    if dota and os.path.exists(gsi_path(dota)):
        os.remove(gsi_path(dota))
        removed.append("конфиг GSI")
    b = bots_path(dota) if dota else None
    if b and os.path.exists(os.path.join(b, BOT_MARKER)):
        shutil.rmtree(b)
        removed.append("ИИ-бот")
        backups = sorted(glob.glob(b + "_backup_*"))
        if backups:
            shutil.move(backups[-1], b)
            removed.append("восстановлены прежние скрипты ботов")
    removed += remove_shortcuts()
    return removed


def status(dota):
    return {
        "dota": is_dota_dir(dota),
        "gsi": bool(dota) and os.path.exists(gsi_path(dota)),
        "bots": bool(dota) and os.path.exists(os.path.join(bots_path(dota), BOT_MARKER)),
        "launch_option": launch_option_state(),
    }


# ------------------------------------------------------------------ Параметры запуска Steam
def _localconfigs():
    files = []
    for root in steam_roots():
        files += glob.glob(os.path.join(root, "userdata", "*", "config", "localconfig.vdf"))
    return files


def _block_end(text, open_idx):
    """Индекс закрывающей '}' для '{' на позиции open_idx (учитывает строки в кавычках)."""
    depth, i, in_str = 0, open_idx, False
    while i < len(text):
        c = text[i]
        if in_str:
            if c == "\\":
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _find_dota_block(text):
    """(начало_тела, конец_тела) блока "apps" → "570" или None."""
    for m in re.finditer(r'"apps"\s*\{', text, re.IGNORECASE):
        apps_end = _block_end(text, m.end() - 1)
        if apps_end < 0:
            continue
        m570 = re.search(r'"570"\s*\{', text[m.end():apps_end])
        if m570:
            start = m.end() + m570.end()
            return start, _block_end(text, start - 1)
    return None


def launch_option_state():
    """True — параметр стоит, False — нет, None — не удалось определить."""
    found_any = False
    for path in _localconfigs():
        try:
            with open(path, encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except OSError:
            continue
        blk = _find_dota_block(text)
        if not blk:
            continue
        found_any = True
        m = re.search(r'"LaunchOptions"\s*"((?:[^"\\]|\\.)*)"', text[blk[0]:blk[1]], re.IGNORECASE)
        if m and LAUNCH_OPT in m.group(1):
            return True
    return False if found_any else None


def steam_running():
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq steam.exe"], capture_output=True,
                             text=True, creationflags=0x08000000).stdout
        return "steam.exe" in out.lower()
    except OSError:
        return False


def add_launch_option():
    """Дописывает -gamestateintegration в параметры запуска Dota 2 (с резервной копией).
    Steam должен быть закрыт, иначе он перезапишет файл. Возвращает число изменённых профилей."""
    changed = 0
    for path in _localconfigs():
        with open(path, encoding="utf-8", errors="ignore") as f:
            text = f.read()
        blk = _find_dota_block(text)
        if not blk:
            continue
        body = text[blk[0]:blk[1]]
        m = re.search(r'("LaunchOptions"\s*")((?:[^"\\]|\\.)*)(")', body, re.IGNORECASE)
        if m and LAUNCH_OPT in m.group(2):
            continue
        if m:
            new_val = (m.group(2) + " " + LAUNCH_OPT).strip()
            body = body[:m.start()] + m.group(1) + new_val + m.group(3) + body[m.end():]
        else:
            indent = re.search(r"\n(\t+)\"", body)
            ind = indent.group(1) if indent else "\t\t\t\t\t\t"
            body = f'\n{ind}"LaunchOptions"\t\t"{LAUNCH_OPT}"' + body
        shutil.copy2(path, path + ".dota_ai_backup")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text[:blk[0]] + body + text[blk[1]:])
        changed += 1
    return changed


# ------------------------------------------------------------------ Программа и ярлыки
def program_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Programs", "DotaAI")


def install_program():
    """Для .exe: копирует себя в %LOCALAPPDATA%\\Programs\\DotaAI. Возвращает путь к exe (или None)."""
    if not FROZEN:
        return None
    dst_dir = program_dir()
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, "DotaAI.exe")
    if os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(dst):
        shutil.copy2(sys.executable, dst)
    return dst


def _shortcut_paths():
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    start = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs")
    return [os.path.join(desktop, APP_NAME + ".lnk"), os.path.join(start, APP_NAME + ".lnk")]


def create_shortcuts(target_exe):
    if sys.platform != "win32":
        return 0
    if target_exe:
        target, args, workdir = target_exe, "", os.path.dirname(target_exe)
    else:  # запуск из исходников
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        target, args = pyw, f'"{resource("app.py")}"'
        workdir = resource()
    made = 0
    for lnk in _shortcut_paths():
        os.makedirs(os.path.dirname(lnk), exist_ok=True)
        ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK);"
              "$s.TargetPath=$env:TGT;$s.Arguments=$env:ARGS;$s.WorkingDirectory=$env:WD;"
              "$s.IconLocation=$env:TGT;$s.Save()")
        env = dict(os.environ, LNK=lnk, TGT=target, ARGS=args, WD=workdir)
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env,
                           capture_output=True, creationflags=0x08000000)
        made += r.returncode == 0
    return made


def remove_shortcuts():
    out = []
    for lnk in _shortcut_paths():
        if os.path.exists(lnk):
            os.remove(lnk)
            out.append("ярлык " + os.path.basename(os.path.dirname(lnk)))
    return out
