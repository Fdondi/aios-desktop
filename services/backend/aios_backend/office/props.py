"""Clean properties (R11, T6): a file's properties hold its title, its date and that AIOS, an AI
system, made it (the machine-readable mark of section 08). No person's name, no computer name, no
folder path, and nothing the libraries' own templates carry ("python-docx", a 2013 date, their
author's name, a thumbnail, custom XML). Run on every Word, Excel and PowerPoint file AIOS builds,
as the last step, on the bytes: nothing is written to a folder."""

import io
import posixpath
import re
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from xml.sax.saxutils import escape

MADE_BY = "AIOS"
MARK = "Made with AIOS, an AI system."

_EMBEDDED = re.compile(r"^ppt/embeddings/[^/]+\.xlsx$")
_DROP = re.compile(r"^(docProps/thumbnail\.[a-z]+|docProps/custom\.xml|customXml/.*)$")

_CORE = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/'
    'core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/'
    'dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/'
    'XMLSchema-instance"><dc:title>{title}</dc:title><dc:creator>{made_by}</dc:creator>'
    "<cp:lastModifiedBy>{made_by}</cp:lastModifiedBy><dc:description>{mark}</dc:description>"
    "<cp:keywords>AI-generated</cp:keywords>"
    '<dcterms:created xsi:type="dcterms:W3CDTF">{date}</dcterms:created>'
    '<dcterms:modified xsi:type="dcterms:W3CDTF">{date}</dcterms:modified></cp:coreProperties>'
)
_APP = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
    "<Application>{made_by}</Application></Properties>"
)
_REL = re.compile(r"<Relationship\b[^>]*/>")
_OVERRIDE = re.compile(r"<Override\b[^>]*/>")
_TARGET = re.compile(r'Target="([^"]+)"')
_PART = re.compile(r'PartName="([^"]+)"')


def _rels_owner(rels_name: str) -> str:
    """The folder a .rels part's targets are relative to."""
    folder = posixpath.dirname(posixpath.dirname(rels_name))  # word/_rels/x.rels -> word
    return folder


def _rel_keeper(rels_name: str, dropped: set[str]) -> Callable[[re.Match[str]], str]:
    def keep(match: re.Match[str]) -> str:
        return match.group(0) if _keep_rel(rels_name, match.group(0), dropped) else ""

    return keep


def _keep_rel(rels_name: str, rel: str, dropped: set[str]) -> bool:
    if 'TargetMode="External"' in rel:
        return True
    target = _TARGET.search(rel)
    if not target:
        return True
    path = target.group(1)
    full = (
        path.lstrip("/")
        if path.startswith("/")
        else posixpath.normpath(posixpath.join(_rels_owner(rels_name), path))
    )
    return full not in dropped


def clean(data: bytes, title: str, when: datetime | None = None) -> bytes:
    """The same Office file with clean properties."""
    date = (when or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    source = zipfile.ZipFile(io.BytesIO(data))
    names = source.namelist()
    dropped = {name for name in names if _DROP.match(name)}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for name in names:
            if name in dropped or name.endswith("/"):
                continue
            body = source.read(name)
            if name == "docProps/core.xml":
                body = _CORE.format(
                    title=escape(title), made_by=MADE_BY, mark=escape(MARK), date=date
                ).encode()
            elif name == "docProps/app.xml":
                body = _APP.format(made_by=MADE_BY).encode()
            elif _EMBEDDED.match(name):
                body = clean(body, title, when)  # a chart's figures in PowerPoint (B13)
            elif name.endswith(".rels"):
                text = body.decode("utf-8")
                text = _REL.sub(_rel_keeper(name, dropped), text)
                body = text.encode("utf-8")
            elif name == "[Content_Types].xml":
                text = body.decode("utf-8")
                text = _OVERRIDE.sub(
                    lambda m: (
                        ""
                        if (p := _PART.search(m.group(0))) and p.group(1).lstrip("/") in dropped
                        else m.group(0)
                    ),
                    text,
                )
                body = text.encode("utf-8")
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(info, body)
        if "docProps/core.xml" not in names:
            raise ValueError("not an Office file")
    return out.getvalue()


def safe_file_name(title: str, extension: str) -> str:
    """The name offered in the save window (B14, C1): the title, cleaned for a file name."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", title or "")
    name = re.sub(r"\s+", " ", name).strip(" .")[:120].strip(" .")
    return f"{name or 'Document'}.{extension}"
