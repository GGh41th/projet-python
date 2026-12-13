"""Generate the written study report (A4 PDF) of the GSM radio-planning mini-project.

Every number, table and chart comes from ``back_end`` at generation time: editing
``params.json`` and re-running ``python make_report.py`` refreshes the whole report.
Charts are drawn by the chart functions of ``make_presentation`` (same visual identity),
written to a temporary directory and embedded in the PDF.

Options: ``--authors "A,B,C,D"`` prints the authors on the title page, ``--out PATH`` changes
the output file and ``--params PATH`` reads another parameter file (params.json is never
modified).
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import math
import re
import tempfile
import unittest
from functools import lru_cache
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import matplotlib
from matplotlib import mathtext  # noqa: F401  (registers the mathtext parser)
from matplotlib.font_manager import FontProperties
from PIL import Image as PILImage
from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, Image,
                                KeepTogether, NextPageTemplate, PageBreak, PageTemplate,
                                Paragraph, Preformatted, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

import back_end as be
import make_presentation as mp
from figures import fmt_num

ROOT = Path(__file__).resolve().parent
OUT_PDF = ROOT / "Report_GSM_Planning_RT5.pdf"
INTERFACE_PNG = ROOT / "docs" / "interface.png"
TESTS_DIR = ROOT / "tests"

COURSE = "RT5 — Network Planning and Optimisation"
TITLE = "Mini-project 2 — GSM Mobile Network Planning with Python"
SHORT_TITLE = "GSM Mobile Network Planning — RT5 Mini-project 2"

ACCENT, INK, MUTED, OK, KO = mp.ACCENT, mp.INK, mp.MUTED, mp.OK, mp.KO
LIGHT, LINE, ACCENT_TINT = "#F5F7FB", mp.LINE, mp.ACCENT_TINT
OK_TINT, KO_TINT = "#DCFCE7", "#FEE2E2"

PAGE_W, PAGE_H = A4
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 20 * mm, 22 * mm, 20 * mm
FRAME_W = PAGE_W - 2 * MARGIN_X

FADING_MARGIN_DB = 8.0       # illustrative shadowing / fading margin (limitations section)
ERLANG_BLOCKING = 0.02       # illustrative grade of service
SECTOR_INTERFERERS = {"3 sectors (120°)": 2, "6 sectors (60°)": 1}

# Standard GSM facts used by the design-rationale section (3GPP TS 45.005, Rappaport).
GSM_CI_REF_DB = 9.0          # reference co-channel C/Ic of the GSM specification
GSM_PLANNING_SIR_DB = 12.0   # usual operator planning target including a fading margin
AMPS_SIR_DB = 18.0           # classic analog AMPS voice-quality threshold (Rappaport)
GSM_CLASS4_MS_DBM = 33.0     # GSM-900 class-4 handset, 2 W
GSM_TS_HALF_RATE = 16        # half-rate calls per carrier
GSM_PRIMARY_CARRIERS = 124   # P-GSM-900: ARFCN 1–124
GSM_EXTENDED_CARRIERS = 174  # E-GSM-900 (adds 10 MHz)
D0_ALTERNATIVES_KM = (0.1, 1.0)

# --------------------------------------------------------------------------
# Fonts (DejaVu ships with matplotlib: portable and covers ≥, √, ², ₀, ⌈ ⌉ …)
# --------------------------------------------------------------------------

_TTF = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
for _name, _file in (("Sans", "DejaVuSans.ttf"), ("Sans-Bold", "DejaVuSans-Bold.ttf"),
                     ("Sans-Italic", "DejaVuSans-Oblique.ttf"),
                     ("Sans-BoldItalic", "DejaVuSans-BoldOblique.ttf"),
                     ("Mono", "DejaVuSansMono.ttf"), ("Mono-Bold", "DejaVuSansMono-Bold.ttf")):
    pdfmetrics.registerFont(TTFont(_name, str(_TTF / _file)))
pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-Bold", italic="Sans-Italic",
                              boldItalic="Sans-BoldItalic")
pdfmetrics.registerFontFamily("Mono", normal="Mono", bold="Mono-Bold", italic="Mono",
                              boldItalic="Mono-Bold")

matplotlib.rcParams["mathtext.fontset"] = "cm"

# --------------------------------------------------------------------------
# Paragraph styles
# --------------------------------------------------------------------------

BODY = ParagraphStyle("body", fontName="Sans", fontSize=9.4, leading=13.6, textColor=INK,
                      alignment=TA_JUSTIFY, spaceAfter=5)
BODY_LEFT = ParagraphStyle("body_left", parent=BODY, alignment=TA_LEFT)
BULLET = ParagraphStyle("bullet", parent=BODY, leftIndent=13, bulletIndent=3, spaceAfter=3,
                        bulletFontName="Sans", bulletColor=ACCENT)
H1 = ParagraphStyle("h1", fontName="Sans-Bold", fontSize=16, leading=20, textColor=ACCENT,
                    spaceBefore=4, spaceAfter=9)
H2 = ParagraphStyle("h2", fontName="Sans-Bold", fontSize=11.5, leading=15, textColor=INK,
                    spaceBefore=9, spaceAfter=5)
CAPTION = ParagraphStyle("caption", fontName="Sans-Italic", fontSize=8.2, leading=11,
                         textColor=MUTED, alignment=TA_JUSTIFY, spaceBefore=3, spaceAfter=10)
TABLE_CAPTION = ParagraphStyle("table_caption", parent=CAPTION, spaceBefore=4, spaceAfter=4)
CELL = ParagraphStyle("cell", fontName="Sans", fontSize=8.2, leading=10.4, textColor=INK)
CELL_R = ParagraphStyle("cell_r", parent=CELL, alignment=TA_RIGHT)
CELL_C = ParagraphStyle("cell_c", parent=CELL, alignment=TA_CENTER)
CELL_HEAD = ParagraphStyle("cell_head", parent=CELL, fontName="Sans-Bold", textColor=colors.white,
                           leading=11.6)
CELL_HEAD_R = ParagraphStyle("cell_head_r", parent=CELL_HEAD, alignment=TA_RIGHT)
CELL_HEAD_C = ParagraphStyle("cell_head_c", parent=CELL_HEAD, alignment=TA_CENTER)
CELL_MONO = ParagraphStyle("cell_mono", parent=CELL, fontName="Mono", fontSize=7.6, leading=10)
CODE = ParagraphStyle("code", fontName="Mono", fontSize=8.4, leading=11.2, textColor=INK)
TOC_STYLES = [
    ParagraphStyle("toc0", fontName="Sans-Bold", fontSize=9.8, leading=12.6, textColor=INK,
                   leftIndent=0, firstLineIndent=0, spaceBefore=3),
    ParagraphStyle("toc1", fontName="Sans", fontSize=8.8, leading=11, textColor=INK,
                   leftIndent=16, firstLineIndent=0),
]


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def num(x: float) -> str:
    return mp.num(x)


def tex_num(x: float, digits: int = 2) -> str:
    """fmt_num for mathtext: keeps the comma thousands separator without extra spacing."""
    return fmt_num(x, digits).replace(",", "{,}")


def verdict(ok: bool, yes: str = "compliant", no: str = "non-compliant") -> str:
    return f'<font color="{OK if ok else KO}"><b>{yes if ok else no}</b></font>'


def sector_gain_db(interferers: int) -> float:
    return 10 * math.log10(be.N_INTERFERERS / interferers)


def erlang_b(traffic: float, channels: int) -> float:
    b = 1.0
    for k in range(1, channels + 1):
        b = traffic * b / (k + traffic * b)
    return b


def erlang_capacity(channels: int, blocking: float) -> float:
    """Offered traffic (Erlang) giving the target blocking on ``channels`` (bisection)."""
    lo, hi = 0.0, max(1.0, channels * 3.0)
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if erlang_b(mid, channels) < blocking else (lo, mid)
    return lo


class Numbering:
    """Figure / table / equation numbers; the story is built twice so references are final."""

    def __init__(self, known: dict[tuple[str, str], Any] | None = None):
        self.known = known or {}
        self.assigned: dict[tuple[str, str], Any] = {}
        self.counters: dict[str, int] = {}

    def new(self, kind: str, key: str) -> int:
        self.counters[kind] = self.counters.get(kind, 0) + 1
        self.assigned[(kind, key)] = self.counters[kind]
        return self.counters[kind]

    def set(self, kind: str, key: str, value: str) -> None:
        self.assigned[(kind, key)] = value

    def ref(self, kind: str, key: str) -> str:
        n = self.assigned.get((kind, key)) or self.known.get((kind, key))
        return str(n) if n else "?"


@lru_cache(maxsize=None)
def _math_png(tex: str, size: float) -> tuple[bytes, int, int]:
    buf = io.BytesIO()
    with matplotlib.rc_context({"savefig.transparent": True}):
        mathtext.math_to_image(f"${tex}$", buf, prop=FontProperties(size=size), dpi=300,
                               format="png", color=INK)
    data = buf.getvalue()
    with PILImage.open(io.BytesIO(data)) as img:
        return data, img.width, img.height


def math_image(tex: str, size: float = 11.5) -> Image:
    data, w, h = _math_png(tex, size)
    scale = 72 / 300
    return Image(io.BytesIO(data), width=w * scale, height=h * scale)


def picture(path: Path, max_w: float, max_h: float) -> Image:
    with PILImage.open(path) as img:
        ratio = img.height / img.width
    w = min(max_w, max_h / ratio)
    return Image(str(path), width=w, height=w * ratio)


class Heading(Paragraph):
    """Paragraph registered in the table of contents and the PDF outline."""

    def __init__(self, text: str, style: ParagraphStyle, level: int, key: str):
        super().__init__(text, style)
        self.toc_level, self.toc_key, self.toc_text = level, key, text


class ColorBar(Flowable):
    """Thin accent rule."""

    def __init__(self, width: float, height: float = 1.2, color: str = ACCENT):
        super().__init__()
        self.width, self.height, self.color = width, height, color

    def draw(self):
        self.canv.setFillColor(colors.HexColor(self.color))
        self.canv.rect(0, 0, self.width, self.height, stroke=0, fill=1)


# --------------------------------------------------------------------------
# Document template: header, footer "X / Y", TOC notifications, outline
# --------------------------------------------------------------------------

class NumberedCanvas(rl_canvas.Canvas):
    """Defers page output so the footer can print the total page count."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._pages: list[dict[str, Any]] = []

    def showPage(self):
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._pages)
        for state in self._pages:
            self.__dict__.update(state)
            if self._pageNumber > 1:
                self.setFont("Sans", 8)
                self.setFillColor(colors.HexColor(MUTED))
                self.drawRightString(PAGE_W - MARGIN_X, 11 * mm, f"{self._pageNumber} / {total}")
            super().showPage()
        super().save()


class ReportDoc(BaseDocTemplate):
    def __init__(self, out: Path, generated: str, source: str, **kwargs):
        super().__init__(str(out), pagesize=A4, leftMargin=MARGIN_X, rightMargin=MARGIN_X,
                         topMargin=MARGIN_TOP, bottomMargin=MARGIN_BOTTOM, **kwargs)
        self.generated, self.source = generated, source
        frame = Frame(MARGIN_X, MARGIN_BOTTOM, FRAME_W, PAGE_H - MARGIN_TOP - MARGIN_BOTTOM,
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="body")
        self.addPageTemplates([
            PageTemplate("title", frames=[frame], onPage=self._title_page),
            PageTemplate("body", frames=[frame], onPage=self._body_page),
        ])

    def _title_page(self, canv, _doc):
        canv.saveState()
        canv.setFillColor(colors.HexColor(ACCENT))
        canv.rect(0, 0, 9 * mm, PAGE_H, stroke=0, fill=1)
        canv.restoreState()

    def _body_page(self, canv, _doc):
        canv.saveState()
        canv.setFont("Sans", 8)
        canv.setFillColor(colors.HexColor(MUTED))
        y = PAGE_H - 13 * mm
        canv.drawString(MARGIN_X, y, SHORT_TITLE)
        canv.drawRightString(PAGE_W - MARGIN_X, y, "Study report")
        canv.setStrokeColor(colors.HexColor(ACCENT))
        canv.setLineWidth(0.8)
        canv.line(MARGIN_X, y - 2.6 * mm, PAGE_W - MARGIN_X, y - 2.6 * mm)
        canv.setStrokeColor(colors.HexColor(LINE))
        canv.setLineWidth(0.5)
        canv.line(MARGIN_X, 15 * mm, PAGE_W - MARGIN_X, 15 * mm)
        canv.drawString(MARGIN_X, 11 * mm, f"Generated {self.generated} from {self.source}")
        canv.restoreState()

    def afterFlowable(self, flowable):
        if isinstance(flowable, Heading):
            key = flowable.toc_key
            self.canv.bookmarkPage(key)
            plain = re.sub(r"<[^>]+>", "", flowable.toc_text)
            self.canv.addOutlineEntry(plain.replace("&amp;", "&").replace("&nbsp;", " "),
                                      key,
                                      level=flowable.toc_level, closed=False)
            self.notify("TOCEntry", (flowable.toc_level, flowable.toc_text, self.page, key))


