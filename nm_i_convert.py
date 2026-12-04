# nm_i_convert.py — I3: преобразование задач (двустороннее)
# Самотест: python nm_i_convert.py
from __future__ import annotations

import math
import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from typing import Any, List, Optional, Tuple

import nm_doc as D


# ════════════════════════════════════════════════════════════
#  Линейная алгебра / парсер
# ════════════════════════════════════════════════════════════
def _gauss(A, b):
    n = len(A)
    Aug = [list(A[i]) + [b[i]] for i in range(n)]
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(Aug[i][k]))
        if abs(Aug[p][k]) < 1e-13:
            return None
        if p != k:
            Aug[k], Aug[p] = Aug[p], Aug[k]
        for i in range(k + 1, n):
            m = Aug[i][k] / Aug[k][k]
            Aug[i] = [a - m * c for a, c in zip(Aug[i], Aug[k])]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (Aug[i][n] - sum(Aug[i][j] * x[j] for j in range(i + 1, n))) / Aug[i][i]
    return x


def _parse_side(s: str):
    s = s.replace(" ", "").replace("*", "")
    s = re.sub(r"([eE])([+-])(\d)",
               lambda m: m.group(1) + ("~" if m.group(2) == "-" else "#") + m.group(3), s)
    s = s.replace("-", "+-")
    coef, const = {}, 0.0
    for tok in s.split("+"):
        if not tok:
            continue
        tok = tok.replace("~", "-").replace("#", "+")
        m = re.match(r"^([+-]?(?:(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)?)?(x(\d+)|[xyz])?$", tok)
        if not m:
            raise ValueError("не разобран терм: %s" % tok)
        cp, vp, vi = m.group(1), m.group(2), m.group(3)
        if cp in (None, "", "+"):
            c = 1.0
        elif cp == "-":
            c = -1.0
        else:
            c = float(cp)
        if vp:
            k = int(vi) if vi else {"x": 1, "y": 2, "z": 3}[vp]
            coef[k] = coef.get(k, 0.0) + c
        else:
            const += c
    return coef, const


def parse_linear(text: str):
    eqs = []
    for line in text.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        if "=" not in line:
            raise ValueError("нет '=' в строке: %s" % line)
        lhs, rhs = line.split("=", 1)
        cl, kl = _parse_side(lhs)
        cr, kr = _parse_side(rhs)
        coef = {k: cl.get(k, 0.0) - cr.get(k, 0.0) for k in set(cl) | set(cr)}
        eqs.append((coef, kl - kr))
    if not eqs:
        raise ValueError("пусто")
    n = max([max(c.keys(), default=0) for c, _ in eqs], default=0)
    if n < 1:
        raise ValueError("не найдены переменные x1..xn / x,y,z")
    A = [[c.get(j + 1, 0.0) for j in range(n)] for c, _ in eqs]
    b = [-k for _, k in eqs]
    return A, b


def slae_to_equations(A, b) -> str:
    out = []
    for i, row in enumerate(A):
        terms = []
        for j, v in enumerate(row):
            if abs(v) < 1e-14:
                continue
            sign = "+" if v >= 0 else "-"
            mag = abs(v)
            cs = "" if abs(mag - 1) < 1e-14 else D.fmt(mag, 6)
            term = "%s%sx%d" % (sign, cs, j + 1)
            terms.append(term)
        lhs = " ".join(terms).lstrip("+ ").strip() or "0"
        out.append("%s = %s" % (lhs, D.fmt(b[i], 6)))
    return "\n".join(out)


# ════════════════════════════════════════════════════════════
#  Полиномы / точки
# ════════════════════════════════════════════════════════════
def poly_eval(c, x):
    return sum(v * x ** k for k, v in enumerate(c))


def poly_to_string(c) -> str:
    terms = []
    for k, v in enumerate(c):
        if abs(v) < 1e-14:
            continue
        sign = "+" if v >= 0 else "-"
        mag = abs(v)
        cs = "" if (abs(mag - 1) < 1e-14 and k > 0) else D.fmt(mag, 6)
        xs = "" if k == 0 else ("x" if k == 1 else "x^%d" % k)
        terms.append("%s%s%s" % (sign, cs, xs))
    s = " ".join(terms).lstrip("+ ").strip()
    return s or "0"


def interp_poly(pts):
    n = len(pts)
    V = [[p[0] ** k for k in range(n)] for p in pts]
    y = [p[1] for p in pts]
    c = _gauss(V, y)
    if c is None:
        raise ValueError("вырожденный Вандермонд (совпадающие x?)")
    return c


