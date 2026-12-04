# nm_school.py — D2 разбор · D3 задачи · D4 экзамен · D5 ошибки
#                D6/D7 анимации · D8 словарь/карточки/прогресс · D9 экспорт
import json
import math
import os
import random
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, filedialog

try:
    from nm_store import atomic_json, load_json
except Exception:
    def atomic_json(p, o):
        p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(o, fh, ensure_ascii=False, indent=1)

    def load_json(p, d):
        try:
            with open(p, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return d


# ══════════════════ математика ══════════════════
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


def nf(v, p=6):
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


def inputs(app):
    try:
        a = float(app.a_entry.get().replace(",", "."))
        b = float(app.b_entry.get().replace(",", "."))
        s = float(app.sigma_entry.get().replace(",", "."))
    except Exception:
        return None
    if not (math.isfinite(a) and math.isfinite(b) and math.isfinite(s)) or a >= b or s <= 0:
        return None
    return a, b, max(s, 1e-14)


# ══════════════════ D2: пошаговый разбор ══════════════════
METHODS = ["Бисекция", "Хорды", "Ньютон", "Секущие", "МПИ"]


def gen_steps(method, f, a, b, sigma, limit=40):
    """Каждый шаг: dict(kind, xn, xn1, a, b, c, fx, title, sub, note)."""
    S = []
    fa, fb = sv(f, a), sv(f, b)
    if math.isnan(fa) or math.isnan(fb):
        return [dict(kind="err", title="f не определена на границах",
                     sub="сдвиньте a или b в область определения", note="")]

    if method == "Бисекция":
        if fa == 0 or fb == 0 or (fa < 0) != (fb < 0):
            lo, hi, flo, fhi = a, b, fa, fb
            for k in range(limit):
                c = (lo + hi) * .5
                fc = sv(f, c)
                w = abs(hi - lo)
                go_left = (flo < 0) != (fc < 0)
                S.append(dict(kind="bis", a=lo, b=hi, c=c, xn=c, fx=fc,
                              title="Шаг %d · середина отрезка" % (k + 1),
                              sub="c = (%s + %s)/2 = %s\nf(c) = %s" %
                                  (nf(lo), nf(hi), nf(c), nf(fc)),
                              note=("f(c) и f(a) разных знаков → корень слева, b = c"
                                    if go_left else
                                    "f(c) и f(a) одного знака → корень справа, a = c") +
                                   "\nширина = %s ≤ σ? %s" % (nf(w), "да" if w <= sigma else "нет")))
                if fc == 0 or w <= sigma:
                    break
                if go_left:
                    hi, fhi = c, fc
                else:
                    lo, flo = c, fc
        else:
            S.append(dict(kind="err", title="f(a)·f(b) > 0",
                          sub="знак не меняется: кратный корень или корней нет",
                          note="используйте 🎯 Корни и точность → поиск касаний"))

    elif method == "Хорды":
        fix = b if (fb > 0) == (sv(f, (a + b) / 2) is not None) else b
        x = a
        for k in range(limit):
            fx = sv(f, x)
            ff = sv(f, fix)
            if abs(ff - fx) < 1e-300:
                break
            nx = x - fx * (fix - x) / (ff - fx)
            S.append(dict(kind="chord", xn=x, xn1=nx, a=fix, fx=fx,
                          title="Шаг %d · хорда к закреплённому концу" % (k + 1),
                          sub="x%d = %s − %s·(%s − %s)/(%s − %s) = %s" %
                              (k + 1, nf(x), nf(fx), nf(fix), nf(x), nf(ff), nf(fx), nf(nx)),
                          note="конец b = %s закреплён (правило Фурье)\n|Δx| = %s" %
                               (nf(fix), nf(abs(nx - x)))))
            if abs(nx - x) <= sigma:
                x = nx
                break
            x = nx

    elif method == "Ньютон":
        x = b if abs(sv(f, b)) < abs(sv(f, a)) else a
        for k in range(limit):
            fx = sv(f, x)
            dx = d1(f, x)
            if math.isnan(dx) or abs(dx) < 1e-14:
                S.append(dict(kind="err", title="f′(x) ≈ 0 — деление на почти-ноль",
                              sub="x = %s, f′ = %s" % (nf(x), nf(dx)),
                              note="метод неустойчив здесь; возьмите Брент или сузьте интервал"))
                break
            nx = x - fx / dx
            S.append(dict(kind="newton", xn=x, xn1=nx, fx=fx, dfx=dx,
                          title="Шаг %d · касательная" % (k + 1),
                          sub="x%d = %s − %s/%s = %s" %
                              (k + 1, nf(x), nf(fx), nf(dx), nf(nx)),
                          note="f′ = %s, шаг = f/f′ = %s\n|Δx| = %s" %
                               (nf(dx), nf(fx / dx), nf(abs(nx - x)))))
            if not math.isfinite(nx) or abs(nx - x) <= sigma:
                x = nx if math.isfinite(nx) else x
                break
            x = nx

    elif method == "Секущие":
        x0, x1 = a, b
        for k in range(limit):
            f0, f1 = sv(f, x0), sv(f, x1)
            if abs(f1 - f0) < 1e-300:
                break
            nx = x1 - f1 * (x1 - x0) / (f1 - f0)
            S.append(dict(kind="secant", xn=x1, xprev=x0, xn1=nx, fx=f1,
                          title="Шаг %d · секущая через две точки" % (k + 1),
                          sub="x%d = %s − %s·(%s − %s)/(%s − %s) = %s" %
                              (k + 2, nf(x1), nf(f1), nf(x1), nf(x0), nf(f1), nf(f0), nf(nx)),
                          note="порядок p ≈ 1.618, производная не нужна\n|Δx| = %s" %
                               nf(abs(nx - x1))))
            if not math.isfinite(nx) or abs(nx - x1) <= sigma:
                break
            x0, x1 = x1, nx

    elif method == "МПИ":
        da = d1(f, a)
        lam = (1.0 / da) if (math.isfinite(da) and abs(da) > 1e-12) else 0.1
        phi = lambda x: x - lam * sv(f, x)
        x = (a + b) / 2
        for k in range(limit):
            px = phi(x)
            S.append(dict(kind="mpi", xn=x, xn1=px, lam=lam, phi=phi,
                          title="Шаг %d · x ← φ(x)" % (k + 1),
                          sub="λ = %s,  φ(x) = x − λ·f(x)\nx%d = φ(%s) = %s − %s·%s = %s" %
                              (nf(lam), k + 1, nf(x), nf(x), nf(lam), nf(sv(f, x)), nf(px)),
                          note="φ′(x) = 1 − λf′(x) = %s\n|φ′| < 1 → сходится" %
                               nf(1 - lam * d1(f, x))))
            if not math.isfinite(px) or abs(px - x) <= sigma:
                break
            x = px
    return S


# ══════════════════ D3: банк задач ══════════════════
TASKS = [
    ("x**2 - 4", 0, 3, 2.0, "Бисекция",
     "Проверьте знаки на концах: f(0) = −4, f(3) = 5.",
     "Знаки разные → корень есть. Ищите x, при котором x² = 4.",
     "x = 2, потому что 2² − 4 = 0. Ответ: 2"),
    ("x**2 - 2", 1, 2, math.sqrt(2), "Бисекция",
     "Это классический иррациональный корень.",
     "x² = 2 → x = √2 ≈ 1.41421356.",
     "Ответ: 1.414214 (σ = 1e−6)"),
    ("x**3 - x - 2", 1, 2, 1.5213797068, "Ньютон",
     "f(1) = −2, f(2) = 4 — знак меняется.",
     "f′ = 3x² − 1. Начните с x₀ = 2 (правило Фурье: f и f″ одного знака).",
     "x₁ = 2 − 4/11 = 1.6364; далее → 1.521380"),
    ("cos(x) - x", 0, 1.5, 0.7390851332, "МПИ",
     "Перепишите как x = cos(x).",
     "φ(x) = cos x, φ′ = −sin x, |φ′| ≤ 0.997 < 1 на [0, 1.5] → сходится.",
     "Итерации x ← cos x дают 0.739085"),
    ("exp(x) - 3*x", 0, 1, 0.6190612867, "Ньютон",
     "f(0) = 1, f(1) = e − 3 ≈ −0.28.",
     "f′ = eˣ − 3. На [0,1] f′ < 0, f″ = eˣ > 0 → берите x₀ = 0.",
     "Ответ: 0.619061"),
    ("log(x) + x", 0.2, 2, 0.5671432904, "Брент",
     "log здесь — натуральный логарифм.",
     "Уравнение ln x = −x. Корень — постоянная Омега W(1).",
     "Ответ: 0.567143"),
    ("x*1e5 - 1", 0, 1, 1e-5, "Бисекция",
     "Не пугайтесь 1e5 — это обычная научная нотация.",
     "x·100000 = 1 → x = 1/100000.",
     "Ответ: 0.00001"),
    ("2x - 6", 0, 10, 3.0, "Хорды",
     "2x означает 2·x — неявное умножение поддерживается.",
     "2x = 6 → x = 3.",
     "Ответ: 3"),
    ("x^2 - 9", 0, 5, 3.0, "Бисекция",
     "^ — это возведение в степень.",
     "x² = 9, на [0,5] берём положительный корень.",
     "Ответ: 3"),
    ("sqrt(x) - 2", 0, 9, 4.0, "Ньютон",
     "Область определения x ≥ 0.",
     "√x = 2 → x = 4.",
     "Ответ: 4"),
    ("tan(x) - 1", 0, 1, math.pi / 4, "Секущие",
     "Осторожно: tan имеет полюс при π/2 ≈ 1.5708, он вне [0,1].",
     "tan x = 1 → x = π/4.",
     "Ответ: 0.785398"),
    ("(x-2)**2", 0, 4, 2.0, "Кратный корень",
     "Знак f НЕ меняется — обычная бисекция откажет.",
     "Кратность m = 2. Нужен поиск касания или модиф. Ньютон x − 2f/f′.",
     "Ответ: 2, кратность 2"),
]


# ══════════════════ D4: генератор вариантов ══════════════════
def gen_variant(seed):
    r = random.Random(seed)
    kind = r.randrange(6)
    if kind == 0:
        p = round(r.uniform(0.5, 4.0), 2)
        q = round(r.uniform(-4.0, -0.5), 2)
        eq = "x**2 - (%s)*x + (%s)" % (nf(p + q, 4), nf(p * q, 4))
        return dict(eq=eq, a=nf(p - 0.6, 3), b=nf(p + 0.6, 3), ans=p,
                    title="Квадратный трёхчлен")
    if kind == 1:
        k = r.randint(2, 30)
        return dict(eq="x**3 - %d" % k, a="0", b=nf(k ** (1 / 3) + 1.5, 3),
                    ans=k ** (1 / 3), title="Кубический корень")
    if kind == 2:
        k = r.randint(2, 40)
        return dict(eq="x**2 - %d" % k, a="0", b=nf(math.sqrt(k) + 1.5, 3),
                    ans=math.sqrt(k), title="Квадратный корень")
    if kind == 3:
        c = round(r.uniform(0.1, 0.8), 2)
        return dict(eq="sin(x) - %s" % nf(c, 2), a="0", b="1.5",
                    ans=math.asin(c), title="Тригонометрия")
    if kind == 4:
        k = round(r.uniform(1.5, 6.0), 2)
        return dict(eq="exp(x) - %s" % nf(k, 2), a="0", b=nf(math.log(k) + 1.2, 3),
                    ans=math.log(k), title="Экспонента")
    c = round(r.uniform(-1.0, 1.0), 2)
    return dict(eq="log10(x) - %s" % nf(c, 2), a=nf(10 ** c * 0.4, 3),
                b=nf(10 ** c * 2.0, 3), ans=10 ** c, title="Логарифм")


# ══════════════════ D5: ошибки и сравнение ══════════════════
ERRORS = [
    ("f(a)·f(b) > 0", "Знак не меняется: чётное число корней или кратный корень",
     "Сканировать интервалы (🎯), искать касания по минимумам |f|"),
    ("Лимит итераций, не сошёлся", "σ ниже машинного предела (~1e−16·|x|)",
     "Поднять σ до 1e−12…1e−14"),
    ("Полюс, а не корень", "Разрыв функции: 1/x, tan(x), 1/(x−2)",
     "Исключить окрестность разрыва; |f| растёт при уменьшении шага"),
    ("f не определена на границах", "log от ≤0, sqrt от <0, деление на ноль",
     "Сдвинуть границы в область определения"),
    ("Ньютон улетел", "f′ ≈ 0 или неудачное x₀, возможен цикл",
     "Взять Брент или сузить интервал вокруг корня"),
    ("МПИ расходится", "|φ′| ≥ 1 на интервале",
     "Уменьшить λ (λ = 1/f′), сузить интервал"),
    ("Невязка мала, корень неточен", "Кратный корень: cond = 1/|f′| = ∞",
     "Смотреть кратность; Δ ≈ r^(1/m), а не r"),
    ("Найден 1 корень из 3", "Метод уточняет один корень на интервале",
     "🎯 → «Решить все» по каждому подотрезку"),
    ("Секущие: деление на 0", "f(xₙ) ≈ f(xₙ₋₁), почти плоская функция",
     "Брент: держит брекетинг и отклоняет плохой шаг"),
]

COMPARE = [
    ("Бисекция", "1 (q=0.5)", "нет", "да", "≈22", "всегда, когда нужен guaranteed ответ"),
    ("Хорды", "1 (q малый)", "нет", "да, Фурье", "≈15", "монотонная f, знак f″ постоянен"),
    ("Секущие", "1.618", "нет", "нет", "≈7", "производной нет, нужна скорость"),
    ("Ньютон", "2", "да", "локально", "≈5", "f′ дешёвая и x₀ близко"),
    ("МПИ", "1 (q=|φ′|)", "нет", "при |φ′|<1", "зависит", "f задана как x = φ(x)"),
    ("Брент", "≈1.8", "нет", "да", "≈8", "по умолчанию для скалярных уравнений"),
]

CHEAT = """ШПАРГАЛКА · ЧИСЛЕННЫЕ МЕТОДЫ РЕШЕНИЯ f(x)=0

ОТДЕЛЕНИЕ КОРНЕЙ
  f непрерывна, f(a)·f(b) < 0  ⟹  корень есть на (a,b)
  скан: xᵢ = a + (b−a)i/n, ищем смену знака; шаг < расстояния между корнями
  кратный корень: знак НЕ меняется → ищем минимум |f|

БИСЕКЦИЯ
  c = (a+b)/2;  sign f(a) ≠ sign f(c) → b=c иначе a=c
  n ≥ log₂((b−a)/σ);   |x̃−x*| ≤ (b−a)/2ⁿ⁺¹
  сравнивайте ЗНАКИ, не произведение (underflow!)

ХОРДЫ (конец b закреплён, правило Фурье: sign f(b)=sign f″)
  x_{n+1} = x_n − f(x_n)(b−x_n)/(f(b)−f(x_n))

СЕКУЩИЕ (обе точки подвижны), p = 1.618
  x_{n+1} = x_n − f(x_n)(x_n−x_{n−1})/(f(x_n)−f(x_{n−1}))

НЬЮТОН, p = 2
  x_{n+1} = x_n − f(x_n)/f′(x_n)
  e_{n+1} ≈ f″/(2f′)·e_n²;  кратный m: x − m·f/f′

МПИ, x = φ(x), φ = x − λf
  сходится при |φ′| ≤ q < 1;  λ = 1/f′(x₀);  e_n ≤ qⁿ/(1−q)|x₁−x₀|

БРЕНТ = брекетинг + секущая + IQI + бисекция
  быстрый шаг берётся, если внутри интервала и шаг упал >2 раз

ПОГРЕШНОСТИ
  Δ = |x̃−x*|,  δ = Δ/|x*|,  невязка r = |f(x̃)|
  Δ ≈ r/|f′(x*)|;  cond = 1/|f′|;  кратный m: Δ ≈ r^(1/m)
  eps(double) ≈ 2.22e−16;  стоп при w ≤ 4·eps·max(1,|c|)
  Рунге: прогон σ и σ/100 → Δ ≈ |x₂−x₁|

КРАТНОСТЬ
  m ≈ log₂( f(x*+2h) / f(x*+h) )

ВЫБОР
  надёжность → бисекция;  без f′ и быстро → Брент
  f′ дешёвая + x₀ близко → Ньютон;  готова φ → МПИ при |φ′|<1
"""

GLOSSARY = [
    ("Невязка", "r = |f(x̃)| — насколько функция далека от нуля в найденной точке. Знаема всегда."),
    ("Абсолютная погрешность", "Δ = |x̃ − x*| — расстояние до истинного корня. Неизвестна напрямую."),
    ("Относительная погрешность", "δ = Δ/|x*| — погрешность в долях от величины корня."),
    ("Обусловленность", "cond = 1/|f′(x*)| — во сколько раз ошибка f усиливается в ошибке x."),
    ("Кратность корня", "m в f = (x−x*)^m·g(x). При m ≥ 2 знак не меняется, f′(x*) = 0."),
    ("Брекетинг", "Интервал [a,b] со сменой знака — гарантия, что корень внутри."),
    ("Порядок сходимости", "p в e_{n+1} ≈ C·e_n^p. 1 — линейно, 2 — квадратично."),
    ("Локальная сходимость", "Метод сходится только при достаточно близком начальном приближении."),
    ("Правило Фурье", "В методе хорд закрепляют конец, где sign f совпадает со sign f″."),
    ("Полюс", "Точка разрыва, где |f| → ∞. Меняет знак, но корнем не является."),
    ("Underflow", "Произведение двух очень малых чисел даёт 0. Поэтому сравнивают знаки."),
    ("Машинное эпсилон", "eps ≈ 2.22e−16 для double — предел относительной точности."),
    ("Правило Рунге", "Оценка погрешности по разности двух прогонов с разной точностью."),
    ("IQI", "Обратная квадратичная интерполяция — шаг метода Брента по трём точкам."),
    ("φ(x)", "Итерационная функция в МПИ: x_{n+1} = φ(x_n)."),
    ("Скан-табулирование", "Разбиение диапазона на n точек для поиска всех смен знака."),
    ("Асимптота", "Прямая, к которой график неограниченно приближается; вертикальная = полюс."),
    ("σ (сигма)", "Заданная точность — критерий останова итераций."),
    ("Паутина", "Ломаная между графиком φ и прямой y=x, показывающая сходимость МПИ."),
    ("Модифицированный Ньютон", "x − m·f/f′ для кратного корня — возвращает p = 2."),
]

CARDS = [
    ("Сколько итераций бисекции для σ на [a,b]?", "n ≥ log₂((b−a)/σ)"),
    ("Порядок сходимости Ньютона?", "p = 2 (квадратичная), если f′(x*) ≠ 0"),
    ("Порядок секущих?", "p = (1+√5)/2 ≈ 1.618"),
    ("Условие сходимости МПИ?", "|φ′(x)| ≤ q < 1 на интервале"),
    ("Формула Ньютона?", "x_{n+1} = x_n − f(x_n)/f′(x_n)"),
    ("Как выбрать λ в МПИ?", "λ = 1/f′(x₀), тогда φ′(x₀) ≈ 0"),
    ("Связь невязки и погрешности?", "Δ ≈ r/|f′(x*)|"),
    ("Что при кратном корне m?", "Δ ≈ r^(1/m), cond = ∞, Ньютон линейный"),
    ("Почему не f(a)*f(b) < 0?", "Underflow: произведение малых чисел даёт 0. Сравнивать знаки."),
    ("Что делает Брент при плохом шаге?", "Отклоняет его и делает шаг бисекции"),
    ("Как отличить полюс от корня?", "|f| растёт втрое при уменьшении h в 10 раз"),
    ("Как найти кратность численно?", "m ≈ log₂(f(x*+2h)/f(x*+h))"),
    ("Правило Фурье — про что?", "Какой конец закрепить в методе хорд: sign f = sign f″"),
    ("Предел точности double?", "eps ≈ 2.22e−16, ≈15–16 верных знаков"),
    ("Оценка по Рунге?", "Прогон с σ и σ/100, Δ ≈ |x₂ − x₁|"),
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
                 padx=13 if big else 10, pady=8 if big else 6,
                 highlightthickness=1, highlightbackground=P["line"])
    b.bind("<Enter>", lambda e: b.configure(bg=mix(bg, P["text"], .15)))
    b.bind("<Leave>", lambda e: b.configure(bg=bg))
    b.bind("<Button-1>", lambda e: cmd())
    return b


def walk(w):
    try:
        kids = w.winfo_children()
    except Exception:
        return
    for k in kids:
        yield k
        yield from walk(k)


# ══════════════════ окно школы ══════════════════
class School(tk.Toplevel):
    def __init__(self, app, data_dir, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self._pc_skip = True
        self.file = Path(data_dir) / "school_progress.json"
        st = load_json(self.file, {})
        self.prog = st if isinstance(st, dict) else {}
        self.prog.setdefault("solved", [])
        self.prog.setdefault("cards", 0)
        self.prog.setdefault("exams", [])
        self.steps = []
        self.si = 0
        self.playing = False
        self.hint_lvl = 0
        self.task_i = 0
        self.exam = None
        self.card_i = 0
        self.card_flipped = False

        self.title("🎓 Школа численных методов")
        self.geometry("1340x880")
        self.minsize(1060, 640)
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
        s.configure("SC.Treeview", background=P["panel"], fieldbackground=P["panel"],
                    foreground=P["text"], rowheight=26, borderwidth=0, font=("Consolas", 9))
        s.configure("SC.Treeview.Heading", background=P["head"], foreground="#FFFFFF",
                    font=("Segoe UI", 9, "bold"), relief="flat", padding=6)
        s.map("SC.Treeview", background=[("selected", P["accent"])],
              foreground=[("selected", "#FFFFFF")])
        s.configure("SC.TNotebook", background=P["bg"], borderwidth=0)
        s.configure("SC.TNotebook.Tab", background=P["panel"], foreground=P["muted"],
                    padding=[13, 8], font=("Segoe UI", 9, "bold"))
        s.map("SC.TNotebook.Tab", background=[("selected", P["accent"])],
              foreground=[("selected", "#FFFFFF")])
        s.configure("SC.Horizontal.TProgressbar", troughcolor=P["panel"], background=P["ok"],
                    bordercolor=P["line"], lightcolor=P["ok"], darkcolor=P["ok"], thickness=9)
        s.configure("SC.TCombobox", fieldbackground=P["entry"], background=P["panel"],
                    foreground=P["text"], arrowcolor=P["accent"], bordercolor=P["line"])

        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="🎓  ШКОЛА · РАЗБОР · АНИМАЦИЯ · ЗАДАЧИ · ЭКЗАМЕН",
                 bg=P["head"], fg="#FFFFFF", font=("Segoe UI", 14, "bold")
                 ).pack(anchor="w", padx=16, pady=(10, 2))
        self.hdr = tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Consolas", 9))
        self.hdr.pack(anchor="w", padx=16, pady=(0, 10))
        row = tk.Frame(self, bg=P["panel"]); row.pack(fill="x")
        chip(row, "✕ Закрыть", self._close, P).pack(side="right", padx=10, pady=6)
        chip(row, "📤 Экспорт / шпаргалка", lambda: self.nb.select(6), P).pack(side="right", padx=4, pady=6)

        self.nb = ttk.Notebook(self, style="SC.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=10, pady=8)
        names = ["📐 Разбор по шагам", "🎬 Анимация", "✏️ Задачи", "🎓 Экзамен",
                 "⚠️ Ошибки и выбор", "📖 Словарь и карточки", "📤 Экспорт"]
        self.tabs = []
        for n in names:
            fr = tk.Frame(self.nb, bg=P["bg"])
            self.nb.add(fr, text=n)
            self.tabs.append(fr)
        self._t_steps(self.tabs[0])
        self._t_anim(self.tabs[1])
        self._t_tasks(self.tabs[2])
        self._t_exam(self.tabs[3])
        self._t_err(self.tabs[4])
        self._t_dict(self.tabs[5])
        self._t_exp(self.tabs[6])

        f = tk.Frame(self, bg=P["panel"], height=34); f.pack(fill="x", side="bottom")
        f.pack_propagate(False)
        self.status = tk.Label(f, text="Готов", bg=P["panel"], fg=P["muted"],
                               font=("Segoe UI", 9), anchor="w")
        self.status.pack(side="left", padx=16, fill="x", expand=True)
        self.pb = ttk.Progressbar(f, style="SC.Horizontal.TProgressbar", maximum=100, length=240)
        self.pb.pack(side="right", padx=14, pady=9)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._refresh_hdr()
        self.rebuild()

    # ---------- общее ----------
    def _refresh_hdr(self):
        self.hdr.config(text="решено задач %d/%d · карточек пройдено %d · экзаменов %d"
                             % (len(self.prog["solved"]), len(TASKS),
                                self.prog["cards"], len(self.prog["exams"])))
        self.pb["value"] = 100.0 * len(self.prog["solved"]) / max(1, len(TASKS))

    def _save(self):
        try:
            atomic_json(self.file, self.prog)
        except Exception:
            pass

    def _tv(self, parent, cols, heads, widths, height=None):
        P = self.P
        wrap = tk.Frame(parent, bg=P["line"]); wrap.pack(fill="both", expand=True)
        inner = tk.Frame(wrap, bg=P["panel"]); inner.pack(fill="both", expand=True, padx=1, pady=1)
        kw = dict(columns=cols, show="headings", style="SC.Treeview")
        if height:
            kw["height"] = height
        tv = ttk.Treeview(inner, **kw)
        for c, h, w in zip(cols, heads, widths):
            tv.heading(c, text=h)
            tv.column(c, width=w, anchor="w")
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

    def _text(self, parent, h=None, mono=True):
        P = self.P
        wrap = tk.Frame(parent, bg=P["line"]); wrap.pack(fill="both", expand=True)
        t = tk.Text(wrap, bg=P["panel"], fg=P["text"],
                    font=("Consolas", 10) if mono else ("Segoe UI", 11),
                    wrap="word", padx=16, pady=14, relief="flat", insertwidth=0)
        if h:
            t.configure(height=h)
        vs = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); t.pack(fill="both", expand=True, padx=1, pady=1)
        t.tag_configure("h", font=("Segoe UI", 13, "bold"), foreground=P["accent"], spacing3=8)
        t.tag_configure("s", font=("Consolas", 11), foreground=P["ok"],
                        background=P["code"], lmargin1=12, spacing1=6, spacing3=6)
        t.tag_configure("n", foreground=P["muted"], font=("Segoe UI", 10))
        t.tag_configure("w", foreground=P["bad"], font=("Segoe UI", 10, "bold"))
        t.bind("<Key>", lambda e: None if (e.state & 4 and e.keysym.lower() in ("c", "a")) else "break")
        return t

    def rebuild(self):
        ab = inputs(self.app)
        if ab is None:
            self.steps = [dict(kind="err", title="Некорректный вход",
                               sub="проверьте a < b, σ > 0, всё конечно", note="")]
            return
        a, b, s = ab
        try:
            f = make_f(self.app)
        except Exception as ex:
            self.steps = [dict(kind="err", title="Ошибка формулы", sub=str(ex), note="")]
            return
        self.f, self.a, self.b, self.s = f, a, b, s
        self.steps = gen_steps(self.mvar.get(), f, a, b, s)
        self.si = 0
        self._show_step()
        self._draw()

    # ---------- D2 разбор ----------
    def _t_steps(self, p):
        P = self.P
        top = tk.Frame(p, bg=P["bg"]); top.pack(fill="x", pady=6)
        tk.Label(top, text="Метод:", bg=P["bg"], fg=P["muted"],
                 font=("Segoe UI", 9)).pack(side="left", padx=(4, 6))
        self.mvar = tk.StringVar(value="Бисекция")
        cb = ttk.Combobox(top, textvariable=self.mvar, values=METHODS, state="readonly",
                          width=14, style="SC.TCombobox")
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.rebuild())
        chip(top, "🔄 Пересчитать", self.rebuild, P, "main").pack(side="left", padx=8)
        chip(top, "⬅ Пред.", lambda: self._move(-1), P).pack(side="left", padx=3)
        chip(top, "След. ➡", lambda: self._move(1), P).pack(side="left", padx=3)
        self.slab = tk.Label(top, text="", bg=P["bg"], fg=P["muted"], font=("Consolas", 9))
        self.slab.pack(side="left", padx=12)
        body = tk.Frame(p, bg=P["bg"]); body.pack(fill="both", expand=True)
        self.step_txt = self._text(body)

    def _move(self, d):
        if not self.steps:
            return
        self.si = max(0, min(len(self.steps) - 1, self.si + d))
        self._show_step()
        self._draw()

    def _show_step(self):
        t = self.step_txt
        t.configure(state=tk.NORMAL)
        t.delete("1.0", "end")
        if not self.steps:
            t.insert("end", "Нет шагов\n", "w")
        else:
            s = self.steps[self.si]
            t.insert("end", s["title"] + "\n", "h")
            t.insert("end", s.get("sub", "") + "\n", "s")
            if s.get("note"):
                t.insert("end", "\n" + s["note"] + "\n", "n")
            t.insert("end", "\n" + "─" * 70 + "\n", "n")
            t.insert("end", "Все шаги (%s):\n" % self.mvar.get(), "h")
            for k, q in enumerate(self.steps):
                mark = "▶ " if k == self.si else "   "
                t.insert("end", mark + "%2d. %s\n" % (k + 1, q.get("sub", "").split("\n")[0]),
                         "s" if k == self.si else "n")
        t.configure(state=tk.DISABLED)
        self.slab.config(text="шаг %d / %d" % (self.si + 1, max(1, len(self.steps))))

    # ---------- D6/D7 анимация ----------
    def _t_anim(self, p):
        P = self.P
        top = tk.Frame(p, bg=P["bg"]); top.pack(fill="x", pady=6)
        for txt, cmd, tone in (("⏮", lambda: self._goto(0), "ghost"),
                               ("◀", lambda: self._move(-1), "ghost"),
                               ("▶ Пуск", self._play, "ok"),
                               ("⏸ Пауза", self._pause, "warn"),
                               ("▶▶", lambda: self._move(1), "ghost"),
                               ("⏭", lambda: self._goto(10 ** 9), "ghost")):
            chip(top, txt, cmd, P, tone).pack(side="left", padx=3)
        tk.Label(top, text="задержка, мс:", bg=P["bg"], fg=P["muted"],
                 font=("Segoe UI", 9)).pack(side="left", padx=(14, 4))
        self.speed = tk.IntVar(value=700)
        tk.Scale(top, from_=100, to=2000, resolution=100, orient="horizontal",
                 variable=self.speed, showvalue=True, length=170, width=9,
                 bg=P["line"], troughcolor=P["bg"], activebackground=P["accent"],
                 highlightthickness=0, bd=0, sliderrelief="flat",
                 fg=P["text"], font=("Consolas", 8)).pack(side="left")
        self.anim_lab = tk.Label(top, text="", bg=P["bg"], fg=P["accent"],
                                 font=("Consolas", 9, "bold"))
        self.anim_lab.pack(side="left", padx=14)
        self.cv = tk.Canvas(p, bg=P["code"], highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self._draw())
        self.anim_note = tk.Label(p, text="", bg=P["panel"], fg=P["text"],
                                  font=("Consolas", 9), anchor="w", justify="left", height=3)
        self.anim_note.pack(fill="x")

    def _goto(self, i):
        self.si = max(0, min(len(self.steps) - 1, i))
        self._show_step(); self._draw()

    def _play(self):
        self.playing = True
        self._tick()

    def _pause(self):
        self.playing = False

    def _tick(self):
        if not self.playing:
            return
        if self.si >= len(self.steps) - 1:
            self.playing = False
            return
        self._move(1)
        try:
            self.after(max(100, self.speed.get()), self._tick)
        except Exception:
            pass

    def _draw(self):
        cv = getattr(self, "cv", None)
        if cv is None or not self.steps:
            return
        P = self.P
        cv.delete("all")
        W, H = cv.winfo_width(), cv.winfo_height()
        if W < 60 or H < 60:
            return
        f = getattr(self, "f", None)
        if f is None:
            return
        s = self.steps[self.si]
        mpi = s.get("kind") == "mpi"
        a, b = self.a, self.b
        pad = 44
        vals = []
        for i in range(201):
            x = a + (b - a) * i / 200
            v = (s["phi"](x) if mpi else sv(f, x))
            if math.isfinite(v):
                vals.append(v)
        if mpi:
            vals += [a, b]
        if not vals:
            return
        y0, y1 = min(vals), max(vals)
        if mpi:
            y0, y1 = min(y0, a), max(y1, b)
        span = max(1e-9, y1 - y0)
        y0 -= span * .15; y1 += span * .15
        sx = (W - 2 * pad) / max(1e-12, b - a)
        sy = (H - 2 * pad) / max(1e-12, y1 - y0)
        X = lambda x: pad + (x - a) * sx
        Y = lambda y: H - pad - (y - y0) * sy
        for i in range(6):
            gy = y0 + (y1 - y0) * i / 5
            cv.create_line(pad, Y(gy), W - pad, Y(gy), fill=P["line"])
            cv.create_text(pad - 6, Y(gy), text=nf(gy, 3), anchor="e",
                           fill=P["muted"], font=("Consolas", 7))
        if y0 <= 0 <= y1:
            cv.create_line(pad, Y(0), W - pad, Y(0), fill=P["muted"])
        if a <= 0 <= b:
            cv.create_line(X(0), pad, X(0), H - pad, fill=P["muted"])
        if mpi:
            cv.create_line(X(a), Y(a), X(b), Y(b), fill=P["warn"], dash=(5, 4))
            cv.create_text(W - pad - 6, Y(b) - 10, text="y = x", anchor="e",
                           fill=P["warn"], font=("Consolas", 8))
        pts = []
        for i in range(401):
            x = a + (b - a) * i / 400
            v = (s["phi"](x) if mpi else sv(f, x))
            if math.isfinite(v):
                pts += [X(x), Y(max(y0, min(y1, v)))]
        if len(pts) >= 4:
            cv.create_line(pts, fill=P["accent"], width=2.2)
        cv.create_text(pad + 6, pad - 14, anchor="w", fill=P["accent"],
                       font=("Consolas", 9),
                       text=("φ(x) = x − λf(x)" if mpi else "f(x)"))
        k = s.get("kind")
        try:
            if k == "bis":
                cv.create_rectangle(X(s["a"]), pad, X(s["b"]), H - pad,
                                    fill=mix(P["code"], P["accent"], .18), outline="")
                cv.create_line(X(s["c"]), pad, X(s["c"]), H - pad, fill=P["bad"], width=2)
                cv.create_oval(X(s["c"]) - 5, Y(0) - 5, X(s["c"]) + 5, Y(0) + 5,
                               fill=P["ok"], outline="")
            elif k == "newton":
                xn, fx, dx = s["xn"], s["fx"], s["dfx"]
                x1, x2 = a, b
                cv.create_line(X(x1), Y(fx + dx * (x1 - xn)), X(x2), Y(fx + dx * (x2 - xn)),
                               fill=P["bad"], width=2, dash=(6, 3))
                cv.create_oval(X(xn) - 5, Y(fx) - 5, X(xn) + 5, Y(fx) + 5,
                               fill=P["accent"], outline="")
                cv.create_line(X(s["xn1"]), Y(fx), X(s["xn1"]), Y(0),
                               fill=P["ok"], dash=(3, 3))
                cv.create_oval(X(s["xn1"]) - 5, Y(0) - 5, X(s["xn1"]) + 5, Y(0) + 5,
                               fill=P["ok"], outline="")
            elif k in ("chord", "secant"):
                if k == "chord":
                    xb = s["a"]; fb = sv(f, xb)
                else:
                    xb = s["xprev"]; fb = sv(f, xb)
                xn, fx = s["xn"], s["fx"]
                cv.create_line(X(xn), Y(fx), X(xb), Y(fb), fill=P["bad"], width=2)
                cv.create_line(X(s["xn1"]), Y(fx), X(s["xn1"]), Y(0),
                               fill=P["ok"], dash=(3, 3))
                for xx, yy, col in ((xn, fx, P["accent"]), (xb, fb, P["warn"]),
                                    (s["xn1"], 0, P["ok"])):
                    cv.create_oval(X(xx) - 5, Y(yy) - 5, X(xx) + 5, Y(yy) + 5,
                                   fill=col, outline="")
            elif k == "mpi":
                xn, nx = s["xn"], s["xn1"]
                cv.create_line(X(xn), Y(xn), X(xn), Y(nx), fill=P["bad"], width=2)
                cv.create_line(X(xn), Y(nx), X(nx), Y(nx), fill=P["ok"], width=2)
                cv.create_oval(X(xn) - 5, Y(nx) - 5, X(xn) + 5, Y(nx) + 5,
                               fill=P["accent"], outline="")
        except Exception:
            pass
        self.anim_lab.config(text="%s · шаг %d/%d" % (self.mvar.get(), self.si + 1, len(self.steps)))
        self.anim_note.config(text=s.get("sub", "") + "\n" + s.get("note", ""))

    # ---------- D3 задачи ----------
    def _t_tasks(self, p):
        P = self.P
        top = tk.Frame(p, bg=P["bg"]); top.pack(fill="x", pady=6)
        chip(top, "⬅", lambda: self._task(-1), P).pack(side="left", padx=3)
        chip(top, "➡", lambda: self._task(1), P).pack(side="left", padx=3)
        self.t_lab = tk.Label(top, text="", bg=P["bg"], fg=P["accent"],
                              font=("Segoe UI", 10, "bold"))
        self.t_lab.pack(side="left", padx=12)
        chip(top, "▶ Загрузить в приложение", self._task_load, P, "main").pack(side="right", padx=4)
        body = tk.Frame(p, bg=P["bg"]); body.pack(fill="both", expand=True)
        left = tk.Frame(body, bg=P["panel"], highlightthickness=1,
                        highlightbackground=P["line"])
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self.t_body = tk.Text(left, bg=P["panel"], fg=P["text"], font=("Consolas", 11),
                              wrap="word", padx=16, pady=14, relief="flat", insertwidth=0)
        self.t_body.pack(fill="both", expand=True)
        self.t_body.tag_configure("h", font=("Segoe UI", 13, "bold"), foreground=P["accent"])
        self.t_body.tag_configure("s", font=("Consolas", 11), foreground=P["ok"],
                                  background=P["code"])
        right = tk.Frame(body, bg=P["panel"], width=330, highlightthickness=1,
                         highlightbackground=P["line"])
        right.pack(side="right", fill="y"); right.pack_propagate(False)
        tk.Label(right, text="ВАШ ОТВЕТ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=14, pady=(12, 4))
        self.ans = tk.Entry(right, font=("Consolas", 13), bg=P["entry"], fg=P["text"],
                            insertbackground=P["accent"], relief="flat",
                            highlightthickness=1, highlightbackground=P["line"])
        self.ans.pack(fill="x", padx=14, ipady=6)
        self.ans.bind("<Return>", lambda e: self._check())
        chip(right, "✅ Проверить", self._check, P, "ok", True).pack(fill="x", padx=14, pady=8)
        self.verdict = tk.Label(right, text="", bg=P["panel"], fg=P["muted"],
                                font=("Segoe UI", 10, "bold"), wraplength=290, justify="left")
        self.verdict.pack(anchor="w", padx=14)
        tk.Label(right, text="ПОДСКАЗКИ (3 уровня)", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=14, pady=(14, 4))
        for i in (1, 2, 3):
            chip(right, ["💡 Намёк", "💡💡 Формула", "💡💡💡 Решение"][i - 1],
                 lambda i=i: self._hint(i), P).pack(fill="x", padx=14, pady=2)
        self.hint_txt = tk.Label(right, text="", bg=P["panel"], fg=P["warn"],
                                 font=("Segoe UI", 9), wraplength=290, justify="left")
        self.hint_txt.pack(anchor="w", padx=14, pady=8)
        self._task(0)

    def _task(self, d):
        self.task_i = (self.task_i + d) % len(TASKS)
        self.hint_lvl = 0
        eq, a, b, ans, meth, h1, h2, h3 = TASKS[self.task_i]
        done = self.task_i in self.prog["solved"]
        self.t_lab.config(text="Задача %d / %d %s" % (self.task_i + 1, len(TASKS),
                                                      "✅" if done else ""))
        t = self.t_body
        t.configure(state=tk.NORMAL); t.delete("1.0", "end")
        t.insert("end", "Задача %d\n" % (self.task_i + 1), "h")
        t.insert("end", "\nНайдите корень уравнения\n\n", "h")
        t.insert("end", "  f(x) = %s\n  на отрезке [%s; %s]\n" % (eq, a, b), "s")
        t.insert("end", "\nРекомендуемый метод: %s\nТочность: 1e−6\n" % meth)
        t.insert("end", "\nВведите ответ справа и нажмите «Проверить».\n"
                        "Допуск сравнения: 0.001\n")
        t.configure(state=tk.DISABLED)
        self.ans.delete(0, "end")
        self.verdict.config(text="", fg=self.P["muted"])
        self.hint_txt.config(text="")

    def _hint(self, lvl):
        self.hint_lvl = max(self.hint_lvl, lvl)
        self.hint_txt.config(text=TASKS[self.task_i][4 + lvl])

    def _check(self):
        eq, a, b, ans, *_ = TASKS[self.task_i]
        try:
            v = float(self.ans.get().replace(",", "."))
        except Exception:
            self.verdict.config(text="Введите число", fg=self.P["bad"]); return
        if abs(v - ans) <= 1e-3:
            self.verdict.config(text="✅ Верно! x = %s" % nf(ans), fg=self.P["ok"])
            if self.task_i not in self.prog["solved"]:
                self.prog["solved"].append(self.task_i)
                self._save(); self._refresh_hdr()
            self.status.config(text="Задача %d решена" % (self.task_i + 1))
        else:
            self.verdict.config(text="❌ Не совпало. Ваше: %s\nПодсказка уровня %d открыта."
                                     % (nf(v), min(3, self.hint_lvl + 1)), fg=self.P["bad"])
            self._hint(min(3, self.hint_lvl + 1))

    def _task_load(self):
        eq, a, b, *_ = TASKS[self.task_i]
        try:
            self.app.eq_entry.delete(0, "end"); self.app.eq_entry.insert(0, eq)
            self.app.a_entry.delete(0, "end"); self.app.a_entry.insert(0, str(a))
            self.app.b_entry.delete(0, "end"); self.app.b_entry.insert(0, str(b))
            self.app.sigma_entry.delete(0, "end"); self.app.sigma_entry.insert(0, "1e-6")
            if hasattr(self.app, "_nm_on_type"):
                self.app._nm_on_type()
            self.app.solve()
            self.rebuild()
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex), parent=self)

    # ---------- D4 экзамен ----------
    def _t_exam(self, p):
        P = self.P
        top = tk.Frame(p, bg=P["bg"]); top.pack(fill="x", pady=6)
        tk.Label(top, text="Вариант (seed):", bg=P["bg"], fg=P["muted"],
                 font=("Segoe UI", 9)).pack(side="left", padx=(4, 4))
        self.seed = tk.IntVar(value=1)
        tk.Spinbox(top, from_=1, to=999, textvariable=self.seed, width=6,
                   font=("Consolas", 10)).pack(side="left")
        chip(top, "🎲 Сгенерировать 30 вариантов", self._gen30, P).pack(side="left", padx=8)
        chip(top, "🎓 Начать экзамен (10 задач, 20 мин)", self._exam_start, P, "main").pack(side="left", padx=4)
        chip(top, "📤 Сдать", self._exam_finish, P, "ok").pack(side="left", padx=4)
        self.timer = tk.Label(top, text="", bg=P["bg"], fg=P["warn"],
                              font=("Consolas", 11, "bold"))
        self.timer.pack(side="right", padx=12)
        self.exam_tv = self._tv(p, ("n", "eq", "a", "b", "ans", "ok"),
                                ("№", "f(x)", "a", "b", "Ваш ответ", "Итог"),
                                (40, 320, 90, 90, 140, 90))
        self.exam_tv.bind("<Double-1>", lambda e: self._exam_answer())
        bot = tk.Frame(p, bg=P["bg"]); bot.pack(fill="x", pady=6)
        chip(bot, "✏️ Ввести ответ для выбранной строки", self._exam_answer, P, "main").pack(side="left", padx=4)
        self.exam_sum = tk.Label(bot, text="", bg=P["bg"], fg=P["text"], font=("Consolas", 10, "bold"))
        self.exam_sum.pack(side="left", padx=14)

    def _gen30(self):
        base = self.seed.get() * 1000
        rows = [gen_variant(base + i) for i in range(30)]
        self.exam_tv.delete(*self.exam_tv.get_children())
        for i, v in enumerate(rows):
            self.exam_tv.insert("", "end", values=(i + 1, v["eq"], v["a"], v["b"], "", ""),
                                tags=("odd" if i % 2 else "",))
        self.exam = None
        self.exam_sum.config(text="30 вариантов сгенерированы (seed %d) — для печати/раздачи" % base)
        self._variants = rows

    def _exam_start(self):
        base = self.seed.get() * 1000
        self.exam = dict(tasks=[gen_variant(base + i) for i in range(10)],
                         answers=[None] * 10, t0=time.time(), limit=1200, done=False)
        self.exam_tv.delete(*self.exam_tv.get_children())
        for i, v in enumerate(self.exam["tasks"]):
            self.exam_tv.insert("", "end", iid=str(i),
                                values=(i + 1, v["eq"], v["a"], v["b"], "—", ""),
                                tags=("odd" if i % 2 else "",))
        self.exam_sum.config(text="Экзамен идёт. Двойной клик по строке → ввод ответа.")
        self._exam_tick()

    def _exam_tick(self):
        if not self.exam or self.exam["done"]:
            return
        left = int(self.exam["limit"] - (time.time() - self.exam["t0"]))
        if left <= 0:
            self.timer.config(text="время вышло")
            self._exam_finish()
            return
        self.timer.config(text="%02d:%02d" % (left // 60, left % 60))
        try:
            self.after(1000, self._exam_tick)
        except Exception:
            pass

    def _exam_answer(self):
        if not self.exam:
            messagebox.showinfo("Экзамен", "Сначала нажмите «Начать экзамен»", parent=self)
            return
        s = self.exam_tv.selection()
        if not s:
            return
        i = int(s[0])
        from tkinter import simpledialog
        v = simpledialog.askstring("Ответ", "Корень для задачи %d:\n%s"
                                   % (i + 1, self.exam["tasks"][i]["eq"]), parent=self)
        if v is None:
            return
        try:
            self.exam["answers"][i] = float(v.replace(",", "."))
        except Exception:
            messagebox.showwarning("Ответ", "Нужно число", parent=self); return
        vals = list(self.exam_tv.item(str(i), "values"))
        vals[4] = nf(self.exam["answers"][i])
        self.exam_tv.item(str(i), values=vals)

    def _exam_finish(self):
        if not self.exam:
            return
        good = 0
        for i, t in enumerate(self.exam["tasks"]):
            a = self.exam["answers"][i]
            ok = a is not None and abs(a - t["ans"]) <= 1e-3
            good += ok
            vals = list(self.exam_tv.item(str(i), "values"))
            vals[5] = "✅" if ok else "❌"
            self.exam_tv.item(str(i), values=vals, tags=("ok" if ok else "bad",))
        mark = 5 if good >= 9 else 4 if good >= 7 else 3 if good >= 5 else 2
        self.exam["done"] = True
        self.exam_sum.config(text="Верно %d из 10 · оценка %d" % (good, mark))
        self.prog["exams"].append(dict(seed=self.seed.get(), good=good, mark=mark,
                                       ts=time.strftime("%Y-%m-%d %H:%M")))
        self._save(); self._refresh_hdr()
        self.timer.config(text="завершён")

    # ---------- D5 ошибки ----------
    def _t_err(self, p):
        P = self.P
        tk.Label(p, text="ТИПИЧНЫЕ СООБЩЕНИЯ И ЧТО ОНИ ЗНАЧАТ", bg=P["bg"], fg=P["accent"],
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(6, 4))
        tv = self._tv(p, ("msg", "why", "fix"), ("Сообщение", "Причина", "Что делать"),
                      (250, 380, 420), height=9)
        for i, r in enumerate(ERRORS):
            tv.insert("", "end", values=r, tags=("warn", "odd" if i % 2 else ""))
        tk.Label(p, text="СРАВНЕНИЕ МЕТОДОВ · шагов до 1e−6 на [0,3]", bg=P["bg"],
                 fg=P["accent"], font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(10, 4))
        tv2 = self._tv(p, ("m", "p", "d", "g", "n", "use"),
                       ("Метод", "Порядок p", "Нужна f′", "Гарантия", "Шагов", "Когда применять"),
                       (110, 110, 90, 110, 70, 400), height=6)
        for i, r in enumerate(COMPARE):
            tv2.insert("", "end", values=r, tags=("ok", "odd" if i % 2 else ""))

    # ---------- D8 словарь/карточки ----------
    def _t_dict(self, p):
        P = self.P
        body = tk.Frame(p, bg=P["bg"]); body.pack(fill="both", expand=True, pady=6)
        left = tk.Frame(body, bg=P["bg"]); left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        top = tk.Frame(left, bg=P["bg"]); top.pack(fill="x")
        tk.Label(top, text="поиск:", bg=P["bg"], fg=P["muted"],
                 font=("Segoe UI", 9)).pack(side="left", padx=(0, 4))
        self.gq = tk.Entry(top, width=24, font=("Consolas", 10), bg=P["entry"], fg=P["text"],
                           insertbackground=P["accent"], relief="flat",
                           highlightthickness=1, highlightbackground=P["line"])
        self.gq.pack(side="left", ipady=3)
        self.gq.bind("<KeyRelease>", lambda e: self._gloss())
        chip(top, "✕", lambda: (self.gq.delete(0, "end"), self._gloss()), P).pack(side="left", padx=4)
        self.gtv = self._tv(left, ("t", "d"), ("Термин", "Определение"), (200, 620))
        right = tk.Frame(body, bg=P["panel"], width=360, highlightthickness=1,
                         highlightbackground=P["line"])
        right.pack(side="right", fill="y"); right.pack_propagate(False)
        tk.Label(right, text="КАРТОЧКИ ДЛЯ ЗАПОМИНАНИЯ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=14, pady=(12, 6))
        self.card = tk.Label(right, text="", bg=P["code"], fg=P["text"],
                             font=("Segoe UI", 11), wraplength=310, justify="left",
                             padx=12, pady=16, height=7, anchor="nw")
        self.card.pack(fill="x", padx=14)
        chip(right, "🔄 Перевернуть", self._flip, P, "main", True).pack(fill="x", padx=14, pady=8)
        r2 = tk.Frame(right, bg=P["panel"]); r2.pack(fill="x", padx=14)
        chip(r2, "✅ Знаю", lambda: self._card(True), P, "ok").pack(side="left", expand=True, fill="x", padx=(0, 3))
        chip(r2, "↻ Повторить", lambda: self._card(False), P, "warn").pack(side="left", expand=True, fill="x")
        self.card_lab = tk.Label(right, text="", bg=P["panel"], fg=P["muted"], font=("Consolas", 9))
        self.card_lab.pack(pady=8)
        self._gloss(); self._show_card()

    def _gloss(self):
        q = self.gq.get().strip().lower()
        self.gtv.delete(*self.gtv.get_children())
        for i, (t, d) in enumerate(GLOSSARY):
            if q and q not in t.lower() and q not in d.lower():
                continue
            self.gtv.insert("", "end", values=(t, d), tags=("odd" if i % 2 else "",))

    def _show_card(self):
        q, a = CARDS[self.card_i % len(CARDS)]
        self.card.config(text=(a if self.card_flipped else q),
                         fg=self.P["ok"] if self.card_flipped else self.P["text"])
        self.card_lab.config(text="карточка %d / %d · %s"
                                  % (self.card_i % len(CARDS) + 1, len(CARDS),
                                     "ответ" if self.card_flipped else "вопрос"))

    def _flip(self):
        self.card_flipped = not self.card_flipped
        self._show_card()

    def _card(self, known):
        if known:
            self.prog["cards"] = self.prog.get("cards", 0) + 1
            self._save(); self._refresh_hdr()
        self.card_i += 1
        self.card_flipped = False
        self._show_card()

    # ---------- D9 экспорт ----------
    def _t_exp(self, p):
        P = self.P
        top = tk.Frame(p, bg=P["bg"]); top.pack(fill="x", pady=6)
        chip(top, "📄 Шпаргалка (1 страница)", self._cheat, P, "main").pack(side="left", padx=4)
        chip(top, "📤 Сохранить шпаргалку", lambda: self._save_text(CHEAT, "cheatsheet"), P).pack(side="left", padx=4)
        chip(top, "📤 Экспорт 30 вариантов", self._exp_variants, P).pack(side="left", padx=4)
        chip(top, "📤 Экспорт банка задач", self._exp_tasks, P).pack(side="left", padx=4)
        chip(top, "📤 Экспорт разбора", self._exp_steps, P).pack(side="left", padx=4)
        chip(top, "📊 Мой прогресс", self._exp_prog, P).pack(side="left", padx=4)
        self.exp_txt = self._text(p)
        self._cheat()

    def _cheat(self):
        t = self.exp_txt
        t.configure(state=tk.NORMAL); t.delete("1.0", "end")
        t.insert("end", CHEAT)
        t.configure(state=tk.DISABLED)

    def _save_text(self, text, name):
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".txt",
                                          initialfile=name + ".txt",
                                          filetypes=[("Текст", "*.txt"), ("Markdown", "*.md"),
                                                     ("CSV", "*.csv")])
        if not fp:
            return
        try:
            with open(fp, "w", encoding="utf-8-sig") as fh:
                fh.write(text)
            messagebox.showinfo("Сохранено", fp, parent=self)
        except Exception as ex:
            messagebox.showerror("Ошибка", str(ex), parent=self)

    def _exp_variants(self):
        rows = getattr(self, "_variants", None)
        if not rows:
            rows = [gen_variant(self.seed.get() * 1000 + i) for i in range(30)]
        L = ["ВАРИАНТЫ ЗАДАНИЙ · найти корень с точностью 1e−6", ""]
        for i, v in enumerate(rows):
            L.append("%2d. f(x) = %-28s  [%s; %s]   (%s)" % (i + 1, v["eq"], v["a"], v["b"], v["title"]))
        L += ["", "ОТВЕТЫ (для преподавателя):"]
        for i, v in enumerate(rows):
            L.append("%2d. %s" % (i + 1, nf(v["ans"], 8)))
        self._save_text("\n".join(L), "variants")

    def _exp_tasks(self):
        L = ["БАНК ЗАДАЧ С ПОДСКАЗКАМИ", ""]
        for i, (eq, a, b, ans, m, h1, h2, h3) in enumerate(TASKS):
            L += ["Задача %d: f(x) = %s на [%s; %s], метод %s" % (i + 1, eq, a, b, m),
                  "  подсказка 1: " + h1, "  подсказка 2: " + h2,
                  "  решение:    " + h3, ""]
        self._save_text("\n".join(L), "tasks")

    def _exp_steps(self):
        L = ["ПОШАГОВЫЙ РАЗБОР · %s" % self.mvar.get(),
             "f(x) = %s" % self.app.eq_entry.get(), ""]
        for k, s in enumerate(self.steps):
            L += ["%d. %s" % (k + 1, s["title"]), s.get("sub", ""), s.get("note", ""), ""]
        self._save_text("\n".join(L), "steps")

    def _exp_prog(self):
        L = ["МОЙ ПРОГРЕСС", "",
             "Решено задач: %d из %d" % (len(self.prog["solved"]), len(TASKS)),
             "Карточек пройдено: %d" % self.prog.get("cards", 0),
             "Экзаменов: %d" % len(self.prog["exams"]), ""]
        for e in self.prog["exams"]:
            L.append("  %s  seed=%s  верно %d/10  оценка %d"
                     % (e["ts"], e["seed"], e["good"], e["mark"]))
        self._save_text("\n".join(L), "progress")

    def _close(self):
        self.playing = False
        self._save()
        try:
            self.app._school_win = None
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


def _find_menu(app, label):
    try:
        mb = app.root.nametowidget(app.root.cget("menu"))
        last = mb.index("end")
    except Exception:
        return None
    if last is None:
        return None
    for i in range(last + 1):
        try:
            if label.lower() in str(mb.entrycget(i, "label")).lower():
                return app.root.nametowidget(mb.entrycget(i, "menu"))
        except Exception:
            continue
    return None


def install(cls, *args, **kwargs):
    data_dir, icon = None, None
    for a in args:
        if isinstance(a, (str, Path)):
            data_dir = a
        elif callable(a):
            icon = a
    if data_dir is None:
        m = sys.modules.get("__main__")
        data_dir = getattr(m, "DATA_DIR", None) or os.path.join(
            os.path.expanduser("~"), "NumericalMethods")
    data_dir = str(data_dir)

    if not hasattr(cls, "_geom"):
        cls._geom = getattr(cls, "_nm_geom", None) or _geom_fb
    if not hasattr(cls, "_series"):
        cls._series = getattr(cls, "_nm_series", None) or _series_fb

    def open_school(self):
        w = getattr(self, "_school_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._school_win = School(self, data_dir, icon)
        except Exception as ex:
            messagebox.showerror("Школа", "Не удалось открыть:\n%s" % ex)
    cls.open_school = open_school

    _oi = cls.__init__

    def __init__(self, root):
        self._school_win = None
        _oi(self, root)
        try:
            m = _find_menu(self, "Обучение")
            if m is not None:
                m.add_separator()
                m.add_command(label="🎓 Школа: разбор, анимация, задачи, экзамен",
                              command=self.open_school)
        except Exception:
            pass
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="🎓 Школа", command=self.open_school,
                      bg="#DCFCE7", fg="#166534", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="разбор по шагам · анимация · задачи · экзамен · словарь · шпаргалка",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Shift-L>", lambda e: self.open_school())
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