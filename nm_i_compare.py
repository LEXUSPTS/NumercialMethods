# nm_i_compare.py — I2: «решить всеми методами» + сравнение + документ
# Самотест: python nm_i_compare.py
from __future__ import annotations

import math
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from typing import Any, List, Optional, Tuple

import nm_doc as D


# ════════════════════════════════════════════════════════════
#  Математические помощники (самодостаточные)
# ════════════════════════════════════════════════════════════
def sv(f, x):
    try:
        y = f(x)
        if isinstance(y, complex):
            return math.nan
        y = float(y)
        return y if math.isfinite(y) else math.nan
    except Exception:
        return math.nan


def d1(f, x, h=None):
    h = h or 1e-6 * max(1.0, abs(x))
    p, m = sv(f, x + h), sv(f, x - h)
    return math.nan if (math.isnan(p) or math.isnan(m)) else (p - m) / (2 * h)


def is_pole(f, r):
    v = []
    for h in (1e-2, 1e-3, 1e-4, 1e-5):
        a, b = abs(sv(f, r - h)), abs(sv(f, r + h))
        if math.isnan(a) or math.isnan(b):
            return True
        v.append(min(a, b))
    return all(v[i + 1] > v[i] * 3 for i in range(3)) and v[-1] > 1e3


def multiplicity(f, r):
    for h in (1e-2, 1e-3, 1e-4, 1e-5):
        a1, a2 = abs(sv(f, r + h)), abs(sv(f, r + 2 * h))
        if a1 > 1e-300 and a2 > 1e-300 and math.isfinite(a1) and math.isfinite(a2):
            try:
                m = math.log(a2 / a1) / math.log(2.0)
            except Exception:
                continue
            if 0.4 < m < 8.5:
                return max(1, int(round(m)))
    return 1


