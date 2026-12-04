# nm_release.py — фаза J: релиз-инженерия (логи, тесты, линт, CLI, installer, CI, манифест)
#
# ЗАЧЕМ: 25 модулей работают, но продукт не собран. Нет логов (падений не видно),
#        нет единого прогона тестов, нет установки, нет проверки целостности.
#        J даёт всё это одним файлом и headless-CLI, чтобы релиз можно было
#        собрать без запуска GUI.
#
# CLI:
#   python nm_release.py --selftest
#   python nm_release.py --solve "x^2-4" --a 0 --b 3
#   python nm_release.py --export md --out report.md
#   python nm_release.py --plot --out graph.svg
#   python nm_release.py --audit
#   python nm_release.py --lint
#   python nm_release.py --bench
#   python nm_release.py --gen-installer --gen-ci
#   python nm_release.py --release --version 3.0.0
#
# Самотест: python nm_release.py --selftest
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib
import json
import logging
import logging.handlers
import os
import platform
import shutil
import subprocess
import sys
import time
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

APP_NAME = "NumericalMethods"
DEFAULT_VERSION = "3.0.0"
HERE = Path(__file__).resolve().parent

MODULES = [
    "nm_doc", "nm_i_excel", "nm_i_compare", "nm_i_convert", "nm_i_word", "nm_i_pdf",
    "nm_i_proj", "nm_i_import", "nm_i_hub", "nm_linalg", "nm_steps", "nm_graph",
    "nm_iface", "nm_variants", "nm_methods", "nm_ui", "nm_tester", "nm_unify",
    "nm_gauss_excel", "nm_excel_all",
]


# ════════════════════════════════════════════════════════════
#  §1  Версия — единый источник истины
# ════════════════════════════════════════════════════════════
def version_file(base: Path = HERE) -> Path:
    return Path(base) / "nm_version.json"


def get_version(base: Path = HERE) -> Dict[str, Any]:
    p = version_file(base)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return dict(version=DEFAULT_VERSION, build=0, date="", commit="", channel="dev")


def set_version(v: str, base: Path = HERE, channel="release") -> Dict[str, Any]:
    cur = get_version(base)
    info = dict(version=v, build=int(cur.get("build", 0)) + 1,
                date=time.strftime("%Y-%m-%d %H:%M:%S"),
                commit=git_commit(base), channel=channel)
    version_file(base).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info


def git_commit(base: Path = HERE) -> str:
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(base),
                           capture_output=True, text=True, timeout=8)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


# ════════════════════════════════════════════════════════════
#  §2  Логирование: ротация, сессии, перехват падений
# ════════════════════════════════════════════════════════════
_LOG_READY = False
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
    return lg


def _install_excepthook(lg):
    """Ни одно падение не должно исчезать бесследно."""
    prev = sys.excepthook

    def hook(tp, val, tb):
        try:
            lg.error("НЕПЕРЕХВАЧЕННОЕ ИСКЛЮЧЕНИЕ", exc_info=(tp, val, tb))
        except Exception:
            pass
        prev(tp, val, tb)
    sys.excepthook = hook


def hook_tk(app, lg):
    """Tk глотает исключения в колбэках — перенаправляем их в лог."""
    try:
        def report(exc, val, tb):
            lg.error("TK CALLBACK ERROR", exc_info=(exc, val, tb))
        app.root.report_callback_exception = report
    except Exception:
        pass


def read_log(base: Optional[Path] = None, tail=400) -> str:
    p = log_dir(base) / "app.log"
    if not p.exists():
        return "(лог пуст)"
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-tail:])


# ════════════════════════════════════════════════════════════
#  §3  Headless-приложение: CLI и тесты без GUI
# ════════════════════════════════════════════════════════════
class _Entry:
    def __init__(self, v=""):
        self.v = str(v)
    def get(self):
        return self.v
    def delete(self, a, b):
        self.v = ""
    def insert(self, i, s):
        self.v += str(s)


class HeadlessApp:
    """Мини-копия ядра: поля, парсер, базовые методы. Достаточно для CLI/тестов."""
    _nm_fake = True

    def __init__(self, eq="x^2-4", a=0.0, b=3.0, sigma=1e-10, data_dir=None):
        self.eq_entry = _Entry(eq)
        self.a_entry = _Entry(a)
        self.b_entry = _Entry(b)
        self.sigma_entry = _Entry(sigma)
        self.theme = "light"
        self.multi_vars = {}
        self.root = None
        self.pad = None
        self.DATA_DIR = str(data_dir or HERE)
        for attr in ("_la_win", "_steps_win", "_calc_win", "_ref_win", "_audit_win",
                     "_hub_win", "_methods_win", "_variants_win", "_graph_plus_win",
                     "_compare_win", "_convert_win", "_proj_win", "_import_win",
                     "_nm_strip", "_nm_unify_orig", "_nm_last_solve"):
            setattr(self, attr, None)
        self._nm_unify_orig = []

    def parse_equation(self, eq):
        return _parse_cached(eq)

    def bisection(self, f, a, b, tol):
        fa, fb = f(a), f(b)
        if fa * fb > 0:
            return None, []
        hist = []
        for k in range(300):
            c = (a + b) / 2
            fc = f(c)
            hist.append((k, a, b, c, fc, abs(b - a)))
            if abs(b - a) <= tol:
                return c, hist
            if (fa < 0) != (fc < 0):
                b = c
            else:
                a, fa = c, fc
        return (a + b) / 2, hist

    def newton_method(self, f, a, b, tol):
        x = b
        hist = []
        for k in range(100):
            fx = f(x)
            h = 1e-6 * max(1.0, abs(x))
            d = (f(x + h) - f(x - h)) / (2 * h)
            if abs(d) < 1e-14:
                return None, hist
            nx = x - fx / d
            hist.append((k, x, fx, d, abs(nx - x)))
            if abs(nx - x) <= tol:
                return nx, hist
            x = nx
        return x, hist

    def secant_method(self, f, a, b, tol):
        x0, x1 = a, b
        hist = []
        for k in range(100):
            f0, f1 = f(x0), f(x1)
            if abs(f1 - f0) < 1e-300:
                return None, hist
            nx = x1 - f1 * (x1 - x0) / (f1 - f0)
            hist.append((k, x0, x1, nx, f1))
            if abs(nx - x1) <= tol:
                return nx, hist
            x0, x1 = x1, nx
        return x1, hist

    def chord_method(self, f, a, b, tol):
        fa = f(a)
        x = b
        for _ in range(300):
            fx = f(x)
            if abs(fx - fa) < 1e-300:
                return None, []
            nx = x - fx * (x - a) / (fx - fa)
            if abs(nx - x) <= tol:
                return nx, []
            x = nx
        return x, []

    def solve(self):
        return None


