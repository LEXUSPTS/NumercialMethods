# nm_excel_all.py — экспорт ВСЕГО в Excel живыми формулами + мгновенный верификатор
# Одна кнопка: собрать все сущности -> построить листы -> пересчитать формулы эмулятором -> отчёт.
# Самотест: python nm_excel_all.py
from __future__ import annotations

import math
import os
import re
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, filedialog
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import openpyxl
    from openpyxl import Workbook
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter, column_index_from_string
    from openpyxl.worksheet.datavalidation import DataValidation
    HAVE = True
except Exception:
    HAVE = False

NF = "0.000000"
NF8 = "0.00000000"
TOL = 0.000001


def _need():
    if not HAVE:
        raise ImportError("Нужен openpyxl: pip install openpyxl")


# ════════════════════════════════════════════════════════════
#  §1  Оформление (единое для всех листов)
# ════════════════════════════════════════════════════════════
F_TITLE = Font(bold=True, size=14, color="1E3A5F")
F_SEC = Font(bold=True, size=11, color="FFFFFF")
F_HDR = Font(bold=True, size=10, color="FFFFFF")
F_CALC = Font(color="166534")
F_BIG = Font(bold=True, size=11, color="166534")
F_MUTE = Font(italic=True, size=9, color="6B7280")
FILL_SEC = PatternFill("solid", start_color="1E3A5F")
FILL_HDR = PatternFill("solid", start_color="2563EB")
FILL_IN = PatternFill("solid", start_color="FFF9C4")
FILL_CALC = PatternFill("solid", start_color="F1F8F4")
FILL_OK = PatternFill("solid", start_color="DCFCE7")
FILL_BAD = PatternFill("solid", start_color="FEE2E2")
_S = Side(style="thin", color="C7D2DE")
BORD = Border(left=_S, right=_S, top=_S, bottom=_S)


def _title(ws, text, sub=""):
    ws.sheet_view.showGridLines = False
    ws["A1"] = text; ws["A1"].font = F_TITLE
    if sub:
        ws["A2"] = sub; ws["A2"].font = F_MUTE


def _sec(ws, row, text, span=6):
    c = ws.cell(row=row, column=1, value=text)
    c.font = F_SEC; c.fill = FILL_SEC
    for j in range(2, span + 1):
        ws.cell(row=row, column=j).fill = FILL_SEC
    return row + 1


def _hdr(ws, row, labels, start=1):
    for i, lab in enumerate(labels):
        c = ws.cell(row=row, column=start + i, value=lab)
        c.font = F_HDR; c.fill = FILL_HDR; c.border = BORD
        c.alignment = Alignment(horizontal="center")
    return row + 1


def _put(ws, row, col, val, nf=NF, fill=None, font=None):
    c = ws.cell(row=row, column=col, value=val)
    c.border = BORD
    if isinstance(val, (int, float)) or (isinstance(val, str) and val.startswith("=")):
        c.number_format = nf
    c.fill = fill or (FILL_IN if isinstance(val, (int, float)) else FILL_CALC)
    c.font = font or (F_CALC if isinstance(val, str) and val.startswith("=") else Font(color="1F2937"))
    return c


def _widths(ws, spec):
    for col, w in spec.items():
        ws.column_dimensions[col].width = w


# ════════════════════════════════════════════════════════════
#  §2  Эмулятор формул Excel (с матричными функциями)
# ════════════════════════════════════════════════════════════
_RNG = re.compile(r"\$?([A-Z]{1,3})\$?(\d+):\$?([A-Z]{1,3})\$?(\d+)")
_CEL = re.compile(r"\$?([A-Z]{1,3})\$?(\d+)")


class Mat(list):
    """Матрица/вектор как результат MINVERSE/MMULT."""


def _det(m):
    n = len(m)
    M = [list(r) for r in m]
    d = 1.0
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(M[i][k]))
        if abs(M[p][k]) < 1e-14:
            return 0.0
        if p != k:
            M[k], M[p] = M[p], M[k]; d = -d
        d *= M[k][k]
        for i in range(k + 1, n):
            f = M[i][k] / M[k][k]
            for j in range(k, n):
                M[i][j] -= f * M[k][j]
    return d


def _inv(m):
    n = len(m)
    aug = [list(m[i]) + [1.0 if j == i else 0.0 for j in range(n)] for i in range(n)]
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(aug[i][k]))
        if abs(aug[p][k]) < 1e-14:
            raise ValueError("MINVERSE: вырожденная матрица")
        if p != k:
            aug[k], aug[p] = aug[p], aug[k]
        piv = aug[k][k]
        aug[k] = [v / piv for v in aug[k]]
        for i in range(n):
            if i != k:
                f = aug[i][k]
                aug[i] = [a - f * b for a, b in zip(aug[i], aug[k])]
    return Mat([r[n:] for r in aug])


class Engine:
    def __init__(self, ws):
        self.ws = ws
        self.cache: Dict[str, Any] = {}
        self.stack: List[str] = []

    def cell(self, ref):
        ref = ref.replace("$", "")
        if ref in self.cache:
            return self.cache[ref]
        if ref in self.stack:
            raise ValueError("цикл на %s" % ref)
        v = self.ws[ref].value
        self.stack.append(ref)
        try:
            if isinstance(v, str) and v.startswith("="):
                r = self.expr(v[1:])
            elif isinstance(v, (int, float)):
                r = float(v)
            elif v is None:
                r = 0.0
            else:
                try:
                    r = float(str(v).replace(",", "."))
                except Exception:
                    r = str(v)
        finally:
            self.stack.pop()
        self.cache[ref] = r
        return r

    def rng(self, a, b):
        a, b = a.replace("$", ""), b.replace("$", "")
        ca, ra = _CEL.match(a).groups(); cb, rb = _CEL.match(b).groups()
        c1, c2 = column_index_from_string(ca), column_index_from_string(cb)
        r1, r2 = int(ra), int(rb)
        rows = []
        for r in range(min(r1, r2), max(r1, r2) + 1):
            row = []
            for c in range(min(c1, c2), max(c1, c2) + 1):
                row.append(self.cell("%s%d" % (get_column_letter(c), r)))
            rows.append(row)
        if len(rows) == 1:
            return Mat(rows[0])
        if len(rows[0]) == 1:
            return Mat([r[0] for r in rows])
        return Mat(rows)

    def expr(self, s):
        holes = []

        def _r(m):
            holes.append((m.group(1) + m.group(2), m.group(3) + m.group(4)))
            return "\x01%d\x01" % (len(holes) - 1)
        s = _RNG.sub(_r, s)
        s = _CEL.sub(lambda m: '_C("%s%s")' % (m.group(1), m.group(2)), s)
        for i, (a, b) in enumerate(holes):
            s = s.replace("\x01%d\x01" % i, '_R("%s","%s")' % (a, b))
        for a, b in (("SUMPRODUCT", "_SP"), ("MINVERSE", "_INV"), ("MDETERM", "_DET"),
                     ("MMULT", "_MM"), ("IFERROR", "_IFE"), ("INDEX", "_IDX"),
                     ("POWER", "_POW"), ("ROUND", "_ROUND"), ("LOG10", "math.log10"),
                     ("SUM", "_SUM"), ("MIN", "_MIN"), ("MAX", "_MAX"),
                     ("SQRT", "_SQRT"), ("SIN", "math.sin"), ("COS", "math.cos"),
                     ("TAN", "math.tan"), ("EXP", "math.exp"), ("LN", "math.log"),
                     ("ABS", "abs"), ("IF", "_IF"), ("PI()", "math.pi"),
                     ("SIGN", "_SIGN"), ("MOD", "_MOD"), ("AND", "_AND"),
                     ("OR", "_OR"), ("NOT", "_NOT")):
            s = s.replace(a, b)
        s = re.sub(r"(?<![<>!=])=(?!=)", "==", s).replace("<>", "!=")
        import math as _m

        def flat(x):
            if isinstance(x, Mat):
                out = []
                for v in x:
                    out.extend(flat(v))
                return out
            return [x]

        def sp(a, b):
            fa, fb = flat(a), flat(b)
            return sum(x * y for x, y in zip(fa, fb))

        def mm(a, b):
            A = a if (a and isinstance(a[0], list)) else [list(a)]
            B = b if (b and isinstance(b[0], list)) else [[v] for v in b]
            n, k, m = len(A), len(B), len(B[0])
            out = [[sum(A[i][t] * B[t][j] for t in range(k)) for j in range(m)] for i in range(n)]
            if m == 1:
                return Mat([r[0] for r in out])
            return Mat(out)

        def idx(a, i, j=None):
            if isinstance(a, Mat) and a and isinstance(a[0], list):
                return a[int(i) - 1][int(j) - 1]
            return a[int(i) - 1]

        def flat_all(args):
            out = []
            for a in args:
                out.extend(flat(a))
            return out

        env = {"__builtins__": {}, "math": _m, "_C": self.cell, "_R": self.rng,
               "_SP": sp, "_SUM": lambda *a: sum(flat_all(a)),
               "_IF": lambda c, a, b: a if c else b,
               "_IFE": lambda a, b: a, "abs": abs, "_SQRT": _m.sqrt, "_POW": lambda a, b: a ** b,
               "_MIN": lambda *a: min(flat_all(a)), "_MAX": lambda *a: max(flat_all(a)),
               "_ROUND": lambda x, n=0: round(x, int(n)), "_DET": lambda m: _det(m),
               "_INV": _inv, "_MM": mm, "_IDX": idx, "_SIGN": lambda x: (x > 0) - (x < 0),
               "_MOD": lambda a, b: math.fmod(a, b),
               "_AND": lambda *a: all(flat_all(a)), "_OR": lambda *a: any(flat_all(a)),
               "_NOT": lambda a: not a}
        return eval(s, env, {})


# ════════════════════════════════════════════════════════════
#  §3  Универсальный ИТЕРАЦИОННЫЙ движок (декларативные колонки)
# ════════════════════════════════════════════════════════════
_PH = re.compile(r"\{([^}]+)\}")


