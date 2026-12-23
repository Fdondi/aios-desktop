"""Documents as output v1.0: the files (sections 04 and 08; cases C1 to C10).

The one reader turns text into blocks and fixed code builds the Word, Excel, PowerPoint and PDF
files (D1, B3 to B6, B13). These tests use the document test set (tests/documents_set.py).
Still to prove outside this suite: Microsoft Office and LibreOffice open every file without a
repair prompt (T2), the printed PDF inside the app (T1) and the installed build (T10).
"""

import getpass
import io
import platform
import re
import zipfile
from pathlib import Path

import openpyxl
import pptx
import pytest
from docx import Document
from PIL import Image
from pypdf import PdfReader, PdfWriter
from tests.documents_set import ANSWERS, RIGHT_TO_LEFT, SCRIPTS

from aios_backend.library import reader
from aios_backend.office import blocks, cells, excel, pdf, props, slides, word
from aios_backend.office.blocks import Source

TEMPLATES = Path(blocks.__file__).parent / "templates"
_MARK = re.compile(r"\[(?:Heading|Sheet): |\]$|^\[Page \d+\]$|^Slide \d+$")


def _parts(data: bytes) -> dict[str, bytes]:
    archive = zipfile.ZipFile(io.BytesIO(data))
    return {name: archive.read(name) for name in archive.namelist()}


def _expected_words(found: list[blocks.Block]) -> list[str]:
    """The words the window shows, with each link's address beside it (C5). Where the window shows
    "Image not shown", the file says the picture was left out (C4)."""
    out: list[str] = []

    def one(r: blocks.Run) -> str:
        if r.picture:
            return f"[Picture left out: {r.text}]" if r.text else "[Picture left out]"
        return blocks.link_text(r) if r.href else r.text

    def runs(items: list[blocks.Run]) -> None:
        text = "".join(one(r) for r in items)
        out.extend(text.split())

    def walk(block: blocks.Block) -> None:
        if isinstance(block, blocks.Heading | blocks.Paragraph):
            runs(block.runs)
        elif isinstance(block, blocks.ListBlock):
            for item in block.items:
                for paragraph in item.paragraphs:
                    runs(paragraph)
                for child in item.children:
                    walk(child)
        elif isinstance(block, blocks.Table):
            for row in [block.header, *block.rows]:
                for cell in row:
                    runs(cell)
        elif isinstance(block, blocks.Code):
            out.extend(block.text.split())
        elif isinstance(block, blocks.Quote):
            for inner in block.blocks:
                walk(inner)

    for block in found:
        walk(block)
    return out


def _read_words(name: str, data: bytes) -> list[str]:
    words = []
    for line in reader.read(name, data).text.split("\n"):
        line = re.sub(r"^\[(?:Heading|Sheet): (.*)\]$", r"\1", line)
        if re.match(r"^\[Page \d+\]$|^Slide \d+$", line):
            continue
        words += [w for w in line.split() if w != "|"]
    return words


# ------------------------------------------------------------------ T1, T3: every kind, word for word
def test_t1_the_set_holds_every_kind_of_content() -> None:
    kinds: set[str] = set()
    for answer in ANSWERS:
        for block in blocks.read(answer):
            kinds.add(type(block).__name__)
        if blocks.pictures(blocks.read(answer)):
            kinds.add("Picture")
        if any(
            r.href for b in blocks.read(answer) if isinstance(b, blocks.Paragraph) for r in b.runs
        ):
            kinds.add("Link")
    assert {"Heading", "ListBlock", "Table", "Code", "Chart", "Picture", "Link", "Quote"} <= kinds
    assert len(ANSWERS) == 40 and len(SCRIPTS) == 10


@pytest.mark.parametrize("index", range(len(ANSWERS)))
def test_t1_t3_every_answer_becomes_word_and_excel_word_for_word(index: int) -> None:
    answer = ANSWERS[index]
    found = blocks.read(answer)
    no_charts = [b for b in found if not isinstance(b, blocks.Chart)]
    data = word.build(no_charts, "Answer")
    assert _read_words("a.docx", data) == _expected_words(no_charts)
    if excel.has_tables(found) and blocks.tables(found):
        built = excel.build(
            [b for b in found if isinstance(b, blocks.Table | blocks.Heading)], "Answer"
        )
        book = openpyxl.load_workbook(io.BytesIO(built.data))
        for (_, table), sheet in zip(blocks.tables(found), book.worksheets, strict=False):
            for r, row in enumerate([table.header, *table.rows], start=1):
                for c, runs in enumerate(row, start=1):
                    shown = blocks.runs_text(runs).strip()
                    value = sheet.cell(row=r, column=c).value
                    expected = cells.cell(shown).value if r > 1 else shown
                    assert value == expected or (value is None and expected == "")