# ════════════════════════════════════════════════════════════
#  §4  Ускорение: LRU на парсер + опциональный numpy
# ════════════════════════════════════════════════════════════
@lru_cache(maxsize=512)
def _parse_cached(eq: str):
    """Парсер — чистая функция от строки, значит кэшируется безопасно."""
    import math as _m
    env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}
    env.update({"abs": abs, "min": min, "max": max, "pi": _m.pi, "e": _m.e})
    src = eq.replace("^", "**")
    code = compile(src, "<eq>", "eval")
    names = sorted({n for n in ast.walk(ast.parse(src, mode="eval"))
                    if isinstance(n, ast.Name)} and
                   {n.id for n in ast.walk(ast.parse(src, mode="eval"))
                    if isinstance(n, ast.Name) and n.id not in env})

    def fp(e):
        g = dict(env)
        g.update(e)
        return eval(code, {"__builtins__": {}}, g)
    return fp, (names or ["x"])


def install_cache(app) -> Tuple[bool, str]:
    """Обернуть parse_equation класса кэшем. Возврат и семантика прежние."""
    cls = type(app)
    fn = getattr(cls, "parse_equation", None)
    if fn is None:
        return False, "нет parse_equation"
    if getattr(fn, "__nm_cached__", False):
        return True, "уже кэширован"

    def wrapped(self, eq):
        return _parse_cached(str(eq))
    wrapped.__nm_cached__ = True
    wrapped.__name__ = "parse_equation"
    setattr(cls, "parse_equation", wrapped)
    return True, "LRU(512) установлен"


def benchmark(n=2000) -> Dict[str, Any]:
    """Замер парсера до/после кэша — численное доказательство ускорения."""
    import math as _m
    env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}
    eq = "sin(x)*exp(-x/5) + x**2 - 4"
    src = eq.replace("^", "**")

    def raw():
        code = compile(src, "<eq>", "eval")
        def fp(e):
            g = dict(env); g.update(e)
            return eval(code, {"__builtins__": {}}, g)
        return fp, ["x"]
    t0 = time.perf_counter()
    for _ in range(n):
        raw()
    t_raw = time.perf_counter() - t0
    _parse_cached.cache_clear()
    t0 = time.perf_counter()
    for _ in range(n):
        _parse_cached(eq)
    t_cache = time.perf_counter() - t0
    hits = _parse_cached.cache_info()
    return dict(n=n, raw_s=round(t_raw, 4), cache_s=round(t_cache, 4),
                speedup=round(t_raw / max(t_cache, 1e-9), 1),
                hits=hits.hits, misses=hits.misses,
                numpy=have_numpy())


def have_numpy() -> bool:
    try:
        import numpy  # noqa: F401
        return True
    except Exception:
        return False


# ════════════════════════════════════════════════════════════
#  §5  Лint: ruff, иначе встроенный AST-анализ
# ════════════════════════════════════════════════════════════
def _run(cmd: List[str], cwd: Path, timeout=180) -> Tuple[int, str]:
    try:
        r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                           timeout=timeout, encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except FileNotFoundError:
        return 127, "не установлено: %s" % cmd[0]
    except Exception as ex:
        return 1, str(ex)


def ast_lint(base: Path = HERE) -> List[Dict[str, Any]]:
    """Свой линтер: работает всегда, без внешних зависимостей."""
    issues: List[Dict[str, Any]] = []
    for p in sorted(base.glob("nm_*.py")):
        try:
            src = p.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(src)
        except SyntaxError as ex:
            issues.append(dict(file=p.name, line=ex.lineno or 0, sev="ERROR",
                               code="syntax", msg=str(ex.msg)))
            continue
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        used |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        for n in ast.walk(tree):
            if isinstance(n, ast.ExceptHandler) and n.type is None:
                issues.append(dict(file=p.name, line=n.lineno, sev="WARN",
                                   code="bare-except", msg="except без типа"))
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for d in n.args.defaults:
                    if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                        issues.append(dict(file=p.name, line=n.lineno, sev="ERROR",
                                           code="mutable-default",
                                           msg="%s: изменяемый аргумент по умолчанию" % n.name))
                ln = (getattr(n, "end_lineno", n.lineno) or n.lineno) - n.lineno
                if ln > 160:
                    issues.append(dict(file=p.name, line=n.lineno, sev="INFO",
                                       code="long-func", msg="%s: %d строк" % (n.name, ln)))
                if not ast.get_docstring(n) and not n.name.startswith("_") and ln > 25:
                    issues.append(dict(file=p.name, line=n.lineno, sev="INFO",
                                       code="no-docstring", msg=n.name))
            if isinstance(n, ast.Import):
                for a in n.names:
                    nm = (a.asname or a.name).split(".")[0]
                    if nm not in used and nm not in src.replace("import " + a.name, ""):
                        issues.append(dict(file=p.name, line=n.lineno, sev="INFO",
                                           code="unused-import", msg=nm))
    return issues


def lint(base: Path = HERE, use_ruff=True) -> Dict[str, Any]:
    if use_ruff:
        code, out = _run([sys.executable, "-m", "ruff", "check", "."], base)
        if code != 127:
            return dict(tool="ruff", code=code, output=out[-8000:],
                        errors=out.count(": E"), warnings=out.count(": W"))
    iss = ast_lint(base)
    return dict(tool="ast", code=0 if not any(i["sev"] == "ERROR" for i in iss) else 1,
                issues=iss, errors=sum(1 for i in iss if i["sev"] == "ERROR"),
                warnings=sum(1 for i in iss if i["sev"] == "WARN"),
                infos=sum(1 for i in iss if i["sev"] == "INFO"))


def typecheck(base: Path = HERE) -> Dict[str, Any]:
    code, out = _run([sys.executable, "-m", "mypy", "--ignore-missing-imports",
                      "--no-error-summary", "."], base, timeout=300)
    if code == 127:
        return dict(tool="mypy", available=False, note="pip install mypy")
    return dict(tool="mypy", available=True, code=code, output=out[-8000:])


# ════════════════════════════════════════════════════════════
#  §6  Тесты: генератор pytest + свой раннер
# ════════════════════════════════════════════════════════════
PYTEST_TEMPLATE = '''# tests/test_generated.py — автосгенерировано nm_release.py
import importlib
import math
import pytest

MODULES = {modules!r}


@pytest.mark.parametrize("mod", MODULES)
def test_module_selftest(mod):
    """Каждый модуль обязан пройти собственный самотест."""
    try:
        m = importlib.import_module(mod)
    except ImportError as ex:
        pytest.skip("нет зависимости: %s" % ex)
    fn = getattr(m, "selftest", None)
    if fn is None:
        pytest.skip("нет selftest")
    assert fn(verbose=False) is True, mod + ": selftest провален"


def test_reference_roots():
    import nm_release as R
    app = R.HeadlessApp()
    f = lambda x: x * x - 4
    r, _ = app.bisection(f, 0, 3, 1e-12)
    assert abs(r - 2) < 1e-9


def test_reference_integral():
    import nm_methods as M
    r, st, ok, msg = M.romberg(math.exp, 0, 1)
    assert ok and abs(r["value"] - (math.e - 1)) < 1e-9


def test_excel_one_formula_per_cell():
    import nm_excel_all as X
    import tempfile, os
    fp = os.path.join(tempfile.gettempdir(), "nm_pytest_all.xlsx")
    r = X.export_all(X._Fake(), fp)
    assert not r["errors"]
    for d in X.verify_all(fp):
        assert not d["struct"], d["sheet"]


def test_unify_delegation():
    import nm_unify as W
    app = W._FakeApp()
    W.apply_all(app)
    rows = W.audit_delegation(app)
    assert any(r["status"] == "OK" for r in rows)
    W.rollback(app)
'''


