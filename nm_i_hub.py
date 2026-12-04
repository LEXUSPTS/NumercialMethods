# nm_i_hub.py — I8+I11: хаб экспорта + печать + копирование
# Самотест: python nm_i_hub.py
from __future__ import annotations

import math
import os
import tempfile
import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox, filedialog

import nm_doc as D


# ════════════════════════════════════════════════════════════
#  Математика / утилиты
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


def sv(f, x):
    try:
        y = f(x)
        if isinstance(y, complex):
            return math.nan
        y = float(y)
        return y if math.isfinite(y) else math.nan
    except Exception:
        return math.nan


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


# ════════════════════════════════════════════════════════════
#  Сборщики документов для разных источников
# ════════════════════════════════════════════════════════════
def doc_roots(app, meta):
    doc = D.Document("Решение нелинейного уравнения", meta)
    eq = app.eq_entry.get()
    a = float(app.a_entry.get().replace(",", "."))
    b = float(app.b_entry.get().replace(",", "."))
    s = float(app.sigma_entry.get().replace(",", "."))
    s1 = doc.section("Постановка")
    s1.kv([("f(x)", eq), ("a", a), ("b", b), ("σ", s)])
    f = make_f(app)
    pairs = [("bisection", "Бисекция"), ("chord_method", "Хорды"),
             ("newton_method", "Ньютон"), ("secant_method", "Секущие")]
    try:
        import methods_extra as mx
        pairs += [("brent_method", "Брент"), ("simple_iteration", "МПИ")]
    except Exception:
        mx = None
    rows = []
    for attr, ru in pairs:
        fn = getattr(app, attr, None) or (getattr(mx, attr, None) if mx else None)
        if not callable(fn):
            continue
        try:
            raw = fn(f, a, b, s)
            root = raw[0] if isinstance(raw, (tuple, list)) else raw
        except Exception:
            root = None
        res = abs(sv(f, root)) if root is not None else None
        ok = root is not None and res is not None and math.isfinite(res) and res <= 1e-6
        rows.append([ru, D.fmt(root, 8), D.fmt(res, 3), "✅" if ok else "❌"])
    doc.section("Сравнение").table(["Метод", "Корень", "|f(root)|", "Итог"], rows, rules=[(2, "ok", "ok")])
    return doc


def doc_slae(app, meta):
    doc = D.Document("Решение системы линейных уравнений", meta)
    A = b = None
    w = getattr(app, "_la_win", None)
    if w is not None:
        try:
            if w.winfo_exists():
                A, b, err = w._read()
                if err:
                    A = b = None
        except Exception:
            A = b = None
    if A is None:
        A = [[4., -1., 1.], [2., 5., -2.], [1., 2., 4.]]
        b = [12., 9., 1.]
    doc.slae = (A, b)
    n = len(A)
    doc.matrix([A[i] + [b[i]] for i in range(n)], label="[A|b]")  # type: ignore
    x = _gauss(A, b)
    if x:
        doc.table(["Компонента", "Значение", "Невязка"],  # type: ignore
                  [["x%d" % (i + 1), D.fmt(x[i], 8),
                    D.fmt(abs(sum(A[i][j] * x[j] for j in range(n)) - b[i]), 3)] for i in range(n)])
    return doc


def doc_interp(app, meta):
    doc = D.Document("Интерполяция и аппроксимация", meta)
    f = make_f(app)
    a = float(app.a_entry.get()); b = float(app.b_entry.get())
    n = 5
    pts = [(a + (b - a) * i / n, sv(f, a + (b - a) * i / n)) for i in range(n + 1)]
    doc.table(["x", "y"], [[D.fmt(x, 5), D.fmt(y, 6)] for x, y in pts])  # type: ignore
    return doc


def doc_graph(app, meta):
    doc = D.Document("График функции", meta)
    f = make_f(app)
    a = float(app.a_entry.get()); b = float(app.b_entry.get())
    s = doc.section("Постановка")
    s.kv([("f(x)", app.eq_entry.get()), ("a", a), ("b", b)])
    N = 200
    xs = [a + (b - a) * i / N for i in range(N + 1)]
    ys = [sv(f, x) for x in xs]
    good = [y for y in ys if math.isfinite(y)]
    y0, y1 = (min(good), max(good)) if good else (-1, 1)
    W, H = 600, 360
    px = lambda x: (x - a) / (b - a) * W
    py = lambda y: H - (y - y0) / (y1 - y0) * H
    segs, cur = [], []
    for x, y in zip(xs, ys):
        if math.isfinite(y):
            cur.append("%.1f,%.1f" % (px(x), py(max(y0, min(y1, y)))))
        else:
            if len(cur) > 1:
                segs.append(cur)
            cur = []
    if len(cur) > 1:
        segs.append(cur)
    paths = "".join('<polyline fill="none" stroke="#2563EB" stroke-width="2" points="%s"/>'
                    % " ".join(c) for c in segs)
    zero = py(0) if y0 <= 0 <= y1 else None
    axis = ('<line x1="0" y1="%.1f" x2="%d" y2="%.1f" stroke="#94A3B8"/>' % (zero, W, zero)) if zero is not None else ""
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
           '<rect width="%d" height="%d" fill="#FFFFFF"/>%s%s</svg>' % (W, H, W, H, W, H, axis, paths))
    s.svg(svg, caption="График f(x)")
    return doc


