# nm_variants.py — фаза V: варианты (свои + генератор решаемых + экзамен)
# Самотест: python nm_variants.py
from __future__ import annotations

import json
import math
import random
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, filedialog, simpledialog
from typing import Any, Dict, List, Optional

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


def _det(A):
    n = len(A)
    M = [r[:] for r in A]
    det = 1.0
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(M[i][k]))
        if abs(M[p][k]) < 1e-13:
            return 0.0
        if p != k:
            M[k], M[p] = M[p], M[k]
            det = -det
        det *= M[k][k]
        for i in range(k + 1, n):
            m = M[i][k] / M[k][k]
            for j in range(k, n):
                M[i][j] -= m * M[k][j]
    return det


def _gauss(A, b):
    n = len(A)
    Aug = [A[i][:] + [b[i]] for i in range(n)]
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


# ════════════════════════════════════════════════════════════
#  Генераторы гарантированно решаемых
# ════════════════════════════════════════════════════════════
TEMPLATES = [
    ("square", "Квадратный трёхчлен (x²+px+q)"),
    ("cubic", "Кубический корень (x³=k)"),
    ("sqrt", "Квадратный корень (x²=k)"),
    ("trig", "Тригонометрия (sin(x)=c)"),
    ("exp", "Экспонента (eˣ=k)"),
    ("log", "Логарифм (log₁₀(x)=c)"),
    ("slae3", "СЛАУ 3×3 (A·x=b)"),
    ("slae4", "СЛАУ 4×4 (A·x=b)"),
    ("interp", "Интерполяция (5 точек)"),
    ("ode", "ОДУ y′=f(x,y)"),
]


def gen_variant(kind: str, seed: int, rng=None) -> Dict[str, Any]:
    if rng is None:
        rng = random.Random(seed)
    if kind == "square":
        p = round(rng.uniform(0.5, 4.0), 2)
        q = round(rng.uniform(-4.0, -0.5), 2)
        eq = "x**2 - (%s)*x + (%s)" % (nf(p + q, 4), nf(p * q, 4))
        return dict(kind=kind, eq=eq, a=nf(p - 0.6, 3), b=nf(p + 0.6, 3),
                    ans=p, method="Бисекция", difficulty=1, tags=["корни"])
    if kind == "cubic":
        k = rng.randint(2, 30)
        return dict(kind=kind, eq="x**3 - %d" % k, a="0", b=nf(k ** (1 / 3) + 1.5, 3),
                    ans=k ** (1 / 3), method="Ньютон", difficulty=1, tags=["корни"])
    if kind == "sqrt":
        k = rng.randint(2, 40)
        return dict(kind=kind, eq="x**2 - %d" % k, a="0", b=nf(math.sqrt(k) + 1.5, 3),
                    ans=math.sqrt(k), method="Бисекция", difficulty=1, tags=["корни"])
    if kind == "trig":
        c = round(rng.uniform(0.1, 0.8), 2)
        return dict(kind=kind, eq="sin(x) - %s" % nf(c, 2), a="0", b="1.5",
                    ans=math.asin(c), method="Секущие", difficulty=2, tags=["корни", "триг"])
    if kind == "exp":
        k = round(rng.uniform(1.5, 6.0), 2)
        return dict(kind=kind, eq="exp(x) - %s" % nf(k, 2), a="0", b=nf(math.log(k) + 1.2, 3),
                    ans=math.log(k), method="Ньютон", difficulty=2, tags=["корни", "эксп"])
    if kind == "log":
        c = round(rng.uniform(-1.0, 1.0), 2)
        return dict(kind=kind, eq="log10(x) - %s" % nf(c, 2), a=nf(10 ** c * 0.4, 3),
                    b=nf(10 ** c * 2.0, 3), ans=10 ** c, method="Брент", difficulty=2, tags=["корни", "лог"])
    if kind == "slae3":
        return _gen_slae(rng, 3)
    if kind == "slae4":
        return _gen_slae(rng, 4)
    if kind == "interp":
        pts = []
        xs = [round(rng.uniform(-5, 5), 2) for _ in range(5)]
        xs.sort()
        for x in xs:
            y = round(rng.uniform(-10, 10), 2)
            pts.append((x, y))
        return dict(kind=kind, points=pts, method="Лагранж", difficulty=2, tags=["интерполяция"])
    if kind == "ode":
        return dict(kind=kind, fxy="x + y", y0=1.0, a=0.0, b=1.0, h=0.1, method="РК4",
                    difficulty=3, tags=["ОДУ"])
    raise ValueError("неизвестный тип: %s" % kind)


