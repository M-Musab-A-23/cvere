"""Text, style and hyperlink extraction from a Word (.docx) CV.

The output is the same `Document` a PDF produces, so sections, contacts, links and the security
layer need no second code path. Word has no fixed layout, so each line gets a synthetic position
(one line every 14pt down an A4-sized page, a new page at every explicit page break or after 50
lines). Positions are used only for ordering and page numbers; they are never shown.

What Word can hide, and how each is handled:
* the hidden font attribute (`w:vanish`, `w:specVanish`), on a run, its character style or its
  paragraph style: the words are marked hidden and the security layer quarantines them;
* white text: the run's colour is kept, so the near-white check applies, unless the run, its
  paragraph or its table cell has a dark shading (white on a dark box is visible);
* very small text (`w:sz` of 3 half-points or less): the size is kept, so the tiny-font check
  applies;
* field instructions (`w:instrText`) and deleted revisions (`w:del`) are never displayed and
  are skipped; a HYPERLINK field's target is still read as a link;
* comments, document properties and alternative text go to `extra_texts`, which the security
  layer scans but the parser never reads as CV content.

All XML is parsed with defusedxml, which refuses DTDs and entity expansion.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field

from defusedxml import ElementTree

from .text import (
    MAX_PAGES,
    Annotation,
    Document,
    Line,
    Word,
    _line_style,
    assemble,
    clean_text,
)

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
CP = "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}"
DC = "{http://purl.org/dc/elements/1.1/}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"

PAGE_WIDTH = 595.0
PAGE_HEIGHT = 842.0
LINE_STEP = 14.0
LINES_PER_PAGE = 50
DEFAULT_SIZE = 11.0
_HYPERLINK_FIELD = re.compile(r'HYPERLINK\s+"([^"]+)"', re.IGNORECASE)


@dataclass
class _Style:
    size: float | None = None
    bold: bool | None = None
    hidden: bool | None = None
    color: str | None = None
    based_on: str | None = None


@dataclass
class _RunStyle:
    size: float = DEFAULT_SIZE
    bold: bool = False
    hidden: bool = False
    color: str | None = None
    shaded_dark: bool = False


@dataclass
class _Paragraph:
    runs: list[tuple[str, _RunStyle]] = field(default_factory=list)
    links: list[tuple[str, str]] = field(default_factory=list)  # (uri, anchor text)
    page_break_before: bool = False


def _read_xml(archive: zipfile.ZipFile, name: str):
    try:
        data = archive.read(name)
    except KeyError:
        return None
    return ElementTree.fromstring(data)


def _relationships(archive: zipfile.ZipFile, part: str) -> dict[str, str]:
    folder, _, filename = part.rpartition("/")
    root = _read_xml(archive, f"{folder}/_rels/{filename}.rels")
    if root is None:
        return {}
    return {
        rel.get("Id", ""): rel.get("Target", "")
        for rel in root.iter(f"{REL}Relationship")
        if rel.get("TargetMode") == "External"
    }


def _on(element) -> bool:
    """A Word toggle property: present and not switched off with val="0"/"false"/"none"."""
    if element is None:
        return False
    return (element.get(f"{W}val") or "true").lower() not in {"0", "false", "off", "none"}


def _dark(fill: str | None) -> bool:
    if not fill or fill.lower() in {"auto", "ffffff"} or not re.fullmatch(r"[0-9A-Fa-f]{6}", fill):
        return False
    red, green, blue = (int(fill[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue < 0.5


def _rpr_style(rpr) -> _Style:
    style = _Style()
    if rpr is None:
        return style
    size = rpr.find(f"{W}sz")
    if size is not None and (size.get(f"{W}val") or "").isdigit():
        style.size = int(size.get(f"{W}val")) / 2
    if rpr.find(f"{W}b") is not None:
        style.bold = _on(rpr.find(f"{W}b"))
    for tag in ("vanish", "specVanish", "webHidden"):
        if rpr.find(f"{W}{tag}") is not None and _on(rpr.find(f"{W}{tag}")):
            style.hidden = True
    color = rpr.find(f"{W}color")
    if color is not None and color.get(f"{W}val"):
        style.color = color.get(f"{W}val")
    return style


def _styles(archive: zipfile.ZipFile) -> dict[str, _Style]:
    root = _read_xml(archive, "word/styles.xml")
    styles: dict[str, _Style] = {}
    if root is None:
        return styles
    for element in root.iter(f"{W}style"):
        style_id = element.get(f"{W}styleId")
        if not style_id:
            continue
        style = _rpr_style(element.find(f"{W}rPr"))
        based = element.find(f"{W}basedOn")
        style.based_on = based.get(f"{W}val") if based is not None else None
        styles[style_id] = style
    return styles


def _resolve(styles: dict[str, _Style], style_id: str | None) -> _Style:
    """A style with its basedOn chain applied (nearest value wins). Cycles are cut."""
    result = _Style()
    seen: set[str] = set()
    while style_id and style_id in styles and style_id not in seen:
        seen.add(style_id)
        style = styles[style_id]
        for name in ("size", "bold", "hidden", "color"):
            if getattr(result, name) is None and getattr(style, name) is not None:
                setattr(result, name, getattr(style, name))
        style_id = style.based_on
    return result


def _merge(base: _RunStyle, style: _Style) -> _RunStyle:
    return _RunStyle(
        size=style.size if style.size is not None else base.size,
        bold=style.bold if style.bold is not None else base.bold,
        hidden=base.hidden or bool(style.hidden),
        color=style.color if style.color is not None else base.color,
        shaded_dark=base.shaded_dark,
    )


class _Reader:
    def __init__(self, archive: zipfile.ZipFile):
        self.archive = archive
        self.styles = _styles(archive)
        default = _resolve(self.styles, "Normal")
        self.default = _merge(_RunStyle(), default)

    def paragraphs(self, part: str) -> list[_Paragraph]:
        root = _read_xml(self.archive, part)
        if root is None:
            return []
        self.rels = _relationships(self.archive, part)
        body = root.find(f"{W}body")
        out: list[_Paragraph] = []
        self._block(body if body is not None else root, out, self.default)
        return out

    def _block(self, element, out: list[_Paragraph], base: _RunStyle) -> None:
        for child in element:
            tag = child.tag
            if tag == f"{W}p":
                self._paragraph(child, out, base)
            elif tag == f"{W}tbl":
                self._table(child, out, base)
            elif tag in (f"{W}sdt", f"{W}customXml"):
                content = child.find(f"{W}sdtContent")
                self._block(content if content is not None else child, out, base)
            elif tag == f"{MC}AlternateContent":
                choice = child.find(f"{MC}Choice")  # the Fallback repeats the same content
                if choice is not None:
                    self._block(choice, out, base)

    def _table(self, table, out: list[_Paragraph], base: _RunStyle) -> None:
        for row in table.iter(f"{W}tr"):
            cells: list[_Paragraph] = []
            for cell in row.findall(f"{W}tc"):
                shade = cell.find(f"{W}tcPr/{W}shd")
                cell_base = _RunStyle(**{**base.__dict__})
                if shade is not None and _dark(shade.get(f"{W}fill")):
                    cell_base.shaded_dark = True
                inner: list[_Paragraph] = []
                self._block(cell, inner, cell_base)
                merged = _Paragraph()
                for paragraph in inner:
                    if merged.runs and paragraph.runs:
                        merged.runs.append((" ", cell_base))
                    merged.runs.extend(paragraph.runs)
                    merged.links.extend(paragraph.links)
                cells.append(merged)
            # One table row, one line: "Degree | Institution | Year" reads like the CV shows it.
            row_paragraph = _Paragraph()
            for cell in cells:
                if not "".join(text for text, _ in cell.runs).strip():
                    continue
                if row_paragraph.runs:
                    row_paragraph.runs.append((" | ", base))
                row_paragraph.runs.extend(cell.runs)
                row_paragraph.links.extend(cell.links)
            if row_paragraph.runs:
                out.append(row_paragraph)

    def _paragraph(self, element, out: list[_Paragraph], base: _RunStyle) -> None:
        ppr = element.find(f"{W}pPr")
        paragraph = _Paragraph()
        style = base
        if ppr is not None:
            style_ref = ppr.find(f"{W}pStyle")
            if style_ref is not None:
                style = _merge(style, _resolve(self.styles, style_ref.get(f"{W}val")))
            shade = ppr.find(f"{W}shd")
            if shade is not None and _dark(shade.get(f"{W}fill")):
                style = _RunStyle(**{**style.__dict__, "shaded_dark": True})
            if ppr.find(f"{W}numPr") is not None:
                paragraph.runs.append(("\u2022 ", style))  # list item: keep it a bullet
            if ppr.find(f"{W}pageBreakBefore") is not None:
                paragraph.page_break_before = True
        boxes: list[_Paragraph] = []
        self._inline(element, paragraph, style, boxes)
        out.append(paragraph)
        out.extend(boxes)

    def _inline(self, element, paragraph: _Paragraph, style: _RunStyle, boxes, link=None) -> None:
        for child in element:
            tag = child.tag
            if tag == f"{W}r":
                self._run(child, paragraph, style, boxes, link)
            elif tag == f"{W}hyperlink":
                uri = self.rels.get(child.get(f"{R}id") or "", "")
                anchor_start = len(paragraph.runs)
                self._inline(child, paragraph, style, boxes, link=uri or None)
                if uri:
                    anchor = "".join(text for text, _ in paragraph.runs[anchor_start:])
                    paragraph.links.append((uri, clean_text(anchor)))
            elif tag in (
                f"{W}ins",
                f"{W}smartTag",
                f"{W}fldSimple",
                f"{W}sdt",
                f"{W}sdtContent",
                f"{W}customXml",
            ):
                if tag == f"{W}fldSimple":
                    target = _HYPERLINK_FIELD.search(child.get(f"{W}instr") or "")
                    if target:
                        paragraph.links.append((target.group(1), ""))
                self._inline(child, paragraph, style, boxes, link)
            elif tag == f"{W}del":
                continue  # a deleted revision is not displayed
            elif tag == f"{MC}AlternateContent":
                choice = child.find(f"{MC}Choice")
                if choice is not None:
                    self._inline(choice, paragraph, style, boxes, link)

    def _run(self, run, paragraph: _Paragraph, base: _RunStyle, boxes, link) -> None:
        rpr = run.find(f"{W}rPr")
        style = base
        if rpr is not None:
            char_style = rpr.find(f"{W}rStyle")
            if char_style is not None:
                style = _merge(style, _resolve(self.styles, char_style.get(f"{W}val")))
            style = _merge(style, _rpr_style(rpr))
            shade = rpr.find(f"{W}shd")
            highlight = rpr.find(f"{W}highlight")
            if (shade is not None and _dark(shade.get(f"{W}fill"))) or (
                highlight is not None
                and (highlight.get(f"{W}val") or "") in {"black", "darkBlue", "darkGray", "darkRed"}
            ):
                style = _RunStyle(**{**style.__dict__, "shaded_dark": True})
        for child in run:
            tag = child.tag
            if tag == f"{W}t":
                paragraph.runs.append((child.text or "", style))
            elif tag == f"{W}tab":
                paragraph.runs.append((" ", style))
            elif tag in (f"{W}br", f"{W}cr"):
                if child.get(f"{W}type") == "page":
                    paragraph.runs.append(("\f", style))
                else:
                    paragraph.runs.append(("\n", style))
            elif tag == f"{W}noBreakHyphen":
                paragraph.runs.append(("-", style))
            elif tag == f"{W}instrText":
                target = _HYPERLINK_FIELD.search(child.text or "")
                if target:
                    paragraph.links.append((target.group(1), ""))
            elif tag == f"{W}drawing" or tag == f"{MC}AlternateContent" or tag == f"{W}pict":
                # Text boxes: their paragraphs become lines of their own after this paragraph.
                for box in child.iter(f"{W}txbxContent"):
                    self._block(box, boxes, base)
                    break


def _color(style: _RunStyle):
    if not style.color or style.color.lower() == "auto" or style.shaded_dark:
        return (0.0, 0.0, 0.0)
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", style.color):
        return (0.0, 0.0, 0.0)
    return tuple(int(style.color[i : i + 2], 16) / 255 for i in (0, 2, 4))


def _line(segment: list[tuple[str, _RunStyle]], page: int, top: float) -> Line | None:
    """One visual line. Word splits a word into several runs whenever its formatting changes
    ("Py" + "thon", or a white "Kubernetes" glued to "Python"), so words are cut at spaces and
    at style changes, and the line text keeps the characters exactly as they join on screen."""
    pieces: list[tuple[str, _RunStyle | None]] = []
    for text, style in segment:
        for token in re.findall(r"\S+|\s+", text):
            if token.isspace():
                if pieces and pieces[-1][1] is not None:
                    pieces.append((" ", None))
            else:
                pieces.append((clean_text(token), style))
    while pieces and pieces[-1][1] is None:
        pieces.pop()
    words: list[Word] = []
    text = ""
    x = 50.0
    for piece, style in pieces:
        if style is None:
            text += " "
            x += DEFAULT_SIZE * 0.5
            continue
        if not piece:
            continue
        width = len(piece) * style.size * 0.5
        words.append(
            Word(
                text=piece,
                x0=x,
                x1=x + width,
                top=top,
                bottom=top + max(style.size, 1.0),
                size=style.size,
                fontname="Bold" if style.bold else "Regular",
                color=_color(style),
                hidden="docx_hidden_attribute" if style.hidden else "",
            )
        )
        text += piece
        x += width
    text = text.strip()
    if not words or not text:
        return None
    return Line(
        text=text,
        page=page,
        top=top,
        x0=words[0].x0,
        page_height=PAGE_HEIGHT,
        words=tuple(words),
        **_line_style(words),
    )


def _lines(paragraphs: list[_Paragraph]) -> tuple[list[Line], list[Annotation]]:
    """Synthetic layout: words placed left to right, one paragraph line per 14pt."""
    lines: list[Line] = []
    annotations: list[Annotation] = []
    page, row = 1, 0

    def new_page() -> None:
        nonlocal page, row
        page, row = page + 1, 0

    for paragraph in paragraphs:
        if paragraph.page_break_before and row:
            new_page()
        # Split the paragraph's runs into visual lines at explicit breaks.
        current: list[tuple[str, _RunStyle]] = []
        segments: list[list[tuple[str, _RunStyle]]] = []
        breaks: list[str] = []
        for text, style in paragraph.runs:
            parts = re.split(r"([\n\f])", text)
            for part in parts:
                if part in ("\n", "\f"):
                    segments.append(current)
                    breaks.append(part)
                    current = []
                elif part:
                    current.append((part, style))
        segments.append(current)
        breaks.append("")
        line_page = page
        for segment, after in zip(segments, breaks, strict=True):
            line = _line(segment, page, 40.0 + row * LINE_STEP)
            if line is not None:
                lines.append(line)
                line_page = page
                row += 1
                if row >= LINES_PER_PAGE:
                    new_page()
            if after == "\f":
                new_page()
        for uri, anchor in paragraph.links:
            annotations.append(Annotation(uri=uri, anchor=anchor, page=line_page))
        if page > MAX_PAGES:
            raise ValueError(f"CV must be {MAX_PAGES} pages or fewer")
    return lines, annotations


def _properties(archive: zipfile.ZipFile) -> dict:
    root = _read_xml(archive, "docProps/core.xml")
    if root is None:
        return {}
    meta = {}
    for tag, name in (
        (f"{DC}title", "Title"),
        (f"{DC}subject", "Subject"),
        (f"{DC}creator", "Author"),
        (f"{CP}keywords", "Keywords"),
        (f"{DC}description", "Comments"),
    ):
        element = root.find(tag)
        if element is not None and (element.text or "").strip():
            meta[name] = element.text.strip()
    return meta


def _comments(archive: zipfile.ZipFile) -> list[str]:
    root = _read_xml(archive, "word/comments.xml")
    if root is None:
        return []
    return [
        clean_text("".join(t.text or "" for t in comment.iter(f"{W}t")))
        for comment in root.iter(f"{W}comment")
    ]


def _alt_texts(archive: zipfile.ZipFile) -> list[str]:
    root = _read_xml(archive, "word/document.xml")
    if root is None:
        return []
    texts = []
    for doc_pr in root.iter(f"{WP}docPr"):
        for attribute in ("descr", "title"):
            if (doc_pr.get(attribute) or "").strip():
                texts.append(clean_text(doc_pr.get(attribute)))
    return texts


def _part_names(archive: zipfile.ZipFile, prefix: str) -> list[str]:
    return sorted(
        name for name in archive.namelist() if re.fullmatch(rf"word/{prefix}\d*\.xml", name)
    )


def extract_docx(path: str) -> Document:
    """Read a .docx CV into the same Document a PDF gives."""
    with zipfile.ZipFile(path) as archive:
        reader = _Reader(archive)
        # Headers first: many CV templates put the name and contact line in the page header.
        header_paragraphs: list[_Paragraph] = []
        for name in _part_names(archive, "header"):
            header_paragraphs.extend(reader.paragraphs(name))
        body = reader.paragraphs("word/document.xml")
        footer_paragraphs: list[_Paragraph] = []
        for name in _part_names(archive, "footer"):
            footer_paragraphs.extend(reader.paragraphs(name))
        footnotes = reader.paragraphs("word/footnotes.xml") + reader.paragraphs("word/endnotes.xml")
        meta = _properties(archive)
        comments = _comments(archive)
        alt_texts = _alt_texts(archive)

    lines, annotations = _lines([*header_paragraphs, *body, *footnotes, *footer_paragraphs])
    text, positioned = assemble(lines)
    if not text.strip():
        raise ValueError("No extractable text")

    extra_texts: list[dict] = []
    if meta:
        extra_texts.append(
            {
                "source": "metadata",
                "text": "\n".join(f"{k}: {v}" for k, v in meta.items()),
                "page": 1,
                "bbox": None,
            }
        )
    for comment in comments:
        if comment:
            extra_texts.append({"source": "docx_comment", "text": comment, "page": 1, "bbox": None})
    for alt in alt_texts:
        extra_texts.append({"source": "alt_text", "text": alt, "page": 1, "bbox": None})
    for annotation in annotations:
        extra_texts.append(
            {
                "source": "link_annotation",
                "text": f"{annotation.anchor} {annotation.uri}".strip(),
                "page": annotation.page,
                "bbox": None,
            }
        )
    pages = max((line.page for line in positioned), default=1)
    return Document(
        text=text,
        lines=positioned,
        pages=pages,
        columns=1,
        annotations=annotations,
        page_sizes={number: (PAGE_WIDTH, PAGE_HEIGHT) for number in range(1, pages + 1)},
        metadata=meta,
        extra_texts=extra_texts,
    )
