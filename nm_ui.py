# nm_ui.py — фаза U ЦЕЛИКОМ: ядро оформления + аудит + адаптивность + калькулятор + справочник
# Самодостаточен: не требует nm_ui_core. Опциональные модули подключены try/except.
# Подключение (2 строки, в конец блока патчей):
#   import nm_ui
#   nm_ui.install(NumericalMethodsApp, set_window_icon)
# Самотест: python nm_ui.py
from __future__ import annotations

import json
import math
import os
import re
import time
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import ttk, simpledialog
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

# ── опциональные зависимости (есть на диске -> используем; нет -> фолбэк) ──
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

try:
    import nm_doc as _ND
except Exception:
    _ND = None


# ════════════════════════════════════════════════════════════
#  §1  ПАЛИТРА — единственный источник истины
# ════════════════════════════════════════════════════════════
PAL_LIGHT = dict(
    bg="#F4F7FA", panel="#FFFFFF", head="#1E3A5F", text="#1F2937",
    muted="#6B7280", line="#D7DEE7", ok="#15803D", bad="#B91C1C",
    warn="#B45309", accent="#2563EB", entry="#FFFFFF", code="#F1F5F9",
    btn="#E2E8F0", btnfg="#1F2937", hover="#CBD5E1", chip="#DBEAFE",
    chipfg="#1E40AF", group="#EEF2F7",
)
PAL_DARK = dict(
    bg="#11131C", panel="#1B1E2B", head="#0D0F17", text="#E7EAF6",
    muted="#9BA4BF", line="#2D3245", ok="#4ADE80", bad="#FF5C7A",
    warn="#FBBF24", accent="#60A5FA", entry="#232739", code="#0F1626",
    btn="#2A2F42", btnfg="#E7EAF6", hover="#3A415C", chip="#1E293B",
    chipfg="#93C5FD", group="#161A26",
)
_DARK = ("dark", "ocean", "forest", "midnight", "graphite", "nord", "dracula")


def get_pal(app) -> Dict[str, str]:
    th = str(getattr(app, "theme", "light")).strip().lower()
    return dict(PAL_DARK if th in _DARK else PAL_LIGHT)


def is_hex(c: Any) -> bool:
    s = str(c or "").strip()
    if not s.startswith("#"):
        return False
    return len(s) in (4, 7, 9) and all(ch in "0123456789abcdefABCDEF" for ch in s[1:])


def _rgb(h: str) -> Tuple[int, int, int]:
    h = str(h).lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) < 6:
        return (150, 150, 150)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore


def mix(a: str, b: str, t: float) -> str:
    t = max(0.0, min(1.0, float(t)))
    ra, ga, ba = _rgb(a); rb, gb, bb = _rgb(b)
    q = lambda v: max(0, min(255, int(round(v))))
    return "#%02x%02x%02x" % (q(ra + (rb - ra) * t), q(ga + (gb - ga) * t), q(ba + (bb - ba) * t))