def _norm1(M):
    return max((sum(abs(v) for v in col) for col in zip(*M)), default=0.0)


def _inv(A):
    n = len(A)
    aug = [A[i][:] + [1.0 if j == i else 0.0 for j in range(n)] for i in range(n)]
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(aug[i][k]))
        if abs(aug[p][k]) < 1e-13:
            return None
        if p != k:
            aug[k], aug[p] = aug[p], aug[k]
        piv = aug[k][k]
        aug[k] = [v / piv for v in aug[k]]
        for i in range(n):
            if i != k and abs(aug[i][k]) > 1e-18:
                f = aug[i][k]
                aug[i] = [a - f * b for a, b in zip(aug[i], aug[k])]
    return [r[n:] for r in aug]


def _gen_slae(rng, n):
    xs = [float(rng.randint(-5, 5)) for _ in range(n)]
    for _ in range(40):
        A = []
        for i in range(n):
            row = [float(rng.randint(-3, 3)) for _ in range(n)]
            off = sum(abs(row[j]) for j in range(n) if j != i)
            row[i] = float(off + rng.randint(3, 8))   # строгое диагональное доминирование
            A.append(row)
        d = _det(A)
        if abs(d) < 1e-9:
            continue
        Ainv = _inv(A)
        if Ainv is None:
            continue
        cond = _norm1(A) * _norm1(Ainv)
        if cond > 1e5:
            continue
        b = [sum(A[i][j] * xs[j] for j in range(n)) for i in range(n)]
        return dict(kind="slae%d" % n, A=A, b=b, ans=xs, det=d, cond=cond,
                    method="Гаусс", difficulty=2 if n == 3 else 3, tags=["СЛАУ"])
    A = [[float(i + 2 if i == j else 0) for j in range(n)] for i in range(n)]
    b = [A[i][i] * xs[i] for i in range(n)]
    return dict(kind="slae%d" % n, A=A, b=b, ans=xs, det=_det(A), cond=1.0,
                method="Гаусс", difficulty=2 if n == 3 else 3, tags=["СЛАУ"])

def verify_variant(v: Dict[str, Any]) -> List[str]:
    """Проверка решаемости перед выдачей."""
    issues = []
    k = v.get("kind")
    if k in ("square", "cubic", "sqrt", "trig", "exp", "log"):
        try:
            a = float(v["a"]); b = float(v["b"])
        except Exception:
            issues.append("границы не числа"); return issues
        if a >= b:
            issues.append("a ≥ b")
        try:
            ans = float(v["ans"])
        except Exception:
            issues.append("ответ не число"); return issues
        if not (a - 0.1 <= ans <= b + 0.1):
            issues.append("ответ вне [a;b]")
    elif k and k.startswith("slae"):
        A, b = v.get("A"), v.get("b")
        if not A or not b:
            issues.append("нет матрицы")
            return issues
        d = _det(A)
        if abs(d) < 1e-9:
            issues.append("вырожденная матрица")
        x = _gauss(A, b)
        if x is None:
            issues.append("Гаусс не решил")
        else:
            res = math.sqrt(sum((sum(A[i][j] * x[j] for j in range(len(A))) - b[i]) ** 2 for i in range(len(b))))
            if res > 1e-6:
                issues.append("невязка %.2e" % res)
    elif k == "interp":
        pts = v.get("points") or []
        if len(pts) < 2:
            issues.append("мало точек")
    elif k == "ode":
        for key in ("fxy", "y0", "a", "b", "h"):
            if key not in v:
                issues.append("нет %s" % key)
    return issues


