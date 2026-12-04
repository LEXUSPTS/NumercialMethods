# nm_extra.py — переменные y/z/alpha в доп.формулах + панель значений + достижения
import math
import tkinter as tk
from tkinter import ttk, messagebox

NEW_ACH = {
    "multi_var":     ("Многомерный", "Формула с 2+ переменными", "🔤", "Переменные"),
    "polyglot":      ("Полиглот", "5 разных имён переменных за сеанс", "🗣", "Переменные"),
    "long_names":    ("Длинные имена", "Переменная длиннее 1 символа (alpha, t1)", "📛", "Переменные"),
    "extra3":        ("Трио", "3 дополнительные формулы на графике", "🎨", "Графика"),
    "extra10":       ("Палитра", "10 дополнительных формул", "🌈", "Графика"),
    "lib10":         ("Собиратель", "10 формул в библиотеке", "📚", "Данные"),
    "lib25":         ("Библиотекарь", "25 формул в библиотеке", "🗃", "Данные"),
    "lib50":         ("Архив", "50 формул в библиотеке", "🏛", "Данные"),
    "all_converged": ("Полный парад", "Все 6 методов сошлись одновременно", "🎖", "Методы"),
    "pole_caught":   ("Ловец полюсов", "Обнаружен полюс вместо корня", "🕳", "Точность"),
    "residual12":    ("Ювелир", "Невязка |f(root)| < 1e-12", "💎", "Точность"),
    "sigma9":        ("Девять знаков", "σ ≤ 1e-9", "🔬", "Точность"),
    "sigma12":       ("Двенадцать знаков", "σ ≤ 1e-12", "🔭", "Точность"),
    "instant":       ("Мгновение", "Расчёт быстрее 20 мс", "⚡", "Скорость"),
    "patient":       ("Терпеливый", "Расчёт дольше 1 секунды", "🐢", "Скорость"),
    "solves100":     ("Сотник", "100 расчётов за всё время", "💯", "Прогресс"),
    "solves500":     ("Ветеран", "500 расчётов за всё время", "🎗", "Прогресс"),
    "export8":       ("Все форматы", "Экспорт во все 8 форматов", "🗄", "Экспорт"),
    "night_owl":     ("Сова", "Расчёт между 00:00 и 05:00", "🦉", "Время"),
    "early_bird":    ("Ранняя пташка", "Расчёт между 05:00 и 08:00", "🐦", "Время"),
}


def _wrap(raw, variables, app=None, defaults=None):
    """Функция терпит недостающие переменные: берёт из multi_vars / param_values / 1.0."""
    def f(env):
        e = dict(env)
        for v in variables:
            if v in e or v == "x":
                continue
            val = None
            if app is not None:
                val = getattr(app, "multi_vars", {}).get(v)
                if val is None:
                    val = getattr(app, "param_values", {}).get(v)
            if val is None and defaults:
                val = defaults.get(v)
            e[v] = 1.0 if val is None else float(val)
        return raw(e)
    return f


def install(cls, achievements_dict=None):
    from datetime import datetime

    if achievements_dict is not None:
        for k, (nm, ds, ic, cat) in NEW_ACH.items():
            if k not in achievements_dict:
                achievements_dict[k] = {"name": nm, "desc": ds, "icon": ic, "category": cat}

    # ---------- базовая защита: parse_equation терпит не-x переменные ----------
    _prev_parse = cls.parse_equation

    def parse_equation(self, eq_str, variables=None):
        raw, vs = _prev_parse(eq_str, variables)
        return _wrap(raw, vs, self), vs
    cls.parse_equation = parse_equation

    def _flag(app, name):
        try:
            d = app.stats.data
            fl = d.setdefault("flags", {})
            if not fl.get(name):
                fl[name] = True
                app.stats.save()
        except Exception:
            pass

    def _remember_vars(app, vs):
        seen = set(getattr(app, "_nm_seen_vars", set()))
        seen.update(v for v in vs if v != "x")
        app._nm_seen_vars = seen
        if len(vs) >= 2:
            _flag(app, "multi_var")
        if len(seen) >= 5:
            _flag(app, "polyglot")
        if any(len(v) > 1 for v in vs):
            _flag(app, "long_names")

    # ---------- добавление дополнительной формулы ----------
    def add_extra_equation(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Добавить формулу")
        dlg.geometry("470x330")
        dlg.transient(self.root)
        dlg.grab_set()
        tk.Label(dlg, text="Формула (любые переменные: x, y, z, alpha…)",
                 font=("Segoe UI", 10, "bold")).pack(pady=(14, 6))
        entry = tk.Entry(dlg, width=44, font=("Consolas", 12))
        entry.pack(ipady=5)
        entry.focus_set()
        info = tk.Label(dlg, text="", font=("Segoe UI", 9), fg="#6b7280",
                        wraplength=430, justify="left")
        info.pack(pady=8)
        vals_frame = tk.Frame(dlg)
        vals_frame.pack(fill="x", padx=16)
        state = {"raw": None, "vs": [], "entries": {}}
        color = self.extra_colors[len(self.extra_equations) % len(self.extra_colors)]

        def analyze(_=None):
            for w in vals_frame.winfo_children():
                w.destroy()
            state["entries"].clear()
            txt = entry.get().strip()
            if not txt:
                info.config(text="", fg="#6b7280")
                return
            try:
                raw, vs = _prev_parse(txt)
                state["raw"], state["vs"] = raw, vs
            except Exception as ex:
                state["raw"] = None
                info.config(text="✕ " + str(ex), fg="#dc2626")
                return
            extra = [v for v in vs if v != "x"]
            info.config(text="✓ переменные: " + ", ".join(vs) +
                             ("   ·   цвет " + color if not extra else
                              "   ·   задайте значения:"), fg="#059669")
            for v in extra:
                row = tk.Frame(vals_frame); row.pack(fill="x", pady=2)
                tk.Label(row, text=v + " =", font=("Consolas", 11, "bold"),
                         width=8, anchor="w").pack(side="left")
                e = tk.Entry(row, width=10, font=("Consolas", 11))
                e.pack(side="left")
                e.insert(0, str(getattr(self, "multi_vars", {}).get(v, 1.0)))
                state["entries"][v] = e

        entry.bind("<KeyRelease>", analyze)

        def add():
            if state["raw"] is None:
                analyze()
            if state["raw"] is None:
                messagebox.showwarning("Ошибка", "Формула не разобрана", parent=dlg)
                return
            defaults = {}
            for v, e in state["entries"].items():
                try:
                    defaults[v] = float(e.get().replace(",", "."))
                except ValueError:
                    messagebox.showerror("Ошибка", "Неверное значение " + v, parent=dlg)
                    return
            fn = _wrap(state["raw"], state["vs"], self, defaults)
            try:
                fn({"x": 0.0})
            except Exception as ex:
                messagebox.showerror("Ошибка", str(ex), parent=dlg)
                return
            self.multi_vars.update(defaults)
            self.extra_equations.append({"eq": entry.get().strip(), "color": color,
                                         "visible": True, "func": fn,
                                         "vars": list(state["vs"]), "defaults": defaults})
            _remember_vars(self, state["vs"])
            try:
                self.stats.record_extra_formula()
            except Exception:
                pass
            _flag(self, "extra_used")
            if len(self.extra_equations) >= 3:
                _flag(self, "extra3")
            if len(self.extra_equations) >= 10:
                _flag(self, "extra10")
            if hasattr(self, "record_change"):
                self.record_change("Добавлена формула")
            self.draw_graph()
            dlg.destroy()

        bf = tk.Frame(dlg); bf.pack(pady=14)
        tk.Button(bf, text="➕ Добавить", command=add, bg="#059669", fg="white",
                  font=("Segoe UI", 10, "bold"), padx=18, pady=6).pack(side="left", padx=4)
        tk.Button(bf, text="Отмена", command=dlg.destroy, bg="#e5e7eb",
                  font=("Segoe UI", 10), padx=14, pady=6).pack(side="left", padx=4)
        dlg.bind("<Return>", lambda e: add())
    cls.add_extra_equation = add_extra_equation

    # ---------- панель значений переменных ----------
    def variables_panel(self):
        vs = set()
        try:
            _, v0 = _prev_parse(self.eq_entry.get())
            vs.update(v0)
        except Exception:
            pass
        for eq in self.extra_equations:
            vs.update(eq.get("vars") or [])
        vs.discard("x")
        if not vs:
            messagebox.showinfo("Переменные",
                "В формулах нет переменных кроме x.\n\n"
                "Примеры:\n  x**2 + y**2 - 4\n  a*sin(b*x)\n  alpha*x + beta")
            return
        win = tk.Toplevel(self.root)
        win.title("🔤 Значения переменных")
        win.geometry("520x%d" % min(620, 150 + 62 * len(vs)))
        win.transient(self.root)
        tk.Label(win, text="Меняйте значения — график и доп. формулы обновляются",
                 font=("Segoe UI", 9), fg="#6b7280").pack(pady=8)
        host = tk.Frame(win); host.pack(fill="both", expand=True, padx=14)
        self._nm_var_vars = {}
        for v in sorted(vs):
            cur = float(getattr(self, "multi_vars", {}).get(v, 1.0))
            var = tk.DoubleVar(value=cur)
            self._nm_var_vars[v] = var
            row = tk.Frame(host); row.pack(fill="x", pady=4)
            tk.Label(row, text=v, font=("Consolas", 12, "bold"),
                     width=8, anchor="w").pack(side="left")
            ent = tk.Entry(row, textvariable=var, width=9, font=("Consolas", 11))
            ent.pack(side="right")
            sc = tk.Scale(row, from_=-10, to=10, resolution=0.05, orient="horizontal",
                          variable=var, length=280,
                          command=lambda e, name=v: self._nm_apply_var(name))
            sc.pack(side="left", fill="x", expand=True, padx=6)
            ent.bind("<Return>", lambda e, name=v: self._nm_apply_var(name))
            ent.bind("<FocusOut>", lambda e, name=v: self._nm_apply_var(name))
        bf = tk.Frame(win); bf.pack(pady=10)
        tk.Button(bf, text="⟲ Все = 1", command=lambda: [
            (v.set(1.0), self._nm_apply_var(k)) for k, v in self._nm_var_vars.items()],
            bg="#e5e7eb", font=("Segoe UI", 9), padx=12, pady=5).pack(side="left", padx=4)
        tk.Button(bf, text="Закрыть", command=win.destroy, bg="#2563eb", fg="white",
                  font=("Segoe UI", 9, "bold"), padx=14, pady=5).pack(side="left", padx=4)
        _remember_vars(self, ["x"] + sorted(vs))
    cls.variables_panel = variables_panel

    def _nm_apply_var(self, name):
        try:
            val = float(self._nm_var_vars[name].get())
        except Exception:
            return
        self.multi_vars[name] = val
        for eq in self.extra_equations:
            if name in (eq.get("vars") or []):
                eq.setdefault("defaults", {})[name] = val
        if hasattr(self, "mark_dirty"):
            self.mark_dirty()
        self.draw_graph()
    cls._nm_apply_var = _nm_apply_var

    # ---------- достижения ----------
    _prev_check = cls.__dict__.get("check_achievements")

    def _nm_check(self):
        new = []
        try:
            st = self.stats
            d = st.data
            un = set(d.get("unlocked", []))
            fl = d.get("flags", {})
            info = getattr(self, "nm_info", {}) or {}
            oks = [v.get("ok") for v in info.values()]
            res = [v.get("residual", math.inf) for v in info.values()]
            hour = datetime.now().hour
            try:
                sigma = float(self.sigma_entry.get().replace(",", "."))
            except Exception:
                sigma = 1.0
            cond = {
                "multi_var": fl.get("multi_var"),
                "polyglot": fl.get("polyglot"),
                "long_names": fl.get("long_names"),
                "extra3": len(self.extra_equations) >= 3,
                "extra10": len(self.extra_equations) >= 10,
                "lib10": len(self.library) >= 10,
                "lib25": len(self.library) >= 25,
                "lib50": len(self.library) >= 50,
                "all_converged": len(oks) >= 6 and all(oks),
                "pole_caught": any("полюс" in str(v.get("why", "")) for v in info.values()),
                "residual12": any(r < 1e-12 for r in res),
                "sigma9": sigma <= 1e-9,
                "sigma12": sigma <= 1e-12,
                "instant": fl.get("instant"),
                "patient": fl.get("patient"),
                "solves100": d.get("total_solves", 0) >= 100,
                "solves500": d.get("total_solves", 0) >= 500,
                "export8": len(d.get("exports", [])) >= 8,
                "night_owl": 0 <= hour < 5,
                "early_bird": 5 <= hour < 8,
            }
            for k, ok in cond.items():
                if ok and k not in un and achievements_dict and k in achievements_dict:
                    un.add(k)
                    new.append(achievements_dict[k])
            if new:
                d["unlocked"] = sorted(un)
                st.save()
        except Exception:
            pass
        old = []
        try:
            old = self.stats.check_achievements() or []
        except Exception:
            pass
        return old + new
    cls.check_achievements = _nm_check

    # ---------- флаги скорости/времени вокруг finish_solve ----------
    _prev_finish = cls.finish_solve

    def finish_solve(self, *a, **kw):
        ms = a[-1] if a else kw.get("elapsed_ms", 0)
        try:
            if isinstance(ms, (int, float)):
                if ms < 20:
                    _flag(self, "instant")
                if ms > 1000:
                    _flag(self, "patient")
        except Exception:
            pass
        return _prev_finish(self, *a, **kw)
    cls.finish_solve = finish_solve

    # ---------- обёртки 3D/контур/вектор для флагов ----------
    for meth, flag in (("show_3d_graph", "d3"), ("show_contour_plot", "contour"),
                       ("show_vector_field", "vector")):
        prev = getattr(cls, meth, None)
        if prev is None:
            continue
        def make(prev=prev, flag=flag):
            def wrapper(self, *a, **kw):
                _flag(self, flag)
                return prev(self, *a, **kw)
            return wrapper
        setattr(cls, meth, make())

    # ---------- кнопки ----------
    _orig_init = cls.__init__

    def __init__(self, root):
        _orig_init(self, root)
        self._nm_seen_vars = set()
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            for txt, cmd, bg, fg in (
                    ("🔤 Переменные", self.variables_panel, "#fef3c7", "#92400e"),
                    ("🏆 Достижения", self.show_achievements, "#dcfce7", "#166534")):
                tk.Button(inner, text=txt, command=cmd, bg=bg, fg=fg,
                          font=("Segoe UI", 9, "bold"), relief=tk.RAISED, bd=1,
                          cursor="hand2", padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="y, z, a, b, alpha… · +20 достижений",
                     fg="#6b7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
    cls.__init__ = __init__
    return cls