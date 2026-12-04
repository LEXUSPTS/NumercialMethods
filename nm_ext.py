# nm_ext.py — СЛАУ, интерполяция, МНК, ОДУ, оптимизация, FFT
import math, cmath
import tkinter as tk
from tkinter import ttk, messagebox

try:
    import methods_extra as MX
except Exception:
    MX = None


def _try(name, *variants):
    fn = getattr(MX, name, None) if MX else None
    if fn is None:
        return None
    for args in variants:
        try:
            return fn(*args)
        except Exception:
            continue
    return None



def _ode_xy(r):
    """Любой результат ОДУ → (xs, ys) или None."""
    if r is None:
        return None
    if isinstance(r, dict):
        xs = r.get("x") or r.get("xs")
        ys = r.get("y") or r.get("ys")
        return (list(xs), list(ys)) if xs is not None and ys is not None else None
    if isinstance(r, (list, tuple)):
        if len(r) >= 2 and isinstance(r[0], (list, tuple)) and isinstance(r[1], (list, tuple)):
            return list(r[0]), list(r[1])
        if r and isinstance(r[0], (list, tuple)) and len(r[0]) >= 2:
            return [p[0] for p in r], [p[1] for p in r]
    return None


def _solve_xi(r):
    """Любой результат СЛАУ → (x, итераций) или None."""
    if r is None:
        return None
    if isinstance(r, dict):
        x = r.get("x") or r.get("solution")
        return (list(x), r.get("iterations", "—")) if x is not None else None
    if isinstance(r, (list, tuple)):
        if len(r) >= 2 and isinstance(r[0], (list, tuple)):
            return list(r[0]), r[1]
        if r and all(isinstance(v, (int, float)) for v in r):
            return list(r), "—"
    return None


def _fft_c(r, sig):
    """Любой результат FFT → список комплексных."""
    if r is None:
        return fft(sig)
    if isinstance(r, dict):
        re_ = r.get("re") or r.get("real")
        im_ = r.get("im") or r.get("imag") or [0.0] * len(re_ or [])
        if re_:
            return [complex(a, b) for a, b in zip(re_, im_)]
        return fft(sig)
    if isinstance(r, (list, tuple)):
        if len(r) == 2 and isinstance(r[0], (list, tuple)) and isinstance(r[1], (list, tuple)):
            return [complex(a, b) for a, b in zip(r[0], r[1])]
        if r and isinstance(r[0], complex):
            return list(r)
        if r and isinstance(r[0], (int, float)):
            return [complex(v, 0.0) for v in r]
    return fft(sig)

# ─────────────────────── математика ───────────────────────
def gauss(A, b):
    n = len(A)
    M = [list(map(float, A[i])) + [float(b[i])] for i in range(n)]
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(M[i][k]))
        if abs(M[p][k]) < 1e-14:
            raise ValueError("Матрица вырождена (нулевой ведущий элемент)")
        M[k], M[p] = M[p], M[k]
        for i in range(k + 1, n):
            f = M[i][k] / M[k][k]
            for j in range(k, n + 1):
                M[i][j] -= f * M[k][j]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = M[i][n] - sum(M[i][j] * x[j] for j in range(i + 1, n))
        x[i] = s / M[i][i]
    return x


def jacobi(A, b, tol=1e-10, it=500):
    n = len(A)
    x = [0.0] * n
    for k in range(it):
        nx = [0.0] * n
        for i in range(n):
            if abs(A[i][i]) < 1e-14:
                raise ValueError("Нулевой диагональный элемент a[%d][%d]" % (i, i))
            s = sum(A[i][j] * x[j] for j in range(n) if j != i)
            nx[i] = (b[i] - s) / A[i][i]
        d = max(abs(nx[i] - x[i]) for i in range(n))
        x = nx
        if d < tol:
            return x, k + 1
    return x, it


