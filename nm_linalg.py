# nm_linalg.py — фаза LA: Крамер, обратная, Гаусс+pivot, Жордан, LU,
#                редактор N×N, валидация, инструменты, подстановка, шаги
import csv
import json
import math
import os
import random
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, filedialog

MAXN = 12
MINS = 2


# ══════════════════ базовая линейная алгебра ══════════════════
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


def mat_mul(A, B):
    n, m, k = len(A), len(B[0]), len(B)
    return [[sum(A[i][t] * B[t][j] for t in range(k)) for j in range(m)] for i in range(n)]


def norm1(M):
    return max((sum(abs(v) for v in col) for col in zip(*M)), default=0.0)


def det_steps(M):
    """Определитель методом Гаусса с записью шагов. Возврат (det, steps, singular)."""
    n = len(M)
    A = [r[:] for r in M]
    steps, swaps, det = [], 0, 1.0
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(A[i][k]))
        if abs(A[p][k]) < 1e-13:
            steps.append(("Столбец %d: главный элемент ≈ 0" % (k + 1),
                          fmt_mat(A), "Матрица вырождена, det = 0"))
            return 0.0, steps, True
        if p != k:
            A[k], A[p] = A[p], A[k]
            swaps += 1
            steps.append(("Перестановка строк %d ↔ %d" % (k + 1, p + 1),
                          fmt_mat(A), "знак определителя меняется на противоположный"))
        det *= A[k][k]
        for i in range(k + 1, n):
            m = A[i][k] / A[k][k]
            if abs(m) < 1e-18:
                continue
            for j in range(k, n):
                A[i][j] -= m * A[k][j]
            steps.append(("R%d −= (%s)·R%d" % (i + 1, nf(m), k + 1),
                          fmt_mat(A), "обнуление элемента (%d,%d)" % (i + 1, k + 1)))
    if swaps % 2:
        det = -det
    steps.append(("Треугольная матрица получена", fmt_mat(A),
                  "det = произведение диагонали × (−1)^перестановок = %s" % nf(det, 8)))
    return det, steps, False


def rank_of(M):
    A = [r[:] for r in M]
    n, m = len(A), len(A[0]) if A else 0
    r = 0
    for c in range(m):
        p = max(range(r, n), key=lambda i: abs(A[i][c])) if r < n else -1
        if p < 0 or abs(A[p][c]) < 1e-12:
            continue
        A[r], A[p] = A[p], A[r]
        for i in range(n):
            if i != r and abs(A[i][c]) > 1e-18:
                f = A[i][c] / A[r][c]
                for j in range(c, m):
                    A[i][j] -= f * A[r][j]
        r += 1
    return r


def inverse_steps(A):
    """[A|I] → [I|A⁻¹]. Возврат (Ainv, steps, ok, msg)."""
    n = len(A)
    Aug = [A[i][:] + [1.0 if j == i else 0.0 for j in range(n)] for i in range(n)]
    steps = [("Расширенная матрица [A | I]", fmt_mat(Aug), "начало")]
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(Aug[i][k]))
        if abs(Aug[p][k]) < 1e-13:
            return None, steps, False, "Матрица вырождена — обратной не существует"
        if p != k:
            Aug[k], Aug[p] = Aug[p], Aug[k]
            steps.append(("Перестановка строк %d ↔ %d" % (k + 1, p + 1), fmt_mat(Aug), ""))
        d = Aug[k][k]
        Aug[k] = [v / d for v in Aug[k]]
        steps.append(("R%d ÷= %s  (нормировка)" % (k + 1, nf(d)), fmt_mat(Aug),
                      "ведущий элемент стал 1"))
        for i in range(n):
            if i == k or abs(Aug[i][k]) < 1e-18:
                continue
            f = Aug[i][k]
            Aug[i] = [a - f * b for a, b in zip(Aug[i], Aug[k])]
            steps.append(("R%d −= (%s)·R%d" % (i + 1, nf(f), k + 1), fmt_mat(Aug),
                          "обнуление столбца %d" % (k + 1)))
    Ainv = [r[n:] for r in Aug]
    steps.append(("Левая половина стала I", fmt_mat(Aug), "правая половина = A⁻¹"))
    return Ainv, steps, True, ""


def lu_steps(A):
    """LU (Дулиттл). Возврат (L, U, steps, ok, msg)."""
    n = len(A)
    L = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    U = [[0.0] * n for _ in range(n)]
    steps = []
    for i in range(n):
        for j in range(i, n):
            U[i][j] = A[i][j] - sum(L[i][k] * U[k][j] for k in range(i))
        for j in range(i + 1, n):
            if abs(U[i][i]) < 1e-13:
                return None, None, steps, False, "Нулевой ведущий элемент — нужен pivot"
            L[j][i] = (A[j][i] - sum(L[j][k] * U[k][i] for k in range(i))) / U[i][i]
        steps.append(("Шаг %d: заполнены строка %d матрицы U и столбец %d матрицы L"
                      % (i + 1, i + 1, i + 1),
                      "L =\n%s\n\nU =\n%s" % (fmt_mat(L), fmt_mat(U)),
                      "U[%d][%d] = %s,  L[%d][%d] = %s"
                      % (i + 1, i + 1, nf(U[i][i]), i + 2 if i + 1 < n else i + 1,
                         i + 1, nf(L[i + 1][i]) if i + 1 < n else 0)))
    return L, U, steps, True, ""


