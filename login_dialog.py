# login_dialog.py — окно входа / первого запуска
import tkinter as tk


class LoginDialog(tk.Toplevel):
    """result: 'ok' | 'guest' | 'cancel'"""

    def __init__(self, master, auth, icon=None):
        super().__init__(master)
        self.auth = auth
        self.result = "cancel"
        if icon:
            try:
                icon(self)
            except Exception:
                pass
        self.title("🔐 Вход")
        self.geometry("450x440")
        self.resizable(False, False)
        self.configure(bg="#F0F4F8")
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        first = auth.needs_setup()

        tk.Label(self, text="🧮 Численные методы", bg="#F0F4F8",
                 font=("Segoe UI", 15, "bold"), fg="#1E3A5F").pack(pady=(18, 2))
        tk.Label(self, bg="#F0F4F8", fg="#6B7280", font=("Segoe UI", 9),
                 text="Первый запуск — создайте администратора" if first
                 else "Войдите или продолжите как гость").pack(pady=(0, 14))

        box = tk.Frame(self, bg="white", relief=tk.GROOVE, bd=1)
        box.pack(fill="x", padx=24)
        tk.Label(box, text="Логин", bg="white",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=14, pady=(12, 2))
        self.eu = tk.Entry(box, font=("Consolas", 12), relief=tk.SOLID, bd=1)
        self.eu.pack(fill="x", padx=14, ipady=5)
        if first:
            self.eu.insert(0, "admin")
        tk.Label(box, text="Пароль", bg="white",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=14, pady=(10, 2))
        self.ep = tk.Entry(box, font=("Consolas", 12), show="•", relief=tk.SOLID, bd=1)
        self.ep.pack(fill="x", padx=14, ipady=5)
        self.ep2 = None
        if first:
            tk.Label(box, text="Повторите пароль", bg="white",
                     font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=14, pady=(10, 2))
            self.ep2 = tk.Entry(box, font=("Consolas", 12), show="•", relief=tk.SOLID, bd=1)
            self.ep2.pack(fill="x", padx=14, ipady=5)
        self.show = tk.BooleanVar(value=False)
        tk.Checkbutton(box, text="Показать пароль", variable=self.show, bg="white",
                       command=self._toggle, font=("Segoe UI", 9)).pack(anchor="w", padx=14, pady=6)

        self.st = tk.Label(self, text="", bg="#F0F4F8", fg="#DC2626",
                           font=("Segoe UI", 9), wraplength=390)
        self.st.pack(pady=8)
        bf = tk.Frame(self, bg="#F0F4F8")
        bf.pack(pady=4)
        tk.Button(bf, text="🔓 Создать админа" if first else "🔓 Войти",
                  command=self._submit, bg="#2563EB", fg="white",
                  font=("Segoe UI", 11, "bold"), relief=tk.FLAT,
                  padx=20, pady=8, cursor="hand2").pack(side="left", padx=4)
        if not first:
            tk.Button(bf, text="👁 Гость", command=self._guest, bg="#E5E7EB",
                      fg="#1F2937", font=("Segoe UI", 10), relief=tk.FLAT,
                      padx=14, pady=8, cursor="hand2").pack(side="left", padx=4)
        tk.Button(bf, text="🧪 Тестер", command=self._tester, bg="#EDE9FE", fg="#5B21B6",
                  font=("Segoe UI", 10, "bold"), relief=tk.FLAT, padx=14, pady=8,
                  cursor="hand2").pack(side="left", padx=4)
        tk.Button(bf, text="Выход", command=self._cancel, bg="#FEE2E2", fg="#991B1B",
                  font=("Segoe UI", 10), relief=tk.FLAT, padx=14, pady=8,
                  cursor="hand2").pack(side="left", padx=4)
        if first:
            tk.Label(self, bg="#F0F4F8", fg="#6B7280", font=("Segoe UI", 8),
                     text="Требования: ≥8 символов, 3 из 4 типов\n"
                          "(строчные, ЗАГЛАВНЫЕ, цифры, символы)\n"
                          "Запомните пароль — восстановление только через удаление users.json"
                     ).pack(pady=4)

        self.bind("<Return>", lambda e: self._submit())
        self.bind("<Escape>", lambda e: self._cancel())
        self.first = first

        # ── безопасная модальность ──
        self.update_idletasks()
        try:
            x = self.winfo_screenwidth() // 2 - self.winfo_reqwidth() // 2
            y = self.winfo_screenheight() // 2 - self.winfo_reqheight() // 2
            self.geometry("+%d+%d" % (max(0, x), max(0, y)))
        except Exception:
            pass
        try:
            self.deiconify()
            self.lift()
            self.wait_visibility()
        except Exception:
            pass
        try:
            if master.winfo_viewable():
                self.transient(master)
        except Exception:
            pass
        try:
            self.grab_set()
        except tk.TclError:
            self.after(120, self._try_grab)
        except Exception:
            pass
        try:
            (self.eu if first else self.ep).focus_set()
        except Exception:
            pass

    def _try_grab(self):
        try:
            if self.winfo_exists() and self.winfo_viewable():
                self.grab_set()
        except Exception:
            pass

    def _toggle(self):
        s = "" if self.show.get() else "•"
        self.ep.config(show=s)
        if self.ep2:
            self.ep2.config(show=s)

    def _submit(self):
        u, p = self.eu.get().strip(), self.ep.get()
        if self.first:
            if p != self.ep2.get():
                self.st.config(text="Пароли не совпадают")
                return
            ok, msg = self.auth.create(u, p, "admin")
            if not ok:
                self.st.config(text=msg)
                return
            ok, msg = self.auth.login(u, p)
            if ok:
                self.result = "ok"
                self._bye()
            else:
                self.st.config(text=msg)
        else:
            ok, msg = self.auth.login(u, p)
            if ok:
                self.result = "ok"
                self._bye()
            else:
                self.st.config(text=msg)
                self.ep.delete(0, "end")

    def _tester(self):
        self.auth.guest()
        try:
            self.auth.want_qa = True
        except Exception:
            pass
        self.result = "guest"
        self._bye()

    def _guest(self):
        self.auth.guest()
        self.result = "guest"
        self._bye()

    def _cancel(self):
        self.result = "cancel"
        self._bye()

    def _bye(self):
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass