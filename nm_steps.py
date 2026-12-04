# nm_steps.py — фаза S: пошаговый разбор для ВСЕХ методов (единый каркас)
import cmath
import math
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# Шаг = (заголовок, подстановка/формула, таблица/матрица, примечание)
# единый формат для всех методов


# ══════════════════ служебное ══════════════════
def nf(v, p=6):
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


def fmt_mat(M, p=4):
    if not M:
        return ""
    w = max(len(nf(v, p)) for r in M for v in r) + 1
    return "\n".join("".join(nf(v, p).rjust(w) for v in r) for r in M)
def _norm_step(item):
    """Приводит шаг к единому виду (заголовок, подстановка, таблица, примечание)."""
    item = tuple(item)
    if len(item) == 3:
        return item[0], "", item[1], item[2]
    if len(item) >= 4:
        return item[0], item[1], item[2], item[3]
    return (list(item) + [""] * 4)[:4]

def _gauss(A, b):
    n = len(A)
    Aug = [A[i][:] + [b[i]] for i in range(n)]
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


# ══════════════════ S6: Якоби / Зейдель ══════════════════
def jacobi_seidel(A, b, seidel=False, tol=1e-8, maxit=200):
    n = len(A)
    steps = [("Исходная система", fmt_mat([A[i] + [b[i]] for i in range(n)]),
              "метод: " + ("Зейдель" if seidel else "Якоби"))]
    D = [A[i][i] for i in range(n)]
    if any(abs(d) < 1e-13 for d in D):
        return None, steps + [("Нулевой диагональный элемент", "", "метод неприменим")]
    B = [[(-A[i][j] / D[i] if i != j else 0.0) for j in range(n)] for i in range(n)]
    mu = max(sum(abs(v) for v in row) for row in B)
    steps.append(("Матрица итераций B = −D⁻¹(L+U)", fmt_mat(B),
                  "‖B‖∞ = %s → %s" % (nf(mu, 4), "сходится" if mu < 1 else "МОЖЕТ расходиться")))
    x = [b[i] / D[i] for i in range(n)]
    steps.append(("Начальное приближение x⁰ = D⁻¹b", ", ".join(nf(v, 6) for v in x), ""))
    if not seidel:
        i0 = 0
        row = "x1¹ = (b1 − Σ a1j·xj⁰)/a11 = (%s − %s)/%s = %s" % (
            nf(b[0]), nf(sum(A[0][j] * x[j] for j in range(1, n))), nf(A[0][0]),
            nf((b[0] - sum(A[0][j] * x[j] for j in range(1, n))) / A[0][0]))
        steps.append(("Формула компоненты (первая итерация)", row,
                      "для Якоби все x справа — с предыдущей итерации"))
    it = 0
    for it in range(1, maxit + 1):
        nx = x[:]
        for i in range(n):
            s = b[i] - sum(A[i][j] * (nx[j] if seidel else x[j])
                           for j in range(n) if j != i)
            nx[i] = s / D[i]
        d = max(abs(nx[i] - x[i]) for i in range(n))
        steps.append(("Итерация %d" % it, ", ".join(nf(v, 6) for v in nx),
                      "max|x¹−x⁰| = %s %s tol" % (nf(d, 3), "≤" if d <= tol else ">")))
        x = nx
        if d <= tol:
            break
    r = [sum(A[i][j] * x[j] for j in range(n)) - b[i] for i in range(n)]
    steps.append(("Невязка A·x − b", ", ".join(nf(v, 3) for v in r),
                  "итераций: %d" % it))
    return dict(x=x, iters=it, resid=r), steps


