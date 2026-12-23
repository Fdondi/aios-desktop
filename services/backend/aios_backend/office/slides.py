"""The PowerPoint builder (B4, D6, section 04 "How a slide stays readable"): python-pptx on AIOS's
own 16:9 template (B6).

Written as text: a heading is the slide title, a list its points, and a line that starts with
Notes its speaker notes. A title of up to 60 characters; up to 6 points a slide, each of two lines
at most; a longer point keeps its first sentence on the slide and its full text goes to the
speaker notes; more points than fit continue on a next slide with the same title and (2). A chart
gets a slide of its own, as a real chart. A table of up to 6 columns goes on slides of 7 rows,
continued; a wider one is left out and the card says so (C6). Nothing is shrunk until it cannot be
read, and nothing is dropped without a line that says so. Slide numbers, sources on a last slide.
"""

import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.presentation import Presentation as PptxPresentation
from pptx.shapes.graphfrm import GraphicFrame
from pptx.slide import Slide
from pptx.text.text import TextFrame, _Paragraph
from pptx.util import Emu, Pt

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
    link_text,
    right_to_left,
)
from aios_backend.office.words import word

TEMPLATE = Path(__file__).parent / "templates" / "aios.pptx"
TITLE_CHARS = 60
POINTS = 6
LINE_CHARS = 70  # at 20 pt across the slide
POINT_CHARS = LINE_CHARS * 2  # two lines a point
TABLE_COLUMNS = 6
TABLE_ROWS = 7
GREEN = RGBColor(0x1F, 0x5C, 0x46)  # type: ignore[no-untyped-call]
INK = RGBColor(0x22, 0x22, 0x22)  # type: ignore[no-untyped-call]
SOFT = RGBColor(0x77, 0x77, 0x77)  # type: ignore[no-untyped-call]
WHITE = RGBColor(0xFF, 0xFF, 0xFF)  # type: ignore[no-untyped-call]
FONT = "Arial"
_NOTES = re.compile(r"^\s*(?:speaker\s+)?(?:notes?|note)\s*[:\-–]\s*", re.I)
_INLINE_NOTES = re.compile(r"\s(?:Speaker notes|Notes|Note|NOTES)\s*:\s*")
_SENTENCE = re.compile(r"(?<=[.!?…])\s+")

W, H = Emu(12192000), Emu(6858000)
MARGIN = Emu(548640)  # 0.6 in


@dataclass
class _Slide:
    title: str
    points: list[tuple[int, str]] = field(default_factory=list)  # (level, text)
    notes: list[str] = field(default_factory=list)
    table: Table | None = None
    chart: Chart | None = None


@dataclass(frozen=True)
class Built:
    data: bytes
    slides: int
    tables_left_out: int  # wider than 6 columns (C6, F13)
    pictures_left_out: int


def _text(runs: list[Run], language: str | None) -> str:
    """The text of runs on one line."""
    return " ".join(_lines(runs, language))


def _lines(runs: list[Run], language: str | None) -> list[str]:
    """The text of runs, one entry a line (a hard line break starts a new one)."""
    parts = []
    for run in runs:
        if run.picture:
            parts.append(f"[{word('picture', language)}]")
        else:
            parts.append(link_text(run) if run.href else run.text)
    return [" ".join(line.split()) for line in "".join(parts).split("\n") if line.strip()]


