"""Самопроверка на настоящей Windows (запускается в GitHub Actions).

DotaAI.exe --selftest [--shots папка]
Создаёт фальшивую библиотеку Steam во временной папке, проходит мастер установки,
имитирует матч через GSI и проверяет подсказки. Результат пишет в selftest_result.txt
рядом с текущей папкой; код выхода 0 = успех.
"""
import json
import os
import sys
import tempfile
import time
import traceback
import urllib.request

ROOT = tempfile.mkdtemp(prefix="dotaai_selftest_")
STEAM = os.path.join(ROOT, "Steam")
LIB = os.path.join(ROOT, "Library")
DOTA = os.path.join(LIB, "steamapps", "common", "dota 2 beta")


def prepare_env():
    os.environ["DOTA_AI_DATA"] = os.path.join(ROOT, "data")
    os.environ["DOTA_AI_STEAM"] = STEAM
    os.makedirs(os.path.join(STEAM, "steamapps"), exist_ok=True)
    os.makedirs(os.path.join(DOTA, "game", "dota", "cfg"), exist_ok=True)
    os.makedirs(os.path.join(STEAM, "userdata", "1", "config"), exist_ok=True)
    with open(os.path.join(STEAM, "steamapps", "libraryfolders.vdf"), "w") as f:
        f.write('"libraryfolders"\n{\n\t"0"\t{ "path"\t"%s" }\n\t"1"\t{ "path"\t"%s" }\n}\n'
                % (STEAM.replace("\\", "\\\\"), LIB.replace("\\", "\\\\")))
    with open(os.path.join(STEAM, "userdata", "1", "config", "localconfig.vdf"), "w") as f:
        f.write('"UserLocalConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
                '\t\t\t\t"apps"\n\t\t\t\t{\n\t\t\t\t\t"570"\n\t\t\t\t\t{\n\t\t\t\t\t\t"LaunchOptions"\t\t"-novid"\n'
                '\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n')