# ══════════════════ S7: прогонка ══════════════════
def progonka(A, b):
    n = len(A)
    tri = all(abs(A[i][j]) < 1e-14 for i in range(n) for j in range(n) if abs(i - j) > 1)
    steps = [("Матрица системы", fmt_mat([A[i] + [b[i]] for i in range(n)]),
              "трёхдиагональная: %s" % ("да" if tri else "НЕТ — прогонка неприменима строго"))]
    if not tri:
        return None, steps
    lo = [A[i][i - 1] if i > 0 else 0.0 for i in range(n)]
    di = [A[i][i] for i in range(n)]
    up = [A[i][i + 1] if i < n - 1 else 0.0 for i in range(n)]
    al = [0.0] * n
    be = [0.0] * n
    al[1] = -up[0] / di[0]
    be[1] = b[0] / di[0]
    steps.append(("Прямой ход: α₁ = −c₁/b₁ = %s,  β₁ = d₁/b₁ = %s" % (nf(al[1]), nf(be[1])),
                  "", "прогоночные коэффициенты"))
    for i in range(1, n - 1):
        den = di[i] + lo[i] * al[i]
        al[i + 1] = -up[i] / den
        be[i + 1] = (b[i] - lo[i] * be[i]) / den
        steps.append(("α%d = −c%d/(b%d + a%d·α%d) = %s\nβ%d = (d%d − a%d·β%d)/(…) = %s"
                      % (i + 1, i + 1, i + 1, i + 1, i + 1, nf(al[i + 1]),
                         i + 1, i + 1, i + 1, i + 1, nf(be[i + 1])),
                      "", "устойчивость: |b| ≥ |a|+|c| проверьте"))
    x = [0.0] * n
    x[n - 1] = (b[n - 1] - lo[n - 1] * be[n - 1]) / (di[n - 1] + lo[n - 1] * al[n - 1])
    steps.append(("Обратный ход: x%d = %s" % (n, nf(x[n - 1], 8)), "", ""))
    for i in range(n - 2, -1, -1):
        x[i] = al[i + 1] * x[i + 1] + be[i + 1]
        steps.append(("x%d = α%d·x%d + β%d = %s" % (i + 1, i + 1, i + 2, i + 1, nf(x[i], 8)),
                      "", ""))
    r = [sum(A[i][j] * x[j] for j in range(n)) - b[i] for i in range(n)]
    steps.append(("Невязка", ", ".join(nf(v, 3) for v in r), ""))
    return dict(x=x, resid=r), steps


# ══════════════════ S8: Лагранж ══════════════════
def lagrange(pts, xq):
    n = len(pts)
    steps = [("Узлы интерполяции", "\n".join("(%.4f, %.4f)" % p for p in pts),
              "степен полинома = %d" % (n - 1))]
    total = 0.0
    for i, (xi, yi) in enumerate(pts):
        num = 1.0
        den = 1.0
        parts = []
        for j, (xj, _) in enumerate(pts):
            if j == i:
                continue
            num *= (xq - xj)
            den *= (xi - xj)
            parts.append("(%.3f−%.3f)/(%.3f−%.3f)" % (xq, xj, xi, xj))
        Li = num / den
        total += yi * Li
        steps.append(("L%d(%s) = Π (x−xj)/(xi−xj) = %s" % (i + 1, nf(xq, 4), nf(Li, 6)),
                      " · ".join(parts),
                      "вклад y%d·L%d = %.4f·%.4f = %s" % (i + 1, i + 1, yi, Li, nf(yi * Li, 6))))
    steps.append(("P(x) = Σ yi·Li(x) = %s" % nf(total, 8), "", "значение в точке x = %s" % nf(xq, 4)))
    return dict(value=total), steps


