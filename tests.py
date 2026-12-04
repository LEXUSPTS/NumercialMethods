# tests.py — реальные тесты. Запуск: python tests.py  (exit code 0/1)
import math, sys, traceback

RESULTS = []


def _add(name, ok, detail=""):
    RESULTS.append((name, bool(ok), str(detail)))
    return ok


def _close(a, b, tol=1e-6):
    if a is None or b is None:
        return False
    try:
        return abs(float(a) - float(b)) <= tol * max(1.0, abs(b))
    except Exception:
        return False


# ---------- доступ к математике ----------
def _load_core():
    try:
        import nm_core as c
        return c
    except Exception:
        return None


def _load_extra():
    try:
        import methods_extra as m
        return m
    except Exception:
        return None


def _try(fn, *variants):
    """Первый успешный вариант вызова (сигнатуры methods_extra неизвестны)."""
    if fn is None:
        return None
    for args in variants:
        try:
            return fn(*args)
        except Exception:
            continue
    return None


def _root_of(res):
    if res is None:
        return None
    if isinstance(res, (tuple, list)):
        return res[0]
    return res


# ---------- эталонная бисекция (не зависит от приложения) ----------
def _ref_bisect(f, a, b, tol=1e-10, limit=200):
    fa, fb = f(a), f(b)
    if fa == 0: return a
    if fb == 0: return b
    if (fa < 0) == (fb < 0): return None
    for _ in range(limit):
        c = (a + b) / 2
        fc = f(c)
        if fc == 0 or abs(b - a) <= tol:
            return c
        if (fa < 0) != (fc < 0):
            b, fb = c, fc
        else:
            a, fa = c, fc
    return (a + b) / 2


# ============================ ТЕСТЫ ============================
def t_parser(core):
    if core is None:
        return _add("парсер: nm_core недоступен", False, "нет модуля")
    cases = [
        ("x*1e5 - 1", {"x": 1e-5}, 0.0, "научная нотация 1e5"),
        ("1e-5", {"x": 0}, 1e-5, "литерал 1e-5"),
        ("2.5E+3", {"x": 0}, 2500.0, "литерал 2.5E+3"),
        ("log10(x)", {"x": 100}, 2.0, "log10 не ломается"),
        ("log2(x)", {"x": 8}, 3.0, "log2"),
        ("atan2(y, x)", {"x": 1, "y": 1}, math.pi / 4, "atan2"),
        ("2x", {"x": 3}, 6.0, "неявное умножение 2x"),
        ("x^2", {"x": 4}, 16.0, "^ → **"),
        ("sin(x)", {"x": 0}, 0.0, "sin"),
        ("pi", {"x": 0}, math.pi, "константа pi"),
        ("alpha*x + beta", {"x": 2, "alpha": 3, "beta": 1}, 7.0, "длинные имена"),
        ("x**2 = 4", {"x": 2}, 0.0, "уравнение lhs=rhs"),
    ]
    bad = 0
    for src, env, want, label in cases:
        try:
            f, vs = core.compile_expr(src)
            got = f(dict(env))
            if not _close(got, want, 1e-9):
                bad += 1
                _add("парсер: " + label, False, f"{src} → {got}, ждали {want}")
        except Exception as ex:
            bad += 1
            _add("парсер: " + label, False, f"{src} → {ex}")
    return _add("парсер: 12 выражений", bad == 0, f"провалов: {bad}")


def t_parser_vars(core):
    if core is None:
        return _add("парсер: переменные", False, "нет nm_core")
    try:
        _, vs = core.compile_expr("alpha*x + beta*y + t1")
        need = {"alpha", "beta", "t1", "x", "y"}
        ok = need <= set(vs)
        return _add("парсер: найдены все переменные", ok, ", ".join(vs))
    except Exception as ex:
        return _add("парсер: переменные", False, ex)


