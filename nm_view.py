# nm_view.py — читаемый график: компактная раскладка, рельс управления, новый рендер
import math
import tkinter as tk
from tkinter import ttk

GP_DARK = dict(
    bg="#070C18", deep="#0B1A2E", surface="#101B31",
    grid="#17253F", grid2="#1F3355", axis="#4A6491",
    text="#E8F0FF", muted="#8FA5C8", dim="#5E7398",
    curve="#22D3EE", glow="#0E7490", fill="#0C4A5E",
    root="#4ADE80", ext="#FBBF24", band="#7C3AED",
    extra=["#F472B6", "#FB923C", "#A78BFA", "#34D399", "#F87171"],
    danger="#FF4D6D", chip="#0F1D33",
)
GP_LIGHT = dict(
    bg="#FBFAF6", deep="#EFE9DA", surface="#FFFFFF",
    grid="#E6DFCE", grid2="#D6CDB6", axis="#8C8265",
    text="#20201A", muted="#5F5A48", dim="#8B8471",
    curve="#0F766E", glow="#5EEAD4", fill="#CCFBF1",
    root="#15803D", ext="#B45309", band="#7C3AED",
    extra=["#BE185D", "#C2410C", "#6D28D9", "#047857", "#B91C1C"],
    danger="#B91C1C", chip="#FFFFFF",
)


def gpal(theme):
    return GP_LIGHT if str(theme).strip() in ("light", "parchment", "Пергамент") else GP_DARK


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    f = lambda v: max(0, min(255, int(round(v))))
    return "#%02x%02x%02x" % (f(ra + (rb - ra) * t),
                             f(ga + (gb - ga) * t),
                             f(ba + (bb - ba) * t))


def nice_step(rng):
    if rng <= 0:
        return 1.0
    raw = rng / 7.0
    mag = 10.0 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def fmt(v):
    if abs(v) < 1e-12:
        return "0"
    if abs(v) >= 1e5 or abs(v) < 1e-3:
        return "%.1e" % v
    return ("%.4f" % v).rstrip("0").rstrip(".")


class InkScroll(tk.Canvas):
    def __init__(self, master, pal, command, w=10):
        super().__init__(master, width=w, highlightthickness=0, bd=0,
                         bg=pal["surface"], cursor="hand2")
        self.pal = pal
        self.cmd = command
        self.w = w
        self.a, self.b = 0.0, 1.0
        self.hov = False
        self.grab = None
        self.bind("<Configure>", lambda e: self.paint())
        self.bind("<Enter>", lambda e: (setattr(self, "hov", True), self.paint()))
        self.bind("<Leave>", lambda e: (setattr(self, "hov", False), self.paint()))
        self.bind("<Button-1>", self._down)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "grab", None))

    def set(self, a, b):
        self.a, self.b = float(a), float(b)
        self.paint()

    def _geom(self):
        h = self.winfo_height()
        th = max(28.0, (self.b - self.a) * h)
        return h, th, self.a * h

    def paint(self):
        self.delete("all")
        h = self.winfo_height()
        if h < 6:
            return
        p = self.pal
        self.create_rectangle(3, 2, self.w - 3, h - 2,
                              fill=mix(p["surface"], p["grid2"], .55), outline="")
        if self.a <= .001 and self.b >= .999:
            return
        _, th, ty = self._geom()
        col = p["curve"] if (self.hov or self.grab is not None) else mix(p["curve"], p["grid2"], .5)
        self.create_rectangle(2, ty + 2, self.w - 2, ty + th - 2, fill=col, outline="")
        self.create_rectangle(4, ty + th / 2 - 3, self.w - 4, ty + th / 2 + 3,
                              fill=mix(col, p["bg"], .5), outline="")

    def _down(self, e):
        h, th, ty = self._geom()
        if ty <= e.y <= ty + th:
            self.grab = e.y - ty
        else:
            self.grab = th / 2
            self.cmd("moveto", max(0.0, min(1.0, (e.y - th / 2) / max(1, h))))
        self.paint()

    def _move(self, e):
        if self.grab is None:
            return
        h, th, _ = self._geom()
        self.cmd("moveto", max(0.0, min(1.0, (e.y - self.grab) / max(1, h))))


