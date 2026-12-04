# nm_dock.py — постоянная панель действий в шапке графика + видимый скролл рельса
import math
import tkinter as tk
from tkinter import ttk


def _pal(app):
    try:
        import nm_view as V
        return V.gpal(app.theme)
    except Exception:
        dark = str(getattr(app, "theme", "light")).strip() in ("dark", "ocean", "forest")
        if dark:
            return dict(bg="#070C18", surface="#101B31", grid2="#1F3355",
                        text="#E8F0FF", muted="#8FA5C8", curve="#22D3EE",
                        chip="#0F1D33", ok="#4ADE80", ext="#FBBF24")
        return dict(bg="#FBFAF6", surface="#FFFFFF", grid2="#D6CDB6",
                    text="#20201A", muted="#5F5A48", curve="#0F766E",
                    chip="#FFFFFF", ok="#15803D", ext="#B45309")


def _mix(a, b, t):
    def rgb(h):
        h = str(h).lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) if len(h) == 6 else (150,) * 3
    t = max(0.0, min(1.0, t))
    ra, ga, ba = rgb(a)
    rb, gb, bb = rgb(b)
    q = lambda v: max(0, min(255, int(round(v))))
    return "#%02x%02x%02x" % (q(ra + (rb - ra) * t), q(ga + (gb - ga) * t), q(ba + (bb - ba) * t))


def _walk(w):
    try:
        kids = w.winfo_children()
    except Exception:
        return
    for k in kids:
        yield k
        yield from _walk(k)