def mnk_poly(pts, deg):
    n = deg + 1
    S = [sum(p[0] ** k for p in pts) for k in range(2 * deg + 1)]
    T = [sum(p[1] * p[0] ** k for p in pts) for k in range(n)]
    A = [[S[i + j] for j in range(n)] for i in range(n)]
    c = _gauss(A, T)
    if c is None:
        raise ValueError("вырожденная нормальная система")
    rss = sum((p[1] - poly_eval(c, p[0])) ** 2 for p in pts)
    ybar = sum(p[1] for p in pts) / len(pts)
    tss = sum((p[1] - ybar) ** 2 for p in pts)
    r2 = 1 - rss / tss if tss > 0 else 1.0
    return c, rss, r2


def parse_points(text: str):
    pts = []
    for line in text.strip().splitlines():
        p = line.replace(",", " ").replace(";", " ").split()
        if len(p) >= 2:
            try:
                pts.append((float(p[0]), float(p[1])))
            except ValueError:
                continue
    if len(pts) < 2:
        raise ValueError("нужно ≥ 2 точек «x y»")
    return pts


# ════════════════════════════════════════════════════════════
#  Производная / интеграл
# ════════════════════════════════════════════════════════════
def make_f(app):
    fp, vs = app.parse_equation(app.eq_entry.get())
    mv = dict(getattr(app, "multi_vars", {}) or {})
    for v in vs:
        if v != "x":
            mv.setdefault(v, 1.0)

    def f(x):
        e = dict(mv); e["x"] = x
        return fp(e)
    return f


def sv(f, x):
    try:
        y = f(x)
        if isinstance(y, complex):
            return math.nan
        y = float(y)
        return y if math.isfinite(y) else math.nan
    except Exception:
        return math.nan


def derivative_table(f, a, b, n=10):
    h = (b - a) / 1000
    rows = []
    for i in range(n + 1):
        x = a + (b - a) * i / n
        d = (sv(f, x + h) - sv(f, x - h)) / (2 * h)
        d2 = (sv(f, x + h / 2) - sv(f, x - h / 2)) / h
        err = abs(d2 - d) / 3
        rows.append([x, d, err])
    return rows


