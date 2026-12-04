# nm_tester.py — отдельное окно тестера: задачи, прогоны, инфраструктура, отчёт
import json
import math
import os
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path

try:
    from nm_store import atomic_json, load_json
except Exception:
    def atomic_json(path, obj):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1)

    def load_json(path, default):
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return default


# ─────────────────────────── стандартный набор ───────────────────────────
DEFAULT_TASKS = [
    {"name": "Квадрат x²−4", "eq": "x**2 - 4", "a": "0", "b": "3",
     "sigma": "1e-9", "expect": "2", "tol": "1e-6", "fail": False, "group": "Базовые"},
    {"name": "Иррациональный √2", "eq": "x**2 - 2", "a": "0", "b": "2",
     "sigma": "1e-10", "expect": "1.4142135623730951", "tol": "1e-7", "fail": False, "group": "Базовые"},
    {"name": "Куб x³−x−2", "eq": "x**3 - x - 2", "a": "1", "b": "2",
     "sigma": "1e-10", "expect": "1.5213797068045676", "tol": "1e-7", "fail": False, "group": "Базовые"},
    {"name": "Трансцендент cos x = x", "eq": "cos(x) - x", "a": "0", "b": "1.5",
     "sigma": "1e-10", "expect": "0.7390851332151607", "tol": "1e-7", "fail": False, "group": "Базовые"},
    {"name": "Экспонента eˣ = 3x", "eq": "exp(x) - 3*x", "a": "0", "b": "1",
     "sigma": "1e-10", "expect": "0.6190612867359450", "tol": "1e-7", "fail": False, "group": "Базовые"},
    {"name": "Логарифм ln x + x = 0", "eq": "log(x) + x", "a": "0.2", "b": "2",
     "sigma": "1e-10", "expect": "0.5671432904097839", "tol": "1e-7", "fail": False, "group": "Базовые"},
    {"name": "Корень π: sin x", "eq": "sin(x)", "a": "2", "b": "4",
     "sigma": "1e-10", "expect": "3.141592653589793", "tol": "1e-7", "fail": False, "group": "Базовые"},
    {"name": "tan x = 1", "eq": "tan(x) - 1", "a": "0", "b": "1",
     "sigma": "1e-10", "expect": "0.7853981633974483", "tol": "1e-7", "fail": False, "group": "Базовые"},
    {"name": "√x = 2", "eq": "sqrt(x) - 2", "a": "0", "b": "9",
     "sigma": "1e-9", "expect": "4", "tol": "1e-6", "fail": False, "group": "Базовые"},
    {"name": "sin x = x/2", "eq": "sin(x) - x/2", "a": "0.5", "b": "3",
     "sigma": "1e-10", "expect": "1.8954942670339810", "tol": "1e-7", "fail": False, "group": "Базовые"},

    {"name": "Научная нотация 1e5", "eq": "x*1e5 - 1", "a": "0", "b": "1",
     "sigma": "1e-12", "expect": "1e-5", "tol": "1e-9", "fail": False, "group": "Парсер"},
    {"name": "log10 не ломается", "eq": "log10(x) - 1", "a": "0.1", "b": "100",
     "sigma": "1e-9", "expect": "10", "tol": "1e-6", "fail": False, "group": "Парсер"},
    {"name": "Неявное умножение 2x", "eq": "2x - 6", "a": "0", "b": "10",
     "sigma": "1e-9", "expect": "3", "tol": "1e-6", "fail": False, "group": "Парсер"},
    {"name": "Степень через ^", "eq": "x^2 - 9", "a": "0", "b": "5",
     "sigma": "1e-9", "expect": "3", "tol": "1e-6", "fail": False, "group": "Парсер"},
    {"name": "Уравнение lhs = rhs", "eq": "x**2 = 16", "a": "0", "b": "6",
     "sigma": "1e-9", "expect": "4", "tol": "1e-6", "fail": False, "group": "Парсер"},
    {"name": "Параметр a·x + b", "eq": "a*x + b", "a": "0", "b": "10",
     "sigma": "1e-9", "expect": "", "tol": "1e-6", "fail": False, "group": "Парсер"},

    {"name": "Корень 0.0 не теряется", "eq": "x", "a": "-1", "b": "1",
     "sigma": "1e-9", "expect": "0", "tol": "1e-9", "fail": False, "group": "Граничные"},
    {"name": "Кратный корень (x−2)²", "eq": "(x-2)**2", "a": "0", "b": "4",
     "sigma": "1e-6", "expect": "2", "tol": "1e-3", "fail": False, "group": "Граничные"},
    {"name": "Куб x³ (кратность 3)", "eq": "x**3", "a": "-1", "b": "1",
     "sigma": "1e-9", "expect": "0", "tol": "1e-4", "fail": False, "group": "Граничные"},
    {"name": "Полюс 1/x — корня НЕТ", "eq": "1/x", "a": "-1", "b": "1",
     "sigma": "1e-6", "expect": "", "tol": "1e-6", "fail": True, "group": "Ловушки"},
    {"name": "Нет вещественных корней", "eq": "x**2 + 1", "a": "-1", "b": "1",
     "sigma": "1e-6", "expect": "", "tol": "1e-6", "fail": True, "group": "Ловушки"},
    {"name": "Разрыв 1/(x−2)", "eq": "1/(x-2)", "a": "0", "b": "4",
     "sigma": "1e-6", "expect": "", "tol": "1e-6", "fail": True, "group": "Ловушки"},
    {"name": "Три корня x³−3x", "eq": "x**3 - 3*x", "a": "-2", "b": "2",
     "sigma": "1e-9", "expect": "", "tol": "1e-6", "fail": False, "group": "Ловушки"},
    {"name": "Модуль |x|−1", "eq": "abs(x) - 1", "a": "-2", "b": "0.5",
     "sigma": "1e-9", "expect": "-1", "tol": "1e-6", "fail": False, "group": "Граничные"},
    {"name": "Плоская функция f=0", "eq": "0*x", "a": "-1", "b": "1",
     "sigma": "1e-6", "expect": "", "tol": "1e-6", "fail": False, "group": "Граничные"},
    {"name": "Очень малый масштаб", "eq": "1e-8*x - 1e-8", "a": "0", "b": "2",
     "sigma": "1e-10", "expect": "1", "tol": "1e-6", "fail": False, "group": "Масштаб"},
    {"name": "Очень большой масштаб", "eq": "1e8*x - 1e8", "a": "0", "b": "2",
     "sigma": "1e-10", "expect": "1", "tol": "1e-6", "fail": False, "group": "Масштаб"},
]