def iter_sheet(wb, name, title, sub, params, cols, nsteps, checks=None, extra=None):
    """params: [(key, label, value)] -> константы в столбце B, абсолютные ссылки {P:key}
    cols: [(key, заголовок, init, шаблон, nf)]  init: число или "=формула"; шаблон: "=..." или "K"
    checks: [(col_key, row_index, expected, tol)] — что сверить эмулятором
    """
    ws = wb.create_sheet(name)
    _title(ws, title, sub)
    r = _sec(ws, 4, "ПАРАМЕТРЫ (редактируйте жёлтое)")
    pmap = {}
    for key, lab, val in params:
        ws.cell(row=r, column=1, value=lab).font = F_MUTE
        _put(ws, r, 2, val, NF8)
        pmap[key] = "$B$%d" % r
        r += 1
    r += 1
    r = _sec(ws, r, "ИТЕРАЦИИ (каждая ячейка — отдельная формула)", span=len(cols) + 1)
    hrow = r
    cmap = {}
    for i, (key, lab, init, tpl, nf) in enumerate(cols):
        cmap[key] = get_column_letter(2 + i)
    r = _hdr(ws, r, [c[1] for c in cols], start=2)
    first = r

    def resolve(tpl, rr, k):
        def rep(m):
            key = m.group(1)
            if key == "k":
                return str(k)
            if key.startswith("P:"):
                return pmap[key[2:]]
            if "@" in key:
                nm, which = key.split("@", 1)
                if which == "prev":
                    tr = rr - 1
                elif which == "first":
                    tr = first
                else:
                    tr = first + int(which)
            else:
                nm, tr = key, rr
            return "%s%d" % (cmap[nm], tr)
        return _PH.sub(rep, tpl)

    for k in range(nsteps + 1):
        rr = first + k
        ws.cell(row=rr, column=1, value=k).font = F_MUTE
        for key, lab, init, tpl, nf in cols:
            if k == 0:
                v = init if not (isinstance(init, str) and init.startswith("=")) else resolve(init, rr, 0)
            else:
                v = k if tpl == "K" else resolve(tpl, rr, k)
            _put(ws, rr, column_index_from_string(cmap[key]), v, nf)
    _widths(ws, {"A": 8})
    for key in cmap:
        _widths(ws, {cmap[key]: 16})
    ws.freeze_panes = "B%d" % first
    if extra:
        extra(ws, first + nsteps + 2, cmap, pmap, first)
    meta = dict(sheet=name, first=first, last=first + nsteps, cmap=cmap, pmap=pmap, n=nsteps)
    if checks:
        meta["checks"] = [(cmap[c], first + ri, exp, tol) for c, ri, exp, tol in checks]
    return meta


# ════════════════════════════════════════════════════════════
#  §4  Блочный движок: Гаусс / Жордан
# ════════════════════════════════════════════════════════════
def gauss_python(A, b):
    n = len(A)
    M = [list(map(float, A[i])) + [float(b[i])] for i in range(n)]
    perm = list(range(n))
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(M[i][k]))
        if abs(M[p][k]) < 1e-14:
            return None, perm, True
        if p != k:
            M[k], M[p] = M[p], M[k]; perm[k], perm[p] = perm[p], perm[k]
        for i in range(k + 1, n):
            f = M[i][k] / M[k][k]
            for j in range(k, n + 1):
                M[i][j] -= f * M[k][j]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M[i][n] - sum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x, perm, False


def block_sheet(wb, name, A, b, jordan=False):
    n = len(A)
    x, perm, sing = gauss_python(A, b)
    Ao = [list(A[perm[i]]) for i in range(n)]
    bo = [b[perm[i]] for i in range(n)]
    ws = wb.create_sheet(name)
    _title(ws, ("ЖОРДАН" if jordan else "ГАУСС") + " · ЖИВОЙ ПЕРЕСЧЁТ",
           "Меняйте жёлтые ячейки — все шаги и решение пересчитываются.")
    col = lambda j: get_column_letter(2 + j)
    bcol = get_column_letter(2 + n); mcol = get_column_letter(3 + n)
    r = _sec(ws, 4, "ИСХОДНАЯ СИСТЕМА (ввод)", span=n + 3)
    r = _hdr(ws, r, ["x%d" % (j + 1) for j in range(n)] + ["b"], start=2)
    inp = r
    for i in range(n):
        ws.cell(row=inp + i, column=1, value="ур-е %d" % (i + 1)).font = F_MUTE
        for j in range(n):
            _put(ws, inp + i, 2 + j, float(Ao[i][j]))
        _put(ws, inp + i, 2 + n, float(bo[i]))
    dv = DataValidation(type="decimal", operator="between", formula1=-1000000, formula2=1000000,
                        showErrorMessage=True, errorTitle="Не число", error="Введите число")
    ws.add_data_validation(dv); dv.add("B%d:%s%d" % (inp, bcol, inp + n - 1))
    r = inp + n + 1
    r = _sec(ws, r, "ПРЯМОЙ ХОД" if not jordan else "ПРЯМОЙ+ОБРАТНЫЙ ХОД (обнуление со всех сторон)", span=n + 3)
    blocks = []
    steps = n if jordan else n
    for k in range(steps):
        title_r = r + k * (n + 3)
        h = title_r + 1
        r0 = title_r + 2
        blocks.append(r0)
        ws.cell(row=title_r, column=1,
                value=("Шаг %d: столбец x%d" % (k + 1, k + 1))).font = Font(bold=True, color="1E3A5F")
        _hdr(ws, h, ["x%d" % (j + 1) for j in range(n)] + ["b", "m"], start=2)
        prev = blocks[k - 1] if k else None
        for i in range(n):
            ws.cell(row=r0 + i, column=1, value="стр %d" % (i + 1)).font = F_MUTE
            targets = (range(n) if jordan else range(k, n))
            for j in range(n + 1):
                cl = col(j) if j < n else bcol
                if k == 0:
                    f = "=%s%d" % (cl, inp + i)
                elif i == k - 1:
                    f = "=%s%d" % (cl, prev + i)
                elif (i > k - 1) or (jordan and i < k - 1):
                    f = "=%s%d-$%s%d*%s%d" % (cl, prev + i, mcol, r0 + i, cl, prev + k - 1)
                else:
                    f = "=%s%d" % (cl, prev + i)
                _put(ws, r0 + i, 2 + j, f)
            if k > 0:
                p = k - 1
                for i in range(n):
                    if i != p and (i > p or jordan):
                        _put(ws, r0 + i, 3 + n, "=%s%d/%s%d" % (col(p), prev + i, col(p), prev + p), "0.0000")
    u = blocks[-1]
    r = r + steps * (n + 3) + 1
    r = _sec(ws, r, "РЕШЕНИЕ", span=5)
    r = _hdr(ws, r, ["неизв.", "формула", "живое", "эталон"], start=1)
    br = r
    for i in range(n):
        ws.cell(row=br + i, column=1, value="x%d" % (i + 1)).font = Font(bold=True)
        if jordan:
            f = "=%s%d/%s%d" % (bcol, u + i, col(i), u + i)
            txt = "b%d / U%d%d (диагональ)" % (i + 1, i + 1, i + 1)
        elif i == n - 1:
            f = "=%s%d/%s%d" % (bcol, u + i, col(i), u + i)
            txt = "b%d / U%d%d" % (i + 1, i + 1, i + 1)
        else:
            ur = "%s%d:%s%d" % (col(i + 1), u + i, col(n - 1), u + i)
            xr = "$C$%d:$C$%d" % (br + i + 1, br + n - 1)
            f = "=(%s%d-SUMPRODUCT(%s,%s))/%s%d" % (bcol, u + i, ur, xr, col(i), u + i)
            txt = "(b%d − Σ U·x)/U%d%d" % (i + 1, i + 1, i + 1)
        ws.cell(row=br + i, column=2, value=txt).font = F_MUTE
        c = _put(ws, br + i, 3, f, NF8, FILL_OK, F_BIG)
        _put(ws, br + i, 4, float(x[i]) if x else 0.0, NF8, FILL_CALC, F_MUTE)
    r = br + n + 1
    r = _sec(ws, r, "ПРОВЕРКА A·x=b", span=5)
    r = _hdr(ws, r, ["строка", "A·x", "b", "невязка", "статус"], start=1)
    vr = r
    for i in range(n):
        ws.cell(row=vr + i, column=1, value="ур-е %d" % (i + 1)).font = F_MUTE
        _put(ws, vr + i, 2, "=SUMPRODUCT(B%d:%s%d,$C$%d:$C$%d)" % (inp + i, col(n - 1), inp + i, br, br + n - 1))
        _put(ws, vr + i, 3, "=%s%d" % (bcol, inp + i))
        _put(ws, vr + i, 4, "=ABS(B%d-C%d)" % (vr + i, vr + i), "0.000000000")
        _put(ws, vr + i, 5, '=IF(D%d<%s,"OK","РАСХОЖДЕНИЕ")' % (vr + i, repr(TOL)), "General")
    ws.conditional_formatting.add("E%d:E%d" % (vr, vr + n - 1),
                                  FormulaRule(formula=['E%d="OK"' % vr], fill=FILL_OK))
    ws.conditional_formatting.add("E%d:E%d" % (vr, vr + n - 1),
                                  FormulaRule(formula=['E%d<>"OK"' % vr], fill=FILL_BAD))
    _widths(ws, {"A": 26, "B": 18, "C": 18, "D": 18, "E": 18})
    for j in range(n + 2):
        _widths(ws, {get_column_letter(2 + j): 15})
    ws.freeze_panes = "B%d" % inp
    checks = [("C", br + i, x[i] if x else 0.0, 1e-6) for i in range(n)]
    checks += [("D", vr + i, 0.0, 1e-6) for i in range(n)]
    return dict(sheet=name, checks=checks, x=x, live=True, n=n)


# ════════════════════════════════════════════════════════════
#  §5  Матричные листы: Крамер, обратная, LU
# ════════════════════════════════════════════════════════════
def _matrix_input(ws, A, b, start=4, label="ИСХОДНАЯ СИСТЕМА"):
    n = len(A)
    r = _sec(ws, start, label + " (ввод)", span=n + 3)
    r = _hdr(ws, r, ["x%d" % (j + 1) for j in range(n)] + ["b"], start=2)
    inp = r
    for i in range(n):
        ws.cell(row=inp + i, column=1, value="ур-е %d" % (i + 1)).font = F_MUTE
        for j in range(n):
            _put(ws, inp + i, 2 + j, float(A[i][j]))
        _put(ws, inp + i, 2 + n, float(b[i]))
    ar = "B%d:%s%d" % (inp, get_column_letter(1 + n), inp + n - 1)
    br = "%s%d:%s%d" % (get_column_letter(2 + n), inp, get_column_letter(2 + n), inp + n - 1)
    return inp, ar, br


