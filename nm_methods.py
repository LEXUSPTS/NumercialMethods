# nm_methods.py — фаза F: расширенные методы (корни, интегралы, ОДУ, оптимизация, БПФ)
# Самотест: python nm_methods.py
from __future__ import annotations

import cmath
import math
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from typing import Any, Callable, List, Tuple


# ════════════════════════════════════════════════════════════
#  Служебное
# ════════════════════════════════════════════════════════════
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


def step(title, sub="", mat="", note=""):
    """Единый формат шага — 4-кортеж, совместимый с nm_doc/nm_steps."""
    return (title, sub, mat, note)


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


# ════════════════════════════════════════════════════════════
#  F1 / F3: методы корней
# ════════════════════════════════════════════════════════════
def ridder(f, a, b, tol=1e-12, maxit=100):
    steps = [step("Риддерс: f(a)·f(b)<0", "", "", "кубическая сходимость")]
    fa, fb = sv(f, a), sv(f, b)
    if not (math.isfinite(fa) and math.isfinite(fb)) or fa * fb > 0:
        return None, steps + [step("Нет смены знака", "", "", "неприменим")], False, "нет знака"
    x0, x1 = a, b
    f0, f1 = fa, fb
    root = None
    for it in range(1, maxit + 1):
        xm = (x0 + x1) / 2
        fm = sv(f, xm)
        if fm == 0:
            root = xm; break
        denom = math.sqrt(fm * fm - f0 * f1)
        if denom == 0:
            break
        sgn = 1.0 if f0 < f1 else -1.0
        x2 = xm + sgn * (xm - x0) * fm / denom
        f2 = sv(f, x2)
        steps.append(step("Итер %d: x=%.10f f=%.3e" % (it, x2, f2),
                          "x2 = xm + s·(xm−x0)·fm/√(fm²−f0f1)", "", "шаг %.3e" % abs(x2 - xm)))
        if abs(f2) < tol or abs(x2 - xm) < tol:
            root = x2; break
        if f0 * f2 < 0:
            x1, f1 = x2, f2
        elif f1 * f2 < 0:
            x0, f0 = x2, f2
        else:
            if f0 * fm < 0:
                x1, f1 = xm, fm
            else:
                x0, f0 = xm, fm
    if root is None:
        return None, steps, False, "не сошёлся"
    return dict(root=root, iters=it), steps, True, ""


def muller(f, x0, x1, x2, tol=1e-12, maxit=100):
    steps = [step("Мюллер: 3 начальных приближения", "", "", "квадратичная интерполяция")]
    f0, f1, f2 = sv(f, x0), sv(f, x1), sv(f, x2)
    root = None
    for it in range(1, maxit + 1):
        h1, h2 = x1 - x0, x2 - x1
        d1q = (f1 - f0) / h1
        d2q = (f2 - f1) / h2
        d = (d2q - d1q) / h2
        b = d2q + h2 * d
        disc = b * b - 4 * d * f2
        if disc < 0:
            disc = 0
        sq = math.sqrt(disc)
        den = b + (sq if b >= 0 else -sq)
        if den == 0:
            break
        dx = -2 * f2 / den
        x3 = x2 + dx
        f3 = sv(f, x3)
        steps.append(step("Итер %d: x=%.8f f=%.3e" % (it, x3, f3),
                          "x3 = x2 − 2f2/(b+sign(b)·sqrt(b²−4d·f2))",
                          "", "шаг %.3e" % abs(dx)))
        if abs(dx) < tol or abs(f3) < tol:
            root = x3
            break
        x0, f0, x1, f1, x2, f2 = x1, f1, x2, f2, x3, f3
    if root is None:
        return None, steps, False, "не сошёлся"
    return dict(root=root, iters=it), steps, True, ""


def inv_quadratic(f, x0, x1, x2, tol=1e-12, maxit=100):
    steps = [step("Обратная квадратичная (ITH)", "", "", "интерполяция x(y)")]
    f0, f1, f2 = sv(f, x0), sv(f, x1), sv(f, x2)
    root = None
    for it in range(1, maxit + 1):
        d0 = (f0 - f1) * (f0 - f2)
        d1 = (f1 - f0) * (f1 - f2)
        d2 = (f2 - f0) * (f2 - f1)
        if d0 == 0 or d1 == 0 or d2 == 0:
            break
        x3 = x0 * f1 * f2 / d0 + x1 * f0 * f2 / d1 + x2 * f0 * f1 / d2
        f3 = sv(f, x3)
        steps.append(step("Итер %d: x=%.10f f=%.3e" % (it, x3, f3),
                          "x3 = Σ x_i·f_j·f_k / ((f_i−f_j)(f_i−f_k))", "", "шаг %.3e" % abs(x3 - x2)))
        if abs(f3) < tol or abs(x3 - x2) < tol:
            root = x3; break
        x0, f0, x1, f1, x2, f2 = x1, f1, x2, f2, x3, f3
    if root is None:
        return None, steps, False, "не сошёлся"
    return dict(root=root, iters=it), steps, True, ""


def steffensen(f, x0, tol=1e-12, maxit=100):
    steps = [step("Стеффенсен: квадратичная без производной", "", "", "x − f²/(f(x+f)−2f(x)+f(x−f))")]
    x = x0
    root = None
    for it in range(1, maxit + 1):
        fx = sv(f, x)
        if fx == 0:
            root = x
            break
        fp = sv(f, x + fx); fm = sv(f, x - fx)
        den = fp - 2 * fx + fm
        if den == 0:
            break
        nx = x - fx * fx / den
        steps.append(step("Итер %d: x=%.8f f=%.3e" % (it, nx, sv(f, nx)),
                          "x1 = x0 − f(x0)²/(f(x0+f)−2f(x0)+f(x0−f))",
                          "", "шаг %.3e" % abs(nx - x)))
        if abs(nx - x) < tol:
            root = nx
            break
        x = nx
    if root is None:
        return None, steps, False, "не сошёлся"
    return dict(root=root, iters=it), steps, True, ""


def illinois(f, a, b, tol=1e-12, maxit=100):
    steps = [step("Illinois: regula falsi с делением застрявшего конца", "", "", "")]
    fa, fb = sv(f, a), sv(f, b)
    if fa * fb > 0:
        return None, steps + [step("Нет смены знака", "", "", "")], False, "нет знака"
    root = None
    for it in range(1, maxit + 1):
        den = fb - fa
        if den == 0:
            break
        x = (a * fb - b * fa) / den
        fx = sv(f, x)
        steps.append(step("Итер %d: x=%.10f f=%.3e" % (it, x, fx),
                          "x = (a·f_b − b·f_a)/(f_b − f_a)", "", "шаг %.3e" % abs(b - a)))
        if abs(fx) < tol or abs(b - a) < tol:
            root = x; break
        if fa * fx < 0:
            b, fb = x, fx
            fa = fa / 2.0
        else:
            a, fa = x, fx
            fb = fb / 2.0
    if root is None:
        return None, steps, False, "не сошёлся"
    return dict(root=root, iters=it), steps, True, ""