# --------------------------------------------------------------------------
# Story building blocks
# --------------------------------------------------------------------------

class Story:
    def __init__(self, numbering: Numbering):
        self.items: list[Any] = []
        self.n = numbering
        self._h1 = 0
        self._h2 = 0

    # Text -----------------------------------------------------------------
    def h1(self, title: str, numbered: bool = True, key: str | None = None,
           new_page: bool = False):
        """Major heading; starts a new page if forced or if less than ~1/3 page is left."""
        if new_page:
            self.items.append(PageBreak())
        else:
            self.items.append(CondPageBreak(95 * mm))
            self.items.append(Spacer(1, 12))
        if numbered:
            self._h1 += 1
            self._h2 = 0
            if key:
                self.n.set("sec", key, str(self._h1))
            title = f"{self._h1}&nbsp;&nbsp;{title}"
        self.items.append(Heading(title, H1, 0, key or f"h1-{len(self.items)}"))
        self.items.append(ColorBar(FRAME_W, 0.8))
        self.items.append(Spacer(1, 7))

    def h2(self, title: str, key: str | None = None):
        self._h2 += 1
        number = f"{self._h1}.{self._h2}"
        if key:
            self.n.set("sec", key, number)
        self.items.append(CondPageBreak(40 * mm))
        self.items.append(Heading(f"{number}&nbsp;&nbsp;{title}", H2, 1,
                                  f"h2-{len(self.items)}"))

    def sec(self, *keys: str) -> str:
        """Report section reference(s), e.g. "§5.2" or "§2, §3"."""
        return ", ".join(f"§{self.n.ref('sec', k)}" for k in keys)

    def p(self, text: str, style: ParagraphStyle = BODY):
        self.items.append(Paragraph(text, style))

    def bullets(self, items: list[str]):
        for text in items:
            self.items.append(Paragraph(text, BULLET, bulletText="•"))
        self.items.append(Spacer(1, 3))

    def space(self, h: float = 4):
        self.items.append(Spacer(1, h))

    # Equations ------------------------------------------------------------
    def equation(self, key: str, lines: list[str], note: str | None = None):
        """Numbered equation box: generic formula then substituted values (mathtext)."""
        number = self.n.new("eq", key)
        rows = [[math_image(line), Paragraph(f"({number})" if k == 0 else "", CELL_R)]
                for k, line in enumerate(lines)]
        if note:
            rows.append([Paragraph(note, ParagraphStyle("eqnote", parent=CELL, textColor=MUTED)),
                         ""])
        t = Table(rows, colWidths=[FRAME_W - 26 * mm, 18 * mm], hAlign="LEFT")
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(ACCENT_TINT)),
            ("LINEBEFORE", (0, 0), (0, -1), 2.2, colors.HexColor(ACCENT)),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (0, -1), "LEFT"),
            ("LEFTPADDING", (0, 0), (0, -1), 12),
            ("TOPPADDING", (0, 0), (-1, -1), 3.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ("TOPPADDING", (0, 0), (-1, 0), 7),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
        ]))
        self.items.append(KeepTogether([t]))
        self.items.append(Spacer(1, 7))

    def eq(self, key: str) -> str:
        return f"Eq. ({self.n.ref('eq', key)})"

    # Figures / tables -----------------------------------------------------
    def figure(self, key: str, path: Path, caption: str, width: float = FRAME_W,
               max_h: float = 120 * mm):
        number = self.n.new("fig", key)
        img = picture(path, width, max_h)
        self.items.append(KeepTogether([
            Spacer(1, 2), img,
            Paragraph(f"<b>Figure {number}.</b> {caption}", CAPTION)]))

    def fig(self, key: str) -> str:
        return f"Figure {self.n.ref('fig', key)}"

    def table(self, key: str, caption: str, rows: list[list[Any]], widths: list[float],
              align: list[str] | None = None, highlight: set[int] | None = None,
              fills: dict[tuple[int, int], str] | None = None, keep: bool = True,
              font_size: float | None = None):
        """``rows[0]`` is the header; widths in mm; align per column: L / R / C."""
        number = self.n.new("tab", key)
        align = align or ["L"] * len(widths)
        body_styles = {"L": CELL, "R": CELL_R, "C": CELL_C}
        head_styles = {"L": CELL_HEAD, "R": CELL_HEAD_R, "C": CELL_HEAD_C}
        if font_size:
            body_styles = {k: ParagraphStyle(f"{k}{font_size}", parent=s, fontSize=font_size,
                                             leading=font_size * 1.28)
                           for k, s in body_styles.items()}
            head_styles = {k: ParagraphStyle(f"h{k}{font_size}", parent=s, fontSize=font_size,
                                             leading=font_size * 1.28)
                           for k, s in head_styles.items()}

        def cell(value: Any, col: int, head: bool):
            if isinstance(value, Flowable):
                return value
            style = (head_styles if head else body_styles)[align[col]]
            return Paragraph(str(value), style)

        data = [[cell(v, c, r == 0) for c, v in enumerate(row)] for r, row in enumerate(rows)]
        scale = FRAME_W / (sum(widths) * mm) if sum(widths) * mm > FRAME_W else 1
        t = Table(data, colWidths=[w * mm * scale for w in widths], repeatRows=1, hAlign="LEFT")
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(ACCENT)),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(LIGHT)]),
            ("LINEBELOW", (0, -1), (-1, -1), 0.8, colors.HexColor(ACCENT)),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 3.2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
            ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
        ]
        for r in highlight or set():
            style.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor(ACCENT_TINT)))
            style.append(("LINEBEFORE", (0, r), (0, r), 2.2, colors.HexColor(ACCENT)))
        for (r, c), color in (fills or {}).items():
            style.append(("BACKGROUND", (c, r), (c, r), colors.HexColor(color)))
        t.setStyle(TableStyle(style))
        cap = Paragraph(f"<b>Table {number}.</b> {caption}", TABLE_CAPTION)
        if keep:
            self.items.append(KeepTogether([cap, t]))
        else:
            self.items.append(cap)
            self.items.append(t)
        self.items.append(Spacer(1, 9))

    def tab(self, key: str) -> str:
        return f"Table {self.n.ref('tab', key)}"

    def callout(self, text: str, color: str = ACCENT, tint: str = ACCENT_TINT):
        t = Table([[Paragraph(text, BODY_LEFT)]], colWidths=[FRAME_W])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(tint)),
            ("LINEBEFORE", (0, 0), (0, -1), 2.6, colors.HexColor(color)),
            ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        self.items.append(KeepTogether([t]))
        self.items.append(Spacer(1, 8))


def kpi_cards(cards: list[tuple[str, str, str]]) -> Table:
    """Row of key indicators: (value, label, colour)."""
    value_style = ParagraphStyle("kv", fontName="Sans-Bold", fontSize=14, leading=17,
                                 textColor=INK)
    label_style = ParagraphStyle("kl", fontName="Sans", fontSize=7.8, leading=10,
                                 textColor=MUTED)
    gap = 3 * mm
    w = (FRAME_W - gap * (len(cards) - 1)) / len(cards)
    cells, widths, style = [], [], []
    for k, (value, label, color) in enumerate(cards):
        if k:
            cells.append("")
            widths.append(gap)
        col = len(cells)
        cells.append([Paragraph(value, value_style), Paragraph(label, label_style)])
        widths.append(w)
        style += [("BACKGROUND", (col, 0), (col, 0), colors.HexColor(LIGHT)),
                  ("LINEBEFORE", (col, 0), (col, 0), 3, colors.HexColor(color))]
    t = Table([cells], colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle(style + [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return t


def swatch(color: str) -> Table:
    t = Table([[""]], colWidths=[9 * mm], rowHeights=[4.2 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(color)),
                           ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor(color))]))
    return t


def architecture_drawing() -> Drawing:
    """params.json → back_end → front-end / exports, as a vector diagram."""
    w, h = FRAME_W, 62 * mm
    d = Drawing(w, h)
    ink, accent = colors.HexColor(INK), colors.HexColor(ACCENT)

    def box(x, y, bw, bh, title, sub, fill=ACCENT_TINT, stroke=ACCENT):
        d.add(Rect(x, y, bw, bh, rx=4, ry=4, fillColor=colors.HexColor(fill),
                   strokeColor=colors.HexColor(stroke), strokeWidth=0.9))
        d.add(String(x + bw / 2, y + bh - 14, title, fontName="Sans-Bold", fontSize=8.8,
                     fillColor=ink, textAnchor="middle"))
        for k, line in enumerate(sub):
            d.add(String(x + bw / 2, y + bh - 26 - 9.5 * k, line, fontName="Sans", fontSize=7,
                         fillColor=colors.HexColor(MUTED), textAnchor="middle"))

    def arrow(x1, y1, x2, y2):
        d.add(Line(x1, y1, x2, y2, strokeColor=accent, strokeWidth=1.2))
        ang = math.atan2(y2 - y1, x2 - x1)
        s = 5
        d.add(Polygon([x2, y2, x2 - s * math.cos(ang - 0.4), y2 - s * math.sin(ang - 0.4),
                       x2 - s * math.cos(ang + 0.4), y2 - s * math.sin(ang + 0.4)],
                      fillColor=accent, strokeColor=accent, strokeWidth=0.5))

    bh = 44
    mid = h / 2 - bh / 2
    box(0, mid, 88, bh, "params.json", ["inputs", "(edited / saved)"], fill="#FFFFFF")
    box(112, mid - 8, 118, bh + 16, "back_end.py", ["validation, §4 models,", "allocation, hex map,",
                                                    "comparisons"], fill=ACCENT_TINT)
    outs = [
        ("front_end.py + static/", ["local web UI (HTTP + JSON API)"]),
        ("figures.py", ["annotated PNG cell plan"]),
        ("make_presentation.py", ["PowerPoint deck (.pptx)"]),
        ("make_report.py", ["this PDF report"]),
    ]
    ox, ow, obh, gap = 268, w - 268, 33, 6
    total = len(outs) * obh + (len(outs) - 1) * gap
    top = h / 2 + total / 2
    arrow(88, h / 2, 112, h / 2)
    for k, (title, sub) in enumerate(outs):
        y = top - (k + 1) * obh - k * gap
        box(ox, y, ow, obh, title, sub, fill="#FFFFFF", stroke=LINE if k else ACCENT)
        arrow(230, h / 2, ox, y + obh / 2)
    return d


# --------------------------------------------------------------------------
# Data preparation
# --------------------------------------------------------------------------

def param_value(spec: dict[str, Any], value: Any) -> str:
    if spec["key"] == "PL_d0_dB" and value is None:
        return "null (free space)"
    if spec["key"] == "allocation":
        return str(value)
    if isinstance(value, float) and not value.is_integer():
        return fmt_num(value, 3).rstrip("0").rstrip(".")
    return fmt_num(value, 0)


def run_unit_tests() -> dict[str, Any] | None:
    if not TESTS_DIR.is_dir():
        return None
    suite = unittest.TestLoader().discover(str(TESTS_DIR))
    cases: list[unittest.TestCase] = []

    def walk(s):
        for t in s:
            if isinstance(t, unittest.TestSuite):
                walk(t)
            else:
                cases.append(t)
    walk(suite)  # before running: the runner releases the tests it has executed
    ids = [(type(t).__name__, t.id()) for t in cases]
    result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    failed = {test.id() for test, _ in result.failures + result.errors}
    classes: dict[str, dict[str, Any]] = {}
    for cls, test_id in ids:
        entry = classes.setdefault(cls, {"tests": [], "failed": 0})
        entry["tests"].append(test_id.rsplit(".", 1)[-1])
        entry["failed"] += test_id in failed
    return {"run": result.testsRun, "failed": len(failed), "classes": classes}


def gather(params: dict[str, Any]) -> dict[str, Any]:
    res = be.compute(params)
    p = res["params"]
    core, cluster = res["core"], res["cluster"]
    n_min = cluster["N_min_for_SIR"]
    n_rec = n_min if n_min is not None and n_min <= p["N_f"] else p["N"]
    table_motifs = [be.compute_core(p, n_cluster=n) for n in mp.TABLE_MOTIFS if n <= p["N_f"]]
    density_cores = list(table_motifs)
    if p["N"] not in {c["N"] for c in density_cores}:
        density_cores = sorted(density_cores + [core], key=lambda c: c["N"])
    return {
        "res": res, "p": p, "core": core, "link": res["link"], "cluster": cluster,
        "n_min": n_min, "n_rec": n_rec, "rec": be.compute_core(p, n_cluster=n_rec),
        "table_motifs": table_motifs, "motifs": res["comparison"]["motifs"],
        "density_cores": density_cores, "envs": res["comparison"]["environments"],
        "tests": run_unit_tests(),
    }


