# nm_phase_c.py — C1 интервалы · C2 точность · C3 кратность
#                 C4 статусы · C5 устойчивость · C6 единый Result
#                 + встроенный фикс _geom/_series
import json
import math
import threading
import time
import tkinter as tk
from dataclasses import dataclass, field, asdict
from tkinter import ttk, messagebox, filedialog

ENABLE = {"C1": True, "C2": True, "C3": True, "C4": True, "C5": True, "C6": True}
CAP, HEAD, TAIL = 1200, 600, 400


# ══════════════════ математика (C2, C3) ══════════════════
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
    a, b = sv(f, x + h), sv(f, x - h)
    return math.nan if (math.isnan(a) or math.isnan(b)) else (a - b) / (2 * h)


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


def polish(f, r, steps=4):
    best, fr = r, abs(sv(f, r))
    for _ in range(steps):
        if not math.isfinite(fr) or fr == 0:
            break
        d = d1(f, best)
        if math.isnan(d) or abs(d) < 1e-300:
            break
        c = best - sv(f, best) / d
        if not math.isfinite(c):
            break
        fc = abs(sv(f, c))
        if not math.isfinite(fc) or fc >= fr:
            break
        best, fr = c, fc
    return best


def newton_multiple(f, r0, m, tol=1e-12, it=80):
    x = r0
    for _ in range(it):
        fx = sv(f, x)
        if math.isnan(fx) or abs(fx) <= tol:
            break
        d = d1(f, x)
        if math.isnan(d) or abs(d) < 1e-300:
            break
        nx = x - m * fx / d
        if not math.isfinite(nx):
            break
        if abs(nx - x) <= tol * max(1.0, abs(x)):
            x = nx
            break
        x = nx
    return x


def bisect(f, a, b, tol=1e-12, limit=300):
    fa, fb = sv(f, a), sv(f, b)
    if math.isnan(fa) or math.isnan(fb):
        return None
    if fa == 0:
        return a
    if fb == 0:
        return b
    if (fa < 0) == (fb < 0):
        return None
    for _ in range(limit):
        c = (a + b) * .5
        fc = sv(f, c)
        if math.isnan(fc):
            return None
        if fc == 0 or abs(b - a) <= tol * max(1.0, abs(c)):
            return c
        if (fa < 0) != (fc < 0):
            b, fb = c, fc
        else:
            a, fa = c, fc
    return (a + b) * .5


def validate(a, b, s):
    try:
        a, b, s = float(a), float(b), float(s)
    except Exception:
        return None, "a, b, σ должны быть числами"
    if not (math.isfinite(a) and math.isfinite(b) and math.isfinite(s)):
        return None, "a, b, σ должны быть конечными (не nan/inf)"
    if a >= b:
        return None, "Требуется a < b"
    if s <= 0:
        return None, "σ должно быть больше нуля"
    if s > (b - a):
        return None, "σ больше ширины интервала"
    return (a, b, s), ""


def find_breaks(f, a, b, n=600):
    out, px, py = [], a, sv(f, a)
    for i in range(1, n + 1):
        x = a + (b - a) * i / n
        y = sv(f, x)
        if math.isnan(y) and not math.isnan(py):
            out.append((x, "f не определена"))
        elif not math.isnan(y) and not math.isnan(py):
            if (py < 0) != (y < 0) and min(abs(py), abs(y)) > 1e6:
                out.append(((px + x) / 2, "вертикальная асимптота"))
        px, py = x, y
    return out


def scan(f, a, b, n=900):
    xs = [a + (b - a) * i / n for i in range(n + 1)]
    ys = [sv(f, x) for x in xs]
    step = (b - a) / n
    out = []
    for i in range(n):
        x0, x1, y0, y1 = xs[i], xs[i + 1], ys[i], ys[i + 1]
        if math.isnan(y0) or math.isnan(y1):
            out.append(dict(a=x0, b=x1, fa=y0, fb=y1, kind="разрыв",
                            note="f не определена"))
            continue
        if y0 == 0.0:
            out.append(dict(a=x0, b=x0, fa=0.0, fb=y1, kind="точный",
                            note="корень в узле сетки"))
            continue
        if (y0 < 0) != (y1 < 0):
            mid = sv(f, (x0 + x1) * .5)
            pole = min(abs(y0), abs(y1)) > 1e6 and (
                math.isnan(mid) or abs(mid) > min(abs(y0), abs(y1)))
            out.append(dict(a=x0, b=x1, fa=y0, fb=y1,
                            kind="полюс?" if pole else "смена знака",
                            note="асимптота" if pole else "простой корень"))
    for i in range(1, n):
        y0, y1, y2 = ys[i - 1], ys[i], ys[i + 1]
        if any(math.isnan(v) for v in (y0, y1, y2)):
            continue
        a0, a1, a2 = abs(y0), abs(y1), abs(y2)
        if a1 <= a0 and a1 <= a2 and a1 < 1e-4 * max(1.0, a0, a2):
            r = xs[i]
            if is_pole(f, r):
                continue
            if not any(abs((it["a"] + it["b"]) * .5 - r) < step for it in out
                       if it["kind"] in ("смена знака", "точный")):
                out.append(dict(a=xs[i - 1], b=xs[i + 1], fa=y0, fb=y2,
                                kind="касание", note="кратный корень"))
    out.sort(key=lambda d: d["a"])
    return out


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


