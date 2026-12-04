# nm_i_excel.py — I7: Excel LIVE поверх nm_doc
# Требует: pip install openpyxl
# Самотест: python nm_i_excel.py
from __future__ import annotations

import math
import os
import tempfile
from typing import Any, List, Optional, Tuple

import nm_doc as D

try:
    import openpyxl
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.workbook.defined_name import DefinedName
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.worksheet.formula import ArrayFormula
    HAVE = True
except Exception:
    HAVE = False

TOL_DEFAULT = 1e-6

# ── палитра оформления ──
F_TITLE = Font(bold=True, size=14, color="1E3A5F")
F_HEAD = Font(bold=True, color="FFFFFF")
F_INPUT = Font(color="1F2937")
F_FORMULA = Font(color="166534", bold=True)
FILL_HEAD = PatternFill("solid", start_color="1E3A5F")
FILL_INPUT = PatternFill("solid", start_color="EFF6FF")
FILL_OK = PatternFill("solid", start_color="DCFCE7")
FILL_BAD = PatternFill("solid", start_color="FEE2E2")
FILL_WARN = PatternFill("solid", start_color="FEF3C7")
THIN = Side(style="thin", color="D7DEE7")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _need():
    if not HAVE:
        raise ImportError("Для XLSX нужен openpyxl: pip install openpyxl")


# ════════════════════════════════════════════════════════════
#  Извлечение СЛАУ из документа
# ════════════════════════════════════════════════════════════
def extract_slae(doc: D.Document) -> Optional[Tuple[List[List[float]], List[float]]]:
    s = getattr(doc, "slae", None)
    if s:
        A, b = s
        return [list(map(float, r)) for r in A], list(map(float, b))
    blocks = [b for sec in doc.sections for b in sec.blocks]
    for i, b in enumerate(blocks):
        if not isinstance(b, D.MatrixBlock):
            continue
        M = b.data
        if not M:
            continue
        n = len(M)
        if b.label == "[A|b]" and len(M[0]) == n + 1:
            return [list(map(float, r[:-1])) for r in M], [float(r[-1]) for r in M]
        if b.label == "A" and len(M[0]) == n:
            for nb in blocks[i + 1:]:
                if isinstance(nb, D.MatrixBlock) and nb.data and len(nb.data[0]) == 1 and len(nb.data) == n:
                    return [list(map(float, r)) for r in M], [float(r[0]) for r in nb.data]
    return None


def _first_table(doc: D.Document) -> Optional[D.TableBlock]:
    for sec in doc.sections:
        for b in sec.blocks:
            if isinstance(b, D.TableBlock):
                return b
    return None


def _first_steps(doc: D.Document) -> Optional[D.StepsBlock]:
    for sec in doc.sections:
        for b in sec.blocks:
            if isinstance(b, D.StepsBlock):
                return b
    return None