def make_charts(d: dict[str, Any], chart_dir: Path) -> dict[str, Any]:
    """Chart PNGs from make_presentation, redirected to a private directory."""
    mp.CHART_DIR = chart_dir
    p, res = d["p"], d["res"]
    charts: dict[str, Any] = {
        "pl": mp.chart_path_loss(res),
        "alloc": mp.chart_allocation(p),
        "sir": mp.chart_sir(p, d["motifs"]),
        "density": (mp.chart_density(p, d["table_motifs"])
                    if p["T_act"] > 0 and d["table_motifs"] else None),
        "env": mp.chart_environments(d["envs"]),
    }
    plans = [mp.chart_plan(p, p["N"])]
    if not d["core"]["SIR_ok"] and d["n_rec"] != p["N"]:
        plans.append(mp.chart_plan(p, d["n_rec"]))
    charts["plans"] = plans
    return charts


# --------------------------------------------------------------------------
# Report sections
# --------------------------------------------------------------------------

def title_page(s: Story, d: dict[str, Any], authors: list[str], generated: str):
    p, core = d["p"], d["core"]
    s.items.append(Spacer(1, 38 * mm))
    s.p(COURSE.upper(), ParagraphStyle("course", fontName="Sans-Bold", fontSize=10, leading=14,
                                       textColor=ACCENT))
    s.space(6)
    s.p("Mini-project 2", ParagraphStyle("mp", fontName="Sans", fontSize=15, leading=20,
                                         textColor=MUTED))
    s.p("GSM Mobile Network Planning with Python",
        ParagraphStyle("title", fontName="Sans-Bold", fontSize=27, leading=33, textColor=INK))
    s.space(6)
    s.items.append(ColorBar(60 * mm, 2.4))
    s.space(12)
    s.p("Study report — radio models, cell plan, interference validation and dimensioning",
        ParagraphStyle("sub", fontName="Sans", fontSize=12, leading=17, textColor=INK))
    s.space(26)
    s.items.append(kpi_cards([
        (f"{fmt_num(core['R_km'])} km", "Cell radius R", ACCENT),
        (f"N = {p['N']}", "Configured cluster", ACCENT),
        (f"{fmt_num(core['SIR_dB'], 1)} dB", f"SIR — {'compliant' if core['SIR_ok'] else 'below'} "
         f"{fmt_num(p['SIR_min_dB'], 1)} dB", OK if core["SIR_ok"] else KO),
        (f"N = {d['n_rec']}", "Recommended cluster", OK if d["rec"]["SIR_ok"] else KO),
    ]))
    s.items.append(Spacer(1, 60 * mm))
    meta = ParagraphStyle("meta", fontName="Sans", fontSize=10.5, leading=16, textColor=INK)
    if authors:
        s.p(f"<b>Authors:</b> {escape(', '.join(authors))}", meta)
    s.p(f"<b>Course:</b> {escape(COURSE)}", meta)
    s.p(f"<b>Date:</b> {generated}", meta)
    s.items.append(NextPageTemplate("body"))


def toc_page(s: Story):
    s.items.append(PageBreak())
    s.items.append(Paragraph("Contents", H1))
    s.items.append(ColorBar(FRAME_W, 0.8))
    s.space(10)
    toc = TableOfContents()
    toc.levelStyles = TOC_STYLES
    toc.dotsMinLevel = 0
    s.items.append(toc)


def executive_summary(s: Story, d: dict[str, Any]):
    p, core, rec, link = d["p"], d["core"], d["rec"], d["link"]
    n_min = d["n_min"]
    s.h1("Executive summary", numbered=False, key="exec", new_page=True)
    s.items.append(kpi_cards([
        (f"{fmt_num(core['R_km'])} km", "Cell radius R (link budget)", ACCENT),
        (f"{fmt_num(core['D_km'])} km", f"Reuse distance D (N = {p['N']})", ACCENT),
        (f"{fmt_num(core['SIR_dB'])} dB", f"SIR at N = {p['N']} vs "
         f"{fmt_num(p['SIR_min_dB'], 1)} dB required", OK if core["SIR_ok"] else KO),
        (f"{num(rec['active'])} / {rec['channels_min']}",
         f"Active users vs channels per cell (N = {rec['N']})",
         OK if rec["capacity_ok"] else KO),
    ]))
    s.space(10)
    s.p(f"This report documents the radio pre-dimensioning of a GSM network carried out with the "
        f"Python tool developed for the mini-project. With the parameters of "
        f"<font face='Mono'>params.json</font> (f = {fmt_num(p['f_port_MHz'], 0)} MHz, "
        f"N<sub>f</sub> = {p['N_f']} channels, n = {fmt_num(p['Pathloss_exp'], 1)}), the main "
        "findings are:")
    sir_line = (f"<b>Interference.</b> The configured cluster N = {p['N']} gives D = "
                f"{fmt_num(core['D_km'])} km and SIR = {fmt_num(core['SIR_dB'])} dB, which is "
                f"{verdict(core['SIR_ok'])} with the {fmt_num(p['SIR_min_dB'], 1)} dB threshold "
                f"(margin {fmt_num(core['SIR_margin_dB'])} dB). ")
    if n_min is None:
        sir_line += "No cluster size up to N = 100 reaches the threshold with this exponent."
    elif n_min == p["N"]:
        sir_line += "It is also the smallest compliant cluster size."
    else:
        sir_line += (f"The smallest compliant cluster is <b>N = {n_min}</b> "
                     f"({fmt_num(be.sir_db(n_min, p['Pathloss_exp']))} dB).")
    cap_bound = rec["sites_capacity"] > rec["sites_coverage"]
    s.bullets([
        f"<b>Coverage.</b> The worst-case ({link['limiting_link']}) link budget allows "
        f"MAPL = {fmt_num(link['MAPL'])} dB, hence a cell radius R = {fmt_num(core['R_km'])} km "
        f"and a cell area of {fmt_num(core['area_km2'], 1)} km².",
        sir_line,
        f"<b>Capacity.</b> A cell holds {num(rec['subscribers'])} subscribers, i.e. "
        f"{num(rec['active'])} simultaneously active users, for {rec['channels_min']} guaranteed "
        f"channels per cell with N = {rec['N']}: capacity is "
        + (verdict(True, "sufficient") + f" (load {fmt_num(rec['load'] * 100, 0)} %)."
           if rec["capacity_ok"] else
           verdict(False, no="insufficient") + f" (demand ≈ {fmt_num(rec['load'], 1)} × "
           "the channels available)."),
        f"<b>Sites.</b> Serving {fmt_num(p['zone_km2'], 0)} km² needs "
        f"{fmt_num(rec['sites_coverage'], 0)} sites for coverage and "
        f"{fmt_num(rec['sites_capacity'], 0)} sites for capacity: the network is "
        f"<b>{'capacity' if cap_bound else 'coverage'}-limited</b>.",
        f"<b>Design rationale</b> ({s.sec('rationale')}). N is a design result (smallest "
        f"compliant N); the {fmt_num(p['SIR_min_dB'], 1)} dB target is conservative for GSM "
        f"(N = {be.min_cluster_for_sir(GSM_PLANNING_SIR_DB, p['Pathloss_exp']) or '—'} would "
        f"suffice at {fmt_num(GSM_PLANNING_SIR_DB, 0)} dB); a "
        f"{fmt_num(GSM_CLASS4_MS_DBM, 0)} dBm handset would give R = "
        f"{fmt_num(be.compute_core({**p, 'P_MS_dBm': GSM_CLASS4_MS_DBM})['R_km'])} km; "
        + (f"N<sub>f</sub> = {p['N_f']} is the full primary GSM-900 band."
           if p["N_f"] == GSM_PRIMARY_CARRIERS else
           f"N<sub>f</sub> = {p['N_f']} (the primary GSM-900 band has {GSM_PRIMARY_CARRIERS} "
           "carriers)."),
    ])
    s.callout("<b>Recommendation.</b> " + recommendation_text(d))


def recommendation_text(d: dict[str, Any]) -> str:
    p, core, rec = d["p"], d["core"], d["rec"]
    n_rec = rec["N"]
    sect = rec["SIR_dB"] + sector_gain_db(2)
    if not rec["SIR_ok"]:
        text = (f"No omnidirectional cluster up to N = 100 meets {fmt_num(p['SIR_min_dB'], 1)} dB "
                f"with n = {fmt_num(p['Pathloss_exp'], 1)}; three-sector sites are mandatory "
                f"(N = {n_rec} would then give {fmt_num(sect, 1)} dB). ")
    elif n_rec == p["N"]:
        text = (f"Keep <b>N = {n_rec}</b>: the SIR of {fmt_num(rec['SIR_dB'], 1)} dB meets the "
                f"{fmt_num(p['SIR_min_dB'], 1)} dB threshold with the largest number of channels "
                f"per cell ({rec['channels_min']}). ")
    else:
        text = (f"Adopt <b>N = {n_rec}</b>, the smallest cluster meeting the "
                f"{fmt_num(p['SIR_min_dB'], 1)} dB threshold "
                f"({fmt_num(rec['SIR_dB'], 1)} dB, {rec['channels_min']} guaranteed channels per "
                "cell)" + (f", instead of N = {p['N']} ({fmt_num(core['SIR_dB'], 1)} dB). "
                           if not core["SIR_ok"] else
                           f"; N = {p['N']} is compliant but wastes channels. "))
    if not rec["capacity_ok"]:
        text += (f"Capacity is the real bottleneck: densify towards "
                 f"{fmt_num(rec['sites_capacity'], 0)} sites "
                 + (f"(R ≈ {fmt_num(rec['max_radius_capacity_km'])} km) "
                    if rec["max_radius_capacity_km"] else "")
                 + f"and combine it with sectorisation, the {mp.TS_PER_CARRIER} GSM timeslots per "
                 "carrier and Erlang B dimensioning. ")
    else:
        text += (f"Capacity is sufficient; coverage drives the deployment "
                 f"({fmt_num(rec['sites_coverage'], 0)} sites). ")
    text += ("Three-sector sites (≈ +"
             f"{fmt_num(sector_gain_db(2), 1)} dB) would give headroom to reduce N and increase "
             "capacity; all figures must be validated by field measurements before deployment.")
    return text


def section_introduction(s: Story, d: dict[str, Any]):
    s.h1("Introduction &amp; objectives", key="intro", new_page=True)
    s.p("The mini-project asks for a Python radio-planning tool for a GSM-type cellular network, "
        "linking the theory of radio dimensioning — link budget, frequency reuse, co-channel "
        "interference and traffic — to a complete, testable and visual software implementation. "
        "The work follows a small development cycle: specification (parameters), computation "
        "core (back end), interface and visualisation (front end) and validation (this report). "
        "The tool must:")
    s.bullets([
        "compute the cell radius and the reuse distance from the radio parameters and the chosen "
        "cluster size;",
        "check the co-channel interference constraint (S/I) for that cluster;",
        "estimate the number of channels and of subscribers served per cell;",
        "generate and export an abstract hexagonal map of the planned network.",
    ])
    s.p(f"{s.tab('req')} maps each requirement of the brief (§5 work items and §6 optional "
        "improvements) to the part of the tool that fulfils it and to the section of this "
        "report where it is documented.")
    rows = [["#", "Requirement (brief)", "Where it is satisfied in the tool", "Report"],
            ["1", "Read the parameters from params.json; allow editing and saving",
             "back_end.load_params / validate_params / save_params; web form with Save, Revert "
             "and Assignment values", s.sec("params", "arch")],
            ["2", "Compute and display R, D, SIR, subscribers and channels per cell",
             "back_end.compute_core; result cards and <i>Calculation details</i> tab",
             s.sec("models", "results")],
            ["3", "Hexagonal cell plan of the chosen cluster, coloured by frequency group",
             "back_end.build_cell_map (exact co-channel lattice); <i>Cell plan</i> tab",
             s.sec("plan")],
            ["4", "Allocate the N<sub>f</sub> channels to the N groups as evenly as possible; "
             "each cell carries its group and channel list",
             "back_end.allocate_channels (contiguous / interleaved, remainder to the first "
             "groups); every map cell stores its channels", s.sec("alloc") + ", App. B"],
            ["5", "Export a captioned PNG of the cell plan (at least 7×7)",
             "figures.render_cell_plan; <i>Export PNG</i> button → exports/", s.sec("plan")],
            ["6", "PowerPoint presentation of models, results and critical analysis",
             "make_presentation.py → Presentation_GSM_Planning_RT5.pptx", s.sec("arch")],
            ["opt.", "Compare several cluster sizes (N = 3, 4, 7, 9, …)",
             "comparison.motifs (N = 3, 4, 7, 9, 12, 13); <i>Comparison</i> tab", s.sec("cmp")],
            ["opt.", "Compare propagation environments (urban / suburban / rural)",
             "comparison.environments (n = 4.0 / 3.5 / 3.0); <i>Comparison</i> tab",
             s.sec("env")],
            ["opt.", "Automatic cluster positioning over a real map / GPS coordinates",
             "Not implemented: the plan is an abstract grid in km", s.sec("limits")]]
    s.table("req", "Requirement checklist of the brief.", rows, [11, 58, 81, 20],
            align=["C", "L", "L", "C"])


