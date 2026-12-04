# nm_i_import.py — I10: импорт CSV/TSV/XLSX/буфер/Desmos с распознаванием типа
# Самотест: python nm_i_import.py
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from typing import Any, List, Optional, Tuple

import nm_doc as D

TYPES = {
    "matrix": "СЛАУ: матрица N×(N+1) (последний столбец = b)",
    "matrix_nob": "Матрица N×N без b (b будет нулевым)",
    "points": "Точки «x y» для интерполяции/МНК",
    "samples": "Семплы (один столбец) для БПФ",
    "equation": "Уравнение f(x)=0 или y=… (в т.ч. Desmos)",
    "unknown": "Не распознано",
}


def parse_num(t: str) -> Optional[float]:
    return D.parse_num(t)


def _split(line: str) -> List[str]:
    if "\t" in line:
        parts = line.split("\t")
    elif ";" in line:
        parts = line.split(";")
    else:
        parts = line.split()
        if len(parts) == 1 and "," in parts[0]:
            if parse_num(parts[0]) is not None:
                return [parts[0]]
            parts = parts[0].split(",")
    return [p.strip() for p in parts if p.strip()]


def _is_numbers(line: str) -> bool:
    toks = _split(line)
    return bool(toks) and all(parse_num(t) is not None for t in toks)


def detect(text: str) -> Tuple[str, List[List[float]], List[Tuple[int, str]]]:
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return "unknown", [], []
    joined = text.strip()
    if len(lines) == 1 and "=" in joined and not _is_numbers(joined):
        return "equation", [], []
    rows, bad = [], []
    for i, l in enumerate(lines, 1):
        toks = _split(l)
        nums = []
        ok = bool(toks)
        for t in toks:
            v = parse_num(t)
            if v is None:
                ok = False
                break
            nums.append(v)
        if not ok:
            bad.append((i, l))
            continue
        rows.append(nums)
    if not rows:
        return ("equation" if "=" in joined else "unknown"), [], bad
    widths = set(len(r) for r in rows)
    n = len(rows)
    if widths == {n + 1}:
        return "matrix", rows, bad
    if widths == {2}:
        return "points", rows, bad
    if len(rows[0]) == n and widths == {n} and n >= 3:
        return "matrix_nob", rows, bad
    if widths == {1} and n >= 4:
        return "samples", rows, bad
    return "unknown", rows, bad


def desmos_to_eq(text: str) -> str:
    s = text.strip().splitlines()[0].strip()
    s = s.replace("f(x)", "y")
    if s.lower().startswith("y="):
        s = s[2:]
    if "=" in s:
        lhs, rhs = s.split("=", 1)
        lhs = lhs.strip()
        rhs = rhs.strip()
        if lhs in ("y", ""):
            return rhs
        return "(%s)-(%s)" % (lhs, rhs)
    return s


def read_excel_rows(path: str) -> Tuple[List[List[float]], List[Tuple[int, str]]]:
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb.active
    rows, bad = [], []
    for i, row in enumerate(ws.iter_rows(values_only=True), 1):
        vals = []
        ok = False
        for c in row:
            if isinstance(c, (int, float)):
                vals.append(float(c)); ok = True
            elif isinstance(c, str) and parse_num(c) is not None:
                vals.append(parse_num(c)); ok = True
        if ok and vals:
            rows.append(vals)
        elif row and any(c is not None for c in row):
            bad.append((i, str(row)))
    wb.close()
    return rows, bad


def read_text(path: str) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            with open(path, encoding=enc) as fh:
                return fh.read()
        except UnicodeDecodeError:
            continue
    raise ValueError("не удалось определить кодировку файла")


