"""The Word builder (B4, section 04): python-docx on AIOS's own template (B6).

Real heading styles, so Word's navigation works; a table's header row repeats on every page and a
table of more than 8 columns goes on a landscape page (C6); page numbers on A4; figures as written
(R9); a chart as the picture the window drew, or its figures as a table when there is none (C8); a
list of sources at the end (F12). Every word is written as text, so nothing in the material can
become a field, a macro or a link that hides where it goes (R8, C5, C10). Right-to-left text is
laid out right to left (C7).
"""

import io
import re
from pathlib import Path

from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.table import _Cell
from docx.text.paragraph import Paragraph as DocxParagraph
from docx.text.run import Run as DocxRun

from aios_backend.office import props
from aios_backend.office.blocks import (
    Block,
    Chart,
    Code,
    Heading,
    ListBlock,
    Paragraph,
    Quote,
    Rule,
    Run,
    Source,
    Table,
    clickable,
    link_text,
    right_to_left,
    runs_text,
)
from aios_backend.office.words import word

TEMPLATE = Path(__file__).parent / "templates" / "aios.docx"
# A cell that is only a figure ("€184,200", "96%"): on the right of its column, as in the view
# (apps/ui/src/lib/figures.ts has the same rule).
FIGURE = re.compile(r"^[€$£¥+\-−(]*\s?\d[\d.,\s]*[%€$£¥)]*$")
WIDE_COLUMNS = 8  # more than this many columns: a landscape page
LINK = RGBColor(0x1F, 0x5C, 0x46)