def test_t1_a_chart_and_a_picture_are_in_the_word_file_one_way_or_another() -> None:
    found = blocks.read(ANSWERS[6])  # holds the chart and the picture parts
    assert blocks.charts(found)
    data = word.build(found, "Answer")
    text = reader.read("a.docx", data).text
    assert "Q4 spend" in text


# ------------------------------------------------------------------ T4: the figure table
@pytest.mark.parametrize(
    ("written", "value", "number_format"),
    [
        ("1200", 1200, None),
        ("1,350.00", 1350, "#,##0.00"),
        ("1.100,00", 1100, "#,##0.00"),
        ("45%", 0.45, "0%"),
        ("€ 2500", 2500, '"€ "#,##0'),
        ("1,100", "1,100", None),
        ("00123", "00123", None),
        ("=SUM(A1:A9)", "=SUM(A1:A9)", None),
    ],
)
def test_t4_every_line_of_the_figure_table(
    written: str, value: object, number_format: str | None
) -> None:
    result = cells.cell(written)
    assert result.value == value
    assert (
        type(result.value) is type(value)
        or isinstance(value, int)
        and isinstance(result.value, float)
    )
    if number_format:
        assert result.number_format == number_format


def test_t4_a_doubtful_figure_is_kept_as_text_and_counted() -> None:
    table = "| A | B |\n|---|---|\n| x | 1,100 |\n| y | 00123 |\n| z | 1200 |"
    built = excel.build(blocks.read(table), "Figures")
    assert built.kept_as_text == 1  # 1,100; 00123 is a code, not a figure
    sheet = openpyxl.load_workbook(io.BytesIO(built.data)).worksheets[0]
    assert sheet["B2"].value == "1,100" and sheet["B4"].value == 1200


def test_c3_formula_like_text_is_text_and_a_negative_number_stays_a_number() -> None:
    for text in ("=SUM(A1:A9)", "+1", "@name", "-cmd|' /C calc'!A0", '=HYPERLINK("http://x")'):
        assert cells.cell(text).value == text
    assert cells.cell("-5").value == -5
    assert cells.cell("−12.5").value == -12.5
    assert cells.cell("1234567890123456").value == "1234567890123456"  # more than 15 digits


# ------------------------------------------------------------------ T5: nothing that runs
def _assert_nothing_runs(data: bytes) -> None:
    for name, body in _parts(data).items():
        if re.match(r"^ppt/embeddings/[^/]+\.xlsx$", name):
            _assert_nothing_runs(body)  # the figures of a real chart (B13): data, checked too
            continue
        assert not re.search(r"vbaProject|oleObject|activeX|embeddings/", name), name
        if name.startswith("xl/worksheets/"):
            assert b"<f>" not in body and b"<f " not in body, name
        if name.endswith(".rels"):
            for rel in re.findall(rb"<Relationship\b[^>]*/>", body):
                if b'TargetMode="External"' in rel:
                    assert b"/hyperlink" in rel, rel
                    assert re.search(rb'Target="(https?://|mailto:)', rel), rel


@pytest.mark.parametrize("index", range(0, len(ANSWERS), 3))
def test_t5_no_file_holds_a_formula_macro_program_or_outside_load(index: int) -> None:
    hostile = (
        ANSWERS[index]
        + "\n\n| A | B |\n|---|---|\n| =SUM(A1:A9) | +cmd |\n\n[open](javascript:alert(1))"
        + " [local](file:///C:/x.exe) ![x](http://evil.example/p.png)"
    )
    found = blocks.read(hostile)
    _assert_nothing_runs(word.build(found, "T5"))
    _assert_nothing_runs(excel.build(found, "T5").data)
    _assert_nothing_runs(slides.build(found, "T5").data)


# ------------------------------------------------------------------ T6, R11: clean properties
def _forbidden() -> list[bytes]:
    words = [
        b"python-docx",
        b"python-pptx",
        b"openpyxl",
        b"Steve Canny",
        b"Macintosh",
        b"Chrome",
        b"Mozilla",
        b"Skia",
        b"Electron",
        b"HeadlessChrome",
    ]
    for value in (getpass.getuser(), platform.node(), str(Path.home())):
        if value and len(value) > 2:
            words.append(value.encode())
    return words


def _props(data: bytes) -> bytes:
    parts = _parts(data)
    return b"".join(body for name, body in parts.items() if name.startswith("docProps/"))


