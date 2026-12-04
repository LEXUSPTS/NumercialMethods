# nm_i_proj.py — I9: проекты .nmproj (полное состояние, версии, миграция, недавние)
# Самотест: python nm_i_proj.py
from __future__ import annotations

import json
import os
import time
import tkinter as tk
from dataclasses import dataclass, field, asdict
from pathlib import Path
from tkinter import ttk, messagebox, filedialog
from typing import Any, Dict, List, Optional

import nm_doc as D

SCHEMA = 2
EXT = ".nmproj"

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
#  Модель проекта
# ════════════════════════════════════════════════════════════
@dataclass
class Project:
    schema: int = SCHEMA
    version: str = D.VERSION
    title: str = "Без названия"
    meta: Dict[str, str] = field(default_factory=dict)
    created: str = ""
    modified: str = ""
    state: Dict[str, Any] = field(default_factory=dict)
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Project":
        d = migrate(d)
        kw = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**kw)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=1, default=str)

    @classmethod
    def from_json(cls, text: str) -> "Project":
        return cls.from_dict(json.loads(text))


def migrate(d: Dict[str, Any]) -> Dict[str, Any]:
    """Миграция старых схем к текущей."""
    d = dict(d)
    sch = int(d.get("schema", 0))
    if sch == 0:
        # старая плоская структура: eq/a/b/sigma/theme в корне
        state = {}
        for k in ("eq", "a", "b", "sigma", "theme", "multi_vars", "slae", "points"):
            if k in d:
                state[k] = d.pop(k)
        d["state"] = state
        d.setdefault("meta", {})
        d.setdefault("title", d.get("name", "Без названия"))
        d["schema"] = 1
        sch = 1
    if sch == 1:
        # добавили extra и created/modified
        d.setdefault("extra", {})
        d.setdefault("created", d.get("modified", ""))
        d["schema"] = 2
    return d


# ════════════════════════════════════════════════════════════
#  Снимок / восстановление состояния приложения
# ════════════════════════════════════════════════════════════
def capture(app) -> Dict[str, Any]:
    st = {}
    try:
        st["eq"] = app.eq_entry.get()
        st["a"] = app.a_entry.get()
        st["b"] = app.b_entry.get()
        st["sigma"] = app.sigma_entry.get()
    except Exception:
        pass
    st["theme"] = getattr(app, "theme", "light")
    st["multi_vars"] = dict(getattr(app, "multi_vars", {}) or {})
    w = getattr(app, "_la_win", None)
    if w is not None:
        try:
            if w.winfo_exists():
                A, b, err = w._read()
                if not err:
                    st["slae"] = {"A": A, "b": b}
        except Exception:
            pass
    pts = getattr(app, "_import_points", None)
    if pts:
        st["points"] = pts
    return st