class _Builder:
    def __init__(self, language: str | None) -> None:
        self.doc: DocxDocument = Document(str(TEMPLATE))
        self.language = language
        self.charts: list[bytes | None] = []
        self.chart_index = 0
        self._number_ids: dict[str, str] = {}

    # ------------------------------------------------------------------ text
    def runs(self, paragraph: DocxParagraph, runs: list[Run]) -> None:
        for run in runs:
            if run.picture:
                label = word("picture", self.language)
                text = f"[{label}: {run.text}]" if run.text else f"[{label}]"
                added = paragraph.add_run(text)
                added.italic = True
                continue
            text = link_text(run) if run.href else run.text
            if run.href and clickable(run.href):
                self._hyperlink(paragraph, run, text)
                continue
            added = paragraph.add_run(text)
            self._look(added, run)
        if right_to_left(runs_text(runs)):
            self._rtl(paragraph)

    @staticmethod
    def _look(added: DocxRun, run: Run) -> None:
        added.bold = run.bold or None
        added.italic = run.italic or None
        if run.strike:
            added.font.strike = True
        if run.code:
            added.font.name = "Consolas"

    def _hyperlink(self, paragraph: DocxParagraph, run: Run, text: str) -> None:
        r_id = paragraph.part.relate_to(run.href or "", RT.HYPERLINK, is_external=True)
        link = OxmlElement("w:hyperlink")
        link.set(qn("r:id"), r_id)
        added = paragraph.add_run(text)
        self._look(added, run)
        added.font.underline = True
        added.font.color.rgb = LINK
        link.append(added._r)
        paragraph._p.append(link)

    @staticmethod
    def _rtl(paragraph: DocxParagraph) -> None:
        ppr = paragraph._p.get_or_add_pPr()
        bidi = OxmlElement("w:bidi")
        ppr.insert(0, bidi)
        for r in paragraph._p.iter(qn("w:r")):
            rpr = r.get_or_add_rPr()
            rpr.append(OxmlElement("w:rtl"))

    # ------------------------------------------------------------------ blocks
    def blocks(self, blocks: list[Block]) -> None:
        for block in blocks:
            self.block(block)

    def block(self, block: Block) -> None:
        doc = self.doc
        if isinstance(block, Heading):
            paragraph = doc.add_paragraph(style=f"Heading {min(block.level, 6)}")
            self.runs(paragraph, block.runs)
        elif isinstance(block, Paragraph):
            self.runs(doc.add_paragraph(), block.runs)
        elif isinstance(block, ListBlock):
            self.list_block(block, 1)
        elif isinstance(block, Table):
            self.table(block)
        elif isinstance(block, Code):
            for line in block.text.split("\n") or [""]:
                doc.add_paragraph(style="AIOS Code").add_run(line)
        elif isinstance(block, Chart):
            self.chart(block)
        elif isinstance(block, Quote):
            for inner in block.blocks:
                if isinstance(inner, Paragraph):
                    self.runs(doc.add_paragraph(style="Quote"), inner.runs)
                else:
                    self.block(inner)
        elif isinstance(block, Rule):
            self._rule(doc.add_paragraph())

    def list_block(self, block: ListBlock, level: int) -> None:
        kind = "List Number" if block.ordered else "List Bullet"
        style = kind if level == 1 else f"{kind} {min(level, 3)}"
        number_id = self._restart(style, block.start) if block.ordered else None
        for item in block.items:
            paragraphs = item.paragraphs or [[]]
            first = self.doc.add_paragraph(style=style)
            if number_id is not None:
                self._number(first, number_id)
            self.runs(first, paragraphs[0])
            for more in paragraphs[1:]:
                extra = self.doc.add_paragraph()
                extra.paragraph_format.left_indent = Cm(0.63 * level + 0.63)
                self.runs(extra, more)
            for child in item.children:
                self.list_block(child, level + 1)

    def _restart(self, style: str, start: int) -> str | None:
        """A numbered list starts again at its own first number (a new w:num on the style's
        list)."""
        numbering = self.doc.part.numbering_part.element
        ppr = self.doc.styles[style].element.pPr
        num_pr = ppr.numPr if ppr is not None else None
        if num_pr is None or num_pr.numId is None:
            return None
        base = num_pr.numId.val
        abstract = None
        for num in numbering.findall(qn("w:num")):
            if num.get(qn("w:numId")) == str(base):
                abstract = num.find(qn("w:abstractNumId")).get(qn("w:val"))
        if abstract is None:
            return None
        ids = [int(n.get(qn("w:numId"))) for n in numbering.findall(qn("w:num"))]
        new_id = str(max(ids) + 1)
        num = OxmlElement("w:num")
        num.set(qn("w:numId"), new_id)
        ref = OxmlElement("w:abstractNumId")
        ref.set(qn("w:val"), abstract)
        num.append(ref)
        override = OxmlElement("w:lvlOverride")
        override.set(qn("w:ilvl"), "0")
        start_el = OxmlElement("w:startOverride")
        start_el.set(qn("w:val"), str(start))
        override.append(start_el)
        num.append(override)
        numbering.append(num)
        return new_id

    @staticmethod
    def _number(paragraph: DocxParagraph, number_id: str) -> None:
        ppr = paragraph._p.get_or_add_pPr()
        num_pr = OxmlElement("w:numPr")
        ilvl = OxmlElement("w:ilvl")
        ilvl.set(qn("w:val"), "0")
        num_id = OxmlElement("w:numId")
        num_id.set(qn("w:val"), number_id)
        num_pr.append(ilvl)
        num_pr.append(num_id)
        ppr.append(num_pr)

    @staticmethod
    def _rule(paragraph: DocxParagraph) -> None:
        ppr = paragraph._p.get_or_add_pPr()
        border = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        for key, value in (
            ("w:val", "single"),
            ("w:sz", "6"),
            ("w:space", "1"),
            ("w:color", "BBBBBB"),
        ):
            bottom.set(qn(key), value)
        border.append(bottom)
        ppr.append(border)

    # ------------------------------------------------------------------ tables
    def table(self, block: Table) -> None:
        wide = len(block.header) > WIDE_COLUMNS
        if wide:
            self._orientation(landscape=True)
        self._grid(block.header, block.rows)
        if wide:
            self._orientation(landscape=False)

    def _grid(self, header: list[list[Run]], rows: list[list[list[Run]]]) -> None:
        columns = max(len(header), 1)
        table = self.doc.add_table(rows=1 + len(rows), cols=columns)
        table.style = self.doc.styles["Table Grid"]
        for i, cell_runs in enumerate(header):
            cell = table.rows[0].cells[i]
            self._cell(cell, cell_runs, bold=True)
            self._shade(cell)
        tr_pr = table.rows[0]._tr.get_or_add_trPr()
        repeat = OxmlElement("w:tblHeader")
        repeat.set(qn("w:val"), "true")
        tr_pr.append(repeat)
        for r, row in enumerate(rows, start=1):
            for i, cell_runs in enumerate(row[:columns]):
                cell = table.rows[r].cells[i]
                self._cell(cell, cell_runs)
                if FIGURE.match(runs_text(cell_runs).strip()):
                    cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        self.doc.add_paragraph()

    def _cell(self, cell: _Cell, runs: list[Run], bold: bool = False) -> None:
        paragraph = cell.paragraphs[0]
        paragraph.paragraph_format.space_after = Pt(0)
        if bold:
            runs = [Run(r.text, True, r.italic, r.strike, r.code, r.href, r.picture) for r in runs]
        self.runs(paragraph, runs)

    @staticmethod
    def _shade(cell: _Cell) -> None:
        tc_pr = cell._tc.get_or_add_tcPr()
        shading = OxmlElement("w:shd")
        shading.set(qn("w:val"), "clear")
        shading.set(qn("w:fill"), "EAF1EC")
        tc_pr.append(shading)

    def _orientation(self, landscape: bool) -> None:
        section = self.doc.add_section(WD_SECTION.NEW_PAGE)
        width, height = section.page_width, section.page_height
        if width is None or height is None:
            return
        if landscape and width < height or not landscape and width > height:
            section.page_width, section.page_height = height, width
        section.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT

    # ------------------------------------------------------------------ charts
    def chart(self, block: Chart) -> None:
        picture = self.charts[self.chart_index] if self.chart_index < len(self.charts) else None
        self.chart_index += 1
        title = block.title or word("chart", self.language)
        heading = self.doc.add_paragraph()
        heading.add_run(title).bold = True
        if picture:
            self.doc.add_picture(io.BytesIO(picture), width=Cm(16))
            return
        # C8: no picture from the window, so the chart's figures go in as a table under its title.
        header = [[Run("")]] + [
            [Run(name or f"{i + 1}")] for i, (name, _) in enumerate(block.series)
        ]
        rows = [
            [[Run(label)]] + [[Run(_figure(values[i]))] for _, values in block.series]
            for i, label in enumerate(block.labels)
        ]
        self._grid(header, rows)

    # ------------------------------------------------------------------ page
    def footer(self) -> None:
        footer = self.doc.sections[0].footer
        paragraph = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), "PAGE")
        run = OxmlElement("w:r")
        text = OxmlElement("w:t")
        text.text = "1"
        run.append(text)
        field.append(run)
        paragraph._p.append(field)

    def sources(self, sources: list[Source]) -> None:
        if not sources:
            return
        self.doc.add_paragraph(word("sources", self.language), style="Heading 1")
        number_id = self._restart("List Number", 1)
        for source in sources:
            paragraph = self.doc.add_paragraph(style="List Number")
            if number_id is not None:
                self._number(paragraph, number_id)
            text = source.title + (f", {source.place}" if source.place else "")
            runs = [Run(text)]
            if source.url:
                runs += [Run(" "), Run(source.url, href=source.url)]
            self.runs(paragraph, runs)


