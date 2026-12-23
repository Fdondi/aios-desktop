"""The one reader (B3): Markdown to blocks, set like the window's reader (react-markdown with
remark-gfm): CommonMark with tables and strikethrough. HTML is dropped, as the window drops it
(C10), and no picture is taken in: AIOS shows none from outside, so a picture becomes a marked
gap (C4). A ```chart block is read as the window reads it (Chart.tsx), or kept as code when it is
not one AIOS can draw. Every builder works from these blocks, so each file type holds the same
words in the same order (T3)."""

import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from markdown_it import MarkdownIt
from markdown_it.token import Token

# The same limits as the window's chart (Chart.tsx parseChart).
MAX_POINTS = 40
MAX_SERIES = 6


@dataclass(frozen=True)
class Run:
    """A piece of text with one look. ``href`` is a link's address (C5); ``picture`` marks the
    place of a picture that was left out (C4), its text is the picture's description."""

    text: str
    bold: bool = False
    italic: bool = False
    strike: bool = False
    code: bool = False
    href: str | None = None
    picture: bool = False


@dataclass
class Heading:
    level: int
    runs: list[Run]


@dataclass
class Paragraph:
    runs: list[Run]


@dataclass
class Item:
    """One point of a list: its paragraphs, then any list inside it."""

    paragraphs: list[list[Run]] = field(default_factory=list)
    children: list["ListBlock"] = field(default_factory=list)


@dataclass
class ListBlock:
    ordered: bool
    start: int
    items: list[Item]


@dataclass
class Table:
    header: list[list[Run]]
    rows: list[list[list[Run]]]


@dataclass
class Code:
    language: str
    text: str


@dataclass
class Chart:
    """A chart the window draws: type bar, line or pie, labels and series of numbers."""

    type: str
    title: str | None
    labels: list[str]
    series: list[tuple[str | None, list[float]]]


@dataclass
class Quote:
    blocks: list["Block"]


@dataclass
class Rule:
    pass


Block = Heading | Paragraph | ListBlock | Table | Code | Chart | Quote | Rule


@dataclass(frozen=True)
class Source:
    """A library document or a web page the text was written from (F12, B12): taken from
    message_sources and web_searches by code, never from the model."""

    title: str
    place: str | None = None  # "page 12"
    url: str | None = None


# html on, so HTML becomes its own tokens and is dropped below rather than shown as text.
_MD = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])


def parse_chart(text: str) -> Chart | None:
    """The chart in a block, or None when the window would not draw it (then it stays code)."""
    try:
        raw = json.loads(text)
    except ValueError:
        return None
    if not isinstance(raw, dict):
        return None
    kind = raw.get("type")
    labels, series = raw.get("labels"), raw.get("series")
    if kind not in ("bar", "line", "pie") or not isinstance(labels, list) or not labels:
        return None
    if not isinstance(series, list) or not series:
        return None
    names = [str(label)[:40] for label in labels[:MAX_POINTS]]
    out: list[tuple[str | None, list[float]]] = []
    for one in series[:MAX_SERIES]:
        if not isinstance(one, dict):
            return None
        values = one.get("values")
        if not isinstance(values, list):
            return None
        numbers: list[float] = []
        for i in range(len(names)):
            value = values[i] if i < len(values) else None
            if isinstance(value, bool) or not isinstance(value, int | float | str):
                return None
            try:
                number = float(value)
            except ValueError:
                return None
            if number != number or number in (float("inf"), float("-inf")):
                return None
            numbers.append(number)
        name = one.get("name")
        out.append((name[:40] if isinstance(name, str) else None, numbers))
    title = raw.get("title")
    return Chart(kind, title[:80] if isinstance(title, str) else None, names, out)