def solve_gauss(A, b, full=False):
    """Гаусс с выбором главного элемента. Возврат (x, steps, ok, msg)."""
    n = len(A)
    Aug = [A[i][:] + [b[i]] for i in range(n)]
    steps = [("Расширенная матрица [A | b]", fmt_mat(Aug), "начало")]
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(Aug[i][k]))
        if abs(Aug[p][k]) < 1e-13:
            return None, steps, False, "Вырожденная система на шаге %d" % (k + 1)
        if p != k:
            Aug[k], Aug[p] = Aug[p], Aug[k]
            steps.append(("Перестановка строк %d ↔ %d (главный элемент %s)"
                          % (k + 1, p + 1, nf(Aug[k][k])), fmt_mat(Aug),
                          "частичный выбор главного элемента"))
        for i in range(k + 1, n):
            m = Aug[i][k] / Aug[k][k]
            if abs(m) < 1e-18:
                continue
            Aug[i] = [a - m * c for a, c in zip(Aug[i], Aug[k])]
            steps.append(("R%d −= (%s)·R%d" % (i + 1, nf(m), k + 1), fmt_mat(Aug),
                          "обнуление столбца %d" % (k + 1)))
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = Aug[i][n] - sum(Aug[i][j] * x[j] for j in range(i + 1, n))
        x[i] = s / Aug[i][i]
        steps.append(("Обратный ход: x%d = (%s − Σ)/%s = %s"
                      % (i + 1, nf(Aug[i][n]), nf(Aug[i][i]), nf(x[i], 8)),
                      "", "подстановка известных x"))
    return x, steps, True, ""


def solve_jordan(A, b):
    """Гаусс–Жордан: сразу [A|b] → [I|x]."""
    n = len(A)
    Aug = [A[i][:] + [b[i]] for i in range(n)]
    steps = [("Расширенная матрица [A | b]", fmt_mat(Aug), "начало")]
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(Aug[i][k]))
        if abs(Aug[p][k]) < 1e-13:
            return None, steps, False, "Вырожденная система"
        if p != k:
            Aug[k], Aug[p] = Aug[p], Aug[k]
            steps.append(("Перестановка строк %d ↔ %d" % (k + 1, p + 1), fmt_mat(Aug), ""))
        d = Aug[k][k]
        Aug[k] = [v / d for v in Aug[k]]
        steps.append(("R%d ÷= %s" % (k + 1, nf(d)), fmt_mat(Aug), "нормировка"))
        for i in range(n):
            if i != k and abs(Aug[i][k]) > 1e-18:
                f = Aug[i][k]
                Aug[i] = [a - f * c for a, c in zip(Aug[i], Aug[k])]
                steps.append(("R%d −= (%s)·R%d" % (i + 1, nf(f), k + 1), fmt_mat(Aug),
                              "обнуление столбца %d вверх и вниз" % (k + 1)))
    x = [r[n] for r in Aug]
    steps.append(("Матрица приведена к I", fmt_mat(Aug), "последний столбец = решение"))
    return x, steps, True, ""


def solve_cramer(A, b):
    detA, stepsA, sing = det_steps(A)
    steps = [("Определитель системы det A", fmt_mat(A), "см. шаги ниже")] + stepsA
    if sing or abs(detA) < 1e-13:
        return None, steps, False, "det A ≈ 0 — метод Крамера неприменим"
    n = len(A)
    x = []
    for i in range(n):
        Ai = [r[:] for r in A]
        for r in range(n):
            Ai[r][i] = b[r]
        di, si, s2 = det_steps(Ai)
        steps.append(("Матрица A%d (столбец %d заменён на b)" % (i + 1, i + 1),
                      fmt_mat(Ai), "det A%d = %s" % (i + 1, nf(di, 8))))
        steps += si
        x.append(di / detA)
        steps.append(("x%d = det A%d / det A = %s / %s = %s"
                      % (i + 1, i + 1, nf(di, 6), nf(detA, 6), nf(x[i], 8)), "", ""))
    return x, steps, True, ""


def solve_inverse(A, b):
    Ainv, steps, ok, msg = inverse_steps(A)
    if not ok:
        return None, steps, False, msg
    x = [sum(Ainv[i][j] * b[j] for j in range(len(b))) for i in range(len(A))]
    steps.append(("x = A⁻¹ · b", fmt_mat([[v] for v in x]),
                  "умножение обратной матрицы на вектор b"))
    return x, steps, True, ""


def solve_lu(A, b):
    L, U, steps, ok, msg = lu_steps(A)
    if not ok:
        return None, steps, False, msg
    n = len(A)
    y = [0.0] * n
    for i in range(n):
        y[i] = b[i] - sum(L[i][k] * y[k] for k in range(i))
        steps.append(("Прямой ход Ly=b:  y%d = %s" % (i + 1, nf(y[i], 8)), "", ""))
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (y[i] - sum(U[i][k] * x[k] for k in range(i + 1, n))) / U[i][i]
        steps.append(("Обратный ход Ux=y:  x%d = %s" % (i + 1, nf(x[i], 8)), "", ""))
    return x, steps, True, ""


