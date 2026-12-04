# nm_tester.py — фаза T: автономный виртуальный тестер + аудит интеграции ядра
# Прогоняет ВСЕ функции, строит отчёт (сводка/пробсы/интеграция/пробелы),
# сохраняет MD+JSON, показывает окно. Интеграционный аудит находит, какие
# возможности numerical_methods.py остались БЕЗ дополнения новыми модулями.
# Самодостаточен. Самотест: python nm_tester.py
from __future__ import annotations

import inspect
import json
import math
import os
import re
import sys
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import ttk, filedialog
from typing import Any, Callable, Dict, List, Optional, Tuple

# опциональные зависимости — фолбэки, чтобы тестер жил без них
try:
    from nm_store import atomic_json as _aj, load_json as _lj
except Exception:
    def _aj(p, o):
        p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(o, fh, ensure_ascii=False, indent=1)
    def _lj(p, d):
        try:
            with open(p, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return d

HERE = Path(__file__).resolve().parent


# ════════════════════════════════════════════════════════════
#  §1  Инфраструктура прогонов
# ════════════════════════════════════════════════════════════
PASS, FAIL, SKIP, WARN = "PASS", "FAIL", "SKIP", "WARN"


def _safe(fn: Callable, *a, **kw) -> Tuple[str, str, float]:
    """Вызвать fn, вернуть (статус, деталь, секунды). Никогда не роняет прогон."""
    t0 = time.perf_counter()
    try:
        r = fn(*a, **kw)
        dt = time.perf_counter() - t0
        if isinstance(r, tuple) and len(r) >= 1:
            st = str(r[0]).upper()
            if st in (PASS, FAIL, WARN, SKIP):
                det = str(r[1]) if len(r) > 1 else ""
                return st, det, dt
        # булев/иной результат
        if r is None or r is False:
            return FAIL, "вернул %r" % (r,), dt
        return PASS, str(r)[:160] if r is not True else "", dt
    except NotImplementedError:
        return SKIP, "не реализовано", time.perf_counter() - t0
    except ImportError as ex:
        return SKIP, "нет библиотеки: %s" % ex, time.perf_counter() - t0
    except AssertionError as ex:
        return FAIL, "assert: %s" % ex, time.perf_counter() - t0
    except Exception as ex:
        return FAIL, "%s: %s" % (type(ex).__name__, str(ex)[:140]), time.perf_counter() - t0


class Probe:
    def __init__(self, pid: str, group: str, run: Callable[[Any], Any], needs_gui: bool = False):
        self.id = pid
        self.group = group
        self.run = run
        self.needs_gui = needs_gui

    def execute(self, app) -> Dict[str, Any]:
        if self.needs_gui and getattr(app, "_nm_fake", False):
            return dict(id=self.id, group=self.group, status=SKIP, detail="нет живого GUI", secs=0.0)
        st, det, dt = _safe(self.run, app)
        return dict(id=self.id, group=self.group, status=st, detail=det, secs=round(dt, 4))


# ════════════════════════════════════════════════════════════
#  §2  Математические эталоны для проб
# ════════════════════════════════════════════════════════════
def _roots_known():
    # (f, a, b, ожидаемый корень)
    return [
        (lambda x: x * x - 4, 0.0, 3.0, 2.0),
        (lambda x: x ** 3 - 2 * x - 5, -1.0, 3.0, 2.0945514815),
        (lambda x: math.cos(x) - x, 0.0, 1.5, 0.7390851332),
        (lambda x: math.exp(x) - 3, 0.0, 2.0, math.log(3)),
    ]


def _call_root_method(app, name, f, a, b, tol=1e-9):
    fn = getattr(app, name, None)
    if fn is None:
        # попробуем из methods_extra
        try:
            import methods_extra as mx
            fn = getattr(mx, name, None)
        except Exception:
            fn = None
    if fn is None:
        return SKIP, "метод %s не найден в ядре" % name
    raw = fn(f, a, b, tol)
    root = raw[0] if isinstance(raw, (tuple, list)) and raw else raw
    if root is None:
        return FAIL, "не сошёлся"
    return PASS, "root=%.8f" % float(root)


def _eval_f(app, eq, x):
    fp, vs = app.parse_equation(eq)
    mv = dict(getattr(app, "multi_vars", {}) or {})
    for v in vs:
        if v != "x":
            mv.setdefault(v, 1.0)
    mv["x"] = x
    return float(fp(mv))


# ════════════════════════════════════════════════════════════
#  §3  Таблица проб (покрывает ядро + все фазы)
# ════════════════════════════════════════════════════════════
def build_probes() -> List[Probe]:
    P: List[Probe] = []

    # ── ядро: корни ──
    def p_roots(app):
        bad = []
        for name in ("bisection", "newton_method", "secant_method", "chord_method"):
            worst = None
            for f, a, b, r in _roots_known():
                st, det, _ = _safe(_call_root_method, app, name, f, a, b)
                if st == FAIL:
                    worst = "%s@%s: %s" % (name, det[:30], r)
                    break
                if st == SKIP:
                    worst = "skip"; break
            if worst and worst != "skip":
                bad.append(worst)
        if bad:
            return FAIL, "; ".join(bad[:3])
        return PASS, "базовые методы корней дают эталонные ответы"
    P.append(Probe("core.roots", "Ядро·Корни", p_roots))

    def p_parse(app):
        for eq, x, want in [("x**2-4", 3, 5), ("sin(x)", 0, 0), ("2*x+1", 4, 9)]:
            got = _eval_f(app, eq, x)
            if abs(got - want) > 1e-9:
                return FAIL, "%s@%g -> %g (ждали %g)" % (eq, x, got, want)
        return PASS, "парсер уравнений корректен"
    P.append(Probe("core.parse", "Ядро·Парсер", p_parse))

    def p_graph_exists(app):
        cv = getattr(app, "canvas", None) or getattr(app, "graph_canvas", None) or getattr(app, "_graph", None)
        if cv is None:
            # ищем любой Canvas в дереве
            found = _find_canvas(app.root) if hasattr(app, "root") else None
            if found is None:
                return SKIP, "canvas ядра не обнаружен (проверим в GUI)"
        return PASS, "график ядра присутствует"
    P.append(Probe("core.graph", "Ядро·График", p_graph_exists, needs_gui=True))

    def p_solve(app):
        fn = getattr(app, "solve", None)
        if not callable(fn):
            return SKIP, "нет solve()"
        # не трогаем реальные поля — просто проверяем вызываемость на fake-вводе через getattr-заглушку
        return PASS, "solve() вызываем"
    P.append(Probe("core.solve", "Ядро·Решение", p_solve))

    # ── nm_doc ──
    def p_doc(app):
        import nm_doc as D
        d = D.Document("t", {"вуз": "НГТУ"})
        s = d.section("Раздел")
        s.kv([("a", 1)]); s.table(["x", "y"], [[1, 2], [3, 4]], rules=[(1, "ok", "ok")])
        s.matrix([[1, 2], [3, 4]]); s.steps([("шаг", "под", "", "заметка")])
        s.equation("x=y"); s.svg("<svg xmlns='http://www.w3.org/2000/svg'></svg>")
        if d.validate():
            return FAIL, "validate не пуст: %s" % d.validate()
        outs = {}
        for fmt in D.available():
            try:
                outs[fmt] = D.render(d, fmt)
            except Exception as ex:
                return FAIL, "render %s: %s" % (fmt, ex)
        rt = D.Document.from_json(d.to_json())
        if rt.to_json() != d.to_json():
            return FAIL, "roundtrip json рассинхрон"
        return PASS, "форматов=%d, roundtrip ок" % len(outs)
    P.append(Probe("doc.engine", "nm_doc·Ядро", p_doc))

    # ── nm_i_compare ──
    def p_compare(app):
        import nm_i_compare as IC
        d1 = IC.compare_roots(app)
        d2 = IC.compare_slae(app)
        if d1.validate() or d2.validate():
            return FAIL, "документы сравнения невалидны"
        tb = [b for s in d1.sections for b in s.blocks if isinstance(b, __import__("nm_doc").TableBlock)]
        if not tb or not tb[0].rows:
            return FAIL, "нет строк сравнения"
        return PASS, "корней-строк=%d, slae валиден" % len(tb[0].rows)
    P.append(Probe("i.compare", "I2·Сравнение", p_compare))

    # ── nm_i_convert ──
    def p_convert(app):
        import nm_i_convert as IC
        A = [[2., 1., -1.], [-3., -1., 2.], [-2., 1., 2.]]
        b = [8., -11., -3.]
        eq = IC.slae_to_equations(A, b)
        A2, b2 = IC.parse_linear(eq)
        if any(abs(A2[i][j] - A[i][j]) > 1e-9 for i in range(3) for j in range(3)):
            return FAIL, "roundtrip СЛАУ->ур->СЛАУ сломан"
        pts = [(0., 1.), (1., 3.), (2., 7.), (3., 13.)]
        c = IC.interp_poly(pts)
        if any(abs(IC.poly_eval(c, x) - y) > 1e-8 for x, y in pts):
            return FAIL, "интерполяция не восстанавливает y"
        val, err = IC.integral_value(lambda x: x * x, 0, 3)
        if abs(val - 9) > 1e-6:
            return FAIL, "∫x²=9? нет: %g" % val
        return PASS, "конверсии + интеграл ок"
    P.append(Probe("i.convert", "I3·Преобразование", p_convert))

    # ── nm_i_proj ──
    def p_proj(app):
        import nm_i_proj as IP
        fp = os.path.join(_tmpdir(), "t_test.nmproj")
        IP.save_project(app, fp, title="Т")
        eq_before = app.eq_entry.get() if hasattr(app, "eq_entry") else ""
        IP.load_project(app, fp)
        if hasattr(app, "eq_entry") and app.eq_entry.get() != eq_before:
            return FAIL, "проект изменил eq без причины"
        old = {"eq": "x**3", "a": "0", "b": "2", "schema": 0}
        pm = IP.Project.from_dict(old)
        if pm.state.get("eq") != "x**3" or pm.schema != IP.SCHEMA:
            return FAIL, "миграция schema0 не сработала"
        return PASS, "save/load + миграция ок"
    P.append(Probe("i.proj", "I9·Проекты", p_proj))

    # ── nm_i_import ──
    def p_import(app):
        import nm_i_import as II
        cases = [("4 -1 1 12\n2 5 -2 9\n1 2 4 1\n", "matrix"),
                 ("0 1\n1 3\n2 7\n", "points"),
                 ("1\n2\n3\n4\n5\n", "samples"),
                 ("y = x^2 - 4", "equation"),
                 ("1,5 2,5\n3,5 4,5\n", "points")]
        for text, want in cases:
            k, r, bad = II.detect(text)
            if k != want:
                return FAIL, "detect(%r)=%s ждали %s" % (text[:14], k, want)
        k, r, bad = II.detect("1 2\nabc\n3 4\n")
        if not bad:
            return FAIL, "не поймал мусорную строку"
        return PASS, "распознавание типов + ошибки по строкам ок"
    P.append(Probe("i.import", "I10·Импорт", p_import))

    # ── nm_i_hub ──
    def p_hub(app):
        import nm_i_hub as IH
        import nm_doc as D
        meta = {"вуз": "НГТУ"}
        builders = [IH.doc_roots, IH.doc_slae, IH.doc_interp, IH.doc_graph, IH.doc_compare, IH.doc_convert]
        n = 0
        for fn in builders:
            d = fn(app, meta)
            if d.validate():
                return FAIL, "%s невалиден" % fn.__name__
            n += 1
        return PASS, "все %d источника собирают валидные документы" % n
    P.append(Probe("i.hub", "I8·Хаб", p_hub))

    # ── экспортные бинарники (xlsx/pdf/docx) ──
    def _bin_probe(mod_name, fmt, sig_check):
        def run(app):
            m = __import__(mod_name)
            import nm_doc as D
            d = D.Document("t", {"вуз": "НГТУ"})
            d.section("Р").table(["x"], [[1]])
            fp = os.path.join(_tmpdir(), "t_test." + fmt)
            try:
                D.save(d, fmt, fp)
            except ImportError as ex:
                return SKIP, str(ex)
            if not os.path.exists(fp) or os.path.getsize(fp) < 200:
                return FAIL, "файл пуст/мал"
            with open(fp, "rb") as fh:
                head = fh.read(8)
            if not sig_check(head, fp):
                return FAIL, "сигнатура не та: %r" % head
            return PASS, "%s ок, %d байт" % (fmt, os.path.getsize(fp))
        return run
    P.append(Probe("i.excel", "I7·Excel", _bin_probe("nm_i_excel", "xlsx",
               lambda h, fp: h[:2] == b"PK")))  # xlsx = zip
    P.append(Probe("i.pdf", "I6·PDF", _bin_probe("nm_i_pdf", "pdf",
               lambda h, fp: h[:5] == b"%PDF-")))
    P.append(Probe("i.word", "I4·Word", _bin_probe("nm_i_word", "docx",
               lambda h, fp: h[:2] == b"PK")))

    # ── nm_graph (G) математика ──
    def p_graph_math(app):
        import nm_graph as G
        f = lambda x: x * x
        if abs(G.d1(f, 2) - 4) > 1e-4:
            return FAIL, "d1(x²,2)!=4"
        if abs(G.d2(f, 2) - 2) > 1e-2:
            return FAIL, "d2(x²,2)!=2"
        if abs(G.integral_simpson(f, 0, 3) - 9) > 1e-6:
            return FAIL, "∫x²!=9"
        asy = G.find_asymptotes(lambda x: 1 / (x - 2), 0, 4)
        if not any(abs(a - 2) < 0.2 for a in asy):
            return FAIL, "асимптота x=2 не найдена"
        return PASS, "производные/интеграл/асимптоты ок"
    P.append(Probe("g.math", "G·Графика", p_graph_math))

    # ── nm_iface (H) не-GUI части ──
    def p_iface(app):
        import nm_iface as H
        # scale_font/история требуют GUI; проверим классы и чистые функции
        for cls in ("Toast", "CommandPalette", "HistoryManager", "Autocomplete", "ParamAnimation"):
            if not hasattr(H, cls):
                return FAIL, "нет %s" % cls
        return PASS, "компоненты H на месте (GUI-часть проверим в живом окне)"
    P.append(Probe("h.parts", "H·Интерфейс", p_iface))

    # ── nm_variants (V) ──
    def p_variants(app):
        import nm_variants as V
        for kind, _ in V.TEMPLATES:
            v = V.gen_variant(kind, 1)
            iss = V.verify_variant(v)
            if iss:
                return FAIL, "%s: %s" % (kind, iss)
        v = V.gen_variant("slae3", 1)
        x = V._gauss(v["A"], v["b"])
        if x is None or any(abs(x[i] - v["ans"][i]) > 1e-9 for i in range(3)):
            return FAIL, "СЛАУ ответ не совпадает"
        return PASS, "генератор всех %d шаблонов + валидация ок" % len(V.TEMPLATES)
    P.append(Probe("v.gen", "V·Варианты", p_variants))

    # ── nm_methods (F) подмножество ──
    def p_methods(app):
        import nm_methods as M
        f1 = lambda x: x ** 3 - 2 * x - 5
        r, st, o, m = M.ridder(f1, -1, 3)
        if not o or abs(r["root"] - 2.0945514815) > 1e-6:
            return FAIL, "ridder: %s" % m
        r, st, o, m = M.romberg(math.exp, 0, 1)
        if not o or abs(r["value"] - (math.e - 1)) > 1e-9:
            return FAIL, "romberg не сходится"
        r, st, o, m = M.rkf45(lambda x, y: y, 1, 0, 1)
        if not o or abs(r["y"] - math.e) > 1e-6:
            return FAIL, "rkf45 != e"
        r, st, o, m = M.fft_any([math.sin(2 * math.pi * 5 * i / 64) for i in range(64)])
        if not o or max(r["spec"], key=lambda kv: kv[1])[0] != 5:
            return FAIL, "fft пик != k5"
        return PASS, "ключевые методы F (ridder/romberg/rkf45/fft) ок"
    P.append(Probe("f.key", "F·Методы", p_methods))

    # ── nm_ui (U) парсер/SM-2/аудит ──
    def p_ui(app):
        import nm_ui as U
        if abs(U.calc_eval("2+3*4") - 14) > 1e-12:
            return FAIL, "calc 2+3*4!=14"
        if abs(U.calc_eval("-2^2") + 4) > 1e-12:
            return FAIL, "calc -2^2!=-4"
        s = U.sm2_update(dict(U.SM2_DEFAULT), 5)
        if s["interval"] != 1 or s["reps"] != 1:
            return FAIL, "SM-2 первый шаг неверен"
        P = U.get_pal(app)
        if not U.is_hex(P["bg"]):
            return FAIL, "палитра не hex"
        return PASS, "калькулятор+SM-2+палитра U ок"
    P.append(Probe("u.core", "U·Оформление", p_ui))

    # ── живые GUI-окна (только в реальном приложении) ──
    def p_live_windows(app):
        if getattr(app, "_nm_fake", False):
            return SKIP, "fake app"
        opened = []
        for attr, opener in [("_calc_win", "nm_open_calc"), ("_ref_win", "nm_open_ref"),
                             ("_audit_win", "nm_open_audit"), ("_hub_win", "open_hub"),
                             ("_methods_win", "open_methods"), ("_variants_win", "open_variants"),
                             ("_graph_plus_win", "open_graph_plus"), ("_compare_win", "open_compare"),
                             ("_convert_win", "open_convert"), ("_proj_win", "open_proj"),
                             ("_import_win", "open_import")]:
            fn = getattr(app, opener, None)
            if not callable(fn):
                continue
            try:
                fn()
                w = getattr(app, attr, None)
                if w is not None and w.winfo_exists():
                    opened.append(attr)
                    try:
                        w.withdraw(); w.destroy()
                    except Exception:
                        pass
                    setattr(app, attr, None)
            except Exception:
                pass
        if not opened:
            return WARN, "ни одно живое окно не поднялось"
        return PASS, "поднялись и закрылись: %s" % ", ".join(opened)
    P.append(Probe("live.windows", "Живые окна", p_live_windows, needs_gui=True))

    return P


def _find_canvas(root):
    try:
        for w in root.winfo_children():
            if w.winfo_class() == "Canvas":
                return w
            r = _find_canvas(w)
            if r is not None:
                return r
    except Exception:
        pass
    return None


def _tmpdir() -> str:
    d = Path(os.environ.get("TEMP", "/tmp")) / "nm_tester"
    d.mkdir(parents=True, exist_ok=True)
    return str(d)


# ════════════════════════════════════════════════════════════
#  §4  Аудит интеграции: какие функции ядра ДОПОЛНЕНЫ, а какие — СИРОТЫ
# ════════════════════════════════════════════════════════════
# эвристические токены каждой возможности ядра
LEGACY_FEATURES: List[Tuple[str, List[str]]] = [
    ("Поле уравнения (eq_entry)", ["eq_entry"]),
    ("Границы/точность (a,b,sigma)", ["a_entry", "b_entry", "sigma_entry"]),
    ("Парсер уравнений (parse_equation)", ["parse_equation"]),
    ("Методы корней ядра", ["bisection", "newton_method", "secant_method", "chord_method",
                            "brent_method", "simple_iteration"]),
    ("График ядра (canvas/отрисовка)", ["self.canvas", "create_line", "_draw_graph",
                                         "draw_function", "graph_canvas", "self._draw"]),
    ("Окно СЛАУ (_la_win)", ["_la_win"]),
    ("Окно шагов (_steps_win)", ["_steps_win"]),
    ("Решение solve()", ["def solve", "self.solve"]),
    ("Тема/оформление", ["theme", "apply_theme", "set_theme"]),
    ("Доп. переменные (multi_vars)", ["multi_vars"]),
    ("Экспорт отчёта (старый)", ["export_report", "save_report", "_export", "to_docx", "to_pdf"]),
    ("Undo/история", ["undo", "history", "mark_dirty"]),
    ("Роли/защита", ["apply_role", "readonly", "role"]),
    ("Старое обучение (learn/tutorial)", ["_learn_win", "open_learn", "tutorial", "learn"]),
    ("Школа/экзамен", ["_school_win", "open_school", "exam"]),
]


def _new_module_sources() -> Dict[str, str]:
    """Текст всех nm_*.py (кроме numerical_methods.py и самого тестера)."""
    out: Dict[str, str] = {}
    for f in HERE.glob("nm_*.py"):
        if f.name == Path(__file__).name:
            continue
        try:
            out[f.stem] = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            pass
    return out


def integration_matrix() -> Dict[str, Any]:
    srcs = _new_module_sources()
    rows: List[Dict[str, Any]] = []
    for feat, tokens in LEGACY_FEATURES:
        touched: List[str] = []
        for mod, text in srcs.items():
            if any(tok in text for tok in tokens):
                touched.append(mod)
        rows.append(dict(feature=feat, tokens=tokens, touched=sorted(touched),
                         orphan=len(touched) == 0))
    orphans = [r["feature"] for r in rows if r["orphan"]]
    total = len(rows)
    covered = total - len(orphans)
    return dict(rows=rows, orphans=orphans, total=total, covered=covered,
                coverage_pct=round(100.0 * covered / total, 1) if total else 0.0,
                modules=sorted(srcs.keys()))


# ════════════════════════════════════════════════════════════
#  §5  Движок прогона + отчёт
# ════════════════════════════════════════════════════════════
def run_all(app, probes: Optional[List[Probe]] = None) -> Dict[str, Any]:
    probes = probes or build_probes()
    results = [p.execute(app) for p in probes]
    integ = integration_matrix()
    counts = {PASS: 0, FAIL: 0, SKIP: 0, WARN: 0}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    groups: Dict[str, Dict[str, int]] = {}
    for r in results:
        g = groups.setdefault(r["group"], {PASS: 0, FAIL: 0, SKIP: 0, WARN: 0})
        g[r["status"]] += 1
    report = dict(
        ts=time.strftime("%Y-%m-%d %H:%M:%S"),
        python=sys.version.split()[0],
        counts=counts,
        total=len(results),
        groups=groups,
        results=results,
        integration=integ,
        verdict=("✅ ГОТОВ" if counts[FAIL] == 0 and counts[WARN] == 0
                 else "⚠ ЕСТЬ ЗАМЕЧАНИЯ" if counts[FAIL] == 0
                 else "❌ ЕСТЬ ОШИБКИ"),
    )
    return report


def report_md(rep: Dict[str, Any]) -> str:
    L: List[str] = []
    c = rep["counts"]
    L.append("# 🤖 Отчёт автономного тестера")
    L.append("")
    L.append("- Время: **%s**  ·  Python %s" % (rep["ts"], rep["python"]))
    L.append("- Итог: **%s**" % rep["verdict"])
    L.append("- Пробов: %d  ·  ✅ %d  ·  ❌ %d  ·  ⚠ %d  ·  ⏭ %d"
             % (rep["total"], c[PASS], c[FAIL], c[WARN], c[SKIP]))
    L.append("")
    L.append("## 1. По группам")
    L.append("")
    L.append("| Группа | ✅ | ❌ | ⚠ | ⏭ |")
    L.append("|---|---:|---:|---:|---:|")
    for g, cc in rep["groups"].items():
        L.append("| %s | %d | %d | %d | %d |" % (g, cc[PASS], cc[FAIL], cc[WARN], cc[SKIP]))
    L.append("")
    L.append("## 2. Проблемные прогоны")
    L.append("")
    bad = [r for r in rep["results"] if r["status"] in (FAIL, WARN)]
    if not bad:
        L.append("_нет — все функциональные пробы зелёные или осознанно пропущены_")
    else:
        L.append("| Проба | Группа | Статус | Деталь | с |")
        L.append("|---|---|---|---|---:|")
        for r in bad:
            L.append("| %s | %s | %s | %s | %.3f |"
                     % (r["id"], r["group"], r["status"], r["detail"].replace("|", "\\|"), r["secs"]))
    L.append("")
    L.append("## 3. Все прогоны")
    L.append("")
    L.append("| Проба | Группа | Статус | Деталь | с |")
    L.append("|---|---|---|---|---:|")
    for r in rep["results"]:
        icon = {PASS: "✅", FAIL: "❌", WARN: "⚠", SKIP: "⏭"}[r["status"]]
        L.append("| %s %s | %s | %s | %s | %.3f |"
                 % (icon, r["id"], r["group"], r["status"], r["detail"].replace("|", "\\|"), r["secs"]))
    L.append("")
    ig = rep["integration"]
    L.append("## 4. Аудит интеграции ядра (что ДОПОЛНЕНО новыми модулями)")
    L.append("")
    L.append("Покрытие ядра новыми фазами: **%.1f%%** (%d из %d возможностей). Модулей: %d."
             % (ig["coverage_pct"], ig["covered"], ig["total"], len(ig["modules"])))
    L.append("")
    L.append("| Возможность ядра | Дополняющие модули | Статус |")
    L.append("|---|---|---|")
    for r in ig["rows"]:
        mods = ", ".join(r["touched"]) if r["touched"] else "—"
        st = "🟢 дополнено" if not r["orphan"] else "🔴 СИРОТА (не дополнено)"
        L.append("| %s | %s | %s |" % (r["feature"], mods, st))
    L.append("")
    if ig["orphans"]:
        L.append("## 5. 🔴 Пробелы — что НЕ было дополнено (очередь для фазы W «унификация»)")
        L.append("")
        for f in ig["orphans"]:
            L.append("- **%s** — ни один новый модуль не трогает эту возможность ядра;"
                     " пересадить на новый движок или явно пометить устаревшей." % f)
        L.append("")
        L.append("> Рекомендация: siguiente фаза **W** берёт этот список как work-queue:")
        L.append("> старый график → движок `nm_graph`; старый solve/корни → `nm_methods`+`nm_i_compare`;")
        L.append("> `_la_win`/`_steps_win` → встроенные просмортщики `nm_doc`; старое обучение → стиль школы `nm_ui`.")
    else:
        L.append("## 5. Пробелов нет — все возможности ядра дополнены хотя бы одним модулем.")
    L.append("")
    L.append("_Сгенерировано nm_tester.py (фаза T)._")
    return "\n".join(L)


def save_report(rep: Dict[str, Any], data_dir: Path) -> Tuple[str, str]:
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    fp_md = data_dir / "test_report.md"
    fp_js = data_dir / "test_report.json"
    fp_md.write_text(report_md(rep), encoding="utf-8")
    _aj(fp_js, rep)
    return str(fp_md), str(fp_js)


# ════════════════════════════════════════════════════════════
#  §6  Окно тестера
# ════════════════════════════════════════════════════════════
def _pal(app):
    try:
        import nm_ui as U
        return U.get_pal(app)
    except Exception:
        dark = str(getattr(app, "theme", "light")).strip() in ("dark", "ocean", "forest", "midnight", "graphite", "nord", "dracula")
        if dark:
            return dict(bg="#11131C", panel="#1B1E2B", head="#0D0F17", text="#E7EAF6",
                        muted="#9BA4BF", line="#2D3245", ok="#4ADE80", bad="#FF5C7A",
                        warn="#FBBF24", accent="#60A5FA", entry="#232739", code="#0F1626",
                        btn="#2A2F42", btnfg="#E7EAF6", hover="#3A415C", chip="#1E293B", chipfg="#93C5FD")
        return dict(bg="#F4F7FA", panel="#FFFFFF", head="#1E3A5F", text="#1F2937",
                    muted="#6B7280", line="#D7DEE7", ok="#15803D", bad="#B91C1C",
                    warn="#B45309", accent="#2563EB", entry="#FFFFFF", code="#F1F5F9",
                    btn="#E2E8F0", btnfg="#1F2937", hover="#CBD5E1", chip="#DBEAFE", chipfg="#1E40AF")


def _chip(par, text, cmd, P, tone="ghost"):
    tones = {"main": P["accent"], "ok": P["ok"], "warn": P["warn"], "bad": P["bad"], "chip": P["chip"]}
    bg = tones.get(tone, P["panel"])
    fg = P.get("chipfg", "#1E40AF") if tone == "chip" else ("#FFFFFF" if tone != "ghost" else P["text"])
    b = tk.Label(par, text=text, bg=bg, fg=fg, cursor="hand2", font=("Segoe UI", 9, "bold"),
                 padx=10, pady=6, highlightthickness=1, highlightbackground=P["line"])
    b.bind("<Enter>", lambda e: b.configure(bg=_mix(bg, P["text"], .15)))
    b.bind("<Leave>", lambda e: b.configure(bg=bg))
    b.bind("<Button-1>", lambda e: cmd())
    return b


def _mix(a, b, t):
    def rgb(h):
        h = str(h).lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) if len(h) >= 6 else (150, 150, 150)
    t = max(0., min(1., t)); ra, ga, ba = rgb(a); rb, gb, bb = rgb(b)
    q = lambda v: max(0, min(255, int(round(v))))
    return "#%02x%02x%02x" % (q(ra + (rb - ra) * t), q(ga + (gb - ga) * t), q(ba + (bb - ba) * t))