def restore(app, st: Dict[str, Any]) -> List[str]:
    log = []
    def setv(entry, val):
        if val is None:
            return
        entry.delete(0, "end")
        entry.insert(0, str(val))
    try:
        setv(app.eq_entry, st.get("eq"))
        setv(app.a_entry, st.get("a"))
        setv(app.b_entry, st.get("b"))
        setv(app.sigma_entry, st.get("sigma"))
        log.append("уравнение и границы")
    except Exception as ex:
        log.append("ошибка полей: %s" % ex)
    th = st.get("theme")
    if th:
        try:
            if hasattr(app, "set_theme"):
                app.set_theme(th)
            else:
                app.theme = th
            log.append("тема")
        except Exception:
            pass
    mv = st.get("multi_vars")
    if isinstance(mv, dict):
        try:
            app.multi_vars = dict(mv)
            log.append("переменные")
        except Exception:
            pass
    sl = st.get("slae")
    if isinstance(sl, dict) and sl.get("A"):
        app._import_slae = (sl["A"], sl["b"])
        w = getattr(app, "_la_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.set_size(len(sl["A"]))
                    w.A, w.b = sl["A"], sl["b"]
                    w._put()
            except Exception:
                pass
        log.append("СЛАУ")
    pts = st.get("points")
    if pts:
        app._import_points = pts
        log.append("точки")
    try:
        if hasattr(app, "_nm_on_type"):
            app._nm_on_type()
        if hasattr(app, "mark_dirty"):
            app.mark_dirty()
    except Exception:
        pass
    return log


# ════════════════════════════════════════════════════════════
#  Сохранение / загрузка / недавние
# ════════════════════════════════════════════════════════════
def save_project(app, path: str, title: Optional[str] = None,
                 meta: Optional[Dict[str, str]] = None) -> Project:
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    p = Project(title=title or getattr(app, "_proj_title", "Без названия"),
                meta=meta or getattr(app, "_proj_meta", {}),
                created=getattr(app, "_proj_created", now), modified=now,
                state=capture(app))
    app._proj_title = p.title
    app._proj_created = p.created
    atomic_json(path, p.to_dict())
    _recent_add(path, p.title)
    return p


def load_project(app, path: str) -> Project:
    d = load_json(path, None)
    if d is None:
        raise ValueError("не удалось прочитать файл")
    p = Project.from_dict(d)
    log = restore(app, p.state)
    app._proj_title = p.title
    app._proj_meta = p.meta
    app._proj_created = p.created
    _recent_add(path, p.title)
    return p


def _recent_file(app) -> Path:
    base = getattr(app, "DATA_DIR", None) or os.path.join(os.path.expanduser("~"), "NumericalMethods")
    return Path(base) / "nm_recent_projects.json"


def _recent_add(path: str, title: str, app=None):
    try:
        f = _recent_file(app) if app else Path(os.path.join(os.path.expanduser("~"),
                                                           "NumericalMethods",
                                                           "nm_recent_projects.json"))
        lst = load_json(f, [])
        lst = [x for x in lst if x.get("path") != path]
        lst.insert(0, {"path": path, "title": title, "ts": time.strftime("%Y-%m-%d %H:%M")})
        atomic_json(f, lst[:12])
    except Exception:
        pass


def recent_list(app) -> List[Dict[str, str]]:
    return load_json(_recent_file(app), [])


def recent_remove(app, path: str):
    lst = [x for x in recent_list(app) if x.get("path") != path]
    atomic_json(_recent_file(app), lst)


# ════════════════════════════════════════════════════════════
#  Окно-менеджер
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


class ProjWin(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = pal(app)
        self._pc_skip = True
        self.title("📁 Проекты .nmproj")
        self.geometry("860x620")
        self.minsize(700, 480)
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
        s.configure("PJ.Treeview", background=P["panel"], fieldbackground=P["panel"],
                    foreground=P["text"], rowheight=26, borderwidth=0, font=("Segoe UI", 9))
        s.configure("PJ.Treeview.Heading", background=P["head"], foreground="#FFFFFF",
                    font=("Segoe UI", 9, "bold"), relief="flat", padding=6)
        s.map("PJ.Treeview", background=[("selected", P["accent"])],
              foreground=[("selected", "#FFFFFF")])
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.refresh()

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="📁  ПРОЕКТЫ · ПОЛНОЕ СОСТОЯНИЕ ЗАДАЧИ", bg=P["head"],
                 fg="#FFFFFF", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="Уравнение, границы, σ, тема, переменные, СЛАУ, точки — в одном файле."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        tk.Label(top, text="Название:", bg=P["panel"], fg=P["text"],
                 font=("Segoe UI", 10)).pack(side="left", padx=(14, 6), pady=8)
        self.tvar = tk.StringVar(value=getattr(self.app, "_proj_title", "Без названия"))
        tk.Entry(top, textvariable=self.tvar, width=28, font=("Segoe UI", 10), bg=P["entry"],
                 fg=P["text"], relief="flat", insertbackground=P["accent"],
                 highlightthickness=1, highlightbackground=P["line"]).pack(side="left")
        chip(top, "💾 Сохранить как…", self.save_as, P, "ok").pack(side="left", padx=8)
        chip(top, "📂 Открыть…", self.open_file, P, "main").pack(side="left", padx=4)
        chip(top, "📋 Копировать", self.copy_clip, P).pack(side="left", padx=4)
        chip(top, "📥 Вставить", self.paste_clip, P).pack(side="left", padx=4)
        chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)
        mid = tk.Frame(self, bg=P["bg"]); mid.pack(fill="x", padx=12, pady=6)
        tk.Label(mid, text="Недавние:", bg=P["bg"], fg=P["muted"],
                 font=("Segoe UI", 9)).pack(side="left")
        chip(mid, "🔄 Обновить", self.refresh, P).pack(side="left", padx=6)
        chip(mid, "🗑 Убрать из списка", self.remove_recent, P, "bad").pack(side="left", padx=4)
        wrap = tk.Frame(self, bg=P["line"]); wrap.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.tv = ttk.Treeview(wrap, columns=("t", "p", "ts"), show="headings", style="PJ.Treeview")
        for c, h, w in (("t", "Название", 220), ("p", "Путь", 420), ("ts", "Когда", 130)):
            self.tv.heading(c, text=h); self.tv.column(c, width=w)
        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); self.tv.pack(fill="both", expand=True, padx=1, pady=1)
        self.tv.bind("<Double-1>", lambda e: self.open_sel())
        bot = tk.Frame(self, bg=P["panel"]); bot.pack(fill="x", side="bottom")
        chip(bot, "⬆ Открыть выбранный", self.open_sel, P, "main").pack(side="left", padx=12, pady=8)
        self.status = tk.Label(bot, text="", bg=P["panel"], fg=P["muted"], font=("Segoe UI", 9))
        self.status.pack(side="left", padx=12)

    def refresh(self):
        self.tv.delete(*self.tv.get_children())
        for i, r in enumerate(recent_list(self.app)):
            self.tv.insert("", "end", iid=str(i),
                           values=(r.get("title", ""), r.get("path", ""), r.get("ts", "")),
                           tags=("odd" if i % 2 else "",))

    def save_as(self):
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=EXT,
                                          filetypes=[("Проект", "*" + EXT)])
        if not fp:
            return
        try:
            p = save_project(self.app, fp, title=self.tvar.get())
            self.status.config(text="сохранено: " + fp)
            self.refresh()
        except Exception as ex:
            messagebox.showerror("Сохранение", str(ex), parent=self)

    def open_file(self):
        fp = filedialog.askopenfilename(parent=self, filetypes=[("Проект", "*" + EXT), ("JSON", "*.json")])
        if not fp:
            return
        self._open(fp)

    def open_sel(self):
        s = self.tv.selection()
        if not s:
            return
        path = self.tv.item(s[0], "values")[1]
        self._open(path)

    def _open(self, fp):
        try:
            p = load_project(self.app, fp)
            self.tvar.set(p.title)
            self.status.config(text="открыто: %s (%s)" % (fp, p.title))
            self.refresh()
        except Exception as ex:
            messagebox.showerror("Открытие", str(ex), parent=self)

    def remove_recent(self):
        s = self.tv.selection()
        if not s:
            return
        recent_remove(self.app, self.tv.item(s[0], "values")[1])
        self.refresh()

    def copy_clip(self):
        p = Project(title=self.tvar.get(), state=capture(self.app),
                    meta=getattr(self.app, "_proj_meta", {}),
                    created=getattr(self.app, "_proj_created", ""),
                    modified=time.strftime("%Y-%m-%d %H:%M:%S"))
        self.clipboard_clear()
        self.clipboard_append(p.to_json())
        self.status.config(text="проект скопирован в буфер")

    def paste_clip(self):
        try:
            text = self.clipboard_get()
            p = Project.from_json(text)
        except Exception as ex:
            messagebox.showwarning("Буфер", "В буфере не проект: %s" % ex, parent=self)
            return
        restore(self.app, p.state)
        self.tvar.set(p.title)
        self.status.config(text="проект вставлен из буфера")

    def _close(self):
        try:
            self.app._proj_win = None
        except Exception:
            pass
        self.destroy()


