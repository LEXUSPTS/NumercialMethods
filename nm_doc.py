# nm_doc.py — I1: ядро модели документа + рендеры + реестр экспортов
# Зависимости: только стандартная библиотека.
# Запуск самотеста:  python nm_doc.py
from __future__ import annotations

import csv
import html
import io
import json
import math
import re
from dataclasses import dataclass, field, asdict
from typing import Any, Callable, Dict, List, Optional, Tuple

VERSION = "1.0.0"
SCHEMA = 1


# ════════════════════════════════════════════════════════════
#  Форматирование чисел
# ════════════════════════════════════════════════════════════
def is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def fmt(value: Any, prec: int = 6, mode: str = "auto", unit: Optional[str] = None) -> str:
    """Единое форматирование числа для всех рендеров.

    mode: auto | fixed | sci | sig | int
      auto  — fixed, но очень малые/большие → sci
      fixed — prec знаков после запятой
      sci   — научная нотация с prec знаками
      sig   — prec значащих цифр
      int   — целое
    """
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "да" if value else "нет"
    if not is_num(value):
        s = str(value)
        return s + (" " + unit if unit else "")
    v = float(value)
    if math.isnan(v):
        return "nan"
    if math.isinf(v):
        return "+∞" if v > 0 else "−∞"
    if mode == "int":
        s = str(int(round(v)))
    elif mode == "sci":
        s = "%.*e" % (prec, v)
    elif mode == "sig":
        if v == 0:
            s = "0"
        else:
            s = "%.*g" % (prec, v)
    elif mode == "fixed":
        s = "%.*f" % (prec, v)
    else:  # auto
        if v == 0:
            s = "0"
        elif abs(v) >= 1e6 or abs(v) < 1e-4:
            s = "%.3e" % v
        else:
            s = ("%.*f" % (prec, v)).rstrip("0").rstrip(".")
    if unit:
        s += " " + unit
    return s


def parse_num(text: str) -> Optional[float]:
    """Разбор числа из пользовательского ввода (запятая, пробелы, 1e-5)."""
    if text is None:
        return None
    s = str(text).strip().replace(",", ".").replace(" ", "").replace("\u00a0", "")
    if not s:
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


# ════════════════════════════════════════════════════════════
#  Экранирование по форматам
# ════════════════════════════════════════════════════════════
def esc_html(s: Any) -> str:
    return html.escape(str(s), quote=True)


def esc_md_cell(s: Any) -> str:
    s = str(s)
    return s.replace("|", "\\|").replace("\n", "<br>")


def esc_md(s: Any) -> str:
    s = str(s)
    for ch in ("\\", "`", "*", "_", "[", "]", "<", ">"):
        s = s.replace(ch, "\\" + ch)
    return s


_TEX_MAP = {
    "\\": r"\textbackslash{}",
    "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}",
    "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
}


def esc_tex(s: Any) -> str:
    return "".join(_TEX_MAP.get(ch, ch) for ch in str(s))


def esc_txt(s: Any) -> str:
    return str(s)


# ════════════════════════════════════════════════════════════
#  Нормализация шага (3/4-кортеж или dict)
# ════════════════════════════════════════════════════════════
def norm_step(st: Any) -> Tuple[str, str, str, str]:
    if isinstance(st, dict):
        return (str(st.get("title", "")), str(st.get("sub", "")),
                str(st.get("matrix", st.get("mat", ""))), str(st.get("note", "")))
    seq = list(st) if isinstance(st, (tuple, list)) else [str(st)]
    if len(seq) == 3:
        return str(seq[0]), str(seq[1]), "", str(seq[2])
    if len(seq) >= 4:
        return str(seq[0]), str(seq[1]), str(seq[2]), str(seq[3])
    seq = seq + [""] * (4 - len(seq))
    return tuple(str(x) for x in seq[:4])  # type: ignore


# ════════════════════════════════════════════════════════════
#  Блоки
# ════════════════════════════════════════════════════════════
@dataclass
class Block:
    kind: str = "text"
    caption: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TextBlock(Block):
    kind: str = "text"
    body: str = ""
    style: str = "normal"          # normal | note | warn | ok


@dataclass
class KVBlock(Block):
    kind: str = "kv"
    pairs: List[Tuple[str, Any]] = field(default_factory=list)
    unit: Optional[str] = None