# ════════════════════════════════════════════════════════════
#  Применение к приложению
# ════════════════════════════════════════════════════════════
def apply_import(app, kind: str, rows: List[List[float]], raw: str) -> str:
    if kind == "matrix":
        n = len(rows)
        A = [r[:n] for r in rows]
        b = [r[n] for r in rows]
        app._import_slae = (A, b)
        w = getattr(app, "_la_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.set_size(n)
                    w.A, w.b = A, b
                    w._put()
                    return "матрица %d×%d передана в окно СЛАУ" % (n, n)
            except Exception:
                pass
        return "СЛАУ %d×%d сохранена; откройте 🧮 СЛАУ — подхватится" % (n, n)
    if kind == "matrix_nob":
        n = len(rows)
        app._import_slae = ([list(r) for r in rows], [0.0] * n)
        return "матрица %d×%d сохранена (b = 0)" % (n, n)
    if kind == "points":
        pts = [(r[0], r[1]) for r in rows]
        app._import_points = pts
        return "точек: %d — доступны для интерполяции/МНК" % len(pts)
    if kind == "samples":
        app._import_samples = [r[0] for r in rows]
        return "семплов: %d — доступны для БПФ" % len(rows)
    if kind == "equation":
        eq = desmos_to_eq(raw)
        app.eq_entry.delete(0, "end")
        app.eq_entry.insert(0, eq.replace("^", "**"))
        try:
            if hasattr(app, "_nm_on_type"):
                app._nm_on_type()
        except Exception:
            pass
        return "уравнение установлено: f(x) = %s" % eq
    raise ValueError("тип не поддержан: %s" % kind)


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


def chip(par, text, cmd, P, tone="ghost"):
    tones = {"main": P["accent"], "ok": P["ok"], "warn": P["warn"], "bad": P["bad"]}
    bg = tones.get(tone, P["panel"])
    fg = "#FFFFFF" if tone != "ghost" else P["text"]
    b = tk.Label(par, text=text, bg=bg, fg=fg, cursor="hand2",
                 font=("Segoe UI", 9, "bold"), padx=10, pady=6,
                 highlightthickness=1, highlightbackground=P["line"])
    b.bind("<Enter>", lambda e: b.configure(bg=mix(bg, P["text"], .15)))
    b.bind("<Leave>", lambda e: b.configure(bg=bg))
    b.bind("<Button-1>", lambda e: cmd())
    return b


class ImportWin(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self.kind = "unknown"
        self.rows = []
        self._pc_skip = True
        self.title("📥 Импорт данных")
        self.geometry("980x700")
        self.minsize(780, 520)
        self.configure(bg=self.P["bg"])
        if icon:
            try:
                icon(self)
            except Exception:
                pass
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="📥  ИМПОРТ · РАСПОЗНАВАНИЕ ТИПА", bg=P["head"], fg="#FFFFFF",
                 font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="CSV/TXT/XLSX/буфер/Desmos. Тип определяется автоматически, ошибки — по строкам."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        chip(top, "📂 Файл…", self.from_file, P, "main").pack(side="left", padx=(14, 4), pady=8)
        chip(top, "📊 Excel…", self.from_excel, P).pack(side="left", padx=4)
        chip(top, "📋 Буфер", self.from_clip, P).pack(side="left", padx=4)
        chip(top, "🔍 Распознать", self.analyze, P, "ok").pack(side="left", padx=8)
        chip(top, "✅ Применить", self.apply, P, "ok").pack(side="left", padx=4)
        chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)
        self.det = tk.Label(top, text="тип: —", bg=P["panel"], fg=P["accent"],
                            font=("Segoe UI", 10, "bold"))
        self.det.pack(side="left", padx=16)
        body = tk.Frame(self, bg=P["bg"]); body.pack(fill="both", expand=True, padx=12, pady=8)
        left = tk.Frame(body, bg=P["panel"], width=430, highlightthickness=1,
                        highlightbackground=P["line"])
        left.pack(side="left", fill="y"); left.pack_propagate(False)
        tk.Label(left, text="ВСТАВЬТЕ ИЛИ ВВЕДИТЕ ДАННЫЕ", bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        self.data = tk.Text(left, bg=P["code"], fg=P["text"], font=("Consolas", 10),
                            relief="flat", padx=10, pady=8, insertbackground=P["accent"])
        self.data.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        tk.Label(left, text="Примеры: «4 -1 1 12» (СЛАУ) · «1 3» (точка) · «y = x^2-4» (Desmos)",
                 bg=P["panel"], fg=P["muted"], font=("Segoe UI", 8), wraplength=400,
                 justify="left").pack(anchor="w", padx=12, pady=(0, 10))
        right = tk.Frame(body, bg=P["bg"]); right.pack(side="left", fill="both", expand=True, padx=(8, 0))
        tk.Label(right, text="ПРЕДПРОСМОТР И ОШИБКИ", bg=P["bg"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.prev = tk.Text(right, bg=P["panel"], fg=P["text"], font=("Consolas", 9),
                            wrap="none", padx=12, pady=10, relief="flat", insertwidth=0)
        vs = ttk.Scrollbar(right, orient="vertical", command=self.prev.yview)
        hs = ttk.Scrollbar(right, orient="horizontal", command=self.prev.xview)
        self.prev.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y"); hs.pack(side="bottom", fill="x")
        self.prev.pack(fill="both", expand=True)
        self.prev.tag_configure("ok", foreground=P["ok"])
        self.prev.tag_configure("bad", foreground=P["bad"])
        self.prev.tag_configure("h", foreground=P["accent"], font=("Segoe UI", 10, "bold"))

    def _text(self):
        return self.data.get("1.0", "end-1c")

    def from_file(self):
        fp = filedialog.askopenfilename(parent=self,
                                        filetypes=[("Данные", "*.csv;*.txt;*.tsv"), ("Все", "*.*")])
        if not fp:
            return
        try:
            self.data.delete("1.0", "end")
            self.data.insert("1.0", read_text(fp))
            self.analyze()
        except Exception as ex:
            messagebox.showerror("Файл", str(ex), parent=self)

    def from_excel(self):
        fp = filedialog.askopenfilename(parent=self, filetypes=[("Excel", "*.xlsx;*.xlsm")])
        if not fp:
            return
        try:
            rows, bad = read_excel_rows(fp)
        except ImportError:
            messagebox.showwarning("Excel", "нужен openpyxl: pip install openpyxl", parent=self)
            return
        except Exception as ex:
            messagebox.showerror("Excel", str(ex), parent=self)
            return
        self.data.delete("1.0", "end")
        self.data.insert("1.0", "\n".join("\t".join(D.fmt(v, 6) for v in r) for r in rows))
        self.analyze()

    def from_clip(self):
        try:
            t = self.clipboard_get()
        except Exception:
            messagebox.showwarning("Буфер", "буфер пуст", parent=self); return
        self.data.delete("1.0", "end")
        self.data.insert("1.0", t)
        self.analyze()

    def analyze(self):
        self.kind, self.rows, bad = detect(self._text())
        P = self.P
        self.det.config(text="тип: %s — %s" % (self.kind, TYPES.get(self.kind, "")))
        t = self.prev
        t.configure(state=tk.NORMAL); t.delete("1.0", "end")
        t.insert("end", "Распознано: %s\n" % self.kind, "h")
        t.insert("end", "Строк данных: %d · ошибок: %d\n\n" % (len(self.rows), len(bad)))
        if bad:
            t.insert("end", "ПРОБЛЕМНЫЕ СТРОКИ:\n", "h")
            for i, l in bad[:20]:
                t.insert("end", "  строка %d: %s\n" % (i, l), "bad")
            t.insert("end", "\n")
        t.insert("end", "ПЕРВЫЕ СТРОКИ:\n", "h")
        for r in self.rows[:10]:
            t.insert("end", "  " + "  ".join(D.fmt(v, 5) for v in r) + "\n", "ok")
        if self.kind == "equation":
            t.insert("end", "\nУравнение после преобразования:\n", "h")
            t.insert("end", "  f(x) = " + desmos_to_eq(self._text()) + "\n")
        t.configure(state=tk.DISABLED)

    def apply(self):
        if self.kind == "unknown":
            self.analyze()
        if self.kind == "unknown":
            messagebox.showwarning("Импорт", "тип не распознан — проверьте данные", parent=self)
            return
        try:
            msg = apply_import(self.app, self.kind, self.rows, self._text())
        except Exception as ex:
            messagebox.showerror("Импорт", str(ex), parent=self)
            return
        messagebox.showinfo("Импорт", msg, parent=self)

    def _close(self):
        try:
            self.app._import_win = None
        except Exception:
            pass
        self.destroy()


def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)
    cls.nm_import_detect = staticmethod(detect)
    cls.nm_import_apply = staticmethod(apply_import)

    def open_import(self):
        w = getattr(self, "_import_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._import_win = ImportWin(self, icon)
        except Exception as ex:
            messagebox.showerror("Импорт", str(ex))
    cls.open_import = open_import

    _oi = cls.__init__

    def __init__(self, root):
        self._import_win = None
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="📥 Импорт", command=self.open_import,
                      bg="#DCFCE7", fg="#166534", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="CSV/TXT/XLSX/буфер/Desmos с распознаванием типа",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Alt-I>", lambda e: self.open_import())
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

    k, r, bad = detect("4 -1 1 12\n2 5 -2 9\n1 2 4 1\n")
    check("матрица 3x4", k == "matrix" and len(r) == 3 and r[0][3] == 12)
    k, r, bad = detect("4 -1 1\n2 5 -2\n1 2 4\n")
    check("матрица без b", k == "matrix_nob")
    k, r, bad = detect("0 1\n1 3\n2 7\n")
    check("точки", k == "points" and r[1] == [1, 3])
    k, r, bad = detect("1\n2\n3\n4\n5\n")
    check("семплы", k == "samples" and len(r) == 5)
    k, r, bad = detect("y = x^2 - 4")
    check("Desmos", k == "equation" and desmos_to_eq("y = x^2 - 4") == "x^2 - 4")
    k, r, bad = detect("2x+3 = 7")
    check("уравнение", k == "equation")
    k, r, bad = detect("1,5 2,5\n3,5 4,5\n")
    check("десятичная запятая", k == "points" and r[0] == [1.5, 2.5])
    k, r, bad = detect("1 2\nabc\n3 4\n")
    check("ошибка по строке", k == "points" and bad == [(2, "abc")])
    k, r, bad = detect("1\t2\t3\n4\t5\t6\n7\t8\t9\n")
    check("таб-разделитель 3x3 → matrix_nob", k == "matrix_nob")
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    selftest()