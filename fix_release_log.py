# fix_release_log.py — логгер: guard по каталогу + close_logging + защита от двойного хука
from pathlib import Path
import py_compile

p = Path("nm_release.py")
s = p.read_text(encoding="utf-8")
orig = s
log = []

OLD = '''_LOG_READY = False


def log_dir(base: Optional[Path] = None) -> Path:
    d = Path(base or os.environ.get("NM_DATA", HERE)) / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def setup_logging(base: Optional[Path] = None, level=logging.INFO, console=False) -> logging.Logger:
    """Идемпотентная настройка. Пишет в logs/app.log с ротацией 5×2 МБ."""
    global _LOG_READY
    lg = logging.getLogger(APP_NAME)
    if _LOG_READY:
        return lg
    lg.setLevel(level)
    lg.propagate = False
    fh = logging.handlers.RotatingFileHandler(
        str(log_dir(base) / "app.log"), maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"))
    lg.addHandler(fh)
    if console:
        sh = logging.StreamHandler()
        sh.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
        lg.addHandler(sh)
    v = get_version()
    lg.info("═" * 60)
    lg.info("СЕССИЯ %s v%s build %s | Python %s | %s",
            APP_NAME, v["version"], v.get("build"), platform.python_version(), platform.platform())
    _install_excepthook(lg)
    _LOG_READY = True
    return lg'''

NEW = '''_LOG_READY = False
_LOG_BASE = None
_HOOK_INSTALLED = False


def log_dir(base: Optional[Path] = None) -> Path:
    d = Path(base or os.environ.get("NM_DATA", HERE)) / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def close_logging():
    """Закрыть обработчики. Обязательно перед удалением временного каталога,
    иначе на Windows открытый app.log не даёт удалить папку."""
    global _LOG_READY, _LOG_BASE
    lg = logging.getLogger(APP_NAME)
    for h in list(lg.handlers):
        try:
            h.flush(); h.close()
        except Exception:
            pass
        lg.removeHandler(h)
    _LOG_READY = False
    _LOG_BASE = None


def setup_logging(base: Optional[Path] = None, level=logging.INFO, console=False,
                  force=False) -> logging.Logger:
    """Идемпотентно в пределах ОДНОГО каталога.

    Было: guard глобальный и игнорировал base. main() инициализировал лог в HERE,
    затем selftest(tmp) получал ранний return — файл в tmp не создавался.
    Стало: guard привязан к пути; при смене каталога обработчики переставляются.
    """
    global _LOG_READY, _LOG_BASE, _HOOK_INSTALLED
    lg = logging.getLogger(APP_NAME)
    resolved = str(Path(base or os.environ.get("NM_DATA", HERE)).resolve())
    if _LOG_READY and _LOG_BASE == resolved and not force:
        return lg
    for h in list(lg.handlers):
        try:
            h.flush(); h.close()
        except Exception:
            pass
        lg.removeHandler(h)
    lg.setLevel(level)
    lg.propagate = False
    fh = logging.handlers.RotatingFileHandler(
        str(log_dir(base) / "app.log"), maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"))
    lg.addHandler(fh)
    if console:
        sh = logging.StreamHandler()
        sh.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
        lg.addHandler(sh)
    v = get_version()
    lg.info("═" * 60)
    lg.info("СЕССИЯ %s v%s build %s | Python %s | %s",
            APP_NAME, v["version"], v.get("build"), platform.python_version(), platform.platform())
    if not _HOOK_INSTALLED:
        _install_excepthook(lg)
        _HOOK_INSTALLED = True
    _LOG_READY = True
    _LOG_BASE = resolved
    return lg'''

if OLD in s:
    s = s.replace(OLD, NEW, 1)
    log.append("setup_logging: guard по каталогу + close_logging")
elif "_LOG_BASE" in s:
    log.append("setup_logging: уже исправлено")
else:
    log.append("setup_logging: НЕ НАЙДЕНО")

OLD_FIN = '''    finally:
        shutil.rmtree(tmp, ignore_errors=True)'''
NEW_FIN = '''    finally:
        try:
            close_logging()
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)'''
if OLD_FIN in s:
    s = s.replace(OLD_FIN, NEW_FIN, 1)
    log.append("selftest: закрытие лога перед удалением tmp")
elif "close_logging()" in s.split("def selftest")[-1]:
    log.append("selftest: уже исправлено")
else:
    log.append("selftest: НЕ НАЙДЕНО")

if s != orig:
    p.write_text(s, encoding="utf-8")
    print("ЗАПИСАНО")
else:
    print("БЕЗ ИЗМЕНЕНИЙ")
for x in log:
    print("  ", x)

try:
    py_compile.compile(str(p), doraise=True)
    print("SYNTAX OK")
except Exception as ex:
    print("SYNTAX ERROR:", ex)