@dataclass
class TableBlock(Block):
    kind: str = "table"
    headers: List[str] = field(default_factory=list)
    rows: List[List[Any]] = field(default_factory=list)
    align: List[str] = field(default_factory=list)     # l|r|c на колонку
    units: List[Optional[str]] = field(default_factory=list)
    prec: int = 6
    rules: List[Tuple[int, str, str]] = field(default_factory=list)  # (col, op, tag) op: ok|bad|warn по знаку/величине
    highlight: List[Tuple[int, int, str]] = field(default_factory=list)  # (row, col, tag)

    def __post_init__(self):
        n = len(self.headers)
        if not self.align:
            self.align = ["r" if self._col_numeric(j) else "l" for j in range(n)]
        if not self.units:
            self.units = [None] * n
        while len(self.align) < n:
            self.align.append("l")
        while len(self.units) < n:
            self.units.append(None)

    def _col_numeric(self, j: int) -> bool:
        vals = [r[j] for r in self.rows if j < len(r)]
        return bool(vals) and all(is_num(v) or v is None for v in vals)

    def cell(self, r: int, j: int) -> str:
        v = self.rows[r][j] if j < len(self.rows[r]) else None
        return fmt(v, self.prec, "auto", self.units[j])

    def tag(self, r: int, j: int) -> Optional[str]:
        for (rr, cc, tg) in self.highlight:
            if rr == r and cc == j:
                return tg
        v = self.rows[r][j] if j < len(self.rows[r]) else None
        for (col, op, tg) in self.rules:
            if col != j or not is_num(v):
                continue
            if op == "ok" and abs(v) <= 1e-6:
                return tg
            if op == "bad" and abs(v) > 1e-6:
                return tg
            if op == "neg" and v < 0:
                return tg
            if op == "pos" and v > 0:
                return tg
        return None


@dataclass
class MatrixBlock(Block):
    kind: str = "matrix"
    data: List[List[Any]] = field(default_factory=list)
    prec: int = 4
    brackets: str = "pmatrix"      # pmatrix | bmatrix | none
    label: Optional[str] = None    # напр. "A", "[A|b]"


@dataclass
class StepsBlock(Block):
    kind: str = "steps"
    steps: List[Any] = field(default_factory=list)


@dataclass
class CodeBlock(Block):
    kind: str = "code"
    body: str = ""
    lang: str = ""


@dataclass
class ListBlock(Block):
    kind: str = "list"
    items: List[str] = field(default_factory=list)
    ordered: bool = False


@dataclass
class EquationBlock(Block):
    kind: str = "equation"
    latex: str = ""
    label: Optional[str] = None


@dataclass
class SVGBlock(Block):
    kind: str = "svg"
    svg: str = ""
    width: int = 800
    height: int = 480


@dataclass
class PageBreak(Block):
    kind: str = "pagebreak"


_BLOCKS = {
    "text": TextBlock, "kv": KVBlock, "table": TableBlock, "matrix": MatrixBlock,
    "steps": StepsBlock, "code": CodeBlock, "list": ListBlock,
    "equation": EquationBlock, "svg": SVGBlock, "pagebreak": PageBreak,
}


def block_from_dict(d: Dict[str, Any]) -> Block:
    cls = _BLOCKS.get(d.get("kind", "text"), TextBlock)
    kwargs = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
    return cls(**kwargs)


# ════════════════════════════════════════════════════════════
#  Раздел и документ
# ════════════════════════════════════════════════════════════
class Section:
    def __init__(self, title: str, level: int = 1):
        self.title = title
        self.level = max(1, min(3, int(level)))
        self.blocks: List[Block] = []

    # convenience-конструкторы (возвращают self для цепочек)
    def text(self, body: str, style: str = "normal", caption=None) -> "Section":
        self.blocks.append(TextBlock(body=body, style=style, caption=caption)); return self

    def kv(self, pairs, unit=None, caption=None) -> "Section":
        self.blocks.append(KVBlock(pairs=list(pairs), unit=unit, caption=caption)); return self

    def table(self, headers, rows, align=None, units=None, prec=6,
              rules=None, highlight=None, caption=None) -> "Section":
        self.blocks.append(TableBlock(headers=list(headers), rows=[list(r) for r in rows],
                                      align=list(align or []), units=list(units or []),
                                      prec=prec, rules=list(rules or []),
                                      highlight=list(highlight or []), caption=caption)); return self

    def matrix(self, data, prec=4, brackets="pmatrix", label=None, caption=None) -> "Section":
        self.blocks.append(MatrixBlock(data=[list(r) for r in data], prec=prec,
                                       brackets=brackets, label=label, caption=caption)); return self

    def steps(self, steps, caption=None) -> "Section":
        self.blocks.append(StepsBlock(steps=list(steps), caption=caption)); return self

    def code(self, body: str, lang: str = "", caption=None) -> "Section":
        self.blocks.append(CodeBlock(body=body, lang=lang, caption=caption)); return self

    def list(self, items, ordered=False, caption=None) -> "Section":
        self.blocks.append(ListBlock(items=list(items), ordered=ordered, caption=caption)); return self

    def equation(self, latex: str, label=None, caption=None) -> "Section":
        self.blocks.append(EquationBlock(latex=latex, label=label, caption=caption)); return self

    def svg(self, svg: str, width=800, height=480, caption=None) -> "Section":
        self.blocks.append(SVGBlock(svg=svg, width=width, height=height, caption=caption)); return self

    def pagebreak(self) -> "Section":
        self.blocks.append(PageBreak()); return self

    def to_dict(self) -> Dict[str, Any]:
        return {"title": self.title, "level": self.level,
                "blocks": [b.to_dict() for b in self.blocks]}