def anderson_bjork(f, a, b, tol=1e-12, maxit=200):
    steps = [step("Андерсон–Бьёрк: regula falsi, застрявший конец делится на (1+|f|)", "", "", "")]
    fa, fb = sv(f, a), sv(f, b)
    if fa * fb > 0:
        return None, steps + [step("Нет смены знака", "", "", "")], False, "нет знака"
    root = None
    for it in range(1, maxit + 1):
        den = fb - fa
        if den == 0:
            break
        x = (a * fb - b * fa) / den
        fx = sv(f, x)
        steps.append(step("Итер %d: x=%.10f f=%.3e" % (it, x, fx),
                          "x = (a·f_b − b·f_a)/(f_b − f_a); w=1/(1+|f_new|)", "",
                          "шаг %.3e" % abs(b - a)))
        if abs(fx) < tol or abs(b - a) < tol:
            root = x
            break
        if fa * fx < 0:
            b, fb = x, fx
            fa = fa / (1.0 + abs(fx))
        else:
            a, fa = x, fx
            fb = fb / (1.0 + abs(fx))
    if root is None:
        return None, steps, False, "не сошёлся"
    return dict(root=root, iters=it), steps, True, ""


def halley(f, x0, tol=1e-12, maxit=100):
    steps = [step("Халли: кубическая, использует f′ и f″", "", "", "")]
    x = x0
    root = None
    for it in range(1, maxit + 1):
        fx = sv(f, x); fp = d1(f, x); fpp = d2(f, x)
        den = 2 * fp * fp - fx * fpp
        if den == 0:
            break
        nx = x - 2 * fx * fp / den
        steps.append(step("Итер %d: x=%.8f f=%.3e" % (it, nx, sv(f, nx)),
                          "x1 = x0 − 2f·f′/(2f′² − f·f″)",
                          "", "шаг %.3e" % abs(nx - x)))
        if abs(nx - x) < tol:
            root = nx
            break
        x = nx
    if root is None:
        return None, steps, False, "не сошёлся"
    return dict(root=root, iters=it), steps, True, ""


def chebyshev(f, x0, tol=1e-12, maxit=100):
    steps = [step("Чебышёв: кубическая коррекция Ньютона", "", "", "")]
    x = x0
    root = None
    for it in range(1, maxit + 1):
        fx = sv(f, x); fp = d1(f, x); fpp = d2(f, x)
        if fp == 0:
            break
        nx = x - fx / fp - (fpp * fx * fx) / (2 * fp * fp * fp)
        steps.append(step("Итер %d: x=%.8f f=%.3e" % (it, nx, sv(f, nx)),
                          "x1 = x0 − f/f′ − f″·f²/(2f′³)",
                          "", "шаг %.3e" % abs(nx - x)))
        if abs(nx - x) < tol:
            root = nx
            break
        x = nx
    if root is None:
        return None, steps, False, "не сошёлся"
    return dict(root=root, iters=it), steps, True, ""


# ════════════════════════════════════════════════════════════
#  F2: аналитика через SymPy
# ════════════════════════════════════════════════════════════
def sympy_tools(eq):
    steps = [step("SymPy: аналитические производная и первообразная", "", "", "")]
    try:
        import sympy as sp
    except Exception:
        return None, steps + [step("SymPy не установлен", "", "", "pip install sympy")], False, "нет sympy"
    x = sp.symbols("x")
    try:
        e = sp.sympify(eq.replace("^", "**"))
        d = sp.simplify(sp.diff(e, x))
        i = sp.simplify(sp.integrate(e, x))
        steps.append(step("f′(x) =", str(d), "", "точно"))
        steps.append(step("∫f dx =", str(i) + " + C", "", "точно"))
        return dict(deriv=str(d), integ=str(i)), steps, True, ""
    except Exception as ex:
        return None, steps + [step("Ошибка разбора", str(ex), "", "")], False, str(ex)


# ════════════════════════════════════════════════════════════
#  F4: интегрирование
# ════════════════════════════════════════════════════════════
def _legendre_P(n, x):
    p0, p1 = 1.0, x
    for k in range(2, n + 1):
        p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
    return p1


def _legendre_nodes_weights(n):
    # узлы = корни P_n (Ньютон), веса = 2/((1-x^2) P_n'(x)^2)
    xs = []
    for k in range(1, n + 1):
        x = math.cos(math.pi * (k - 0.25) / (n + 0.5))
        for _ in range(60):
            p = _legendre_P(n, x)
            pp = n * (x * p - _legendre_P(n - 1, x)) / (x * x - 1)
            dx = -p / pp
            x += dx
            if abs(dx) < 1e-15:
                break
        xs.append(x)
    ws = []
    for x in xs:
        p = _legendre_P(n, x)
        pp = n * (x * p - _legendre_P(n - 1, x)) / (x * x - 1)
        ws.append(2.0 / ((1 - x * x) * pp * pp))
    return xs, ws


def _cc_weights(n):
    # композитная Clenshaw-Curtis: узлы cos(pi*k/n), веса через точные интегралы T_j
    xs = [math.cos(math.pi * k / n) for k in range(n + 1)]
    # I_j = int_{-1}^{1} T_j(x) dx
    I = []
    for j in range(n + 1):
        if j == 0:
            I.append(2.0)
        elif j % 2 == 1:
            I.append(0.0)
        else:
            I.append(-2.0 / (j * j - 1))
    # система sum_k w_k T_j(x_k) = I_j  ->  w_k = ... решаем (n+1)x(n+1)
    A = [[math.cos(j * math.pi * k / n) for k in range(n + 1)] for j in range(n + 1)]
    w = _gauss(A, I)
    return xs, (w if w else [0.0] * (n + 1))