def simpson(f, a, b, n):
    if n % 2:
        n += 1
    h = (b - a) / n
    s = sv(f, a) + sv(f, b)
    s += 4 * sum(sv(f, a + (2 * i + 1) * h) for i in range(n // 2))
    s += 2 * sum(sv(f, a + 2 * i * h) for i in range(1, n // 2))
    return s * h / 3


def integral_value(f, a, b):
    s1 = simpson(f, a, b, 200)
    s2 = simpson(f, a, b, 400)
    err = abs(s2 - s1) / 15
    return s2, err


def sympy_derivative(eq):
    try:
        import sympy as sp
        x = sp.symbols("x")
        e = sp.sympify(eq.replace("^", "**"))
        return str(sp.simplify(sp.diff(e, x)))
    except Exception:
        return None


def sympy_integral(eq):
    try:
        import sympy as sp
        x = sp.symbols("x")
        e = sp.sympify(eq.replace("^", "**"))
        return str(sp.simplify(sp.integrate(e, x)))
    except Exception:
        return None


def sympy_antideriv(eq):
    return sympy_integral(eq)


# ════════════════════════════════════════════════════════════
#  Документы преобразований
# ════════════════════════════════════════════════════════════
def doc_slae_to_eq(A, b, meta=None):
    d = D.Document("Преобразование: СЛАУ → уравнения", meta or {})
    d.slae = (A, b)
    s = d.section("Матрица", 1)
    s.matrix([A[i] + [b[i]] for i in range(len(A))], label="[A|b]")
    s = d.section("Уравнения", 1)
    s.code(slae_to_equations(A, b))
    return d


def doc_eq_to_slae(text, meta=None):
    A, b = parse_linear(text)
    d = D.Document("Преобразование: уравнения → СЛАУ", meta or {})
    d.slae = (A, b)
    s = d.section("Исходные уравнения", 1)
    s.code(text)
    s = d.section("Матрица", 1)
    s.matrix([A[i] + [b[i]] for i in range(len(A))], label="[A|b]")
    x = _gauss(A, b)
    if x:
        s.table(["Компонента", "Значение"], [["x%d" % (i + 1), v] for i, v in enumerate(x)])
    return d


def doc_points_to_poly(pts, deg=None, meta=None):
    d = D.Document("Преобразование: точки → полином", meta or {})
    s = d.section("Точки", 1)
    s.table(["x", "y"], [[p[0], p[1]] for p in pts])
    s = d.section("Интерполяция (Лагранж/Вандермонд)", 1)
    c = interp_poly(pts)
    s.kv([("полином", poly_to_string(c)), ("степень", len(c) - 1)])
    s.table(["x", "P(x)", "y", "невязка"],
            [[p[0], poly_eval(c, p[0]), p[1], abs(poly_eval(c, p[0]) - p[1])] for p in pts],
            rules=[(3, "ok", "ok")])
    if deg is not None:
        s = d.section("МНК (deg=%d)" % deg, 1)
        cm, rss, r2 = mnk_poly(pts, deg)
        s.kv([("полином", poly_to_string(cm)), ("RSS", rss), ("R²", r2)])
    d.poly = c
    return d


def doc_poly_to_points(c, xs, meta=None):
    d = D.Document("Преобразование: полином → точки", meta or {})
    s = d.section("Полином", 1)
    s.kv([("P(x)", poly_to_string(c))])
    s.table(["x", "P(x)"], [[x, poly_eval(c, x)] for x in xs])
    d.points = [(x, poly_eval(c, x)) for x in xs]
    return d


def doc_f_derivative(app, meta=None):
    f = make_f(app)
    a = float(app.a_entry.get()); b = float(app.b_entry.get())
    d = D.Document("Преобразование: f → f′", meta or {})
    s = d.section("Исходная f", 1)
    s.kv([("f(x)", app.eq_entry.get()), ("интервал", "[%s; %s]" % (D.fmt(a), D.fmt(b)))])
    s = d.section("Численная производная", 1)
    s.table(["x", "f′(x)", "оценка погрешности"], derivative_table(f, a, b),
            rules=[(2, "ok", "ok")])
    sd = sympy_derivative(app.eq_entry.get())
    if sd:
        s = d.section("Точная производная (SymPy)", 1)
        s.kv([("f′(x)", sd)])
        d.deriv_eq = sd
    return d


def doc_f_integral(app, meta=None):
    f = make_f(app)
    a = float(app.a_entry.get()); b = float(app.b_entry.get())
    val, err = integral_value(f, a, b)
    d = D.Document("Преобразование: f → интеграл", meta or {})
    s = d.section("Определённый интеграл (Симпсон + Рунге)", 1)
    s.kv([("∫f dx на [a,b]", val), ("оценка погрешности", err),
          ("a", a), ("b", b)])
    si = sympy_integral(app.eq_entry.get())
    if si:
        s = d.section("Первообразная (SymPy)", 1)
        s.kv([("∫f dx =", si + " + C")])
        d.antideriv_eq = si
    return d


# ════════════════════════════════════════════════════════════
#  Окно
# ════════════════════════════════════════════════════════════
def pal(app):
    dark = str(getattr(app, "theme", "light")).strip() in ("dark", "ocean", "forest")
    if dark:
        return dict(bg="#11131C", panel="#1B1E2B", head="#0D0F17", text="#E7EAF6",
                    muted="#9BA4BF", line="#2D3245", ok="#4ADE80", bad="#FF5C7A",
                    warn="#FBBF24", accent="#60A5FA", entry="#232739", code="#0F1626")
    return dict(bg="#F4F7FA", panel="#FFFFFF", head="#1E3A5F", text="#1F2937",
                muted="#6B7280", line="#D7DEE7", ok="#15803D", bad="#B91C1C",
                warn="#B45309", accent="#2563EB", entry="#FFFFFF", code="#F1F5F9")


def mix(a, b, t):
    def rgb(h):
        h = str(h).lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) if len(h) == 6 else (150,) * 3
    t = max(0., min(1., t))
    ra, ga, ba = rgb(a); rb, gb, bb = rgb(b)
    q = lambda v: max(0, min(255, int(round(v))))
    return "#%02x%02x%02x" % (q(ra + (rb - ra) * t), q(ga + (gb - ga) * t), q(ba + (bb - ba) * t))


def chip(par, text, cmd, P, tone="ghost"):
    tones = {"main": P["accent"], "ok": P["ok"], "warn": P["warn"], "bad": P["bad"]}
    bg = tones.get(tone, P["panel"])
    fg = "#FFFFFF" if tone != "ghost" else P["text"]
    b = tk.Label(par, text=text, bg=bg, fg=fg, cursor="hand2",
                 font=("Segoe UI", 9, "bold"), padx=10, pady=6,
                 highlightthickness=1, highlightbackground=P["line"])
    b.bind("<Enter>", lambda e: b.configure(bg=mix(bg, P["text"], .15)))
    b.bind("<Leave>", lambda e: b.configure(bg=bg))
    b.bind("<Button-1>", lambda e: cmd())
    return b


OPS = [
    ("slae2eq", "СЛАУ → уравнения"),
    ("eq2slae", "Уравнения → СЛАУ"),
    ("pts2poly", "Точки → полином"),
    ("poly2pts", "Полином → точки"),
    ("f2d", "f → f′"),
    ("f2i", "f → интеграл"),
]


class Convert(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self.doc = None
        self._pc_skip = True
        self.title("🔁 Преобразование задач")
        self.geometry("1280x820")
        self.minsize(1000, 600)
        self.configure(bg=self.P["bg"])
        if icon:
            try:
                icon(self)
            except Exception:
                pass
        P = self.P
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("CV.TCombobox", fieldbackground=P["entry"], background=P["panel"],
                    foreground=P["text"], arrowcolor=P["accent"], bordercolor=P["line"])
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="🔁  ПРЕОБРАЗОВАНИЕ ЗАДАЧ", bg=P["head"], fg="#FFFFFF",
                 font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="СЛАУ↔матрица↔уравнения · точки↔полином↔MNK · f↔f′↔интеграл (численно + SymPy)."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        tk.Label(top, text="Операция:", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=(14, 6), pady=8)
        self.ovar = tk.StringVar(value=OPS[0][1])
        ttk.Combobox(top, textvariable=self.ovar, state="readonly", width=22,
                     values=[o[1] for o in OPS], style="CV.TCombobox").pack(side="left")
        chip(top, "▶ Преобразовать", self.run, P, "ok").pack(side="left", padx=10)
        chip(top, "📥 В приложение", self.apply, P, "main").pack(side="left", padx=4)
        for f in D.available():
            chip(top, f.upper(), lambda f=f: self.export(f), P).pack(side="left", padx=2)
        chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)
        body = tk.Frame(self, bg=P["bg"]); body.pack(fill="both", expand=True, padx=12, pady=8)
        left = tk.Frame(body, bg=P["panel"], width=420, highlightthickness=1,
                        highlightbackground=P["line"])
        left.pack(side="left", fill="y"); left.pack_propagate(False)
        tk.Label(left, text="ВХОДНЫЕ ДАННЫЕ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        self.hint = tk.Label(left, text="", bg=P["panel"], fg=P["muted"],
                             font=("Segoe UI", 8), wraplength=380, justify="left")
        self.hint.pack(anchor="w", padx=12)
        self.data = tk.Text(left, height=14, bg=P["code"], fg=P["text"], font=("Consolas", 10),
                            relief="flat", padx=10, pady=8, insertbackground=P["accent"])
        self.data.pack(fill="x", padx=12, pady=6)
        bf = tk.Frame(left, bg=P["panel"]); bf.pack(fill="x", padx=12, pady=4)
        chip(bf, "из СЛАУ", self.from_la, P).pack(side="left", padx=2)
        chip(bf, "точки из f(x)", self.from_graph, P).pack(side="left", padx=2)
        chip(bf, "f(x) из окна", self.from_eq, P).pack(side="left", padx=2)
        tk.Label(left, text="deg МНК (для точки→полином):", bg=P["panel"], fg=P["muted"],
                 font=("Segoe UI", 8)).pack(anchor="w", padx=12, pady=(6, 0))
        self.deg = tk.StringVar(value="2")
        tk.Entry(left, textvariable=self.deg, width=6, font=("Consolas", 10), bg=P["entry"],
                 fg=P["text"], relief="flat", insertbackground=P["accent"],
                 highlightthickness=1, highlightbackground=P["line"]).pack(anchor="w", padx=12)
        right = tk.Frame(body, bg=P["bg"]); right.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.prev = tk.Text(right, bg=P["panel"], fg=P["text"], font=("Consolas", 9),
                            wrap="none", padx=12, pady=10, relief="flat", insertwidth=0)
        vs = ttk.Scrollbar(right, orient="vertical", command=self.prev.yview)
        hs = ttk.Scrollbar(right, orient="horizontal", command=self.prev.xview)
        self.prev.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y"); hs.pack(side="bottom", fill="x")
        self.prev.pack(fill="both", expand=True)
        self.ovar.trace_add("write", lambda *a: self._hint())
        self._hint()

    def _hint(self):
        op = self._op()
        hints = {
            "slae2eq": "Матрица: по строке N+1 чисел (A и b). Или нажмите «из СЛАУ».",
            "eq2slae": "Уравнения по строкам: 2x1+3x2-x3=5 (или x,y,z).",
            "pts2poly": "Точки по строкам «x y». deg МНК справа.",
            "poly2pts": "Коэффициенты полинома через пробел (c0 c1 c2 …).",
            "f2d": "Используется f(x) и [a;b] из главного окна.",
            "f2i": "Используется f(x) и [a;b] из главного окна.",
        }
        self.hint.config(text=hints.get(op, ""))

    def _op(self):
        return next((o[0] for o in OPS if o[1] == self.ovar.get()), OPS[0][0])

    def from_la(self):
        w = getattr(self.app, "_la_win", None)
        if w is None or not w.winfo_exists():
            messagebox.showinfo("СЛАУ", "Откройте окно 🧮 СЛАУ", parent=self); return
        A, b, err = w._read()
        if err:
            messagebox.showwarning("СЛАУ", err, parent=self); return
        self.data.delete("1.0", "end")
        self.data.insert("1.0", "\n".join(" ".join(D.fmt(v, 4) for v in A[i] + [b[i]]) for i in range(len(A))))

    def from_graph(self):
        try:
            f = make_f(self.app)
            a = float(self.app.a_entry.get()); b = float(self.app.b_entry.get())
        except Exception:
            return
        n = 6
        self.data.delete("1.0", "end")
        self.data.insert("1.0", "\n".join("%.4f %.6f" % (a + (b - a) * i / n, f(a + (b - a) * i / n)) for i in range(n + 1)))

    def from_eq(self):
        self.data.delete("1.0", "end")
        self.data.insert("1.0", self.app.eq_entry.get())

    def _matrix(self):
        rows = []
        for line in self.data.get("1.0", "end-1c").strip().splitlines():
            p = line.replace(",", " ").replace(";", " ").split()
            try:
                rows.append([float(v) for v in p])
            except ValueError:
                continue
        n = len(rows)
        if not n or any(len(r) != n + 1 for r in rows):
            raise ValueError("ожидается N строк по N+1 чисел")
        return [r[:n] for r in rows], [r[n] for r in rows]

    def run(self):
        op = self._op()
        try:
            if op == "slae2eq":
                A, b = self._matrix()
                self.doc = doc_slae_to_eq(A, b)
            elif op == "eq2slae":
                self.doc = doc_eq_to_slae(self.data.get("1.0", "end-1c"))
            elif op == "pts2poly":
                pts = parse_points(self.data.get("1.0", "end-1c"))
                deg = int(self.deg.get() or 2)
                self.doc = doc_points_to_poly(pts, deg)
            elif op == "poly2pts":
                c = [float(v) for v in self.data.get("1.0", "end-1c").replace(",", " ").split()]
                a = float(self.app.a_entry.get()); b = float(self.app.b_entry.get())
                xs = [a + (b - a) * i / 10 for i in range(11)]
                self.doc = doc_poly_to_points(c, xs)
            elif op == "f2d":
                self.doc = doc_f_derivative(self.app)
            elif op == "f2i":
                self.doc = doc_f_integral(self.app)
        except Exception as ex:
            messagebox.showwarning("Преобразование", str(ex), parent=self)
            return
        self.prev.configure(state=tk.NORMAL); self.prev.delete("1.0", "end")
        self.prev.insert("1.0", D.render(self.doc, "md"))
        self.prev.configure(state=tk.DISABLED)

    def apply(self):
        if not self.doc:
            self.run()
        d = self.doc
        try:
            if getattr(d, "slae", None):
                w = getattr(self.app, "_la_win", None)
                if w is not None and w.winfo_exists():
                    A, b = d.slae
                    w.set_size(len(A))
                    w.A, w.b = A, b
                    w._put()
                    messagebox.showinfo("Применено", "Матрица передана в окно СЛАУ", parent=self)
                else:
                    self.app._import_slae = d.slae
                    messagebox.showinfo("Применено", "Откройте 🧮 СЛАУ — данные подхватятся", parent=self)
            elif getattr(d, "poly", None):
                self.app.eq_entry.delete(0, "end")
                self.app.eq_entry.insert(0, poly_to_string(d.poly).replace("^", "**"))
                if hasattr(self.app, "_nm_on_type"):
                    self.app._nm_on_type()
            elif getattr(d, "deriv_eq", None):
                self.app.eq_entry.delete(0, "end")
                self.app.eq_entry.insert(0, d.deriv_eq.replace("^", "**"))
            elif getattr(d, "antideriv_eq", None):
                self.app.eq_entry.delete(0, "end")
                self.app.eq_entry.insert(0, d.antideriv_eq.replace("^", "**"))
            elif getattr(d, "points", None):
                self.app._import_points = d.points
                messagebox.showinfo("Применено", "Точки сохранены для интерполяции", parent=self)
        except Exception as ex:
            messagebox.showerror("Применить", str(ex), parent=self)

    def export(self, fmt):
        if not self.doc:
            self.run()
        ex = D.EXPORTERS.get(fmt)
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=ex.ext,
                                          filetypes=[(fmt.upper(), "*" + ex.ext)])
        if not fp:
            return
        try:
            D.save(self.doc, fmt, fp)
            messagebox.showinfo("Сохранено", fp, parent=self)
        except Exception as ex:
            messagebox.showerror("Экспорт", str(ex), parent=self)

    def _close(self):
        try:
            self.app._convert_win = None
        except Exception:
            pass
        self.destroy()


def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)
    cls.nm_parse_linear = staticmethod(parse_linear)
    cls.nm_slae_to_eq = staticmethod(slae_to_equations)
    cls.nm_interp_poly = staticmethod(interp_poly)
    cls.nm_mnk_poly = staticmethod(mnk_poly)

    def open_convert(self):
        w = getattr(self, "_convert_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._convert_win = Convert(self, icon)
        except Exception as ex:
            messagebox.showerror("Преобразование", str(ex))
    cls.open_convert = open_convert

    _oi = cls.__init__

    def __init__(self, root):
        self._convert_win = None
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="🔁 Преобразование", command=self.open_convert,
                      bg="#FEF3C7", fg="#92400E", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="СЛАУ↔уравнения · точки↔полином · f↔f′↔интеграл",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Alt-T>", lambda e: self.open_convert())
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

    A = [[2., 1., -1.], [-3., -1., 2.], [-2., 1., 2.]]
    b = [8., -11., -3.]
    eq = slae_to_equations(A, b)
    A2, b2 = parse_linear(eq)
    check("roundtrip СЛАУ→ур→СЛАУ", all(abs(A2[i][j] - A[i][j]) < 1e-9 for i in range(3) for j in range(3))
          and all(abs(b2[i] - b[i]) < 1e-9 for i in range(3)))
    A3, b3 = parse_linear("2x+ y - z = 8\n-3x - y + 2z = -11\n-2x + y + 2z = -3")
    check("парсер x,y,z", abs(A3[0][0] - 2) < 1e-9 and abs(b3[0] - 8) < 1e-9)
    A4, b4 = parse_linear("2e0x1 + 1.5e-1x2 = 1e1")
    check("научная нотация", abs(A4[0][1] - 0.15) < 1e-12 and abs(b4[0] - 10) < 1e-9)
    pts = [(0., 1.), (1., 3.), (2., 7.), (3., 13.)]
    c = interp_poly(pts)
    check("интерполяция восстанавливает y", all(abs(poly_eval(c, x) - y) < 1e-8 for x, y in pts))
    cm, rss, r2 = mnk_poly(pts, 2)
    check("МНК deg2 точный на квадратике", rss < 1e-12 and abs(r2 - 1) < 1e-9)
    d = doc_points_to_poly(pts, 2)
    check("doc валиден", d.validate() == [])
    f = lambda x: x * x
    rows = derivative_table(f, 0, 4)
    at2 = [r for r in rows if abs(r[0] - 2) < 1e-9]
    check("f′(2)≈4", bool(at2) and abs(at2[0][1] - 4) < 1e-3)
    val, err = integral_value(f, 0, 3)
    check("∫x²=9", abs(val - 9) < 1e-6 and err < 1e-6)
    sd = sympy_derivative("x**2")
    check("sympy f′ (опц.)", sd is None or "2*x" in sd.replace(" ", ""))
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    selftest()