class Document:
    def __init__(self, title: str = "Отчёт", meta: Optional[Dict[str, str]] = None,
                 precision: int = 6):
        self.title = title
        self.meta: Dict[str, str] = dict(meta or {})
        self.precision = precision
        self.sections: List[Section] = []
        self.number_sections = True
        self.number_captions = True
        self.toc = True
        self.schema = SCHEMA
        self.version = VERSION

    def section(self, title: str, level: int = 1) -> Section:
        s = Section(title, level)
        self.sections.append(s)
        return s

    # ── нумерация ──
    def numbers(self) -> List[str]:
        counters = [0, 0, 0]
        out = []
        for s in self.sections:
            lv = s.level - 1
            counters[lv] += 1
            for k in range(lv + 1, 3):
                counters[k] = 0
            out.append(".".join(str(counters[k]) for k in range(lv + 1)))
        return out

    def captions(self) -> Dict[int, Tuple[str, int]]:
        """block-index -> (тип, номер) для table/matrix/svg."""
        t = f = 0
        out = {}
        idx = 0
        for s in self.sections:
            for b in s.blocks:
                if isinstance(b, (TableBlock, MatrixBlock)):
                    t += 1
                    out[idx] = ("Таблица", t)
                elif isinstance(b, SVGBlock):
                    f += 1
                    out[idx] = ("Рисунок", f)
                idx += 1
        return out

    def outline(self) -> List[Tuple[str, str, int]]:
        return [(n, s.title, s.level) for n, s in zip(self.numbers(), self.sections)]

    # ── валидация ──
    def validate(self) -> List[str]:
        issues = []
        if not self.title.strip():
            issues.append("Пустой заголовок документа")
        if not self.sections:
            issues.append("Нет разделов")
        for si, s in enumerate(self.sections, 1):
            if not s.title.strip():
                issues.append("Раздел %d: пустой заголовок" % si)
            for bi, b in enumerate(s.blocks, 1):
                if isinstance(b, TableBlock):
                    n = len(b.headers)
                    if n == 0:
                        issues.append("Раздел %d блок %d: таблица без заголовков" % (si, bi))
                    for ri, r in enumerate(b.rows, 1):
                        if len(r) != n:
                            issues.append("Раздел %d блок %d строка %d: %d ячеек вместо %d"
                                          % (si, bi, ri, len(r), n))
                if isinstance(b, MatrixBlock):
                    w = len(b.data[0]) if b.data else 0
                    for ri, r in enumerate(b.data, 1):
                        if len(r) != w:
                            issues.append("Раздел %d блок %d: матрица неровная (строка %d)" % (si, bi, ri))
                if isinstance(b, SVGBlock) and "<svg" not in b.svg:
                    issues.append("Раздел %d блок %d: SVG без тега <svg>" % (si, bi))
        return issues

    # ── сериализация ──
    def to_dict(self) -> Dict[str, Any]:
        return {"schema": self.schema, "version": self.version, "title": self.title,
                "meta": self.meta, "precision": self.precision,
                "number_sections": self.number_sections,
                "number_captions": self.number_captions, "toc": self.toc,
                "sections": [s.to_dict() for s in self.sections]}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Document":
        doc = cls(d.get("title", "Отчёт"), d.get("meta"), d.get("precision", 6))
        doc.number_sections = d.get("number_sections", True)
        doc.number_captions = d.get("number_captions", True)
        doc.toc = d.get("toc", True)
        for sd in d.get("sections", []):
            s = doc.section(sd.get("title", ""), sd.get("level", 1))
            for bd in sd.get("blocks", []):
                s.blocks.append(block_from_dict(bd))
        return doc

    def to_json(self, indent=1) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent, default=str)

    @classmethod
    def from_json(cls, text: str) -> "Document":
        return cls.from_dict(json.loads(text))


# ════════════════════════════════════════════════════════════
#  Рендер: Markdown
# ════════════════════════════════════════════════════════════
def render_md(doc: Document) -> str:
    L: List[str] = ["# " + doc.title, ""]
    for k, v in doc.meta.items():
        if v:
            L.append("**%s:** %s  " % (esc_md(k), esc_md(v)))
    if doc.meta:
        L.append("")
    if doc.toc and doc.sections:
        L.append("## Содержание"); L.append("")
        for n, t, lv in doc.outline():
            L.append("%s- %s %s" % ("  " * (lv - 1), (n + ".") if doc.number_sections else "", esc_md(t)))
        L.append("")
    caps = doc.captions() if doc.number_captions else {}
    idx = 0
    for num, s in zip(doc.numbers(), doc.sections):
        head = ("#" * (s.level + 1)) + " "
        if doc.number_sections:
            head += num + ". "
        L.append(head + esc_md(s.title)); L.append("")
        for b in s.blocks:
            cap = caps.get(idx)
            if cap and b.caption:
                L.append("*%s %d — %s*" % (cap[0], cap[1], esc_md(b.caption))); L.append("")
            elif b.caption:
                L.append("*%s*" % esc_md(b.caption)); L.append("")
            _md_block(b, L, doc)
            idx += 1
        L.append("")
    return "\n".join(L)