def estimate_order(hist, root):
    xs = []
    for row in hist:
        if not isinstance(row, (tuple, list)) or len(row) < 2:
            continue
        i = 3 if len(row) >= 6 else 1
        try:
            xs.append(float(row[i]))
        except Exception:
            continue
    e = [abs(x - root) for x in xs]
    e = [v for v in e if 1e-14 < v < 1e6]
    if len(e) < 4:
        return None
    ps = []
    for i in range(1, len(e) - 1):
        a, b, c = e[i - 1], e[i], e[i + 1]
        if a > b > c > 0:
            try:
                p = math.log(c / b) / math.log(b / a)
            except Exception:
                continue
            if 0.2 < p < 6.0:
                ps.append(p)
    if not ps:
        return None
    ps.sort()
    return ps[len(ps) // 2]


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


def norm_raw(raw):
    root, hist, info = None, [], {}
    if isinstance(raw, (tuple, list)):
        root = raw[0] if raw else None
        if len(raw) > 1 and isinstance(raw[1], (list, tuple)):
            hist = list(raw[1])
        if len(raw) > 2 and isinstance(raw[2], dict):
            info = raw[2]
    elif isinstance(raw, (int, float)):
        root = float(raw)
    try:
        root = float(root) if root is not None else None
    except Exception:
        root = None
    return root, hist, info


# ════════════════════════════════════════════════════════════
#  Сравнение нелинейных методов
# ════════════════════════════════════════════════════════════
ROOT_METHODS = [
    ("bisection", "Бисекция"),
    ("chord_method", "Хорды"),
    ("newton_method", "Ньютон"),
    ("secant_method", "Секущие"),
    ("brent_method", "Брент"),
    ("simple_iteration", "МПИ"),
    ("ridder_method", "Риддерс"),
    ("muller_method", "Мюллер"),
]


def compare_roots(app, meta=None, sigma=None) -> D.Document:
    eq = app.eq_entry.get()
    a = float(app.a_entry.get().replace(",", "."))
    b = float(app.b_entry.get().replace(",", "."))
    sig = float(sigma if sigma is not None else app.sigma_entry.get().replace(",", "."))
    f = make_f(app)
    doc = D.Document("Сравнение методов: нелинейное уравнение", meta or {})
    s = doc.section("Постановка", 1)
    s.kv([("f(x)", eq), ("a", a), ("b", b), ("σ", sig)])
    rows = []
    details = []
    mx = None
    try:
        import methods_extra as mx
    except Exception:
        mx = None
    for attr, ru in ROOT_METHODS:
        fn = getattr(app, attr, None) or (getattr(mx, attr, None) if mx else None)
        if not callable(fn):
            continue
        t0 = time.perf_counter()
        err = None
        try:
            raw = fn(f, a, b, sig)
        except Exception as ex:
            raw, err = None, str(ex)[:80]
        ms = (time.perf_counter() - t0) * 1000
        root, hist, info = norm_raw(raw)
        res = abs(sv(f, root)) if root is not None else None
        pole = is_pole(f, root) if root is not None else False
        lim = max(sig * 100, 1e-7)
        ok = (root is not None and res is not None and math.isfinite(res)
              and res <= lim and not pole and err is None)
        order = estimate_order(hist, root) if root is not None else None
        mult = multiplicity(f, root) if root is not None else None
        dd = abs(d1(f, root)) if root is not None else None
        cond = (1.0 / dd) if (dd and math.isfinite(dd) and dd > 0) else None
        verdict = "✅ сошёлся" if ok else ("❌ " + (err or ("полюс" if pole else "не сошёлся")))
        rows.append([ru, root, res, len(hist), order, mult, cond, ms, verdict])
        details.append("%s: %s; невязка=%s; итераций=%d; p=%s; кратность=%s; cond=%s; %.2f мс"
                       % (ru, D.fmt(root, 8), D.fmt(res, 3), len(hist),
                          D.fmt(order, 2), mult, D.fmt(cond, 3), ms))
    tb = s.table(["Метод", "Корень", "|f(root)|", "Итер.", "Порядок p",
                  "Кратность", "cond", "мс", "Вердикт"],
                 rows, prec=6, rules=[(2, "ok", "ok")], caption="Сравнение нелинейных методов")
    good = [r for r in rows if str(r[8]).startswith("✅")]
    best = min(good, key=lambda r: (r[2] if r[2] is not None else 9e9, r[7])) if good else None
    s2 = doc.section("Вывод", 1)
    if best:
        s2.text("Лучший по невязке/времени: %s (корень %s, невязка %s, %.2f мс)."
                % (best[0], D.fmt(best[1], 8), D.fmt(best[2], 3), best[7]), "ok")
    else:
        s2.text("Ни один метод не подтвердил корень на [%s; %s]. Проверьте отделение корня, "
                "кратность и область определения." % (D.fmt(a), D.fmt(b)), "warn")
    s2.list(details)
    return doc


# ════════════════════════════════════════════════════════════
#  Сравнение методов СЛАУ
# ════════════════════════════════════════════════════════════
def get_slae(app):
    w = getattr(app, "_la_win", None)
    if w is not None:
        try:
            if w.winfo_exists():
                A, b, err = w._read()
                if not err:
                    return A, b
        except Exception:
            pass
    return [[4., -1., 1.], [2., 5., -2.], [1., 2., 4.]], [12., 9., 1.]


def compare_slae(app, meta=None, A=None, b=None) -> D.Document:
    if A is None:
        A, b = get_slae(app)
    n = len(A)
    doc = D.Document("Сравнение методов: СЛАУ", meta or {})
    s = doc.section("Постановка", 1)
    s.matrix([A[i] + [b[i]] for i in range(n)], label="[A|b]")
    doc.slae = (A, b)
    cond = det = rank = None
    try:
        import nm_linalg as L
        det, _, sing = L.det_steps(A)
        rank = L.rank_of(A)
        Ai, _, iok, _ = L.inverse_steps(A)
        cond = L.norm1(A) * L.norm1(Ai) if iok else None
    except Exception:
        L = None
    s.kv([("N", n), ("det A", det), ("rank A", rank), ("cond(A)", cond)])
    rows = []
    details = []
    S = None
    try:
        import nm_steps as S
    except Exception:
        S = None

    def resid(x):
        if x is None:
            return None
        return math.sqrt(sum((sum(A[i][j] * x[j] for j in range(n)) - b[i]) ** 2 for i in range(n)))

    direct = []
    if L:
        direct = [("Гаусс+pivot", L.solve_gauss), ("Жордан", L.solve_jordan),
                  ("Крамер", L.solve_cramer), ("Обратная", L.solve_inverse), ("LU", L.solve_lu)]
    for ru, fn in direct:
        t0 = time.perf_counter()
        try:
            x, st, ok, msg = fn(A, b)
        except Exception as ex:
            x, ok, msg = None, False, str(ex)[:60]
        ms = (time.perf_counter() - t0) * 1000
        r = resid(x)
        good = ok and r is not None and r < 1e-6 * max(1.0, max(abs(v) for v in b))
        rows.append([ru, ", ".join(D.fmt(v, 5) for v in (x or [])[:4]) + ("…" if n > 4 else ""),
                     r, None, None, None, cond, ms, "✅" if good else "❌ " + (msg or "")])
        details.append("%s: ‖невязка‖=%s, %.2f мс, %s" % (ru, D.fmt(r, 3), ms, "ok" if good else msg))
    if S:
        for ru, kw in (("Якоби", False), ("Зейдель", True)):
            t0 = time.perf_counter()
            try:
                rd, st = S.jacobi_seidel(A, b, seidel=kw)
                x, it = rd["x"], rd["iters"]
                ok = True
            except Exception as ex:
                x, it, ok = None, 0, False
            ms = (time.perf_counter() - t0) * 1000
            r = resid(x)
            good = ok and r is not None and r < 1e-6 * max(1.0, max(abs(v) for v in b))
            rows.append([ru, ", ".join(D.fmt(v, 5) for v in (x or [])[:4]), r, it,
                         None, None, cond, ms, "✅" if good else "❌"])
            details.append("%s: итераций=%d, ‖невязка‖=%s" % (ru, it, D.fmt(r, 3)))
        t0 = time.perf_counter()
        try:
            rd, st = S.progonka(A, b)
            x = rd["x"]; ok = True
        except Exception:
            x, ok = None, False
        ms = (time.perf_counter() - t0) * 1000
        r = resid(x)
        rows.append(["Прогонка", ", ".join(D.fmt(v, 5) for v in (x or [])[:4]), r, None,
                     None, None, cond, ms, "✅" if ok and r is not None and r < 1e-6 else "❌ не трёхдиаг."])
    s.table(["Метод", "x (первые)", "‖невязка‖", "Итер.", "p", "кратн.", "cond", "мс", "Итог"],
            rows, prec=6, rules=[(2, "ok", "ok")], caption="Сравнение методов СЛАУ")
    s2 = doc.section("Вывод", 1)
    good = [r for r in rows if str(r[8]).startswith("✅")]
    s2.text("Согласованных методов: %d из %d." % (len(good), len(rows)),
            "ok" if len(good) == len(rows) else "warn")
    s2.list(details)
    return doc


# ════════════════════════════════════════════════════════════
#  Окно сравнения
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


class Compare(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self.doc = None
        self._pc_skip = True
        self.title("⇄ Сравнение всех методов")
        self.geometry("1360x820")
        self.minsize(1040, 600)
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
        st.configure("CP.Treeview", background=P["panel"], fieldbackground=P["panel"],
                    foreground=P["text"], rowheight=25, borderwidth=0, font=("Consolas", 9))
        st.configure("CP.Treeview.Heading", background=P["head"], foreground="#FFFFFF",
                    font=("Segoe UI", 9, "bold"), relief="flat", padding=6)
        st.map("CP.Treeview", background=[("selected", P["accent"])],
              foreground=[("selected", "#FFFFFF")])
        st.configure("CP.TCombobox", fieldbackground=P["entry"], background=P["panel"],
                    foreground=P["text"], arrowcolor=P["accent"], bordercolor=P["line"])
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.run()

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="⇄  ВСЕ МЕТОДЫ НА ОДНОЙ ЗАДАЧЕ", bg=P["head"], fg="#FFFFFF",
                 font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="Ответ · невязка · итерации · время · порядок p · кратность · обусловленность · вердикт."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        tk.Label(top, text="Задача:", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=(14, 6), pady=8)
        self.svar = tk.StringVar(value="Нелинейное уравнение")
        ttk.Combobox(top, textvariable=self.svar, state="readonly", width=22,
                     values=["Нелинейное уравнение", "СЛАУ"], style="CP.TCombobox").pack(side="left")
        chip(top, "▶ Сравнить", self.run, P, "ok").pack(side="left", padx=10)
        for f in D.available():
            chip(top, f.upper(), lambda f=f: self.export(f), P).pack(side="left", padx=2)
        chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)
        body = tk.Frame(self, bg=P["bg"]); body.pack(fill="both", expand=True, padx=12, pady=8)
        self.tv = ttk.Treeview(body, columns=("m", "x", "res", "it", "p", "mult", "cond", "ms", "v"),
                               show="headings", style="CP.Treeview")
        for c, h, w in (("m", "Метод", 130), ("x", "Ответ", 220), ("res", "Невязка", 100),
                        ("it", "Итер.", 60), ("p", "p", 60), ("mult", "Кратн.", 60),
                        ("cond", "cond", 100), ("ms", "мс", 70), ("v", "Вердикт", 200)):
            self.tv.heading(c, text=h); self.tv.column(c, width=w,
                                                      anchor="w" if c in ("m", "x", "v") else "e")
        vs = ttk.Scrollbar(body, orient="vertical", command=self.tv.yview)
        hs = ttk.Scrollbar(body, orient="horizontal", command=self.tv.xview)
        self.tv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y"); hs.pack(side="bottom", fill="x")
        self.tv.pack(fill="both", expand=True)
        self.tv.tag_configure("ok", foreground=P["ok"])
        self.tv.tag_configure("bad", foreground=P["bad"])
        bot = tk.Frame(self, bg=P["panel"]); bot.pack(fill="x", padx=12, pady=(0, 12))
        self.txt = tk.Text(bot, height=8, bg=P["code"], fg=P["text"], font=("Consolas", 9),
                           wrap="word", relief="flat", padx=10, pady=8, insertwidth=0)
        self.txt.pack(fill="x")

    def run(self):
        try:
            if self.svar.get() == "СЛАУ":
                self.doc = compare_slae(self.app)
            else:
                self.doc = compare_roots(self.app)
        except Exception as ex:
            messagebox.showwarning("Сравнение", str(ex), parent=self)
            return
        self.tv.delete(*self.tv.get_children())
        tb = None
        for sec in self.doc.sections:
            for b in sec.blocks:
                if isinstance(b, D.TableBlock):
                    tb = b
        if tb:
            for r in range(len(tb.rows)):
                row = tb.rows[r]
                tag = "ok" if str(row[8]).startswith("✅") else "bad"
                self.tv.insert("", "end", values=(
                    row[0], row[1] if isinstance(row[1], str) else D.fmt(row[1], 8),
                    D.fmt(row[2], 3), row[3] if row[3] is not None else "—",
                    D.fmt(row[4], 2), row[5] if row[5] is not None else "—",
                    D.fmt(row[6], 3), "%.1f" % row[7], row[8]), tags=(tag,))
        self.txt.configure(state=tk.NORMAL); self.txt.delete("1.0", "end")
        for sec in self.doc.sections:
            for b in sec.blocks:
                if isinstance(b, D.TextBlock):
                    self.txt.insert("end", b.body + "\n")
                if isinstance(b, D.ListBlock):
                    for it in b.items:
                        self.txt.insert("end", "· " + it + "\n")
        self.txt.configure(state=tk.DISABLED)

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
            self.app._compare_win = None
        except Exception:
            pass
        self.destroy()


def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)
    cls.nm_compare_roots = staticmethod(compare_roots)
    cls.nm_compare_slae = staticmethod(compare_slae)

    def open_compare(self):
        w = getattr(self, "_compare_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._compare_win = Compare(self, icon)
        except Exception as ex:
            messagebox.showerror("Сравнение", str(ex))
    cls.open_compare = open_compare

    _oi = cls.__init__

    def __init__(self, root):
        self._compare_win = None
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="⇄ Сравнение", command=self.open_compare,
                      bg="#E0E7FF", fg="#3730A3", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="все методы: ответ · невязка · итерации · время · p · кратность · cond",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Alt-C>", lambda e: self.open_compare())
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
#  Самотест (без GUI)
# ════════════════════════════════════════════════════════════
class _FakeApp:
    def __init__(self, eq, a, b, sig=1e-9):
        self._eq, self._a, self._b, self._sig = eq, a, b, sig
        self.multi_vars = {}

    class _E:
        def __init__(self, v):
            self.v = v

        def get(self):
            return self.v

    @property
    def eq_entry(self):
        return self._E(self._eq)

    @property
    def a_entry(self):
        return self._E(str(self._a))

    @property
    def b_entry(self):
        return self._E(str(self._b))

    @property
    def sigma_entry(self):
        return self._E(str(self._sig))

    def parse_equation(self, eq):
        import math as _m
        env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}
        code = compile(eq.replace("^", "**"), "<eq>", "eval")

        def fp(e):
            g = dict(env); g.update(e)
            return eval(code, {"__builtins__": {}}, g)
        return fp, ["x"]

    # методы
    def bisection(self, f, a, b, tol):
        fa, fb = f(a), f(b)
        if fa * fb > 0:
            return None, []
        hist = []
        for k in range(200):
            c = (a + b) / 2
            fc = f(c)
            hist.append((k, a, b, c, fc, abs(b - a)))
            if abs(b - a) <= tol:
                return c, hist
            if (fa < 0) != (fc < 0):
                b = c
            else:
                a, fa = c, fc
        return (a + b) / 2, hist

    def newton_method(self, f, a, b, tol):
        x = b
        hist = []
        for k in range(100):
            fx = f(x)
            d = d1(f, x)
            if abs(d) < 1e-14:
                return None, hist
            nx = x - fx / d
            hist.append((k, x, fx, d, abs(nx - x)))
            if abs(nx - x) <= tol:
                return nx, hist
            x = nx
        return x, hist

    def secant_method(self, f, a, b, tol):
        x0, x1 = a, b
        hist = []
        for k in range(100):
            f0, f1 = f(x0), f(x1)
            if abs(f1 - f0) < 1e-300:
                return None, hist
            nx = x1 - f1 * (x1 - x0) / (f1 - f0)
            hist.append((k, x0, x1, nx, f1))
            if abs(nx - x1) <= tol:
                return nx, hist
            x0, x1 = x1, nx
        return x1, hist


