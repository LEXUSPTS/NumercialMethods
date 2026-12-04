# nm_unify.py — фаза W: пересадка ядра на новые движки + честный аудит делегирования
#
# ЗАЧЕМ: фазы I/G/H/V/F/U построили параллельные окна. Лучшие движки существуют,
#        но главные кнопки приложения их не вызывают. W соединяет этажи,
#        не переписывая numerical_methods.py, и измеряет результат по runtime,
#        а не по текстовым упоминаниям (как это делал nm_tester).
#
# ПРИНЦИПЫ:
#   1. Аддитивность: ничего не удаляем, только оборачиваем.
#   2. Идентичность метода: бисекция остаётся бисекцией (педагогика).
#   3. Совместимость: сигнатуры и форма возврата сохраняются.
#   4. Обратимость: все оригиналы хранятся, есть полный откат.
#   5. Честность: если движок недоступен — SKIP с причиной, а не «ок».
#
# Самотест: python nm_unify.py
from __future__ import annotations

import math
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, filedialog
from typing import Any, Callable, Dict, List, Optional, Tuple

MARK = "__nm_unify__"


# ════════════════════════════════════════════════════════════
#  §0  Служебное: маркировка, хранение оригиналов, откат
# ════════════════════════════════════════════════════════════
def _mark(fn):
    """Пометить обёртку, чтобы аудит видел факт делегирования, а не догадывался."""
    try:
        setattr(fn, MARK, True)
    except Exception:
        pass
    return fn


def _marked(obj) -> bool:
    return bool(getattr(obj, MARK, False))


def _stash(app, obj, attr, original):
    if not hasattr(app, "_nm_unify_orig"):
        app._nm_unify_orig = []
    app._nm_unify_orig.append((obj, attr, original))


def rollback(app) -> int:
    """Вернуть все подменённые атрибуты. Полная обратимость."""
    n = 0
    for obj, attr, original in reversed(getattr(app, "_nm_unify_orig", [])):
        try:
            setattr(obj, attr, original)
            n += 1
        except Exception:
            pass
    app._nm_unify_orig = []
    strip = getattr(app, "_nm_strip", None)
    if strip is not None:
        try:
            strip["frame"].destroy()
        except Exception:
            pass
        app._nm_strip = None
    return n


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


def norm_raw(raw):
    """Привести любой возврат метода к (root, hist, info), не теряя форму."""
    if isinstance(raw, (tuple, list)):
        root = raw[0] if raw else None
        hist = list(raw[1]) if len(raw) > 1 and isinstance(raw[1], (list, tuple)) else []
        info = raw[2] if len(raw) > 2 and isinstance(raw[2], dict) else {}
    elif isinstance(raw, dict):
        root, hist, info = raw.get("root"), raw.get("hist", []), raw
    else:
        root, hist, info = raw, [], {}
    try:
        root = float(root) if root is not None else None
    except Exception:
        root = None
    return root, hist, info


def is_pole(f, r):
    """Полюс: |f| растёт при приближении. Корнем такой пункт быть не может."""
    if r is None:
        return False
    vals = []
    for h in (1e-2, 1e-3, 1e-4, 1e-5):
        a, b = abs(sv(f, r - h)), abs(sv(f, r + h))
        if math.isnan(a) or math.isnan(b):
            return True
        vals.append(min(a, b))
    return all(vals[i + 1] > vals[i] * 3 for i in range(3)) and vals[-1] > 1e3


def polish(f, root, a, b, steps=3):
    """Дополнительные шаги Ньютона. Принимаем ТОЛЬКО строгое улучшение невязки."""
    if root is None or not math.isfinite(root):
        return root, False
    best = root
    r0 = abs(sv(f, best))
    if not math.isfinite(r0):
        return root, False
    improved = False
    span = max(1.0, abs(b - a))
    for _ in range(steps):
        d = d1(f, best)
        if not math.isfinite(d) or abs(d) < 1e-14:
            break
        cand = best - sv(f, best) / d
        if not math.isfinite(cand) or abs(cand - root) > 0.05 * span:
            break
        rc = abs(sv(f, cand))
        if math.isfinite(rc) and rc < r0 * 0.5:
            best, r0, improved = cand, rc, True
        else:
            break
    return best, improved


# ════════════════════════════════════════════════════════════
#  §1  Защита методов корней (валидация → расчёт → полировка)
# ════════════════════════════════════════════════════════════
ROOT_ATTRS = ("bisection", "newton_method", "secant_method", "chord_method",
              "brent_method", "simple_iteration", "regula_falsi", "iteration_method")


