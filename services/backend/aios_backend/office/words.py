"""The few words AIOS adds to a file itself, in English and Italian (build details: Languages)."""

import re
from datetime import datetime

_WORDS = {
    "en": {
        "sources": "Sources",
        "picture": "Picture left out",
        "chart": "Chart",
        "table": "Table",
        "continued": "continued",
        "notes": "Notes",
        "page": "Page",
        "slides": "slides",
        "for": "For",
    },
    "it": {
        "sources": "Fonti",
        "picture": "Immagine non inclusa",
        "chart": "Grafico",
        "table": "Tabella",
        "continued": "continua",
        "notes": "Note",
        "page": "Pagina",
        "slides": "diapositive",
        "for": "Per",
    },
}

_MONTHS = {
    "en": (
        "January February March April May June July August September October November December"
    ).split(),
    "it": (
        "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre "
        "dicembre"
    ).split(),
}


def word(key: str, language: str | None) -> str:
    return _WORDS.get((language or "en")[:2].lower(), _WORDS["en"])[key]


def date(when: datetime, language: str | None) -> str:
    """A date as the title line writes it (D9): "14 December 2026", "14 dicembre 2026"."""
    months = _MONTHS.get((language or "en")[:2].lower(), _MONTHS["en"])
    return f"{when.day} {months[when.month - 1]} {when.year}"


def title_line(audience: str | None, when: datetime | None, language: str | None) -> str | None:
    """The line under a document's title (D9): who it is for and the date."""
    parts = []
    if audience:
        who = re.sub(r"^(?:for|per)\s+", "", audience, flags=re.IGNORECASE)
        parts.append(f"{word('for', language)} {who}")  # "For the board", as in the view
    if when is not None:
        parts.append(date(when, language))
    return " \u00b7 ".join(parts) or None