def cramer_sheet(wb, A, b):
    n = len(A)
    x, _, sing = gauss_python(A, b)
    ws = wb.create_sheet("Крамер")
    _title(ws, "КРАМЕР · MDETERM", "det Aᵢ через вспомогательные матрицы; xᵢ = det Aᵢ / det A")
    inp, ar, br = _matrix_input(ws, A, b)
    r = inp + n + 1
    ws.cell(row=r, column=1, value="det A").font = F_MUTE
    _put(ws, r, 2, "=MDETERM(%s)" % ar, NF8, FILL_OK, F_BIG)
    detref = "$B$%d" % r
    r += 2
    checks = []
    row = r
    for i in range(n):
        ws.cell(row=row, column=1, value="A%d (столбец %d = b)" % (i + 1, i + 1)).font = Font(bold=True, color="1E3A5F")
        r0 = row + 1
        for rr in range(n):
            for cc in range(n):
                f = ("=INDEX(%s,%d)" % (br, rr + 1)) if cc == i else ("=INDEX(%s,%d,%d)" % (ar, rr + 1, cc + 1))
                _put(ws, r0 + rr, 2 + cc, f)
        ref = "B%d:%s%d" % (r0, get_column_letter(1 + n), r0 + n - 1)
        _put(ws, r0, 3 + n, "=MDETERM(%s)" % ref, NF8)
        _put(ws, r0, 4 + n, "=%s%d/%s" % (get_column_letter(3 + n), r0, detref), NF8, FILL_OK, F_BIG)
        checks.append((get_column_letter(4 + n), r0, x[i] if x else 0.0, 1e-6))
        row = r0 + n + 2
    _widths(ws, {"A": 26})
    for j in range(n + 4):
        _widths(ws, {get_column_letter(2 + j): 15})
    return dict(sheet="Крамер", checks=checks, live=True)


def inverse_sheet(wb, A, b):
    n = len(A)
    x, _, sing = gauss_python(A, b)
    ws = wb.create_sheet("Обратная")
    _title(ws, "ОБРАТНАЯ МАТРИЦА · MINVERSE", "x = A⁻¹·b; проверка A·A⁻¹ = I")
    inp, ar, br = _matrix_input(ws, A, b)
    r = inp + n + 1
    r = _sec(ws, r, "A⁻¹ (по ячейкам)", span=n + 2)
    inv0 = r
    for i in range(n):
        for j in range(n):
            _put(ws, r + i, 2 + j, "=INDEX(MINVERSE(%s),%d,%d)" % (ar, i + 1, j + 1))
    invr = "B%d:%s%d" % (inv0, get_column_letter(1 + n), inv0 + n - 1)
    r = inv0 + n + 1
    r = _sec(ws, r, "A·A⁻¹ (должна быть I)", span=n + 2)
    for i in range(n):
        for j in range(n):
            _put(ws, r + i, 2 + j, "=INDEX(MMULT(%s,%s),%d,%d)" % (ar, invr, i + 1, j + 1))
    ident_checks = [(get_column_letter(2 + j), r + i, 1.0 if i == j else 0.0, 1e-6)
                    for i in range(n) for j in range(n)]
    r = r + n + 1
    r = _sec(ws, r, "РЕШЕНИЕ x = A⁻¹·b", span=4)
    r = _hdr(ws, r, ["неизв.", "живое", "эталон"], start=1)
    br0 = r
    checks = list(ident_checks)
    for i in range(n):
        ws.cell(row=br0 + i, column=1, value="x%d" % (i + 1)).font = Font(bold=True)
        _put(ws, br0 + i, 2, "=INDEX(MMULT(%s,%s),%d)" % (invr, br, i + 1), NF8, FILL_OK, F_BIG)
        _put(ws, br0 + i, 3, float(x[i]) if x else 0.0, NF8, FILL_CALC, F_MUTE)
        checks.append(("B", br0 + i, x[i] if x else 0.0, 1e-6))
    _widths(ws, {"A": 26})
    for j in range(n + 2):
        _widths(ws, {get_column_letter(2 + j): 15})
    return dict(sheet="Обратная", checks=checks, live=True)


def lu_sheet(wb, A, b):
    n = len(A)
    x, _, sing = gauss_python(A, b)
    ws = wb.create_sheet("LU")
    _title(ws, "LU-РАЗЛОЖЕНИЕ (Дулиттл)", "L нижняя с 1 на диагонали, U верхняя; Ly=b, Ux=y")
    inp, ar, br = _matrix_input(ws, A, b, label="МАТРИЦА A")
    r = inp + n + 1
    r = _sec(ws, r, "U (верхняя)", span=n + 2)
    u0 = r
    r2 = u0 + n + 1
    r2 = _sec(ws, r2, "L (нижняя, diag=1)", span=n + 2)
    l0 = r2
    uc = lambda i, j: "%s%d" % (get_column_letter(2 + j), u0 + i)
    lc = lambda i, j: "%s%d" % (get_column_letter(2 + j), l0 + i)
    ac = lambda i, j: "INDEX(%s,%d,%d)" % (ar, i + 1, j + 1)
    for i in range(n):
        for j in range(n):
            if j < i:
                _put(ws, u0 + i, 2 + j, 0.0)
            elif i == 0:
                _put(ws, u0 + i, 2 + j, "=%s" % ac(0, j))
            else:
                terms = "-".join([ac(i, j)] + ["%s*%s" % (lc(i, t), uc(t, j)) for t in range(i)])
                _put(ws, u0 + i, 2 + j, "=" + terms)
    for i in range(n):
        for j in range(n):
            if j > i:
                _put(ws, l0 + i, 2 + j, 0.0)
            elif i == j:
                _put(ws, l0 + i, 2 + j, 1.0)
            else:
                terms = "-".join([ac(i, j)] + ["%s*%s" % (lc(i, t), uc(t, j)) for t in range(j)])
                _put(ws, l0 + i, 2 + j, "=(%s)/%s" % (terms, uc(j, j)))
    r = l0 + n + 1
    r = _sec(ws, r, "Ly = b (прямая подстановка)", span=3)
    r = _hdr(ws, r, ["i", "y"], start=1)
    y0 = r
    for i in range(n):
        ws.cell(row=y0 + i, column=1, value=i + 1).font = F_MUTE
        terms = "-".join(["INDEX(%s,%d)" % (br, i + 1)] +
                         ["%s*$B$%d" % (lc(i, t), y0 + t) for t in range(i)])
        _put(ws, y0 + i, 2, "=" + terms, NF8)
    r = y0 + n + 1
    r = _sec(ws, r, "Ux = y (обратная подстановка)", span=4)
    r = _hdr(ws, r, ["неизв.", "живое", "эталон"], start=1)
    x0 = r
    checks = []
    for i in range(n - 1, -1, -1):
        ws.cell(row=x0 + i, column=1, value="x%d" % (i + 1)).font = Font(bold=True)
        terms = "-".join(["$B$%d" % (y0 + i)] +
                         ["%s*$B$%d" % (uc(i, j), x0 + j) for j in range(i + 1, n)])
        _put(ws, x0 + i, 2, "=(%s)/%s" % (terms, uc(i, i)), NF8, FILL_OK, F_BIG)
        _put(ws, x0 + i, 3, float(x[i]) if x else 0.0, NF8, FILL_CALC, F_MUTE)
        checks.append(("B", x0 + i, x[i] if x else 0.0, 1e-6))
    _widths(ws, {"A": 26})
    for j in range(n + 2):
        _widths(ws, {get_column_letter(2 + j): 15})
    return dict(sheet="LU", checks=checks, live=True)


# ════════════════════════════════════════════════════════════
#  §6  Итерационные методы СЛАУ: Якоби, Зейдель, прогонка
# ════════════════════════════════════════════════════════════
def jacobi_sheet(wb, A, b, seidel=False):
    n = len(A)
    name = "Зейдель" if seidel else "Якоби"
    ws = wb.create_sheet(name)
    _title(ws, name.upper() + " · ИТЕРАЦИИ", "x⁽ᵏ⁺¹⁾ из предыдущей итерации" +
           (" (Зейдель использует уже обновлённые компоненты)" if seidel else ""))
    inp, ar, br = _matrix_input(ws, A, b)
    r = inp + n + 1
    r = _sec(ws, r, "ИТЕРАЦИИ", span=n + 3)
    r = _hdr(ws, r, ["k"] + ["x%d" % (j + 1) for j in range(n)] + ["max|Δ|"], start=1)
    first = r
    K = 80
    ac = lambda i, j: "INDEX(%s,%d,%d)" % (ar, i + 1, j + 1)
    bc = lambda i: "INDEX(%s,%d)" % (br, i + 1)
    for k in range(K + 1):
        rr = first + k
        ws.cell(row=rr, column=1, value=k).font = F_MUTE
        for i in range(n):
            cl = get_column_letter(2 + i)
            if k == 0:
                f = "=%s/%s" % (bc(i), ac(i, i))
            else:
                parts = []
                for j in range(n):
                    if j == i:
                        continue
                    src = rr if (seidel and j < i) else rr - 1
                    parts.append("%s*%s%d" % (ac(i, j), get_column_letter(2 + j), src))
                f = "=(%s-%s)/%s" % (bc(i), "-".join(parts) if parts else "0", ac(i, i))
            _put(ws, rr, 2 + i, f, NF8)
        if k == 0:
            _put(ws, rr, 2 + n, 0.0, NF8)
        else:
            deltas = ",".join("ABS(%s%d-%s%d)" % (get_column_letter(2 + i), rr, get_column_letter(2 + i), rr - 1)
                              for i in range(n))
            _put(ws, rr, 2 + n, "=MAX(%s)" % deltas, NF8)
    xr = first + K
    x_ref, _, _ = gauss_python(A, b)
    mu = 0.0
    for i in range(n):
        if abs(A[i][i]) < 1e-14:
            mu = 9e9
            break
        mu = max(mu, sum(abs(A[i][j] / A[i][i]) for j in range(n) if j != i))
    conv = mu < 1.0
    checks = ([(get_column_letter(2 + i), xr, x_ref[i] if x_ref else 0.0, 1e-4) for i in range(n)]
              if conv else [])
    r = xr + 2
    r = _sec(ws, r, "СРАВНЕНИЕ С ТОЧНЫМ РЕШЕНИЕМ", span=4)
    r = _hdr(ws, r, ["неизв.", "итерации", "точное", "Δ"], start=1)
    for i in range(n):
        ws.cell(row=r + i, column=1, value="x%d" % (i + 1)).font = F_MUTE
        _put(ws, r + i, 2, "=%s%d" % (get_column_letter(2 + i), xr), NF8)
        _put(ws, r + i, 3, float(x_ref[i]) if x_ref else 0.0, NF8, FILL_CALC, F_MUTE)
        _put(ws, r + i, 4, "=ABS(B%d-C%d)" % (r + i, r + i), NF8)
    _widths(ws, {"A": 10})
    for j in range(n + 2):
        _widths(ws, {get_column_letter(2 + j): 16})
    ws.freeze_panes = "B%d" % first
    return dict(sheet=name, checks=checks, live=True,
                note=("сходится, ‖B‖∞=%.3f" % mu) if conv else ("НЕ сходится: ‖B‖∞=%.3f ≥ 1" % mu))


