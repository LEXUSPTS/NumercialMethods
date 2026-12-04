# auth.py — роли, PBKDF2, аудит с HMAC-цепочкой, read-only, админ-панель
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from nm_store import atomic_json, load_json
from login_dialog import LoginDialog

ITER = 200_000
PERMS = {
    "admin": {"*"},
    "user": {"solve", "view", "read", "theme", "export", "session"},
    "guest": {"solve", "view", "read", "theme"},
}
ROLE_RU = {"admin": "Администратор", "user": "Наблюдатель", "guest": "Гость"}
ROLE_IC = {"admin": "🔓", "user": "👤", "guest": "👁"}


def hash_pw(pw, salt=None, it=ITER):
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, it)
    return salt.hex(), dk.hex(), it


def check_pw(pw, salt_hex, hash_hex, it):
    try:
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt_hex), it)
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


class AuthManager:
    def __init__(self, data_dir, logger=None):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.uf = self.dir / "users.json"
        self.af = self.dir / "audit.log"
        self.kf = self.dir / "audit.key"
        self.log = logger or (lambda m: None)
        self.current = None
        self.role = "guest"
        self.failed = {}
        self.lock_until = 0
        self.activity = time.time()
        self._users = load_json(self.uf, {}).get("users", {})
        self._key = self._audit_key()

    def _audit_key(self):
        try:
            import keyring
            k = keyring.get_password("NumericalMethods", "audit_key")
            if k:
                return bytes.fromhex(k)
            k = secrets.token_bytes(32)
            keyring.set_password("NumericalMethods", "audit_key", k.hex())
            return k
        except Exception:
            if self.kf.exists():
                try:
                    return bytes.fromhex(self.kf.read_text().strip())
                except Exception:
                    pass
            k = secrets.token_bytes(32)
            self.kf.write_text(k.hex())
            try:
                if os.name == "posix":
                    os.chmod(self.kf, 0o600)
            except OSError:
                pass
            return k

    def keyring_used(self):
        try:
            import keyring
            return keyring.get_password("NumericalMethods", "audit_key") is not None
        except Exception:
            return False

    def _save(self):
        atomic_json(self.uf, {"version": 1, "users": self._users})

    def needs_setup(self):
        return not self._users

    # ---------- аудит ----------
    def audit(self, action, detail="", ok=True):
        prev = "0" * 64
        try:
            if self.af.exists():
                lines = self.af.read_bytes().splitlines()
                if lines:
                    prev = json.loads(lines[-1]).get("mac", prev)
        except Exception:
            pass
        e = {"ts": datetime.now().isoformat(timespec="seconds"),
             "user": (self.current or {}).get("username", "guest"),
             "role": self.role, "action": action,
             "detail": str(detail)[:300], "ok": ok, "prev": prev}
        payload = json.dumps(e, ensure_ascii=False, sort_keys=True)
        e["mac"] = hmac.new(self._key, (prev + payload).encode("utf-8"),
                            hashlib.sha256).hexdigest()
        try:
            with open(self.af, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(e, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def verify_chain(self):
        if not self.af.exists():
            return True, "журнал пуст"
        prev = "0" * 64
        try:
            for n, line in enumerate(self.af.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                e = json.loads(line)
                mac = e.pop("mac", "")
                if e.get("prev") != prev:
                    return False, "разрыв цепочки, строка %d" % n
                payload = json.dumps(e, ensure_ascii=False, sort_keys=True)
                calc = hmac.new(self._key, (prev + payload).encode("utf-8"),
                                hashlib.sha256).hexdigest()
                if not hmac.compare_digest(calc, mac):
                    return False, "подделана запись, строка %d" % n
                prev = mac
            return True, "цепочка целостна"
        except Exception as ex:
            return False, "ошибка чтения: %s" % ex

    def read_audit(self, limit=500):
        if not self.af.exists():
            return []
        try:
            ls = self.af.read_text(encoding="utf-8").splitlines()[-limit:]
            return [json.loads(l) for l in ls if l.strip()]
        except Exception:
            return []

    # ---------- вход ----------
    def login(self, user, pw):
        now = time.time()
        if now < self.lock_until:
            wait = int(self.lock_until - now)
            self.audit("login_blocked", "осталось %d с" % wait, False)
            return False, "Слишком много попыток. Подождите %d с." % wait
        u = self._users.get(user.strip().lower())
        if not u or not check_pw(pw, u["salt"], u["hash"], u.get("iter", ITER)):
            self._fail(user)
            self.audit("login", "неудача для %s" % user, False)
            return False, "Неверный логин или пароль"
        self.failed.pop(user.strip().lower(), None)
        self.current = {k: v for k, v in u.items() if k not in ("salt", "hash")}
        self.role = u.get("role", "user")
        self.activity = now
        u["last_login"] = datetime.now().isoformat(timespec="seconds")
        self._save()
        self.audit("login", "успешно")
        return True, "Вход: %s (%s)" % (u["username"], self.role)

    def _fail(self, user):
        k = user.strip().lower()
        cnt, first = self.failed.get(k, (0, time.time()))
        if time.time() - first > 300:
            cnt, first = 0, time.time()
        cnt += 1
        self.failed[k] = (cnt, first)
        if cnt >= 5:
            self.lock_until = time.time() + 60
            self.failed.pop(k, None)

    def guest(self):
        self.current = {"username": "guest", "role": "guest"}
        self.role = "guest"
        self.activity = time.time()
        self.audit("login_guest")
        return True, "Гостевой режим"

    def logout(self):
        self.audit("logout")
        self.current = None
        self.role = "guest"

    def can(self, perm):
        self.activity = time.time()
        p = PERMS.get(self.role, set())
        return "*" in p or perm in p

    def is_admin(self):
        return self.role == "admin"

    # ---------- пользователи ----------
    @staticmethod
    def strength(pw):
        if len(pw) < 8:
            return False, "Минимум 8 символов"
        cls = sum([any(c.islower() for c in pw), any(c.isupper() for c in pw),
                   any(c.isdigit() for c in pw), any(not c.isalnum() for c in pw)])
        if cls < 3:
            return False, "Нужны 3 из 4: строчные, ЗАГЛАВНЫЕ, цифры, символы"
        if pw.lower() in ("password", "12345678", "qwerty123", "admin123"):
            return False, "Слишком простой пароль"
        return True, "OK"

    def create(self, user, pw, role="user"):
        user = user.strip().lower()
        if len(user) < 3:
            return False, "Логин минимум 3 символа"
        if user in self._users:
            return False, "Уже существует"
        if role not in ("admin", "user"):
            return False, "Роль: admin или user"
        ok, msg = self.strength(pw)
        if not ok:
            return False, msg
        s, h, it = hash_pw(pw)
        self._users[user] = {"username": user, "role": role, "salt": s, "hash": h,
                             "iter": it,
                             "created": datetime.now().isoformat(timespec="seconds"),
                             "last_login": None}
        self._save()
        self.audit("create_user", "%s / %s" % (user, role))
        return True, "Пользователь %s создан" % user

    def change_pw(self, user, old, new):
        user = user.strip().lower()
        u = self._users.get(user)
        if not u:
            return False, "Не найден"
        if not self.is_admin():
            if not check_pw(old or "", u["salt"], u["hash"], u.get("iter", ITER)):
                self.audit("change_pw", "неверный старый", False)
                return False, "Неверный текущий пароль"
        ok, msg = self.strength(new)
        if not ok:
            return False, msg
        s, h, it = hash_pw(new)
        u.update(salt=s, hash=h, iter=it)
        self._save()
        self.audit("change_pw", user)
        return True, "Пароль изменён"

    def set_role(self, user, role):
        user = user.strip().lower()
        if user not in self._users:
            return False, "Не найден"
        if role not in ("admin", "user"):
            return False, "Роль: admin или user"
        admins = [k for k, v in self._users.items() if v["role"] == "admin"]
        if user in admins and role != "admin" and len(admins) <= 1:
            return False, "Нельзя убрать последнего администратора"
        self._users[user]["role"] = role
        self._save()
        self.audit("set_role", "%s → %s" % (user, role))
        return True, "Роль изменена"

    def delete(self, user):
        user = user.strip().lower()
        if user not in self._users:
            return False, "Не найден"
        if self.current and user == self.current["username"]:
            return False, "Нельзя удалить себя"
        admins = [k for k, v in self._users.items() if v["role"] == "admin"]
        if user in admins and len(admins) <= 1:
            return False, "Нельзя удалить последнего администратора"
        del self._users[user]
        self._save()
        self.audit("delete_user", user)
        return True, "Удалён"

    def users(self):
        return [{"username": k, "role": v["role"], "created": v.get("created", ""),
                 "last": v.get("last_login") or "—"}
                for k, v in sorted(self._users.items())]


def install(cls, data_dir, themes, icon=None):
    # ---------- проверка прав ----------
    def require(self, perm, name=""):
        if self.auth.can(perm):
            return True
        self.auth.audit("denied", name or perm, False)
        messagebox.showwarning("🔒 Нет прав",
                               "«%s» доступно роли: %s.\n\nТекущая роль: %s\n"
                               "Файл → Сменить пользователя"
                               % (name or perm,
                                  "Администратор" if perm == "edit" else "Наблюдатель и выше",
                                  ROLE_RU[self.auth.role]))
        return False
    cls.require = require

    # ---------- блокировка интерфейса ----------
    def apply_role(self):
        if not getattr(self, "_nm_ui_ready", False):
            return
        editable = self.auth.can("edit")
        st = tk.NORMAL if editable else tk.DISABLED
        try:
            base = {id(self.row1), id(self.row2), id(self.row3)}
        except AttributeError:
            return
        targets = []
        for row in self.pad.winfo_children():
            if not isinstance(row, tk.Frame):
                continue
            guarded = id(row) not in base
            for inner in row.winfo_children():
                widgets = inner.winfo_children() if isinstance(inner, tk.Frame) else [inner]
                for w in widgets:
                    if isinstance(w, tk.Button) and guarded:
                        targets.append(w)
        for w in targets:
            try:
                w.config(state=st)
            except tk.TclError:
                pass
        for _orig, chip in getattr(self, "_nm_pairs", []):
            try:
                txt = str(_orig.cget("text"))
                if any(k in txt for k in ("Формула", "Управление", "Импорт", "💾", "📂")):
                    chip.configure(state=st, cursor="hand2" if editable else "arrow")
            except Exception:
                pass
        try:
            self.btn_role.configure(text="%s %s" % (ROLE_IC[self.auth.role],
                                                    ROLE_RU[self.auth.role]))
        except Exception:
            pass
        try:
            un = (self.auth.current or {}).get("username", "guest")
            self.root.title("Численные методы · Turbo Edition — %s %s (%s)%s"
                            % (ROLE_IC[self.auth.role], un, ROLE_RU[self.auth.role],
                               "" if editable else "  [ДАННЫЕ ТОЛЬКО ЧТЕНИЕ]"))
        except Exception:
            pass
    cls.apply_role = apply_role

    # ---------- смена пользователя ----------
    def _login_flow(self):
        try:
            self.root.withdraw()
        except Exception:
            pass
        dlg = LoginDialog(self.root, self.auth, icon)
        self.root.wait_window(dlg)
        if dlg.result == "cancel":
            try:
                self.root.destroy()
            except Exception:
                pass
            raise SystemExit(0)
        try:
            self.root.deiconify()
        except Exception:
            pass
        if getattr(self, "_nm_ui_ready", False):
            self.apply_role()
            try:
                self.status_var.set("Режим: %s · %s" % (
                    ROLE_RU[self.auth.role],
                    "данные защищены" if self.auth.can("edit") else "данные только чтение"))
            except Exception:
                pass
    cls._login_flow = _login_flow

    def switch_user(self):
        self.auth.logout()
        self._login_flow()
    cls.switch_user = switch_user

    def role_menu(self):
        m = tk.Menu(self.root, tearoff=0, font=("Segoe UI", 9))
        m.add_command(label="🔄 Сменить пользователя", command=self.switch_user)
        if self.auth.is_admin():
            m.add_command(label="🔑 Сменить свой пароль", command=self._change_own)
            m.add_command(label="🛡 Администрирование", command=self.admin_panel)
        m.add_command(label="📄 Исходный код (чтение)", command=self.view_source)
        m.add_separator()
        m.add_command(label="👁 Стать гостем",
                      command=lambda: (self.auth.guest(), self.apply_role()))
        try:
            m.tk_popup(self.btn_role.winfo_rootx(), self.btn_role.winfo_rooty() + 30)
        except Exception:
            pass
    cls.role_menu = role_menu

    def _change_own(self):
        u = self.auth.current["username"]
        old = simpledialog.askstring("Пароль", "Текущий пароль:", show="•", parent=self.root)
        if old is None:
            return
        new = simpledialog.askstring("Пароль", "Новый пароль:", show="•", parent=self.root)
        if new is None:
            return
        ok, msg = self.auth.change_pw(u, old, new)
        messagebox.showinfo("Результат", msg)
    cls._change_own = _change_own

    # ---------- B4: просмотр исходного кода ----------
    def view_source(self):
        win = tk.Toplevel(self.root)
        if icon:
            try:
                icon(win)
            except Exception:
                pass
        win.title("📄 Исходный код — только чтение")
        win.geometry("1080x740")
        top = tk.Frame(win)
        top.pack(fill="x", padx=10, pady=8)
        tk.Label(top, text="Файл:", font=("Segoe UI", 9, "bold")).pack(side="left")
        root_dir = Path(__file__).parent
        files = sorted([p.name for p in root_dir.glob("*.py")
                        if p.name not in ("login_dialog.py",)])
        cb = ttk.Combobox(top, values=files, state="readonly", width=32,
                          font=("Consolas", 9))
        cb.pack(side="left", padx=6)
        tk.Label(top, text="Поиск:", font=("Segoe UI", 9)).pack(side="left", padx=(14, 4))
        q = tk.Entry(top, width=22, font=("Consolas", 9))
        q.pack(side="left")
        info = tk.Label(top, text="", font=("Segoe UI", 8), fg="#6B7280")
        info.pack(side="right")

        body = tk.Frame(win)
        body.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        txt = tk.Text(body, font=("Consolas", 10), wrap="none", bg="#1E1E2E",
                      fg="#CDD6F4", insertwidth=0, padx=12, pady=10, undo=False)
        vs = ttk.Scrollbar(body, orient="vertical", command=txt.yview)
        hs = ttk.Scrollbar(body, orient="horizontal", command=txt.xview)
        txt.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        txt.pack(side="left", fill="both", expand=True)
        txt.tag_configure("hit", background="#FBBF24", foreground="#1F2937")
        txt.tag_configure("ln", foreground="#585B70")

        def load(_=None):
            name = cb.get()
            if not name:
                return
            txt.configure(state=tk.NORMAL)
            txt.delete("1.0", "end")
            try:
                src = (root_dir / name).read_text(encoding="utf-8", errors="replace")
                for i, line in enumerate(src.splitlines(), 1):
                    txt.insert("end", "%5d │ " % i, "ln")
                    txt.insert("end", line + "\n")
                info.config(text="%d строк · только чтение" % len(src.splitlines()))
                self.auth.audit("view_source", name)
            except Exception as ex:
                txt.insert("end", "Не удалось прочитать: %s" % ex)
            txt.configure(state=tk.DISABLED)

        def find(_=None):
            txt.tag_remove("hit", "1.0", "end")
            s = q.get().strip()
            if not s:
                return
            start = "1.0"
            n = 0
            while True:
                pos = txt.search(s, start, stopindex="end", nocase=True)
                if not pos:
                    break
                end = "%s+%dc" % (pos, len(s))
                txt.tag_add("hit", pos, end)
                if n == 0:
                    txt.see(pos)
                n += 1
                start = end
            info.config(text="найдено: %d" % n)

        cb.bind("<<ComboboxSelected>>", load)
        q.bind("<Return>", find)
        tk.Button(top, text="🔎", command=find, bg="#DBEAFE", fg="#1E40AF",
                  relief=tk.FLAT, padx=8, cursor="hand2").pack(side="left", padx=4)
        txt.bind("<Key>", lambda e: None if (e.state & 4 and e.keysym.lower() in ("c", "a"))
                 else "break")
        if "numerical_methods.py" in files:
            cb.set("numerical_methods.py")
            load()
        elif files:
            cb.set(files[0])
            load()
    cls.view_source = view_source

    # ---------- B5: админ-панель ----------
    def admin_panel(self):
        if not self.require("users", "Администрирование"):
            return
        win = tk.Toplevel(self.root)
        if icon:
            try:
                icon(win)
            except Exception:
                pass
        win.title("🛡 Администрирование")
        win.geometry("880x640")
        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=10, pady=10)

        t1 = tk.Frame(nb)
        nb.add(t1, text="👥 Пользователи")
        tv = ttk.Treeview(t1, columns=("u", "r", "c", "l"), show="headings")
        for c, t, w in (("u", "Логин", 170), ("r", "Роль", 120),
                        ("c", "Создан", 180), ("l", "Последний вход", 180)):
            tv.heading(c, text=t)
            tv.column(c, width=w)
        tv.pack(fill="both", expand=True, padx=10, pady=10)

        def refresh():
            tv.delete(*tv.get_children())
            for u in self.auth.users():
                tv.insert("", "end", values=(u["username"], ROLE_RU.get(u["role"], u["role"]),
                                             u["created"][:19], u["last"][:19]))
        refresh()
        bf = tk.Frame(t1)
        bf.pack(fill="x", padx=10, pady=8)

        def add():
            d = tk.Toplevel(win)
            d.title("Новый пользователь")
            d.geometry("340x280")
            d.transient(win)
            d.grab_set()
            tk.Label(d, text="Логин").pack(pady=(12, 2))
            eu = tk.Entry(d, font=("Consolas", 11))
            eu.pack()
            tk.Label(d, text="Пароль").pack(pady=(10, 2))
            ep = tk.Entry(d, font=("Consolas", 11), show="•")
            ep.pack()
            tk.Label(d, text="Роль").pack(pady=(10, 2))
            rv = tk.StringVar(value="user")
            ttk.Combobox(d, textvariable=rv, values=["user", "admin"],
                         state="readonly", width=12).pack()

            def ok():
                s, m = self.auth.create(eu.get(), ep.get(), rv.get())
                messagebox.showinfo("Результат", m, parent=d)
                if s:
                    refresh()
                    d.destroy()
            tk.Button(d, text="Создать", command=ok, bg="#059669", fg="white",
                      font=("Segoe UI", 10, "bold"), padx=18, pady=6).pack(pady=14)

        def dele():
            s = tv.selection()
            if not s:
                return
            nm = tv.item(s[0], "values")[0]
            if messagebox.askyesno("Удалить", "Удалить %s?" % nm, parent=win):
                ok, m = self.auth.delete(nm)
                messagebox.showinfo("Результат", m, parent=win)
                refresh()

        def role():
            s = tv.selection()
            if not s:
                return
            v = tv.item(s[0], "values")
            cur = next((k for k, r in ROLE_RU.items() if r == v[1]), "user")
            ok, m = self.auth.set_role(v[0], "user" if cur == "admin" else "admin")
            messagebox.showinfo("Результат", m, parent=win)
            refresh()

        def reset():
            s = tv.selection()
            if not s:
                return
            nm = tv.item(s[0], "values")[0]
            new = simpledialog.askstring("Пароль", "Новый пароль для %s:" % nm,
                                         show="•", parent=win)
            if new:
                ok, m = self.auth.change_pw(nm, None, new)
                messagebox.showinfo("Результат", m, parent=win)

        for t, c, bg, fg in (("➕ Добавить", add, "#DCFCE7", "#166534"),
                             ("🔁 Роль", role, "#DBEAFE", "#1E40AF"),
                             ("🔑 Пароль", reset, "#FEF3C7", "#92400E"),
                             ("🗑 Удалить", dele, "#FEE2E2", "#991B1B")):
            tk.Button(bf, text=t, command=c, bg=bg, fg=fg, font=("Segoe UI", 9, "bold"),
                      relief=tk.FLAT, padx=12, pady=5, cursor="hand2").pack(side="left", padx=3)

        t2 = tk.Frame(nb)
        nb.add(t2, text="📋 Аудит")
        top2 = tk.Frame(t2)
        top2.pack(fill="x", padx=10, pady=8)

        def verify():
            ok, m = self.auth.verify_chain()
            messagebox.showinfo("Целостность", ("✅ " if ok else "❌ ") + m, parent=win)
        tk.Button(top2, text="🔍 Проверить целостность", command=verify,
                  bg="#DBEAFE", fg="#1E40AF", font=("Segoe UI", 9, "bold"),
                  relief=tk.FLAT, padx=12, pady=4, cursor="hand2").pack(side="left")
        tk.Label(top2, text="ключ: %s" % ("keyring" if self.auth.keyring_used() else "файл 0600"),
                 font=("Segoe UI", 8), fg="#6B7280").pack(side="left", padx=10)
        log = tk.Text(t2, font=("Consolas", 9), wrap="none")
        sb2 = ttk.Scrollbar(t2, orient="vertical", command=log.yview)
        log.configure(yscrollcommand=sb2.set)
        sb2.pack(side="right", fill="y")
        log.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        for e in reversed(self.auth.read_audit(400)):
            log.insert("end", "%s %s %-12s %-18s %s\n"
                       % ("✅" if e.get("ok") else "⛔", e["ts"], e["user"],
                          e["action"], e.get("detail", "")))
        log.configure(state=tk.DISABLED)

        t3 = tk.Frame(nb)
        nb.add(t3, text="🔐 Безопасность")
        info = tk.Text(t3, font=("Segoe UI", 10), wrap="word", padx=14, pady=14)
        info.pack(fill="both", expand=True)
        info.insert("end", """КОНФИГУРАЦИЯ

Пароли: PBKDF2-HMAC-SHA256, 200 000 итераций, соль 16 байт на пользователя
Сравнение: hmac.compare_digest (защита от timing-атак)
Вход: 5 неудач → блокировка 60 секунд
Аудит: HMAC-SHA256 цепочка, ключ %s
Запись данных: атомарная (tmp → fsync → replace) + .bak
Один экземпляр приложения: порт-замок

ЧТО ЭТО ОСТАНАВЛИВАЕТ

  ✅ случайную правку данных наблюдателем или гостем
  ✅ коллегу за твоим ПК
  ✅ подмену данных через интерфейс
  ✅ незаметное удаление записей аудита (HMAC не сойдётся)

ЧЕСТНЫЕ ГРАНИЦЫ

  ❌ того, кто удалит users.json из папки данных
  ❌ того, кто прочитает .py и вырежет проверку прав
  ❌ офлайн-брутфорс хешей — стойкость равна стойкости пароля
  ❌ копирование library.json: он не зашифрован

Для реальной конфиденциальности нужен следующий шаг — шифрование
данных ключом из пароля (crypto_vault). Тогда без пароля файлы
останутся нечитаемыми даже при полном доступе к диску.

ВОССТАНОВЛЕНИЕ ДОСТУПА

Забыт пароль администратора → закрыть приложение, удалить
users.json в папке данных, запустить снова и создать нового админа.
Библиотека, история и настройки при этом не пострадают.
""" % ("в системном keyring" if self.auth.keyring_used() else "в файле audit.key (0600)"))
        info.configure(state=tk.DISABLED)
    cls.admin_panel = admin_panel

    # ---------- защита изменяющих методов ----------
    _guard_edit = [
        ("save_to_library", "Сохранение в библиотеку"),
        ("open_library_manager", "Менеджер библиотеки"),
        ("add_extra_equation", "Добавление формулы"),
        ("manage_extra_equations", "Управление формулами"),
        ("import_formulas_from_file", "Импорт формул"),
    ]
    for name, label in _guard_edit:
        prev = getattr(cls, name, None)
        if prev is None:
            continue

        def make(prev=prev, label=label):
            def wrapper(self, *a, **kw):
                if not self.require("edit", label):
                    return
                return prev(self, *a, **kw)
            return wrapper
        setattr(cls, name, make())

    _guard_export = [
        ("export_csv", "Экспорт CSV"), ("export_html", "Экспорт HTML"),
        ("export_markdown", "Экспорт Markdown"), ("export_latex", "Экспорт LaTeX"),
        ("export_pdf", "Экспорт PDF"), ("export_excel", "Экспорт Excel"),
        ("save_graph_png", "Экспорт PNG"), ("export_svg", "Экспорт SVG"),
        ("save_session", "Сохранение сессии"),
    ]
    for name, label in _guard_export:
        prev = getattr(cls, name, None)
        if prev is None:
            continue

        def make2(prev=prev, label=label):
            def wrapper(self, *a, **kw):
                if not self.require("export", label):
                    return
                return prev(self, *a, **kw)
            return wrapper
        setattr(cls, name, make2())

    # ---------- пересборка панели сохраняет блокировку ----------
    if hasattr(cls, "_nm_relayout"):
        _prev_relayout = cls._nm_relayout

        def _nm_relayout(self):
            _prev_relayout(self)
            if getattr(self, "auth", None):
                self.apply_role()
        cls._nm_relayout = _nm_relayout

    # ---------- инициализация ----------
    _orig_init = cls.__init__

    def __init__(self, root):
        self._nm_ui_ready = False
        self.auth = AuthManager(data_dir)
        self.root = root
        self._login_flow()
        _orig_init(self, root)
        self._nm_ui_ready = True
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6)
            inner.pack(fill=tk.X)
            self.btn_role = tk.Button(inner, text="🔓 Админ", command=self.role_menu,
                                      bg="#E0E7FF", fg="#3730A3",
                                      font=("Segoe UI", 9, "bold"), relief=tk.RAISED,
                                      bd=1, cursor="hand2", padx=12, pady=4)
            self.btn_role.pack(side=tk.LEFT, padx=4)
            tk.Button(inner, text="📄 Исходный код", command=self.view_source,
                      bg="#F3E8FF", fg="#6B21A8", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Button(inner, text="🛡 Администрирование", command=self.admin_panel,
                      bg="#FEE2E2", fg="#991B1B", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2",
                      padx=12, pady=4).pack(side=tk.LEFT, padx=4)
        except Exception:
            pass
        self.apply_role()
        if hasattr(self, "_nm_toolbar_rebuild"):
            try:
                self._nm_toolbar_rebuild()
            except Exception:
                pass
        self.apply_role()
    cls.__init__ = __init__
    return cls