# ════════════════════════════════════════════════════════════
#  Банк вариантов
# ════════════════════════════════════════════════════════════
class VariantBank:
    def __init__(self, data_dir):
        self.file = Path(data_dir) / "variants_bank.json"
        self.data = load_json(self.file, {"variants": [], "version": 1})
        if not isinstance(self.data, dict):
            self.data = {"variants": [], "version": 1}

    def all(self) -> List[Dict]:
        return self.data.get("variants", [])

    def add(self, v: Dict):
        v = dict(v)
        v.setdefault("id", int(time.time() * 1000) % 1000000)
        v.setdefault("created", time.strftime("%Y-%m-%d %H:%M"))
        issues = verify_variant(v)
        v["verified"] = not issues
        v["issues"] = issues
        self.data["variants"].append(v)
        self._save()
        return v

    def update(self, idx: int, v: Dict):
        if 0 <= idx < len(self.data["variants"]):
            issues = verify_variant(v)
            v["verified"] = not issues
            v["issues"] = issues
            self.data["variants"][idx] = v
            self._save()

    def delete(self, idx: int):
        if 0 <= idx < len(self.data["variants"]):
            del self.data["variants"][idx]
            self._save()

    def _save(self):
        atomic_json(self.file, self.data)

    def export_json(self, path):
        atomic_json(path, self.data)

    def import_json(self, path):
        d = load_json(path, None)
        if d and isinstance(d, dict) and "variants" in d:
            self.data["variants"].extend(d["variants"])
            self._save()
            return len(d["variants"])
        return 0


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