def seidel(A, b, tol=1e-10, it=500):
    n = len(A)
    x = [0.0] * n
    for k in range(it):
        old = list(x)
        for i in range(n):
            if abs(A[i][i]) < 1e-14:
                raise ValueError("Нулевой диагональный элемент")
            s = sum(A[i][j] * x[j] for j in range(n) if j != i)
            x[i] = (b[i] - s) / A[i][i]
        if max(abs(x[i] - old[i]) for i in range(n)) < tol:
            return x, k + 1
    return x, it


def tridiag(a, b, c, d):
    """a — нижняя, b — главная, c — верхняя, d — правая часть."""
    n = len(b)
    cp = [0.0] * n; dp = [0.0] * n
    cp[0] = c[0] / b[0]; dp[0] = d[0] / b[0]
    for i in range(1, n):
        den = b[i] - a[i] * cp[i - 1]
        if abs(den) < 1e-14:
            raise ValueError("Прогонка вырождена на шаге %d" % i)
        cp[i] = c[i] / den if i < n - 1 else 0.0
        dp[i] = (d[i] - a[i] * dp[i - 1]) / den
    x = [0.0] * n
    x[-1] = dp[-1]
    for i in range(n - 2, -1, -1):
        x[i] = dp[i] - cp[i] * x[i + 1]
    return x


def det(A):
    n = len(A)
    M = [list(map(float, r)) for r in A]
    d = 1.0
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(M[i][k]))
        if abs(M[p][k]) < 1e-15:
            return 0.0
        if p != k:
            M[k], M[p] = M[p], M[k]; d = -d
        d *= M[k][k]
        for i in range(k + 1, n):
            f = M[i][k] / M[k][k]
            for j in range(k, n):
                M[i][j] -= f * M[k][j]
    return d


def residual(A, b, x):
    return max(abs(sum(A[i][j] * x[j] for j in range(len(x))) - b[i])
               for i in range(len(b)))


def diag_dom(A):
    return all(abs(A[i][i]) >= sum(abs(A[i][j]) for j in range(len(A)) if j != i)
               for i in range(len(A)))


def lagrange(xs, ys, x):
    s = 0.0
    for i, xi in enumerate(xs):
        t = ys[i]
        for j, xj in enumerate(xs):
            if j != i:
                t *= (x - xj) / (xi - xj)
        s += t
    return s


def spline(xs, ys):
    n = len(xs) - 1
    h = [xs[i + 1] - xs[i] for i in range(n)]
    a = list(ys)
    A = [[0.0] * (n + 1) for _ in range(n + 1)]
    b = [0.0] * (n + 1)
    A[0][0] = 1.0
    A[n][n] = 1.0
    for i in range(1, n):
        A[i][i - 1] = h[i - 1]
        A[i][i] = 2 * (h[i - 1] + h[i])
        A[i][i + 1] = h[i]
        b[i] = 3 * ((a[i + 1] - a[i]) / h[i] - (a[i] - a[i - 1]) / h[i - 1])
    c = gauss(A, b)
    bb = [0.0] * n; dd = [0.0] * n
    for i in range(n):
        bb[i] = (a[i + 1] - a[i]) / h[i] - h[i] * (c[i + 1] + 2 * c[i]) / 3
        dd[i] = (c[i + 1] - c[i]) / (3 * h[i])
    def f(x):
        i = min(max(0, next((k for k in range(n) if x <= xs[k + 1]), n - 1)), n - 1)
        dx = x - xs[i]
        return a[i] + bb[i] * dx + c[i] * dx ** 2 + dd[i] * dx ** 3
    return f


def lsq_poly(xs, ys, deg):
    m = deg + 1
    A = [[sum(x ** (i + j) for x in xs) for j in range(m)] for i in range(m)]
    b = [sum(y * x ** i for x, y in zip(xs, ys)) for i in range(m)]
    c = gauss(A, b)
    return (lambda x: sum(c[i] * x ** i for i in range(m))), c