# ══════════════════ C6: единый результат ══════════════════
@dataclass
class Result:
    method: str = ""
    root: object = None
    iterations: int = 0
    converged: bool = False
    reason: str = ""
    residual: float = math.inf
    error: float = math.inf
    cond: float = math.inf
    order: object = None
    mult: int = 1
    ms: float = 0.0
    history: list = field(default_factory=list)

    @property
    def ok(self):
        return self.root is not None and self.converged

    def verdict(self):
        if self.root is None:
            return "❌ " + (self.reason or "корень не найден")
        if self.converged:
            return "✅ сошёлся"
        return "⚠ " + (self.reason or "не подтверждён")

    def as_dict(self):
        d = asdict(self)
        d.pop("history", None)
        d["ok"] = self.ok
        d["verdict"] = self.verdict()
        return d


def fmt(v, p=10):
    if v is None:
        return "—"
    try:
        v = float(v)
    except Exception:
        return str(v)
    if not math.isfinite(v):
        return "nan"
    if v == 0:
        return "0"
    if abs(v) >= 1e6 or abs(v) < 1e-4:
        return "%.3e" % v
    return ("%.*f" % (p, v)).rstrip("0").rstrip(".")


def make_f(app):
    fp, vs = app.parse_equation(app.eq_entry.get())
    mv = dict(getattr(app, "multi_vars", {}) or {})
    for v in vs:
        if v != "x":
            mv.setdefault(v, 1.0)

    def f(x):
        e = dict(mv)
        e["x"] = x
        return fp(e)
    return f


def normalize(raw, method, f, ms=0.0, sigma=1e-9):
    root, hist, info = None, [], {}
    if isinstance(raw, (tuple, list)):
        root = raw[0] if raw else None
        if len(raw) > 1 and isinstance(raw[1], (list, tuple)):
            hist = list(raw[1])
        if len(raw) > 2 and isinstance(raw[2], dict):
            info = raw[2]
    elif isinstance(raw, (int, float)):
        root = float(raw)
    r = Result(method=method, root=root, history=hist, ms=ms,
               iterations=int(info.get("iterations", len(hist)) or 0),
               reason=str(info.get("reason", "")),
               error=float(info.get("error", math.inf) or math.inf))
    if root is not None:
        try:
            r.root = float(root)
        except Exception:
            r.root = None
    if r.root is None:
        r.reason = r.reason or "корень не найден"
        return r
    r.residual = abs(sv(f, r.root))
    if is_pole(f, r.root):
        r.root, r.converged, r.reason = None, False, "полюс, а не корень"
        return r
    lim = max(sigma * 100, 1e-7)
    r.converged = bool(info.get("converged", False)) or (
        math.isfinite(r.residual) and r.residual <= lim)
    r.reason = r.reason or "невязка %.2e" % r.residual
    r.mult = multiplicity(f, r.root)
    d = abs(d1(f, r.root))
    r.cond = (1.0 / d) if (math.isfinite(d) and d > 0) else math.inf
    r.order = estimate_order(hist, r.root)
    return r


METHODS = [("bisection", "Бисекция"), ("chord_method", "Хорды"),
           ("newton_method", "Ньютон"), ("secant_method", "Секущие")]


def collect(app):
    ok, err = validate(app.a_entry.get().replace(",", "."),
                       app.b_entry.get().replace(",", "."),
                       app.sigma_entry.get().replace(",", "."))
    if ok is None:
        raise ValueError(err)
    a, b, s = ok
    f = make_f(app)
    out = []
    pairs = list(METHODS)
    try:
        import methods_extra as mx
        for at, ru in (("brent_method", "Брент"), ("simple_iteration", "МПИ")):
            if callable(getattr(mx, at, None)):
                pairs.append((at, ru))
    except Exception:
        pass
    for at, ru in pairs:
        fn = getattr(app, at, None)
        if not callable(fn):
            try:
                import methods_extra as mx
                fn = getattr(mx, at, None)
            except Exception:
                fn = None
        if not callable(fn):
            continue
        t0 = time.perf_counter()
        try:
            raw, e = fn(f, a, b, s), None
        except Exception as ex:
            raw, e = None, str(ex)[:80]
        r = normalize(raw, ru, f, (time.perf_counter() - t0) * 1000, s)
        if e:
            r.converged, r.reason = False, "исключение: " + e
        out.append(r)
    app.nm_results = out
    return out


# ══════════════════ оформление ══════════════════
def pal(app):
    dark = str(getattr(app, "theme", "light")).strip() in ("dark", "ocean", "forest")
    if dark:
        return dict(bg="#11131C", panel="#1B1E2B", head="#0D0F17", text="#E7EAF6",
                    muted="#9BA4BF", line="#2D3245", ok="#4ADE80", bad="#FF5C7A",
                    warn="#FBBF24", accent="#60A5FA", entry="#232739")
    return dict(bg="#F4F7FA", panel="#FFFFFF", head="#1E3A5F", text="#1F2937",
                muted="#6B7280", line="#D7DEE7", ok="#15803D", bad="#B91C1C",
                warn="#B45309", accent="#2563EB", entry="#FFFFFF")