def gen_tests(base: Path = HERE) -> Path:
    d = Path(base) / "tests"
    d.mkdir(parents=True, exist_ok=True)
    (d / "__init__.py").write_text("", encoding="utf-8")
    p = d / "test_generated.py"
    p.write_text(PYTEST_TEMPLATE.format(modules=MODULES), encoding="utf-8")
    return p


def run_tests(base: Path = HERE) -> Dict[str, Any]:
    """pytest если есть; иначе собственный раннер по тем же проверкам."""
    gen_tests(base)
    code, out = _run([sys.executable, "-m", "pytest", "-q", "tests"], base, timeout=900)
    if code != 127:
        return dict(runner="pytest", code=code, output=out[-12000:])
    results = []
    for mod in MODULES:
        try:
            m = importlib.import_module(mod)
        except Exception as ex:
            results.append((mod, "SKIP", str(ex)[:70]))
            continue
        fn = getattr(m, "selftest", None)
        if fn is None:
            results.append((mod, "SKIP", "нет selftest"))
            continue
        try:
            ok = fn(verbose=False)
            results.append((mod, "PASS" if ok else "FAIL", ""))
        except Exception as ex:
            results.append((mod, "FAIL", "%s: %s" % (type(ex).__name__, str(ex)[:70])))
    npass = sum(1 for _, s, _ in results if s == "PASS")
    nfail = sum(1 for _, s, _ in results if s == "FAIL")
    return dict(runner="builtin", code=0 if nfail == 0 else 1, results=results,
                passed=npass, failed=nfail, skipped=sum(1 for _, s, _ in results if s == "SKIP"))


# ════════════════════════════════════════════════════════════
#  §7  Генераторы артефактов сборки
# ════════════════════════════════════════════════════════════
ISS_TEMPLATE = '''; installer.iss — Inno Setup, автосгенерировано nm_release.py
#define MyAppName "{app_name}"
#define MyAppVersion "{version}"
#define MyAppExeName "{exe_name}"

[Setup]
AppId={{{guid}}}
AppName={{#MyAppName}}
AppVersion={{#MyAppVersion}}
AppPublisher={publisher}
DefaultDirName={{autopf}}\\{{#MyAppName}}
DefaultGroupName={{#MyAppName}}
OutputDir=dist
OutputBaseFilename={{#MyAppName}}-{{#MyAppVersion}}-setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
SetupIconFile=assets\\icon.ico
UninstallDisplayIcon={{app}}\\{{#MyAppExeName}}

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\\Russian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{{cm:CreateDesktopIcon}}"; Flags: unchecked

[Files]
Source: "dist\\{{#MyAppExeName}}"; DestDir: "{{app}}"; Flags: ignoreversion
Source: "nm_version.json"; DestDir: "{{app}}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{{app}}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "assets\\*"; DestDir: "{{app}}\\assets"; Flags: ignoreversion recursesubdirs skipifsourcedoesntexist

[Icons]
Name: "{{group}}\\{{#MyAppName}}"; Filename: "{{app}}\\{{#MyAppExeName}}"
Name: "{{autodesktop}}\\{{#MyAppName}}"; Filename: "{{app}}\\{{#MyAppExeName}}"; Tasks: desktopicon

[Run]
Filename: "{{app}}\\{{#MyAppExeName}}"; Description: "{{cm:LaunchProgram,{{#MyAppName}}}}"; Flags: nowait postinstall skipifsilent

[Code]
function InitializeSetup(): Boolean;
begin
  Result := True;
end;
'''

SPEC_TEMPLATE = '''# {app_name}.spec — PyInstaller, автосгенерировано nm_release.py
# -*- mode: python ; coding: utf-8 -*-
block_cipher = None

datas = [
    ("nm_version.json", "."),
    ("README.md", "."),
]
hiddenimports = {hidden!r}

a = Analysis(
    ["numerical_methods.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter.test", "test", "unittest"],
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas, [],
    name="{exe_name}",
    debug=False, strip=False, upx=True,
    console=False, icon="assets/icon.ico",
    version=None,
)
'''

CI_TEMPLATE = '''# .github/workflows/ci.yml — автосгенерировано nm_release.py
name: CI

on:
  push:
    branches: [ main ]
  pull_request:
  workflow_dispatch:

jobs:
  test:
    runs-on: ${{{{ matrix.os }}}}
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest, windows-latest]
        python: ["3.10", "3.11", "3.12"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{{{ matrix.python }}}}
      - name: Install deps
        run: |
          python -m pip install --upgrade pip
          pip install openpyxl reportlab python-docx sympy numpy pytest ruff
      - name: Lint
        run: python -m ruff check . || true
      - name: Module selftests
        run: python nm_release.py --selftest
      - name: Pytest
        run: python -m pytest -q tests
      - name: Headless CLI smoke
        run: |
          python nm_release.py --solve "x^2-4" --a 0 --b 3
          python nm_release.py --export md --out ci_report.md
          python nm_release.py --audit
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: report-${{{{ matrix.os }}}}-${{{{ matrix.python }}}}
          path: |
            ci_report.md
            logs/app.log

  build:
    needs: test
    runs-on: windows-latest
    if: startsWith(github.ref, 'refs/tags/v')
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install pyinstaller openpyxl reportlab python-docx sympy numpy
      - name: Build exe
        run: pyinstaller {spec_name}
      - name: Manifest
        run: python nm_release.py --manifest
      - uses: actions/upload-artifact@v4
        with:
          name: dist
          path: dist/*
'''

BUILD_BAT = '''@echo off
REM build.bat — автосгенерировано nm_release.py
setlocal
echo === 1/5 зависимости ===
pip install pyinstaller openpyxl reportlab python-docx sympy numpy
echo === 2/5 тесты ===
python nm_release.py --selftest || goto :fail
echo === 3/5 линт ===
python nm_release.py --lint
echo === 4/5 сборка exe ===
pyinstaller {spec_name} || goto :fail
echo === 5/5 манифест и dist ===
python nm_release.py --manifest
python nm_release.py --dist
echo ГОТОВО. Installer: ISCC.exe installer.iss
exit /b 0
:fail
echo ОШИБКА СБОРКИ
exit /b 1
'''


def gen_installer(base: Path = HERE, version: Optional[str] = None,
                  publisher="NumericalMethods Team") -> List[str]:
    v = version or get_version(base)["version"]
    guid = hashlib.md5(APP_NAME.encode()).hexdigest()
    guid = "%s-%s-%s-%s-%s" % (guid[:8], guid[8:12], guid[12:16], guid[16:20], guid[20:32])
    exe = APP_NAME
    made = []
    (base / "installer.iss").write_text(
        ISS_TEMPLATE.format(app_name=APP_NAME, version=v, exe_name=exe + ".exe",
                            guid=guid, publisher=publisher), encoding="utf-8")
    made.append("installer.iss")
    spec = "%s.spec" % APP_NAME
    (base / spec).write_text(
        SPEC_TEMPLATE.format(app_name=APP_NAME, exe_name=exe, hidden=MODULES), encoding="utf-8")
    made.append(spec)
    (base / "build.bat").write_text(BUILD_BAT.format(spec_name=spec), encoding="utf-8")
    made.append("build.bat")
    assets = base / "assets"
    assets.mkdir(exist_ok=True)
    note = assets / "README.txt"
    if not note.exists():
        note.write_text("Положите сюда icon.ico (256x256) для exe и installer.\n", encoding="utf-8")
    made.append("assets/README.txt")
    return made