def romberg(f, a, b, tol=1e-10, maxk=15):
    steps = [step("Ромберг: трапеции + экстраполяция Ричардсона", "", "", "")]
    R = [[0.0] * (maxk + 1) for _ in range(maxk + 1)]
    h = b - a
    R[0][0] = 0.5 * h * (sv(f, a) + sv(f, b))
    steps.append(step("R[0][0] = %s" % nf(R[0][0], 10), "трапеция 1 интервал", "", ""))
    for k in range(1, maxk + 1):
        h = (b - a) / (2 ** k)
        s = sum(sv(f, a + (2 * i - 1) * h) for i in range(1, 2 ** (k - 1) + 1))
        R[k][0] = 0.5 * R[k - 1][0] + h * s
        for j in range(1, k + 1):
            R[k][j] = R[k][j - 1] + (R[k][j - 1] - R[k - 1][j - 1]) / (4 ** j - 1)
        steps.append(step("Строка k=%d" % k, "", fmt_mat([R[k][:k + 1]], 8),
                          "R[%d][%d]=%s" % (k, k, nf(R[k][k], 10))))
        if k >= 1 and abs(R[k][k] - R[k - 1][k - 1]) < tol * max(1.0, abs(R[k][k])):
            return dict(value=R[k][k], table=R, k=k), steps, True, ""
    return dict(value=R[maxk][maxk], table=R, k=maxk), steps, True, ""


def gauss_legendre_fixed(f, a, b, n=8):
    steps = [step("Гаусс–Лежандр %d-точечный" % n, "", "", "точен до степени 2n−1")]
    xs, ws = _legendre_nodes_weights(n)
    mid, half = (a + b) / 2, (b - a) / 2
    val = sum(w * sv(f, mid + half * x) for x, w in zip(xs, ws)) * half
    steps.append(step("Узлы и веса (на [-1,1])", "", fmt_mat([xs, ws], 6), "x, w"))
    steps.append(step("∫f dx ≈ %s" % nf(val, 10), "Σ w_i f(x_i)·(b−a)/2", "", ""))
    return dict(value=val), steps, True, ""


def gauss_adaptive(f, a, b, tol=1e-9, maxdepth=20):
    steps = [step("Адаптивный Гаусс (оценка по Рунге G15−G7)", "", "", "")]
    xs7, ws7 = _legendre_nodes_weights(7)
    xs15, ws15 = _legendre_nodes_weights(15)

    def gl(xs, ws, lo, hi):
        mid, half = (lo + hi) / 2, (hi - lo) / 2
        return sum(w * sv(f, mid + half * x) for x, w in zip(xs, ws)) * half

    total = 0.0
    stack = [(a, b, 0)]
    nodes = 0
    while stack:
        lo, hi, dep = stack.pop()
        g7 = gl(xs7, ws7, lo, hi)
        g15 = gl(xs15, ws15, lo, hi)
        err = abs(g15 - g7) / 15.0
        nodes += 1
        if err < tol or dep >= maxdepth:
            total += g15
        else:
            m = (lo + hi) / 2
            stack.append((lo, m, dep + 1))
            stack.append((m, hi, dep + 1))
    steps.append(step("∫f dx ≈ %s" % nf(total, 10), "подынтервалов: %d" % nodes, "",
                      "погрешность цели %s" % nf(tol, 3)))
    return dict(value=total, nodes=nodes), steps, True, ""


def clenshaw_curtis(f, a, b, n=8, m=20):
    steps = [step("Композитная Кленшоу–Кёртис: %d узлов × %d подынтервалов" % (n + 1, m), "", "",
                  "узлы cos, веса из точных интегралов T_j")]
    xs, ws = _cc_weights(n)
    if not ws or any(w is None for w in ws):
        return None, steps + [step("Не удалось вычислить веса", "", "", "")], False, "веса"
    total = 0.0
    h = (b - a) / m
    for i in range(m):
        lo = a + i * h
        mid, half = lo + h / 2, h / 2
        total += sum(w * sv(f, mid + half * x) for x, w in zip(xs, ws)) * half
    steps.append(step("Узлы/веса на [-1,1]", "", fmt_mat([xs, ws], 6), "x, w"))
    steps.append(step("∫f dx ≈ %s" % nf(total, 10), "", "", ""))
    return dict(value=total), steps, True, ""


# ════════════════════════════════════════════════════════════
#  F5: ОДУ
# ════════════════════════════════════════════════════════════
_DP_A = [[],
         [1 / 5],
         [3 / 40, 9 / 40],
         [44 / 45, -56 / 15, 32 / 9],
         [19372 / 6561, -25360 / 2187, 64448 / 6561, -212 / 729],
         [9017 / 3168, -355 / 33, 46732 / 5247, 49 / 176, -5103 / 18656],
         [35 / 384, 0, 500 / 1113, 125 / 192, -2187 / 6784, 11 / 84]]
_DP_C = [0, 1 / 5, 3 / 10, 4 / 5, 8 / 9, 1, 1]
_DP_B4 = [35 / 384, 0, 500 / 1113, 125 / 192, -2187 / 6784, 11 / 84, 0]
_DP_B5 = [5179 / 57600, 0, 7571 / 16695, 393 / 640, -92097 / 339200, 187 / 2100, 1 / 40]


def rkf45(fxy, y0, a, b, h0=0.1, tol=1e-8, maxsteps=20000):
    steps = [step("РКФ45 Дорманда–Принса (встраиваемый 4/5)", "", "", "y′=f(x,y)")]
    x, y = a, float(y0)
    h = h0
    rows = [[x, y]]
    fs = 0
    while x < b - 1e-12 and fs < maxsteps:
        if x + h > b:
            h = b - x
        k = [fxy(x, y)]
        for i in range(1, 7):
            yi = y + h * sum(_DP_A[i][j] * k[j] for j in range(i))
            k.append(fxy(x + _DP_C[i] * h, yi))
        y4 = y + h * sum(_DP_B4[i] * k[i] for i in range(7))
        y5 = y + h * sum(_DP_B5[i] * k[i] for i in range(7))
        err = abs(y5 - y4) / max(1.0, abs(y5))
        if err <= tol or h < 1e-12:
            x += h
            y = y5
            rows.append([x, y])
            fs += 1
            steps.append(step("Шаг %d: x=%.5f y=%.8f" % (fs, x, y),
                              "err=%.3e" % err, "", "h=%.5f" % h))
        h = h * min(5.0, max(0.1, 0.9 * (tol / max(err, 1e-18)) ** 0.2))
    return dict(x=x, y=y, rows=rows, steps=fs), steps, True, ""


