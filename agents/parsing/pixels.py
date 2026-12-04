"""Render-and-diff visibility check for PDF CVs.

The other visibility checks read what the PDF says about a word (its colour, size, position, the
shapes and images around it) and miss every way of hiding text they do not model: text render
mode 3 ("invisible"), a transparency group or opacity of zero, text the same colour as a gradient
or a photo behind it, a clipping path, or a shape drawn over it later. This check asks the
renderer instead. Each page is drawn twice, once as it is and once with its text objects removed;
a word whose box is the same in both pictures painted nothing a reader could see.

A word judged invisible gets `Word.hidden = "render_diff_invisible"`, which the security layer
treats like any other format-level "this is not displayed" signal (STRONG, quarantined). A word
that visibly painted gets `Word.rendered = True`, which lets the security layer clear the weaker
heuristics (an image or a mid-tone box over a word that still shows).

The check only speaks when it can be trusted:
* pages that are rotated or whose crop box is offset are skipped (coordinates would not line up);
* text inside form XObjects cannot be removed from the page, so words there get no verdict;
* a page where almost every word is invisible and an image covers most of it is an OCR text
  layer over a scan, not an attack, and gets no verdict either.
Any failure of the renderer leaves every word without a verdict; nothing is ever marked hidden
on a guess.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from dataclasses import replace

from .text import Word

logger = logging.getLogger(__name__)

SCALE = 1.5  # 108 dpi: a 4pt word is still about 6 pixels tall
INK_THRESHOLD = 40  # grey levels (of 255) a pixel must change by to count as painted
INVISIBLE_METHOD = "render_diff_invisible"
# A page where at least this share of the checked words is invisible, with fewer than
# OCR_LAYER_VISIBLE words that show, under an image covering at least OCR_IMAGE_SHARE of the
# page, is an OCR text layer over a scan. Without the image it is hidden text, whatever its share.
OCR_LAYER_SHARE = 0.9
OCR_LAYER_VISIBLE = 10
OCR_IMAGE_SHARE = 0.5


def enabled() -> bool:
    return os.environ.get("CV_PIXEL_CHECK", "on").lower() not in {"0", "off", "false", "no"}


def _painted_pixels(diff, box: tuple[int, int, int, int]) -> int:
    histogram = diff.crop(box).histogram()
    return sum(histogram[INK_THRESHOLD:256])


def _image_share(images: Sequence[dict], width: float, height: float) -> float:
    """The largest share of the page one image covers."""
    best = 0.0
    for image in images or ():
        try:
            w = float(image.get("x1", 0)) - float(image.get("x0", 0))
            h = float(image.get("bottom", 0)) - float(image.get("top", 0))
        except (TypeError, ValueError, AttributeError):
            continue
        if width > 0 and height > 0:
            best = max(best, max(w, 0) * max(h, 0) / (width * height))
    return best


def _has_letters(text: str) -> bool:
    return any(ch.isalnum() for ch in text)


class PixelCheck:
    """One open PDF for the whole extraction. Use as a context manager."""

    def __init__(self, pdf_path: str):
        self._pdf = None
        if not enabled():
            return
        try:
            import pypdfium2 as pdfium

            self._pdf = pdfium.PdfDocument(pdf_path)
        except Exception:  # pragma: no cover - a PDF pdfplumber opened but pdfium cannot
            logger.warning("Pixel visibility check unavailable for this PDF", exc_info=True)
            self._pdf = None

    def __enter__(self) -> PixelCheck:
        return self

    def __exit__(self, *_) -> None:
        if self._pdf is not None:
            self._pdf.close()
            self._pdf = None

    def mark(
        self,
        number: int,
        words: Sequence[Word],
        width: float,
        height: float,
        images: Sequence[dict] = (),
    ) -> list[Word]:
        """The words of page `number` (1-based), with `hidden` / `rendered` set where the
        renderer could judge them. `images` are the page's images as pdfplumber lists them. On
        any failure the words come back unchanged."""
        if self._pdf is None or not words:
            return list(words)
        try:
            return self._mark(number, words, width, height, _image_share(images, width, height))
        except Exception:
            logger.warning("Pixel visibility check failed on page %s", number, exc_info=True)
            return list(words)

    def _mark(
        self, number: int, words: Sequence[Word], width: float, height: float, image_share: float
    ) -> list[Word]:
        import pypdfium2.raw as raw

        page = self._pdf[number - 1]
        try:
            if page.get_rotation() % 360:
                return list(words)
            crop = page.get_cropbox()
            media = page.get_mediabox()
            if abs(crop[0] - media[0]) > 0.5 or abs(crop[1] - media[1]) > 0.5:
                return list(words)
            if abs(page.get_width() - width) > 1 or abs(page.get_height() - height) > 1:
                return list(words)

            before = page.render(scale=SCALE, may_draw_forms=False).to_pil().convert("L")

            top_level, nested = [], []
            for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT], max_depth=15):
                (top_level if obj.level == 0 else nested).append(obj)
            # Boxes of text inside form XObjects, in top-left coordinates: no verdict there.
            unknown = []
            for obj in nested:
                left, bottom, right, top = obj.get_pos()
                unknown.append((left, height - top, right, height - bottom))
            for obj in top_level:
                page.remove_obj(obj)
                obj.close()
            page.gen_content()
            after = page.render(scale=SCALE, may_draw_forms=False).to_pil().convert("L")
        finally:
            page.close()

        from PIL import ImageChops

        diff = ImageChops.difference(before, after)
        max_x, max_y = diff.size
        verdicts: dict[int, bool] = {}
        for index, word in enumerate(words):
            if word.hidden or not _has_letters(word.text):
                continue
            if any(
                word.x0 < u[2] and word.x1 > u[0] and word.top < u[3] and word.bottom > u[1]
                for u in unknown
            ):
                continue
            box = (
                max(0, int(word.x0 * SCALE)),
                max(0, int(word.top * SCALE)),
                min(max_x, int(word.x1 * SCALE) + 1),
                min(max_y, int(word.bottom * SCALE) + 1),
            )
            if box[2] - box[0] < 2 or box[3] - box[1] < 2:
                continue  # off the page or too small to judge: other checks cover it
            verdicts[index] = _painted_pixels(diff, box) > 0

        shown = sum(1 for painted in verdicts.values() if painted)
        hidden = len(verdicts) - shown
        if (
            verdicts
            and image_share >= OCR_IMAGE_SHARE
            and hidden / len(verdicts) >= OCR_LAYER_SHARE
            and shown < OCR_LAYER_VISIBLE
        ):
            return list(words)  # an OCR text layer over a scan
        marked = []
        for index, word in enumerate(words):
            if index not in verdicts:
                marked.append(word)
            elif verdicts[index]:
                marked.append(replace(word, rendered=True))
            else:
                marked.append(replace(word, hidden=INVISIBLE_METHOD))
        return marked