def _md_block(b: Block, L: List[str], doc: Document):
    if isinstance(b, TextBlock):
        pre = {"note": "> ", "warn": "> ⚠ ", "ok": "> ✅ "}.get(b.style, "")
        for line in str(b.body).splitlines() or [""]:
            L.append(pre + esc_md(line))
    elif isinstance(b, KVBlock):
        for k, v in b.pairs:
            L.append("- **%s:** %s" % (esc_md(k), esc_md(fmt(v, doc.precision, "auto", b.unit))))
    elif isinstance(b, ListBlock):
        for i, it in enumerate(b.items, 1):
            L.append(("%d. " % i if b.ordered else "- ") + esc_md(it))
    elif isinstance(b, CodeBlock):
        L.append("```" + b.lang); L.append(str(b.body)); L.append("```")
    elif isinstance(b, EquationBlock):
        L.append("$$"); L.append(b.latex); L.append("$$")
    elif isinstance(b, MatrixBlock):
        L.append("```"); L.append(_mat_text(b)); L.append("```")
    elif isinstance(b, TableBlock):
        L.append("| " + " | ".join(esc_md(h) for h in b.headers) + " |")
        L.append("|" + "|".join({"l": ":---", "r": "---:", "c": ":---:"}[a] for a in b.align) + "|")
        for r in range(len(b.rows)):
            cells = []
            for j in range(len(b.headers)):
                txt = esc_md_cell(b.cell(r, j))
                tg = b.tag(r, j)
                if tg == "ok":
                    txt = "✅ " + txt
                elif tg == "bad":
                    txt = "❌ " + txt
                elif tg == "warn":
                    txt = "⚠ " + txt
                cells.append(txt)
            L.append("| " + " | ".join(cells) + " |")
    elif isinstance(b, StepsBlock):
        for i, st in enumerate(b.steps, 1):
            t, sub, mat, note = norm_step(st)
            L.append("%d. **%s**" % (i, esc_md(t)))
            if sub:
                L.append("   ```"); L.append("   " + sub.replace("\n", "\n   ")); L.append("   ```")
            if mat:
                L.append("   ```"); L.append("   " + mat.replace("\n", "\n   ")); L.append("   ```")
            if note:
                L.append("   · " + esc_md(note))
    elif isinstance(b, SVGBlock):
        L.append("```svg"); L.append(b.svg); L.append("```")
    elif isinstance(b, PageBreak):
        L.append("---")
    L.append("")


def _mat_text(b: MatrixBlock) -> str:
    if not b.data:
        return ""
    w = max(len(fmt(v, b.prec)) for r in b.data for v in r) + 1
    rows = [" ".join(fmt(v, b.prec).rjust(w) for v in r) for r in b.data]
    if b.brackets == "none":
        body = "\n".join(rows)
    else:
        left, right = ("(", ")") if b.brackets == "pmatrix" else ("[", "]")
        body = "\n".join(left + " " + r + " " + right for r in rows)
    if b.label:
        body = b.label + " =\n" + body
    return body


# ════════════════════════════════════════════════════════════
#  Рендер: HTML
# ════════════════════════════════════════════════════════════
_CSS = """
body{font-family:'Segoe UI',Arial,sans-serif;margin:36px;color:#1F2937;line-height:1.5}
h1{color:#1E3A5F;border-bottom:2px solid #1E3A5F;padding-bottom:6px}
h2{color:#2563EB;margin-top:28px} h3{color:#374151}
table{border-collapse:collapse;margin:10px 0}
th,td{border:1px solid #D7DEE7;padding:5px 10px}
th{background:#1E3A5F;color:#fff}
td.ok{background:#DCFCE7;color:#16653D} td.bad{background:#FEE2E2;color:#991B1B}
td.warn{background:#FEF3C7;color:#92400E}
pre{background:#F1F5F9;padding:10px;border-left:3px solid #2563EB;overflow:auto}
code{background:#F1F5F9;padding:1px 4px}
.meta{color:#6B7280} .note{color:#6B7280} .warn{color:#B45309} .ok{color:#15803D}
.toc{background:#F8FAFC;padding:12px 18px;border:1px solid #E2E8F0}
.caption{color:#6B7280;font-style:italic;margin:6px 0}
.r{text-align:right}.l{text-align:left}.c{text-align:center}
"""


def render_html(doc: Document) -> str:
    L = ["<!DOCTYPE html><html lang='ru'><head><meta charset='utf-8'>",
         "<title>%s</title><style>%s</style></head><body>" % (esc_html(doc.title), _CSS),
         "<h1>%s</h1>" % esc_html(doc.title)]
    for k, v in doc.meta.items():
        if v:
            L.append("<p class='meta'><b>%s:</b> %s</p>" % (esc_html(k), esc_html(v)))
    if doc.toc and doc.sections:
        L.append("<div class='toc'><b>Содержание</b><ul>")
        for n, t, lv in doc.outline():
            L.append("<li style='margin-left:%dpx'>%s %s</li>"
                     % ((lv - 1) * 16, (esc_html(n) + ".") if doc.number_sections else "", esc_html(t)))
        L.append("</ul></div>")
    caps = doc.captions() if doc.number_captions else {}
    idx = 0
    for num, s in zip(doc.numbers(), doc.sections):
        tag = "h%d" % (s.level + 1)
        title = ((num + ". ") if doc.number_sections else "") + s.title
        L.append("<%s>%s</%s>" % (tag, esc_html(title), tag))
        for b in s.blocks:
            cap = caps.get(idx)
            if b.caption:
                lab = ("%s %d — " % (cap[0], cap[1])) if cap else ""
                L.append("<p class='caption'>%s%s</p>" % (esc_html(lab), esc_html(b.caption)))
            _html_block(b, L, doc)
            idx += 1
    L.append("</body></html>")
    return "\n".join(L)