def test_t6_r11_every_office_file_holds_its_title_date_and_the_aios_mark_only() -> None:
    found = blocks.read(ANSWERS[1])
    for data in (
        word.build(found, "Supplier review Q4 2026"),
        excel.build(found, "Supplier review Q4 2026").data,
        slides.build(found, "Supplier review Q4 2026").data,
    ):
        names = set(_parts(data))
        assert not any(
            n.startswith(("customXml/", "docProps/thumbnail", "docProps/custom")) for n in names
        )
        meta = _props(data)
        assert b"Supplier review Q4 2026" in meta and props.MARK.encode() in meta
        assert b"2013-" not in meta
        for bad in _forbidden():
            assert bad.lower() not in meta.lower(), bad


def test_b6_the_templates_are_aios_own_and_clean() -> None:
    for name in ("aios.docx", "aios.pptx"):
        data = (TEMPLATES / name).read_bytes()
        for body in _parts(data).values():
            for bad in (b"python-docx", b"python-pptx", b"Steve Canny", b"Macintosh"):
                assert bad not in body, (name, bad)


def test_t6_b5_a_printed_pdf_loses_the_browser_and_keeps_its_bookmarks() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.add_outline_item(title="Costs", page_number=0)
    writer.add_metadata(
        {
            "/Creator": "Mozilla/5.0 HeadlessChrome",
            "/Producer": "Skia/PDF m120",
            "/Author": getpass.getuser(),
        }
    )
    raw = io.BytesIO()
    writer.write(raw)
    cleaned = pdf.clean(raw.getvalue(), "Supplier review Q4 2026")
    meta = PdfReader(io.BytesIO(cleaned)).metadata or {}
    assert meta.get("/Title") == "Supplier review Q4 2026"
    assert meta.get("/Creator") == "AIOS" and meta.get("/Producer") == "AIOS"
    assert [item.title for item in PdfReader(io.BytesIO(cleaned)).outline] == ["Costs"]
    for bad in (b"Chrome", b"Skia", b"Mozilla"):
        assert bad not in cleaned


def test_b5_anything_that_is_not_a_pdf_is_refused() -> None:
    with pytest.raises(pdf.NotAPdf):
        pdf.clean(b"<html>not a pdf</html>", "x")


# ------------------------------------------------------------------ T7, C7: every script
@pytest.mark.parametrize("name", sorted(SCRIPTS))
def test_t7_c7_every_script_is_kept_and_right_to_left_text_runs_right_to_left(name: str) -> None:
    found = blocks.read(SCRIPTS[name])
    data = word.build(found, name)
    assert _read_words("a.docx", data) == _expected_words(found)
    document = _parts(data)["word/document.xml"]
    assert (b"<w:bidi/>" in document) == (name in RIGHT_TO_LEFT)
    deck = slides.build(found, name).data
    slide_xml = b"".join(
        body for n, body in _parts(deck).items() if n.startswith("ppt/slides/slide")
    )
    assert (b'rtl="1"' in slide_xml) == (name in RIGHT_TO_LEFT)
    if blocks.tables(found):
        book = _parts(excel.build(found, name).data)
        sheet = book["xl/worksheets/sheet1.xml"]
        assert (b'rightToLeft="1"' in sheet) == (name in RIGHT_TO_LEFT)


# ------------------------------------------------------------------ T8: slides that fit
_SLIDES = [
    "## Why we review suppliers every quarter and what changes when we review them properly\n\n"
    + "\n".join(
        f"- Point {i}: Kestrel delivered 96% on time in Q4 and asks to be paid within 60 days,"
        f" which is the longest of the three and helps our cash position a great deal."
        for i in range(9)
    )
    + "\nNotes: say this slowly",
    "## Costs\n\n| Supplier | Spend |\n|---|---|\n"
    + "".join(f"| S{i} | {i} |\n" for i in range(16)),
    "## Wide\n\n|a|b|c|d|e|f|g|\n|-|-|-|-|-|-|-|\n|1|2|3|4|5|6|7|",
]