# ════════════════════════════════════════════════════════════
#  Лист «Отчёт»
# ════════════════════════════════════════════════════════════
def _sheet_report(wb, doc: D.Document):
    ws = wb.active
    ws.title = "Отчёт"
    ws["A1"] = doc.title
    ws["A1"].font = F_TITLE
    r = 3
    for k, v in doc.meta.items():
        if v:
            ws.cell(row=r, column=1, value=k).font = Font(bold=True)
            ws.cell(row=r, column=2, value=v)
            r += 1
    r += 1
    for num, sec in zip(doc.numbers(), doc.sections):
        c = ws.cell(row=r, column=1, value=((num + ". ") if doc.number_sections else "") + sec.title)
        c.font = F_HEAD
        c.fill = FILL_HEAD
        r += 1
        for b in sec.blocks:
            if isinstance(b, D.KVBlock):
                for k, v in b.pairs:
                    ws.cell(row=r, column=1, value=k)
                    ws.cell(row=r, column=2, value=D.fmt(v, doc.precision, "auto", b.unit))
                    r += 1
            elif isinstance(b, D.TextBlock):
                ws.cell(row=r, column=1, value=b.body)
                r += 1
            elif isinstance(b, D.TableBlock):
                for j, h in enumerate(b.headers, 1):
                    cc = ws.cell(row=r, column=j, value=h)
                    cc.font = F_HEAD; cc.fill = FILL_HEAD; cc.border = BORDER
                r += 1
                start = r
                for ri in range(len(b.rows)):
                    for j in range(len(b.headers)):
                        v = b.rows[ri][j] if j < len(b.rows[ri]) else None
                        cc = ws.cell(row=r, column=j + 1,
                                     value=v if D.is_num(v) else D.fmt(v, b.prec))
                        cc.border = BORDER
                        tg = b.tag(ri, j)
                        if tg == "ok":
                            cc.fill = FILL_OK
                        elif tg == "bad":
                            cc.fill = FILL_BAD
                        elif tg == "warn":
                            cc.fill = FILL_WARN
                    r += 1
                if b.rows:
                    ws.auto_filter.ref = "A%d:%s%d" % (start - 1, get_column_letter(len(b.headers)), r - 1)
            elif isinstance(b, D.MatrixBlock):
                for row in b.data:
                    for j, v in enumerate(row, 1):
                        ws.cell(row=r, column=j, value=v).border = BORDER
                    r += 1
            r += 1
        r += 1
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 22
    ws.freeze_panes = "A3"
    return ws