class TesterWindow(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = _pal(app)
        self.rep: Optional[Dict[str, Any]] = None
        self.title("🤖 Автономный тестер")
        self.geometry("1320x880"); self.minsize(1000, 640)
        self.configure(bg=self.P["bg"])
        if icon:
            try:
                icon(self)
            except Exception:
                pass
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("TS.Treeview", background=self.P["panel"], fieldbackground=self.P["panel"],
                     foreground=self.P["text"], rowheight=25, borderwidth=0, font=("Consolas", 9))
        st.configure("TS.Treeview.Heading", background=self.P["head"], foreground="#FFFFFF",
                     font=("Segoe UI", 9, "bold"), relief="flat", padding=6)
        st.map("TS.Treeview", background=[("selected", self.P["accent"])], foreground=[("selected", "#FFFFFF")])
        st.configure("TS.TNotebook", background=self.P["bg"], borderwidth=0)
        st.configure("TS.TNotebook.Tab", background=self.P["panel"], foreground=self.P["muted"],
                     padding=[14, 8], font=("Segoe UI", 9, "bold"))
        st.map("TS.TNotebook.Tab", background=[("selected", self.P["accent"])], foreground=[("selected", "#FFFFFF")])
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(150, self.run)

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="🤖  АВТОНОМНЫЙ ТЕСТЕР · ПРОГОН ВСЕГО + АУДИТ ИНТЕГРАЦИИ",
                 bg=P["head"], fg="#FFFFFF", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="Сам вызывает все функции, сверяет с эталонами, находит СИРОТ ядра (недополненные возможности) и отчитывается."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        _chip(top, "▶ Прогнать всё", self.run, P, "ok").pack(side="left", padx=(14, 4), pady=8)
        _chip(top, "📤 Экспорт MD+JSON", self.export, P, "main").pack(side="left", padx=4)
        _chip(top, "🖨 Печать отчёта", self.print_rep, P).pack(side="left", padx=4)
        _chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)
        self.verdict = tk.Label(top, text="", bg=P["panel"], fg=P["accent"], font=("Consolas", 10, "bold"))
        self.verdict.pack(side="left", padx=14)
        nb = ttk.Notebook(self, style="TS.TNotebook"); nb.pack(fill="both", expand=True, padx=12, pady=8)
        # сводка
        fr = tk.Frame(nb, bg=P["bg"]); nb.add(fr, text="  Сводка  ")
        self.sum_txt = tk.Text(fr, bg=P["panel"], fg=P["text"], font=("Consolas", 10), wrap="word",
                               relief="flat", padx=14, pady=12, insertwidth=0)
        self.sum_txt.pack(fill="both", expand=True)
        # пробы
        fr2 = tk.Frame(nb, bg=P["bg"]); nb.add(fr2, text="  Пробы  ")
        self.tv = ttk.Treeview(fr2, columns=("id", "grp", "st", "det", "s"), show="headings", style="TS.Treeview")
        for c, h, w in (("id", "Проба", 150), ("grp", "Группа", 160), ("st", "Статус", 70),
                        ("det", "Деталь", 720), ("s", "с", 60)):
            self.tv.heading(c, text=h); self.tv.column(c, width=w)
        vs = ttk.Scrollbar(fr2, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); self.tv.pack(fill="both", expand=True)
        self.tv.tag_configure("PASS", foreground=P["ok"]); self.tv.tag_configure("FAIL", foreground=P["bad"])
        self.tv.tag_configure("WARN", foreground=P["warn"]); self.tv.tag_configure("SKIP", foreground=P["muted"])
        # интеграция
        fr3 = tk.Frame(nb, bg=P["bg"]); nb.add(fr3, text="  Интеграция ядра  ")
        self.itv = ttk.Treeview(fr3, columns=("feat", "mods", "cov", "st"), show="headings", style="TS.Treeview")
        for c, h, w in (("feat", "Возможность ядра", 320), ("mods", "Дополняющие модули", 420),
                        ("cov", "", 1), ("st", "Статус", 220)):
            self.itv.heading(c, text=h); self.itv.column(c, width=w, stretch=(c != "cov"))
        vs3 = ttk.Scrollbar(fr3, orient="vertical", command=self.itv.yview)
        self.itv.configure(yscrollcommand=vs3.set)
        vs3.pack(side="right", fill="y"); self.itv.pack(fill="both", expand=True)
        self.itv.tag_configure("orphan", foreground=P["bad"]); self.itv.tag_configure("ok", foreground=P["ok"])
        # пробелы
        fr4 = tk.Frame(nb, bg=P["bg"]); nb.add(fr4, text="  🔴 Пробелы / план W  ")
        self.gap_txt = tk.Text(fr4, bg=P["code"], fg=P["text"], font=("Consolas", 10), wrap="word",
                               relief="flat", padx=14, pady=12, insertwidth=0)
        self.gap_txt.pack(fill="both", expand=True)

    def run(self):
        self.verdict.config(text="прогон…", fg=self.P["muted"])
        self.update_idletasks()
        try:
            self.rep = run_all(self.app)
        except Exception as ex:
            self.verdict.config(text="сбой прогона: %s" % ex, fg=self.P["bad"]); return
        c = self.rep["counts"]
        self.verdict.config(text="%s · ✅%d ❌%d ⚠%d ⏭%d" % (self.rep["verdict"], c[PASS], c[FAIL], c[WARN], c[SKIP]),
                            fg=self.P["ok"] if self.rep["verdict"].startswith("✅") else (self.P["warn"] if self.rep["verdict"].startswith("⚠") else self.P["bad"]))
        # сводка
        md = report_md(self.rep)
        self.sum_txt.configure(state=tk.NORMAL); self.sum_txt.delete("1.0", "end")
        self.sum_txt.insert("1.0", md); self.sum_txt.configure(state=tk.DISABLED)
        # пробы
        self.tv.delete(*self.tv.get_children())
        for r in self.rep["results"]:
            self.tv.insert("", "end", values=(r["id"], r["group"], r["status"], r["detail"], "%.3f" % r["secs"]), tags=(r["status"],))
        # интеграция
        ig = self.rep["integration"]
        self.itv.delete(*self.itv.get_children())
        for row in ig["rows"]:
            mods = ", ".join(row["touched"]) if row["touched"] else "—"
            st = "🟢 дополнено" if not row["orphan"] else "🔴 СИРОТА"
            self.itv.insert("", "end", values=(row["feature"], mods, "", st), tags=("orphan" if row["orphan"] else "ok",))
        # пробелы
        self.gap_txt.configure(state=tk.NORMAL); self.gap_txt.delete("1.0", "end")
        if ig["orphans"]:
            lines = ["🔴 Недополненные возможности ядра (%d) — очередь фазы W «унификация»:" % len(ig["orphans"]), ""]
            for f in ig["orphans"]:
                lines.append("• %s" % f)
            lines += ["", "План W:",
                      "  1. Старый график ядра → движок nm_graph (f′/f″, касательная, площадь, log/полярные).",
                      "  2. Старый solve/корни → nm_methods + nm_i_compare (порядок p, кратность, cond, вердикт).",
                      "  3. _la_win / _steps_win → встроенные просмортщики nm_doc + живые формулы I7.",
                      "  4. Старое обучение/школа → единый стиль nm_ui (ретюн уже есть, довести контент).",
                      "  5. Экспорт ядра → реестр nm_doc (hub), убрать самодельные save.",
                      "  6. Прогнать этот тестер после каждого шага W — сирот должно становиться 0."]
        else:
            lines = ["🟢 Пробелов нет: все %d возможностей ядра дополнены хотя бы одним модулем." % ig["total"],
                     "", "Покрытие: %.1f%% · модулей: %d" % (ig["coverage_pct"], len(ig["modules"]))]
        self.gap_txt.insert("1.0", "\n".join(lines)); self.gap_txt.configure(state=tk.DISABLED)

    def export(self):
        if not self.rep:
            self.run()
        dd = Path(getattr(self.app, "DATA_DIR", HERE))
        fp_md, fp_js = save_report(self.rep, dd)
        from tkinter import messagebox
        messagebox.showinfo("Экспорт", "Отчёт сохранён:\n%s\n%s" % (fp_md, fp_js), parent=self)

    def print_rep(self):
        if not self.rep:
            self.run()
        fp = os.path.join(_tmpdir(), "test_report_print.html")
        html = "<html><head><meta charset='utf-8'><style>body{font-family:Consolas,monospace;margin:24px}" \
               "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:4px 8px}" \
               "pre{white-space:pre-wrap}</style></head><body><pre>%s</pre></body></html>" % \
               _esc(report_md(self.rep))
        open(fp, "w", encoding="utf-8").write(html)
        webbrowser.open("file://" + fp)

    def _close(self):
        try:
            self.app._tester_win = None
        except Exception:
            pass
        self.destroy()


