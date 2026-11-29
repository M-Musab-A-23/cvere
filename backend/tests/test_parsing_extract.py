"""The deterministic text layer: columns, margins, hyphenation and provenance."""

import pytest

from agents.parsing.extract import extract_document, extract_text, extract_text_and_links
from agents.parsing.text import clean_text

from .parsing_pdfs import single_page, write_pdf


def two_column_pdf(path):
    pages = []
    for _ in range(2):
        items = [(10, 8, "Jane Doe - Curriculum Vitae")]
        items += [(10, 32, "EDUCATION"), (110, 32, "EXPERIENCE")]
        for index in range(8):
            items.append((10, 42 + index * 6, f"Left line {index} about coursework"))
            items.append((110, 40 + index * 7, f"Right line {index} about employment"))
        items.append((10, 280, "Page 1 of 2"))
        pages.append(items)
    return write_pdf(path, pages)


def test_two_column_page_is_read_left_then_right(tmp_path):
    document = extract_document(two_column_pdf(tmp_path / "cv.pdf"))
    assert document.columns == 2
    text = document.text
    left = [text.index(f"Left line {index}") for index in range(8)]
    right = [text.index(f"Right line {index}") for index in range(8)]
    assert left == sorted(left) and right == sorted(right)
    assert max(left) < min(right)
    assert text.index("EDUCATION") < text.index("Left line 0")
    assert text.index("EXPERIENCE") < text.index("Right line 0")


def test_repeated_header_and_page_numbers_are_dropped(tmp_path):
    document = extract_document(two_column_pdf(tmp_path / "cv.pdf"))
    assert document.text.count("Jane Doe - Curriculum Vitae") == 1
    assert "Page 1 of 2" not in document.text
    assert "Page 2 of 2" not in document.text
    assert document.removed


def test_single_column_with_dates_is_not_split(tmp_path):
    path = single_page(
        tmp_path / "cv.pdf",
        [
            "Jane Doe",
            "Education: BSc Computer Science, NUST",
            "2019 - 2023",
            "Experience: Software Engineer, Acme",
            "2023 - 2025",
        ],
    )
    document = extract_document(path)
    assert document.columns == 1
    assert "2019 - 2023" in document.text


def test_hyphenated_line_break_is_repaired(tmp_path):
    path = single_page(
        tmp_path / "cv.pdf",
        ["Jane Doe", "Worked on evidence-", "based verifica-", "tion"],
    )
    document = extract_document(path)
    assert "evidencebased verification" in document.text
    assert "evidence-" not in document.text


def test_annotation_keeps_anchor_and_page(tmp_path):
    path = single_page(tmp_path / "cv.pdf", ["Jane Doe"], link="https://janedoe.dev")
    document = extract_document(path)
    assert len(document.annotations) == 1
    assert document.annotations[0].uri == "https://janedoe.dev"
    assert document.annotations[0].anchor == "Portfolio"
    assert document.annotations[0].page == 1


def test_every_line_offset_points_back_at_the_text(tmp_path):
    document = extract_document(two_column_pdf(tmp_path / "cv.pdf"))
    for line in document.lines:
        assert document.text[line.char_start :].startswith(line.text)


def test_page_of_maps_offsets_to_pages(tmp_path):
    path = write_pdf(
        tmp_path / "two.pdf",
        [[(10, 40, "First page text")], [(10, 40, "Second page text")]],
    )
    document = extract_document(path)
    assert document.pages == 2
    assert document.page_of(0) == 1
    assert document.page_of(len(document.text) - 1) == 2
    page, index = document.locate("Second page text")
    assert page == 2
    assert document.text[index:].startswith("Second page text")


def test_clean_text_repairs_ligatures_and_invisible_characters():
    assert clean_text("Aisha Rahm\u00e1n \ufb01le") == "Aisha Rahm\u00e1n file"
    assert clean_text("soft\u00adhyphen") == "softhyphen"
    assert clean_text("two\u00a0spaces   here") == "two spaces here"


def test_extract_text_and_links_keeps_the_old_signature(tmp_path):
    path = single_page(tmp_path / "cv.pdf", ["Jane Doe"], link="https://behance.net/jane")
    text, uris = extract_text_and_links(path)
    assert "Jane Doe" in text
    assert uris == ["https://behance.net/jane"]
    assert extract_text(path) == text


def test_empty_pdf_is_rejected(tmp_path):
    from fpdf import FPDF

    blank = FPDF()
    blank.add_page()
    path = tmp_path / "blank.pdf"
    blank.output(str(path))
    with pytest.raises(ValueError, match="No extractable text"):
        extract_text(str(path))


def test_page_limit_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr("agents.parsing.extract.MAX_PAGES", 1)
    path = write_pdf(
        tmp_path / "cv.pdf",
        [[(10, 20, "Page one")], [(10, 20, "Page two")]],
    )
    with pytest.raises(ValueError, match="pages or fewer"):
        extract_document(path)
