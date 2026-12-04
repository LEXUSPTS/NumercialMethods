# nm_i_pdf.py — I6: PDF по ГОСТ 7.32 поверх nm_doc
# Требует: pip install reportlab   (опционально cairosvg для SVG)
# Самотест: python nm_i_pdf.py
from __future__ import annotations

import io
import os
import tempfile
from typing import List, Optional

import nm_doc as D

try:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (BaseDocTemplate, Frame, Image, PageBreak,
                                    PageTemplate, Paragraph, Spacer, Table,
                                    TableStyle, Preformatted)
    from reportlab.platypus.tableofcontents import TableOfContents
    HAVE = True
except Exception:
    HAVE = False

try:
    import cairosvg
    HAVE_SVG = True
except Exception:
    HAVE_SVG = False

PAGE_W, PAGE_H = A4 if HAVE else (0, 0)
M_LEFT, M_RIGHT, M_TOP, M_BOT = 30 * mm, 10 * mm, 20 * mm, 20 * mm if HAVE else (0, 0, 0, 0)

_FONT_DIRS = [
    "C:/Windows/Fonts",
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/truetype/msttcorefonts",
    "/Library/Fonts",
    "/System/Library/Fonts",
]
_REG = ["times.ttf", "Times New Roman.ttf", "DejaVuSerif.ttf", "arial.ttf", "segoeui.ttf"]
_BOLD = ["timesbd.ttf", "Times New Roman Bold.ttf", "DejaVuSerif-Bold.ttf", "arialbd.ttf", "segoeuib.ttf"]
_ITAL = ["timesi.ttf", "Times New Roman Italic.ttf", "DejaVuSerif-Italic.ttf", "ariali.ttf", "segoeuii.ttf"]
_MONO = ["consolas.ttf", "cour.ttf", "DejaVuSansMono.ttf", "CascadiaMono.ttf"]

F_REG = F_BOLD = F_ITAL = F_MONO = None


def _find(cands):
    for d in _FONT_DIRS:
        for c in cands:
            p = os.path.join(d, c)
            if os.path.exists(p):
                return p
    return None


def _fonts():
    global F_REG, F_BOLD, F_ITAL, F_MONO
    if F_REG:
        return
    pr, pb, pi, pm = _find(_REG), _find(_BOLD), _find(_ITAL), _find(_MONO)
    if not pr:
        raise ImportError("Не найден TTF-шрифт с кириллицей (times.ttf/arial.ttf/DejaVuSerif). "
                          "Установите шрифты или используйте MD/HTML.")
    pdfmetrics.registerFont(TTFont("NMReg", pr))
    F_REG = "NMReg"
    if pb:
        pdfmetrics.registerFont(TTFont("NMBold", pb)); F_BOLD = "NMBold"
    else:
        F_BOLD = F_REG
    if pi:
        pdfmetrics.registerFont(TTFont("NMItal", pi)); F_ITAL = "NMItal"
    else:
        F_ITAL = F_REG
    if pm:
        pdfmetrics.registerFont(TTFont("NMMono", pm)); F_MONO = "NMMono"
    else:
        F_MONO = F_REG
    pdfmetrics.registerFontFamily(F_REG, normal=F_REG, bold=F_BOLD, italic=F_ITAL, boldItalic=F_BOLD)


def _need():
    if not HAVE:
        raise ImportError("Для PDF нужен reportlab: pip install reportlab")
    _fonts()


# ════════════════════════════════════════════════════════════
#  Стили
# ════════════════════════════════════════════════════════════
def _styles():
    s = {}
    s["body"] = ParagraphStyle("NMBody", fontName=F_REG, fontSize=14, leading=21,
                               alignment=TA_JUSTIFY, firstLineIndent=12.5 * mm,
                               spaceAfter=6)
    s["h1"] = ParagraphStyle("NMH1", fontName=F_BOLD, fontSize=14, leading=21,
                             spaceBefore=12, spaceAfter=6, alignment=TA_LEFT)
    s["h2"] = ParagraphStyle("NMH2", fontName=F_BOLD, fontSize=14, leading=21,
                             spaceBefore=10, spaceAfter=5, alignment=TA_LEFT)
    s["h3"] = ParagraphStyle("NMH3", fontName=F_BOLD, fontSize=14, leading=21,
                             spaceBefore=8, spaceAfter=4, alignment=TA_LEFT)
    s["cap"] = ParagraphStyle("NMCap", fontName=F_REG, fontSize=12, leading=16,
                              alignment=TA_LEFT, spaceAfter=4)
    s["capfig"] = ParagraphStyle("NMCapFig", fontName=F_REG, fontSize=12, leading=16,
                                 alignment=TA_CENTER, spaceBefore=4)
    s["mono"] = ParagraphStyle("NMMono", fontName=F_MONO, fontSize=11, leading=14,
                               alignment=TA_LEFT, leftIndent=12.5 * mm, spaceAfter=4)
    s["eq"] = ParagraphStyle("NMEq", fontName=F_ITAL, fontSize=14, leading=21,
                             alignment=TA_CENTER, spaceAfter=6)
    s["title"] = ParagraphStyle("NMTitle", fontName=F_BOLD, fontSize=16, leading=22,
                                alignment=TA_CENTER, spaceAfter=8)
    s["tc"] = ParagraphStyle("NMTC", fontName=F_REG, fontSize=12, leading=16,
                             alignment=TA_CENTER)
    s["tcell"] = ParagraphStyle("NMCell", fontName=F_REG, fontSize=12, leading=15)
    s["tcellr"] = ParagraphStyle("NMCellR", fontName=F_REG, fontSize=12, leading=15,
                                 alignment=TA_RIGHT)
    s["thead"] = ParagraphStyle("NMHead", fontName=F_BOLD, fontSize=12, leading=15,
                                alignment=TA_CENTER, textColor=colors.white)
    return s


# ════════════════════════════════════════════════════════════
#  Документ с оглавлением и нумерацией
# ════════════════════════════════════════════════════════════
class _GostDoc(BaseDocTemplate):
    def __init__(self, path, title, **kw):
        super().__init__(path, pagesize=A4,
                         leftMargin=M_LEFT, rightMargin=M_RIGHT,
                         topMargin=M_TOP, bottomMargin=M_BOT,
                         title=title, **kw)
        frame = Frame(M_LEFT, M_BOT, PAGE_W - M_LEFT - M_RIGHT,
                      PAGE_H - M_TOP - M_BOT, id="main")
        self.addPageTemplates([PageTemplate(id="gost", frames=[frame],
                                            onPage=self._on_page)])
        self._toc_entries = []

    def _on_page(self, canv, doc):
        canv.saveState()
        canv.setFont(F_REG, 12)
        if canv.getPageNumber() > 1:
            canv.drawCentredString(PAGE_W / 2, 10 * mm, str(canv.getPageNumber()))
        canv.restoreState()

    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph):
            name = flowable.style.name
            if name in ("NMH1", "NMH2", "NMH3"):
                level = {"NMH1": 0, "NMH2": 1, "NMH3": 2}[name]
                text = flowable.getPlainText()
                self.notify("TOCEntry", (level, text, self.page))


# ════════════════════════════════════════════════════════════
#  Титульный лист
# ════════════════════════════════════════════════════════════
def _title_page(meta, title, S):
    flow = []
    def c(text, size=14, bold=False, gap=6):
        st = ParagraphStyle("t", fontName=F_BOLD if bold else F_REG, fontSize=size,
                            leading=size + 4, alignment=TA_CENTER, spaceAfter=gap)
        flow.append(Paragraph(text, st))
    c(meta.get("вуз", "Министерство науки и высшего образования РФ"), 12)
    c(meta.get("кафедра", ""), 12)
    flow.append(Spacer(1, 30 * mm))
    c(meta.get("тип", "ОТЧЁТ"), 16, True)
    c("по дисциплине «%s»" % meta.get("дисциплина", "Численные методы"), 14)
    flow.append(Spacer(1, 10 * mm))
    c(title, 16, True)
    flow.append(Spacer(1, 20 * mm))
    right = ParagraphStyle("r", fontName=F_REG, fontSize=14, leading=20, alignment=TA_RIGHT)
    for lab, key in (("Выполнил:", "ФИО"), ("Группа:", "группа"),
                     ("Вариант:", "вариант"), ("Проверил:", "преподаватель")):
        if meta.get(key):
            flow.append(Paragraph("%s %s" % (lab, meta[key]), right))
    flow.append(Spacer(1, 20 * mm))
    c("%s %s" % (meta.get("город", ""), meta.get("год", "")), 12)
    flow.append(PageBreak())
    return flow


