"""Makes AIOS's own templates (B6): one .docx and one .pptx, shipped in office/templates/.

Run by hand when the look changes (``uv run python -m aios_backend.office.make_templates``), and
check the two files in. The builders never fall back to the libraries' default templates. The
look: A4 with page numbers, a common system font, AIOS green headings; slides 16:9. A company
template comes later (D9)."""

import io
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from pptx import Presentation
from pptx.util import Emu

from aios_backend.office import props

HERE = Path(__file__).parent / "templates"
FONT = "Arial"  # on every computer, with Arabic, Hebrew, Greek and Cyrillic
GREEN = RGBColor(0x1F, 0x5C, 0x46)
INK = RGBColor(0x22, 0x22, 0x22)


def _font(style: Any, size: float, bold: bool = False, color: RGBColor = INK) -> None:
    style.font.name = FONT
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = color
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for key in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        fonts.set(qn(key), FONT)


def word() -> bytes:
    document = Document()
    body = document.element.body
    for child in list(body):
        if child.tag != qn("w:sectPr"):
            body.remove(child)
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)  # A4
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Cm(2.2))
    styles = document.styles
    _font(styles["Normal"], 11)
    styles["Normal"].paragraph_format.space_after = Pt(6)
    styles["Normal"].paragraph_format.line_spacing = 1.15
    _font(styles["Title"], 24, bold=True, color=GREEN)
    for level, size in ((1, 16), (2, 13.5), (3, 12), (4, 11), (5, 11), (6, 11)):
        style = styles[f"Heading {level}"]
        _font(style, size, bold=True, color=GREEN)
        style.font.italic = False
        style.paragraph_format.space_before = Pt(14 if level == 1 else 10)
        style.paragraph_format.space_after = Pt(4)
        style.paragraph_format.keep_with_next = True
    if "AIOS Code" not in [s.name for s in styles]:
        code = styles.add_style("AIOS Code", WD_STYLE_TYPE.PARAGRAPH)
        code.base_style = styles["Normal"]
        code.font.name = "Consolas"
        code.font.size = Pt(9.5)
        code.paragraph_format.space_after = Pt(0)
        code.paragraph_format.line_spacing = 1.0
        shading = OxmlElement("w:shd")
        shading.set(qn("w:val"), "clear")
        shading.set(qn("w:fill"), "F3F3F0")
        code.element.get_or_add_pPr().append(shading)
    if "AIOS Note" not in [s.name for s in styles]:
        note = styles.add_style("AIOS Note", WD_STYLE_TYPE.PARAGRAPH)
        note.base_style = styles["Normal"]
        note.font.italic = True
        note.font.size = Pt(9.5)
        note.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
    for name in ("List Bullet", "List Number", "List Bullet 2", "List Number 2", "Quote"):
        _font(styles[name], 11)
    out = io.BytesIO()
    document.save(out)
    return props.clean(out.getvalue(), "")


def slides() -> bytes:
    deck = Presentation()
    deck.slide_width, deck.slide_height = Emu(12192000), Emu(6858000)  # 16:9
    out = io.BytesIO()
    deck.save(out)
    return props.clean(out.getvalue(), "")


def main() -> None:
    HERE.mkdir(exist_ok=True)
    (HERE / "aios.docx").write_bytes(word())
    (HERE / "aios.pptx").write_bytes(slides())


if __name__ == "__main__":
    main()