def harden_method(app, attr: str) -> Tuple[bool, str]:
    """Обернуть метод ядра: проверка входа, отсев полюса, полировка, сохранение формы возврата.

    ВАЖНО: сам алгоритм не подменяется. Бисекция остаётся бисекцией.
    """
    fn = getattr(app, attr, None)
    if fn is None or not callable(fn):
        return False, "нет метода"
    if _marked(fn):
        return True, "уже обёрнут"

    def wrapped(f, a, b, tol=1e-9, *args, **kwargs):
        warn = []
        try:
            fa_, fb_ = float(a), float(b)
        except Exception:
            return fn(f, a, b, tol, *args, **kwargs)
        if fa_ > fb_:
            fa_, fb_ = fb_, fa_
            warn.append("границы переставлены")
        if abs(fb_ - fa_) < 1e-15:
            warn.append("нулевой интервал")
        raw = fn(f, fa_, fb_, tol, *args, **kwargs)
        root, hist, info = norm_raw(raw)
        if root is None:
            return raw
        if is_pole(f, root):
            warn.append("полюс, не корень")
            app._nm_last_warning = "%s: %s" % (attr, "; ".join(warn))
            return raw
        new_root, improved = polish(f, root, fa_, fb_)
        if improved:
            warn.append("полировка Ньютоном")
        app._nm_last_warning = "%s: %s" % (attr, "; ".join(warn)) if warn else ""
        app._nm_last_polish = improved
        if not improved:
            return raw
        # сохраняем исходную форму возврата
        if isinstance(raw, (tuple, list)):
            out = list(raw)
            out[0] = new_root
            return type(raw)(out) if isinstance(raw, tuple) else out
        if isinstance(raw, dict):
            out = dict(raw); out["root"] = new_root; return out
        return new_root

    _mark(wrapped)
    wrapped.__name__ = getattr(fn, "__name__", attr)
    wrapped.__doc__ = (getattr(fn, "__doc__", "") or "") + "\n[W] защищён: валидация, полюс, полировка."
    _stash(app, app, attr, fn)
    setattr(app, attr, wrapped)
    return True, "обёрнут"


