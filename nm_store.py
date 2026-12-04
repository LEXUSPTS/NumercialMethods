# nm_store.py — атомарная запись JSON + .bak + защита от двух копий
import json, os, shutil, socket
from pathlib import Path
import tkinter as tk
from tkinter import messagebox


def atomic_json(path, obj):
    """tmp → fsync → os.replace. Файл не бьётся при выключении света."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(p) + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    if p.exists():
        try:
            shutil.copy2(p, Path(str(p) + ".bak"))
        except OSError:
            pass
    os.replace(tmp, p)
    try:
        if os.name == "posix":
            os.chmod(p, 0o600)
    except OSError:
        pass


def load_json(path, default):
    """Основной файл; при повреждении — .bak."""
    p = Path(path)
    for cand in (p, Path(str(p) + ".bak")):
        try:
            with open(cand, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            continue
    return default


class SingleInstance:
    def __init__(self, port=51877):
        self.sock = None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.bind(("127.0.0.1", port))
            s.listen(1)
            self.sock = s
        except OSError:
            self.sock = None

    def acquired(self):
        return self.sock is not None

    def release(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None


def install(cls, library_file, history_file, settings_file):
    def load_library(self):
        data = load_json(library_file, [])
        if isinstance(data, list):
            return [it for it in data
                    if isinstance(it, dict) and {"name", "eq", "a", "b"} <= set(it)]
        return []

    def save_library_to_file(self):
        try:
            atomic_json(library_file, self.library)
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось сохранить библиотеку:\n{e}")

    cls.load_library = load_library
    cls.save_library_to_file = save_library_to_file

    def load_history(self):
        data = load_json(history_file, [])
        if isinstance(data, list):
            self.history_log = [tuple(r) for r in data
                                if isinstance(r, (list, tuple)) and len(r) == 4]
        else:
            self.history_log = []

    def save_history(self):
        try:
            atomic_json(history_file, self.history_log[-200:])
        except Exception:
            pass

    cls.load_history = load_history
    cls.save_history = save_history

    def _save_settings(self):
        s = dict(getattr(self, "_settings", {}))       # сначала старое
        s.update({                                     # новое перекрывает
            "theme": self.theme,
            "geometry": self.root.geometry(),
            "equation": self.eq_entry.get(),
            "a": self.a_entry.get(),
            "b": self.b_entry.get(),
            "sigma": self.sigma_entry.get(),
            "show_extrema": bool(self.show_extrema.get()),
        })
        s.pop("github_token", None)                    # токен — не в JSON
        self._settings = s
        try:
            atomic_json(settings_file, s)
        except Exception:
            pass

    cls._save_settings = _save_settings

    def save_session(self):
        from tkinter import filedialog
        from datetime import datetime
        fp = filedialog.asksaveasfilename(defaultextension=".json",
                                          filetypes=[("JSON", "*.json")])
        if not fp:
            return
        session = {
            "equation": self.eq_entry.get(),
            "a": self.a_entry.get(), "b": self.b_entry.get(),
            "sigma": self.sigma_entry.get(),
            "view": {"x_min": self.view_x_min, "x_max": self.view_x_max,
                     "y_min": self.view_y_min, "y_max": self.view_y_max},
            "theme": self.theme,
            "timestamp": datetime.now().isoformat(),
        }
        try:
            atomic_json(fp, session)
            messagebox.showinfo("Готово", f"Сессия сохранена:\n{fp}")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось сохранить:\n{e}")

    cls.save_session = save_session

    _orig_init = cls.__init__

    def __init__(self, root):
        lock = SingleInstance()
        if not lock.acquired():
            messagebox.showwarning("Уже запущено",
                                   "Вторая копия приложения закрыта,\n"
                                   "чтобы не портить данные.\n\n"
                                   "Используйте уже открытое окно.")
            try:
                root.destroy()
            except Exception:
                pass
            raise SystemExit(0)
        self._nm_lock = lock
        _orig_init(self, root)
        st = getattr(self, "stats", None)
        path = getattr(st, "path", None)
        if st is not None and path:
            st.save = lambda p=path, s=st: atomic_json(p, s.data)

    cls.__init__ = __init__

    _orig_close = cls.on_closing

    def on_closing(self):
        try:
            _orig_close(self)
        finally:
            lk = getattr(self, "_nm_lock", None)
            if lk:
                lk.release()

    cls.on_closing = on_closing
    return cls