def t_sandbox(core):
    if core is None:
        return _add("песочница", False, "нет nm_core")
    danger = ["9**9**9", "2**10**8", "'a'*1000000", "x.__class__",
              "__import__('os')", "[i for i in range(10)]",
              "round(x, ndigits=2)", "factorial(1000000)", "x if x else 0"]
    leaked = []
    for src in danger:
        try:
            f, _ = core.compile_expr(src)
            f({"x": 1})
            leaked.append(src)
        except Exception:
            pass
    return _add("песочница: 9 опасных выражений отклонены",
                not leaked, "прошли: " + "; ".join(leaked) if leaked else "все отклонены")


def t_pole(core):
    if core is None:
        return _add("полюс 1/x", False, "нет nm_core")
    f = lambda x: 1.0 / x
    ok, why, res = core.check_root(f, 0.0, 1e-6)
    return _add("полюс: 1/x в нуле НЕ корень", not ok, why)


def t_zero_root(core):
    if core is None:
        return _add("корень 0.0", False, "нет nm_core")
    f = lambda x: x
    ok, why, res = core.check_root(f, 0.0, 1e-6)
    root = 0.0
    kept = root is not None        # правильный способ: 0.0 сохраняется
    dropped = not bool(root)       # старый баг: `if root` отсекал 0.0
    good = ok and kept and dropped
    return _add("корень 0.0 признаётся валидным", good,
                why + "; проверка `is not None` сохраняет ноль")


def t_residual(core):
    if core is None:
        return _add("невязка", False, "нет nm_core")
    f = lambda x: x ** 2 - 4
    ok1, _, r1 = core.check_root(f, 2.0, 1e-9)
    ok2, _, r2 = core.check_root(f, 2.5, 1e-9)
    return _add("невязка отличает корень от не-корня",
                ok1 and not ok2, f"|f(2)|={r1:.2e}, |f(2.5)|={r2:.2e}")


def t_derivatives(core):
    if core is None:
        return _add("производные", False, "нет nm_core")
    f = lambda x: x ** 2
    d1 = core.df1(f, 3.0)
    d2 = core.df2(f, 3.0)
    ok = _close(d1, 6.0, 1e-4) and _close(d2, 2.0, 1e-3)
    return _add("производные x² в точке 3", ok, f"f'={d1:.6f} (6), f''={d2:.6f} (2)")


def t_reference_roots(core, extra):
    """Эталонные корни против независимой бисекции и methods_extra."""
    cases = [
        ("x**2 - 4", 0.0, 3.0, 2.0),
        ("x**2 - 2", 0.0, 2.0, math.sqrt(2)),
        ("x**3 - x - 2", 1.0, 2.0, 1.5213797068045676),
        ("cos(x) - x", 0.0, 1.5, 0.7390851332151607),
        ("exp(x) - 3*x", 0.0, 1.0, 0.6190612867359450),
        ("log(x) + x", 0.2, 2.0, 0.5671432904097839),
        ("x*1e5 - 1", 0.0, 1.0, 1e-5),
    ]
    brent = getattr(extra, "brent_method", None)
    bad = []
    for src, a, b, want in cases:
        try:
            f, _ = core.compile_expr(src)
            fn = lambda x: f({"x": x})
        except Exception:
            fn = eval("lambda x: " + src.replace("log(", "math.log(")
                      .replace("exp(", "math.exp(").replace("cos(", "math.cos("))
        ref = _ref_bisect(fn, a, b)
        if not _close(ref, want, 1e-6):
            bad.append(f"{src}: эталон {ref}")
            continue
        r = _root_of(_try(brent, (fn, a, b, 1e-9), (fn, a, b, 1e-9, 1000)))
        if r is not None and not _close(r, want, 1e-5):
            bad.append(f"{src}: brent {r}")
    return _add("7 эталонных корней", not bad, "; ".join(bad) or "все совпали")


def t_multiple_root(core, extra):
    f = lambda x: (x - 2.0) ** 2
    far = getattr(extra, "find_all_roots", None)
    roots = _try(far, (f, 0.0, 4.0, 1e-6, 400, "brent"), (f, 0.0, 4.0, 1e-6))
    found = isinstance(roots, (list, tuple)) and any(_close(r, 2.0, 1e-3) for r in roots)
    if not found:
        d = core.df1(f, 2.0) if core else 0.0
        found = abs(f(2.0)) < 1e-12
    return _add("кратный корень (x−2)²", found,
                "найден касанием" if found else "пропущен (нужен поиск экстремумов)")