def selftest(verbose=True) -> bool:
    ok = True

    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and cond

    app = _FakeApp("x**2 - 4", 0, 3)
    doc = compare_roots(app)
    check("doc валиден", doc.validate() == [])
    tb = [b for s in doc.sections for b in s.blocks if isinstance(b, D.TableBlock)][0]
    check("методов >= 3", len(tb.rows) >= 3)
    good = [r for r in tb.rows if str(r[8]).startswith("✅")]
    check("есть сошедшиеся", len(good) >= 2)
    check("корень ≈ 2", all(abs(r[1] - 2) < 1e-6 for r in good))
    check("невязки малы", all(r[2] < 1e-6 for r in good))
    md = D.render(doc, "md")
    check("md не пуст", len(md) > 100)
    app2 = _FakeApp("(x-2)**2", 0, 4)
    doc2 = compare_roots(app2)
    tb2 = [b for s in doc2.sections for b in s.blocks if isinstance(b, D.TableBlock)][0]
    check("кратный: ньютон ok", any(str(r[8]).startswith("✅") and r[0] == "Ньютон" for r in tb2.rows))
    check("кратный: бисекция fail", any(not str(r[8]).startswith("✅") and r[0] == "Бисекция" for r in tb2.rows))
    doc3 = compare_slae(app)
    check("slae doc валиден", doc3.validate() == [])
    tb3 = [b for s in doc3.sections for b in s.blocks if isinstance(b, D.TableBlock)][0]
    check("slae методов >= 3", len(tb3.rows) >= 3)
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    selftest()