"""Page-aware text from a PDF, with layout handling and provenance.

pdfplumber returns one word at a time. This module turns those words into lines, decides
whether a page is laid out in two columns, drops repeated headers, footers and page numbers,
repairs hyphenated line breaks, and records where every line starts in the final text so
later stages can point back at the page a claim came from.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, replace

MAX_PAGES = 30

# A gap narrower than this is word spacing, not a column gutter.
MIN_GUTTER = 14.0
# Rows this close together belong to the same visual line (superscripts, mixed font sizes).
LINE_TOLERANCE = 3.0
# Share of the page height at the top and bottom where a repeated line is a header or footer.
MARGIN_TOP = 0.08
MARGIN_BOTTOM = 0.08

_LIGATURES = str.maketrans(
    {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\ufb05": "st",
        "\ufb06": "st",
    }
)
_SPACES = re.compile(r"[ \u2000-\u200a\u202f]{2,}")
# Arabic-script letters (Urdu, Arabic, Persian, Sindhi, Pashto) and Hebrew, including the
# presentation forms some PDF producers emit for shaped glyphs.
_RTL_LETTER = re.compile(
    r"[\u05d0-\u05ea\u0621-\u065f\u066e-\u06d3\u06d5\u06ee\u06ef\u06fa-\u06ff\u0750-\u077f"
    r"\u08a0-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]"
)  # letters only: Arabic punctuation ("\u060c") and digits belong to no direction of their own
_LATIN_LETTER = re.compile(r"[A-Za-z\u00c0-\u024f]")
_PRESENTATION_FORM = re.compile(r"[\ufb50-\ufdff\ufe70-\ufefc]")
_DIGITS_OR_CHAR = re.compile(r"\d+|\D")
_PAGE_NUMBER = re.compile(
    r"(?i)^[\s\-–—|]*(?:page\s*)?\d{1,3}(?:\s*(?:of|/)\s*\d{1,3})?[\s\-–—|]*$"
)
_SYMBOLS_ONLY = re.compile(r"^[\W_]+$", re.UNICODE)


def clean_text(value: str) -> str:
    """Repair ligatures and invisible characters, and collapse runs of spaces."""
    value = value.translate(_LIGATURES)
    # Shaped Arabic-script glyphs back to letters ("\ufee3" is MEEM in its initial form).
    value = _PRESENTATION_FORM.sub(lambda m: unicodedata.normalize("NFKC", m.group()), value)
    value = value.replace("\u00ad", "").replace("\u00a0", " ").replace("\t", " ")
    return _SPACES.sub(" ", value).strip()


def is_page_number(value: str) -> bool:
    return bool(_PAGE_NUMBER.match(value))


def normalise_for_compare(value: str) -> str:
    """Digits become '#', so 'Page 1 of 3' and 'Page 2 of 3' compare equal."""
    return re.sub(r"\s+", " ", re.sub(r"\d+", "#", value.lower())).strip()


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    size: float = 0.0
    fontname: str = ""
    color: object = None
    # Set when the source format itself marks the word hidden (a Word run with the "hidden"
    # font attribute): the reason, used as the visibility method. Empty for visible words.
    hidden: str = ""
    # True when the render-and-diff check (pixels.py) saw the word paint visible pixels; None
    # when it was not checked.
    rendered: bool | None = None

    @classmethod
    def from_pdfplumber(cls, item: dict) -> Word:
        return cls(
            text=clean_text(str(item.get("text", ""))),
            x0=float(item.get("x0", 0.0)),
            x1=float(item.get("x1", 0.0)),
            top=float(item.get("top", 0.0)),
            bottom=float(item.get("bottom", 0.0)),
            size=float(item.get("size", 0.0) or 0.0),
            fontname=str(item.get("fontname", "") or ""),
            color=item.get("non_stroking_color", item.get("stroking_color")),
        )


@dataclass(frozen=True)
class Line:
    text: str
    page: int
    top: float
    x0: float
    column: int = 0
    page_height: float = 0.0
    char_start: int = 0
    words: tuple[Word, ...] = ()
    size: float = 0.0
    fontname: str = ""
    color: object = None
    max_size: float = 0.0
    bold: bool = False

    def moved_to(self, column: int, words: tuple[Word, ...], text: str | None = None) -> Line:
        # Size, font and colour are recomputed from the words that stay on this line: a row that
        # straddles a white-on-dark sidebar and a black main column must not give the main
        # column's text the sidebar's white colour (it would be quarantined as hidden text).
        style = _line_style(words) if words else {}
        return replace(
            self,
            text=self.text if text is None else text,
            column=column,
            words=words,
            x0=min((word.x0 for word in words), default=self.x0),
            **style,
        )


@dataclass(frozen=True)
class Annotation:
    """A link the PDF itself carries, with the text it was drawn over."""

    uri: str
    anchor: str = ""
    page: int = 1
    bbox: tuple[float, float, float, float] | None = None


@dataclass
class Document:
    text: str
    lines: list[Line]
    pages: int
    columns: int
    annotations: list[Annotation] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    rects: dict[int, list] = field(default_factory=dict)
    images: dict[int, list] = field(default_factory=dict)
    page_sizes: dict[int, tuple[float, float]] = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    extra_texts: list[dict] = field(default_factory=list)
    # True when the text was read by OCR from page images (a scanned CV), not a text layer.
    ocr: bool = False

    def page_of(self, char_index: int) -> int | None:
        """The 1-based page that contains this character offset in `text`."""
        page = None
        for line in self.lines:
            if line.char_start > char_index:
                break
            page = line.page
        return page

    def locate(self, needle: str) -> tuple[int, int] | None:
        """The page and character offset of the first occurrence of `needle`, if present."""
        index = self.text.find(needle)
        if index < 0:
            return None
        page = self.page_of(index)
        return (page, index) if page is not None else None


def _is_rtl_line(words: list[Word]) -> bool:
    """A line written mostly in a right-to-left script."""
    rtl = sum(len(_RTL_LETTER.findall(word.text)) for word in words)
    latin = sum(len(_LATIN_LETTER.findall(word.text)) for word in words)
    return rtl > latin


def _reverse_rtl_word(text: str) -> str:
    """A right-to-left word read in drawing order, back in reading order. Digits stay as
    they are: numbers run left to right even inside Urdu ("2016" is never "6102")."""
    if not _RTL_LETTER.search(text):
        return text
    return "".join(reversed(_DIGITS_OR_CHAR.findall(text)))


def logical_order(words: list[Word]) -> list[Word]:
    """The words of a right-to-left line, given left to right as drawn, in reading order.

    PDFs store text in drawing order, so an Urdu line comes out of extraction mirrored:
    "تعلیم" is read as "میلعت" and the last word first. Reading order is restored the way the
    Unicode bidirectional algorithm lays it out: the line's runs are taken from right to left,
    each right-to-left word has its letters reversed, and a run of Latin words ("Systems
    Limited") keeps its own left-to-right order. Numbers and punctuation are runs of their own,
    so "2020 - 2016" as drawn reads "2016 - 2020".
    """
    runs: list[tuple[bool, list[Word]]] = []
    for word in words:
        latin = bool(_LATIN_LETTER.search(word.text)) and not _RTL_LETTER.search(word.text)
        if latin and runs and runs[-1][0]:
            runs[-1][1].append(word)
        else:
            runs.append((latin, [word]))
    ordered: list[Word] = []
    for latin, run in reversed(runs):
        if latin:
            ordered.extend(run)
        else:
            ordered.extend(replace(word, text=_reverse_rtl_word(word.text)) for word in run)
    return ordered


def group_lines(
    words: list[Word], page: int, page_height: float, *, visual_rtl: bool = True
) -> list[Line]:
    """Group words into visual lines, left to right, top to bottom. A right-to-left line is
    put in reading order when the words are in drawing order (`visual_rtl`, true for PDFs;
    a Word file stores text in reading order already)."""
    usable = [word for word in words if word.text]
    ordered = sorted(usable, key=lambda word: (round(word.top, 1), word.x0))
    groups: list[list[Word]] = []
    for word in ordered:
        if groups and abs(word.top - groups[-1][0].top) <= LINE_TOLERANCE:
            groups[-1].append(word)
        else:
            groups.append([word])

    lines: list[Line] = []
    for group in groups:
        group.sort(key=lambda word: word.x0)
        if visual_rtl and _is_rtl_line(group):
            group = logical_order(group)
        text = " ".join(word.text for word in group)
        if not text.strip() or _SYMBOLS_ONLY.match(text):
            continue
        lines.append(
            Line(
                text=text,
                page=page,
                top=min(word.top for word in group),
                x0=min(word.x0 for word in group),
                page_height=page_height,
                words=tuple(group),
                **_line_style(group),
            )
        )
    return lines


def luminance(color) -> float:
    """Luminance in 0..1 of a pdfplumber colour (grey, RGB or CMYK-like tuple). Unknown is 1."""
    if color is None:
        return 1.0
    if isinstance(color, (list, tuple)):
        values = [float(v) for v in color if isinstance(v, (int, float))]
        if not values:
            return 1.0
        if any(v > 1 for v in values):
            values = [v / 255.0 for v in values]
        if len(values) == 4:  # CMYK: ink darkens
            c, m, y, k = values
            return max(0.0, 1.0 - min(1.0, (c + m + y) / 3 + k))
        return sum(values) / len(values)
    if isinstance(color, (int, float)):
        value = float(color)
        return value / 255.0 if value > 1 else value
    return 1.0


def is_bold(fontname: str) -> bool:
    return bool(re.search(r"(?i)bold|black|heavy|semibold|demi", fontname or ""))


def _line_style(words) -> dict:
    """Size, font and colour of a line taken from its own words.

    `size` is the smallest (the most hidden-looking) and `color` the lightest, which is what the
    line-level security fallback needs; `max_size` and `bold` describe how the line looks to a
    reader, which is what heading and name detection need.
    """
    sizes = [w.size for w in words if w.size]
    lightest = max((w.color for w in words), key=luminance, default=None)
    weights = {}
    for word in words:
        weights[word.fontname] = weights.get(word.fontname, 0) + len(word.text)
    main_font = max(weights, key=weights.get) if weights else ""
    return {
        "size": min(sizes) if sizes else 0.0,
        "max_size": max(sizes) if sizes else 0.0,
        "fontname": main_font,
        "bold": bool(words) and all(is_bold(w.fontname) for w in words),
        "color": lightest,
    }


def _gutter_candidates(lines: list[Line], page_width: float) -> list[tuple[float, float]]:
    """Empty vertical strips wide enough to be a column gutter: (start, end)."""
    width = max(1, int(page_width) + 1)
    occupied = bytearray(width)
    for line in lines:
        for word in line.words:
            start = max(0, min(width, int(word.x0)))
            end = max(0, min(width, int(word.x1) + 1))
            if end > start:
                occupied[start:end] = b"\x01" * (end - start)

    runs: list[tuple[float, float]] = []
    position = 0
    while position < width:
        if occupied[position]:
            position += 1
            continue
        end = position
        while end < width and not occupied[end]:
            end += 1
        if end - position >= MIN_GUTTER:
            runs.append((float(position), float(end)))
        position = end
    return [
        (start, end)
        for start, end in runs
        if 0.25 * page_width <= (start + end) / 2 <= 0.75 * page_width
    ]


def detect_gutter(lines: list[Line], page_width: float) -> float | None:
    """The x position of a two-column gutter, or None when the page reads as one column.

    A gutter is a vertical strip with no words in it, wide enough to be a column gap, with
    real content on both sides. A single-column CV with right-aligned dates has its gap near
    the right margin, outside the 25-75% band, and a label/value block has only one-word
    labels on the left, so neither is mistaken for a column layout.
    """
    words = [word for line in lines for word in line.words]
    if len(words) < 20:
        return None

    total = len(words)
    best: tuple[float, float] | None = None
    for start, end in _gutter_candidates(lines, page_width):
        left_words = [word for line in lines for word in line.words if word.x1 <= start]
        right_words = [word for line in lines for word in line.words if word.x0 >= end]
        if len(left_words) < 0.2 * total or len(right_words) < 0.2 * total:
            continue
        left_lines = sum(
            1 for line in lines if sum(1 for word in line.words if word.x1 <= start) >= 2
        )
        right_lines = sum(
            1 for line in lines if sum(1 for word in line.words if word.x0 >= end) >= 3
        )
        if left_lines < 2 or right_lines < 3:
            continue
        if best is None or end - start > best[1] - best[0]:
            best = (start, end)
    return (best[0] + best[1]) / 2 if best else None


def _split_at_gutter(line: Line, gutter: float) -> tuple[Line, Line] | None:
    """Split one visual row into its left and right column parts, if it straddles the gutter.
    A right-to-left row, already in reading order, is left whole."""
    if any(b.x0 < a.x0 for a, b in zip(line.words, line.words[1:], strict=False)):
        return None
    index = next((position for position, word in enumerate(line.words) if word.x0 >= gutter), None)
    if index is None or index == 0:
        return None
    gap = line.words[index].x0 - line.words[index - 1].x1
    if gap < MIN_GUTTER:
        return None
    left_words = line.words[:index]
    right_words = line.words[index:]
    left = line.moved_to(0, left_words, " ".join(word.text for word in left_words))
    right = line.moved_to(1, right_words, " ".join(word.text for word in right_words))
    return left, right


def order_lines(lines: list[Line], gutter: float | None) -> list[Line]:
    """Put a two-column page in reading order: top matter, left column, right column, footer."""
    if gutter is None:
        return list(lines)

    left: list[Line] = []
    right: list[Line] = []
    spanning: list[Line] = []
    for line in lines:
        left_words = tuple(word for word in line.words if word.x1 <= gutter + 1)
        right_words = tuple(word for word in line.words if word.x0 >= gutter - 1)
        if left_words and right_words:
            split = _split_at_gutter(line, gutter)
            if split is None:
                spanning.append(line)
            else:
                left.append(split[0])
                right.append(split[1])
        elif left_words:
            left.append(line.moved_to(0, left_words))
        elif right_words:
            right.append(line.moved_to(1, right_words))
        else:
            spanning.append(line)

    if len(left) < 2 or len(right) < 2:
        return list(lines)

    first_top = min(line.top for line in [*left, *right])
    top = sorted((line for line in spanning if line.top <= first_top), key=lambda line: line.top)
    bottom = sorted((line for line in spanning if line.top > first_top), key=lambda line: line.top)
    return [
        *top,
        *sorted(left, key=lambda line: line.top),
        *sorted(right, key=lambda line: line.top),
        *bottom,
    ]


def strip_repeated_margins(
    pages: list[list[Line]], heights: list[float]
) -> tuple[list[list[Line]], list[str]]:
    """Drop page numbers and repeated headers or footers, keeping the first occurrence."""
    margin_lines = [
        line
        for lines, height in zip(pages, heights, strict=True)
        for line in lines
        if line.top < height * MARGIN_TOP or line.top > height * (1 - MARGIN_BOTTOM)
    ]
    counts: dict[str, int] = {}
    for line in margin_lines:
        key = normalise_for_compare(line.text)
        if key:
            counts[key] = counts.get(key, 0) + 1
    repeated = {key for key, count in counts.items() if count >= 2}

    seen: set[str] = set()
    kept_pages: list[list[Line]] = []
    removed: list[str] = []
    for lines, height in zip(pages, heights, strict=True):
        kept: list[Line] = []
        for line in lines:
            in_margin = line.top < height * MARGIN_TOP or line.top > height * (1 - MARGIN_BOTTOM)
            if is_page_number(line.text):
                removed.append(line.text)
                continue
            key = normalise_for_compare(line.text)
            if in_margin and key in repeated:
                if key in seen:
                    removed.append(line.text)
                    continue
                seen.add(key)
            kept.append(line)
        kept_pages.append(kept)
    return kept_pages, removed


_HYPHEN_END = re.compile(r"[^\W\d_][-\u2010]$", re.UNICODE)
_LOWER_START = re.compile(r"^[a-z]", re.UNICODE)


def merge_hyphenated(lines: list[Line]) -> list[Line]:
    """Join a word broken across two lines: 'evidence-\\nbased' becomes 'evidencebased'."""
    merged: list[Line] = []
    for line in lines:
        previous = merged[-1] if merged else None
        if (
            previous is not None
            and previous.page == line.page
            and previous.column == line.column
            and _HYPHEN_END.search(previous.text)
            and _LOWER_START.match(line.text)
        ):
            joined = previous.text[:-1] + line.text
            merged[-1] = replace(previous, text=joined, words=previous.words + line.words)
            continue
        merged.append(line)
    return merged


def assemble(lines: list[Line]) -> tuple[str, list[Line]]:
    """Join lines with newlines, a blank line between pages, and record each line's offset."""
    entries: list[tuple[str, Line | None]] = []
    for line in lines:
        if entries and line.page != entries[-1][1].page:  # type: ignore[union-attr]
            entries.append(("", None))
        entries.append((line.text, line))

    text = "\n".join(part for part, _ in entries)
    positioned: list[Line] = []
    offset = 0
    for part, line in entries:
        if line is not None:
            positioned.append(replace(line, char_start=offset))
        offset += len(part) + 1
    return text, positioned


# A token this long, made only of letters, is almost always several words the PDF extractor
# failed to separate (e.g. "ComputerScienceundergraduate"). URLs, emails and code keep
# punctuation, so they are deliberately not counted.
_GLUED_MIN_LENGTH = 25


def glued_word_ratio(text: str) -> float:
    """Share of tokens that look like several words glued together by a too-wide x_tolerance."""
    tokens = [token for token in text.split() if token]
    if not tokens:
        return 0.0
    glued = sum(1 for token in tokens if len(token) >= _GLUED_MIN_LENGTH and token.isalpha())
    return glued / len(tokens)


def extraction_problems(text: str) -> list[str]:
    """Reasons the extracted text is not plausible CV text, for status rows and reports."""
    problems: list[str] = []
    ratio = glued_word_ratio(text)
    if ratio >= 0.05:
        problems.append(
            f"{ratio:.0%} of words are unbroken runs of 25+ letters; spaces are probably missing"
        )
    if len(text.split()) < 20:
        problems.append("fewer than 20 words were extracted")
    if not any(character in text for character in " \n"):
        problems.append("the extracted text has no whitespace")
    return problems