def _runs(token: Token | None) -> list[Run]:
    """The runs of an inline token. HTML is dropped; a picture leaves a marked gap."""
    if token is None or not token.children:
        return [Run(token.content)] if token is not None and token.content else []
    out: list[Run] = []
    bold = italic = strike = 0
    href: list[str | None] = []
    for child in token.children:
        kind = child.type
        if kind == "strong_open":
            bold += 1
        elif kind == "strong_close":
            bold -= 1
        elif kind == "em_open":
            italic += 1
        elif kind == "em_close":
            italic -= 1
        elif kind == "s_open":
            strike += 1
        elif kind == "s_close":
            strike -= 1
        elif kind == "link_open":
            href.append(str(child.attrs.get("href") or "") or None)
        elif kind == "link_close":
            if href:
                href.pop()
        elif kind == "text":
            if child.content:
                out.append(
                    Run(
                        child.content,
                        bold=bold > 0,
                        italic=italic > 0,
                        strike=strike > 0,
                        href=href[-1] if href else None,
                    )
                )
        elif kind == "code_inline":
            out.append(Run(child.content, code=True, href=href[-1] if href else None))
        elif kind in ("softbreak", "hardbreak"):
            out.append(Run("\n" if kind == "hardbreak" else " "))
        elif kind == "image":
            alt = "".join(c.content for c in child.children or []) or child.content
            out.append(Run(alt.strip(), picture=True))
        # html_inline and anything else: dropped, as in the window
    return _merge(out)


def _merge(runs: list[Run]) -> list[Run]:
    out: list[Run] = []
    for run in runs:
        if out and not run.picture and not out[-1].picture:
            last = out[-1]
            if (last.bold, last.italic, last.strike, last.code, last.href) == (
                run.bold,
                run.italic,
                run.strike,
                run.code,
                run.href,
            ):
                out[-1] = Run(
                    last.text + run.text,
                    last.bold,
                    last.italic,
                    last.strike,
                    last.code,
                    last.href,
                )
                continue
        out.append(run)
    return out


class _Reader:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.i = 0

    def blocks(self, until: str | None = None) -> list[Block]:
        out: list[Block] = []
        while self.i < len(self.tokens):
            token = self.tokens[self.i]
            if until is not None and token.type == until:
                self.i += 1
                return out
            block = self.block(token)
            if block is not None:
                out.append(block)
        return out

    def block(self, token: Token) -> Block | None:
        kind = token.type
        if kind == "heading_open":
            inline = self.tokens[self.i + 1]
            self.i += 3
            return Heading(int(token.tag[1]), _runs(inline))
        if kind == "paragraph_open":
            inline = self.tokens[self.i + 1]
            self.i += 3
            runs = _runs(inline)
            return Paragraph(runs) if runs else None
        if kind in ("bullet_list_open", "ordered_list_open"):
            return self.list_block(token)
        if kind == "table_open":
            return self.table()
        if kind in ("fence", "code_block"):
            self.i += 1
            language = (token.info or "").strip().split(" ")[0].lower()
            if language == "chart":
                chart = parse_chart(token.content)
                if chart is not None:
                    return chart
            return Code(language, token.content.rstrip("\n"))
        if kind == "blockquote_open":
            self.i += 1
            return Quote(self.blocks(until="blockquote_close"))
        if kind == "hr":
            self.i += 1
            return Rule()
        self.i += 1  # html_block and anything else: dropped, as in the window
        return None

    def list_block(self, token: Token) -> ListBlock:
        close = token.type.replace("_open", "_close")
        start = int(token.attrs.get("start") or 1) if token.type == "ordered_list_open" else 1
        block = ListBlock(token.type == "ordered_list_open", start, [])
        self.i += 1
        while self.i < len(self.tokens) and self.tokens[self.i].type != close:
            if self.tokens[self.i].type != "list_item_open":
                self.i += 1
                continue
            self.i += 1
            item = Item()
            for inner in self.blocks(until="list_item_close"):
                if isinstance(inner, Paragraph):
                    item.paragraphs.append(inner.runs)
                elif isinstance(inner, ListBlock):
                    item.children.append(inner)
                else:
                    item.paragraphs.append(_plain_runs(inner))
            block.items.append(item)
        self.i += 1
        return block

    def table(self) -> Table:
        header: list[list[Run]] = []
        rows: list[list[list[Run]]] = []
        row: list[list[Run]] | None = None
        in_head = False
        self.i += 1
        while self.i < len(self.tokens) and self.tokens[self.i].type != "table_close":
            token = self.tokens[self.i]
            if token.type == "thead_open":
                in_head = True
            elif token.type == "thead_close":
                in_head = False
            elif token.type == "tr_open":
                row = []
            elif token.type == "tr_close" and row is not None:
                if in_head:
                    header = row
                else:
                    rows.append(row)
                row = None
            elif token.type == "inline" and row is not None:
                row.append(_runs(token))
            self.i += 1
        self.i += 1
        width = max([len(header), *(len(r) for r in rows)] or [0])
        header = header + [[] for _ in range(width - len(header))]
        rows = [r + [[] for _ in range(width - len(r))] for r in rows]
        return Table(header, rows)