# ══════════════════ S9: кубический сплайн ══════════════════
def spline(pts):
    n = len(pts) - 1
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    h = [xs[i + 1] - xs[i] for i in range(n)]
    steps = [("Узлы и шаги hᵢ", "\n".join("h%d = %.4f" % (i + 1, h[i]) for i in range(n)),
              "натуральный сплайн: S″ = 0 на концах")]
    m = n - 1
    if m < 1:
        return None, steps + [("Нужно ≥ 3 узлов", "", "")]
    A = [[0.0] * m for _ in range(m)]
    d = [0.0] * m
    for i in range(m):
        l = h[i]
        r = h[i + 1]
        A[i][i] = 2 * (l + r)
        if i > 0:
            A[i][i - 1] = l
        if i < m - 1:
            A[i][i + 1] = r
        d[i] = 6 * ((ys[i + 2] - ys[i + 1]) / r - (ys[i + 1] - ys[i]) / l)
    steps.append(("Система для моментов M (трёхдиагональная)", fmt_mat([A[i] + [d[i]] for i in range(m)]),
                  "решается прогонкой"))
    M = _gauss(A, d)
    if M is None:
        return None, steps + [("Система вырождена", "", "")]
    M = [0.0] + M + [0.0]
    steps.append(("Моменты Mᵢ", ", ".join(nf(v, 6) for v in M), "M₀ = Mₙ = 0"))
    rows = []
    coef = []
    for i in range(n):
        a = ys[i]
        c = M[i] / 2
        dd = (M[i + 1] - M[i]) / (6 * h[i])
        bb = (ys[i + 1] - ys[i]) / h[i] - h[i] * (2 * M[i] + M[i + 1]) / 6
        coef.append((a, bb, c, dd))
        rows.append([a, bb, c, dd])
    steps.append(("Коэффициенты Sᵢ = a + b(x−xᵢ) + c(x−xᵢ)² + d(x−xᵢ)³",
                  fmt_mat(rows, 6), "столбцы: a, b, c, d"))
    return dict(coef=coef, xs=xs), steps


# ══════════════════ S10: МНК ══════════════════
def mnk(pts, deg=2):
    n = len(pts)
    S = [sum(p[0] ** k for p in pts) for k in range(2 * deg + 1)]
    T = [sum(p[1] * p[0] ** k for p in pts) for k in range(deg + 1)]
    steps = [("Суммы степеней Sₖ = Σxᵏ", ", ".join("S%d=%s" % (k, nf(v, 4)) for k, v in enumerate(S)),
              "и Tₖ = Σy·xᵏ: " + ", ".join("T%d=%s" % (k, nf(v, 4)) for k, v in enumerate(T)))]
    A = [[S[i + j] for j in range(deg + 1)] for i in range(deg + 1)]
    steps.append(("Нормальная система AᵀA·c = Aᵀy", fmt_mat([A[i] + [T[i]] for i in range(deg + 1)]),
                  "симметричная, положительно определённая"))
    c = _gauss(A, T)
    if c is None:
        return None, steps + [("Система вырождена — уменьшите степень", "", "")]
    steps.append(("Коэффициенты полинома", ", ".join("c%d=%s" % (k, nf(v, 6)) for k, v in enumerate(c)),
                  "P(x) = " + " + ".join("%s·x^%d" % (nf(v, 4), k) for k, v in enumerate(c))))
    rss = sum((pts[i][1] - sum(c[k] * pts[i][0] ** k for k in range(deg + 1))) ** 2 for i in range(n))
    ybar = sum(p[1] for p in pts) / n
    tss = sum((p[1] - ybar) ** 2 for p in pts)
    r2 = 1 - rss / tss if tss > 0 else 1.0
    steps.append(("Качество: RSS = %s,  R² = %s" % (nf(rss, 6), nf(r2, 6)), "",
                  "R² ближе к 1 — лучше аппроксимация"))
    return dict(coef=c, rss=rss, r2=r2), steps


