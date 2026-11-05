"""Upload hardening: crafted PDFs with JavaScript, embedded files or launch actions are refused,
long files are refused, and stored files get a random name and private permissions."""

import os
import stat
import zlib

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF

from backend.app import storage
from backend.app.config import settings
from backend.app.main import app
from backend.app.pdf_safety import MAX_PAGES, UnsafePdf, check_pdf

from .helpers import new_open_job
from .test_parsing import apply, make_pdf


def build_pdf(catalog_extra: str = "", objects: tuple = (), page_extra: str = "") -> bytes:
    """A small, valid PDF with a correct cross-reference table. Object 1 is the catalogue, 2 the
    page tree, 3 the page, 4 its content; `objects` are numbered from 5."""
    body = [
        f"<< /Type /Catalog /Pages 2 0 R {catalog_extra} >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        f"/Resources << >> {page_extra} >>",
        "<< /Length 0 >>\nstream\n\nendstream",
        *objects,
    ]
    out = bytearray(b"%PDF-1.7\n")
    offsets = []
    for number, text in enumerate(body, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{text}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(body) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(body) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def pages_pdf(count: int) -> bytes:
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    for number in range(count):
        pdf.add_page()
        pdf.cell(0, 8, f"Jane Doe, page {number + 1}")
    return bytes(pdf.output())


def object_stream_pdf() -> bytes:
    """JavaScript hidden in a compressed object stream, with no usable cross-reference table, so
    neither the raw check nor a reader that skips object streams would see it."""
    hidden = b"<< /S /JavaScript /JS (app.alert(1)) >>"
    header = b"5 0 "
    packed = zlib.compress(header + hidden)
    return (
        b"%PDF-1.7\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R /OpenAction 5 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>\nendobj\n"
        b"6 0 obj\n<< /Type /ObjStm /N 1 /First "
        + str(len(header)).encode()
        + b" /Filter /FlateDecode /Length "
        + str(len(packed)).encode()
        + b" >>\nstream\n"
        + packed
        + b"\nendstream\nendobj\n"
        b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
    )


CRAFTED = {
    "open action with JavaScript": build_pdf(
        "/OpenAction << /S /JavaScript /JS (app.alert('hi')) >>"
    ),
    "document-level JavaScript": build_pdf(
        "/Names << /JavaScript << /Names [(x) 5 0 R] >> >>",
        ("<< /S /JavaScript /JS (this.print()) >>",),
    ),
    "JavaScript in a page's additional actions": build_pdf(
        page_extra="/AA << /O << /S /JavaScript /JS 5 0 R >> >>",
        objects=("<< /Length 8 >>\nstream\napp.beep\nendstream",),
    ),
    "embedded file": build_pdf(
        "/Names << /EmbeddedFiles << /Names [(payload.exe) 5 0 R] >> >>",
        (
            "<< /Type /Filespec /F (payload.exe) /EF << /F 6 0 R >> >>",
            "<< /Type /EmbeddedFile /Length 2 >>\nstream\nMZ\nendstream",
        ),
    ),
    "file attachment annotation": build_pdf(
        page_extra="/Annots [5 0 R]",
        objects=(
            "<< /Type /Annot /Subtype /FileAttachment /Rect [0 0 10 10] /FS 6 0 R >>",
            "<< /Type /Filespec /F (a.txt) /EF << /F 7 0 R >> >>",
            "<< /Type /EmbeddedFile /Length 1 >>\nstream\na\nendstream",
        ),
    ),
    "launch action in a link": build_pdf(
        page_extra="/Annots [5 0 R]",
        objects=(
            "<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] "
            "/A << /S /Launch /F (cmd.exe) /Win << /F (cmd.exe) >> >> >>",
        ),
    ),
    "launch action as the open action": build_pdf("/OpenAction << /S /Launch /F (calc) >>"),
    "name written with #xx escapes": build_pdf(
        "/OpenAction << /S /J#61va#53cript /J#53 (app.alert(1)) >>"
    ),
    "JavaScript in an object stream": object_stream_pdf(),
    "not parseable but carries JavaScript": b"%PDF-1.4 garbage /OpenAction << /S /JavaScript >>",
}


@pytest.mark.parametrize("data", CRAFTED.values(), ids=CRAFTED.keys())
def test_active_content_is_refused(data):
    with pytest.raises(UnsafePdf):
        check_pdf(data)


def test_plain_pdfs_and_a_link_to_a_website_pass(tmp_path):
    check_pdf(build_pdf())
    check_pdf(open(make_pdf(tmp_path / "cv.pdf", link="https://github.com/janedoe"), "rb").read())
    check_pdf(
        build_pdf(
            page_extra="/Annots [5 0 R]",
            objects=(
                "<< /Type /Annot /Subtype /Link /Rect [0 0 1 1] "
                "/A << /S /URI /URI (https://example.org) >> >>",
            ),
        )
    )


def test_the_word_javascript_in_the_text_is_fine():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.cell(0, 8, "Skills: JavaScript, TypeScript, /JS tooling, Launch planning")
    check_pdf(bytes(pdf.output()))


def test_page_limit():
    check_pdf(pages_pdf(MAX_PAGES))
    with pytest.raises(UnsafePdf, match="30 pages"):
        check_pdf(pages_pdf(MAX_PAGES + 1))


# ---------- through the endpoint ----------
@pytest.fixture
def upload(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    with TestClient(app) as client:
        yield client, new_open_job(client), tmp_path / "uploads"


def test_the_endpoint_refuses_a_crafted_pdf_and_stores_nothing(upload):
    client, job_id, folder = upload
    response = apply(client, job_id, CRAFTED["open action with JavaScript"])
    assert response.status_code == 400
    assert "JavaScript" in response.json()["detail"]
    assert not folder.exists() or list(folder.iterdir()) == []
    response = apply(client, job_id, pages_pdf(MAX_PAGES + 1))
    assert response.status_code == 400 and "30 pages" in response.json()["detail"]


def test_the_stored_file_has_a_random_name_and_private_permissions(upload, tmp_path):
    client, job_id, folder = upload
    pdf = open(make_pdf(tmp_path / "cv.pdf"), "rb").read()
    response = apply(client, job_id, pdf, filename="../../../etc/evil name.pdf.exe")
    assert response.status_code == 202, response.text
    (stored,) = folder.iterdir()
    assert stored.suffix == ".pdf" and "evil" not in stored.name and len(stored.stem) == 36
    assert not (tmp_path / "etc").exists()
    if os.name == "posix":
        assert stat.S_IMODE(stored.stat().st_mode) == 0o600
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700


def test_write_private_file_refuses_a_name_with_a_path(tmp_path):
    for name in ("../x.pdf", "a/b.pdf", "..", ".hidden"):
        with pytest.raises(ValueError):
            storage.write_private_file(tmp_path, b"x", name=name)


def test_storage_inside_a_served_folder_refuses_to_start(tmp_path, monkeypatch):
    storage.check_storage_paths()  # the defaults are fine
    monkeypatch.setattr(settings, "frontend_dist", str(tmp_path / "dist"))
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "dist" / "uploads"))
    with pytest.raises(RuntimeError, match="UPLOAD_DIR"):
        storage.check_storage_paths()
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "offer_dir", str(storage.REPOSITORY / "frontend" / "public"))
    with pytest.raises(RuntimeError, match="OFFER_DIR"):
        storage.check_storage_paths()