def section_parameters(s: Story, d: dict[str, Any]):
    p, link = d["p"], d["link"]
    s.h1("Input parameters &amp; assumptions", key="params")
    s.p("All inputs are read from <font face='Mono'>params.json</font>. The back end validates "
        "types and bounds, checks that N is a valid cluster size (N = i² + i·j + j²) and that "
        "N<sub>f</sub> ≥ N; missing keys take their default value. The values used for this "
        f"report are listed in {s.tab('params')}; the raw file is reproduced in Appendix A.")
    rows = [["Category", "Parameter", "JSON key", "Value", "Unit", "Allowed range"]]
    for spec in be.PARAM_SCHEMA:
        rng = ("one of " + " / ".join(spec["choices"]) if "choices" in spec else
               f"{fmt_num(spec['min'], 3).rstrip('0').rstrip('.')} – "
               f"{fmt_num(spec['max'], 0)}" + (" or null" if spec.get("nullable") else ""))
        rows.append([spec["group"], escape(spec["label"]),
                     f"<font face='Mono'>{spec['key']}</font>",
                     f"<b>{param_value(spec, p[spec['key']])}</b>", escape(spec.get("unit", "")),
                     rng])
    s.table("params", "Input parameters (schema of back_end.PARAM_SCHEMA, values of the current "
            "parameter file).", rows, [22, 38, 30, 27, 20, 33],
            align=["L", "L", "L", "R", "L", "L"], keep=False)

    s.h2("Simplifying assumptions")
    s.p("The study applies the five simplifying assumptions of the brief:")
    s.bullets([
        "log-distance propagation model, with the exponent n (Pathloss_exp) set by the "
        "environment (urban / suburban / rural);",
        f"transmit and receive antenna gains replaced by a fixed lump-sum value "
        f"G<sub>ant</sub> = {fmt_num(be.G_ANT_DB, 0)} dB;",
        f"only the first ring of {be.N_INTERFERERS} interfering cells is taken into account in "
        "the SIR;",
        "cells are perfect hexagons, with no relief and no obstacles;",
        "terrain and urban irregularities are ignored.",
    ])
    s.h2("Modelling choices")
    pl = (f"computed in free space (Friis) at d<sub>0</sub> = {fmt_num(p['d0_km'], 3).rstrip('0').rstrip('.')} km "
          f"and f = {fmt_num(p['f_port_MHz'], 0)} MHz, giving {fmt_num(link['PL_d0'])} dB; setting "
          "<font face='Mono'>PL_d0_dB</font> imposes a fixed value instead"
          if link["PL_d0_mode"] == "free space" else
          f"fixed by <font face='Mono'>PL_d0_dB</font> = {fmt_num(link['PL_d0'])} dB; leaving it "
          "null computes it in free space (Friis)")
    envs = ", ".join(f"{e['label'].lower()} n = {fmt_num(e['n'], 1)}" for e in d["envs"])
    s.bullets([
        f"<b>Reference loss PL(d<sub>0</sub>)</b>: the brief leaves the choice open; it is {pl}.",
        f"<b>Worst-case direction</b>: P<sub>TX</sub> = min(P<sub>BTS</sub>, P<sub>MS</sub>) — the "
        f"{link['limiting_link']} is limiting here — so a single budget covers both links.",
        f"<b>Environment exponents</b>: {envs} (comparison in {s.sec('env')}); the configured exponent "
        f"n = {fmt_num(p['Pathloss_exp'], 1)} is used everywhere else.",
        "<b>Channels per cell</b>: N<sub>f</sub>/N is the average; the capacity checks use the "
        "guaranteed value ⌊N<sub>f</sub>/N⌋ (the N<sub>f</sub> mod N leftovers go to the first "
        "groups).",
        "<b>Traffic</b>: one simultaneously active subscriber occupies one channel.",
        f"<b>Number of sites</b> (additional parameter <font face='Mono'>zone_km2</font> = "
        f"{fmt_num(p['zone_km2'], 0)} km²): coverage sites = ⌈zone / cell area⌉, capacity sites "
        "= ⌈zone · Dst_ab · T_act / ⌊N<sub>f</sub>/N⌋⌉.",
        f"<b>Cell plan</b>: a {mp.PLAN_GRID} × {mp.PLAN_GRID} hexagonal grid as required by the "
        f"brief (the web UI accepts {p['grid_rows']} × {p['grid_cols']} up to 25 × 25).",
    ])


