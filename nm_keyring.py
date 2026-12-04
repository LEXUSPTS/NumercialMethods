import json
from pathlib import Path

SERVICE = "NumericalMethods"
KEY = "github_token"


def _kr():
    try:
        import keyring
        return keyring
    except Exception:
        return None


def get_token():
    kr = _kr()
    if kr:
        try:
            return kr.get_password(SERVICE, KEY) or ""
        except Exception:
            pass
    return ""


def set_token(token):
    token = (token or "").strip()
    kr = _kr()
    if kr and token:
        try:
            kr.set_password(SERVICE, KEY, token)
            return True, "Токен сохранён в системном хранилище"
        except Exception as ex:
            return False, "keyring недоступен: %s" % ex
    if not token:
        return delete_token()
    return False, "Установи пакет keyring: pip install keyring"


def delete_token():
    kr = _kr()
    if kr:
        try:
            kr.delete_password(SERVICE, KEY)
        except Exception:
            pass
    return True, "Токен удалён"


def scrub_settings(settings_file):
    p = Path(settings_file)
    if not p.exists():
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return False
    changed = False
    for k in ("github_token", "token", "gist_token"):
        if k in data:
            val = data.pop(k)
            changed = True
            if val and _kr():
                try:
                    _kr().set_password(SERVICE, KEY, str(val))
                except Exception:
                    pass
    if changed:
        try:
            from nm_store import atomic_json
            atomic_json(p, data)
        except Exception:
            p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return changed


def install(cls, settings_file):
    try:
        scrub_settings(settings_file)
    except Exception:
        pass

    _prev_save = cls._save_settings

    def _save_settings(self):
        try:
            s = dict(getattr(self, "_settings", {}))
            for k in ("github_token", "token", "gist_token"):
                s.pop(k, None)
            self._settings = s
        except Exception:
            pass
        return _prev_save(self)
    cls._save_settings = _save_settings

    # чтение токена — из keyring
    def get_github_token(self):
        return get_token()
    cls.get_github_token = get_github_token

    # запись токена — в keyring
    def set_github_token(self, token):
        ok, msg = set_token(token)
        try:
            self.status_var.set(("✅ " if ok else "⚠ ") + msg)
        except Exception:
            pass
        return ok
    cls.set_github_token = set_github_token

    return cls