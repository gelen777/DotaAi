"""Dota AI Assistant — приложение с мастером установки и панелью управления.

Первый запуск → мастер установки (6 шагов с подсказками).
Дальше → панель управления: включение/выключение помощника, ввод врагов, ИИ-бот, настройки.
"""
import sys

if "--selftest" in sys.argv:  # самопроверка: подменяем папки до загрузки настроек
    import selftest
    selftest.prepare_env()

import os
import queue
import subprocess
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import setup_core as core
import updater
from ai_advisor import AIAdvisor
from assistant import GSIServer, Overlay
from engine import Advisor, fmt_time
from opendota import OpenDota
from paths import DATA_DIR, load_config, log, resource, save_config

try:
    with open(resource("VERSION"), encoding="utf-8") as _f:
        VERSION = _f.read().strip()
except OSError:
    VERSION = "dev"

# ---------------------------------------------------------------- оформление
BG = "#0f1318"
SIDE = "#141a22"
CARD = "#1b232f"
CARD2 = "#222c3a"
LINE = "#2b3646"
TXT = "#e8eaed"
DIM = "#8b95a5"
ACC = "#e0533d"
ACC_H = "#f0684f"
OK = "#4cc27a"
WARN = "#f0b429"
BAD = "#e5534b"
FONT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


def F(size=10, weight="normal"):
    return (FONT, size, weight)


class Tooltip:
    """Всплывающая подсказка при наведении."""

    def __init__(self, widget, text):
        self.widget, self.text, self.tip = widget, text, None
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")

    def show(self, _=None):
        if self.tip:
            return
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tip = tk.Toplevel(self.widget)
        self.tip.overrideredirect(True)
        self.tip.attributes("-topmost", True)
        self.tip.geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, bg="#2d3a4d", fg=TXT, font=F(9), justify="left",
                 wraplength=320, padx=10, pady=6).pack()

    def hide(self, _=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


def button(parent, text, cmd, kind="normal", **kw):
    colors = {"primary": (ACC, ACC_H, "white"), "normal": (CARD2, "#2c394b", TXT),
              "ghost": (parent["bg"], CARD2, DIM), "ok": ("#2e7d4f", "#379660", "white"),
              "danger": ("#5a2626", "#743030", "#ffd6d3")}[kind]
    b = tk.Button(parent, text=text, command=cmd, bg=colors[0], fg=colors[2], bd=0, relief="flat",
                  activebackground=colors[1], activeforeground=colors[2], cursor="hand2",
                  font=F(10, "bold" if kind == "primary" else "normal"), padx=kw.pop("padx", 16),
                  pady=kw.pop("pady", 7), disabledforeground="#5d6776",
                  highlightthickness=0, **kw)
    b.bind("<Enter>", lambda e: b["state"] != "disabled" and b.configure(bg=colors[1]))
    b.bind("<Leave>", lambda e: b.configure(bg=colors[0]))
    return b


def hint_box(parent, text, icon="💡"):
    f = tk.Frame(parent, bg="#1f2a1f" if icon == "💡" else "#2c2414", highlightthickness=1,
                 highlightbackground="#2f4a33" if icon == "💡" else "#5a4520")
    tk.Label(f, text=icon, bg=f["bg"], fg=WARN, font=F(12)).pack(side="left", anchor="n", padx=(10, 4), pady=8)
    tk.Label(f, text=text, bg=f["bg"], fg="#cfd8c8" if icon == "💡" else "#ead9b0", font=F(9),
             justify="left", wraplength=640).pack(side="left", anchor="w", padx=(0, 10), pady=8)
    return f


def check(parent, text, var, sub=None, locked=False):
    f = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=LINE)
    cb = tk.Checkbutton(f, text=text, variable=var, bg=CARD, fg=TXT, selectcolor=CARD2,
                        activebackground=CARD, activeforeground=TXT, font=F(10, "bold"),
                        anchor="w", cursor="hand2", highlightthickness=0, bd=0,
                        command=(lambda: var.set(True)) if locked else None)
    cb.pack(fill="x", padx=10, pady=(8, 0 if sub else 8))
    if sub:
        tk.Label(f, text=sub, bg=CARD, fg=DIM, font=F(9), justify="left", wraplength=660
                 ).pack(anchor="w", padx=36, pady=(0, 8))
    return f


def entry(parent, var, width=50, show=None):
    return tk.Entry(parent, textvariable=var, width=width, bg=CARD2, fg=TXT, insertbackground=TXT,
                    relief="flat", font=F(10), show=show, highlightthickness=1,
                    highlightbackground=LINE, highlightcolor=ACC)


