# autosave.py — автосохранение состояния + восстановление после сбоя
import time
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
from nm_store import atomic_json, load_json


class AutosaveManager:
    def __init__(self, data_dir, interval=120, keep=12, logger=None):
        self.dir = Path(data_dir) / "autosave"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.interval = interval
        self.keep = keep
        self.log = logger or (lambda m: None)
        self.enabled = True
        self.dirty = False
        self.last = None

    def snapshot(self, state, tag="auto"):
        if not self.enabled:
            return None
        name = "%s_%s.json" % (tag, datetime.now().strftime("%Y%m%d_%H%M%S"))
        p = self.dir / name
        try:
            atomic_json(p, {"meta": {"ts": datetime.now().isoformat(timespec="seconds"),
                                     "tag": tag}, "state": state})
            self.last = datetime.now()
            self.dirty = False
            self._rotate()
            self.log("💾 " + name)
            return p
        except Exception as ex:
            self.log("⚠ автосейв: %s" % ex)
            return None

    def save_last(self, state):
        try:
            atomic_json(self.dir / "last.json",
                        {"meta": {"ts": datetime.now().isoformat(timespec="seconds")},
                         "state": state})
        except Exception:
            pass

    def clean_exit(self):
        try:
            p = self.dir / "last.json"
            if p.exists():
                p.unlink()
        except OSError:
            pass

    def _rotate(self):
        fs = sorted(self.dir.glob("auto_*.json"),
                    key=lambda x: x.stat().st_mtime, reverse=True)
        for old in fs[self.keep:]:
            try:
                old.unlink()
            except OSError:
                pass
        cut = time.time() - 86400
        for pat in ("*.tmp", "*.bak"):
            for p in self.dir.glob(pat):
                try:
                    if p.stat().st_mtime < cut:
                        p.unlink()
                except OSError:
                    pass

    def snapshots(self):
        out = []
        for p in sorted(self.dir.glob("*.json"),
                        key=lambda x: x.stat().st_mtime, reverse=True):
            if p.name == "last.json":
                continue
            d = load_json(p, None)
            if not d:
                continue
            m, s = d.get("meta", {}), d.get("state", {})
            out.append({"path": p, "ts": m.get("ts", ""), "tag": m.get("tag", ""),
                        "eq": s.get("equation", ""), "kb": p.stat().st_size / 1024})
        return out

    def load(self, path):
        return load_json(path, {}).get("state", {})

    def has_crash(self):
        return (self.dir / "last.json").exists()

    def crash_state(self):
        d = load_json(self.dir / "last.json", None)
        return d.get("state") if d else None