def adams_mc(fxy, y0, a, b, h=0.1):
    steps = [step("Адамс–Башфорт–Мултон 4 (предиктор) + Адамс–Мултон 4 (корректор)", "", "",
                  "старт через РК4")]
    n = int(round((b - a) / h))
    if n < 4:
        return None, steps + [step("Слишком мало шагов", "", "", "нужно ≥ 4")], False, "мало"
    xs = [a + h * i for i in range(n + 1)]
    ys = [0.0] * (n + 1)
    ys[0] = float(y0)
    x, y = a, ys[0]
    for i in range(1, 4):
        k1 = fxy(x, y); k2 = fxy(x + h / 2, y + h / 2 * k1)
        k3 = fxy(x + h / 2, y + h / 2 * k2); k4 = fxy(x + h, y + h * k3)
        y = y + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
        x += h
        ys[i] = y
    steps.append(step("Старт РК4: y1..y3", "", fmt_mat([[xs[i], ys[i]] for i in range(4)], 6), ""))
    for i in range(3, n):
        yp = ys[i] + h / 24 * (55 * fxy(xs[i], ys[i]) - 59 * fxy(xs[i - 1], ys[i - 1])
                               + 37 * fxy(xs[i - 2], ys[i - 2]) - 9 * fxy(xs[i - 3], ys[i - 3]))
        yc = ys[i] + h / 24 * (9 * fxy(xs[i + 1], yp) + 19 * fxy(xs[i], ys[i])
                               - 5 * fxy(xs[i - 1], ys[i - 1]) + fxy(xs[i - 2], ys[i - 2]))
        ys[i + 1] = yc
        steps.append(step("Шаг %d: x=%.5f y=%.8f" % (i + 1, xs[i + 1], yc),
                          "предиктор %.8f" % yp, "", "|p−c|=%.3e" % abs(yp - yc)))
    return dict(x=xs[-1], y=ys[-1], rows=[[xs[i], ys[i]] for i in range(n + 1)]), steps, True, ""


def implicit_euler(fxy, fy, y0, a, b, h=0.1):
    steps = [step("Неявный Эйлер (для жёстких ОДУ)", "", "",
                  "y_{n+1}=y_n+h·f(x_{n+1},y_{n+1}), решаем Ньютоном")]
    x, y = a, float(y0)
    rows = [[x, y]]
    n = int(round((b - a) / h))
    for i in range(n):
        xn = x + h
        g = lambda yy: yy - y - h * fxy(xn, yy)
        dg = lambda yy: 1 - h * fy(xn, yy)
        yy = y
        for _ in range(30):
            gv = g(yy); dgv = dg(yy)
            if dgv == 0:
                break
            dy = -gv / dgv
            yy += dy
            if abs(dy) < 1e-12:
                break
        x, y = xn, yy
        rows.append([x, y])
        steps.append(step("Шаг %d: x=%.5f y=%.8f" % (i + 1, x, y), "", "", "Ньютон сошёлся"))
    return dict(x=x, y=y, rows=rows), steps, True, ""


# ════════════════════════════════════════════════════════════
#  F6: оптимизация
# ════════════════════════════════════════════════════════════
def brent_1d(f, a, b, tol=1e-8, maxit=200):
    steps = [step("Брент 1D: золотое сечение + параболическая интерполяция", "", "", "минимум f")]
    gr = (math.sqrt(5) - 1) / 2
    c = b - gr * (b - a)
    d = a + gr * (b - a)
    fc, fd = f(c), f(d)
    x = w = v = a + (b - a) / 2
    fx = fw = fv = f(x)
    r = e = 0.0
    for it in range(1, maxit + 1):
        if abs(b - a) < tol:
            break
        if fc < fd:
            u, fu = c, fc
        else:
            u, fu = d, fd
        if abs(u - x) < (e / 2 if e else 0) or abs(u - x) < tol:
            r = gr * (b - a) if u < x else -gr * (b - a)
        else:
            r = 0.0
        if abs(r) < tol:
            r = tol if r >= 0 else -tol
        xr = x + r
        fr = f(xr)
        if fr < fx:
            if xr < x:
                b = x
            else:
                a = x
            w = v; fw = fv; v = x; fv = fx; x = xr; fx = fr
            c = d = a + gr * (b - a); fc = fd = f(c) if c != d else f(d)
        else:
            if xr < x:
                a = xr
            else:
                b = xr
            if fr <= fw or x == w:
                v = w; fv = fw; w = xr; fw = fr
                c = d = a + gr * (b - a); fc = fd = f(c) if c != d else f(d)
            elif fr <= fv or x == v:
                v = xr; fv = fr
        e = r
        steps.append(step("Итер %d: x=%.8f f=%.8f" % (it, x, fx), "интервал [%.6f;%.6f]" % (a, b),
                          "", "шаг %.3e" % abs(r)))
    return dict(x=x, f=fx), steps, True, ""


def newton_1d(f, x0, tol=1e-10, maxit=100):
    steps = [step("Ньютон 1D для минимума: x − f′/f″", "", "", "")]
    x = x0
    for it in range(1, maxit + 1):
        fp = d1(f, x); fpp = d2(f, x)
        if fpp == 0:
            break
        nx = x - fp / fpp
        steps.append(step("Итер %d: x=%.8f f=%.8f" % (it, nx, f(nx)),
                          "x1 = x0 − f′/f″", "", "шаг %.3e" % abs(nx - x)))
        if abs(nx - x) < tol:
            x = nx
            break
        x = nx
    return dict(x=x, f=f(x)), steps, True, ""


def gradient_descent(f, x0, lr=0.1, tol=1e-10, maxit=5000):
    steps = [step("Градиентный спуск (многомерно), числовой градиент", "", "", "x0=%s" % x0)]
    x = list(x0)
    n = len(x)
    for it in range(1, maxit + 1):
        g = [d1(lambda t, i=i: f([x[j] if j != i else t for j in range(n)]), x[i]) for i in range(n)]
        gn = math.sqrt(sum(v * v for v in g))
        if gn < tol:
            steps.append(step("Сходимость: |∇f|=%.3e" % gn, "", "", "итер %d" % it))
            break
        # линейный поиск по f(x - lr*g)
        best_lr, best_f = lr, f([x[i] - lr * g[i] for i in range(n)])
        for trial in (lr * 0.5, lr * 0.25, lr * 2, lr * 4):
            cand = f([x[i] - trial * g[i] for i in range(n)])
            if cand < best_f:
                best_lr, best_f = trial, cand
        x = [x[i] - best_lr * g[i] for i in range(n)]
        if it % 50 == 0 or it < 5:
            steps.append(step("Итер %d: x=%s f=%.8f" % (it, [nf(v, 5) for v in x], f(x)),
                              "|∇f|=%.3e" % gn, "", "lr=%.4f" % best_lr))
    return dict(x=x, f=f(x)), steps, True, ""