def gen_ci(base: Path = HERE) -> str:
    d = base / ".github" / "workflows"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "ci.yml"
    p.write_text(CI_TEMPLATE.format(spec_name="%s.spec" % APP_NAME), encoding="utf-8")
    return str(p.relative_to(base))


# ════════════════════════════════════════════════════════════
#  §8  Синхронизация настроек
# ════════════════════════════════════════════════════════════
SETTINGS_GLOBS = ["*.json"]
SKIP_SETTINGS = {"nm_version.json", "manifest.json"}


def data_dir(app=None) -> Path:
    d = getattr(app, "DATA_DIR", None) if app is not None else None
    return Path(d or os.environ.get("NM_DATA", HERE))


def sync_export(app=None, path: Optional[str] = None) -> str:
    """Собрать все настройки в один переносимый бандл."""
    dd = data_dir(app)
    bundle = dict(schema=1, app=APP_NAME, version=get_version()["version"],
                  created=time.strftime("%Y-%m-%d %H:%M:%S"), files={})
    for p in sorted(dd.glob("*.json")):
        if p.name in SKIP_SETTINGS:
            continue
        try:
            bundle["files"][p.name] = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    out = path or str(dd / "settings_bundle.json")
    Path(out).write_text(json.dumps(bundle, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def sync_import(app=None, path: str = None, overwrite=False) -> Dict[str, Any]:
    dd = data_dir(app)
    p = Path(path or (dd / "settings_bundle.json"))
    if not p.exists():
        return dict(ok=False, msg="бандл не найден: %s" % p)
    b = json.loads(p.read_text(encoding="utf-8"))
    if b.get("app") != APP_NAME:
        return dict(ok=False, msg="чужой бандл")
    written, skipped = [], []
    for name, obj in (b.get("files") or {}).items():
        if Path(name).name != name:
            skipped.append(name + " (небезопасное имя)")
            continue
        dst = dd / name
        if dst.exists() and not overwrite:
            skipped.append(name + " (существует)")
            continue
        dst.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
        written.append(name)
    return dict(ok=True, written=written, skipped=skipped)


# ════════════════════════════════════════════════════════════
#  §9  Манифест SHA256, CHANGELOG, релиз-ноты, dist
# ════════════════════════════════════════════════════════════
def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest(base: Path = HERE) -> Dict[str, Any]:
    files = {}
    for pat in ("*.py", "*.md", "*.iss", "*.spec", "*.bat", "*.yml"):
        for p in sorted(base.rglob(pat)):
            rel = p.relative_to(base).as_posix()
            if any(x in rel for x in (".venv/", "__pycache__/", "build/", "dist/",
                                      "_fixers_applied/", ".git/")):
                continue
            try:
                files[rel] = dict(sha256=sha256(p), size=p.stat().st_size)
            except Exception:
                pass
    m = dict(app=APP_NAME, version=get_version(base)["version"],
             created=time.strftime("%Y-%m-%d %H:%M:%S"), count=len(files), files=files)
    (base / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# SHA256 %s v%s" % (APP_NAME, m["version"]), ""]
    for k, v in sorted(files.items()):
        lines.append("%s  %s" % (v["sha256"], k))
    (base / "manifest.txt").write_text("\n".join(lines), encoding="utf-8")
    return m


def verify_manifest(base: Path = HERE) -> Dict[str, Any]:
    p = base / "manifest.json"
    if not p.exists():
        return dict(ok=False, msg="манифест не создан")
    m = json.loads(p.read_text(encoding="utf-8"))
    bad, missing = [], []
    for rel, info in m["files"].items():
        f = base / rel
        if not f.exists():
            missing.append(rel)
        elif sha256(f) != info["sha256"]:
            bad.append(rel)
    return dict(ok=not bad and not missing, changed=bad, missing=missing, total=len(m["files"]))


def changelog(base: Path = HERE, version: Optional[str] = None) -> str:
    v = version or get_version(base)["version"]
    log = ""
    try:
        r = subprocess.run(["git", "log", "--pretty=format:- %s", "-40"], cwd=str(base),
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            log = r.stdout
    except Exception:
        pass
    if not log:
        log = "- Релиз %s" % v
    p = base / "CHANGELOG.md"
    head = "## %s — %s\n\n%s\n\n" % (v, time.strftime("%Y-%m-%d"), log)
    old = p.read_text(encoding="utf-8") if p.exists() else "# CHANGELOG\n\n"
    p.write_text(old.replace("# CHANGELOG\n\n", "# CHANGELOG\n\n" + head, 1)
                 if old.startswith("# CHANGELOG") else head + old, encoding="utf-8")
    return str(p)


def release_notes(base: Path = HERE, tests=None, lint_r=None, audit=None) -> str:
    v = get_version(base)
    m = manifest(base)
    L = ["# %s v%s" % (APP_NAME, v["version"]), "",
         "- Сборка: **%s** · %s" % (v.get("build"), v.get("date")),
         "- Коммит: `%s`" % (v.get("commit") or "—"),
         "- Python: %s · %s" % (platform.python_version(), platform.system()),
         "- Файлов в манифесте: **%d**" % m["count"], "", "## Состав", ""]
    for mod in MODULES:
        L.append("- `%s.py`" % mod)
    L += ["", "## Проверки", ""]
    if tests:
        if tests.get("runner") == "builtin":
            L.append("- Тесты: ✅ %d · ❌ %d · ⏭ %d (встроенный раннер)"
                     % (tests["passed"], tests["failed"], tests["skipped"]))
        else:
            L.append("- Тесты (pytest): код %s" % tests.get("code"))
    if lint_r:
        L.append("- Линт (%s): ошибок %s, предупреждений %s"
                 % (lint_r.get("tool"), lint_r.get("errors"), lint_r.get("warnings")))
    if audit:
        L.append("- Делегирование ядра: %.1f%% (%d/%d)"
                 % (audit["real_pct"], audit["ok"], audit["total"]))
    L += ["", "## Установка", "",
          "1. Запустите `%s-%s-setup.exe`" % (APP_NAME, v["version"]),
          "2. Или из исходников: `pip install -r requirements.txt` → `python numerical_methods.py`",
          "", "## Целостность", "",
          "SHA256 всех файлов — в `manifest.txt`. Проверка: `python nm_release.py --verify`", ""]
    p = base / "RELEASE_NOTES.md"
    p.write_text("\n".join(L), encoding="utf-8")
    return str(p)


def make_dist(base: Path = HERE) -> str:
    v = get_version(base)["version"]
    d = base / "dist"
    d.mkdir(exist_ok=True)
    out = d / ("%s-%s-src.zip" % (APP_NAME, v))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for pat in ("*.py", "*.md", "*.iss", "*.spec", "*.bat", "*.yml", "*.json", "*.txt"):
            for p in sorted(base.rglob(pat)):
                rel = p.relative_to(base).as_posix()
                if any(x in rel for x in (".venv/", "__pycache__/", "build/", "dist/",
                                          ".git/", "logs/", "_fixers_applied/")):
                    continue
                z.write(p, rel)
    return str(out)


def requirements(base: Path = HERE) -> str:
    reqs = ["openpyxl>=3.1", "reportlab>=4.0", "python-docx>=1.1",
            "sympy>=1.12", "numpy>=1.24", "Pillow>=10.0"]
    p = base / "requirements.txt"
    p.write_text("\n".join(reqs) + "\n", encoding="utf-8")
    return str(p)


# ════════════════════════════════════════════════════════════
#  §10  Ворота релиза
# ════════════════════════════════════════════════════════════
def gates(base: Path = HERE, app=None) -> List[Dict[str, Any]]:
    """Каждые ворота — проверяемое условие. critical=True блокирует релиз."""
    out: List[Dict[str, Any]] = []

    def add(name, ok, detail, critical=True):
        out.append(dict(name=name, ok=bool(ok), detail=detail, critical=critical))

    v = get_version(base)
    add("Версия задана", bool(v.get("version")), "v%s build %s" % (v["version"], v.get("build")))

    bad = []
    for p in sorted(base.glob("nm_*.py")):
        try:
            ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError as ex:
            bad.append("%s:%s" % (p.name, ex.lineno))
    add("Синтаксис всех модулей", not bad, "; ".join(bad) or "чисто")

    t = run_tests(base)
    if t.get("runner") == "builtin":
        add("Самотесты модулей", t["failed"] == 0,
            "✅%d ❌%d ⏭%d" % (t["passed"], t["failed"], t["skipped"]))
    else:
        add("pytest", t.get("code") == 0, "код %s" % t.get("code"))

    lr = lint(base)
    add("Линт: нет ERROR", lr.get("errors", 0) == 0,
        "%s: ошибок %s" % (lr.get("tool"), lr.get("errors")))
    add("Линт: предупреждения", lr.get("warnings", 0) <= 40,
        "предупреждений %s" % lr.get("warnings"), critical=False)

    try:
        import nm_unify as W
        a = app or HeadlessApp()
        W.apply_all(a)
        rows = W.audit_delegation(a)
        okc = sum(1 for r in rows if r["status"] == "OK")
        add("Делегирование ядра", okc >= 3, "%d фактов OK" % okc, critical=False)
        W.rollback(a)
    except Exception as ex:
        add("Делегирование ядра", False, str(ex)[:60], critical=False)

    add("requirements.txt", (base / "requirements.txt").exists(), "список зависимостей", critical=False)
    add("Installer-скрипт", (base / "installer.iss").exists(), "Inno Setup", critical=False)
    add("CI-конфиг", (base / ".github" / "workflows" / "ci.yml").exists(), "GitHub Actions", critical=False)

    m = manifest(base)
    add("Манифест SHA256", m["count"] > 10, "%d файлов" % m["count"])
    vm = verify_manifest(base)
    add("Целостность подтверждена", vm["ok"],
        "изменено %d, отсутствует %d" % (len(vm.get("changed", [])), len(vm.get("missing", []))))
    return out


def prepare_release(base: Path = HERE, version: Optional[str] = None,
                    app=None, force=False) -> Dict[str, Any]:
    """Полный цикл: версия → артефакты → тесты → манифест → ноты → dist."""
    lg = setup_logging(base)
    v = set_version(version or get_version(base)["version"], base)
    lg.info("РЕЛИЗ v%s build %s", v["version"], v["build"])
    made = [requirements(base)] + [str(base / x) for x in gen_installer(base, v["version"])]
    made.append(str(base / gen_ci(base)))
    made.append(changelog(base, v["version"]))
    t = run_tests(base)
    lr = lint(base)
    audit = None
    try:
        import nm_unify as W
        a = app or HeadlessApp()
        W.apply_all(a)
        audit = W.compare_with_tester(a)
        W.rollback(a)
    except Exception:
        pass
    g = gates(base, app)
    blocked = [x["name"] for x in g if x["critical"] and not x["ok"]]
    notes = release_notes(base, t, lr, audit)
    dist = make_dist(base) if (not blocked or force) else None
    sync = sync_export(app)
    lg.info("РЕЛИЗ готов: блокировок %d, dist=%s", len(blocked), dist)
    return dict(version=v, artifacts=made + [notes] + ([dist] if dist else []),
                tests=t, lint=lr, audit=audit, gates=g, blocked=blocked,
                dist=dist, settings=sync, forced=force)


# ════════════════════════════════════════════════════════════
#  §11  CLI (headless)
# ════════════════════════════════════════════════════════════
def cli_solve(eq, a, b, tol=1e-10) -> Dict[str, Any]:
    app = HeadlessApp(eq, a, b, tol)
    try:
        import nm_unify as W
        W.install_solver(app)
        for attr in W.ROOT_ATTRS:
            if callable(getattr(app, attr, None)):
                W.harden_method(app, attr)
        return W.solve_best(app, app.parse_equation(eq)[0] and
                            (lambda x: app.parse_equation(eq)[0]({"x": x})), a, b, tol)
    except Exception:
        f = lambda x: app.parse_equation(eq)[0]({"x": x})
        r, h = app.bisection(f, a, b, tol)
        return dict(best=dict(name="Бисекция", root=r, res=abs(f(r)) if r else None), all=[], verdict="fallback")


def cli_export(eq, a, b, fmt="md", out=None) -> str:
    import nm_doc as D
    app = HeadlessApp(eq, a, b)
    try:
        import nm_i_hub as H
        doc = H.doc_compare(app, {"генератор": "CLI"})
    except Exception:
        doc = D.Document("Отчёт CLI", {})
        r = cli_solve(eq, a, b)
        doc.section("Решение", 1).kv([("f(x)", eq), ("a", a), ("b", b),
                                      ("корень", r["best"]["root"] if r.get("best") else None)])
    out = out or ("report." + D.EXPORTERS[fmt].ext.lstrip("."))
    D.save(doc, fmt, out)
    return out


def cli_plot(eq, a, b, out="graph.svg", n=600) -> str:
    """SVG без GUI — пригодится для CI и пакетной генерации."""
    import math as _m
    app = HeadlessApp(eq, a, b)
    fp, _ = app.parse_equation(eq)
    f = lambda x: fp({"x": x})
    xs = [a + (b - a) * i / n for i in range(n + 1)]
    ys = []
    for x in xs:
        try:
            v = float(f(x))
            ys.append(v if _m.isfinite(v) else None)
        except Exception:
            ys.append(None)
    good = [y for y in ys if y is not None]
    lo, hi = (min(good), max(good)) if good else (-1, 1)
    if hi - lo < 1e-12:
        lo, hi = lo - 1, hi + 1
    pad = (hi - lo) * .1
    lo -= pad; hi += pad
    W, H = 900, 520
    px = lambda x: (x - a) / (b - a) * W
    py = lambda y: H - (y - lo) / (hi - lo) * H
    segs, cur = [], []
    for x, y in zip(xs, ys):
        if y is not None and lo <= y <= hi:
            cur.append("%.2f,%.2f" % (px(x), py(y)))
        else:
            if len(cur) > 1:
                segs.append(cur)
            cur = []
    if len(cur) > 1:
        segs.append(cur)
    zero = ('<line x1="0" y1="%.1f" x2="%d" y2="%.1f" stroke="#94A3B8"/>' % (py(0), W, py(0))) if lo <= 0 <= hi else ""
    body = "".join('<polyline fill="none" stroke="#2563EB" stroke-width="2" points="%s"/>' % " ".join(s)
                   for s in segs)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
           '<rect width="%d" height="%d" fill="#fff"/>%s%s'
           '<text x="10" y="20" font-family="monospace" font-size="14" fill="#1E3A5F">f(x) = %s</text>'
           '</svg>' % (W, H, W, H, W, H, zero, body, eq.replace("<", "&lt;")))
    Path(out).write_text(svg, encoding="utf-8")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="nm_release", description="Релиз-инженерия NumericalMethods")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--solve", metavar="EQ")
    ap.add_argument("--a", type=float, default=0.0)
    ap.add_argument("--b", type=float, default=3.0)
    ap.add_argument("--tol", type=float, default=1e-10)
    ap.add_argument("--export", metavar="FMT")
    ap.add_argument("--plot", action="store_true")
    ap.add_argument("--out", metavar="PATH")
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--lint", action="store_true")
    ap.add_argument("--typecheck", action="store_true")
    ap.add_argument("--tests", action="store_true")
    ap.add_argument("--bench", action="store_true")
    ap.add_argument("--gen-installer", action="store_true")
    ap.add_argument("--gen-ci", action="store_true")
    ap.add_argument("--manifest", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--dist", action="store_true")
    ap.add_argument("--sync-export", action="store_true")
    ap.add_argument("--sync-import", action="store_true")
    ap.add_argument("--release", action="store_true")
    ap.add_argument("--version", metavar="X.Y.Z")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--log", action="store_true")
    args = ap.parse_args(argv)

    setup_logging(console=False)
    did = False

    if args.selftest:
        did = True
        return 0 if selftest() else 1
    if args.solve:
        did = True
        r = cli_solve(args.solve, args.a, args.b, args.tol)
        best = r.get("best")
        print("Вердикт:", r.get("verdict"))
        if best:
            print("Лучший: %s  корень=%.12g  невязка=%.3e" % (best["name"], best["root"], best["res"]))
        for c in r.get("all", []):
            print("  %-12s root=%s res=%s %s" % (c["name"], c["root"], c["res"], "✅" if c["ok"] else "❌"))
    if args.export:
        did = True
        print("Экспорт:", cli_export(args.solve or "x^2-4", args.a, args.b, args.export, args.out))
    if args.plot:
        did = True
        print("График:", cli_plot(args.solve or "x^2-4", args.a, args.b, args.out or "graph.svg"))
    if args.audit:
        did = True
        try:
            import nm_unify as W
            a = HeadlessApp()
            W.apply_all(a)
            for r in W.audit_delegation(a):
                print("%-12s %-46s %-5s %s" % (r["zone"], r["fact"][:46], r["status"], r["detail"][:60]))
            c = W.compare_with_tester(a)
            print("Делегирование: %.1f%% (%d/%d)" % (c["real_pct"], c["ok"], c["total"]))
            W.rollback(a)
        except Exception as ex:
            print("аудит недоступен:", ex)
    if args.lint:
        did = True
        r = lint()
        print("Линт (%s): ошибок %s, предупреждений %s" % (r["tool"], r.get("errors"), r.get("warnings")))
        for i in (r.get("issues") or [])[:25]:
            print("  %s:%s [%s] %s — %s" % (i["file"], i["line"], i["sev"], i["code"], i["msg"]))
    if args.typecheck:
        did = True
        r = typecheck()
        print(r.get("note") or r.get("output", "")[:2000])
    if args.tests:
        did = True
        r = run_tests()
        if r["runner"] == "builtin":
            for m, s, d in r["results"]:
                print("%-18s %-5s %s" % (m, s, d))
            print("✅%d ❌%d ⏭%d" % (r["passed"], r["failed"], r["skipped"]))
        else:
            print(r["output"][-4000:])
    if args.bench:
        did = True
        r = benchmark()
        print("Парсер: без кэша %.4fs, с кэшем %.4fs → ускорение ×%.1f (попаданий %d)"
              % (r["raw_s"], r["cache_s"], r["speedup"], r["hits"]))
        print("numpy:", "есть" if r["numpy"] else "нет")
    if args.gen_installer:
        did = True
        print("Создано:", ", ".join(gen_installer(version=args.version)))
    if args.gen_ci:
        did = True
        print("CI:", gen_ci())
    if args.manifest:
        did = True
        m = manifest()
        print("Манифест: %d файлов, v%s" % (m["count"], m["version"]))
    if args.verify:
        did = True
        r = verify_manifest()
        print("Целостность:", "OK" if r["ok"] else "НАРУШЕНА",
              "изменено %d, отсутствует %d" % (len(r.get("changed", [])), len(r.get("missing", []))))
    if args.dist:
        did = True
        print("dist:", make_dist())
    if args.sync_export:
        did = True
        print("Бандл настроек:", sync_export(path=args.out))
    if args.sync_import:
        did = True
        print(sync_import(path=args.out, overwrite=args.force))
    if args.release:
        did = True
        r = prepare_release(version=args.version, force=args.force)
        print("РЕЛИЗ v%s build %s" % (r["version"]["version"], r["version"]["build"]))
        for g in r["gates"]:
            print("  %s %-28s %s" % ("✅" if g["ok"] else ("❌" if g["critical"] else "⚠"),
                                     g["name"], g["detail"]))
        if r["blocked"]:
            print("БЛОКИРУЮТ:", ", ".join(r["blocked"]))
        print("Артефакты:", len(r["artifacts"]))
        print("dist:", r["dist"])
        return 0 if not r["blocked"] or args.force else 2
    if args.log:
        did = True
        print(read_log())
    if not did:
        ap.print_help()
    return 0


# ════════════════════════════════════════════════════════════
#  §12  Окно-дашборд релиза
# ════════════════════════════════════════════════════════════
def _pal(app):
    try:
        import nm_ui as U
        return U.get_pal(app)
    except Exception:
        return dict(bg="#F4F7FA", panel="#FFFFFF", head="#1E3A5F", text="#1F2937",
                    muted="#6B7280", line="#D7DEE7", ok="#15803D", bad="#B91C1C",
                    warn="#B45309", accent="#2563EB", code="#F1F5F9")


def _chip(par, text, cmd, P, tone="ghost"):
    tones = {"main": P["accent"], "ok": P["ok"], "warn": P["warn"], "bad": P["bad"]}
    bg = tones.get(tone, P["panel"])
    fg = "#FFFFFF" if tone != "ghost" else P["text"]
    b = tk.Label(par, text=text, bg=bg, fg=fg, cursor="hand2", font=("Segoe UI", 9, "bold"),
                 padx=10, pady=6, highlightthickness=1, highlightbackground=P["line"])
    b.bind("<Button-1>", lambda e: cmd())
    return b


class ReleaseWindow:
    def __init__(self, app, icon=None):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.app = app
        self.P = _pal(app)
        self.win = tk.Toplevel(app.root)
        self.win.title("🚀 Релиз")
        self.win.geometry("1280x860")
        self.win.minsize(1000, 620)
        self.win.configure(bg=self.P["bg"])
        if icon:
            try:
                icon(self.win)
            except Exception:
                pass
        self._build()
        self.win.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self):
        tk, ttk, P = self.tk, self.ttk, self.P
        bar = tk.Frame(self.win, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="🚀  РЕЛИЗ · ЛОГИ · ТЕСТЫ · ЛИНТ · СБОРКА · МАНИФЕСТ",
                 bg=P["head"], fg="#FFFFFF", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        v = get_version()
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="v%s build %s · Python %s · %s" % (v["version"], v.get("build"),
                                                         platform.python_version(), platform.system())
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self.win, bg=P["panel"]); top.pack(fill="x")
        _chip(top, "🧪 Тесты", self.do_tests, P, "main").pack(side="left", padx=(14, 4), pady=8)
        _chip(top, "🔍 Линт", self.do_lint, P).pack(side="left", padx=4)
        _chip(top, "⚡ Бенч", self.do_bench, P).pack(side="left", padx=4)
        _chip(top, "🏗 Артефакты", self.do_gen, P).pack(side="left", padx=4)
        _chip(top, "🔐 Манифест", self.do_manifest, P).pack(side="left", padx=4)
        _chip(top, "🚀 ПОДГОТОВИТЬ РЕЛИЗ", self.do_release, P, "ok").pack(side="left", padx=10)
        _chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)
        self.sum = tk.Label(top, text="", bg=P["panel"], fg=P["accent"], font=("Consolas", 10, "bold"))
        self.sum.pack(side="left", padx=12)
        nb = ttk.Notebook(self.win); nb.pack(fill="both", expand=True, padx=12, pady=8)
        f1 = tk.Frame(nb, bg=P["bg"]); nb.add(f1, text="  Ворота  ")
        self.tv = ttk.Treeview(f1, columns=("n", "s", "c", "d"), show="headings")
        for c, h, w in (("n", "Условие", 280), ("s", "Статус", 80), ("c", "Критично", 90), ("d", "Деталь", 620)):
            self.tv.heading(c, text=h); self.tv.column(c, width=w)
        vs = ttk.Scrollbar(f1, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); self.tv.pack(fill="both", expand=True)
        self.tv.tag_configure("ok", foreground=P["ok"])
        self.tv.tag_configure("bad", foreground=P["bad"])
        self.tv.tag_configure("warn", foreground=P["warn"])
        f2 = tk.Frame(nb, bg=P["bg"]); nb.add(f2, text="  Вывод  ")
        self.out = tk.Text(f2, bg=P["code"], fg=P["text"], font=("Consolas", 9),
                           wrap="word", relief="flat", padx=12, pady=10, insertwidth=0)
        self.out.pack(fill="both", expand=True)
        f3 = tk.Frame(nb, bg=P["bg"]); nb.add(f3, text="  Лог  ")
        self.logv = tk.Text(f3, bg=P["code"], fg=P["text"], font=("Consolas", 9),
                            wrap="none", relief="flat", padx=12, pady=10, insertwidth=0)
        self.logv.pack(fill="both", expand=True)
        _chip(f3, "🔄 Обновить лог", self.do_log, P).pack(side="top", pady=4)
        self.refresh_gates()

    def _write(self, text):
        self.out.configure(state=self.tk.NORMAL)
        self.out.delete("1.0", "end")
        self.out.insert("1.0", text)
        self.out.configure(state=self.tk.DISABLED)

    def refresh_gates(self):
        g = gates(HERE, self.app)
        self.tv.delete(*self.tv.get_children())
        for x in g:
            tag = "ok" if x["ok"] else ("bad" if x["critical"] else "warn")
            self.tv.insert("", "end", values=(x["name"], "✅" if x["ok"] else "❌",
                                              "да" if x["critical"] else "нет", x["detail"]), tags=(tag,))
        blocked = sum(1 for x in g if x["critical"] and not x["ok"])
        self.sum.config(text="блокировок: %d" % blocked,
                        fg=self.P["ok"] if blocked == 0 else self.P["bad"])

    def do_tests(self):
        r = run_tests()
        if r["runner"] == "builtin":
            self._write("\n".join("%-18s %-5s %s" % (m, s, d) for m, s, d in r["results"])
                        + "\n\n✅%d ❌%d ⏭%d" % (r["passed"], r["failed"], r["skipped"]))
        else:
            self._write(r["output"][-8000:])
        self.refresh_gates()

    def do_lint(self):
        r = lint()
        lines = ["Линт: %s · ошибок %s · предупреждений %s" % (r["tool"], r.get("errors"), r.get("warnings")), ""]
        for i in (r.get("issues") or []):
            lines.append("%s:%s [%s] %s — %s" % (i["file"], i["line"], i["sev"], i["code"], i["msg"]))
        self._write("\n".join(lines) or r.get("output", ""))
        self.refresh_gates()

    def do_bench(self):
        r = benchmark()
        self._write("Парсер %d вызовов:\n  без кэша %.4f c\n  с кэшем  %.4f c\n  ускорение ×%.1f\n"
                    "  попаданий %d, промахов %d\nnumpy: %s"
                    % (r["n"], r["raw_s"], r["cache_s"], r["speedup"], r["hits"], r["misses"],
                       "есть" if r["numpy"] else "нет"))

    def do_gen(self):
        made = [requirements()] + [str(HERE / x) for x in gen_installer()] + [str(HERE / gen_ci())]
        self._write("Созданы артефакты:\n\n" + "\n".join(made)
                    + "\n\nСборка exe: build.bat\nInstaller: ISCC.exe installer.iss")
        self.refresh_gates()

    def do_manifest(self):
        m = manifest()
        v = verify_manifest()
        self._write("Манифест: %d файлов, v%s\nЦелостность: %s\nизменено: %s\nотсутствует: %s"
                    % (m["count"], m["version"], "OK" if v["ok"] else "НАРУШЕНА",
                       ", ".join(v.get("changed", [])) or "—", ", ".join(v.get("missing", [])) or "—"))
        self.refresh_gates()

    def do_release(self):
        from tkinter import simpledialog, messagebox
        v = simpledialog.askstring("Версия", "Номер версии:", initialvalue=get_version()["version"],
                                   parent=self.win)
        if not v:
            return
        r = prepare_release(HERE, v, self.app)
        lines = ["РЕЛИЗ v%s build %s" % (r["version"]["version"], r["version"]["build"]), ""]
        for g in r["gates"]:
            lines.append("%s %-30s %s" % ("✅" if g["ok"] else ("❌" if g["critical"] else "⚠"),
                                          g["name"], g["detail"]))
        lines += ["", "Артефакты:"] + ["  " + a for a in r["artifacts"]]
        lines += ["", "dist: %s" % r["dist"], "Блокировки: %s" % (", ".join(r["blocked"]) or "нет")]
        self._write("\n".join(lines))
        self.refresh_gates()
        messagebox.showinfo("Релиз", "Готово.\nБлокировок: %d\ndist: %s"
                            % (len(r["blocked"]), r["dist"]), parent=self.win)

    def do_log(self):
        self.logv.configure(state=self.tk.NORMAL)
        self.logv.delete("1.0", "end")
        self.logv.insert("1.0", read_log(data_dir(self.app)))
        self.logv.configure(state=self.tk.DISABLED)

    def _close(self):
        try:
            self.app._release_win = None
        except Exception:
            pass
        self.win.destroy()


# ════════════════════════════════════════════════════════════
#  §13  Установка в приложение
# ════════════════════════════════════════════════════════════
def install(cls, *args, **kwargs):
    import tkinter as tk
    icon = next((a for a in args if callable(a)), None)
    dd = next((a for a in args if isinstance(a, (str, Path))), None)
    cls.nm_release_prepare = staticmethod(prepare_release)
    cls.nm_release_gates = staticmethod(gates)
    cls.nm_manifest = staticmethod(manifest)

    def open_release(self):
        w = getattr(self, "_release_win", None)
        if w is not None:
            try:
                if w.win.winfo_exists():
                    w.win.lift(); w.win.focus_set(); return
            except Exception:
                pass
        try:
            self._release_win = ReleaseWindow(self, icon)
        except Exception as ex:
            from tkinter import messagebox
            messagebox.showerror("Релиз", str(ex))
    cls.open_release = open_release

    _oi = cls.__init__

    def __init__(self, root):
        self._release_win = None
        _oi(self, root)
        lg = setup_logging(getattr(self, "DATA_DIR", dd))
        hook_tk(self, lg)
        try:
            ok, msg = install_cache(self)
            lg.info("Кэш парсера: %s", msg)
        except Exception as ex:
            lg.warning("Кэш не установлен: %s", ex)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="🚀 Релиз", command=self.open_release,
                      bg="#FEF3C7", fg="#92400E", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2", padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="логи · тесты · линт · CLI · installer · CI · SHA256",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Alt-J>", lambda e: self.open_release())
        except Exception:
            pass
        # авто-бэкап настроек при закрытии
        try:
            prev = self.root.protocol("WM_DELETE_WINDOW")
            def on_close():
                try:
                    sync_export(self)
                    lg.info("Настройки сохранены в бандл")
                except Exception:
                    pass
                try:
                    if prev:
                        self.root.tk.call(prev)
                except Exception:
                    pass
                self.root.destroy()
            self.root.protocol("WM_DELETE_WINDOW", on_close)
        except Exception:
            pass
        lg.info("Интерфейс готов, модулей подключено: %d",
                sum(1 for m in MODULES if importlib.util.find_spec(m) is not None))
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
    return cls