def doc_compare(app, meta):
    try:
        import nm_i_compare as IC
        return IC.compare_roots(app, meta)
    except Exception:
        return doc_roots(app, meta)


def doc_convert(app, meta):
    try:
        import nm_i_convert as IC
        f = make_f(app)
        a = float(app.a_entry.get()); b = float(app.b_entry.get())
        rows = IC.derivative_table(f, a, b)
        doc = D.Document("Производная и интеграл", meta)
        s = doc.section("Производная")
        s.kv([("f(x)", app.eq_entry.get()), ("a", a), ("b", b)])
        s.table(["x", "f′(x)", "погр."], rows, rules=[(2, "ok", "ok")])
        val, err = IC.integral_value(f, a, b)
        doc.section("Интеграл").kv([("∫f dx", val), ("оценка погрешности", err)])
        return doc
    except Exception:
        return D.Document("Преобразование (модуль недоступен)", meta)


SOURCES = [
    ("Корни", doc_roots),
    ("СЛАУ", doc_slae),
    ("Интерполяция", doc_interp),
    ("График", doc_graph),
    ("Сравнение", doc_compare),
    ("Преобразование", doc_convert),
]


# ════════════════════════════════════════════════════════════
#  Копирование в разных форматах
# ════════════════════════════════════════════════════════════
def copy_md(doc):
    return D.render(doc, "md")


def copy_tex(doc):
    return D.render(doc, "tex")


def copy_csv(doc):
    return D.render(doc, "csv")


def copy_tsv(doc):
    lines = []
    for s in doc.sections:
        for b in s.blocks:
            if isinstance(b, D.TableBlock):
                lines.append("\t".join(str(h) for h in b.headers))
                for r in range(len(b.rows)):
                    lines.append("\t".join(b.cell(r, j) for j in range(len(b.headers))))
                lines.append("")
            elif isinstance(b, D.MatrixBlock):
                for row in b.data:
                    lines.append("\t".join(D.fmt(v, b.prec) for v in row))
                lines.append("")
    return "\n".join(lines)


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


def chip(par, text, cmd, P, tone="ghost", big=False):
    tones = {"main": P["accent"], "ok": P["ok"], "warn": P["warn"], "bad": P["bad"]}
    bg = tones.get(tone, P["panel"])
    fg = "#FFFFFF" if tone != "ghost" else P["text"]
    b = tk.Label(par, text=text, bg=bg, fg=fg, cursor="hand2",
                 font=("Segoe UI", 10 if big else 9, "bold"),
                 padx=12 if big else 10, pady=7 if big else 6,
                 highlightthickness=1, highlightbackground=P["line"])
    b.bind("<Enter>", lambda e: b.configure(bg=mix(bg, P["text"], .15)))
    b.bind("<Leave>", lambda e: b.configure(bg=bg))
    b.bind("<Button-1>", lambda e: cmd())
    return b