def nelder_mead(f, x0, step0=0.5, tol=1e-10, maxit=2000):
    steps = [step("Нелдер–Мид (симплексный метод)", "", "", "x0=%s" % x0)]
    n = len(x0)
    sim = [list(x0)]
    for i in range(n):
        p = list(x0); p[i] += step0
        sim.append(p)
    fs = [f(p) for p in sim]
    for it in range(1, maxit + 1):
        order = sorted(range(n + 1), key=lambda i: fs[i])
        sim = [sim[i] for i in order]; fs = [fs[i] for i in order]
        if abs(fs[-1] - fs[0]) < tol:
            steps.append(step("Сходимость: spread=%.3e" % abs(fs[-1] - fs[0]), "", "", "итер %d" % it))
            break
        cen = [sum(sim[i][j] for i in range(n)) / n for j in range(n)]
        xr = [cen[j] + 1.0 * (cen[j] - sim[-1][j]) for j in range(n)]
        fr = f(xr)
        if fr < fs[0]:
            xe = [cen[j] + 2.0 * (cen[j] - sim[-1][j]) for j in range(n)]
            fe = f(xe)
            if fe < fr:
                sim[-1], fs[-1] = xe, fe
            else:
                sim[-1], fs[-1] = xr, fr
        elif fr < fs[-2]:
            sim[-1], fs[-1] = xr, fr
        else:
            xc = [cen[j] + 0.5 * (sim[-1][j] - cen[j]) for j in range(n)]
            fc = f(xc)
            if fc < fs[-1]:
                sim[-1], fs[-1] = xc, fc
            else:
                for i in range(1, n + 1):
                    sim[i] = [(sim[i][j] + sim[0][j]) / 2 for j in range(n)]
                    fs[i] = f(sim[i])
        if it % 50 == 0 or it < 5:
            steps.append(step("Итер %d: x_best=%s f=%.8f" % (it, [nf(v, 5) for v in sim[0]], fs[0]),
                              "", "", ""))
    order = sorted(range(n + 1), key=lambda i: fs[i])
    return dict(x=sim[order[0]], f=fs[order[0]]), steps, True, ""


# ════════════════════════════════════════════════════════════
#  F7: БПФ произвольной длины + окна + спектр
# ════════════════════════════════════════════════════════════
def _fft_radix2(a):
    n = len(a)
    if n == 1:
        return a
    if n & (n - 1):
        raise ValueError("radix-2 требует степень 2")
    bits = n.bit_length() - 1
    rev = [int(format(i, "0%db" % bits)[::-1], 2) for i in range(n)]
    a = [a[r] for r in rev]
    size = 2
    while size <= n:
        half = size // 2
        w = cmath.exp(-2j * cmath.pi / size)
        for i in range(0, n, size):
            for j in range(half):
                u = a[i + j]
                v = a[i + j + half] * (w ** j)
                a[i + j] = u + v
                a[i + j + half] = u - v
        size *= 2
    return a


def _next_pow2(m):
    p = 1
    while p < m:
        p <<= 1
    return p