# ════════════════════════════════════════════════════════════
#  Лист «СЛАУ_LIVE»
# ════════════════════════════════════════════════════════════
def _sheet_slae(wb, A, b, tol_name="tol"):
    ws = wb.create_sheet("СЛАУ_LIVE")
    n = len(A)
    cA0 = 2                      # B
    cb = n + 3                   # столбец b
    cx = n + 5                   # столбец x
    cr = n + 6                   # столбец невязки
    r0 = 3
    ws["A1"] = "СЛАУ · LIVE: меняйте A и b — x, det, A⁻¹ и невязка пересчитываются"
    ws["A1"].font = F_TITLE
    for j in range(n):
        ws.cell(row=2, column=cA0 + j, value="a%d" % (j + 1)).font = F_HEAD
    ws.cell(row=2, column=cb, value="b").font = F_HEAD
    ws.cell(row=2, column=cx, value="x (LIVE)").font = F_HEAD
    ws.cell(row=2, column=cr, value="невязка").font = F_HEAD
    for i in range(n):
        rr = r0 + i
        for j in range(n):
            cc = ws.cell(row=rr, column=cA0 + j, value=A[i][j])
            cc.fill = FILL_INPUT; cc.border = BORDER; cc.font = F_INPUT
        cbcell = ws.cell(row=rr, column=cb, value=b[i])
        cbcell.fill = FILL_INPUT; cbcell.border = BORDER
        ws.cell(row=rr, column=cx,
                value="=INDEX(MMULT(MINVERSE(A_mat),b_vec),%d)" % (i + 1)).font = F_FORMULA
        ws.cell(row=rr, column=cr,
                value="=INDEX(MMULT(A_mat,x_sol),%d)-INDEX(b_vec,%d)" % (i + 1, i + 1))
    a_ref = "'СЛАУ_LIVE'!$%s$%d:$%s$%d" % (get_column_letter(cA0), r0,
                                          get_column_letter(cA0 + n - 1), r0 + n - 1)
    b_ref = "'СЛАУ_LIVE'!$%s$%d:$%s$%d" % (get_column_letter(cb), r0, get_column_letter(cb), r0 + n - 1)
    x_ref = "'СЛАУ_LIVE'!$%s$%d:$%s$%d" % (get_column_letter(cx), r0, get_column_letter(cx), r0 + n - 1)
    wb.defined_names.add(DefinedName("A_mat", attr_text=a_ref))
    wb.defined_names.add(DefinedName("b_vec", attr_text=b_ref))
    wb.defined_names.add(DefinedName("x_sol", attr_text=x_ref))

    # det
    dr = r0 + n + 1
    ws.cell(row=dr, column=1, value="det A").font = Font(bold=True)
    ws.cell(row=dr, column=2, value="=MDETERM(A_mat)").font = F_FORMULA
    wb.defined_names.add(DefinedName("det_A", attr_text="'СЛАУ_LIVE'!$B$%d" % dr))

    # обратная + проверка A·A⁻¹
    ir = dr + 2
    ws.cell(row=ir - 1, column=1, value="A⁻¹ (LIVE)").font = Font(bold=True)
    ws.cell(row=ir - 1, column=cb, value="A·A⁻¹ (должна быть I)").font = Font(bold=True)
    for i in range(n):
        for j in range(n):
            ws.cell(row=ir + i, column=cA0 + j,
                    value="=INDEX(MINVERSE(A_mat),%d,%d)" % (i + 1, j + 1)).font = F_FORMULA
            ws.cell(row=ir + i, column=cb + j,
                    value="=INDEX(MMULT(A_mat,inv_mat),%d,%d)" % (i + 1, j + 1))
    inv_ref = "'СЛАУ_LIVE'!$%s$%d:$%s$%d" % (get_column_letter(cA0), ir,
                                            get_column_letter(cA0 + n - 1), ir + n - 1)
    wb.defined_names.add(DefinedName("inv_mat", attr_text=inv_ref))

    # spill-демонстрация (CSE) для старых/новых Excel
    sr = ir + n + 2
    ws.cell(row=sr - 1, column=1, value="x = A⁻¹·b (массив CSE)").font = Font(bold=True)
    ws.cell(row=sr, column=2, value=ArrayFormula(
        ref="B%d:B%d" % (sr, sr + n - 1), text="=MMULT(MINVERSE(A_mat),b_vec)"))

    # условное форматирование невязки
    rng = "%s%d:%s%d" % (get_column_letter(cr), r0, get_column_letter(cr), r0 + n - 1)
    ws.conditional_formatting.add(rng, FormulaRule(
        formula=["ABS(%s%d)<=%s" % (get_column_letter(cr), r0, tol_name)], fill=FILL_OK))
    ws.conditional_formatting.add(rng, FormulaRule(
        formula=["ABS(%s%d)>%s" % (get_column_letter(cr), r0, tol_name)], fill=FILL_BAD))

    # проверка ввода
    dv = DataValidation(type="decimal", operator="between", formula1=-1e6, formula2=1e6,
                        allow_blank=False, showErrorMessage=True,
                        errorTitle="Не число", error="Введите число в диапазоне ±1e6")
    ws.add_data_validation(dv)
    dv.add("%s%d:%s%d" % (get_column_letter(cA0), r0, get_column_letter(cb), r0 + n - 1))

    for j in range(1, cr + 1):
        ws.column_dimensions[get_column_letter(j)].width = 13
    ws.freeze_panes = "B3"
    return ws


# ════════════════════════════════════════════════════════════
#  Лист «Крамер_LIVE»
# ════════════════════════════════════════════════════════════
def _sheet_cramer(wb, n):
    ws = wb.create_sheet("Крамер_LIVE")
    ws["A1"] = "Крамер · LIVE: det Aᵢ через MDETERM вспомогательных матриц"
    ws["A1"].font = F_TITLE
    ws["A2"] = "det A ="
    ws["B2"] = "=det_A"
    ws["B2"].font = F_FORMULA
    row = 4
    for i in range(n):
        ws.cell(row=row - 1, column=1, value="A%d (столбец %d заменён на b)" % (i + 1, i + 1)).font = Font(bold=True)
        for r in range(n):
            for c in range(n):
                if c == i:
                    f = "=INDEX(b_vec,%d)" % (r + 1)
                else:
                    f = "=INDEX(A_mat,%d,%d)" % (r + 1, c + 1)
                ws.cell(row=row + r, column=2 + c, value=f)
        ref = "$B$%d:$%s$%d" % (row, get_column_letter(1 + n), row + n - 1)
        ws.cell(row=row, column=n + 3, value="=MDETERM(%s)" % ref).font = F_FORMULA
        ws.cell(row=row, column=n + 4,
                value="=%s%d/det_A" % (get_column_letter(n + 3), row)).font = F_FORMULA
        ws.cell(row=row - 1, column=n + 3, value="det A%d" % (i + 1)).font = F_HEAD
        ws.cell(row=row - 1, column=n + 4, value="x%d" % (i + 1)).font = F_HEAD
        row += n + 2
    for j in range(1, n + 5):
        ws.column_dimensions[get_column_letter(j)].width = 13
    return ws


