"""Refuse uploaded PDFs that carry active content (OWASP A03 Injection, A08 Integrity).

A CV is opened by recruiters in their browser's PDF viewer, so a file that runs JavaScript,
launches a program or carries another file inside it is refused before it is stored. Two checks
look for the same things:

1. The structure, through pdfminer (the parser under pdfplumber): every object in the file,
   compressed object streams included, is walked for JavaScript (/JS, /JavaScript, an action of
   type /JavaScript), launch actions (/Launch), embedded files (/EmbeddedFile(s), a file
   specification with /EF) and the other action types that open or bring in outside content.
   The page count is read here too.
2. The raw bytes outside stream data, with the #xx escapes of PDF names decoded, for the same
   names. This covers a file the structural parser cannot read but a lenient viewer still might.
"""

import io
import re

from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfparser import PDFParser
from pdfminer.pdftypes import PDFObjRef, PDFStream
from pdfminer.psparser import PSLiteral

MAX_PAGES = 30

# Keys whose presence means JavaScript or an embedded file.
FORBIDDEN_KEYS = {
    "JS": "JavaScript",
    "JavaScript": "JavaScript",
    "EmbeddedFiles": "an embedded file",
    "EmbeddedFile": "an embedded file",
    "EF": "an embedded file",
    "RichMedia": "embedded media",
}
# Values of /S (action type) and /Type that are refused.
FORBIDDEN_ACTIONS = {
    "JavaScript": "JavaScript",
    "Launch": "a launch action",
    "GoToE": "an embedded file",
    "ImportData": "an import action",
    "EmbeddedFile": "an embedded file",
    "RichMedia": "embedded media",
}
RAW_NAMES = re.compile(
    rb"/(JavaScript|JS|Launch|EmbeddedFiles?|GoToE|ImportData|RichMedia)(?![A-Za-z0-9])"
)
_NAME_ESCAPE = re.compile(rb"/[^\s/<>\[\]()%{}]*#[0-9A-Fa-f]{2}[^\s/<>\[\]()%{}]*")


class UnsafePdf(ValueError):
    """The upload is refused; the message is safe to show the candidate."""


def _name(value) -> str | None:
    if isinstance(value, PSLiteral):
        name = value.name
        return name.decode("latin-1") if isinstance(name, bytes) else str(name)
    return None


def _check(value, depth: int = 0) -> str | None:
    """What is forbidden in this object (not following references, since every object is
    visited on its own), or None."""
    if depth > 50:
        return None
    if isinstance(value, PDFStream):
        return _check(value.attrs, depth + 1)
    if isinstance(value, dict):
        for key, item in value.items():
            key = key.decode("latin-1") if isinstance(key, bytes) else str(key)
            if key in FORBIDDEN_KEYS:
                return FORBIDDEN_KEYS[key]
            if key in ("S", "Type", "Subtype") and _name(item) in FORBIDDEN_ACTIONS:
                return FORBIDDEN_ACTIONS[_name(item)]
            if not isinstance(item, PDFObjRef) and (found := _check(item, depth + 1)):
                return found
        return None
    if isinstance(value, list | tuple):
        for item in value:
            if not isinstance(item, PDFObjRef) and (found := _check(item, depth + 1)):
                return found
    return None


def _decode_names(data: bytes) -> bytes:
    """The bytes with every #xx escape inside a PDF name replaced by the byte it stands for."""

    def decode(match: re.Match) -> bytes:
        return re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), match[0])

    return _NAME_ESCAPE.sub(decode, data)


_STREAM_DATA = re.compile(rb"stream\r?\n.*?endstream", re.S)


def raw_findings(data: bytes) -> str | None:
    """The same names in the file's own syntax. Stream contents are left out: compressed data
    would match a short name such as /JS by chance, and the structural check reads the object
    streams."""
    match = RAW_NAMES.search(_decode_names(_STREAM_DATA.sub(b"stream endstream", data)))
    if match is None:
        return None
    name = match.group(1).decode()
    return FORBIDDEN_KEYS.get(name) or FORBIDDEN_ACTIONS.get(name)


def structure_findings(data: bytes) -> tuple[str | None, int | None]:
    """(what is forbidden or None, the page count or None when unknown). A file pdfminer cannot
    read gives (None, None); the raw check and the text extraction deal with it."""
    try:
        document = PDFDocument(PDFParser(io.BytesIO(data)))
    except Exception:
        return None, None
    seen: set[int] = set()
    for xref in document.xrefs:
        for objid in xref.get_objids():
            if objid in seen:
                continue
            seen.add(objid)
            try:
                found = _check(document.getobj(objid))
            except Exception:  # a damaged object is skipped; the rest are still checked
                continue
            if found:
                return found, None
    # The catalogue too, in case it is not in the cross-reference table.
    if found := _check(document.catalog):
        return found, None
    try:
        pages = 0
        for _ in PDFPage.create_pages(document):
            pages += 1
            if pages > MAX_PAGES:
                break
    except Exception:
        return None, None
    return None, pages


def check_pdf(data: bytes) -> None:
    """Raise UnsafePdf when the upload must be refused."""
    found, pages = structure_findings(data)
    found = found or raw_findings(data)
    if found:
        raise UnsafePdf(f"CV must not contain {found}. Save it again as a plain PDF and re-upload")
    if pages is not None and pages > MAX_PAGES:
        raise UnsafePdf(f"CV must be {MAX_PAGES} pages or fewer")
