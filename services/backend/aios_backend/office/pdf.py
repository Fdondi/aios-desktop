"""Clean properties for a PDF (B5, R11, T6). The desktop app prints the document view to PDF;
that PDF names the browser and the system as its creator and producer. pypdf replaces both with
the title, the date and the AIOS mark, drops any XMP metadata, and keeps the bookmarks."""

import io
from datetime import UTC, datetime

from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

from aios_backend.office.props import MADE_BY, MARK


class NotAPdf(ValueError):
    pass


def _date(when: datetime) -> str:
    return when.astimezone(UTC).strftime("D:%Y%m%d%H%M%SZ")


def clean(data: bytes, title: str, when: datetime | None = None) -> bytes:
    if not data.startswith(b"%PDF-"):
        raise NotAPdf()
    try:
        reader = PdfReader(io.BytesIO(data))
        writer = PdfWriter(clone_from=reader)
    except Exception as exc:  # pypdf raises many kinds for a broken file
        raise NotAPdf() from exc
    date = _date(when or datetime.now(UTC))
    root = writer._root_object
    if "/Metadata" in root:
        del root[NameObject("/Metadata")]
    writer._info = None  # a fresh Info dictionary, nothing carried over
    writer.add_metadata(
        {
            "/Title": title,
            "/Creator": MADE_BY,
            "/Producer": MADE_BY,
            "/Subject": MARK,
            "/Keywords": "AI-generated",
            "/CreationDate": date,
            "/ModDate": date,
        }
    )
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