def thomas_sheet(wb, A, b):
    n = len(A)
    tri = all(abs(A[i][j]) < 1e-12 for i in range(n) for j in range(n) if abs(i - j) > 1)
    ws = wb.create_sheet("Прогонка")
    _title(ws, "ПРОГОНКА (Томас)", "трёхдиагональная: α,β прямой ход; x обратный" +
           ("" if tri else " · ВНИМАНИЕ: матрица не трёхдиагональная"))
    r = _sec(ws, 4, "ВВОД: a (под), b (диаг), c (над), d (правая)", span=6)
    r = _hdr(ws, r, ["i", "a", "b", "c", "d"], start=1)
    inp = r
    for i in range(n):
        ws.cell(row=inp + i, column=1, value=i + 1).font = F_MUTE
        _put(ws, inp + i, 2, float(A[i][i - 1]) if i > 0 else 0.0)
        _put(ws, inp + i, 3, float(A[i][i]))
        _put(ws, inp + i, 4, float(A[i][i + 1]) if i < n - 1 else 0.0)
        _put(ws, inp + i, 5, float(b[i]))
    r = inp + n + 1
    r = _sec(ws, r, "ПРЯМОЙ ХОД: α, β", span=5)
    r = _hdr(ws, r, ["i", "α", "β"], start=1)
    ab = r
    for i in range(n):
        ws.cell(row=ab + i, column=1, value=i + 1).font = F_MUTE
        if i == 0:
            _put(ws, ab + i, 2, "=-D%d/C%d" % (inp, inp))
            _put(ws, ab + i, 3, "=E%d/C%d" % (inp, inp))
        else:
            den = "(C%d+B%d*B%d)" % (inp + i, inp + i, ab + i - 1)
            _put(ws, ab + i, 2, "=-D%d/%s" % (inp + i, den))
            _put(ws, ab + i, 3, "=(E%d-B%d*C%d)/%s" % (inp + i, inp + i, ab + i - 1, den))
    r = ab + n + 1
    r = _sec(ws, r, "ОБРАТНЫЙ ХОД: x", span=4)
    r = _hdr(ws, r, ["неизв.", "живое", "эталон"], start=1)
    x0 = r
    x_ref, _, _ = gauss_python(A, b)
    checks = []
    for i in range(n - 1, -1, -1):
        ws.cell(row=x0 + i, column=1, value="x%d" % (i + 1)).font = Font(bold=True)
        f = "=C%d" % (ab + i) if i == n - 1 else "=B%d*B%d+C%d" % (ab + i, x0 + i + 1, ab + i)
        _put(ws, x0 + i, 2, f, NF8, FILL_OK, F_BIG)
        _put(ws, x0 + i, 3, float(x_ref[i]) if x_ref else 0.0, NF8, FILL_CALC, F_MUTE)
        if tri:
            checks.append(("B", x0 + i, x_ref[i] if x_ref else 0.0, 1e-6))
    _widths(ws, {"A": 12, "B": 18, "C": 18, "D": 18, "E": 18})
    return dict(sheet="Прогонка", checks=checks, live=True, note=None if tri else "не трёхдиагональная")


# ════════════════════════════════════════════════════════════
#  §7  Корни: бисекция, Ньютон, секущие (итерационный движок)
# ════════════════════════════════════════════════════════════
def _f_formula(expr, xref):
    """Заменить x на ссылку; поддерживаем базовые функции Excel."""
    e = expr.replace("^", "**")
    e = re.sub(r"\bx\b", "(%s)" % xref, e)
    e = e.replace("**", "^")
    for a, b in (("sin", "SIN"), ("cos", "COS"), ("tan", "TAN"), ("exp", "EXP"),
                 ("sqrt", "SQRT"), ("abs", "ABS"), ("log10", "LOG10"), ("ln", "LN")):
        e = re.sub(r"\b%s\b" % a, b, e)
    e = e.replace("pi", "PI()")
    return e


def _mk_f(expr):
    import math as _m
    env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}
    env.update({"abs": abs, "pi": _m.pi, "e": _m.e})
    code = compile(expr.replace("^", "**"), "<f>", "eval")

    def f(x):
        g = dict(env); g["x"] = x
        return float(eval(code, {"__builtins__": {}}, g))
    return f


def bisect_sheet(wb, expr, a, b, K=30):
    f = _mk_f(expr)
    fa, fb = f(a), f(b)
    lo, hi = a, b
    seq = []
    for k in range(K + 1):
        c = (lo + hi) / 2
        fc = f(c)
        seq.append((lo, hi, c, fc))
        if fa * fc <= 0:
            hi = c
        else:
            lo, fa = c, fc
    cols = [
        ("k", "k", 0, "K", "0"),
        ("a", "a", a, "={a@prev}", NF8),
        ("b", "b", b, "={b@prev}", NF8),
        ("c", "c=(a+b)/2", "=(B{first}+C{first})/2", "=(B{r}+C{r})/2", NF8),
        ("fa", "f(a)", "=" + _f_formula(expr, "B{first}"), "=" + _f_formula(expr, "B{r}"), NF8),
        ("fc", "f(c)", "=" + _f_formula(expr, "D{first}"), "=" + _f_formula(expr, "D{r}"), NF8),
        ("w", "ширина", "=ABS(C{first}-B{first})", "=ABS(C{r}-B{r})", NF8),
    ]
    # a,b обновляются по знаку: используем IF
    cols[1] = ("a", "a", a, "=IF(E{prev}*F{prev}<=0,B{prev},D{prev})", NF8)
    cols[2] = ("b", "b", b, "=IF(E{prev}*F{prev}<=0,D{prev},C{prev})", NF8)
    cols[3] = ("c", "c=(a+b)/2", "=(B{first}+C{first})/2", "=(B{r}+C{r})/2", NF8)

    def fix(t, rr, first):
        return t.replace("{r}", str(rr)).replace("{prev}", str(rr - 1)).replace("{first}", str(first))
    ws = wb.create_sheet("Бисекция")
    _title(ws, "БИСЕКЦИЯ · ЖИВЫЕ ИТЕРАЦИИ", "f(x)=%s на [%g; %g]; IF по знаку f(a)·f(c)" % (expr, a, b))
    r = _sec(ws, 4, "ПАРАМЕТРЫ", span=3)
    ws.cell(row=r, column=1, value="f(x) (текст)").font = F_MUTE
    ws.cell(row=r, column=2, value=expr)
    r += 1
    ws.cell(row=r, column=1, value="a₀").font = F_MUTE; _put(ws, r, 2, float(a), NF8); aref = "$B$%d" % r
    r += 1
    ws.cell(row=r, column=1, value="b₀").font = F_MUTE; _put(ws, r, 2, float(b), NF8); bref = "$B$%d" % r
    r += 2
    r = _sec(ws, r, "ИТЕРАЦИИ", span=8)
    keys = ["k", "a", "b", "c", "fa", "fc", "w"]
    cmap = {k: get_column_letter(2 + i) for i, k in enumerate(keys)}
    r = _hdr(ws, r, ["k", "a", "b", "c", "f(a)", "f(c)", "ширина"], start=2)
    first = r
    for k in range(K + 1):
        rr = first + k
        ws.cell(row=rr, column=1, value=k).font = F_MUTE
        _put(ws, rr, 2, k, "0")
        if k == 0:
            fa_ = "=" + aref; fb_ = "=" + bref
        else:
            fa_ = "=IF(%s%d*%s%d<=0,%s%d,%s%d)" % (cmap["fa"], rr - 1, cmap["fc"], rr - 1,
                                                  cmap["a"], rr - 1, cmap["c"], rr - 1)
            fb_ = "=IF(%s%d*%s%d<=0,%s%d,%s%d)" % (cmap["fa"], rr - 1, cmap["fc"], rr - 1,
                                                  cmap["c"], rr - 1, cmap["b"], rr - 1)
        _put(ws, rr, 3, fa_, NF8)
        _put(ws, rr, 4, fb_, NF8)
        _put(ws, rr, 5, "=(%s%d+%s%d)/2" % (cmap["a"], rr, cmap["b"], rr), NF8)
        _put(ws, rr, 6, "=" + _f_formula(expr, "%s%d" % (cmap["a"], rr)), NF8)
        _put(ws, rr, 7, "=" + _f_formula(expr, "%s%d" % (cmap["c"], rr)), NF8)
        _put(ws, rr, 8, "=ABS(%s%d-%s%d)" % (cmap["b"], rr, cmap["a"], rr), NF8)
    last = first + K
    root_ref = seq[-1][2]
    checks = [(cmap["c"], last, root_ref, 1e-6)]
    _widths(ws, {"A": 8})
    for k in keys:
        _widths(ws, {cmap[k]: 17})
    ws.freeze_panes = "C%d" % first
    return dict(sheet="Бисекция", checks=checks, live=True)