# ══════════════════ S11: ОДУ ══════════════════
def ode(fxy, y0, a, b, h, rk=True):
    steps = [("Задача Коши: y′ = f(x,y),  y(%s) = %s,  h = %s" % (nf(a), nf(y0), nf(h)),
              "", "метод: " + ("Рунге–Кутта 4" if rk else "Эйлер"))]
    x, y = a, y0
    rows = [[x, y]]
    k = 0
    while x < b - 1e-12 and k < 500:
        if rk:
            k1 = fxy(x, y)
            k2 = fxy(x + h / 2, y + h / 2 * k1)
            k3 = fxy(x + h / 2, y + h / 2 * k2)
            k4 = fxy(x + h, y + h * k3)
            dy = h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
            steps.append("Шаг %d: k1=%s k2=%s k3=%s k4=%s" % (k + 1, nf(k1, 5), nf(k2, 5), nf(k3, 5), nf(k4, 5)),
                          "y%d = y%d + h/6·(k1+2k2+2k3+k4) = %s" % (k + 1, k, nf(y + dy, 8)),
                          "x = %s → %s" % (nf(x, 4), nf(x + h, 4)))
        else:
            k1 = fxy(x, y)
            dy = h * k1
            steps.append(("Шаг %d: f(%s,%s) = %s" % (k + 1, nf(x, 4), nf(y, 5), nf(k1, 5)),
                          "y%d = y%d + h·f = %s" % (k + 1, k, nf(y + dy, 8)), ""))
        y += dy
        x += h
        k += 1
        rows.append([x, y])
    steps.append(("Таблица решения", fmt_mat(rows, 6), "итого y(%s) ≈ %s" % (nf(x, 4), nf(y, 8))))
    return dict(x=x, y=y, rows=rows), steps


# ══════════════════ S12: оптимизация ══════════════════
def golden(f, a, b, tol=1e-6):
    phi = (math.sqrt(5) - 1) / 2
    steps = [("Минимизация f на [%s; %s], метод золотого сечения" % (nf(a), nf(b)), "", "")]
    x1 = b - phi * (b - a)
    x2 = a + phi * (b - a)
    f1, f2 = f(x1), f(x2)
    k = 0
    while abs(b - a) > tol and k < 200:
        k += 1
        steps.append(("Итер %d: x1=%s f1=%s | x2=%s f2=%s" % (k, nf(x1, 5), nf(f1, 5), nf(x2, 5), nf(f2, 5)),
                      "отбрасываем " + ("[x2,b]" if f1 < f2 else "[a,x1]"),
                      "длина = %s" % nf(b - a, 4)))
        if f1 < f2:
            b, x2, f2 = x2, x1, f1
            x1 = b - phi * (b - a)
            f1 = f(x1)
        else:
            a, x1, f1 = x1, x2, f2
            x2 = a + phi * (b - a)
            f2 = f(x2)
    xm = (a + b) / 2
    steps.append(("Минимум x* ≈ %s,  f(x*) ≈ %s" % (nf(xm, 8), nf(f(xm), 8)), "", "итераций: %d" % k))
    return dict(x=xm, f=f(xm)), steps


