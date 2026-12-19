import os
import re
import subprocess

import config  # noqa: F401  (sets the paths)
from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from PIL import Image

NAVY = RGBColor(0x1F, 0x38, 0x64)
UNI = RGBColor(0x15, 0x3D, 0x63)
BLACK = RGBColor(0, 0, 0)
GREY = RGBColor(0x40, 0x40, 0x40)
FONT = "Times New Roman"
DIAG = config.DIAG
LOGO = config.LOGO


def _font(run, size=None, bold=None, italic=None, color=None, name=FONT):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(a), name)
    if size:
        # house style: body text 12 pt, nothing smaller anywhere in the document
        run.font.size = Pt(max(12, size))
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def shade(cell, hexcolor):
    tcPr = cell._element.get_or_add_tcPr()
    s = OxmlElement("w:shd")
    s.set(qn("w:val"), "clear")
    s.set(qn("w:color"), "auto")
    s.set(qn("w:fill"), hexcolor)
    tcPr.append(s)


def cell_margins(table, top=40, bottom=40, left=80, right=80):
    tblPr = table._tbl.tblPr
    m = OxmlElement("w:tblCellMar")
    for k, v in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        e = OxmlElement("w:" + k)
        e.set(qn("w:w"), str(v))
        e.set(qn("w:type"), "dxa")
        m.append(e)
    tblPr.append(m)


def borders(table, color="7F7F7F", sz=4):
    tblPr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for e in ("top", "left", "bottom", "right", "insideH", "insideV"):
        x = OxmlElement("w:" + e)
        x.set(qn("w:val"), "single")
        x.set(qn("w:sz"), str(sz))
        x.set(qn("w:color"), color)
        b.append(x)
    tblPr.append(b)


_MEASURE = {}


def _word_w(word, bold):
    """Width of one word in inches at 12 pt Times New Roman (Liberation Serif has the same metrics)."""
    from PIL import ImageFont

    key = bold
    if key not in _MEASURE:
        base = "/usr/share/fonts/truetype/liberation/LiberationSerif-"
        _MEASURE[key] = ImageFont.truetype(base + ("Bold" if bold else "Regular") + ".ttf", 120)
    return _MEASURE[key].getlength(word) / 10 / 72


TEXT_W = 6.45  # A4 portrait minus 2.3 cm margins, in inches


def fit_widths(header, rows, widths, first_bold=False):
    """Make every column wide enough for its longest word at 12 pt, so no word is ever broken,
    keeping the table within the text width and close to the proportions asked for."""
    import re

    n = len(widths)
    need = [0.0] * n
    for ri, row in enumerate([header, *rows]):
        for i, txt in enumerate(row[:n]):
            bold = ri == 0 or (first_bold and i == 0) or str(txt) in ("Done", "Partial")
            for w in re.split(r"\s+", re.sub(r"[*`]", "", str(txt))):
                if w:
                    need[i] = max(need[i], _word_w(w, bold) + 0.16)
    # a very long word (a setting name, a URL) may break rather than squeeze the other columns
    need = [min(x, 0.3 * TEXT_W) for x in need]
    total = min(TEXT_W, max(sum(widths), sum(need)))
    w = [x * total / sum(widths) for x in widths]
    for _ in range(20):
        w = [max(a, b) for a, b in zip(w, need, strict=True)]
        over = sum(w) - total
        if over <= 0.001:
            break
        slack = [a - b for a, b in zip(w, need, strict=True)]
        s_tot = sum(slack)
        if s_tot <= 0:
            break
        w = [a - over * sl / s_tot for a, sl in zip(w, slack, strict=True)]
    return w


def set_widths(t, widths):
    tbl = t._tbl
    tblPr = tbl.tblPr
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    tblPr.append(lay)
    tw = tblPr.find(qn("w:tblW"))
    if tw is None:
        tw = OxmlElement("w:tblW")
        tblPr.append(tw)
    tw.set(qn("w:w"), str(int(sum(widths) * 1440)))
    tw.set(qn("w:type"), "dxa")
    grid = tbl.tblGrid
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths, strict=False):
        gc.set(qn("w:w"), str(int(w * 1440)))
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Inches(w)