METHOD_KEYS = ["bisection", "chord", "newton", "secant", "brent", "mpi"]
METHOD_RU = {"bisection": "Бисекция", "chord": "Хорды", "newton": "Ньютон",
             "secant": "Секущие", "brent": "Брент", "mpi": "МПИ"}


def _pal(app):
    dark = str(getattr(app, "theme", "light")).strip() in ("dark", "ocean", "forest")
    if dark:
        return dict(bg="#12131C", panel="#1C1E2B", head="#0E0F17", text="#E6E9F5",
                    muted="#9AA3BE", line="#2C3044", ok="#4ADE80", bad="#FF5C7A",
                    warn="#FBBF24", accent="#60A5FA", entry="#232637")
    return dict(bg="#F5F7FA", panel="#FFFFFF", head="#1E3A5F", text="#1F2937",
                muted="#6B7280", line="#D8DEE7", ok="#15803D", bad="#B91C1C",
                warn="#B45309", accent="#2563EB", entry="#FFFFFF")


def _norm(res):
    if res is None:
        return None, [], None
    if isinstance(res, (tuple, list)):
        root = res[0] if len(res) > 0 else None
        hist = res[1] if len(res) > 1 and isinstance(res[1], (list, tuple)) else []
        info = res[2] if len(res) > 2 and isinstance(res[2], dict) else None
        return root, list(hist), info
    return res, [], None


def _sv(f, x):
    try:
        y = f(x)
        if isinstance(y, complex):
            return math.nan
        y = float(y)
        return y if math.isfinite(y) else math.nan
    except Exception:
        return math.nan


def _pole(f, r):
    try:
        import nm_core
        if hasattr(nm_core, "is_pole"):
            return bool(nm_core.is_pole(f, r))
    except Exception:
        pass
    vals = []
    for h in (1e-2, 1e-3, 1e-4, 1e-5):
        a, b = abs(_sv(f, r - h)), abs(_sv(f, r + h))
        if math.isnan(a) or math.isnan(b):
            return True
        vals.append(min(a, b))
    return all(vals[i + 1] > vals[i] * 3 for i in range(3)) and vals[-1] > 1e3


def _engine(app):
    eng = {}
    for key, meth in (("bisection", "bisection"), ("chord", "chord_method"),
                      ("newton", "newton_method"), ("secant", "secant_method")):
        fn = getattr(app, meth, None)
        if callable(fn):
            eng[key] = fn
    try:
        import methods_extra as mx
        for key, name in (("brent", "brent_method"), ("mpi", "simple_iteration")):
            fn = getattr(mx, name, None)
            if callable(fn):
                eng[key] = fn
    except Exception:
        pass
    try:
        import nm_core as core
        for key in ("bisection", "chord", "newton", "secant", "brent", "mpi"):
            if key not in eng:
                fn = getattr(core, "m_" + key, None)
                if callable(fn):
                    eng[key] = fn
    except Exception:
        pass
    return eng


def _make_f(app, eq):
    fp, vs = app.parse_equation(eq)
    mv = dict(getattr(app, "multi_vars", {}) or {})
    for v in vs:
        if v != "x":
            mv.setdefault(v, 1.0)

    def f(x):
        env = dict(mv)
        env["x"] = x
        return fp(env)
    return f, vs


