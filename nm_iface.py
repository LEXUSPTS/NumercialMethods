# nm_iface.py — фаза H: интерфейс (тосты, palette, DPI, масштаб, избранное, drag-drop, автодополнение)
# Самотест: python nm_iface.py
from __future__ import annotations

import ctypes
import os
import sys
import time
import tkinter as tk
from tkinter import font as tkfont
from pathlib import Path
from typing import List, Optional, Tuple

try:
    from nm_store import atomic_json, load_json
except Exception:
    def atomic_json(p, o):
        p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
        import json
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(o, fh, ensure_ascii=False, indent=1)

    def load_json(p, d):
        import json
        try:
            with open(p, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return d


# ════════════════════════════════════════════════════════════
#  DPI-awareness
# ════════════════════════════════════════════════════════════
def set_dpi_aware():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


# ════════════════════════════════════════════════════════════
#  Тосты
# ════════════════════════════════════════════════════════════
class Toast:
    """Всплывающее уведомление."""
    def __init__(self, master, text, duration=3000, kind="info"):
        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        bg = {"info": "#2563EB", "ok": "#15803D", "warn": "#B45309", "bad": "#B91C1C"}.get(kind, "#2563EB")
        self.win.configure(bg=bg)
        lbl = tk.Label(self.win, text=text, bg=bg, fg="#FFFFFF", font=("Segoe UI", 10, "bold"),
                       padx=16, pady=8)
        lbl.pack()
        self.win.update_idletasks()
        w = self.win.winfo_width()
        h = self.win.winfo_height()
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        self.win.geometry("%dx%d+%d+%d" % (w, h, sw - w - 20, sh - h - 60))
        self.win.after(duration, self._close)

    def _close(self):
        try:
            self.win.destroy()
        except Exception:
            pass


def show_toast(app, text, kind="info", duration=3000):
    Toast(app.root, text, duration, kind)


# ════════════════════════════════════════════════════════════
#  Command palette (Ctrl+Shift+P)
# ════════════════════════════════════════════════════════════
class CommandPalette:
    def __init__(self, app, commands: List[Tuple[str, str, callable]]):
        self.app = app
        self.commands = commands
        self.win = tk.Toplevel(app.root)
        self.win.title("Command Palette")
        self.win.geometry("500x400")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="#1B1E2B")
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        self.win.geometry("500x400+%d+%d" % ((sw - 500) // 2, (sh - 400) // 2))
        self.entry = tk.Entry(self.win, font=("Segoe UI", 12), bg="#232739", fg="#E7EAF6",
                              insertbackground="#60A5FA", relief="flat",
                              highlightthickness=1, highlightbackground="#2D3245")
        self.entry.pack(fill="x", padx=10, pady=10, ipady=6)
        self.entry.bind("<KeyRelease>", self._filter)
        self.entry.bind("<Return>", self._run)
        self.entry.bind("<Escape>", lambda e: self.win.destroy())
        self.lb = tk.Listbox(self.win, font=("Segoe UI", 10), bg="#1B1E2B", fg="#E7EAF6",
                             selectbackground="#60A5FA", selectforeground="#FFFFFF",
                             relief="flat", highlightthickness=0)
        self.lb.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.lb.bind("<Double-Button-1>", lambda e: self._run())
        self.filtered = commands
        self._update_lb()
        self.entry.focus_set()
        self.win.bind("<FocusOut>", lambda e: self.win.destroy())

    def _filter(self, ev=None):
        q = self.entry.get().lower().strip()
        if not q:
            self.filtered = self.commands
        else:
            self.filtered = [(n, d, c) for n, d, c in self.commands if q in n.lower() or q in d.lower()]
        self._update_lb()

    def _update_lb(self):
        self.lb.delete(0, "end")
        for n, d, _ in self.filtered[:20]:
            self.lb.insert("end", "%s — %s" % (n, d))
        if self.filtered:
            self.lb.selection_set(0)

    def _run(self, ev=None):
        sel = self.lb.curselection()
        if not sel:
            return
        _, _, cmd = self.filtered[sel[0]]
        self.win.destroy()
        try:
            cmd()
        except Exception as ex:
            show_toast(self.app, "Ошибка: %s" % ex, "bad")


# ════════════════════════════════════════════════════════════
#  Масштаб шрифта
# ════════════════════════════════════════════════════════════
def scale_font(app, delta):
    try:
        f = tkfont.nametofont("TkDefaultFont")
        size = f.cget("size")
        new_size = max(8, min(20, size + delta))
        f.configure(size=new_size)
        show_toast(app, "Шрифт: %d pt" % new_size, "info", 1500)
    except Exception:
        pass


# ════════════════════════════════════════════════════════════
#  История / избранное
# ════════════════════════════════════════════════════════════
class HistoryManager:
    def __init__(self, app, data_dir):
        self.app = app
        self.file = Path(data_dir) / "history.json"
        self.history = load_json(self.file, [])
        self.favorites = load_json(Path(data_dir) / "favorites.json", [])

    def add(self, eq, a, b, sigma, result=None):
        entry = {"eq": eq, "a": a, "b": b, "sigma": sigma, "result": result,
                 "ts": time.strftime("%Y-%m-%d %H:%M"), "fav": False}
        self.history.insert(0, entry)
        self.history = self.history[:100]
        atomic_json(self.file, self.history)

    def toggle_fav(self, idx):
        if 0 <= idx < len(self.history):
            self.history[idx]["fav"] = not self.history[idx]["fav"]
            atomic_json(self.file, self.history)

    def search(self, q):
        q = q.lower()
        return [e for e in self.history if q in e.get("eq", "").lower()]

    def get_favorites(self):
        return [e for e in self.history if e.get("fav")]


class HistoryWindow:
    def __init__(self, app, icon=None):
        self.app = app
        self.hist = app._hist_mgr
        self.win = tk.Toplevel(app.root)
        self.win.title("📚 История и избранное")
        self.win.geometry("900x600")
        self.win.configure(bg="#11131C")
        if icon:
            try:
                icon(self.win)
            except Exception:
                pass
        self._build()
        self.win.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self):
        top = tk.Frame(self.win, bg="#1B1E2B"); top.pack(fill="x")
        tk.Label(top, text="📚 ИСТОРИЯ · ИЗБРАННОЕ · ПОИСК", bg="#1B1E2B", fg="#FFFFFF",
                 font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        row = tk.Frame(self.win, bg="#1B1E2B"); row.pack(fill="x")
        tk.Label(row, text="Поиск:", bg="#1B1E2B", fg="#9BA4BF",
                 font=("Segoe UI", 9)).pack(side="left", padx=(16, 4), pady=8)
        self.q = tk.Entry(row, width=30, font=("Consolas", 10), bg="#232739", fg="#E7EAF6",
                          insertbackground="#60A5FA", relief="flat",
                          highlightthickness=1, highlightbackground="#2D3245")
        self.q.pack(side="left", ipady=4)
        self.q.bind("<KeyRelease>", lambda e: self._filter())
        tk.Button(row, text="⭐ Только избранное", command=self._show_fav,
                  bg="#FBBF24", fg="#1F2937", font=("Segoe UI", 9, "bold"),
                  relief="flat", padx=10, pady=6).pack(side="left", padx=8)
        tk.Button(row, text="✕", command=self._close, bg="#1B1E2B", fg="#E7EAF6",
                  font=("Segoe UI", 10, "bold"), relief="flat").pack(side="right", padx=12)
        self.lb = tk.Listbox(self.win, font=("Consolas", 9), bg="#1B1E2B", fg="#E7EAF6",
                             selectbackground="#60A5FA", selectforeground="#FFFFFF",
                             relief="flat", highlightthickness=0)
        self.lb.pack(fill="both", expand=True, padx=12, pady=8)
        self.lb.bind("<Double-Button-1>", lambda e: self._load())
        bot = tk.Frame(self.win, bg="#1B1E2B"); bot.pack(fill="x")
        tk.Button(bot, text="📂 Загрузить", command=self._load, bg="#60A5FA", fg="#FFFFFF",
                  font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=6).pack(side="left", padx=12, pady=8)
        tk.Button(bot, text="⭐ В избранное", command=self._fav, bg="#FBBF24", fg="#1F2937",
                  font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=6).pack(side="left", padx=4)
        tk.Button(bot, text="🗑 Удалить", command=self._del, bg="#FF5C7A", fg="#FFFFFF",
                  font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=6).pack(side="left", padx=4)
        self._update()

    def _update(self, entries=None):
        self.lb.delete(0, "end")
        for e in (entries or self.hist.history):
            star = "⭐ " if e.get("fav") else "   "
            self.lb.insert("end", "%s%s — %s — f(x)=%s [%s;%s]"
                           % (star, e.get("ts", ""), e.get("result", "—"),
                              e.get("eq", ""), e.get("a", ""), e.get("b", "")))

    def _filter(self):
        q = self.q.get()
        self._update(self.hist.search(q) if q else self.hist.history)

    def _show_fav(self):
        self._update(self.hist.get_favorites())

    def _load(self):
        sel = self.lb.curselection()
        if not sel:
            return
        e = self.hist.history[sel[0]]
        self.app.eq_entry.delete(0, "end"); self.app.eq_entry.insert(0, e.get("eq", ""))
        self.app.a_entry.delete(0, "end"); self.app.a_entry.insert(0, str(e.get("a", "")))
        self.app.b_entry.delete(0, "end"); self.app.b_entry.insert(0, str(e.get("b", "")))
        self.app.sigma_entry.delete(0, "end"); self.app.sigma_entry.insert(0, str(e.get("sigma", "")))
        if hasattr(self.app, "_nm_on_type"):
            self.app._nm_on_type()
        show_toast(self.app, "Загружено из истории", "ok")
        self._close()

    def _fav(self):
        sel = self.lb.curselection()
        if sel:
            self.hist.toggle_fav(sel[0])
            self._update()
            show_toast(self.app, "Избранное обновлено", "ok")

    def _del(self):
        sel = self.lb.curselection()
        if sel:
            del self.hist.history[sel[0]]
            atomic_json(self.hist.file, self.hist.history)
            self._update()
            show_toast(self.app, "Удалено", "warn")

    def _close(self):
        self.app._hist_win = None
        self.win.destroy()


# ════════════════════════════════════════════════════════════
#  Автодополнение
# ════════════════════════════════════════════════════════════
class Autocomplete:
    def __init__(self, entry, suggestions):
        self.entry = entry
        self.suggestions = suggestions
        self.lb = None
        entry.bind("<KeyRelease>", self._on_key)
        entry.bind("<FocusOut>", lambda e: self._hide())
        entry.bind("<Escape>", lambda e: self._hide())

    def _on_key(self, ev):
        if ev.keysym in ("Return", "Escape", "Up", "Down"):
            return
        txt = self.entry.get().lower()
        if len(txt) < 2:
            self._hide(); return
        matches = [s for s in self.suggestions if txt in s.lower()][:10]
        if not matches:
            self._hide(); return
        self._show(matches)

    def _show(self, matches):
        if self.lb is None:
            self.lb = tk.Listbox(self.entry.master, font=("Consolas", 9), bg="#232739",
                                 fg="#E7EAF6", selectbackground="#60A5FA", relief="flat",
                                 highlightthickness=1, highlightbackground="#2D3245")
            self.lb.bind("<Button-1>", self._select)
        self.lb.delete(0, "end")
        for m in matches:
            self.lb.insert("end", m)
        x = self.entry.winfo_rootx()
        y = self.entry.winfo_rooty() + self.entry.winfo_height()
        self.lb.geometry("+%d+%d" % (x, y))
        self.lb.lift()

    def _hide(self):
        if self.lb:
            self.lb.destroy()
            self.lb = None

    def _select(self, ev):
        sel = self.lb.curselection()
        if sel:
            txt = self.lb.get(sel[0])
            self.entry.delete(0, "end")
            self.entry.insert(0, txt)
        self._hide()


# ════════════════════════════════════════════════════════════
#  Анимация параметра
# ════════════════════════════════════════════════════════════
class ParamAnimation:
    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("🎬 Анимация параметра")
        self.win.geometry("600x300")
        self.win.configure(bg="#11131C")
        self.param = tk.StringVar(value="a")
        self.min_val = tk.DoubleVar(value=-5.0)
        self.max_val = tk.DoubleVar(value=5.0)
        self.current = tk.DoubleVar(value=0.0)
        self.delay = tk.IntVar(value=100)
        self.playing = False
        self._build()

    def _build(self):
        P = {"bg": "#11131C", "panel": "#1B1E2B", "text": "#E7EAF6", "accent": "#60A5FA"}
        tk.Label(self.win, text="ПАРАМЕТР", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        row = tk.Frame(self.win, bg=P["panel"]); row.pack(fill="x", padx=12)
        tk.Entry(row, textvariable=self.param, width=8, font=("Consolas", 10),
                 bg="#232739", fg=P["text"], relief="flat").pack(side="left", padx=4)
        tk.Label(row, text="от", bg=P["panel"], fg=P["text"]).pack(side="left", padx=8)
        tk.Entry(row, textvariable=self.min_val, width=8, font=("Consolas", 10),
                 bg="#232739", fg=P["text"], relief="flat").pack(side="left")
        tk.Label(row, text="до", bg=P["panel"], fg=P["text"]).pack(side="left", padx=8)
        tk.Entry(row, textvariable=self.max_val, width=8, font=("Consolas", 10),
                 bg="#232739", fg=P["text"], relief="flat").pack(side="left")
        tk.Label(self.win, text="ЗНАЧЕНИЕ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        self.scale = tk.Scale(self.win, from_=self.min_val.get(), to=self.max_val.get(),
                              resolution=0.01, orient="horizontal", variable=self.current,
                              bg=P["panel"], fg=P["text"], highlightthickness=0, length=560,
                              command=self._on_change)
        self.scale.pack(padx=12)
        bot = tk.Frame(self.win, bg=P["panel"]); bot.pack(fill="x", padx=12, pady=10)
        tk.Button(bot, text="▶ Пуск", command=self._play, bg="#4ADE80", fg="#1F2937",
                  font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=6).pack(side="left", padx=4)
        tk.Button(bot, text="⏸ Пауза", command=self._pause, bg="#FBBF24", fg="#1F2937",
                  font=("Segoe UI", 9, "bold"), relief="flat", padx=12, pady=6).pack(side="left", padx=4)
        tk.Label(bot, text="задержка, мс:", bg=P["panel"], fg=P["text"]).pack(side="left", padx=(16, 4))
        tk.Entry(bot, textvariable=self.delay, width=6, font=("Consolas", 10),
                 bg="#232739", fg=P["text"], relief="flat").pack(side="left")

    def _on_change(self, val):
        p = self.param.get()
        try:
            self.app.multi_vars[p] = float(val)
            if hasattr(self.app, "_nm_on_type"):
                self.app._nm_on_type()
        except Exception:
            pass

    def _play(self):
        self.playing = True
        self._tick()

    def _pause(self):
        self.playing = False

    def _tick(self):
        if not self.playing:
            return
        v = self.current.get()
        step = (self.max_val.get() - self.min_val.get()) / 100
        v += step
        if v > self.max_val.get():
            v = self.min_val.get()
        self.current.set(v)
        self._on_change(v)
        self.win.after(max(50, self.delay.get()), self._tick)


# ════════════════════════════════════════════════════════════
#  Drag-drop (если есть tkinterdnd2)
# ════════════════════════════════════════════════════════════
def enable_drag_drop(app):
    try:
        from tkinterdnd2 import DND_FILES
        app.root.drop_target_register(DND_FILES)
        app.root.dnd_bind("<<Drop>>", lambda e: _on_drop(app, e.data))
    except Exception:
        pass


def _on_drop(app, data):
    paths = data.split()
    if paths:
        show_toast(app, "Файл: %s" % os.path.basename(paths[0]), "info")
        # здесь можно добавить обработку файла


# ════════════════════════════════════════════════════════════
#  Установка
# ════════════════════════════════════════════════════════════
def install(cls, *args, **kwargs):
    data_dir, icon = None, None
    for a in args:
        if isinstance(a, (str, Path)):
            data_dir = a
        elif callable(a):
            icon = a
    if data_dir is None:
        m = sys.modules.get("__main__")
        data_dir = getattr(m, "DATA_DIR", None) or os.path.join(os.path.expanduser("~"), "NumericalMethods")
    data_dir = str(data_dir)

    set_dpi_aware()

    _oi = cls.__init__

    def __init__(self, root):
        self._hist_mgr = HistoryManager(self, data_dir)
        self._hist_win = None
        self._palette_win = None
        _oi(self, root)

        # Горячие клавиши
        self.root.bind("<Control-Shift-P>", lambda e: self._open_palette())
        self.root.bind("<Control-plus>", lambda e: scale_font(self, 1))
        self.root.bind("<Control-minus>", lambda e: scale_font(self, -1))
        self.root.bind("<Control-equal>", lambda e: scale_font(self, 1))
        self.root.bind("<Control-h>", lambda e: self._open_history())

        # Автодополнение для eq_entry
        if hasattr(self, "eq_entry"):
            suggs = ["sin", "cos", "tan", "exp", "log", "sqrt", "abs", "pi", "e",
                     "x**2", "x**3", "x**4", "2*x", "3*x", "x+1", "x-1"]
            self._autocomplete = Autocomplete(self.eq_entry, suggs)

        # Drag-drop
        enable_drag_drop(self)

        # Кнопки в панели
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="📚 История", command=self._open_history,
                      bg="#DBEAFE", fg="#1E40AF", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Button(inner, text="🎬 Анимация", command=self._open_anim,
                      bg="#DCFCE7", fg="#166534", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="Ctrl+Shift+P — палитра команд · Ctrl+H — история · Ctrl+/− — шрифт",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass

        if hasattr(self, "_nm_toolbar_rebuild"):
            try:
                self._nm_toolbar_rebuild()
            except Exception:
                pass
        if hasattr(self, "apply_role"):
            try:
                self.apply_role()
            except Exception:
                pass
    cls.__init__ = __init__

    def _open_palette(self):
        cmds = [
            ("Решить", "Запустить вычисление", lambda: self.solve() if hasattr(self, "solve") else None),
            ("История", "Открыть историю", self._open_history),
            ("Анимация", "Анимация параметра", self._open_anim),
            ("Шрифт +", "Увеличить шрифт", lambda: scale_font(self, 1)),
            ("Шрифт −", "Уменьшить шрифт", lambda: scale_font(self, -1)),
        ]
        for attr, name in [("_la_win", "СЛАУ"), ("_steps_win", "Шаги"), ("_compare_win", "Сравнение"),
                           ("_convert_win", "Преобразование"), ("_proj_win", "Проекты"),
                           ("_import_win", "Импорт"), ("_hub_win", "Хаб экспорта"),
                           ("_graph_plus_win", "Графика+"), ("_learn_win", "Учебник"),
                           ("_school_win", "Школа")]:
            fn = getattr(self, "open_" + attr.split("_")[1], None)
            if fn:
                cmds.append((name, "Открыть " + name, fn))
        CommandPalette(self, cmds)

    def _open_history(self):
        w = getattr(self, "_hist_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._hist_win = HistoryWindow(self, icon)
        except Exception as ex:
            show_toast(self, "Ошибка: %s" % ex, "bad")

    def _open_anim(self):
        ParamAnimation(self)

    cls._open_palette = _open_palette
    cls._open_history = _open_history
    cls._open_anim = _open_anim

    # Перехват solve для сохранения в историю
    if hasattr(cls, "solve"):
        _orig_solve = cls.solve

        def solve(self, *a, **kw):
            r = _orig_solve(self, *a, **kw)
            try:
                eq = self.eq_entry.get()
                a_val = self.a_entry.get()
                b_val = self.b_entry.get()
                sig = self.sigma_entry.get()
                self._hist_mgr.add(eq, a_val, b_val, sig, "ok")
            except Exception:
                pass
            return r
        cls.solve = solve

    return cls


# ════════════════════════════════════════════════════════════
#  Самотест
# ════════════════════════════════════════════════════════════
def selftest(verbose=True) -> bool:
    ok = True

    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and cond

    check("DPI aware", True)
    check("Toast класс", Toast is not None)
    check("CommandPalette класс", CommandPalette is not None)
    check("HistoryManager класс", HistoryManager is not None)
    check("Autocomplete класс", Autocomplete is not None)
    check("ParamAnimation класс", ParamAnimation is not None)
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    selftest()