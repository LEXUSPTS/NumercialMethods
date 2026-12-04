# nm_update.py — безопасное обновление: SHA256 + запрет из исходников
import hashlib
import os
import re
import sys
import tkinter as tk
from tkinter import messagebox

try:
    import urllib.request
except Exception:
    urllib = None


def is_frozen():
    """True только в собранном .exe (PyInstaller/Nuitka)."""
    return getattr(sys, "frozen", False) or hasattr(sys, "_MEIPASS")


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def extract_hashes(release_body):
    """Ищет в описании релиза строки вида:  NumericalMethods.exe  SHA256: <hex>"""
    out = {}
    if not release_body:
        return out
    for line in release_body.splitlines():
        m = re.search(r"([\w.\-]+\.exe)\s+SHA256:\s*([0-9a-fA-F]{64})", line)
        if m:
            out[m.group(1).lower()] = m.group(2).lower()
    return out


def verify_exe(path, expected_hex):
    """Сверяет хеш скачанного файла с опубликованным."""
    if not expected_hex:
        return False, "В релизе не указан SHA256 — обновление отклонено"
    actual = sha256_of(path)
    if actual != expected_hex.lower():
        return False, ("Хеш не совпадает!\n\nОжидался: %s\nПолучен:  %s\n\n"
                       "Файл мог быть подменён. Обновление отменено." % (expected_hex, actual))
    return True, "Хеш совпадает ✓"


def install(cls, update_repo_attr="UPDATE_REPO"):
    def check_and_offer_update(self):
        repo = getattr(self, update_repo_attr, "") or ""
        if not repo.strip():
            return  # автообновление выключено

        # ── защита 1: нельзя обновляться из исходников ──
        if not is_frozen():
            try:
                self.status_var.set("⚠ Автообновление доступно только в собранном .exe")
            except Exception:
                pass
            return

        if urllib is None:
            return

        try:
            url = "https://api.github.com/repos/%s/releases/latest" % repo.strip()
            req = urllib.request.Request(url, headers={"User-Agent": "NumericalMethods"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return  # нет сети — молча пропускаем

        tag = data.get("tag_name", "")
        body = data.get("body", "")
        assets = data.get("assets", [])
        if not tag or not assets:
            return

        cur = getattr(self, "VERSION", "0.0.0")
        if tag.lstrip("v") == cur.lstrip("v"):
            return  # уже последняя версия

        hashes = extract_hashes(body)
        exe_asset = None
        for a in assets:
            nm = a.get("name", "").lower()
            if nm.endswith(".exe") and "windows" in nm or nm == "numericalmethods.exe":
                exe_asset = a
                break
        if not exe_asset:
            exe_asset = assets[0]

        fname = exe_asset.get("name", "update.exe")
        expected = hashes.get(fname.lower(), "")

        msg = ("Доступна версия %s\n\n" % tag +
               ("🔒 Хеш будет проверен перед установкой\n" if expected
                else "⚠ В релизе нет SHA256 — установка небезопасна\n") +
               "\nОбновить?")
        if not messagebox.askyesno("Обновление", msg):
            return

        # ── защита 2: качаем во временный файл, проверяем хеш, потом подменяем ──
        import tempfile
        tmp = os.path.join(tempfile.gettempdir(), fname)
        try:
            urllib.request.urlretrieve(exe_asset["browser_download_url"], tmp)
        except Exception as ex:
            messagebox.showerror("Ошибка", "Не удалось скачать:\n%s" % ex)
            return

        ok, why = verify_exe(tmp, expected)
        if not ok:
            try:
                os.remove(tmp)
            except Exception:
                pass
            messagebox.showerror("Обновление отменено", why)
            return

        # подмена через bat после выхода
        current = sys.executable
        bat = os.path.join(tempfile.gettempdir(), "nm_update.bat")
        with open(bat, "w", encoding="ascii") as fh:
            fh.write('@echo off\nping 127.0.0.1 -n 2 > nul\n')
            fh.write('move /Y "%s" "%s"\n' % (tmp, current))
            fh.write('start "" "%s"\ndel "%%~f0"\n' % current)
        os.startfile(bat)
        self.root.destroy()

    cls.check_and_offer_update = check_and_offer_update

    # вызов при старте (с задержкой, чтобы окно успело появиться)
    _orig_init = cls.__init__

    def __init__(self, root):
        _orig_init(self, root)
        try:
            self.root.after(2500, lambda: self.check_and_offer_update())
        except Exception:
            pass
    cls.__init__ = __init__
    return cls


import json  # noqa: E402  (используется в check_and_offer_update)