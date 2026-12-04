"""Optional OCR for scanned CVs: a PDF whose pages are images with no text layer.

Without OCR such a CV is refused at upload with a request to send a text-based file, so no
candidate is silently scored on an empty profile. With an OCR engine installed, the pages are
rendered (pypdfium2, already a pdfplumber dependency) and read, and the parse is marked as
OCR-read so the recruiter knows to check it and every quality record says so.

Engines, tried in this order; none is a hard dependency:
* RapidOCR (`pip install rapidocr_onnxruntime`): pure pip, CPU, good on printed CVs;
* Tesseract through pytesseract, when the `tesseract` program is on PATH.

`CV_OCR=off` disables OCR entirely. A page is rendered at 200 dpi and at most MAX_OCR_PAGES
pages are read, so one upload cannot occupy a worker for minutes.

OCR reads only what is drawn on the page, so hidden-text attacks (white or tiny text) cannot
reach the model through it; visible instruction-like text is still caught by the content checks.
"""

from __future__ import annotations

import logging
import os
import shutil
from collections.abc import Callable

from .text import Word

logger = logging.getLogger(__name__)

DPI = 200
MAX_OCR_PAGES = 6
MIN_CONFIDENCE = 0.5

# (text, (x0, top, x1, bottom) in pixels, confidence 0-1)
OcrBox = tuple[str, tuple[float, float, float, float], float]
Engine = Callable[[object], list[OcrBox]]  # PIL image -> boxes

_engine_override: Engine | None = None


def set_engine(engine: Engine | None) -> None:
    """Install an engine explicitly (tests, or a deployment's own OCR service)."""
    global _engine_override
    _engine_override = engine


def _rapidocr() -> Engine | None:
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-not-found]
    except ImportError:
        return None
    reader = RapidOCR()

    def run(image) -> list[OcrBox]:
        import numpy

        result, _ = reader(numpy.asarray(image))
        boxes: list[OcrBox] = []
        for points, text, confidence in result or []:
            xs = [point[0] for point in points]
            ys = [point[1] for point in points]
            boxes.append((text, (min(xs), min(ys), max(xs), max(ys)), float(confidence)))
        return boxes

    return run


def _tesseract() -> Engine | None:
    if shutil.which("tesseract") is None:
        return None
    try:
        import pytesseract  # type: ignore[import-not-found]
    except ImportError:
        return None

    def run(image) -> list[OcrBox]:
        data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
        boxes: list[OcrBox] = []
        for index, text in enumerate(data["text"]):
            if not text.strip():
                continue
            left, top = data["left"][index], data["top"][index]
            width, height = data["width"][index], data["height"][index]
            confidence = max(float(data["conf"][index]), 0.0) / 100
            boxes.append((text, (left, top, left + width, top + height), confidence))
        return boxes

    return run


def engine() -> Engine | None:
    if os.environ.get("CV_OCR", "auto").lower() in {"off", "0", "false", "no"}:
        return None
    if _engine_override is not None:
        return _engine_override
    return _rapidocr() or _tesseract()


def available() -> bool:
    return engine() is not None


def ocr_pages(pdf_path: str) -> list[tuple[int, float, float, list[Word]]]:
    """(page number, width, height in PDF points, words) for each page read by OCR."""
    run = engine()
    if run is None:
        return []
    import pypdfium2

    scale = DPI / 72
    pages: list[tuple[int, float, float, list[Word]]] = []
    pdf = pypdfium2.PdfDocument(pdf_path)
    try:
        for index in range(min(len(pdf), MAX_OCR_PAGES)):
            page = pdf[index]
            width, height = page.get_size()
            image = page.render(scale=scale).to_pil()
            words: list[Word] = []
            for text, (x0, top, x1, bottom), confidence in run(image):
                if confidence < MIN_CONFIDENCE or not text.strip():
                    continue
                # An OCR box is a phrase; split it into words spread over its width so lines,
                # columns and spans behave like a text PDF.
                tokens = text.split()
                step = (x1 - x0) / max(len(text), 1)
                cursor = x0
                for token in tokens:
                    left = cursor
                    right = left + step * len(token)
                    words.append(
                        Word(
                            text=token,
                            x0=left / scale,
                            x1=right / scale,
                            top=top / scale,
                            bottom=bottom / scale,
                            size=max((bottom - top) / scale * 0.75, 4.0),
                            fontname="OCR",
                            color=(0.0, 0.0, 0.0),
                        )
                    )
                    cursor = right + step
            pages.append((index + 1, float(width), float(height), words))
    finally:
        pdf.close()
    return pages