def run():
    shots = None
    if "--shots" in sys.argv:
        shots = os.path.abspath(sys.argv[sys.argv.index("--shots") + 1])
        os.makedirs(shots, exist_ok=True)
    log = []

    def ok(cond, msg):
        log.append(("OK   " if cond else "FAIL ") + msg)
        if not cond:
            raise AssertionError(msg)

    import app as A
    import setup_core as core

    def pump(w, sec=0.5):
        end = time.time() + sec
        while time.time() < end:
            w.update()
            time.sleep(0.02)

    def snap(name, w, box=None):
        if not shots:
            return
        try:
            from PIL import ImageGrab
            pump(w, 0.4)
            if box is None:
                box = (w.winfo_rootx(), w.winfo_rooty(),
                       w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height())
            ImageGrab.grab(bbox=box).save(os.path.join(shots, name + ".png"))
        except Exception as e:
            log.append(f"WARN screenshot {name}: {e}")

    app = A.App()
    app.geometry("1000x650+40+40")
    pump(app)
    wz = app.frame
    ok(isinstance(wz, A.Wizard), "мастер установки открылся при первом запуске")
    for i in range(7):
        wz.step = i
        wz.show()
        if i == 1:
            ok(core.normalize_dota_path(wz.v_path.get()) == os.path.normpath(DOTA), "Dota 2 найдена автоматически")
        if i == 5:
            ok(core.launch_option_state() is False, "параметр запуска определён как отсутствующий")
            wz.auto_launch()
            ok(core.launch_option_state() is True, "параметр запуска добавлен автоматически")
            wz.refresh_lo()
        pump(app, 0.3)
        snap(f"{i + 1}_wizard", app)
        if i < 6:
            leave = getattr(wz, f"leave{i}", None)
            ok(leave is None or leave(), f"шаг {i + 1} пройден")

    wz.do_install()
    for _ in range(200):
        pump(app, 0.05)
        if wz.done:
            break
    snap("7_wizard_done", app)
    ok(wz.done, "установка завершена")
    ok(os.path.exists(core.gsi_path(DOTA)), "конфиг GSI записан в папку Dota")
    ok(os.path.exists(os.path.join(core.bots_path(DOTA), "builds.lua")), "ИИ-бот установлен")

    app.show_panel()
    pump(app, 1)
    ok(isinstance(app.frame, A.Panel), "панель управления открылась")
    # ждём справочник OpenDota (на GitHub интернет есть)
    for _ in range(60):
        if app.od.heroes:
            break
        pump(app, 0.5)
    log.append(f"INFO OpenDota: героев {len(app.od.heroes)}, предметов {len(app.od.items)}")

    cfg = app.cfg
    state = {"auth": {"token": cfg["gsi_token"]}, "map": {"clock_time": 898},
             "player": {"gold": 4200, "gpm": 520, "kills": 5, "deaths": 2, "assists": 7},
             "hero": {"name": "npc_dota_hero_phantom_assassin", "level": 12, "alive": True,
                      "health_percent": 24, "mana_percent": 60, "buyback_cost": 900, "buyback_cooldown": 0},
             "items": {"slot0": {"name": "item_power_treads"}, "teleport0": {"name": "empty"}}}
    req = urllib.request.Request(f"http://127.0.0.1:{cfg['gsi_port']}/", data=json.dumps(state).encode(),
                                 method="POST")
    urllib.request.urlopen(req, timeout=5).read()
    app.frame.v_enemies.set("урса акс бара лион рубик")
    app.frame.apply_enemies()
    pump(app, 0.5)
    ok(app.advisor.enemies == ["ursa", "axe", "spirit_breaker", "lion", "rubick"],
       "враги без запятых по-русски: урса акс бара лион рубик")
    app.frame.v_enemies.set("Huskar Riki Faceless Void Lina Sniper")
    app.frame.apply_enemies()
    ok(app.advisor.enemies == ["huskar", "riki", "faceless_void", "lina", "sniper"], "враги по-английски без запятых")
    for _ in range(30):  # картинки предметов качаются с сервера Steam
        pump(app, 0.5)
        if app.overlay.text.image_names():
            break
    if app.od.heroes:  # есть интернет
        ok(len(app.overlay.text.image_names()) > 0, "картинки предметов показаны")
    log.append(f"INFO картинок в оверлее: {len(app.overlay.text.image_names())}")
    ok(app.server.connected, "данные из игры (GSI) приняты")
    text = app.overlay.text.get("1.0", "end")
    ok("Против врагов" in text and "Spirit Vessel" in text, "оверлей показывает контр-предметы")
    ok("Phantom Assassin" in text, "оверлей показывает героя")
    if app.od.heroes:
        ok("Вещи (популярная сборка)" in text, "оверлей показывает сборку по статистике OpenDota")
    log.append("INFO overlay:\n" + text.strip())
    # окно справа над инвентарём
    o = app.overlay
    ok(o.win.winfo_x() > o.win.winfo_screenwidth() // 2, "окно подсказок стоит справа, у инвентаря")
    # ввод врагов прямо поверх игры (F7)
    app.events.put("enemies")
    pump(app, 0.8)
    ok(o.enemy_bar.winfo_ismapped(), "F7 открывает поле врагов поверх игры")
    o.enemy_var.set("урса акс бара лион рубик")
    o.apply_enemy_input()
    pump(app, 0.5)
    ok(app.advisor.enemies == ["ursa", "axe", "spirit_breaker", "lion", "rubick"] and not o.enemy_bar.winfo_ismapped(),
       "враги введены поверх игры, поле закрылось")
    ok("Spirit Breaker" in app.frame.enemy_info.cget("text"), "панель управления тоже обновилась")
    o.render(True)
    log.append("INFO overlay (урса акс бара лион рубик):\n" + o.text.get("1.0", "end").strip())
    app.overlay.win.geometry("430x460+1060+40")
    pump(app, 0.5)
    snap("8_panel", app)
    snap("9_overlay", app.overlay.win)

    app.ask_ai()
    pump(app, 0.6)
    tips = app.overlay.text.get("1.0", "end")
    ok("Советы" in tips and ("сентри" in tips or "TP" in tips or "телепорт" in tips), "советы работают без ключа")
    log.append("INFO tips:\n" + "\n".join(x[1] if isinstance(x, tuple) else x for x in app.overlay.ai_lines))
    snap("10_tips", app.overlay.win)

    app.toggle_assistant()
    pump(app, 0.6)
    ok("на паузе" in app.overlay.text.get("1.0", "end"), "помощник выключается")
    app.toggle_assistant()

    # --- обновления ---
    import updater
    ok(updater.is_newer("1.10", "1.9") and updater.is_newer("v2.0", "1.3") and not updater.is_newer("1.3", "1.3")
       and not updater.is_newer("1.2.9", "1.3"), "сравнение версий")
    fake = {"tag_name": "v9.9", "body": "x", "assets": [{"name": "DotaAI.exe", "size": 1,
                                                         "browser_download_url": "https://example/DotaAI.exe"}]}
    info = updater.parse_release(fake, A.VERSION)
    ok(info["available"] and info["version"] == "9.9", "новая версия распознаётся")
    app.on_update_result(info, True)
    pump(app, 0.3)
    ok(app.frame.banner.winfo_ismapped() and "9.9" in app.frame.banner_text.cget("text"), "появляется кнопка «Обновить»")
    snap("11_update_banner", app)
    app.frame.hide_banner()
    # подмена exe (на копиях-пустышках)
    tdir = os.path.join(ROOT, "upd")
    os.makedirs(tdir)
    target, new = os.path.join(tdir, "DotaAI.exe"), os.path.join(tdir, "new.bin")
    open(target, "wb").write(b"OLD")
    open(new, "wb").write(b"NEW")
    old = updater.replace_exe(new, target)
    ok(open(target, "rb").read() == b"NEW" and open(old, "rb").read() == b"OLD", "замена exe на новую версию")
    real = updater.check(A.VERSION)
    if "error" in real:
        log.append("INFO проверка обновлений на GitHub: " + real["error"])
    else:
        log.append(f"INFO GitHub: последняя версия {real['version']}, у нас {A.VERSION}")
        try:
            path = updater.download(real["url"], real["size"])
            ok(os.path.getsize(path) == real["size"], "скачивание обновления с GitHub")
            os.remove(path)
        except Exception as e:  # репозиторий ещё приватный
            log.append(f"WARN скачать обновление не удалось: {e}")

    removed = core.uninstall(DOTA)
    ok("конфиг GSI" in removed and "ИИ-бот" in removed, "удаление из Dota работает")
    return log


def main():
    prepare_env()
    code, log = 0, []
    try:
        log = run()
    except Exception:
        code = 1
        log.append(traceback.format_exc())
    with open("selftest_result.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(log) + f"\nRESULT: {'PASS' if code == 0 else 'FAIL'}\n")
    os._exit(code)
