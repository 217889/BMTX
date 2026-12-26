"""Word 版报告生成脚本的回归测试。"""

import sys
from pathlib import Path

import pytest

pytest.importorskip("docx")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from build_report_docx import build  # noqa: E402
from docx import Document  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402


def test_build_report_docx(tmp_path):
    out = tmp_path / "实训报告.docx"
    docx_path, stats = build(ROOT / "reports" / "实训报告.md", out)

    assert docx_path.exists() and docx_path.stat().st_size > 100_000
    assert stats["tables"] >= 9
    assert stats["images"] >= 13

    doc = Document(str(out))
    texts = [p.text for p in doc.paragraphs]
    joined = "\n".join(texts)
    assert "大数据综合实训报告" in joined
    assert any("五、实训小结或体会" in t for t in texts)
    assert any("附录 D 代码改动审查与测试记录表" in t for t in texts)

    # 表格内容与表头
    assert len(doc.tables) >= 9
    header = [c.text for c in doc.tables[0].rows[0].cells]
    assert header == ["维度", "选型与依据"]

    # 页面设置：A4、2cm 页边距
    section = doc.sections[0]
    assert round(section.page_width.cm, 1) == 21.0
    assert round(section.page_height.cm, 1) == 29.7
    for m in (section.left_margin, section.right_margin, section.top_margin, section.bottom_margin):
        assert round(m.cm, 1) == 2.0

    # 正文样式：宋体小四 12pt
    normal = doc.styles["Normal"]
    assert normal.font.size.pt == 12
    assert normal.element.rPr.rFonts.get(qn("w:eastAsia")) == "宋体"

    # 图片已真正嵌入
    assert len(doc.inline_shapes) >= 13