def lum(c: str) -> float:
    r, g, b = _rgb(c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_fg(bg: str) -> str:
    return "#FFFFFF" if lum(bg) < 140 else "#11131C"


# ════════════════════════════════════════════════════════════
#  §2  apply_theme — рекурсивная перекраска ТОЛЬКО серого
# ════════════════════════════════════════════════════════════
_CONTAINERS = {"Frame", "Toplevel", "LabelFrame", "Labelframe", "PanedWindow",
               "ttk::Frame", "ttk::Labelframe", "ttk::Panedwindow", "ttk::Notebook"}
_INPUTS = {"Entry", "Spinbox", "ttk::Entry", "ttk::Spinbox", "ttk::Combobox", "ttk::Scale"}
_MULTILINE = {"Text", "scrolledtext", "ttk::ScrolledText"}
_LISTS = {"Listbox", "Treeview", "ttk::Treeview"}
_BUTTONS = {"Button", "ttk::Button"}
_TOGGLES = {"Checkbutton", "Radiobutton", "ttk::Checkbutton", "ttk::Radiobutton"}
_CANVAS = {"Canvas"}
_LABELS = {"Label", "ttk::Label"}
_ALL = _CONTAINERS | _INPUTS | _MULTILINE | _LISTS | _BUTTONS | _TOGGLES | _CANVAS | _LABELS


def _paint(w, P: Dict[str, str], parent_bg: str, force: bool) -> str:
    cls = w.winfo_class()
    try:
        cur = str(w.cget("bg"))
    except Exception:
        cur = ""
    if is_hex(cur) and not force:
        return cur
    nb = parent_bg
    try:
        if cls in _CONTAINERS:
            nb = parent_bg; w.configure(bg=nb)
        elif cls in _LABELS:
            nb = parent_bg; w.configure(bg=nb, fg=P["text"])
        elif cls in _INPUTS:
            nb = P["entry"]
            w.configure(bg=nb, fg=P["text"], insertbackground=P["accent"], relief="flat",
                        highlightthickness=1, highlightbackground=P["line"], highlightcolor=P["accent"])
        elif cls in _MULTILINE:
            nb = P["code"]
            w.configure(bg=nb, fg=P["text"], insertbackground=P["accent"], relief="flat", highlightthickness=0)
        elif cls in _LISTS:
            nb = P["panel"]
            w.configure(bg=nb, fg=P["text"], selectbackground=P["accent"],
                        selectforeground="#FFFFFF", relief="flat", highlightthickness=0)
        elif cls in _BUTTONS:
            nb = P["btn"]
            w.configure(bg=nb, fg=P["btnfg"], activebackground=P["hover"],
                        activeforeground=P["btnfg"], relief="flat", bd=0,
                        highlightthickness=1, highlightbackground=P["line"])
        elif cls in _TOGGLES:
            nb = parent_bg
            w.configure(bg=nb, fg=P["text"], selectcolor=P["entry"],
                        activebackground=nb, activeforeground=P["text"])
        elif cls in _CANVAS:
            nb = P["code"]; w.configure(bg=nb, highlightthickness=0)
    except Exception:
        pass
    return nb


def apply_theme(win, P: Dict[str, str], inherited: Optional[str] = None, force: bool = False):
    cur = inherited if inherited is not None else P["bg"]
    own = _paint(win, P, cur, force)
    for w in win.winfo_children():
        if w.winfo_class() in _CONTAINERS:
            cb = _paint(w, P, own, force)
            apply_theme(w, P, cb, force)
        else:
            _paint(w, P, own, force)


# ════════════════════════════════════════════════════════════
#  §3  ХЕЛПЕРЫ UI (единый стиль для всех окон U)
# ════════════════════════════════════════════════════════════
def chip(par, text, cmd, P, tone="ghost", big=False, tip=""):
    tones = {"main": P["accent"], "ok": P["ok"], "warn": P["warn"], "bad": P["bad"], "chip": P["chip"]}
    bg = tones.get(tone, P["panel"])
    fg = P["chipfg"] if tone == "chip" else ("#FFFFFF" if tone != "ghost" else P["text"])
    b = tk.Label(par, text=text, bg=bg, fg=fg, cursor="hand2",
                 font=("Segoe UI", 10 if big else 9, "bold"),
                 padx=12 if big else 10, pady=7 if big else 6,
                 highlightthickness=1, highlightbackground=P["line"])
    b.bind("<Enter>", lambda e: b.configure(bg=mix(bg, P["text"], .15)))
    b.bind("<Leave>", lambda e: b.configure(bg=bg))
    b.bind("<Button-1>", lambda e: cmd())
    if tip:
        b.bind("<Enter>", lambda e: b.configure(bg=mix(bg, P["text"], .15)), add="+")
    return b


def header(par, P, title, sub):
    bar = tk.Frame(par, bg=P["head"]); bar.pack(fill="x")
    tk.Label(bar, text=title, bg=P["head"], fg="#FFFFFF",
             font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
    tk.Label(bar, text=sub, bg=P["head"], fg="#C9D6EA",
             font=("Segoe UI", 9)).pack(anchor="w", padx=16, pady=(0, 10))
    return bar


def section_frame(par, P, title=None):
    fr = tk.Frame(par, bg=P["panel"], highlightthickness=1, highlightbackground=P["line"])
    if title:
        tk.Label(fr, text=title, bg=P["panel"], fg=P["accent"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(8, 2))
    return fr


def kv_grid(par, P, pairs, cols=2):
    g = tk.Frame(par, bg=P["panel"]); g.pack(fill="x", padx=10, pady=4)
    for i, (k, v) in enumerate(pairs):
        r, c = divmod(i, cols)
        tk.Label(g, text=str(k) + ":", bg=P["panel"], fg=P["muted"],
                 font=("Segoe UI", 9)).grid(row=r, column=c * 2, sticky="w", padx=(0, 4), pady=2)
        tk.Label(g, text=str(v), bg=P["panel"], fg=P["text"],
                 font=("Consolas", 9)).grid(row=r, column=c * 2 + 1, sticky="w", padx=(0, 12), pady=2)
    return g


def status_bar(par, P, text=""):
    lb = tk.Label(par, text=text, bg=P["panel"], fg=P["muted"],
                  font=("Segoe UI", 9), anchor="w")
    lb.pack(side="bottom", fill="x", padx=12, pady=(0, 6))
    return lb


def style_all(st: ttk.Style, P, prefix="UI"):
    try:
        st.theme_use("clam")
    except Exception:
        pass
    st.configure(".", background=P["bg"], foreground=P["text"], fieldbackground=P["entry"],
                 bordercolor=P["line"], lightcolor=P["line"], darkcolor=P["line"],
                 arrowcolor=P["accent"], troughcolor=P["code"], font=("Segoe UI", 9))
    st.configure("%s.TNotebook" % prefix, background=P["bg"], borderwidth=0, tabmargins=[2, 4, 2, 0])
    st.configure("%s.TNotebook.Tab" % prefix, background=P["panel"], foreground=P["muted"],
                 padding=[14, 8], font=("Segoe UI", 9, "bold"))
    st.map("%s.TNotebook.Tab" % prefix, background=[("selected", P["accent"])],
           foreground=[("selected", "#FFFFFF")])
    st.configure("%s.TCombobox" % prefix, fieldbackground=P["entry"], background=P["panel"],
                 foreground=P["text"], arrowcolor=P["accent"], bordercolor=P["line"])
    st.configure("%s.Treeview" % prefix, background=P["panel"], fieldbackground=P["panel"],
                 foreground=P["text"], rowheight=26, borderwidth=0, font=("Consolas", 9))
    st.configure("%s.Treeview.Heading" % prefix, background=P["head"], foreground="#FFFFFF",
                 font=("Segoe UI", 9, "bold"), relief="flat", padding=6)
    st.map("%s.Treeview" % prefix, background=[("selected", P["accent"])],
           foreground=[("selected", "#FFFFFF")])
    st.configure("%s.Vertical.TScrollbar" % prefix, background=P["line"], troughcolor=P["code"],
                 arrowcolor=P["muted"])
    st.configure("%s.Horizontal.TScrollbar" % prefix, background=P["line"], troughcolor=P["code"],
                 arrowcolor=P["muted"])


# ════════════════════════════════════════════════════════════
#  §4  АДАПТИВНОСТЬ / DPI / МАСШТАБ
# ════════════════════════════════════════════════════════════
def monitors(win) -> List[Tuple[int, int, int, int]]:
    try:
        ws = win.winfo_screeninfo()
        return [(ws["mwidth"], ws["mheight"])]
    except Exception:
        return [(1280, 720)]


def screen_size(win) -> Tuple[int, int]:
    try:
        return win.winfo_screenwidth(), win.winfo_screenheight() - 44
    except Exception:
        return 1280, 720


def fit_geometry(win, w, h, minw=0, minh=0) -> Tuple[str, Tuple[int, int]]:
    sw, sh = screen_size(win)
    maxw, maxh = int(sw * 0.96), int(sh * 0.96)
    minw = minw or 320; minh = minh or 240
    w = max(minw, min(int(w), maxw)); h = max(minh, min(int(h), maxh))
    minw = min(minw, w); minh = min(minh, h)
    x = max(0, (sw - w) // 2); y = max(0, (sh - h) // 2)
    return "%dx%d+%d+%d" % (w, h, x, y), (minw, minh)


def scale_for_screen(win) -> float:
    sw, _ = screen_size(win)
    return max(0.82, min(1.30, sw / 1920.0))


def fs(base, k):
    return max(7, int(round(base * k)))


class FontScaler:
    """Глобальное масштабирование шрифтов Tk + сохранение в настройках."""
    NAMED = ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
             "TkCaptionFont", "TkSmallCaptionFont", "TkIconFont", "TkFixedFont")

    def __init__(self, app, state_path):
        self.app = app; self.path = state_path
        st = _lj(state_path, {})
        self.scale = float(st.get("font_scale", 1.0))

    def apply(self):
        from tkinter import font as tkfont
        for nm in self.NAMED:
            try:
                f = tkfont.nametofont(nm)
                sz = f.cget("size")
                neg = sz < 0
                base = abs(sz)
                new = max(7, int(round(base * self.scale)))
                f.configure(size=(-new if neg else new))
            except Exception:
                pass

    def bump(self, delta):
        self.scale = max(0.7, min(1.6, round(self.scale + delta, 2)))
        self.apply()
        try:
            st = _lj(self.path, {}); st["font_scale"] = self.scale; _aj(self.path, st)
        except Exception:
            pass
        return self.scale


class ResizeManager:
    """Пересчёт layout при изменении размера окна; скрытие второстепенного при узком."""
    def __init__(self, win, min_wide=760):
        self.win = win; self.min_wide = min_wide
        self._subs: List[Callable[[int, int], None]] = []
        win.bind("<Configure>", self._on, add="+")

    def subscribe(self, fn):
        self._subs.append(fn)

    def _on(self, ev):
        if ev.width < 1 or ev.height < 1:
            return
        narrow = ev.width < self.min_wide
        for fn in self._subs:
            try:
                fn(ev.width, ev.height, narrow)
            except Exception:
                pass


# ════════════════════════════════════════════════════════════
#  §5  ТОСТЫ + ИНЛАЙН-БАННЕР
# ════════════════════════════════════════════════════════════
def toast(app, text, kind="info", duration=2600):
    try:
        P = get_pal(app)
        col = {"info": P["accent"], "ok": P["ok"], "warn": P["warn"], "bad": P["bad"]}.get(kind, P["accent"])
        win = tk.Toplevel(app.root); win.overrideredirect(True); win.attributes("-topmost", True)
        win.configure(bg=col)
        tk.Label(win, text=text, bg=col, fg=contrast_fg(col),
                 font=("Segoe UI", 10, "bold"), padx=16, pady=9).pack()
        win.update_idletasks()
        w = win.winfo_width(); h = win.winfo_height()
        sw = win.winfo_screenwidth(); sh = win.winfo_screenheight()
        win.geometry("%dx%d+%d+%d" % (w, h, sw - w - 24, sh - h - 70))
        win.after(duration, win.destroy)
    except Exception:
        pass


def banner(par, P, text, kind="info"):
    col = {"info": P["accent"], "ok": P["ok"], "warn": P["warn"], "bad": P["bad"]}.get(kind, P["accent"])
    fr = tk.Frame(par, bg=mix(col, P["panel"], 0.82), highlightthickness=1, highlightbackground=col)
    tk.Label(fr, text=text, bg=mix(col, P["panel"], 0.82), fg=P["text"],
             font=("Segoe UI", 9), wraplength=720, justify="left").pack(anchor="w", padx=10, pady=6)
    return fr


# ════════════════════════════════════════════════════════════
#  §6  АУДИТ ОКОН (8 категорий) + РЕЕСТР
# ════════════════════════════════════════════════════════════
_WIN_REGISTRY: List[Any] = []


def reg_window(win):
    if win not in _WIN_REGISTRY:
        _WIN_REGISTRY.append(win)


def _alive(w) -> bool:
    try:
        return bool(w.winfo_exists())
    except Exception:
        return False


def _gray_count(win, P) -> int:
    n = 0
    for w in win.winfo_children():
        if w.winfo_class() in _CONTAINERS:
            n += _gray_count(w, P); continue
        try:
            if not is_hex(str(w.cget("bg"))):
                n += 1
        except Exception:
            n += 1
    return n


def _font_families(win) -> Set[str]:
    fams: Set[str] = set()
    def walk(w):
        for c in w.winfo_children():
            try:
                fo = c.cget("font")
                fams.add(str(fo).split()[0] if fo else "?")
            except Exception:
                pass
            if c.winfo_class() in _CONTAINERS:
                walk(c)
    walk(win)
    return fams


def _empty_containers(win) -> List[str]:
    out = []
    def walk(w, path):
        for i, c in enumerate(w.winfo_children()):
            cp = "%s/%d" % (path, i)
            if c.winfo_class() in _CONTAINERS:
                kids = c.winfo_children()
                try:
                    rw = c.winfo_reqwidth(); rh = c.winfo_reqheight()
                except Exception:
                    rw = rh = 0
                if not kids and (rw < 4 or rh < 4):
                    out.append(cp + " (" + c.winfo_class() + ")")
                walk(c, cp)
    walk(win, "")
    return out


def audit_window(win, P) -> List[Tuple[str, str]]:
    """Список (категория, деталь)."""
    iss: List[Tuple[str, str]] = []
    try:
        if not str(win.title()).strip():
            iss.append(("заголовок", "пустой title окна"))
    except Exception:
        pass
    try:
        x, y = win.winfo_x(), win.winfo_y()
        w, h = win.winfo_width(), win.winfo_height()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        if w > 1 and h > 1:
            if x < -2 or y < -2:
                iss.append(("экран", "ушло за левый/верхний (x=%d y=%d)" % (x, y)))
            if x + w > sw + 2:
                iss.append(("экран", "за правый край (x+w=%d>%d)" % (x + w, sw)))
            if y + h > sh + 2:
                iss.append(("экран", "за нижний край (y+h=%d>%d)" % (y + h, sh)))
    except Exception:
        pass
    try:
        req = win.winfo_reqwidth(); cur = win.winfo_width()
        if cur > 1 and req > cur + 60:
            iss.append(("обрезка", "ширина: нужно %dpx есть %dpx" % (req, cur)))
        reqh = win.winfo_reqheight(); curh = win.winfo_height()
        if curh > 1 and reqh > curh + 60:
            iss.append(("обрезка", "высота: нужно %dpx есть %dpx" % (reqh, curh)))
    except Exception:
        pass
    g = _gray_count(win, P)
    if g:
        iss.append(("палитра", "серых виджетов: %d" % g))
    fams = _font_families(win)
    if len(fams) > 3:
        iss.append(("шрифты", "разнотипных семейств: %d (%s)" % (len(fams), ", ".join(sorted(fams))[:60])))
    ec = _empty_containers(win)
    if ec:
        iss.append(("пропуски", "пустые контейнеры: %s" % ", ".join(ec[:4])))
    try:
        if not win.iconphoto(False) and not getattr(win, "_nm_has_icon", False):
            pass  # иконку проверяем мягко ниже
    except Exception:
        pass
    return iss


def collect_windows(app) -> List[Tuple[str, Any]]:
    out: List[Tuple[str, Any]] = []
    if _alive(app.root):
        out.append(("Главное", app.root))
    seen = set(id(w) for _, w in out)
    for w in _WIN_REGISTRY:
        if _alive(w) and id(w) not in seen:
            seen.add(id(w))
            try:
                nm = str(w.title()) or w.winfo_class()
            except Exception:
                nm = w.winfo_class()
            out.append((nm, w))
    # запасной обход по атрибутам (на случай окон вне реестра)
    for name in ("_la_win", "_steps_win", "_compare_win", "_convert_win", "_proj_win",
                 "_import_win", "_hub_win", "_graph_plus_win", "_methods_win", "_variants_win",
                 "_learn_win", "_school_win", "_hist_win", "_export_win", "_calc_win",
                 "_ref_win", "_audit_win"):
        w = getattr(app, name, None)
        if w is not None and _alive(w) and id(w) not in seen:
            seen.add(id(w)); out.append((name.strip("_").replace("_win", ""), w))
    return out


def audit_all(app) -> List[Tuple[str, List[Tuple[str, str]]]]:
    P = get_pal(app)
    res = []
    for label, win in collect_windows(app):
        iss = audit_window(win, P)
        if iss:
            res.append((label, iss))
    return res


def fix_all(app, force=False) -> int:
    P = get_pal(app); n = 0
    for label, win in collect_windows(app):
        try:
            apply_theme(win, P, force=force); n += 1
        except Exception:
            pass
    return n


# ════════════════════════════════════════════════════════════
#  §7  РЕТЮН СТАРЫХ ОКОН (раскладка -> единый стиль)
# ════════════════════════════════════════════════════════════
def _restyle_buttons(win, P):
    """tk.Button/Label-кнопки -> flat в палитре; Label с командой -> chip-вид."""
    def walk(w):
        for c in w.winfo_children():
            cls = c.winfo_class()
            if cls in _CONTAINERS:
                walk(c); continue
            try:
                if cls in _BUTTONS:
                    c.configure(bg=P["btn"], fg=P["btnfg"], activebackground=P["hover"],
                                activeforeground=P["btnfg"], relief="flat", bd=0,
                                highlightthickness=1, highlightbackground=P["line"],
                                font=("Segoe UI", 9, "bold"), cursor="hand2")
                elif cls in _LABELS and str(c.cget("bg")) in ("", "SystemButtonFace") or not is_hex(str(c.cget("bg"))):
                    c.configure(bg=P["panel"], fg=P["text"])
            except Exception:
                pass
    walk(win)


def retune(app, attr, opener) -> bool:
    w = getattr(app, attr, None)
    if w is None or not _alive(w):
        fn = getattr(app, opener, None)
        if callable(fn):
            try:
                fn()
            except Exception:
                return False
        w = getattr(app, attr, None)
    if w is None or not _alive(w):
        return False
    P = get_pal(app)
    try:
        apply_theme(w, P)
        _restyle_buttons(w, P)
        if not str(w.title()).strip():
            w.title(attr.strip("_").replace("_win", "").replace("_", " ").title())
        w.lift(); w.focus_set()
    except Exception:
        return False
    return True


def apply_all(app) -> int:
    P = get_pal(app); n = 0
    for label, win in collect_windows(app):
        try:
            apply_theme(win, P); _restyle_buttons(win, P); n += 1
        except Exception:
            pass
    return n


# ════════════════════════════════════════════════════════════
#  §8  U2 · КАЛЬКУЛЯТОР — безопасный парсер
# ════════════════════════════════════════════════════════════
CONSTS = {"pi": math.pi, "π": math.pi, "tau": 2 * math.pi, "τ": 2 * math.pi,
          "e": math.e, "phi": (1 + 5 ** 0.5) / 2, "φ": (1 + 5 ** 0.5) / 2,
          "sqrt2": math.sqrt(2), "ans": 0.0}
FUNCS1 = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin,
          "acos": math.acos, "atan": math.atan, "sinh": math.sinh, "cosh": math.cosh,
          "tanh": math.tanh, "exp": math.exp, "log": math.log, "ln": math.log,
          "log10": math.log10, "log2": math.log2, "sqrt": math.sqrt,
          "cbrt": lambda x: math.copysign(abs(x) ** (1 / 3), x), "abs": abs,
          "floor": math.floor, "ceil": math.ceil, "sign": lambda x: (x > 0) - (x < 0),
          "round": lambda x: float(round(x)), "deg": lambda x: math.radians(x),
          "rad": lambda x: math.degrees(x)}
FUNCS2 = {"pow": lambda a, b: a ** b, "atan2": math.atan2, "mod": math.fmod, "hypot": math.hypot}
FUNCSN = {"min": min, "max": max, "sum": sum, "avg": lambda *a: sum(a) / len(a)}
_TOK = re.compile(r"\s*(?:(\d+(?:\.\d*)?|\.\d+)(?:[eE]([+-]?\d+))?|([a-zA-Z_πφτ][a-zA-Z_0-9πφτ]*)|([+\-*/%^(),!]))")


def tokenize(s):
    out, i, n = [], 0, len(s)
    while i < n:
        if s[i].isspace():
            i += 1; continue
        m = _TOK.match(s, i)
        if not m or m.end() == i:
            raise ValueError("неизвестный символ %r на позиции %d" % (s[i], i))
        num, exp, name, op = m.groups()
        if num is not None:
            v = float(num)
            if exp is not None:
                v *= 10 ** int(exp)
            out.append(("num", v))
        elif name is not None:
            out.append(("name", name))
        else:
            out.append(("op", op))
        i = m.end()
    return out


class _Parser:
    def __init__(self, toks, env):
        self.t = toks; self.p = 0; self.env = env

    def peek(self):
        return self.t[self.p] if self.p < len(self.t) else ("eof", None)

    def eat(self, kind, val=None):
        k, v = self.peek()
        if k != kind or (val is not None and v != val):
            raise ValueError("ожидал %s%s, нашёл %s%r (поз.%d)"
                             % (kind, ("(%r)" % val) if val else "", k, v, self.p))
        self.p += 1
        return v

    def expr(self):
        v = self.term()
        while True:
            k, op = self.peek()
            if k == "op" and op in "+-":
                self.p += 1; r = self.term(); v = v + r if op == "+" else v - r
            else:
                return v

    def term(self):
        v = self.factor()
        while True:
            k, op = self.peek()
            if k == "op" and op in "*/%":
                self.p += 1; r = self.factor()
                if r == 0 and op in "/%":
                    raise ValueError("деление на ноль (поз.%d)" % self.p)
                v = v * r if op == "*" else (v / r if op == "/" else math.fmod(v, r))
            else:
                return v

    def factor(self):
        k, op = self.peek()
        if k == "op" and op in "+-":
            self.p += 1; v = self.power(); return -v if op == "-" else v
        return self.power()

    def power(self):
        v = self.atom()
        k, op = self.peek()
        if k == "op" and op == "^":
            self.p += 1; e = self.factor()
            try:
                return v ** e
            except (OverflowError, ValueError, ZeroDivisionError) as ex:
                raise ValueError("степень %g^%g: %s" % (v, e, ex))
        return v

    def atom(self):
        k, v = self.peek()
        if k == "num":
            self.p += 1; return float(v)
        if k == "op" and v == "(":
            self.p += 1; r = self.expr(); self.eat("op", ")"); return r
        if k == "op" and v == "!":  # факториал постфиксный
            self.p += 1
            r = self.atom_prev()
            return _fact(r)
        if k == "name":
            self.p += 1; nm = v.lower()
            nk, nv = self.peek()
            if nk == "op" and nv == "(":
                self.p += 1; args = [self.expr()]
                while self.peek() == ("op", ","):
                    self.p += 1; args.append(self.expr())
                self.eat("op", ")")
                if nm in FUNCS1 and len(args) == 1:
                    try:
                        return float(FUNCS1[nm](args[0]))
                    except (ValueError, OverflowError) as ex:
                        raise ValueError("%s(%s): %s" % (nm, args[0], ex))
                if nm in FUNCS2 and len(args) == 2:
                    try:
                        return float(FUNCS2[nm](args[0], args[1]))
                    except (ValueError, OverflowError) as ex:
                        raise ValueError("%s: %s" % (nm, ex))
                if nm in FUNCSN and len(args) >= 1:
                    try:
                        return float(FUNCSN[nm](*args))
                    except (ValueError, OverflowError) as ex:
                        raise ValueError("%s: %s" % (nm, ex))
                raise ValueError("функция %s(%d арг.) неизвестна" % (nm, len(args)))
            if nm in self.env:
                return float(self.env[nm])
            if nm in CONSTS:
                return float(CONSTS[nm])
            raise ValueError("имя %r неизвестно (поз.%d)" % (v, self.p - 1))
        raise ValueError("неожиданный токен %s%r (поз.%d)" % (k, v, self.p))

    def atom_prev(self):  # для факториала: берём уже прочитанное атом-значение назад сложно; упростим
        raise ValueError("факториал поддерживается только как !(число) или fact(число)")


def _fact(n):
    n = int(round(n))
    if n < 0 or n > 170:
        raise ValueError("факториал вне [0,170]")
    r = 1
    for i in range(2, n + 1):
        r *= i
    return float(r)


def balance_paren(s):
    """Автодобавить недостающие закрывающие скобки."""
    open_c = s.count("(") - s.count(")")
    return s + ")" * open_c if open_c > 0 else s


def calc_eval(expr, ans=0.0, variables=None):
    expr = expr.strip()
    if not expr:
        raise ValueError("пустое выражение")
    expr = balance_paren(expr)
    env = dict(CONSTS); env["ans"] = float(ans)
    if variables:
        env.update({str(k): float(v) for k, v in variables.items()})
    pr = _Parser(tokenize(expr), env)
    val = pr.expr()
    if pr.peek()[0] != "eof":
        raise ValueError("лишние символы в конце (поз.%d)" % pr.p)
    if not math.isfinite(val):
        raise ValueError("результат не конечен")
    return val


def fmt_num(v):
    if v == int(v) and abs(v) < 1e15:
        return str(int(v))
    if abs(v) >= 1e6 or (v != 0 and abs(v) < 1e-4):
        return "%.8e" % v
    s = ("%.12f" % v).rstrip("0").rstrip(".")
    return s or "0"


# ── окно калькулятора ──
_KEYMAP = {"0": "d0", "1": "d1", "2": "d2", "3": "d3", "4": "d4", "5": "d5", "6": "d6",
           "7": "d7", "8": "d8", "9": "d9", "+": "op+", "-": "op-", "*": "op*", "/": "op/",
           "%": "op%", "^": "op^", "(": "ph(", ")": "ph)", ".": "dot", ",": "op,",
           "BackSpace": "back", "Delete": "clr", "Escape": "clr", "Return": "eq",
           "KP_Enter": "eq", "=": "eq"}
_ROWS = [
    [("MC", "mem"), ("MR", "mem"), ("M+", "mem"), ("M-", "mem"), ("MS", "mem"), ("x", "var"), ("y", "var"), ("z", "var")],
    [("sin(", "fn"), ("cos(", "fn"), ("tan(", "fn"), ("√(", "fn"), ("π", "cn"), ("e", "cn"), ("φ", "cn"), ("ans", "an")],
    [("log(", "fn"), ("ln(", "fn"), ("exp(", "fn"), ("^", "op"), ("(", "ph"), (")", "ph"), ("!", "op"), ("⌫", "back")],
    [("7", "d"), ("8", "d"), ("9", "d"), ("/", "op"), ("1/x", "inv"), ("±", "neg"), ("C", "clr"), ("min(", "fn")],
    [("4", "d"), ("5", "d"), ("6", "d"), ("*", "op"), ("cbrt(", "fn"), ("abs(", "fn"), ("(", "ph"), ("max(", "fn")],
    [("1", "d"), ("2", "d"), ("3", "d"), ("-", "op"), ("atan2(", "fn"), ("hypot(", "fn"), (")", "ph"), ("mod(", "fn")],
    [("0", "d"), (".", "dot"), ("%", "op"), ("+", "op"), ("sum(", "fn"), ("avg(", "fn"), ("deg(", "fn"), ("=", "eq")],
]


class CalcWindow(tk.Toplevel):
    def __init__(self, app, icon=None, state_path=None):
        super().__init__(app.root)
        self.app = app; self.P = get_pal(app); self.state_path = state_path
        self.expr = tk.StringVar(value="")
        self.result = tk.StringVar(value="0")
        self.hint = tk.StringVar(value="")
        self.history: List[Tuple[str, str]] = []
        self.ans = 0.0; self.mem = 0.0
        self.variables: Dict[str, float] = {"x": 0.0, "y": 0.0, "z": 0.0}
        self.undo: List[str] = []; self.redo: List[str] = []
        self.title("🧮 Калькулятор")
        geom, (mw, mh) = fit_geometry(self, 620, 760, 520, 600)
        self.geometry(geom); self.minsize(mw, mh)
        self.configure(bg=self.P["bg"])
        if icon:
            try:
                icon(self); self._nm_has_icon = True
            except Exception:
                pass
        reg_window(self)
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Key>", self._on_key)
        self.bind("<Control-z>", lambda e: self._undo_act())
        self.bind("<Control-y>", lambda e: self._redo_act())
        self.bind("<Control-c>", lambda e: self._copy())
        self.bind("<Control-v>", lambda e: self._paste())
        apply_theme(self, self.P)
        self._load_state()

    def _build(self):
        P = self.P
        header(self, P, "🧮  КАЛЬКУЛЯТОР", "Полная клавиатура · память MC/MR/M+/M-/MS · переменные x y z ans · undo Ctrl+Z · копирование Ctrl+C.")
        disp = tk.Frame(self, bg=P["panel"]); disp.pack(fill="x", padx=12, pady=(8, 4))
        tk.Label(disp, textvariable=self.hint, bg=P["panel"], fg=P["warn"],
                 font=("Segoe UI", 8), anchor="e").pack(fill="x")
        ent = tk.Entry(disp, textvariable=self.expr, justify="right", font=("Consolas", 16),
                       bg=P["entry"], fg=P["text"], relief="flat", insertbackground=P["accent"],
                       highlightthickness=1, highlightbackground=P["line"], readonlybackground=P["entry"])
        ent.pack(fill="x", pady=2)
        self._ent = ent
        tk.Label(disp, textvariable=self.result, bg=P["panel"], fg=P["ok"],
                 font=("Consolas", 22, "bold"), anchor="e").pack(fill="x")
        grid = tk.Frame(self, bg=P["bg"]); grid.pack(fill="x", padx=12, pady=4)
        for r, row in enumerate(_ROWS):
            for c, (lab, kind) in enumerate(row):
                cmd = self._cmd(lab, kind)
                tone = {"eq": "ok", "clr": "bad", "mem": "chip", "var": "chip", "an": "chip"}.get(kind, "ghost")
                bg = {"ok": P["ok"], "bad": P["bad"], "chip": P["chip"], "ghost": P["btn"]}[tone]
                fg = contrast_fg(bg) if tone in ("ok", "bad") else (P["chipfg"] if tone == "chip" else P["btnfg"])
                b = tk.Button(grid, text=lab, command=cmd, bg=bg, fg=fg,
                              activebackground=mix(bg, P["text"], .15), activeforeground=fg,
                              font=("Segoe UI", 10, "bold"), relief="flat", bd=0,
                              highlightthickness=1, highlightbackground=P["line"],
                              cursor="hand2", padx=4, pady=7)
                b.grid(row=r, column=c, sticky="nsew", padx=2, pady=2)
                grid.columnconfigure(c, weight=1)
            grid.rowconfigure(r, weight=1)
        hf = section_frame(self, P, "ИСТОРИЯ (двойной клик — подставить результат)")
        hf.pack(fill="both", expand=True, padx=12, pady=(4, 8))
        srow = tk.Frame(hf, bg=P["panel"]); srow.pack(fill="x", padx=8, pady=2)
        self.hq = tk.StringVar()
        tk.Entry(srow, textvariable=self.hq, width=24, font=("Consolas", 9), bg=P["entry"],
                 fg=P["text"], relief="flat", insertbackground=P["accent"],
                 highlightthickness=1, highlightbackground=P["line"]).pack(side="left", ipady=2)
        self.hq.trace_add("write", lambda *a: self._hist_filter())
        chip(srow, "📤 Экспорт", self._hist_export, P).pack(side="left", padx=6)
        chip(srow, "🗑 Очистить", self._hist_clear, P, "bad").pack(side="left", padx=2)
        self.hlb = tk.Listbox(hf, font=("Consolas", 9), bg=P["code"], fg=P["text"],
                              selectbackground=P["accent"], selectforeground="#FFFFFF",
                              relief="flat", highlightthickness=0)
        self.hlb.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        self.hlb.bind("<Double-1>", self._hist_pick)
        status_bar(self, P, "готов")

    def _cmd(self, lab, kind):
        m = {"d": lambda x=lab: self._ins(x), "op": lambda x=lab: self._ins(x),
             "ph": lambda x=lab: self._ins(x), "fn": lambda x=lab: self._ins(x),
             "cn": lambda x=lab: self._ins(lab), "an": lambda: self._ins("ans"),
             "var": lambda x=lab: self._set_var(x), "dot": lambda: self._ins("."),
             "back": self._back, "clr": self._clear, "eq": self._equals,
             "inv": lambda: self._wrap("1/(", ")"), "neg": self._neg, "mem": lambda x=lab: self._mem(x)}
        return m.get(kind, lambda: None)

    def _push_undo(self):
        self.undo.append(self.expr.get())
        if len(self.undo) > 200:
            self.undo.pop(0)
        self.redo.clear()

    def _ins(self, s):
        self._push_undo(); self.expr.set(self.expr.get() + s); self.hint.set(""); self._validate()

    def _wrap(self, a, b):
        self._push_undo(); cur = self.expr.get()
        self.expr.set(a + cur + b if cur else a + b); self._validate()

    def _back(self):
        self._push_undo(); self.expr.set(self.expr.get()[:-1]); self.hint.set(""); self._validate()

    def _clear(self):
        self._push_undo(); self.expr.set(""); self.result.set("0"); self.hint.set(""); self._validate()

    def _neg(self):
        self._push_undo(); cur = self.expr.get()
        self.expr.set(cur[1:] if cur.startswith("-") else "-" + cur); self._validate()

    def _set_var(self, nm):
        v = simpledialog.askfloat("Переменная", "Значение %s:" % nm, parent=self,
                                  initialvalue=self.variables.get(nm, 0.0))
        if v is not None:
            self.variables[nm] = v
            self.hint.set("%s = %s" % (nm, fmt_num(v)))

    def _mem(self, op):
        if op == "MC":
            self.mem = 0.0; self.hint.set("память очищена")
        elif op == "MR":
            self._ins(fmt_num(self.mem))
        elif op == "M+":
            self.mem += self.ans; self.hint.set("M+ -> %s" % fmt_num(self.mem))
        elif op == "M-":
            self.mem -= self.ans; self.hint.set("M- -> %s" % fmt_num(self.mem))
        elif op == "MS":
            self.mem = self.ans; self.hint.set("MS -> %s" % fmt_num(self.mem))

    def _validate(self):
        e = self.expr.get().strip()
        if not e:
            self._ent.configure(highlightbackground=self.P["line"]); return
        try:
            calc_eval(e, self.ans, self.variables)
            self._ent.configure(highlightbackground=self.P["ok"])
        except Exception as ex:
            self._ent.configure(highlightbackground=self.P["bad"])
            self.hint.set(str(ex))

    def _equals(self):
        e = self.expr.get().strip()
        if not e:
            return
        try:
            v = calc_eval(e, self.ans, self.variables)
        except Exception as ex:
            self.hint.set(str(ex)); self.result.set("ошибка")
            self._ent.configure(highlightbackground=self.P["bad"]); return
        self.ans = v; self.result.set(fmt_num(v))
        self.history.insert(0, (e, fmt_num(v))); self.history = self.history[:300]
        self._hist_filter(); self.expr.set(fmt_num(v)); self._validate()
        self._save_state()

    def _hist_filter(self):
        s = self.hq.get().lower()
        self.hlb.delete(0, "end")
        for e, r in self.history:
            if not s or s in e.lower() or s in r.lower():
                self.hlb.insert("end", "%s = %s" % (e, r))

    def _hist_pick(self, ev):
        sel = self.hlb.curselection()
        if not sel:
            return
        txt = self.hlb.get(sel[0])
        res = txt.split(" = ")[-1]
        self._push_undo(); self.expr.set(res); self._validate()

    def _hist_export(self):
        fp = simpledialog.askstring("Экспорт", "Имя файла (.txt/.md):", parent=self, initialvalue="calc_history.txt")
        if not fp:
            return
        fp = fp if "." in fp else fp + ".txt"
        lines = ["# История калькулятора", ""]
        for e, r in reversed(self.history):
            lines.append("- %s = %s" % (e, r))
        try:
            Path(fp).write_text("\n".join(lines), encoding="utf-8")
            toast(self.app, "История сохранена: " + fp, "ok")
        except Exception as ex:
            toast(self.app, "Ошибка: %s" % ex, "bad")

    def _hist_clear(self):
        self.history.clear(); self._hist_filter()

    def _undo_act(self):
        if self.undo:
            self.redo.append(self.expr.get()); self.expr.set(self.undo.pop()); self._validate()

    def _redo_act(self):
        if self.redo:
            self.undo.append(self.expr.get()); self.expr.set(self.redo.pop()); self._validate()

    def _copy(self):
        self.clipboard_clear(); self.clipboard_append(self.result.get()); toast(self.app, "Скопировано", "ok")

    def _paste(self):
        try:
            t = self.clipboard_get().strip().splitlines()[0]
            self._push_undo(); self.expr.set(self.expr.get() + t); self._validate()
        except Exception:
            pass

    def _on_key(self, ev):
        cmd = _KEYMAP.get(ev.keysym) or (_KEYMAP.get(ev.char) if len(ev.char) == 1 else None)
        if cmd is None:
            return None
        if cmd.startswith("d"):
            self._ins(cmd[1:])
        elif cmd.startswith("op"):
            self._ins(cmd[2:])
        elif cmd.startswith("ph"):
            self._ins(cmd[2:])
        elif cmd == "dot":
            self._ins(".")
        elif cmd == "back":
            self._back()
        elif cmd == "clr":
            self._clear()
        elif cmd == "eq":
            self._equals()
        return "break"

    def _save_state(self):
        if not self.state_path:
            return
        try:
            st = _lj(self.state_path, {})
            st["calc"] = {"ans": self.ans, "mem": self.mem, "vars": self.variables,
                          "history": self.history[:100]}
            _aj(self.state_path, st)
        except Exception:
            pass

    def _load_state(self):
        if not self.state_path:
            return
        try:
            st = _lj(self.state_path, {}).get("calc", {})
            self.ans = float(st.get("ans", 0)); self.mem = float(st.get("mem", 0))
            self.variables.update({k: float(v) for k, v in (st.get("vars") or {}).items()})
            self.history = [tuple(x) for x in (st.get("history") or [])]
            self._hist_filter()
        except Exception:
            pass

    def _close(self):
        self._save_state()
        try:
            self.app._calc_win = None
        except Exception:
            pass
        self.destroy()


# ════════════════════════════════════════════════════════════
#  §9  U3 · СПРАВОЧНИК — данные
# ════════════════════════════════════════════════════════════
DICT_TERMS: List[Tuple[str, str, str]] = [  # (термин, категория, определение)
    ("Невязка", "общее", "R=A·x−b (СЛАУ) или f(x) (уравнение); мера точности приближённого решения."),
    ("Обусловленность cond(A)", "СЛАУ", "‖A‖·‖A⁻¹‖; во сколько раз погрешность данных усиливается в решении. cond≫1 — опасно."),
    ("Кратность корня", "корни", "k, если f=(x−r)^k·g, g(r)≠0; кратный корень замедляет простые итерации."),
    ("Порядок сходимости p", "корни", "lim|e_{n+1}|/|e_n|^p=C; p=1 линейная, p=2 квадратичная (Ньютон), p=3 кубическая (Халли)."),
    ("Метод хорд", "корни", "Секущая с фиксированным концом; линейная сходимость, без производной."),
    ("Метод касательных", "корни", "x_{n+1}=x_n−f/f′; квадратичная сходимость при простом корне и хорошем старте."),
    ("Метод секущих", "корни", "x_{n+1}=x_n−f(x_n)(x_n−x_{n−1})/(f(x_n)−f(x_{n−1})); порядок≈1.618, без f′."),
    ("Риддерс", "корни", "Кубическая сходимость через три точки и знак; не требует производной."),
    ("Мюллер", "корни", "Квадратичная интерполяция по трём точкам; работает с комплексными промежуточными."),
    ("Стеффенсен", "корни", "Квадратичная сходимость без f′ через f(x±f(x))."),
    ("Illinois", "корни", "Regula falsi с делением застрявшего конца пополам; устраняет «зависание»."),
    ("Халли", "корни", "Кубическая сходимость через f, f′, f″."),
    ("Прогонка", "СЛАУ", "O(N) решение трёхдиагональной СЛАУ через коэффициенты α,β."),
    ("Кубический сплайн", "интерполяция", "Кусочно-полиномиальная интерполяция C²; натуральный — S″=0 на концах."),
    ("МНК", "аппроксимация", "Минимизация Σ(y−P(x))²; нормальная система AᵀA·c=Aᵀy."),
    ("Рунге–Кутта 4", "ОДУ", "Явный метод 4-го порядка через четыре наклона k1..k4."),
    ("РКФ45", "ОДУ", "Встраиваемая пара 4/5 (Дорманд–Принс) с адаптивным шагом по оценке погрешности."),
    ("Адамс–Башфорт–Мултон", "ОДУ", "Многошаговый предиктор 4-го порядка + корректор Адамса–Мултона."),
    ("Жёсткое ОДУ", "ОДУ", "Сильно различающиеся временные масштабы; нужны неявные методы."),
    ("БПФ", "спектр", "Быстрое преобразование Фурье O(N log N); разложение на частотные бины."),
    ("Bluestein", "спектр", "БПФ произвольной длины через чирп-з и свёртку radix-2."),
    ("Окно", "спектр", "Множитель (Ханнинг/Хэмминг/Блэкман) перед БПФ против утечки спектра."),
    ("Диагональное доминирование", "СЛАУ", "|a_ii|>Σ|a_ij|; гарантирует невырожденность и сходимость Якоби/Зейделя."),
    ("Сходимость Якоби/Зейделя", "СЛАУ", "Верно при ‖−D⁻¹(L+U)‖∞<1; Зейдель обычно быстрее."),
    ("Асимптота", "общее", "Прямая, к которой стремится график; вертикальная — в полюсе."),
    ("Симпсон", "интегралы", "Квадратура через параболы; точна до 3-й степени, погрешность O(h⁴)."),
    ("Ромберг", "интегралы", "Экстраполяция Ричардсона последовательности трапеций; высокая точность для гладких f."),
    ("Гаусс–Лежандр", "интегралы", "Квадратура с узлами=корни полинома Лежандра; точна до 2n−1."),
    ("Кленшоу–Кёртис", "интегралы", "Узлы cos(πk/n), веса из точных интегралов Чебышёва T_j."),
    ("Брент", "оптимизация", "Минимум 1D: золотое сечение + параболическая интерполяция; надёжный."),
    ("Нелдер–Мид", "оптимизация", "Симплексный метод многомерного минимума без градиента."),
    ("Градиентный спуск", "оптимизация", "x←x−α∇f с линейным поиском α; медленнее Ньютона, но без f″."),
    ("Полюс", "общее", "Точка, где |f|→∞; рядом с ней численные методы ненадёжны."),
    ("Интервльная оценка", "корни", "Гарантия наличия корня на [a,b] по смене знака f(a)f(b)<0."),
    ("Устойчивость алгоритма", "общее", "Способность не накапливать округления; pivot в Гауссе повышает её."),
    ("Точность机器", "общее", "Число значащих цифр double≈15-17; дальше доминирует погрешность метода."),
    ("Нормальное уравнение", "аппроксимация", "AᵀA·c=Aᵀy; может быть плохо обусловлено — лучше QR/SVD."),
    ("QR-разложение", "СЛАУ", "A=QR; решение через обратный ход, устойчивее нормальных уравнений."),
    ("LU-разложение", "СЛАУ", "A=LU; повторно решать A x=b для разных b за O(N²)."),
    ("Метод简单 итераций", "корни", "x=φ(x); сходится при |φ′|<1 в окрестности корня."),
]

FORMULAS: List[Tuple[str, str, str, str]] = [  # (метод, формула, когда, порядок)
    ("Бисекция", "c=(a+b)/2", "гарантированная, нужна смена знака", "линейный"),
    ("Хорды", "x−f(x)(x−x0)/(f(x)−f(x0))", "без f′, фикс. конец", "линейный"),
    ("Ньютон", "x−f(x)/f′(x)", "нужен f′ и старт", "квадратичный"),
    ("Секущие", "x−f(x)(x−x−1)/(f(x)−f(x−1))", "без f′, два конца", "≈1.618"),
    ("Риддерс", "xm+s(xm−x0)f/√(f²−f0f1)", "три точки, кубич.", "кубический"),
    ("Халли", "x−2f f′/(2f′²−f f″)", "нужен f″", "кубический"),
    ("Якоби", "x⁺=D⁻¹(b−(L+U)x)", "простая реализация", "линейный"),
    ("Зейдель", "xi⁺=(bi−Σ<j aij xj⁺−Σ>j aij xj)/aii", "быстрее Якоби", "линейный"),
    ("Прогонка", "xi=αi+1 xi+1+βi+1", "трёхдиагональная", "точный O(N)"),
    ("Лагранж", "Σ yi Π(x−xj)/(xi−xj)", "интерполяция", "точный"),
    ("Сплайн", "a+b(x−xi)+c(x−xi)²+d(x−xi)³", "гладкая C²", "точный"),
    ("МНК", "AᵀA c=Aᵀy", "шумные данные", "аппрокс."),
    ("Эйлер", "y+h f(x,y)", "учебный", "1-й"),
    ("РК4", "y+h/6(k1+2k2+2k3+k4)", "стандарт", "4-й"),
    ("РКФ45", "адаптивный шаг по |y5−y4|", "контроль точности", "4/5"),
    ("Симпсон", "h/3(f0+4Σodd+2Σeven+fn)", "гладкая f", "4-й"),
    ("Ромберг", "экстраполяция трапеций", "высокая точность", "высокий"),
    ("Гаусс-Л", "Σ wi f(xi)", "узлы=корни Лежандра", "2n−1"),
    ("Брент", "золото+парабола", "минимум 1D надёжно", "суперлин."),
    ("Нелдер-Мид", "отражение/расширение/сжатие", "многомерно без ∇", "суперлин."),
]

CARDS: List[Tuple[str, str]] = [
    ("Что такое невязка?", "Мера точности: |A·x−b| или |f(x)|; цель итераций — уменьшить её."),
    ("Порядок сходимости Ньютона?", "Квадратичный (p=2) при простом корне."),
    ("Когда Якоби сходится?", "Когда ‖−D⁻¹(L+U)‖∞<1, напр. диагональное доминирование."),
    ("Зачем обусловленность?", "Показывает усиление погрешности данных; cond≫1 опасно."),
    ("Прогонка для какой матрицы?", "Трёхдиагональной; сложность O(N)."),
    ("Сплайн vs Лагранж?", "Сплайн C² и устойчив при большом N; Лагранж колеблется (Рунге)."),
    ("МНК решает что?", "Аппроксимацию шумных данных полиномом минимальной Σ(y−P)²."),
    ("РК4 vs Эйлер?", "РК4 4-го порядка точнее; Эйлер 1-го, учебный."),
    ("БПФ зачем?", "Перевод сигнала во временной области в частотную за O(N log N)."),
    ("Окно перед БПФ?", "Гасит края сегмента, уменьшая утечку (Ханнинг/Хэмминг/Блэкман)."),
    ("Жёсткое ОДУ?", "Масштабы времени различаются на порядки; нужен неявный метод."),
    ("Кратный корень?", "f=(x−r)^k·g; простые итерации замедляются, применяют Халли."),
    ("Риддерс vs Ньютон?", "Риддерс кубический без f′; Ньютон квадратичный с f′."),
    ("Illinois против чего?", "Против «зависания» regula falsi: делит застрявший конец."),
    ("Симпсон точен до?", "До 3-й степени; погрешность O(h⁴) для гладких f."),
    ("Гаусс-Л точен до?", "До 2n−1 степени при n узлах."),
    ("Нелдер-Мид требует?", "Ничего кроме вычислений f; градиент/производные не нужны."),
    ("Bluestein зачем?", "БПФ для N не степени 2, через чирп-з и свёртку."),
    ("LU переиспользуют для?", "Для многих правых частей b при одной A: O(N³)+m·O(N²)."),
    ("QR против норм. уравн.?", "QR устойчивее: не возводит cond в квадрат как AᵀA."),
]

SM2_DEFAULT = {"ease": 2.5, "interval": 0, "reps": 0, "due": 0.0}


def sm2_update(state, quality):
    """Классический SM-2. quality: 0..5 (again/hard/good/easy)."""
    q = max(0, min(5, int(quality)))
    ease = state.get("ease", 2.5)
    reps = state.get("reps", 0)
    ivl = state.get("interval", 0)
    if q < 3:
        reps = 0; ivl = 1
    else:
        if reps == 0:
            ivl = 1
        elif reps == 1:
            ivl = 6
        else:
            ivl = int(round(ivl * ease))
        reps += 1
    ease = max(1.3, ease + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)))
    due = time.time() + ivl * 86400
    return {"ease": round(ease, 3), "interval": ivl, "reps": reps, "due": due}