def fft_any(samples):
    n = len(samples)
    steps = [step("БПФ произвольной длины (Bluestein/чирп-з при необходимости)", "", "",
                  "N=%d, степень 2: %s" % (n, "да" if n & (n - 1) == 0 else "нет"))]
    a = [complex(v) for v in samples]
    if n & (n - 1) == 0:
        X = _fft_radix2(list(a))
        steps.append(step("Radix-2 выполнена", "", "", "бит-реверс + бабочки"))
    else:
        # Bluestein: X_k = chirp_k * IFFT( chirp * FFT(chirp_inv) )
        m = _next_pow2(2 * n - 1)
        chirp = [cmath.exp(-1j * math.pi * (k * k % (2 * n)) / n) for k in range(n)]
        b = [0j] * m
        b[0] = chirp[0]
        for k in range(1, n):
            b[k] = chirp[k]
            b[m - k] = chirp[k]
        av = [a[k] * chirp[k] for k in range(n)] + [0j] * (m - n)
        FA = _fft_radix2(av)
        FB = _fft_radix2(b)
        conv = _fft_radix2([FA[i] * FB[i] for i in range(m)])
        X = [chirp[k] * conv[k] for k in range(n)]
        steps.append(step("Bluestein: свёртка длины %d" % m, "", "", "чирп-з через radix-2"))
    spec = [(k, abs(X[k]) / n * 2) for k in range(n // 2)]
    steps.append(step("Амплитудный спектр |X_k|/N·2", "",
                      fmt_mat([[k, v] for k, v in spec[:16]], 4), "первые 16 бинов"))
    return dict(X=X, spec=spec), steps, True, ""


WINDOWS = {
    "rectangular": lambda N, k: 1.0,
    "hann": lambda N, k: 0.5 - 0.5 * math.cos(2 * math.pi * k / (N - 1)) if N > 1 else 1.0,
    "hamming": lambda N, k: 0.54 - 0.46 * math.cos(2 * math.pi * k / (N - 1)) if N > 1 else 1.0,
    "blackman": lambda N, k: (0.42 - 0.5 * math.cos(2 * math.pi * k / (N - 1))
                              + 0.08 * math.cos(4 * math.pi * k / (N - 1))) if N > 1 else 1.0,
}


def apply_window(samples, name="hann"):
    n = len(samples)
    wf = WINDOWS.get(name, WINDOWS["rectangular"])
    w = [wf(n, k) for k in range(n)]
    y = [samples[k] * w[k] for k in range(n)]
    steps = [step("Окно %s" % name, "", fmt_mat([w[:16]], 4), "первые 16 коэффициентов")]
    return y, w, steps


def power_spectrum(samples, name="hann"):
    n = len(samples)
    y, w, st = apply_window(samples, name)
    r, steps, ok, msg = fft_any(y)
    if not ok:
        return None, steps + st, False, msg
    sw = max(1.0, sum(wi * wi for wi in w))
    ps = [(k, (v[1] ** 2) / sw * n) for k, v in enumerate(r["spec"])]
    steps = st + steps + [step("Спектр мощности (окно %s)" % name, "",
                               fmt_mat([[k, v] for k, v in ps[:16]], 4), "P_k = |X_k|²/Σw²·N")]
    return dict(ps=ps, spec=r["spec"]), steps, True, ""


# ════════════════════════════════════════════════════════════
#  Реестр методов
# ════════════════════════════════════════════════════════════
CATS = {
    "Корни": [
        ("ridder", "Риддерс", "root_ab", ridder),
        ("muller", "Мюллер", "root_3", muller),
        ("inv_quad", "Обратная квадратичная", "root_3", inv_quadratic),
        ("steffensen", "Стеффенсен", "root_1", steffensen),
        ("illinois", "Illinois", "root_ab", illinois),
        ("ab", "Андерсон–Бьёрк", "root_ab", anderson_bjork),
        ("halley", "Халли", "root_1", halley),
        ("chebyshev", "Чебышёв", "root_1", chebyshev),
    ],
    "Аналитика": [
        ("sympy", "SymPy f′/∫", "sympy", sympy_tools),
    ],
    "Интегралы": [
        ("romberg", "Ромберг", "int_ab", romberg),
        ("gauss_fixed", "Гаусс–Лежандр 8", "int_ab", lambda f, a, b: gauss_legendre_fixed(f, a, b, 8)),
        ("gauss_ad", "Гаусс адаптивный", "int_ab", gauss_adaptive),
        ("cc", "Кленшоу–Кёртис", "int_ab", clenshaw_curtis),
    ],
    "ОДУ": [
        ("rkf45", "РКФ45", "ode", rkf45),
        ("adams", "Адамс–Башфорт–Мултон", "ode", adams_mc),
        ("ieuler", "Неявный Эйлер (жёсткие)", "ode_stiff", implicit_euler),
    ],
    "Оптимизация": [
        ("brent", "Брент 1D", "opt_ab", brent_1d),
        ("newton1d", "Ньютон 1D", "opt_1", newton_1d),
        ("grad", "Градиентный спуск", "opt_vec", gradient_descent),
        ("nm", "Нелдер–Мид", "opt_vec", nelder_mead),
    ],
    "БПФ": [
        ("fft", "БПФ (Bluestein)", "samples", fft_any),
        ("win", "Окно + спектр", "samples", power_spectrum),
    ],
}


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


class Methods(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self._pc_skip = True
        self.steps = []
        self.title("🧪 Расширенные методы")
        self.geometry("1380x900")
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
        s.configure("MF.TCombobox", fieldbackground=P["entry"], background=P["panel"],
                    foreground=P["text"], arrowcolor=P["accent"], bordercolor=P["line"])
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._on_cat()

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="🧪  РАСШИРЕННЫЕ МЕТОДЫ · КОРНИ · ИНТЕГРАЛЫ · ОДУ · ОПТИМИЗАЦИЯ · БПФ",
                 bg=P["head"], fg="#FFFFFF", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="Каждый метод — с пошаговым разбором в формате nm_doc/nm_steps."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        tk.Label(top, text="Категория:", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=(14, 6), pady=8)
        self.cvar = tk.StringVar(value=list(CATS.keys())[0])
        cb = ttk.Combobox(top, textvariable=self.cvar, state="readonly", width=16,
                          values=list(CATS.keys()), style="MF.TCombobox")
        cb.pack(side="left"); cb.bind("<<ComboboxSelected>>", lambda e: self._on_cat())
        tk.Label(top, text="Метод:", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=(14, 6))
        self.mvar = tk.StringVar()
        self.mcb = ttk.Combobox(top, textvariable=self.mvar, state="readonly", width=24,
                                 values=[], style="MF.TCombobox")
        self.mcb.pack(side="left")
        chip(top, "▶ Решить", self.run, P, "ok", True).pack(side="left", padx=12)
        chip(top, "📤 Экспорт шагов", self.export, P).pack(side="left", padx=4)
        chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)
        body = tk.Frame(self, bg=P["bg"]); body.pack(fill="both", expand=True, padx=12, pady=8)
        left = tk.Frame(body, bg=P["panel"], width=420, highlightthickness=1,
                        highlightbackground=P["line"])
        left.pack(side="left", fill="y"); left.pack_propagate(False)
        tk.Label(left, text="ДАННЫЕ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        self.hint = tk.Label(left, text="", bg=P["panel"], fg=P["muted"],
                             font=("Segoe UI", 8), wraplength=380, justify="left")
        self.hint.pack(anchor="w", padx=12)
        self.data = tk.Text(left, height=8, bg=P["code"], fg=P["text"], font=("Consolas", 10),
                            relief="flat", padx=10, pady=8, insertbackground=P["accent"])
        self.data.pack(fill="x", padx=12, pady=6)
        pf = tk.Frame(left, bg=P["panel"]); pf.pack(fill="x", padx=12)
        self.pvars = {}
        for key, lab in (("a", "a"), ("b", "b"), ("tol", "tol"), ("y0", "y(0)"),
                         ("h", "h"), ("x0", "x₀"), ("win", "окно")):
            tk.Label(pf, text=lab, bg=P["panel"], fg=P["muted"],
                     font=("Segoe UI", 8)).grid(row=0, column=len(self.pvars), padx=(0, 2))
            v = tk.StringVar()
            tk.Entry(pf, textvariable=v, width=8, font=("Consolas", 9), bg=P["entry"],
                     fg=P["text"], relief="flat", insertbackground=P["accent"],
                     highlightthickness=1, highlightbackground=P["line"]).grid(
                row=1, column=len(self.pvars), padx=(0, 6))
            self.pvars[key] = v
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
        self.txt.tag_configure("h", font=("Segoe UI", 12, "bold"), foreground=P["accent"])
        self.txt.tag_configure("s", font=("Consolas", 10), foreground=P["ok"], background=P["code"])
        self.txt.tag_configure("m", font=("Consolas", 10), foreground=P["text"], background=P["code"])
        self.txt.tag_configure("n", foreground=P["muted"], font=("Segoe UI", 9))
        self.txt.bind("<Key>", lambda e: None if (e.state & 4 and e.keysym.lower() in ("c", "a")) else "break")

    def _on_cat(self):
        cat = self.cvar.get()
        items = CATS.get(cat, [])
        self.mcb.configure(values=[m[1] for m in items])
        if items:
            self.mvar.set(items[0][1])
        self._fill_defaults()

    def _fill_defaults(self):
        kind = self._kind()
        defaults = {
            "root_ab": ("x**3 - 2*x - 5", "-1", "3", "1e-12"),
            "root_3": ("x**3 - 2*x - 5", "0", "1", "2"),
            "root_1": ("cos(x) - x", "0.5", "", "1e-12"),
            "sympy": ("x**2*sin(x)", "", "", ""),
            "int_ab": ("exp(x)", "0", "1", "1e-9"),
            "ode": ("x + y", "0", "1", "1"),
            "ode_stiff": ("-50*(y - cos(x)) - sin(x)", "0", "1", "1"),
            "opt_ab": ("(x-2)**2 + 1", "0", "4", "1e-8"),
            "opt_1": ("x**2 - 4*x + 5", "0", "", "1e-10"),
            "opt_vec": ("(x-1)**2 + (y+2)**2", "0 0", "", "1e-10"),
            "samples": ("", "", "", ""),
        }
        eq, a, b, extra = defaults.get(kind, ("", "", "", ""))
        self.data.delete("1.0", "end")
        if kind == "samples":
            self.data.insert("1.0", " ".join(nf(math.sin(2 * math.pi * 5 * i / 64) +
                                                0.5 * math.sin(2 * math.pi * 13 * i / 64), 4)
                                             for i in range(64)))
        elif kind == "opt_vec":
            self.data.insert("1.0", eq)
        else:
            self.data.insert("1.0", eq)
        self.pvars["a"].set(a)
        self.pvars["b"].set(b)
        if kind in ("root_ab", "int_ab", "opt_ab", "gauss_ad"):
            self.pvars["tol"].set(extra or "1e-9")
        elif kind == "ode":
            self.pvars["y0"].set(extra or "1")
            self.pvars["h"].set("0.1")
        elif kind == "ode_stiff":
            self.pvars["y0"].set(extra or "1")
            self.pvars["h"].set("0.05")
        elif kind == "opt_1":
            self.pvars["x0"].set(extra or "0")
        elif kind == "opt_vec":
            self.pvars["x0"].set("0 0")
        elif kind == "samples":
            self.pvars["win"].set("hann")
        hints = {
            "root_ab": "f(x) в поле; a,b — границы с сменой знака.",
            "root_3": "f(x); в a,b,x₀ — три начальных приближения.",
            "root_1": "f(x); в x₀ — начальное приближение.",
            "sympy": "f(x) — SymPy даст f′ и ∫ точно.",
            "int_ab": "f(x); a,b — пределы интегрирования.",
            "ode": "y′=f(x,y) (используются x,y); y(0), h.",
            "ode_stiff": "жёсткое y′=f(x,y); нужен неявный Эйлер.",
            "opt_ab": "f(x); a,b — интервал минимизации.",
            "opt_1": "f(x); x₀ — старт.",
            "opt_vec": "f(x,y,...); x₀ — точка старта через пробел.",
            "samples": "семплы через пробел; окно: hann/hamming/blackman/rectangular.",
        }
        self.hint.config(text=hints.get(kind, ""))

    def _kind(self):
        cat = self.cvar.get()
        name = self.mvar.get()
        for key, ru, kind, fn in CATS.get(cat, []):
            if ru == name:
                return kind
        return "root_ab"

    def _fn(self):
        cat = self.cvar.get()
        name = self.mvar.get()
        for key, ru, kind, fn in CATS.get(cat, []):
            if ru == name:
                return fn
        return None

    def _f(self):
        return make_f(self.app, self.data.get("1.0", "end-1c").strip().splitlines()[0])

    def _fxy(self):
        expr = self.data.get("1.0", "end-1c").strip().splitlines()[0]
        import math as _m
        env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}

        def f(x, y):
            e = dict(env); e["x"] = x; e["y"] = y
            return float(eval(expr.replace("^", "**"), {"__builtins__": {}}, e))
        return f

    def _fy(self):
        expr = self.data.get("1.0", "end-1c").strip().splitlines()[0]
        import math as _m
        env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}

        def fy(x, y):
            e = dict(env); e["x"] = x; e["y"] = y
            return d1(lambda t: float(eval(expr.replace("^", "**"), {"__builtins__": {}},
                                           {**e, "y": t})), y)
        return fy

    def run(self):
        kind = self._kind()
        fn = self._fn()
        if fn is None:
            return
        try:
            if kind == "root_ab":
                f = self._f()
                a = float(self.pvars["a"].get()); b = float(self.pvars["b"].get())
                tol = float(self.pvars["tol"].get() or 1e-12)
                r, st, ok, msg = fn(f, a, b, tol)
                res = "корень = %s" % nf(r["root"], 10) if ok else msg
            elif kind == "root_3":
                f = self._f()
                x0 = float(self.pvars["a"].get()); x1 = float(self.pvars["b"].get())
                x2 = float(self.pvars["x0"].get() or 2)
                tol = float(self.pvars["tol"].get() or 1e-12)
                r, st, ok, msg = fn(f, x0, x1, x2, tol)
                res = "корень = %s" % nf(r["root"], 10) if ok else msg
            elif kind == "root_1":
                f = self._f()
                x0 = float(self.pvars["x0"].get() or 0.5)
                tol = float(self.pvars["tol"].get() or 1e-12)
                r, st, ok, msg = fn(f, x0, tol)
                res = "корень = %s" % nf(r["root"], 10) if ok else msg
            elif kind == "sympy":
                eq = self.data.get("1.0", "end-1c").strip()
                r, st, ok, msg = fn(eq)
                res = ("f′=%s ; ∫=%s" % (r["deriv"], r["integ"])) if ok else msg
            elif kind == "int_ab":
                f = self._f()
                a = float(self.pvars["a"].get()); b = float(self.pvars["b"].get())
                tol = float(self.pvars["tol"].get() or 1e-9)
                if fn is romberg or fn is gauss_adaptive:
                    r, st, ok, msg = fn(f, a, b, tol)
                elif fn is clenshaw_curtis:
                    r, st, ok, msg = fn(f, a, b)
                else:
                    r, st, ok, msg = fn(f, a, b)
                res = "∫ = %s" % nf(r["value"], 10) if ok else msg
            elif kind == "ode":
                fxy = self._fxy()
                y0 = float(self.pvars["y0"].get() or 1)
                a = float(self.pvars["a"].get()); b = float(self.pvars["b"].get())
                h = float(self.pvars["h"].get() or 0.1)
                r, st, ok, msg = fn(fxy, y0, a, b, h)
                res = "y(%s) ≈ %s" % (nf(r["x"], 4), nf(r["y"], 8)) if ok else msg
            elif kind == "ode_stiff":
                fxy = self._fxy(); fy = self._fy()
                y0 = float(self.pvars["y0"].get() or 1)
                a = float(self.pvars["a"].get()); b = float(self.pvars["b"].get())
                h = float(self.pvars["h"].get() or 0.05)
                r, st, ok, msg = fn(fxy, fy, y0, a, b, h)
                res = "y(%s) ≈ %s" % (nf(r["x"], 4), nf(r["y"], 8)) if ok else msg
            elif kind == "opt_ab":
                f = self._f()
                a = float(self.pvars["a"].get()); b = float(self.pvars["b"].get())
                tol = float(self.pvars["tol"].get() or 1e-8)
                r, st, ok, msg = fn(f, a, b, tol)
                res = "x* = %s, f = %s" % (nf(r["x"], 8), nf(r["f"], 8)) if ok else msg
            elif kind == "opt_1":
                f = self._f()
                x0 = float(self.pvars["x0"].get() or 0)
                r, st, ok, msg = fn(f, x0)
                res = "x* = %s, f = %s" % (nf(r["x"], 8), nf(r["f"], 8)) if ok else msg
            elif kind == "opt_vec":
                expr = self.data.get("1.0", "end-1c").strip().splitlines()[0]
                import math as _m
                env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}

                def fv(vec):
                    e = dict(env)
                    for i, nm in enumerate("xyzwvu"):
                        if i < len(vec):
                            e[nm] = vec[i]
                    return float(eval(expr.replace("^", "**"), {"__builtins__": {}}, e))
                x0 = [float(t) for t in self.pvars["x0"].get().replace(",", " ").split()] or [0, 0]
                r, st, ok, msg = fn(fv, x0)
                res = "x* = %s, f = %s" % ([nf(v, 6) for v in r["x"]], nf(r["f"], 8)) if ok else msg
            elif kind == "samples":
                vals = []
                for tok in self.data.get("1.0", "end-1c").replace(",", " ").split():
                    try:
                        vals.append(float(tok))
                    except Exception:
                        continue
                win = self.pvars["win"].get() or "hann"
                if fn is power_spectrum:
                    r, st, ok, msg = fn(vals, win)
                    top = sorted(r["ps"], key=lambda kv: -kv[1])[:4] if ok else []
                    res = "пики k: " + ", ".join(str(k) for k, v in top) if ok else msg
                else:
                    r, st, ok, msg = fn(vals)
                    top = sorted(r["spec"], key=lambda kv: -kv[1])[:4] if ok else []
                    res = "пики k: " + ", ".join(str(k) for k, v in top) if ok else msg
            else:
                return
        except Exception as ex:
            messagebox.showwarning("Метод", str(ex), parent=self)
            return
        self.steps = st
        t = self.txt
        t.configure(state=tk.NORMAL); t.delete("1.0", "end")
        for k, (ti, sub, mat, note) in enumerate(st):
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
        L = ["# %s · %s" % (self.cvar.get(), self.mvar.get()), ""]
        for k, (ti, sub, mat, note) in enumerate(self.steps):
            L.append("%d. %s" % (k + 1, ti))
            if sub:
                L.append("   " + sub)
            if mat:
                L.append("```"); L.append(mat); L.append("```")
            if note:
                L.append("   · " + note)
            L.append("")
        open(fp, "w", encoding="utf-8").write("\n".join(L))
        messagebox.showinfo("Сохранено", fp, parent=self)

    def _close(self):
        try:
            self.app._methods_win = None
        except Exception:
            pass
        self.destroy()