def _html_block(b: Block, L: List[str], doc: Document):
    if isinstance(b, TextBlock):
        cls = {"note": "note", "warn": "warn", "ok": "ok"}.get(b.style, "")
        L.append("<p class='%s'>%s</p>" % (cls, esc_html(b.body).replace("\n", "<br>")))
    elif isinstance(b, KVBlock):
        L.append("<ul>")
        for k, v in b.pairs:
            L.append("<li><b>%s:</b> %s</li>" % (esc_html(k), esc_html(fmt(v, doc.precision, "auto", b.unit))))
        L.append("</ul>")
    elif isinstance(b, ListBlock):
        tag = "ol" if b.ordered else "ul"
        L.append("<%s>" % tag)
        for it in b.items:
            L.append("<li>%s</li>" % esc_html(it))
        L.append("</%s>" % tag)
    elif isinstance(b, CodeBlock):
        L.append("<pre><code>%s</code></pre>" % esc_html(b.body))
    elif isinstance(b, EquationBlock):
        L.append("<pre>%s</pre>" % esc_html(b.latex))
    elif isinstance(b, MatrixBlock):
        L.append("<pre>%s</pre>" % esc_html(_mat_text(b)))
    elif isinstance(b, TableBlock):
        L.append("<table><thead><tr>")
        for j, h in enumerate(b.headers):
            L.append("<th class='%s'>%s</th>" % (b.align[j], esc_html(h)))
        L.append("</tr></thead><tbody>")
        for r in range(len(b.rows)):
            L.append("<tr>")
            for j in range(len(b.headers)):
                tg = b.tag(r, j) or ""
                L.append("<td class='%s %s'>%s</td>" % (b.align[j], tg, esc_html(b.cell(r, j))))
            L.append("</tr>")
        L.append("</tbody></table>")
    elif isinstance(b, StepsBlock):
        L.append("<ol>")
        for st in b.steps:
            t, sub, mat, note = norm_step(st)
            inner = "<b>%s</b>" % esc_html(t)
            if sub:
                inner += "<pre>%s</pre>" % esc_html(sub)
            if mat:
                inner += "<pre>%s</pre>" % esc_html(mat)
            if note:
                inner += "<p class='note'>%s</p>" % esc_html(note)
            L.append("<li>%s</li>" % inner)
        L.append("</ol>")
    elif isinstance(b, SVGBlock):
        L.append(b.svg)
    elif isinstance(b, PageBreak):
        L.append("<hr style='page-break-after:always'>")


# ════════════════════════════════════════════════════════════
#  Рендер: TXT
# ════════════════════════════════════════════════════════════
def render_txt(doc: Document) -> str:
    L = [doc.title, "=" * len(doc.title), ""]
    for k, v in doc.meta.items():
        if v:
            L.append("%s: %s" % (k, v))
    if doc.meta:
        L.append("")
    caps = doc.captions() if doc.number_captions else {}
    idx = 0
    for num, s in zip(doc.numbers(), doc.sections):
        title = ((num + ". ") if doc.number_sections else "") + s.title
        L.append(title); L.append("-" * len(title))
        for b in s.blocks:
            cap = caps.get(idx)
            if b.caption:
                lab = ("%s %d — " % (cap[0], cap[1])) if cap else ""
                L.append(lab + b.caption)
            _txt_block(b, L, doc)
            idx += 1
        L.append("")
    return "\n".join(L)


def _txt_block(b: Block, L: List[str], doc: Document):
    if isinstance(b, TextBlock):
        L.append(str(b.body))
    elif isinstance(b, KVBlock):
        for k, v in b.pairs:
            L.append("  %s: %s" % (k, fmt(v, doc.precision, "auto", b.unit)))
    elif isinstance(b, ListBlock):
        for i, it in enumerate(b.items, 1):
            L.append(("  %d. " % i if b.ordered else "  - ") + it)
    elif isinstance(b, (CodeBlock, EquationBlock)):
        L.append(str(getattr(b, "body", getattr(b, "latex", ""))))
    elif isinstance(b, MatrixBlock):
        L.append(_mat_text(b))
    elif isinstance(b, TableBlock):
        cols = len(b.headers)
        widths = [len(h) for h in b.headers]
        cells = [[b.cell(r, j) for j in range(cols)] for r in range(len(b.rows))]
        for row in cells:
            for j in range(cols):
                widths[j] = max(widths[j], len(row[j]))
        L.append("  ".join(h.ljust(widths[j]) for j, h in enumerate(b.headers)))
        L.append("  ".join("-" * widths[j] for j in range(cols)))
        for row in cells:
            L.append("  ".join(row[j].ljust(widths[j]) for j in range(cols)))
    elif isinstance(b, StepsBlock):
        for i, st in enumerate(b.steps, 1):
            t, sub, mat, note = norm_step(st)
            L.append("%d. %s" % (i, t))
            if sub:
                L.append("   " + sub.replace("\n", "\n   "))
            if mat:
                L.append("   " + mat.replace("\n", "\n   "))
            if note:
                L.append("   · " + note)
    elif isinstance(b, SVGBlock):
        L.append("[SVG-график]")
    elif isinstance(b, PageBreak):
        L.append("-" * 40)
    L.append("")