# ================================================================ Мастер установки
class Wizard(tk.Frame):
    STEPS = ["Добро пожаловать", "Папка Dota 2", "Компоненты", "Claude (по желанию)",
             "Горячие клавиши", "Настройка игры", "Установка"]

    def __init__(self, app):
        super().__init__(app, bg=BG)
        self.app = app
        cfg = app.cfg
        self.step = 0
        self.v_path = tk.StringVar(value=cfg.get("dota_path") or "")
        self.v_bots = tk.BooleanVar(value=cfg.get("install_bots", True))
        self.v_short = tk.BooleanVar(value=True)
        self.v_autostart = tk.BooleanVar(value=cfg.get("autostart_assistant", True))
        self.v_upd = tk.BooleanVar(value=cfg.get("auto_update_check", True))
        self.v_key = tk.StringVar(value=cfg.get("anthropic_api_key", ""))
        self.v_model = tk.StringVar(value=cfg.get("ai_model", "claude-haiku-5-5"))
        self.v_hk = {k: tk.StringVar(value=v) for k, v in cfg["hotkeys"].items()}
        self.done = False

        # левая колонка со списком шагов
        side = tk.Frame(self, bg=SIDE, width=235)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="DOTA AI", bg=SIDE, fg=ACC, font=F(18, "bold")).pack(anchor="w", padx=20, pady=(22, 0))
        tk.Label(side, text="Мастер установки", bg=SIDE, fg=DIM, font=F(9)).pack(anchor="w", padx=20, pady=(0, 20))
        self.step_labels = []
        for i, s in enumerate(self.STEPS):
            lbl = tk.Label(side, text=f"  {i + 1}   {s}", bg=SIDE, fg=DIM, font=F(10), anchor="w")
            lbl.pack(fill="x", padx=12, pady=2, ipady=5)
            self.step_labels.append(lbl)
        tk.Label(side, text=f"версия {VERSION}", bg=SIDE, fg="#4f5a69", font=F(8)).pack(side="bottom", pady=12)

        # правая часть
        right = tk.Frame(self, bg=BG)
        right.pack(side="left", fill="both", expand=True)
        self.title = tk.Label(right, text="", bg=BG, fg=TXT, font=F(17, "bold"), anchor="w")
        self.title.pack(fill="x", padx=32, pady=(26, 2))
        self.subtitle = tk.Label(right, text="", bg=BG, fg=DIM, font=F(10), anchor="w", justify="left",
                                 wraplength=680)
        self.subtitle.pack(fill="x", padx=32)
        self.body = tk.Frame(right, bg=BG)
        self.body.pack(fill="both", expand=True, padx=32, pady=16)

        nav = tk.Frame(right, bg=BG)
        nav.pack(fill="x", padx=32, pady=(0, 22))
        tk.Frame(right, bg=LINE, height=1).place(relx=0, rely=1.0, y=-74, relwidth=1)
        self.b_cancel = button(nav, "Отмена", self.cancel, "ghost")
        self.b_cancel.pack(side="left")
        self.b_next = button(nav, "Далее  →", self.next, "primary")
        self.b_next.pack(side="right")
        self.b_back = button(nav, "←  Назад", self.back)
        self.b_back.pack(side="right", padx=8)
        self.show()

    # ---------- навигация ----------
    def show(self):
        for w in self.body.winfo_children():
            w.destroy()
        for i, lbl in enumerate(self.step_labels):
            if i < self.step:
                lbl.configure(text=f"  ✔   {self.STEPS[i]}", fg=OK, bg=SIDE, font=F(10))
            elif i == self.step:
                lbl.configure(text=f"  {i + 1}   {self.STEPS[i]}", fg="white", bg=CARD2, font=F(10, "bold"))
            else:
                lbl.configure(text=f"  {i + 1}   {self.STEPS[i]}", fg=DIM, bg=SIDE, font=F(10))
        self.b_back.configure(state="normal" if 0 < self.step and not self.done else "disabled")
        self.b_next.configure(text="Далее  →", state="normal")
        getattr(self, f"page{self.step}")()

    def next(self):
        validate = getattr(self, f"leave{self.step}", None)
        if validate and not validate():
            return
        if self.step < len(self.STEPS) - 1:
            self.step += 1
            self.show()

    def back(self):
        if self.step > 0:
            self.step -= 1
            self.show()

    def cancel(self):
        if self.app.cfg.get("installed"):
            self.app.show_panel()
        elif messagebox.askyesno("Выход", "Прервать установку?"):
            self.app.destroy()

    def head(self, title, sub):
        self.title.configure(text=title)
        self.subtitle.configure(text=sub)

    # ---------- 0. приветствие ----------
    def page0(self):
        self.head("Добро пожаловать!", "Мастер поможет за пару минут настроить ИИ-помощника для Dota 2.")
        for icon, t, d in (
            ("🧠", "Помощник в реальном матче",
             "Окно поверх игры: какие вещи собрать, что купить против врагов, неудобные противники, "
             "таймеры рун, байбэк, советы ИИ. Включается и выключается одной клавишей."),
            ("🤖", "ИИ-бот для лобби",
             "Бот сам играет героем в лобби и против ботов и закупается по вашим сборкам."),
        ):
            c = tk.Frame(self.body, bg=CARD, highlightthickness=1, highlightbackground=LINE)
            c.pack(fill="x", pady=5)
            tk.Label(c, text=icon, bg=CARD, fg=TXT, font=F(22)).pack(side="left", padx=14, pady=12)
            col = tk.Frame(c, bg=CARD)
            col.pack(side="left", fill="x", expand=True, pady=10)
            tk.Label(col, text=t, bg=CARD, fg=TXT, font=F(11, "bold"), anchor="w").pack(fill="x")
            tk.Label(col, text=d, bg=CARD, fg=DIM, font=F(9), anchor="w", justify="left",
                     wraplength=600).pack(fill="x")
        hint_box(self.body, "Помощник только читает данные, которые Dota 2 официально отдаёт "
                            "(Game State Integration), и ничего не нажимает в игре. Поэтому его можно "
                            "использовать в рейтинге. Бот, который сам играет в обычном поиске, привёл бы "
                            "к бану, поэтому ИИ-бот работает только в лобби.", "🛡").pack(fill="x", pady=(14, 0))

    # ---------- 1. папка Dota ----------
    def page1(self):
        self.head("Где установлена Dota 2?", "Я поищу игру сам. Если не найду, укажите папку вручную.")
        if not core.normalize_dota_path(self.v_path.get()):
            found = core.find_dota()
            if found:
                self.v_path.set(found)
        row = tk.Frame(self.body, bg=BG)
        row.pack(fill="x")
        e = entry(row, self.v_path, 40)
        e.pack(side="left", fill="x", expand=True, ipady=6)
        button(row, "Обзор…", self.browse).pack(side="left", padx=(8, 0))
        button(row, "Найти снова", self.redetect, "ghost").pack(side="left", padx=(4, 0))
        self.path_status = tk.Label(self.body, text="", bg=BG, font=F(10, "bold"), anchor="w")
        self.path_status.pack(fill="x", pady=(10, 0))
        self.v_path.trace_add("write", lambda *_: self.update_path_status())
        self.update_path_status()
        hint_box(self.body, "Нужна папка «dota 2 beta». Обычно она здесь:\n"
                            "C:\\Program Files (x86)\\Steam\\steamapps\\common\\dota 2 beta\n\n"
                            "Как найти: Steam → Библиотека → Dota 2 → правый клик → Управление → "
                            "Просмотреть локальные файлы. Подойдёт и любая папка внутри неё.").pack(fill="x", pady=(16, 0))

    def update_path_status(self):
        if not hasattr(self, "path_status") or not self.path_status.winfo_exists():
            return
        p = core.normalize_dota_path(self.v_path.get())
        if p:
            self.path_status.configure(text="✔  Dota 2 найдена", fg=OK)
        elif self.v_path.get().strip():
            self.path_status.configure(text="✖  В этой папке нет Dota 2", fg=BAD)
        else:
            self.path_status.configure(text="Dota 2 не найдена автоматически — нажмите «Обзор…»", fg=WARN)

    def browse(self):
        d = filedialog.askdirectory(title="Папка dota 2 beta")
        if d:
            self.v_path.set(core.normalize_dota_path(d) or d)

    def redetect(self):
        found = core.find_dota()
        if found:
            self.v_path.set(found)
        else:
            messagebox.showinfo("Поиск", "Не нашёл Dota 2 в библиотеках Steam. Укажите папку через «Обзор…».")

    def leave1(self):
        p = core.normalize_dota_path(self.v_path.get())
        if not p:
            messagebox.showwarning("Папка Dota 2", "Укажите папку, где установлена Dota 2 (dota 2 beta).")
            return False
        self.v_path.set(p)
        return True

    # ---------- 2. компоненты ----------
    def page2(self):
        self.head("Что установить?", "Каждый модуль потом можно включать и выключать в панели управления.")
        always = tk.BooleanVar(value=True)
        check(self.body, "ИИ-помощник для матчей (обязательно)", always,
              "Подключает программу к Dota 2 через официальную интеграцию Game State Integration.",
              locked=True).pack(fill="x", pady=4)
        check(self.body, "ИИ-бот для лобби", self.v_bots,
              "Скрипты бота в папке игры. Если там уже есть другие скрипты ботов, я сохраню их копию.").pack(fill="x", pady=4)
        check(self.body, "Ярлыки на рабочем столе и в меню «Пуск»", self.v_short).pack(fill="x", pady=4)
        check(self.body, "Сразу включать помощника при запуске программы", self.v_autostart).pack(fill="x", pady=4)
        check(self.body, "Проверять обновления при запуске", self.v_upd,
              "Если вышла новая версия, в панели появится кнопка «Обновить». Без вашего согласия ничего не скачивается.").pack(fill="x", pady=4)

    # ---------- 3. ИИ ----------
    def page3(self):
        self.head("Claude — по желанию, можно пропустить",
                  "Советы по кнопке «Совет» работают и без ключа: их даёт встроенный советник. "
                  "Ключ Claude нужен, только если хотите, чтобы советы писал настоящий ИИ.")
        tk.Label(self.body, text="Ключ Claude API", bg=BG, fg=TXT, font=F(10, "bold")).pack(anchor="w")
        row = tk.Frame(self.body, bg=BG)
        row.pack(fill="x", pady=(4, 0))
        self.key_entry = entry(row, self.v_key, 55, show="•")
        self.key_entry.pack(side="left", fill="x", expand=True, ipady=6)
        self.b_eye = button(row, "👁", self.toggle_key, "ghost", padx=10)
        self.b_eye.pack(side="left", padx=4)
        Tooltip(self.b_eye, "Показать или скрыть ключ")
        button(row, "Получить ключ", lambda: webbrowser.open("https://console.anthropic.com/settings/keys")
               ).pack(side="left")

        tk.Label(self.body, text="Модель", bg=BG, fg=TXT, font=F(10, "bold")).pack(anchor="w", pady=(14, 4))
        cb = ttk.Combobox(self.body, textvariable=self.v_model, state="readonly", width=30,
                          values=["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"])
        cb.pack(anchor="w")
        tk.Label(self.body, text="Haiku — самая быстрая и дешёвая, её хватает для подсказок в игре.",
                 bg=BG, fg=DIM, font=F(9)).pack(anchor="w", pady=(4, 0))
        hint_box(self.body, "Не знаете, что это, — просто нажмите «Далее». Всё работает бесплатно и без ключа: "
                            "сборки, контр-предметы, таймеры и советы. Ключ платный и хранится только "
                            "на этом компьютере, в " + DATA_DIR + ".").pack(fill="x", pady=(16, 0))

    def toggle_key(self):
        self.key_entry.configure(show="" if self.key_entry["show"] else "•")

    # ---------- 4. горячие клавиши ----------
    def page4(self):
        self.head("Горячие клавиши", "Работают поверх игры. Чтобы поменять, щёлкните поле и нажмите новую клавишу.")
        names = {"toggle_assistant": ("Включить / выключить помощника", "Пауза: окно остаётся, но анализ останавливается."),
                 "toggle_overlay": ("Показать / скрыть окно", "Убрать окно с экрана, например в напряжённой драке."),
                 "enemies": ("Ввести героев противника", "Поле ввода появится прямо поверх игры. Enter — применить, Esc — закрыть."),
                 "ask_ai": ("Получить совет", "Работает без ключа. С ключом Claude советы пишет ИИ.")}
        grid = tk.Frame(self.body, bg=BG)
        grid.pack(fill="x")
        for r, (k, (t, tip)) in enumerate(names.items()):
            lbl = tk.Label(grid, text=t, bg=BG, fg=TXT, font=F(10), anchor="w")
            lbl.grid(row=r, column=0, sticky="w", pady=6)
            Tooltip(lbl, tip)
            e = tk.Entry(grid, textvariable=self.v_hk[k], width=12, justify="center", bg=CARD2, fg=WARN,
                         font=F(11, "bold"), relief="flat", insertontime=0, highlightthickness=1,
                         highlightbackground=LINE, highlightcolor=ACC, cursor="hand2")
            e.grid(row=r, column=1, padx=16, ipady=5)
            e.bind("<Key>", lambda ev, var=self.v_hk[k]: self.capture(ev, var))
        button(self.body, "Вернуть стандартные (F9, F8, F7, F10)", self.reset_hotkeys, "ghost"
               ).pack(anchor="w", pady=(10, 0))
        hint_box(self.body, "Лучше выбирать клавиши F1–F12, которые не заняты в Dota 2. "
                            "Можно и сочетания: зажмите Ctrl или Alt и нажмите клавишу.").pack(fill="x", pady=(14, 0))

    def capture(self, ev, var):
        key = ev.keysym.lower()
        if key == "tab":
            return None  # обычный переход между полями
        if key in ("control_l", "control_r", "alt_l", "alt_r", "shift_l", "shift_r"):
            return "break"
        mods = []
        if ev.state & 0x4:
            mods.append("ctrl")
        alt_mask = 0x20000 if sys.platform == "win32" else 0x8
        if ev.state & alt_mask:
            mods.append("alt")
        if ev.state & 0x1:
            mods.append("shift")
        var.set("+".join(mods + [key]))
        return "break"

    def reset_hotkeys(self):
        for k, v in {"toggle_overlay": "f8", "toggle_assistant": "f9", "enemies": "f7", "ask_ai": "f10"}.items():
            self.v_hk[k].set(v)

    def leave4(self):
        vals = [v.get() for v in self.v_hk.values()]
        if len(set(vals)) != len(vals) or not all(vals):
            messagebox.showwarning("Горячие клавиши", "Клавиши не должны быть пустыми или повторяться.")
            return False
        return True

    # ---------- 5. настройка игры ----------
    def page5(self):
        self.head("Настройка Dota 2", "Два параметра в игре, без них помощник не получит данные или не будет виден.")
        c = tk.Frame(self.body, bg=CARD, highlightthickness=1, highlightbackground=LINE)
        c.pack(fill="x", pady=4)
        tk.Label(c, text="1. Параметр запуска  -gamestateintegration", bg=CARD, fg=TXT, font=F(11, "bold")
                 ).pack(anchor="w", padx=14, pady=(10, 2))
        self.lo_status = tk.Label(c, text="", bg=CARD, font=F(10, "bold"))
        self.lo_status.pack(anchor="w", padx=14)
        row = tk.Frame(c, bg=CARD)
        row.pack(anchor="w", padx=14, pady=8)
        self.b_auto = button(row, "Добавить автоматически", self.auto_launch, "ok")
        self.b_auto.pack(side="left")
        Tooltip(self.b_auto, "Пропишу параметр в настройки Steam (сделаю резервную копию). "
                             "Steam перед этим нужно полностью закрыть.")
        button(row, "Скопировать параметр", self.copy_opt).pack(side="left", padx=8)
        button(row, "Проверить", self.refresh_lo, "ghost").pack(side="left")
        tk.Label(c, text="Вручную: Steam → Библиотека → Dota 2 → правый клик → Свойства → "
                         "Общие → Параметры запуска → вставьте  -gamestateintegration",
                 bg=CARD, fg=DIM, font=F(9), wraplength=660, justify="left").pack(anchor="w", padx=14, pady=(0, 10))

        c2 = tk.Frame(self.body, bg=CARD, highlightthickness=1, highlightbackground=LINE)
        c2.pack(fill="x", pady=8)
        tk.Label(c2, text="2. Режим экрана «Окно без рамки»", bg=CARD, fg=TXT, font=F(11, "bold")
                 ).pack(anchor="w", padx=14, pady=(10, 2))
        tk.Label(c2, text="В игре: Настройки → Видео → Режим экрана → «Окно без рамки» (Borderless window).\n"
                          "В полноэкранном режиме Windows не покажет окно помощника поверх игры.",
                 bg=CARD, fg=DIM, font=F(9), justify="left", wraplength=660).pack(anchor="w", padx=14, pady=(0, 10))
        self.refresh_lo()

    def refresh_lo(self):
        st = core.launch_option_state()
        if st is True:
            self.lo_status.configure(text="✔  Уже добавлен", fg=OK)
            self.b_auto.configure(state="disabled")
        elif st is False:
            self.lo_status.configure(text="✖  Не добавлен", fg=BAD)
            self.b_auto.configure(state="normal")
        else:
            self.lo_status.configure(text="?  Не удалось проверить: добавьте вручную или кнопкой", fg=WARN)
            self.b_auto.configure(state="normal")

    def copy_opt(self):
        self.clipboard_clear()
        self.clipboard_append(core.LAUNCH_OPT)
        self.lo_status.configure(text="📋  Скопировано: вставьте в «Параметры запуска»", fg=WARN)

    def auto_launch(self):
        if core.steam_running():
            messagebox.showwarning("Steam запущен",
                                   "Полностью закройте Steam (значок в трее → «Выход») и нажмите кнопку ещё раз.\n\n"
                                   "Иначе Steam перезапишет настройку при выходе.")
            return
        try:
            n = core.add_launch_option()
        except OSError as e:
            messagebox.showerror("Ошибка", f"Не удалось изменить настройки Steam:\n{e}")
            return
        if n == 0 and core.launch_option_state() is not True:
            messagebox.showinfo("Не получилось", "Не нашёл настройки Dota 2 в профиле Steam. "
                                                 "Добавьте параметр вручную: кнопка «Скопировать параметр».")
        self.refresh_lo()

    # ---------- 6. установка ----------
    def page6(self):
        self.head("Всё готово к установке", "Проверьте выбор и нажмите «Установить».")
        dota = core.normalize_dota_path(self.v_path.get())
        rows = [("Dota 2", dota),
                ("ИИ-помощник", "да"),
                ("ИИ-бот для лобби", "да" if self.v_bots.get() else "нет"),
                ("Ярлыки", "да" if self.v_short.get() else "нет"),
                ("Советник", "Claude (ИИ)" if self.v_key.get().strip() else "встроенный, бесплатно"),
                ("Клавиши", ", ".join(f"{v.get().upper()}" for v in self.v_hk.values()))]
        grid = tk.Frame(self.body, bg=CARD, highlightthickness=1, highlightbackground=LINE)
        grid.pack(fill="x")
        for r, (k, v) in enumerate(rows):
            tk.Label(grid, text=k, bg=CARD, fg=DIM, font=F(10), anchor="w").grid(row=r, column=0, sticky="w", padx=14, pady=3)
            tk.Label(grid, text=v, bg=CARD, fg=TXT, font=F(10), anchor="w", wraplength=430, justify="left"
                     ).grid(row=r, column=1, sticky="w", padx=8, pady=3)
        self.log = tk.Text(self.body, height=7, bg="#0b0e12", fg=TXT, font=F(9), relief="flat",
                           highlightthickness=1, highlightbackground=LINE)
        self.log.pack(fill="both", expand=True, pady=(12, 0))
        self.log.tag_configure("ok", foreground=OK)
        self.log.tag_configure("err", foreground=BAD)
        self.log.tag_configure("dim", foreground=DIM)
        self.log.insert("end", "Нажмите «Установить»…\n", "dim")
        self.b_next.configure(text="Установить", command=self.do_install)

    def do_install(self):
        self.b_next.configure(state="disabled")
        self.b_back.configure(state="disabled")
        self.log.delete("1.0", "end")
        q = queue.Queue()
        # значения полей читаем здесь, в основном потоке
        cfg = self.app.cfg
        dota = core.normalize_dota_path(self.v_path.get())
        want_bots, want_short = self.v_bots.get(), self.v_short.get()
        cfg.update(dota_path=dota, install_bots=want_bots, autostart_assistant=self.v_autostart.get(),
                   auto_update_check=self.v_upd.get(),
                   anthropic_api_key=self.v_key.get().strip(), ai_model=self.v_model.get())
        cfg["hotkeys"] = {k: v.get() for k, v in self.v_hk.items()}

        def work():
            try:
                core.install_gsi(dota, cfg)
                q.put(("ok", "✔ Подключение к Dota 2 (Game State Integration)"))
                if want_bots:
                    _, backup = core.install_bots(dota)
                    q.put(("ok", "✔ ИИ-бот для лобби"))
                    if backup:
                        q.put(("dim", "   прежние скрипты ботов сохранены: " + backup))
                exe = core.install_program()
                if exe:
                    q.put(("ok", "✔ Программа скопирована в " + os.path.dirname(exe)))
                if want_short:
                    n = core.create_shortcuts(exe)
                    q.put(("ok" if n else "dim", "✔ Ярлыки созданы" if n else "   ярлыки не созданы (только Windows)"))
                cfg["installed"] = True
                save_config(cfg)
                q.put(("ok", "✔ Настройки сохранены"))
                if core.launch_option_state() is not True:
                    q.put(("err", "! Не забудьте параметр запуска -gamestateintegration (шаг 6)"))
                q.put(("done", None))
            except Exception as e:
                q.put(("err", f"✖ Ошибка: {e}"))
                q.put(("fail", None))

        def poll():
            while not q.empty():
                tag, msg = q.get()
                if tag == "done":
                    self.done = True
                    self.log.insert("end", "\nГотово! Запускайте Dota 2 и играйте.\n", "ok")
                    self.b_next.configure(text="Открыть панель  →", state="normal", command=self.app.show_panel)
                    self.b_cancel.configure(state="disabled")
                    return
                if tag == "fail":
                    self.b_next.configure(text="Повторить", state="normal")
                    self.b_back.configure(state="normal")
                    return
                self.log.insert("end", msg + "\n", tag)
            self.after(100, poll)

        threading.Thread(target=work, daemon=True).start()
        poll()