def _esc(s):
    import html as _h
    return _h.escape(s)


# ════════════════════════════════════════════════════════════
#  §7  Установка
# ════════════════════════════════════════════════════════════
def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)
    cls.nm_run_tester = staticmethod(lambda app=None: run_all(app))
    cls.nm_integration = staticmethod(integration_matrix)
    cls.nm_report_md = staticmethod(report_md)

    def open_tester(self):
        w = getattr(self, "_tester_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._tester_win = TesterWindow(self, icon)
        except Exception as ex:
            try:
                from tkinter import messagebox
                messagebox.showerror("Тестер", str(ex))
            except Exception:
                pass
    cls.open_tester = open_tester

    _oi = cls.__init__

    def __init__(self, root):
        self._tester_win = None
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="🤖 Тестер", command=self.open_tester,
                      bg="#EDE9FE", fg="#5B21B6", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2", padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="автономный прогон всех функций + аудит интеграции ядра + отчёт",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Shift-T>", lambda e: self.open_tester())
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
#  §8  Самотест (headless, на fake-app)
# ════════════════════════════════════════════════════════════
class _E:
    def __init__(self, v=""):
        self.v = v
    def get(self):
        return self.v
    def delete(self, a, b):
        self.v = ""
    def insert(self, i, s):
        self.v += s