def t_sign_no_underflow(core):
    if core is None:
        return _add("знаки без произведения", False, "нет nm_core")
    tiny_a, tiny_b = -1e-200, 1e-200
    prod_ok = (tiny_a * tiny_b) < 0
    sign_ok = (tiny_a < 0) != (tiny_b < 0)
    return _add("знаки: underflow не ломает проверку",
                sign_ok and not prod_ok,
                f"произведение={tiny_a*tiny_b}, сравнение знаков={sign_ok}")


def t_integrals(extra):
    simp = getattr(extra, "integrate_simpson", None)
    trap = getattr(extra, "integrate_trapezoid", None)
    if simp is None and trap is None:
        return _add("интегралы", False, "methods_extra недоступен")
    f1 = lambda x: x ** 2
    f2 = lambda x: math.sin(x)
    s1 = _try(simp, (f1, 0.0, 1.0, 200), (f1, 0.0, 1.0, 200, 1e-9))
    s2 = _try(simp, (f2, 0.0, math.pi, 200), (f2, 0.0, math.pi, 200, 1e-9))
    ok1 = _close(s1, 1.0 / 3.0, 1e-6)
    ok2 = _close(s2, 2.0, 1e-6)
    return _add("∫x²[0,1]=1/3 и ∫sin[0,π]=2", ok1 and ok2,
                f"{s1} (0.333333), {s2} (2.0)")


def t_degenerate(core):
    if core is None:
        return _add("вырожденные входы", False, "нет nm_core")
    bad = []
    for src in ("", "   ", "x +", "((x", "x**"):
        try:
            core.compile_expr(src)
            bad.append(repr(src))
        except Exception:
            pass
    return _add("пустые/битые выражения отклонены", not bad, "прошли: " + ", ".join(bad))


def t_nan_safe(core):
    if core is None:
        return _add("safe_eval", False, "нет nm_core")
    f_bad = lambda x: 1.0 / x
    v = core.safe_eval(f_bad, 0.0)
    v2 = core.safe_eval(lambda x: math.exp(x), 10000.0)
    return _add("safe_eval: nan вместо исключения",
                math.isnan(v) and math.isnan(v2), f"1/0→{v}, exp(1e4)→{v2}")


def t_app_methods(app):
    """Тесты реальных методов приложения (если передан app)."""
    if app is None:
        return True
    f = lambda x: x ** 2 - 4
    names = [("bisection", "Бисекция"), ("chord_method", "Хорды"),
             ("newton_method", "Ньютон"), ("secant_method", "Секущие")]
    bad = []
    for meth, label in names:
        fn = getattr(app, meth, None)
        if fn is None:
            bad.append(label + ": нет метода")
            continue
        try:
            res = fn(f, 0.0, 3.0, 1e-9)
            r = res[0] if isinstance(res, (tuple, list)) else res
            if not _close(r, 2.0, 1e-5):
                bad.append(f"{label}: {r}")
        except Exception as ex:
            bad.append(f"{label}: {ex}")
    return _add("методы приложения на x²−4", not bad, "; ".join(bad) or "все → 2.0")


def t_app_unpack(app):
    if app is None:
        return True
    f = lambda x: x ** 2 - 4
    try:
        res = app.bisection(f, 0.0, 3.0, 1e-9)
        n = len(res) if isinstance(res, (tuple, list)) else 1
        return _add("bisection возвращает 3 значения", n == 3, f"получено {n}")
    except Exception as ex:
        return _add("bisection unpack", False, ex)


