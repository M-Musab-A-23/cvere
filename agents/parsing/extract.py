"""Text and hyperlink extraction from a CV PDF."""

from __future__ import annotations

import pdfplumber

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


def extract_document(pdf_path: str) -> Document:
    """Read the PDF into reading-order text, with page, column and offset provenance."""
    pages: list[list[Line]] = []
    heights: list[float] = []
    widths: list[float] = []
    annotations: list[Annotation] = []
    columns = 1

    with pdfplumber.open(pdf_path) as pdf:
        if len(pdf.pages) > MAX_PAGES:
            raise ValueError(f"CV must be {MAX_PAGES} pages or fewer")
        for number, page in enumerate(pdf.pages, 1):
            height = float(page.height)
            words = [Word.from_pdfplumber(item) for item in page.extract_words()]
            pages.append(group_lines(words, number, height))
            heights.append(height)
            widths.append(float(page.width))
            for hyperlink in page.hyperlinks:
                uri = hyperlink.get("uri")
                if not uri:
                    continue
                annotations.append(
                    Annotation(
                        uri=str(uri),
                        anchor=_anchor_text(page, hyperlink),
                        page=number,
                    )
                )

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
    )


def extract_text_and_links(pdf_path: str) -> tuple[str, list[str]]:
    """Return the page text joined with blank lines, and the URIs found in link annotations."""
    document = extract_document(pdf_path)
    return document.text, [annotation.uri for annotation in document.annotations]


def extract_text(pdf_path: str) -> str:
    return extract_text_and_links(pdf_path)[0]
