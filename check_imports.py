# check_imports.py — находит импорты файлов, которых больше нет
import ast
from pathlib import Path

ROOT = Path(__file__).parent
TRASH = ROOT / "_trash"
PROJECT = {p.stem for p in ROOT.glob("*.py")} | {p.stem for p in TRASH.glob("*.py")}

tree = ast.parse((ROOT / "numerical_methods.py").read_text(encoding="utf-8"))
rows = []
for node in ast.walk(tree):
    names = []
    if isinstance(node, ast.Import):
        names = [a.name.split(".")[0] for a in node.names]
    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        names = [node.module.split(".")[0]]
    for n in names:
        if n not in PROJECT:
            continue                      # stdlib / site-packages — не трогаем
        if (ROOT / (n + ".py")).exists():
            st = "OK (файл на месте)"
        elif (TRASH / (n + ".py")).exists():
            st = ">>> ФАЙЛ В КОРЗИНЕ — закомментируй импорт"
        else:
            st = ">>> ФАЙЛА НЕТ НИГДЕ — закомментируй импорт"
        rows.append((node.lineno, n, st))

rows.sort()
bad = 0
for ln, n, st in rows:
    print(f"строка {ln:5d}  {n:22s} {st}")
    if ">>>" in st:
        bad += 1
print()
print("Мёртвых импортов закомментировать:", bad)