"""Small PDF builders shared by the parsing tests. Coordinates are millimetres."""

from fpdf import FPDF


def write_pdf(path, pages: list[list[tuple]]) -> str:
    """One page per list; each item is (x, y, text) or (x, y, text, link)."""
    pdf = FPDF()
    pdf.set_auto_page_break(False)
    pdf.set_font("Helvetica", size=11)
    for items in pages:
        pdf.add_page()
        for item in items:
            x, y, text = item[:3]
            link = item[3] if len(item) > 3 else ""
            pdf.set_xy(x, y)
            pdf.cell(0, 6, text, link=link)
    pdf.output(str(path))
    return str(path)


def single_page(path, lines: list[str], link: str | None = None) -> str:
    items = [(10, 20 + 7 * index, line) for index, line in enumerate(lines)]
    if link:
        items.append((10, 20 + 7 * len(lines), "Portfolio", link))
    return write_pdf(path, [items])