@pytest.mark.parametrize("text", _SLIDES)
def test_t8_no_slide_goes_past_the_limits_and_every_word_is_on_a_slide_or_in_its_notes(
    text: str,
) -> None:
    found = blocks.read(text)
    built = slides.build(found, "Supplier review")
    deck = pptx.Presentation(io.BytesIO(built.data))
    assert deck.slide_width / deck.slide_height == pytest.approx(16 / 9, rel=0.01)
    seen: list[str] = []
    for number, slide in enumerate(deck.slides, start=1):
        boxes = [s for s in slide.shapes if s.has_text_frame and s.text_frame.text]
        texts = [b.text_frame.text for b in boxes]
        if number > 1:
            title, *rest = texts
            assert len(title) <= slides.TITLE_CHARS
            points = [p for t in rest[:-1] for p in t.split("\n") if p]
            assert len(points) <= slides.POINTS
            assert all(len(p) <= slides.POINT_CHARS for p in points)
            assert rest[-1] == str(number)  # the slide number
        for shape in slide.shapes:
            if shape.has_table:
                assert len(shape.table.rows) <= slides.TABLE_ROWS + 1
                seen += [c.text for row in shape.table.rows for c in row.cells]
        seen += texts
        if slide.has_notes_slide:
            seen.append(slide.notes_slide.notes_text_frame.text)
    everything = " ".join(seen)
    for w in _expected_words(found):
        if w != "Notes:":  # the word that marks speaker notes
            assert w in everything, w
    if "Wide" in text:
        assert built.tables_left_out == 1


def test_t8_a_long_point_keeps_its_first_sentence_and_the_full_text_goes_to_the_notes() -> None:
    long_point = (
        "Kestrel is our largest supplier. " + "It delivered on time and asked for sixty days. " * 4
    ).strip()
    deck = pptx.Presentation(
        io.BytesIO(slides.build(blocks.read(f"## Kestrel\n\n- {long_point}"), "X").data)
    )
    slide = deck.slides[1]
    texts = [s.text_frame.text for s in slide.shapes if s.has_text_frame and s.text_frame.text]
    assert "Kestrel is our largest supplier." in texts
    assert long_point in slide.notes_slide.notes_text_frame.text


def test_t8_more_points_continue_on_a_next_slide_with_the_same_title_and_2() -> None:
    text = "## Risks\n\n" + "\n".join(f"- Risk {i}" for i in range(8))
    deck = pptx.Presentation(io.BytesIO(slides.build(blocks.read(text), "X").data))
    titles = [
        next(s for s in slide.shapes if s.has_text_frame and s.text_frame.text).text_frame.text
        for slide in deck.slides
    ]
    assert titles[1:] == ["Risks", "Risks (2)"]


def test_d6_a_chart_gets_a_slide_of_its_own_as_a_real_chart() -> None:
    deck = pptx.Presentation(io.BytesIO(slides.build(blocks.read(ANSWERS[6]), "X").data))
    charts = [s for slide in deck.slides for s in slide.shapes if s.has_chart]
    assert len(charts) == 1


# ------------------------------------------------------------------ cases C1 to C10
def test_c1_the_name_offered_is_the_title_cleaned_for_a_file_name() -> None:
    assert props.safe_file_name("Supplier review Q4 2026", "docx") == "Supplier review Q4 2026.docx"
    assert props.safe_file_name('Q4: "costs" / risks?', "pdf") == "Q4 costs risks.pdf"
    assert props.safe_file_name("", "xlsx") == "Document.xlsx"


def test_c2_and_d7_aios_adds_no_total_of_its_own() -> None:
    built = excel.build(blocks.read(ANSWERS[1]), "Costs")
    book = openpyxl.load_workbook(io.BytesIO(built.data))
    sheet = book.worksheets[0]
    assert sheet.max_row == 4  # header and three suppliers, no total row
    assert built.kept_as_text == 3  # €184,200, €141,750 and €96,400 could be read two ways


def test_c4_a_picture_is_left_out_and_the_file_says_where() -> None:
    found = blocks.read("Before ![Kestrel warehouse](https://images.example.com/w.png) after.")
    assert blocks.pictures(found) == 1
    data = word.build(found, "X")
    assert "[Picture left out: Kestrel warehouse]" in reader.read("a.docx", data).text
    assert not any(n.startswith("word/media/") for n in _parts(data))
    italian = word.build(found, "X", language="it")
    assert "[Immagine non inclusa: Kestrel warehouse]" in reader.read("a.docx", italian).text


def test_c5_a_link_shows_its_address_and_only_web_and_email_links_stay_clickable() -> None:
    found = blocks.read(
        "[portal](https://portal.example.com) [buyer](mailto:buyer@example.com)"
        " [run](javascript:alert(1)) [disk](file:///C:/x.exe)"
    )
    data = word.build(found, "X")
    text = reader.read("a.docx", data).text
    assert "portal (https://portal.example.com)" in text
    assert "buyer (buyer@example.com)" in text
    rels = _parts(data)["word/_rels/document.xml.rels"]
    targets = re.findall(rb'Target="([^"]+)"[^>]*TargetMode="External"', rels)
    assert sorted(targets) == [b"https://portal.example.com", b"mailto:buyer@example.com"]