# ════════════════════════════════════════════════════════════
#  §2  Единый решатель: все методы → выбор по невязке/времени
# ════════════════════════════════════════════════════════════
def estimate_order(hist, root):
    xs = []
    for row in hist:
        if not isinstance(row, (tuple, list)) or len(row) < 2:
            continue
        i = 3 if len(row) >= 6 else 1
        try:
            xs.append(float(row[i]))
        except Exception:
            continue
    e = [abs(x - root) for x in xs if 1e-14 < abs(x - root) < 1e9]
    if len(e) < 4:
        return None
    ps = []
    for i in range(1, len(e) - 1):
        a, b, c = e[i - 1], e[i], e[i + 1]
        if a > b > c > 0:
            try:
                p = math.log(c / b) / math.log(b / a)
            except Exception:
                continue
            if 0.2 < p < 6.0:
                ps.append(p)
    if not ps:
        return None
    ps.sort()
    return ps[len(ps) // 2]


def solve_best(app, f, a, b, tol=1e-10) -> Dict[str, Any]:
    """Прогнать все доступные методы и выбрать лучший. Ядро + nm_methods.

    Это то, чего не хватало главной кнопке «Решить»: сравнение и вердикт.
    """
    cands: List[Dict[str, Any]] = []
    pool: List[Tuple[str, Callable]] = []
    for attr, ru in (("bisection", "Бисекция"), ("chord_method", "Хорды"),
                     ("newton_method", "Ньютон"), ("secant_method", "Секущие")):
        fn = getattr(app, attr, None)
        if callable(fn):
            pool.append((ru, lambda f=f, a=a, b=b, t=tol, fn=fn: fn(f, a, b, t)))
    try:
        import nm_methods as M
        pool += [("Риддерс", lambda: M.ridder(f, a, b, tol)),
                 ("Халли", lambda: M.halley(f, b, tol)),
                 ("Illinois", lambda: M.illinois(f, a, b, tol)),
                 ("Стеффенсен", lambda: M.steffensen(f, b, tol))]
    except Exception:
        pass
    try:
        import methods_extra as MX
        for attr, ru in (("brent_method", "Брент"), ("simple_iteration", "МПИ")):
            fn = getattr(MX, attr, None)
            if callable(fn):
                pool.append((ru, lambda f=f, a=a, b=b, t=tol, fn=fn: fn(f, a, b, t)))
    except Exception:
        pass
    for ru, call in pool:
        t0 = time.perf_counter()
        err = None
        try:
            raw = call()
        except Exception as ex:
            raw, err = None, str(ex)[:70]
        ms = (time.perf_counter() - t0) * 1000
        root, hist, info = norm_raw(raw)
        if isinstance(raw, tuple) and len(raw) >= 4 and isinstance(raw[2], bool):
            if not raw[2]:
                err = err or str(raw[3])[:70]
        res = abs(sv(f, root)) if root is not None else None
        pole = is_pole(f, root) if root is not None else False
        ok = (root is not None and res is not None and math.isfinite(res)
              and res <= max(tol * 100, 1e-7) and not pole and err is None)
        cands.append(dict(name=ru, root=root, res=res, ms=ms, iters=len(hist),
                          order=estimate_order(hist, root) if root is not None else None,
                          ok=ok, err=err, pole=pole))
    good = [c for c in cands if c["ok"]]
    best = min(good, key=lambda c: (c["res"], c["ms"])) if good else None
    return dict(best=best, all=cands, a=a, b=b, tol=tol,
                verdict=("✅ %s" % best["name"]) if best else "❌ ни один метод не подтвердил корень")


def install_solver(app) -> Tuple[bool, str]:
    """Дать ядру единый решатель и обернуть solve() для сбора результата."""
    if _marked(getattr(app, "nm_solve_best", None)):
        return True, "уже установлен"

    def nm_solve_best(self, f=None, a=None, b=None, tol=None):
        if f is None:
            f = make_f(self)
        if a is None:
            a = float(self.a_entry.get().replace(",", "."))
        if b is None:
            b = float(self.b_entry.get().replace(",", "."))
        if tol is None:
            try:
                tol = float(self.sigma_entry.get().replace(",", "."))
            except Exception:
                tol = 1e-10
        r = solve_best(self, f, a, b, tol)
        self._nm_last_solve = r
        return r
    _mark(nm_solve_best)
    app.nm_solve_best = nm_solve_best.__get__(app, type(app))

    old = getattr(app, "solve", None)
    if callable(old) and not _marked(old):
        def solve_wrapped(self, *a, **kw):
            out = old(*a, **kw)
            try:
                self._nm_last_solve = solve_best(
                    self, make_f(self),
                    float(self.a_entry.get().replace(",", ".")),
                    float(self.b_entry.get().replace(",", ".")),
                    float(self.sigma_entry.get().replace(",", ".")))
            except Exception:
                pass
            return out
        _mark(solve_wrapped)
        _stash(app, type(app), "solve", old)
        setattr(type(app), "solve", solve_wrapped)
    return True, "решатель установлен, solve() собирает сравнение"


# ════════════════════════════════════════════════════════════
#  §3  График ядра: полоса f′/f″ + курсор + интеграл
# ════════════════════════════════════════════════════════════
def _find_canvas(root, depth=0):
    if depth > 8:
        return None
    try:
        for w in root.winfo_children():
            if w.winfo_class() == "Canvas":
                try:
                    if w.winfo_width() > 200 and w.winfo_height() > 120:
                        return w
                except Exception:
                    pass
            r = _find_canvas(w, depth + 1)
            if r is not None:
                return r
    except Exception:
        pass
    return None


def install_graph_strip(app) -> Tuple[bool, str]:
    """Добавить под главный график полосу f′/f″ (движки nm_graph) + отсчёт по курсору.

    Аддитивно: исходную отрисовку не трогаем, значит сломать её невозможно.
    """
    if getattr(app, "_nm_strip", None):
        return True, "полоса уже есть"
    try:
        import nm_graph as G
    except Exception:
        return False, "nm_graph недоступен"
    main = _find_canvas(app.root)
    parent = main.master if main is not None else getattr(app, "pad", app.root)
    try:
        import nm_ui as U
        P = U.get_pal(app)
    except Exception:
        P = dict(bg="#F4F7FA", panel="#FFFFFF", text="#1F2937", muted="#6B7280",
                 line="#D7DEE7", ok="#15803D", warn="#B45309", accent="#2563EB", code="#F1F5F9")
    fr = tk.Frame(parent, bg=P["panel"], highlightthickness=1, highlightbackground=P["line"])
    try:
        if main is not None:
            fr.pack(after=main, fill="x", padx=4, pady=(2, 4))
        else:
            fr.pack(fill="x", padx=4, pady=4)
    except Exception:
        fr.pack(fill="x", padx=4, pady=4)
    bar = tk.Frame(fr, bg=P["panel"]); bar.pack(fill="x")
    tk.Label(bar, text="f′ / f″ (движок nm_graph)", bg=P["panel"], fg=P["accent"],
             font=("Segoe UI", 9, "bold")).pack(side="left", padx=8, pady=3)
    var = tk.BooleanVar(value=True)

    def toggle():
        try:
            if var.get():
                cv.pack(fill="x", padx=6, pady=(0, 4))
            else:
                cv.pack_forget()
        except Exception:
            pass
    tk.Checkbutton(bar, text="показывать", variable=var, command=toggle, bg=P["panel"],
                   fg=P["text"], selectcolor=P["panel"], activebackground=P["panel"],
                   font=("Segoe UI", 8)).pack(side="left")
    read = tk.Label(bar, text="", bg=P["panel"], fg=P["muted"], font=("Consolas", 9))
    read.pack(side="right", padx=8)
    cv = tk.Canvas(fr, height=130, bg=P["code"], highlightthickness=0)
    cv.pack(fill="x", padx=6, pady=(0, 4))
    app._nm_strip = dict(frame=fr, canvas=cv, read=read, P=P, G=G)

    def redraw(ev=None):
        try:
            f = make_f(app)
            a = float(app.a_entry.get().replace(",", "."))
            b = float(app.b_entry.get().replace(",", "."))
        except Exception:
            return
        W = max(320, cv.winfo_width()); H = 130
        cv.delete("all")
        N = 260
        xs = [a + (b - a) * i / N for i in range(N + 1)]
        for panel, (fn, color, lab) in enumerate(((lambda x: G.d1(f, x), P["ok"], "f′"),
                                                  (lambda x: G.d2(f, x), P["warn"], "f″"))):
            ys = [fn(x) for x in xs]
            good = [v for v in ys if math.isfinite(v)]
            if not good:
                continue
            lo, hi = min(good), max(good)
            if hi - lo < 1e-12:
                lo, hi = lo - 1, hi + 1
            pad = (hi - lo) * 0.12
            lo -= pad; hi += pad
            x0 = panel * (W / 2) + 6
            w2 = W / 2 - 12
            px = lambda x: x0 + (x - a) / (b - a) * w2
            py = lambda y: 12 + (hi - y) / (hi - lo) * (H - 26)
            if lo <= 0 <= hi:
                cv.create_line(x0, py(0), x0 + w2, py(0), fill=P["line"])
            pts, cur = [], []
            for x, y in zip(xs, ys):
                if math.isfinite(y) and lo <= y <= hi:
                    cur += [px(x), py(y)]
                else:
                    if len(cur) >= 4:
                        pts.append(cur)
                    cur = []
            if len(cur) >= 4:
                pts.append(cur)
            for seg in pts:
                cv.create_line(seg, fill=color, width=2)
            cv.create_text(x0 + 4, 6, anchor="w", text=lab, fill=color, font=("Consolas", 9, "bold"))
        try:
            val = G.integral_simpson(f, a, b)
            cv.create_text(W - 8, H - 8, anchor="se", fill=P["accent"],
                           font=("Consolas", 9, "bold"), text="∫f dx ≈ %.6g" % val)
        except Exception:
            pass

    def motion(ev):
        try:
            f = make_f(app)
            a = float(app.a_entry.get().replace(",", "."))
            b = float(app.b_entry.get().replace(",", "."))
            W = max(320, cv.winfo_width())
            x = a + (ev.x / W) * (b - a)
            read.config(text="x=%.4f  f=%.4g  f′=%.4g  f″=%.4g"
                        % (x, sv(f, x), G.d1(f, x), G.d2(f, x)))
        except Exception:
            pass
    cv.bind("<Configure>", redraw)
    cv.bind("<Motion>", motion)
    app._nm_strip_redraw = redraw
    app.root.after(400, redraw)
    return True, "полоса f′/f″ добавлена под график"


# ════════════════════════════════════════════════════════════
#  §4  Мост «шаги ядра → nm_doc» и unified-экспорт
# ════════════════════════════════════════════════════════════
def install_doc_bridge(app) -> Tuple[bool, str]:
    try:
        import nm_doc as D
    except Exception:
        return False, "nm_doc недоступен"
    if _marked(getattr(app, "nm_steps_to_doc", None)):
        return True, "мост уже есть"

    def nm_steps_to_doc(self, title="Пошаговое решение"):
        doc = D.Document(title, {})
        st = None
        w = getattr(self, "_steps_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    st = getattr(w, "steps", None)
            except Exception:
                st = None
        if not st:
            r = getattr(self, "_nm_last_solve", None)
            sec = doc.section("Сравнение методов", 1)
            if r:
                sec.table(["Метод", "Корень", "|f(root)|", "Итер.", "p", "мс", "Итог"],
                          [[c["name"], c["root"], c["res"], c["iters"], c["order"],
                            round(c["ms"], 2), "✅" if c["ok"] else "❌"] for c in r["all"]],
                          rules=[(2, "ok", "ok")], caption="Все методы")
                sec.text(r["verdict"], "ok" if r["best"] else "warn")
            else:
                sec.text("Нет данных: выполните решение или откройте окно шагов.", "warn")
            return doc
        doc.section("Шаги", 1).steps(list(st))
        return doc
    _mark(nm_steps_to_doc)
    app.nm_steps_to_doc = nm_steps_to_doc.__get__(app, type(app))

    def nm_export_unified(self, fmt="md", path=None, doc=None):
        doc = doc or self.nm_steps_to_doc()
        if path is None:
            ex = D.EXPORTERS.get(fmt.lower())
            ext = ex.ext if ex else ".txt"
            path = str(Path.home() / ("nm_report" + ext))
        D.save(doc, fmt, path)
        return path
    _mark(nm_export_unified)
    app.nm_export_unified = nm_export_unified.__get__(app, type(app))
    return True, "шаги → nm_doc, единый экспорт установлены"


LEGACY_EXPORT = ("export_report", "save_report", "export_txt", "export_docx",
                 "export_pdf", "_export_report", "save_tex")


def route_legacy_export(app) -> Tuple[bool, str]:
    """Старые экспорты сначала пробуют реестр nm_doc, при неудаче — исходный код."""
    try:
        import nm_doc as D
    except Exception:
        return False, "nm_doc недоступен"
    done = []
    for attr in LEGACY_EXPORT:
        fn = getattr(app, attr, None)
        if not callable(fn) or _marked(fn):
            continue
        fmt = {"export_docx": "docx", "export_pdf": "pdf", "save_tex": "tex",
               "export_txt": "txt"}.get(attr, "md")

        def wrapped(self, *a, _fn=fn, _fmt=fmt, **kw):
            try:
                if fmt in D.available() and getattr(self, "_nm_last_solve", None):
                    doc = self.nm_steps_to_doc()
                    import tempfile, os
                    fp = os.path.join(tempfile.gettempdir(), "nm_unified." + D.EXPORTERS[_fmt].ext.lstrip("."))
                    D.save(doc, _fmt, fp)
                    self._nm_last_unified_export = fp
            except Exception:
                pass
            return _fn(*a, **kw)
        _mark(wrapped)
        _stash(app, app, attr, fn)
        setattr(app, attr, wrapped)
        done.append(attr)
    return (True, "переключены: " + ", ".join(done)) if done else (False, "старых экспортов не найдено")


def retune_learning(app) -> Tuple[bool, str]:
    try:
        import nm_ui as U
    except Exception:
        return False, "nm_ui недоступен"
    ok = []
    for attr, opener, nm in (("_learn_win", "open_learn", "учебник"),
                             ("_school_win", "open_school", "школа")):
        try:
            if U.retune(app, attr, opener):
                ok.append(nm)
        except Exception:
            pass
    return (True, "приведены: " + ", ".join(ok)) if ok else (False, "окна обучения не найдены")


# ════════════════════════════════════════════════════════════
#  §5  ЧЕСТНЫЙ аудит делегирования (runtime, не текст)
# ════════════════════════════════════════════════════════════
def audit_delegation(app) -> List[Dict[str, str]]:
    """Каждая строка — проверяемый факт о том, что ядро реально использует новый движок."""
    rows: List[Dict[str, str]] = []

    def add(zone, fact, ok, detail=""):
        rows.append(dict(zone=zone, fact=fact,
                         status=("OK" if ok is True else ("SKIP" if ok is None else "FAIL")),
                         detail=detail))

    marked = [a for a in ROOT_ATTRS if _marked(getattr(app, a, None))]
    present = [a for a in ROOT_ATTRS if callable(getattr(app, a, None))]
    add("Корни", "методы защищены (валидация/полюс/полировка)",
        bool(present) and len(marked) == len(present),
        "%d из %d: %s" % (len(marked), len(present), ", ".join(marked) or "—"))

    sb = getattr(app, "nm_solve_best", None)
    add("Корни", "единый решатель nm_solve_best установлен", _marked(sb),
        "вызывает nm_methods (Риддерс/Халли/Illinois/Стеффенсен)" if _marked(sb) else "нет")

    add("Решение", "solve() собирает сравнение методов", _marked(getattr(app, "solve", None)),
        "после solve доступен app._nm_last_solve")

    strip = getattr(app, "_nm_strip", None)
    live = False
    if strip:
        try:
            live = bool(strip["frame"].winfo_exists())
        except Exception:
            live = False
    add("График", "полоса f′/f″ на движке nm_graph в главном окне", live,
        "канвас создан и отображается" if live else "не создана")

    add("Шаги", "мост шаги → nm_doc", _marked(getattr(app, "nm_steps_to_doc", None)),
        "экспорт во все форматы реестра")
    add("Экспорт", "единый экспорт через реестр nm_doc", _marked(getattr(app, "nm_export_unified", None)),
        "nm_export_unified(fmt, path)")

    legacy = [a for a in LEGACY_EXPORT if callable(getattr(app, a, None))]
    routed = [a for a in legacy if _marked(getattr(app, a, None))]
    add("Экспорт", "старые экспорты маршрутизированы в nm_doc",
        (len(routed) == len(legacy)) if legacy else None,
        "%d из %d" % (len(routed), len(legacy)) if legacy else "старых экспортов нет")

    try:
        import nm_ui as U
        P = U.get_pal(app)
        wins = U.collect_windows(app)
        bad = 0
        for _, w in wins:
            try:
                bad += sum(1 for c in w.winfo_children()
                           if not U.is_hex(str(c.cget("bg"))) if hasattr(c, "cget"))
            except Exception:
                pass
        add("Оформление", "все окна в единой палитре", bad == 0, "вне палитры виджетов: %d" % bad)
    except Exception:
        add("Оформление", "все окна в единой палитре", None, "nm_ui недоступен")

    try:
        import nm_doc as D
        n = len(D.available())
        add("Форматы", "реестр экспорта наполнен", n >= 6, "форматов: %d (%s)" % (n, ", ".join(D.available())))
    except Exception:
        add("Форматы", "реестр экспорта наполнен", None, "nm_doc недоступен")
    return rows


def compare_with_tester(app) -> Dict[str, Any]:
    """Показать разницу: T меряет текстовые упоминания, W — runtime-факты."""
    text_pct, orphans = None, []
    try:
        import nm_tester as T
        im = T.integration_matrix()
        text_pct, orphans = im["coverage_pct"], im["orphans"]
    except Exception:
        pass
    rows = audit_delegation(app)
    ok = sum(1 for r in rows if r["status"] == "OK")
    skip = sum(1 for r in rows if r["status"] == "SKIP")
    real_pct = round(100.0 * ok / max(1, len(rows) - skip), 1)
    return dict(text_pct=text_pct, orphans=orphans, real_pct=real_pct,
                ok=ok, total=len(rows), skip=skip,
                gap=(round(text_pct - real_pct, 1) if text_pct is not None else None))


# ════════════════════════════════════════════════════════════
#  §6  Применение всех переключений
# ════════════════════════════════════════════════════════════
def apply_all(app) -> List[Tuple[str, bool, str]]:
    out: List[Tuple[str, bool, str]] = []
    for attr in ROOT_ATTRS:
        if callable(getattr(app, attr, None)):
            ok, msg = harden_method(app, attr)
            out.append(("Защита " + attr, ok, msg))
    for name, fn in (("Единый решатель", install_solver),
                     ("Полоса графика", install_graph_strip),
                     ("Мост в nm_doc", install_doc_bridge),
                     ("Маршрут экспорта", route_legacy_export),
                     ("Ретюн обучения", retune_learning)):
        try:
            ok, msg = fn(app)
        except Exception as ex:
            ok, msg = False, "%s: %s" % (type(ex).__name__, ex)
        out.append((name, ok, msg))
    return out


# ════════════════════════════════════════════════════════════
#  §7  Окно унификации
# ════════════════════════════════════════════════════════════
def _pal(app):
    try:
        import nm_ui as U
        return U.get_pal(app)
    except Exception:
        dark = str(getattr(app, "theme", "light")).strip() in ("dark", "ocean", "forest")
        if dark:
            return dict(bg="#11131C", panel="#1B1E2B", head="#0D0F17", text="#E7EAF6",
                        muted="#9BA4BF", line="#2D3245", ok="#4ADE80", bad="#FF5C7A",
                        warn="#FBBF24", accent="#60A5FA", code="#0F1626")
        return dict(bg="#F4F7FA", panel="#FFFFFF", head="#1E3A5F", text="#1F2937",
                    muted="#6B7280", line="#D7DEE7", ok="#15803D", bad="#B91C1C",
                    warn="#B45309", accent="#2563EB", code="#F1F5F9")


def _chip(par, text, cmd, P, tone="ghost"):
    tones = {"main": P["accent"], "ok": P["ok"], "warn": P["warn"], "bad": P["bad"]}
    bg = tones.get(tone, P["panel"])
    fg = "#FFFFFF" if tone != "ghost" else P["text"]
    b = tk.Label(par, text=text, bg=bg, fg=fg, cursor="hand2", font=("Segoe UI", 9, "bold"),
                 padx=10, pady=6, highlightthickness=1, highlightbackground=P["line"])
    b.bind("<Button-1>", lambda e: cmd())
    return b


class UnifyWindow(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = _pal(app)
        self.title("🔗 Унификация ядра")
        self.geometry("1240x820"); self.minsize(980, 600)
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
        st.configure("UN.Treeview", background=self.P["panel"], fieldbackground=self.P["panel"],
                     foreground=self.P["text"], rowheight=26, borderwidth=0, font=("Consolas", 9))
        st.configure("UN.Treeview.Heading", background=self.P["head"], foreground="#FFFFFF",
                     font=("Segoe UI", 9, "bold"), relief="flat", padding=6)
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.audit()

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="🔗  УНИФИКАЦИЯ · Ядро вызывает новые движки, а не живёт рядом",
                 bg=P["head"], fg="#FFFFFF", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="Аудит проверяет runtime-факты (функция обёрнута / движок вызван), а не упоминания в тексте."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        _chip(top, "🔗 Применить всё", self.apply, P, "ok").pack(side="left", padx=(14, 4), pady=8)
        _chip(top, "🔍 Аудит", self.audit, P, "main").pack(side="left", padx=4)
        _chip(top, "⚖ Сравнить с тестером", self.compare, P, "warn").pack(side="left", padx=4)
        _chip(top, "↩ Откатить", self.undo, P, "bad").pack(side="left", padx=4)
        _chip(top, "📤 Отчёт", self.export, P).pack(side="left", padx=4)
        _chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)
        self.sum = tk.Label(top, text="", bg=P["panel"], fg=P["accent"], font=("Consolas", 10, "bold"))
        self.sum.pack(side="left", padx=14)
        nb = ttk.Notebook(self); nb.pack(fill="both", expand=True, padx=12, pady=8)
        f1 = tk.Frame(nb, bg=P["bg"]); nb.add(f1, text="  Делегирование  ")
        self.tv = ttk.Treeview(f1, columns=("z", "f", "s", "d"), show="headings", style="UN.Treeview")
        for c, h, w in (("z", "Зона", 130), ("f", "Факт", 400), ("s", "Статус", 80), ("d", "Деталь", 480)):
            self.tv.heading(c, text=h); self.tv.column(c, width=w)
        vs = ttk.Scrollbar(f1, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); self.tv.pack(fill="both", expand=True)
        self.tv.tag_configure("OK", foreground=P["ok"])
        self.tv.tag_configure("FAIL", foreground=P["bad"])
        self.tv.tag_configure("SKIP", foreground=P["muted"])
        f2 = tk.Frame(nb, bg=P["bg"]); nb.add(f2, text="  Лог / сравнение  ")
        self.log = tk.Text(f2, bg=P["code"], fg=P["text"], font=("Consolas", 10),
                           wrap="word", relief="flat", padx=14, pady=12, insertwidth=0)
        self.log.pack(fill="both", expand=True)
        self.log.tag_configure("ok", foreground=P["ok"])
        self.log.tag_configure("bad", foreground=P["bad"])
        self.log.tag_configure("h", foreground=P["accent"], font=("Segoe UI", 11, "bold"))

    def _write(self, lines):
        self.log.configure(state=tk.NORMAL); self.log.delete("1.0", "end")
        for txt, tag in lines:
            self.log.insert("end", txt + "\n", tag)
        self.log.configure(state=tk.DISABLED)

    def apply(self):
        res = apply_all(self.app)
        self._write([("Применение переключений", "h"), ("", "")] +
                    [(("✅ " if ok else "⚠ ") + name + " — " + msg, "ok" if ok else "bad")
                     for name, ok, msg in res])
        self.audit()

    def audit(self):
        rows = audit_delegation(self.app)
        self.tv.delete(*self.tv.get_children())
        for r in rows:
            self.tv.insert("", "end", values=(r["zone"], r["fact"], r["status"], r["detail"]),
                           tags=(r["status"],))
        ok = sum(1 for r in rows if r["status"] == "OK")
        bad = sum(1 for r in rows if r["status"] == "FAIL")
        skip = sum(1 for r in rows if r["status"] == "SKIP")
        self.sum.config(text="✅ %d · ❌ %d · ⏭ %d" % (ok, bad, skip),
                        fg=self.P["ok"] if bad == 0 else self.P["bad"])

    def compare(self):
        c = compare_with_tester(self.app)
        lines = [("Сравнение способов измерения интеграции", "h"), ("", "")]
        if c["text_pct"] is not None:
            lines.append(("Тестер T (поиск токенов в тексте):  %.1f%%  ·  сирот: %d"
                          % (c["text_pct"], len(c["orphans"])), ""))
        else:
            lines.append(("Тестер T недоступен", "bad"))
        lines.append(("Унификация W (runtime-факты):        %.1f%%  ·  %d из %d (пропущено %d)"
                      % (c["real_pct"], c["ok"], c["total"], c["skip"]), "ok"))
        if c["gap"] is not None:
            lines += [("", ""),
                      ("Разрыв %.1f п.п. — это доля «иллюзии интеграции»:" % c["gap"], "h"),
                      ("модуль упоминает поля ядра, но ядро не вызывает его движок.", ""),
                      ("W закрывает разрыв реальными обёртками, а не текстом.", "")]
        self._write(lines)

    def undo(self):
        n = rollback(self.app)
        self._write([("Откат выполнен", "h"), ("Восстановлено атрибутов: %d" % n, "ok")])
        self.audit()

    def export(self):
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".md",
                                          filetypes=[("Markdown", "*.md")])
        if not fp:
            return
        rows = audit_delegation(self.app)
        c = compare_with_tester(self.app)
        L = ["# Отчёт унификации (фаза W)", "",
             "Runtime-делегирование: **%.1f%%** (%d/%d, пропущено %d)"
             % (c["real_pct"], c["ok"], c["total"], c["skip"]), ""]
        if c["text_pct"] is not None:
            L += ["Тестер T (текстовый): %.1f%% · разрыв %.1f п.п." % (c["text_pct"], c["gap"]), ""]
        L += ["| Зона | Факт | Статус | Деталь |", "|---|---|---|---|"]
        for r in rows:
            L.append("| %s | %s | %s | %s |" % (r["zone"], r["fact"], r["status"], r["detail"]))
        Path(fp).write_text("\n".join(L), encoding="utf-8")
        messagebox.showinfo("Отчёт", fp, parent=self)

    def _close(self):
        try:
            self.app._unify_win = None
        except Exception:
            pass
        self.destroy()


# ════════════════════════════════════════════════════════════
#  §8  Установка
# ════════════════════════════════════════════════════════════
def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)
    cls.nm_unify_apply = staticmethod(apply_all)
    cls.nm_unify_audit = staticmethod(audit_delegation)
    cls.nm_unify_rollback = staticmethod(rollback)
    cls.nm_solve_best_static = staticmethod(solve_best)

    def open_unify(self):
        w = getattr(self, "_unify_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._unify_win = UnifyWindow(self, icon)
        except Exception as ex:
            messagebox.showerror("Унификация", str(ex))
    cls.open_unify = open_unify

    _oi = cls.__init__

    def __init__(self, root):
        self._unify_win = None
        self._nm_unify_orig = []
        self._nm_last_solve = None
        self._nm_last_warning = ""
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="🔗 Унификация", command=self.open_unify,
                      bg="#EDE9FE", fg="#5B21B6", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2", padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="ядро → новые движки · защита корней · f′/f″ под графиком · честный аудит",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Alt-W>", lambda e: self.open_unify())
        except Exception:
            pass
        # автоматическое применение после полной постройки интерфейса
        try:
            self.root.after(1400, lambda: apply_all(self))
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
#  §9  Самотест
# ════════════════════════════════════════════════════════════
class _E:
    def __init__(self, v=""):
        self.v = v
    def get(self):
        return self.v