def mix(a, b, t):
    def rgb(h):
        h = str(h).lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) if len(h) == 6 else (150,) * 3
    t = max(0., min(1., t))
    ra, ga, ba = rgb(a)
    rb, gb, bb = rgb(b)
    q = lambda v: max(0, min(255, int(round(v))))
    return "#%02x%02x%02x" % (q(ra + (rb - ra) * t), q(ga + (gb - ga) * t), q(ba + (bb - ba) * t))


def chip(par, text, cmd, P, tone="ghost"):
    bg = {"main": P["accent"], "ok": P["ok"], "warn": P["warn"], "bad": P["bad"]}.get(tone, P["panel"])
    fg = "#FFFFFF" if tone != "ghost" else P["text"]
    b = tk.Label(par, text=text, bg=bg, fg=fg, cursor="hand2",
                 font=("Segoe UI", 9, "bold"), padx=12, pady=7,
                 highlightthickness=1, highlightbackground=P["line"])
    b.bind("<Enter>", lambda e: b.configure(bg=mix(bg, P["text"], .15)))
    b.bind("<Leave>", lambda e: b.configure(bg=bg))
    b.bind("<Button-1>", lambda e: cmd())
    return b


LEGENDS = {
    "бисек": "k — шаг · a,b — границы · c — середина · f(c) · w — ширина отрезка",
    "хорд": "k — шаг · x — приближение · f(x) · закреплённый конец не меняется",
    "ньют": "k — шаг · x · f(x) · f′(x) · шаг = f/f′",
    "секущ": "k — шаг · xₙ₋₁, xₙ · xₙ₊₁ по секущей",
    "брент": "k — шаг · тип шага · x · f(x)",
    "мпи": "k — шаг · x · φ(x) · |xₙ₊₁−xₙ|",
    "сходим": "по Y — |xₙ − root| в лог-масштабе; круче вниз = быстрее",
    "интегр": "метод квадратур · n узлов · значение · погрешность",
    "бенч": "метод · время · итераций · невязка",
    "корн": "корни на [a,b] · невязка · кратность",
}


def legend(t):
    t = str(t).lower()
    for k, v in LEGENDS.items():
        if k in t:
            return v
    return "k — итерация · x — приближение · f(x) — значение"


def walk(w):
    try:
        kids = w.winfo_children()
    except Exception:
        return
    for k in kids:
        yield k
        yield from walk(k)


def decorate(app):
    """C4: баннер + легенда в каждую вкладку, кап длинных таблиц."""
    P = pal(app)
    info = getattr(app, "nm_info", {}) or {}
    roots = getattr(app, "all_roots", []) or []
    good = sum(1 for v in info.values() if isinstance(v, dict) and v.get("ok"))
    if info:
        txt = "Сошлись %d из %d методов · корней на графике: %d" % (good, len(info), len(roots))
        tone = P["ok"] if good == len(info) else (P["warn"] if good else P["bad"])
    elif roots:
        txt, tone = "Найдено корней: %d" % len(roots), P["ok"]
    else:
        txt, tone = "Корень не подтверждён — причина в вкладках", P["bad"]
    for win in app.root.winfo_children():
        if not isinstance(win, tk.Toplevel) or getattr(win, "_pc_skip", False):
            continue
        try:
            if not win.winfo_exists():
                continue
        except Exception:
            continue
        for nb in [w for w in walk(win) if isinstance(w, ttk.Notebook)]:
            for tid in nb.tabs():
                try:
                    fr = nb.nametowidget(tid)
                except Exception:
                    continue
                if getattr(fr, "_pc_done", False):
                    continue
                fr._pc_done = True
                box = tk.Frame(fr, bg=P["panel"])
                first = [w for w in fr.winfo_children() if w is not box]
                try:
                    box.pack(fill="x", before=first[0]) if first else box.pack(fill="x")
                except Exception:
                    box.pack(fill="x")
                tk.Frame(box, bg=tone, height=3).pack(fill="x")
                tk.Label(box, text=txt, bg=P["panel"], fg=tone, anchor="w",
                         font=("Segoe UI", 9, "bold")).pack(fill="x", padx=10, pady=(5, 0))
                tk.Label(box, text=legend(nb.tab(tid, "text")), bg=P["panel"],
                         fg=P["muted"], anchor="w", justify="left", wraplength=900,
                         font=("Segoe UI", 8)).pack(fill="x", padx=10, pady=(1, 5))
                tk.Frame(box, bg=P["line"], height=1).pack(fill="x")
        for w in walk(win):
            if not isinstance(w, tk.Text):
                continue
            try:
                n = int(w.index("end-1c").split(".")[0])
                if n <= CAP:
                    continue
                st = str(w.cget("state"))
                w.configure(state=tk.NORMAL)
                head = w.get("1.0", "%d.0" % (HEAD + 1))
                tail = w.get("%d.0" % (n - TAIL), "end-1c")
                w.delete("1.0", "end")
                w.insert("1.0", head)
                w.insert("end", "\n\n… скрыто %d строк из %d …\n\n" % (n - HEAD - TAIL, n))
                w.insert("end", tail)
                w.configure(state=st if st == "disabled" else tk.NORMAL)
            except Exception:
                pass