def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    e = OxmlElement("w:tblHeader")
    e.set(qn("w:val"), "true")
    trPr.append(e)


def no_split(row):
    trPr = row._tr.get_or_add_trPr()
    e = OxmlElement("w:cantSplit")
    e.set(qn("w:val"), "true")
    trPr.append(e)


def add_field(par, instr, size=11):
    r = par.add_run()
    _font(r, size)
    f1 = OxmlElement("w:fldChar")
    f1.set(qn("w:fldCharType"), "begin")
    r._element.append(f1)
    r2 = par.add_run()
    _font(r2, size)
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = instr
    r2._element.append(it)
    r3 = par.add_run()
    _font(r3, size)
    f2 = OxmlElement("w:fldChar")
    f2.set(qn("w:fldCharType"), "end")
    r3._element.append(f2)


INL = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)")


def rich(par, text, size=11, color=BLACK, bold=False, italic=False):
    for part in INL.split(text):
        if not part:
            continue
        if part.startswith("**"):
            r = par.add_run(part[2:-2])
            _font(r, size, True, italic, color)
        elif part.startswith("`"):
            r = par.add_run(part[1:-1])
            _font(r, size, bold, italic, RGBColor(0x1F, 0x38, 0x64))
        elif part.startswith("*") and len(part) > 2:
            r = par.add_run(part[1:-1])
            _font(r, size, bold, True, color)
        else:
            r = par.add_run(part)
            _font(r, size, bold, italic, color)
    return par