def _cut(text: str, limit: int) -> str:
    """At most ``limit`` characters, cut at a word, marked with an ellipsis."""
    if len(text) <= limit:
        return text
    head = text[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:") or text[: limit - 1]
    return head + "…"


class _Planner:
    """Blocks to slides, by the rules of section 04."""

    def __init__(self, title: str, language: str | None) -> None:
        self.language = language
        self.slides: list[_Slide] = []
        self.current: _Slide | None = None
        self.title = title
        self.tables_left_out = 0
        self.pictures = 0

    def slide(self, title: str) -> _Slide:
        full = " ".join(title.split())
        slide = _Slide(_cut(full, TITLE_CHARS))
        if len(full) > TITLE_CHARS:
            slide.notes.append(full)
        self.slides.append(slide)
        self.current = slide
        return slide

    def here(self) -> _Slide:
        return self.current or self.slide(self.title)

    def point(self, text: str, level: int = 0) -> None:
        if not text:
            return
        # A Notes line right under a point is joined to it by Markdown (a soft line break).
        inline = _INLINE_NOTES.search(text)
        if inline:
            self.point(text[: inline.start()].strip(), level)
            text = text[inline.end() :].strip()
            self.here().notes.append(text)
            return
        notes = _NOTES.match(text)
        if notes:
            self.here().notes.append(text[notes.end() :].strip())
            return
        slide = self.here()
        if len(slide.points) >= POINTS or slide.table is not None or slide.chart is not None:
            slide = self._continued(slide)
        if len(text) > POINT_CHARS:
            first = _SENTENCE.split(text, maxsplit=1)[0]
            slide.points.append((level, _cut(first, POINT_CHARS)))
            slide.notes.append(text)  # the full text goes to the speaker notes
        else:
            slide.points.append((level, text))

    def _continued(self, slide: _Slide) -> _Slide:
        base = re.sub(r" \(\d+\)$", "", slide.title)
        count = sum(1 for s in self.slides if re.sub(r" \(\d+\)$", "", s.title) == base)
        return self.slide(f"{base} ({count + 1})")

    def blocks(self, blocks: list[Block]) -> None:
        for block in blocks:
            self.block(block)

    def block(self, block: Block) -> None:
        if isinstance(block, Heading):
            self.pictures += sum(1 for r in block.runs if r.picture)
            self.slide(_text(block.runs, self.language) or self.title)
        elif isinstance(block, Paragraph):
            self.pictures += sum(1 for r in block.runs if r.picture)
            for line in _lines(block.runs, self.language):
                self.point(line)
        elif isinstance(block, ListBlock):
            self.list_block(block, 0)
        elif isinstance(block, Table):
            self.table(block)
        elif isinstance(block, Chart):
            base = self.current.title if self.current else self.title
            self.slide(block.title or base).chart = block  # a slide of its own
        elif isinstance(block, Code):
            lines = [line for line in block.text.split("\n") if line.strip()]
            if lines:
                self.point(lines[0].strip())
                if len(lines) > 1:
                    self.here().notes.append(block.text)
        elif isinstance(block, Quote):
            self.blocks(block.blocks)
        elif isinstance(block, Rule):
            pass

    def list_block(self, block: ListBlock, level: int) -> None:
        for item in block.items:
            for i, paragraph in enumerate(item.paragraphs):
                self.pictures += sum(1 for r in paragraph if r.picture)
                text = _text(paragraph, self.language)
                if i == 0:
                    self.point(text, min(level, 1))
                else:
                    self.here().notes.append(text)
            for child in item.children:
                self.list_block(child, level + 1)

    def table(self, block: Table) -> None:
        if len(block.header) > TABLE_COLUMNS:
            # Left out of the slides and the card says so (C6); its words go to the speaker
            # notes, so nothing is dropped.
            self.tables_left_out += 1
            for row in [block.header, *block.rows]:
                self.here().notes.append(" | ".join(_text(cell, self.language) for cell in row))
            return
        rows = block.rows or []
        chunks = [rows[i : i + TABLE_ROWS] for i in range(0, len(rows), TABLE_ROWS)] or [[]]
        for n, chunk in enumerate(chunks):
            slide = self.current
            empty = slide is not None and not slide.points and slide.table is None
            if slide is None:
                slide = self.slide(self.title)
            elif n > 0 or not empty or slide.chart is not None:
                slide = self._continued(slide)
            slide.table = Table(block.header, chunk)


def _paragraph_look(
    paragraph: _Paragraph, size: float, color: RGBColor, bold: bool = False
) -> None:
    for run in paragraph.runs:
        run.font.size = Pt(size)
        run.font.name = FONT
        run.font.bold = bold
        run.font.color.rgb = color


def _rtl(paragraph: _Paragraph, text: str) -> None:
    if right_to_left(text):
        paragraph._p.get_or_add_pPr().set("rtl", "1")
        paragraph.alignment = PP_ALIGN.RIGHT


def _bullet(paragraph: _Paragraph, level: int) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    indent = 342900 + 342900 * level
    ppr.set("marL", str(indent))
    ppr.set("indent", "-285750")
    for old in ppr.findall(qn("a:buChar")):
        ppr.remove(old)
    char = OxmlElement("a:buChar")
    ppr.append(char)
    char.set("char", "•" if level == 0 else "–")


def _frame(slide: Slide, left: int, top: int, width: int, height: int) -> TextFrame:
    box = slide.shapes.add_textbox(Emu(left), Emu(top), Emu(width), Emu(height))
    frame: TextFrame = box.text_frame
    frame.word_wrap = True
    return frame


def _title(slide: Slide, text: str, size: float = 30) -> None:
    frame = _frame(slide, MARGIN, Emu(320040), W - 2 * MARGIN, Emu(914400))
    paragraph = frame.paragraphs[0]
    paragraph.text = text
    _paragraph_look(paragraph, size, GREEN, bold=True)
    _rtl(paragraph, text)


def _bar(slide: Slide) -> None:
    """D9: a green bar down the left side of every slide."""
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(0), Emu(0), Emu(91440), Emu(H))
    bar.fill.solid()
    bar.fill.fore_color.rgb = GREEN
    bar.line.fill.background()
    bar.shadow.inherit = False


def _number(slide: Slide, number: int) -> None:
    frame = _frame(slide, W - MARGIN - Emu(914400), H - Emu(502920), Emu(914400), Emu(320040))
    paragraph = frame.paragraphs[0]
    paragraph.text = str(number)
    paragraph.alignment = PP_ALIGN.RIGHT
    _paragraph_look(paragraph, 11, SOFT)