def install(cls, data_dir, themes):
    # снимок/восстановление: если undo уже определил — переиспользуем
    if not hasattr(cls, "_collect_state"):
        def _collect_state(self):
            return {
                "equation": self.eq_entry.get(),
                "a": self.a_entry.get(), "b": self.b_entry.get(),
                "sigma": self.sigma_entry.get(),
                "theme": self.theme,
                "var_mode": self.var_mode.get(),
                "multi_vars": dict(getattr(self, "multi_vars", {})),
                "view": [self.view_x_min, self.view_x_max,
                         self.view_y_min, self.view_y_max],
                "extra": [{"eq": e["eq"], "color": e["color"],
                           "visible": e.get("visible", True)}
                          for e in self.extra_equations],
                "params": dict(getattr(self, "param_values", {})),
                "show_extrema": bool(self.show_extrema.get()),
                "library": self.library,
                "history": self.history_log[-100:],
                "roots": self.all_roots,
                "geometry": self.root.geometry(),
            }
        cls._collect_state = _collect_state

    if not hasattr(cls, "_apply_state"):
        def _apply_state(self, s):
            if not s:
                return
            undo = getattr(self, "undo", None)
            if undo and hasattr(undo, "suspend"):
                undo.suspend(True)
            try:
                self.eq_entry.delete(0, "end")
                self.eq_entry.insert(0, s.get("equation", ""))
                for e, k in ((self.a_entry, "a"), (self.b_entry, "b"),
                             (self.sigma_entry, "sigma")):
                    e.delete(0, "end")
                    e.insert(0, s.get(k, ""))
                self.var_mode.set(s.get("var_mode", "single"))
                self.multi_vars = dict(s.get("multi_vars", {}))
                v = s.get("view")
                if v:
                    (self.view_x_min, self.view_x_max,
                     self.view_y_min, self.view_y_max) = v
                if s.get("theme") in themes and s["theme"] != self.theme:
                    self.theme = s["theme"]
                    self.apply_theme()
                self.extra_equations = []
                for e in s.get("extra", []):
                    try:
                        fn, vs = self.parse_equation(e["eq"])
                        self.extra_equations.append(
                            {"eq": e["eq"], "color": e["color"],
                             "visible": e.get("visible", True), "func": fn})
                    except Exception:
                        pass
                if s.get("library"):
                    self.library = s["library"]
                    self.refresh_library_combo()
                if s.get("history"):
                    self.history_log = [tuple(r) for r in s["history"]
                                        if isinstance(r, (list, tuple)) and len(r) == 4]
                self.all_roots = s.get("roots", [])
                self.show_extrema.set(bool(s.get("show_extrema", True)))
                try:
                    fp, vs = self.parse_equation(self.eq_entry.get())
                    mv = dict(self.multi_vars)
                    def f(x):
                        env = dict(mv); env["x"] = x
                        return fp(env)
                    self.last_f = f
                    self.draw_graph()
                except Exception:
                    pass
            finally:
                if undo and hasattr(undo, "suspend"):
                    undo.suspend(False)
            self.mark_dirty()
        cls._apply_state = _apply_state

    def mark_dirty(self, *_):
        if getattr(self, "autosave", None):
            self.autosave.dirty = True
    cls.mark_dirty = mark_dirty

    def _autosave_tick(self):
        try:
            if self.autosave.enabled and self.autosave.dirty:
                self.autosave.snapshot(self._collect_state(), "auto")
                if hasattr(self, "autosave_lbl") and self.autosave_lbl.winfo_exists():
                    self.autosave_lbl.config(
                        text="💾 " + datetime.now().strftime("%H:%M:%S"), fg="#059669")
                    self.root.after(2500, lambda: self.autosave_lbl.config(
                        text="💾 автосохранение", fg="#6b7280")
                        if hasattr(self, "autosave_lbl") and self.autosave_lbl.winfo_exists()
                        else None)
        except Exception:
            pass
        self._autosave_id = self.root.after(
            max(10, self.autosave.interval) * 1000, self._autosave_tick)
    cls._autosave_tick = _autosave_tick

    def _offer_recovery(self):
        if not self.autosave.has_crash():
            return
        st = self.autosave.crash_state()
        if not st:
            return
        if messagebox.askyesno("🔄 Восстановление",
                "Прошлый сеанс завершился аварийно.\n\n"
                "f(x) = %s\n[%s; %s]\n\nВосстановить?"
                % (st.get("equation", ""), st.get("a"), st.get("b"))):
            self._apply_state(st)
            try:
                self.stats.data.setdefault("flags", {})["recover"] = True
                self.stats.save()
            except Exception:
                pass
            self.status_var.set("✅ Состояние восстановлено")
        self.autosave.clean_exit()
    cls._offer_recovery = _offer_recovery

    def autosave_window(self):
        win = tk.Toplevel(self.root)
        win.title("💾 Автосохранение")
        win.geometry("780x520")
        top = tk.Frame(win); top.pack(fill="x", padx=14, pady=10)
        en = tk.BooleanVar(value=self.autosave.enabled)
        tk.Checkbutton(top, text="Включено", variable=en,
                       command=lambda: setattr(self.autosave, "enabled", en.get()),
                       font=("Segoe UI", 10, "bold")).pack(side="left")
        tk.Label(top, text="  интервал, с:").pack(side="left", padx=(14, 4))
        iv = tk.IntVar(value=self.autosave.interval)
        tk.Spinbox(top, from_=10, to=3600, increment=30, textvariable=iv, width=6,
                   command=lambda: setattr(self.autosave, "interval", max(10, iv.get()))
                   ).pack(side="left")
        tk.Label(top, text="  хранить:").pack(side="left", padx=(14, 4))
        kp = tk.IntVar(value=self.autosave.keep)
        tk.Spinbox(top, from_=1, to=100, textvariable=kp, width=5,
                   command=lambda: setattr(self.autosave, "keep", max(1, kp.get()))
                   ).pack(side="left")
        tk.Label(win, text=str(self.autosave.dir), font=("Consolas", 8),
                 fg="#6b7280").pack(anchor="w", padx=14)
        body = tk.Frame(win); body.pack(fill="both", expand=True, padx=14, pady=8)
        tv = ttk.Treeview(body, columns=("ts", "tag", "eq", "kb"), show="headings")
        for c, t, w in (("ts", "Когда", 160), ("tag", "Тип", 80),
                        ("eq", "f(x)", 320), ("kb", "КБ", 70)):
            tv.heading(c, text=t); tv.column(c, width=w)
        sb = ttk.Scrollbar(body, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y"); tv.pack(fill="both", expand=True)
        items = []
        def refresh():
            tv.delete(*tv.get_children()); items.clear()
            for s in self.autosave.snapshots():
                items.append(s)
                tv.insert("", "end", values=(s["ts"].replace("T", " "), s["tag"],
                                             s["eq"][:48], "%.1f" % s["kb"]))
        refresh()
        def restore(_=None):
            sel = tv.selection()
            if not sel:
                return
            if hasattr(self, "record_change"):
                self.record_change("Восстановление снимка")
            self._apply_state(self.autosave.load(items[tv.index(sel[0])]["path"]))
            win.destroy()
        bf = tk.Frame(win); bf.pack(fill="x", padx=14, pady=10)
        tk.Button(bf, text="💾 Сохранить сейчас",
                  command=lambda: (self.autosave.snapshot(self._collect_state(), "manual"),
                                   refresh()),
                  bg="#dcfce7", fg="#166534", font=("Segoe UI", 9, "bold"),
                  padx=12, pady=5).pack(side="left", padx=3)
        tk.Button(bf, text="↩ Восстановить", command=restore, bg="#dbeafe", fg="#1e40af",
                  font=("Segoe UI", 9, "bold"), padx=12, pady=5).pack(side="left", padx=3)
        tk.Button(bf, text="🔄 Обновить", command=refresh, bg="#e5e7eb", fg="#1f2937",
                  font=("Segoe UI", 9), padx=12, pady=5).pack(side="left", padx=3)
        tv.bind("<Double-1>", restore)
    cls.autosave_window = autosave_window

    _prev_solve = cls.solve
    def solve(self):
        try:
            self.autosave.save_last(self._collect_state())
        except Exception:
            pass
        return _prev_solve(self)
    cls.solve = solve

    _orig_init = cls.__init__
    def __init__(self, root):
        _orig_init(self, root)
        self.autosave = AutosaveManager(
            data_dir, 120, 12,
            lambda m: self.status_var.set(m) if hasattr(self, "status_var") else None)
        for w in (self.eq_entry, self.a_entry, self.b_entry, self.sigma_entry):
            w.bind("<KeyRelease>", self.mark_dirty, add="+")
        try:
            self.show_extrema.trace_add("write", lambda *a: self.mark_dirty())
            self.var_mode.trace_add("write", lambda *a: self.mark_dirty())
        except Exception:
            pass
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="💾 Автосохранение", command=self.autosave_window,
                      bg="#dcfce7", fg="#166534", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2", padx=12, pady=4
                      ).pack(side=tk.LEFT, padx=4)
            self.autosave_lbl = tk.Label(inner, text="💾 автосохранение",
                                         fg="#6b7280", font=("Segoe UI", 8))
            self.autosave_lbl.pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        self._autosave_tick()
        self.root.after(900, self._offer_recovery)
    cls.__init__ = __init__

    _orig_close = cls.on_closing
    def on_closing(self):
        try:
            if hasattr(self, "_autosave_id"):
                self.root.after_cancel(self._autosave_id)
            self.autosave.snapshot(self._collect_state(), "exit")
            self.autosave.clean_exit()
        except Exception:
            pass
        return _orig_close(self)
    cls.on_closing = on_closing
    return cls