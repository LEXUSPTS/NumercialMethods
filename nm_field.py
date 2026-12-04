# nm_field.py — 3D / контуры / векторное поле + парсер любых переменных
import ast, math, re
import tkinter as tk
from tkinter import ttk, messagebox

MAX_LEN, MAX_NODES, MAX_DEPTH, MAX_POW = 400, 300, 40, 1000

FUNCS = {n: getattr(math, n) for n in dir(math)
         if not n.startswith("_") and n not in ("factorial", "comb", "perm")}
FUNCS.update({"abs": abs, "min": min, "max": max, "round": round})
CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}

PRESETS_3D = [
    ("3D: параболоид",        "x**2 + y**2 - 4",            -5, 5),
    ("3D: волны",             "sin(x) * cos(y)",            -6, 6),
    ("3D: седло",             "x**2 - y**2",                -4, 4),
    ("3D: рябь",              "sin(sqrt(x**2 + y**2))",     -8, 8),
    ("3D: гауссиан",          "exp(-(x**2 + y**2)/10)",     -6, 6),
    ("3D: гиперболический",   "x*y",                        -4, 4),
    ("3D: конус",             "sqrt(x**2 + y**2)",          -5, 5),
    ("3D: обезьянье седло",   "x**3 - 3*x*y**2",            -3, 3),
    ("3D: решётка",           "sin(x) + cos(y)",            -6, 6),
    ("3D: муар",              "cos(x*y/4)",                 -8, 8),
    ("3D: три переменные",    "a*sin(x) + b*cos(y)",        -6, 6),
    ("3D: длинные имена",     "alpha*x**2 + beta*y**2",     -4, 4),
]


# ─────────────────────────── парсер ───────────────────────────
def normalize(src):
    if len(src) > MAX_LEN:
        raise ValueError("Выражение длиннее %d символов" % MAX_LEN)
    s = src.strip().replace("^", "**").replace("−", "-").replace("·", "*")
    s = re.sub(r"\bmath\.", "", s)
    vault = []

    def hide(m):
        vault.append(m.group(0))
        return "\x00%d\x00" % (len(vault) - 1)

    s = re.sub(r"\d+\.?\d*[eE][+-]?\d+", hide, s)
    s = re.sub(r"\b(log10|log2|atan2|exp2|hypot|fmod)\b", hide, s)
    s = re.sub(r"(\d)([a-zA-Z_(])", r"\1*\2", s)
    s = re.sub(r"\)([a-zA-Z_0-9(])", r")*\1", s)
    for i, t in enumerate(vault):
        s = s.replace("\x00%d\x00" % i, t)
    if "=" in s:
        l, r = s.split("=", 1)
        s = "(%s)-(%s)" % (l, r)
    return s


def _guard(tree):
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise ValueError("Слишком сложное выражение")

    def depth(n):
        ch = list(ast.iter_child_nodes(n))
        return 1 + (max(depth(c) for c in ch) if ch else 0)
    if depth(tree) > MAX_DEPTH:
        raise ValueError("Слишком глубокая вложенность")
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and not isinstance(n.value, (int, float)):
            raise ValueError("Разрешены только числа")
        if isinstance(n, ast.Attribute):
            raise ValueError("Пишите sin(x), а не math.sin(x)")
        if isinstance(n, ast.Call):
            if n.keywords:
                raise ValueError("Именованные аргументы не поддержаны")
            if not isinstance(n.func, ast.Name):
                raise ValueError("Недопустимый вызов")
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow):
            if isinstance(n.right, ast.BinOp) and isinstance(n.right.op, ast.Pow):
                raise ValueError("Степень в степени запрещена")
            if isinstance(n.right, ast.Constant) and abs(n.right.value) > MAX_POW:
                raise ValueError("Показатель степени > %d" % MAX_POW)
        if isinstance(n, (ast.Lambda, ast.Compare, ast.Subscript, ast.IfExp,
                          ast.ListComp, ast.GeneratorExp, ast.Dict, ast.List)):
            raise ValueError("Конструкция запрещена")


def compile_expr(src):
    """→ (f(env)->float, sorted variables). Имена любой длины: x, y, alpha, t1."""
    if not src or not src.strip():
        raise ValueError("Пустое выражение")
    try:
        tree = ast.parse(normalize(src), mode="eval")
    except SyntaxError as ex:
        raise ValueError("Синтаксис, позиция %s" % (ex.offset or "?"))
    _guard(tree)
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    vs = sorted(n for n in names if n not in FUNCS and n not in CONSTS)
    if not vs:
        vs = ["x"]
    code = compile(tree, "<field>", "eval")
    G = {"__builtins__": {}}
    G.update(FUNCS)
    G.update(CONSTS)
    return (lambda env: eval(code, G, env)), vs


