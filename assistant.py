"""Ядро помощника: приём данных Game State Integration и окно-оверлей поверх игры.

Помощник только читает данные GSI (официально разрешено Valve) и ничего не нажимает в игре.
Запускается из app.py (панель управления); `python assistant.py` — запуск без панели.
"""
import json
import sys
import threading
import time
import tkinter as tk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


# ---------------------------------------------------------------- GSI-сервер
class GSIServer:
    def __init__(self, port, token, on_state):
        self.last_packet = 0.0
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length)
                self.send_response(200)
                self.end_headers()
                try:
                    data = json.loads(body.decode("utf-8"))
                except ValueError:
                    return
                if token and (data.get("auth") or {}).get("token") != token:
                    return
                server.last_packet = time.time()
                on_state(data)

            def log_message(self, *a):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)

    def start(self):
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    @property
    def connected(self):
        return time.time() - self.last_packet < 35  # heartbeat GSI = 30 c


# ---------------------------------------------------------------- фокус окна (Windows)
def _foreground_window():
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        return ctypes.windll.user32.GetForegroundWindow()
    except Exception:
        return None


def _restore_window(hwnd):
    if not hwnd:
        return
    try:
        import ctypes
        ctypes.windll.user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


# ---------------------------------------------------------------- Оверлей
class Overlay:
    """Полупрозрачное окно поверх игры. Создаётся как Toplevel внутри приложения."""

    def __init__(self, master, cfg, advisor, ai, on_enemies=None):
        self.cfg = cfg
        self.advisor = advisor
        self.ai = ai
        self.on_enemies = on_enemies
        self.enabled = True
        self.visible = True
        self.ai_lines = []

        o = cfg["overlay"]
        self.win = tk.Toplevel(master)
        self.win.title("Dota AI — оверлей")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        try:
            self.win.attributes("-alpha", o.get("opacity", 0.85))
        except tk.TclError:
            pass
        if o.get("x") is None or o.get("y") is None:
            o["x"], o["y"] = self.inventory_position()
        self.win.geometry(f"{o['width']}x{o['height']}+{o['x']}+{o['y']}")
        self.win.configure(bg="#11151c")

        bar = tk.Frame(self.win, bg="#1d2633")
        bar.pack(fill="x")
        self.title = tk.Label(bar, text="● Помощник ВКЛ", fg="#5fd068", bg="#1d2633",
                              font=("Segoe UI", 10, "bold"))
        self.title.pack(side="left", padx=6, pady=3)
        for txt, cmd in (("—", self.toggle_visible), ("📍", self.snap_to_inventory), ("Совет", self.ask_ai),
                         ("Враги", self.open_enemy_input), ("Вкл/Выкл", self.toggle_enabled)):
            tk.Button(bar, text=txt, command=cmd, bg="#2a3546", fg="white", bd=0, relief="flat",
                      activebackground="#3a4a60", activeforeground="white",
                      font=("Segoe UI", 8), padx=6, highlightthickness=0).pack(side="right", padx=2, pady=2)
        for w in (bar, self.title):
            w.bind("<ButtonPress-1>", self._start_move)
            w.bind("<B1-Motion>", self._move)
            w.bind("<ButtonRelease-1>", self._end_move)

        # поле ввода врагов прямо поверх игры (F7)
        self.enemy_bar = tk.Frame(self.win, bg="#2a1d1d")
        tk.Label(self.enemy_bar, text="Враги:", bg="#2a1d1d", fg="#f0b429",
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(6, 4), pady=4)
        self.enemy_var = tk.StringVar()
        self.enemy_entry = tk.Entry(self.enemy_bar, textvariable=self.enemy_var, bg="#11151c", fg="white",
                                    insertbackground="white", relief="flat", font=("Segoe UI", 10))
        self.enemy_entry.pack(side="left", fill="x", expand=True, ipady=3, pady=4)
        tk.Label(self.enemy_bar, text="Enter", bg="#2a1d1d", fg="#8a94a6",
                 font=("Segoe UI", 8)).pack(side="left", padx=6)
        self.enemy_entry.bind("<Return>", lambda e: self.apply_enemy_input())
        self.enemy_entry.bind("<Escape>", lambda e: self.close_enemy_input())
        self.enemy_msg = ""
        self._prev_window = None

        hk = cfg["hotkeys"]
        self.footer = tk.Label(self.win, bg="#161c25", fg="#6f7a8b", font=("Segoe UI", 8),
                               text=f"{hk['toggle_assistant'].upper()} вкл/выкл · {hk['enemies'].upper()} враги · "
                                    f"{hk['ask_ai'].upper()} совет · {hk['toggle_overlay'].upper()} скрыть")
        self.footer.pack(side="bottom", fill="x")

        fs = o.get("font_size", 10)
        self.text = tk.Text(self.win, bg="#11151c", fg="#e6e6e6", bd=0, wrap="word",
                            font=("Segoe UI", fs), padx=8, pady=6, highlightthickness=0)
        self.text.pack(fill="both", expand=True)
        self.text.tag_configure("h", foreground="#f0b429", font=("Segoe UI", fs, "bold"))
        self.text.tag_configure("dim", foreground="#8a94a6")
        self.text.tag_configure("item", lmargin2=50, spacing1=2, spacing3=2)
        from icons import IconCache
        self.icons = IconCache(advisor.od)

    # ---------- положение: справа над инвентарём ----------
    def inventory_position(self):
        o = self.cfg["overlay"]
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        hud = int(sh * 0.23)  # нижняя панель Dota (инвентарь) — примерно 23% высоты экрана
        return max(0, sw - o["width"] - 12), max(0, sh - hud - o["height"] - 8)

    def snap_to_inventory(self):
        x, y = self.inventory_position()
        self.cfg["overlay"]["x"], self.cfg["overlay"]["y"] = x, y
        self.win.geometry(f"+{x}+{y}")

    # ---------- ввод врагов поверх игры ----------
    def open_enemy_input(self):
        self._prev_window = _foreground_window()
        if not self.visible:
            self.set_visible(True)
        self.enemy_var.set(" ".join(self.advisor.od.hero_name(e) for e in self.advisor.enemies))
        self.enemy_bar.pack(after=self.win.winfo_children()[0], fill="x")
        self.win.lift()
        self.win.focus_force()
        self.enemy_entry.focus_force()
        self.enemy_entry.select_range(0, "end")

    def apply_enemy_input(self):
        found, unknown = self.advisor.set_enemies(self.enemy_var.get())
        names = ", ".join(self.advisor.od.hero_name(e) for e in found)
        self.enemy_msg = (f"Не понял: {', '.join(unknown)}. " if unknown else "") + (f"Враги: {names}" if names else "")
        self.ai_lines = []
        if self.on_enemies:
            self.on_enemies(self.enemy_var.get())
        if not unknown:
            self.close_enemy_input()

    def close_enemy_input(self):
        self.enemy_bar.pack_forget()
        _restore_window(self._prev_window)  # вернуть фокус в Dota 2

    # ---------- перетаскивание (позиция запоминается) ----------
    def _start_move(self, e):
        self._dx, self._dy = e.x, e.y

    def _move(self, e):
        self.win.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def _end_move(self, e):
        self.cfg["overlay"]["x"] = self.win.winfo_x()
        self.cfg["overlay"]["y"] = self.win.winfo_y()

    # ---------- действия ----------
    def set_enabled(self, value):
        self.enabled = value
        self.title.configure(text="● Помощник ВКЛ" if value else "○ Помощник ВЫКЛ",
                             fg="#5fd068" if value else "#d05f5f")

    def toggle_enabled(self):
        self.set_enabled(not self.enabled)

    def set_visible(self, value):
        self.visible = value
        self.win.deiconify() if value else self.win.withdraw()

    def toggle_visible(self):
        self.set_visible(not self.visible)

    def ask_ai(self):
        if not self.ai.available:  # без ключа — встроенный советник, мгновенно и бесплатно
            import local_advisor
            try:
                self.ai_lines = local_advisor.advise(self.advisor)
            except Exception as e:
                self.ai_lines = [f"Ошибка советника: {e}"]
            return
        self.ai_lines = ["Думаю..."]
        situation = self.advisor.summary_for_ai()
        threading.Thread(target=lambda: setattr(self, "ai_lines", self.ai.ask(situation)),
                         daemon=True).start()

    def destroy(self):
        self.win.destroy()

    # ---------- отрисовка ----------
    def render(self, connected):
        if not self.visible:
            return
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not self.enabled:
            t.insert("end", "Помощник на паузе.\nВключить — кнопка «Вкл/Выкл» или горячая клавиша "
                            + self.cfg["hotkeys"]["toggle_assistant"].upper() + ".", "dim")
        elif not self.advisor.state or not connected:
            t.insert("end", "Жду данные от Dota 2...\n\n", "dim")
            t.insert("end", "• Запустите игру и зайдите в матч или демо-героя.\n"
                            "• В параметрах запуска Dota 2 должен стоять -gamestateintegration.\n"
                            "• Режим экрана — «Окно без рамки», иначе окно не будет видно.", "dim")
        else:
            if self.enemy_msg and self.enemy_bar.winfo_ismapped():
                t.insert("end", self.enemy_msg + "\n\n", "dim")
            try:
                sections = self.advisor.analyze()
            except Exception as e:  # не роняем оверлей из-за неожиданных данных
                sections = {"Ошибка анализа": [str(e)]}
            if self.ai_lines:
                sections["Советы ИИ" if self.ai.available else "Советы"] = self.ai_lines
            for title, lines in sections.items():
                t.insert("end", title + "\n", "h")
                for line in lines:
                    if isinstance(line, tuple):  # (предмет, текст) — с картинкой
                        key, txt = line
                        img = self.icons.get(key)
                        if img is not None:
                            idx = t.index("end-1c")
                            t.image_create("end", image=img, padx=2, pady=1)
                            t.tag_add("item", idx)
                            t.insert("end", "  " + txt + "\n", "item")
                        else:
                            t.insert("end", "• " + txt + "\n")
                    else:
                        t.insert("end", "• " + line + "\n")
                t.insert("end", "\n")
        t.configure(state="disabled")


if __name__ == "__main__":
    import app
    app.main()