# ══════════════════ окно фазы C ══════════════════
class PhaseC(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self._pc_skip = True
        self.items = []
        self.results = []
        self.uniq = []
        self._busy = False
        self.title("🎯 Фаза C — корни, точность, устойчивость")
        self.geometry("1240x800")
        self.minsize(980, 600)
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
        st.configure("PC.Treeview", background=P["panel"], fieldbackground=P["panel"],
                     foreground=P["text"], rowheight=25, borderwidth=0, font=("Consolas", 9))
        st.configure("PC.Treeview.Heading", background=P["head"], foreground="#FFFFFF",
                     font=("Segoe UI", 9, "bold"), relief="flat", padding=6)
        st.map("PC.Treeview", background=[("selected", P["accent"])],
               foreground=[("selected", "#FFFFFF")])
        st.configure("PC.TNotebook", background=P["bg"], borderwidth=0)
        st.configure("PC.TNotebook.Tab", background=P["panel"], foreground=P["muted"],
                     padding=[16, 8], font=("Segoe UI", 9, "bold"))
        st.map("PC.TNotebook.Tab", background=[("selected", P["accent"])],
               foreground=[("selected", "#FFFFFF")])
        st.configure("PC.Horizontal.TProgressbar", troughcolor=P["panel"],
                     background=P["accent"], bordercolor=P["line"],
                     lightcolor=P["accent"], darkcolor=P["accent"], thickness=9)
        st.configure("PC.TCombobox", fieldbackground=P["entry"], background=P["panel"],
                     foreground=P["text"], arrowcolor=P["accent"], bordercolor=P["line"])

        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="🎯  КОРНИ · ТОЧНОСТЬ · УСТОЙЧИВОСТЬ", bg=P["head"],
                 fg="#FFFFFF", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9), justify="left",
                 text="Сканер находит все подотрезки со сменой знака, касания (кратные) и разрывы. "
                      "«Решить все» полирует каждый корень и определяет кратность.\n"
                      "Вкладка «Устойчивость» показывает обусловленность 1/|f′|, порядок сходимости и проверку |φ′|<1."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        row = tk.Frame(self, bg=P["panel"]); row.pack(fill="x")
        self.sum = tk.Label(row, text="готов", bg=P["panel"], fg=P["text"],
                            font=("Consolas", 10, "bold"))
        self.sum.pack(side="left", padx=16, pady=8)
        chip(row, "✕", self._close, P).pack(side="right", padx=10, pady=6)
        chip(row, "📤 Экспорт", self.export, P).pack(side="right", padx=4, pady=6)

        self.nb = ttk.Notebook(self, style="PC.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=10, pady=8)
        t1 = tk.Frame(self.nb, bg=P["bg"]); self.nb.add(t1, text="🎯 Интервалы и корни")
        t2 = tk.Frame(self.nb, bg=P["bg"]); self.nb.add(t2, text="📐 Устойчивость")
        t3 = tk.Frame(self.nb, bg=P["bg"]); self.nb.add(t3, text="📄 Отчёт")
        self._tab1(t1)
        self._tab2(t2)
        self._tab3(t3)

        f = tk.Frame(self, bg=P["panel"], height=34); f.pack(fill="x", side="bottom")
        f.pack_propagate(False)
        self.status = tk.Label(f, text="Готов", bg=P["panel"], fg=P["muted"],
                               font=("Segoe UI", 9), anchor="w")
        self.status.pack(side="left", padx=16, fill="x", expand=True)
        self.pb = ttk.Progressbar(f, style="PC.Horizontal.TProgressbar", maximum=100, length=240)
        self.pb.pack(side="right", padx=14, pady=9)
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _tv(self, parent, cols, heads, widths):
        P = self.P
        wrap = tk.Frame(parent, bg=P["line"]); wrap.pack(fill="both", expand=True)
        inner = tk.Frame(wrap, bg=P["panel"]); inner.pack(fill="both", expand=True, padx=1, pady=1)
        tv = ttk.Treeview(inner, columns=cols, show="headings", style="PC.Treeview")
        for c, h, w in zip(cols, heads, widths):
            tv.heading(c, text=h)
            tv.column(c, width=w, anchor="w" if c in ("kind", "note", "m", "verdict") else "e")
        vs = ttk.Scrollbar(inner, orient="vertical", command=tv.yview)
        hs = ttk.Scrollbar(inner, orient="horizontal", command=tv.xview)
        tv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y"); hs.pack(side="bottom", fill="x")
        tv.pack(fill="both", expand=True)
        tv.tag_configure("ok", foreground=P["ok"])
        tv.tag_configure("bad", foreground=P["bad"])
        tv.tag_configure("warn", foreground=P["warn"])
        tv.tag_configure("odd", background=mix(P["panel"], P["bg"], .55))
        return tv

    def _tab1(self, p):
        P = self.P
        c = tk.Frame(p, bg=P["bg"]); c.pack(fill="x", pady=6)
        tk.Label(c, text="от", bg=P["bg"], fg=P["muted"], font=("Segoe UI", 9)).pack(side="left")
        self.ea = tk.Entry(c, width=10, font=("Consolas", 10), bg=P["entry"], fg=P["text"],
                           insertbackground=P["accent"], relief="flat",
                           highlightthickness=1, highlightbackground=P["line"])
        self.ea.pack(side="left", padx=6, ipady=3)
        tk.Label(c, text="до", bg=P["bg"], fg=P["muted"], font=("Segoe UI", 9)).pack(side="left")
        self.eb = tk.Entry(c, width=10, font=("Consolas", 10), bg=P["entry"], fg=P["text"],
                           insertbackground=P["accent"], relief="flat",
                           highlightthickness=1, highlightbackground=P["line"])
        self.eb.pack(side="left", padx=6, ipady=3)
        tk.Label(c, text="точек", bg=P["bg"], fg=P["muted"],
                 font=("Segoe UI", 9)).pack(side="left", padx=(12, 4))
        self.nv = tk.StringVar(value="900")
        ttk.Combobox(c, textvariable=self.nv, width=7, state="readonly", style="PC.TCombobox",
                     values=["300", "900", "2000", "5000", "12000"]).pack(side="left")
        chip(c, "⟲ a/b", self.take_ab, P).pack(side="left", padx=10)
        chip(c, "↔ ×3", self.widen, P).pack(side="left", padx=4)
        chip(c, "📊 На график", self.push, P, "ok").pack(side="right", padx=4)
        chip(c, "▶ Решить все", self.solve_all, P, "main").pack(side="right", padx=4)
        chip(c, "🔎 Найти", self.do_scan, P, "main").pack(side="right", padx=4)
        chip(c, "📥 В a/b", self.apply_sel, P).pack(side="right", padx=4)
        self.tv1 = self._tv(p, ("n", "a", "b", "fa", "fb", "kind", "root", "res", "mult", "err", "note"),
                            ("№", "a", "b", "f(a)", "f(b)", "Тип", "Корень", "|f|",
                             "Кратн.", "Погрешн.", "Примечание"),
                            (40, 100, 100, 100, 100, 100, 140, 95, 55, 95, 190))
        self.tv1.bind("<Double-1>", lambda e: self.apply_sel())
        try:
            self.ea.insert(0, self.app.a_entry.get())
            self.eb.insert(0, self.app.b_entry.get())
        except Exception:
            self.ea.insert(0, "-10"); self.eb.insert(0, "10")

    def _tab2(self, p):
        P = self.P
        c = tk.Frame(p, bg=P["bg"]); c.pack(fill="x", pady=6)
        chip(c, "🔄 Пересчитать", self.run_cond, P, "main").pack(side="left", padx=4)
        self.csum = tk.Label(c, text="", bg=P["bg"], fg=P["muted"], font=("Consolas", 9))
        self.csum.pack(side="left", padx=12)
        self.tv2 = self._tv(p, ("m", "it", "root", "res", "ord", "cond", "mult", "ms", "verdict"),
                            ("Метод", "Итер.", "Корень", "|f|", "Порядок p",
                             "Обусловл.", "Кратн.", "мс", "Вердикт"),
                            (110, 60, 150, 105, 90, 105, 55, 70, 300))
        b = tk.Frame(p, bg=P["panel"]); b.pack(fill="both", padx=0, pady=(8, 0))
        tk.Label(b, text="АНАЛИЗ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=8, pady=(6, 0))
        self.txt = tk.Text(b, height=10, bg=P["entry"], fg=P["text"], font=("Consolas", 9),
                           wrap="word", relief="flat", padx=10, pady=8)
        self.txt.pack(fill="both", expand=True, padx=8, pady=8)

    def _tab3(self, p):
        P = self.P
        c = tk.Frame(p, bg=P["bg"]); c.pack(fill="x", pady=6)
        chip(c, "📋 Копировать", self.copy_rep, P, "main").pack(side="left", padx=4)
        chip(c, "📤 Сохранить…", self.export, P).pack(side="left", padx=4)
        wrap = tk.Frame(p, bg=P["line"]); wrap.pack(fill="both", expand=True)
        self.rep = tk.Text(wrap, bg=P["panel"], fg=P["text"], font=("Consolas", 9),
                           wrap="none", padx=12, pady=10, relief="flat")
        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.rep.yview)
        self.rep.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); self.rep.pack(fill="both", expand=True, padx=1, pady=1)

    # ---------- C1 ----------
    def take_ab(self):
        try:
            self.ea.delete(0, "end"); self.ea.insert(0, self.app.a_entry.get())
            self.eb.delete(0, "end"); self.eb.insert(0, self.app.b_entry.get())
        except Exception:
            pass

    def widen(self):
        try:
            a = float(self.ea.get().replace(",", ".")); b = float(self.eb.get().replace(",", "."))
            c, w = (a + b) / 2, (b - a) * 1.5
            self.ea.delete(0, "end"); self.ea.insert(0, fmt(c - w, 4))
            self.eb.delete(0, "end"); self.eb.insert(0, fmt(c + w, 4))
        except Exception:
            pass

    def do_scan(self):
        ok, err = validate(self.ea.get().replace(",", "."), self.eb.get().replace(",", "."), "1e-9")
        if ok is None:
            messagebox.showwarning("Проверка входа", err, parent=self); return
        a, b, _ = ok
        try:
            f = make_f(self.app)
            n = int(self.nv.get())
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex), parent=self); return
        self.pb["value"] = 30
        self.items = scan(f, a, b, n)
        for it in self.items:
            it.update(root=None, res=None, mult=None, err=None)
        self.fill1()
        self.pb["value"] = 100
        good = sum(1 for i in self.items if i["kind"] in ("смена знака", "точный", "касание"))
        self.sum.config(text="участков %d · пригодных %d" % (len(self.items), good))
        self.report()

    def fill1(self):
        self.tv1.delete(*self.tv1.get_children())
        for k, i in enumerate(self.items):
            tag = "ok" if i.get("root") is not None else (
                "bad" if i["kind"] in ("разрыв", "полюс?") else "warn")
            self.tv1.insert("", "end", iid=str(k), values=(
                k + 1, fmt(i["a"], 6), fmt(i["b"], 6), fmt(i["fa"], 4), fmt(i["fb"], 4),
                i["kind"], fmt(i.get("root")), fmt(i.get("res"), 3),
                i.get("mult") or "—", fmt(i.get("err"), 3), i.get("note", "")),
                tags=(tag, "odd" if k % 2 else ""))

    def solve_all(self):
        if self._busy:
            return
        if not self.items:
            self.do_scan()
            if not self.items:
                return
        try:
            f = make_f(self.app)
            s = max(float(self.app.sigma_entry.get().replace(",", ".")), 1e-14)
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex), parent=self); return
        self._busy = True
        self.pb["value"] = 0
        tg = [i for i in self.items if i["kind"] in ("смена знака", "точный", "касание")]
        total = max(1, len(tg)); done = [0]

        def work():
            for it in tg:
                a, b = it["a"], it["b"]
                if it["kind"] == "точный":
                    r = a
                elif it["kind"] == "касание":
                    r = newton_multiple(f, (a + b) * .5,
                                        max(2, multiplicity(f, (a + b) * .5)), s)
                else:
                    r = bisect(f, a, b, s)
                if r is None:
                    it.update(root=None, note="не сошёлся")
                elif is_pole(f, r):
                    it.update(root=None, kind="полюс?", note="разрыв, а не корень")
                else:
                    m = multiplicity(f, r)
                    if m >= 2:
                        r = newton_multiple(f, r, m, s)
                    r = polish(f, r)
                    er = None
                    if a < b:
                        r2 = bisect(f, a, b, max(s / 100, 1e-15))
                        er = abs(r2 - r) if r2 is not None else None
                    it.update(root=r, res=abs(sv(f, r)), mult=m, err=er,
                              kind="касание" if m >= 2 else it["kind"],
                              note=("кратность %d · модиф. Ньютон" % m) if m >= 2
                                   else "отполирован")
                done[0] += 1
                try:
                    self.app.root.after(0, lambda v=done[0] * 100. / total: self.pb.configure(value=v))
                    self.app.root.after(0, self.fill1)
                except Exception:
                    pass
            try:
                self.app.root.after(0, self._done)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def _done(self):
        self._busy = False
        self.pb["value"] = 100
        self.uniq = []
        for r in sorted(i["root"] for i in self.items if i.get("root") is not None):
            if not self.uniq or abs(r - self.uniq[-1]) > 1e-7 * max(1., abs(r)):
                self.uniq.append(r)
        mm = sum(1 for i in self.items if (i.get("mult") or 1) >= 2)
        self.sum.config(text="корней %d · кратных %d · участков %d"
                              % (len(self.uniq), mm, len(self.items)))
        self.status.config(text="Готово. «📊 На график» вынесет все корни.")
        self.report()

    def apply_sel(self):
        s = self.tv1.selection()
        if not s:
            return
        it = self.items[int(s[0])]
        try:
            self.app.a_entry.delete(0, "end"); self.app.a_entry.insert(0, fmt(it["a"], 8))
            self.app.b_entry.delete(0, "end"); self.app.b_entry.insert(0, fmt(it["b"], 8))
            if hasattr(self.app, "mark_dirty"):
                self.app.mark_dirty()
            self.status.config(text="Интервал передан в главное окно")
        except Exception:
            pass

    def push(self):
        if not self.uniq:
            self._done()
        if not self.uniq:
            messagebox.showinfo("Нет корней", "Сначала «Решить все»", parent=self); return
        try:
            self.app.all_roots = list(self.uniq)
            if hasattr(self.app, "_nm_fit"):
                self.app._nm_fit()
            if hasattr(self.app, "draw_graph"):
                self.app.draw_graph()
            self.status.config(text="%d корней на графике" % len(self.uniq))
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex), parent=self)

    # ---------- C5 ----------
    def run_cond(self):
        try:
            self.results = collect(self.app)
        except Exception as ex:
            messagebox.showwarning("Проверка входа", str(ex), parent=self); return
        self.tv2.delete(*self.tv2.get_children())
        good = 0
        for r in self.results:
            good += r.ok
            self.tv2.insert("", "end", values=(
                r.method, r.iterations, fmt(r.root), fmt(r.residual, 3),
                ("%.2f" % r.order) if r.order else "—", fmt(r.cond, 3),
                r.mult, "%.1f" % r.ms, r.verdict()),
                tags=("ok" if r.ok else ("warn" if r.root is not None else "bad"),))
        self.csum.config(text="сошлись %d из %d" % (good, len(self.results)))
        self.txt.delete("1.0", "end")
        L = []
        try:
            f = make_f(self.app)
            a = float(self.app.a_entry.get().replace(",", "."))
            b = float(self.app.b_entry.get().replace(",", "."))
        except Exception:
            return
        best = next((r for r in self.results if r.ok), None)
        if best is None:
            L.append("❌ Ни один метод не подтвердил корень.")
            L += ["   %s — %s" % (r.method, r.reason) for r in self.results]
        else:
            r = best.root
            L += ["Корень-эталон: %s  (%s)" % (fmt(r), best.method), "",
                  "ОБУСЛОВЛЕННОСТЬ",
                  "  |f′(root)| = %s" % fmt(abs(d1(f, r)), 6),
                  "  1/|f′|     = %s" % fmt(best.cond, 4)]
            if best.mult >= 2:
                L += ["  ⚠ кратность %d → f′≈0, плохо обусловлена;" % best.mult,
                      "    ошибка ε даёт ошибку корня ≈ ε^(1/%d)" % best.mult]
            elif best.cond < 1e3:
                L.append("  ✅ хорошо обусловлена")
            elif best.cond < 1e6:
                L.append("  ⚠ умеренная обусловленность")
            else:
                L.append("  ❌ плохая обусловленность")
            L += ["", "ПОРЯДОК СХОДИМОСТИ"]
            for x in self.results:
                if x.order:
                    th = {"Бисекция": 1., "Ньютон": 2., "Секущие": 1.618,
                          "Хорды": 1., "Брент": 1.8, "МПИ": 1.}.get(x.method)
                    L.append("  %-10s p ≈ %.2f%s" % (x.method, x.order,
                                                     "  (теория ≈ %.2f)" % th if th else ""))
            L += ["", "РАЗРЫВЫ НА [a,b]"]
            br = find_breaks(f, a, b)
            L += ["  ⚠ x ≈ %s — %s" % (fmt(x, 6), w) for x, w in br[:8]] or ["  ✅ разрывов нет"]
            L += ["", "МПИ: φ(x)=x−λf(x), λ=1/f′(a)"]
            da = d1(f, a)
            if math.isfinite(da) and abs(da) > 1e-12:
                lam = 1. / da
                mx = 0.
                for i in range(201):
                    dd = d1(f, a + (b - a) * i / 200)
                    if math.isfinite(dd):
                        mx = max(mx, abs(1 - lam * dd))
                L += ["  λ = %s" % fmt(lam, 6), "  max|φ′| = %s" % fmt(mx, 6),
                      "  ✅ |φ′|<1 — сходится" if mx < 1 else
                      "  ❌ |φ′|≥1 — может расходиться; уменьшите λ или сузьте интервал"]
            else:
                L.append("  f′(a)≈0 — МПИ неустойчив")
        self.txt.insert("1.0", "\n".join(L))
        self.report()

    # ---------- отчёт ----------
    def report(self):
        L = ["ФАЗА C · f(x) = %s" % self.app.eq_entry.get(), "=" * 100, "",
             "ИНТЕРВАЛЫ И КОРНИ (%d)" % len(self.items)]
        for k, i in enumerate(self.items):
            L.append("%3d [%s; %s] %-12s root=%s m=%s %s"
                     % (k + 1, fmt(i["a"], 6), fmt(i["b"], 6), i["kind"],
                        fmt(i.get("root")), i.get("mult") or 1, i.get("note", "")))
        if self.uniq:
            L += ["", "УНИКАЛЬНЫЕ КОРНИ: " + ", ".join(fmt(r) for r in self.uniq)]
        if self.results:
            L += ["", "=" * 100, "УСТОЙЧИВОСТЬ"]
            for r in self.results:
                L.append("%-10s it=%-5d root=%-16s |f|=%-11s p=%-6s cond=%-11s m=%d  %s"
                         % (r.method, r.iterations, fmt(r.root), fmt(r.residual, 3),
                            ("%.2f" % r.order) if r.order else "—", fmt(r.cond, 3),
                            r.mult, r.verdict()))
            L += ["", self.txt.get("1.0", "end-1c")]
        self.rep.delete("1.0", "end")
        self.rep.insert("1.0", "\n".join(L))

    def copy_rep(self):
        self.clipboard_clear()
        self.clipboard_append(self.rep.get("1.0", "end-1c"))
        self.status.config(text="Отчёт скопирован")

    def export(self):
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".json",
                                          filetypes=[("JSON", "*.json"), ("CSV", "*.csv"),
                                                     ("Текст", "*.txt")])
        if not fp:
            return
        try:
            if fp.lower().endswith(".json"):
                with open(fp, "w", encoding="utf-8") as fh:
                    json.dump({"equation": self.app.eq_entry.get(), "intervals": self.items,
                               "unique": self.uniq,
                               "results": [r.as_dict() for r in self.results]},
                              fh, ensure_ascii=False, indent=1, default=str)
            elif fp.lower().endswith(".csv"):
                import csv
                with open(fp, "w", newline="", encoding="utf-8-sig") as fh:
                    w = csv.writer(fh)
                    w.writerow(["№", "a", "b", "f(a)", "f(b)", "Тип", "Корень",
                                "|f|", "Кратность", "Погрешность", "Примечание"])
                    for k, i in enumerate(self.items):
                        w.writerow([k + 1, i["a"], i["b"], i["fa"], i["fb"], i["kind"],
                                    i.get("root"), i.get("res"), i.get("mult"),
                                    i.get("err"), i.get("note", "")])
                    if self.results:
                        w.writerow([])
                        w.writerow(["Метод", "Итераций", "Корень", "|f|", "Порядок",
                                    "Обусловленность", "Кратность", "мс", "Вердикт"])
                        for r in self.results:
                            w.writerow([r.method, r.iterations, r.root, r.residual,
                                        r.order, r.cond, r.mult, "%.2f" % r.ms, r.verdict()])
            else:
                with open(fp, "w", encoding="utf-8") as fh:
                    fh.write(self.rep.get("1.0", "end-1c"))
            messagebox.showinfo("Сохранено", fp, parent=self)
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex), parent=self)

    def _close(self):
        try:
            self.app._pc_win = None
        except Exception:
            pass
        self.destroy()


