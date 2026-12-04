# undo.py — откат Ctrl+Z / Ctrl+Y на снимках состояния
import copy
import time
from datetime import datetime
import tkinter as tk
from tkinter import ttk


class UndoManager:
    def __init__(self, limit=120):
        self.limit = limit
        self._u = []          # [(label, state, ts)]
        self._r = []
        self.enabled = True
        self._susp = False
        self.listeners = []

    def subscribe(self, fn):
        self.listeners.append(fn)

    def _notify(self):
        for fn in self.listeners:
            try:
                fn()
            except Exception:
                pass

    def suspend(self, on=True):
        self._susp = bool(on)

    def push(self, label, state):
        if not self.enabled or self._susp:
            return
        self._u.append((label, copy.deepcopy(state), time.time()))
        if len(self._u) > self.limit:
            self._u.pop(0)
        self._r.clear()
        self._notify()

    def undo(self, current):
        if not self._u:
            return None, None
        label, st, _ = self._u.pop()
        self._r.append((label, copy.deepcopy(current), time.time()))
        self._notify()
        return label, st

    def redo(self, current):
        if not self._r:
            return None, None
        label, st, _ = self._r.pop()
        self._u.append((label, copy.deepcopy(current), time.time()))
        self._notify()
        return label, st

    def can_undo(self):
        return bool(self._u)

    def can_redo(self):
        return bool(self._r)

    def undo_label(self):
        return self._u[-1][0] if self._u else ""

    def redo_label(self):
        return self._r[-1][0] if self._r else ""

    def history(self):
        return [(datetime.fromtimestamp(ts).strftime("%H:%M:%S"), lbl)
                for lbl, _, ts in reversed(self._u)]

    def clear(self):
        self._u.clear()
        self._r.clear()
        self._notify()