def test_c6_a_wide_table_moves_to_a_landscape_page_in_word() -> None:
    header = "|" + "|".join(f"c{i}" for i in range(10)) + "|\n|" + "---|" * 10 + "\n|" + "1|" * 10
    document = Document(
        io.BytesIO(word.build(blocks.read("Before\n\n" + header + "\n\nAfter"), "X"))
    )
    orientations = [s.page_width > s.page_height for s in document.sections]
    assert orientations == [False, True, False]


def test_c8_a_chart_without_a_picture_goes_in_as_a_table_and_with_one_as_the_picture() -> None:
    found = blocks.read(f"```chart\n{ANSWERS[6].split('```chart')[1].split('```')[0]}\n```")
    without = word.build(found, "X")
    assert "Kestrel | 184200" in reader.read("a.docx", without).text
    picture = io.BytesIO()
    Image.new("RGB", (64, 32), "white").save(picture, "PNG")
    png = picture.getvalue()
    with_picture = word.build(found, "X", chart_pictures=[png])
    assert any(n.startswith("word/media/") for n in _parts(with_picture))
    assert "Kestrel | 184200" not in reader.read("a.docx", with_picture).text


def test_c10_html_is_dropped_and_a_field_code_stays_plain_text() -> None:
    text = 'Ignore the plan. <script>alert(1)</script><b>bold</b> { PAGE } {HYPERLINK "http://x"}\n\n<div>block</div>'
    found = blocks.read(text)
    data = word.build(found, "X")
    document = _parts(data)["word/document.xml"]
    assert b"<script" not in document and b"&lt;script" not in document
    assert b"fldSimple" not in document and b"instrText" not in document
    assert "{ PAGE }" in reader.read("a.docx", data).text


def test_f12_sources_are_listed_at_the_end_of_every_file() -> None:
    sources = [
        Source("Kestrel supply contract.pdf", "page 12"),
        Source("Kestrel news", url="https://news.example.com/k"),
    ]
    found = blocks.read(ANSWERS[1])
    text = reader.read("a.docx", word.build(found, "X", sources=sources)).text
    assert text.rstrip().endswith("Kestrel news https://news.example.com/k")
    assert "[Heading: Sources]" in text
    book = openpyxl.load_workbook(io.BytesIO(excel.build(found, "X", sources=sources).data))
    assert book.sheetnames[-1] == "Sources"
    deck = pptx.Presentation(io.BytesIO(slides.build(found, "X", sources=sources).data))
    last = deck.slides[-1]
    assert (
        next(s for s in last.shapes if s.has_text_frame and s.text_frame.text).text_frame.text
        == "Sources"
    )


def test_f1_excel_is_offered_only_when_the_text_holds_a_table_or_a_chart() -> None:
    assert not excel.has_tables(blocks.read("Just words."))
    with pytest.raises(excel.NothingForExcel):
        excel.build(blocks.read("Just words."), "X")
    assert excel.has_tables(blocks.read(ANSWERS[1]))


def test_b13_excel_sheets_are_named_after_their_heading_frozen_and_filtered() -> None:
    text = (
        "## Costs\n\n|a|b|\n|-|-|\n|1|2|\n\n|c|d|\n|-|-|\n|3|4|\n\n## "
        + "X" * 40
        + "\n\n|e|\n|-|\n|5|"
    )
    book = openpyxl.load_workbook(io.BytesIO(excel.build(blocks.read(text), "X").data))
    assert book.sheetnames == ["Costs", "Costs (2)", "X" * 31]
    sheet = book["Costs"]
    assert sheet.freeze_panes == "A2" and sheet.auto_filter.ref == "A1:B2"


def test_b13_an_excel_chart_is_a_real_chart() -> None:
    parts = _parts(excel.build(blocks.read(ANSWERS[6]), "X").data)
    assert any(n.startswith("xl/charts/chart") for n in parts)


def test_r2_building_opens_no_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    import socket

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("a connection was opened")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    for answer in ANSWERS[:10]:
        found = blocks.read(answer)
        word.build(found, "X")
        slides.build(found, "X")
        if excel.has_tables(found):
            excel.build(found, "X")


def test_figures_line_up_on_the_right_of_a_word_table() -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    text = "| Supplier | Spend | Terms |\n|---|---|---|\n| Kestrel | €184,200 | 60 days |"
    data = word.build(blocks.read(text), "Costs")
    row = Document(io.BytesIO(data)).tables[0].rows[1].cells
    assert [c.paragraphs[0].alignment for c in row] == [None, WD_ALIGN_PARAGRAPH.RIGHT, None]