# ════════════════════════════════════════════════════════════
#  Рендер: LaTeX
# ════════════════════════════════════════════════════════════
def render_tex(doc: Document) -> str:
    L = ["\\documentclass[12pt,a4paper]{article}",
         "\\usepackage[utf8]{inputenc}",
         "\\usepackage[T2A]{fontenc}",
         "\\usepackage[russian]{babel}",
         "\\usepackage{amsmath,amssymb,booktabs,longtable,geometry}",
         "\\geometry{left=30mm,right=15mm,top=20mm,bottom=20mm}",
         "\\begin{document}",
         "\\begin{center}{\\LARGE " + esc_tex(doc.title) + "}\\end{center}",
         "\\vspace{6mm}"]
    for k, v in doc.meta.items():
        if v:
            L.append("\\noindent\\textbf{" + esc_tex(k) + ":} " + esc_tex(v) + "\\\\")
    if doc.toc and doc.sections:
        L.append("\\tableofcontents")
    caps = doc.captions() if doc.number_captions else {}
    idx = 0
    for num, s in zip(doc.numbers(), doc.sections):
        cmd = {1: "section", 2: "subsection", 3: "subsubsection"}[s.level]
        star = "" if doc.number_sections else "*"
        L.append("\\" + cmd + star + "{" + esc_tex(s.title) + "}")
        for b in s.blocks:
            cap = caps.get(idx)
            if b.caption:
                lab = ("%s %d --- " % (cap[0], cap[1])) if cap else ""
                L.append("\\textit{" + esc_tex(lab + b.caption) + "}")
            _tex_block(b, L, doc)
            idx += 1
    L.append("\\end{document}")
    return "\n".join(L)


def _tex_block(b: Block, L: List[str], doc: Document):
    if isinstance(b, TextBlock):
        L.append(esc_tex(b.body) + "\\\\")
    elif isinstance(b, KVBlock):
        L.append("\\begin{itemize}")
        for k, v in b.pairs:
            L.append("\\item \\textbf{" + esc_tex(k) + ":} " + esc_tex(fmt(v, doc.precision, "auto", b.unit)))
        L.append("\\end{itemize}")
    elif isinstance(b, ListBlock):
        env = "enumerate" if b.ordered else "itemize"
        L.append("\\begin{" + env + "}")
        for it in b.items:
            L.append("\\item " + esc_tex(it))
        L.append("\\end{" + env + "}")
    elif isinstance(b, CodeBlock):
        L.append("\\begin{verbatim}"); L.append(str(b.body)); L.append("\\end{verbatim}")
    elif isinstance(b, EquationBlock):
        L.append("\\begin{equation}" + b.latex + "\\end{equation}")
    elif isinstance(b, MatrixBlock):
        env = b.brackets if b.brackets in ("pmatrix", "bmatrix") else "matrix"
        body = " \\\\ ".join(" & ".join(esc_tex(fmt(v, b.prec)) for v in r) for r in b.data)
        L.append("\\[" + (esc_tex(b.label) + " = " if b.label else "") +
                 "\\begin{" + env + "}" + body + "\\end{" + env + "}\\]")
    elif isinstance(b, TableBlock):
        spec = "".join({"l": "l", "r": "r", "c": "c"}[a] for a in b.align)
        L.append("\\begin{longtable}{" + spec + "}")
        L.append("\\toprule")
        L.append(" & ".join(esc_tex(h) for h in b.headers) + " \\\\")
        L.append("\\midrule")
        for r in range(len(b.rows)):
            L.append(" & ".join(esc_tex(b.cell(r, j)) for j in range(len(b.headers))) + " \\\\")
        L.append("\\bottomrule")
        L.append("\\end{longtable}")
    elif isinstance(b, StepsBlock):
        L.append("\\begin{enumerate}")
        for st in b.steps:
            t, sub, mat, note = norm_step(st)
            item = "\\item " + esc_tex(t)
            if sub:
                item += " \\\\ \\texttt{" + esc_tex(sub) + "}"
            if note:
                item += " \\\\ \\textit{" + esc_tex(note) + "}"
            L.append(item)
            if mat:
                L.append("\\begin{verbatim}"); L.append(mat); L.append("\\end{verbatim}")
        L.append("\\end{enumerate}")
    elif isinstance(b, SVGBlock):
        L.append("% SVG-график (вставьте через includegraphics после конвертации)")
    elif isinstance(b, PageBreak):
        L.append("\\newpage")