def safe(f, x, y):
    try:
        v = f(x, y)
        if isinstance(v, complex):
            return math.nan
        v = float(v)
        return v if math.isfinite(v) else math.nan
    except Exception:
        return math.nan


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    ra, ga, ba = _rgb(a); rb, gb, bb = _rgb(b)
    f = lambda v: max(0, min(255, int(round(v))))
    return "#%02x%02x%02x" % (f(ra + (rb - ra) * t), f(ga + (gb - ga) * t), f(ba + (bb - ba) * t))


# ─────────────────────── окно 3D / контур / вектор ───────────────────────
class FieldWindow(tk.Toplevel):
    def __init__(self, app, mode="surface"):
        super().__init__(app.root)
        self.app = app
        self.mode = mode
        p = getattr(app, "pal", None)
        th = {}
        try:
            th = app.THEMES[app.theme]
        except Exception:
            pass
        if not th:
            try:
                import numerical_methods as nm
                th = nm.THEMES[app.theme]
            except Exception:
                th = {}
        self.bg = th.get("canvas_bg", "#0D1424")
        self.panel = th.get("panel", "#151F38")
        self.text = th.get("text", "#E7EEFC")
        self.muted = th.get("muted", "#93A6C9")
        self.grid = th.get("grid", "#1B2A4A")
        self.accent = th.get("axis", "#22D3EE")
        self.ramp = ["#1E3A8A", "#0891B2", "#22D3EE", "#4ADE80", "#FBBF24", "#FF4D6D"]

        self.title({"surface": "🎲 Поверхность z = f(x, y)",
                    "contour": "🗺 Контурные линии",
                    "vector": "➤ Векторное поле ∇f"}[mode])
        self.geometry("1000x780")
        self.configure(bg=self.panel)

        self.fn_raw, self.vs = compile_expr(app.eq_entry.get())
        if len(self.vs) < 2:
            raise ValueError("Нужно минимум ДВЕ переменные.\n"
                             "Примеры: x**2 + y**2 - 4,  sin(x)*cos(y),  alpha*x + beta*y")

        pref = [v for v in ("x", "y") if v in self.vs]
        rest = [v for v in self.vs if v not in pref]
        order = pref + rest
        self.xv, self.yv = order[0], order[1]
        self.params = {v: float(getattr(app, "multi_vars", {}).get(v, 1.0))
                       for v in order[2:]}

        self.az, self.el, self.zoom = 0.7, 0.55, 1.0
        self.R = tk.DoubleVar(value=5.0)
        self.N = tk.IntVar(value=36)
        self.HS = tk.DoubleVar(value=1.0)
        self.LV = tk.IntVar(value=14)
        self.wire = tk.BooleanVar(value=False)
        self._drag = None
        self._job = None

        top = tk.Frame(self, bg=self.panel); top.pack(fill="x", padx=12, pady=8)
        tk.Label(top, text="f = " + app.eq_entry.get(), bg=self.panel, fg=self.text,
                 font=("Consolas", 11)).pack(side="left")
        tk.Label(top, text="переменные: " + ", ".join(self.vs), bg=self.panel,
                 fg=self.muted, font=("Segoe UI", 9)).pack(side="right")

        ax = tk.Frame(self, bg=self.panel); ax.pack(fill="x", padx=12)
        tk.Label(ax, text="ось X:", bg=self.panel, fg=self.muted,
                 font=("Segoe UI", 9)).pack(side="left")
        self.cb_x = ttk.Combobox(ax, values=self.vs, width=8, state="readonly")
        self.cb_x.set(self.xv); self.cb_x.pack(side="left", padx=4)
        tk.Label(ax, text="ось Y:", bg=self.panel, fg=self.muted,
                 font=("Segoe UI", 9)).pack(side="left", padx=(12, 0))
        self.cb_y = ttk.Combobox(ax, values=self.vs, width=8, state="readonly")
        self.cb_y.set(self.yv); self.cb_y.pack(side="left", padx=4)
        self.cb_x.bind("<<ComboboxSelected>>", self._axes)
        self.cb_y.bind("<<ComboboxSelected>>", self._axes)

        self.par_frame = tk.Frame(self, bg=self.panel)
        self.par_frame.pack(fill="x", padx=12, pady=4)
        self._build_params()

        modes = tk.Frame(self, bg=self.panel); modes.pack(fill="x", padx=12, pady=4)
        for nm, md in (("🎲 Поверхность", "surface"), ("🗺 Контуры", "contour"),
                       ("➤ Векторы", "vector")):
            b = tk.Label(modes, text=nm, padx=14, pady=7, cursor="hand2",
                         bg=self.accent if md == mode else self.grid,
                         fg="#08111F" if md == mode else self.muted,
                         font=("Segoe UI", 9, "bold"))
            b.pack(side="left", padx=3)
            b.bind("<Button-1>", lambda e, m=md: self._switch(m))

        self.cv = tk.Canvas(self, bg=self.bg, highlightthickness=0)
        self.cv.pack(fill="both", expand=True, padx=12, pady=8)

        ctl = tk.Frame(self, bg=self.panel); ctl.pack(fill="x", padx=12, pady=(0, 10))
        for lbl, var, lo, hi, res in (("область ±", self.R, 1, 20, .5),
                                      ("сетка", self.N, 8, 70, 2),
                                      ("высота z", self.HS, .2, 3, .1),
                                      ("уровней", self.LV, 3, 30, 1)):
            c = tk.Frame(ctl, bg=self.panel); c.pack(side="left", expand=True, fill="x", padx=6)
            tk.Label(c, text=lbl, bg=self.panel, fg=self.muted,
                     font=("Segoe UI", 8)).pack(anchor="w")
            tk.Scale(c, from_=lo, to=hi, resolution=res, orient="horizontal", variable=var,
                     bg=self.grid, troughcolor=self.bg, activebackground=self.accent,
                     highlightthickness=0, bd=0, width=8, sliderlength=16,
                     command=lambda v: self.redraw()).pack(fill="x")
        tk.Checkbutton(ctl, text="каркас", variable=self.wire, command=self.redraw,
                       bg=self.panel, fg=self.muted, selectcolor=self.grid,
                       activebackground=self.panel, font=("Segoe UI", 8)).pack(side="left", padx=8)
        tk.Button(ctl, text="⟲ камера", command=self._reset_cam, bg=self.grid, fg=self.text,
                  relief="flat", padx=10, pady=4, cursor="hand2").pack(side="left")

        self.cv.bind("<Configure>", lambda e: self.redraw())
        self.cv.bind("<ButtonPress-1>", self._down)
        self.cv.bind("<B1-Motion>", self._move)
        self.cv.bind("<MouseWheel>", self._wheel)
        self.cv.bind("<Button-4>", self._wheel)
        self.cv.bind("<Button-5>", self._wheel)
        self.after(120, self.redraw)

    def _build_params(self):
        for w in self.par_frame.winfo_children():
            w.destroy()
        self._pvars = {}
        if not self.params:
            return
        tk.Label(self.par_frame, text="параметры:", bg=self.panel, fg=self.muted,
                 font=("Segoe UI", 8)).pack(side="left")
        for k, v in self.params.items():
            var = tk.DoubleVar(value=v)
            self._pvars[k] = var
            tk.Label(self.par_frame, text=k, bg=self.panel, fg=self.accent,
                     font=("Consolas", 10, "bold")).pack(side="left", padx=(10, 2))
            tk.Scale(self.par_frame, from_=-10, to=10, resolution=.1, orient="horizontal",
                     variable=var, length=110, bg=self.grid, troughcolor=self.bg,
                     activebackground=self.accent, highlightthickness=0, bd=0, width=7,
                     sliderlength=14, command=lambda e: self.redraw()).pack(side="left")

    def _axes(self, _=None):
        x, y = self.cb_x.get(), self.cb_y.get()
        if x == y:
            messagebox.showwarning("Оси", "Выберите разные переменные", parent=self)
            self.cb_x.set(self.xv); self.cb_y.set(self.yv); return
        self.xv, self.yv = x, y
        self.params = {v: self._pvars[v].get() if v in self._pvars else 1.0
                       for v in self.vs if v not in (x, y)}
        self._build_params()
        self.redraw()

    def _switch(self, m):
        self.mode = m
        self.destroy()
        FieldWindow(self.app, m)

    def _reset_cam(self):
        self.az, self.el, self.zoom = 0.7, 0.55, 1.0
        self.redraw()

    def _down(self, e): self._drag = (e.x, e.y, self.az, self.el)

    def _move(self, e):
        if not self._drag or self.mode != "surface":
            return
        sx, sy, az, el = self._drag
        self.az = az + (e.x - sx) * .01
        self.el = max(-1.4, min(1.4, el + (e.y - sy) * .008))
        self.redraw()

    def _wheel(self, e):
        k = 1.12 if (getattr(e, "delta", 0) > 0 or e.num == 4) else .89
        self.zoom = max(.3, min(4.0, self.zoom * k))
        self.redraw()

    def f2(self, x, y):
        env = {k: v.get() for k, v in self._pvars.items()}
        env[self.xv] = x
        env[self.yv] = y
        return self.fn_raw(env)

    def color(self, u):
        u = max(0.0, min(1.0, u))
        k = u * (len(self.ramp) - 1)
        i = int(k)
        return mix(self.ramp[i], self.ramp[min(len(self.ramp) - 1, i + 1)], k - i)

    def redraw(self):
        if self._job:
            return
        self._job = self.after_idle(self._draw)

    def _draw(self):
        self._job = None
        cv = self.cv
        cv.delete("all")
        W, H = cv.winfo_width(), cv.winfo_height()
        if W < 60 or H < 60:
            return
        R = float(self.R.get())
        N = max(6, min(70, int(self.N.get())))
        xs = [-R + 2 * R * i / N for i in range(N + 1)]
        Z = [[safe(self.f2, x, y) for y in xs] for x in xs]
        flat = [v for row in Z for v in row if not math.isnan(v)]
        if not flat:
            cv.create_text(W / 2, H / 2, text="f не определена в этой области",
                           fill=self.muted, font=("Segoe UI", 12))
            return
        zmin, zmax = min(flat), max(flat)
        zr = max(1e-9, zmax - zmin)

        if self.mode == "surface":
            sc = min(W, H) * .34 * self.zoom / R
            hs = float(self.HS.get()) * min(W, H) * .22 / zr
            ca, sa = math.cos(self.az), math.sin(self.az)
            ce, se = math.cos(self.el), math.sin(self.el)
            zmid = (zmin + zmax) / 2

            def proj(x, y, z):
                X = x * ca - y * sa
                Y = x * sa + y * ca
                return (W / 2 + X * sc, H / 2 - Y * se * sc - (z - zmid) * hs, Y * ce)

            quads = []
            for i in range(N):
                for j in range(N):
                    z4 = [Z[i][j], Z[i + 1][j], Z[i + 1][j + 1], Z[i][j + 1]]
                    if any(math.isnan(v) for v in z4):
                        continue
                    p3 = [proj(xs[i], xs[j], z4[0]), proj(xs[i + 1], xs[j], z4[1]),
                          proj(xs[i + 1], xs[j + 1], z4[2]), proj(xs[i], xs[j + 1], z4[3])]
                    quads.append((sum(q[2] for q in p3) / 4, p3, sum(z4) / 4))
            quads.sort(key=lambda q: q[0])
            for _d, p3, zm in quads:
                col = self.color((zm - zmin) / zr)
                pts = [c for q in p3 for c in q[:2]]
                cv.create_polygon(pts, fill=mix(self.bg, col, .80),
                                  outline=self.bg if self.wire.get() else mix(self.bg, col, .95))
            cv.create_text(14, 14, anchor="w", fill=self.text, font=("Consolas", 10),
                           text="z = f(%s, %s)   ·   перетаскивание — вращение, колесо — зум"
                                % (self.xv, self.yv))

        elif self.mode == "contour":
            cell = min(W, H) * .82 / N
            ox, oy = (W - cell * N) / 2, (H - cell * N) / 2
            for i in range(N):
                for j in range(N):
                    v = Z[i][j]
                    if math.isnan(v):
                        continue
                    cv.create_rectangle(ox + i * cell, oy + j * cell,
                                        ox + (i + 1) * cell + 1, oy + (j + 1) * cell + 1,
                                        fill=mix(self.bg, self.color((v - zmin) / zr), .42),
                                        outline="")
            L = max(3, int(self.LV.get()))
            for li in range(1, L):
                lev = zmin + zr * li / L
                col = self.color(li / L)
                for i in range(N):
                    for j in range(N):
                        cn = [(xs[i], xs[j], Z[i][j]), (xs[i + 1], xs[j], Z[i + 1][j]),
                              (xs[i + 1], xs[j + 1], Z[i + 1][j + 1]),
                              (xs[i], xs[j + 1], Z[i][j + 1])]
                        if any(math.isnan(c[2]) for c in cn):
                            continue
                        hits = []
                        for k in range(4):
                            A, B = cn[k], cn[(k + 1) % 4]
                            if (A[2] - lev) * (B[2] - lev) < 0:
                                t = (lev - A[2]) / (B[2] - A[2])
                                hx = A[0] + (B[0] - A[0]) * t
                                hy = A[1] + (B[1] - A[1]) * t
                                hits.append((ox + (hx + R) / (2 * R) * cell * N,
                                             oy + (hy + R) / (2 * R) * cell * N))
                        if len(hits) >= 2:
                            cv.create_line(*hits[0], *hits[1], fill=col, width=2)
                        if len(hits) == 4:
                            cv.create_line(*hits[2], *hits[3], fill=col, width=2)
            cv.create_text(14, 14, anchor="w", fill=self.text, font=("Consolas", 10),
                           text="уровни z: %.3g … %.3g   ·   %d линий" % (zmin, zmax, L))

        else:
            cell = min(W, H) * .82 / N
            ox, oy = (W - cell * N) / 2, (H - cell * N) / 2
            V, mags = {}, []
            h = 1e-3
            for i in range(N + 1):
                for j in range(N + 1):
                    x, y = xs[i], xs[j]
                    gx = (safe(self.f2, x + h, y) - safe(self.f2, x - h, y)) / (2 * h)
                    gy = (safe(self.f2, x, y + h) - safe(self.f2, x, y - h)) / (2 * h)
                    if math.isfinite(gx) and math.isfinite(gy):
                        m = math.hypot(gx, gy)
                        V[(i, j)] = (gx, gy, m)
                        mags.append(m)
            if not mags:
                return
            mm = max(mags) or 1.0
            step = max(1, N // 22)
            for (i, j), (gx, gy, m) in V.items():
                if i % step or j % step:
                    continue
                X, Y = ox + i * cell, oy + j * cell
                ln = cell * step * .42 * (.35 + .65 * m / mm)
                ux, uy = gx / (m or 1), gy / (m or 1)
                cv.create_line(X, Y, X + ux * ln, Y + uy * ln,
                               fill=self.color(m / mm), width=2,
                               arrow="last", arrowshape=(7, 9, 3))
            cv.create_text(14, 14, anchor="w", fill=self.text, font=("Consolas", 10),
                           text="∇f = (∂f/∂%s, ∂f/∂%s)   ·   max|∇f| = %.3g"
                                % (self.xv, self.yv, mm))


# ─────────────────────────── установка ───────────────────────────
def install(cls):
    def _open(app, mode):
        try:
            FieldWindow(app, mode)
        except ValueError as ex:
            messagebox.showinfo("Нужны две переменные",
                "%s\n\nВведите, например:\n"
                "x**2 + y**2 - 4\nsin(x)*cos(y)\nalpha*x**2 + beta*y**2" % ex)
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex))

    cls.show_3d_graph = lambda self: _open(self, "surface")
    cls.show_contour_plot = lambda self: _open(self, "contour")
    cls.show_vector_field = lambda self: _open(self, "vector")
    cls.nm_compile_expr = staticmethod(compile_expr)

    _orig_init = cls.__init__

    def __init__(self, root):
        _orig_init(self, root)
        try:
            have = {it.get("name") for it in self.library}
            added = 0
            for nm, eq, a, b in PRESETS_3D:
                if nm not in have:
                    self.library.append({"name": nm, "eq": eq, "a": str(a), "b": str(b)})
                    added += 1
            if added:
                self.save_library_to_file()
                self.refresh_library_combo()
        except Exception:
            pass
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            for txt, md, bg, fg in (("🎲 Поверхность", "surface", "#dbeafe", "#1e40af"),
                                    ("🗺 Контуры", "contour", "#e0e7ff", "#3730a3"),
                                    ("➤ Векторы", "vector", "#dcfce7", "#166534")):
                tk.Button(inner, text=txt, command=lambda m=md: _open(self, m),
                          bg=bg, fg=fg, font=("Segoe UI", 9, "bold"), relief=tk.RAISED,
                          bd=1, cursor="hand2", padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="работает сразу, без расчёта · любые имена переменных",
                     fg="#6b7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass

    cls.__init__ = __init__
    return cls