def newton_sheet(wb, expr, x0, K=20):
    f = _mk_f(expr)
    h = 1e-6
    seq = [x0]
    for _ in range(K):
        x = seq[-1]
        d = (f(x + h) - f(x - h)) / (2 * h)
        if abs(d) < 1e-14:
            break
        seq.append(x - f(x) / d)
    ws = wb.create_sheet("Ньютон")
    _title(ws, "НЬЮТОН · ЖИВЫЕ ИТЕРАЦИИ", "xₙ₊₁ = xₙ − f(xₙ)/f′(xₙ); f′ центральной разностью")
    r = _sec(ws, 4, "ПАРАМЕТРЫ", span=3)
    ws.cell(row=r, column=1, value="f(x)").font = F_MUTE; ws.cell(row=r, column=2, value=expr)
    r += 1
    ws.cell(row=r, column=1, value="x₀").font = F_MUTE; _put(ws, r, 2, float(x0), NF8); xref = "$B$%d" % r
    r += 1
    ws.cell(row=r, column=1, value="h (разность)").font = F_MUTE; _put(ws, r, 2, 0.000001, NF8); href = "$B$%d" % r
    r += 2
    r = _sec(ws, r, "ИТЕРАЦИИ", span=7)
    keys = ["k", "x", "fx", "fpx", "dx"]
    cmap = {k: get_column_letter(2 + i) for i, k in enumerate(keys)}
    r = _hdr(ws, r, ["k", "xₙ", "f(xₙ)", "f′(xₙ)", "|Δx|"], start=2)
    first = r
    for k in range(len(seq)):
        rr = first + k
        ws.cell(row=rr, column=1, value=k).font = F_MUTE
        _put(ws, rr, 2, k, "0")
        _put(ws, rr, 3, ("=" + xref) if k == 0 else
             "=%s%d-%s%d/%s%d" % (cmap["x"], rr - 1, cmap["fx"], rr - 1, cmap["fpx"], rr - 1), NF8)
        _put(ws, rr, 4, "=" + _f_formula(expr, "%s%d" % (cmap["x"], rr)), NF8)
        xp = "(%s%d+%s)" % (cmap["x"], rr, href)
        xm = "(%s%d-%s)" % (cmap["x"], rr, href)
        _put(ws, rr, 5, "=(%s-%s)/(2*%s)" % (_f_formula(expr, xp), _f_formula(expr, xm), href), NF8)
        _put(ws, rr, 6, "=0" if k == 0 else "=ABS(%s%d-%s%d)" % (cmap["x"], rr, cmap["x"], rr - 1), NF8)
    checks = [(cmap["x"], first + len(seq) - 1, seq[-1], 1e-6)]
    _widths(ws, {"A": 8})
    for k in keys:
        _widths(ws, {cmap[k]: 18})
    ws.freeze_panes = "C%d" % first
    return dict(sheet="Ньютон", checks=checks, live=True)


def secant_sheet(wb, expr, a, b, K=20):
    f = _mk_f(expr)
    seq = [a, b]
    for _ in range(K):
        x0, x1 = seq[-2], seq[-1]
        f0, f1 = f(x0), f(x1)
        if abs(f1 - f0) < 1e-300:
            break
        seq.append(x1 - f1 * (x1 - x0) / (f1 - f0))
    ws = wb.create_sheet("Секущие")
    _title(ws, "СЕКУЩИЕ · ЖИВЫЕ ИТЕРАЦИИ", "xₙ₊₁ = xₙ − f(xₙ)(xₙ−xₙ₋₁)/(f(xₙ)−f(xₙ₋₁))")
    r = _sec(ws, 4, "ПАРАМЕТРЫ", span=3)
    ws.cell(row=r, column=1, value="f(x)").font = F_MUTE; ws.cell(row=r, column=2, value=expr)
    r += 2
    r = _sec(ws, r, "ИТЕРАЦИИ", span=6)
    keys = ["k", "x", "fx"]
    cmap = {k: get_column_letter(2 + i) for i, k in enumerate(keys)}
    r = _hdr(ws, r, ["k", "xₙ", "f(xₙ)"], start=2)
    first = r
    for k in range(len(seq)):
        rr = first + k
        ws.cell(row=rr, column=1, value=k).font = F_MUTE
        _put(ws, rr, 2, k, "0")
        if k < 2:
            xv = float(seq[k])
        else:
            xv = "=%s%d-%s%d*(%s%d-%s%d)/(%s%d-%s%d)" % (
                cmap["x"], rr - 1, cmap["fx"], rr - 1, cmap["x"], rr - 1, cmap["x"], rr - 2,
                cmap["fx"], rr - 1, cmap["fx"], rr - 2)
        _put(ws, rr, 3, xv, NF8)
        _put(ws, rr, 4, "=" + _f_formula(expr, "%s%d" % (cmap["x"], rr)), NF8)
    checks = [(cmap["x"], first + len(seq) - 1, seq[-1], 1e-5)]
    _widths(ws, {"A": 8})
    for k in keys:
        _widths(ws, {cmap[k]: 20})
    ws.freeze_panes = "C%d" % first
    return dict(sheet="Секущие", checks=checks, live=True)


# ════════════════════════════════════════════════════════════
#  §8  Интегралы, ОДУ, оптимизация, интерполяция, МНК, БПФ
# ════════════════════════════════════════════════════════════
def integral_sheet(wb, expr, a, b, n=20):
    if n % 2:
        n += 1
    f = _mk_f(expr)
    h = (b - a) / n
    xs = [a + i * h for i in range(n + 1)]
    ys = [f(x) for x in xs]
    simp = h / 3 * (ys[0] + ys[n] + 4 * sum(ys[1::2]) + 2 * sum(ys[2:-1:2]))
    trap = h * (0.5 * ys[0] + sum(ys[1:-1]) + 0.5 * ys[n])
    ws = wb.create_sheet("Интеграл")
    _title(ws, "ИНТЕГРИРОВАНИЕ · СИМПСОН + ТРАПЕЦИИ", "f(x)=%s на [%g; %g], %d интервалов" % (expr, a, b, n))
    r = _sec(ws, 4, "ПАРАМЕТРЫ", span=3)
    for lab, val in (("f(x)", expr), ("a", float(a)), ("b", float(b)), ("n", n), ("h", h)):
        ws.cell(row=r, column=1, value=lab).font = F_MUTE
        if isinstance(val, str):
            ws.cell(row=r, column=2, value=val)
        else:
            _put(ws, r, 2, val, NF8)
        if lab == "a":
            aref = "$B$%d" % r
        if lab == "h":
            href = "$B$%d" % r
        r += 1
    r += 1
    r = _sec(ws, r, "УЗЛЫ И ВЕСА", span=6)
    r = _hdr(ws, r, ["i", "xᵢ", "f(xᵢ)", "вес Симпсона", "вес трапеции"], start=1)
    t0 = r
    for i in range(n + 1):
        rr = t0 + i
        ws.cell(row=rr, column=1, value=i).font = F_MUTE
        _put(ws, rr, 2, "=%s+%d*%s" % (aref, i, href), NF8)
        _put(ws, rr, 3, "=" + _f_formula(expr, "B%d" % rr), NF8)
        w = 1 if i in (0, n) else (4 if i % 2 else 2)
        _put(ws, rr, 4, w, "0")
        _put(ws, rr, 5, 0.5 if i in (0, n) else 1.0, "0.0")
    r = t0 + n + 2
    r = _sec(ws, r, "РЕЗУЛЬТАТЫ", span=4)
    r = _hdr(ws, r, ["метод", "живое", "эталон"], start=1)
    ws.cell(row=r, column=1, value="Симпсон").font = Font(bold=True)
    _put(ws, r, 2, "=%s/3*SUMPRODUCT(C%d:C%d,D%d:D%d)" % (href, t0, t0 + n, t0, t0 + n), NF8, FILL_OK, F_BIG)
    _put(ws, r, 3, simp, NF8, FILL_CALC, F_MUTE)
    ws.cell(row=r + 1, column=1, value="Трапеции").font = Font(bold=True)
    _put(ws, r + 1, 2, "=%s*SUMPRODUCT(C%d:C%d,E%d:E%d)" % (href, t0, t0 + n, t0, t0 + n), NF8, FILL_OK, F_BIG)
    _put(ws, r + 1, 3, trap, NF8, FILL_CALC, F_MUTE)
    checks = [("B", r, simp, 1e-7), ("B", r + 1, trap, 1e-7)]
    _widths(ws, {"A": 18, "B": 20, "C": 20, "D": 18, "E": 18})
    return dict(sheet="Интеграл", checks=checks, live=True)


def ode_sheet(wb, fxy, y0, a, b, h=0.1):
    import math as _m
    env = {k: getattr(_m, k) for k in dir(_m) if not k.startswith("_")}

    def f(x, y):
        g = dict(env); g["x"] = x; g["y"] = y
        return float(eval(fxy.replace("^", "**"), {"__builtins__": {}}, g))
    N = max(1, int(round((b - a) / h)))
    xs = [a + i * h for i in range(N + 1)]
    ye = [y0]
    yr = [y0]
    for i in range(N):
        x, y = xs[i], ye[-1]
        ye.append(y + h * f(x, y))
        x, y = xs[i], yr[-1]
        k1 = f(x, y); k2 = f(x + h / 2, y + h / 2 * k1)
        k3 = f(x + h / 2, y + h / 2 * k2); k4 = f(x + h, y + h * k3)
        yr.append(y + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4))

    def fx(expr, xr, yr_):
        e = expr.replace("^", "**")
        e = re.sub(r"\bx\b", "(%s)" % xr, e)
        e = re.sub(r"\by\b", "(%s)" % yr_, e)
        e = e.replace("**", "^")
        for p, q in (("sin", "SIN"), ("cos", "COS"), ("exp", "EXP"), ("sqrt", "SQRT"), ("abs", "ABS")):
            e = re.sub(r"\b%s\b" % p, q, e)
        return e
    ws = wb.create_sheet("ОДУ")
    _title(ws, "ОДУ · ЭЙЛЕР + РК4", "y′=%s, y(%g)=%g, h=%g" % (fxy, a, y0, h))
    r = _sec(ws, 4, "ПАРАМЕТРЫ", span=3)
    prefs = {}
    for lab, val in (("f(x,y)", fxy), ("x₀", float(a)), ("y₀", float(y0)), ("h", float(h))):
        ws.cell(row=r, column=1, value=lab).font = F_MUTE
        if isinstance(val, str):
            ws.cell(row=r, column=2, value=val)
        else:
            _put(ws, r, 2, val, NF8)
            prefs[lab] = "$B$%d" % r
        r += 1
    r += 1
    r = _sec(ws, r, "ШАГИ (Эйлер и РК4 рядом)", span=10)
    keys = ["i", "x", "ye", "yr", "k1", "k2", "k3", "k4"]
    cmap = {k: get_column_letter(2 + i) for i, k in enumerate(keys)}
    r = _hdr(ws, r, ["i", "xᵢ", "Эйлер y", "РК4 y", "k1", "k2", "k3", "k4"], start=2)
    first = r
    H = prefs["h"]; X0 = prefs["x₀"]; Y0 = prefs["y₀"]
    for i in range(N + 1):
        rr = first + i
        ws.cell(row=rr, column=1, value=i).font = F_MUTE
        _put(ws, rr, 2, "=%s+%d*%s" % (X0, i, H), NF8)
        if i == 0:
            _put(ws, rr, 3, "=" + Y0, NF8); _put(ws, rr, 4, "=" + Y0, NF8)
        else:
            _put(ws, rr, 3, "=%s%d+%s*%s" % (cmap["ye"], rr - 1, H, cmap["k1"], rr - 1), NF8)
            _put(ws, rr, 4, "=%s%d+%s/6*(%s%d+2*%s%d+2*%s%d+%s%d)" % (
                cmap["yr"], rr - 1, H, cmap["k1"], rr - 1, cmap["k2"], rr - 1,
                cmap["k3"], rr - 1, cmap["k4"], rr - 1), NF8)
        for kk, (dx, dy) in (("k1", "0", "0"),
                             ("k2", "%s/2" % H, "%s/2*%s%d" % (H, cmap["k1"], rr)),
                             ("k3", "%s/2" % H, "%s/2*%s%d" % (H, cmap["k2"], rr)),
                             ("k4", H, "%s*%s%d" % (H, cmap["k3"], rr))):
            xr = "(%s%d+%s)" % (cmap["x"], rr, dx)
            yr_ = "(%s%d+%s)" % (cmap["yr"], rr, dy)
            _put(ws, rr, column_index_from_string(cmap[kk]), "=" + fx(fxy, xr, yr_), NF8)
    checks = [(cmap["ye"], first + N, ye[-1], 1e-6), (cmap["yr"], first + N, yr[-1], 1e-6)]
    _widths(ws, {"A": 8})
    for k in keys:
        _widths(ws, {cmap[k]: 17})
    ws.freeze_panes = "C%d" % first
    return dict(sheet="ОДУ", checks=checks, live=True)