class TesterWindow(tk.Toplevel):
    def __init__(self, app, data_dir, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = _pal(app)
        self.file = Path(data_dir) / "tester_tasks.json"
        self.tasks = load_json(self.file, None)
        if not isinstance(self.tasks, list) or not self.tasks:
            self.tasks = [dict(t) for t in DEFAULT_TASKS]
        self.results = []
        self.infra = []
        self._cancel = False
        self._busy = False
        self._only_bad = tk.BooleanVar(value=False)

        self.title("🧪 Тестер — что работает, что нет")
        self.geometry("1220x800")
        self.minsize(980, 620)
        self.configure(bg=self.P["bg"])
        if icon:
            try:
                icon(self)
            except Exception:
                pass

        self._style()
        self._top()
        self._tabs()
        self._bottom()
        self._fill_tasks()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(150, self.run_infra)

    # ───────────────────────── оформление ─────────────────────────
    def _style(self):
        P = self.P
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("T.Treeview", background=P["panel"], fieldbackground=P["panel"],
                     foreground=P["text"], rowheight=24, borderwidth=0,
                     font=("Consolas", 9))
        st.configure("T.Treeview.Heading", background=P["head"], foreground="#FFFFFF",
                     font=("Segoe UI", 9, "bold"), relief="flat", padding=6)
        st.map("T.Treeview", background=[("selected", P["accent"])],
               foreground=[("selected", "#FFFFFF")])
        st.configure("T.TNotebook", background=P["bg"], borderwidth=0)
        st.configure("T.TNotebook.Tab", background=P["panel"], foreground=P["text"],
                     padding=[14, 7], font=("Segoe UI", 9, "bold"))
        st.map("T.TNotebook.Tab", background=[("selected", P["accent"])],
               foreground=[("selected", "#FFFFFF")])
        st.configure("T.TProgressbar", troughcolor=P["panel"], background=P["accent"],
                     bordercolor=P["line"], lightcolor=P["accent"],
                     darkcolor=P["accent"], thickness=8)

    def _btn(self, parent, text, cmd, tone="ghost"):
        P = self.P
        if tone == "main":
            bg, fg = P["accent"], "#FFFFFF"
        elif tone == "ok":
            bg, fg = P["ok"], "#FFFFFF"
        elif tone == "bad":
            bg, fg = P["bad"], "#FFFFFF"
        elif tone == "warn":
            bg, fg = P["warn"], "#FFFFFF"
        else:
            bg, fg = P["panel"], P["text"]
        b = tk.Label(parent, text=text, bg=bg, fg=fg, cursor="hand2",
                     font=("Segoe UI", 9, "bold"), padx=12, pady=7,
                     highlightthickness=1, highlightbackground=P["line"])
        b.bind("<Enter>", lambda e: b.configure(bg=self._mix(bg, P["text"], .14)))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        b.bind("<Button-1>", lambda e: cmd())
        return b

    @staticmethod
    def _mix(a, b, t):
        def rgb(h):
            h = h.lstrip("#")
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        ra, ga, ba = rgb(a)
        rb, gb, bb = rgb(b)
        f = lambda v: max(0, min(255, int(round(v))))
        return "#%02x%02x%02x" % (f(ra + (rb - ra) * t), f(ga + (gb - ga) * t), f(ba + (bb - ba) * t))

    def _top(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"], height=52)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(bar, text="🧪  ТЕСТЕР ФУНКЦИОНАЛЬНОСТИ", bg=P["head"], fg="#FFFFFF",
                 font=("Segoe UI", 13, "bold")).pack(side="left", padx=16)
        self.summary = tk.Label(bar, text="не запускалось", bg=P["head"], fg="#C7D2E5",
                                font=("Consolas", 10))
        self.summary.pack(side="left", padx=14)
        self._btn(bar, "✕", self._close).pack(side="right", padx=10)
        self._btn(bar, "📤 Экспорт отчёта", self.export).pack(side="right", padx=4)
        self._btn(bar, "🔧 Инфраструктура", self.run_infra).pack(side="right", padx=4)
        self._btn(bar, "⏹ Стоп", self.stop, "bad").pack(side="right", padx=4)
        self._btn(bar, "▶ Прогнать всё", self.run_all, "ok").pack(side="right", padx=4)

    def _tabs(self):
        P = self.P
        self.nb = ttk.Notebook(self, style="T.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=10, pady=8)
        self.t_tasks = tk.Frame(self.nb, bg=P["bg"])
        self.t_res = tk.Frame(self.nb, bg=P["bg"])
        self.t_infra = tk.Frame(self.nb, bg=P["bg"])
        self.t_log = tk.Frame(self.nb, bg=P["bg"])
        self.nb.add(self.t_tasks, text="📋 Задачи")
        self.nb.add(self.t_res, text="🧮 Результаты")
        self.nb.add(self.t_infra, text="🔧 Инфраструктура")
        self.nb.add(self.t_log, text="📄 Отчёт")
        self._build_tasks()
        self._build_results()
        self._build_infra()
        self._build_log()

    def _bottom(self):
        P = self.P
        bar = tk.Frame(self, bg=P["panel"], height=34)
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)
        self.status = tk.Label(bar, text="Готов", bg=P["panel"], fg=P["muted"],
                               font=("Segoe UI", 9), anchor="w")
        self.status.pack(side="left", padx=14, fill="x", expand=True)
        self.pb = ttk.Progressbar(bar, style="T.TProgressbar", maximum=100, length=240)
        self.pb.pack(side="right", padx=12, pady=8)

    # ───────────────────────── вкладка задач ─────────────────────────
    def _build_tasks(self):
        P = self.P
        top = tk.Frame(self.t_tasks, bg=P["bg"])
        top.pack(fill="x", pady=(6, 4))
        self._btn(top, "➕ Добавить", self.add_task, "ok").pack(side="left", padx=3)
        self._btn(top, "💾 Обновить выбранную", self.update_task, "main").pack(side="left", padx=3)
        self._btn(top, "🗑 Удалить", self.del_task, "bad").pack(side="left", padx=3)
        self._btn(top, "📥 В приложение", self.to_app).pack(side="left", padx=3)
        self._btn(top, "▶ Прогнать выбранную", self.run_one, "main").pack(side="left", padx=3)
        self._btn(top, "🎲 Сгенерировать", self.gen_task, "warn").pack(side="left", padx=3)
        self._btn(top, "↺ Стандартный набор", self.reset_tasks).pack(side="left", padx=3)
        self._btn(top, "💾 Сохранить набор", self.save_tasks).pack(side="left", padx=3)

        body = tk.Frame(self.t_tasks, bg=P["bg"])
        body.pack(fill="both", expand=True)
        cols = ("name", "eq", "a", "b", "sigma", "expect", "tol", "fail", "group")
        heads = ("Название", "f(x)", "a", "b", "σ", "Ожидается", "Допуск", "Ждём провал", "Группа")
        widths = (200, 240, 70, 70, 90, 150, 90, 110, 110)
        wrap = tk.Frame(body, bg=P["line"])
        wrap.pack(side="left", fill="both", expand=True, padx=(0, 8))
        inner = tk.Frame(wrap, bg=P["panel"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.tv_tasks = ttk.Treeview(inner, columns=cols, show="headings", style="T.Treeview")
        for c, h, w in zip(cols, heads, widths):
            self.tv_tasks.heading(c, text=h)
            self.tv_tasks.column(c, width=w, anchor="w" if c in ("name", "eq", "group") else "e")
        vs = ttk.Scrollbar(inner, orient="vertical", command=self.tv_tasks.yview)
        self.tv_tasks.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        self.tv_tasks.pack(fill="both", expand=True)
        self.tv_tasks.bind("<<TreeviewSelect>>", self._load_sel)
        self.tv_tasks.bind("<Double-1>", lambda e: self.run_one())

        ed = tk.Frame(body, bg=P["panel"], width=290,
                      highlightthickness=1, highlightbackground=P["line"])
        ed.pack(side="right", fill="y")
        ed.pack_propagate(False)
        tk.Label(ed, text="РЕДАКТОР ЗАДАЧИ", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=12, pady=(10, 6))
        self.vars = {}
        fields = [("name", "Название"), ("eq", "f(x)"), ("a", "a"), ("b", "b"),
                  ("sigma", "σ (точность метода)"), ("expect", "Ожидаемый корень"),
                  ("tol", "Допуск сравнения"), ("group", "Группа")]
        for key, label in fields:
            tk.Label(ed, text=label, bg=P["panel"], fg=P["muted"],
                     font=("Segoe UI", 8)).pack(anchor="w", padx=12, pady=(5, 1))
            v = tk.StringVar()
            e = tk.Entry(ed, textvariable=v, bg=P["entry"], fg=P["text"],
                         insertbackground=P["accent"], relief="flat",
                         font=("Consolas", 10), highlightthickness=1,
                         highlightbackground=P["line"], highlightcolor=P["accent"])
            e.pack(fill="x", padx=12, ipady=4)
            self.vars[key] = v
        self.v_fail = tk.BooleanVar(value=False)
        tk.Checkbutton(ed, text="Ожидается ПРОВАЛ (ловушка)", variable=self.v_fail,
                       bg=P["panel"], fg=P["text"], selectcolor=P["entry"],
                       activebackground=P["panel"], font=("Segoe UI", 8)
                       ).pack(anchor="w", padx=12, pady=(10, 4))
        tk.Label(ed, text="Пустое «Ожидается» → проверка\nпо невязке |f(root)| и полюсу.\n"
                          "«Ждём провал» → ✅ если корень\nНЕ найден (1/x, x²+1).",
                 bg=P["panel"], fg=P["muted"], font=("Segoe UI", 8),
                 justify="left").pack(anchor="w", padx=12, pady=(8, 10))

    def _fill_tasks(self):
        self.tv_tasks.delete(*self.tv_tasks.get_children())
        for i, t in enumerate(self.tasks):
            self.tv_tasks.insert("", "end", iid=str(i), values=(
                t.get("name", ""), t.get("eq", ""), t.get("a", ""), t.get("b", ""),
                t.get("sigma", ""), t.get("expect", ""), t.get("tol", ""),
                "да" if t.get("fail") else "нет", t.get("group", "")))

    def _load_sel(self, _=None):
        s = self.tv_tasks.selection()
        if not s:
            return
        t = self.tasks[int(s[0])]
        for k, v in self.vars.items():
            v.set(str(t.get(k, "")))
        self.v_fail.set(bool(t.get("fail")))

    def _read_editor(self):
        d = {k: v.get().strip() for k, v in self.vars.items()}
        d["fail"] = bool(self.v_fail.get())
        if not d["eq"]:
            messagebox.showwarning("Пусто", "Введите f(x)", parent=self)
            return None
        if not d["name"]:
            d["name"] = d["eq"][:28]
        d.setdefault("sigma", "1e-8")
        d.setdefault("tol", "1e-6")
        if not d["sigma"]:
            d["sigma"] = "1e-8"
        if not d["tol"]:
            d["tol"] = "1e-6"
        return d

    def add_task(self):
        d = self._read_editor()
        if not d:
            return
        self.tasks.append(d)
        self._fill_tasks()
        self.save_tasks(silent=True)
        self.status.config(text="Задача добавлена: " + d["name"])

    def update_task(self):
        s = self.tv_tasks.selection()
        if not s:
            messagebox.showinfo("Выбор", "Выберите задачу в таблице", parent=self)
            return
        d = self._read_editor()
        if not d:
            return
        self.tasks[int(s[0])] = d
        self._fill_tasks()
        self.save_tasks(silent=True)
        self.status.config(text="Задача обновлена")

    def del_task(self):
        s = self.tv_tasks.selection()
        if not s:
            return
        i = int(s[0])
        nm = self.tasks[i].get("name", "")
        if messagebox.askyesno("Удалить", "Удалить «%s»?" % nm, parent=self):
            self.tasks.pop(i)
            self._fill_tasks()
            self.save_tasks(silent=True)

    def reset_tasks(self):
        if messagebox.askyesno("Сброс", "Заменить набор стандартными задачами?", parent=self):
            self.tasks = [dict(t) for t in DEFAULT_TASKS]
            self._fill_tasks()
            self.save_tasks(silent=True)

    def save_tasks(self, silent=False):
        try:
            atomic_json(self.file, self.tasks)
            if not silent:
                messagebox.showinfo("Сохранено", str(self.file), parent=self)
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex), parent=self)

    def gen_task(self):
        import random
        r1 = round(random.uniform(-5, 5), 3)
        r2 = round(random.uniform(-5, 5), 3)
        if abs(r1 - r2) < 0.5:
            r2 = r1 + 1.5
        lo, hi = min(r1, r2) - 1, max(r1, r2) + 1
        eq = "(x - (%s))*(x - (%s))" % (r1, r2)
        d = {"name": "Сгенерирована: корни %g, %g" % (r1, r2), "eq": eq,
             "a": str(round(lo, 3)), "b": str(round(hi, 3)),
             "sigma": "1e-9", "expect": str(min(r1, r2)), "tol": "1e-5",
             "fail": False, "group": "Сгенерированные"}
        self.tasks.append(d)
        self._fill_tasks()
        self.save_tasks(silent=True)
        self.status.config(text="Сгенерирована задача с известными корнями")

    def to_app(self):
        s = self.tv_tasks.selection()
        if not s:
            return
        t = self.tasks[int(s[0])]
        a = self.app
        try:
            a.eq_entry.delete(0, "end")
            a.eq_entry.insert(0, t["eq"])
            a.a_entry.delete(0, "end")
            a.a_entry.insert(0, t["a"])
            a.b_entry.delete(0, "end")
            a.b_entry.insert(0, t["b"])
            a.sigma_entry.delete(0, "end")
            a.sigma_entry.insert(0, t.get("sigma", "1e-8"))
            if hasattr(a, "_nm_on_type"):
                a._nm_on_type()
            a.solve()
            self.status.config(text="Задача передана в приложение")
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex), parent=self)

    # ───────────────────────── вкладка результатов ─────────────────────────
    def _build_results(self):
        P = self.P
        top = tk.Frame(self.t_res, bg=P["bg"])
        top.pack(fill="x", pady=(6, 4))
        tk.Checkbutton(top, text="Показывать только ошибки", variable=self._only_bad,
                       command=self._fill_results, bg=P["bg"], fg=P["text"],
                       selectcolor=P["panel"], activebackground=P["bg"],
                       font=("Segoe UI", 9)).pack(side="left", padx=6)
        self.res_summary = tk.Label(top, text="", bg=P["bg"], fg=P["muted"],
                                    font=("Consolas", 9))
        self.res_summary.pack(side="left", padx=14)
        wrap = tk.Frame(self.t_res, bg=P["line"])
        wrap.pack(fill="both", expand=True)
        inner = tk.Frame(wrap, bg=P["panel"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        cols = ("task", "method", "root", "expect", "delta", "resid", "iters", "ms", "verdict", "why")
        heads = ("Задача", "Метод", "Найден корень", "Ожидался", "|Δ|", "|f(root)|",
                 "Итер.", "мс", "Итог", "Причина")
        widths = (200, 90, 150, 150, 100, 110, 60, 70, 70, 240)
        self.tv_res = ttk.Treeview(inner, columns=cols, show="headings", style="T.Treeview")
        for c, h, w in zip(cols, heads, widths):
            self.tv_res.heading(c, text=h)
            self.tv_res.column(c, width=w, anchor="w" if c in ("task", "why") else "e")
        vs = ttk.Scrollbar(inner, orient="vertical", command=self.tv_res.yview)
        hs = ttk.Scrollbar(inner, orient="horizontal", command=self.tv_res.xview)
        self.tv_res.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        self.tv_res.pack(fill="both", expand=True)
        self.tv_res.tag_configure("ok", foreground=P["ok"])
        self.tv_res.tag_configure("bad", foreground=P["bad"], font=("Consolas", 9, "bold"))
        self.tv_res.tag_configure("warn", foreground=P["warn"])
        self.tv_res.tag_configure("odd", background=self._mix(P["panel"], P["bg"], .5))

    def _fill_results(self):
        self.tv_res.delete(*self.tv_res.get_children())
        only = self._only_bad.get()
        ok = bad = 0
        for i, r in enumerate(self.results):
            if r["ok"]:
                ok += 1
            else:
                bad += 1
            if only and r["ok"]:
                continue
            tag = "ok" if r["ok"] else "bad"
            if r.get("soft"):
                tag = "warn"
            self.tv_res.insert("", "end", values=(
                r["task"], METHOD_RU.get(r["method"], r["method"]),
                r["root"], r["expect"], r["delta"], r["resid"],
                r["iters"], r["ms"], "✅" if r["ok"] else "❌", r["why"]),
                tags=(tag, "odd" if i % 2 else ""))
        self.res_summary.config(text="пройдено %d · ошибок %d · всего %d"
                                     % (ok, bad, ok + bad))

    # ───────────────────────── вкладка инфраструктуры ─────────────────────────
    def _build_infra(self):
        P = self.P
        top = tk.Frame(self.t_infra, bg=P["bg"])
        top.pack(fill="x", pady=(6, 4))
        self._btn(top, "🔄 Перепроверить", self.run_infra, "main").pack(side="left", padx=3)
        self.infra_summary = tk.Label(top, text="", bg=P["bg"], fg=P["muted"],
                                      font=("Consolas", 9))
        self.infra_summary.pack(side="left", padx=14)
        wrap = tk.Frame(self.t_infra, bg=P["line"])
        wrap.pack(fill="both", expand=True)
        inner = tk.Frame(wrap, bg=P["panel"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        cols = ("group", "check", "state", "detail")
        self.tv_infra = ttk.Treeview(inner, columns=cols, show="headings", style="T.Treeview")
        for c, h, w in zip(cols, ("Раздел", "Проверка", "Статус", "Подробности"),
                           (150, 300, 90, 560)):
            self.tv_infra.heading(c, text=h)
            self.tv_infra.column(c, width=w, anchor="w")
        vs = ttk.Scrollbar(inner, orient="vertical", command=self.tv_infra.yview)
        self.tv_infra.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        self.tv_infra.pack(fill="both", expand=True)
        self.tv_infra.tag_configure("ok", foreground=P["ok"])
        self.tv_infra.tag_configure("bad", foreground=P["bad"], font=("Consolas", 9, "bold"))
        self.tv_infra.tag_configure("warn", foreground=P["warn"])

    def _add_infra(self, group, name, ok, detail="", soft=False):
        self.infra.append((group, name, ok, detail, soft))

    def run_infra(self):
        self.infra = []
        a = self.app
        mods = ["nm_core", "nm_store", "undo", "autosave", "auth", "login_dialog",
                "nm_field", "nm_extra", "nm_ext", "nm_view", "nm_live", "nm_toolbar",
                "methods_extra", "achievements", "tests", "excel_formula", "crypto_vault"]
        for m in mods:
            try:
                __import__(m)
                self._add_infra("Модули", m + ".py", True, "импортируется")
            except Exception as ex:
                self._add_infra("Модули", m + ".py", False, str(ex)[:120], soft=True)

        methods = ["parse_equation", "safe_eval", "df", "d2f", "bisection", "chord_method",
                   "newton_method", "secant_method", "solve", "finish_solve", "draw_graph",
                   "find_extrema", "export_csv", "export_html", "export_markdown",
                   "export_latex", "export_pdf", "export_excel", "save_graph_png",
                   "export_svg", "show_3d_graph", "show_contour_plot", "show_vector_field",
                   "_collect_state", "_apply_state", "record_change", "do_undo", "do_redo",
                   "mark_dirty", "require", "apply_role", "view_source", "admin_panel",
                   "nm_toggle_window", "_nm_fit", "diagnostics", "auto_interval",
                   "export_excel_live", "variables_panel", "show_extended"]
        for m in methods:
            has = callable(getattr(a, m, None))
            self._add_infra("Методы класса", m, has,
                            "есть" if has else "не установлен (модуль не подключён)",
                            soft=not has)

        parser_cases = [("1e-5", 1e-5), ("x*1e5", None), ("log10(x)", None),
                        ("2x", None), ("x^2", None), ("pi", math.pi),
                        ("alpha*x + beta", None), ("sin(x)", None)]
        for src, want in parser_cases:
            try:
                f, vs = a.parse_equation(src)
                env = {v: 1.0 for v in vs}
                env["x"] = 1.0
                val = f(env)
                if want is not None and abs(float(val) - want) > 1e-12:
                    self._add_infra("Парсер", src, False,
                                    "дало %s, ожидалось %s" % (val, want))
                else:
                    self._add_infra("Парсер", src, True,
                                    "переменные: %s → %s" % (", ".join(vs), val))
            except Exception as ex:
                self._add_infra("Парсер", src, False, str(ex)[:120])

        for src in ("9**9**9", "__import__('os')", "'a'*1000000", "x.__class__"):
            blocked = False
            try:
                f, vs = a.parse_equation(src)
                env = {v: 1.0 for v in vs}
                env["x"] = 1.0
                f(env)
            except Exception:
                blocked = True
            self._add_infra("Песочница", src, blocked,
                            "отклонено" if blocked else "ПРОШЛО — небезопасно",
                            soft=blocked)

        try:
            f, _ = _make_f(a, "1/x")
            self._add_infra("Математика", "полюс 1/x в нуле", _pole(f, 0.0),
                            "детектор полюса работает" if _pole(f, 0.0) else "не распознан")
        except Exception as ex:
            self._add_infra("Математика", "полюс 1/x", False, str(ex)[:120])

        try:
            f, _ = _make_f(a, "x")
            r, _, _ = _norm(a.bisection(f, -1.0, 1.0, 1e-9))
            good = r is not None and abs(r) < 1e-8
            self._add_infra("Математика", "корень 0.0 сохраняется", good,
                            "root=%s" % r)
        except Exception as ex:
            self._add_infra("Математика", "корень 0.0", False, str(ex)[:120])

        eng = _engine(a)
        for k in METHOD_KEYS:
            self._add_infra("Движок", METHOD_RU[k], k in eng,
                            "подключён" if k in eng else "нет функции")

        try:
            d = Path(getattr(a, "_nm_data_dir", None) or self.file.parent)
            probe = d / "_tester_probe.tmp"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            self._add_infra("Данные", "папка данных доступна на запись", True, str(d))
        except Exception as ex:
            self._add_infra("Данные", "папка данных", False, str(ex)[:120])

        for name, attr in (("откат", "undo"), ("автосохранение", "autosave"),
                           ("роли", "auth"), ("рельс графика", "nm_v"),
                           ("панель инструментов", "nm_bar")):
            self._add_infra("Состояние", name, getattr(a, attr, None) is not None,
                            "инициализировано" if getattr(a, attr, None) is not None
                            else "отсутствует", soft=True)

        self.tv_infra.delete(*self.tv_infra.get_children())
        ok = 0
        for g, n, s, d, soft in self.infra:
            if s:
                ok += 1
            tag = "ok" if s else ("warn" if soft else "bad")
            self.tv_infra.insert("", "end", values=(g, n, "✅" if s else ("⚠" if soft else "❌"), d),
                                 tags=(tag,))
        self.infra_summary.config(text="%d / %d проверок пройдено" % (ok, len(self.infra)))
        self.status.config(text="Инфраструктура проверена: %d/%d" % (ok, len(self.infra)))
        self._write_log()

    # ───────────────────────── прогон задач ─────────────────────────
    def stop(self):
        self._cancel = True
        self.status.config(text="Остановлено пользователем")

    def run_one(self):
        s = self.tv_tasks.selection()
        if not s:
            messagebox.showinfo("Выбор", "Выберите задачу", parent=self)
            return
        self._run([self.tasks[int(s[0])]])

    def run_all(self):
        self._run(list(self.tasks))

    def _run(self, tasks):
        if self._busy:
            return
        self._busy = True
        self._cancel = False
        self.results = []
        self._fill_results()
        self.nb.select(self.t_res)
        eng = _engine(self.app)
        total = max(1, len(tasks) * max(1, len(eng)))
        done = [0]
        self.pb["value"] = 0
        self.status.config(text="Прогон %d задач × %d методов…" % (len(tasks), len(eng)))

        def work():
            for t in tasks:
                if self._cancel:
                    break
                try:
                    f, vs = _make_f(self.app, t["eq"])
                except Exception as ex:
                    for k in eng:
                        self._push(t, k, None, None, None, None, 0, 0.0, False,
                                   "парсер: " + str(ex)[:90])
                        done[0] += 1
                    continue
                try:
                    a = float(str(t["a"]).replace(",", "."))
                    b = float(str(t["b"]).replace(",", "."))
                    sigma = float(str(t.get("sigma", "1e-8")).replace(",", "."))
                    if not (math.isfinite(a) and math.isfinite(b) and math.isfinite(sigma)):
                        raise ValueError("a/b/σ не конечны")
                    if a >= b:
                        raise ValueError("требуется a < b")
                    if sigma <= 0:
                        raise ValueError("σ должно быть > 0")
                except Exception as ex:
                    for k in eng:
                        self._push(t, k, None, None, None, None, 0, 0.0, False,
                                   "вход: " + str(ex)[:90])
                        done[0] += 1
                    continue
                expect = None
                if str(t.get("expect", "")).strip():
                    try:
                        expect = float(str(t["expect"]).replace(",", "."))
                    except Exception:
                        expect = None
                try:
                    tol = float(str(t.get("tol", "1e-6")).replace(",", "."))
                except Exception:
                    tol = 1e-6
                for k, fn in eng.items():
                    if self._cancel:
                        break
                    t0 = time.perf_counter()
                    try:
                        root, hist, info = _norm(fn(f, a, b, sigma))
                        err = None
                    except Exception as ex:
                        root, hist, info, err = None, [], None, str(ex)[:90]
                    ms = (time.perf_counter() - t0) * 1000
                    resid = _sv(f, root) if root is not None else math.nan
                    if err:
                        ok, why, soft = False, "исключение: " + err, False
                        if t.get("fail"):
                            ok, why, soft = True, "ожидаемый провал (исключение)", False
                    elif t.get("fail"):
                        if root is None:
                            ok, why, soft = True, "корень не найден — верно", False
                        elif _pole(f, root):
                            ok, why, soft = True, "полюс отклонён — верно", False
                        else:
                            ok, why, soft = False, "ложный корень на ловушке", False
                    elif root is None:
                        reason = (info or {}).get("reason", "корень не найден")
                        ok, why, soft = False, reason, bool(t.get("fail"))
                    elif _pole(f, root):
                        ok, why, soft = False, "полюс вместо корня", False
                    elif expect is not None:
                        d = abs(root - expect)
                        ok = d <= tol
                        why = "|Δ|=%s %s допуска %s" % (fmt(d), "≤" if ok else ">", fmt(tol))
                        soft = False
                    else:
                        lim = max(sigma * 100, 1e-7)
                        ok = math.isfinite(resid) and abs(resid) <= lim
                        why = "невязка %s %s %s" % (fmt(abs(resid)), "≤" if ok else ">", fmt(lim))
                        soft = not ok
                    self._push(t, k, root, expect, resid, info, len(hist), ms, ok, why, soft)
                    done[0] += 1
                    self.app.root.after(0, lambda v=done[0] * 100.0 / total:
                                        self.pb.configure(value=v))
            self.app.root.after(0, self._done)

        threading.Thread(target=work, daemon=True).start()

    def _push(self, t, k, root, expect, resid, info, iters, ms, ok, why, soft=False):
        delta = (abs(root - expect) if (root is not None and expect is not None) else None)
        rec = {"task": t.get("name", t.get("eq", "")), "method": k,
               "root": fmt(root) if root is not None else "—",
               "expect": fmt(expect) if expect is not None else "—",
               "delta": fmt(delta) if delta is not None else "—",
               "resid": fmt(abs(resid)) if resid is not None and math.isfinite(resid) else "—",
               "iters": iters, "ms": "%.1f" % ms,
               "ok": bool(ok), "why": why, "soft": bool(soft)}
        self.results.append(rec)
        self.app.root.after(0, self._fill_results)

    def _done(self):
        self._busy = False
        self.pb["value"] = 100
        ok = sum(1 for r in self.results if r["ok"])
        bad = len(self.results) - ok
        self.summary.config(text="задачи: %d ✅  %d ❌   всего %d"
                                 % (ok, bad, len(self.results)))
        self.status.config(text="Прогон завершён: %d пройдено, %d ошибок" % (ok, bad))
        self._write_log()

    # ───────────────────────── отчёт ─────────────────────────
    def _build_log(self):
        P = self.P
        top = tk.Frame(self.t_log, bg=P["bg"])
        top.pack(fill="x", pady=(6, 4))
        self._btn(top, "📋 Копировать", self._copy_log, "main").pack(side="left", padx=3)
        self._btn(top, "📤 Сохранить…", self.export).pack(side="left", padx=3)
        wrap = tk.Frame(self.t_log, bg=P["line"])
        wrap.pack(fill="both", expand=True)
        self.log = tk.Text(wrap, bg=P["panel"], fg=P["text"], font=("Consolas", 9),
                           wrap="none", padx=12, pady=10, relief="flat",
                           insertbackground=P["accent"])
        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.log.yview)
        hs = ttk.Scrollbar(wrap, orient="horizontal", command=self.log.xview)
        self.log.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        self.log.pack(fill="both", expand=True, padx=1, pady=1)

    def _report_text(self):
        from datetime import datetime
        L = ["ОТЧЁТ ТЕСТЕРА · " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
             "=" * 96, ""]
        ok = sum(1 for r in self.results if r["ok"])
        L += ["ЗАДАЧИ: пройдено %d из %d" % (ok, len(self.results)), ""]
        L += ["%-28s %-10s %16s %16s %12s %8s %6s  %s"
              % ("Задача", "Метод", "Корень", "Ожидался", "|f(root)|", "Итер.", "Итог", "Причина"),
              "-" * 96]
        for r in self.results:
            L.append("%-28s %-10s %16s %16s %12s %8s %6s  %s"
                     % (r["task"][:28], METHOD_RU.get(r["method"], r["method"]),
                        r["root"], r["expect"], r["resid"], r["iters"],
                        "OK" if r["ok"] else "FAIL", r["why"]))
        L += ["", "=" * 96, "ИНФРАСТРУКТУРА", ""]
        iok = sum(1 for g, n, s, d, soft in self.infra if s)
        L.append("пройдено %d из %d" % (iok, len(self.infra)))
        L.append("")
        for g, n, s, d, soft in self.infra:
            L.append("%-4s %-18s %-34s %s" % ("OK" if s else ("WARN" if soft else "FAIL"),
                                              g, n[:34], d))
        return "\n".join(L)

    def _write_log(self):
        self.log.delete("1.0", "end")
        self.log.insert("1.0", self._report_text())

    def _copy_log(self):
        self.clipboard_clear()
        self.clipboard_append(self._report_text())
        self.status.config(text="Отчёт скопирован в буфер обмена")

    def export(self):
        self._write_log()
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".txt",
                                          filetypes=[("Текст", "*.txt"), ("Markdown", "*.md"),
                                                     ("CSV", "*.csv"), ("JSON", "*.json")])
        if not fp:
            return
        ext = os.path.splitext(fp)[1].lower()
        try:
            if ext == ".json":
                atomic_json(fp, {"tasks": self.tasks, "results": self.results,
                                 "infra": [{"group": g, "check": n, "ok": s,
                                            "detail": d, "soft": sf}
                                           for g, n, s, d, sf in self.infra]})
            elif ext == ".csv":
                import csv
                with open(fp, "w", newline="", encoding="utf-8-sig") as fh:
                    w = csv.writer(fh)
                    w.writerow(["Задача", "Метод", "Корень", "Ожидался", "|Δ|",
                                "|f(root)|", "Итераций", "мс", "Итог", "Причина"])
                    for r in self.results:
                        w.writerow([r["task"], METHOD_RU.get(r["method"], r["method"]),
                                    r["root"], r["expect"], r["delta"], r["resid"],
                                    r["iters"], r["ms"], "OK" if r["ok"] else "FAIL", r["why"]])
                    w.writerow([])
                    w.writerow(["Раздел", "Проверка", "Статус", "Подробности"])
                    for g, n, s, d, sf in self.infra:
                        w.writerow([g, n, "OK" if s else ("WARN" if sf else "FAIL"), d])
            elif ext == ".md":
                L = ["# Отчёт тестера", "", "## Задачи", "",
                     "| Задача | Метод | Корень | Ожидался | Невязка | Итер. | Итог | Причина |",
                     "|---|---|---|---|---|---|---|---|"]
                for r in self.results:
                    L.append("| %s | %s | %s | %s | %s | %s | %s | %s |"
                             % (r["task"], METHOD_RU.get(r["method"], r["method"]),
                                r["root"], r["expect"], r["resid"], r["iters"],
                                "✅" if r["ok"] else "❌", r["why"]))
                L += ["", "## Инфраструктура", "", "| Раздел | Проверка | Статус | Подробности |",
                      "|---|---|---|---|"]
                for g, n, s, d, sf in self.infra:
                    L.append("| %s | %s | %s | %s |"
                             % (g, n, "✅" if s else ("⚠️" if sf else "❌"), d))
                with open(fp, "w", encoding="utf-8") as fh:
                    fh.write("\n".join(L))
            else:
                with open(fp, "w", encoding="utf-8") as fh:
                    fh.write(self._report_text())
            messagebox.showinfo("Сохранено", fp, parent=self)
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex), parent=self)

    def _close(self):
        self._cancel = True
        try:
            self.app._tester_win = None
        except Exception:
            pass
        self.destroy()


