# nm_final_roles.py — две роли: Администратор и Гость (гость = всё кроме администрации)
import time
import tkinter as tk
from tkinter import messagebox


def install(cls, *args, **kwargs):
    import auth as A

    A.ROLE_RU.clear()
    A.ROLE_RU.update({"admin": "Администратор", "guest": "Гость", "user": "Гость"})
    A.ROLE_IC.clear()
    A.ROLE_IC.update({"admin": "🔓", "guest": "👁", "user": "👁"})

    # гость может всё, кроме управления пользователями/аудитом
    def can(self, perm):
        self.activity = time.time()
        if self.role == "admin":
            return True
        return perm not in ("users", "admin", "audit_manage")
    A.AuthManager.can = can

    def apply_role(self):
        a = getattr(self, "auth", None)
        if a is None:
            return
        isadmin = a.is_admin()

        def ok(txt):
            return isadmin or ("Администрирование" not in str(txt))

        for row in self.pad.winfo_children():
            if not isinstance(row, tk.Frame):
                continue
            for inner in row.winfo_children():
                ws = inner.winfo_children() if isinstance(inner, tk.Frame) else [inner]
                for w in ws:
                    if isinstance(w, tk.Button):
                        good = ok(w.cget("text"))
                        try:
                            w.config(state=tk.NORMAL if good else tk.DISABLED,
                                     cursor="hand2" if good else "arrow")
                        except tk.TclError:
                            pass
        for orig, chip in getattr(self, "_nm_pairs", []):
            try:
                good = ok(orig.cget("text"))
                chip.configure(state=tk.NORMAL if good else tk.DISABLED,
                               cursor="hand2" if good else "arrow",
                               fg=chip._nm_fg if good else "#9CA3AF")
            except Exception:
                pass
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
            self.btn_guest.configure(state=tk.NORMAL if isadmin else tk.DISABLED)
            self.btn_admin.configure(state=tk.DISABLED if isadmin else tk.NORMAL)
        except Exception:
            pass
        try:
            un = (a.current or {}).get("username", "guest")
            self.root.title("Численные методы · Turbo Edition — %s %s (%s)"
                            % (A.ROLE_IC[a.role], un, A.ROLE_RU[a.role]))
        except Exception:
            pass
    cls.apply_role = apply_role

    def become_guest(self):
        self.auth.guest()
        self.apply_role()
        if hasattr(self, "_nm_toolbar_rebuild"):
            try:
                self._nm_toolbar_rebuild()
            except Exception:
                pass
        self.apply_role()
        try:
            self.status_var.set("Гость: все функции кроме администрирования")
        except Exception:
            pass
    cls.become_guest = become_guest

    def become_admin(self):
        if self.auth.is_admin():
            messagebox.showinfo("Роль", "Вы уже администратор.")
            return
        self.switch_user()
    cls.become_admin = become_admin

    def role_menu(self):
        a = getattr(self, "auth", None)
        if a is None:
            return
        m = tk.Menu(self.root, tearoff=0, font=("Segoe UI", 10))
        m.add_command(label="Сейчас: %s" % A.ROLE_RU[a.role], state=tk.DISABLED)
        m.add_separator()
        m.add_command(label="👁  Стать гостем", command=self.become_guest,
                      state=tk.DISABLED if not a.is_admin() else tk.NORMAL)
        m.add_command(label="🔓  Войти администратором…", command=self.become_admin,
                      state=tk.DISABLED if a.is_admin() else tk.NORMAL)
        m.add_separator()
        if a.is_admin():
            m.add_command(label="🔑 Сменить свой пароль", command=self._change_own)
            m.add_command(label="🛡 Администрирование", command=self.admin_panel)
        if hasattr(self, "open_tester"):
            m.add_command(label="🧪 Тестирование", command=self.open_tester)
        m.add_command(label="📄 Исходный код (чтение)", command=self.view_source)
        m.add_separator()
        m.add_command(label="🔄 Сменить пользователя", command=self.switch_user)
        try:
            m.tk_popup(self.btn_role.winfo_rootx(), self.btn_role.winfo_rooty() + 32)
        except Exception:
            pass
    cls.role_menu = role_menu

    def record_change(self, label):
        u = getattr(self, "undo", None)
        if u is None:
            return
        try:
            u.push(label, self._collect_state())
        except Exception:
            pass
        if hasattr(self, "mark_dirty"):
            self.mark_dirty()
    cls.record_change = record_change

    _prev_login = cls._login_flow

    def _login_flow(self):
        _prev_login(self)
        try:
            a = self.auth
            self.status_var.set("Администратор: полный доступ" if a.is_admin()
                                else "Гость: все функции кроме администрирования")
        except Exception:
            pass
    cls._login_flow = _login_flow

    _orig_init = cls.__init__

    def __init__(self, root):
        _orig_init(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6)
            inner.pack(fill=tk.X)
            self.btn_guest = tk.Button(inner, text="👁 Гость", command=self.become_guest,
                                       bg="#E5E7EB", fg="#1F2937",
                                       font=("Segoe UI", 9, "bold"), relief=tk.RAISED,
                                       bd=1, cursor="hand2", padx=14, pady=4)
            self.btn_guest.pack(side=tk.LEFT, padx=4)
            self.btn_admin = tk.Button(inner, text="🔓 Администратор",
                                       command=self.become_admin,
                                       bg="#DBEAFE", fg="#1E40AF",
                                       font=("Segoe UI", 9, "bold"), relief=tk.RAISED,
                                       bd=1, cursor="hand2", padx=14, pady=4)
            self.btn_admin.pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="Тестер = всё кроме администрирования",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.apply_role()
        except Exception:
            pass
        if hasattr(self, "_nm_toolbar_rebuild"):
            try:
                self._nm_toolbar_rebuild()
            except Exception:
                pass
        try:
            self.apply_role()
        except Exception:
            pass
    cls.__init__ = __init__
    return cls