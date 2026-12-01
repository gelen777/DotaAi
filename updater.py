"""Автообновление: проверяет последний релиз на GitHub, скачивает новый DotaAI.exe и заменяет себя.

Как заменить запущенный exe в Windows: запущенный файл нельзя перезаписать, но можно ПЕРЕИМЕНОВАТЬ.
Поэтому: DotaAI.exe → DotaAI.old.exe, новый файл → DotaAI.exe, запускаем его, старый процесс выходит.
Остаток DotaAI.old.exe удаляется при следующем запуске.
"""
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

from paths import FROZEN, log

REPO = "gelen777/DotaAi"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
ASSET = "DotaAI.exe"
HEADERS = {"User-Agent": "DotaAI-updater", "Accept": "application/vnd.github+json"}


def parse_version(v: str):
    v = (v or "").strip().lstrip("vV")
    parts = []
    for p in v.split("."):
        num = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(num) if num else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def is_newer(remote: str, local: str) -> bool:
    if not local or local == "dev":
        return False
    return parse_version(remote) > parse_version(local)


def check(current_version: str, timeout=8):
    """{'available': bool, 'version', 'url', 'size', 'notes'} или {'error': текст}."""
    try:
        req = urllib.request.Request(API, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"error": "Репозиторий обновлений недоступен (он приватный или релизов нет)."}
        if e.code == 403:
            return {"error": "GitHub временно ограничил проверки. Попробуйте через час."}
        return {"error": f"GitHub ответил ошибкой {e.code}"}
    except Exception as e:
        return {"error": f"Нет связи с GitHub: {e}"}
    return parse_release(data, current_version)


def parse_release(data: dict, current_version: str):
    version = (data.get("tag_name") or "").lstrip("vV")
    asset = next((a for a in data.get("assets", []) if a.get("name") == ASSET), None)
    if not version or not asset:
        return {"error": "В последнем релизе нет файла DotaAI.exe"}
    return {"available": is_newer(version, current_version), "version": version,
            "url": asset["browser_download_url"], "size": asset.get("size", 0),
            "notes": (data.get("body") or "").strip(), "page": data.get("html_url") or RELEASES_PAGE}


def download(url, size_hint=0, progress=None, cancel=None):
    """Скачивает во временный файл. progress(скачано, всего). Возвращает путь."""
    fd, path = tempfile.mkstemp(prefix="DotaAI_update_", suffix=".exe")
    os.close(fd)
    req = urllib.request.Request(url, headers={"User-Agent": "DotaAI-updater"})
    with urllib.request.urlopen(req, timeout=30) as r, open(path, "wb") as f:
        total = int(r.headers.get("Content-Length") or size_hint or 0)
        done = 0
        while True:
            if cancel and cancel():
                raise RuntimeError("Отменено")
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    verify(path, total)
    return path


def verify(path, expected_size=0):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = f.read(2)
    if head != b"MZ":
        raise RuntimeError("Скачанный файл — не программа Windows")
    if size < 5 * 1024 * 1024:
        raise RuntimeError(f"Скачанный файл слишком маленький ({size} байт)")
    if expected_size and size != expected_size:
        raise RuntimeError("Файл скачался не полностью")


def replace_exe(new_path, target):
    """Подменяет target новым файлом. Возвращает путь к старой копии."""
    old = os.path.splitext(target)[0] + ".old.exe"
    if os.path.exists(old):
        try:
            os.remove(old)
        except OSError:
            old = os.path.splitext(target)[0] + f".old{os.getpid()}.exe"
    os.replace(target, old)          # переименовать запущенный exe можно
    try:
        os.replace(new_path, target)
    except OSError:
        import shutil
        try:
            shutil.copy2(new_path, target)
        except OSError:
            os.replace(old, target)  # откат
            raise
    return old


def apply_and_restart(new_path):
    """Только для DotaAI.exe: подменить себя и запустить новую версию."""
    if not FROZEN:
        raise RuntimeError("Автообновление работает только в DotaAI.exe")
    target = os.path.abspath(sys.executable)
    replace_exe(new_path, target)
    log("Обновление установлено, перезапуск")
    flags = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0  # DETACHED | NEW_PROCESS_GROUP
    subprocess.Popen([target, "--updated"], creationflags=flags, close_fds=True,
                     cwd=os.path.dirname(target))


def cleanup_old():
    """Удаляет DotaAI.old*.exe после обновления."""
    if not FROZEN:
        return
    folder = os.path.dirname(os.path.abspath(sys.executable))
    for name in os.listdir(folder):
        if name.lower().startswith("dotaai.old") and name.lower().endswith(".exe"):
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass
