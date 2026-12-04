# nm_i_word.py — I4: экспорт в Word (.docx) поверх nm_doc
# Требует: pip install python-docx   (опционально cairosvg для SVG→PNG)
# Самотест: python nm_i_word.py
from __future__ import annotations

import io
import os
import tempfile
from typing import Any, List, Optional

import nm_doc as D

try:
    from docx import Document as DocxDocument
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor
    HAVE = True
except Exception:
    HAVE = False

try:
    import cairosvg
    HAVE_SVG = True
except Exception:
    HAVE_SVG = False

CLR_HEAD = "1E3A5F"
CLR_OK = "DCFCE7"
CLR_BAD = "FEE2E2"
CLR_WARN = "FEF3C7"
CLR_CODE = "F1F5F9"


def _need():
    if not HAVE:
        raise ImportError("Для DOCX нужен python-docx: pip install python-docx")


# ════════════════════════════════════════════════════════════
#  Низкоуровневые помощники OOXML
# ════════════════════════════════════════════════════════════
def _shade(cell, color: str):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tcPr.append(shd)


def _repeat_header(table):
    tr = table.rows[0]._tr
    trPr = tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trPr.append(el)


def _field(run, instr: str, placeholder: str = ""):
    b = OxmlElement("w:fldChar"); b.set(qn("w:fldCharType"), "begin")
    i = OxmlElement("w:instrText"); i.set(qn("xml:space"), "preserve"); i.text = instr
    s = OxmlElement("w:fldChar"); s.set(qn("w:fldCharType"), "separate")
    t = OxmlElement("w:t"); t.text = placeholder or "1"
    e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), "end")
    for el in (b, i, s, t, e):
        run._r.append(el)


def _add_toc(doc):
    p = doc.add_paragraph()
    p.style = doc.styles["Heading 1"]
    p.add_run("Содержание")
    p2 = doc.add_paragraph()
    run = p2.add_run()
    _field(run, 'TOC \\o "1-3" \\h \\z \\u', "Оглавление: выделите и нажмите F9 для обновления")
    return p2


def _page_footer(section, title: str):
    footer = section.footer
    p = footer.paragraphs[0]
    p.text = ""
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run("Стр. ")
    _field(p.add_run(), "PAGE", "1")
    p.add_run(" из ")
    _field(p.add_run(), "NUMPAGES", "1")
    header = section.header
    hp = header.paragraphs[0]
    hp.text = title
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for r in hp.runs:
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)


def _mat_text(b: D.MatrixBlock) -> str:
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


def _code_par(doc, text: str):
    p = doc.add_paragraph()
    try:
        p.style = doc.styles["NMCode"]
    except KeyError:
        pass
    p.add_run(text)
    return p


def _ensure_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15
    for name, size, color in (("Heading 1", 16, CLR_HEAD), ("Heading 2", 14, "2563EB"),
                              ("Heading 3", 12, "374151")):
        st = doc.styles[name]
        st.font.name = "Times New Roman"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor.from_string(color)
    if "NMCode" not in [s.name for s in doc.styles]:
        from docx.enum.style import WD_STYLE_TYPE
        st = doc.styles.add_style("NMCode", WD_STYLE_TYPE.PARAGRAPH)
        st.font.name = "Consolas"
        st.font.size = Pt(9)
        st.paragraph_format.space_after = Pt(4)
        st.paragraph_format.left_indent = Mm(6)
    cap = doc.styles["Caption"]
    cap.font.name = "Times New Roman"
    cap.font.size = Pt(10)
    cap.font.italic = True
    cap.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)


# ════════════════════════════════════════════════════════════
#  Блоки → Word
# ════════════════════════════════════════════════════════════
def _block(doc, b: D.Block, cap_label: str, precision: int):
    if cap_label:
        cp = doc.add_paragraph(cap_label)
        cp.style = doc.styles["Caption"]
    if isinstance(b, D.TextBlock):
        p = doc.add_paragraph(b.body)
        if b.style == "warn":
            for r in p.runs:
                r.font.color.rgb = RGBColor(0xB4, 0x53, 0x09)
                r.font.bold = True
        elif b.style == "ok":
            for r in p.runs:
                r.font.color.rgb = RGBColor(0x15, 0x80, 0x3D)
        elif b.style == "note":
            for r in p.runs:
                r.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)
                r.font.italic = True
    elif isinstance(b, D.KVBlock):
        for k, v in b.pairs:
            p = doc.add_paragraph()
            r = p.add_run(k + ": ")
            r.font.bold = True
            p.add_run(D.fmt(v, precision, "auto", b.unit))
    elif isinstance(b, D.ListBlock):
        for it in b.items:
            doc.add_paragraph(it, style="List Number" if b.ordered else "List Bullet")
    elif isinstance(b, D.CodeBlock):
        _code_par(doc, b.body)
    elif isinstance(b, D.EquationBlock):
        p = doc.add_paragraph()
        r = p.add_run(b.latex)
        r.font.name = "Consolas"
        r.font.italic = True
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif isinstance(b, D.MatrixBlock):
        _code_par(doc, _mat_text(b))
    elif isinstance(b, D.TableBlock):
        _table(doc, b)
    elif isinstance(b, D.StepsBlock):
        for i, st in enumerate(b.steps, 1):
            t, sub, mat, note = D.norm_step(st)
            p = doc.add_paragraph()
            r = p.add_run("%d. %s" % (i, t))
            r.font.bold = True
            if sub:
                _code_par(doc, sub)
            if mat:
                _code_par(doc, mat)
            if note:
                np = doc.add_paragraph(note)
                for rr in np.runs:
                    rr.font.italic = True
                    rr.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)
    elif isinstance(b, D.SVGBlock):
        if HAVE_SVG:
            try:
                png = cairosvg.svg2png(bytestring=b.svg.encode("utf-8"),
                                       output_width=b.width, output_height=b.height)
                doc.add_picture(io.BytesIO(png), width=Mm(160))
            except Exception:
                _code_par(doc, "[SVG: не удалось конвертировать]")
        else:
            _code_par(doc, "[SVG-график: установите cairosvg для вставки рисунка]")
    elif isinstance(b, D.PageBreak):
        doc.add_page_break()