class Rail(tk.Frame):
    def __init__(self, master, pal, width=252):
        super().__init__(master, bg=pal["surface"], width=width,
                         highlightthickness=1, highlightbackground=pal["grid2"])
        self.pack_propagate(False)
        self.pal = pal
        self.cv = tk.Canvas(self, bg=pal["surface"], highlightthickness=0, bd=0)
        self.sb = InkScroll(self, pal, self.cv.yview)
        self.inner = tk.Frame(self.cv, bg=pal["surface"])
        self.win = self.cv.create_window((0, 0), window=self.inner, anchor="nw")
        self.cv.configure(yscrollcommand=self.sb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        self.sb.pack(side="right", fill="y")
        self.inner.bind("<Configure>",
                        lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>",
                     lambda e: self.cv.itemconfigure(self.win, width=e.width))
        for w in (self.cv, self.inner):
            w.bind("<Enter>", self._on)
            w.bind("<Leave>", self._off)

    def _on(self, _):
        for s in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.cv.bind_all(s, self._wheel)

    def _off(self, _):
        for s in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            try:
                self.cv.unbind_all(s)
            except tk.TclError:
                pass

    def _wheel(self, e):
        d = -2 if (getattr(e, "delta", 0) > 0 or e.num == 4) else 2
        self.cv.yview_scroll(d, "units")
        return "break"

    def detach(self):
        self._off(None)


def _defaults(app):
    app.nm_v = {
        "lw": tk.DoubleVar(value=2.6),
        "glow": tk.IntVar(value=4),
        "dens": tk.DoubleVar(value=1.0),
        "speed": tk.IntVar(value=380),
        "yfit": tk.StringVar(value="Интервал [a,b]"),
        "fill": tk.BooleanVar(value=True),
        "grid": tk.BooleanVar(value=True),
        "ext": tk.BooleanVar(value=True),
        "roots": tk.BooleanVar(value=True),
        "labels": tk.BooleanVar(value=True),
    }
    try:
        app.nm_v["ext"].set(bool(app.show_extrema.get()))
    except Exception:
        pass
    return app.nm_v


def install(cls):
    def _sv(self, f, x):
        fn = getattr(self, "safe_eval", None)
        if fn is not None:
            try:
                v = fn(f, x)
                if isinstance(v, (int, float)) and math.isfinite(v):
                    return float(v)
                if isinstance(v, float) and math.isnan(v):
                    return math.nan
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

    def _sync(self):
        try:
            self.view = [float(self.view_x_min), float(self.view_x_max),
                         float(self.view_y_min), float(self.view_y_max)]
        except Exception:
            if not getattr(self, "view", None):
                self.view = [-10.0, 10.0, -10.0, 10.0]
        if not all(math.isfinite(v) for v in self.view):
            self.view = [-10.0, 10.0, -10.0, 10.0]
        if self.view[1] - self.view[0] <= 0:
            self.view[1] = self.view[0] + 1.0
        if self.view[3] - self.view[2] <= 0:
            self.view[3] = self.view[2] + 1.0
        return self.view

    def _push(self):
        (self.view_x_min, self.view_x_max,
         self.view_y_min, self.view_y_max) = self.view

    def _geom(self, w, h):
        x0, x1, y0, y1 = _sync(self)
        sx = w / max(1e-12, x1 - x0)
        sy = h / max(1e-12, y1 - y0)
        return dict(w=w, h=h, x0=x0, x1=x1, y0=y0, y1=y1,
                    px=lambda x: (x - x0) * sx,
                    py=lambda y: h - (y - y0) * sy,
                    mx=lambda p: x0 + p / sx,
                    my=lambda p: y0 + (h - p) / sy)

    def _series(self, f, G, n):
        segs, cur = [], []
        prev = None
        ry = G["y1"] - G["y0"]
        for i in range(n + 1):
            x = G["x0"] + (G["x1"] - G["x0"]) * i / n
            y = _sv(self, f, x)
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

    def _nm_fit(self):
        f = getattr(self, "last_f", None)
        if not f:
            return
        v = getattr(self, "nm_v", None) or _defaults(self)
        try:
            a = float(self.a_entry.get().replace(",", "."))
            b = float(self.b_entry.get().replace(",", "."))
            if not (math.isfinite(a) and math.isfinite(b)) or a >= b:
                raise ValueError
        except Exception:
            _sync(self)
            a, b = self.view[0], self.view[1]
        mode = v["yfit"].get()
        if mode.startswith("Интервал"):
            pad = max(0.35 * (b - a), 0.5)
            x0, x1 = a - pad, b + pad
            lo, hi = a, b
        else:
            _sync(self)
            x0, x1 = self.view[0], self.view[1]
            lo, hi = x0, x1
        ys = []
        for i in range(601):
            y = _sv(self, f, lo + (hi - lo) * i / 600)
            if not math.isnan(y):
                ys.append(y)
        if not ys:
            self.view = [x0, x1, -1.0, 1.0]
            _push(self)
            return
        ys.sort()
        k = int(len(ys) * 0.02)
        ylo, yhi = ys[k], ys[len(ys) - 1 - k]
        if mode.startswith("Симметр"):
            m = max(abs(ylo), abs(yhi), 1e-6)
            ylo, yhi = -m, m
        span = max(1e-9, yhi - ylo)
        ylo -= span * 0.18
        yhi += span * 0.18
        if ylo > 0:
            ylo = -span * 0.14
        if yhi < 0:
            yhi = span * 0.14
        self.view = [x0, x1, ylo, yhi]
        _push(self)

    def _auto_fit_y(self):
        self._nm_fit()

    def _nm_schedule(self):
        if getattr(self, "_nm_pending", False):
            return
        self._nm_pending = True
        try:
            self.root.after_idle(self._nm_paint)
        except Exception:
            self._nm_pending = False

    def _nm_paint(self):
        self._nm_pending = False
        try:
            self._nm_render(getattr(self, "_nm_anim", None))
        except Exception as ex:
            print("nm_view render:", ex)

    def draw_graph(self, anim_data=None):
        self._nm_anim = anim_data
        self._nm_schedule()

    def _nm_render(self, anim_data=None):
        cv = getattr(self, "canvas", None)
        if cv is None:
            return
        P = gpal(self.theme)
        v = getattr(self, "nm_v", None) or _defaults(self)
        cv.delete("all")
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 60 or h < 60:
            return
        G = _geom(self, w, h)

        for i in range(16):
            t = i / 15.0
            cv.create_rectangle(0, int(h * t), w, int(h * (t + 1 / 15)) + 2,
                                fill=mix(P["bg"], P["deep"], .55 * t), outline="")

        f = getattr(self, "last_f", None)

        if v["grid"].get():
            sx = nice_step(G["x1"] - G["x0"])
            sy = nice_step(G["y1"] - G["y0"])
            gx = math.floor(G["x0"] / sx) * sx
            guard = 0
            while gx <= G["x1"] + sx and guard < 400:
                guard += 1
                X = G["px"](gx)
                if 0 <= X <= w:
                    zero = abs(gx) < sx * 1e-6
                    cv.create_line(X, 0, X, h, fill=P["grid2"] if zero else P["grid"])
                    if v["labels"].get() and not zero:
                        cv.create_text(X + 4, min(h - 9, max(11, G["py"](0) + 13)),
                                       text=fmt(gx), anchor="w", fill=P["dim"],
                                       font=("Consolas", 8))
                gx += sx
            gy = math.floor(G["y0"] / sy) * sy
            guard = 0
            while gy <= G["y1"] + sy and guard < 400:
                guard += 1
                Y = G["py"](gy)
                if 0 <= Y <= h:
                    zero = abs(gy) < sy * 1e-6
                    cv.create_line(0, Y, w, Y, fill=P["grid2"] if zero else P["grid"])
                    if v["labels"].get() and not zero:
                        cv.create_text(max(30, min(w - 6, G["px"](0) - 7)), Y,
                                       text=fmt(gy), anchor="e", fill=P["dim"],
                                       font=("Consolas", 8))
                gy += sy

        Y0, X0 = G["py"](0), G["px"](0)
        if 0 <= Y0 <= h:
            cv.create_line(0, Y0, w, Y0, fill=P["axis"], width=1)
        if 0 <= X0 <= w:
            cv.create_line(X0, 0, X0, h, fill=P["axis"], width=1)

        try:
            a = float(self.a_entry.get().replace(",", "."))
            b = float(self.b_entry.get().replace(",", "."))
            xa, xb = G["px"](a), G["px"](b)
            if xb > xa and xb > 0 and xa < w:
                cv.create_rectangle(max(0, xa), 0, min(w, xb), h,
                                    fill=mix(P["bg"], P["band"], .13), outline="")
            for X in (xa, xb):
                if 0 <= X <= w:
                    cv.create_line(X, 0, X, h, fill=P["band"], dash=(5, 4), width=1)
        except Exception:
            pass

        if not f:
            cv.create_text(w / 2, h / 2, fill=P["dim"], font=("Segoe UI", 13),
                           text="Введите f(x) и нажмите «ВЫЧИСЛИТЬ»")
            return

        n = max(240, min(3000, int(w * 1.7 * v["dens"].get())))
        segs = _series(self, f, G, n)
        base = max(0.0, min(float(h), Y0))
        lw = float(v["lw"].get())
        gl = int(v["glow"].get())

        if v["fill"].get():
            for seg in segs:
                step = max(1, len(seg) // 260)
                for i in range(0, len(seg), step):
                    X, Y, _, _y = seg[i]
                    t = min(1.0, abs(Y - base) / max(1.0, h * .55))
                    cv.create_line(X, Y, X, base,
                                   fill=mix(P["bg"], P["fill"], .22 + .62 * t),
                                   width=step + 1)

        for seg in segs:
            flat = [c for p in seg for c in p[:2]]
            for i in range(gl, 0, -1):
                t = i / (gl + 1.0)
                cv.create_line(flat, fill=mix(P["bg"], P["glow"], .10 + .34 * (1 - t)),
                               width=lw + i * 2.7, capstyle="round", joinstyle="round")
            cv.create_line(flat, fill=P["curve"], width=lw,
                           capstyle="round", joinstyle="round")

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
            for seg in _series(self, fx, G, min(n, 1100)):
                cv.create_line([c for p in seg for c in p[:2]],
                               fill=col, width=1.8, dash=(7, 4))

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
                               fill=mix(P["bg"], P["root"], .28), outline="")
                cv.create_oval(X - 6.5, Y - 6.5, X + 6.5, Y + 6.5,
                               fill=P["root"], outline="")
                cv.create_oval(X - 2.5, Y - 2.5, X + 2.5, Y + 2.5,
                               fill=P["bg"], outline="")
                cv.create_text(X, Y + 21, text=fmt(r), fill=P["root"],
                               font=("Consolas", 8, "bold"))

        if anim_data:
            m = anim_data.get("method")
            try:
                if m in ("bisection", "brent"):
                    xa, xb, xc = (G["px"](anim_data["ca"]), G["px"](anim_data["cb"]),
                                  G["px"](anim_data["cc"]))
                    cv.create_rectangle(xa, 0, xb, h,
                                        fill=mix(P["bg"], P["curve"], .16), outline="")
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
            txt = "  ".join("%s=%g" % (k, val) for k, val in mv.items())
            cv.create_text(w - 12, 23, text=txt, anchor="e", fill=P["ext"],
                           font=("Consolas", 9))

    def on_zoom(self, e):
        if not getattr(self, "last_f", None):
            return
        try:
            self.stats.data["graph_zoomed"] = True
        except Exception:
            pass
        k = 0.84 if (getattr(e, "delta", 0) > 0 or e.num == 4) else 1.19
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w < 10 or h < 10:
            return
        G = _geom(self, w, h)
        cx, cy = G["mx"](e.x), G["my"](e.y)
        x0, x1, y0, y1 = self.view
        nx = [cx + (x0 - cx) * k, cx + (x1 - cx) * k]
        ny = [cy + (y0 - cy) * k, cy + (y1 - cy) * k]
        if nx[1] - nx[0] < 1e-9 or ny[1] - ny[0] < 1e-9:
            return
        if nx[1] - nx[0] > 1e9 or ny[1] - ny[0] > 1e9:
            return
        self.view = nx + ny
        _push(self)
        self._nm_schedule()

    def on_drag_start(self, e):
        self.drag_start_x, self.drag_start_y = e.x, e.y
        self.drag_start_view = tuple(_sync(self))

    def on_drag_motion(self, e):
        if not getattr(self, "last_f", None) or self.drag_start_view is None:
            return
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        vx1, vx2, vy1, vy2 = self.drag_start_view
        dx = (e.x - self.drag_start_x) / max(1, w) * (vx2 - vx1)
        dy = (e.y - self.drag_start_y) / max(1, h) * (vy2 - vy1)
        self.view = [vx1 - dx, vx2 - dx, vy1 + dy, vy2 + dy]
        _push(self)
        self._nm_schedule()

    def on_drag_end(self, e):
        if self.drag_start_view:
            try:
                self.save_view_to_history()
            except Exception:
                pass
        self.drag_start_view = None

    def on_mouse_move(self, e):
        cv = getattr(self, "canvas", None)
        if cv is None:
            return
        cv.delete("nmhover")
        f = getattr(self, "last_f", None)
        if not f:
            return
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 10 or h < 10:
            return
        P = gpal(self.theme)
        G = _geom(self, w, h)
        x = G["mx"](e.x)
        y = _sv(self, f, x)
        cv.create_line(e.x, 0, e.x, h, fill=mix(P["bg"], P["curve"], .5),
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

    def _nm_zoom_btn(self, k):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        G = _geom(self, max(1, w), max(1, h))
        cx, cy = G["mx"](w / 2), G["my"](h / 2)
        x0, x1, y0, y1 = _sync(self)
        self.view = [cx + (x0 - cx) * k, cx + (x1 - cx) * k,
                     cy + (y0 - cy) * k, cy + (y1 - cy) * k]
        _push(self)
        self._nm_schedule()

    def _nm_reset(self):
        self.view = [-10.0, 10.0, -10.0, 10.0]
        _push(self)
        self._nm_fit()
        self._nm_schedule()

    def reset_view(self):
        self._nm_reset()

    def _center_at(self, px, py):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        G = _geom(self, max(1, w), max(1, h))
        cx, cy = G["mx"](px), G["my"](py)
        dx = (self.view[1] - self.view[0]) / 2
        dy = (self.view[3] - self.view[2]) / 2
        self.view = [cx - dx, cx + dx, cy - dy, cy + dy]
        _push(self)
        self._nm_schedule()

    def on_canvas_double_click(self, e):
        f = getattr(self, "last_f", None)
        if not f:
            return
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        G = _geom(self, max(1, w), max(1, h))
        x = G["mx"](e.x)
        y = _sv(self, f, x)
        if math.isnan(y):
            return
        P = gpal(self.theme)
        X, Y = G["px"](x), G["py"](y)
        self.canvas.create_oval(X - 6, Y - 6, X + 6, Y + 6,
                                outline=P["danger"], width=2)
        self.canvas.create_text(X + 10, Y - 12, anchor="w", fill=P["danger"],
                                text="(%.4f; %.4f)" % (x, y),
                                font=("Consolas", 8, "bold"))

    def render_graph_to_image(self, width=1920, height=1080):
        if not getattr(self, "last_f", None):
            return None
        try:
            from PIL import Image, ImageDraw, ImageFont
        except Exception:
            return None
        P = gpal(self.theme)
        img = Image.new("RGB", (width, height), P["bg"])
        d = ImageDraw.Draw(img)

        def font(sz, mono=False):
            names = (["consola.ttf", "DejaVuSansMono.ttf"] if mono
                     else ["segoeui.ttf", "DejaVuSans.ttf"])
            for nm in names:
                try:
                    return ImageFont.truetype(nm, sz)
                except Exception:
                    continue
            return ImageFont.load_default()

        fm, fs = font(22, True), font(14, True)
        G = _geom(self, width, height)
        for i in range(24):
            t = i / 23.0
            d.rectangle([0, int(height * t), width, int(height * (t + 1 / 23)) + 2],
                        fill=mix(P["bg"], P["deep"], .55 * t))
        sx, sy = nice_step(G["x1"] - G["x0"]), nice_step(G["y1"] - G["y0"])
        gx = math.floor(G["x0"] / sx) * sx
        guard = 0
        while gx <= G["x1"] + sx and guard < 400:
            guard += 1
            X = int(G["px"](gx))
            if 0 <= X <= width:
                d.line([(X, 0), (X, height)], fill=P["grid"])
                d.text((X + 5, min(height - 20, int(G["py"](0)) + 8)), fmt(gx),
                       fill=P["dim"], font=fs)
            gx += sx
        gy = math.floor(G["y0"] / sy) * sy
        guard = 0
        while gy <= G["y1"] + sy and guard < 400:
            guard += 1
            Y = int(G["py"](gy))
            if 0 <= Y <= height:
                d.line([(0, Y), (width, Y)], fill=P["grid"])
                d.text((max(4, int(G["px"](0)) - 60), Y - 8), fmt(gy),
                       fill=P["dim"], font=fs)
            gy += sy
        Y0, X0 = int(G["py"](0)), int(G["px"](0))
        if 0 <= Y0 <= height:
            d.line([(0, Y0), (width, Y0)], fill=P["axis"], width=2)
        if 0 <= X0 <= width:
            d.line([(X0, 0), (X0, height)], fill=P["axis"], width=2)
        for seg in _series(self, self.last_f, G, 2600):
            d.line([p[:2] for p in seg], fill=P["curve"], width=4, joint="curve")
        for r in getattr(self, "all_roots", []) or []:
            try:
                r = float(r)
            except Exception:
                continue
            if G["x0"] <= r <= G["x1"]:
                X, Y = G["px"](r), G["py"](0)
                d.ellipse([X - 13, Y - 13, X + 13, Y + 13], fill=P["root"])
                d.ellipse([X - 5, Y - 5, X + 5, Y + 5], fill=P["bg"])
                d.text((X - 34, Y + 20), fmt(r), fill=P["root"], font=fs)
        d.text((26, 22), "f(x) = " + self.eq_entry.get(), fill=P["text"], font=fm)
        d.text((26, 56), "[%s; %s]  σ=%s" % (self.a_entry.get(), self.b_entry.get(),
                                             self.sigma_entry.get()),
               fill=P["muted"], font=fs)
        return img

    def _nm_relayout(self):
        P = gpal(self.theme)
        try:
            self.header.configure(height=46)
            self.lbl_title.configure(font=("Segoe UI", 13, "bold"))
        except Exception:
            pass
        for row in (self.row1, self.row2, self.row3):
            try:
                row.winfo_children()[0].configure(pady=4)
            except Exception:
                pass

        base = {id(self.row1), id(self.row2), id(self.row3)}
        extras = [w for w in self.pad.winfo_children()
                  if isinstance(w, tk.Frame) and id(w) not in base]
        for row in extras:
            try:
                row.pack_forget()
                row.configure(relief=tk.FLAT, bd=0)
                inner = row.winfo_children()[0]
                inner.configure(padx=2, pady=2)
                for ch in inner.winfo_children():
                    if isinstance(ch, tk.Button):
                        ch.configure(padx=9, pady=4, font=("Segoe UI", 9, "bold"))
                    elif isinstance(ch, tk.Label):
                        ch.pack_forget()
                row.pack(side=tk.LEFT, padx=(0, 4), pady=(4, 0))
            except Exception:
                pass

        header = self.coord_label.master
        for ch in list(header.winfo_children()):
            if ch is self.coord_label or ch is self.lbl_graph:
                continue
            try:
                txt = str(ch.cget("text"))
            except Exception:
                txt = ""
            if any(k in txt for k in ("3D", "Вектор", "Контур", "Экстрем")):
                try:
                    ch.destroy()
                except Exception:
                    pass
        try:
            self.coord_label.configure(width=40, anchor="e", font=("Consolas", 10))
            header.configure(height=34)
            header.pack_propagate(False)
        except Exception:
            pass
        for ch in self.graph_frame.winfo_children():
            if isinstance(ch, tk.Frame) and ch is not header:
                try:
                    ch.destroy()
                except Exception:
                    pass

        saved = None
        if getattr(self, "nm_v", None):
            saved = {k: var.get() for k, var in self.nm_v.items()}
        _defaults(self)
        if saved:
            for k, val in saved.items():
                try:
                    self.nm_v[k].set(val)
                except Exception:
                    pass

        self.canvas.pack_forget()
        rail = Rail(self.graph_frame, P, 252)
        rail.pack(side=tk.LEFT, fill=tk.Y, padx=(6, 0), pady=6)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.nm_rail = rail
        self.canvas.configure(bg=P["bg"], height=340)
        host = rail.inner

        def sec(title):
            fr = tk.Frame(host, bg=P["surface"])
            fr.pack(fill="x", padx=10, pady=(10, 4))
            tk.Frame(fr, bg=P["curve"], width=3, height=12).pack(side="left", padx=(0, 7))
            tk.Label(fr, text=title.upper(), bg=P["surface"], fg=P["text"],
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
                tr = P["curve"] if on else mix(P["grid2"], P["bg"], .35)
                box.create_oval(1, 1, 19, 19, fill=tr, outline="")
                box.create_oval(21, 1, 39, 19, fill=tr, outline="")
                box.create_rectangle(10, 1, 30, 19, fill=tr, outline="")
                cx = 30 if on else 10
                box.create_oval(cx - 6, 4, cx + 6, 16,
                                fill=P["bg"] if on else P["muted"], outline="")

            def hit(_=None):
                var.set(not var.get())
                if var is self.nm_v["ext"]:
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
            b.bind("<Enter>", lambda e: b.configure(bg=mix(bg, P["text"], .16)))
            b.bind("<Leave>", lambda e: b.configure(bg=bg))
            b.bind("<Button-1>", lambda e: cmd())
            return b

        sec("Кривая")
        slider("толщина", self.nm_v["lw"], 1.0, 6.0, .2, "{:.1f} px")
        slider("свечение", self.nm_v["glow"], 0, 8, 1, "{:.0f}")
        slider("плотность выборки", self.nm_v["dens"], .3, 2.5, .1, "×{:.1f}")
        toggle("заливка под кривой", self.nm_v["fill"])

        sec("Оси и сетка")
        row = tk.Frame(host, bg=P["surface"])
        row.pack(fill="x", padx=10, pady=(0, 7))
        tk.Label(row, text="масштаб Y", bg=P["surface"], fg=P["muted"],
                 font=("Segoe UI", 8)).pack(anchor="w")
        cb = ttk.Combobox(row, textvariable=self.nm_v["yfit"], state="readonly",
                          values=["Интервал [a,b]", "Весь вид", "Симметричный"],
                          font=("Segoe UI", 8))
        cb.pack(fill="x", pady=(3, 0))
        cb.bind("<<ComboboxSelected>>", lambda e: (self._nm_fit(), self._nm_schedule()))
        toggle("координатная сетка", self.nm_v["grid"])
        toggle("подписи осей", self.nm_v["labels"])

        sec("Маркеры")
        toggle("корни", self.nm_v["roots"])
        toggle("экстремумы", self.nm_v["ext"])

        sec("Анимация")
        slider("шаг", self.nm_v["speed"], 60, 1200, 20, "{:.0f} мс")

        sec("Вид")
        g1 = tk.Frame(host, bg=P["surface"])
        g1.pack(fill="x", padx=10, pady=(0, 8))
        btn(g1, "⤢ Вписать", lambda: (self._nm_fit(), self._nm_schedule()), "main").pack(
            side="left", expand=True, fill="x", padx=(0, 3))
        btn(g1, "⟲ Сброс", self._nm_reset).pack(side="left", expand=True, fill="x")
        g2 = tk.Frame(host, bg=P["surface"])
        g2.pack(fill="x", padx=10, pady=(0, 8))
        btn(g2, "− отдалить", lambda: self._nm_zoom_btn(1.25)).pack(
            side="left", expand=True, fill="x", padx=(0, 3))
        btn(g2, "+ приблизить", lambda: self._nm_zoom_btn(.8)).pack(
            side="left", expand=True, fill="x")
        g3 = tk.Frame(host, bg=P["surface"])
        g3.pack(fill="x", padx=10, pady=(0, 12))
        btn(g3, "🖼 PNG", self.save_graph_png).pack(side="left", expand=True,
                                                  fill="x", padx=(0, 3))
        btn(g3, "🎨 SVG", self.export_svg).pack(side="left", expand=True, fill="x")
        tk.Frame(host, bg=P["surface"], height=8).pack()

        try:
            self.show_extrema.set(self.nm_v["ext"].get())
        except Exception:
            pass

    cls._geom = _geom
    cls._series = _series
    cls._nm_sync_view = _sync
    cls._nm_push_view = _push
    cls._nm_fit = _nm_fit
    cls._auto_fit_y = _auto_fit_y
    cls._nm_schedule = _nm_schedule
    cls._nm_paint = _nm_paint
    cls.draw_graph = draw_graph
    cls._nm_render = _nm_render
    cls.on_zoom = on_zoom
    cls.on_drag_start = on_drag_start
    cls.on_drag_motion = on_drag_motion
    cls.on_drag_end = on_drag_end
    cls.on_mouse_move = on_mouse_move
    cls._nm_zoom_btn = _nm_zoom_btn
    cls._nm_reset = _nm_reset
    cls.reset_view = reset_view
    cls._center_at = _center_at
    cls.on_canvas_double_click = on_canvas_double_click
    cls.render_graph_to_image = render_graph_to_image
    cls._nm_relayout = _nm_relayout

    _orig_theme = cls.apply_theme

    def apply_theme(self):
        _orig_theme(self)
        P = gpal(self.theme)
        try:
            self.canvas.configure(bg=P["bg"])
        except Exception:
            pass
        old = getattr(self, "nm_rail", None)
        if old is not None:
            try:
                old.detach()
                old.destroy()
            except Exception:
                pass
            self.nm_rail = None
            try:
                self._nm_relayout()
            except Exception as ex:
                print("nm_view relayout:", ex)
        self._nm_schedule()
    cls.apply_theme = apply_theme

    _orig_finish = cls.finish_solve

    def finish_solve(self, *a, **kw):
        r = _orig_finish(self, *a, **kw)
        try:
            self._nm_fit()
            self._nm_schedule()
        except Exception:
            pass
        return r
    cls.finish_solve = finish_solve

    _orig_init = cls.__init__

    def __init__(self, root):
        self._nm_pending = False
        self._nm_anim = None
        self.view = [-10.0, 10.0, -10.0, 10.0]
        _defaults(self)
        _orig_init(self, root)
        try:
            self._nm_relayout()
        except Exception as ex:
            print("nm_view relayout:", ex)
        try:
            self.root.minsize(1120, 700)
            self.canvas.bind("<Leave>", lambda e: self.canvas.delete("nmhover"), add="+")
        except Exception:
            pass
        self._nm_schedule()
    cls.__init__ = __init__

    _orig_close = cls.on_closing

    def on_closing(self):
        try:
            r = getattr(self, "nm_rail", None)
            if r is not None:
                r.detach()
        except Exception:
            pass
        return _orig_close(self)
    cls.on_closing = on_closing
    return cls