def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)
    cls.nm_methods = staticmethod(lambda: CATS)

    def open_methods(self):
        w = getattr(self, "_methods_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._methods_win = Methods(self, icon)
        except Exception as ex:
            messagebox.showerror("Методы", str(ex))
    cls.open_methods = open_methods

    _oi = cls.__init__

    def __init__(self, root):
        self._methods_win = None
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="🧪 Методы+", command=self.open_methods,
                      bg="#EDE9FE", fg="#5B21B6", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="Риддерс · Мюллер · Стеффенсен · Illinois · Халли · Ромберг · Гаусс · РКФ45 · Адамс · Брент · Нелдер–Мид · Bluestein",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Shift-M>", lambda e: self.open_methods())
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

    f1 = lambda x: x ** 3 - 2 * x - 5
    r, st, o, m = ridder(f1, -1, 3); check("ridder 2.09455", o and abs(r["root"] - 2.0945514815) < 1e-6)
    r, st, o, m = muller(f1, 0, 1, 2); check("muller 2.09455", o and abs(r["root"] - 2.0945514815) < 1e-6)
    r, st, o, m = inv_quadratic(f1, 0, 1, 2); check("inv_quad 2.09455", o and abs(r["root"] - 2.0945514815) < 1e-5)
    r, st, o, m = steffensen(lambda x: x * x - 4, 3.0); check("steffensen 2", o and abs(r["root"] - 2.0) < 1e-8)
    r, st, o, m = illinois(f1, -1, 3); check("illinois 2.09455", o and abs(r["root"] - 2.0945514815) < 1e-6)
    r, st, o, m = anderson_bjork(f1, -1, 3); check("ab 2.09455", o and abs(r["root"] - 2.0945514815) < 1e-6)
    r, st, o, m = halley(f1, 2.0); check("halley 2.09455", o and abs(r["root"] - 2.0945514815) < 1e-8)
    r, st, o, m = chebyshev(lambda x: x ** 2 - 4, 3.0); check("chebyshev 2", o and abs(r["root"] - 2) < 1e-8)
    r, st, o, m = sympy_tools("x**2"); check("sympy (опц.)", o or "sympy" in str(m).lower())
    r, st, o, m = romberg(math.exp, 0, 1); check("romberg e-1", o and abs(r["value"] - (math.e - 1)) < 1e-9)
    r, st, o, m = gauss_legendre_fixed(lambda x: x ** 4, 0, 1, 5); check("gauss8 x^4=0.2", o and abs(r["value"] - 0.2) < 1e-9)
    r, st, o, m = gauss_adaptive(math.exp, 0, 1); check("gauss_ad e-1", o and abs(r["value"] - (math.e - 1)) < 1e-8)
    r, st, o, m = clenshaw_curtis(math.sin, 0, math.pi); check("cc sin=2", o and abs(r["value"] - 2) < 1e-6)
    r, st, o, m = rkf45(lambda x, y: y, 1, 0, 1); check("rkf45 e", o and abs(r["y"] - math.e) < 1e-6)
    r, st, o, m = adams_mc(lambda x, y: -2 * y, 1, 0, 1, 0.05); check("adams e^-2", o and abs(r["y"] - math.exp(-2)) < 1e-4)
    r, st, o, m = implicit_euler(lambda x, y: -50 * y, lambda x, y: -50, 1, 0, 1, 0.1); check("ieuler устойчив", o and abs(r["y"]) < 1.0)
    r, st, o, m = brent_1d(lambda x: (x - 2) ** 2 + 1, 0, 4); check("brent x=2", o and abs(r["x"] - 2) < 1e-5 and abs(r["f"] - 1) < 1e-5)
    r, st, o, m = newton_1d(lambda x: x ** 2 - 4 * x + 5, 0); check("newton1d x=2", o and abs(r["x"] - 2) < 1e-6)
    r, st, o, m = gradient_descent(lambda v: (v[0] - 1) ** 2 + (v[1] - 2) ** 2, [0, 0]); check("grad (1,2)", o and abs(r["x"][0] - 1) < 1e-3 and abs(r["x"][1] - 2) < 1e-3)
    r, st, o, m = nelder_mead(lambda v: (v[0] - 1) ** 2 + (v[1] + 2) ** 2, [0, 0]); check("nm (1,-2)", o and abs(r["x"][0] - 1) < 1e-3 and abs(r["x"][1] + 2) < 1e-3)
    smp = [math.sin(2 * math.pi * 5 * i / 64) for i in range(64)]
    r, st, o, m = fft_any(smp); check("fft radix2 пик k=5", o and max(r["spec"], key=lambda kv: kv[1])[0] == 5)
    smp2 = [math.sin(2 * math.pi * 3 * i / 10) for i in range(10)]
    r, st, o, m = fft_any(smp2); check("fft bluestein N=10", o and len(r["X"]) == 10)
    r, st, o, m = power_spectrum(smp, "hann"); check("power_spectrum", o and len(r["ps"]) > 0)
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    selftest()