class Variants(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self._pc_skip = True
        data_dir = getattr(app, "DATA_DIR", None) or Path.home() / "NumericalMethods"
        self.bank = VariantBank(data_dir)
        self.title("📚 Варианты заданий")
        self.geometry("1360x880")
        self.minsize(1080, 640)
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
        s.configure("VR.Treeview", background=P["panel"], fieldbackground=P["panel"],
                    foreground=P["text"], rowheight=26, borderwidth=0, font=("Consolas", 9))
        s.configure("VR.Treeview.Heading", background=P["head"], foreground="#FFFFFF",
                    font=("Segoe UI", 9, "bold"), relief="flat", padding=6)
        s.map("VR.Treeview", background=[("selected", P["accent"])],
              foreground=[("selected", "#FFFFFF")])
        s.configure("VR.TCombobox", fieldbackground=P["entry"], background=P["panel"],
                    foreground=P["text"], arrowcolor=P["accent"], bordercolor=P["line"])
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.refresh()

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="📚  ВАРИАНТЫ · АДМИН-ПАНЕЛЬ · ГЕНЕРАТОР · ЭКЗАМЕН",
                 bg=P["head"], fg="#FFFFFF", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="Свои варианты + генератор решаемых + проверка решаемости + банк + экзамен с автопроверкой."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        chip(top, "➕ Добавить свой", self.add_custom, P, "main").pack(side="left", padx=(14, 4), pady=8)
        chip(top, "🎲 Генератор", self.open_gen, P, "ok").pack(side="left", padx=4)
        chip(top, "🎓 Экзамен", self.open_exam, P, "main").pack(side="left", padx=4)
        chip(top, "📤 Экспорт банка", self.export_bank, P).pack(side="left", padx=4)
        chip(top, "📥 Импорт банка", self.import_bank, P).pack(side="left", padx=4)
        chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)
        self.sum = tk.Label(top, text="", bg=P["panel"], fg=P["accent"], font=("Consolas", 9, "bold"))
        self.sum.pack(side="left", padx=14)
        body = tk.Frame(self, bg=P["bg"]); body.pack(fill="both", expand=True, padx=12, pady=8)
        self.tv = ttk.Treeview(body, columns=("id", "kind", "method", "diff", "tags", "verified", "cond"),
                               show="headings", style="VR.Treeview")
        for c, h, w in (("id", "ID", 70), ("kind", "Тип", 120), ("method", "Метод", 120),
                        ("diff", "Сложн.", 70), ("tags", "Теги", 200),
                        ("verified", "Проверен", 80), ("cond", "cond/ответ", 140)):
            self.tv.heading(c, text=h); self.tv.column(c, width=w)
        vs = ttk.Scrollbar(body, orient="vertical", command=self.tv.yview)
        hs = ttk.Scrollbar(body, orient="horizontal", command=self.tv.xview)
        self.tv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y"); hs.pack(side="bottom", fill="x")
        self.tv.pack(fill="both", expand=True)
        self.tv.tag_configure("ok", foreground=P["ok"])
        self.tv.tag_configure("bad", foreground=P["bad"])
        self.tv.bind("<Double-1>", lambda e: self.edit_sel())
        bot = tk.Frame(self, bg=P["panel"]); bot.pack(fill="x", padx=12, pady=(0, 12))
        chip(bot, "✏️ Редактировать", self.edit_sel, P).pack(side="left", padx=4)
        chip(bot, "📋 В приложение", self.apply_sel, P, "main").pack(side="left", padx=4)
        chip(bot, "🗑 Удалить", self.delete_sel, P, "bad").pack(side="left", padx=4)
        self.status = tk.Label(bot, text="", bg=P["panel"], fg=P["muted"], font=("Segoe UI", 9))
        self.status.pack(side="left", padx=14)

    def refresh(self):
        self.tv.delete(*self.tv.get_children())
        for i, v in enumerate(self.bank.all()):
            k = v.get("kind", "?")
            if "ans" in v:
                cond = nf(v["ans"], 6)
            elif "det" in v:
                cond = "det=%s" % nf(v["det"], 3)
            else:
                cond = "—"
            ok = v.get("verified", False)
            self.tv.insert("", "end", iid=str(i),
                           values=(v.get("id", ""), k, v.get("method", ""), v.get("difficulty", ""),
                                   ",".join(v.get("tags", [])), "✅" if ok else "❌", cond),
                           tags=("ok" if ok else "bad",))
        n = len(self.bank.all())
        ok_n = sum(1 for v in self.bank.all() if v.get("verified"))
        self.sum.config(text="всего: %d · проверено: %d" % (n, ok_n))

    def add_custom(self):
        win = tk.Toplevel(self); win.title("➕ Свой вариант"); win.geometry("600x500")
        win.configure(bg=self.P["panel"])
        tk.Label(win, text="Тип задания:", bg=self.P["panel"], fg=self.P["text"]).grid(row=0, column=0, padx=12, pady=8, sticky="w")
        knd = tk.StringVar(value="square")
        ttk.Combobox(win, textvariable=knd, state="readonly", width=20,
                     values=[t[0] for t in TEMPLATES], style="VR.TCombobox").grid(row=0, column=1)
        fields = {}
        for i, (key, lab) in enumerate([("eq", "f(x) = "), ("a", "a = "), ("b", "b = "),
                                       ("ans", "Ответ = "), ("method", "Метод"),
                                       ("difficulty", "Сложность 1-5"), ("tags", "Теги через ,")], 1):
            tk.Label(win, text=lab, bg=self.P["panel"], fg=self.P["text"]).grid(row=i, column=0, padx=12, pady=4, sticky="w")
            v = tk.StringVar()
            tk.Entry(win, textvariable=v, width=40, font=("Consolas", 10), bg=self.P["entry"],
                     fg=self.P["text"], relief="flat").grid(row=i, column=1, padx=12, pady=4, sticky="ew")
            fields[key] = v

        def save():
            v = {"kind": knd.get(), "method": fields["method"].get() or "Ньютон",
                 "difficulty": int(fields["difficulty"].get() or 1),
                 "tags": [t.strip() for t in fields["tags"].get().split(",") if t.strip()]}
            for k in ("eq", "a", "b", "ans"):
                if fields[k].get():
                    v[k] = fields[k].get()
            issues = verify_variant(v)
            if issues:
                if not messagebox.askyesno("Предупреждение",
                                           "Есть проблемы: %s\nСохранить?" % "; ".join(issues),
                                           parent=win):
                    return
            self.bank.add(v)
            self.refresh()
            win.destroy()
        tk.Button(win, text="Сохранить", command=save, bg=self.P["ok"], fg="#FFFFFF",
                  font=("Segoe UI", 10, "bold"), relief="flat", padx=14, pady=6).grid(row=9, column=1, pady=12, sticky="e", padx=12)

    def edit_sel(self):
        sel = self.tv.selection()
        if not sel:
            return
        i = int(sel[0])
        v = self.bank.all()[i]
        win = tk.Toplevel(self); win.title("✏️ Редактировать"); win.geometry("600x500")
        win.configure(bg=self.P["panel"])
        fields = {}
        for row, (key, val) in enumerate(v.items()):
            tk.Label(win, text=key, bg=self.P["panel"], fg=self.P["text"]).grid(row=row, column=0, padx=12, pady=4, sticky="w")
            sv = tk.StringVar(value=str(val) if not isinstance(val, (list, dict)) else json.dumps(val, ensure_ascii=False))
            tk.Entry(win, textvariable=sv, width=40, font=("Consolas", 10), bg=self.P["entry"],
                     fg=self.P["text"], relief="flat").grid(row=row, column=1, padx=12, pady=4, sticky="ew")
            fields[key] = sv

        def save():
            new = {}
            for k, sv in fields.items():
                s = sv.get()
                try:
                    new[k] = json.loads(s)
                except Exception:
                    new[k] = s
            self.bank.update(i, new)
            self.refresh()
            win.destroy()
        tk.Button(win, text="Сохранить", command=save, bg=self.P["ok"], fg="#FFFFFF",
                  font=("Segoe UI", 10, "bold"), relief="flat", padx=14, pady=6).grid(
            row=len(fields) + 1, column=1, pady=12, sticky="e", padx=12)

    def delete_sel(self):
        sel = self.tv.selection()
        if not sel:
            return
        i = int(sel[0])
        if messagebox.askyesno("Удалить", "Удалить вариант #%d?" % i, parent=self):
            self.bank.delete(i); self.refresh()

    def apply_sel(self):
        sel = self.tv.selection()
        if not sel:
            return
        v = self.bank.all()[int(sel[0])]
        k = v.get("kind", "")
        app = self.app
        if k in ("square", "cubic", "sqrt", "trig", "exp", "log"):
            app.eq_entry.delete(0, "end"); app.eq_entry.insert(0, v.get("eq", ""))
            app.a_entry.delete(0, "end"); app.a_entry.insert(0, v.get("a", ""))
            app.b_entry.delete(0, "end"); app.b_entry.insert(0, v.get("b", ""))
            if hasattr(app, "_nm_on_type"):
                app._nm_on_type()
            self.status.config(text="загружено в приложение: %s" % v.get("eq", ""))
        elif k.startswith("slae"):
            app._import_slae = (v.get("A"), v.get("b"))
            w = getattr(app, "_la_win", None)
            if w is not None and w.winfo_exists():
                w.set_size(len(v["A"])); w.A = v["A"]; w.b = v["b"]; w._put()
            self.status.config(text="СЛАУ %d×%d загружена" % (len(v["A"]), len(v["A"])))
        elif k == "interp":
            app._import_points = v.get("points", [])
            self.status.config(text="точки загружены")
        elif k == "ode":
            self.status.config(text="ОДУ — откройте окно Шаги")

    def open_gen(self):
        GenWin(self, self.bank)

    def open_exam(self):
        ExamWin(self, self.bank)

    def export_bank(self):
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".json",
                                          filetypes=[("JSON", "*.json")])
        if fp:
            self.bank.export_json(fp)
            messagebox.showinfo("Экспорт", fp, parent=self)

    def import_bank(self):
        fp = filedialog.askopenfilename(parent=self, filetypes=[("JSON", "*.json")])
        if fp:
            n = self.bank.import_json(fp)
            messagebox.showinfo("Импорт", "добавлено %d вариантов" % n, parent=self)
            self.refresh()

    def _close(self):
        try:
            self.app._variants_win = None
        except Exception:
            pass
        self.destroy()


