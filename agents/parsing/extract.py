"""Text and hyperlink extraction from a CV PDF."""

import pdfplumber


def extract_text_and_links(pdf_path: str) -> tuple[str, list[str]]:
    """Return the page text joined with blank lines, and the URIs found in link annotations."""
    pages: list[str] = []
    uris: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
            for hyperlink in page.hyperlinks:
                uri = hyperlink.get("uri")
                if uri:
                    uris.append(uri)
    text = "\n\n".join(p for p in pages if p.strip()).strip()
    if not text:
        raise ValueError("No extractable text")
    return text, uris


def extract_text(pdf_path: str) -> str:
    return extract_text_and_links(pdf_path)[0]