def euler(f, x0, y0, h, n):
    xs, ys = [x0], [y0]
    x, y = x0, y0
    for _ in range(n):
        y += h * f(x, y); x += h
        xs.append(x); ys.append(y)
    return xs, ys


def rk4(f, x0, y0, h, n):
    xs, ys = [x0], [y0]
    x, y = x0, y0
    for _ in range(n):
        k1 = f(x, y)
        k2 = f(x + h / 2, y + h * k1 / 2)
        k3 = f(x + h / 2, y + h * k2 / 2)
        k4 = f(x + h, y + h * k3)
        y += h * (k1 + 2 * k2 + 2 * k3 + k4) / 6
        x += h
        xs.append(x); ys.append(y)
    return xs, ys


def golden(f, a, b, tol=1e-9, it=500):
    phi = (math.sqrt(5) - 1) / 2
    x1, x2 = b - phi * (b - a), a + phi * (b - a)
    f1, f2 = f(x1), f(x2)
    for k in range(it):
        if f1 < f2:
            b, x2, f2 = x2, x1, f1
            x1 = b - phi * (b - a); f1 = f(x1)
        else:
            a, x1, f1 = x1, x2, f2
            x2 = a + phi * (b - a); f2 = f(x2)
        if abs(b - a) < tol:
            break
    xm = (a + b) / 2
    return xm, f(xm), k + 1