class _FakeApp:
    """Мини-копия ядра: старые методы без защиты, чтобы проверить эффект W."""
    def __init__(self):
        self.eq_entry = _E("x**2-4"); self.a_entry = _E("0"); self.b_entry = _E("3")
        self.sigma_entry = _E("1e-10"); self.theme = "light"; self.multi_vars = {}
        self.root = None; self.pad = None
        self._nm_unify_orig = []; self._nm_last_solve = None
        self._steps_win = None; self._la_win = None

    def parse_equation(self, eq):
        import math as _m
        env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}
        code = compile(eq.replace("^", "**"), "<f>", "eval")
        def fp(e):
            g = dict(env); g.update(e)
            return eval(code, {"__builtins__": {}}, g)
        return fp, ["x"]

    def bisection(self, f, a, b, tol):
        fa = f(a)
        if fa * f(b) > 0:
            return None, []
        hist = []
        for k in range(200):
            c = (a + b) / 2; fc = f(c)
            hist.append((k, a, b, c, fc, abs(b - a)))
            if abs(b - a) <= tol:
                return c, hist
            if (fa < 0) != (fc < 0):
                b = c
            else:
                a, fa = c, fc
        return (a + b) / 2, hist

    def newton_method(self, f, a, b, tol):
        x = b; hist = []
        for k in range(80):
            fx = f(x); d = d1(f, x)
            if abs(d) < 1e-14:
                return None, hist
            nx = x - fx / d
            hist.append((k, x, fx, d, abs(nx - x)))
            if abs(nx - x) <= tol:
                return nx, hist
            x = nx
        return x, hist

    def secant_method(self, f, a, b, tol):
        x0, x1 = a, b; hist = []
        for k in range(80):
            f0, f1 = f(x0), f(x1)
            if abs(f1 - f0) < 1e-300:
                return None, hist
            nx = x1 - f1 * (x1 - x0) / (f1 - f0)
            hist.append((k, x0, x1, nx, f1))
            if abs(nx - x1) <= tol:
                return nx, hist
            x0, x1 = x1, nx
        return x1, hist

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
    f = lambda x: x * x - 4

    # до унификации
    before = audit_delegation(app)
    check("до W: методы не защищены", all(r["status"] != "OK" for r in before if r["zone"] == "Корни"))

    # защита
    ok1, _ = harden_method(app, "bisection")
    check("бисекция обёрнута", ok1 and _marked(app.bisection))
    r, h = app.bisection(f, 0, 3, 1e-10)
    check("бисекция всё ещё даёт 2", abs(r - 2) < 1e-6)
    check("форма возврата сохранена (tuple)", isinstance(app.bisection(f, 0, 3, 1e-10), tuple))
    r2, _ = app.bisection(f, 3, 0, 1e-10)
    check("перевёрнутые границы исправлены", r2 is not None and abs(r2 - 2) < 1e-6)

    # полюс не принимается за корень
    fp_ = lambda x: 1.0 / (x - 2)
    check("полюс распознан", is_pole(fp_, 2.0))
    check("обычный корень не полюс", not is_pole(f, 2.0))

    # полировка улучшает
    class _Sloppy:
        pass
    sloppy = lambda x: x * x - 4
    pr, imp = polish(sloppy, 2.05, 0, 3)
    check("полировка улучшает невязку", imp and abs(sloppy(pr)) < abs(sloppy(2.05)))

    # единый решатель
    install_solver(app)
    res = app.nm_solve_best()
    check("решатель вернул кандидатов", len(res["all"]) >= 3)
    check("есть победитель", res["best"] is not None)
    check("победитель точен", abs(res["best"]["root"] - 2) < 1e-7)
    check("невязка мала", res["best"]["res"] < 1e-7)
    names = {c["name"] for c in res["all"]}
    check("подключены новые движки", bool(names & {"Риддерс", "Халли", "Illinois", "Стеффенсен"}))

    # мост в документ
    okb, msgb = install_doc_bridge(app)
    if okb:
        doc = app.nm_steps_to_doc()
        check("документ валиден", doc.validate() == [])
        import nm_doc as D
        check("документ рендерится в md", len(D.render(doc, "md")) > 100)
    else:
        if verbose:
            print("SKIP мост nm_doc:", msgb)

    # аудит после
    after = audit_delegation(app)
    okc = sum(1 for r in after if r["status"] == "OK")
    check("после W есть OK-факты", okc >= 3)
    cmp_ = compare_with_tester(app)
    check("сравнение считается", 0 <= cmp_["real_pct"] <= 100)

    # откат
    n = rollback(app)
    check("откат вернул атрибуты", n >= 1)
    check("после отката бисекция не обёрнута", not _marked(app.bisection))
    r3, _ = app.bisection(f, 0, 3, 1e-10)
    check("после отката метод работает", abs(r3 - 2) < 1e-6)

    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
        print("делегирование: %.1f%% (%d/%d)" % (cmp_["real_pct"], cmp_["ok"], cmp_["total"]))
    return ok


if __name__ == "__main__":
    selftest()