# ════════════════════════════════════════════════════════════
#  Лист «Сравнение» + диаграмма
# ════════════════════════════════════════════════════════════
def _sheet_compare(wb, tb: D.TableBlock):
    ws = wb.create_sheet("Сравнение")
    ws["A1"] = tb.caption or "Сравнение методов"
    ws["A1"].font = F_TITLE
    for j, h in enumerate(tb.headers, 1):
        cc = ws.cell(row=2, column=j, value=h)
        cc.font = F_HEAD; cc.fill = FILL_HEAD
    for ri, row in enumerate(tb.rows, 3):
        for j, v in enumerate(row, 1):
            ws.cell(row=ri, column=j, value=v if D.is_num(v) else str(v))
    last = 2 + len(tb.rows)
    # выбрать числовую колонку для диаграммы (предпочтительно невязка/итерации)
    numcol = None
    for j, h in enumerate(tb.headers):
        if any(k in h.lower() for k in ("невяз", "iter", "итер", "|f")):
            if all(D.is_num(r[j]) for r in tb.rows if j < len(r)):
                numcol = j + 1
                break
    if numcol is None:
        for j in range(len(tb.headers)):
            if all(D.is_num(r[j]) for r in tb.rows if j < len(r)):
                numcol = j + 1
                break
    if numcol and tb.rows:
        ch = BarChart()
        ch.title = tb.headers[numcol - 1]
        ch.y_title = tb.headers[numcol - 1]
        ch.x_title = "Метод"
        data = Reference(ws, min_col=numcol, min_row=2, max_row=last)
        cats = Reference(ws, min_col=1, min_row=3, max_row=last)
        ch.add_data(data, titles_from_data=True)
        ch.set_categories(cats)
        ch.height = 8
        ch.width = 16
        ws.add_chart(ch, "A%d" % (last + 2))
    for j in range(1, len(tb.headers) + 1):
        ws.column_dimensions[get_column_letter(j)].width = 16
    return ws


# ════════════════════════════════════════════════════════════
#  Лист «Шаги»
# ════════════════════════════════════════════════════════════
def _sheet_steps(wb, sb: D.StepsBlock):
    ws = wb.create_sheet("Шаги")
    ws["A1"] = "Пошаговое решение"
    ws["A1"].font = F_TITLE
    r = 3
    for i, st in enumerate(sb.steps, 1):
        t, sub, mat, note = D.norm_step(st)
        ws.cell(row=r, column=1, value=i)
        ws.cell(row=r, column=2, value=t).font = Font(bold=True)
        r += 1
        if sub:
            ws.cell(row=r, column=2, value=sub); r += 1
        if mat:
            for line in mat.splitlines():
                ws.cell(row=r, column=2, value=line); r += 1
        if note:
            ws.cell(row=r, column=2, value="· " + note); r += 1
        r += 1
    ws.column_dimensions["B"].width = 70
    return ws