# ================================================================ Панель управления
class Panel(tk.Frame):
    def __init__(self, app):
        super().__init__(app, bg=BG)
        self.app = app
        cfg = app.cfg

        top = tk.Frame(self, bg=SIDE)
        top.pack(fill="x")
        tk.Label(top, text="DOTA AI", bg=SIDE, fg=ACC, font=F(18, "bold")).pack(side="left", padx=(22, 8), pady=14)
        tk.Label(top, text="панель управления", bg=SIDE, fg=DIM, font=F(10)).pack(side="left", pady=(8, 0))
        self.chips = tk.Frame(top, bg=SIDE)
        self.chips.pack(side="right", padx=16)
        self.chip_game = self.chip("Dota 2")
        self.chip_lo = self.chip("Параметр запуска")
        self.chip_bot = self.chip("ИИ-бот")
        Tooltip(self.chip_lo, "Параметр запуска -gamestateintegration в Steam. Настраивается в ⚙ Настройки → шаг 6.")

        # полоса «доступно обновление» (скрыта, пока нечего показать)
        self.banner = tk.Frame(self, bg="#1f3a2a")
        self.banner_text = tk.Label(self.banner, text="", bg="#1f3a2a", fg="#d8f5e1", font=F(10, "bold"))
        self.banner_text.pack(side="left", padx=16, pady=8)
        self.banner_btns = tk.Frame(self.banner, bg="#1f3a2a")
        self.banner_btns.pack(side="right", padx=12)

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=20, pady=14)
        self.body_frame = body
        left = tk.Frame(body, bg=BG)
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(body, bg=BG, width=330)
        right.pack_propagate(False)
        right.pack(side="left", fill="y", padx=(14, 0))

        # --- большой переключатель
        sw = self.card(left, "Помощник в матче")
        self.b_toggle = tk.Button(sw, text="", command=app.toggle_assistant, bd=0, relief="flat",
                                  font=F(14, "bold"), cursor="hand2", pady=12, highlightthickness=0)
        self.b_toggle.pack(fill="x", padx=14, pady=(4, 8))
        row = tk.Frame(sw, bg=CARD)
        row.pack(fill="x", padx=14, pady=(0, 12))
        self.b_overlay = button(row, "Скрыть окно", app.toggle_overlay)
        self.b_overlay.pack(side="left")
        Tooltip(self.b_overlay, f"Горячая клавиша: {cfg['hotkeys']['toggle_overlay'].upper()}")
        b_ai = button(row, "🧠 Совет", app.ask_ai)
        b_ai.pack(side="left", padx=8)
        Tooltip(b_ai, f"Горячая клавиша: {cfg['hotkeys']['ask_ai'].upper()}. Советы на ближайшие минуты — работает без ключа.")

        # --- враги
        en = self.card(left, "Герои противника")
        self.v_enemies = tk.StringVar()
        row = tk.Frame(en, bg=CARD)
        row.pack(fill="x", padx=14)
        self.e_enemies = entry(row, self.v_enemies, 40)
        self.e_enemies.pack(side="left", fill="x", expand=True, ipady=6)
        self.e_enemies.bind("<Return>", lambda e: self.apply_enemies())
        button(row, "Применить", self.apply_enemies, "primary").pack(side="left", padx=(8, 0))
        self.enemy_info = tk.Label(en, text="Пример: pa, хускар, рики, войд, lina  (Enter — применить)",
                                   bg=CARD, fg=DIM, font=F(9), anchor="w", justify="left", wraplength=470)
        self.enemy_info.pack(fill="x", padx=14, pady=(6, 12))

        # --- сейчас в игре
        live = self.card(left, "Сейчас в игре")
        self.live = tk.Label(live, text="", bg=CARD, fg=TXT, font=F(10), anchor="w", justify="left")
        self.live.pack(fill="x", padx=14, pady=(0, 12))

        # --- правая колонка: бот и настройки
        bot = self.card(right, "ИИ-бот для лобби")
        self.bot_text = tk.Label(bot, text="", bg=CARD, fg=DIM, font=F(9), justify="left", wraplength=295, anchor="w")
        self.bot_text.pack(fill="x", padx=14)
        row = tk.Frame(bot, bg=CARD)
        row.pack(fill="x", padx=14, pady=10)
        button(row, "Установить / обновить", self.install_bot, padx=10).pack(side="left")
        b = button(row, "Сборки", self.open_builds, "ghost", padx=10)
        b.pack(side="left", padx=4)
        Tooltip(b, "Открыть builds.lua — какие вещи покупает бот")

        st = self.card(right, "Клавиши")
        hk = cfg["hotkeys"]
        for k, t in (("toggle_assistant", "вкл/выкл помощника"), ("toggle_overlay", "показать/скрыть окно"),
                     ("enemies", "ввести врагов"), ("ask_ai", "совет")):
            r = tk.Frame(st, bg=CARD)
            r.pack(fill="x", padx=14, pady=1)
            tk.Label(r, text=hk[k].upper(), bg=CARD2, fg=WARN, font=F(9, "bold"), width=8).pack(side="left")
            tk.Label(r, text=t, bg=CARD, fg=TXT, font=F(9)).pack(side="left", padx=8)
        tk.Frame(st, bg=CARD, height=10).pack()

        bottom = tk.Frame(right, bg=BG)
        bottom.pack(fill="x", pady=(6, 0))
        button(bottom, "⚙  Настройки", app.show_wizard).pack(fill="x", pady=2)
        b_upd = button(bottom, f"⟳  Обновления (версия {VERSION})", lambda: app.check_updates(silent=False))
        b_upd.pack(fill="x", pady=2)
        Tooltip(b_upd, "Проверить, вышла ли новая версия, и установить её в один клик")
        button(bottom, "Удалить из Dota 2", self.uninstall, "danger").pack(fill="x", pady=2)

        self.refresh_static()

    def show_banner(self, text, buttons=(), color="#1f3a2a"):
        for w in self.banner_btns.winfo_children():
            w.destroy()
        for w in (self.banner, self.banner_text, self.banner_btns):
            w.configure(bg=color)
        self.banner_text.configure(text=text, bg=color)
        for label, cmd, kind in buttons:
            button(self.banner_btns, label, cmd, kind, pady=4).pack(side="left", padx=4, pady=4)
        self.banner.pack(fill="x", before=self.body_frame)

    def hide_banner(self):
        self.banner.pack_forget()

    def card(self, parent, title):
        c = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=LINE)
        c.pack(fill="x", pady=(0, 12))
        tk.Label(c, text=title.upper(), bg=CARD, fg=DIM, font=F(8, "bold"), anchor="w").pack(fill="x", padx=14, pady=(10, 6))
        return c

    def chip(self, text):
        l = tk.Label(self.chips, text=text, bg=CARD2, fg=DIM, font=F(9), padx=10, pady=3)
        l.pack(side="left", padx=4)
        return l

    def set_chip(self, chip, text, state):
        chip.configure(text=text, fg={True: OK, False: BAD, None: WARN}[state])

    # ---------- обновление ----------
    def refresh_static(self):
        s = core.status(self.app.cfg.get("dota_path"))
        lo = s["launch_option"]
        self.set_chip(self.chip_lo, ("✔ " if lo else "✖ " if lo is False else "? ") + "параметр запуска", lo)
        self.set_chip(self.chip_bot, ("✔ " if s["bots"] else "— ") + "ИИ-бот", True if s["bots"] else None)
        self.bot_text.configure(
            text=("Установлен. " if s["bots"] else "Не установлен. ") +
                 "Чтобы включить: создайте лобби → Изменить настройки → Bots → «Local Dev Script». "
                 "Чтобы выключить, выберите «Default Bots».")

    def tick(self):
        a = self.app
        on = a.overlay is not None and a.overlay.enabled
        self.b_toggle.configure(text="●  ПОМОЩНИК ВКЛЮЧЁН" if on else "○  ПОМОЩНИК ВЫКЛЮЧЕН",
                                bg="#2e7d4f" if on else "#3a2a2a", fg="white" if on else "#f0b0aa",
                                activebackground="#379660" if on else "#4a3030", activeforeground="white")
        self.b_overlay.configure(text="Скрыть окно" if (a.overlay and a.overlay.visible) else "Показать окно")
        connected = a.server is not None and a.server.connected
        self.set_chip(self.chip_game, "● Dota 2 подключена" if connected else "○ Dota 2 не запущена",
                      True if connected else None)
        stt = a.advisor.state if a.advisor else {}
        h, p, m = stt.get("hero") or {}, stt.get("player") or {}, stt.get("map") or {}
        if connected and h.get("name"):
            self.live.configure(text=f"{a.od.hero_name(h['name'])}, уровень {h.get('level', '?')}   •   "
                                     f"{fmt_time(m.get('clock_time', 0))}   •   золото {p.get('gold', 0)}   •   "
                                     f"{p.get('kills', 0)}/{p.get('deaths', 0)}/{p.get('assists', 0)}", fg=TXT)
        elif connected:
            self.live.configure(text="Игра запущена, жду начала матча или демо-героя.", fg=DIM)
        else:
            self.live.configure(text="Запустите Dota 2. Если игра уже запущена, а статус не меняется, "
                                     "проверьте параметр запуска.", fg=DIM)

    # ---------- действия ----------
    def apply_enemies(self):
        if not self.app.advisor:
            return
        found, unknown = self.app.advisor.set_enemies(self.v_enemies.get())
        names = ", ".join(self.app.od.hero_name(e) for e in found)
        if unknown:
            self.enemy_info.configure(text=f"Не узнал: {', '.join(unknown)}. Понял: {names or '—'}", fg=BAD)
        else:
            self.enemy_info.configure(text=f"✔ Враги: {names}" if names else "Список очищен", fg=OK)
            if self.app.overlay:
                self.app.overlay.ai_lines = []

    def focus_enemies(self):
        self.e_enemies.focus_set()
        self.e_enemies.select_range(0, "end")

    def install_bot(self):
        try:
            _, backup = core.install_bots(self.app.cfg["dota_path"])
            msg = "ИИ-бот установлен." + (f"\nПрежние скрипты сохранены в:\n{backup}" if backup else "")
            messagebox.showinfo("ИИ-бот", msg)
        except Exception as e:
            messagebox.showerror("ИИ-бот", f"Не удалось установить:\n{e}")
        self.refresh_static()

    def open_builds(self):
        path = os.path.join(core.bots_path(self.app.cfg["dota_path"]), "builds.lua")
        if not os.path.exists(path):
            messagebox.showinfo("Сборки", "Сначала установите ИИ-бота.")
            return
        if sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", path])

    def uninstall(self):
        if not messagebox.askyesno("Удаление", "Удалить помощника и ИИ-бота из папки Dota 2 и убрать ярлыки?\n"
                                               "Настройки программы останутся."):
            return
        removed = core.uninstall(self.app.cfg.get("dota_path"))
        self.app.cfg["installed"] = False
        save_config(self.app.cfg)
        messagebox.showinfo("Удаление", "Удалено: " + (", ".join(removed) or "ничего не найдено"))
        self.app.show_wizard()