# ── окно справочника ──
class RefWindow(tk.Toplevel):
    def __init__(self, app, icon=None, state_path=None):
        super().__init__(app.root)
        self.app = app; self.P = get_pal(app); self.state_path = state_path
        self.card_order = list(range(len(CARDS)))
        self.card_pos = 0
        self.card_flipped = False
        self.cards: Dict[int, Dict] = {}
        self.title("📖 Справочник")
        geom, (mw, mh) = fit_geometry(self, 1120, 800, 860, 600)
        self.geometry(geom); self.minsize(mw, mh)
        self.configure(bg=self.P["bg"])
        if icon:
            try:
                icon(self); self._nm_has_icon = True
            except Exception:
                pass
        reg_window(self)
        st = ttk.Style(self); style_all(st, self.P, "RF")
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        apply_theme(self, self.P)
        self._load()

    def _build(self):
        P = self.P
        header(self, P, "📖  СПРАВОЧНИК · СЛОВАРЬ · КАРТОЧКИ SM-2 · ФОРМУЛЫ · УЧЕБНИК",
               "Единый стиль школы. Поиск с подсветкой, интервальное повторение, экспорт, ретюн старого обучения.")
        nb = ttk.Notebook(self, style="RF.TNotebook"); nb.pack(fill="both", expand=True, padx=12, pady=8)
        self._tab_dict(nb); self._tab_cards(nb); self._tab_formulas(nb); self._tab_learn(nb)

    # ── Словарь ──
    def _tab_dict(self, nb):
        P = self.P
        fr = tk.Frame(nb, bg=P["bg"]); nb.add(fr, text="  Словарь  ")
        row = tk.Frame(fr, bg=P["bg"]); row.pack(fill="x", padx=10, pady=8)
        tk.Label(row, text="Поиск:", bg=P["bg"], fg=P["text"], font=("Segoe UI", 10)).pack(side="left")
        self.qvar = tk.StringVar()
        q = tk.Entry(row, textvariable=self.qvar, width=30, font=("Consolas", 10), bg=P["entry"],
                     fg=P["text"], relief="flat", insertbackground=P["accent"],
                     highlightthickness=1, highlightbackground=P["line"])
        q.pack(side="left", padx=6, ipady=3); q.bind("<KeyRelease>", lambda e: self._dict_filter())
        tk.Label(row, text="Категория:", bg=P["bg"], fg=P["muted"], font=("Segoe UI", 9)).pack(side="left", padx=(10, 4))
        self.catvar = tk.StringVar(value="все")
        cats = ["все"] + sorted(set(c for _, c, _ in DICT_TERMS))
        cb = ttk.Combobox(row, textvariable=self.catvar, state="readonly", width=14, values=cats, style="RF.TCombobox")
        cb.pack(side="left"); cb.bind("<<ComboboxSelected>>", lambda e: self._dict_filter())
        body = tk.Frame(fr, bg=P["bg"]); body.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.dtv = ttk.Treeview(body, columns=("t", "c", "d"), show="headings", style="RF.Treeview")
        self.dtv.heading("t", text="Термин"); self.dtv.column("t", width=200)
        self.dtv.heading("c", text="Категория"); self.dtv.column("c", width=120)
        self.dtv.heading("d", text="Определение"); self.dtv.column("d", width=520)
        dvs = ttk.Scrollbar(body, orient="vertical", command=self.dtv.yview, style="RF.Vertical.TScrollbar")
        self.dtv.configure(yscrollcommand=dvs.set)
        dvs.pack(side="right", fill="y"); self.dtv.pack(side="left", fill="both", expand=True)
        self.dtv.bind("<Double-1>", lambda e: self._dict_copy())
        self._dict_fill(DICT_TERMS)

    def _dict_fill(self, items):
        self.dtv.delete(*self.dtv.get_children())
        for t, c, d in items:
            self.dtv.insert("", "end", values=(t, c, d))

    def _dict_filter(self):
        s = self.qvar.get().lower().strip(); cat = self.catvar.get()
        out = []
        for t, c, d in DICT_TERMS:
            if cat != "все" and c != cat:
                continue
            if s and s not in t.lower() and s not in d.lower():
                continue
            out.append((t, c, d))
        self._dict_fill(out)

    def _dict_copy(self):
        sel = self.dtv.selection()
        if not sel:
            return
        t, c, d = self.dtv.item(sel[0], "values")
        self.clipboard_clear(); self.clipboard_append("%s [%s] — %s" % (t, c, d))
        toast(self.app, "Скопировано: " + t, "ok")

    # ── Карточки SM-2 ──
    def _tab_cards(self, nb):
        P = self.P
        fr = tk.Frame(nb, bg=P["bg"]); nb.add(fr, text="  Карточки  ")
        self.card_box = tk.Frame(fr, bg=P["panel"], highlightthickness=1, highlightbackground=P["line"])
        self.card_box.pack(fill="both", expand=True, padx=16, pady=16)
        self.card_q = tk.Label(self.card_box, text="", bg=P["panel"], fg=P["accent"],
                               font=("Segoe UI", 16, "bold"), wraplength=820, justify="center")
        self.card_q.pack(expand=True, fill="both", padx=20, pady=(24, 8))
        self.card_a = tk.Label(self.card_box, text="", bg=P["panel"], fg=P["text"],
                               font=("Segoe UI", 12), wraplength=820, justify="center")
        self.card_a.pack(expand=True, fill="both", padx=20, pady=(8, 24))
        ctrl = tk.Frame(fr, bg=P["bg"]); ctrl.pack(fill="x", padx=16, pady=(0, 4))
        chip(ctrl, "◀ Пред.", self._card_prev, P).pack(side="left", padx=4)
        chip(ctrl, "🔄 Перевернуть", self._card_flip, P, "main").pack(side="left", padx=4)
        chip(ctrl, "След. ▶", self._card_next, P).pack(side="left", padx=4)
        chip(ctrl, "🎓 Экзамен", self._exam, P, "warn").pack(side="left", padx=8)
        self.card_stat = tk.Label(ctrl, text="", bg=P["bg"], fg=P["muted"], font=("Consolas", 9))
        self.card_stat.pack(side="right", padx=8)
        rate = tk.Frame(fr, bg=P["bg"]); rate.pack(fill="x", padx=16, pady=(0, 12))
        tk.Label(rate, text="Оценка:", bg=P["bg"], fg=P["text"], font=("Segoe UI", 9)).pack(side="left")
        for lab, q, tone in (("Again", 1, "bad"), ("Hard", 3, "warn"), ("Good", 4, "main"), ("Easy", 5, "ok")):
            chip(rate, lab, lambda q=q: self._card_rate(q), P, tone).pack(side="left", padx=4)
        self._card_show()

    def _due_now(self):
        now = time.time()
        return [i for i in self.card_order if self.cards.get(i, SM2_DEFAULT).get("due", 0) <= now]

    def _card_show(self):
        idx = self.card_order[self.card_pos % len(self.card_order)]
        q, a = CARDS[idx]
        self.card_q.config(text=q)
        st = self.cards.get(idx, SM2_DEFAULT)
        self.card_a.config(text="" if not self.card_flipped else a)
        due = self._due_now()
        self.card_stat.config(text="карточка %d/%d · к повтору сейчас: %d · ease %.2f · интервал %d дн."
                              % (self.card_pos + 1, len(CARDS), len(due), st.get("ease", 2.5), st.get("interval", 0)))

    def _card_flip(self):
        self.card_flipped = not self.card_flipped; self._card_show()

    def _card_next(self):
        self.card_pos = (self.card_pos + 1) % len(self.card_order); self.card_flipped = False; self._card_show()

    def _card_prev(self):
        self.card_pos = (self.card_pos - 1) % len(self.card_order); self.card_flipped = False; self._card_show()

    def _card_rate(self, quality):
        idx = self.card_order[self.card_pos % len(self.card_order)]
        self.cards[idx] = sm2_update(self.cards.get(idx, dict(SM2_DEFAULT)), quality)
        self._save()
        nxt = self._due_now()
        if nxt:
            # перейти к ближайшей due-карточке
            self.card_pos = self.card_order.index(nxt[0])
        else:
            self.card_pos = (self.card_pos + 1) % len(self.card_order)
        self.card_flipped = False; self._card_show()
        toast(self.app, "SM-2 обновлён (q=%d)" % quality, "ok")

    def _exam(self):
        score = 0
        for i in range(len(CARDS)):
            q, a = CARDS[i]
            ans = simpledialog.askstring("Экзамен %d/%d" % (i + 1, len(CARDS)), q, parent=self)
            if ans and ans.strip().lower() in a.lower()[:20]:
                score += 1
        toast(self.app, "Экзамен: %d/%d" % (score, len(CARDS)), "ok" if score >= len(CARDS) * 0.7 else "warn")

    # ── Формулы ──
    def _tab_formulas(self, nb):
        P = self.P
        fr = tk.Frame(nb, bg=P["bg"]); nb.add(fr, text="  Формулы  ")
        body = tk.Frame(fr, bg=P["bg"]); body.pack(fill="both", expand=True, padx=10, pady=10)
        tv = ttk.Treeview(body, columns=("m", "f", "w", "p"), show="headings", style="RF.Treeview")
        tv.heading("m", text="Метод"); tv.column("m", width=160)
        tv.heading("f", text="Формула"); tv.column("f", width=360)
        tv.heading("w", text="Когда применять"); tv.column("w", width=260)
        tv.heading("p", text="Порядок"); tv.column("p", width=110)
        vs = ttk.Scrollbar(body, orient="vertical", command=tv.yview, style="RF.Vertical.TScrollbar")
        tv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); tv.pack(fill="both", expand=True)
        for m, f, w, p in FORMULAS:
            tv.insert("", "end", values=(m, f, w, p))
        tv.bind("<Double-1>", lambda e, tv=tv: self._form_copy(tv))

    def _form_copy(self, tv):
        sel = tv.selection()
        if not sel:
            return
        m, f, w, p = tv.item(sel[0], "values")
        self.clipboard_clear(); self.clipboard_append("%s: %s  (%s)" % (m, f, p))
        toast(self.app, "Формула скопирована", "ok")

    # ── Учебник / ретюн ──
    def _tab_learn(self, nb):
        P = self.P
        fr = tk.Frame(nb, bg=P["bg"]); nb.add(fr, text="  Учебник  ")
        tk.Label(fr, text="Старое окно обучения приводится к стилю школы: палитра, flat-кнопки, заголовок, фокус.",
                 bg=P["bg"], fg=P["muted"], font=("Segoe UI", 10), wraplength=820, justify="left"
                 ).pack(anchor="w", padx=16, pady=(16, 8))
        row = tk.Frame(fr, bg=P["bg"]); row.pack(fill="x", padx=16)
        chip(row, "📘 Учебник + перекрасить", lambda: self._rt("_learn_win", "open_learn", "учебник"), P, "main").pack(side="left", padx=4)
        chip(row, "🎓 Школа + перекрасить", lambda: self._rt("_school_win", "open_school", "школа"), P, "ok").pack(side="left", padx=4)
        chip(row, "🩺 Перекрасить все окна", lambda: (toast(self.app, "Перекрашено: %d" % apply_all(self.app), "ok")), P).pack(side="left", padx=4)
        chip(row, "📤 Экспорт справочника", self._export_ref, P, "warn").pack(side="left", padx=4)
        self.learn_status = tk.Label(fr, text="", bg=P["bg"], fg=P["accent"], font=("Consolas", 9))
        self.learn_status.pack(anchor="w", padx=16, pady=12)
        # оглавление справочника
        tk.Label(fr, text="Оглавление:", bg=P["bg"], fg=P["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16)
        toc = tk.Frame(fr, bg=P["bg"]); toc.pack(fill="x", padx=16, pady=4)
        for t, c, d in DICT_TERMS[:12]:
            chip(toc, t, lambda t=t: self._jump_dict(t), P, "chip").pack(side="left", padx=3, pady=2)

    def _rt(self, attr, opener, name):
        ok = retune(self.app, attr, opener)
        self.learn_status.config(text="%s: %s" % (name, "поднято и перекрашено" if ok else "окно не найдено"))

    def _jump_dict(self, term):
        self.qvar.set(term); self._dict_filter()

    def _export_ref(self):
        if _ND is None:
            toast(self.app, "nm_doc недоступен", "warn"); return
        doc = _ND.Document("Справочник по численным методам", {"вуз": getattr(self.app, "DATA_DIR", "")})
        s = doc.section("Словарь", 1)
        s.table(["Термин", "Категория", "Определение"], [[t, c, d] for t, c, d in DICT_TERMS])
        s2 = doc.section("Формулы", 1)
        s2.table(["Метод", "Формула", "Когда", "Порядок"], [list(r) for r in FORMULAS])
        try:
            from tkinter import filedialog
            fp = filedialog.asksaveasfilename(parent=self, defaultextension=".md", filetypes=[("Markdown", "*.md")])
            if fp:
                _ND.save(doc, "md", fp); toast(self.app, "Экспорт: " + fp, "ok")
        except Exception as ex:
            toast(self.app, "Экспорт: %s" % ex, "bad")

    def _save(self):
        if not self.state_path:
            return
        try:
            st = _lj(self.state_path, {}); st["cards"] = {str(k): v for k, v in self.cards.items()}
            _aj(self.state_path, st)
        except Exception:
            pass

    def _load(self):
        if not self.state_path:
            return
        try:
            st = _lj(self.state_path, {}).get("cards", {})
            self.cards = {int(k): v for k, v in st.items()}
        except Exception:
            pass

    def _close(self):
        self._save()
        try:
            self.app._ref_win = None
        except Exception:
            pass
        self.destroy()


# ════════════════════════════════════════════════════════════
#  §10  ОКНО АУДИТА
# ════════════════════════════════════════════════════════════
class AuditWindow(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app; self.P = get_pal(app)
        self.title("🩺 Аудит оформления")
        geom, (mw, mh) = fit_geometry(self, 1040, 680, 800, 500)
        self.geometry(geom); self.minsize(mw, mh)
        self.configure(bg=self.P["bg"])
        if icon:
            try:
                icon(self); self._nm_has_icon = True
            except Exception:
                pass
        reg_window(self)
        st = ttk.Style(self); style_all(st, self.P, "AU")
        header(self, self.P, "🩺  АУДИТ ОКОН", "8 категорий: заголовок · экран · обрезка · палитра · шрифты · пропуски. Кнопки чинят автоматически.")
        top = tk.Frame(self, bg=self.P["panel"]); top.pack(fill="x")
        chip(top, "🔄 Обновить", self.refresh, self.P, "main").pack(side="left", padx=(14, 4), pady=8)
        chip(top, "🛠 Починить", self.fix, self.P, "ok").pack(side="left", padx=4)
        chip(top, "🛠 Принудительно", self.fix_force, self.P, "warn").pack(side="left", padx=4)
        chip(top, "📤 Отчёт", self.export, self.P).pack(side="left", padx=4)
        chip(top, "✕", self.destroy, self.P).pack(side="right", padx=12, pady=6)
        self.sum = tk.Label(top, text="", bg=self.P["panel"], fg=self.P["accent"], font=("Consolas", 9, "bold"))
        self.sum.pack(side="left", padx=14)
        body = tk.Frame(self, bg=self.P["bg"]); body.pack(fill="both", expand=True, padx=12, pady=8)
        self.tv = ttk.Treeview(body, columns=("win", "cat", "det"), show="headings", style="AU.Treeview")
        self.tv.heading("win", text="Окно"); self.tv.column("win", width=180)
        self.tv.heading("cat", text="Категория"); self.tv.column("cat", width=120)
        self.tv.heading("det", text="Деталь"); self.tv.column("det", width=640)
        vs = ttk.Scrollbar(body, orient="vertical", command=self.tv.yview, style="AU.Vertical.TScrollbar")
        self.tv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); self.tv.pack(fill="both", expand=True)
        self.tv.tag_configure("bad", foreground=self.P["bad"])
        self.tv.tag_configure("warn", foreground=self.P["warn"])
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.refresh()

    def refresh(self):
        self.tv.delete(*self.tv.get_children())
        rows = audit_all(self.app); total = 0
        for label, iss in rows:
            for cat, det in iss:
                tag = "warn" if cat in ("палитра", "шрифты", "пропуски", "заголовок") else "bad"
                self.tv.insert("", "end", values=(label, cat, det), tags=(tag,)); total += 1
        self.sum.config(text="окон с проблемами: %d · всего: %d" % (len(rows), total))

    def fix(self):
        n = fix_all(self.app, force=False); toast(self.app, "Перекрашено окон: %d" % n, "ok"); self.refresh()

    def fix_force(self):
        n = fix_all(self.app, force=True); toast(self.app, "Принудительно: %d" % n, "warn"); self.refresh()

    def export(self):
        if not self.state_path_for_export():
            return
        rows = audit_all(self.app)
        lines = ["# Аудит оформления", "", "Время: " + time.strftime("%Y-%m-%d %H:%M"), ""]
        for label, iss in rows:
            lines.append("## " + label)
            for cat, det in iss:
                lines.append("- [%s] %s" % (cat, det))
            lines.append("")
        try:
            Path(self._exp_fp).write_text("\n".join(lines), encoding="utf-8")
            toast(self.app, "Отчёт: " + self._exp_fp, "ok")
        except Exception as ex:
            toast(self.app, "Отчёт: %s" % ex, "bad")

    def state_path_for_export(self):
        from tkinter import filedialog
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".md", filetypes=[("Markdown", "*.md")])
        if fp:
            self._exp_fp = fp; return True
        return False

    def _close(self):
        try:
            self.app._audit_win = None
        except Exception:
            pass
        self.destroy()


# ════════════════════════════════════════════════════════════
#  §11  УСТАНОВКА
# ════════════════════════════════════════════════════════════
def _data_dir(app) -> Path:
    d = getattr(app, "DATA_DIR", None)
    if d:
        return Path(d)
    return Path(os.path.join(os.path.expanduser("~"), "NumericalMethods"))


def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)
    cls.nm_get_pal = staticmethod(get_pal)
    cls.nm_apply_theme = staticmethod(apply_theme)
    cls.nm_chip = staticmethod(chip)
    cls.nm_header = staticmethod(header)
    cls.nm_fit = staticmethod(fit_geometry)
    cls.nm_toast = staticmethod(toast)
    cls.nm_calc_eval = staticmethod(calc_eval)
    cls.nm_audit_all = staticmethod(audit_all)
    cls.nm_fix_all = staticmethod(fix_all)
    cls.nm_retune = staticmethod(retune)
    cls.nm_sm2 = staticmethod(sm2_update)

    # авто-перекраска новых Toplevel + регистрация в реестре
    _tl_orig = tk.Toplevel.__init__

    def _tl_init(self_win, master=None, *a, **kw):
        _tl_orig(self_win, master, *a, **kw)
        try:
            reg_window(self_win)
            def _late():
                try:
                    root = self_win.winfo_toplevel()
                    while getattr(root, "master", None) is not None:
                        root = root.root
                    app = getattr(root, "_nm_app_ref", None)
                    if app is not None and getattr(app, "nm_auto_theme", True):
                        apply_theme(self_win, get_pal(app))
                except Exception:
                    pass
            self_win.after(420, _late)
        except Exception:
            pass
    tk.Toplevel.__init__ = _tl_init

    _oi = cls.__init__

    def __init__(self, root):
        self._nm_app_ref = self
        self._calc_win = None; self._ref_win = None; self._audit_win = None
        self.nm_auto_theme = True
        _oi(self, root)
        self._ui_state = _data_dir(self) / "nm_ui_state.json"
        try:
            ttk.Style(root).theme_use("clam")
        except Exception:
            pass
        self._font_scaler = FontScaler(self, self._ui_state)
        try:
            self._font_scaler.apply()
        except Exception:
            pass
        # панель
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="🧮 Калькулятор", command=self.nm_open_calc,
                      bg="#DBEAFE", fg="#1E40AF", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2", padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Button(inner, text="📖 Справочник", command=self.nm_open_ref,
                      bg="#DCFCE7", fg="#166534", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2", padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Button(inner, text="🩺 Аудит UI", command=self.nm_open_audit,
                      bg="#FEF3C7", fg="#92400E", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2", padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="Ctrl+Alt+K · Ctrl+Alt+R · Ctrl+Alt+U · Ctrl+/− масштаб шрифта",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Alt-k>", lambda e: self.nm_open_calc())
            self.root.bind("<Control-Alt-r>", lambda e: self.nm_open_ref())
            self.root.bind("<Control-Alt-u>", lambda e: self.nm_open_audit())
            self.root.bind("<Control-plus>", lambda e: self._bump_font(0.05))
            self.root.bind("<Control-minus>", lambda e: self._bump_font(-0.05))
            self.root.bind("<Control-equal>", lambda e: self._bump_font(0.05))
        except Exception:
            pass
        try:
            self.root.after(900, lambda: apply_theme(self.root, get_pal(self)))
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

    def _bump_font(self, d):
        sc = self._font_scaler.bump(d)
        toast(self, "Масштаб шрифта: %.2f" % sc, "info", 1500)
    cls._bump_font = _bump_font

    def nm_open_calc(self):
        w = getattr(self, "_calc_win", None)
        if w is not None and _alive(w):
            w.lift(); w.focus_set(); return
        try:
            self._calc_win = CalcWindow(self, icon, self._ui_state)
        except Exception as ex:
            toast(self, "Калькулятор: %s" % ex, "bad")
    cls.nm_open_calc = nm_open_calc

    def nm_open_ref(self):
        w = getattr(self, "_ref_win", None)
        if w is not None and _alive(w):
            w.lift(); w.focus_set(); return
        try:
            self._ref_win = RefWindow(self, icon, self._ui_state)
        except Exception as ex:
            toast(self, "Справочник: %s" % ex, "bad")
    cls.nm_open_ref = nm_open_ref

    def nm_open_audit(self):
        w = getattr(self, "_audit_win", None)
        if w is not None and _alive(w):
            w.lift(); w.focus_set(); return
        try:
            self._audit_win = AuditWindow(self, icon)
        except Exception as ex:
            toast(self, "Аудит: %s" % ex, "bad")
    cls.nm_open_audit = nm_open_audit
    return cls