def install(cls, *args, **kwargs):

    # ═══════════════ постоянная панель действий ═══════════════
    def _build_dock(self):
        P = _pal(self)
        try:
            header = self.coord_label.master
        except Exception:
            return
        old = getattr(self, "nm_dock", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
            self.nm_dock = None

        # освобождаем место: PNG/SVG переезжают в док
        for w in list(header.winfo_children()):
            try:
                t = str(w.cget("text"))
            except Exception:
                continue
            if any(k in t for k in ("SVG", "PNG")):
                try:
                    w.destroy()
                except Exception:
                    pass

        dock = tk.Frame(header, bg=P["surface"], height=30)
        dock.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 6))
        dock.pack_propagate(False)
        self.nm_dock = dock
        self._nm_dock_items = []

        def hint(text):
            try:
                self.status_var.set(text)
            except Exception:
                pass

        def act(label, tip, cmd, tone="ghost", width=None):
            bg = P["curve"] if tone == "main" else P["grid2"]
            fg = P["bg"] if tone == "main" else P["text"]
            b = tk.Label(dock, text=label, bg=bg, fg=fg, cursor="hand2",
                         font=("Segoe UI", 9, "bold"), padx=8, pady=4,
                         highlightthickness=1, highlightbackground=_mix(bg, P["text"], .25))
            if width:
                b.configure(width=width)
            b.bind("<Enter>", lambda e: (b.configure(bg=_mix(bg, P["text"], .2)), hint(tip)))
            b.bind("<Leave>", lambda e: (b.configure(bg=bg), hint("Готов")))
            b.bind("<ButtonPress-1>", lambda e: b.configure(bg=_mix(bg, "#000000", .2)))
            b.bind("<ButtonRelease-1>", lambda e: (b.configure(bg=_mix(bg, P["text"], .2)), cmd()))
            self._nm_dock_items.append(b)
            return b

        def fit():
            if hasattr(self, "_nm_fit"):
                self._nm_fit()
            if hasattr(self, "_nm_schedule"):
                self._nm_schedule()

        def zoom(k):
            if hasattr(self, "_nm_zoom_btn"):
                self._nm_zoom_btn(k)

        def popup(attr, fallback=None):
            fn = getattr(self, attr, None)
            if callable(fn):
                fn()
            elif fallback and callable(getattr(self, fallback, None)):
                getattr(self, fallback)()
            else:
                hint("Модуль не подключён: " + attr)

        act("⤢", "Вписать график в интервал [a,b]", fit, "main")
        act("−", "Отдалить", lambda: zoom(1.25))
        act("+", "Приблизить", lambda: zoom(0.8))
        act("⧉", "График в отдельном окне (Ctrl+G)", lambda: popup("nm_toggle_window"))
        act("🎯", "Корни и точность — все корни, кратность (Ctrl+I)",
            lambda: popup("open_phase_c", "open_roots"))
        act("📐", "Устойчивость — обусловленность, порядок сходимости",
            lambda: popup("open_cond", "open_phase_c"))
        act("🧪", "Тестирование — отметьте, что работает (Ctrl+T)",
            lambda: popup("open_tester"))
        act("🖼", "Сохранить график в PNG", lambda: popup("save_graph_png"))
        act("🎨", "Сохранить график в SVG", lambda: popup("export_svg"))

        # живые ползунки — всегда на виду, не в прокрутке
        v = getattr(self, "nm_v", None)
        if v:
            for key, name, lo, hi, res in (("lw", "толщина", 1.0, 6.0, .2),
                                           ("glow", "свечение", 0, 8, 1),
                                           ("dens", "плотность", .3, 2.5, .1)):
                if key not in v:
                    continue
                box = tk.Frame(dock, bg=P["surface"])
                tk.Label(box, text=name, bg=P["surface"], fg=P["muted"],
                         font=("Segoe UI", 7)).pack(side=tk.LEFT, padx=(6, 3))
                sc = tk.Scale(box, from_=lo, to=hi, resolution=res, orient="horizontal",
                              variable=v[key], showvalue=False, length=68, width=8,
                              bg=P["grid2"], troughcolor=P["bg"],
                              activebackground=P["curve"], highlightthickness=0,
                              bd=0, sliderrelief="flat", sliderlength=14,
                              command=lambda e: self._nm_schedule()
                              if hasattr(self, "_nm_schedule") else None)
                sc.pack(side=tk.LEFT)
                sc.bind("<Enter>", lambda e, n=name: hint("Ползунок: " + n))
                sc.bind("<Leave>", lambda e: hint("Готов"))
                self._nm_dock_items.append(box)

        header.bind("<Configure>", lambda e: _flow_dock(self), add="+")
        _flow_dock(self)

    def _flow_dock(self):
        d = getattr(self, "nm_dock", None)
        if d is None:
            return
        try:
            if not d.winfo_exists():
                return
            W = d.winfo_width()
            H = max(28, d.winfo_height())
            if W < 20:
                return
            x = 0
            for w in self._nm_dock_items:
                try:
                    if not w.winfo_exists():
                        continue
                    w.update_idletasks()
                    need = w.winfo_reqwidth() + 4
                    if x + need > W:
                        w.place_forget()
                        continue
                    w.place(x=x, y=max(0, (H - w.winfo_reqheight()) // 2))
                    x += need
                except Exception:
                    continue
        except Exception:
            pass

    # ═══════════════ рельс: видимый скролл + колесо везде ═══════════════
    def _fix_rail(self):
        P = _pal(self)
        rail = getattr(self, "nm_rail", None)
        if rail is None:
            return
        cv = getattr(rail, "cv", None)
        sb = getattr(rail, "sb", None)
        if cv is None:
            return

        def wheel(e):
            try:
                d = -2 if (getattr(e, "delta", 0) > 0 or e.num == 4) else 2
                cv.yview_scroll(d, "units")
            except Exception:
                pass
            return "break"

        targets = [rail, cv] + list(_walk(rail))
        for w in targets:
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                try:
                    w.bind(seq, wheel, add="+")
                except Exception:
                    pass

        if sb is not None:
            try:
                sb.configure(width=14, bg=P["surface"])
                sb.pal = dict(getattr(sb, "pal", {}))
                sb.pal.update({"surface": P["surface"], "grid2": P["grid2"],
                               "curve": P["curve"], "bg": P["bg"]})
                base_paint = sb.paint

                def paint2():
                    base_paint()
                    try:
                        h = sb.winfo_height()
                        w = 14
                        if sb.a > 0.002:
                            sb.create_polygon(w / 2, 3, w - 3, 10, 3, 10,
                                              fill=P["curve"], outline="")
                        if sb.b < 0.998:
                            sb.create_polygon(w / 2, h - 3, w - 3, h - 10, 3, h - 10,
                                              fill=P["curve"], outline="")
                    except Exception:
                        pass
                sb.paint = paint2
                sb.paint()
            except Exception:
                pass

        try:
            cv.update_idletasks()
            cv.configure(scrollregion=cv.bbox("all"))
        except Exception:
            pass

    # ═══════════════ компактнее панель кнопок ═══════════════
    def _compact(self):
        for _orig, chip in getattr(self, "_nm_pairs", []):
            try:
                chip.configure(pady=4, padx=9, font=("Segoe UI", 8, "bold"))
            except Exception:
                pass
        if hasattr(self, "_nm_toolbar_flow"):
            try:
                self._nm_toolbar_flow()
            except Exception:
                pass

    def _apply(self):
        try:
            _compact(self)
        except Exception:
            pass
        try:
            _build_dock(self)
        except Exception:
            pass
        try:
            _fix_rail(self)
        except Exception:
            pass

    if hasattr(cls, "_nm_relayout"):
        _prev_relayout = cls._nm_relayout

        def _nm_relayout(self):
            _prev_relayout(self)
            _apply(self)
        cls._nm_relayout = _nm_relayout

    _orig_init = cls.__init__

    def __init__(self, root):
        _orig_init(self, root)
        _apply(self)
        try:
            self.root.after(400, lambda: _apply(self))
        except Exception:
            pass
    cls.__init__ = __init__

    cls._nm_dock_rebuild = _apply
    return cls