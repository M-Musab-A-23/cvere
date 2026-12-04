"""Text and hyperlink extraction from a CV PDF."""

from __future__ import annotations

import pdfplumber

from .pixels import PixelCheck
from .text import (
    MAX_PAGES,
    Annotation,
    Document,
    Line,
    Word,
    assemble,
    clean_text,
    detect_gutter,
    group_lines,
    merge_hyphenated,
    order_lines,
    strip_repeated_margins,
)


def _anchor_text(page, hyperlink: dict) -> str:
    """The text a PDF hyperlink was drawn over, when the viewer can show it."""
    try:
        box = (hyperlink["x0"], hyperlink["top"], hyperlink["x1"], hyperlink["bottom"])
        return clean_text(page.crop(box).extract_text() or "")
    except Exception:  # a malformed rectangle must not lose the link itself
        return ""


def _glued_score(words: list[dict]) -> int:
    """How many words look like several words joined by a too-wide x_tolerance."""
    return sum(
        1 for word in words if len(word.get("text", "")) >= 25 and word.get("text", "").isalpha()
    )


def _extract_words(page) -> list[dict]:
    """Read words with a gap tolerance that keeps real spaces.

    pdfplumber's default (3pt) merges adjacent words in CVs that use a small font or tight
    kerning, producing text like "ComputerScienceundergraduate". A 2pt tolerance fixes most
    of them; for unusually small fonts we also try 1pt and keep whichever joins fewer words.
    """
    attributes = ["fontname", "size", "non_stroking_color", "stroking_color"]
    default = page.extract_words(x_tolerance=2.0, extra_attrs=attributes)
    tighter = page.extract_words(x_tolerance=1.0, extra_attrs=attributes)
    if _glued_score(tighter) < _glued_score(default):
        return tighter
    return default


def extract_document(pdf_path: str, allow_ocr: bool = True) -> Document:
    """Read the CV into reading-order text, with page, column and offset provenance.

    A Word (.docx) file is recognised by its zip signature and read by `docx_extract`, which
    returns the same Document, so everything after extraction has one code path.
    """
    with open(pdf_path, "rb") as handle:
        signature = handle.read(4)
    if signature == b"PK\x03\x04":
        from .docx_extract import extract_docx

        return extract_docx(pdf_path)
    pages: list[list[Line]] = []
    heights: list[float] = []
    widths: list[float] = []
    annotations: list[Annotation] = []
    columns = 1
    page_rects: dict[int, list[dict]] = {}
    page_images: dict[int, list[dict]] = {}
    page_sizes: dict[int, tuple[float, float]] = {}
    extra_texts: list[dict] = []

    with pdfplumber.open(pdf_path) as pdf, PixelCheck(pdf_path) as pixels:
        if len(pdf.pages) > MAX_PAGES:
            raise ValueError(f"CV must be {MAX_PAGES} pages or fewer")

        # Metadata as a separate (non-body) source.
        meta = getattr(pdf, "metadata", None) or {}
        if isinstance(meta, dict) and meta:
            parts = [f"{k}: {v}" for k, v in meta.items() if v is not None]
            if parts:
                extra_texts.append(
                    {"source": "metadata", "text": "\n".join(parts), "page": 1, "bbox": None}
                )

        for number, page in enumerate(pdf.pages, 1):
            height = float(page.height)
            width = float(page.width)
            words = [Word.from_pdfplumber(item) for item in _extract_words(page)]
            page_images[number] = list(page.images or [])
            words = pixels.mark(number, words, width, height, page_images[number])
            pages.append(group_lines(words, number, height))
            heights.append(height)
            widths.append(width)
            page_sizes[number] = (width, height)
            page_rects[number] = list(page.rects or [])
            for hyperlink in page.hyperlinks:
                uri = hyperlink.get("uri")
                if not uri:
                    continue
                anchor = _anchor_text(page, hyperlink)
                bbox = (
                    float(hyperlink.get("x0", 0)),
                    float(hyperlink.get("top", 0)),
                    float(hyperlink.get("x1", 0)),
                    float(hyperlink.get("bottom", 0)),
                )
                annotations.append(
                    Annotation(
                        uri=str(uri),
                        anchor=anchor,
                        page=number,
                        bbox=bbox,
                    )
                )
                extra_texts.append(
                    {
                        "source": "link_annotation",
                        "text": f"{anchor} {uri}".strip(),
                        "page": number,
                        "bbox": bbox,
                    }
                )
            for annot in page.annots or []:
                if not isinstance(annot, dict):
                    continue
                pieces = []
                for key in ("title", "contents", "alt", "T", "V", "TU"):
                    val = annot.get(key)
                    if val is not None:
                        pieces.append(str(val))
                if pieces:
                    extra_texts.append(
                        {
                            "source": "form_field",
                            "text": " ".join(pieces),
                            "page": number,
                            "bbox": (
                                float(annot.get("x0", 0)),
                                float(annot.get("top", 0)),
                                float(annot.get("x1", 0)),
                                float(annot.get("bottom", 0)),
                            ),
                        }
                    )

    used_ocr = False
    if allow_ocr and not any(line.text.strip() for page_lines in pages for line in page_lines):
        # A scanned CV: no text layer. Read the page images when an OCR engine is installed.
        from . import ocr

        if ocr.available():
            scanned = ocr.ocr_pages(pdf_path)
            if scanned:
                used_ocr = True
                pages = [
                    group_lines(words, number, height, visual_rtl=False)
                    for number, _, height, words in scanned
                ]
                heights = [height for _, _, height, _ in scanned]
                widths = [width for _, width, _, _ in scanned]
                page_sizes = {number: (width, height) for number, width, height, _ in scanned}
                # The page image is the text here, so "text covered by an image" means nothing.
                page_rects, page_images = {}, {}

    pages, removed = strip_repeated_margins(pages, heights)
    ordered_pages = []
    for page_lines, width in zip(pages, widths, strict=True):
        gutter = detect_gutter(page_lines, width)
        if gutter is not None:
            columns = max(columns, 2)
        ordered_pages.append(order_lines(page_lines, gutter))
    ordered = [line for page_lines in ordered_pages for line in merge_hyphenated(page_lines)]
    text, positioned = assemble(ordered)
    if not text.strip():
        raise ValueError("No extractable text")
    return Document(
        text=text,
        lines=positioned,
        pages=len(pages),
        columns=columns,
        annotations=annotations,
        removed=removed,
        rects=page_rects,
        images=page_images,
        page_sizes=page_sizes,
        metadata=meta if isinstance(meta, dict) else {},
        extra_texts=extra_texts,
        ocr=used_ocr,
    )


def extract_text_and_links(pdf_path: str, allow_ocr: bool = True) -> tuple[str, list[str]]:
    """Return the page text joined with blank lines, and the URIs found in link annotations."""
    document = extract_document(pdf_path, allow_ocr=allow_ocr)
    return document.text, [annotation.uri for annotation in document.annotations]


def extract_text(pdf_path: str) -> str:
    return extract_text_and_links(pdf_path)[0]