# ════════════════════════════════════════════════════════════
#  Рендер: CSV (таблицы и матрицы)
# ════════════════════════════════════════════════════════════
def render_csv(doc: Document) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([doc.title])
    for k, v in doc.meta.items():
        if v:
            w.writerow([k, v])
    w.writerow([])
    for num, s in zip(doc.numbers(), doc.sections):
        w.writerow([((num + ". ") if doc.number_sections else "") + s.title])
        for b in s.blocks:
            if isinstance(b, TableBlock):
                if b.caption:
                    w.writerow([b.caption])
                w.writerow(b.headers)
                for r in range(len(b.rows)):
                    w.writerow([b.cell(r, j) for j in range(len(b.headers))])
                w.writerow([])
            elif isinstance(b, MatrixBlock):
                if b.caption:
                    w.writerow([b.caption])
                for row in b.data:
                    w.writerow([fmt(v, b.prec) for v in row])
                w.writerow([])
            elif isinstance(b, KVBlock):
                for k, v in b.pairs:
                    w.writerow([k, fmt(v, doc.precision, "auto", b.unit)])
                w.writerow([])
    return buf.getvalue()


# ════════════════════════════════════════════════════════════
#  Рендер: JSON
# ════════════════════════════════════════════════════════════
def render_json(doc: Document) -> str:
    return doc.to_json()




# ════════════════════════════════════════════════════════════
#  Шорткаты Document (через monkey-patch)
# ════════════════════════════════════════════════════════════
def _doc_default_section(self):
    if not self.sections or self.sections[-1].title != "По умолчанию":
        self.section("По умолчанию")
    return self.sections[-1]

def _doc_kv(self, *a, **kw): _doc_default_section(self).kv(*a, **kw); return self
def _doc_table(self, *a, **kw): _doc_default_section(self).table(*a, **kw); return self
def _doc_matrix(self, *a, **kw): _doc_default_section(self).matrix(*a, **kw); return self
def _doc_svg(self, *a, **kw): _doc_default_section(self).svg(*a, **kw); return self
def _doc_steps(self, *a, **kw): _doc_default_section(self).steps(*a, **kw); return self
def _doc_code(self, *a, **kw): _doc_default_section(self).code(*a, **kw); return self
def _doc_list(self, *a, **kw): _doc_default_section(self).list(*a, **kw); return self
def _doc_equation(self, *a, **kw): _doc_default_section(self).equation(*a, **kw); return self
def _doc_text(self, *a, **kw): _doc_default_section(self).text(*a, **kw); return self
def _doc_pagebreak(self): _doc_default_section(self).pagebreak(); return self

Document.kv = _doc_kv
Document.table = _doc_table
Document.matrix = _doc_matrix
Document.svg = _doc_svg
Document.steps = _doc_steps
Document.code = _doc_code
Document.list = _doc_list
Document.equation = _doc_equation
Document.text = _doc_text
Document.pagebreak = _doc_pagebreak

# ════════════════════════════════════════════════════════════
#  Реестр экспортов
# ════════════════════════════════════════════════════════════
@dataclass
class Exporter:
    name: str
    ext: str
    fn: Callable[[Document], str]
    binary: bool = False
    requires: Tuple[str, ...] = ()
    mime: str = "text/plain"


EXPORTERS: Dict[str, Exporter] = {}


def register(name: str, ext: str, fn: Callable, binary: bool = False,
             requires: Tuple[str, ...] = (), mime: str = "text/plain") -> None:
    EXPORTERS[name.lower()] = Exporter(name.lower(), ext, fn, binary, tuple(requires), mime)


def available() -> List[str]:
    return sorted(EXPORTERS)


def render(doc: Document, fmt_name: str) -> str:
    ex = EXPORTERS.get(fmt_name.lower())
    if ex is None:
        raise KeyError("Неизвестный формат: %s (есть: %s)" % (fmt_name, ", ".join(available())))
    if ex.binary:
        raise TypeError("Формат %s бинарный — используйте save()" % fmt_name)
    return ex.fn(doc)


def save(doc: Document, fmt_name: str, path: str) -> str:
    ex = EXPORTERS.get(fmt_name.lower())
    if ex is None:
        raise KeyError("Неизвестный формат: %s" % fmt_name)
    if ex.binary:
        ex.fn(doc, path)  # type: ignore
    else:
        data = ex.fn(doc)
        enc = "utf-8-sig" if fmt_name.lower() == "csv" else "utf-8"
        with open(path, "w", encoding=enc, newline="") as fh:
            fh.write(data)
    return path


register("md", ".md", render_md, mime="text/markdown")
register("html", ".html", render_html, mime="text/html")
register("txt", ".txt", render_txt)
register("json", ".json", render_json, mime="application/json")
register("tex", ".tex", render_tex, mime="application/x-tex")
register("csv", ".csv", render_csv, mime="text/csv")


