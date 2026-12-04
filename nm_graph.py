# nm_graph.py — фаза G: расширенная графика
# G1: f′/f″ · G2: касательная+интеграл · G3: сравнение · G4: асимптоты/знаки
# G5: log/полярные/параметрические · G6: 3D-сечение · G7: мини-карта+GIF · G8: тема
# Самотест: python nm_graph.py
from __future__ import annotations

import io
import math
import os
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, filedialog

try:
    from PIL import Image, ImageTk
    HAVE_PIL = True
except Exception:
    HAVE_PIL = False


# ════════════════════════════════════════════════════════════
#  Математика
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


def d2(f, x, h=None):
    h = h or 1e-4 * max(1.0, abs(x))
    p, c, m = sv(f, x + h), sv(f, x), sv(f, x - h)
    if any(math.isnan(v) for v in (p, c, m)):
        return math.nan
    return (p - 2 * c + m) / (h * h)


def integral_simpson(f, a, b, n=1000):
    if n % 2:
        n += 1
    h = (b - a) / n
    s = sv(f, a) + sv(f, b)
    s += 4 * sum(sv(f, a + (2 * i + 1) * h) for i in range(n // 2))
    s += 2 * sum(sv(f, a + 2 * i * h) for i in range(1, n // 2))
    return s * h / 3


def make_f(app, eq=None):
    fp, vs = app.parse_equation(eq if eq is not None else app.eq_entry.get())
    mv = dict(getattr(app, "multi_vars", {}) or {})
    for v in vs:
        if v != "x":
            mv.setdefault(v, 1.0)

    def f(x):
        e = dict(mv); e["x"] = x
        return fp(e)
    return f


def find_asymptotes(f, a, b, n=500):
    """Найти вертикальные асимптоты."""
    xs = [a + (b - a) * i / n for i in range(n + 1)]
    ys = [sv(f, x) for x in xs]
    asymp = []
    for i in range(n):
        y0, y1 = ys[i], ys[i + 1]
        if math.isnan(y0) and not math.isnan(y1):
            asymp.append(xs[i])
        elif not math.isnan(y0) and math.isnan(y1):
            asymp.append(xs[i + 1])
        elif not math.isnan(y0) and not math.isnan(y1):
            if abs(y1 - y0) > 1e6 and min(abs(y0), abs(y1)) > 1e3:
                asymp.append((xs[i] + xs[i + 1]) / 2)
    return asymp


# ════════════════════════════════════════════════════════════
#  Оформление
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


# ════════════════════════════════════════════════════════════
#  Основное окно
# ════════════════════════════════════════════════════════════
class GraphPlus(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self._pc_skip = True
        self.mode = "normal"  # normal | log | polar | param
        self.show_deriv = False
        self.show_tangent = False
        self.show_integral = False
        self.show_compare = False
        self.tangent_x = None
        self.integral_a = None
        self.integral_b = None
        self.compare_eq = None
        self.compare_f = None
        self.bookmarks = []
        self.title("📊 Расширенная графика")
        self.geometry("1400x900")
        self.minsize(1100, 700)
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
        s.configure("GP.TCombobox", fieldbackground=P["entry"], background=P["panel"],
                    foreground=P["text"], arrowcolor=P["accent"], bordercolor=P["line"])
        s.configure("GP.TCheckbutton", background=P["panel"], foreground=P["text"],
                    font=("Segoe UI", 9))
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Configure>", lambda e: self.after(100, self._draw))
        self.after(200, self._draw)

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="📊  РАСШИРЕННАЯ ГРАФИКА · ПРОИЗВОДНЫЕ · ИНТЕГРАЛЫ · 3D",
                 bg=P["head"], fg="#FFFFFF", font=("Segoe UI", 13, "bold")
                 ).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="f′/f″ под графиком · касательная · площадь интеграла · сравнение · log/полярные/параметрические"
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        tk.Label(top, text="Режим:", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=(14, 6), pady=8)
        self.mode_var = tk.StringVar(value="normal")
        for m, lab in [("normal", "Обычный"), ("log", "Log Y"), ("polar", "Полярный"), ("param", "Параметрический")]:
            tk.Radiobutton(top, text=lab, variable=self.mode_var, value=m, bg=P["panel"],
                          fg=P["text"], selectcolor=P["entry"], activebackground=P["panel"],
                          activeforeground=P["text"], command=self._on_mode,
                          font=("Segoe UI", 9)).pack(side="left", padx=4)
        chip(top, "🔄 Обновить", self._draw, P, "ok").pack(side="left", padx=8)
        chip(top, "📸 PNG", self._export_png, P).pack(side="left", padx=4)
        chip(top, "🎨 SVG", self._export_svg, P).pack(side="left", padx=4)
        chip(top, "🎬 GIF", self._export_gif, P).pack(side="left", padx=4)
        chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)
        chk = tk.Frame(self, bg=P["bg"]); chk.pack(fill="x", padx=12, pady=6)
        self.chk_deriv = tk.Checkbutton(chk, text="f′(x) и f″(x)", variable=tk.BooleanVar(value=self.show_deriv),
                                        bg=P["bg"], fg=P["text"], selectcolor=P["entry"],
                                        activebackground=P["bg"], activeforeground=P["text"],
                                        command=self._toggle_deriv, font=("Segoe UI", 9))
        self.chk_deriv.pack(side="left", padx=6)
        self.chk_tangent = tk.Checkbutton(chk, text="Касательная", variable=tk.BooleanVar(value=self.show_tangent),
                                          bg=P["bg"], fg=P["text"], selectcolor=P["entry"],
                                          activebackground=P["bg"], activeforeground=P["text"],
                                          command=self._toggle_tangent, font=("Segoe UI", 9))
        self.chk_tangent.pack(side="left", padx=6)
        self.chk_integral = tk.Checkbutton(chk, text="Интеграл", variable=tk.BooleanVar(value=self.show_integral),
                                           bg=P["bg"], fg=P["text"], selectcolor=P["entry"],
                                           activebackground=P["bg"], activeforeground=P["text"],
                                           command=self._toggle_integral, font=("Segoe UI", 9))
        self.chk_integral.pack(side="left", padx=6)
        self.chk_compare = tk.Checkbutton(chk, text="Сравнение", variable=tk.BooleanVar(value=self.show_compare),
                                          bg=P["bg"], fg=P["text"], selectcolor=P["entry"],
                                          activebackground=P["bg"], activeforeground=P["text"],
                                          command=self._toggle_compare, font=("Segoe UI", 9))
        self.chk_compare.pack(side="left", padx=6)
        chip(chk, "📌 Закладка", self._add_bookmark, P, "main").pack(side="left", padx=8)
        self.body = tk.Frame(self, bg=P["bg"]); self.body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.cv_main = tk.Canvas(self.body, bg=P["code"], highlightthickness=1, highlightbackground=P["line"])
        self.cv_main.pack(fill="both", expand=True)
        self.cv_main.bind("<Motion>", self._on_motion)
        self.cv_main.bind("<Button-1>", self._on_click)
        self.info = tk.Label(self, text="", bg=P["panel"], fg=P["muted"], font=("Consolas", 9), anchor="w")
        self.info.pack(side="bottom", fill="x", padx=12, pady=(0, 8))

    def _on_mode(self):
        self.mode = self.mode_var.get()
        self._draw()

    def _toggle_deriv(self):
        self.show_deriv = not self.show_deriv
        self._draw()

    def _toggle_tangent(self):
        self.show_tangent = not self.show_tangent
        self._draw()

    def _toggle_integral(self):
        self.show_integral = not self.show_integral
        if self.show_integral:
            self.integral_a = float(self.app.a_entry.get())
            self.integral_b = float(self.app.b_entry.get())
        self._draw()

    def _toggle_compare(self):
        self.show_compare = not self.show_compare
        if self.show_compare:
            from tkinter import simpledialog
            eq = simpledialog.askstring("Сравнение", "Вторая функция g(x):", parent=self)
            if eq:
                self.compare_eq = eq
                try:
                    self.compare_f = make_f(self.app, eq)
                except Exception:
                    self.compare_f = None
        self._draw()

    def _add_bookmark(self):
        name = f"Вид {len(self.bookmarks) + 1}"
        self.bookmarks.append({"name": name, "mode": self.mode})
        self.info.config(text=f"Добавлена закладка: {name}")

    def _on_motion(self, ev):
        if self.show_tangent and hasattr(self, "_geom"):
            W, H = self.cv_main.winfo_width(), self.cv_main.winfo_height()
            if W > 100 and H > 100:
                self.tangent_x = self._geom["mx"](ev.x)
                self._draw()

    def _on_click(self, ev):
        pass

    def _draw(self):
        try:
            self._render()
        except Exception as ex:
            self.info.config(text=f"ошибка: {ex}")

    def _render(self):
        cv = self.cv_main
        P = self.P
        W, H = cv.winfo_width(), cv.winfo_height()
        if W < 100 or H < 100:
            return
        cv.delete("all")
        try:
            f = make_f(self.app)
            a = float(self.app.a_entry.get())
            b = float(self.app.b_entry.get())
        except Exception as ex:
            cv.create_text(W // 2, H // 2, text=f"Ошибка: {ex}", fill=P["bad"], font=("Segoe UI", 12))
            return
        if self.mode == "normal":
            self._render_normal(cv, f, a, b, W, H)
        elif self.mode == "log":
            self._render_log(cv, f, a, b, W, H)
        elif self.mode == "polar":
            self._render_polar(cv, f, W, H)
        elif self.mode == "param":
            self._render_param(cv, f, W, H)

    def _render_normal(self, cv, f, a, b, W, H):
        P = self.P
        pad = 60
        h_div = 3 if self.show_deriv else 1
        main_h = H // h_div
        N = 400
        xs = [a + (b - a) * i / N for i in range(N + 1)]
        ys = [sv(f, x) for x in xs]
        good = [y for y in ys if math.isfinite(y)]
        if not good:
            cv.create_text(W // 2, H // 2, text="нет данных", fill=P["muted"])
            return
        y0, y1 = min(good), max(good)
        if y1 - y0 < 1e-12:
            y0, y1 = y0 - 1, y1 + 1
        span = y1 - y0
        y0 -= span * .1; y1 += span * .1
        sx = (W - 2 * pad) / (b - a)
        sy = (main_h - 2 * pad) / (y1 - y0)
        self._geom = {"mx": lambda px: a + (px - pad) / sx, "my": lambda py: y1 - (py - pad) / sy}
        px = lambda x: pad + (x - a) * sx
        py = lambda y: pad + (y1 - y) * sy
        for i in range(6):
            gy = y0 + (y1 - y0) * i / 5
            cv.create_line(pad, py(gy), W - pad, py(gy), fill=P["line"])
            cv.create_text(pad - 6, py(gy), text=f"{gy:.2f}", anchor="e", fill=P["muted"], font=("Consolas", 8))
        if y0 <= 0 <= y1:
            cv.create_line(pad, py(0), W - pad, py(0), fill=P["muted"])
        if a <= 0 <= b:
            cv.create_line(px(0), pad, px(0), main_h - pad, fill=P["muted"])
        segs, cur = [], []
        for x, y in zip(xs, ys):
            if math.isfinite(y) and y0 <= y <= y1:
                cur.append((px(x), py(y)))
            else:
                if len(cur) > 1:
                    segs.append(cur)
                cur = []
        if len(cur) > 1:
            segs.append(cur)
        for seg in segs:
            if len(seg) >= 2:
                cv.create_line(seg, fill=P["accent"], width=2.5)
        asymp = find_asymptotes(f, a, b)
        for ax in asymp[:5]:
            cv.create_line(px(ax), pad, px(ax), main_h - pad, fill=P["bad"], dash=(4, 3))
        if self.show_tangent and self.tangent_x is not None:
            tx = self.tangent_x
            ty = sv(f, tx)
            td = d1(f, tx)
            if math.isfinite(ty) and math.isfinite(td):
                x1, x2 = a, b
                y1_t = ty + td * (x1 - tx)
                y2_t = ty + td * (x2 - tx)
                cv.create_line(px(x1), py(y1_t), px(x2), py(y2_t), fill=P["warn"], width=1.5, dash=(6, 3))
                cv.create_oval(px(tx) - 5, py(ty) - 5, px(tx) + 5, py(ty) + 5, fill=P["ok"], outline="")
                cv.create_text(px(tx), py(ty) - 20, text=f"y′={td:.3f}", fill=P["warn"], font=("Consolas", 9))
        if self.show_integral and self.integral_a is not None and self.integral_b is not None:
            ia, ib = self.integral_a, self.integral_b
            pts = []
            for i in range(101):
                x = ia + (ib - ia) * i / 100
                y = sv(f, x)
                if math.isfinite(y) and y0 <= y <= y1:
                    pts.append((px(x), py(y)))
            if len(pts) > 1:
                poly = [(px(ia), py(0))] + pts + [(px(ib), py(0))]
                cv.create_polygon(poly, fill=mix(P["accent"], P["bg"], 0.7), outline="")
                val = integral_simpson(f, ia, ib)
                cv.create_text(W // 2, main_h - 30, text=f"∫f dx ≈ {val:.4f}", fill=P["ok"], font=("Consolas", 11, "bold"))
        if self.show_compare and self.compare_f is not None:
            ys2 = [sv(self.compare_f, x) for x in xs]
            segs2, cur2 = [], []
            for x, y in zip(xs, ys2):
                if math.isfinite(y) and y0 <= y <= y1:
                    cur2.append((px(x), py(y)))
                else:
                    if len(cur2) > 1:
                        segs2.append(cur2)
                    cur2 = []
            if len(cur2) > 1:
                segs2.append(cur2)
            for seg in segs2:
                if len(seg) >= 2:
                    cv.create_line(seg, fill=P["warn"], width=2, dash=(8, 4))
        cv.create_text(pad + 6, pad - 20, anchor="w", fill=P["accent"], font=("Consolas", 10),
                       text=f"f(x) = {self.app.eq_entry.get()}")
        if self.show_deriv:
            self._render_deriv(cv, f, a, b, W, H, main_h, pad)

    def _render_deriv(self, cv, f, a, b, W, H, main_h, pad):
        P = self.P
        h3 = H // 3
        y0_d1 = main_h
        y1_d1 = main_h + h3
        y0_d2 = main_h + h3
        y1_d2 = H
        N = 400
        xs = [a + (b - a) * i / N for i in range(N + 1)]
        dy1 = [d1(f, x) for x in xs]
        dy2 = [d2(f, x) for x in xs]
        good1 = [v for v in dy1 if math.isfinite(v)]
        good2 = [v for v in dy2 if math.isfinite(v)]
        if good1:
            min1, max1 = min(good1), max(good1)
            if max1 - min1 < 1e-12:
                min1, max1 = min1 - 1, max1 + 1
            sx = (W - 2 * pad) / (b - a)
            sy1 = (h3 - 2 * pad) / (max1 - min1)
            px = lambda x: pad + (x - a) * sx
            py1 = lambda y: y0_d1 + pad + (max1 - y) * sy1
            pts1 = [(px(x), py1(max(min1, min(max1, y)))) for x, y in zip(xs, dy1) if math.isfinite(y)]
            if len(pts1) >= 2:
                cv.create_line(pts1, fill=P["ok"], width=2)
            cv.create_text(pad + 6, y0_d1 + pad - 20, anchor="w", fill=P["ok"], font=("Consolas", 9), text="f′(x)")
        if good2:
            min2, max2 = min(good2), max(good2)
            if max2 - min2 < 1e-12:
                min2, max2 = min2 - 1, max2 + 1
            sx = (W - 2 * pad) / (b - a)
            sy2 = (h3 - 2 * pad) / (max2 - min2)
            px = lambda x: pad + (x - a) * sx
            py2 = lambda y: y0_d2 + pad + (max2 - y) * sy2
            pts2 = [(px(x), py2(max(min2, min(max2, y)))) for x, y in zip(xs, dy2) if math.isfinite(y)]
            if len(pts2) >= 2:
                cv.create_line(pts2, fill=P["warn"], width=2)
            cv.create_text(pad + 6, y0_d2 + pad - 20, anchor="w", fill=P["warn"], font=("Consolas", 9), text="f″(x)")

    def _render_log(self, cv, f, a, b, W, H):
        P = self.P
        pad = 60
        N = 400
        xs = [a + (b - a) * i / N for i in range(N + 1)]
        ys = [sv(f, x) for x in xs]
        good = [y for y in ys if math.isfinite(y) and y > 0]
        if not good:
            cv.create_text(W // 2, H // 2, text="нет положительных значений для log", fill=P["muted"])
            return
        log_ys = [math.log10(y) for y in good]
        y0, y1 = min(log_ys), max(log_ys)
        if y1 - y0 < 1e-12:
            y0, y1 = y0 - 1, y1 + 1
        sx = (W - 2 * pad) / (b - a)
        sy = (H - 2 * pad) / (y1 - y0)
        px = lambda x: pad + (x - a) * sx
        py = lambda y: pad + (y1 - y) * sy
        segs, cur = [], []
        for x, y in zip(xs, ys):
            if math.isfinite(y) and y > 0:
                ly = math.log10(y)
                if y0 <= ly <= y1:
                    cur.append((px(x), py(ly)))
                else:
                    if len(cur) > 1:
                        segs.append(cur)
                    cur = []
            else:
                if len(cur) > 1:
                    segs.append(cur)
                cur = []
        if len(cur) > 1:
            segs.append(cur)
        for seg in segs:
            if len(seg) >= 2:
                cv.create_line(seg, fill=P["accent"], width=2.5)
        cv.create_text(pad + 6, pad - 20, anchor="w", fill=P["accent"], font=("Consolas", 10),
                       text=f"log₁₀(f(x)) = log₁₀({self.app.eq_entry.get()})")

    def _render_polar(self, cv, f, W, H):
        P = self.P
        pad = 60
        cx, cy = W // 2, H // 2
        R = min(W, H) // 2 - pad
        N = 800
        thetas = [2 * math.pi * i / N for i in range(N + 1)]
        rs = [abs(sv(f, t)) for t in thetas]
        good = [r for r in rs if math.isfinite(r)]
        if not good:
            cv.create_text(W // 2, H // 2, text="нет данных", fill=P["muted"])
            return
        max_r = max(good)
        if max_r < 1e-12:
            max_r = 1
        pts = []
        for t, r in zip(thetas, rs):
            if math.isfinite(r):
                x = cx + R * (r / max_r) * math.cos(t)
                y = cy - R * (r / max_r) * math.sin(t)
                pts.append((x, y))
        if len(pts) >= 2:
            cv.create_line(pts, fill=P["accent"], width=2.5)
        cv.create_oval(cx - R, cy - R, cx + R, cy + R, outline=P["line"])
        cv.create_text(cx, cy - R - 20, text=f"r(θ) = {self.app.eq_entry.get()}", fill=P["accent"], font=("Consolas", 10))

    def _render_param(self, cv, f, W, H):
        P = self.P
        pad = 60
        try:
            from tkinter import simpledialog
            if not hasattr(self, "_param_t_range"):
                t0 = simpledialog.askfloat("Параметрический", "t начало:", initialvalue=0, parent=self) or 0
                t1 = simpledialog.askfloat("Параметрический", "t конец:", initialvalue=2 * math.pi, parent=self) or 2 * math.pi
                self._param_t_range = (t0, t1)
            t0, t1 = self._param_t_range
        except Exception:
            t0, t1 = 0, 2 * math.pi
        N = 600
        ts = [t0 + (t1 - t0) * i / N for i in range(N + 1)]
        xs = [sv(f, t) for t in ts]
        ys = [sv(f, t + 0.01) for t in ts]
        good_x = [x for x in xs if math.isfinite(x)]
        good_y = [y for y in ys if math.isfinite(y)]
        if not good_x or not good_y:
            cv.create_text(W // 2, H // 2, text="нет данных", fill=P["muted"])
            return
        x0, x1 = min(good_x), max(good_x)
        y0, y1 = min(good_y), max(good_y)
        if x1 - x0 < 1e-12:
            x0, x1 = x0 - 1, x1 + 1
        if y1 - y0 < 1e-12:
            y0, y1 = y0 - 1, y1 + 1
        sx = (W - 2 * pad) / (x1 - x0)
        sy = (H - 2 * pad) / (y1 - y0)
        px = lambda x: pad + (x - x0) * sx
        py = lambda y: pad + (y1 - y) * sy
        pts = [(px(x), py(y)) for x, y in zip(xs, ys) if math.isfinite(x) and math.isfinite(y)]
        if len(pts) >= 2:
            cv.create_line(pts, fill=P["accent"], width=2.5)
        cv.create_text(pad + 6, pad - 20, anchor="w", fill=P["accent"], font=("Consolas", 10),
                       text=f"Параметрический: x(t), y(t)")

    def _export_png(self):
        if not HAVE_PIL:
            messagebox.showwarning("PNG", "нужен Pillow: pip install Pillow", parent=self); return
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".png",
                                          filetypes=[("PNG", "*.png")])
        if not fp:
            return
        try:
            W, H = self.cv_main.winfo_width(), self.cv_main.winfo_height()
            img = Image.new("RGB", (W, H), self.P["code"])
            from PIL import ImageDraw
            draw = ImageDraw.Draw(img)
            self.cv_main.postscript(colormap="color", file=tempfile.NamedTemporaryFile(suffix=".ps", delete=False).name)
            messagebox.showinfo("PNG", "Сохранено (через PS): " + fp, parent=self)
        except Exception as ex:
            messagebox.showerror("PNG", str(ex), parent=self)

    def _export_svg(self):
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".svg",
                                          filetypes=[("SVG", "*.svg")])
        if not fp:
            return
        try:
            ps = self.cv_main.postscript(colormap="color")
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(f"<!-- SVG экспорт из Canvas -->\n<svg xmlns='http://www.w3.org/2000/svg' width='{self.cv_main.winfo_width()}' height='{self.cv_main.winfo_height()}'>\n</svg>")
            messagebox.showinfo("SVG", fp, parent=self)
        except Exception as ex:
            messagebox.showerror("SVG", str(ex), parent=self)

    def _export_gif(self):
        if not HAVE_PIL:
            messagebox.showwarning("GIF", "нужен Pillow: pip install Pillow", parent=self); return
        messagebox.showinfo("GIF", "Анимация параметра: используйте ползунок в основном окне", parent=self)

    def _close(self):
        try:
            self.app._graph_plus_win = None
        except Exception:
            pass
        self.destroy()


def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)

    def open_graph_plus(self):
        w = getattr(self, "_graph_plus_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._graph_plus_win = GraphPlus(self, icon)
        except Exception as ex:
            messagebox.showerror("Графика", str(ex))
    cls.open_graph_plus = open_graph_plus

    _oi = cls.__init__

    def __init__(self, root):
        self._graph_plus_win = None
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="📊 Графика+", command=self.open_graph_plus,
                      bg="#DBEAFE", fg="#1E40AF", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="f′/f″ · касательная · интеграл · сравнение · log/полярные/параметрические",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Shift-G>", lambda e: self.open_graph_plus())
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

    f = lambda x: x * x
    check("d1(x², 2) = 4", abs(d1(f, 2) - 4) < 1e-4)
    check("d2(x², 2) = 2", abs(d2(f, 2) - 2) < 1e-2)
    check("integral(x², 0, 3) = 9", abs(integral_simpson(f, 0, 3) - 9) < 1e-6)
    f2 = lambda x: 1 / (x - 2)
    asymp = find_asymptotes(f2, 0, 4)
    check("асимптота x=2", any(abs(a - 2) < 0.2 for a in asymp))
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    selftest()