# ══════════════════ фикс графика ══════════════════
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


def _series_fb(self, f, G, n):
    segs, cur, prev = [], [], None
    ry = G["y1"] - G["y0"]
    for i in range(n + 1):
        x = G["x0"] + (G["x1"] - G["x0"]) * i / n
        y = sv(f, x)
        if math.isnan(y) or (prev is not None and abs(y - prev) > ry * 12):
            if len(cur) > 1:
                segs.append(cur)
            cur = []
            prev = None if math.isnan(y) else y
            continue
        prev = y
        yc = max(G["y0"] - ry, min(G["y1"] + ry, y))
        cur.append((G["px"](x), G["py"](yc), x, y))
    if len(cur) > 1:
        segs.append(cur)
    return segs


# ══════════════════ установка ══════════════════
def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)

    # фикс AttributeError: no attribute '_geom' / '_series'
    if not hasattr(cls, "_geom"):
        cls._geom = getattr(cls, "_nm_geom", None) or _geom_fb
    if not hasattr(cls, "_series"):
        cls._series = getattr(cls, "_nm_series", None) or _series_fb

    for nm, fn in (("nm_polish", polish), ("nm_is_pole", is_pole),
                   ("nm_multiplicity", multiplicity), ("nm_newton_multiple", newton_multiple),
                   ("nm_find_breaks", find_breaks), ("nm_validate", validate),
                   ("nm_scan", scan), ("nm_bisect", bisect), ("nm_order", estimate_order)):
        if not hasattr(cls, nm):
            setattr(cls, nm, staticmethod(fn))

    if ENABLE["C6"]:
        cls.nm_Result = Result
        cls.nm_normalize = staticmethod(normalize)
        cls.nm_collect = collect

    if ENABLE["C2"]:
        _ps = cls.solve

        def solve(self):
            try:
                ok, err = validate(self.a_entry.get().replace(",", "."),
                                   self.b_entry.get().replace(",", "."),
                                   self.sigma_entry.get().replace(",", "."))
                if ok is None:
                    messagebox.showwarning("Проверка входа", err)
                    try:
                        self.is_calculating = False
                        self.btn_solve.config(state=tk.NORMAL, text="▶ ВЫЧИСЛИТЬ")
                    except Exception:
                        pass
                    return
            except Exception:
                pass
            return _ps(self)
        cls.solve = solve

    if ENABLE["C4"]:
        _pf = cls.finish_solve

        def finish_solve(self, *a, **kw):
            r = _pf(self, *a, **kw)
            try:
                self.root.after(220, lambda: decorate(self))
            except Exception:
                pass
            return r
        cls.finish_solve = finish_solve

    def open_phase_c(self):
        w = getattr(self, "_pc_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift()
                    return
            except Exception:
                pass
        try:
            self._pc_win = PhaseC(self, icon)
        except Exception as ex:
            messagebox.showerror("Фаза C", str(ex))
    cls.open_phase_c = open_phase_c
    cls.open_roots = open_phase_c
    cls.auto_interval = open_phase_c
    cls.open_cond = open_phase_c

    _oi = cls.__init__

    def __init__(self, root):
        self._pc_win = None
        self.nm_results = []
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6)
            inner.pack(fill=tk.X)
            tk.Button(inner, text="🎯 Корни и точность", command=self.open_phase_c,
                      bg="#FEF3C7", fg="#92400E", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="все корни · кратность · полировка · разрывы · обусловленность · порядок",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-i>", lambda e: self.open_phase_c())
            self.root.bind("<Control-d>", lambda e: self.open_phase_c())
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
        if hasattr(self, "draw_graph"):
            try:
                self.root.after(300, self.draw_graph)
            except Exception:
                pass
    cls.__init__ = __init__
    return cls