# ════════════════════════════════════════════════════════════
#  Блоки → PDF
# ════════════════════════════════════════════════════════════
def _mat_text(b):
    if not b.data:
        return ""
    w = max(len(D.fmt(v, b.prec)) for r in b.data for v in r) + 1
    rows = [" ".join(D.fmt(v, b.prec).rjust(w) for v in r) for r in b.data]
    if b.brackets == "none":
        body = "\n".join(rows)
    else:
        l, r = ("(", ")") if b.brackets == "pmatrix" else ("[", "]")
        body = "\n".join(l + " " + x + " " + r for x in rows)
    if b.label:
        body = b.label + " =\n" + body
    return body


def _table(b, S):
    n = len(b.headers)
    data = [[Paragraph(str(h), S["thead"]) for h in b.headers]]
    for ri in range(len(b.rows)):
        row = []
        for j in range(n):
            st = S["tcellr"] if b.align[j] == "r" else S["tcell"]
            row.append(Paragraph(D.esc_html(b.cell(ri, j)), st))
        data.append(row)
    t = Table(data, repeatRows=1, hAlign="LEFT")
    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D7DEE7")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    for ri in range(len(b.rows)):
        for j in range(n):
            tg = b.tag(ri, j)
            if tg == "ok":
                cmds.append(("BACKGROUND", (j, ri + 1), (j, ri + 1), colors.HexColor("#DCFCE7")))
            elif tg == "bad":
                cmds.append(("BACKGROUND", (j, ri + 1), (j, ri + 1), colors.HexColor("#FEE2E2")))
            elif tg == "warn":
                cmds.append(("BACKGROUND", (j, ri + 1), (j, ri + 1), colors.HexColor("#FEF3C7")))
    t.setStyle(TableStyle(cmds))
    return t


def _block(b, S, cap_label, is_fig):
    flow = []
    if cap_label and not is_fig:
        flow.append(Paragraph(D.esc_html(cap_label), S["cap"]))
    if isinstance(b, D.TextBlock):
        st = S["body"]
        txt = D.esc_html(b.body)
        if b.style == "warn":
            txt = "<b>%s</b>" % txt
        flow.append(Paragraph(txt, st))
    elif isinstance(b, D.KVBlock):
        for k, v in b.pairs:
            flow.append(Paragraph("<b>%s:</b> %s" % (D.esc_html(k),
                                                   D.esc_html(D.fmt(v, 6, "auto", b.unit))), S["body"]))
    elif isinstance(b, D.ListBlock):
        for i, it in enumerate(b.items, 1):
            pre = ("%d. " % i) if b.ordered else "— "
            flow.append(Paragraph(pre + D.esc_html(it), S["body"]))
    elif isinstance(b, D.CodeBlock):
        flow.append(Preformatted(b.body, S["mono"]))
    elif isinstance(b, D.EquationBlock):
        flow.append(Paragraph(D.esc_html(b.latex), S["eq"]))
    elif isinstance(b, D.MatrixBlock):
        flow.append(Preformatted(_mat_text(b), S["mono"]))
    elif isinstance(b, D.TableBlock):
        flow.append(_table(b, S))
        flow.append(Spacer(1, 4))
    elif isinstance(b, D.StepsBlock):
        for i, st in enumerate(b.steps, 1):
            t, sub, mat, note = D.norm_step(st)
            flow.append(Paragraph("<b>%d. %s</b>" % (i, D.esc_html(t)), S["body"]))
            if sub:
                flow.append(Preformatted(sub, S["mono"]))
            if mat:
                flow.append(Preformatted(mat, S["mono"]))
            if note:
                flow.append(Paragraph("<i>%s</i>" % D.esc_html(note), S["cap"]))
    elif isinstance(b, D.SVGBlock):
        if HAVE_SVG:
            try:
                png = cairosvg.svg2png(bytestring=b.svg.encode("utf-8"),
                                       output_width=b.width, output_height=b.height)
                img = Image(io.BytesIO(png), width=160 * mm, height=160 * mm * b.height / b.width)
                flow.append(img)
            except Exception:
                flow.append(Paragraph("[SVG: ошибка конвертации]", S["cap"]))
        else:
            flow.append(Paragraph("[SVG: установите cairosvg]", S["cap"]))
    elif isinstance(b, D.PageBreak):
        flow.append(PageBreak())
    if cap_label and is_fig:
        flow.append(Paragraph(D.esc_html(cap_label), S["capfig"]))
    return flow