def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)
    cls.nm_save_project = staticmethod(save_project)
    cls.nm_load_project = staticmethod(load_project)
    cls.nm_Project = Project

    def open_proj(self):
        w = getattr(self, "_proj_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._proj_win = ProjWin(self, icon)
        except Exception as ex:
            messagebox.showerror("Проекты", str(ex))
    cls.open_proj = open_proj

    _oi = cls.__init__

    def __init__(self, root):
        self._proj_win = None
        self._proj_title = "Без названия"
        self._proj_meta = {}
        self._proj_created = ""
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="📁 Проект", command=self.open_proj,
                      bg="#DBEAFE", fg="#1E40AF", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text=".nmproj: всё состояние задачи + недавние + буфер",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Alt-P>", lambda e: self.open_proj())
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
#  Самотест (без GUI)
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
    def __init__(self):
        self.eq_entry = _E("x**2-4")
        self.a_entry = _E("0")
        self.b_entry = _E("3")
        self.sigma_entry = _E("1e-9")
        self.theme = "dark"
        self.multi_vars = {"k": 2.0}
        self.DATA_DIR = tempfile.gettempdir()

    def mark_dirty(self):
        pass


import tempfile


def selftest(verbose=True) -> bool:
    ok = True

    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and cond

    a1 = _FakeApp()
    fp = os.path.join(tempfile.gettempdir(), "nm_i9_test.nmproj")
    save_project(a1, fp, title="Тест")
    check("файл создан", os.path.exists(fp))
    a2 = _FakeApp()
    a2.eq_entry = _E("другое")
    p = load_project(a2, fp)
    check("eq восстановлен", a2.eq_entry.get() == "x**2-4")
    check("границы", a2.a_entry.get() == "0" and a2.b_entry.get() == "3")
    check("тема", a2.theme == "dark")
    check("переменные", a2.multi_vars.get("k") == 2.0)
    old = {"eq": "x**3", "a": "0", "b": "2", "schema": 0}
    pm = Project.from_dict(old)
    check("миграция schema0", pm.state.get("eq") == "x**3" and pm.schema == SCHEMA)
    rt = Project.from_json(Project(title="t", state={"eq": "x"}).to_json())
    check("roundtrip json", rt.title == "t" and rt.state.get("eq") == "x")
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    selftest()