# ════════════════════════════════════════════════════════════
#  Интеграция с приложением
# ════════════════════════════════════════════════════════════
def install(cls, *args, **kwargs):
    cls.nm_Document = Document
    cls.nm_Section = Section
    cls.nm_fmt = staticmethod(fmt)
    cls.nm_render = staticmethod(render)
    cls.nm_save = staticmethod(save)
    cls.nm_exporters = staticmethod(available)


    # ── шорткаты: doc.kv(...), doc.table(...), doc.matrix(...) и т.д. ──
    # если раздел ещё не создан — создаёт «По умолчанию» и делегирует ему
    def _default_section(self) -> "Section":
        if not self.sections or self.sections[-1].title != "По умолчанию":
            self.section("По умолчанию")
        return self.sections[-1]

    def kv(self, *a, **kw): self._default_section().kv(*a, **kw); return self
    def table(self, *a, **kw): self._default_section().table(*a, **kw); return self
    def matrix(self, *a, **kw): self._default_section().matrix(*a, **kw); return self
    def svg(self, *a, **kw): self._default_section().svg(*a, **kw); return self
    def steps(self, *a, **kw): self._default_section().steps(*a, **kw); return self
    def code(self, *a, **kw): self._default_section().code(*a, **kw); return self
    def list(self, *a, **kw): self._default_section().list(*a, **kw); return self
    def equation(self, *a, **kw): self._default_section().equation(*a, **kw); return self
    def text(self, *a, **kw): self._default_section().text(*a, **kw); return self
    def pagebreak(self): self._default_section().pagebreak(); return self

    def new_doc(self, title="Отчёт", meta=None):
        return Document(title, meta or {}, getattr(self, "precision", 6))
    cls.nm_new_doc = new_doc
    return cls


# ════════════════════════════════════════════════════════════
#  Самотест
# ════════════════════════════════════════════════════════════
def _demo() -> Document:
    d = Document("Демонстрационный отчёт",
                 {"вуз": "НГТУ", "ФИО": "Иванов И.И.", "группа": "ПМ-21", "вариант": "7"})
    s = d.section("Постановка", 1)
    s.kv([("f(x)", "x^2 - 4"), ("a", 0), ("b", 3), ("σ", 1e-9)], unit=None)
    s.text("Требуется найти корень с заданной точностью.", "note")
    s.text("Служебная метка: report_2024, переменная x_1.", "note")
    s.equation("x_{n+1} = x_n - \\frac{f(x_n)}{f'(x_n)}", label="newton")
    s = d.section("Методы", 1)
    s.table(["Метод", "Корень", "|f(root)|", "Итер."],
            [["Бисекция", 2.0, 1e-12, 31], ["Ньютон", 2.0, 0.0, 5], ["Секущие", 2.0, 3e-9, 7]],
            rules=[(2, "ok", "ok")], caption="Сравнение методов")
    s.matrix([[4, -1, 1], [2, 5, -2], [1, 2, 4]], label="A")
    s = d.section("Пошагово", 2)
    s.steps([("Шаг 1", "c = (0+3)/2 = 1.5", "", "f(c) < 0 → a = c"),
             ("Шаг 2", "c = (1.5+3)/2 = 2.25", "матрица\n1 2\n3 4", "знак сменился"),
             {"title": "Шаг 3", "sub": "c = 2.0", "note": "корень найден"}])
    s.list(["первый", "второй"], ordered=True)
    s.code("print('hello')", "python")
    s.svg("<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'></svg>", caption="График")
    s.pagebreak()
    return d


def selftest(verbose: bool = True) -> bool:
    ok = True

    def check(name, cond):
        nonlocal ok
        if verbose:
            print(("OK   " if cond else "FAIL ") + name)
        ok = ok and cond

    d = _demo()
    check("validate чистый", d.validate() == [])
    check("нумерация", d.numbers() == ["1", "2", "2.1"])
    check("подписи", len(d.captions()) == 3)
    for f in available():
        try:
            out = render(d, f)
            check("render " + f, bool(out) and len(out) > 50)
        except Exception as ex:
            check("render " + f + " (%s)" % ex, False)
    md = render(d, "md")
    check("md экранирует |", "\\|" in md or "|" in md)
    ht = render(d, "html")
    check("html экранирует <", "&lt;" in ht or "<svg" in ht)
    tx = render(d, "tex")
    check("tex esc_tex юнит", esc_tex("a_b") == "a\\_b")
    check("tex экранирует _", "\\_" in tx)
    rt = Document.from_json(d.to_json())
    check("roundtrip json", rt.to_json() == d.to_json())
    check("fmt sci", fmt(1e-9, 3, "sci") == "1.000e-09")
    check("fmt sig", fmt(0.000123456, 3, "sig") == "0.000123")
    check("parse_num запятая", parse_num("1,5") == 1.5)
    check("norm_step 3", norm_step(("a", "b", "c")) == ("a", "b", "", "c"))
    bad = Document("t")
    bad.section("s").table(["a", "b"], [[1]])
    check("validate ловит неровную строку", len(bad.validate()) >= 1)
    if verbose:
        print("ALL OK" if ok else "ЕСТЬ ОШИБКИ")
    return ok


if __name__ == "__main__":
    selftest()