def golden_sheet(wb, expr, a, b, K=25):
    f = _mk_f(expr)
    gr = (math.sqrt(5) - 1) / 2
    lo, hi = a, b
    c = hi - gr * (hi - lo); d = lo + gr * (hi - lo)
    seq = [(lo, hi, c, d, f(c), f(d))]
    for _ in range(K):
        fc, fd = seq[-1][4], seq[-1][5]
        lo, hi = seq[-1][0], seq[-1][1]
        if fc < fd:
            hi, d = d, c
            c = hi - gr * (hi - lo)
        else:
            lo, c = c, d
            d = lo + gr * (hi - lo)
        seq.append((lo, hi, c, d, f(c), f(d)))
    ws = wb.create_sheet("ЗолотоеСечение")
    _title(ws, "ЗОЛОТОЕ СЕЧЕНИЕ · МИНИМУМ", "f(x)=%s на [%g; %g]" % (expr, a, b))
    r = _sec(ws, 4, "ПАРАМЕТРЫ", span=3)
    ws.cell(row=r, column=1, value="f(x)").font = F_MUTE; ws.cell(row=r, column=2, value=expr); r += 1
    ws.cell(row=r, column=1, value="φ").font = F_MUTE; _put(ws, r, 2, gr, NF8); PHI = "$B$%d" % r
    r += 2
    r = _sec(ws, r, "ИТЕРАЦИИ", span=8)
    keys = ["k", "a", "b", "c", "d", "fc", "fd", "len"]
    cmap = {k: get_column_letter(2 + i) for i, k in enumerate(keys)}
    r = _hdr(ws, r, ["k", "a", "b", "c", "d", "f(c)", "f(d)", "длина"], start=2)
    first = r
    for k in range(len(seq)):
        rr = first + k
        ws.cell(row=rr, column=1, value=k).font = F_MUTE
        _put(ws, rr, 2, k, "0")
        if k == 0:
            _put(ws, rr, 3, float(a), NF8); _put(ws, rr, 4, float(b), NF8)
            _put(ws, rr, 5, "=D%d-%s*(D%d-C%d)" % (rr, PHI, rr, rr), NF8)
            _put(ws, rr, 6, "=C%d+%s*(D%d-C%d)" % (rr, PHI, rr, rr), NF8)
        else:
            p = rr - 1
            cond = "%s%d<%s%d" % (cmap["fc"], p, cmap["fd"], p)
            _put(ws, rr, 3, "=IF(%s,C%d,E%d)" % (cond, p, p), NF8)
            _put(ws, rr, 4, "=IF(%s,F%d,D%d)" % (cond, p, p), NF8)
            _put(ws, rr, 5, "=IF(%s,F%d-%s*(D%d-C%d),F%d)" % (cond, p, PHI, rr, rr, p), NF8)
            _put(ws, rr, 6, "=IF(%s,E%d,E%d+%s*(D%d-C%d))" % (cond, p, p, PHI, rr, rr), NF8)
        _put(ws, rr, 7, "=" + _f_formula(expr, "%s%d" % (cmap["c"], rr)), NF8)
        _put(ws, rr, 8, "=" + _f_formula(expr, "%s%d" % (cmap["d"], rr)), NF8)
        _put(ws, rr, 9, "=ABS(D%d-C%d)" % (rr, rr), NF8)
    last = first + len(seq) - 1
    xm = (seq[-1][0] + seq[-1][1]) / 2
    checks = [(cmap["a"], last, seq[-1][0], 1e-6), (cmap["b"], last, seq[-1][1], 1e-6)]
    _widths(ws, {"A": 8})
    for k in keys:
        _widths(ws, {cmap[k]: 17})
    ws.freeze_panes = "C%d" % first
    return dict(sheet="ЗолотоеСечение", checks=checks, live=True)


def lagrange_sheet(wb, pts, xq):
    n = len(pts)
    ws = wb.create_sheet("Лагранж")
    _title(ws, "ЛАГРАНЖ · БАЗИСЫ И ЗНАЧЕНИЕ", "P(x)=Σ yᵢ·Lᵢ(x), x=%g" % xq)
    r = _sec(ws, 4, "УЗЛЫ (ввод)", span=4)
    r = _hdr(ws, r, ["i", "xᵢ", "yᵢ"], start=1)
    p0 = r
    for i, (x, y) in enumerate(pts):
        ws.cell(row=p0 + i, column=1, value=i + 1).font = F_MUTE
        _put(ws, p0 + i, 2, float(x), NF8); _put(ws, p0 + i, 3, float(y), NF8)
    r = p0 + n + 1
    ws.cell(row=r, column=1, value="x запроса").font = F_MUTE
    _put(ws, r, 2, float(xq), NF8); XQ = "$B$%d" % r
    r += 2
    r = _sec(ws, r, "БАЗИСЫ Lᵢ(x) И ВКЛАДЫ", span=5)
    r = _hdr(ws, r, ["i", "Lᵢ(x)", "yᵢ·Lᵢ"], start=1)
    l0 = r
    total = 0.0
    for i, (xi, yi) in enumerate(pts):
        num, den = 1.0, 1.0
        parts = []
        for j, (xj, _) in enumerate(pts):
            if j == i:
                continue
            num *= (xq - xj); den *= (xi - xj)
            parts.append("(%s-$B$%d)/($B$%d-$B$%d)" % (XQ, p0 + j, p0 + i, p0 + j))
        Li = num / den
        total += yi * Li
        ws.cell(row=l0 + i, column=1, value=i + 1).font = F_MUTE
        _put(ws, l0 + i, 2, "=" + "*".join(parts) if parts else "=1", NF8)
        _put(ws, l0 + i, 3, "=$C$%d*B%d" % (p0 + i, l0 + i), NF8)
    r = l0 + n + 1
    ws.cell(row=r, column=1, value="P(x)").font = Font(bold=True)
    _put(ws, r, 2, "=SUM(C%d:C%d)" % (l0, l0 + n - 1), NF8, FILL_OK, F_BIG)
    _put(ws, r, 3, total, NF8, FILL_CALC, F_MUTE)
    _widths(ws, {"A": 12, "B": 20, "C": 20})
    return dict(sheet="Лагранж", checks=[("B", r, total, 1e-7)], live=True)


def mnk_sheet(wb, pts, deg=2):
    m = deg + 1
    N = len(pts)
    S = [sum(p[0] ** k for p in pts) for k in range(2 * deg + 1)]
    T = [sum(p[1] * p[0] ** k for p in pts) for k in range(m)]
    A = [[S[i + j] for j in range(m)] for i in range(m)]
    coef, _, _ = gauss_python(A, T)
    ws = wb.create_sheet("МНК")
    _title(ws, "МНК · НОРМАЛЬНАЯ СИСТЕМА", "степень %d; AᵀA·c=Aᵀy, всё поэлементно" % deg)
    r = _sec(ws, 4, "ДАННЫЕ И СТЕПЕНИ x", span=2 * deg + 4)
    r = _hdr(ws, r, ["i", "x", "y"] + ["x^%d" % k for k in range(2 * deg + 1)], start=1)
    d0 = r
    pcol = {k: get_column_letter(4 + k) for k in range(2 * deg + 1)}
    for i, (x, y) in enumerate(pts):
        rr = d0 + i
        ws.cell(row=rr, column=1, value=i + 1).font = F_MUTE
        _put(ws, rr, 2, float(x), NF8)
        _put(ws, rr, 3, float(y), NF8)
        for k in range(2 * deg + 1):
            _put(ws, rr, 4 + k, "=B%d^%d" % (rr, k), NF)
    r = d0 + N + 1
    r = _sec(ws, r, "СУММЫ Sₖ = Σxᵏ", span=2 * deg + 3)
    r = _hdr(ws, r, ["k"] + ["S%d" % k for k in range(2 * deg + 1)], start=1)
    s0 = r
    for k in range(2 * deg + 1):
        _put(ws, s0, 2 + k, "=SUM(%s%d:%s%d)" % (pcol[k], d0, pcol[k], d0 + N - 1), NF)
    r = s0 + 2
    r = _sec(ws, r, "ПРАВЫЕ ЧАСТИ Tₖ = Σ y·xᵏ (вертикально)", span=m + 1)
    r = _hdr(ws, r, ["k", "Tₖ"], start=1)
    t0 = r
    for k in range(m):
        ws.cell(row=t0 + k, column=1, value=k).font = F_MUTE
        _put(ws, t0 + k, 2, "=SUMPRODUCT($C$%d:$C$%d,%s%d:%s%d)" % (
            d0, d0 + N - 1, pcol[k], d0, pcol[k], d0 + N - 1), NF)
    tr = "B%d:B%d" % (t0, t0 + m - 1)
    r = t0 + m + 1
    r = _sec(ws, r, "НОРМАЛЬНАЯ МАТРИЦА AᵀA", span=m + 1)
    a0 = r
    for i in range(m):
        for j in range(m):
            _put(ws, a0 + i, 2 + j, "=%s%d" % (get_column_letter(2 + i + j), s0), NF)
    ar = "B%d:%s%d" % (a0, get_column_letter(1 + m), a0 + m - 1)
    r = a0 + m + 1
    r = _sec(ws, r, "КОЭФФИЦИЕНТЫ c = (AᵀA)⁻¹·Aᵀy", span=4)
    r = _hdr(ws, r, ["k", "живое", "эталон"], start=1)
    c0 = r
    checks = []
    for k in range(m):
        ws.cell(row=c0 + k, column=1, value="c%d" % k).font = Font(bold=True)
        _put(ws, c0 + k, 2, "=INDEX(MMULT(MINVERSE(%s),%s),%d)" % (ar, tr, k + 1), NF8, FILL_OK, F_BIG)
        _put(ws, c0 + k, 3, float(coef[k]) if coef else 0.0, NF8, FILL_CALC, F_MUTE)
        checks.append(("B", c0 + k, coef[k] if coef else 0.0, 1e-6))
    _widths(ws, {"A": 12, "B": 18, "C": 18})
    for k in range(2 * deg + 1):
        _widths(ws, {pcol[k]: 14})
    return dict(sheet="МНК", checks=checks, live=True)


