# check_status.py — что реально внедрено
import ast
from pathlib import Path

ROOT = Path(__file__).parent
MAIN = ROOT / "numerical_methods.py"

print("=" * 60)
print("ЧТО ЕСТЬ В ПРОЕКТЕ")
print("=" * 60)

files = {
    "nm_core.py":       "этап 2: корректность математики",
    "nm_fix.py":        "старый патч (должен быть НЕ подключён)",
    "nm_store.py":      "этап 3: атомарная запись JSON",
    "undo.py":          "этап 4: откат Ctrl+Z",
    "autosave.py":      "этап 5: автосохранение состояния",
    "auth.py":          "этап 7: роли admin/user",
    "login_dialog.py":  "этап 7: окно входа",
    "excel_formula.py": "этап 8: Excel с формулами",
    "autosync.py":      "git: автосинхронизация",
    "release.py":       "git: выпуск релизов",
}
for name, desc in files.items():
    mark = "✅ есть" if (ROOT / name).exists() else "❌ нет "
    print(f"{mark}  {name:20s} {desc}")

print("\n" + "=" * 60)
print("ЧТО ПОДКЛЮЧЕНО В numerical_methods.py")
print("=" * 60)

src = MAIN.read_text(encoding="utf-8")
checks = [
    ("nm_core.install",        "патч nm_core подключён"),
    ("nm_core.SETTINGS_FILE_GLOBAL", "глобалы переданы в nm_core"),
    ("nm_core.brent_method_global",  "brent передан в nm_core"),
    ("_nm_apply",              "СТАРЫЙ nm_fix подключён (надо убрать)"),
    ("from nm_fix import",     "СТАРЫЙ nm_fix импортируется (надо убрать)"),
    ("from autosave import",   "автосохранение подключено"),
    ("from undo import",       "откат подключён"),
    ("from nm_store import",   "атомарная запись подключена"),
    ("from auth import",       "роли подключены"),
    ("f(0)",                   "проба в нуле (падает на log10/1/x)"),
    ("f((a + b) / 2",          "проба в середине интервала (правильно)"),
    ("def safe_eval(self",     "safe_eval внутри файла"),
    ("g_hint",                 "подсказка графика вынесена наверх"),
]
for needle, desc in checks:
    print(f"{'✅' if needle in src else '❌'}  {desc}")

print("\n" + "=" * 60)
print("СИНТАКСИС")
print("=" * 60)
for name in ("numerical_methods.py", "nm_core.py"):
    p = ROOT / name
    if not p.exists():
        continue
    try:
        ast.parse(p.read_text(encoding="utf-8"))
        print(f"✅ {name} — ошибок нет")
    except SyntaxError as e:
        print(f"❌ {name} — строка {e.lineno}: {e.msg}")

if (ROOT / "nm_core.py").exists():
    core = (ROOT / "nm_core.py").read_text(encoding="utf-8")
    print("\nГлобалы в nm_core.py (лечит 4 красные ошибки PyCharm):")
    for g in ("brent_method_global", "simple_iteration_global",
              "find_all_roots_global", "SETTINGS_FILE_GLOBAL"):
        ok = f"\n{g} = None" in core or f"\n{g}=None" in core
        print(f"{'✅' if ok else '❌'}  {g} = None")

print("\nПапка autosave в проекте:",
      "есть" if (ROOT / "autosave").is_dir() else "нет")
print("Данные приложения:", ROOT.parent / "AppData")