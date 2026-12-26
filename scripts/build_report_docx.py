"""把 Markdown 版实训报告转换为符合模板格式的 Word 文档。

用法::

    .\\.venv\\Scripts\\python.exe scripts\\build_report_docx.py
    .\\.venv\\Scripts\\python.exe scripts\\build_report_docx.py reports\\实训报告.md reports\\实训报告.docx

格式约定：A4 纸、页边距 2cm；正文宋体小四（12pt）、1.5 倍行距、首行缩进 2 字符；
各级标题黑体加粗；表格五号字（9pt）并重复表头；图片居中并附题注；代码块 Consolas 9pt 灰底；
`---` 分页；页脚居中页码。仅依赖 python-docx（见 requirements-docs.txt）。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MD = ROOT / "reports" / "实训报告.md"
DEFAULT_DOCX = ROOT / "reports" / "实训报告.docx"

BODY_CN = "宋体"
HEAD_CN = "黑体"
BODY_EN = "Times New Roman"
CODE_EN = "Consolas"

INLINE_RE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")
IMAGE_RE = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$")
HEADING_RE = re.compile(r"^(#{1,4})\s+(.*?)\s*$")
ORDERED_RE = re.compile(r"^(\d+)\.\s+(.*)$")
BULLET_RE = re.compile(r"^[-*]\s+(.*)$")
TABLE_SEP_RE = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")
RULE_RE = re.compile(r"^-{3,}\s*$")

MAX_IMAGE_WIDTH_CM = 15.5


def _set_font(run, *, size=None, bold=None, color=None, cn=BODY_CN, en=BODY_EN):
    run.font.name = en
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), en)
    rfonts.set(qn("w:hAnsi"), en)
    rfonts.set(qn("w:eastAsia"), cn)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)


def add_run(paragraph, text, *, size=12, bold=False, color=None, cn=BODY_CN, en=BODY_EN):
    run = paragraph.add_run(text)
    _set_font(run, size=size, bold=bold, color=color, cn=cn, en=en)
    return run


def add_inline(paragraph, text, *, size=12, bold=False, color=None, cn=BODY_CN, en=BODY_EN):
    """解析 **加粗**、`代码`、[链接文字](地址)；链接只保留文字（便于打印）。"""
    for token in INLINE_RE.split(text):
        if not token:
            continue
        if token.startswith("**") and token.endswith("**") and len(token) > 4:
            add_run(paragraph, token[2:-2], size=size, bold=True, color=color, cn=cn, en=en)
        elif token.startswith("`") and token.endswith("`") and len(token) > 2:
            add_run(paragraph, token[1:-1], size=max(size - 1.5, 8), bold=bold, color=color, cn=cn, en=CODE_EN)
        elif token.startswith("[") and "](" in token:
            m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", token)
            if m:
                add_run(paragraph, m.group(1), size=size, bold=bold, color=color, cn=cn, en=en)
        else:
            add_run(paragraph, token, size=size, bold=bold, color=color, cn=cn, en=en)


def _shade(element_pr, fill):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    element_pr.append(shd)


def _format_paragraph(p, *, first_line=None, left=None, line_spacing=1.5, before=0, after=0, align=None):
    pf = p.paragraph_format
    pf.first_line_indent = first_line
    if left is not None:
        pf.left_indent = left
    pf.line_spacing = line_spacing
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    if align is not None:
        p.alignment = align


def add_heading(doc, text, level):
    """level: 1=章标题(##)，2=节标题(###)，3=四级标题(####)。"""
    size = {1: 16, 2: 14, 3: 12}[level]
    p = doc.add_heading(level=level)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _format_paragraph(p, first_line=Pt(0), line_spacing=1.5, before=(14 if level == 1 else 10), after=6)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    _set_font(run, size=size, bold=True, color="000000", cn=HEAD_CN)
    return p


def add_cover_title(doc, text):
    p = doc.add_paragraph()
    _format_paragraph(p, first_line=Pt(0), line_spacing=1.5, before=24, after=18, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_run(p, text, size=24, bold=True, cn=HEAD_CN)
    return p


def add_body(doc, text):
    p = doc.add_paragraph()
    _format_paragraph(p, first_line=Pt(24), line_spacing=1.5, before=0, after=2, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_inline(p, text)
    return p


def add_blockquote(doc, text):
    p = doc.add_paragraph()
    _format_paragraph(p, first_line=Pt(0), left=Cm(0.5), line_spacing=1.4, before=2, after=2, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_inline(p, text, size=10.5, color="595959")
    return p


def add_bullet(doc, text, marker="• "):
    p = doc.add_paragraph()
    _format_paragraph(p, first_line=Pt(0), left=Cm(0.74), line_spacing=1.5, before=0, after=2, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_run(p, marker, size=12)
    add_inline(p, text)
    return p


def add_numbered(doc, number, text):
    p = doc.add_paragraph()
    _format_paragraph(p, first_line=Pt(0), left=Cm(0.74), line_spacing=1.5, before=0, after=2, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add_run(p, f"{number}. ", size=12)
    add_inline(p, text)
    return p


def add_code_block(doc, lines):
    p = doc.add_paragraph()
    _format_paragraph(p, first_line=Pt(0), left=Cm(0.3), line_spacing=1.0, before=4, after=6)
    _shade(p._p.get_or_add_pPr(), "F2F2F2")
    for i, line in enumerate(lines):
        if i:
            p.add_run().add_break()
        run = p.add_run(line if line else " ")
        _set_font(run, size=9, cn=BODY_CN, en=CODE_EN)
    return p


def add_table(doc, header, rows):
    ncols = len(header)
    table = doc.add_table(rows=1 + len(rows), cols=ncols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    size = 9 if ncols >= 5 else 10

    for j, h in enumerate(header):
        cell = table.cell(0, j)
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _format_paragraph(p, first_line=Pt(0), line_spacing=1.15, before=1, after=1, align=WD_ALIGN_PARAGRAPH.CENTER)
        add_inline(p, h, size=size, bold=True)
        _shade(cell._tc.get_or_add_tcPr(), "D9E2F3")

    for i, row in enumerate(rows, start=1):
        for j in range(ncols):
            val = row[j] if j < len(row) else ""
            cell = table.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            _format_paragraph(p, first_line=Pt(0), line_spacing=1.15, before=1, after=1)
            add_inline(p, val, size=size)

    tr_pr = table.rows[0]._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)

    spacer = doc.add_paragraph()
    _format_paragraph(spacer, first_line=Pt(0), line_spacing=1.0, before=0, after=2)
    return table


def add_image(doc, md_path: Path, alt: str, rel_target: str):
    target = (md_path.parent / rel_target).resolve()
    if not target.exists():
        p = doc.add_paragraph()
        _format_paragraph(p, first_line=Pt(0), line_spacing=1.5, align=WD_ALIGN_PARAGRAPH.CENTER)
        add_run(p, f"[图片缺失：{rel_target}]", size=10.5, color="C00000")
        return
    p = doc.add_paragraph()
    _format_paragraph(p, first_line=Pt(0), line_spacing=1.0, before=6, after=2, align=WD_ALIGN_PARAGRAPH.CENTER)
    p.add_run().add_picture(str(target), width=Cm(MAX_IMAGE_WIDTH_CM))
    if alt:
        cap = doc.add_paragraph()
        _format_paragraph(cap, first_line=Pt(0), line_spacing=1.0, before=0, after=8, align=WD_ALIGN_PARAGRAPH.CENTER)
        add_run(cap, f"图：{alt}", size=9, color="595959")


def add_page_number_footer(section):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    _set_font(run, size=9, color="808080")
    for tag, attr, text in (
        ("w:fldChar", "begin", None),
        ("w:instrText", None, "PAGE"),
        ("w:fldChar", "end", None),
    ):
        el = OxmlElement(tag)
        if attr == "begin":
            el.set(qn("w:fldCharType"), "begin")
        elif attr == "end":
            el.set(qn("w:fldCharType"), "end")
        else:
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)


def split_table_row(line):
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", inner)]


def build(md_path: Path = DEFAULT_MD, docx_path: Path = DEFAULT_DOCX) -> Path:
    md_path = Path(md_path)
    docx_path = Path(docx_path)
    lines = md_path.read_text(encoding="utf-8").splitlines()

    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    for attr in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, attr, Cm(2.0))
    add_page_number_footer(section)

    normal = doc.styles["Normal"]
    normal.font.name = BODY_EN
    normal.font.size = Pt(12)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_CN)

    doc.core_properties.title = md_path.stem
    doc.core_properties.subject = "大数据综合实训报告"
    doc.core_properties.author = "学生"

    i = 0
    n = len(lines)
    title_done = False
    pending_break = False
    stats = {"paragraphs": 0, "tables": 0, "images": 0}

    def page_break():
        nonlocal pending_break
        doc.add_page_break()
        pending_break = True

    while i < n:
        raw = lines[i]
        line = raw.rstrip()
        stripped = line.strip()

        # 代码块
        if stripped.startswith("```"):
            i += 1
            code_lines = []
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i].rstrip())
                i += 1
            i += 1  # 跳过结束围栏
            add_code_block(doc, code_lines)
            stats["paragraphs"] += 1
            pending_break = False
            continue

        # 空行
        if not stripped:
            i += 1
            continue

        # 水平线 → 分页
        if RULE_RE.match(stripped):
            page_break()
            i += 1
            continue

        # 标题
        m = HEADING_RE.match(stripped)
        if m:
            hashes, text = m.group(1), m.group(2)
            if hashes == "#" and not title_done:
                if pending_break:
                    pending_break = False
                add_cover_title(doc, text)
                title_done = True
            elif hashes == "#":
                # 附录章：尽量另起一页
                if not pending_break:
                    page_break()
                add_heading(doc, text, 1)
                pending_break = False
            else:
                add_heading(doc, text, len(hashes) - 1)
                pending_break = False
            stats["paragraphs"] += 1
            i += 1
            continue

        # 图片
        m = IMAGE_RE.match(stripped)
        if m:
            add_image(doc, md_path, m.group(1), m.group(2))
            stats["images"] += 1
            pending_break = False
            i += 1
            continue

        # 表格
        if stripped.startswith("|") and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1].strip()):
            header = split_table_row(stripped)
            i += 2
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(split_table_row(lines[i].strip()))
                i += 1
            add_table(doc, header, rows)
            stats["tables"] += 1
            pending_break = False
            continue

        # 引用
        if stripped.startswith(">"):
            text = stripped[1:].strip()
            if text:
                add_blockquote(doc, text)
                stats["paragraphs"] += 1
            pending_break = False
            i += 1
            continue

        # 无序列表
        m = BULLET_RE.match(stripped)
        if m and not stripped.startswith("**"):
            add_bullet(doc, m.group(1))
            stats["paragraphs"] += 1
            pending_break = False
            i += 1
            continue

        # 有序列表
        m = ORDERED_RE.match(stripped)
        if m:
            add_numbered(doc, m.group(1), m.group(2))
            stats["paragraphs"] += 1
            pending_break = False
            i += 1
            continue

        # 普通段落
        add_body(doc, stripped)
        stats["paragraphs"] += 1
        pending_break = False
        i += 1

    docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(docx_path))
    return docx_path, stats


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    md_path = Path(args[0]) if len(args) >= 1 else DEFAULT_MD
    docx_path = Path(args[1]) if len(args) >= 2 else md_path.with_suffix(".docx")
    out, stats = build(md_path, docx_path)
    print(f"generated: {out} ({out.stat().st_size:,} bytes) {stats}")


if __name__ == "__main__":
    main()