class Hub(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self.doc = None
        self._pc_skip = True
        self.title("📤 Хаб экспорта")
        self.geometry("1360x880")
        self.minsize(1080, 640)
        self.configure(bg=self.P["bg"])
        if icon:
            try:
                icon(self)
            except Exception:
                pass
        P = self.P
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except Exception:
            pass
        s.configure("HB.TCombobox", fieldbackground=P["entry"], background=P["panel"],
                    foreground=P["text"], arrowcolor=P["accent"], bordercolor=P["line"])
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.build_doc()

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="📤  ХАБ ЭКСПОРТА · ВСЕ ФОРМАТЫ · ПЕЧАТЬ · КОПИРОВАНИЕ",
                 bg=P["head"], fg="#FFFFFF", font=("Segoe UI", 13, "bold")
                 ).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="Соберите документ, экспортируйте в 11 форматов, распечатайте или скопируйте как LaTeX/MD/CSV/TSV."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        meta = tk.Frame(self, bg=P["panel"]); meta.pack(fill="x")
        self.mvars = {}
        for i, (k, lab) in enumerate([("вуз", "Вуз"), ("кафедра", "Кафедра"),
                                     ("ФИО", "ФИО"), ("группа", "Группа"),
                                     ("вариант", "Вариант"), ("преподаватель", "Проверил")]):
            tk.Label(meta, text=lab, bg=P["panel"], fg=P["muted"],
                     font=("Segoe UI", 8)).grid(row=0, column=i, padx=(12, 2),
                                               pady=(6, 0), sticky="w")
            v = tk.StringVar()
            tk.Entry(meta, textvariable=v, width=14, font=("Segoe UI", 9), bg=P["entry"],
                     fg=P["text"], relief="flat", insertbackground=P["accent"],
                     highlightthickness=1, highlightbackground=P["line"]).grid(
                row=1, column=i, padx=(12, 2), pady=(0, 6))
            self.mvars[k] = v
        top = tk.Frame(self, bg=P["bg"]); top.pack(fill="x", padx=12, pady=6)
        tk.Label(top, text="Источник:", bg=P["bg"], fg=P["text"],
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        self.svar = tk.StringVar(value=SOURCES[0][0])
        ttk.Combobox(top, textvariable=self.svar, state="readonly", width=20,
                     values=[c[0] for c in SOURCES], style="HB.TCombobox").pack(side="left", padx=6)
        chip(top, "🔄 Собрать", self.build_doc, P, "ok").pack(side="left", padx=4)
        chip(top, "🖨 Печать", self.do_print, P, "main").pack(side="left", padx=4)
        tk.Label(top, text="копировать:", bg=P["bg"], fg=P["muted"],
                 font=("Segoe UI", 9)).pack(side="left", padx=(14, 4))
        for lab, fn in (("MD", copy_md), ("LaTeX", copy_tex), ("CSV", copy_csv), ("TSV", copy_tsv)):
            chip(top, lab, lambda fn=fn: self.do_copy(fn, lab), P).pack(side="left", padx=2)
        chip(top, "✕", self._close, P).pack(side="right", padx=8)
        exp = tk.Frame(self, bg=P["bg"]); exp.pack(fill="x", padx=12, pady=(0, 6))
        tk.Label(exp, text="Экспорт:", bg=P["bg"], fg=P["muted"],
                 font=("Segoe UI", 9)).pack(side="left")
        for name in D.available():
            chip(exp, name.upper(), lambda n=name: self.export(n), P).pack(side="left", padx=2)
        wrap = tk.Frame(self, bg=P["line"]); wrap.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.prev = tk.Text(wrap, bg=P["panel"], fg=P["text"], font=("Consolas", 9),
                            wrap="none", padx=14, pady=12, relief="flat", insertwidth=0)
        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.prev.yview)
        hs = ttk.Scrollbar(wrap, orient="horizontal", command=self.prev.xview)
        self.prev.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y"); hs.pack(side="bottom", fill="x")
        self.prev.pack(fill="both", expand=True, padx=1, pady=1)
        self.status = tk.Label(self, text="", bg=P["panel"], fg=P["muted"],
                               font=("Segoe UI", 9), anchor="w")
        self.status.pack(side="bottom", fill="x", padx=12, pady=4)

    def _meta(self):
        return {k: v.get() for k, v in self.mvars.items()}

    def build_doc(self):
        src = next((c for c in SOURCES if c[0] == self.svar.get()), SOURCES[0])
        try:
            self.doc = src[1](self.app, self._meta())
        except Exception as ex:
            messagebox.showwarning("Источник", str(ex), parent=self)
            return
        self.prev.configure(state=tk.NORMAL); self.prev.delete("1.0", "end")
        try:
            self.prev.insert("1.0", D.render(self.doc, "md"))
        except Exception as ex:
            self.prev.insert("1.0", str(ex))
        self.prev.configure(state=tk.DISABLED)
        self.status.config(text="собрано: %s · %d разделов" % (src[0], len(self.doc.sections)))

    def export(self, fmt):
        if not self.doc:
            self.build_doc()
        ex = D.EXPORTERS.get(fmt.lower())
        if ex is None:
            return
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=ex.ext,
                                          filetypes=[(fmt.upper(), "*" + ex.ext)])
        if not fp:
            return
        try:
            D.save(self.doc, fmt, fp)
            messagebox.showinfo("Сохранено", fp, parent=self)
            self.status.config(text="сохранено: " + fp)
        except ImportError:
            messagebox.showwarning("Библиотека", "Для %s нужен пакет: %s"
                                                 % (fmt, ", ".join(ex.requires)), parent=self)
        except Exception as ex:
            messagebox.showerror("Экспорт", str(ex), parent=self)

    def do_print(self):
        if not self.doc:
            self.build_doc()
        try:
            html = D.render(self.doc, "html")
        except Exception as ex:
            messagebox.showerror("Печать", str(ex), parent=self); return
        fp = os.path.join(tempfile.gettempdir(), "nm_hub_print.html")
        open(fp, "w", encoding="utf-8").write(html)
        webbrowser.open("file://" + fp)
        self.status.config(text="файл открыт в браузере: %s" % fp)

    def do_copy(self, fn, name):
        if not self.doc:
            self.build_doc()
        try:
            text = fn(self.doc)
        except Exception as ex:
            messagebox.showerror("Копирование", str(ex), parent=self); return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status.config(text="скопировано в буфер: %s (%d симв.)" % (name, len(text)))

    def _close(self):
        try:
            self.app._hub_win = None
        except Exception:
            pass
        self.destroy()