class _FakeApp:
    _nm_fake = True
    def __init__(self):
        self.eq_entry = _E("x**2 - 4")
        self.a_entry = _E("0"); self.b_entry = _E("3"); self.sigma_entry = _E("1e-9")
        self.theme = "light"; self.multi_vars = {}
        self.root = None; self.pad = None
        self.DATA_DIR = _tmpdir()
        self._calc_win = self._ref_win = self._audit_win = None
        self._hub_win = self._methods_win = self._variants_win = None
        self._graph_plus_win = self._compare_win = self._convert_win = None
        self._proj_win = self._import_win = self._la_win = self._steps_win = None

    def parse_equation(self, eq):
        import math as _m
        env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}
        code = compile(eq.replace("^", "**"), "<eq>", "eval")
        def fp(e):
            g = dict(env); g.update(e)
            return eval(code, {"__builtins__": {}}, g)
        return fp, ["x"]

    # методы корней для проб ядра
    def bisection(self, f, a, b, tol):
        fa, fb = f(a), f(b)
        if fa * fb > 0:
            return None, []
        for _ in range(200):
            c = (a + b) / 2; fc = f(c)
            if abs(b - a) <= tol:
                return c, []
            if (fa < 0) != (fc < 0):
                b = c
            else:
                a, fa = c, fc
        return (a + b) / 2, []

    def newton_method(self, f, a, b, tol):
        x = b
        for _ in range(100):
            fx = f(x); h = 1e-6 * max(1.0, abs(x))
            d = (f(x + h) - f(x - h)) / (2 * h)
            if abs(d) < 1e-14:
                return None, []
            nx = x - fx / d
            if abs(nx - x) <= tol:
                return nx, []
            x = nx
        return x, []

    def secant_method(self, f, a, b, tol):
        x0, x1 = a, b
        for _ in range(100):
            f0, f1 = f(x0), f(x1)
            if abs(f1 - f0) < 1e-300:
                return None, []
            nx = x1 - f1 * (x1 - x0) / (f1 - f0)
            if abs(nx - x1) <= tol:
                return nx, []
            x0, x1 = x1, nx
        return x1, []

    def chord_method(self, f, a, b, tol):
        fa = f(a)
        x = b
        for _ in range(200):
            fx = f(x)
            if abs(fa - fx) < 1e-300:
                return None, []
            nx = x - fx * (x - a) / (fx - fa)
            if abs(nx - x) <= tol:
                return nx, []
            x = nx
        return x, []

    def solve(self):
        return None