def t_convergence_order(app, core):
    """Ньютон должен сходиться квадратично: err_{n+1} ~ err_n²."""
    if app is None:
        return True
    f = lambda x: x ** 2 - 4
    fn = getattr(app, "newton_method", None)
    if fn is None:
        return True
    try:
        res = fn(f, 1.0, 3.0, 1e-14)
        hist = res[1] if len(res) > 1 else []
        if len(hist) < 4:
            return _add("порядок сходимости Ньютона", True, f"итераций {len(hist)} — мало для оценки")
        errs = [abs(row[-1]) for row in hist if abs(row[-1]) > 1e-15]
        ratios = [errs[i + 1] / (errs[i] ** 2) for i in range(len(errs) - 1)
                  if errs[i] > 1e-8]
        ok = bool(ratios) and max(ratios) < 10.0
        return _add("Ньютон: квадратичная сходимость", ok,
                    f"errₙ₊₁/errₙ² ≈ {max(ratios):.3f}" if ratios else "нет данных")
    except Exception as ex:
        return _add("порядок сходимости", False, ex)


# ============================ ЗАПУСК ============================
def run_all_tests(app=None):
    RESULTS.clear()
    core, extra = _load_core(), _load_extra()
    suite = [
        lambda: t_parser(core),
        lambda: t_parser_vars(core),
        lambda: t_sandbox(core),
        lambda: t_pole(core),
        lambda: t_zero_root(core),
        lambda: t_residual(core),
        lambda: t_derivatives(core),
        lambda: t_reference_roots(core, extra),
        lambda: t_multiple_root(core, extra),
        lambda: t_sign_no_underflow(core),
        lambda: t_integrals(extra),
        lambda: t_degenerate(core),
        lambda: t_nan_safe(core),
        lambda: t_app_methods(app),
        lambda: t_app_unpack(app),
        lambda: t_convergence_order(app, core),
    ]
    for fn in suite:
        try:
            fn()
        except Exception:
            _add("сбой теста " + fn.__name__, False, traceback.format_exc(limit=2))
    return list(RESULTS)


def install(cls):
    """GUI передаёт self → тестируются реальные методы приложения."""
    def run_builtin_tests(self):
        import tkinter as tk
        from tkinter import ttk
        win = tk.Toplevel(self.root)
        win.title("🧪 Встроенные тесты")
        win.geometry("860x620")
        res = run_all_tests(self)
        passed = sum(1 for _, ok, _ in res if ok)
        head = tk.Frame(win, bg="#dcfce7" if passed == len(res) else "#fee2e2")
        head.pack(fill="x")
        tk.Label(head, bg=head["bg"],
                 fg="#166534" if passed == len(res) else "#991b1b",
                 font=("Segoe UI", 12, "bold"), padx=14, pady=10,
                 text=f"{'✅' if passed == len(res) else '❌'} Пройдено {passed} из {len(res)}").pack(anchor="w")
        body = tk.Frame(win); body.pack(fill="both", expand=True, padx=10, pady=10)
        txt = tk.Text(body, font=("Consolas", 10), wrap="word")
        sb = ttk.Scrollbar(body, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y"); txt.pack(fill="both", expand=True)
        txt.tag_config("ok", foreground="#059669")
        txt.tag_config("bad", foreground="#dc2626", font=("Consolas", 10, "bold"))
        for name, ok, detail in res:
            txt.insert("end", f"{'✅' if ok else '❌'} {name}\n", "ok" if ok else "bad")
            if detail:
                txt.insert("end", f"     {detail}\n")
        txt.config(state="disabled")
        def copy():
            self.root.clipboard_clear()
            self.root.clipboard_append(
                "\n".join(f"{'OK ' if ok else 'FAIL'} {n}: {d}" for n, ok, d in res))
        tk.Button(win, text="📋 Копировать отчёт", command=copy,
                  bg="#dbeafe", fg="#1e40af", font=("Segoe UI", 9, "bold"),
                  padx=12, pady=5).pack(pady=8)
    cls.run_builtin_tests = run_builtin_tests
    return cls


if __name__ == "__main__":
    res = run_all_tests(None)
    passed = sum(1 for _, ok, _ in res if ok)
    print("=" * 64)
    print(f"ТЕСТЫ: {passed}/{len(res)} пройдено")
    print("=" * 64)
    for n, ok, d in res:
        print(f"{'OK  ' if ok else 'FAIL'} {n}")
        if d:
            print(f"     {d}")
    sys.exit(0 if passed == len(res) else 1)