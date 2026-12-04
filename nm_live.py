# nm_live.py — чистый график без полос + отдельное окно + живой ввод f(x)
import math
import tkinter as tk
from tkinter import ttk

import nm_view as V
V.GP_DARK.setdefault("ok", "#4ADE80")
V.GP_LIGHT.setdefault("ok", "#15803D")
V.GP_DARK.setdefault("elevated", V.GP_DARK["chip"])
V.GP_LIGHT.setdefault("elevated", V.GP_LIGHT["chip"])

def install(cls):
    # ─────────────── настройки по умолчанию (переживают смену темы) ───────────────
    _orig_defaults = V._defaults

    def _defaults(app):
        v = _orig_defaults(app)
        v["fill"].set(False)                      # заливка выключена по умолчанию
        v["fillstyle"] = tk.StringVar(value="градиент")
        v["live"] = tk.BooleanVar(value=True)     # живой ввод
        v["autofit"] = tk.BooleanVar(value=True)  # авто-Y при вводе
        v["band"] = tk.BooleanVar(value=True)     # подсветка [a,b]
        return v
    V._defaults = _defaults

    def _active(self):
        p = getattr(self, "_nm_pop", None)
        if p and p["win"].winfo_exists():
            return p["cv"]
        return self.canvas

    def _sv(self, f, x):
        fn = getattr(self, "safe_eval", None)
        if fn is not None:
            try:
                r = fn(f, x)
                if isinstance(r, float) and math.isnan(r):
                    return math.nan
                if isinstance(r, (int, float)) and math.isfinite(r):
                    return float(r)
            except Exception:
                pass
        try:
            y = f(x)
            if isinstance(y, complex):
                return math.nan
            y = float(y)
            return y if math.isfinite(y) else math.nan
        except Exception:
            return math.nan

    # ─────────────────────────────── рендер ───────────────────────────────
    def _nm_render(self, anim_data=None):
        cv = _active(self)
        P = V.gpal(self.theme)
        v = self.nm_v
        cv.delete("all")
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 60 or h < 60:
            return
        G = self._geom(w, h)
        ry = G["y1"] - G["y0"]

        # фон — мягкий вертикальный градиент
        for i in range(20):
            t = i / 19.0
            cv.create_rectangle(0, int(h * t), w, int(h * (t + 1 / 20)) + 2,
                                fill=V.mix(P["bg"], P["deep"], .5 * t), outline="")

        f = getattr(self, "last_f", None)

        # сетка
        if v["grid"].get():
            sx = V.nice_step(G["x1"] - G["x0"])
            sy = V.nice_step(G["y1"] - G["y0"])
            gx = math.floor(G["x0"] / sx) * sx
            guard = 0
            while gx <= G["x1"] + sx and guard < 300:
                guard += 1
                X = G["px"](gx)
                if 0 <= X <= w:
                    zero = abs(gx) < sx * 1e-6
                    cv.create_line(X, 0, X, h, fill=P["grid2"] if zero else P["grid"])
                    if v["labels"].get() and not zero:
                        cv.create_text(X + 4, min(h - 9, max(11, G["py"](0) + 13)),
                                       text=V.fmt(gx), anchor="w", fill=P["dim"],
                                       font=("Consolas", 8))
                gx += sx
            gy = math.floor(G["y0"] / sy) * sy
            guard = 0
            while gy <= G["y1"] + sy and guard < 300:
                guard += 1
                Y = G["py"](gy)
                if 0 <= Y <= h:
                    zero = abs(gy) < sy * 1e-6
                    cv.create_line(0, Y, w, Y, fill=P["grid2"] if zero else P["grid"])
                    if v["labels"].get() and not zero:
                        cv.create_text(max(30, min(w - 6, G["px"](0) - 7)), Y,
                                       text=V.fmt(gy), anchor="e", fill=P["dim"],
                                       font=("Consolas", 8))
                gy += sy

        Y0, X0 = G["py"](0), G["px"](0)
        if 0 <= Y0 <= h:
            cv.create_line(0, Y0, w, Y0, fill=P["axis"], width=1)
        if 0 <= X0 <= w:
            cv.create_line(X0, 0, X0, h, fill=P["axis"], width=1)

        # интервал [a,b] — очень деликатно, без плотных полос
        if v["band"].get():
            try:
                a = float(self.a_entry.get().replace(",", "."))
                b = float(self.b_entry.get().replace(",", "."))
                xa, xb = G["px"](a), G["px"](b)
                if xb > xa and xb > 0 and xa < w:
                    cv.create_rectangle(max(0, xa), 0, min(w, xb), h,
                                        fill=V.mix(P["bg"], P["band"], .07), outline="")
                for X in (xa, xb):
                    if 0 <= X <= w:
                        cv.create_line(X, 0, X, h, fill=V.mix(P["bg"], P["band"], .55),
                                       dash=(2, 6), width=1)
            except Exception:
                pass

        if not f:
            cv.create_text(w / 2, h / 2, fill=P["dim"], font=("Segoe UI", 13),
                           text="Введите f(x) — график появится сразу")
            return

        n = max(240, min(3000, int(w * 1.7 * v["dens"].get())))
        segs = self._series(f, G, n)
        base = max(0.0, min(float(h), Y0))
        lw = float(v["lw"].get())
        gl = int(v["glow"].get())

        # ЗАЛИВКА: один полигон или градиент по 1px-колонкам — без полос
        if v["fill"].get():
            style = v["fillstyle"].get()
            if style == "плоская":
                for seg in segs:
                    poly = [c for p in seg for c in p[:2]]
                    poly += [seg[-1][0], base, seg[0][0], base]
                    cv.create_polygon(poly, fill=V.mix(P["bg"], P["fill"], .20),
                                      outline="")
            else:
                for seg in segs:
                    x0 = int(max(0, math.floor(seg[0][0])))
                    x1 = int(min(w, math.ceil(seg[-1][0])))
                    for px in range(x0, x1 + 1):
                        y = _sv(self, f, G["mx"](px))
                        if math.isnan(y):
                            continue
                        Y = G["py"](max(G["y0"] - ry, min(G["y1"] + ry, y)))
                        t = min(1.0, abs(Y - base) / max(1.0, h * .6))
                        cv.create_line(px, Y, px, base,
                                       fill=V.mix(P["bg"], P["fill"], .05 + .32 * t),
                                       width=1)

        # кривая со свечением
        for seg in segs:
            flat = [c for p in seg for c in p[:2]]
            for i in range(gl, 0, -1):
                t = i / (gl + 1.0)
                cv.create_line(flat, fill=V.mix(P["bg"], P["glow"], .10 + .34 * (1 - t)),
                               width=lw + i * 2.7, capstyle="round", joinstyle="round")
            cv.create_line(flat, fill=P["curve"], width=lw,
                           capstyle="round", joinstyle="round")

        # дополнительные формулы
        for k, ex in enumerate(getattr(self, "extra_equations", []) or []):
            if not ex.get("visible", True):
                continue
            fn = ex.get("func")
            if not fn:
                continue
            col = P["extra"][k % len(P["extra"])]
            mv = dict(getattr(self, "multi_vars", {}) or {})

            def fx(x, fn=fn, mv=mv):
                e = dict(mv)
                e["x"] = x
                return fn(e)
            for seg in self._series(fx, G, min(n, 1000)):
                cv.create_line([c for p in seg for c in p[:2]],
                               fill=col, width=1.8, dash=(7, 4))

        # экстремумы
        if v["ext"].get() and not anim_data:
            try:
                exs = self.find_extrema(f, G["x0"], G["x1"])
            except Exception:
                exs = []
            for item in exs or []:
                try:
                    x, y = item[0], item[1]
                except Exception:
                    continue
                kind = item[2] if len(item) > 2 else ""
                if not (G["x0"] <= x <= G["x1"] and G["y0"] <= y <= G["y1"]):
                    continue
                X, Y = G["px"](x), G["py"](y)
                cv.create_polygon(X, Y - 6, X + 6, Y, X, Y + 6, X - 6, Y,
                                  fill=P["ext"], outline=P["bg"])
                if kind:
                    cv.create_text(X, Y - 14, text=str(kind), fill=P["ext"],
                                   font=("Segoe UI", 7, "bold"))

        # корни
        if v["roots"].get():
            for r in getattr(self, "all_roots", []) or []:
                try:
                    r = float(r)
                except Exception:
                    continue
                if not (G["x0"] <= r <= G["x1"]):
                    continue
                X, Y = G["px"](r), G["py"](0)
                cv.create_oval(X - 11, Y - 11, X + 11, Y + 11,
                               fill=V.mix(P["bg"], P["root"], .28), outline="")
                cv.create_oval(X - 6.5, Y - 6.5, X + 6.5, Y + 6.5,
                               fill=P["root"], outline="")
                cv.create_oval(X - 2.5, Y - 2.5, X + 2.5, Y + 2.5,
                               fill=P["bg"], outline="")
                cv.create_text(X, Y + 21, text=V.fmt(r), fill=P["root"],
                               font=("Consolas", 8, "bold"))

        # анимация
        if anim_data:
            m = anim_data.get("method")
            try:
                if m in ("bisection", "brent"):
                    xa, xb, xc = (G["px"](anim_data["ca"]), G["px"](anim_data["cb"]),
                                  G["px"](anim_data["cc"]))
                    cv.create_rectangle(xa, 0, xb, h,
                                        fill=V.mix(P["bg"], P["curve"], .14), outline="")
                    cv.create_line(xc, 0, xc, h, fill=P["danger"], width=2, dash=(5, 3))
                elif m in ("newton", "secant", "chord"):
                    xp, xn = anim_data["x_prev"], anim_data["x_new"]
                    yp = _sv(self, f, xp)
                    if not math.isnan(yp):
                        cv.create_line(G["px"](xp), G["py"](yp), G["px"](xn), G["py"](0),
                                       fill=P["danger"], width=2, dash=(5, 3))
                        cv.create_oval(G["px"](xn) - 5, G["py"](0) - 5,
                                       G["px"](xn) + 5, G["py"](0) + 5,
                                       fill=P["root"], outline=P["bg"])
            except Exception:
                pass

        eq = "f(x) = " + self.eq_entry.get()
        tw = min(w - 24, 9 + 7.1 * len(eq))
        cv.create_rectangle(12, 11, 12 + tw, 36, fill=P["chip"], outline=P["grid2"])
        cv.create_text(19, 23, text=eq, anchor="w", fill=P["text"], font=("Consolas", 10))
        mv = getattr(self, "multi_vars", {}) or {}
        if mv:
            cv.create_text(w - 12, 23, anchor="e", fill=P["ext"], font=("Consolas", 9),
                           text="  ".join("%s=%g" % (k, val) for k, val in mv.items()))

    # ─────────────────────── взаимодействие с активным холстом ───────────────────────
    def on_zoom(self, e):
        if not getattr(self, "last_f", None):
            return
        try:
            self.stats.data["graph_zoomed"] = True
        except Exception:
            pass
        cv = _active(self)
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 10 or h < 10:
            return
        k = 0.84 if (getattr(e, "delta", 0) > 0 or e.num == 4) else 1.19
        G = self._geom(w, h)
        cx, cy = G["mx"](e.x), G["my"](e.y)
        x0, x1, y0, y1 = self.view
        nx = [cx + (x0 - cx) * k, cx + (x1 - cx) * k]
        ny = [cy + (y0 - cy) * k, cy + (y1 - cy) * k]
        if not (1e-9 < nx[1] - nx[0] < 1e9 and 1e-9 < ny[1] - ny[0] < 1e9):
            return
        self.view = nx + ny
        self._nm_push_view()
        self._nm_schedule()

    def on_drag_start(self, e):
        self.drag_start_x, self.drag_start_y = e.x, e.y
        self.drag_start_view = tuple(self._nm_sync_view())
        _active(self).configure(cursor="fleur")

    def on_drag_motion(self, e):
        if not getattr(self, "last_f", None) or self.drag_start_view is None:
            return
        cv = _active(self)
        w, h = cv.winfo_width(), cv.winfo_height()
        vx1, vx2, vy1, vy2 = self.drag_start_view
        dx = (e.x - self.drag_start_x) / max(1, w) * (vx2 - vx1)
        dy = (e.y - self.drag_start_y) / max(1, h) * (vy2 - vy1)
        self.view = [vx1 - dx, vx2 - dx, vy1 + dy, vy2 + dy]
        self._nm_push_view()
        self._nm_schedule()

    def on_drag_end(self, e):
        if self.drag_start_view:
            try:
                self.save_view_to_history()
            except Exception:
                pass
        self.drag_start_view = None
        try:
            _active(self).configure(cursor="crosshair")
        except Exception:
            pass

    def on_mouse_move(self, e):
        cv = _active(self)
        cv.delete("nmhover")
        f = getattr(self, "last_f", None)
        if not f:
            return
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 10 or h < 10:
            return
        P = V.gpal(self.theme)
        G = self._geom(w, h)
        x = G["mx"](e.x)
        y = _sv(self, f, x)
        cv.create_line(e.x, 0, e.x, h, fill=V.mix(P["bg"], P["curve"], .45),
                       dash=(2, 3), tags="nmhover")
        if not math.isnan(y):
            Y = G["py"](y)
            if -40 <= Y <= h + 40:
                cv.create_oval(e.x - 4.5, Y - 4.5, e.x + 4.5, Y + 4.5,
                               fill=P["curve"], outline=P["bg"], tags="nmhover")
                s = "x %.5f   f(x) %.6g" % (x, y)
                bx = min(w - 172, max(6, e.x + 12))
                by = min(h - 26, max(6, Y - 28))
                cv.create_rectangle(bx, by, bx + 168, by + 22, fill=P["chip"],
                                    outline=P["curve"], tags="nmhover")
                cv.create_text(bx + 8, by + 11, text=s, anchor="w", fill=P["text"],
                               font=("Consolas", 8), tags="nmhover")
            try:
                self.coord_label.config(
                    text="x: %.4f   y: %.4f   f(x): %.6g" % (x, G["my"](e.y), y))
            except Exception:
                pass

    def _center_at(self, px, py):
        cv = _active(self)
        G = self._geom(max(1, cv.winfo_width()), max(1, cv.winfo_height()))
        cx, cy = G["mx"](px), G["my"](py)
        dx = (self.view[1] - self.view[0]) / 2
        dy = (self.view[3] - self.view[2]) / 2
        self.view = [cx - dx, cx + dx, cy - dy, cy + dy]
        self._nm_push_view()
        self._nm_schedule()

    def on_canvas_double_click(self, e):
        f = getattr(self, "last_f", None)
        if not f:
            return
        cv = _active(self)
        G = self._geom(max(1, cv.winfo_width()), max(1, cv.winfo_height()))
        x = G["mx"](e.x)
        y = _sv(self, f, x)
        if math.isnan(y):
            return
        P = V.gpal(self.theme)
        X, Y = G["px"](x), G["py"](y)
        cv.create_oval(X - 6, Y - 6, X + 6, Y + 6, outline=P["danger"], width=2)
        cv.create_text(X + 10, Y - 12, anchor="w", fill=P["danger"],
                       text="(%.4f; %.4f)" % (x, y), font=("Consolas", 8, "bold"))

    def _nm_zoom_btn(self, k):
        cv = _active(self)
        w, h = cv.winfo_width(), cv.winfo_height()
        G = self._geom(max(1, w), max(1, h))
        cx, cy = G["mx"](w / 2), G["my"](h / 2)
        x0, x1, y0, y1 = self._nm_sync_view()
        self.view = [cx + (x0 - cx) * k, cx + (x1 - cx) * k,
                     cy + (y0 - cy) * k, cy + (y1 - cy) * k]
        self._nm_push_view()
        self._nm_schedule()

    def on_right_click(self, e):
        P = V.gpal(self.theme)
        m = tk.Menu(self.root, tearoff=0, bg=P["surface"], fg=P["text"],
                    activebackground=P["curve"], activeforeground=P["bg"],
                    font=("Segoe UI", 9))
        m.add_command(label="⤢ Вписать", command=lambda: (self._nm_fit(), self._nm_schedule()))
        m.add_command(label="⟲ Сбросить вид", command=self._nm_reset)
        m.add_command(label="📍 Центрировать здесь", command=lambda: self._center_at(e.x, e.y))
        m.add_separator()
        popped = bool(getattr(self, "_nm_pop", None))
        m.add_command(label="⧈ Вернуть в панель" if popped else "⧉ Открыть в окне",
                      command=self.nm_toggle_window)
        m.add_separator()
        m.add_command(label="🖼 PNG", command=self.save_graph_png)
        m.add_command(label="🎨 SVG", command=self.export_svg)
        m.tk_popup(e.x_root, e.y_root)

    # ───────────────────────── живой ввод f(x) ─────────────────────────
    def _nm_fit_y(self):
        f = getattr(self, "last_f", None)
        if not f:
            return
        x0, x1 = self._nm_sync_view()[:2]
        ys = []
        for i in range(401):
            y = _sv(self, f, x0 + (x1 - x0) * i / 400)
            if not math.isnan(y):
                ys.append(y)
        if not ys:
            return
        ys.sort()
        k = int(len(ys) * 0.02)
        lo, hi = ys[k], ys[len(ys) - 1 - k]
        span = max(1e-9, hi - lo)
        lo -= span * .18
        hi += span * .18
        if lo > 0:
            lo = -span * .14
        if hi < 0:
            hi = span * .14
        self.view = [x0, x1, lo, hi]
        self._nm_push_view()

    def _nm_on_type(self, e=None):
        if e is not None and e.keysym in ("Return", "KP_Enter", "Escape"):
            return
        if not self.nm_v["live"].get():
            return
        if getattr(self, "_nm_type_job", None):
            try:
                self.root.after_cancel(self._nm_type_job)
            except Exception:
                pass
        self._nm_type_job = self.root.after(170, self._nm_apply_live)

    def _nm_apply_live(self):
        self._nm_type_job = None
        src = self.eq_entry.get()
        if src == getattr(self, "_nm_live_src", None):
            return
        P = V.gpal(self.theme)
        try:
            fp, vs = self.parse_equation(src)
        except Exception as ex:
            self._nm_live_hint("✕ " + str(ex), P["danger"])
            return
        mv = dict(getattr(self, "multi_vars", {}) or {})
        for name in vs:
            if name != "x":
                mv.setdefault(name, 1.0)
        self.multi_vars = mv

        def f(x, fp=fp, mv=mv):
            env = dict(mv)
            env["x"] = x
            return fp(env)

        try:
            x0, x1 = self._nm_sync_view()[:2]
            f((x0 + x1) / 2.0)
        except Exception:
            pass

        self._nm_live_src = src
        self.last_f = f
        self.all_roots = []
        self.nm_info = {}
        extra = [n for n in vs if n != "x"]
        self._nm_live_hint(("✓ " + ", ".join(vs)) if not extra
                           else ("✓ x · параметры: " + ", ".join(extra)), P["ok"])
        if self.nm_v["autofit"].get():
            self._nm_fit_y()
        self._nm_schedule()
        p = getattr(self, "_nm_pop", None)
        if p and p["win"].winfo_exists():
            try:
                p["eq"].configure(text="f(x) = " + src)
            except Exception:
                pass

    def _nm_live_hint(self, text, color):
        try:
            self.eq_entry.configure(highlightbackground=color, highlightcolor=color)
        except Exception:
            pass
        lab = getattr(self, "_nm_hint", None)
        if lab is not None and lab.winfo_exists():
            try:
                lab.configure(text=text[:46], fg=color)
            except Exception:
                pass

    # ─────────────────────── отдельное окно графика ───────────────────────
    def _nm_park_main(self):
        P = V.gpal(self.theme)
        self.canvas.delete("all")
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w > 60 and h > 40:
            self.canvas.create_text(w / 2, h / 2 - 12, fill=P["muted"],
                                    font=("Segoe UI", 12),
                                    text="График открыт в отдельном окне")
            self.canvas.create_text(w / 2, h / 2 + 14, fill=P["dim"],
                                    font=("Segoe UI", 9),
                                    text="ПКМ здесь или кнопка «⧈ В панель» — вернуть")

    def nm_toggle_window(self):
        p = getattr(self, "_nm_pop", None)
        if p and p["win"].winfo_exists():
            self._nm_close_pop()
            return
        P = V.gpal(self.theme)
        win = tk.Toplevel(self.root)
        win.title("📈 График — " + self.eq_entry.get()[:40])
        win.geometry("1180x760")
        win.minsize(760, 480)
        win.configure(bg=P["surface"])
        try:
            win.iconphoto(True, self.root.iconphoto(True))
        except Exception:
            pass

        top = tk.Frame(win, bg=P["surface"])
        top.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(top, text="f(x) =", bg=P["surface"], fg=P["muted"],
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        ent = tk.Entry(top, bg=P["elevated"] if "elevated" in P else P["chip"],
                       fg=P["text"], insertbackground=P["curve"], relief="flat",
                       font=("Consolas", 12), highlightthickness=1,
                       highlightbackground=P["grid2"], highlightcolor=P["curve"])
        ent.pack(side="left", fill="x", expand=True, padx=8, ipady=6)
        ent.insert(0, self.eq_entry.get())

        def from_pop(_=None):
            self.eq_entry.delete(0, "end")
            self.eq_entry.insert(0, ent.get())
            self._nm_on_type()
        ent.bind("<KeyRelease>", from_pop)
        ent.bind("<Return>", lambda e: (from_pop(), self.solve()))

        eqlab = tk.Label(win, text="f(x) = " + self.eq_entry.get(), bg=P["surface"],
                         fg=P["dim"], font=("Consolas", 8))
        eqlab.pack(anchor="w", padx=14)

        body = tk.Frame(win, bg=P["surface"])
        body.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        rail = V.Rail(body, P, 236)
        rail.pack(side="left", fill="y", padx=(0, 8))
        cv = tk.Canvas(body, bg=P["bg"], highlightthickness=0, cursor="crosshair")
        cv.pack(side="left", fill="both", expand=True)

        self._nm_pop = {"win": win, "cv": cv, "rail": rail, "eq": eqlab, "ent": ent}
        self._nm_build_controls(rail.inner, P, compact=True)

        cv.bind("<Configure>", lambda e: self._nm_schedule())
        cv.bind("<MouseWheel>", self.on_zoom)
        cv.bind("<Button-4>", self.on_zoom)
        cv.bind("<Button-5>", self.on_zoom)
        cv.bind("<ButtonPress-1>", self.on_drag_start)
        cv.bind("<B1-Motion>", self.on_drag_motion)
        cv.bind("<ButtonRelease-1>", self.on_drag_end)
        cv.bind("<Motion>", self.on_mouse_move)
        cv.bind("<Button-3>", self.on_right_click)
        cv.bind("<Double-Button-1>", self.on_canvas_double_click)
        cv.bind("<Leave>", lambda e: cv.delete("nmhover"))
        win.protocol("WM_DELETE_WINDOW", self._nm_close_pop)
        win.bind("<Escape>", lambda e: self._nm_close_pop())
        self._nm_park_main()
        self._nm_schedule()
        self.status_var.set("График в отдельном окне · Esc — вернуть")

    def _nm_close_pop(self):
        p = getattr(self, "_nm_pop", None)
        if not p:
            return
        try:
            p["rail"].detach()
        except Exception:
            pass
        try:
            p["win"].destroy()
        except Exception:
            pass
        self._nm_pop = None
        self._nm_schedule()
        self.status_var.set("График возвращён в панель")

    # ─────────────────── общая панель управления (панель + окно) ───────────────────
    def _nm_build_controls(self, host, P, compact=False):
        v = self.nm_v

        def sec(t):
            fr = tk.Frame(host, bg=P["surface"])
            fr.pack(fill="x", padx=10, pady=(10, 4))
            tk.Frame(fr, bg=P["curve"], width=3, height=12).pack(side="left", padx=(0, 7))
            tk.Label(fr, text=t.upper(), bg=P["surface"], fg=P["text"],
                     font=("Segoe UI", 8, "bold")).pack(side="left")
            tk.Frame(host, bg=P["grid2"], height=1).pack(fill="x", padx=10, pady=(2, 6))

        def slider(title, var, lo, hi, res, fmts="{:.1f}", after=None):
            row = tk.Frame(host, bg=P["surface"])
            row.pack(fill="x", padx=10, pady=(0, 7))
            top = tk.Frame(row, bg=P["surface"])
            top.pack(fill="x")
            tk.Label(top, text=title, bg=P["surface"], fg=P["muted"],
                     font=("Segoe UI", 8)).pack(side="left")
            lab = tk.Label(top, text=fmts.format(var.get()), bg=P["surface"],
                           fg=P["curve"], font=("Consolas", 8, "bold"))
            lab.pack(side="right")

            def cb(val):
                try:
                    lab.configure(text=fmts.format(float(val)))
                except Exception:
                    pass
                if after:
                    after()
                self._nm_schedule()
            tk.Scale(row, from_=lo, to=hi, resolution=res, orient="horizontal",
                     variable=var, showvalue=False, bg=P["grid2"], troughcolor=P["bg"],
                     activebackground=P["curve"], highlightthickness=0, bd=0,
                     sliderrelief="flat", width=9, sliderlength=18,
                     command=cb).pack(fill="x", pady=(2, 0))

        def toggle(title, var, after=None):
            row = tk.Frame(host, bg=P["surface"])
            row.pack(fill="x", padx=10, pady=(0, 5))
            tk.Label(row, text=title, bg=P["surface"], fg=P["muted"],
                     font=("Segoe UI", 8)).pack(side="left")
            box = tk.Canvas(row, width=40, height=20, bg=P["surface"],
                            highlightthickness=0, cursor="hand2")
            box.pack(side="right")

            def paint():
                box.delete("all")
                on = bool(var.get())
                tr = P["curve"] if on else V.mix(P["grid2"], P["bg"], .35)
                box.create_oval(1, 1, 19, 19, fill=tr, outline="")
                box.create_oval(21, 1, 39, 19, fill=tr, outline="")
                box.create_rectangle(10, 1, 30, 19, fill=tr, outline="")
                cx = 30 if on else 10
                box.create_oval(cx - 6, 4, cx + 6, 16,
                                fill=P["bg"] if on else P["muted"], outline="")

            def hit(_=None):
                var.set(not var.get())
                if var is v["ext"]:
                    try:
                        self.show_extrema.set(var.get())
                    except Exception:
                        pass
                paint()
                if after:
                    after()
                self._nm_schedule()
            box.bind("<Button-1>", hit)
            paint()

        def btn(parent, text, cmd, tone="ghost"):
            bg = P["curve"] if tone == "main" else P["grid2"]
            fg = P["bg"] if tone == "main" else P["text"]
            b = tk.Label(parent, text=text, bg=bg, fg=fg, cursor="hand2",
                         font=("Segoe UI", 8, "bold"), padx=8, pady=6)
            b.bind("<Enter>", lambda e: b.configure(bg=V.mix(bg, P["text"], .16)))
            b.bind("<Leave>", lambda e: b.configure(bg=bg))
            b.bind("<Button-1>", lambda e: cmd())
            return b

        sec("Живой ввод")
        toggle("обновлять при вводе", v["live"])
        toggle("авто-масштаб Y", v["autofit"])
        if not compact:
            self._nm_hint = tk.Label(host, text="✓ график синхронизирован",
                                     bg=P["surface"], fg=P["ok"],
                                     font=("Consolas", 8), anchor="w", wraplength=210)
            self._nm_hint.pack(fill="x", padx=10, pady=(0, 4))

        sec("Кривая")
        slider("толщина", v["lw"], 1.0, 6.0, .2, "{:.1f} px")
        slider("свечение", v["glow"], 0, 8, 1, "{:.0f}")
        slider("плотность выборки", v["dens"], .3, 2.5, .1, "×{:.1f}")
        toggle("заливка под кривой", v["fill"])
        row = tk.Frame(host, bg=P["surface"])
        row.pack(fill="x", padx=10, pady=(0, 7))
        tk.Label(row, text="стиль заливки", bg=P["surface"], fg=P["muted"],
                 font=("Segoe UI", 8)).pack(anchor="w")
        cb = ttk.Combobox(row, textvariable=v["fillstyle"], state="readonly",
                          values=["градиент", "плоская"], font=("Segoe UI", 8))
        cb.pack(fill="x", pady=(3, 0))
        cb.bind("<<ComboboxSelected>>", lambda e: self._nm_schedule())

        sec("Оси и сетка")
        row = tk.Frame(host, bg=P["surface"])
        row.pack(fill="x", padx=10, pady=(0, 7))
        tk.Label(row, text="масштаб Y", bg=P["surface"], fg=P["muted"],
                 font=("Segoe UI", 8)).pack(anchor="w")
        cb = ttk.Combobox(row, textvariable=v["yfit"], state="readonly",
                          values=["Интервал [a,b]", "Весь вид", "Симметричный"],
                          font=("Segoe UI", 8))
        cb.pack(fill="x", pady=(3, 0))
        cb.bind("<<ComboboxSelected>>", lambda e: (self._nm_fit(), self._nm_schedule()))
        toggle("координатная сетка", v["grid"])
        toggle("подписи осей", v["labels"])
        toggle("подсветка [a,b]", v["band"])

        sec("Маркеры")
        toggle("корни", v["roots"])
        toggle("экстремумы", v["ext"])

        sec("Анимация")
        slider("шаг", v["speed"], 60, 1200, 20, "{:.0f} мс")

        sec("Вид")
        g = tk.Frame(host, bg=P["surface"])
        g.pack(fill="x", padx=10, pady=(0, 6))
        btn(g, "⤢ Вписать", lambda: (self._nm_fit(), self._nm_schedule()), "main").pack(
            side="left", expand=True, fill="x", padx=(0, 3))
        btn(g, "⟲ Сброс", self._nm_reset).pack(side="left", expand=True, fill="x")
        g = tk.Frame(host, bg=P["surface"])
        g.pack(fill="x", padx=10, pady=(0, 6))
        btn(g, "− отдалить", lambda: self._nm_zoom_btn(1.25)).pack(
            side="left", expand=True, fill="x", padx=(0, 3))
        btn(g, "+ приблизить", lambda: self._nm_zoom_btn(.8)).pack(
            side="left", expand=True, fill="x")
        g = tk.Frame(host, bg=P["surface"])
        g.pack(fill="x", padx=10, pady=(0, 6))
        popped = bool(getattr(self, "_nm_pop", None))
        btn(g, "⧈ В панель" if popped else "⧉ В окно",
            self.nm_toggle_window, "main").pack(side="left", expand=True, fill="x")
        g = tk.Frame(host, bg=P["surface"])
        g.pack(fill="x", padx=10, pady=(0, 12))
        btn(g, "🖼 PNG", self.save_graph_png).pack(side="left", expand=True,
                                                 fill="x", padx=(0, 3))
        btn(g, "🎨 SVG", self.export_svg).pack(side="left", expand=True, fill="x")
        tk.Frame(host, bg=P["surface"], height=8).pack()

    # ─────────────── встраивание: заменяем рельс nm_view своим ───────────────
    _orig_relayout = cls._nm_relayout

    def _nm_relayout(self):
        _orig_relayout(self)
        P = V.gpal(self.theme)
        rail = getattr(self, "nm_rail", None)
        if rail is None:
            return
        for w in rail.inner.winfo_children():
            w.destroy()
        self._nm_build_controls(rail.inner, P, compact=False)
        try:
            self.eq_entry.configure(highlightthickness=1,
                                    highlightbackground=P["grid2"],
                                    highlightcolor=P["curve"])
        except Exception:
            pass
    cls._nm_relayout = _nm_relayout

    _orig_theme = cls.apply_theme

    def apply_theme(self):
        geo = None
        p = getattr(self, "_nm_pop", None)
        if p and p["win"].winfo_exists():
            geo = p["win"].geometry()
            self._nm_close_pop()
        _orig_theme(self)
        if geo:
            self.nm_toggle_window()
            try:
                self._nm_pop["win"].geometry(geo)
            except Exception:
                pass
    cls.apply_theme = apply_theme

    _orig_init = cls.__init__

    def __init__(self, root):
        self._nm_type_job = None
        self._nm_live_src = None
        self._nm_pop = None
        _orig_init(self, root)
        try:
            self.eq_entry.bind("<KeyRelease>", self._nm_on_type, add="+")
            self.canvas.bind("<Leave>", lambda e: self.canvas.delete("nmhover"), add="+")
            self.root.bind("<Control-g>", lambda e: self.nm_toggle_window())
        except Exception:
            pass
        self._nm_live_src = self.eq_entry.get()
        self._nm_schedule()
    cls.__init__ = __init__

    _orig_close = cls.on_closing

    def on_closing(self):
        try:
            self._nm_close_pop()
        except Exception:
            pass
        return _orig_close(self)
    cls.on_closing = on_closing

    cls._nm_render = _nm_render
    cls.on_zoom = on_zoom
    cls.on_drag_start = on_drag_start
    cls.on_drag_motion = on_drag_motion
    cls.on_drag_end = on_drag_end
    cls.on_mouse_move = on_mouse_move
    cls.on_right_click = on_right_click
    cls._center_at = _center_at
    cls.on_canvas_double_click = on_canvas_double_click
    cls._nm_zoom_btn = _nm_zoom_btn
    cls._nm_fit_y = _nm_fit_y
    cls._nm_on_type = _nm_on_type
    cls._nm_apply_live = _nm_apply_live
    cls._nm_live_hint = _nm_live_hint
    cls._nm_park_main = _nm_park_main
    cls.nm_toggle_window = nm_toggle_window
    cls._nm_close_pop = _nm_close_pop
    cls._nm_build_controls = _nm_build_controls
    return cls