class Doc:
    def __init__(self, title, short):
        self.d = Document()
        self.title = title
        self.short = short
        self.tn = 0
        self.fn = 0
        self.heads = []
        # figure layout: with defer on, figures wait until the end of their chapter and are then
        # laid out a full page (or half a page) each, in the orientation that shows them largest
        self.defer = False
        self.chapter_pages = False
        self.pending = []
        self.orient = "P"
        self._h1 = 0
        st = self.d.styles["Normal"]
        st.font.name = FONT
        st.font.size = Pt(12)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        pf = st.paragraph_format
        # one spacing rule everywhere: 6 pt before each paragraph, nothing after, 1.15 lines
        pf.space_before = Pt(6)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.15
        for name, size in (("Heading 1", 18), ("Heading 2", 16), ("Heading 3", 14)):
            h = self.d.styles[name]
            h.font.name = FONT
            h.font.size = Pt(size)
            h.font.bold = True
            h.font.color.rgb = BLACK
            h.font.italic = False
            rpr = h.element.get_or_add_rPr()
            rf = rpr.find(qn("w:rFonts"))
            if rf is None:
                rf = OxmlElement("w:rFonts")
                rpr.insert(0, rf)
            for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                rf.set(qn(a), FONT)
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                if rf.get(qn(a)) is not None:
                    del rf.attrib[qn(a)]
            h.paragraph_format.space_before = Pt({18: 18, 16: 12, 14: 12}[size])
            h.paragraph_format.space_after = Pt(0)
            h.paragraph_format.keep_with_next = True
        s = self.d.sections[0]
        s.page_height = Cm(29.7)
        s.page_width = Cm(21.0)
        for side in ("left_margin", "right_margin"):
            setattr(s, side, Cm(2.3))
        s.top_margin = Cm(2.2)
        s.bottom_margin = Cm(2.2)
        self._border(s)
        self._footer(s)

    def _border(self, s):
        sp = s._sectPr
        pb = OxmlElement("w:pgBorders")
        pb.set(qn("w:offsetFrom"), "page")
        for e in ("top", "left", "bottom", "right"):
            x = OxmlElement("w:" + e)
            x.set(qn("w:val"), "single")
            x.set(qn("w:sz"), "18")
            x.set(qn("w:space"), "24")
            x.set(qn("w:color"), "1F3864")
            pb.append(x)
        sp.append(pb)

    def _footer(self, s):
        s.different_first_page_header_footer = True
        p = s.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = p.add_run(f"CVere {self.short}  |  Page ")
        _font(r, 9, color=GREY)
        add_field(p, "PAGE", 9)

    # ---- cover (Lab 12 style, without the watermark)
    def cover(self, doc_title, date, rows):
        d = self.d
        for t in (
            "NATIONAL UNIVERSITY OF SCIENCES & TECHNOLOGY",
            "SCHOOL OF ELECTRICAL ENGINEERING & COMPUTER SCIENCE",
        ):
            p = d.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(4)
            r = p.add_run(t)
            _font(r, 16, color=UNI)
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run("Department of Computing")
        _font(r, 13, color=UNI)
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(14)
        p.add_run().add_picture(LOGO, width=Inches(1.9))
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run("Final Year Design Project (FYDP-I): Mid Defense")
        _font(r, 13, True)
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(doc_title)
        _font(r, 18, True, color=NAVY)
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run("CVere: Beyond Automation")
        _font(r, 15, True)
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(16)
        r = p.add_run("Leveraging Agentic AI to Optimize Talent Acquisition Pipelines")
        _font(r, 13, italic=True, color=NAVY)
        t = d.add_table(rows=0, cols=2)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        borders(t, "FFFFFF", 8)
        cell_margins(t, 70, 70, 100, 100)
        for k, v in rows + [("DATE", date)]:
            c = t.add_row().cells
            shade(c[0], "4F81BD")
            shade(c[1], "BDD7EE")
            for i, (txt) in enumerate((k, v)):
                c[i].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                lines = txt.split("\n")
                p = c[i].paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_after = Pt(0)
                for j, l in enumerate(lines):
                    r = p.add_run(l)
                    _font(r, 11.5, True, color=RGBColor(0xFF, 0xFF, 0xFF) if i == 0 else BLACK)
                    if j < len(lines) - 1:
                        r.add_break()
        set_widths(t, [1.8, 4.0])
        for row in t.rows:
            row.height = Cm(0.95)
        # the cover is its own section, centred vertically, so the space above and below is equal
        from docx.enum.section import WD_SECTION

        d.add_section(WD_SECTION.NEW_PAGE)
        cover_pr = d.sections[0]._sectPr
        va = OxmlElement("w:vAlign")
        va.set(qn("w:val"), "center")
        anchor = cover_pr.find(qn("w:titlePg"))
        if anchor is None:
            anchor = cover_pr.find(qn("w:docGrid"))
        if anchor is not None:
            anchor.addprevious(va)
        else:
            cover_pr.append(va)
        d.sections[-1].different_first_page_header_footer = False

    def heading(self, text, level=1, new_page=False):
        if level == 1 and self.chapter_pages:
            self.flush_figures()
            if self.orient == "L":
                self._start_page("P")
                self._break_next = False
            brk = self.orient == "P" and self._h1 and self._last_was_fig()
            self._h1 += 1
        else:
            brk = False
        h = self.d.add_heading(level=level)
        if getattr(self, "_toc_break", False):
            new_page, self._toc_break = True, False
        if brk or new_page:
            h.paragraph_format.page_break_before = True
        r = h.add_run(text)
        _font(r, {1: 18, 2: 16, 3: 14}[level], True, color=BLACK)
        self.heads.append((level, text))
        # a bookmark around the heading, so that the contents page can link to it
        n = len(self.heads)
        name = f"_Toc{100000 + n}"
        if not hasattr(self, "marks"):
            self.marks = {}
        self.marks[len(self.heads) - 1] = name
        bs = OxmlElement("w:bookmarkStart")
        bs.set(qn("w:id"), str(n))
        bs.set(qn("w:name"), name)
        be = OxmlElement("w:bookmarkEnd")
        be.set(qn("w:id"), str(n))
        r._r.addprevious(bs)
        r._r.addnext(be)
        return h

    def p(self, text, size=12, align=None, after=0, italic=False):
        par = self.d.add_paragraph()
        par.paragraph_format.space_before = Pt(6)
        par.paragraph_format.space_after = Pt(0)
        par.paragraph_format.line_spacing = 1.15
        if align == "c":
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if align == "j":
            par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        return rich(par, text, size, italic=italic)

    def bullets(self, items, size=12, numbered=False):
        for i, it in enumerate(items):
            par = self.d.add_paragraph(style="List Number" if numbered else "List Bullet")
            par.paragraph_format.space_before = Pt(6)
            par.paragraph_format.space_after = Pt(0)
            par.paragraph_format.line_spacing = 1.15
            rich(par, it, size)

    def caption(self, kind, text, before=False):
        par = self.d.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        # a table caption sits 6 pt below the text above and 6 pt above its table;
        # a figure caption sits right under its figure
        par.paragraph_format.space_after = Pt(6 if before else 0)
        par.paragraph_format.space_before = Pt(6 if before else 2)
        if before:
            par.paragraph_format.keep_with_next = True
        if kind == "Table":
            self.tn += 1
            n = self.tn
        else:
            self.fn += 1
            n = self.fn
        r = par.add_run(f"{kind} {n}. ")
        _font(r, 10, True)
        rich(par, text, 10)
        return n

    def table(
        self,
        header,
        rows,
        widths,
        caption=None,
        size=9.5,
        head_fill="1F3864",
        first_bold=False,
        align=None,
        zebra=False,
    ):
        if caption:
            self.caption("Table", caption, before=True)
        widths = fit_widths(header, rows, widths, first_bold)
        t = self.d.add_table(rows=1, cols=len(header))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        borders(t)
        cell_margins(t)
        t.autofit = False
        hdr = t.rows[0]
        repeat_header(hdr)
        no_split(hdr)
        for i, h in enumerate(header):
            c = hdr.cells[i]
            shade(c, head_fill)
            par = c.paragraphs[0]
            par.paragraph_format.space_before = Pt(3)
            par.paragraph_format.space_after = Pt(3)
            r = par.add_run(h)
            _font(r, size, True, color=RGBColor(0xFF, 0xFF, 0xFF))
        for ri, row in enumerate(rows):
            cells = t.add_row().cells
            # short rows stay whole; long rows may continue on the next page instead of
            # leaving a blank gap at the bottom of this one
            if sum(len(str(v)) for v in row) < 220:
                no_split(t.rows[-1])
            for i, v in enumerate(row):
                par = cells[i].paragraphs[0]
                par.paragraph_format.space_before = Pt(3)
                par.paragraph_format.space_after = Pt(3)
                par.paragraph_format.line_spacing = 1.1
                if align and align[i] == "c":
                    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
                txt = str(v)
                color = BLACK
                if txt == "Pass (baseline)" or txt == "Partial":
                    color = RGBColor(0x9C, 0x57, 0x00)
                elif txt.startswith("Pass"):
                    color = RGBColor(0x1E, 0x6B, 0x34)
                elif txt in ("Fail", "Open"):
                    color = RGBColor(0xC0, 0x00, 0x00)
                lines = txt.split("\n")
                for j, l in enumerate(lines):
                    rich(
                        par,
                        l,
                        size,
                        color=color,
                        bold=(first_bold and i == 0) or txt.startswith("Pass") or txt == "Partial",
                    )
                    if j < len(lines) - 1:
                        par.add_run().add_break()
                if zebra and ri % 2:
                    shade(cells[i], "F2F2F2")
        set_widths(t, widths)
        return t

    def _cached(self, path):
        im = Image.open(path)
        w, h = im.size
        import hashlib

        os.makedirs(str(config.BUILD / "figcache"), exist_ok=True)
        p2 = (
            str(config.BUILD / "figcache")
            + "/"
            + hashlib.md5((path + str(os.path.getmtime(path)) + "trim").encode()).hexdigest()
            + ".png"
        )
        if not os.path.exists(p2):
            if w > 2600 or h > 3400:
                k = min(2600 / w, 3400 / h)
                im = im.resize((int(w * k), int(h * k)), Image.LANCZOS)
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1] if im.mode in ("RGBA", "LA") else None)
            # trim the empty margin round the drawing, so it can be printed larger
            from PIL import ImageChops

            diff = ImageChops.difference(bg, Image.new("RGB", bg.size, "white")).convert("L")
            box = diff.point(lambda v: 255 if v > 12 else 0).getbbox()
            if box:
                pad = 12
                bg = bg.crop(
                    (
                        max(0, box[0] - pad),
                        max(0, box[1] - pad),
                        min(bg.width, box[2] + pad),
                        min(bg.height, box[3] + pad),
                    )
                )
            bg.quantize(colors=96, method=Image.Quantize.MEDIANCUT).save(p2, optimize=True)
        return p2

    def _last_was_fig(self):
        body = self.d.element.body
        kids = [k for k in body.iterchildren() if k.tag.endswith("}p") or k.tag.endswith("}tbl")]
        for k in reversed(kids[-3:]):
            if k.xpath(".//w:drawing"):
                return True
        return False

    def _place(self, path, caption, wi, before=None):
        par = self.d.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.keep_with_next = True
        par.paragraph_format.space_before = Pt(6) if before is None else Pt(6 + before * 72)
        par.paragraph_format.space_after = Pt(0)
        if getattr(self, "_break_next", False):
            par.paragraph_format.page_break_before = True
            self._break_next = False
        par.add_run().add_picture(path, width=Inches(wi))
        self.caption("Figure", caption)

    def figure(self, path, caption, width=6.3, max_h=8.0, own_page=False, kind=None):
        """own_page: when laid out at the end of a chapter, never share a page with text."""
        if self.defer:
            self.pending.append((path, caption, own_page, kind))
            return
        p2 = self._cached(path)
        w, h = Image.open(p2).size
        wi = width
        hi = wi * h / w
        if hi > max_h:
            wi = max_h * w / h
        self._place(p2, caption, wi)

    # text area of a page in inches (width, height): A4 less the margins
    AREA = {"P": (6.46, 9.96), "L": (9.88, 6.54)}
    room = {}  # free height left on the page at each flush point, measured on a first build
    measure = False

    def _cap_h(self, caption, width):
        chars = len(caption) + 12
        lines = -(-chars // int(width * 14.5))
        return (8 + lines * 13.8) / 72 + 0.1

    def _fit(self, w, h, box_w, box_h, caption):
        k = min(box_w / w, (box_h - 0.3 - self._cap_h(caption, box_w)) / h)
        return w * k

    def _start_page(self, orient):
        if orient == "L":
            if self.orient != "L":
                self._new_section(True)
            else:
                self._break_next = True
        else:
            if self.orient == "L":
                self._new_section(False)
            else:
                self._break_next = True
        self.orient = orient

    def flush_figures(self):
        """Lay out the waiting figures at the end of a chapter. The first one goes in the space
        left under the text when it shows almost as large there; each other one fills a page in
        the orientation that shows it largest, and two wide, short figures share a page."""
        figs, self.pending = self.pending, []
        if not figs:
            return
        self._flushes = getattr(self, "_flushes", 0) + 1
        n = self._flushes
        if self.measure:
            par = self.d.add_paragraph()
            par.paragraph_format.space_before = Pt(0)
            r = par.add_run(f"QQF{n}QQ")
            r.font.size = Pt(2)
        items = []
        for path, caption, own, want in figs:
            p2 = self._cached(path)
            w, h = Image.open(p2).size
            PW, PH = self.AREA["P"]
            LW, LH = self.AREA["L"]
            wp = self._fit(w, h, PW, PH, caption)
            wl = self._fit(w, h, LW, LH, caption)
            wh = self._fit(w, h, PW, PH / 2 - 0.05, caption)
            items.append([p2, caption, w, h, {"P": wp, "L": wl, "H": wh}, want, own])
        area = lambda it, k: it[4][k] ** 2 * it[3] / it[2]
        for it in items:
            best = max(area(it, "P"), area(it, "L"))
            if it[5]:  # the caller chose the layout (a chart drawn at half-page size)
                continue
            it[5] = (
                "H"
                if area(it, "H") >= 0.85 * best
                else ("P" if area(it, "P") >= area(it, "L") else "L")
            )
            if it[6] and it[5] == "H":
                it[5] = "P" if area(it, "P") >= area(it, "L") else "L"
        i = 0
        free = self.room.get(n, 0) if self.orient == "P" else 0
        if free > 2.0:

            def score(it):
                if it[6]:
                    return 0, 0
                wf = self._fit(it[2], it[3], self.AREA["P"][0], free, it[1])
                if it[5] == "H":  # a half-page figure goes there only at (almost) its full size
                    r = wf**2 * it[3] / it[2] / area(it, "H")
                    return (r if r >= 0.95 else 0), wf
                return wf**2 * it[3] / it[2] / max(area(it, "P"), area(it, "L")), wf

            j = max(range(len(items)), key=lambda j: score(items[j])[0])
            sc, wf = score(items[j])
            if sc >= (0.7 if free < 3.5 else 0.4):
                items.insert(0, items.pop(j))
                p2, cap, w, h, ws, kind, own = items[0]
                self._place(p2, cap, wf)
                i = 1
                if kind == "H" and len(items) > 1 and items[1][5] == "H":
                    free2 = free - wf * h / w - self._cap_h(cap, 6.46) - 0.15
                    q = items[1]
                    wq = self._fit(q[2], q[3], self.AREA["P"][0], free2, q[1])
                    if free2 > 2.0 and wq**2 * q[3] / q[2] >= 0.85 * area(q, "H"):
                        self._place(q[0], q[1], wq)
                        i = 2
        while i < len(items):
            p2, cap, w, h, ws, kind, own = items[i]
            if kind == "H" and i + 1 < len(items) and items[i + 1][5] == "H":
                self._start_page("P")
                self._place(p2, cap, ws["H"])
                q = items[i + 1]
                self._place(q[0], q[1], q[4]["H"])
                i += 2
                continue
            orient = "L" if kind == "L" else "P"
            group = [items[i]]
            used = ws[orient] * h / w + self._cap_h(cap, self.AREA[orient][0]) + 0.1
            i += 1
            # stack the next figures of the same orientation while they fit at full size
            while not own and i < len(items) and items[i][5] == kind and not items[i][6]:
                q = items[i]
                need = q[4][orient] * q[3] / q[2] + self._cap_h(q[1], self.AREA[orient][0]) + 0.1
                if used + need > self.AREA[orient][1] - 0.3:
                    break
                group.append(q)
                used += need
                i += 1
            self._start_page(orient)
            # centre the figures on the page: equal white space above and below
            spare = self.AREA[orient][1] - 0.45 - used
            top = max(0.0, spare / 2) if spare > 0.25 else 0.0
            for k, q in enumerate(group):
                self._place(q[0], q[1], q[4][orient], before=top if k == 0 else None)

    def _new_section(self, landscape):
        from docx.enum.section import WD_ORIENT, WD_SECTION

        sec = self.d.add_section(WD_SECTION.NEW_PAGE)
        sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
        long, short = Cm(29.7), Cm(21.0)
        sec.page_width, sec.page_height = (long, short) if landscape else (short, long)
        sec.different_first_page_header_footer = False
        return sec

    def figures_landscape(self, figs, width=9.6, max_h=5.75, heading=None):
        """One or more wide figures, each on a landscape page, then back to portrait. A heading
        given here goes on the landscape page, above the first figure."""
        self._new_section(True)
        for h in [heading] if heading and isinstance(heading[0], str) else heading or []:
            self.heading(*h)
            max_h -= 0.45
        for i, (path, caption) in enumerate(figs):
            if i:
                self.page_break()
            self.figure(path, caption, width=width, max_h=max_h)
        self._new_section(False)

    def page_break(self):
        self.d.add_page_break()

    def toc_placeholder(self):
        self.heading_toc = self.d.add_paragraph()
        r = self.heading_toc.add_run("Contents")
        _font(r, 18, True)
        self.heading_toc.paragraph_format.space_before = Pt(0)
        self.toc_par = self.d.add_paragraph()
        self.toc_par.paragraph_format.space_before = Pt(0)
        # the report itself starts on the page after the contents: the next heading opens a page
        # (a page break paragraph would make a blank page when the contents fill their page)
        self._toc_break = True

    def fill_toc(self, pages):
        anchor = self.toc_par
        for idx, (lvl, txt) in enumerate(self.heads):
            if lvl > 2:
                continue
            par = OxmlElement("w:p")
            anchor._p.addnext(par)
            from docx.text.paragraph import Paragraph

            P = Paragraph(par, anchor._parent)
            anchor = P
            # single-spaced so the whole contents list fits on one page at 12 pt
            P.paragraph_format.space_before = Pt(0 if lvl == 2 else 3)
            P.paragraph_format.space_after = Pt(0)
            P.paragraph_format.line_spacing = 1.0
            P.paragraph_format.left_indent = Inches(0.3 * (lvl - 1))
            P.paragraph_format.tab_stops.add_tab_stop(
                Inches(6.35), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS
            )
            hl = OxmlElement("w:hyperlink")
            hl.set(qn("w:anchor"), self.marks[idx])
            hl.set(qn("w:history"), "1")
            P._p.append(hl)
            for t in (txt, "\t" + str(pages.get(txt, ""))):
                r = P.add_run(t)
                _font(r, 12, lvl == 1)
                hl.append(r._r)

    def save(self, path):
        self.d.save(path)


def to_pdf(docx_path, outdir):
    subprocess.run(
        ["soffice", "--headless", "--convert-to", "pdf", "--outdir", outdir, docx_path],
        capture_output=True,
        timeout=300,
    )
    return os.path.join(outdir, os.path.basename(docx_path)[:-5] + ".pdf")


def build_with_toc(make, out_docx):
    """make(pages) returns a Doc. Run twice: the second time with the page of each heading."""
    import pdfplumber

    tmp = str(config.BUILD / "toc")
    os.makedirs(tmp, exist_ok=True)
    d = make(None)
    sum(1 for l, _ in d.heads if l <= 2)
    fake = {t: "00" for _, t in d.heads}
    if d.pending is not None and hasattr(d, "_flushes"):
        Doc.measure, Doc.room = True, {}
        m = make(fake)
        m.save(tmp + "/measure.docx")
        mpdf = to_pdf(tmp + "/measure.docx", tmp)
        room = {}
        with pdfplumber.open(mpdf) as P:
            for pg in P.pages:
                for wd in pg.extract_words():
                    mm = re.fullmatch(r"QQF(\d+)QQ", wd["text"])
                    if mm:
                        room[int(mm.group(1))] = (pg.height - 2.2 / 2.54 * 72 - wd["top"]) / 72
        Doc.measure, Doc.room = False, room
        print("room", {k: round(v, 2) for k, v in room.items()})
    d = make(fake)
    d.save(tmp + "/pass.docx")
    pdf = to_pdf(tmp + "/pass.docx", tmp)
    pages = {}
    with pdfplumber.open(pdf) as P:
        texts = [(i + 1, (pg.extract_text() or "")) for i, pg in enumerate(P.pages)]
    start = 2
    for lvl, t in d.heads:
        if lvl > 2:
            continue
        for i, tx in texts:
            if i < start:
                continue
            lines = [
                l.strip() for l in tx.split("\n") if "....." not in l and l.strip() != "Contents"
            ]
            if t in lines or any(
                (l.startswith(t) and len(l) < len(t) + 3) or (len(l) > 24 and t.startswith(l))
                for l in lines
            ):
                pages[t] = i
                start = i
                break
    d = make(pages)
    d.save(out_docx)
    return pages
