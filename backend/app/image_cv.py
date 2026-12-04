"""CVs sent as a photo or a scan saved as an image (PNG or JPEG).

The image is never stored as sent. It is decoded once with limits, re-encoded as a one-page PDF
and stored as that PDF, so the rest of the pipeline (OCR, the security layer, the recruiter's
viewer) sees one kind of scanned document. Re-encoding drops everything but the pixels: EXIF and
other metadata (GPS position, camera, editing history), embedded profiles and any bytes appended
after the image.

Images are accepted only when an OCR engine is installed; without one the candidate is asked
for a PDF or Word file, since an image has no text to read.
"""

from __future__ import annotations

import io

from PIL import Image, ImageOps

MAX_PIXELS = 40_000_000  # about 7700 x 5200: an A4 page at 600 dpi fits comfortably
MAX_SIDE = 4000  # longer side after downscaling; 200 dpi A4 is about 2340
PDF_RESOLUTION = 200.0  # dpi the PDF page is laid out at

_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "PNG"),
    (b"\xff\xd8\xff", "JPEG"),
)


class UnsafeImage(ValueError):
    pass


def image_kind(content: bytes) -> str | None:
    for signature, kind in _SIGNATURES:
        if content.startswith(signature):
            return kind
    return None


def image_to_pdf(content: bytes) -> bytes:
    """A one-page PDF of the image, or UnsafeImage with a message for the candidate."""
    kind = image_kind(content)
    if kind is None:
        raise UnsafeImage("The image must be a PNG or JPEG file")
    try:
        with Image.open(io.BytesIO(content)) as probe:
            if probe.format != kind:
                raise UnsafeImage("The image is damaged or not what its type says")
            width, height = probe.size
            if width * height > MAX_PIXELS:
                raise UnsafeImage("The image is too large; please send a PDF instead")
            if getattr(probe, "n_frames", 1) > 1:
                raise UnsafeImage("Send one image per CV page as a PDF instead")
            probe.verify()
        with Image.open(io.BytesIO(content)) as image:
            image = ImageOps.exif_transpose(image)  # a phone photo taken sideways
            image = image.convert("RGB")
            if max(image.size) > MAX_SIDE:
                image.thumbnail((MAX_SIDE, MAX_SIDE))
            out = io.BytesIO()
            image.save(out, format="PDF", resolution=PDF_RESOLUTION)
    except UnsafeImage:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise UnsafeImage("The image is too large; please send a PDF instead") from exc
    except Exception as exc:
        raise UnsafeImage("The image could not be read; please send a PDF instead") from exc
    return out.getvalue()