def section_rationale(s: Story, d: dict[str, Any]):
    p, core, link = d["p"], d["core"], d["link"]
    n = p["Pathloss_exp"]
    n_min = d["n_min"]
    s.h1("Design rationale &amp; parameter sensitivity", key="rationale")
    s.p("This section answers the design questions raised by the parameter set: which inputs "
        "are really design choices, where the thresholds come from, and how sensitive the "
        "results are to the less obvious modelling parameters. All values are recomputed by the "
        "back end with the parameter concerned overridden, everything else unchanged.")

    # 1. Cluster size -------------------------------------------------------
    s.h2("Cluster size N: input or result?", key="rat_n")
    n_star = (be.N_INTERFERERS * 10 ** (p["SIR_min_dB"] / 10)) ** (2 / n) / 3
    s.p(f"In <font face='Mono'>params.json</font> N is an <b>input</b> (the brief lists it as a "
        "parameter, with 3 / 7 / 9 as examples), so the tool evaluates whatever cluster the user "
        "chooses. In a real design, however, N is a <b>result</b>: the planner raises N until the "
        "co-channel criterion SIR ≥ SIR<sub>min</sub> is met, and stops at the smallest such N, "
        "because every increase of N divides the channels per cell. The back end therefore also "
        "computes the smallest compliant cluster (<font face='Mono'>min_cluster_for_sir</font>, "
        "returned as <font face='Mono'>cluster.N_min_for_SIR</font>). Inverting "
        f"{s.eq('sir')} gives the continuous bound:")
    s.equation("nmin", [
        r"N \geq \frac{1}{3}\left(6 \cdot 10^{\,\mathrm{SIR_{min}}/10}\right)^{2/n}",
        rf"N \geq \frac{{1}}{{3}}\left(6 \times 10^{{\,{tex_num(p['SIR_min_dB'], 1)}/10}}"
        rf"\right)^{{2/{tex_num(n, 1)}}} = {tex_num(n_star)}\ \ \Rightarrow\ \ "
        + (rf"N_{{min}} = {n_min}" if n_min is not None else r"\mathrm{no\ valid}\ N \leq 100"),
    ], note="N<sub>min</sub> is the smallest valid cluster size (i² + i·j + j²) above the bound.")
    s.p(f"Currently the configured cluster is N = {p['N']} with SIR = "
        f"{fmt_num(core['SIR_dB'])} dB ({verdict(core['SIR_ok'])}), and the smallest compliant "
        "cluster is " + (f"<b>N = {n_min}</b> ({fmt_num(be.sir_db(n_min, n))} dB)."
                         if n_min is not None else "<b>none up to N = 100</b>."))

    # 2. SIR threshold ------------------------------------------------------
    s.h2("SIR and the threshold", key="rat_sir")
    s.p("The SIR is the ratio of the wanted carrier power to the sum of the powers received from "
        f"the {be.N_INTERFERERS} first-ring co-channel cells, S/I = S / Σ I<sub>k</sub>. With "
        "all interferers at distance D and the mobile at the cell edge, it reduces to "
        f"(D/R)<super>n</super>/{be.N_INTERFERERS} ({s.eq('sir')}): it depends only on the "
        "ratio D/R = √(3N) and on n, <b>not on R</b>.")
    s.p(f"The {fmt_num(p['SIR_min_dB'], 1)} dB threshold is the value given by the brief. It is "
        f"close to the classic {fmt_num(AMPS_SIR_DB, 0)} dB textbook threshold, measured for "
        "acceptable voice quality on analog AMPS (Rappaport). GSM, with digital modulation, "
        "channel coding, interleaving and frequency hopping, is far more robust: the reference "
        f"co-channel performance of 3GPP TS 45.005 is specified at C/I<sub>c</sub> ≈ "
        f"{fmt_num(GSM_CI_REF_DB, 0)} dB, and operators commonly plan around "
        f"{fmt_num(GSM_PLANNING_SIR_DB, 0)} dB to keep a fading margin. A "
        f"{fmt_num(p['SIR_min_dB'], 1)} dB target is therefore conservative for GSM, and "
        f"{s.tab('sirthr')} shows what it costs in channels per cell.")
    thresholds = {GSM_CI_REF_DB: "GSM reference C/I<sub>c</sub> (3GPP TS 45.005)",
                  GSM_PLANNING_SIR_DB: "Typical GSM planning target (with fading margin)",
                  AMPS_SIR_DB: "Analog AMPS voice quality (Rappaport)"}
    conf_label = "This study (brief, params.json)"
    thresholds[p["SIR_min_dB"]] = (thresholds[p["SIR_min_dB"]] + " — " + conf_label
                                   if p["SIR_min_dB"] in thresholds else conf_label)
    rows = [["Required SIR (dB)", "Origin", "Smallest N", "SIR at N (dB)", "Channels / cell",
             "Min. ch."]]
    hl = set()
    for k, thr in enumerate(sorted(thresholds), start=1):
        nm = be.min_cluster_for_sir(thr, n)
        if nm is None:
            rows.append([fmt_num(thr, 1), thresholds[thr], "none ≤ 100", "—", "—", "—"])
        else:
            rows.append([f"<b>{fmt_num(thr, 1)}</b>", thresholds[thr], f"<b>{nm}</b>",
                         fmt_num(be.sir_db(nm, n)), fmt_num(p["N_f"] / nm),
                         str(p["N_f"] // nm)])
        if thr == p["SIR_min_dB"]:
            hl.add(k)
    s.table("sirthr", f"Smallest compliant cluster for several SIR thresholds (n = "
            f"{fmt_num(n, 1)}, N<sub>f</sub> = {p['N_f']}); the threshold of this study is "
            "highlighted.", rows, [22, 62, 18, 20, 24, 18],
            align=["R", "L", "C", "R", "R", "R"], highlight=hl)

    # 3. Mobile power -------------------------------------------------------
    s.h2("Role of the mobile power", key="rat_pms")
    s.p("The link budget uses P<sub>TX</sub> = min(P<sub>BTS</sub>, P<sub>MS</sub>): a call needs "
        "both directions, so the weaker transmitter sets the cell radius. With "
        f"P<sub>MS</sub> = {fmt_num(p['P_MS_dBm'], 0)} dBm and P<sub>BTS</sub> = "
        f"{fmt_num(p['P_BTS_dBm'], 0)} dBm, the {link['limiting_link']} is limiting. "
        f"{s.tab('pms')} shows the radius for a real GSM-900 class-4 handset "
        f"({fmt_num(GSM_CLASS4_MS_DBM, 0)} dBm, 2 W) and for the downlink budget alone.")
    cases = [(f"Configured, P<sub>MS</sub> = {fmt_num(p['P_MS_dBm'], 0)} dBm", p["P_MS_dBm"])]
    if p["P_MS_dBm"] != GSM_CLASS4_MS_DBM:
        cases.append((f"Class-4 handset, P<sub>MS</sub> = {fmt_num(GSM_CLASS4_MS_DBM, 0)} dBm",
                      GSM_CLASS4_MS_DBM))
    if p["P_MS_dBm"] < p["P_BTS_dBm"]:
        cases.append((f"Downlink only, P<sub>BTS</sub> = {fmt_num(p['P_BTS_dBm'], 0)} dBm",
                      p["P_BTS_dBm"]))
    rows = [["Case", "P<sub>TX</sub> (dBm)", "Limiting link", "MAPL (dB)", "R (km)",
             "Coverage sites", "Active / cell"]]
    for k, (label, pms) in enumerate(cases, start=1):
        q = {**p, "P_MS_dBm": pms}
        lb, c = be.link_budget(q), be.compute_core(q)
        limiting = "downlink (BTS)" if pms >= p["P_BTS_dBm"] else "uplink (mobile)"
        rows.append([label, fmt_num(lb["P_TX"], 0), limiting, fmt_num(lb["MAPL"]),
                     f"<b>{fmt_num(c['R_km'])}</b>", fmt_num(c["sites_coverage"], 0),
                     num(c["active"])])
    s.table("pms", f"Cell radius versus mobile power (n = {fmt_num(n, 1)}, P<sub>sens</sub> = "
            f"{fmt_num(p['P_sens_dBm'], 0)} dBm, N = {p['N']}; the SIR is unchanged).", rows,
            [46, 20, 26, 17, 15, 22, 24], align=["L", "R", "L", "R", "R", "R", "R"],
            highlight={1})
    s.p("A larger radius reduces the number of coverage sites but puts more subscribers in each "
        "cell, which worsens the capacity problem. Real networks also do not use one sensitivity "
        "for both ends: BTS receivers reach about −110 dBm and use receive diversity, which "
        "balances the uplink against the stronger downlink.")

    # 4. GSM-900 channels ---------------------------------------------------
    s.h2(f"Is N<sub>f</sub> = {p['N_f']} channels realistic in GSM-900?", key="rat_band")
    s.p(("Yes: it is exactly the primary GSM-900 band. " if p["N_f"] == GSM_PRIMARY_CARRIERS else
         f"The primary GSM-900 band has {GSM_PRIMARY_CARRIERS} carriers. ")
        + "The uplink uses 890–915 MHz and the "
        "downlink 935–960 MHz (45 MHz duplex spacing); each 25 MHz block divided into 200 kHz "
        f"carriers gives 125, minus one guard channel, i.e. {GSM_PRIMARY_CARRIERS} carriers "
        f"(ARFCN 1–{GSM_PRIMARY_CARRIERS}). E-GSM adds 10 MHz ({GSM_EXTENDED_CARRIERS} carriers). "
        "In practice the band is shared by 2 to 4 operators: "
        + ", ".join(f"{k} operators ≈ {p['N_f'] // k} carriers each"
                    for k in (2, 3, 4))
        + f" (configured N<sub>f</sub> = {p['N_f']}).")
    rows = [["Per GSM carrier", "Value"],
            ["Bandwidth", "200 kHz in each direction"],
            ["Gross bit rate", "270.833 kbit/s"],
            ["TDMA timeslots", f"{mp.TS_PER_CARRIER} → {mp.TS_PER_CARRIER} full-rate calls "
             f"(13 kbit/s codec, 22.8 kbit/s coded) or {GSM_TS_HALF_RATE} half-rate calls"],
            ["Signalling", "1–2 timeslots of the BCCH carrier reserved for control channels"],
            ["Data per timeslot", "GPRS 9.05–21.4 kbit/s; EDGE up to 59.2 kbit/s"]]
    s.table("gsmfacts", "GSM carrier structure (standard values).", rows, [45, 125])
    rec = d["rec"]
    c_min = rec["channels_min"]
    rows = [["Meaning of one \"channel\"", "Traffic channels / cell",
             f"Erlang B capacity ({fmt_num(ERLANG_BLOCKING * 100, 0)} %)",
             "Active users / cell", "Verdict"]]
    fills = {}
    for k, (label, servers) in enumerate([
            ("One traffic channel (model of the brief)", c_min),
            (f"One carrier, {mp.TS_PER_CARRIER} full-rate timeslots", c_min * mp.TS_PER_CARRIER),
            (f"One carrier, {GSM_TS_HALF_RATE} half-rate calls", c_min * GSM_TS_HALF_RATE)],
            start=1):
        cap = erlang_capacity(servers, ERLANG_BLOCKING) if servers else 0.0
        ok = rec["active"] <= cap
        rows.append([label, str(servers), fmt_num(cap, 1), num(rec["active"]),
                     verdict(ok, "sufficient", "capacity-limited")])
        fills[(k, 4)] = OK_TINT if ok else KO_TINT
    s.table("gsmcap", f"Capacity of a cell with N = {rec['N']} ({c_min} guaranteed channels) "
            "depending on what a \"channel\" means; Erlang B with the given blocking "
            "probability, before subtracting the signalling timeslots.", rows,
            [56, 26, 32, 26, 30], align=["L", "R", "R", "R", "C"], fills=fills)

    # 5. Reference distance -------------------------------------------------
    s.h2("Reference distance d<sub>0</sub>", key="rat_d0")
    s.p("d<sub>0</sub> anchors the log-distance model: propagation is taken as free space up to "
        "d<sub>0</sub>, then the loss grows with exponent n beyond it. Typical values are 1 km for "
        "macro cells, 100 m for micro cells and 1 m indoors; d<sub>0</sub> must lie in the "
        "antenna far field and be smaller than the cell. With PL(d<sub>0</sub>) in free space, "
        f"substituting the Friis loss in {s.eq('radius')} shows that the radius scales as "
        "a power of d<sub>0</sub>, so the choice of d<sub>0</sub> is a modelling assumption with "
        f"a strong effect on R ({s.tab('d0')}):")
    s.equation("d0scale", [
        r"R = d_0 \cdot 10^{\,(\mathrm{MAPL} - 20\log_{10} d_0 - 20\log_{10} f - 32.45)\,/\,"
        r"(10\,n)}\ \propto\ d_0^{\,1 - 2/n}",
        rf"1 - \frac{{2}}{{n}} = 1 - \frac{{2}}{{{tex_num(n, 1)}}} = {tex_num(1 - 2 / n, 3)}"
        rf"\qquad \Rightarrow\qquad \frac{{R(0.1\ \mathrm{{km}})}}{{R(1\ \mathrm{{km}})}} = "
        rf"0.1^{{{tex_num(1 - 2 / n, 3)}}} = {tex_num(0.1 ** (1 - 2 / n), 3)}",
    ])
    rows = [["d<sub>0</sub> (km)", "PL(d<sub>0</sub>), free space (dB)", "MAPL − PL(d<sub>0</sub>) (dB)",
             "R (km)", "Cell area (km²)", "Sites (coverage)"]]
    hl = set()
    values = sorted({*D0_ALTERNATIVES_KM, p["d0_km"]})
    for k, d0 in enumerate(values, start=1):
        q = {**p, "d0_km": d0, "PL_d0_dB": None}
        lb, c = be.link_budget(q), be.compute_core(q)
        rows.append([fmt_num(d0, 3).rstrip("0").rstrip("."), fmt_num(lb["PL_d0"]),
                     fmt_num(lb["MAPL"] - lb["PL_d0"]), f"<b>{fmt_num(c['R_km'])}</b>",
                     fmt_num(c["area_km2"], 1), fmt_num(c["sites_coverage"], 0)])
        if math.isclose(d0, p["d0_km"]):
            hl.add(k)
    s.table("d0", f"Sensitivity of the cell radius to d<sub>0</sub> (PL(d<sub>0</sub>) in free "
            f"space at {fmt_num(p['f_port_MHz'], 0)} MHz, n = {fmt_num(n, 1)}, MAPL = "
            f"{fmt_num(link['MAPL'])} dB; configured value highlighted).", rows,
            [22, 34, 34, 22, 28, 30], align=["R", "R", "R", "R", "R", "R"], highlight=hl)
    s.p("In a real project PL(d<sub>0</sub>) — or the whole model — is calibrated on drive-test "
        "measurements; the parameter <font face='Mono'>PL_d0_dB</font> lets the tool use such a "
        "measured value"
        + (f" (this report uses a fixed {fmt_num(link['PL_d0'])} dB elsewhere)."
           if link["PL_d0_mode"] == "fixed" else "."))


def section_architecture(s: Story, d: dict[str, Any]):
    s.h1("Tool architecture &amp; usage", key="arch")
    s.p("The tool follows a strict separation between a single parameter source, a single "
        "computation core and several consumers, so the web interface, the PNG export, the "
        "presentation and this report always show the same numbers "
        f"({s.fig('arch')}). back_end.py has no graphical dependency; the web front end uses "
        "only the Python standard library, matplotlib is used for the figures, python-pptx for "
        "the slides and reportlab for this PDF.")
    n = s.n.new("fig", "arch")
    s.items.append(KeepTogether([architecture_drawing(), Paragraph(
        f"<b>Figure {n}.</b> Architecture: params.json is validated and processed by back_end.py; "
        "every output is generated from the dictionary returned by back_end.compute().",
        CAPTION)]))
    if INTERFACE_PNG.exists():
        s.figure("ui", INTERFACE_PNG, "Web interface (front_end.py): parameter form on the left, "
                 "verdict cards and the interactive cell plan; the tabs give the frequency "
                 "spectrum, the comparisons and every formula with its values substituted.",
                 max_h=95 * mm)
    rows = [["Command", "Effect"],
            ["<font face='Mono'>python front_end.py</font>",
             "Local web interface at http://127.0.0.1:8000 (edit, save, export PNG)"],
            ["<font face='Mono'>python back_end.py</font>",
             "Console summary and the N = 3, 7, 9 comparison table"],
            ["<font face='Mono'>python make_presentation.py</font>",
             "PowerPoint deck Presentation_GSM_Planning_RT5.pptx"],
            ["<font face='Mono'>python make_report.py [--authors \"A,B\"]</font>",
             "This PDF report (Report_GSM_Planning_RT5.pdf)"],
            ["<font face='Mono'>python -m unittest discover -s tests</font>",
             "Back-end unit tests"]]
    s.table("run", "How to run the tool (from the project folder, with the virtual "
            "environment's Python).", rows, [80, 90])
    tests = d["tests"]
    if tests:
        s.p(f"<b>Unit tests.</b> tests/test_back_end.py contains {tests['run']} tests in "
            f"{len(tests['classes'])} classes (link budget, reuse and SIR, allocation, cell map, "
            "parameters). They were run while generating this report: "
            + verdict(tests["failed"] == 0, f"all {tests['run']} passed",
                      f"{tests['failed']} failed") + " (details in Appendix B).")


def section_models(s: Story, d: dict[str, Any]):
    p, link, core, cl = d["p"], d["link"], d["core"], d["cluster"]
    n = p["Pathloss_exp"]
    s.h1("Radio models", key="models")
    s.p("This section gives each model of §4 of the brief with its formula and the values of "
        f"the current parameters substituted (configured cluster N = {p['N']}, exponent "
        f"n = {fmt_num(n, 1)}).")

    s.h2("Link budget and cell radius")
    s.p("The maximum allowable path loss (MAPL) follows from the transmit power, the lump-sum "
        "antenna gain and the receiver sensitivity. The transmit power is taken in the most "
        "unfavourable direction:")
    s.equation("mapl", [
        r"P_{TX} = \min(P_{BTS},\ P_{MS}),\qquad \mathrm{MAPL} = P_{TX} - P_{sens} + G_{ant}",
        rf"P_{{TX}} = \min({tex_num(p['P_BTS_dBm'], 0)},\ {tex_num(p['P_MS_dBm'], 0)}) = "
        rf"{tex_num(link['P_TX'], 0)}\ \mathrm{{dBm}},\qquad \mathrm{{MAPL}} = "
        rf"{tex_num(link['P_TX'], 0)} - ({tex_num(p['P_sens_dBm'], 0)}) + "
        rf"{tex_num(link['G_ant'], 0)} = {tex_num(link['MAPL'])}\ \mathrm{{dB}}",
    ], note=f"Limiting link: {link['limiting_link']}.")
    d0 = fmt_num(p["d0_km"], 3).rstrip("0").rstrip(".")
    if link["PL_d0_mode"] == "free space":
        s.p("The reference loss at d<sub>0</sub> is computed in free space (Friis formula, "
            "d in km and f in MHz):")
        s.equation("fspl", [
            r"PL(d_0) = 20\,\log_{10}(d_0) + 20\,\log_{10}(f) + 32.45",
            rf"PL({d0}) = 20\,\log_{{10}}({d0}) + 20\,\log_{{10}}({tex_num(p['f_port_MHz'], 0)})"
            rf" + 32.45 = {tex_num(link['PL_d0'])}\ \mathrm{{dB}}",
        ])
    else:
        s.p(f"The reference loss is imposed by the parameter file: PL(d<sub>0</sub> = {d0} km) "
            f"= {fmt_num(link['PL_d0'])} dB.")
    s.p("The log-distance model gives the loss at distance d, and solving PL(R) = MAPL gives "
        "the cell radius:")
    s.equation("pl", [
        r"PL(d) = PL(d_0) + 10\,n\,\log_{10}\left(\frac{d}{d_0}\right)",
    ])
    s.equation("radius", [
        r"R = d_0 \cdot 10^{\,(\mathrm{MAPL} - PL(d_0))\,/\,(10\,n)}",
        rf"R = {d0} \cdot 10^{{\,({tex_num(link['MAPL'])} - {tex_num(link['PL_d0'])})\,/\,"
        rf"(10 \times {tex_num(n, 1)})}} = {tex_num(core['R_km'], 3)}\ \mathrm{{km}}",
    ])
    s.figure("pl", d["charts"]["pl"], f"Log-distance path loss (n = {fmt_num(n, 1)}) and "
             f"maximum allowable path loss: the curve crosses MAPL = {fmt_num(link['MAPL'], 1)} dB "
             f"at the cell radius R = {fmt_num(core['R_km'])} km.", width=118 * mm)

    s.h2("Reuse distance and cluster size")
    s.p("On a hexagonal lattice, valid cluster sizes are N = i² + i·j + j² (3, 4, 7, 9, 12, 13, "
        "…). Two co-channel cells are separated by the reuse distance D, given by the reuse "
        "ratio q = D/R:")
    s.equation("cluster", [
        r"N = i^2 + i\,j + j^2,\qquad q = \frac{D}{R} = \sqrt{3N}\ \ \Rightarrow\ \ "
        r"D = R\,\sqrt{3N}",
        rf"N = {cl['i']}^2 + {cl['i']} \times {cl['j']} + {cl['j']}^2 = {p['N']},\qquad "
        rf"D = {tex_num(core['R_km'], 3)} \times \sqrt{{3 \times {p['N']}}} = "
        rf"{tex_num(core['R_km'], 3)} \times {tex_num(core['q'], 3)} = "
        rf"{tex_num(core['D_km'], 3)}\ \mathrm{{km}}",
    ])

    s.h2("Signal-to-interference ratio")
    s.p(f"Only the first ring of {be.N_INTERFERERS} co-channel cells is considered, all at "
        "distance D from a mobile located at the cell edge (distance R from its server):")
    s.equation("sir", [
        r"\frac{S}{I} = \frac{1}{6}\left(\frac{D}{R}\right)^{n} = \frac{(\sqrt{3N})^{\,n}}{6}"
        r",\qquad \mathrm{SIR_{dB}} = 10\,n\,\log_{10}\left(\frac{D}{R}\right) - "
        r"10\,\log_{10}(6)",
        rf"\mathrm{{SIR_{{dB}}}} = 10 \times {tex_num(n, 1)} \times \log_{{10}}"
        rf"({tex_num(core['q'], 3)}) - 10\,\log_{{10}}(6) = {tex_num(core['SIR_dB'])}\ "
        rf"\mathrm{{dB}}\ \ (S/I = {tex_num(core['SIR_lin'], 1)})",
    ])
    s.p(f"The cluster is acceptable when SIR ≥ SIR<sub>min</sub> = "
        f"{fmt_num(p['SIR_min_dB'], 1)} dB: here {fmt_num(core['SIR_dB'])} dB is "
        f"{verdict(core['SIR_ok'])} (margin {fmt_num(core['SIR_margin_dB'])} dB). Note that "
        "the SIR depends only on N and n, not on R: the radius cancels in the ratio D/R.")

    s.h2("Channels and capacity per cell")
    s.p("Each cell of the cluster receives one of the N frequency groups. The cell area, the "
        "subscribers per cell and the simultaneously active users follow from the hexagonal "
        "geometry and the traffic parameters:")
    s.equation("channels", [
        r"N_{ch} = \frac{N_f}{N},\qquad A_{cell} = \frac{3\sqrt{3}}{2}\,R^2,\qquad "
        r"S_{cell} = A_{cell} \cdot Dst_{ab},\qquad U_{act} = S_{cell} \cdot T_{act}",
        rf"N_{{ch}} = \frac{{{p['N_f']}}}{{{p['N']}}} = {tex_num(core['channels_exact'])}"
        rf"\ \ (\lfloor N_f/N \rfloor = {core['channels_min']}),\qquad "
        rf"A_{{cell}} = 2.598 \times {tex_num(core['R_km'], 3)}^2 = "
        rf"{tex_num(core['area_km2'])}\ \mathrm{{km^2}}",
        rf"S_{{cell}} = {tex_num(core['area_km2'])} \times {tex_num(p['Dst_ab'], 0)} = "
        rf"{tex_num(core['subscribers'], 0)},\qquad U_{{act}} = "
        rf"{tex_num(core['subscribers'], 0)} \times {tex_num(p['T_act'], 2)} = "
        rf"{tex_num(core['active'], 0)}",
    ])
    s.p(f"The {num(core['active'])} active users per cell are compared with the "
        f"{core['channels_min']} guaranteed channels per cell: the load is "
        f"{fmt_num(core['load'] * 100, 0)} %, so capacity is "
        + (verdict(True, "sufficient") if core["capacity_ok"] else verdict(False, no="insufficient"))
        + f" with N = {p['N']}. The number of sites needed for the "
        f"{fmt_num(p['zone_km2'], 0)} km² service area is:")
    s.equation("sites", [
        r"\mathrm{Sites_{cov}} = \left\lceil \frac{Z}{A_{cell}} \right\rceil,\qquad "
        r"\mathrm{Sites_{cap}} = \left\lceil \frac{Z \cdot Dst_{ab} \cdot T_{act}}"
        r"{\lfloor N_f / N \rfloor} \right\rceil",
        rf"\mathrm{{Sites_{{cov}}}} = \left\lceil \frac{{{tex_num(p['zone_km2'], 0)}}}"
        rf"{{{tex_num(core['area_km2'])}}} \right\rceil = {tex_num(core['sites_coverage'], 0)},"
        rf"\qquad \mathrm{{Sites_{{cap}}}} = \left\lceil \frac{{{tex_num(p['zone_km2'], 0)} "
        rf"\times {tex_num(p['Dst_ab'], 0)} \times {tex_num(p['T_act'], 2)}}}"
        rf"{{{core['channels_min']}}} \right\rceil = {tex_num(core['sites_capacity'], 0)}",
    ], note="Z = service area (zone_km2), an additional parameter introduced to discuss the "
            "number of sites.")

    s.h2("Frequency allocation", key="alloc")
    extra = p["N_f"] % p["N"]
    s.p(f"The N<sub>f</sub> = {p['N_f']} channels are split into exactly N = {p['N']} groups, one "
        "per cell of the cluster; the size of each group is the number of channels per cell "
        "computed above. Two strategies are implemented:")
    s.bullets([
        "<b>Contiguous</b>: blocks of consecutive channel numbers (group 1 gets channels "
        "1 … N<sub>f</sub>/N, group 2 the next block, …). Simple, but adjacent channels end up "
        "in the same cell, which concentrates adjacent-channel interference.",
        "<b>Interleaved (round-robin)</b>: channel c goes to group ((c − 1) mod N) + 1, so two "
        "channels of the same cell are N channel numbers apart and adjacent channels are always "
        "in different cells.",
    ])
    s.equation("alloc", [
        r"|G_g| = \lfloor N_f / N \rfloor + [\,g \leq N_f\ \mathrm{mod}\ N\,],\qquad "
        r"\mathrm{interleaved:}\ \ c \mapsto ((c-1)\ \mathrm{mod}\ N) + 1",
        rf"{p['N_f']} = {core['channels_min']} \times {p['N']} + {extra}\ \ \Rightarrow\ \ "
        + (rf"{extra}\ \mathrm{{groups\ of}}\ {core['channels_max']}\ \mathrm{{and}}\ "
           rf"{p['N'] - extra}\ \mathrm{{groups\ of}}\ {core['channels_min']}\ "
           r"\mathrm{channels}" if extra else
           rf"{p['N']}\ \mathrm{{groups\ of}}\ {core['channels_min']}\ \mathrm{{channels}}"),
    ], note="Remainder rule: the N<sub>f</sub> mod N leftover channels are given to the first "
            "groups instead of being lost.")
    s.figure("alloc", d["charts"]["alloc"], f"Channels 1 … {p['N_f']} coloured by frequency group "
             f"for N = {p['N']}: contiguous blocks (top) versus round-robin interleaving "
             f"(bottom). The configured strategy is <b>{p['allocation']}</b>.", max_h=60 * mm)
    groups = d["res"]["groups"]
    long_lists = p["N_f"] > 420
    rows = [["Group", "Colour", "Count", "Channel numbers (" + p["allocation"] + ")"]]
    for g in groups:
        ch = g["channels"]
        if long_lists and len(ch) > 40:
            listing = (", ".join(map(str, ch[:24])) + ", … , " + ", ".join(map(str, ch[-6:]))
                       if p["allocation"] == "interleaved" else g["label"])
        else:
            listing = ", ".join(map(str, ch))
        rows.append([f"<b>G{g['group']}</b>", swatch(g["color"]), str(g["count"]),
                     f"<font face='Mono' size='7.4'>{listing}</font>"])
    s.table("groups", f"Frequency groups for the configured cluster N = {p['N']} "
            f"({p['allocation']} allocation): channel count and channel list of each group"
            + (" (long lists abridged)." if long_lists else "."),
            rows, [15, 15, 17, 123], align=["C", "C", "R", "L"], keep=len(groups) <= 16)


def section_results(s: Story, d: dict[str, Any]):
    p, core = d["p"], d["core"]
    n_min, rec = d["n_min"], d["rec"]
    s.h1("Results", key="results")
    s.h2("Comparison of cluster sizes", key="cmp")
    s.p(f"{s.tab('cmp')} is the comparison table required by the brief. Changing N leaves the "
        "link budget, hence R, the cell area and the subscribers per cell, unchanged: N only "
        "trades interference (D and SIR grow with N) against capacity (channels per cell fall "
        "as N<sub>f</sub>/N).")
    rows = [["Cluster (N)", "R (km)", "D (km)", "SIR (dB)", "Channels / cell",
             "Subscribers / cell", "SIR ≥ " + fmt_num(p["SIR_min_dB"], 1) + " dB"]]
    fills, hl = {}, set()
    for k, m in enumerate(d["table_motifs"], start=1):
        rows.append([f"<b>{m['N']}</b>", fmt_num(m["R_km"]), fmt_num(m["D_km"]),
                     fmt_num(m["SIR_dB"]), fmt_num(m["channels_exact"]),
                     fmt_num(m["subscribers"], 0), verdict(m["SIR_ok"], "OK", "KO")])
        fills[(k, 6)] = OK_TINT if m["SIR_ok"] else KO_TINT
        if m["N"] == p["N"]:
            hl.add(k)
    s.table("cmp", f"Comparison for N = 3, 7, 9 (n = {fmt_num(p['Pathloss_exp'], 1)}, "
            f"N<sub>f</sub> = {p['N_f']}); the configured cluster is highlighted.", rows,
            [22, 21, 21, 21, 27, 30, 28], align=["C", "R", "R", "R", "R", "R", "C"],
            highlight=hl, fills=fills)
    rows = [["N", "(i, j)", "D (km)", "q = D/R", "SIR (dB)", "Margin (dB)", "Ch. / cell",
             "Min. ch.", "Active / cell", "Load", "SIR"]]
    fills, hl = {}, set()
    for k, m in enumerate(d["motifs"], start=1):
        rows.append([f"<b>{m['N']}</b>", f"({m['i']}, {m['j']})", fmt_num(m["D_km"]),
                     fmt_num(m["q"], 3), fmt_num(m["SIR_dB"]), f"{m['SIR_margin_dB']:+.2f}",
                     fmt_num(m["channels_exact"]), str(m["channels_min"]), num(m["active"]),
                     f"{fmt_num(m['load'] * 100, 0)} %", verdict(m["SIR_ok"], "OK", "KO")])
        fills[(k, 10)] = OK_TINT if m["SIR_ok"] else KO_TINT
        if m["N"] == p["N"]:
            hl.add(k)
    s.table("ext", "Extended comparison of the valid cluster sizes (same R = "
            f"{fmt_num(core['R_km'])} km and {num(core['active'])} active users per cell for "
            "every N). Load = active users / guaranteed channels.", rows,
            [9, 13, 15, 14, 14, 16, 15, 15, 17, 20, 12],
            align=["C", "C", "R", "R", "R", "R", "R", "R", "R", "R", "C"],
            highlight=hl, fills=fills)

    s.h2(f"{mp.PLAN_GRID} × {mp.PLAN_GRID} cell plan", key="plan")
    plans = d["charts"]["plans"]
    s.p("The hexagonal plan is generated by back_end.build_cell_map: co-channel cells form the "
        "lattice spanned by (i, j) and its 60° rotation, so every cell carries its group and its "
        "exact channel list and the distance between co-channel cells is D by construction. "
        + (f"{s.fig('plan0')} shows the configured cluster N = {p['N']}"
           + (f"; because it fails the SIR criterion, {s.fig('plan1')} also shows the smallest "
              f"compliant cluster N = {plans[1][1]['params']['N']}." if len(plans) > 1 else ".")))
    for k, (png, pres) in enumerate(plans):
        pc, pmap = pres["core"], pres["map"]
        why = ("configured cluster" if k == 0 else
               f"smallest cluster meeting the {fmt_num(p['SIR_min_dB'], 1)} dB threshold")
        s.figure(f"plan{k}", png,
                 f"{mp.PLAN_GRID} × {mp.PLAN_GRID} cell plan for N = {pres['params']['N']} "
                 f"(i = {pres['cluster']['i']}, j = {pres['cluster']['j']}), {why}, "
                 f"SIR = {fmt_num(pc['SIR_dB'])} dB ({'compliant' if pc['SIR_ok'] else 'non-compliant'}). "
                 "Each colour is one frequency group G1 … G" + str(pres["params"]["N"]) +
                 " (label and channel count in every cell, channel lists on the right); the thick "
                 "dark outline is the reference cluster of N cells around the centre; the red "
                 f"double arrow joins the central cell to its nearest co-channel cell, "
                 f"D = {fmt_num(pc['D_km'])} km. Measured minimum co-channel distance on the "
                 f"map: {fmt_num(pmap['min_cochannel_km'] or 0)} km "
                 f"({'= D, check passed' if pmap['cochannel_ok'] else 'below D'}).",
                 max_h=112 * mm)

    s.h2("SIR validation", key="sirval")
    s.figure("sir", d["charts"]["sir"], "SIR of every valid cluster size against the "
             f"{fmt_num(p['SIR_min_dB'], 1)} dB threshold (green: compliant, red: "
             f"non-compliant, outlined: configured N = {p['N']}); the labels give the average "
             "channels per cell.", width=128 * mm)
    if core["SIR_ok"]:
        text = (f"With N = {p['N']}, SIR = {fmt_num(core['SIR_dB'])} dB ≥ "
                f"{fmt_num(p['SIR_min_dB'], 1)} dB: the criterion is "
                f"{verdict(True, 'met')} with a {fmt_num(core['SIR_margin_dB'])} dB margin.")
        if n_min is not None and n_min < p["N"]:
            text += (f" A smaller cluster, N = {n_min}, would also comply and give "
                     f"{rec['channels_min']} channels per cell instead of {core['channels_min']}.")
        s.callout(text, OK, OK_TINT)
    else:
        text = (f"With N = {p['N']}, SIR = {fmt_num(core['SIR_dB'])} dB &lt; "
                f"{fmt_num(p['SIR_min_dB'], 1)} dB: the criterion is "
                f"{verdict(False, no='not met')} (shortfall {fmt_num(-core['SIR_margin_dB'])} dB). ")
        text += (f"The smallest compliant cluster is N = {n_min} "
                 f"({fmt_num(be.sir_db(n_min, p['Pathloss_exp']))} dB)."
                 if n_min is not None else
                 "No cluster up to N = 100 is compliant with this exponent.")
        s.callout(text, KO, KO_TINT)

    s.items.append(CondPageBreak(70 * mm))  # keep the lead-in with the levers table
    s.p("<b>Solutions.</b> When the criterion is not met, or to gain margin, the following "
        f"levers are available ({s.tab('levers')}):")
    gain3 = sector_gain_db(2)
    gain6 = sector_gain_db(1)
    urban = next((e for e in d["envs"] if e["key"] == "urban"), None)
    rows = [["Lever", "Effect on SIR", "Effect on capacity / cost", "Value for this study"]]
    if n_min is not None:
        rows.append(["Increase N", "D/R = √(3N) grows", "Fewer channels per cell (N<sub>f</sub>/N)",
                     f"N = {n_min}: {fmt_num(be.sir_db(n_min, p['Pathloss_exp']))} dB, "
                     f"{fmt_num(p['N_f'] / n_min)} ch./cell"])
    for label, k in SECTOR_INTERFERERS.items():
        g = sector_gain_db(k)
        sir = core["SIR_dB"] + g
        rows.append([f"Sectorisation, {label}",
                     f"{k} interferer{'s' if k > 1 else ''} instead of {be.N_INTERFERERS}: "
                     f"+10·log<sub>10</sub>({be.N_INTERFERERS // k}) = +{fmt_num(g)} dB",
                     "Channels of a cell shared between its sectors; more equipment",
                     f"N = {p['N']}: {fmt_num(sir)} dB "
                     + verdict(sir >= p["SIR_min_dB"] - 1e-9, "(OK)", "(KO)")])
    rows.append(["Directional antennas, down-tilt, power control",
                 "Less power radiated towards co-channel cells", "Engineering effort per site",
                 "Not quantified by the model"])
    if urban:
        rows.append(["Environment (higher n)", "Interferers attenuated faster",
                     "Smaller R: more sites for coverage",
                     f"Urban n = {fmt_num(urban['n'], 1)}: {fmt_num(urban['SIR_dB'])} dB at "
                     f"N = {p['N']}, R = {fmt_num(urban['R_km'])} km"])
    rows.append(["Reduce R (cell splitting)", "No effect: SIR depends on D/R only",
                 "More capacity per km², more sites", f"SIR stays {fmt_num(core['SIR_dB'])} dB"])
    s.table("levers", "Ways to meet the SIR criterion and their cost.", rows, [38, 46, 44, 42])
    s.p(f"With three-sector sites the configured N = {p['N']} reaches "
        f"{fmt_num(core['SIR_dB'] + gain3)} dB"
        + (f", and N = {n_min} reaches {fmt_num(be.sir_db(n_min, p['Pathloss_exp']) + gain3)} dB"
           if n_min is not None and n_min != p["N"] else "")
        + f"; 60° sectors bring +{fmt_num(gain6)} dB. Sectorisation is therefore the standard "
        "way to keep a small cluster (more channels per cell) while meeting the SIR threshold. "
        "Reducing R does not change the SIR in this model, because the ratio D/R is fixed by N; "
        "it is a capacity lever, not an interference lever.")


def section_discussion(s: Story, d: dict[str, Any]):
    p, rec = d["p"], d["rec"]
    s.h1("Discussion", key="discussion")
    s.h2("Impact of subscriber density", key="density")
    s.p("The number of channels needed per cell equals the number of simultaneously active "
        "users, U<sub>act</sub> = Dst<sub>ab</sub> · A<sub>cell</sub> · T<sub>act</sub>: it grows "
        "linearly with the subscriber density, while the channels available per cell, "
        "⌊N<sub>f</sub>/N⌋, are fixed by the spectrum and the cluster size. The maximum density a "
        "cell can carry and the cell radius that would match the traffic are:")
    s.equation("dens", [
        r"Dst_{max} = \frac{\lfloor N_f/N \rfloor}{A_{cell}\,T_{act}},\qquad "
        r"R_{cap} = \sqrt{\frac{\lfloor N_f/N \rfloor}{Dst_{ab}\,T_{act}\,\cdot\,3\sqrt{3}/2}}",
    ])
    if d["charts"]["density"] is not None:
        s.figure("dens", d["charts"]["density"], "Active users per cell versus subscriber "
                 "density (log–log) compared with the guaranteed channels per cell for "
                 "N = 3, 7, 9; each dot on a dashed line is the maximum supportable density, the "
                 "red dot is the configured density.", width=100 * mm)
    else:
        s.callout("The activity rate T<sub>act</sub> is zero: no simultaneous traffic has to be "
                  "carried, so the density does not constrain the number of channels and the "
                  "density chart is not drawn.")
    rows = [["N", "Channels / cell (min.)", "Active users / cell", "Load", "Max density "
             "(subs/km²)", "R<sub>cap</sub> (km)", "Sites (coverage)", "Sites (capacity)"]]
    hl = set()
    for k, c in enumerate(d["density_cores"], start=1):
        rows.append([f"<b>{c['N']}</b>", str(c["channels_min"]), num(c["active"]),
                     f"{fmt_num(c['load'] * 100, 0)} %",
                     fmt_num(c["max_density"]) if c["max_density"] is not None else "—",
                     fmt_num(c["max_radius_capacity_km"])
                     if c["max_radius_capacity_km"] is not None else "—",
                     fmt_num(c["sites_coverage"], 0),
                     verdict(c["sites_capacity"] <= c["sites_coverage"],
                             fmt_num(c["sites_capacity"], 0), fmt_num(c["sites_capacity"], 0))])
        if c["N"] == rec["N"]:
            hl.add(k)
    s.table("dens", f"Capacity per cluster size at Dst<sub>ab</sub> = {num(p['Dst_ab'])} subs/km² "
            f"and T<sub>act</sub> = {fmt_num(p['T_act'], 2)} over {fmt_num(p['zone_km2'], 0)} km² "
            f"(recommended N = {rec['N']} highlighted; capacity sites in red when they exceed "
            "the coverage sites).", rows, [10, 24, 22, 18, 25, 19, 24, 24],
            align=["C", "R", "R", "R", "R", "R", "R", "R"], highlight=hl)
    cap_bound = rec["sites_capacity"] > rec["sites_coverage"]
    text = (f"At {num(p['Dst_ab'])} subs/km², a cell of {fmt_num(rec['area_km2'], 1)} km² holds "
            f"{num(rec['active'])} active users for {rec['channels_min']} channels (N = {rec['N']}). ")
    if rec["max_density"] is not None:
        text += (f"The cell supports at most {fmt_num(rec['max_density'])} subs/km²"
                 + (f"; carrying the traffic requires cells of R<sub>cap</sub> = "
                    f"{fmt_num(rec['max_radius_capacity_km'])} km, i.e. "
                    f"{fmt_num(rec['sites_capacity'], 0)} sites instead of "
                    f"{fmt_num(rec['sites_coverage'], 0)} for coverage alone — the deployment is "
                    "capacity-limited. " if cap_bound else
                    f"; the {fmt_num(rec['sites_coverage'], 0)} coverage sites are enough for "
                    "the traffic — the deployment is coverage-limited. "))
    text += ("Increasing N to improve the SIR lowers the supportable density in proportion; "
             "densification (smaller cells), sectorisation and more spectrum are the capacity "
             "levers.")
    s.p(text)

    s.h2("Impact of the environment", key="env")
    s.p("The environment acts through the path-loss exponent n. With the same link budget "
        f"(MAPL = {fmt_num(d['link']['MAPL'])} dB), a higher exponent shortens the radius and "
        f"multiplies the number of sites, but improves the SIR of a given cluster ({s.tab('env')}, "
        f"{s.fig('env')}).")
    rows = [["Environment", "n", "R (km)", "Cell area (km²)", "Sites (coverage)",
             "Sites (capacity)", f"SIR at N = {p['N']} (dB)", "Smallest compliant N"]]
    fills, hl = {}, set()
    for k, e in enumerate(d["envs"], start=1):
        nmin = be.min_cluster_for_sir(p["SIR_min_dB"], e["n"])
        rows.append([f"<b>{e['label']}</b>", fmt_num(e["n"], 1), fmt_num(e["R_km"]),
                     fmt_num(e["area_km2"], 1), fmt_num(e["sites_coverage"], 0),
                     fmt_num(e["sites_capacity"], 0),
                     verdict(e["SIR_ok"], fmt_num(e["SIR_dB"]), fmt_num(e["SIR_dB"])),
                     str(nmin) if nmin is not None else "none ≤ 100"])
        fills[(k, 6)] = OK_TINT if e["SIR_ok"] else KO_TINT
        if math.isclose(e["n"], p["Pathloss_exp"]):
            hl.add(k)
    s.table("env", "Urban / suburban / rural comparison (same link budget, configured "
            f"N = {p['N']}, service area {fmt_num(p['zone_km2'], 0)} km²).", rows,
            [25, 10, 18, 23, 22, 22, 26, 24], align=["L", "R", "R", "R", "R", "R", "R", "C"],
            highlight=hl, fills=fills)
    envs = d["envs"]
    lo, hi = min(envs, key=lambda e: e["n"]), max(envs, key=lambda e: e["n"])
    s.figure("env", d["charts"]["env"], "Cell radius per environment for the same link budget.",
             width=88 * mm)
    s.p(f"From {lo['label'].lower()} (n = {fmt_num(lo['n'], 1)}) to {hi['label'].lower()} "
        f"(n = {fmt_num(hi['n'], 1)}), R falls from {fmt_num(lo['R_km'])} to "
        f"{fmt_num(hi['R_km'])} km and the coverage sites rise from "
        f"{fmt_num(lo['sites_coverage'], 0)} to {fmt_num(hi['sites_coverage'], 0)}, while the SIR "
        f"at N = {p['N']} improves from {fmt_num(lo['SIR_dB'])} to {fmt_num(hi['SIR_dB'])} dB. "
        "Dense urban areas therefore need many small cells but tolerate a tighter reuse; rural "
        "areas are covered with few large cells but need a larger cluster (or sectorisation) "
        "to meet the interference target. The capacity sites do not depend on n, since they "
        "only depend on the traffic and on the channels per cell.")


def section_limitations(s: Story, d: dict[str, Any]):
    p, link, core, rec = d["p"], d["link"], d["core"], d["rec"]
    n = p["Pathloss_exp"]
    s.h1("Critical analysis &amp; limitations", key="limits")
    s.p("The model is deliberately simplified; it is a pre-dimensioning tool whose results must "
        "be refined before any deployment. The main limitations, with an order of magnitude of "
        "their effect on this study, are:")
    r_fade = core["R_km"] * 10 ** (-FADING_MARGIN_DB / (10 * n))
    sites_fade = math.ceil(p["zone_km2"] / be.hex_area_km2(r_fade))
    s.h2("Propagation")
    s.bullets([
        f"<b>No fading or shadowing margin.</b> A typical {fmt_num(FADING_MARGIN_DB, 0)} dB "
        f"log-normal margin would reduce R from {fmt_num(core['R_km'])} to {fmt_num(r_fade)} km "
        f"(R · 10<super>−M/(10n)</super>) and raise the coverage sites from "
        f"{fmt_num(core['sites_coverage'], 0)} to {fmt_num(sites_fade, 0)}.",
        "<b>Single-slope log-distance model</b> with one exponent for the whole area; perfect "
        "hexagons on flat terrain; no clutter, buildings or indoor penetration loss.",
        f"<b>Lump-sum antenna gain</b> G<sub>ant</sub> = {fmt_num(be.G_ANT_DB, 0)} dB, no cable "
        "or body losses, no diversity gain.",
    ])
    q = core["q"]
    second_tier = 10 * math.log10(1 + 3 ** (-n / 2) + 2 ** (-n))
    worst = -10 * math.log10(2 * (q - 1) ** -n + 2 * q ** -n + 2 * (q + 1) ** -n)
    s.h2("Interference")
    s.bullets([
        f"<b>First ring only.</b> Adding the second ring (6 cells at √3·D and 6 at 2·D) "
        f"lowers the SIR by about {fmt_num(second_tier)} dB for n = {fmt_num(n, 1)}.",
        f"<b>All interferers at distance D.</b> A classical worst-case geometry (mobile at the "
        f"cell edge, interferers at D − R, D and D + R) gives about {fmt_num(worst)} dB instead "
        f"of {fmt_num(core['SIR_dB'])} dB for N = {p['N']}.",
        "<b>No adjacent-channel interference</b>: the interleaved allocation mitigates it, the "
        "contiguous one concentrates it inside each cell.",
        f"<b>Single link budget</b>: P<sub>TX</sub> = min(P<sub>BTS</sub>, P<sub>MS</sub>) makes "
        f"the {link['limiting_link']} limiting; uplink and downlink interference are not "
        "evaluated separately, and power control and discontinuous transmission are ignored.",
    ])
    gsm_calls = rec["channels_min"] * mp.TS_PER_CARRIER
    erl = erlang_capacity(rec["channels_min"], ERLANG_BLOCKING)
    erl_tch = erlang_capacity(max(gsm_calls - 1, 1), ERLANG_BLOCKING)
    s.h2("Traffic and capacity", key="traffic")
    s.bullets([
        f"<b>No Erlang B.</b> One active user is counted as one channel, without blocking "
        f"probability. With Erlang B at {fmt_num(ERLANG_BLOCKING * 100, 0)} % blocking, "
        f"{rec['channels_min']} channels carry only {fmt_num(erl, 1)} Erlang, which is fewer "
        f"than {rec['channels_min']} simultaneous calls.",
        f"<b>GSM has {mp.TS_PER_CARRIER} TDMA timeslots per 200 kHz carrier.</b> If the brief's "
        f"channels are carriers, the cell offers up to {gsm_calls} traffic channels "
        f"(≈ {fmt_num(erl_tch, 1)} Erlang at {fmt_num(ERLANG_BLOCKING * 100, 0)} % blocking with "
        f"one timeslot kept for signalling) for {num(rec['active'])} active users "
        f"(N = {rec['N']}).",
        "<b>Uniform density and activity</b> over the whole area: no hot spots, no busy-hour "
        "profile, no mobility or handover margin.",
        "<b>Abstract cell plan</b>: the optional positioning of clusters on a real map (GPS "
        "coordinates) was not implemented.",
    ])
    s.p("Next step: calibrate the propagation model with drive-test measurements and plan on "
        "digital terrain and clutter maps with a professional prediction tool, then size the "
        "traffic channels with Erlang B at the busy hour.")


def section_conclusion(s: Story, d: dict[str, Any]):
    p, core, rec, link = d["p"], d["core"], d["rec"], d["link"]
    s.h1("Conclusion &amp; recommendation", key="conclusion")
    s.p("The Python tool implements the complete chain required by the brief — parameter file, "
        "link budget, reuse distance, SIR, capacity, frequency allocation and a hexagonal cell "
        "plan in which every cell carries its group and its channels — with a web interface, PNG "
        "export, a presentation and this report generated from the same computation core.")
    s.bullets([
        f"The {link['limiting_link']} link budget (MAPL = {fmt_num(link['MAPL'])} dB) gives cells "
        f"of R = {fmt_num(core['R_km'])} km and {fmt_num(core['sites_coverage'], 0)} sites to cover "
        f"{fmt_num(p['zone_km2'], 0)} km².",
        f"The configured cluster N = {p['N']} gives SIR = {fmt_num(core['SIR_dB'])} dB "
        f"({verdict(core['SIR_ok'])} with {fmt_num(p['SIR_min_dB'], 1)} dB)"
        + (f"; the smallest compliant cluster is N = {d['n_min']}." if d["n_min"] else "."),
        f"Capacity: {num(rec['active'])} active users per cell for {rec['channels_min']} channels "
        f"(N = {rec['N']}) — "
        + (verdict(True, "sufficient") if rec["capacity_ok"] else
           verdict(False, no="insufficient") + f", {fmt_num(rec['sites_capacity'], 0)} sites "
           "would be needed for the traffic") + ".",
    ])
    s.callout("<b>Recommendation.</b> " + recommendation_text(d))


def appendix_params(s: Story, d: dict[str, Any], params_text: str):
    s.h1("Appendix A — Parameter file", numbered=False, key="appA", new_page=True)
    s.p(f"Content of the parameters ({escape(d['source'])}) used to generate this report:")
    s.items.append(Table([[Preformatted(params_text.rstrip(), CODE)]], colWidths=[FRAME_W],
                         style=TableStyle([
                             ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(LIGHT)),
                             ("LINEBEFORE", (0, 0), (0, -1), 2.2, colors.HexColor(ACCENT)),
                             ("LEFTPADDING", (0, 0), (-1, -1), 12),
                             ("TOPPADDING", (0, 0), (-1, -1), 8),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 8)])))


def appendix_verification(s: Story, d: dict[str, Any]):
    p, res = d["p"], d["res"]
    s.h1("Appendix B — Verification", numbered=False, key="appB")
    tests = d["tests"]
    if tests:
        s.p(f"The back-end unit tests (tests/test_back_end.py) were executed while generating "
            f"this report: {tests['run']} tests, "
            + verdict(tests["failed"] == 0, "all passed", f"{tests['failed']} failed") + ".")
        rows = [["Test class", "Tests", "Result"]]
        fills = {}
        for k, (cls, info) in enumerate(tests["classes"].items(), start=1):
            ok = info["failed"] == 0
            names = ", ".join(t.removeprefix("test_").replace("_", " ") for t in info["tests"])
            rows.append([f"<b>{cls}</b><br/><font size='7' color='{MUTED}'>{names}</font>",
                         str(len(info["tests"])),
                         verdict(ok, "passed", f"{info['failed']} failed")])
            fills[(k, 2)] = OK_TINT if ok else KO_TINT
        s.table("tests", "Unit test results.", rows, [130, 15, 25], align=["L", "R", "C"],
                fills=fills)
    else:
        s.p("The tests/ folder is not available: unit tests were not run.")

    rows = [["N", "D = R·√(3N) (km)", "Measured min. co-channel distance (km)", "Check"]]
    fills = {}
    for k, m in enumerate(d["motifs"], start=1):
        groups = be.allocate_channels(p["N_f"], m["N"], p["allocation"])
        cmap = be.build_cell_map(mp.PLAN_GRID, mp.PLAN_GRID, m["N"], m["R_km"], groups)
        meas = cmap["min_cochannel_km"]
        ok = meas is not None and math.isclose(meas, m["D_km"], rel_tol=1e-9)
        rows.append([f"<b>{m['N']}</b>", fmt_num(m["D_km"], 4),
                     fmt_num(meas, 4) if meas is not None else "—",
                     verdict(ok, "= D", "≠ D")])
        fills[(k, 3)] = OK_TINT if ok else KO_TINT
    s.table("dcheck", f"Co-channel distance measured on the {mp.PLAN_GRID} × {mp.PLAN_GRID} map "
            "(minimum over all pairs of cells of the same group) versus the theoretical D.",
            rows, [20, 45, 70, 35], align=["C", "R", "R", "C"], fills=fills)

    rows = [["Strategy", "Groups", "Channels assigned", "Disjoint", "Covers 1 … N<sub>f</sub>",
             "Group sizes"]]
    fills = {}
    for k, strategy in enumerate(be.ALLOCATIONS, start=1):
        groups = be.allocate_channels(p["N_f"], p["N"], strategy)
        flat = [c for g in groups for c in g]
        disjoint = len(flat) == len(set(flat))
        covers = set(flat) == set(range(1, p["N_f"] + 1))
        sizes = sorted({len(g) for g in groups})
        balanced = sizes[-1] - sizes[0] <= 1
        rows.append([be.ALLOCATIONS[strategy], str(len(groups)), str(len(flat)),
                     verdict(disjoint, "yes", "no"), verdict(covers, "yes", "no"),
                     verdict(balanced, " / ".join(map(str, sizes)), " / ".join(map(str, sizes)))])
        for c in (3, 4, 5):
            fills[(k, c)] = OK_TINT if (disjoint, covers, balanced)[c - 3] else KO_TINT
    cells_ok = all(c["channels"] == res["groups"][c["group"] - 1]["channels"]
                   for c in res["map"]["cells"])
    s.table("partition", f"Channel partition check for N = {p['N']}, N<sub>f</sub> = {p['N_f']}: "
            "every channel is assigned to exactly one group and group sizes differ by at most "
            "one.", rows, [42, 18, 30, 22, 30, 28], align=["L", "R", "R", "C", "C", "C"],
            fills=fills)
    s.p(f"Finally, every one of the {len(res['map']['cells'])} cells of the configured "
        f"{p['grid_rows']} × {p['grid_cols']} map carries exactly the channel list of its group: "
        + verdict(cells_ok, "verified", "mismatch found") + ".")


# --------------------------------------------------------------------------
# Assembly
# --------------------------------------------------------------------------

def build_story(d: dict[str, Any], numbering: Numbering, authors: list[str], generated: str,
                params_text: str) -> Story:
    s = Story(numbering)
    title_page(s, d, authors, generated)
    toc_page(s)
    executive_summary(s, d)
    section_introduction(s, d)
    section_parameters(s, d)
    section_rationale(s, d)
    section_architecture(s, d)
    section_models(s, d)
    section_results(s, d)
    section_discussion(s, d)
    section_limitations(s, d)
    section_conclusion(s, d)
    appendix_params(s, d, params_text)
    appendix_verification(s, d)
    return s


def build(out: Path = OUT_PDF, authors: list[str] | None = None,
          params_path: Path = be.PARAMS_PATH, params: dict[str, Any] | None = None) -> Path:
    """Write the report from ``params_path`` (read only) or from a ``params`` dictionary."""
    if params is None:
        params = be.load_params(params_path)
        source = params_path.name
        params_text = (params_path.read_text(encoding="utf-8") if params_path.exists()
                       else json.dumps(params, indent=2, ensure_ascii=False))
    else:
        source = "a parameter dictionary"
        params_text = json.dumps(params, indent=2, ensure_ascii=False)
    generated = dt.date.today().strftime("%B %Y")
    d = gather(params)
    d["source"] = source
    with tempfile.TemporaryDirectory(prefix="gsm_report_") as tmp:
        d["charts"] = make_charts(d, Path(tmp))
        # Two passes: the first one fixes the figure / table / equation numbers used in
        # forward references, the second one is laid out.
        first = build_story(d, Numbering(), authors or [], generated, params_text)
        story = build_story(d, Numbering(first.n.assigned), authors or [], generated,
                            params_text)
        out.parent.mkdir(parents=True, exist_ok=True)
        doc = ReportDoc(out, generated, source, title=TITLE, author=", ".join(authors or []),
                        subject=COURSE)
        doc.multiBuild(story.items, canvasmaker=NumberedCanvas)
    return out


def parse_authors(value: str) -> list[str]:
    names = [name.strip() for name in value.split(",") if name.strip()]
    if not names:
        raise argparse.ArgumentTypeError("expected comma-separated author names")
    return names


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--authors", type=parse_authors, default=[],
                        help='author names printed on the title page, e.g. "Alice,Bob"')
    parser.add_argument("--out", type=Path, default=OUT_PDF, help="output PDF path")
    parser.add_argument("--params", type=Path, default=be.PARAMS_PATH,
                        help="parameter file to read instead of params.json (never modified)")
    args = parser.parse_args()
    path = build(args.out, args.authors, args.params)
    print(f"Report written: {path}")