# ════════════════════════════════════════════════════════════
#  Главная функция
# ════════════════════════════════════════════════════════════
def export_pdf(doc: D.Document, path: str) -> str:
    _need()
    S = _styles()
    dx = _GostDoc(path, doc.title)
    flow = _title_page(doc.meta, doc.title, S)
    if doc.toc and doc.sections:
        flow.append(Paragraph("СОДЕРЖАНИЕ", S["h1"]))
        toc = TableOfContents()
        toc.levelStyles = [
            ParagraphStyle("t1", fontName=F_REG, fontSize=12, leading=16, leftIndent=0),
            ParagraphStyle("t2", fontName=F_REG, fontSize=12, leading=16, leftIndent=10 * mm),
            ParagraphStyle("t3", fontName=F_REG, fontSize=12, leading=16, leftIndent=20 * mm),
        ]
        flow.append(toc)
        flow.append(PageBreak())
    caps = doc.captions() if doc.number_captions else {}
    idx = 0
    for num, s in zip(doc.numbers(), doc.sections):
        title = ((num + ". ") if doc.number_sections else "") + s.title
        flow.append(Paragraph(D.esc_html(title), S["h%d" % s.level]))
        for b in s.blocks:
            cap = caps.get(idx)
            lab = ""
            if b.caption:
                lab = ("%s %d — %s" % (cap[0], cap[1], b.caption)) if cap else b.caption
            is_fig = isinstance(b, D.SVGBlock)
            flow += _block(b, S, lab, is_fig)
            idx += 1
    dx.multiBuild(flow)
    return path


def _register():
    if HAVE:
        D.register("pdf", ".pdf", export_pdf, binary=True, requires=("reportlab",),
                   mime="application/pdf")


_register()


def install(cls, *args, **kwargs):
    _register()
    cls.nm_export_pdf = staticmethod(export_pdf)
    return cls


# ════════════════════════════════════════════════════════════
#  Самотест
# ════════════════════════════════════════════════════════════
def _demo():
    d = D.Document("Решение нелинейного уравнения",
                   {"вуз": "НГТУ", "кафедра": "Прикладная математика",
                    "ФИО": "Иванов И.И.", "группа": "ПМ-21", "вариант": "7",
                    "преподаватель": "Петров П.П.", "город": "Нижний Новгород", "год": "2026"})
    s = d.section("Постановка задачи", 1)
    s.kv([("f(x)", "x^2-4"), ("a", 0), ("b", 3), ("σ", 1e-9)])
    s.text("Требуется найти корень с заданной точностью методом половинного деления.")
    s = d.section("Результаты", 1)
    s.table(["Метод", "Корень", "|f(root)|", "Итер."],
            [["Бисекция", 2.0, 1e-12, 31], ["Ньютон", 2.0, 0.0, 5]],
            rules=[(2, "ok", "ok")], caption="Сравнение методов")
    s.matrix([[4, -1, 1], [2, 5, -2], [1, 2, 4]], label="A")
    s.steps([("Шаг 1", "c=(0+3)/2=1.5", "", "f(c)<0 → a=c"),
             ("Шаг 2", "c=2.25", "1 2\n3 4", "знак сменился")])
    s.svg("<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'></svg>", caption="График")
    return d


def selftest(verbose=True) -> bool:
    if not HAVE:
        if verbose:
            print("SKIP: reportlab не установлен (pip install reportlab)")
        return True
    ok = True

    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and cond

    try:
        _fonts()
        check("шрифт кириллицы", F_REG is not None)
    except Exception as ex:
        check("шрифт кириллицы (%s)" % ex, False)
        return False
    d = _demo()
    fp = os.path.join(tempfile.gettempdir(), "nm_i6_test.pdf")
    export_pdf(d, fp)
    check("файл создан", os.path.exists(fp))
    check("размер > 5KB", os.path.getsize(fp) > 5000)
    with open(fp, "rb") as fh:
        head = fh.read(5)
    check("сигнатура PDF", head == b"%PDF-")
    check("pdf в реестре", "pdf" in D.available())
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ", "·", fp)
    return ok


if __name__ == "__main__":
    selftest()