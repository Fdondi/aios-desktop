"""The Excel rule (D7, R9, B13, C2, C3): one function decides whether a cell is a number or text.

A figure becomes a number only when it can be read one way. "1,350.00" and "1.100,00" can; "1,100"
could be 1100 or 1.1, so it stays text exactly as written, and so does a code such as "00123". Text
that starts with =, +, - or @ is never a formula (a negative number stays a number). AIOS changes no
figure and adds no total of its own: the number is the figure as written, shown the way it was
written where Excel can (45% as a percentage, € 2500 with the euro sign).
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

MAX_DIGITS = 15  # Excel keeps 15 significant digits; a longer figure stays text

_CURRENCIES = "€$£¥"
_GROUPED_COMMA = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$")
_GROUPED_DOT = re.compile(r"^\d{1,3}(?:\.\d{3})+(?:,\d+)?$")
_PLAIN = re.compile(r"^\d+$")
_ONE_SEPARATOR = re.compile(r"^(\d+)([.,])(\d+)$")


@dataclass(frozen=True)
class Cell:
    """What goes into a workbook cell: a number with a display format, or text."""

    value: int | float | str
    number_format: str | None = None

    @property
    def is_text(self) -> bool:
        return isinstance(self.value, str)


def _text(raw: str) -> Cell:
    return Cell(raw)


def _decimals(body: str, decimal_mark: str | None) -> int:
    if decimal_mark is None or decimal_mark not in body:
        return 0
    return len(body.rsplit(decimal_mark, 1)[1])


def _body_number(body: str) -> tuple[Decimal, str | None] | None:
    """The value of the digits of a figure and its decimal mark, or None when it does not read
    one way."""
    if _PLAIN.match(body):
        if len(body) > 1 and body.startswith("0"):
            return None  # 00123: a code, not a figure
        return Decimal(body), None
    if _GROUPED_COMMA.match(body):
        # Two groups (1,234,567) or a decimal point after the group (1,350.00): one reading.
        if body.count(",") == 1 and "." not in body:
            return None  # 1,100: 1100 or 1.1
        return Decimal(body.replace(",", "")), "."
    if _GROUPED_DOT.match(body):
        if body.count(".") == 1 and "," not in body:
            return None  # 1.100: 1100 or 1.1
        return Decimal(body.replace(".", "").replace(",", ".")), ","
    single = _ONE_SEPARATOR.match(body)
    if single:
        whole, mark, part = single.groups()
        if len(part) == 3 and whole != "0":
            return None  # 1.100 or 1,100: a thousands separator or a decimal mark
        if len(whole) > 1 and whole.startswith("0"):
            return None
        return Decimal(f"{whole}.{part}"), mark
    return None


def cell(raw: str) -> Cell:
    """A cell from a figure as written. Text unless it reads one way as a number."""
    text = raw.strip()
    if not text:
        return Cell("")
    body = text
    negative = False
    currency = ""
    percent = False
    if body.startswith("-") or body.startswith("−"):
        negative = True
        body = body[1:].strip()
    if body and body[0] in _CURRENCIES:
        currency, body = body[0], body[1:].strip()
    elif body and body[-1] in _CURRENCIES:
        currency, body = body[-1], body[:-1].strip()
    if body.endswith("%") and not currency:
        percent, body = True, body[:-1].strip()
    if not body or not body[0].isdigit():
        return _text(raw)  # =SUM(...), +1, @name, words: text, never a formula
    if sum(ch.isdigit() for ch in body) > MAX_DIGITS:
        return _text(raw)
    read = _body_number(body)
    if read is None:
        return _text(raw)
    value, mark = read
    decimals = _decimals(body, mark)
    if negative:
        value = -value
    try:
        number: int | float = int(value) if decimals == 0 and not percent else float(value)
    except (InvalidOperation, ValueError, OverflowError):
        return _text(raw)
    places = "." + "0" * decimals if decimals else ""
    if percent:
        return Cell(float(value) / 100, f"0{places}%")
    if currency:
        return Cell(number, f'"{currency} "#,##0{places}')
    if _GROUPED_COMMA.match(body) or _GROUPED_DOT.match(body):
        return Cell(number, f"#,##0{places}")
    if decimals:
        return Cell(number, f"0{places}")
    return Cell(number)