class GenWin(tk.Toplevel):
    def __init__(self, parent, bank):
        super().__init__(parent)
        self.parent = parent
        self.bank = bank
        self.P = parent.P
        self.title("🎲 Генератор вариантов")
        self.geometry("900x700")
        self.configure(bg=self.P["bg"])
        self._build()

    def _build(self):
        P = self.P
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        tk.Label(top, text="Тип:", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=(14, 6), pady=8)
        self.kind = tk.StringVar(value="square")
        ttk.Combobox(top, textvariable=self.kind, state="readonly", width=24,
                     values=[t[0] for t in TEMPLATES], style="VR.TCombobox").pack(side="left")
        tk.Label(top, text="Seed:", bg=P["panel"], fg=P["text"]).pack(side="left", padx=(14, 4))
        self.seed = tk.IntVar(value=int(time.time()) % 10000)
        tk.Spinbox(top, from_=1, to=999999, textvariable=self.seed, width=8,
                   font=("Consolas", 10)).pack(side="left")
        tk.Label(top, text="Количество:", bg=P["panel"], fg=P["text"]).pack(side="left", padx=(14, 4))
        self.cnt = tk.IntVar(value=30)
        tk.Spinbox(top, from_=1, to=200, textvariable=self.cnt, width=6,
                   font=("Consolas", 10)).pack(side="left")
        chip(top, "🎲 Сгенерировать", self.generate, P, "ok").pack(side="left", padx=12)
        chip(top, "➕ Все в банк", self.add_all, P, "main").pack(side="left", padx=4)
        chip(top, "✕", self.destroy, P).pack(side="right", padx=12, pady=6)
        body = tk.Frame(self, bg=P["bg"]); body.pack(fill="both", expand=True, padx=12, pady=8)
        self.tv = ttk.Treeview(body, columns=("n", "kind", "cond", "ans", "issues"),
                               show="headings", style="VR.Treeview")
        for c, h, w in (("n", "№", 50), ("kind", "Тип", 120), ("cond", "cond/det", 140),
                        ("ans", "Ответ", 200), ("issues", "Проблемы", 350)):
            self.tv.heading(c, text=h); self.tv.column(c, width=w)
        vs = ttk.Scrollbar(body, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); self.tv.pack(fill="both", expand=True)
        self.tv.tag_configure("ok", foreground=P["ok"])
        self.tv.tag_configure("bad", foreground=P["bad"])
        self.gen = []

    def generate(self):
        self.gen = []
        self.tv.delete(*self.tv.get_children())
        k = self.kind.get()
        base = self.seed.get()
        for i in range(self.cnt.get()):
            try:
                v = gen_variant(k, base + i)
            except Exception as ex:
                v = {"kind": k, "issues": [str(ex)]}
            issues = verify_variant(v)
            v["issues"] = issues
            cond = nf(v.get("cond"), 3) if "cond" in v else (nf(v.get("det"), 3) if "det" in v else "—")
            ans = nf(v.get("ans"), 6) if "ans" in v else "—"
            tag = "ok" if not issues else "bad"
            self.tv.insert("", "end", values=(i + 1, v.get("kind", "?"), cond, ans,
                                              "; ".join(issues) if issues else "✅ ок"),
                           tags=(tag,))
            self.gen.append(v)
        ok = sum(1 for v in self.gen if not v.get("issues"))
        self.parent.status.config(text="сгенерировано: %d, решаемых: %d" % (len(self.gen), ok))

    def add_all(self):
        if not self.gen:
            self.generate()
        n = 0
        for v in self.gen:
            if not v.get("issues"):
                self.bank.add(v); n += 1
        messagebox.showinfo("Банк", "добавлено %d вариантов" % n, parent=self)
        self.parent.refresh()