# ================================================================ Приложение
class App(tk.Tk):
    def __init__(self, force_setup=False):
        super().__init__()
        self.cfg = load_config()
        self.title("Dota AI Assistant")
        self.configure(bg=BG)
        self.geometry("1000x650")
        self.minsize(960, 620)
        self._set_icon()
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground=CARD2, background=CARD2, foreground=TXT,
                        arrowcolor=TXT, bordercolor=LINE, padding=5)
        style.map("TCombobox", fieldbackground=[("readonly", CARD2)], foreground=[("readonly", TXT)],
                  selectbackground=[("readonly", CARD2)], selectforeground=[("readonly", TXT)])
        self.option_add("*TCombobox*Listbox.background", CARD2)
        self.option_add("*TCombobox*Listbox.foreground", TXT)

        self.frame = None
        self.server = self.overlay = self.advisor = self.ai = None
        self.od = OpenDota(enabled=self.cfg.get("use_opendota", True))
        self.events = queue.Queue()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        updater.cleanup_old()
        self.update_info = None
        if force_setup or not self.cfg.get("installed"):
            self.show_wizard()
        else:
            self.show_panel()
            if "--updated" in sys.argv and isinstance(self.frame, Panel):
                self.frame.show_banner(f"✔  Программа обновлена до версии {VERSION}",
                                       [("OK", self.frame.hide_banner, "ok")])
            elif self.cfg.get("auto_update_check", True) and "--selftest" not in sys.argv:
                self.after(1500, lambda: self.check_updates(silent=True))
        self.after(500, self.loop)

    def _set_icon(self):
        try:
            from paths import resource
            ico = resource("icon.ico")
            if sys.platform == "win32" and os.path.exists(ico):
                self.iconbitmap(ico)
            elif os.path.exists(resource("icon.png")):
                self.iconphoto(True, tk.PhotoImage(file=resource("icon.png")))
        except tk.TclError:
            pass

    # ---------- экраны ----------
    def _swap(self, frame):
        if self.frame:
            self.frame.destroy()
        self.frame = frame
        frame.pack(fill="both", expand=True)

    def show_wizard(self):
        self._swap(Wizard(self))

    def show_panel(self):
        self.cfg = load_config() if os.path.exists(self._cfg_path()) else self.cfg
        self._swap(Panel(self))
        self.start_backend()

    @staticmethod
    def _cfg_path():
        from paths import CONFIG_PATH
        return CONFIG_PATH

    # ---------- помощник ----------
    def start_backend(self):
        cfg = self.cfg
        if self.advisor is None:
            timers = [tuple(t) for t in cfg.get("timers", [])] or None
            self.advisor = Advisor(self.od, timers=timers, timer_warn=cfg.get("timer_warning_seconds", 20))
            threading.Thread(target=self.od.load_constants, daemon=True).start()
        self.ai = AIAdvisor(cfg.get("anthropic_api_key", ""), cfg.get("ai_model", "claude-haiku-5-5"))
        if self.server is None:
            import time as _t
            for attempt in range(12):  # после обновления старая версия может ещё закрываться
                try:
                    self.server = GSIServer(cfg["gsi_port"], cfg["gsi_token"], self.advisor.update)
                    self.server.start()
                    break
                except OSError:
                    _t.sleep(0.5)
            if self.server is None:
                messagebox.showerror("Порт занят", f"Порт {cfg['gsi_port']} уже занят.\n"
                                                   "Скорее всего программа уже запущена — проверьте панель задач.")
                self.destroy()
                return
        if self.overlay is None:
            self.overlay = Overlay(self, cfg, self.advisor, self.ai, on_enemies=self.enemies_from_overlay)
            self.overlay.set_enabled(cfg.get("autostart_assistant", True))
        else:
            self.overlay.ai = self.ai
            self.overlay.cfg = cfg
        self.bind_hotkeys()

    def bind_hotkeys(self):
        try:
            import keyboard
        except Exception as e:  # нет пакета — работают кнопки
            log("Горячие клавиши недоступны:", e)
            return
        for h in getattr(self, "_hotkey_handles", []):
            try:
                keyboard.remove_hotkey(h)
            except (KeyError, ValueError, AttributeError):
                pass
        self._hotkey_handles = []
        hk = self.cfg["hotkeys"]
        for name, ev in (("toggle_overlay", "overlay"), ("toggle_assistant", "assistant"),
                         ("enemies", "enemies"), ("ask_ai", "ai")):
            try:
                self._hotkey_handles.append(keyboard.add_hotkey(hk[name], lambda e=ev: self.events.put(e)))
            except Exception as e:  # неверная клавиша или нет прав — работают кнопки
                log(f"Горячая клавиша {hk[name]!r} не назначена:", e)

    # ---------- обновления ----------
    def check_updates(self, silent=True):
        def work():
            info = updater.check(VERSION)
            self.events.put(("update_result", info, silent))
        threading.Thread(target=work, daemon=True).start()
        if not silent and isinstance(self.frame, Panel):
            self.frame.show_banner("Проверяю обновления…", color="#22303f")

    def on_update_result(self, info, silent):
        panel = self.frame if isinstance(self.frame, Panel) else None
        if "error" in info:
            log("Обновления:", info["error"])
            if panel and not silent:
                panel.show_banner("Не удалось проверить обновления: " + info["error"],
                                  [("Открыть страницу", lambda: webbrowser.open(updater.RELEASES_PAGE), "normal"),
                                   ("✕", panel.hide_banner, "ghost")], color="#3a2a1f")
            return
        self.update_info = info
        if info["available"]:
            if panel:
                panel.show_banner(f"⬆  Доступна новая версия {info['version']} (у вас {VERSION})",
                                  [("Обновить", lambda: self.start_update(info), "primary"),
                                   ("Что нового", lambda: self.show_notes(info), "normal"),
                                   ("Позже", panel.hide_banner, "ghost")])
        elif panel and not silent:
            panel.show_banner(f"✔  У вас последняя версия ({VERSION})", [("OK", panel.hide_banner, "ok")])

    def show_notes(self, info):
        messagebox.showinfo(f"Что нового в {info['version']}", info.get("notes") or "Описание не указано.")

    def start_update(self, info):
        if not getattr(sys, "frozen", False):
            webbrowser.open(info.get("page") or updater.RELEASES_PAGE)
            return
        dlg = tk.Toplevel(self)
        dlg.title("Обновление")
        dlg.configure(bg=BG)
        dlg.geometry("420x150")
        dlg.transient(self)
        dlg.grab_set()
        tk.Label(dlg, text=f"Скачиваю версию {info['version']}…", bg=BG, fg=TXT, font=F(11, "bold")
                 ).pack(anchor="w", padx=20, pady=(18, 8))
        bar = ttk.Progressbar(dlg, length=380, mode="determinate", maximum=100)
        bar.pack(padx=20)
        status = tk.Label(dlg, text="", bg=BG, fg=DIM, font=F(9))
        status.pack(anchor="w", padx=20, pady=8)
        q = queue.Queue()

        def work():
            try:
                path = updater.download(info["url"], info.get("size", 0),
                                        progress=lambda d, t: q.put(("p", d, t)))
                q.put(("done", path, 0))
            except Exception as e:
                q.put(("err", str(e), 0))

        def poll():
            while not q.empty():
                kind, a, b = q.get()
                if kind == "p":
                    bar["value"] = a * 100 / b if b else 0
                    status.configure(text=f"{a / 1048576:.1f} из {b / 1048576:.1f} МБ" if b else f"{a / 1048576:.1f} МБ")
                elif kind == "done":
                    status.configure(text="Устанавливаю и перезапускаю…")
                    dlg.update()
                    try:
                        save_config(self.cfg)
                        updater.apply_and_restart(a)
                    except Exception as e:
                        messagebox.showerror("Обновление", f"Не удалось установить обновление:\n{e}", parent=dlg)
                        dlg.destroy()
                        return
                    if self.server:
                        self.server.stop()
                    os._exit(0)
                else:
                    messagebox.showerror("Обновление", f"Не удалось скачать обновление:\n{a}", parent=dlg)
                    dlg.destroy()
                    return
            dlg.after(100, poll)

        threading.Thread(target=work, daemon=True).start()
        poll()

    def toggle_assistant(self):
        if self.overlay:
            self.overlay.toggle_enabled()
            self.cfg["autostart_assistant"] = self.overlay.enabled

    def toggle_overlay(self):
        if self.overlay:
            self.overlay.toggle_visible()

    def ask_ai(self):
        if self.overlay:
            if not self.overlay.visible:
                self.overlay.set_visible(True)
            self.overlay.ask_ai()

    def open_enemies(self):
        """F7: ввод врагов прямо поверх игры."""
        if self.overlay:
            self.overlay.open_enemy_input()
        else:
            self.open_panel_enemies()

    def enemies_from_overlay(self, text):
        if isinstance(self.frame, Panel):
            self.frame.v_enemies.set(text)
            self.frame.apply_enemies()

    def open_panel_enemies(self):
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(300, lambda: self.attributes("-topmost", False))
        self.focus_force()
        if isinstance(self.frame, Panel):
            self.frame.focus_enemies()

    def loop(self):
        while not self.events.empty():
            ev = self.events.get()
            if isinstance(ev, tuple) and ev[0] == "update_result":
                self.on_update_result(ev[1], ev[2])
                continue
            {"overlay": self.toggle_overlay, "assistant": self.toggle_assistant,
             "enemies": self.open_enemies, "ai": self.ask_ai}[ev]()
        connected = self.server is not None and self.server.connected
        # матч начался — убираем панель, чтобы не мешала; всё управление в окне поверх игры
        if connected and not getattr(self, "_auto_minimized", False) and self.cfg.get("minimize_panel_in_game", True):
            self._auto_minimized = True
            if isinstance(self.frame, Panel) and "--selftest" not in sys.argv:
                self.iconify()
        if self.overlay:
            self.overlay.render(connected)
        if isinstance(self.frame, Panel):
            self.frame.tick()
        self.after(500, self.loop)

    def on_close(self):
        if self.cfg.get("installed"):
            save_config(self.cfg)  # запоминаем положение окна и состояние вкл/выкл
        self.destroy()
        os._exit(0)


def main():
    if "--selftest" in sys.argv:
        import selftest
        selftest.main()
        return
    App(force_setup="--setup" in sys.argv).mainloop()


if __name__ == "__main__":
    main()