def fft(re, im=None):
    n = len(re)
    if n & (n - 1):
        raise ValueError("N должно быть степенью 2 (256, 512, 1024…)")
    a = [complex(re[i], (im[i] if im else 0.0)) for i in range(n)]
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit; bit >>= 1
        j |= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    ln = 2
    while ln <= n:
        ang = -2 * math.pi / ln
        w = complex(math.cos(ang), math.sin(ang))
        for i in range(0, n, ln):
            cur = complex(1, 0)
            for k in range(ln // 2):
                u = a[i + k]; v = a[i + k + ln // 2] * cur
                a[i + k] = u + v; a[i + k + ln // 2] = u - v
                cur *= w
        ln <<= 1
    return a


# ─────────────────────── окно ───────────────────────
class ExtWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("🧩 Расширенные методы")
        self.geometry("1020x760")
        try:
            th = app.THEMES[app.theme]
        except Exception:
            th = {}
        self.bg = th.get("canvas_bg", "#ffffff")
        self.fg = th.get("text", "#1f2937")
        self.accent = th.get("axis", "#2563eb")
        self.grid = th.get("grid", "#e5e7eb")
        self.muted = th.get("muted", "#6b7280")
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        for name, builder in (("⚙️ СЛАУ", self.tab_linalg),
                              ("📐 Интерполяция / МНК", self.tab_interp),
                              ("📈 ОДУ", self.tab_ode),
                              ("🔍 Оптимизация", self.tab_opt),
                              ("🌊 FFT / спектр", self.tab_fft)):
            f = tk.Frame(nb)
            nb.add(f, text=name)
            builder(f)

    # --- утилиты ---
    def _text(self, parent, default, h=6):
        t = tk.Text(parent, font=("Consolas", 10), height=h, width=44)
        t.insert("1.0", default)
        return t

    def _out(self, parent, h=10):
        t = tk.Text(parent, font=("Consolas", 10), height=h, bg=self.bg, fg=self.fg)
        return t

    def _canvas(self, parent, h=300):
        return tk.Canvas(parent, bg=self.bg, height=h, highlightthickness=0)

    def _plot(self, cv, series, labels=None):
        cv.delete("all")
        W, H = cv.winfo_width() or 900, cv.winfo_height() or 300
        pts = [p for _, ser in series for p in ser if math.isfinite(p[1])]
        if not pts:
            cv.create_text(W / 2, H / 2, text="нет данных", fill=self.muted)
            return
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        if x1 - x0 < 1e-12: x1 = x0 + 1
        if y1 - y0 < 1e-12: y1 = y0 + 1
        pad = 40
        sx = (W - 2 * pad) / (x1 - x0); sy = (H - 2 * pad) / (y1 - y0)
        X = lambda x: pad + (x - x0) * sx
        Y = lambda y: H - pad - (y - y0) * sy
        for i in range(6):
            gy = y0 + (y1 - y0) * i / 5
            cv.create_line(pad, Y(gy), W - pad, Y(gy), fill=self.grid)
            cv.create_text(pad - 6, Y(gy), text="%.3g" % gy, anchor="e",
                           fill=self.muted, font=("Consolas", 7))
        if y0 <= 0 <= y1:
            cv.create_line(pad, Y(0), W - pad, Y(0), fill=self.accent)
        if x0 <= 0 <= x1:
            cv.create_line(X(0), pad, X(0), H - pad, fill=self.accent)
        colors = ["#2563eb", "#dc2626", "#059669", "#d946ef", "#ea580c"]
        for k, (nm, ser) in enumerate(series):
            flat = []
            for x, y in ser:
                if math.isfinite(y):
                    flat += [X(x), Y(y)]
            if len(flat) >= 4:
                cv.create_line(flat, fill=colors[k % len(colors)], width=2)
            if labels:
                cv.create_text(W - pad - 10, pad + 14 * k, anchor="e", text=nm,
                               fill=colors[k % len(colors)], font=("Segoe UI", 8, "bold"))

    # --- СЛАУ ---
    def tab_linalg(self, p):
        top = tk.Frame(p); top.pack(fill="x", padx=10, pady=8)
        tk.Label(top, text="Матрица A | вектор b (по строкам, числа через пробел)",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        body = tk.Frame(p); body.pack(fill="both", expand=True, padx=10)
        left = tk.Frame(body); left.pack(side="left", fill="y")
        txt = self._text(left, "4 1 -1 | 5\n1 3  1 | 7\n-1 1 4 | 6\n")
        txt.pack(pady=6)
        meth = tk.StringVar(value="Гаусс")
        ttk.Combobox(left, textvariable=meth, state="readonly", width=18,
                     values=["Гаусс", "Якоби", "Зейдель", "Прогонка"]).pack()
        out = self._out(body, 16); out.pack(side="left", fill="both", expand=True, padx=8)

        def run():
            out.delete("1.0", "end")
            try:
                A, b = [], []
                for ln in txt.get("1.0", "end").strip().splitlines():
                    if not ln.strip():
                        continue
                    l, r = ln.split("|")
                    A.append([float(v) for v in l.split()])
                    b.append(float(r.strip()))
                n = len(A)
                if any(len(r) != n for r in A):
                    raise ValueError("Матрица должна быть квадратной")
                m = meth.get()
                if m == "Прогонка":
                    lo = [0.0] + [A[i][i - 1] for i in range(1, n)]
                    di = [A[i][i] for i in range(n)]
                    up = [A[i][i + 1] for i in range(n - 1)] + [0.0]
                    x = tridiag(lo, di, up, b); it = "—"
                elif m == "Якоби":
                    r = _try("jacobi_method", (A, b, [0.0] * n, 1e-10, 500), (A, b))
                    x, it = _solve_xi(r) or jacobi(A, b)
                elif m == "Зейдель":
                    r = _try("seidel_method", (A, b, [0.0] * n, 1e-10, 500), (A, b))
                    x, it = _solve_xi(r) or seidel(A, b)
                else:
                    r = _try("gauss_elimination", (A, b))
                    x = r if r else gauss(A, b); it = "—"
                out.insert("end", f"Метод: {m}\nРазмер: {n}×{n}\nИтераций: {it}\n\n")
                for i, v in enumerate(x):
                    out.insert("end", f"x[{i}] = {v:.12f}\n")
                d = _try("determinant", (A,)) or det(A)
                out.insert("end", f"\ndet(A) = {d:.6g}\n")
                out.insert("end", f"Невязка max|Ax−b| = {residual(A, b, x):.3e}\n")
                dd = _try("check_diagonal_dominance", (A,))
                dd = diag_dom(A) if dd is None else dd
                out.insert("end", f"Диагональное преобладание: {'да' if dd else 'нет'}\n")
                if not dd and m in ("Якоби", "Зейдель"):
                    out.insert("end", "⚠ Без преобладания итерации могут расходиться\n")
                cn = _try("condition_number", (A,))
                if cn:
                    out.insert("end", f"Обусловленность ≈ {cn:.3e}\n")
            except Exception as ex:
                out.insert("end", "❌ " + str(ex))
        tk.Button(left, text="▶ Решить", command=run, bg="#2563eb", fg="white",
                  font=("Segoe UI", 10, "bold"), padx=16, pady=6).pack(pady=8)

    # --- Интерполяция ---
    def tab_interp(self, p):
        tk.Label(p, text="Точки: x y по строкам", font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=6)
        body = tk.Frame(p); body.pack(fill="both", expand=True, padx=10)
        left = tk.Frame(body); left.pack(side="left", fill="y")
        txt = self._text(left, "0 0\n1 1\n2 4\n3 9\n4 16\n")
        txt.pack(pady=6)
        meth = tk.StringVar(value="Лагранж")
        ttk.Combobox(left, textvariable=meth, state="readonly", width=18,
                     values=["Лагранж", "Кубический сплайн", "МНК линейный", "МНК полином"]).pack()
        deg = tk.IntVar(value=2)
        tk.Label(left, text="степень МНК:").pack(anchor="w", pady=(6, 0))
        tk.Spinbox(left, from_=1, to=6, textvariable=deg, width=6).pack(anchor="w")
        cv = self._canvas(body); cv.pack(side="left", fill="both", expand=True, padx=8)

        def run():
            try:
                xs, ys = [], []
                for ln in txt.get("1.0", "end").strip().splitlines():
                    v = ln.split()
                    if len(v) >= 2:
                        xs.append(float(v[0])); ys.append(float(v[1]))
                if len(xs) < 2:
                    raise ValueError("Нужно ≥2 точек")
                order = sorted(range(len(xs)), key=lambda i: xs[i])
                xs = [xs[i] for i in order]; ys = [ys[i] for i in order]
                m = meth.get()
                if m == "Лагранж":
                    f = lambda t: lagrange(xs, ys, t)
                elif m == "Кубический сплайн":
                    r = _try("cubic_spline", (xs, ys))
                    f = r if callable(r) else spline(xs, ys)
                elif m == "МНК линейный":
                    r = _try("least_squares_linear", (xs, ys))
                    if isinstance(r, (tuple, list)) and len(r) >= 2:
                        a, b = r[0], r[1]; f = lambda t: a * t + b
                    else:
                        _, c = lsq_poly(xs, ys, 1); f = lambda t: c[0] + c[1] * t
                else:
                    r = _try("least_squares_polynomial", (xs, ys, deg.get()))
                    if isinstance(r, (tuple, list)):
                        c = list(r); f = lambda t: sum(c[i] * t ** i for i in range(len(c)))
                    else:
                        f, _ = lsq_poly(xs, ys, deg.get())
                a, b = xs[0], xs[-1]
                ser = [(a + (b - a) * i / 300, f(a + (b - a) * i / 300)) for i in range(301)]
                self._plot(cv, [("интерполяция", ser), ("точки", list(zip(xs, ys)))], True)
                for x, y in zip(xs, ys):
                    X = 40 + (x - a) / max(1e-12, b - a) * ((cv.winfo_width() or 900) - 80)
                    Y = (cv.winfo_height() or 300) - 40 - (y - min(ys)) / max(1e-12, max(ys) - min(ys)) * ((cv.winfo_height() or 300) - 80)
                    cv.create_oval(X - 4, Y - 4, X + 4, Y + 4, fill="#dc2626", outline="")
            except Exception as ex:
                messagebox.showerror("Ошибка", str(ex), parent=self)
        tk.Button(left, text="▶ Построить", command=run, bg="#2563eb", fg="white",
                  font=("Segoe UI", 10, "bold"), padx=16, pady=6).pack(pady=8)

    # --- ОДУ ---
    def tab_ode(self, p):
        tk.Label(p, text="y' = f(x, y)", font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=6)
        top = tk.Frame(p); top.pack(fill="x", padx=10)
        eq = tk.Entry(top, width=30, font=("Consolas", 11)); eq.insert(0, "x - y"); eq.pack(side="left")
        vals = {}
        for lbl, d in (("x0", "0"), ("y0", "1"), ("h", "0.1"), ("n", "50")):
            tk.Label(top, text=lbl).pack(side="left", padx=(8, 2))
            e = tk.Entry(top, width=6, font=("Consolas", 10)); e.insert(0, d); e.pack(side="left")
            vals[lbl] = e
        meth = tk.StringVar(value="Рунге-Кутта 4")
        ttk.Combobox(top, textvariable=meth, state="readonly", width=18,
                     values=["Эйлер", "Рунге-Кутта 4"]).pack(side="left", padx=8)
        body = tk.Frame(p); body.pack(fill="both", expand=True, padx=10, pady=8)
        out = self._out(body, 18); out.pack(side="left", fill="y")
        cv = self._canvas(body); cv.pack(side="left", fill="both", expand=True, padx=8)

        def run():
            out.delete("1.0", "end")
            try:
                import nm_core
                fp, vs = nm_core.compile_expr(eq.get())
                def f(x, y):
                    env = {"x": x, "y": y}
                    for v in vs:
                        env.setdefault(v, 0.0)
                    return fp(env)
                x0 = float(vals["x0"].get()); y0 = float(vals["y0"].get())
                h = float(vals["h"].get()); n = int(vals["n"].get())
                if meth.get() == "Эйлер":
                    r = _try("euler_method", (f, x0, y0, h, n))
                    xs, ys = _ode_xy(r) or euler(f, x0, y0, h, n)
                else:
                    r = _try("runge_kutta_4", (f, x0, y0, h, n))
                    xs, ys = _ode_xy(r) or rk4(f, x0, y0, h, n)
                out.insert("end", f"{'x':>10} {'y':>16}\n" + "─" * 27 + "\n")
                for x, y in list(zip(xs, ys))[:200]:
                    out.insert("end", f"{x:10.4f} {y:16.10f}\n")
                self._plot(cv, [("y(x)", list(zip(xs, ys)))], True)
            except Exception as ex:
                out.insert("end", "❌ " + str(ex))
        tk.Button(top, text="▶ Решить", command=run, bg="#2563eb", fg="white",
                  font=("Segoe UI", 9, "bold"), padx=12).pack(side="left", padx=6)

    # --- Оптимизация ---
    def tab_opt(self, p):
        tk.Label(p, text="Минимум f(x) методом золотого сечения",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=6)
        top = tk.Frame(p); top.pack(fill="x", padx=10)
        eq = tk.Entry(top, width=28, font=("Consolas", 11)); eq.insert(0, "(x-2)**2 + 1"); eq.pack(side="left")
        ea = tk.Entry(top, width=6); ea.insert(0, "-5"); ea.pack(side="left", padx=6)
        eb = tk.Entry(top, width=6); eb.insert(0, "5"); eb.pack(side="left")
        body = tk.Frame(p); body.pack(fill="both", expand=True, padx=10, pady=8)
        out = self._out(body, 8); out.pack(side="left", fill="y")
        cv = self._canvas(body); cv.pack(side="left", fill="both", expand=True, padx=8)

        def run():
            out.delete("1.0", "end")
            try:
                import nm_core
                fp, vs = nm_core.compile_expr(eq.get())
                f = lambda t: fp({"x": t})
                a, b = float(ea.get()), float(eb.get())
                r = _try("golden_section_minimum", (f, a, b, 1e-9), (f, a, b))
                if isinstance(r, (tuple, list)) and len(r) >= 2:
                    xm, fm = r[0], r[1]; it = r[2] if len(r) > 2 else "—"
                else:
                    xm, fm, it = golden(f, a, b)
                out.insert("end", f"x_min = {xm:.12f}\nf_min = {fm:.12f}\nИтераций: {it}\n")
                out.insert("end", f"f'(x_min) ≈ {nm_core.df1(f, xm):.3e}\n")
                ser = [(a + (b - a) * i / 300, f(a + (b - a) * i / 300)) for i in range(301)]
                self._plot(cv, [("f(x)", ser), ("минимум", [(xm, fm)])], True)
            except Exception as ex:
                out.insert("end", "❌ " + str(ex))
        tk.Button(top, text="▶ Найти минимум", command=run, bg="#2563eb", fg="white",
                  font=("Segoe UI", 9, "bold"), padx=12).pack(side="left", padx=8)

    # --- FFT ---
    def tab_fft(self, p):
        tk.Label(p, text="Сигнал: формула f(t) или числа через пробел. N — степень 2.",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=6)
        top = tk.Frame(p); top.pack(fill="x", padx=10)
        eq = tk.Entry(top, width=40, font=("Consolas", 11))
        eq.insert(0, "sin(2*pi*5*t) + 0.5*sin(2*pi*13*t)")
        eq.pack(side="left")
        tk.Label(top, text="N:").pack(side="left", padx=(8, 2))
        nv = tk.StringVar(value="256")
        ttk.Combobox(top, values=["64", "128", "256", "512", "1024", "2048", "4096"],
                     textvariable=nv, width=7, state="readonly").pack(side="left")
        body = tk.Frame(p); body.pack(fill="both", expand=True, padx=10, pady=8)
        cv1 = self._canvas(body, 220); cv1.pack(fill="x")
        cv2 = self._canvas(body, 220); cv2.pack(fill="both", expand=True, pady=(6, 0))

        def run():
            try:
                N = int(nv.get())
                if N & (N - 1):
                    N = 1 << (N.bit_length() - 1)
                    nv.set(str(N))
                src = eq.get().strip()
                try:
                    vals = [float(v) for v in src.replace(",", " ").split()]
                    if len(vals) < 8:
                        raise ValueError
                    sig = vals[:N] + [0.0] * max(0, N - len(vals))
                except ValueError:
                    import nm_core
                    fp, vs = nm_core.compile_expr(src)
                    sig = []
                    for i in range(N):
                        env = {"t": i / N, "x": i / N}
                        for v in vs:
                            env.setdefault(v, 0.0)
                        sig.append(fp(env))
                sp = _fft_c(_try("fft_simple", (sig,)), sig)
                mag = [abs(c) * 2 / N for c in sp[:N // 2]]
                self._plot(cv1, [("сигнал", list(enumerate(sig)))], True)
                self._plot(cv2, [("амплитуда", [(i, m) for i, m in enumerate(mag)])], True)
                peaks = sorted(range(len(mag)), key=lambda i: -mag[i])[:3]
                cv2.create_text(60, 16, anchor="w", fill=self.fg, font=("Consolas", 9),
                                text="пики: " + ", ".join(f"k={i} (A={mag[i]:.3f})" for i in peaks))
            except Exception as ex:
                messagebox.showerror("Ошибка", str(ex), parent=self)
        tk.Button(top, text="▶ Спектр", command=run, bg="#2563eb", fg="white",
                  font=("Segoe UI", 9, "bold"), padx=12).pack(side="left", padx=8)


def install(cls):
    cls.show_extended = lambda self: ExtWindow(self)
    _orig = cls.__init__
    def __init__(self, root):
        _orig(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="🧩 Расширенные методы", command=self.show_extended,
                      bg="#ede9fe", fg="#5b21b6", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="СЛАУ · интерполяция · МНК · ОДУ · оптимизация · FFT",
                     fg="#6b7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
    cls.__init__ = __init__
    return cls