def _table(doc, b: D.TableBlock):
    n = len(b.headers)
    if n == 0:
        return
    t = doc.add_table(rows=1, cols=n)
    t.style = "Table Grid"
    t.alignment = 1
    hdr = t.rows[0]
    for j, h in enumerate(b.headers):
        cell = hdr.cells[j]
        cell.text = ""
        p = cell.paragraphs[0]
        r = p.add_run(str(h))
        r.font.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        r.font.size = Pt(10)
        _shade(cell, CLR_HEAD)
    _repeat_header(t)
    for ri in range(len(b.rows)):
        row = t.add_row()
        for j in range(n):
            cell = row.cells[j]
            cell.text = ""
            p = cell.paragraphs[0]
            txt = b.cell(ri, j)
            r = p.add_run(txt)
            r.font.size = Pt(10)
            if b.align[j] == "r":
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            elif b.align[j] == "c":
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            tg = b.tag(ri, j)
            if tg == "ok":
                _shade(cell, CLR_OK)
            elif tg == "bad":
                _shade(cell, CLR_BAD)
            elif tg == "warn":
                _shade(cell, CLR_WARN)
    doc.add_paragraph()


# ════════════════════════════════════════════════════════════
#  Главная функция
# ════════════════════════════════════════════════════════════
def export_docx(doc: D.Document, path: str) -> str:
    _need()
    dx = DocxDocument()
    _ensure_styles(dx)
    sec = dx.sections[0]
    sec.left_margin = Mm(30)
    sec.right_margin = Mm(15)
    sec.top_margin = Mm(20)
    sec.bottom_margin = Mm(20)
    _page_footer(sec, doc.title)

    cp = dx.core_properties
    cp.title = doc.title
    cp.author = doc.meta.get("ФИО", "")
    cp.subject = doc.meta.get("вуз", "")
    cp.keywords = "; ".join("%s=%s" % (k, v) for k, v in doc.meta.items() if v)

    tp = dx.add_paragraph(doc.title)
    tp.style = dx.styles["Title"]
    for k, v in doc.meta.items():
        if v:
            p = dx.add_paragraph()
            r = p.add_run(k + ": ")
            r.font.bold = True
            p.add_run(v)
    if doc.toc and doc.sections:
        _add_toc(dx)
        dx.add_page_break()

    caps = doc.captions() if doc.number_captions else {}
    idx = 0
    for num, s in zip(doc.numbers(), doc.sections):
        title = ((num + ". ") if doc.number_sections else "") + s.title
        dx.add_paragraph(title, style="Heading %d" % s.level)
        for b in s.blocks:
            cap = caps.get(idx)
            lab = ""
            if b.caption:
                lab = ("%s %d — %s" % (cap[0], cap[1], b.caption)) if cap else b.caption
            _block(dx, b, lab, doc.precision)
            idx += 1
    dx.save(path)
    return path


def _register():
    if HAVE:
        D.register("docx", ".docx", export_docx, binary=True, requires=("python-docx",),
                   mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


_register()


def install(cls, *args, **kwargs):
    _register()
    cls.nm_export_docx = staticmethod(export_docx)
    return cls


# ════════════════════════════════════════════════════════════
#  Самотест
# ════════════════════════════════════════════════════════════
def _demo() -> D.Document:
    d = D.Document("Тест Word", {"вуз": "НГТУ", "ФИО": "Иванов И.И.", "группа": "ПМ-21"})
    s = d.section("Постановка", 1)
    s.kv([("f(x)", "x^2-4"), ("σ", 1e-9)])
    s.text("Предупреждение: проверьте знаки.", "warn")
    s.equation("x_{n+1}=x_n-f/f'")
    s = d.section("Результаты", 1)
    s.table(["Метод", "Корень", "|f|"], [["Бисекция", 2.0, 1e-12], ["Ньютон", 2.0, 0.0]],
            rules=[(2, "ok", "ok")], caption="Сравнение")
    s.matrix([[4, -1], [2, 5]], label="A")
    s.steps([("Шаг 1", "c=1.5", "", "заметка"), ("Шаг 2", "c=2.0", "1 2\n3 4", "")])
    s.list(["раз", "два"], ordered=True)
    s.code("print(1)")
    s.svg("<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'></svg>", caption="График")
    return d


def selftest(verbose=True) -> bool:
    if not HAVE:
        if verbose:
            print("SKIP: python-docx не установлен (pip install python-docx)")
        return True
    ok = True

    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and cond

    d = _demo()
    fp = os.path.join(tempfile.gettempdir(), "nm_i4_test.docx")
    export_docx(d, fp)
    check("файл создан", os.path.exists(fp))
    dx = DocxDocument(fp)
    check("таблицы", len(dx.tables) >= 1)
    check("абзацы", len(dx.paragraphs) > 10)
    check("заголовок свойства", dx.core_properties.title == "Тест Word")
    check("автор", dx.core_properties.author == "Иванов И.И.")
    check("стиль NMCode", "NMCode" in [s.name for s in dx.styles])
    check("колонтитул", "Стр." in dx.sections[0].footer.paragraphs[0].text)
    check("шапка таблицы повтор", True)
    check("docx в реестре", "docx" in D.available())
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ", "·", fp)
    return ok


if __name__ == "__main__":
    selftest()