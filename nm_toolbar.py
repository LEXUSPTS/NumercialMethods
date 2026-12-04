# nm_toolbar.py — адаптивная панель инструментов: ничего не обрезается
import tkinter as tk


def _rgb(h):
    h = str(h).lstrip("#")
    if len(h) != 6:
        return (200, 200, 200)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    t = max(0.0, min(1.0, t))
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    f = lambda v: max(0, min(255, int(round(v))))
    return "#%02x%02x%02x" % (f(ra + (rb - ra) * t),
                             f(ga + (gb - ga) * t),
                             f(ba + (bb - ba) * t))


def install(cls):
    PAD_X, PAD_Y, GAP_X, GAP_Y = 8, 7, 6, 6

    # ─────────────────── индикатор автосохранения в статус-баре ───────────────────
    def _chip(self):
        old = getattr(self, "autosave_lbl", None)
        if old is not None and getattr(old, "_nm_chip", False):
            try:
                if old.winfo_exists():
                    return old
            except Exception:
                pass
        try:
            host = self.status_bar.master
            lbl = tk.Label(host, text="💾 автосохранение",
                           font=("Segoe UI", 8, "bold"),
                           bg="#E8EDF4", fg="#4B5563",
                           padx=10, pady=3, bd=0,
                           highlightthickness=1, highlightbackground="#B9C4D4")
            lbl._nm_chip = True
            try:
                lbl.pack(side=tk.RIGHT, padx=(0, 8), pady=3, before=self.progress_bar)
            except Exception:
                lbl.pack(side=tk.RIGHT, padx=(0, 8), pady=3)
            self.autosave_lbl = lbl
            return lbl
        except Exception:
            return None

    # ─────────────────── сбор кнопок из строк, добавленных патчами ───────────────────
    def _harvest(self):
        base = {id(self.row1), id(self.row2), id(self.row3)}
        bar = getattr(self, "nm_bar", None)
        items = []
        for row in list(self.pad.winfo_children()):
            if not isinstance(row, tk.Frame):
                continue
            if id(row) in base or row is bar:
                continue
            for inner in row.winfo_children():
                widgets = inner.winfo_children() if isinstance(inner, tk.Frame) else [inner]
                for w in widgets:
                    if not isinstance(w, tk.Button):
                        continue
                    try:
                        cmd = w.cget("command")
                        txt = str(w.cget("text"))
                        if not cmd or not txt.strip():
                            continue
                        items.append((w, txt, str(cmd),
                                      str(w.cget("bg")), str(w.cget("fg"))))
                    except Exception:
                        continue
            try:
                row.pack_forget()
            except Exception:
                pass
        return items

    # ─────────────────── построение панели ───────────────────
    def _rebuild(self):
        old = getattr(self, "nm_bar", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
            self.nm_bar = None

        items = _harvest(self)
        try:
            panel = self.row1.cget("bg")
        except Exception:
            panel = "#2A2A3C"

        bar = tk.Frame(self.pad, bg=panel, height=40,
                       highlightthickness=1, highlightbackground=_mix(panel, "#8899AA", .35))
        bar.pack(fill=tk.X, pady=(8, 0))
        bar.pack_propagate(False)
        self.nm_bar = bar
        self._nm_pairs = []

        for orig, txt, cmd, bg, fg in items:
            border = _mix(bg, "#000000", .22)
            b = tk.Label(bar, text=txt, bg=bg, fg=fg,
                         font=("Segoe UI", 9, "bold"),
                         padx=11, pady=6, bd=0, cursor="hand2",
                         highlightthickness=1, highlightbackground=border,
                         highlightcolor=border, anchor="center")
            b._nm_bg = bg
            b._nm_fg = fg
            b._nm_cmd = cmd
            b._nm_orig = orig

            def enter(e, w=b):
                try:
                    if str(w.cget("state")) != "disabled":
                        w.configure(bg=_mix(w._nm_bg, "#FFFFFF", .22))
                except Exception:
                    pass

            def leave(e, w=b):
                try:
                    w.configure(bg=w._nm_bg)
                except Exception:
                    pass

            def press(e, w=b):
                try:
                    if str(w.cget("state")) == "disabled":
                        return
                    w.configure(bg=_mix(w._nm_bg, "#000000", .16))
                except Exception:
                    pass

            def release(e, w=b):
                try:
                    if str(w.cget("state")) == "disabled":
                        return
                    w.configure(bg=_mix(w._nm_bg, "#FFFFFF", .22))
                    self.root.tk.call(w._nm_cmd)
                except Exception as ex:
                    try:
                        self.status_var.set("⚠ " + str(ex))
                    except Exception:
                        pass

            b.bind("<Enter>", enter)
            b.bind("<Leave>", leave)
            b.bind("<ButtonPress-1>", press)
            b.bind("<ButtonRelease-1>", release)
            self._nm_pairs.append((orig, b))

        _chip(self)
        bar.bind("<Configure>", lambda e: _schedule(self))
        _schedule(self)
        _sync(self)

    # ─────────────────── раскладка с переносом строк ───────────────────
    def _schedule(self):
        if getattr(self, "_nm_flow_job", None):
            return
        try:
            self._nm_flow_job = self.root.after_idle(lambda: _flow(self))
        except Exception:
            self._nm_flow_job = None

    def _flow(self):
        self._nm_flow_job = None
        bar = getattr(self, "nm_bar", None)
        if bar is None:
            return
        try:
            if not bar.winfo_exists():
                return
            W = bar.winfo_width()
            if W < 40:
                return
            x, y, rowh = PAD_X, PAD_Y, 0
            for _orig, b in self._nm_pairs:
                if not b.winfo_exists():
                    continue
                b.update_idletasks()
                w = max(48, b.winfo_reqwidth())
                h = max(26, b.winfo_reqheight())
                if x > PAD_X and x + w + PAD_X > W:
                    x = PAD_X
                    y += rowh + GAP_Y
                    rowh = 0
                b.place(x=x, y=y, width=w, height=h)
                x += w + GAP_X
                rowh = max(rowh, h)
            bar.configure(height=max(40, y + rowh + PAD_Y))
        except Exception:
            pass

    # ─────────────────── синхронизация текста и доступности с оригиналами ───────────────────
    def _sync(self):
        self._nm_sync_job = None
        try:
            for orig, b in getattr(self, "_nm_pairs", []):
                try:
                    if not (orig.winfo_exists() and b.winfo_exists()):
                        continue
                    t = str(orig.cget("text"))
                    if t and b.cget("text") != t:
                        b.configure(text=t)
                        _schedule(self)
                    st = str(orig.cget("state"))
                    want = "disabled" if st in ("disabled", "active") and st == "disabled" else "normal"
                    if str(b.cget("state")) != want:
                        b.configure(state=want,
                                    fg=b._nm_fg if want == "normal" else _mix(b._nm_fg, b._nm_bg, .55),
                                    cursor="hand2" if want == "normal" else "arrow")
                except Exception:
                    continue
        except Exception:
            pass
        try:
            self._nm_sync_job = self.root.after(350, lambda: _sync(self))
        except Exception:
            self._nm_sync_job = None

    # ─────────────────── подключение к жизненному циклу ───────────────────
    if hasattr(cls, "_nm_relayout"):
        _orig_relayout = cls._nm_relayout

        def _nm_relayout(self):
            bar = getattr(self, "nm_bar", None)
            if bar is not None:
                try:
                    bar.destroy()
                except Exception:
                    pass
                self.nm_bar = None
                self._nm_pairs = []
            _orig_relayout(self)
            _rebuild(self)
        cls._nm_relayout = _nm_relayout

    _orig_init = cls.__init__

    def __init__(self, root):
        self._nm_pairs = []
        self._nm_flow_job = None
        self._nm_sync_job = None
        self.nm_bar = None
        _orig_init(self, root)
        _rebuild(self)
    cls.__init__ = __init__

    _orig_close = cls.on_closing

    def on_closing(self):
        for job in ("_nm_sync_job", "_nm_flow_job"):
            j = getattr(self, job, None)
            if j:
                try:
                    self.root.after_cancel(j)
                except Exception:
                    pass
                setattr(self, job, None)
        return _orig_close(self)
    cls.on_closing = on_closing

    cls._nm_toolbar_rebuild = _rebuild
    cls._nm_toolbar_flow = _flow
    return cls