def install(cls, themes=None):
    # ── снимок состояния: тот же формат, что у autosave ──
    if not hasattr(cls, "_collect_state"):
        def _collect_state(self):
            return {
                "equation": self.eq_entry.get(),
                "a": self.a_entry.get(), "b": self.b_entry.get(),
                "sigma": self.sigma_entry.get(),
                "theme": self.theme,
                "var_mode": self.var_mode.get(),
                "multi_vars": dict(getattr(self, "multi_vars", {})),
                "view": [self.view_x_min, self.view_x_max,
                         self.view_y_min, self.view_y_max],
                "extra": [{"eq": e["eq"], "color": e["color"],
                           "visible": e.get("visible", True)}
                          for e in self.extra_equations],
                "params": dict(getattr(self, "param_values", {})),
                "show_extrema": bool(self.show_extrema.get()),
                "library": copy.deepcopy(self.library),
                "history": list(self.history_log[-100:]),
                "roots": list(self.all_roots),
                "geometry": self.root.geometry(),
            }
        cls._collect_state = _collect_state

    if not hasattr(cls, "_apply_state"):
        def _apply_state(self, s):
            if not s:
                return
            u = getattr(self, "undo", None)
            if u:
                u.suspend(True)
            try:
                self.eq_entry.delete(0, "end")
                self.eq_entry.insert(0, s.get("equation", ""))
                for e, k in ((self.a_entry, "a"), (self.b_entry, "b"),
                             (self.sigma_entry, "sigma")):
                    e.delete(0, "end")
                    e.insert(0, s.get(k, ""))
                try:
                    self.var_mode.set(s.get("var_mode", "single"))
                except Exception:
                    pass
                self.multi_vars = dict(s.get("multi_vars", {}))
                v = s.get("view")
                if v:
                    (self.view_x_min, self.view_x_max,
                     self.view_y_min, self.view_y_max) = v
                th = s.get("theme")
                if themes and th in themes and th != self.theme:
                    self.theme = th
                    self.apply_theme()
                self.extra_equations = []
                for e in s.get("extra", []):
                    try:
                        fn, vs = self.parse_equation(e["eq"])
                        self.extra_equations.append(
                            {"eq": e["eq"], "color": e["color"],
                             "visible": e.get("visible", True), "func": fn})
                    except Exception:
                        pass
                if s.get("library"):
                    self.library = copy.deepcopy(s["library"])
                    self.refresh_library_combo()
                if s.get("history"):
                    self.history_log = [tuple(r) for r in s["history"]
                                        if isinstance(r, (list, tuple)) and len(r) == 4]
                self.all_roots = list(s.get("roots", []))
                try:
                    self.show_extrema.set(bool(s.get("show_extrema", True)))
                except Exception:
                    pass
                try:
                    fp, vs = self.parse_equation(self.eq_entry.get())
                    mv = dict(self.multi_vars)
                    for name in vs:
                        if name != "x":
                            mv.setdefault(name, 1.0)

                    def f(x):
                        env = dict(mv)
                        env["x"] = x
                        return fp(env)
                    self.last_f = f
                    self.draw_graph()
                except Exception:
                    pass
            finally:
                if u:
                    u.suspend(False)
            if hasattr(self, "mark_dirty"):
                self.mark_dirty()
        cls._apply_state = _apply_state

    # ── запись шага ──
    def record_change(self, label):
        u = getattr(self, "undo", None)
        if u is None:
            return
        if getattr(self, "auth", None) and not self.auth.can("edit"):
            return
        try:
            u.push(label, self._collect_state())
        except Exception:
            pass
        if hasattr(self, "mark_dirty"):
            self.mark_dirty()
    cls.record_change = record_change

    def _undo_ui(self):
        u = getattr(self, "undo", None)
        if u is None:
            return
        if hasattr(self, "btn_undo") and self.btn_undo.winfo_exists():
            self.btn_undo.config(
                state=tk.NORMAL if u.can_undo() else tk.DISABLED,
                text="↩ " + (u.undo_label()[:14] if u.can_undo() else "Отмена"))
        if hasattr(self, "btn_redo") and self.btn_redo.winfo_exists():
            self.btn_redo.config(
                state=tk.NORMAL if u.can_redo() else tk.DISABLED,
                text="↪ " + (u.redo_label()[:14] if u.can_redo() else "Повтор"))
        cb = getattr(self, "_undo_panel", None)
        if cb:
            try:
                cb()
            except Exception:
                pass
    cls._undo_ui = _undo_ui

    def do_undo(self, _=None):
        u = getattr(self, "undo", None)
        if u is None:
            return "break"
        label, st = u.undo(self._collect_state())
        if st is None:
            self.status_var.set("Нечего отменять")
            return "break"
        self._apply_state(st)
        self.status_var.set("↩ Отменено: " + label)
        try:
            self.stats.data.setdefault("flags", {})["undo"] = True
            self.stats.save()
        except Exception:
            pass
        if hasattr(self, "mark_dirty"):
            self.mark_dirty()
        return "break"
    cls.do_undo = do_undo

    def do_redo(self, _=None):
        u = getattr(self, "undo", None)
        if u is None:
            return "break"
        label, st = u.redo(self._collect_state())
        if st is None:
            self.status_var.set("Нечего повторять")
            return "break"
        self._apply_state(st)
        self.status_var.set("↪ Повторено: " + label)
        if hasattr(self, "mark_dirty"):
            self.mark_dirty()
        return "break"
    cls.do_redo = do_redo

    # ── дебаунс набора уравнения: один шаг на всю правку ──
    def _eq_typed(self, _=None):
        if getattr(self, "undo", None) is None:
            return
        t = getattr(self, "_eq_undo_timer", None)
        if t:
            try:
                self.root.after_cancel(t)
            except Exception:
                pass
        self._eq_undo_timer = self.root.after(1200, self._eq_commit)
    cls._eq_typed = _eq_typed

    def _eq_commit(self):
        self._eq_undo_timer = None
        cur = self.eq_entry.get()
        if cur != getattr(self, "_eq_seen", None):
            self._eq_seen = cur
            self.record_change("Правка f(x)")
    cls._eq_commit = _eq_commit

    # ── панель истории действий ──
    def undo_window(self):
        win = tk.Toplevel(self.root)
        win.title("🕓 История действий")
        win.geometry("560x520")
        win.transient(self.root)
        tk.Label(win, text="Ctrl+Z — отменить · Ctrl+Y — повторить",
                 font=("Segoe UI", 9), fg="#6b7280").pack(pady=8)
        body = tk.Frame(win)
        body.pack(fill="both", expand=True, padx=14)
        tv = ttk.Treeview(body, columns=("t", "a"), show="headings")
        tv.heading("t", text="Время")
        tv.column("t", width=90, anchor="center")
        tv.heading("a", text="Действие")
        tv.column("a", width=400)
        sb = ttk.Scrollbar(body, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(fill="both", expand=True)
        tv.tag_configure("last", background="#dcfce7", font=("Segoe UI", 10, "bold"))

        def refresh():
            tv.delete(*tv.get_children())
            for i, (t, lbl) in enumerate(self.undo.history()):
                tv.insert("", "end", values=(t, lbl), tags=("last",) if i == 0 else ())
        self._undo_panel = refresh
        refresh()

        bf = tk.Frame(win)
        bf.pack(fill="x", padx=14, pady=10)
        tk.Button(bf, text="↩ Отменить", command=lambda: (self.do_undo(), refresh()),
                  bg="#dbeafe", fg="#1e40af", font=("Segoe UI", 9, "bold"),
                  padx=12, pady=5).pack(side="left", padx=3)
        tk.Button(bf, text="↪ Повторить", command=lambda: (self.do_redo(), refresh()),
                  bg="#dbeafe", fg="#1e40af", font=("Segoe UI", 9, "bold"),
                  padx=12, pady=5).pack(side="left", padx=3)

        def point():
            if hasattr(self, "autosave"):
                self.autosave.snapshot(self._collect_state(), "manual")
                self.status_var.set("📌 Точка восстановления создана")
        tk.Button(bf, text="📌 Точка восстановления", command=point,
                  bg="#dcfce7", fg="#166534", font=("Segoe UI", 9, "bold"),
                  padx=12, pady=5).pack(side="left", padx=3)
        tk.Button(bf, text="🗑 Очистить", command=lambda: (self.undo.clear(), refresh()),
                  bg="#fee2e2", fg="#991b1b", font=("Segoe UI", 9, "bold"),
                  padx=12, pady=5).pack(side="left", padx=3)

        def bye():
            self._undo_panel = None
            win.destroy()
        win.protocol("WM_DELETE_WINDOW", bye)
    cls.undo_window = undo_window

    # ── запись перед изменяющими действиями ──
    _guarded = [
        ("load_from_library", "Загрузка из библиотеки"),
        ("save_to_library", "Добавление в библиотеку"),
        ("add_extra_equation", "Добавление формулы"),
        ("manage_extra_equations", "Управление формулами"),
        ("import_formulas_from_file", "Импорт формул"),
        ("load_session", "Загрузка сессии"),
        ("generate_problem", "Случайная задача"),
        ("_on_var_mode_change", "Смена режима переменных"),
        ("toggle_theme", "Смена темы"),
        ("open_library_manager", "Менеджер библиотеки"),
    ]
    for name, label in _guarded:
        prev = getattr(cls, name, None)
        if prev is None:
            continue

        def make(prev=prev, label=label):
            def wrapper(self, *a, **kw):
                self.record_change(label)
                return prev(self, *a, **kw)
            return wrapper
        setattr(cls, name, make())

    _prev_solve = cls.solve

    def solve(self):
        self.record_change("Расчёт")
        return _prev_solve(self)
    cls.solve = solve

    # ── инициализация ──
    _orig_init = cls.__init__

    def __init__(self, root):
        self.undo = UndoManager(120)
        self._eq_undo_timer = None
        self._undo_panel = None
        _orig_init(self, root)
        self.undo.subscribe(self._undo_ui)
        self._eq_seen = self.eq_entry.get()
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6)
            inner.pack(fill=tk.X)
            self.btn_undo = tk.Button(inner, text="↩ Отмена", command=self.do_undo,
                                      bg="#e5e7eb", fg="#1f2937",
                                      font=("Segoe UI", 9, "bold"), relief=tk.RAISED,
                                      bd=1, cursor="hand2", padx=12, pady=4)
            self.btn_undo.pack(side=tk.LEFT, padx=4)
            self.btn_redo = tk.Button(inner, text="↪ Повтор", command=self.do_redo,
                                      bg="#e5e7eb", fg="#1f2937",
                                      font=("Segoe UI", 9, "bold"), relief=tk.RAISED,
                                      bd=1, cursor="hand2", padx=12, pady=4)
            self.btn_redo.pack(side=tk.LEFT, padx=4)
            tk.Button(inner, text="🕓 История действий", command=self.undo_window,
                      bg="#fef3c7", fg="#92400e", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
        except Exception:
            pass
        try:
            self.eq_entry.bind("<KeyRelease>", self._eq_typed, add="+")
            self.root.bind("<Control-z>", self.do_undo)
            self.root.bind("<Control-y>", self.do_redo)
            self.root.bind("<Control-Shift-Z>", self.do_redo)
        except Exception:
            pass
        self._undo_ui()
    cls.__init__ = __init__
    return cls