def dft_sheet(wb, samples):
    n = len(samples)
    if n > 24:
        samples = samples[:24]
        n = 24
    K = n // 2
    ws = wb.create_sheet("БПФ_DFT")
    _title(ws, "СПЕКТР · DFT ФОРМУЛАМИ", "N=%d; базисы COS/SIN по ячейкам, Re/Im через SUMPRODUCT" % n)
    r = _sec(ws, 4, "СЕМПЛЫ (ввод) И БАЗИСЫ", span=4 + 2 * K)
    r = _hdr(ws, r, ["i", "xᵢ"] + ["cos k%d" % k for k in range(K)] + ["sin k%d" % k for k in range(K)], start=1)
    s0 = r
    ccos = {k: get_column_letter(3 + k) for k in range(K)}
    csin = {k: get_column_letter(3 + K + k) for k in range(K)}
    for i, v in enumerate(samples):
        rr = s0 + i
        ws.cell(row=rr, column=1, value=i).font = F_MUTE
        _put(ws, rr, 2, float(v), NF8)
        for k in range(K):
            ang = "2*PI()*%d*$A%d/%d" % (k, rr, n)
            _put(ws, rr, column_index_from_string(ccos[k]), "=COS(%s)" % ang, NF8)
            _put(ws, rr, column_index_from_string(csin[k]), "=SIN(%s)" % ang, NF8)
    r = s0 + n + 1
    r = _sec(ws, r, "СПЕКТР", span=6)
    r = _hdr(ws, r, ["k", "Re", "Im", "|X|", "амплитуда"], start=1)
    k0 = r
    checks = []
    for k in range(K):
        rr = k0 + k
        ws.cell(row=rr, column=1, value=k).font = F_MUTE
        _put(ws, rr, 2, "=SUMPRODUCT($B$%d:$B$%d,%s%d:%s%d)" % (
            s0, s0 + n - 1, ccos[k], s0, ccos[k], s0 + n - 1), NF8)
        _put(ws, rr, 3, "=-SUMPRODUCT($B$%d:$B$%d,%s%d:%s%d)" % (
            s0, s0 + n - 1, csin[k], s0, csin[k], s0 + n - 1), NF8)
        _put(ws, rr, 4, "=SQRT(B%d^2+C%d^2)" % (rr, rr), NF8)
        _put(ws, rr, 5, "=2*D%d/%d" % (rr, n), NF8)
        re_ = sum(samples[i] * math.cos(2 * math.pi * k * i / n) for i in range(n))
        im_ = -sum(samples[i] * math.sin(2 * math.pi * k * i / n) for i in range(n))
        checks.append(("E", rr, 2 * math.hypot(re_, im_) / n, 1e-6))
    _widths(ws, {"A": 8, "B": 18, "C": 18, "D": 18, "E": 18})
    return dict(sheet="БПФ_DFT", checks=checks, live=True)


# ════════════════════════════════════════════════════════════
#  §9  Сбор данных из приложения (с фолбэками — книга всегда полная)
# ════════════════════════════════════════════════════════════
def gather(app) -> Dict[str, Any]:
    D: Dict[str, Any] = {}
    try:
        D["expr"] = app.eq_entry.get().strip() or "x^2-4"
        D["a"] = float(app.a_entry.get().replace(",", "."))
        D["b"] = float(app.b_entry.get().replace(",", "."))
    except Exception:
        D["expr"], D["a"], D["b"] = "x^2-4", 0.0, 3.0
    A = rhs = None
    w = getattr(app, "_la_win", None)
    if w is not None:
        try:
            if w.winfo_exists():
                A, rhs, err = w._read()
                if err:
                    A = rhs = None
        except Exception:
            A = rhs = None
    if A is None:
        A = [[4., -1., 1.], [2., 5., -2.], [1., 2., 4.]]
        rhs = [12., 9., 1.]
    D["A"], D["rhs"] = A, rhs
    n = len(A)
    T = [[0.0] * n for _ in range(n)]
    for i in range(n):
        T[i][i] = 4.0
        if i:
            T[i][i - 1] = -1.0
        if i < n - 1:
            T[i][i + 1] = -1.0
    D["T"], D["tb"] = T, [1.0] * n
    pts = getattr(app, "_import_points", None)
    if not pts:
        pts = []
        try:
            f = _mk_f(D["expr"])
            for i in range(6):
                x = D["a"] + (D["b"] - D["a"]) * i / 5
                pts.append((x, f(x)))
        except Exception:
            pts = []
    D["pts"] = pts or [(0., 1.), (1., 3.), (2., 7.), (3., 13.)]
    smp = getattr(app, "_import_samples", None)
    if not smp:
        smp = [math.sin(2 * math.pi * 5 * i / 32) + 0.5 * math.sin(2 * math.pi * 9 * i / 32) for i in range(32)]
    D["samples"] = list(smp)[:24]
    D["fxy"], D["y0"], D["oa"], D["ob"], D["oh"] = "x+y", 1.0, 0.0, 1.0, 0.1
    ws = getattr(app, "_steps_win", None)
    if ws is not None:
        try:
            if ws.winfo_exists() and hasattr(ws, "data"):
                txt = ws.data.get("1.0", "end-1c").strip().splitlines()
                if txt and ("x" in txt[0] and "y" in txt[0]):
                    D["fxy"] = txt[0]
        except Exception:
            pass
    return D


# ════════════════════════════════════════════════════════════
#  §10  Экспорт всего + верификация
# ════════════════════════════════════════════════════════════
BUILDERS: List[Tuple[str, str, Callable]] = []


def _reg(key, title, fn):
    BUILDERS.append((key, title, fn))


def export_all(app, path: str) -> Dict[str, Any]:
    _need()
    D = gather(app)
    wb = Workbook()
    wb.remove(wb.active)
    index = wb.create_sheet("Оглавление")
    _title(index, "ЭКСПОРТ ВСЕХ МЕТОДОВ · ЖИВЫЕ ФОРМУЛЫ",
           "Каждый лист автономен: меняйте жёлтые ячейки — всё пересчитывается.")
    metas: List[Dict[str, Any]] = []
    errors: List[Tuple[str, str]] = []
    A, b = D["A"], D["rhs"]
    jobs = [
        ("Гаусс", lambda: block_sheet(wb, "Гаусс", A, b, jordan=False)),
        ("Жордан", lambda: block_sheet(wb, "Жордан", A, b, jordan=True)),
        ("Крамер", lambda: cramer_sheet(wb, A, b)),
        ("Обратная", lambda: inverse_sheet(wb, A, b)),
        ("LU", lambda: lu_sheet(wb, A, b)),
        ("Якоби", lambda: jacobi_sheet(wb, A, b, seidel=False)),
        ("Зейдель", lambda: jacobi_sheet(wb, A, b, seidel=True)),
        ("Прогонка", lambda: thomas_sheet(wb, D["T"], D["tb"])),
        ("Бисекция", lambda: bisect_sheet(wb, D["expr"], D["a"], D["b"])),
        ("Ньютон", lambda: newton_sheet(wb, D["expr"], D["b"])),
        ("Секущие", lambda: secant_sheet(wb, D["expr"], D["a"], D["b"])),
        ("Интеграл", lambda: integral_sheet(wb, D["expr"], D["a"], D["b"])),
        ("ОДУ", lambda: ode_sheet(wb, D["fxy"], D["y0"], D["oa"], D["ob"], D["oh"])),
        ("ЗолотоеСечение", lambda: golden_sheet(wb, D["expr"], D["a"], D["b"])),
        ("Лагранж", lambda: lagrange_sheet(wb, D["pts"], (D["a"] + D["b"]) / 2)),
        ("МНК", lambda: mnk_sheet(wb, D["pts"], 2)),
        ("БПФ_DFT", lambda: dft_sheet(wb, D["samples"])),
    ]
    for name, fn in jobs:
        try:
            m = fn()
            m["name"] = name
            metas.append(m)
        except Exception as ex:
            errors.append((name, "%s: %s" % (type(ex).__name__, ex)))
            metas.append(dict(name=name, sheet=None, checks=[], live=False, error=str(ex)))
    r = _sec(index, 4, "ЛИСТЫ", span=4)
    r = _hdr(index, r, ["метод", "лист", "живой", "примечание"], start=1)
    for m in metas:
        index.cell(row=r, column=1, value=m["name"]).border = BORD
        index.cell(row=r, column=2, value=m.get("sheet") or "—").border = BORD
        index.cell(row=r, column=3, value="да" if m.get("live") else "нет").border = BORD
        index.cell(row=r, column=4, value=m.get("note") or m.get("error") or "").border = BORD
        r += 1
    _widths(index, {"A": 22, "B": 22, "C": 10, "D": 60})
    wb.save(path)
    return dict(path=path, metas=metas, errors=errors, data=D)


def verify_all(path: str) -> List[Dict[str, Any]]:
    """Быстрый вердикт: 1 формула/ячейка + реальный пересчёт + сравнение с эталоном."""
    _need()
    wb = openpyxl.load_workbook(path)
    out = []
    for ws in wb.worksheets:
        if ws.title == "Оглавление":
            continue
        nform, struct = 0, []
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                if isinstance(v, str) and v.startswith("="):
                    nform += 1
                    if "\n" in v:
                        struct.append("%s: перевод строки" % c.coordinate)
                    if v.count("=") != 1:
                        struct.append("%s: >1 формулы" % c.coordinate)
                    if v.count("(") != v.count(")"):
                        struct.append("%s: скобки" % c.coordinate)
                elif isinstance(v, str) and "\n" in v:
                    struct.append("%s: многострочный текст" % c.coordinate)
        out.append(dict(sheet=ws.title, formulas=nform, struct=struct))
    return out