# ════════════════════════════════════════════════════════════
#  Фикс _geom + установка
# ════════════════════════════════════════════════════════════
def _geom_fb(self, w, h):
    try:
        x0, x1 = float(self.view_x_min), float(self.view_x_max)
        y0, y1 = float(self.view_y_min), float(self.view_y_max)
    except Exception:
        x0, x1, y0, y1 = -10., 10., -10., 10.
    if not all(math.isfinite(v) for v in (x0, x1, y0, y1)):
        x0, x1, y0, y1 = -10., 10., -10., 10.
    if x1 - x0 <= 0:
        x1 = x0 + 1
    if y1 - y0 <= 0:
        y1 = y0 + 1
    sx, sy = w / (x1 - x0), h / (y1 - y0)
    return dict(w=w, h=h, x0=x0, x1=x1, y0=y0, y1=y1,
                px=lambda x: (x - x0) * sx, py=lambda y: h - (y - y0) * sy,
                mx=lambda p: x0 + p / sx, my=lambda p: y0 + (h - p) / sy)


def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)

    if not hasattr(cls, "_geom"):
        cls._geom = getattr(cls, "_nm_geom", None) or _geom_fb

    def open_hub(self):
        w = getattr(self, "_hub_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._hub_win = Hub(self, icon)
        except Exception as ex:
            messagebox.showerror("Хаб", str(ex))
    cls.open_hub = open_hub

    _oi = cls.__init__

    def __init__(self, root):
        self._hub_win = None
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="📤 Хаб экспорта", command=self.open_hub,
                      bg="#DBEAFE", fg="#1E40AF", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="все форматы · печать · копировать как LaTeX/MD/CSV/TSV",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Shift-E>", lambda e: self.open_hub())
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
class _E:
    def __init__(self, v=""):
        self.v = v

    def get(self):
        return self.v


class _FakeApp:
    def __init__(self):
        self.eq_entry = _E("x**2 - 4")
        self.a_entry = _E("0")
        self.b_entry = _E("3")
        self.sigma_entry = _E("1e-9")
        self.multi_vars = {}

    def parse_equation(self, eq):
        import math as _m
        env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}
        code = compile(eq.replace("^", "**"), "<eq>", "eval")

        def fp(e):
            g = dict(env); g.update(e)
            return eval(code, {"__builtins__": {}}, g)
        return fp, ["x"]


def selftest(verbose=True) -> bool:
    ok = True

    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and cond

    app = _FakeApp()
    meta = {"вуз": "НГТУ", "ФИО": "Тест"}
    d = doc_roots(app, meta)
    check("корни: doc валиден", d.validate() == [])
    check("корни: есть таблица", any(isinstance(b, D.TableBlock) for s in d.sections for b in s.blocks))
    d = doc_slae(app, meta)
    check("СЛАУ: doc валиден", d.validate() == [])
    d = doc_interp(app, meta)
    check("интерполяция: doc валиден", d.validate() == [])
    d = doc_graph(app, meta)
    check("график: есть SVG", any(isinstance(b, D.SVGBlock) for s in d.sections for b in s.blocks))
    d = doc_compare(app, meta)
    check("сравнение: doc валиден", d.validate() == [])
    d = doc_convert(app, meta)
    check("преобразование: doc валиден", d.validate() == [])
    for fmt in ("md", "html", "txt", "json", "tex", "csv"):
        try:
            out = D.render(d, fmt)
            check("render " + fmt, len(out) > 50)
        except Exception as ex:
            check("render " + fmt + " (%s)" % ex, False)
    check("copy_md", len(copy_md(d)) > 50)
    check("copy_tex", len(copy_tex(d)) > 50)
    check("copy_csv", len(copy_csv(d)) > 0)
    check("copy_tsv", len(copy_tsv(d)) > 0)
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    selftest()