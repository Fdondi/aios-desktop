"""The Excel builder (B4, B13, section 04): openpyxl, from the tables and charts of a document or
an answer.

One sheet a table, named after its heading (31 characters; a second table under one heading gets
(2)); the header row frozen, with a filter; column widths fitted to the content. Each cell goes
through the one rule in cells.py: a number only when the figure reads one way, otherwise text with
an explicit text type, so nothing becomes a formula (R8, C3, T5). A chart is a real chart that can
be edited, on a sheet with its figures. The sources go on a sheet named Sources (F12).
"""

import io
import re
from dataclasses import dataclass, field
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import Cell as XlCell
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from aios_backend.office import props
from aios_backend.office.blocks import (
    Block,
    Chart,
    Run,
    Source,
    Table,
    charts,
    link_text,
    right_to_left,
    tables,
)
from aios_backend.office.cells import cell
from aios_backend.office.words import word

SHEET_NAME = 31
_BAD_SHEET = re.compile(r"[\[\]:*?/\\]")
_FIGURE_LIKE = re.compile(r"^[\-−+]?\s*[€$£¥]?\s*[\d.,\s]*\d[\d.,\s]*%?\s*[€$£¥]?$")
_CODE = re.compile(r"^0\d+$")  # 00123: a code, not a figure
HEADER_FILL = PatternFill("solid", fgColor="EAF1EC")
MAX_WIDTH = 60


class NothingForExcel(ValueError):
    """The text holds no table and no chart: Excel is not offered (F1)."""


@dataclass(frozen=True)
class Built:
    data: bytes
    kept_as_text: int  # figures that did not read one way (C2): the card says how many
    examples: list[str] = field(default_factory=list)  # the first three of them, as written


@dataclass(frozen=True)
class PreviewCell:
    """A cell as the workbook view shows it (F7): ``kind`` header, number, percent, text, or kept
    (a figure kept as text, C2)."""

    text: str
    kind: str


@dataclass(frozen=True)
class PreviewSheet:
    name: str
    rows: list[list[PreviewCell]]
    chart: bool = False


@dataclass(frozen=True)
class Preview:
    sheets: list[PreviewSheet]
    tables: int
    rows: int
    kept_as_text: int
    examples: list[str]


def has_tables(blocks: list[Block]) -> bool:
    return bool(tables(blocks) or charts(blocks))


def _cell_text(runs: list[Run], language: str | None) -> str:
    parts = []
    for run in runs:
        if run.picture:
            parts.append(f"[{word('picture', language)}]")
        else:
            parts.append(link_text(run) if run.href else run.text)
    return "".join(parts).strip()


def _sheet_name(heading: str | None, used: set[str], fallback: str) -> str:
    base = _BAD_SHEET.sub(" ", heading or fallback).strip().strip("'") or fallback
    base = re.sub(r"\s+", " ", base)[:SHEET_NAME].strip()
    name, n = base, 2
    while name.lower() in used:
        suffix = f" ({n})"
        name = base[: SHEET_NAME - len(suffix)].rstrip() + suffix
        n += 1
    used.add(name.lower())
    return name


def _put_text(target: XlCell, text: str) -> None:
    """Text with an explicit text type: never a formula, whatever it starts with (C3)."""
    target.value = text
    target.data_type = "s"
    target.number_format = "@"


def _fit(sheet: Worksheet, widths: dict[int, int]) -> None:
    for column, width in widths.items():
        sheet.column_dimensions[get_column_letter(column)].width = min(max(width + 2, 8), MAX_WIDTH)


def _kept(text: str, value: Any) -> bool:
    """A figure kept as text because it reads two ways (C2), not a code like 00123."""
    return bool(
        value.is_text and _FIGURE_LIKE.match(text.strip()) and not _CODE.match(text.strip())
    )


def _table_sheet(
    sheet: Worksheet, table: Table, language: str | None, examples: list[str] | None = None
) -> int:
    kept = 0
    widths: dict[int, int] = {}
    rtl = False
    for c, runs in enumerate(table.header, start=1):
        text = _cell_text(runs, language)
        target = sheet.cell(row=1, column=c)
        _put_text(target, text)
        target.font = Font(bold=True)
        target.fill = HEADER_FILL
        widths[c] = max(widths.get(c, 0), len(text))
        rtl = rtl or right_to_left(text)
    for r, row in enumerate(table.rows, start=2):
        for c, runs in enumerate(row, start=1):
            text = _cell_text(runs, language)
            value = cell(text)
            target = sheet.cell(row=r, column=c)
            if value.is_text:
                _put_text(target, str(value.value))
                if _kept(text, value):
                    kept += 1
                    if examples is not None and len(examples) < 3:
                        examples.append(text.strip())
            else:
                target.value = value.value
                if value.number_format:
                    target.number_format = value.number_format
            widths[c] = max(widths.get(c, 0), len(text))
            rtl = rtl or right_to_left(text)
            if "\n" in text:
                target.alignment = Alignment(wrap_text=True, vertical="top")
    sheet.freeze_panes = "A2"
    columns = max(len(table.header), 1)
    sheet.auto_filter.ref = f"A1:{get_column_letter(columns)}{max(len(table.rows) + 1, 1)}"
    if rtl:
        sheet.sheet_view.rightToLeft = True
    _fit(sheet, widths)
    return kept


