# nm_guest.py — гость получает все рабочие функции, кроме изменения сохранённых данных
import tkinter as tk

# ─────────────────── что кому можно ───────────────────
WORK = {"solve", "view", "read", "theme", "work",
        "analyze", "visual", "undo", "params", "ach", "ext", "autosave", "history"}


def _need(text):
    """→ 'admin' | 'edit' | None (доступно всем)."""
    t = str(text)
    if "Администрирование" in t:
        return "admin"
    if t.strip() == "💾":                      # сохранить в библиотеку
        return "edit"
    if "📂" in t:                              # менеджер библиотеки
        return "edit"
    if "Импорт" in t:
        return "edit"
    if "➕" in t and "Формула" in t:
        return "edit"
    if "Управление" in t:
        return "edit"
    return None


def install(cls):
    import auth as A

    # расширяем права: работа с уравнением и просмотр — всем
    for role in ("guest", "user", "admin"):
        A.PERMS.setdefault(role, set()).update(WORK)
    A.PERMS["admin"].add("*")

    def apply_role(self):
        if not getattr(self, "_nm_ui_ready", False):
            return
        a = getattr(self, "auth", None)
        if a is None:
            return
        can_edit = a.can("edit")
        can_admin = a.is_admin()

        def allowed(txt):
            need = _need(txt)
            if need == "admin":
                return can_admin
            if need == "edit":
                return can_edit
            return True

        # оригинальные кнопки во всех строках панели
        originals = []
        for row in self.pad.winfo_children():
            if not isinstance(row, tk.Frame):
                continue
            for inner in row.winfo_children():
                widgets = inner.winfo_children() if isinstance(inner, tk.Frame) else [inner]
                for w in widgets:
                    if isinstance(w, tk.Button):
                        originals.append(w)
        for w in originals:
            try:
                ok = allowed(w.cget("text"))
                w.config(state=tk.NORMAL if ok else tk.DISABLED,
                         cursor="hand2" if ok else "arrow")
            except tk.TclError:
                pass

        # чипы адаптивной панели наследуют доступность
        for orig, chip in getattr(self, "_nm_pairs", []):
            try:
                ok = allowed(orig.cget("text"))
                chip.configure(state=tk.NORMAL if ok else tk.DISABLED,
                               cursor="hand2" if ok else "arrow",
                               fg=chip._nm_fg if ok else _mix(chip._nm_fg, chip._nm_bg, .55))
            except Exception:
                pass

        # поля ввода уравнения и границ доступны всем — это инструмент, не данные
        for w in (self.eq_entry, self.a_entry, self.b_entry, self.sigma_entry):
            try:
                w.config(state=tk.NORMAL)
            except tk.TclError:
                pass

        try:
            self.btn_role.configure(text="%s %s" % (A.ROLE_IC[a.role], A.ROLE_RU[a.role]))
        except Exception:
            pass
        try:
            un = (a.current or {}).get("username", "guest")
            self.root.title("Численные методы · Turbo Edition — %s %s (%s)%s"
                            % (A.ROLE_IC[a.role], un, A.ROLE_RU[a.role],
                               "" if can_edit else "  [БИБЛИОТЕКА ТОЛЬКО ЧТЕНИЕ]"))
        except Exception:
            pass
    cls.apply_role = apply_role

    def _mix(a, b, t):
        def rgb(h):
            h = str(h).lstrip("#")
            if len(h) != 6:
                return (160, 160, 160)
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        ra, ga, ba = rgb(a)
        rb, gb, bb = rgb(b)
        f = lambda v: max(0, min(255, int(round(v))))
        return "#%02x%02x%02x" % (f(ra + (rb - ra) * t),
                                 f(ga + (gb - ga) * t),
                                 f(ba + (bb - ba) * t))

    # откат работает у всех: проверяем право работы, а не изменения библиотеки
    if hasattr(cls, "record_change"):
        def record_change(self, label):
            u = getattr(self, "undo", None)
            if u is None:
                return
            a = getattr(self, "auth", None)
            if a is not None and not a.can("work"):
                return
            try:
                u.push(label, self._collect_state())
            except Exception:
                pass
            if hasattr(self, "mark_dirty"):
                self.mark_dirty()
        cls.record_change = record_change

    # после пересборки панели доступность пересчитывается
    if hasattr(cls, "_nm_relayout"):
        _prev_relayout = cls._nm_relayout

        def _nm_relayout(self):
            _prev_relayout(self)
            if getattr(self, "auth", None):
                self.apply_role()
        cls._nm_relayout = _nm_relayout

    if hasattr(cls, "_nm_toolbar_rebuild"):
        _prev_rebuild = cls._nm_toolbar_rebuild

        def _nm_toolbar_rebuild(self):
            _prev_rebuild(self)
            if getattr(self, "auth", None):
                self.apply_role()
        cls._nm_toolbar_rebuild = _nm_toolbar_rebuild

    # подсказка при входе гостем
    _prev_login = cls._login_flow

    def _login_flow(self):
        _prev_login(self)
        try:
            a = self.auth
            if a.role == "guest":
                self.status_var.set(
                    "Гость: расчёт, график, 3D, диагностика, откат, переменные, "
                    "достижения, расширенные методы и автосохранение доступны · "
                    "библиотека только чтение")
            elif a.role == "user":
                self.status_var.set(
                    "Наблюдатель: всё кроме изменения библиотеки · экспорт доступен")
            else:
                self.status_var.set("Администратор: полный доступ")
        except Exception:
            pass
    cls._login_flow = _login_flow

    _orig_init = cls.__init__

    def __init__(self, root):
        _orig_init(self, root)
        try:
            self.apply_role()
        except Exception:
            pass
    cls.__init__ = __init__
    return cls