def _plain_runs(block: Block) -> list[Run]:
    return [Run(" ".join(block_words(block)))]


def read(markdown: str) -> list[Block]:
    """The blocks of a text, in order."""
    return _Reader(_MD.parse(markdown or "")).blocks()


# ----------------------------------------------------------------------------- words (T3)
def runs_text(runs: list[Run]) -> str:
    return "".join(run.text for run in runs if not run.picture)


def block_words(block: Block) -> list[str]:
    """The words of a block as the window shows them, in order (pictures are not shown)."""
    if isinstance(block, Heading | Paragraph):
        return runs_text(block.runs).split()
    if isinstance(block, ListBlock):
        out: list[str] = []
        for item in block.items:
            for paragraph in item.paragraphs:
                out += runs_text(paragraph).split()
            for child in item.children:
                out += block_words(child)
        return out
    if isinstance(block, Table):
        out = []
        for cells in [block.header, *block.rows]:
            for cell in cells:
                out += runs_text(cell).split()
        return out
    if isinstance(block, Code):
        return block.text.split()
    if isinstance(block, Chart):
        return (block.title or "").split()
    if isinstance(block, Quote):
        return [word for inner in block.blocks for word in block_words(inner)]
    return []


def words(blocks: list[Block]) -> list[str]:
    return [word for block in blocks for word in block_words(block)]


def pictures(blocks: list[Block]) -> int:
    """How many pictures were left out (C4, F13)."""

    def count(runs: list[Run]) -> int:
        return sum(1 for run in runs if run.picture)

    total = 0
    for block in blocks:
        if isinstance(block, Heading | Paragraph):
            total += count(block.runs)
        elif isinstance(block, ListBlock):
            for item in block.items:
                total += sum(count(p) for p in item.paragraphs)
                total += pictures(list(item.children))
        elif isinstance(block, Table):
            total += sum(count(cell) for row in [block.header, *block.rows] for cell in row)
        elif isinstance(block, Quote):
            total += pictures(block.blocks)
    return total


def tables(blocks: list[Block]) -> list[tuple[str | None, Table]]:
    """Every table, with the heading it stands under (for Excel sheet names)."""
    out: list[tuple[str | None, Table]] = []
    heading: str | None = None
    for block in blocks:
        if isinstance(block, Heading):
            heading = runs_text(block.runs).strip() or heading
        elif isinstance(block, Table):
            out.append((heading, block))
        elif isinstance(block, Quote):
            out += [(heading, table) for _, table in tables(block.blocks)]
    return out


def charts(blocks: list[Block]) -> list[Chart]:
    return [block for block in blocks if isinstance(block, Chart)]


def first_heading(blocks: list[Block]) -> str | None:
    for block in blocks:
        if isinstance(block, Heading):
            text = runs_text(block.runs).strip()
            if text:
                return text
    return None


# ----------------------------------------------------------------------------- direction (C7)
_RTL = frozenset(("R", "AL"))


def right_to_left(text: str) -> bool:
    """Text that runs right to left: its first letter with a strong direction is Arabic, Hebrew
    or Urdu (the rule a reader uses for a paragraph)."""
    for char in text:
        direction = unicodedata.bidirectional(char)
        if direction in _RTL:
            return True
        if direction == "L":
            return False
    return False


def clickable(href: str | None) -> bool:
    """Only web and email links stay clickable in a file (C5)."""
    return bool(href) and re.match(r"(?i)^(https?://|mailto:)", href or "") is not None


def link_text(run: Run) -> str:
    """A link written as its text with the address beside it, so no link hides where it goes."""
    if not run.href or run.text.strip() == run.href.strip():
        return run.text
    address = run.href[7:] if run.href.lower().startswith("mailto:") else run.href
    if run.text.strip() == address.strip():
        return run.text
    return f"{run.text} ({address})"


def as_dict(block: Block) -> dict[str, Any]:
    """For tests and the document view: a block as plain data."""
    return {"kind": type(block).__name__.lower(), "words": block_words(block)}