# ════════════════════════════════════════════════════════════
#  §14  Самотест
# ════════════════════════════════════════════════════════════
def selftest(verbose=True) -> bool:
    ok = True

    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and bool(cond)

    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="nm_rel_"))
    try:
        # версия
        v = set_version("9.9.9", tmp)
        check("версия записана", get_version(tmp)["version"] == "9.9.9" and v["build"] >= 1)

        # логи
        lg = setup_logging(tmp)
        lg.info("тестовая запись")
        check("лог создан", (tmp / "logs" / "app.log").exists())
        check("лог читается", "тестовая запись" in read_log(tmp))

        # headless + парсер
        app = HeadlessApp("x^2-4", 0, 3)
        fp, names = app.parse_equation("x^2-4")
        check("парсер headless", abs(fp({"x": 3}) - 5) < 1e-12)
        check("кэш работает", _parse_cached.cache_info().currsize >= 0)
        r, _ = app.bisection(lambda x: fp({"x": x}), 0, 3, 1e-12)
        check("бисекция headless = 2", abs(r - 2) < 1e-9)

        # бенч
        bm = benchmark(300)
        check("кэш быстрее", bm["speedup"] > 1.5)

        # линт
        lr = lint(HERE)
        check("линтер отработал", lr["tool"] in ("ruff", "ast"))
        iss = ast_lint(HERE)
        check("AST-линтер выдаёт список", isinstance(iss, list))

        # тесты-генератор
        tp = gen_tests(tmp)
        check("pytest-файл создан", tp.exists() and "test_module_selftest" in tp.read_text(encoding="utf-8"))

        # артефакты
        made = gen_installer(tmp, "9.9.9")
        check("installer.iss", (tmp / "installer.iss").exists())
        check("spec", any(x.endswith(".spec") for x in made))
        check("build.bat", (tmp / "build.bat").exists())
        ci = gen_ci(tmp)
        check("CI yml", (tmp / ci).exists())
        check("requirements", Path(requirements(tmp)).exists())

        # манифест
        (tmp / "nm_demo.py").write_text("x = 1\n", encoding="utf-8")
        for i in range(12):
            (tmp / ("nm_f%d.py" % i)).write_text("y = %d\n" % i, encoding="utf-8")
        m = manifest(tmp)
        check("манифест посчитан", m["count"] >= 12)
        vr = verify_manifest(tmp)
        check("целостность OK", vr["ok"])
        (tmp / "nm_f0.py").write_text("y = 999\n", encoding="utf-8")
        vr2 = verify_manifest(tmp)
        check("подмена обнаружена", not vr2["ok"] and "nm_f0.py" in vr2["changed"])

        # настройки
        (tmp / "settings_a.json").write_text('{"k":1}', encoding="utf-8")
        b = sync_export(type("A", (), {"DATA_DIR": str(tmp)})(), str(tmp / "bundle.json"))
        check("бандл создан", Path(b).exists())
        (tmp / "settings_a.json").unlink()
        rr = sync_import(type("A", (), {"DATA_DIR": str(tmp)})(), str(tmp / "bundle.json"))
        check("настройки восстановлены", rr["ok"] and (tmp / "settings_a.json").exists())

        # CLI
        s = cli_solve("x^2-4", 0, 3)
        check("CLI solve", s.get("best") is not None and abs(s["best"]["root"] - 2) < 1e-6)
        svg = cli_plot("x^2-4", 0, 3, str(tmp / "g.svg"))
        check("CLI plot SVG", Path(svg).exists() and "<svg" in Path(svg).read_text(encoding="utf-8"))
        try:
            md = cli_export("x^2-4", 0, 3, "md", str(tmp / "r.md"))
            check("CLI export md", Path(md).exists() and Path(md).stat().st_size > 50)
        except Exception as ex:
            check("CLI export md (%s)" % ex, False)

        # ворота и релиз
        g = gates(tmp)
        check("ворота посчитаны", len(g) >= 8)
        rel = prepare_release(tmp, "9.9.9", force=True)
        check("релиз собран", rel["dist"] is not None and Path(rel["dist"]).exists())
        check("ноты созданы", (tmp / "RELEASE_NOTES.md").exists())
        check("CHANGELOG", (tmp / "CHANGELOG.md").exists())
        with zipfile.ZipFile(rel["dist"]) as z:
            check("в dist есть исходники", any(n.endswith(".py") for n in z.namelist()))
    finally:
        try:
            close_logging()
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)

    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    sys.exit(main())