METHODS = [
    ("gauss", "Гаусс (главный элемент)", solve_gauss),
    ("jordan", "Гаусс–Жордан", solve_jordan),
    ("cramer", "Крамер", solve_cramer),
    ("inverse", "Обратная матрица", solve_inverse),
    ("lu", "LU-разложение", solve_lu),
]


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
    bg = {"main": P["accent"], "ok": P["ok"], "warn": P["warn"], "bad": P["bad"]}.get(tone, P["panel"])
    fg = "#FFFFFF" if tone != "ghost" else P["text"]
    b = tk.Label(par, text=text, bg=bg, fg=fg, cursor="hand2",
                 font=("Segoe UI", 10 if big else 9, "bold"),
                 padx=12 if big else 10, pady=7 if big else 6,
                 highlightthickness=1, highlightbackground=P["line"])
    b.bind("<Enter>", lambda e: b.configure(bg=mix(bg, P["text"], .15)))
    b.bind("<Leave>", lambda e: b.configure(bg=bg))
    b.bind("<Button-1>", lambda e: cmd())
    return b


# ══════════════════ окно ══════════════════
class LinAlg(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self.n = 3
        self.A = [[0.0] * 3 for _ in range(3)]
        self.b = [0.0] * 3
        self.steps = []
        self.last_x = None
        self._pc_skip = True
        self.title("🧮 Линейная алгебра — СЛАУ любой размерности")
        self.geometry("1360x900")
        self.minsize(1080, 660)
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
        s.configure("LA.Treeview", background=P["panel"], fieldbackground=P["panel"],
                    foreground=P["text"], rowheight=25, borderwidth=0, font=("Consolas", 9))
        s.configure("LA.Treeview.Heading", background=P["head"], foreground="#FFFFFF",
                    font=("Segoe UI", 9, "bold"), relief="flat", padding=6)
        s.map("LA.Treeview", background=[("selected", P["accent"])],
              foreground=[("selected", "#FFFFFF")])
        s.configure("LA.TNotebook", background=P["bg"], borderwidth=0)
        s.configure("LA.TNotebook.Tab", background=P["panel"], foreground=P["muted"],
                    padding=[14, 8], font=("Segoe UI", 9, "bold"))
        s.map("LA.TNotebook.Tab", background=[("selected", P["accent"])],
              foreground=[("selected", "#FFFFFF")])
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.set_size(3)
        self.fill_demo()

    # ---------- каркас ----------
    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="🧮  СЛАУ · КРАМЕР · ОБРАТНАЯ · ГАУСС · ЖОРДАН · LU",
                 bg=P["head"], fg="#FFFFFF", font=("Segoe UI", 13, "bold")
                 ).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9), justify="left",
                 text="Размер 2…12. Вводите матрицу и b, выбирайте метод — получите решение, "
                      "невязку по строкам и полный пошаговый разбор."
                 ).pack(anchor="w", padx=16, pady=(0, 10))

        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        tk.Label(top, text="N =", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=(14, 4), pady=8)
        chip(top, "−", lambda: self.set_size(self.n - 1), P).pack(side="left", padx=2)
        self.nlab = tk.Label(top, text="3", bg=P["panel"], fg=P["accent"],
                             font=("Consolas", 12, "bold"), width=3)
        self.nlab.pack(side="left")
        chip(top, "+", lambda: self.set_size(self.n + 1), P).pack(side="left", padx=2)
        tk.Label(top, text="   Метод:", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 10)).pack(side="left", padx=(14, 4))
        self.mvar = tk.StringVar(value="Гаусс (главный элемент)")
        cb = ttk.Combobox(top, textvariable=self.mvar, state="readonly", width=24,
                          values=[m[1] for m in METHODS])
        cb.pack(side="left")
        chip(top, "▶ Решить", self.solve, P, "ok", True).pack(side="left", padx=10)
        chip(top, "⇄ Все методы", self.compare, P, "main").pack(side="left", padx=4)
        chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)

        fill = tk.Frame(self, bg=P["bg"]); fill.pack(fill="x", padx=12, pady=6)
        for txt, cmd, tone in (("🧹 Очистить", lambda: self.fill("zero"), "ghost"),
                               ("I Единичная", lambda: self.fill("eye"), "ghost"),
                               ("◧ Диагональная", lambda: self.fill("diag"), "ghost"),
                               ("🎲 Случайная с ответом", lambda: self.fill("rand"), "main"),
                               ("📋 Из буфера", self.from_clip, "ghost"),
                               ("📂 Из CSV", self.from_csv, "ghost"),
                               ("📤 Экспорт", self.export, "ghost")):
            chip(fill, txt, cmd, P, tone).pack(side="left", padx=3)
        self.diag = tk.Label(fill, text="", bg=P["bg"], fg=P["muted"], font=("Segoe UI", 9))
        self.diag.pack(side="left", padx=14)

        body = tk.Frame(self, bg=P["bg"]); body.pack(fill="both", expand=True, padx=12)
        left = tk.Frame(body, bg=P["panel"], highlightthickness=1,
                        highlightbackground=P["line"])
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self._build_grid(left)

        right = tk.Frame(body, bg=P["bg"], width=430); right.pack(side="right", fill="y")
        right.pack_propagate(False)
        self.nb = ttk.Notebook(right, style="LA.TNotebook")
        self.nb.pack(fill="both", expand=True)
        t_res = tk.Frame(self.nb, bg=P["bg"]); self.nb.add(t_res, text="✅ Решение")
        t_st = tk.Frame(self.nb, bg=P["bg"]); self.nb.add(t_st, text="📐 Шаги")
        t_tool = tk.Frame(self.nb, bg=P["bg"]); self.nb.add(t_tool, text="🧰 Инструменты")
        t_cmp = tk.Frame(self.nb, bg=P["bg"]); self.nb.add(t_cmp, text="⇄ Сравнение")
        self._build_res(t_res)
        self._build_steps(t_st)
        self._build_tools(t_tool)
        self._build_cmp(t_cmp)

    def _build_grid(self, parent):
        P = self.P
        wrap = tk.Frame(parent, bg=P["panel"])
        wrap.pack(fill="both", expand=True, padx=8, pady=8)
        self.gcv = tk.Canvas(wrap, bg=P["panel"], highlightthickness=0)
        gv = ttk.Scrollbar(wrap, orient="vertical", command=self.gcv.yview)
        gh = ttk.Scrollbar(wrap, orient="horizontal", command=self.gcv.xview)
        self.gcv.configure(yscrollcommand=gv.set, xscrollcommand=gh.set)
        gv.pack(side="right", fill="y")
        gh.pack(side="bottom", fill="x")
        self.gcv.pack(side="left", fill="both", expand=True)
        self.gframe = tk.Frame(self.gcv, bg=P["panel"])
        self.gwin = self.gcv.create_window((0, 0), window=self.gframe, anchor="nw")
        self.gframe.bind("<Configure>", lambda e: self._sync_scroll())
        self.gcv.bind("<Configure>", lambda e: self._fit_width())
        self.gcv.bind("<MouseWheel>", self._wheel)
        self.gframe.bind("<MouseWheel>", self._wheel)

    def _wheel(self, ev):
        try:
            if ev.state & 0x0001:                      # Shift — листать вбок
                self.gcv.xview_scroll(-1 if ev.delta > 0 else 1, "units")
            else:
                self.gcv.yview_scroll(-2 if ev.delta > 0 else 2, "units")
        except Exception:
            pass
        return "break"
    def _fit_width(self):
        try:
            w = max(self.gcv.winfo_width(), self.gframe.winfo_reqwidth())
            self.gcv.itemconfig(self.gwin, width=w)
            self._sync_scroll()
        except Exception:
            pass
    def _sync_scroll(self):
        try:
            self.gframe.update_idletasks()
            self.gcv.configure(scrollregion=self.gcv.bbox("all"))
        except Exception:
            pass
        for w in (self.gcv, self.gframe):
            w.bind("<MouseWheel>", lambda e: self.gcv.yview_scroll(
                -2 if e.delta > 0 else 2, "units"))

    def _build_res(self, p):
        P = self.P
        tk.Label(p, text="РЕШЕНИЕ x", bg=P["bg"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(8, 2))
        self.res_x = tk.Text(p, height=7, bg=P["code"], fg=P["ok"], font=("Consolas", 11),
                             relief="flat", padx=10, pady=6, insertwidth=0)
        self.res_x.pack(fill="x", padx=10)
        tk.Label(p, text="НЕВЯЗКА ПО СТРОКАМ  |A·x − b|", bg=P["bg"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10, 2))
        self.res_r = tk.Text(p, height=7, bg=P["code"], fg=P["text"], font=("Consolas", 10),
                             relief="flat", padx=10, pady=6, insertwidth=0)
        self.res_r.pack(fill="x", padx=10)
        tk.Label(p, text="ДИАГНОСТИКА", bg=P["bg"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10, 2))
        self.res_d = tk.Text(p, height=8, bg=P["panel"], fg=P["text"], font=("Segoe UI", 9),
                             relief="flat", padx=10, pady=6, wrap="word", insertwidth=0)
        self.res_d.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _build_steps(self, p):
        P = self.P
        top = tk.Frame(p, bg=P["bg"]); top.pack(fill="x", pady=4)
        chip(top, "⬅", lambda: self._smove(-1), P).pack(side="left", padx=3)
        chip(top, "➡", lambda: self._smove(1), P).pack(side="left", padx=3)
        self.slab = tk.Label(top, text="", bg=P["bg"], fg=P["muted"], font=("Consolas", 9))
        self.slab.pack(side="left", padx=10)
        self.step_txt = tk.Text(p, bg=P["panel"], fg=P["text"], font=("Consolas", 10),
                                wrap="none", padx=12, pady=10, relief="flat", insertwidth=0)
        vs = ttk.Scrollbar(p, orient="vertical", command=self.step_txt.yview)
        hs = ttk.Scrollbar(p, orient="horizontal", command=self.step_txt.xview)
        self.step_txt.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y"); hs.pack(side="bottom", fill="x")
        self.step_txt.pack(fill="both", expand=True)
        self.step_txt.tag_configure("h", font=("Segoe UI", 12, "bold"), foreground=P["accent"])
        self.step_txt.tag_configure("m", font=("Consolas", 10), foreground=P["ok"],
                                    background=P["code"])
        self.step_txt.tag_configure("n", foreground=P["muted"], font=("Segoe UI", 9))
        self.step_txt.bind("<Key>", lambda e: None if (e.state & 4 and e.keysym.lower() in ("c", "a")) else "break")

    def _build_tools(self, p):
        P = self.P
        top = tk.Frame(p, bg=P["bg"]); top.pack(fill="x", pady=4)
        chip(top, "🔄 Пересчитать", self.tools, P, "main").pack(side="left", padx=3)
        self.tool_txt = tk.Text(p, bg=P["panel"], fg=P["text"], font=("Consolas", 10),
                                wrap="none", padx=12, pady=10, relief="flat", insertwidth=0)
        vs = ttk.Scrollbar(p, orient="vertical", command=self.tool_txt.yview)
        self.tool_txt.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); self.tool_txt.pack(fill="both", expand=True)

    def _build_cmp(self, p):
        P = self.P
        self.cmp_tv = ttk.Treeview(p, columns=("m", "x", "res", "ms", "ok"),
                                   show="headings", style="LA.Treeview")
        for c, h, w in (("m", "Метод", 150), ("x", "x (первые компоненты)", 190),
                        ("res", "‖A·x−b‖", 90), ("ms", "мс", 60), ("ok", "Итог", 60)):
            self.cmp_tv.heading(c, text=h); self.cmp_tv.column(c, width=w)
        self.cmp_tv.pack(fill="both", expand=True, padx=6, pady=6)
        self.cmp_tv.tag_configure("ok", foreground=P["ok"])
        self.cmp_tv.tag_configure("bad", foreground=P["bad"])

    # ---------- сетка ----------
    def set_size(self, n):
        n = max(MINS, min(MAXN, int(n)))
        old_a, old_b = self.A, self.b
        self.n = n
        self.A = [[(old_a[i][j] if i < len(old_a) and j < len(old_a[i]) else 0.0)
                   for j in range(n)] for i in range(n)]
        self.b = [(old_b[i] if i < len(old_b) else 0.0) for i in range(n)]
        self.nlab.config(text=str(n))
        for w in self.gframe.winfo_children():
            w.destroy()
        self.Ae, self.be = [], []
        P = self.P["panel"]
        tk.Label(self.gframe, text="", bg=P).grid(row=0, column=0)
        for j in range(n):
            tk.Label(self.gframe, text="x%d" % (j + 1), bg=P, fg=self.P["accent"],
                     font=("Segoe UI", 9, "bold"), width=8).grid(row=0, column=j + 1)
        tk.Label(self.gframe, text="b", bg=P, fg=self.P["warn"],
                 font=("Segoe UI", 9, "bold"), width=7).grid(row=0, column=n + 1)
        for i in range(n):
            tk.Label(self.gframe, text="стр %d" % (i + 1), bg=P, fg=self.P["muted"],
                     font=("Segoe UI", 8), anchor="e").grid(row=i + 1, column=0,
                                                            padx=(0, 4), sticky="e")
            row = []
            for j in range(n):
                e = tk.Entry(self.gframe, width=8, justify="right", font=("Consolas", 10),
                             bg=self.P["entry"], fg=self.P["text"], relief="flat",
                             insertbackground=self.P["accent"], highlightthickness=1,
                             highlightbackground=self.P["line"],
                             highlightcolor=self.P["accent"])
                e.grid(row=i + 1, column=j + 1, padx=1, pady=1)
                e.bind("<KeyRelease>", lambda ev, i=i, j=j: self._nav(ev, i, j, False))
                e.bind("<MouseWheel>", self._wheel)
                row.append(e)
            self.Ae.append(row)
            eb = tk.Entry(self.gframe, width=7, justify="right", font=("Consolas", 10),
                          bg=mix(self.P["entry"], self.P["warn"], .12), fg=self.P["warn"],
                          relief="flat", insertbackground=self.P["accent"],
                          highlightthickness=1, highlightbackground=self.P["line"])
            eb.grid(row=i + 1, column=n + 1, padx=(6, 1), pady=1)
            eb.bind("<KeyRelease>", lambda ev, i=i: self._nav(ev, i, 0, True))
            eb.bind("<MouseWheel>", self._wheel)
            self.be.append(eb)
        self.gframe.update_idletasks()
        self._fit_width()
        self._put()

    def _nav(self, ev, i, j, is_b):
        k = ev.keysym
        n = self.n
        if k == "Return" or k == "Tab" or k == "Right":
            ni, nj = (i, j + 1) if not is_b else (i + 1, 0)
            if is_b:
                self._focus_b(min(ni, n - 1))
            elif nj >= n:
                self._focus_b(i)
            else:
                self._focus_a(i, nj)
            return "break"
        if k == "Left":
            if is_b:
                self._focus_a(i, n - 1)
            elif j == 0:
                self._focus_b(max(0, i - 1))
            else:
                self._focus_a(i, j - 1)
            return "break"
        if k == "Down":
            ni = min(n - 1, i + 1)
            self._focus_b(ni) if is_b else self._focus_a(ni, j)
            return "break"
        if k == "Up":
            ni = max(0, i - 1)
            self._focus_b(ni) if is_b else self._focus_a(ni, j)
            return "break"
        return None

    def _focus_a(self, i, j):
        try:
            self.Ae[i][j].focus_set()
        except Exception:
            pass

    def _focus_b(self, i):
        try:
            self.be[i].focus_set()
        except Exception:
            pass

    def _read(self):
        A, b = [], []
        for i in range(self.n):
            row = []
            for j in range(self.n):
                try:
                    row.append(float(self.Ae[i][j].get().replace(",", ".") or 0))
                except Exception:
                    return None, None, "Ячейка a[%d][%d] не число" % (i + 1, j + 1)
            A.append(row)
            try:
                b.append(float(self.be[i].get().replace(",", ".") or 0))
            except Exception:
                return None, None, "Ячейка b[%d] не число" % (i + 1)
        return A, b, ""

    def _put(self):
        for i in range(self.n):
            for j in range(self.n):
                self.Ae[i][j].delete(0, "end")
                self.Ae[i][j].insert(0, nf(self.A[i][j], 4))
            self.be[i].delete(0, "end")
            self.be[i].insert(0, nf(self.b[i], 4))

    # ---------- заполнение ----------
    def fill(self, kind):
        n = self.n
        if kind == "zero":
            self.A = [[0.0] * n for _ in range(n)]; self.b = [0.0] * n
        elif kind == "eye":
            self.A = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
            self.b = [float(i + 1) for i in range(n)]
        elif kind == "diag":
            self.A = [[(float(i + 2) if i == j else 0.0) for j in range(n)] for i in range(n)]
            self.b = [float((i + 2) * (i + 1)) for i in range(n)]
        elif kind == "rand":
            self._random_solvable()
        self._put()
        self.diag.config(text="заполнено: " + kind)

    def _random_solvable(self):
        n = self.n
        rng = random.Random()
        for _ in range(200):
            xs = [float(rng.randint(-9, 9)) for _ in range(n)]
            A = [[float(rng.randint(-9, 9)) for _ in range(n)] for _ in range(n)]
            d, _, sing = det_steps(A)
            if sing or abs(d) < 1:
                continue
            try:
                Ai, _, ok, _ = inverse_steps(A)
                if not ok:
                    continue
                cond = norm1(A) * norm1(Ai)
                if cond > 1e8:
                    continue
            except Exception:
                continue
            b = [sum(A[i][j] * xs[j] for j in range(n)) for i in range(n)]
            self.A, self.b = A, b
            return True
        messagebox.showwarning("Генератор", "Не удалось подобрать хорошо обусловленную "
                                            "матрицу для N=%d" % n, parent=self)
        return False

    def _parse_block(self, text):
        rows = []
        for line in text.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            parts = [p for p in line.replace(";", "\t").replace(",", "\t").split("\t") if p.strip()]
            try:
                rows.append([float(p) for p in parts])
            except Exception:
                continue
        return rows

    def from_clip(self):
        try:
            text = self.clipboard_get()
        except Exception:
            messagebox.showwarning("Буфер", "Буфер обмена пуст", parent=self); return
        self._load_rows(self._parse_block(text))

    def from_csv(self):
        fp = filedialog.askopenfilename(parent=self, filetypes=[("CSV", "*.csv"), ("TXT", "*.txt")])
        if not fp:
            return
        try:
            with open(fp, encoding="utf-8-sig") as fh:
                self._load_rows(self._parse_block(fh.read()))
        except Exception as ex:
            messagebox.showerror("CSV", str(ex), parent=self)

    def _load_rows(self, rows):
        if not rows:
            messagebox.showwarning("Импорт", "Не удалось разобрать числа", parent=self); return
        n = len(rows)
        if any(len(r) != n + 1 for r in rows):
            messagebox.showwarning("Импорт", "Ожидается N строк по N+1 чисел (A и b)", parent=self)
            return
        if not (MINS <= n <= MAXN):
            messagebox.showwarning("Импорт", "N должно быть от %d до %d" % (MINS, MAXN), parent=self)
            return
        self.set_size(n)
        self.A = [r[:n] for r in rows]
        self.b = [r[n] for r in rows]
        self._put()
        self.diag.config(text="импортировано N=%d" % n)

    def fill_demo(self):
        self.A = [[4.0, -1.0, 1.0], [2.0, 5.0, -2.0], [1.0, 2.0, 4.0]]
        self.b = [12.0, 9.0, 1.0]
        self._put()

    # ---------- решение ----------
    def solve(self, method_name=None):
        A, b, err = self._read()
        if err:
            messagebox.showwarning("Ввод", err, parent=self); return
        self.A, self.b = A, b
        name = method_name or self.mvar.get()
        fn = next((m[2] for m in METHODS if m[1] == name), solve_gauss)
        t0 = time.perf_counter()
        x, steps, ok, msg = fn(A, b)
        ms = (time.perf_counter() - t0) * 1000
        self.steps = steps
        self._show_steps()
        self.nb.select(0)
        self._show_res(A, b, x, ok, msg, name, ms)

    def _show_res(self, A, b, x, ok, msg, name, ms):
        P = self.P
        rx, rr, rd = self.res_x, self.res_r, self.res_d
        rx.configure(height=min(14, max(4, len(b))))
        rr.configure(height=min(14, max(4, len(b))))
        for t in (rx, rr, rd):
            t.configure(state=tk.NORMAL); t.delete("1.0", "end")
        if not ok:
            rx.insert("1.0", "нет решения")
            rd.insert("1.0", "❌ " + msg + "\n\nПроверьте: det A, ранги, согласованность.")
            rd.configure(fg=P["bad"])
            for t in (rx, rr, rd):
                t.configure(state=tk.DISABLED)
            self.diag.config(text="❌ " + msg)
            return
        self.last_x = x
        n = len(x)
        rx.insert("1.0", "\n".join("x%d = %s" % (i + 1, nf(v, 8)) for i, v in enumerate(x)))
        tol = 1e-6 * max(1.0, max((abs(v) for v in b), default=1.0))
        bad = 0
        for i in range(n):
            r = sum(A[i][j] * x[j] for j in range(n)) - b[i]
            good = abs(r) <= tol
            bad += not good
            rr.insert("end", "строка %d:  |%s − %s| = %s   %s\n"
                      % (i + 1, nf(sum(A[i][j] * x[j] for j in range(n)), 6),
                         nf(b[i], 6), nf(abs(r), 3), "✅" if good else "❌"))
        d, _, sing = det_steps(A)
        rk = rank_of(A)
        rkb = rank_of([A[i][:] + [b[i]] for i in range(n)])
        lines = ["Метод: %s   (%.1f мс)" % (name, ms),
                 "det A = %s" % nf(d, 8),
                 "rank A = %d,  rank [A|b] = %d" % (rk, rkb),
                 "невязок выше допуска: %d" % bad]
        if sing or abs(d) < 1e-12:
            lines.append("⚠ матрица вырождена")
        if rk != rkb:
            lines.append("❌ система несовместна (ранги различаются)")
        try:
            Ai, _, iok, _ = inverse_steps(A)
            if iok:
                cond = norm1(A) * norm1(Ai)
                lines.append("cond(A) ≈ %s" % nf(cond, 4))
                if cond > 1e10:
                    lines.append("⚠ плохо обусловлена: доверяйте ~%d знакам"
                                 % max(1, 16 - int(math.log10(cond))))
        except Exception:
            pass
        rd.insert("1.0", "\n".join(lines))
        rd.configure(fg=P["bad"] if bad or rk != rkb else P["text"])
        for t in (rx, rr, rd):
            t.configure(state=tk.DISABLED)
        self.diag.config(text="✅ %s · %d неизвестных · %.1f мс" % (name, n, ms))

    def _show_steps(self):
        t = self.step_txt
        t.configure(state=tk.NORMAL); t.delete("1.0", "end")
        for k, (title, mat, note) in enumerate(self.steps):
            t.insert("end", "%2d. %s\n" % (k + 1, title), "h")
            if mat:
                t.insert("end", mat + "\n", "m")
            if note:
                t.insert("end", "    " + note + "\n", "n")
            t.insert("end", "\n")
        t.configure(state=tk.DISABLED)
        t.see("1.0")
        self.slab.config(text="шагов: %d" % len(self.steps))

    def _smove(self, d):
        pass

    def compare(self):
        A, b, err = self._read()
        if err:
            messagebox.showwarning("Ввод", err, parent=self); return
        self.cmp_tv.delete(*self.cmp_tv.get_children())
        for key, name, fn in METHODS:
            t0 = time.perf_counter()
            try:
                x, _, ok, msg = fn(A, b)
            except Exception as ex:
                x, ok, msg = None, False, str(ex)[:60]
            ms = (time.perf_counter() - t0) * 1000
            if ok and x:
                res = math.sqrt(sum((sum(A[i][j] * x[j] for j in range(len(x))) - b[i]) ** 2
                                    for i in range(len(b))))
                xs = ", ".join(nf(v, 5) for v in x[:4]) + ("…" if len(x) > 4 else "")
                tag = "ok" if res < 1e-6 * max(1.0, norm1([b])) else "bad"
            else:
                res, xs, tag = None, msg or "—", "bad"
            self.cmp_tv.insert("", "end", values=(name, xs, nf(res, 3), "%.1f" % ms,
                                                  "✅" if tag == "ok" else "❌"), tags=(tag,))
        self.nb.select(3)

    def tools(self):
        A, b, err = self._read()
        if err:
            return
        t = self.tool_txt
        t.configure(state=tk.NORMAL); t.delete("1.0", "end")
        d, _, sing = det_steps(A)
        rk = rank_of(A)
        tr = sum(A[i][i] for i in range(self.n))
        At = [list(r) for r in zip(*A)]
        L = ["ОПРЕДЕЛИТЕЛЬ  det A = %s%s" % (nf(d, 8), "  (вырождена)" if sing else ""),
             "РАНГ  rank A = %d" % rk,
             "СЛЕД  tr A = %s" % nf(tr, 6),
             "", "ТРАНСПОНИРОВАННАЯ Aᵀ:", fmt_mat(At), ""]
        Ai, _, iok, imsg = inverse_steps(A)
        if iok:
            cond = norm1(A) * norm1(Ai)
            L += ["ОБРАТНАЯ A⁻¹:", fmt_mat(Ai, 6), "",
                  "ЧИСЛО ОБУСЛОВЛЕННОСТИ  cond ≈ %s" % nf(cond, 4)]
            if cond > 1e10:
                L.append("⚠ плохо обусловлена")
        else:
            L += ["ОБРАТНАЯ: " + imsg]
        t.insert("1.0", "\n".join(L))
        t.configure(state=tk.DISABLED)

    def export(self):
        A, b, err = self._read()
        if err:
            return
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                                          filetypes=[("CSV", "*.csv"), ("Markdown", "*.md"),
                                                     ("LaTeX", "*.tex"), ("JSON", "*.json"),
                                                     ("Текст", "*.txt")])
        if not fp:
            return
        ext = fp.lower().rsplit(".", 1)[-1]
        try:
            if ext == "csv":
                with open(fp, "w", newline="", encoding="utf-8-sig") as fh:
                    w = csv.writer(fh)
                    for i in range(self.n):
                        w.writerow(A[i] + [b[i]])
            elif ext == "md":
                L = ["| " + " | ".join("x%d" % (j + 1) for j in range(self.n)) + " | b |"]
                L.append("|" + "---|" * (self.n + 1))
                for i in range(self.n):
                    L.append("| " + " | ".join(nf(v) for v in A[i]) + " | " + nf(b[i]) + " |")
                if self.last_x:
                    L += ["", "Решение: " + ", ".join(nf(v, 8) for v in self.last_x)]
                open(fp, "w", encoding="utf-8").write("\n".join(L))
            elif ext == "tex":
                L = ["\\begin{pmatrix}"]
                L += [" & ".join(nf(v) for v in r) + " \\\\" for r in A]
                L += ["\\end{pmatrix}", "x = ", "\\begin{pmatrix}"]
                L += [(nf(v, 8) if self.last_x else "0") + " \\\\" for v in
                      (self.last_x or [0] * self.n)]
                L += ["\\end{pmatrix}"]
                open(fp, "w", encoding="utf-8").write("\n".join(L))
            elif ext == "json":
                json.dump({"A": A, "b": b, "x": self.last_x,
                           "steps": [{"t": s[0], "note": s[2]} for s in self.steps]},
                          open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            else:
                L = ["СЛАУ N=%d" % self.n, fmt_mat(A), "", "b = " + ", ".join(nf(v) for v in b)]
                if self.last_x:
                    L += ["", "x = " + ", ".join(nf(v, 8) for v in self.last_x)]
                L += ["", "ШАГИ:"]
                L += ["%d. %s%s" % (k + 1, s[0], ("\n" + s[1]) if s[1] else "")
                      for k, s in enumerate(self.steps)]
                open(fp, "w", encoding="utf-8").write("\n".join(L))
            messagebox.showinfo("Сохранено", fp, parent=self)
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex), parent=self)

    def _close(self):
        try:
            self.app._la_win = None
        except Exception:
            pass
        self.destroy()