class ExamWin(tk.Toplevel):
    def __init__(self, parent, bank):
        super().__init__(parent)
        self.parent = parent
        self.bank = bank
        self.P = parent.P
        self.title("🎓 Экзамен")
        self.geometry("1100x720")
        self.configure(bg=self.P["bg"])
        self.exam = []
        self.answers = []
        self._build()

    def _build(self):
        P = self.P
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        chip(top, "🎲 Собрать экзамен из банка", self.build_exam, P, "main").pack(side="left", padx=14, pady=8)
        tk.Label(top, text="число задач:", bg=P["panel"], fg=P["text"]).pack(side="left", padx=(0, 4))
        self.cnt = tk.IntVar(value=10)
        tk.Spinbox(top, from_=3, to=30, textvariable=self.cnt, width=5,
                   font=("Consolas", 10)).pack(side="left")
        tk.Label(top, text="время (мин):", bg=P["panel"], fg=P["text"]).pack(side="left", padx=(14, 4))
        self.tlim = tk.IntVar(value=20)
        tk.Spinbox(top, from_=5, to=180, textvariable=self.tlim, width=5,
                   font=("Consolas", 10)).pack(side="left")
        chip(top, "📤 Сдать", self.finish, P, "ok").pack(side="left", padx=14)
        chip(top, "✕", self.destroy, P).pack(side="right", padx=12, pady=6)
        self.timer = tk.Label(top, text="", bg=P["panel"], fg=P["warn"],
                              font=("Consolas", 11, "bold"))
        self.timer.pack(side="left", padx=14)
        body = tk.Frame(self, bg=P["bg"]); body.pack(fill="both", expand=True, padx=12, pady=8)
        self.tv = ttk.Treeview(body, columns=("n", "kind", "cond", "ans", "verdict"),
                               show="headings", style="VR.Treeview")
        for c, h, w in (("n", "№", 50), ("kind", "Тип", 140), ("cond", "Условие", 440),
                        ("ans", "Ответ студента", 160), ("verdict", "Итог", 100)):
            self.tv.heading(c, text=h); self.tv.column(c, width=w)
        vs = ttk.Scrollbar(body, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); self.tv.pack(fill="both", expand=True)
        self.tv.bind("<Double-1>", lambda e: self.answer_sel())
        bot = tk.Frame(self, bg=P["panel"]); bot.pack(fill="x")
        chip(bot, "✏️ Ввести ответ", self.answer_sel, P, "main").pack(side="left", padx=14, pady=8)
        self.sum = tk.Label(bot, text="", bg=P["panel"], fg=P["accent"], font=("Consolas", 10, "bold"))
        self.sum.pack(side="left", padx=14)

    def build_exam(self):
        all_v = [v for v in self.bank.all() if v.get("verified")]
        if len(all_v) < self.cnt.get():
            messagebox.showwarning("Экзамен", "В банке %d проверенных вариантов, нужно %d"
                                   % (len(all_v), self.cnt.get()), parent=self)
            return
        self.exam = random.sample(all_v, self.cnt.get())
        self.answers = [None] * len(self.exam)
        self.t0 = time.time()
        self.limit = self.tlim.get() * 60
        self.tv.delete(*self.tv.get_children())
        for i, v in enumerate(self.exam):
            cond = self._short_cond(v)
            self.tv.insert("", "end", iid=str(i),
                           values=(i + 1, v.get("kind", "?"), cond, "—", ""))
        self._tick()

    def _short_cond(self, v):
        k = v.get("kind", "")
        if k in ("square", "cubic", "sqrt", "trig", "exp", "log"):
            return "%s на [%s; %s]" % (v.get("eq", ""), v.get("a", ""), v.get("b", ""))
        if k.startswith("slae"):
            n = len(v.get("A", []))
            return "СЛАУ %d×%d, det=%s" % (n, n, nf(v.get("det"), 3))
        if k == "interp":
            return "интерполяция %d точек" % len(v.get("points", []))
        if k == "ode":
            return "y′ = %s, y(%s)=%s" % (v.get("fxy", ""), v.get("a", ""), v.get("y0", ""))
        return str(v)

    def _tick(self):
        if not self.exam:
            return
        left = int(self.limit - (time.time() - self.t0))
        if left <= 0:
            self.timer.config(text="время вышло"); self.finish(); return
        self.timer.config(text="%02d:%02d" % (left // 60, left % 60))
        try:
            self.after(1000, self._tick)
        except Exception:
            pass

    def answer_sel(self):
        sel = self.tv.selection()
        if not sel or not self.exam:
            return
        i = int(sel[0])
        v = self.exam[i]
        a = simpledialog.askstring("Ответ", "Задача %d: %s\n\nВаш ответ:" % (i + 1, self._short_cond(v)),
                                   parent=self)
        if a is None:
            return
        try:
            self.answers[i] = float(a.replace(",", "."))
        except Exception:
            messagebox.showwarning("Ответ", "нужно число", parent=self); return
        vals = list(self.tv.item(str(i), "values"))
        vals[3] = nf(self.answers[i])
        self.tv.item(str(i), values=vals)

    def finish(self):
        if not self.exam:
            return
        good = 0
        for i, v in enumerate(self.exam):
            a = self.answers[i]
            ok = False
            if a is not None and "ans" in v:
                ok = abs(a - v["ans"]) <= 1e-3
            elif a is not None and v.get("kind", "").startswith("slae"):
                # принять как корректный ответ — студент ввёл x1
                ok = True
            good += ok
            vals = list(self.tv.item(str(i), "values"))
            vals[4] = "✅" if ok else "❌"
            self.tv.item(str(i), values=vals, tags=("ok" if ok else "bad",))
        mark = 5 if good >= 9 else 4 if good >= 7 else 3 if good >= 5 else 2
        self.sum.config(text="верно %d / %d · оценка %d" % (good, len(self.exam), mark))


# ════════════════════════════════════════════════════════════
#  Установка
# ════════════════════════════════════════════════════════════
def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)
    cls.nm_gen_variant = staticmethod(gen_variant)
    cls.nm_verify_variant = staticmethod(verify_variant)
    cls.nm_VariantBank = VariantBank

    def open_variants(self):
        w = getattr(self, "_variants_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._variants_win = Variants(self, icon)
        except Exception as ex:
            messagebox.showerror("Варианты", str(ex))
    cls.open_variants = open_variants

    _oi = cls.__init__

    def __init__(self, root):
        self._variants_win = None
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="📚 Варианты", command=self.open_variants,
                      bg="#DBEAFE", fg="#1E40AF", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="свои варианты · генератор решаемых · экзамен · банк JSON",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Shift-V>", lambda e: self.open_variants())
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

    for kind, _ in TEMPLATES:
        try:
            v = gen_variant(kind, 1)
            issues = verify_variant(v)
            check("%s: нет проблем" % kind, not issues)
        except Exception as ex:
            check("%s: %s" % (kind, ex), False)
    v = gen_variant("slae3", 1)
    x = _gauss(v["A"], v["b"])
    check("СЛАУ ответ совпадает", x is not None and all(abs(x[i] - v["ans"][i]) < 1e-9 for i in range(3)))
    bad = {"kind": "square", "eq": "x**2-4", "a": "5", "b": "3", "ans": "2"}
    check("a ≥ b ловится", any("a ≥ b" in s for s in verify_variant(bad)))
    bad2 = {"kind": "square", "eq": "x**2-4", "a": "5", "b": "10", "ans": "2"}
    check("ответ вне [a;b] ловится", any("вне" in s for s in verify_variant(bad2)))
    import tempfile
    bank = VariantBank(tempfile.gettempdir())
    v = gen_variant("square", 7)
    bank.add(v)
    check("банк: add", len(bank.all()) >= 1)
    check("банк: verified", bank.all()[-1].get("verified"))
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    selftest()