def _figure(value: float) -> str:
    return str(int(value)) if value == int(value) else repr(value)


def _green_rule(paragraph: DocxParagraph) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    border = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for key, value in (
        ("w:val", "single"),
        ("w:sz", "12"),
        ("w:space", "6"),
        ("w:color", "1F5C46"),
    ):
        bottom.set(qn(key), value)
    border.append(bottom)
    ppr.append(border)


def build(
    blocks: list[Block],
    title: str,
    *,
    language: str | None = None,
    sources: list[Source] | None = None,
    chart_pictures: list[bytes | None] | None = None,
    show_title: bool = False,
    subtitle: str | None = None,
) -> bytes:
    """A Word file from blocks. ``show_title`` puts the title on top (a document the AI wrote);
    an answer is written as it is shown."""
    builder = _Builder(language)
    builder.charts = list(chart_pictures or [])
    if show_title and title:
        builder.runs(builder.doc.add_paragraph(style="Title"), [Run(title)])
        # D9: a line under it with who it is for and the date, then a green rule.
        line = builder.doc.add_paragraph()
        if subtitle:
            builder.runs(line, [Run(subtitle)])
            for added in line.runs:
                added.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
        _green_rule(line)
    builder.blocks(blocks)
    builder.sources(list(sources or []))
    builder.footer()
    out = io.BytesIO()
    builder.doc.save(out)
    return props.clean(out.getvalue(), title)