def _chart_sheet(sheet: Worksheet, chart: Chart, language: str | None) -> None:
    _put_text(sheet.cell(row=1, column=1), "")
    for s, (name, _) in enumerate(chart.series, start=2):
        _put_text(sheet.cell(row=1, column=s), name or f"{s - 1}")
        sheet.cell(row=1, column=s).font = Font(bold=True)
    for r, label in enumerate(chart.labels, start=2):
        _put_text(sheet.cell(row=r, column=1), label)
        for s, (_, values) in enumerate(chart.series, start=2):
            value = values[r - 2]
            sheet.cell(row=r, column=s, value=int(value) if value == int(value) else value)
    last_row = len(chart.labels) + 1
    last_col = len(chart.series) + 1
    real: BarChart | LineChart | PieChart
    real = (
        PieChart() if chart.type == "pie" else LineChart() if chart.type == "line" else BarChart()
    )
    real.title = chart.title or word("chart", language)
    data = Reference(
        sheet,
        min_col=2,
        max_col=last_col if chart.type != "pie" else 2,
        min_row=1,
        max_row=last_row,
    )
    categories = Reference(sheet, min_col=1, min_row=2, max_row=last_row)
    real.add_data(data, titles_from_data=True)
    real.set_categories(categories)
    real.width, real.height = 18, 9
    sheet.add_chart(real, f"{get_column_letter(last_col + 2)}2")
    _fit(sheet, {1: max((len(label) for label in chart.labels), default=8)})


def build(
    blocks: list[Block],
    title: str,
    *,
    language: str | None = None,
    sources: list[Source] | None = None,
) -> Built:
    """A workbook of the tables and charts in the blocks. Raises NothingForExcel without any."""
    found = tables(blocks)
    drawn = charts(blocks)
    if not found and not drawn:
        raise NothingForExcel()
    book = Workbook()
    default = book.active
    used: set[str] = set()
    kept = 0
    examples: list[str] = []
    for heading, table in found:
        sheet = book.create_sheet(_sheet_name(heading, used, word("table", language)))
        kept += _table_sheet(sheet, table, language, examples)
    for chart in drawn:
        sheet = book.create_sheet(_sheet_name(chart.title, used, word("chart", language)))
        _chart_sheet(sheet, chart, language)
    if sources:
        sheet = book.create_sheet(_sheet_name(word("sources", language), used, "Sources"))
        for r, source in enumerate(sources, start=1):
            _put_text(sheet.cell(row=r, column=1), source.title)
            _put_text(sheet.cell(row=r, column=2), source.place or "")
            _put_text(sheet.cell(row=r, column=3), source.url or "")
        _fit(sheet, {1: max(len(s.title) for s in sources), 2: 12, 3: 40})
    if default is not None:
        book.remove(default)
    out = io.BytesIO()
    book.save(out)
    return Built(props.clean(out.getvalue(), title), kept, examples)


def preview(
    blocks: list[Block], *, language: str | None = None, sources: list[Source] | None = None
) -> Preview:
    """The workbook as the view shows it (F7): the same sheets, names and cells as the file, by
    the same rule (D7). Builds no file."""
    used: set[str] = set()
    sheets: list[PreviewSheet] = []
    kept = 0
    examples: list[str] = []
    found = tables(blocks)
    for heading, table in found:
        name = _sheet_name(heading, used, word("table", language))
        rows = [[PreviewCell(_cell_text(r, language), "header") for r in table.header]]
        for row in table.rows:
            out = []
            for runs in row:
                text = _cell_text(runs, language)
                value = cell(text)
                if _kept(text, value):
                    kept += 1
                    if len(examples) < 3:
                        examples.append(text.strip())
                    kind = "kept"
                elif value.is_text:
                    kind = "text"
                else:
                    kind = "percent" if value.number_format == "0%" else "number"
                out.append(PreviewCell(text, kind))
            rows.append(out)
        sheets.append(PreviewSheet(name, rows))
    for chart in charts(blocks):
        name = _sheet_name(chart.title, used, word("chart", language))
        rows = [
            [PreviewCell("", "header"), *(PreviewCell(n or "", "header") for n, _ in chart.series)]
        ]
        for i, label in enumerate(chart.labels):
            values = [PreviewCell(f"{v[i]:g}", "number") for _, v in chart.series]
            rows.append([PreviewCell(label, "text"), *values])
        sheets.append(PreviewSheet(name, rows, chart=True))
    if sources:
        name = _sheet_name(word("sources", language), used, "Sources")
        sheets.append(
            PreviewSheet(
                name,
                [
                    [
                        PreviewCell(s.title, "text"),
                        PreviewCell(s.place or "", "text"),
                        PreviewCell(s.url or "", "text"),
                    ]
                    for s in sources
                ],
            )
        )
    return Preview(sheets, len(found), sum(len(t.rows) for _, t in found), kept, examples)