def fmt(v):
    if v is None:
        return "—"
    try:
        v = float(v)
    except Exception:
        return str(v)
    if not math.isfinite(v):
        return "nan" if math.isnan(v) else "inf"
    if v == 0:
        return "0"
    if abs(v) >= 1e6 or abs(v) < 1e-4:
        return "%.3e" % v
    return ("%.10f" % v).rstrip("0").rstrip(".")


def install(cls, data_dir, icon=None):
    def open_tester(self):
        w = getattr(self, "_tester_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift()
                    w.focus_set()
                    return
            except Exception:
                pass
        self._tester_win = TesterWindow(self, data_dir, icon)
    cls.open_tester = open_tester

    _orig_init = cls.__init__

    def __init__(self, root):
        self._tester_win = None
        _orig_init(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6)
            inner.pack(fill=tk.X)
            tk.Button(inner, text="🧪 Тестер", command=self.open_tester,
                      bg="#EDE9FE", fg="#5B21B6", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="задачи · прогоны по 6 методам · инфраструктура · отчёт",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-t>", lambda e: self.open_tester())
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
            try:
                a = getattr(self, "auth", None)
                if getattr(a, "want_qa", False):
                    a.want_qa = False
                    self.root.after(700, self.open_tester)
            except Exception:
                pass
    cls.__init__ = __init__
    return cls