# ══════════════════ S13: БПФ ══════════════════
def fft_steps(samples):
    n = len(samples)
    if n & (n - 1):
        return None, [("N = %d не степень двойки" % n, "", "дополните нулями до степени 2")]
    a = [complex(v) for v in samples]
    bits = n.bit_length() - 1
    rev = [int(format(i, "0%db" % bits)[::-1], 2) for i in range(n)]
    a = [a[r] for r in rev]
    steps = [("Бит-реверсная перестановка", ", ".join(str(r) for r in rev),
              "исходный порядок → порядок бабочек")]
    size = 2
    lvl = 1
    while size <= n:
        half = size // 2
        w = cmath.exp(-2j * cmath.pi / size)
        out = []
        for i in range(0, n, size):
            for j in range(half):
                u = a[i + j]
                v = a[i + j + half] * (w ** j)
                out.append((i + j, u + v))
                out.append((i + j + half, u - v))
        for idx, val in out:
            a[idx] = val
        steps.append(("Уровень %d (бабочки размером %d)" % (lvl, size),
                      ", ".join("%s" % nf(abs(a[i]), 3) for i in range(min(n, 8))) + ("…" if n > 8 else ""),
                      "множитель w = e^(−2πi/%d)" % size))
        size *= 2
        lvl += 1
    spec = [(k, abs(a[k]) / n * 2) for k in range(n // 2)]
    steps.append(("Амплитудный спектр |Xₖ|/N·2", "\n".join("k=%d  %s" % (k, nf(v, 4)) for k, v in spec),
                  "пики = присутствующие частоты"))
    return dict(spec=spec), steps


# ══════════════════ оформление ══════════════════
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


MODES = [
    ("jacobi", "Якоби (СЛАУ)", "matrix"),
    ("seidel", "Зейдель (СЛАУ)", "matrix"),
    ("progonka", "Прогонка (трёхдиаг.)", "matrix"),
    ("lagrange", "Лагранж (точки)", "points"),
    ("spline", "Кубический сплайн", "points"),
    ("mnk", "МНК (точки)", "points"),
    ("ode", "ОДУ Эйлер/РК4", "ode"),
    ("optim", "Оптимизация (min f)", "optim"),
    ("fft", "БПФ (семплы)", "samples"),
]


class Steps(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self._pc_skip = True
        self.steps = []
        self.title("📐 Пошаговые решения — все методы")
        self.geometry("1360x880")
        self.minsize(1060, 620)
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
        s.configure("ST.TNotebook", background=P["bg"], borderwidth=0)
        s.configure("ST.TNotebook.Tab", background=P["panel"], foreground=P["muted"],
                    padding=[14, 8], font=("Segoe UI", 9, "bold"))
        s.map("ST.TNotebook.Tab", background=[("selected", P["accent"])],
              foreground=[("selected", "#FFFFFF")])
        s.configure("ST.TCombobox", fieldbackground=P["entry"], background=P["panel"],
                    foreground=P["text"], arrowcolor=P["accent"], bordercolor=P["line"])
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._on_mode()

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="📐  ПОШАГОВЫЙ РАЗБОР · ЯКОБИ · ЗЕЙДЕЛЬ · ПРОГОНКА · ЛАГРАНЖ · СПЛАЙН · МНК · ОДУ · ОПТИМ · БПФ",
                 bg=P["head"], fg="#FFFFFF", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="Выберите метод, заполните данные (или возьмите из приложения) — получите разбор с подстановкой чисел."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        tk.Label(top, text="Метод:", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=(14, 6), pady=8)
        self.mvar = tk.StringVar(value=MODES[0][1])
        cb = ttk.Combobox(top, textvariable=self.mvar, state="readonly", width=24,
                          values=[m[1] for m in MODES], style="ST.TCombobox")
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_mode())
        chip(top, "▶ Построить шаги", self.run, P, "ok", True).pack(side="left", padx=12)
        chip(top, "📤 Экспорт", self.export, P).pack(side="left", padx=4)
        chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)

        body = tk.Frame(self, bg=P["bg"]); body.pack(fill="both", expand=True, padx=12, pady=8)
        left = tk.Frame(body, bg=P["panel"], width=430, highlightthickness=1,
                        highlightbackground=P["line"])
        left.pack(side="left", fill="y"); left.pack_propagate(False)
        tk.Label(left, text="ДАННЫЕ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        self.hint = tk.Label(left, text="", bg=P["panel"], fg=P["muted"],
                             font=("Segoe UI", 8), wraplength=390, justify="left")
        self.hint.pack(anchor="w", padx=12)
        self.data = tk.Text(left, height=12, bg=P["code"], fg=P["text"], font=("Consolas", 10),
                            relief="flat", padx=10, pady=8, insertbackground=P["accent"])
        self.data.pack(fill="x", padx=12, pady=6)
        pf = tk.Frame(left, bg=P["panel"]); pf.pack(fill="x", padx=12)
        self.pvars = {}
        for key, lab in (("xq", "x запроса"), ("deg", "степень МНК"), ("y0", "y(0)"),
                         ("a", "a"), ("b", "b"), ("h", "h"), ("tol", "tol")):
            tk.Label(pf, text=lab, bg=P["panel"], fg=P["muted"],
                     font=("Segoe UI", 8)).grid(row=0, column=len(self.pvars), padx=(0, 2))
            v = tk.StringVar()
            e = tk.Entry(pf, textvariable=v, width=7, font=("Consolas", 9), bg=P["entry"],
                         fg=P["text"], relief="flat", insertbackground=P["accent"],
                         highlightthickness=1, highlightbackground=P["line"])
            e.grid(row=1, column=len(self.pvars), padx=(0, 6))
            self.pvars[key] = v
        bf = tk.Frame(left, bg=P["panel"]); bf.pack(fill="x", padx=12, pady=8)
        chip(bf, "📋 Из СЛАУ", self.from_la, P).pack(side="left", padx=2)
        chip(bf, "📈 Точки из f(x)", self.from_graph, P).pack(side="left", padx=2)
        chip(bf, "〰 Семплы из f(x)", self.from_samples, P).pack(side="left", padx=2)
        tk.Label(left, text="РЕЗУЛЬТАТ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=12, pady=(6, 2))
        self.res = tk.Text(left, height=8, bg=P["panel"], fg=P["ok"], font=("Consolas", 10),
                           relief="flat", padx=10, pady=6, insertwidth=0, wrap="word")
        self.res.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        right = tk.Frame(body, bg=P["bg"]); right.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.txt = tk.Text(right, bg=P["panel"], fg=P["text"], font=("Consolas", 10),
                           wrap="none", padx=14, pady=12, relief="flat", insertwidth=0)
        vs = ttk.Scrollbar(right, orient="vertical", command=self.txt.yview)
        hs = ttk.Scrollbar(right, orient="horizontal", command=self.txt.xview)
        self.txt.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y"); hs.pack(side="bottom", fill="x")
        self.txt.pack(fill="both", expand=True)
        self.txt.tag_configure("h", font=("Segoe UI", 12, "bold"), foreground=P["accent"], spacing3=4)
        self.txt.tag_configure("s", font=("Consolas", 10), foreground=P["ok"], background=P["code"])
        self.txt.tag_configure("m", font=("Consolas", 10), foreground=P["text"], background=P["code"])
        self.txt.tag_configure("n", foreground=P["muted"], font=("Segoe UI", 9))
        self.txt.bind("<Key>", lambda e: None if (e.state & 4 and e.keysym.lower() in ("c", "a")) else "break")

    # ---------- ввод ----------
    def _mode(self):
        return next((m for m in MODES if m[1] == self.mvar.get()), MODES[0])

    def _on_mode(self):
        key, label, mode = self._mode()
        hints = {
            "matrix": "Матрица: по строке, числа через пробел/таб, ПОСЛЕДНЕЕ число = b.\nПример: 4 -1 1 12",
            "points": "Точки: по строке «x y».\nПример: 0 1\n1 3",
            "samples": "Семплы: одна строка чисел (N = степень 2).",
            "ode": "Поле f(x,y) ниже в параметрах не нужно — введите y′ как f(x,y) в данных одной строкой.\nПример: x + y",
            "optim": "Используется f(x) из главного окна на [a;b].",
        }
        self.hint.config(text=hints[mode])
        show = {"matrix": [], "points": ["xq", "deg"], "samples": [],
                "ode": ["y0", "a", "b", "h"], "optim": ["a", "b", "tol"]}[mode]
        defaults = {"xq": "1.5", "deg": "2", "y0": "1", "a": "0", "b": "3", "h": "0.1", "tol": "1e-6"}
        for k, v in self.pvars.items():
            pass
        self._show_params = show
        # перезаполнить демо-данные
        if mode == "matrix":
            self.data.delete("1.0", "end")
            self.data.insert("1.0", "4 -1 1 12\n2 5 -2 9\n1 2 4 1\n")
        elif mode == "points":
            self.data.delete("1.0", "end")
            self.data.insert("1.0", "0 1\n1 3\n2 7\n3 13\n")
        elif mode == "samples":
            self.data.delete("1.0", "end")
            self.data.insert("1.0", " ".join(nf(math.sin(2 * math.pi * 5 * i / 64) + 0.5 * math.sin(2 * math.pi * 13 * i / 64), 4) for i in range(64)))
        elif mode == "ode":
            self.data.delete("1.0", "end")
            self.data.insert("1.0", "x + y")
        for k, v in self.pvars.items():
            if not v.get():
                v.set(defaults.get(k, ""))

    def _matrix(self):
        rows = []
        for line in self.data.get("1.0", "end-1c").strip().splitlines():
            parts = line.replace(",", " ").replace(";", " ").split()
            try:
                rows.append([float(p) for p in parts])
            except Exception:
                continue
        if not rows:
            raise ValueError("Нет чисел")
        n = len(rows)
        if any(len(r) != n + 1 for r in rows):
            raise ValueError("Ожидается N строк по N+1 чисел")
        return [r[:n] for r in rows], [r[n] for r in rows]

    def _points(self):
        pts = []
        for line in self.data.get("1.0", "end-1c").strip().splitlines():
            p = line.replace(",", " ").split()
            if len(p) >= 2:
                try:
                    pts.append((float(p[0]), float(p[1])))
                except Exception:
                    continue
        if len(pts) < 2:
            raise ValueError("Нужно ≥ 2 точек")
        return pts

    def _samples(self):
        vals = []
        for tok in self.data.get("1.0", "end-1c").replace(",", " ").split():
            try:
                vals.append(float(tok))
            except Exception:
                continue
        if len(vals) < 4:
            raise ValueError("Нужно ≥ 4 семпла")
        return vals

    def from_la(self):
        w = getattr(self.app, "_la_win", None)
        if w is None or not w.winfo_exists():
            messagebox.showinfo("СЛАУ", "Сначала откройте окно 🧮 СЛАУ", parent=self); return
        A, b, err = w._read()
        if err:
            messagebox.showwarning("СЛАУ", err, parent=self); return
        self.mvar.set("Якоби (СЛАУ)")
        self._on_mode_keep()
        self.data.delete("1.0", "end")
        self.data.insert("1.0", "\n".join(" ".join(nf(v, 4) for v in A[i] + [b[i]]) for i in range(len(A))))

    def _on_mode_keep(self):
        pass

    def from_graph(self):
        try:
            f = self._f()
            a = float(self.app.a_entry.get()); b = float(self.app.b_entry.get())
        except Exception:
            messagebox.showwarning("f(x)", "Некорректны f(x)/a/b в главном окне", parent=self); return
        n = 6
        self.data.delete("1.0", "end")
        self.data.insert("1.0", "\n".join("%.4f %.6f" % (a + (b - a) * i / n, f(a + (b - a) * i / n)) for i in range(n + 1)))

    def from_samples(self):
        try:
            f = self._f()
            a = float(self.app.a_entry.get()); b = float(self.app.b_entry.get())
        except Exception:
            return
        n = 64
        self.data.delete("1.0", "end")
        self.data.insert("1.0", " ".join(nf(f(a + (b - a) * i / n), 4) for i in range(n)))

    def _f(self):
        fp, vs = self.app.parse_equation(self.app.eq_entry.get())
        mv = dict(getattr(self.app, "multi_vars", {}) or {})
        for v in vs:
            if v != "x":
                mv.setdefault(v, 1.0)

        def f(x):
            e = dict(mv); e["x"] = x
            return fp(e)
        return f

    def _fxy(self, expr):
        import math as _m
        env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}
        env.update({"abs": abs, "exp": _m.exp})

        def f(x, y):
            e = dict(env); e["x"] = x; e["y"] = y
            return float(eval(expr, {"__builtins__": {}}, e))
        return f

    # ---------- запуск ----------
    def run(self):
        key, label, mode = self._mode()
        try:
            if key in ("jacobi", "seidel"):
                A, b = self._matrix()
                r, st = jacobi_seidel(A, b, seidel=(key == "seidel"))
                res = "x = " + ", ".join(nf(v, 8) for v in r["x"]) + "\nитераций: %d" % r["iters"]
            elif key == "progonka":
                A, b = self._matrix()
                r, st = progonka(A, b)
                res = "x = " + ", ".join(nf(v, 8) for v in r["x"])
            elif key == "lagrange":
                pts = self._points()
                xq = float(self.pvars["xq"].get())
                r, st = lagrange(pts, xq)
                res = "P(%s) = %s" % (nf(xq, 4), nf(r["value"], 8))
            elif key == "spline":
                pts = self._points()
                r, st = spline(pts)
                res = "коэффициентов участков: %d" % len(r["coef"])
            elif key == "mnk":
                pts = self._points()
                deg = int(self.pvars["deg"].get() or 2)
                r, st = mnk(pts, deg)
                res = "P(x) = " + " + ".join("%s·x^%d" % (nf(v, 5), k) for k, v in enumerate(r["coef"])) + "\nR² = %s" % nf(r["r2"], 6)
            elif key == "ode":
                expr = self.data.get("1.0", "end-1c").strip().splitlines()[0]
                fxy = self._fxy(expr)
                y0 = float(self.pvars["y0"].get()); a = float(self.pvars["a"].get())
                b = float(self.pvars["b"].get()); h = float(self.pvars["h"].get())
                r, st = ode(fxy, y0, a, b, h)
                res = "y(%s) ≈ %s" % (nf(r["x"], 4), nf(r["y"], 8))
            elif key == "optim":
                f = self._f()
                a = float(self.pvars["a"].get()); b = float(self.pvars["b"].get())
                tol = float(self.pvars["tol"].get() or 1e-6)
                r, st = golden(f, a, b, tol)
                res = "x* = %s\nf(x*) = %s" % (nf(r["x"], 8), nf(r["f"], 8))
            elif key == "fft":
                smp = self._samples()
                r, st = fft_steps(smp)
                top = sorted(r["spec"], key=lambda kv: -kv[1])[:4]
                res = "главные частоты k: " + ", ".join(str(k) for k, v in top)
            else:
                return
        except Exception as ex:
            messagebox.showwarning("Данные", str(ex), parent=self)
            return
        self.steps = st
        t = self.txt
        t.configure(state=tk.NORMAL); t.delete("1.0", "end")
        for k, item in enumerate(st):
            ti, sub, mat, note = _norm_step(item)
            t.insert("end", "%2d. %s\n" % (k + 1, ti), "h")
            if sub:
                t.insert("end", "    " + sub + "\n", "s")
            if mat:
                t.insert("end", mat + "\n", "m")
            if note:
                t.insert("end", "    · " + note + "\n", "n")
            t.insert("end", "\n")
        t.configure(state=tk.DISABLED); t.see("1.0")
        self.res.configure(state=tk.NORMAL); self.res.delete("1.0", "end")
        self.res.insert("1.0", res or "—")
        self.res.configure(state=tk.DISABLED)

    def export(self):
        if not self.steps:
            return
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".md",
                                          filetypes=[("Markdown", "*.md"), ("Текст", "*.txt")])
        if not fp:
            return
        L = ["# Пошаговое решение · %s" % self.mvar.get(), ""]
        for k, item in enumerate(self.steps):
            ti, sub, mat, note = _norm_step(item)
            L.append("%d. %s" % (k + 1, ti))
            if sub:
                L.append("   " + sub)
            if mat:
                L.append("```")
                L.append(mat)
                L.append("```")
            if note:
                L.append("   · " + note)
            L.append("")
        open(fp, "w", encoding="utf-8").write("\n".join(L))
        messagebox.showinfo("Сохранено", fp, parent=self)

    def _close(self):
        try:
            self.app._steps_win = None
        except Exception:
            pass
        self.destroy()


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

    def open_steps(self):
        w = getattr(self, "_steps_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._steps_win = Steps(self, icon)
        except Exception as ex:
            messagebox.showerror("Шаги", str(ex))
    cls.open_steps = open_steps

    _oi = cls.__init__

    def __init__(self, root):
        self._steps_win = None
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="📐 Шаги", command=self.open_steps,
                      bg="#E0E7FF", fg="#3730A3", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="пошаговый разбор: Якоби · Зейдель · прогонка · Лагранж · сплайн · МНК · ОДУ · оптим · БПФ",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Shift-S>", lambda e: self.open_steps())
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