# ══════════════════ фикс графика + установка ══════════════════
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
    def sv_(x):
        try:
            y = f(x)
            if isinstance(y, complex):
                return math.nan
            y = float(y)
            return y if math.isfinite(y) else math.nan
        except Exception:
            return math.nan
    segs, cur, prev = [], [], None
    ry = G["y1"] - G["y0"]
    for i in range(n + 1):
        x = G["x0"] + (G["x1"] - G["x0"]) * i / n
        y = sv_(x)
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


def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)

    if not hasattr(cls, "_geom"):
        cls._geom = getattr(cls, "_nm_geom", None) or _geom_fb
    if not hasattr(cls, "_series"):
        cls._series = getattr(cls, "_nm_series", None) or _series_fb

    def open_linalg(self):
        w = getattr(self, "_la_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._la_win = LinAlg(self, icon)
        except Exception as ex:
            messagebox.showerror("Линейная алгебра", str(ex))
    cls.open_linalg = open_linalg

    _oi = cls.__init__

    def __init__(self, root):
        self._la_win = None
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="🧮 СЛАУ", command=self.open_linalg,
                      bg="#FEF3C7", fg="#92400E", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="Крамер · обратная · Гаусс · Жордан · LU · N до 12 · шаги",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-m>", lambda e: self.open_linalg())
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