def _points(slide: Slide, points: list[tuple[int, str]]) -> None:
    frame = _frame(slide, MARGIN, Emu(1463040), W - 2 * MARGIN, H - Emu(1463040) - Emu(640080))
    for i, (level, text) in enumerate(points):
        paragraph = frame.paragraphs[0] if i == 0 else frame.add_paragraph()  # type: ignore[no-untyped-call]
        paragraph.text = text
        _bullet(paragraph, level)
        paragraph.space_after = Pt(10)
        _paragraph_look(paragraph, 20 if level == 0 else 18, INK)
        _rtl(paragraph, text)


def _table(slide: Slide, table: Table, language: str | None) -> None:
    rows = len(table.rows) + 1
    columns = max(len(table.header), 1)
    top = Emu(1463040)
    height = min(Emu(457200) * rows, H - top - Emu(640080))
    shape = slide.shapes.add_table(rows, columns, MARGIN, top, Emu(W - 2 * MARGIN), Emu(height))
    grid = shape.table
    for c, runs in enumerate(table.header):
        cell = grid.cell(0, c)
        cell.text = _text(runs, language)
        for paragraph in cell.text_frame.paragraphs:
            _paragraph_look(paragraph, 14, WHITE, bold=True)
        cell.fill.solid()  # type: ignore[no-untyped-call]
        cell.fill.fore_color.rgb = GREEN
    for r, row in enumerate(table.rows, start=1):
        for c, runs in enumerate(row[:columns]):
            cell = grid.cell(r, c)
            text = _text(runs, language)
            cell.text = text
            for paragraph in cell.text_frame.paragraphs:
                _paragraph_look(paragraph, 14, INK)
                _rtl(paragraph, text)


def _chart(slide: Slide, chart: Chart) -> None:
    data = CategoryChartData()  # type: ignore[no-untyped-call]
    data.categories = chart.labels
    series = chart.series[:1] if chart.type == "pie" else chart.series
    for i, (name, values) in enumerate(series):
        data.add_series(name or f"{i + 1}", values)  # type: ignore[no-untyped-call]
    kind = {
        "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
        "line": XL_CHART_TYPE.LINE_MARKERS,
        "pie": XL_CHART_TYPE.PIE,
    }[chart.type]
    top = Emu(1463040)
    frame = slide.shapes.add_chart(
        kind,
        MARGIN,
        top,
        Emu(W - 2 * MARGIN),
        Emu(H - top - Emu(640080)),
        data,  # type: ignore[arg-type]
    )
    real = cast("GraphicFrame", frame).chart
    real.has_legend = len(series) > 1 or chart.type == "pie"
    if real.has_legend:
        real.legend.position = XL_LEGEND_POSITION.BOTTOM
        real.legend.include_in_layout = False


def build(
    blocks: list[Block],
    title: str,
    *,
    language: str | None = None,
    sources: list[Source] | None = None,
    subtitle: str | None = None,
) -> Built:
    """A presentation from text written as slides."""
    planner = _Planner(title, language)
    planner.blocks(blocks)
    if sources:
        planner.slide(word("sources", language))
        for source in sources:
            line = source.title + (f", {source.place}" if source.place else "")
            planner.point(line + (f" ({source.url})" if source.url else ""))
    deck: PptxPresentation = Presentation(str(TEMPLATE))
    blank = deck.slide_layouts[6]
    first = deck.slides.add_slide(blank)
    _bar(first)
    frame = _frame(first, MARGIN, Emu(2286000), W - 2 * MARGIN, Emu(1371600))
    paragraph = frame.paragraphs[0]
    paragraph.text = _cut(" ".join(title.split()), TITLE_CHARS * 2)
    _paragraph_look(paragraph, 40, GREEN, bold=True)
    _rtl(paragraph, title)
    if subtitle:
        more = frame.add_paragraph()  # type: ignore[no-untyped-call]
        more.text = subtitle
        _paragraph_look(more, 20, SOFT)
    number = 1
    for planned in planner.slides:
        if not (planned.points or planned.table or planned.chart or planned.notes):
            continue
        slide = deck.slides.add_slide(blank)
        number += 1
        _bar(slide)
        _title(slide, planned.title)
        if planned.chart is not None:
            _chart(slide, planned.chart)
        elif planned.table is not None:
            _table(slide, planned.table, language)
        if planned.points:
            _points(slide, planned.points)
        if planned.notes:
            slide.notes_slide.notes_text_frame.text = "\n\n".join(planned.notes)
        _number(slide, number)
    out = io.BytesIO()
    deck.save(out)
    return Built(
        props.clean(out.getvalue(), title),
        len(deck.slides),
        planner.tables_left_out,
        planner.pictures,
    )