# ════════════════════════════════════════════════════════════
#  Лист «Параметры» (tol)
# ════════════════════════════════════════════════════════════
def _sheet_params(wb, tol):
    ws = wb.create_sheet("Параметры")
    ws["A1"] = "Допуск невязки (tol)"
    ws["B1"] = tol
    ws["B1"].fill = FILL_INPUT
    wb.defined_names.add(DefinedName("tol", attr_text="'Параметры'!$B$1"))
    ws["A3"] = "Меняйте tol — условное форматирование невязок пересчитается."
    return ws


# ════════════════════════════════════════════════════════════
#  Главная функция экспорта
# ════════════════════════════════════════════════════════════
def export_xlsx(doc: D.Document, path: str, tol: float = TOL_DEFAULT) -> str:
    _need()
    wb = Workbook()
    _sheet_report(wb, doc)
    _sheet_params(wb, tol)
    slae = extract_slae(doc)
    if slae:
        A, b = slae
        n = len(A)
        if n >= 2 and all(len(r) == n for r in A) and len(b) == n:
            _sheet_slae(wb, A, b)
            _sheet_cramer(wb, n)
    tb = _first_table(doc)
    if tb:
        _sheet_compare(wb, tb)
    sb = _first_steps(doc)
    if sb:
        _sheet_steps(wb, sb)
    wb.save(path)
    return path


def _register():
    if HAVE:
        D.register("xlsx", ".xlsx", export_xlsx, binary=True,
                   requires=("openpyxl",),
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


_register()


def install(cls, *args, **kwargs):
    _register()
    cls.nm_export_xlsx = staticmethod(export_xlsx)
    cls.nm_extract_slae = staticmethod(extract_slae)
    return cls


# ════════════════════════════════════════════════════════════
#  Самотест
# ════════════════════════════════════════════════════════════
def selftest(verbose=True) -> bool:
    if not HAVE:
        if verbose:
            print("SKIP: openpyxl не установлен (pip install openpyxl)")
        return True
    ok = True

    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and cond

    doc = D.Document("Тест Excel LIVE", {"вуз": "НГТУ"})
    A = [[4., -1., 1.], [2., 5., -2.], [1., 2., 4.]]
    b = [12., 9., 1.]
    doc.slae = (A, b)
    s = doc.section("СЛАУ")
    s.matrix([A[i] + [b[i]] for i in range(3)], label="[A|b]")
    s.table(["Метод", "Корень", "|f(root)|", "Итер."],
            [["Гаусс", 2.0, 1e-12, 3], ["Крамер", 2.0, 0.0, 3]],
            rules=[(2, "ok", "ok")], caption="Сравнение")
    s.steps([("Шаг 1", "c=1.5", "", "заметка")])
    fp = os.path.join(tempfile.gettempdir(), "nm_i7_test.xlsx")
    export_xlsx(doc, fp)
    check("файл создан", os.path.exists(fp))
    wb = openpyxl.load_workbook(fp)
    names = set(wb.defined_names.keys()) if hasattr(wb.defined_names, "keys") else set(wb.defined_names)
    check("именованные диапазоны", {"A_mat", "b_vec", "x_sol", "inv_mat", "det_A", "tol"} <= names)
    check("листы", {"СЛАУ_LIVE", "Крамер_LIVE", "Сравнение", "Шаги", "Параметры"} <= set(wb.sheetnames))
    ws = wb["СЛАУ_LIVE"]
    formulas = [c.value for row in ws.iter_rows() for c in row
                if isinstance(c.value, str) and c.value.startswith("=")]
    check("MMULT", any("MMULT" in f for f in formulas))
    check("MINVERSE", any("MINVERSE" in f for f in formulas))
    check("MDETERM", any("MDETERM" in f for f in formulas))
    check("условное форматирование", len(ws.conditional_formatting) > 0)
    check("проверка ввода", len(ws.data_validations.dataValidation) > 0)
    wc = wb["Сравнение"]
    check("диаграмма", len(wc._charts) > 0)
    check("xlsx в реестре", "xlsx" in D.available())
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ", "·", fp)
    return ok


if __name__ == "__main__":
    selftest()