# ════════════════════════════════════════════════════════════
#  §12  САМОТЕСТ
# ════════════════════════════════════════════════════════════
def selftest(verbose=True) -> bool:
    ok = True

    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and bool(cond)

    # палитра/цвета
    check("is_hex #fff", is_hex("#fff"))
    check("is_hex #1E3A5F", is_hex("#1E3A5F"))
    check("not is_hex SystemButtonFace", not is_hex("SystemButtonFace"))
    check("mix hex", is_hex(mix("#FFFFFF", "#000000", 0.5)))
    check("contrast dark bg -> white", contrast_fg("#11131C") == "#FFFFFF")
    check("contrast light bg -> dark", contrast_fg("#F4F7FA") == "#11131C")
    Pd = get_pal(type("A", (), {"theme": "dark"})())
    check("pal dark", Pd["bg"] == "#11131C")
    check("pal light", get_pal(type("A", (), {"theme": "light"})())["bg"] == "#F4F7FA")

    # парсер
    E = lambda s, **kw: calc_eval(s, **kw)
    check("2+3*4=14", abs(E("2+3*4") - 14) < 1e-12)
    check("(1+2)^2=9", abs(E("(1+2)^2") - 9) < 1e-12)
    check("2^3^2=512", abs(E("2^3^2") - 512) < 1e-9)
    check("-2^2=-4", abs(E("-2^2") + 4) < 1e-12)
    check("2^-3=0.125", abs(E("2^-3") - 0.125) < 1e-12)
    check("sin(0)=0", abs(E("sin(0)")) < 1e-12)
    check("sqrt(2)^2=2", abs(E("sqrt(2)^2") - 2) < 1e-9)
    check("pi", abs(E("pi") - math.pi) < 1e-12)
    check("10%3=1", abs(E("10%3") - 1) < 1e-12)
    check("abs(-5)=5", abs(E("abs(-5)") - 5) < 1e-12)
    check("max(1,2,3)=3", abs(E("max(1,2,3)") - 3) < 1e-12)
    check("atan2(1,1)", abs(E("atan2(1,1)") - math.atan2(1, 1)) < 1e-12)
    check("1e3=1000", abs(E("1e3") - 1000) < 1e-9)
    check("ans=42*2", abs(E("ans*2", ans=42) - 84) < 1e-12)
    check("log10(100)=2", abs(E("log10(100)") - 2) < 1e-12)
    check("cbrt(-8)=-2", abs(E("cbrt(-8)") + 2) < 1e-9)
    check("avg(1,2,3)=2", abs(E("avg(1,2,3)") - 2) < 1e-12)
    check("deg(180)=pi", abs(E("deg(180)") - math.pi) < 1e-12)
    check("переменная x", abs(E("x^2+1", variables={"x": 3}) - 10) < 1e-12)
    check("баланс скобок", abs(E("(1+2") - 3) < 1e-12)
    for bad in ("2+", "(", "foo(1)", "1/0", "", "1e", "sin()"):
        try:
            E(bad); check("ошибка на %r" % bad, False)
        except Exception:
            check("ошибка на %r" % bad, True)

    # SM-2
    s0 = dict(SM2_DEFAULT)
    s1 = sm2_update(s0, 5)
    check("SM-2 first interval=1", s1["interval"] == 1 and s1["reps"] == 1)
    s2 = sm2_update(s1, 4)
    check("SM-2 second interval=6", s2["interval"] == 6 and s2["reps"] == 2)
    s3 = sm2_update(s2, 1)
    check("SM-2 reset on again", s3["reps"] == 0 and s3["interval"] == 1)
    check("SM-2 ease>=1.3", s3["ease"] >= 1.3)

    # данные
    check("словарь >= 30", len(DICT_TERMS) >= 30)
    check("формулы >= 18", len(FORMULAS) >= 18)
    check("карточки >= 18", len(CARDS) >= 18)
    cats = set(c for _, c, _ in DICT_TERMS)
    check("категории есть", len(cats) >= 5)

    # GUI (скрытое окно)
    try:
        root = tk.Tk(); root.withdraw()
    except Exception:
        if verbose:
            print("SKIP GUI (нет дисплея)")
        if verbose:
            print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
        return ok
    try:
        app = type("A", (), {"root": root, "theme": "light", "_calc_win": None,
                             "_ref_win": None, "_audit_win": None, "pad": None,
                             "_ui_state": Path(os.devnull)})()
        # калькулятор
        cw = CalcWindow(app); cw.withdraw()
        cw.expr.set("2+2"); cw._equals()
        check("calc 2+2=4", cw.result.get() == "4")
        check("calc ans=4", abs(cw.ans - 4) < 1e-12)
        cw.expr.set("3*3"); cw._equals()
        check("calc history 2", len(cw.history) == 2)
        cw._push_undo(); cw.expr.set("zzz"); cw._undo_act()
        check("calc undo", cw.expr.get() in ("9", "4"))
        cw.expr.set("7"); cw._equals(); cw._mem("MS"); cw._clear(); cw._mem("MR")
        check("calc memory", cw.expr.get() == "7" and abs(cw.mem - 7) < 1e-12)
        cw.destroy()
        # справочник
        rw = RefWindow(app); rw.withdraw()
        check("ref карточка текст", len(rw.card_q.cget("text")) > 0)
        rw._card_flip(); check("ref flip", rw.card_flipped)
        rw._card_rate(4)
        check("ref SM-2 saved", len(rw.cards) >= 1)
        rw.qvar.set("невязка"); rw._dict_filter()
        check("ref поиск", int(rw.dtv.tv_size() if hasattr(rw.dtv, "tv_size") else len(rw.dtv.get_children())) >= 1 or len(rw.dtv.get_children()) >= 1)
        rw.destroy()
        # аудит на синтетическом окне с серыми + пустым заголовком
        aw = tk.Toplevel(root); aw.withdraw(); aw.title("")
        tk.Frame(aw).pack(); tk.Label(tk.Frame(aw), text="x").pack()
        P = get_pal(app)
        iss = audit_window(aw, P)
        cats_found = set(c for c, _ in iss)
        check("аудит ловит заголовок", "заголовок" in cats_found)
        check("аудит ловит палитру", "палитра" in cats_found)
        apply_theme(aw, P)
        check("аудит после фикса чисто по палитре", "палитра" not in set(c for c, _ in audit_window(aw, P)))
        aw.destroy()
        # адаптивность
        geom, (mw, mh) = fit_geometry(root, 99999, 99999, 100, 100)
        sw, sh = screen_size(root)
        ww, hh = [int(v) for v in geom.split("+")[0].split("x")]
        check("fit width<=screen", ww <= sw)
        check("fit height<=screen", hh <= sh)
        check("fit minsize clamped", mw <= ww and mh <= hh)
        k = scale_for_screen(root)
        check("scale range", 0.8 <= k <= 1.35)
        check("fs int", isinstance(fs(12, k), int))
    finally:
        root.destroy()

    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    selftest()