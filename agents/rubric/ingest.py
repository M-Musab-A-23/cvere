"""Multi-modal document text extractor for raw text, PDF, and DOCX inputs."""

from __future__ import annotations

import io
from pathlib import Path
from typing import List, Optional, Union

try:
    import pdfplumber
except ImportError:
    pdfplumber = None

try:
    import docx
except ImportError:
    docx = None


class DocumentExtractor:
    """Extract raw text from bytes, streams, file paths, or plain strings."""

    @staticmethod
    def extract_from_pdf(source: Union[io.BytesIO, bytes, bytearray, str, Path]) -> str:
        """Extract text across all pages of a PDF document using pdfplumber."""
        if pdfplumber is None:
            raise ImportError(
                "pdfplumber is required to parse PDF files. Install with 'pip install pdfplumber'."
            )

        stream = io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else source
        pages_text: List[str] = []
        with pdfplumber.open(stream) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if text.strip():
                    pages_text.append(text.strip())
        return "\n\n".join(pages_text)

    @staticmethod
    def extract_from_docx(source: Union[io.BytesIO, bytes, bytearray, str, Path]) -> str:
        """Extract paragraphs and table text from a DOCX file using python-docx."""
        if docx is None:
            raise ImportError(
                "python-docx is required to parse DOCX files. Install with 'pip install python-docx'."
            )

        stream = io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else source
        doc = docx.Document(stream)
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

        table_cells: List[str] = []
        for table in doc.tables:
            for row in table.rows:
                row_text = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_text:
                    table_cells.append(" | ".join(row_text))

        return "\n\n".join(paragraphs + table_cells)

    @classmethod
    def ingest(
        cls,
        source: Union[str, bytes, bytearray, Path],
        filename: Optional[str] = None,
    ) -> str:
        """Auto-detect format (PDF, DOCX, or text) and return extracted raw text."""
        if isinstance(source, (bytes, bytearray)):
            if source.startswith(b"%PDF"):
                return cls.extract_from_pdf(source)
            if source.startswith(b"PK\x03\x04"):
                return cls.extract_from_docx(source)
            return bytes(source).decode("utf-8", errors="replace")

        if isinstance(source, Path) or (isinstance(source, str) and Path(source).is_file()):
            path = Path(source)
            ext = path.suffix.lower()
            if ext == ".pdf":
                return cls.extract_from_pdf(path)
            if ext in (".docx", ".doc"):
                return cls.extract_from_docx(path)
            return path.read_text(encoding="utf-8", errors="replace")

        if filename:
            ext = Path(filename).suffix.lower()
            if ext == ".pdf":
                return cls.extract_from_pdf(source)
            if ext in (".docx", ".doc"):
                return cls.extract_from_docx(source)

        return str(source)


def ingest_document(
    source: Union[str, bytes, bytearray, Path],
    filename: Optional[str] = None,
) -> str:
    """Convenience wrapper around DocumentExtractor.ingest."""
    return DocumentExtractor.ingest(source, filename=filename)