def verify_checks(path: str, metas) -> List[Dict[str, Any]]:
    """Считает контрольные ячейки эмулятором и сравнивает с Python-эталонами."""
    _need()
    wb = openpyxl.load_workbook(path)
    res = []
    for m in metas:
        sh = m.get("sheet")
        if not sh or sh not in wb.sheetnames:
            res.append(dict(name=m["name"], status="SKIP", detail="лист не создан", checks=0, bad=0))
            continue
        ws = wb[sh]
        eng = Engine(ws)
        checks = m.get("checks") or []
        bad, det = 0, []
        for cl, rr, exp, tol in checks:
            try:
                got = eng.cell("%s%d" % (cl, rr))
                if not isinstance(got, (int, float)) or not math.isfinite(got):
                    bad += 1; det.append("%s%d=%r" % (cl, rr, got))
                elif abs(got - exp) > tol:
                    bad += 1; det.append("%s%d: %.8f≠%.8f" % (cl, rr, got, exp))
            except Exception as ex:
                bad += 1; det.append("%s%d: %s" % (cl, rr, str(ex)[:60]))
        st = "OK" if (checks and bad == 0) else ("WARN" if not checks else "FAIL")
        res.append(dict(name=m["name"], status=st, detail="; ".join(det[:3]),
                        checks=len(checks), bad=bad, note=m.get("note", "")))
    return res


# ════════════════════════════════════════════════════════════
#  §11  Окно: мгновенный отчёт
# ════════════════════════════════════════════════════════════
def _pal(app):
    try:
        import nm_ui as U
        return U.get_pal(app)
    except Exception:
        dark = str(getattr(app, "theme", "light")).strip() in ("dark", "ocean", "forest")
        if dark:
            return dict(bg="#11131C", panel="#1B1E2B", head="#0D0F17", text="#E7EAF6",
                        muted="#9BA4BF", line="#2D3245", ok="#4ADE80", bad="#FF5C7A",
                        warn="#FBBF24", accent="#60A5FA", code="#0F1626")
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


class AllExcel(tk.Toplevel):
    def __init__(self, app, icon=None):
        super().__init__(app.root)
        self.app = app
        self.P = _pal(app)
        self.path = None
        self.metas = []
        self.title("📦 Excel: всё сразу + вердикт")
        self.geometry("1240x820"); self.minsize(980, 600)
        self.configure(bg=self.P["bg"])
        if icon:
            try:
                icon(self)
            except Exception:
                pass
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("AX.Treeview", background=self.P["panel"], fieldbackground=self.P["panel"],
                     foreground=self.P["text"], rowheight=25, borderwidth=0, font=("Consolas", 9))
        st.configure("AX.Treeview.Heading", background=self.P["head"], foreground="#FFFFFF",
                     font=("Segoe UI", 9, "bold"), relief="flat", padding=6)
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self):
        P = self.P
        bar = tk.Frame(self, bg=P["head"]); bar.pack(fill="x")
        tk.Label(bar, text="📦  ВСЁ В EXCEL · ЖИВЫЕ ФОРМУЛЫ · МГНОВЕННЫЙ ВЕРДИКТ",
                 bg=P["head"], fg="#FFFFFF", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        tk.Label(bar, bg=P["head"], fg="#C9D6EA", font=("Segoe UI", 9),
                 text="17 методов одним файлом. Верификатор пересчитывает формулы и сверяет с Python — сразу видно, что работает."
                 ).pack(anchor="w", padx=16, pady=(0, 10))
        top = tk.Frame(self, bg=P["panel"]); top.pack(fill="x")
        _chip(top, "📦 Экспорт всего + проверка", self.run, P, "ok").pack(side="left", padx=(14, 6), pady=8)
        _chip(top, "🧪 Только проверить", self.recheck, P, "main").pack(side="left", padx=4)
        _chip(top, "📂 Открыть файл", self.open_file, P).pack(side="left", padx=4)
        _chip(top, "✕", self._close, P).pack(side="right", padx=12, pady=6)
        self.sum = tk.Label(top, text="", bg=P["panel"], fg=P["accent"], font=("Consolas", 10, "bold"))
        self.sum.pack(side="left", padx=14)
        body = tk.Frame(self, bg=P["bg"]); body.pack(fill="both", expand=True, padx=12, pady=8)
        self.tv = ttk.Treeview(body, columns=("m", "st", "f", "chk", "bad", "det"), show="headings", style="AX.Treeview")
        for c, h, w in (("m", "Метод / лист", 190), ("st", "Вердикт", 90), ("f", "формул", 80),
                        ("chk", "проверок", 80), ("bad", "ошибок", 80), ("det", "Деталь", 600)):
            self.tv.heading(c, text=h); self.tv.column(c, width=w)
        vs = ttk.Scrollbar(body, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y"); self.tv.pack(fill="both", expand=True)
        self.tv.tag_configure("OK", foreground=P["ok"])
        self.tv.tag_configure("FAIL", foreground=P["bad"])
        self.tv.tag_configure("WARN", foreground=P["warn"])
        self.tv.tag_configure("SKIP", foreground=P["muted"])

    def run(self):
        fp = filedialog.asksaveasfilename(parent=self, defaultextension=".xlsx",
                                          filetypes=[("Excel", "*.xlsx")], initialfile="all_methods.xlsx")
        if not fp:
            return
        try:
            r = export_all(self.app, fp)
        except Exception as ex:
            messagebox.showerror("Экспорт", str(ex), parent=self); return
        self.path, self.metas = fp, r["metas"]
        self._report()

    def recheck(self):
        if not self.path:
            messagebox.showinfo("Проверка", "Сначала экспортируйте", parent=self); return
        self._report()

    def _report(self):
        struct = {d["sheet"]: d for d in verify_all(self.path)}
        checks = verify_checks(self.path, self.metas)
        self.tv.delete(*self.tv.get_children())
        nok = nfail = nwarn = 0
        for c in checks:
            sd = struct.get(c["name"], {})
            sissues = sd.get("struct", [])
            st = c["status"]
            det = c["detail"]
            if sissues:
                st = "FAIL"
                det = ("структура: " + "; ".join(sissues[:2]) + (" | " + det if det else ""))
            if st == "OK":
                nok += 1
            elif st == "FAIL":
                nfail += 1
            else:
                nwarn += 1
            self.tv.insert("", "end", values=(c["name"], st, sd.get("formulas", 0),
                                              c["checks"], c["bad"], det or c.get("note", "")), tags=(st,))
        self.sum.config(text="✅ %d · ❌ %d · ⚠ %d   файл: %s" % (nok, nfail, nwarn, Path(self.path).name),
                        fg=self.P["ok"] if nfail == 0 else self.P["bad"])

    def open_file(self):
        if self.path and os.path.exists(self.path):
            try:
                os.startfile(self.path)
            except Exception:
                import webbrowser
                webbrowser.open("file://" + self.path)

    def _close(self):
        try:
            self.app._all_excel_win = None
        except Exception:
            pass
        self.destroy()


def install(cls, *args, **kwargs):
    icon = next((a for a in args if callable(a)), None)
    cls.nm_export_all_excel = staticmethod(export_all)
    cls.nm_verify_all_excel = staticmethod(verify_checks)

    def open_all_excel(self):
        w = getattr(self, "_all_excel_win", None)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift(); w.focus_set(); return
            except Exception:
                pass
        try:
            self._all_excel_win = AllExcel(self, icon)
        except Exception as ex:
            messagebox.showerror("Excel", str(ex))
    cls.open_all_excel = open_all_excel

    _oi = cls.__init__

    def __init__(self, root):
        self._all_excel_win = None
        _oi(self, root)
        try:
            row = tk.Frame(self.pad, relief=tk.GROOVE, bd=1)
            row.pack(fill=tk.X, pady=(8, 0))
            inner = tk.Frame(row, padx=10, pady=6); inner.pack(fill=tk.X)
            tk.Button(inner, text="📦 Excel всё", command=self.open_all_excel,
                      bg="#DCFCE7", fg="#166534", font=("Segoe UI", 9, "bold"),
                      relief=tk.RAISED, bd=1, cursor="hand2", padx=12, pady=4).pack(side=tk.LEFT, padx=4)
            tk.Label(inner, text="17 методов · живые формулы · мгновенный вердикт что работает",
                     fg="#6B7280", font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=8)
        except Exception:
            pass
        try:
            self.root.bind("<Control-Alt-E>", lambda e: self.open_all_excel())
        except Exception:
            pass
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
#  §12  Самотест
# ════════════════════════════════════════════════════════════
class _E:
    def __init__(self, v=""):
        self.v = v
    def get(self):
        return self.v


class _Fake:
    def __init__(self):
        self.eq_entry = _E("x^2-4"); self.a_entry = _E("0"); self.b_entry = _E("3")
        self.theme = "light"; self.multi_vars = {}
        self._la_win = None; self._steps_win = None


def selftest(verbose=True) -> bool:
    if not HAVE:
        if verbose:
            print("SKIP: openpyxl не установлен")
        return True
    ok = True

    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and bool(cond)

    fp = os.path.join(tempfile.gettempdir(), "nm_all_test.xlsx")
    r = export_all(_Fake(), fp)
    check("книга создана", os.path.exists(fp))
    check("листов >= 17", len(r["metas"]) >= 17)
    check("нет ошибок сборки", not r["errors"])
    st = verify_all(fp)
    tot = sum(d["formulas"] for d in st)
    check("формул много (%d)" % tot, tot > 500)
    bad_struct = [d for d in st if d["struct"]]
    check("1 формула = 1 ячейка везде", not bad_struct)
    if bad_struct and verbose:
        for d in bad_struct[:3]:
            print("   ", d["sheet"], d["struct"][:2])
    vr = verify_checks(fp, r["metas"])
    for v in vr:
        check("%s: %s (%d проверок)" % (v["name"], v["status"], v["checks"]),
              v["status"] in ("OK", "WARN"))
        if v["status"] == "FAIL" and verbose:
            print("    деталь:", v["detail"])
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
        print("файл:", fp)
    return ok


if __name__ == "__main__":
    selftest()