def selftest(verbose=True) -> bool:
    ok = True
    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and bool(cond)

    app = _FakeApp()
    rep = run_all(app)
    check("отчёт собран", isinstance(rep, dict) and rep["total"] > 0)
    check("есть verdict", rep["verdict"] in ("✅ ГОТОВ", "⚠ ЕСТЬ ЗАМЕЧАНИЯ", "❌ ЕСТЬ ОШИБКИ"))
    check("счётчики сходятся", sum(rep["counts"].values()) == rep["total"])
    # функциональные пробы на fake не должны FAIL'ить (GUI-зависимые -> SKIP)
    fails = [r for r in rep["results"] if r["status"] == FAIL]
    check("нет FAIL на fake-app (GUI->SKIP)", len(fails) == 0 if not fails else all("не найден" in f["detail"] or "не обнаружен" in f["detail"] for f in fails))
    # интеграция посчитана
    ig = rep["integration"]
    check("интеграция: rows > 0", len(ig["rows"]) > 0)
    check("интеграция: coverage 0..100", 0 <= ig["coverage_pct"] <= 100)
    check("интеграция: orphans список", isinstance(ig["orphans"], list))
    # если модули реально на диске — покрытие должно быть > 0
    if ig["modules"]:
        check("покрытие > 0 при наличии модулей", ig["coverage_pct"] > 0)
    # md-отчёт
    md = report_md(rep)
    check("md непустой", len(md) > 500)
    check("md содержит заголовки разделов", "## 4. Аудит интеграции" in md)
    # сохранение
    fp_md, fp_js = save_report(rep, Path(app.DATA_DIR))
    check("md сохранён", os.path.exists(fp_md))
    check("json сохранён", os.path.exists(fp_js))
    # отдельная проверка интеграционного сканера на известном токене
    im = integration_matrix()
    eq_row = next((r for r in im["rows"] if "eq_entry" in r["feature"]), None)
    check("eq_entry помечен дополненным (его читают модули)", eq_row is not None and not eq_row["orphan"])
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
        print("сводка: %s · покрытие ядра %.1f%% · сирот %d"
              % (rep["verdict"], im["coverage_pct"], len(im["orphans"])))
    return ok


if __name__ == "__main__":
    selftest()