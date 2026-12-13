"""Generate the summary presentation (16:9 PowerPoint) of the GSM radio-planning mini-project.

Every figure comes from ``back_end`` at generation time (params.json): re-running
``python make_presentation.py`` after changing the parameters refreshes the deck and its
charts (exports/presentation/).

The deck is split into four parts, one per presenter, each opened by a divider slide and
mapped to a native PowerPoint section. Presenter names are set with
``--presenters "A,B,C,D"``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import math
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402
from PIL import Image  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE  # noqa: E402
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Emu, Inches, Pt  # noqa: E402

import back_end as be  # noqa: E402
from figures import fmt_num, render_cell_plan  # noqa: E402

ROOT = Path(__file__).resolve().parent
OUT_PPTX = ROOT / "Presentation_GSM_Planning_RT5.pptx"
CHART_DIR = ROOT / "exports" / "presentation"
INTERFACE_PNG = ROOT / "docs" / "interface.png"

ACCENT = "#4C78F0"
INK = "#1F2937"
MUTED = "#6B7280"
OK = "#15803D"
KO = "#B91C1C"
LIGHT = "#F3F4F6"
LINE = "#E5E7EB"
OK_TINT = "#DCFCE7"
ACCENT_TINT = "#EEF2FE"
FONT = "Calibri"

SLIDE_W, SLIDE_H = Inches(13.333), Inches(7.5)
MARGIN = Inches(0.6)
CONTENT_TOP = Inches(1.5)
CONTENT_BOTTOM = Inches(6.8)
CONTENT_W = SLIDE_W - 2 * MARGIN

TABLE_MOTIFS = (3, 7, 9)
PLAN_GRID = 7
TS_PER_CARRIER = 8  # GSM: 8 TDMA timeslots per 200 kHz carrier.
DEFAULT_PRESENTERS = tuple(f"Presenter {k}" for k in range(1, 5))
SECTION_EXT_URI = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"
P14_NS = "http://schemas.microsoft.com/office/powerpoint/2010/main"


def rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color.lstrip("#"))


def ok_word(ok: bool) -> str:
    return "compliant" if ok else "non-compliant"


def num(x: float) -> str:
    """Adaptive format: integers without decimals, small values with 1–2 decimals."""
    if float(x).is_integer() or abs(x) >= 100:
        return fmt_num(x, 0)
    return fmt_num(x, 1 if abs(x) >= 10 else 2)


# --------------------------------------------------------------------------
# Matplotlib charts (same visual identity as the deck)
# --------------------------------------------------------------------------

plt.rcParams.update({
    "font.size": 11, "axes.edgecolor": LINE, "axes.labelcolor": INK, "axes.titlesize": 12,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": LINE, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "legend.frameon": False, "text.color": INK,
})
NUM_FMT = {d: FuncFormatter(lambda v, _pos, d=d: fmt_num(v, d)) for d in (0, 1, 2)}


def _log_fmt(v: float, _pos: Any) -> str:
    digits = 0 if v >= 1 else max(0, -math.floor(math.log10(v)))
    return fmt_num(v, digits)


def _save(fig, name: str) -> Path:
    path = CHART_DIR / name
    fig.savefig(path, dpi=200, facecolor="white", bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)
    return path


def chart_path_loss(res: dict[str, Any]) -> Path:
    p, link, core = res["params"], res["link"], res["core"]
    radius = core["R_km"]
    d_max = max(radius * 1.6, p["d0_km"] * 2)
    steps = 300
    ds = [p["d0_km"] + (d_max - p["d0_km"]) * k / steps for k in range(steps + 1)]
    pl = [be.path_loss_db(d, link["PL_d0"], p["Pathloss_exp"], p["d0_km"]) for d in ds]

    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    ax.plot(ds, pl, color=ACCENT, linewidth=2.4,
            label=f"PL(d), n = {fmt_num(p['Pathloss_exp'], 1)}")
    ax.axhline(link["MAPL"], color=KO, linestyle="--", linewidth=1.6,
               label=f"MAPL = {fmt_num(link['MAPL'], 1)} dB")
    ax.axvline(radius, color=MUTED, linestyle=":", linewidth=1.4)
    ax.scatter([radius], [link["MAPL"]], s=60, color=KO, zorder=5)
    ax.annotate(f"R = {fmt_num(radius)} km", (radius, link["MAPL"]), xytext=(10, -26),
                textcoords="offset points", color=INK, fontsize=11, fontweight="bold")
    ax.scatter([p["d0_km"]], [link["PL_d0"]], s=36, color=ACCENT, zorder=5)
    ax.annotate(f"PL(d₀) = {fmt_num(link['PL_d0'], 1)} dB", (p["d0_km"], link["PL_d0"]),
                xytext=(8, 6), textcoords="offset points", color=MUTED, fontsize=10)
    ax.set_xlabel("Distance d (km)")
    ax.set_ylabel("Path loss (dB)")
    ax.xaxis.set_major_formatter(NUM_FMT[0])
    ax.yaxis.set_major_formatter(NUM_FMT[0])
    ax.set_xlim(0, d_max)
    ax.legend(loc="lower right")
    return _save(fig, "link_budget.png")


def chart_allocation(p: dict[str, Any]) -> Path:
    n_f, n = p["N_f"], p["N"]
    fig, axes = plt.subplots(2, 1, figsize=(12.4, 3.4), sharex=True)
    for ax, strategy in zip(axes, ("contiguous", "interleaved")):
        groups = be.allocate_channels(n_f, n, strategy)
        for g, channels in enumerate(groups):
            color = be.group_color(g)
            for c in channels:
                ax.add_patch(Rectangle((c - 0.5, 0), 1, 1, facecolor=color, edgecolor="white",
                                       linewidth=0.4 if n_f <= 200 else 0))
            if strategy == "contiguous" and len(channels) >= 4 and n <= 24:
                mid = (channels[0] + channels[-1]) / 2
                ax.text(mid, 0.5, f"G{g + 1}", ha="center", va="center", fontsize=9,
                        color="white", fontweight="bold")
        ax.set_ylim(0, 1)
        ax.set_yticks([])
        ax.grid(False)
        ax.spines["left"].set_visible(False)
        ax.set_title(be.ALLOCATIONS[strategy], loc="left", fontsize=12, fontweight="bold",
                     color=INK)
    axes[-1].set_xlim(0.5, n_f + 0.5)
    axes[-1].set_xlabel("Channel number (1 … N_f)")
    if n <= 16:
        handles = [Rectangle((0, 0), 1, 1, facecolor=be.group_color(g)) for g in range(n)]
        fig.legend(handles, [f"G{g + 1}" for g in range(n)], loc="lower center", ncol=n,
                   bbox_to_anchor=(0.5, -0.1), handlelength=1.2, columnspacing=1.2)
    fig.tight_layout(h_pad=1.2)
    return _save(fig, "frequency_allocation.png")


def chart_sir(p: dict[str, Any], motifs: list[dict[str, Any]]) -> Path:
    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    labels = [f"N = {m['N']}\n{fmt_num(m['channels_exact'], 1)} ch." for m in motifs]
    colors = [OK if m["SIR_ok"] else KO for m in motifs]
    xs = range(len(motifs))
    bars = ax.bar(xs, [m["SIR_dB"] for m in motifs], color=colors, width=0.6)
    for bar, m in zip(bars, motifs):
        if m["N"] == p["N"]:
            bar.set_edgecolor(INK)
            bar.set_linewidth(2.2)
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.4,
                fmt_num(m["SIR_dB"], 1), ha="center", va="bottom", fontsize=10, color=INK,
                fontweight="bold")
    ax.axhline(p["SIR_min_dB"], color=INK, linestyle="--", linewidth=1.4)
    ax.text(-0.45, p["SIR_min_dB"] + 0.4, f"SIR_min = {fmt_num(p['SIR_min_dB'], 1)} dB",
            ha="left", va="bottom", fontsize=10, color=INK)
    ax.set_xticks(list(xs), labels, fontsize=9.5)
    ax.set_ylabel("SIR (dB)")
    ax.yaxis.set_major_formatter(NUM_FMT[0])
    ax.set_ylim(0, max(max(m["SIR_dB"] for m in motifs), p["SIR_min_dB"]) * 1.15)
    ax.grid(axis="x", visible=False)
    return _save(fig, "sir_by_cluster.png")


def chart_density(p: dict[str, Any], cores: list[dict[str, Any]]) -> Path:
    """Active users per cell vs subscriber density (log-log); assumes T_act > 0."""
    area = cores[0]["area_km2"]
    marks = [c["max_density"] for c in cores] + ([p["Dst_ab"]] if p["Dst_ab"] > 0 else [])
    lo, hi = min(marks) / 5, max(marks) * 5
    xs = [lo * (hi / lo) ** (k / 200) for k in range(201)]
    fig, ax = plt.subplots(figsize=(7.0, 4.4))
    ax.plot(xs, [x * area * p["T_act"] for x in xs], color=INK, linewidth=2.2,
            label="Active subscribers / cell")
    for c, color in zip(cores, (ACCENT, "#F28E2B", "#9467F0")):
        ax.axhline(c["channels_min"], color=color, linestyle="--", linewidth=1.4,
                   label=f"Channels / cell, N = {c['N']} ({c['channels_min']})")
        ax.scatter([c["max_density"]], [c["channels_min"]], color=color, s=40, zorder=5)
    if p["Dst_ab"] > 0:
        active = p["Dst_ab"] * area * p["T_act"]
        ax.scatter([p["Dst_ab"]], [active], color=KO, s=70, zorder=6)
        ax.annotate(f"Current density: {num(p['Dst_ab'])} subs/km²\n→ {num(active)} active",
                    (p["Dst_ab"], active), xytext=(-12, 10), textcoords="offset points",
                    ha="right", fontsize=10, color=KO)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.xaxis.set_major_formatter(FuncFormatter(_log_fmt))
    ax.yaxis.set_major_formatter(FuncFormatter(_log_fmt))
    ax.set_xlim(lo, hi)
    ax.set_xlabel("Subscriber density Dst_ab (subs/km², log scale)")
    ax.set_ylabel("Users / channels per cell (log)")
    ax.legend(loc="lower right", fontsize=9.5)
    return _save(fig, "density_capacity.png")


def chart_environments(envs: list[dict[str, Any]]) -> Path:
    fig, ax = plt.subplots(figsize=(5.4, 4.2))
    xs = range(len(envs))
    bars = ax.bar(xs, [e["R_km"] for e in envs], color=ACCENT, width=0.55)
    for bar, e in zip(bars, envs):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                f"{fmt_num(e['R_km'], 1)} km", ha="center", va="bottom", fontsize=10.5,
                color=INK, fontweight="bold")
    ax.set_xticks(list(xs), [f"{e['label']}\nn = {fmt_num(e['n'], 1)}" for e in envs])
    ax.set_ylabel("Cell radius R (km)")
    ax.yaxis.set_major_formatter(NUM_FMT[0])
    ax.set_ylim(0, max(e["R_km"] for e in envs) * 1.15)
    ax.grid(axis="x", visible=False)
    return _save(fig, "environments.png")


def chart_plan(p: dict[str, Any], n_cluster: int) -> tuple[Path, dict[str, Any]]:
    res = be.compute({**p, "N": n_cluster, "grid_rows": PLAN_GRID, "grid_cols": PLAN_GRID})
    path = CHART_DIR / f"cell_plan_N{n_cluster}.png"
    render_cell_plan(res, path, dpi=200)
    return path, res


# --------------------------------------------------------------------------
# python-pptx layout building blocks
# --------------------------------------------------------------------------

def _style_run(run, size: float, color: str = INK, bold: bool = False, italic: bool = False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = rgb(color)


def _add_rich(paragraph, text: str, size: float, color: str, bold: bool = False):
    """Text with **bold** segments."""
    for k, chunk in enumerate(text.split("**")):
        if chunk:
            run = paragraph.add_run()
            run.text = chunk
            _style_run(run, size, color, bold=bold or k % 2 == 1)


def _drop_theme_style(shape) -> None:
    """Remove <p:style> (theme shadow and outline): only explicit properties apply."""
    style = shape._element.find(qn("p:style"))
    if style is not None:
        shape._element.remove(style)


def _set_bullet(paragraph, level: int, color: str):
    ppr = paragraph._p.get_or_add_pPr()
    indent = Inches(0.28)
    ppr.set("marL", str(int(indent * (level + 1))))
    ppr.set("indent", str(-int(indent)))
    for tag in ("a:buClr", "a:buFont", "a:buChar", "a:buNone"):
        for el in ppr.findall(qn(tag)):
            ppr.remove(el)
    bu_clr = ppr.makeelement(qn("a:buClr"), {})
    clr = bu_clr.makeelement(qn("a:srgbClr"), {"val": color.lstrip("#")})
    bu_clr.append(clr)
    ppr.append(bu_clr)
    ppr.append(ppr.makeelement(qn("a:buFont"), {"typeface": "Arial"}))
    ppr.append(ppr.makeelement(qn("a:buChar"), {"char": "•" if level == 0 else "–"}))


def textbox(slide, x, y, w, h, paragraphs, size: float = 16, color: str = INK,
            bullets: bool = False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
            bold: bool = False, spacing: float = 6):
    """paragraphs: str or list of str / (str, level). Text supports **bold**."""
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    items = [paragraphs] if isinstance(paragraphs, str) else paragraphs
    for k, item in enumerate(items):
        text, level = (item, 0) if isinstance(item, str) else item
        para = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        para.alignment = align
        para.space_after = Pt(spacing)
        item_size = size if level == 0 else size - 2
        _add_rich(para, text, item_size, color if level == 0 else MUTED, bold)
        if bullets:
            _set_bullet(para, level, ACCENT if level == 0 else MUTED)
    return box


def rect(slide, x, y, w, h, fill: str, line: str | None = None, shape=MSO_SHAPE.RECTANGLE):
    shp = slide.shapes.add_shape(shape, x, y, w, h)
    shp.fill.solid()
    shp.fill.fore_color.rgb = rgb(fill)
    if line:
        shp.line.color.rgb = rgb(line)
        shp.line.width = Pt(1)
    else:
        shp.line.fill.background()
    _drop_theme_style(shp)
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        shp.adjustments[0] = 0.08
    return shp


def card(slide, x, y, w, h, value: str, label: str, color: str = ACCENT):
    """Key indicator: large value + label, coloured left edge."""
    rect(slide, x, y, w, h, LIGHT)
    rect(slide, x, y, Inches(0.07), h, color)
    textbox(slide, x + Inches(0.2), y + Inches(0.08), w - Inches(0.3), Inches(0.55), value,
            size=22, color=color, bold=True)
    textbox(slide, x + Inches(0.2), y + Inches(0.6), w - Inches(0.3), h - Inches(0.65), label,
            size=13, color=MUTED, spacing=0)


def formula_box(slide, x, y, w, h, lines: list[str], size: float = 17):
    rect(slide, x, y, w, h, ACCENT_TINT)
    rect(slide, x, y, Inches(0.07), h, ACCENT)
    textbox(slide, x + Inches(0.25), y + Inches(0.12), w - Inches(0.4), h - Inches(0.2), lines,
            size=size, spacing=8, anchor=MSO_ANCHOR.MIDDLE)


def picture(slide, path: Path, x, y, max_w, max_h, center: bool = True):
    """Insert the image, keeping its aspect ratio inside the box (x, y, max_w, max_h)."""
    with Image.open(path) as img:
        ratio = img.width / img.height
    w, h = max_w, int(max_w / ratio)
    if h > max_h:
        h, w = max_h, int(max_h * ratio)
    if center:
        x, y = x + (max_w - w) // 2, y + (max_h - h) // 2
    return slide.shapes.add_picture(str(path), x, y, w, h)


def table(slide, x, y, w, rows: list[list[str]], col_w: list[float], row_h: float = 0.42,
          size: float = 14, highlight: set[int] | None = None, align_right_from: int = 1):
    """Styled table: accent header, banded rows, ``highlight`` rows (data index) in green."""
    highlight = highlight or set()
    n_rows, n_cols = len(rows), len(rows[0])
    shp = slide.shapes.add_table(n_rows, n_cols, x, y, w, Inches(row_h * n_rows))
    tbl = shp.table
    tbl.first_row = True
    tbl.horz_banding = False
    total = sum(col_w)
    widths = [int(w * cw / total) for cw in col_w]
    widths[-1] = w - sum(widths[:-1])
    for c, cw in enumerate(widths):
        tbl.columns[c].width = Emu(cw)
    for r in range(n_rows):
        tbl.rows[r].height = Inches(row_h)
        for c in range(n_cols):
            cell = tbl.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(0.1)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r == 0:
                fill, color, bold = ACCENT, "#FFFFFF", True
            elif (r - 1) in highlight:
                fill, color, bold = OK_TINT, OK, True
            else:
                fill, color, bold = ("#FFFFFF" if r % 2 else LIGHT), INK, False
            cell.fill.fore_color.rgb = rgb(fill)
            tf = cell.text_frame
            tf.word_wrap = True
            para = tf.paragraphs[0]
            para.alignment = PP_ALIGN.RIGHT if (c >= align_right_from and r > 0) else (
                PP_ALIGN.CENTER if (r == 0 and c >= align_right_from) else PP_ALIGN.LEFT)
            value = rows[r][c]
            text, cell_color = value if isinstance(value, tuple) else (value, color)
            _add_rich(para, text, size, cell_color, bold)
    return shp


def arrow(slide, x1, y1, x2, y2, color: str = MUTED):
    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
    conn.line.color.rgb = rgb(color)
    conn.line.width = Pt(2)
    line = conn.line._get_or_add_ln()
    line.append(line.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}))
    _drop_theme_style(conn)
    return conn


# --------------------------------------------------------------------------
# Deck, parts and sections
# --------------------------------------------------------------------------

@dataclass
class Part:
    number: int
    title: str
    presenter: str
    preview: list[str]
    handover: str
    builders: list[Callable[["Deck"], None]] = field(default_factory=list)
    first: int = 0  # 1-based slide number of the part's first slide (filled in by build)
    last: int = 0

    @property
    def label(self) -> str:
        return f"Part {self.number} · {self.title}"

    @property
    def slide_range(self) -> str:
        return f"{self.first}–{self.last}"


class Deck:
    def __init__(self) -> None:
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = SLIDE_W, SLIDE_H
        self.blank = self.prs.slide_layouts[6]
        self.part: Part | None = None
        self.content_tags: dict[int, Part] = {}  # slide index -> part, for the footer tag
        self.sections: list[tuple[str, list]] = []  # (name, slides)

    def new_slide(self):
        s = self.prs.slides.add_slide(self.blank)
        if self.part is not None:
            self.sections[-1][1].append(s)
        return s

    def slide(self, title: str, subtitle: str | None, notes: str):
        s = self.new_slide()
        if self.part is not None:
            self.content_tags[len(self.prs.slides) - 1] = self.part
        rect(s, MARGIN, Inches(0.5), Inches(0.08), Inches(0.62), ACCENT)
        textbox(s, MARGIN + Inches(0.22), Inches(0.42), CONTENT_W - Inches(0.22), Inches(0.62),
                title, size=30, bold=True, anchor=MSO_ANCHOR.MIDDLE, spacing=0)
        if subtitle:
            textbox(s, MARGIN + Inches(0.22), Inches(1.0), CONTENT_W - Inches(0.22), Inches(0.38),
                    subtitle, size=15, color=MUTED, spacing=0)
        s.notes_slide.notes_text_frame.text = notes
        return s

    def start_part(self, part: Part, carry: list | None = None) -> None:
        """Open a section; ``carry`` slides (title, agenda) are moved into it."""
        self.part = part
        self.sections.append((part.label, list(carry or [])))

    def end_part(self) -> None:
        last = self.sections[-1][1][-1]
        tf = last.notes_slide.notes_text_frame
        tf.text = f"{tf.text}\n\n{self.part.handover}"

    def _write_sections(self) -> None:
        """Add the p14:sectionLst extension so the parts show as sections in PowerPoint."""
        pres = self.prs.part._element
        ext_lst = pres.find(qn("p:extLst"))
        if ext_lst is None:
            ext_lst = pres.makeelement(qn("p:extLst"), {})
            pres.append(ext_lst)
        for ext in ext_lst.findall(qn("p:ext")):
            if ext.get("uri") == SECTION_EXT_URI:
                ext_lst.remove(ext)
        ext = ext_lst.makeelement(qn("p:ext"), {"uri": SECTION_EXT_URI})
        sec_lst = ext.makeelement(f"{{{P14_NS}}}sectionLst", {}, nsmap={"p14": P14_NS})
        for name, slides in self.sections:
            sec = sec_lst.makeelement(f"{{{P14_NS}}}section",
                                      {"name": name, "id": "{" + str(uuid.uuid4()).upper() + "}"})
            ids = sec.makeelement(f"{{{P14_NS}}}sldIdLst", {})
            for s in slides:
                ids.append(ids.makeelement(f"{{{P14_NS}}}sldId", {"id": str(s.slide_id)}))
            sec.append(ids)
            sec_lst.append(sec)
        ext.append(sec_lst)
        ext_lst.append(ext)

    def save(self, path: Path) -> None:
        slides = list(self.prs.slides)
        for k, s in enumerate(slides[1:], start=2):
            line = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, MARGIN, Inches(6.98),
                                          SLIDE_W - MARGIN, Inches(6.98))
            line.line.color.rgb = rgb(LINE)
            line.line.width = Pt(0.75)
            _drop_theme_style(line)
            textbox(s, MARGIN, Inches(7.02), Inches(5.5), Inches(0.3),
                    "GSM Radio Planning — RT5 · Mini-project 2", size=11, color=MUTED,
                    spacing=0)
            part = self.content_tags.get(k - 1)
            if part is not None:
                textbox(s, SLIDE_W - MARGIN - Inches(6.2), Inches(7.02), Inches(4.6),
                        Inches(0.3), f"Part {part.number} · {part.presenter}", size=11,
                        color=ACCENT, bold=True, align=PP_ALIGN.RIGHT, spacing=0)
            textbox(s, SLIDE_W - MARGIN - Inches(1.5), Inches(7.02), Inches(1.5), Inches(0.3),
                    f"{k} / {len(slides)}", size=11, color=MUTED, align=PP_ALIGN.RIGHT,
                    spacing=0)
        self._write_sections()
        self.prs.save(path)


# --------------------------------------------------------------------------
# Slides
# --------------------------------------------------------------------------

def slide_title(deck: Deck, res: dict[str, Any], parts: list[Part]) -> None:
    p, core = res["params"], res["core"]
    s = deck.new_slide()
    rect(s, 0, 0, Inches(0.35), SLIDE_H, ACCENT)
    textbox(s, Inches(1.2), Inches(1.7), Inches(10.5), Inches(0.5),
            "RT5 · Network Planning and Optimisation · Mini-project 2",
            size=18, color=ACCENT, bold=True, spacing=0)
    textbox(s, Inches(1.2), Inches(2.35), Inches(11), Inches(1.9),
            "GSM Mobile Network Planning", size=44, bold=True, spacing=0)
    textbox(s, Inches(1.2), Inches(3.5), Inches(11), Inches(0.9),
            "A Python radio-dimensioning tool: link budget, frequency reuse, SIR and capacity",
            size=20, color=MUTED, spacing=0)
    rect(s, Inches(1.2), Inches(4.65), Inches(1.4), Inches(0.05), ACCENT)
    textbox(s, Inches(1.2), Inches(4.9), Inches(11), Inches(0.9),
            [", ".join(part.presenter for part in parts) + " — radio planning engineers",
             dt.date.today().strftime("%B %Y")], size=18, spacing=4)
    s.notes_slide.notes_text_frame.text = (
        "Good morning. We are going to present the radio dimensioning of a GSM network, done "
        "with the Python tool we built for this project. We will answer three questions: how "
        f"large a cell can be (about {fmt_num(core['R_km'], 1)} km), which frequency-reuse "
        f"pattern keeps the quality above the {fmt_num(p['SIR_min_dB'], 1)} dB SIR threshold, "
        "and how many subscribers the network can serve. We will close with a quantified "
        "recommendation. The talk is split into four parts, one per team member.")
    return s


def slide_agenda(deck: Deck, parts: list[Part]):
    s = deck.new_slide()
    rect(s, MARGIN, Inches(0.5), Inches(0.08), Inches(0.62), ACCENT)
    textbox(s, MARGIN + Inches(0.22), Inches(0.42), CONTENT_W - Inches(0.22), Inches(0.62),
            "Agenda", size=30, bold=True, anchor=MSO_ANCHOR.MIDDLE, spacing=0)
    textbox(s, MARGIN + Inches(0.22), Inches(1.0), CONTENT_W - Inches(0.22), Inches(0.38),
            "Four parts, four presenters — about 4 to 5 minutes each", size=15, color=MUTED,
            spacing=0)
    gap = Inches(0.25)
    w = (CONTENT_W - 3 * gap) // 4
    y, h = CONTENT_TOP + Inches(0.2), Inches(4.9)
    for k, part in enumerate(parts):
        x = MARGIN + k * (w + gap)
        rect(s, x, y, w, h, LIGHT)
        rect(s, x, y, w, Inches(0.08), ACCENT)
        textbox(s, x + Inches(0.2), y + Inches(0.3), w - Inches(0.4), Inches(0.5),
                f"Part {part.number}", size=16, color=ACCENT, bold=True, spacing=0)
        textbox(s, x + Inches(0.2), y + Inches(0.75), w - Inches(0.4), Inches(0.9),
                part.title, size=21, bold=True, spacing=0)
        textbox(s, x + Inches(0.2), y + Inches(1.65), w - Inches(0.4), Inches(0.4),
                part.presenter, size=16, color=INK, spacing=0)
        textbox(s, x + Inches(0.2), y + Inches(2.05), w - Inches(0.4), Inches(0.4),
                f"Slides {part.slide_range}", size=14, color=MUTED, spacing=0)
        textbox(s, x + Inches(0.2), y + Inches(2.6), w - Inches(0.4), h - Inches(2.75),
                part.preview, size=14, bullets=True, spacing=6)
    s.notes_slide.notes_text_frame.text = (
        "Here is the plan. "
        + " ".join(f"Part {part.number}, {part.title.lower()}, is presented by "
                   f"{part.presenter} (slides {part.slide_range})." for part in parts)
        + " Each part takes about four to five minutes.")
    return s


def slide_divider(deck: Deck, part: Part) -> None:
    s = deck.new_slide()
    rect(s, 0, 0, Inches(0.35), SLIDE_H, ACCENT)
    textbox(s, Inches(1.2), Inches(1.9), Inches(11), Inches(0.5), f"Part {part.number}",
            size=22, color=ACCENT, bold=True, spacing=0)
    textbox(s, Inches(1.2), Inches(2.5), Inches(11), Inches(1.0), part.title, size=44,
            bold=True, spacing=0)
    textbox(s, Inches(1.2), Inches(3.45), Inches(11), Inches(0.5),
            f"Presented by {part.presenter} · slides {part.slide_range}", size=20,
            color=MUTED, spacing=0)
    rect(s, Inches(1.2), Inches(4.2), Inches(1.4), Inches(0.05), ACCENT)
    textbox(s, Inches(1.2), Inches(4.45), Inches(10.5), Inches(1.8), part.preview, size=18,
            bullets=True, spacing=6)
    s.notes_slide.notes_text_frame.text = (
        f"{part.presenter}: in this part I will cover the following — "
        + "; ".join(part.preview) + ".")


def slide_objectives(deck: Deck, res: dict[str, Any]) -> None:
    s = deck.slide("Objectives & Approach", "A small development cycle, from specification "
                   "to validation", notes=(
        "The project follows a four-step development cycle. The parameters are specified in "
        "params.json, the back end computes every quantity, the web interface lets us explore "
        "them and export the cell plan, and finally we validate the results — the SIR "
        "constraint in particular. The assumptions on the right come from the assignment: "
        "they simplify the problem, and we will come back to their limits at the end."))
    steps = [("1. Specification", "params.json\ninputs & units"),
             ("2. Back end", "back_end.py\nradio models"),
             ("3. Interface", "front_end.py\nweb + PNG export"),
             ("4. Validation", "SIR, capacity,\nsensitivity")]
    w, gap, y = Inches(2.7), Inches(0.37), CONTENT_TOP + Inches(0.1)
    for k, (head, body) in enumerate(steps):
        x = MARGIN + k * (w + gap)
        rect(s, x, y, w, Inches(1.25), ACCENT if k % 2 == 0 else INK,
             shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        textbox(s, x + Inches(0.15), y + Inches(0.1), w - Inches(0.3), Inches(0.4), head,
                size=17, color="#FFFFFF", bold=True, spacing=0)
        textbox(s, x + Inches(0.15), y + Inches(0.52), w - Inches(0.3), Inches(0.7),
                body.split("\n"), size=14, color="#FFFFFF", spacing=0)
        if k < len(steps) - 1:
            arrow(s, x + w + Inches(0.04), y + Inches(0.62), x + w + gap - Inches(0.04),
                  y + Inches(0.62))
    col_y = Inches(3.2)
    col_w = (CONTENT_W - Inches(0.5)) // 2
    textbox(s, MARGIN, col_y, col_w, Inches(0.4), "What the tool does", size=19, bold=True,
            color=ACCENT)
    textbox(s, MARGIN, col_y + Inches(0.5), col_w, Inches(3), [
        "Compute the **cell radius R** and the **reuse distance D**",
        "Check the **S/I** interference constraint of the cluster",
        "Estimate **channels and subscribers** per cell",
        "Generate and export a **hexagonal map** of the network",
    ], size=16, bullets=True)
    x2 = MARGIN + col_w + Inches(0.5)
    textbox(s, x2, col_y, col_w, Inches(0.4), "Assumptions from the brief (§3)", size=19,
            bold=True, color=ACCENT)
    textbox(s, x2, col_y + Inches(0.5), col_w, Inches(3), [
        "**Log-distance** propagation, exponent n depends on the environment",
        f"Antenna gains: flat **{fmt_num(be.G_ANT_DB, 0)} dB** (transmit + receive)",
        f"SIR: **first tier** only ({be.N_INTERFERERS} interferers)",
        "**Perfect hexagonal** cells, no terrain or obstacles",
        "Terrain and urban irregularities ignored",
    ], size=16, bullets=True)


def _param_value(spec: dict[str, Any], value: Any) -> str:
    if spec["key"] == "PL_d0_dB" and value is None:
        return "computed (free space)"
    if spec["key"] == "allocation":
        return be.ALLOCATIONS[value]
    if spec["key"] == "T_act":
        return f"{fmt_num(value, 2)} ({fmt_num(value * 100, 0)} %)"
    if isinstance(value, float) and not value.is_integer():
        text = fmt_num(value, 3).rstrip("0").rstrip(".")
    else:
        text = fmt_num(value, 0)
    unit = spec.get("unit", "")
    return f"{text} {unit}".strip()


def slide_parameters(deck: Deck, res: dict[str, Any]) -> None:
    p = res["params"]
    s = deck.slide("Input Parameters", "Read from params.json and validated by the back end "
                   "(types, bounds, valid cluster size N)", notes=(
        "This is the parameter set used throughout the presentation. It is read from "
        "params.json and validated by the back end. The key points: the BTS transmits at "
        f"{fmt_num(p['P_BTS_dBm'], 0)} dBm but the mobile only at {fmt_num(p['P_MS_dBm'], 0)} "
        f"dBm, and that is what sizes the link. We have {p['N_f']} channels at "
        f"{fmt_num(p['f_port_MHz'], 0)} MHz, a cluster size N = {p['N']} and an SIR threshold "
        f"of {fmt_num(p['SIR_min_dB'], 1)} dB. On the traffic side: "
        f"{fmt_num(p['Dst_ab'], 0)} subscribers per km², {fmt_num(p['T_act'] * 100, 0)} % of "
        f"them active at the same time, over a {fmt_num(p['zone_km2'], 0)} km² area. The "
        f"{fmt_num(be.G_ANT_DB, 0)} dB antenna gain is a constant given in the brief."))
    specs = {spec["key"]: spec for spec in be.PARAM_SCHEMA}
    left_keys = ["P_BTS_dBm", "P_MS_dBm", "P_sens_dBm", "N_f", "f_port_MHz", "Pathloss_exp",
                 "d0_km", "PL_d0_dB"]
    right_keys = ["N", "SIR_min_dB", "Dst_ab", "T_act", "zone_km2", "allocation"]
    header = ["Parameter", "JSON key", "Value"]

    def rows_for(keys):
        return [header] + [[specs[k]["label"], k, _param_value(specs[k], p[k])] for k in keys]

    right = rows_for(right_keys)
    right.append(["Plan grid", "grid_rows/cols", f"{p['grid_rows']} × {p['grid_cols']}"])
    right.append(["Antenna gain (fixed)", "G_ant", f"{fmt_num(be.G_ANT_DB, 0)} dB"])
    col_w = (CONTENT_W - Inches(0.4)) // 2
    table(s, MARGIN, CONTENT_TOP, col_w, rows_for(left_keys), [2.4, 1.6, 2.0], row_h=0.5,
          size=14, align_right_from=2)
    table(s, MARGIN + col_w + Inches(0.4), CONTENT_TOP, col_w, right, [2.1, 1.5, 2.4],
          row_h=0.5, size=14, align_right_from=2)


def slide_architecture(deck: Deck, res: dict[str, Any]) -> None:
    has_ui = INTERFACE_PNG.exists()  # screenshot shown on the next slide
    s = deck.slide("Tool Architecture", "One parameter source, one computation core, "
                   "one interface and the exports", notes=(
        "The tool is split into independent building blocks. params.json is the single source "
        "of parameters. back_end.py holds all the calculations — link budget, radius, cluster, "
        "SIR, channel allocation and the hexagonal map — and has no dependency on any user "
        "interface, which makes it testable. front_end.py is a web interface served by Python: "
        "you change a parameter and see the results and the plan immediately. Finally the "
        "exports: an annotated PNG of the plan, and this very presentation, regenerated "
        "automatically from the same calculations — not a single figure is typed by hand."
        + (" The next slide shows the web interface in action." if has_ui else "")))
    blocks = [("params.json", "Input parameters,\neditable and validated"),
              ("back_end.py", "Link budget, R, D,\nSIR, channels, map"),
              ("front_end.py", "Web interface\nserved by Python"),
              ("Exports", "Annotated PNG plan,\nPPTX presentation")]
    w, gap, y, h = Inches(2.6), Inches(0.47), CONTENT_TOP + Inches(0.1), Inches(1.5)
    for k, (head, body) in enumerate(blocks):
        x = MARGIN + k * (w + gap)
        rect(s, x, y, w, h, LIGHT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        rect(s, x, y, w, Inches(0.08), ACCENT)
        textbox(s, x + Inches(0.18), y + Inches(0.2), w - Inches(0.3), Inches(0.45), head,
                size=19, bold=True, color=ACCENT, spacing=0)
        textbox(s, x + Inches(0.18), y + Inches(0.7), w - Inches(0.3), Inches(0.75),
                body.split("\n"), size=14, color=INK, spacing=0)
        if k < len(blocks) - 1:
            arrow(s, x + w + Inches(0.05), y + h // 2, x + w + gap - Inches(0.05), y + h // 2,
                  color=ACCENT)
    bullets = [
        "**Single source of truth**: the parameter schema (labels, units, bounds) also "
        "drives the web form",
        "**Testable core**: back_end.py has no GUI dependency and is covered by unit tests",
        "**Traceability**: charts and slides are regenerated from the same calculations",
    ]
    textbox(s, MARGIN, y + h + Inches(0.6), CONTENT_W, Inches(2.6), bullets, size=18,
            bullets=True, spacing=16)


def slide_interface(deck: Deck, res: dict[str, Any]) -> None:
    p, core = res["params"], res["core"]
    s = deck.slide("The Web Interface", "front_end.py: parameters, verdict and interactive "
                   "plan in the browser", notes=(
        "This is the web interface, served directly by Python. On the left, the parameter "
        "form, generated from the back-end schema with its units and bounds. At the top, a "
        f"banner gives the SIR verdict straight away: with N = {p['N']}, the SIR is "
        f"{fmt_num(core['SIR_dB'])} dB, which is {ok_word(core['SIR_ok'])}. The cards show the "
        "key indicators: radius, reuse distance, channels and subscribers per cell. In the "
        "centre, the hexagonal map is interactive: select a cell and the inspector lists its "
        "channels and draws the reuse-distance circle around it. Every change is recomputed by "
        "the same back end that produced the figures in this deck, and the plan can be "
        "exported as an annotated PNG."))
    img_w = Inches(8.6)
    pic = picture(s, INTERFACE_PNG, MARGIN, CONTENT_TOP, img_w,
                  CONTENT_BOTTOM - CONTENT_TOP - Inches(0.1), center=False)
    pic.line.color.rgb = rgb(LINE)
    pic.line.width = Pt(0.75)
    cx = MARGIN + pic.width + Inches(0.35)
    textbox(s, cx, CONTENT_TOP, SLIDE_W - MARGIN - cx, CONTENT_BOTTOM - CONTENT_TOP, [
        "**Parameters**: form generated from the schema (units, bounds)",
        "Instant SIR **verdict** and key indicators",
        "**Interactive map**: selected cell, reuse circle D",
        "**Inspector**: channels of the cell",
        "Annotated PNG **export** of the plan",
    ], size=15, bullets=True, spacing=10)


def slide_link_budget(deck: Deck, res: dict[str, Any], chart: Path) -> None:
    p, link, core = res["params"], res["link"], res["core"]
    free_space = link["PL_d0_mode"] == "free space"
    pl_d0_line = (f"PL(d₀) = 20·log₁₀(d₀) + 20·log₁₀(f) + 32.45 = **{fmt_num(link['PL_d0'])} dB**"
                  if free_space else f"PL(d₀) fixed = **{fmt_num(link['PL_d0'])} dB**")
    s = deck.slide("Model 1 — Link Budget", "The cell radius is set by the weakest link: "
                   f"{link['limiting_link']}", notes=(
        "The link budget gives the maximum allowable path loss. We take the weaker of the two "
        f"transmit powers: min({fmt_num(p['P_BTS_dBm'], 0)}, {fmt_num(p['P_MS_dBm'], 0)}) = "
        f"{fmt_num(link['P_TX'], 0)} dBm, so the {link['limiting_link']} is the limiting link. "
        f"MAPL = {fmt_num(link['P_TX'], 0)} − ({fmt_num(p['P_sens_dBm'], 0)}) + "
        f"{fmt_num(link['G_ant'], 0)} = {fmt_num(link['MAPL'], 1)} dB. The reference loss at "
        f"{fmt_num(p['d0_km'], 0)} km is {fmt_num(link['PL_d0'])} dB ("
        + (f"free-space Friis formula at {fmt_num(p['f_port_MHz'], 0)} MHz"
           if free_space else "fixed value from the parameters")
        + f"). With the log-distance model and an exponent of {fmt_num(p['Pathloss_exp'], 1)}, "
        f"we look for the distance where the path loss reaches the MAPL: R = "
        f"{fmt_num(core['R_km'])} km, i.e. {fmt_num(core['area_km2'], 1)} km² per cell. On the "
        "chart, that is where the blue curve crosses the red line."))
    left_w = Inches(6.0)
    formula_box(s, MARGIN, CONTENT_TOP, left_w, Inches(2.2), [
        "P_TX = min(P_BTS, P_MS) = " f"**{fmt_num(link['P_TX'], 0)} dBm**",
        "MAPL = P_TX − P_sens + G_ant = " f"**{fmt_num(link['MAPL'], 1)} dB**",
        "PL(d) = PL(d₀) + 10·n·log₁₀(d / d₀)",
        pl_d0_line,
    ], size=16)
    formula_box(s, MARGIN, CONTENT_TOP + Inches(2.4), left_w, Inches(0.8), [
        f"PL(R) = MAPL ⇒ R = d₀·10^((MAPL − PL(d₀)) / 10n) = **{fmt_num(core['R_km'])} km**",
    ], size=15)
    cw = (left_w - Inches(0.3)) // 3
    cy = CONTENT_TOP + Inches(3.45)
    card(s, MARGIN, cy, cw, Inches(1.25), f"{fmt_num(link['MAPL'], 1)} dB", "MAPL")
    card(s, MARGIN + cw + Inches(0.15), cy, cw, Inches(1.25), f"{fmt_num(core['R_km'])} km",
         "Cell radius R")
    card(s, MARGIN + 2 * (cw + Inches(0.15)), cy, cw, Inches(1.25),
         f"{fmt_num(core['area_km2'], 0)} km²", "Area / cell")
    cx = MARGIN + left_w + Inches(0.3)
    picture(s, chart, cx, CONTENT_TOP, SLIDE_W - MARGIN - cx, CONTENT_BOTTOM - CONTENT_TOP)


def slide_reuse(deck: Deck, res: dict[str, Any]) -> None:
    p, core, cl = res["params"], res["core"], res["cluster"]
    ok = core["SIR_ok"]
    verdict_color = OK if ok else KO
    s = deck.slide("Model 2 — Frequency Reuse & SIR", "The larger the cluster, the further "
                   "apart the co-channel cells", notes=(
        "Frequencies are reused in clusters of N cells, with N = i² + ij + j² so that the "
        f"cluster tiles the plane. For N = {p['N']}, i = {cl['i']} and j = {cl['j']}. The "
        "distance between cells sharing the same frequencies is D = R√(3N) = "
        f"{fmt_num(core['D_km'])} km, i.e. {fmt_num(core['q'])} times the radius. Counting only "
        f"the 6 first-tier interferers, the SIR is (1/6)(D/R)^n = {fmt_num(core['SIR_lin'], 1)}, "
        f"or {fmt_num(core['SIR_dB'])} dB. Against the {fmt_num(p['SIR_min_dB'], 1)} dB "
        f"threshold the margin is {fmt_num(core['SIR_margin_dB'])} dB, so the cluster is "
        f"{ok_word(ok)}."
        + ("" if ok else f" We need at least N = {cl['N_min_for_SIR']}, as the validation "
           "will show." if cl["N_min_for_SIR"] else
           " No reasonable cluster size is enough: sectorisation will be required.")))
    left_w = Inches(6.3)
    formula_box(s, MARGIN, CONTENT_TOP, left_w, Inches(2.5), [
        "N = i² + i·j + j²   (3, 4, 7, 9, 12, 13 …)",
        "D = R · √(3N)   ⇒   q = D / R = √(3N)",
        "S/I = (1/6) · (D/R)ⁿ   (6 interferers)",
        "S/I (dB) = 10·n·log₁₀(q) − 10·log₁₀(6)",
    ], size=17)
    textbox(s, MARGIN, CONTENT_TOP + Inches(3.15), left_w, Inches(2.2), [
        "A larger N pushes co-channel cells apart: **SIR goes up**",
        "But N_f is shared among N cells: **fewer channels per cell**",
        "SIR depends only on N and n — **not on R** or transmit power",
    ], size=16, bullets=True, spacing=8)
    cx = MARGIN + left_w + Inches(0.4)
    cw = SLIDE_W - MARGIN - cx
    half = (cw - Inches(0.2)) // 2
    card(s, cx, CONTENT_TOP, half, Inches(1.25), f"N = {p['N']}",
         f"Cluster (i = {cl['i']}, j = {cl['j']})")
    card(s, cx + half + Inches(0.2), CONTENT_TOP, half, Inches(1.25), f"{fmt_num(core['q'])}",
         "q = D / R")
    card(s, cx, CONTENT_TOP + Inches(1.45), half, Inches(1.25), f"{fmt_num(core['D_km'])} km",
         "Reuse distance D")
    card(s, cx + half + Inches(0.2), CONTENT_TOP + Inches(1.45), half, Inches(1.25),
         f"{fmt_num(core['SIR_lin'], 1)}", "Linear S/I")
    card(s, cx, CONTENT_TOP + Inches(2.9), cw, Inches(1.4),
         f"SIR = {fmt_num(core['SIR_dB'])} dB",
         f"{ok_word(ok).capitalize()} with the {fmt_num(p['SIR_min_dB'], 1)} dB threshold "
         f"(margin {fmt_num(core['SIR_margin_dB'])} dB)", color=verdict_color)


def slide_allocation(deck: Deck, res: dict[str, Any], chart: Path) -> None:
    p, core, cmap = res["params"], res["core"], res["map"]
    extra = p["N_f"] % p["N"]
    min_d = cmap["min_cochannel_km"]
    s = deck.slide("Frequency Allocation", f"{p['N_f']} channels split into N = {p['N']} "
                   f"groups — chosen strategy: {be.ALLOCATIONS[p['allocation']].lower()}",
                   notes=(
        f"The {p['N_f']} channels are split into {p['N']} groups, one per cell of the cluster. "
        f"{p['N_f']} = {p['N']} × {core['channels_min']} + {extra}: the {extra} remaining "
        f"channels go to the first groups, which get {core['channels_max']} channels while the "
        f"others get {core['channels_min']}. At the top, contiguous allocation gives "
        "consecutive blocks; at the bottom, interleaved allocation assigns channel c to group "
        "(c − 1) mod N, which spreads the channels of a cell apart and reduces adjacent-channel "
        "interference — that is our choice. Either way, a group is only reused at a distance "
        f"of at least D = {fmt_num(core['D_km'])} km"
        + (f"; on the map, the closest co-channel cells are {fmt_num(min_d)} km apart." if min_d
           else ".")))
    ch_h = Inches(3.15)
    picture(s, chart, MARGIN, CONTENT_TOP, CONTENT_W, ch_h)
    top = CONTENT_TOP + ch_h + Inches(0.2)
    col_w = (CONTENT_W - Inches(0.4)) // 2
    textbox(s, MARGIN, top, col_w, CONTENT_BOTTOM - top, [
        f"Remainder N_f mod N = **{extra}**: groups G1 to G{extra} get "
        f"**{core['channels_max']}** channels, the others **{core['channels_min']}**" if extra else
        f"N_f divisible by N: **{core['channels_min']}** channels per group",
        "**Contiguous**: consecutive blocks — simple, but adjacent channels in the same cell",
    ], size=15, bullets=True, spacing=6)
    textbox(s, MARGIN + col_w + Inches(0.4), top, col_w, CONTENT_BOTTOM - top, [
        "**Interleaved**: channel c → group (c − 1) mod N, channels of a cell N apart",
        f"Co-channel cells at least **D = {fmt_num(core['D_km'])} km** apart"
        + (f" (map: {fmt_num(min_d)} km, {'OK' if cmap['cochannel_ok'] else 'KO'})"
           if min_d else ""),
    ], size=15, bullets=True, spacing=6)


def slide_comparison(deck: Deck, res: dict[str, Any], motifs: list[dict[str, Any]]) -> None:
    p = res["params"]
    rows = [["Cluster (N)", "R (km)", "D (km)", "SIR (dB)", "Channels / cell",
             "Subscribers / cell", "SIR compliance"]]
    for m in motifs:
        rows.append([f"N = {m['N']}", fmt_num(m["R_km"]), fmt_num(m["D_km"]),
                     fmt_num(m["SIR_dB"]),
                     f"{fmt_num(m['channels_exact'])} ({m['channels_min']}–{m['channels_max']})",
                     fmt_num(m["subscribers"], 0),
                     (ok_word(m["SIR_ok"]).capitalize(), OK if m["SIR_ok"] else KO)])
    highlight = {k for k, m in enumerate(motifs) if m["SIR_ok"]}
    best = next((m for m in motifs if m["SIR_ok"]), None)
    s = deck.slide("Cluster Comparison", "Same radius, same traffic: only the SIR / channels "
                   f"trade-off changes (threshold {fmt_num(p['SIR_min_dB'], 1)} dB)", notes=(
        "This table compares the three cluster sizes requested in the brief. The radius does "
        f"not depend on the cluster: {fmt_num(motifs[0]['R_km'])} km in all three cases, so "
        f"the number of subscribers per cell is the same, {fmt_num(motifs[0]['subscribers'], 0)}. "
        "What changes is that the reuse distance and the SIR grow with N, while the number of "
        "channels per cell drops. "
        + " ".join(f"N = {m['N']}: SIR {fmt_num(m['SIR_dB'], 1)} dB, "
                   f"{fmt_num(m['channels_exact'], 1)} channels, {ok_word(m['SIR_ok'])}."
                   for m in motifs)
        + (f" The smallest compliant cluster in the table is N = {best['N']}, highlighted in "
           "green." if best else " None of these clusters meets the threshold.")))
    table(s, MARGIN, CONTENT_TOP + Inches(0.1), CONTENT_W, rows,
          [1.3, 1.1, 1.1, 1.1, 1.9, 1.8, 1.8], row_h=0.62, size=16, highlight=highlight)
    top = CONTENT_TOP + Inches(0.1) + Inches(0.62 * len(rows)) + Inches(0.45)
    textbox(s, MARGIN, top, CONTENT_W, CONTENT_BOTTOM - top, [
        f"R = **{fmt_num(motifs[0]['R_km'])} km** for every cluster: it depends only on the "
        "link budget",
        "N ↑ ⇒ **D and SIR ↑** but **channels / cell ↓** (N_f / N)",
        (f"Green rows: SIR ≥ {fmt_num(p['SIR_min_dB'], 1)} dB; the smallest compliant cluster "
         f"is **N = {best['N']}**") if best else
        f"No cluster in the table reaches {fmt_num(p['SIR_min_dB'], 1)} dB",
    ], size=16, bullets=True, spacing=8)


def slide_plan(deck: Deck, plan_png: Path, plan_res: dict[str, Any], reason: str) -> None:
    p, core, cmap = plan_res["params"], plan_res["core"], plan_res["map"]
    ok = core["SIR_ok"]
    s = deck.slide(f"{PLAN_GRID} × {PLAN_GRID} Cell Plan — Cluster N = {p['N']}", reason,
                   notes=(
        f"Here is the {PLAN_GRID} × {PLAN_GRID} cell plan for N = {p['N']}. Each colour is a "
        "frequency group; the black outline marks the reference cluster of "
        f"{p['N']} cells, and the red arrow shows the reuse distance D = "
        f"{fmt_num(core['D_km'])} km between two co-channel cells. The legend on the right "
        "lists the exact channels of each group. "
        + (f"The closest co-channel cells on the map are {fmt_num(cmap['min_cochannel_km'])} "
           "km apart, consistent with D. " if cmap["min_cochannel_km"] else "")
        + f"Resulting SIR: {fmt_num(core['SIR_dB'])} dB, {ok_word(ok)}."))
    img_w = Inches(8.9)
    picture(s, plan_png, MARGIN, CONTENT_TOP - Inches(0.05), img_w,
            CONTENT_BOTTOM - CONTENT_TOP + Inches(0.1), center=False)
    cx = MARGIN + img_w + Inches(0.3)
    cw = SLIDE_W - MARGIN - cx
    card(s, cx, CONTENT_TOP, cw, Inches(1.2), f"{fmt_num(core['SIR_dB'])} dB",
         f"SIR — {ok_word(ok)}", color=OK if ok else KO)
    card(s, cx, CONTENT_TOP + Inches(1.4), cw, Inches(1.2), f"{fmt_num(core['D_km'])} km",
         "Co-channel distance D")
    card(s, cx, CONTENT_TOP + Inches(2.8), cw, Inches(1.2),
         f"{core['channels_min']}–{core['channels_max']}", "Channels per cell")
    textbox(s, cx, CONTENT_TOP + Inches(4.2), cw, Inches(1.1),
            "Black outline: reference cluster; red arrow: D", size=14, color=MUTED)


def slide_validation(deck: Deck, res: dict[str, Any], chart: Path,
                     sir_motifs: list[dict[str, Any]]) -> None:
    p, core, cl = res["params"], res["core"], res["cluster"]
    ok = core["SIR_ok"]
    n_min = cl["N_min_for_SIR"]
    rec = next((m for m in sir_motifs if m["N"] == n_min), None)
    s = deck.slide(f"Validation: SIR ≥ {fmt_num(p['SIR_min_dB'], 1)} dB", (
        f"N = {p['N']}: {fmt_num(core['SIR_dB'])} dB → {ok_word(ok)}"
        + (f" · smallest compliant cluster: N = {n_min}" if n_min else
           " · no compliant cluster up to N = 100")), notes=(
        "The chart shows the SIR for every valid cluster size, with n = "
        f"{fmt_num(p['Pathloss_exp'], 1)}. The dashed line is the "
        f"{fmt_num(p['SIR_min_dB'], 1)} dB threshold and the chosen cluster is outlined. "
        f"With N = {p['N']} we get {fmt_num(core['SIR_dB'])} dB: {ok_word(ok)}. "
        + (f"The smallest compliant cluster is N = {n_min}"
           + (f", with {fmt_num(rec['SIR_dB'])} dB but only {fmt_num(rec['channels_exact'], 1)} "
              "channels per cell. " if rec else ". ") if n_min else "")
        + "There are several levers: increase N, at the cost of capacity; sectorise the sites, "
        "which cuts the number of interferers; use directional antennas or power control. The "
        "environment matters too: a higher exponent, as in urban areas, attenuates distant "
        "interferers more and improves the SIR. Shrinking R does not change the SIR in this "
        "model, but it does increase capacity per km²."))
    chart_w = Inches(6.9)
    picture(s, chart, MARGIN, CONTENT_TOP, chart_w, CONTENT_BOTTOM - CONTENT_TOP)
    cx = MARGIN + chart_w + Inches(0.35)
    cw = SLIDE_W - MARGIN - cx
    textbox(s, cx, CONTENT_TOP, cw, Inches(0.4), "Ways to improve", size=19, bold=True,
            color=ACCENT)
    textbox(s, cx, CONTENT_TOP + Inches(0.5), cw, CONTENT_BOTTOM - CONTENT_TOP - Inches(0.5), [
        (f"**Increase N** (N = {n_min} minimum)" if n_min and not ok else "**Increase N**")
        + ": SIR ↑ but channels / cell ↓",
        f"**Sectorisation** 3 × 120°: 2 interferers instead of {be.N_INTERFERERS} "
        f"(≈ +{fmt_num(10 * math.log10(be.N_INTERFERERS / 2), 1)} dB)",
        "**Directional antennas**, tilt, power control",
        "**Environment**: higher n ⇒ better SIR",
        "**Smaller R**: same SIR here, but capacity ↑ (more sites)",
    ], size=15, bullets=True, spacing=8)


def slide_density(deck: Deck, res: dict[str, Any], chart: Path | None,
                  cores: list[dict[str, Any]], rec_core: dict[str, Any]) -> None:
    p = res["params"]
    gsm_users = rec_core["channels_min"] * TS_PER_CARRIER
    max_d, r_cap = rec_core["max_density"], rec_core["max_radius_capacity_km"]
    capacity_bound = rec_core["sites_capacity"] > rec_core["sites_coverage"]
    s = deck.slide("Impact of Subscriber Density", (
        f"{num(p['Dst_ab'])} subs/km² → {num(rec_core['active'])} active users per cell for "
        f"{rec_core['channels_min']} channels (N = {rec_core['N']}): "
        + ("capacity is sufficient" if rec_core["capacity_ok"] else
           "the network is capacity-limited")),
        notes=(
        f"With a {fmt_num(rec_core['R_km'], 1)} km radius, one cell covers "
        f"{fmt_num(rec_core['area_km2'], 0)} km², i.e. {num(rec_core['subscribers'])} "
        f"subscribers and {num(rec_core['active'])} simultaneously active users at "
        f"{num(p['Dst_ab'])} subscribers per km². With N = {rec_core['N']}, a cell has "
        f"{rec_core['channels_min']} guaranteed channels: "
        + (f"demand is about {fmt_num(rec_core['load'], 0)} times what the cell can carry. "
           if rec_core["load"] >= 2 else f"the load is {fmt_num(rec_core['load'] * 100, 0)}%. ")
        + (f"The maximum density we can support is {fmt_num(max_d, 2)} subscribers per km². "
           if max_d else "")
        + (f"To carry the traffic we would need cells of {fmt_num(r_cap, 2)} km radius, i.e. "
           f"{fmt_num(rec_core['sites_capacity'], 0)} sites for {fmt_num(p['zone_km2'], 0)} "
           f"km², versus {fmt_num(rec_core['sites_coverage'], 0)} sites for coverage alone. "
           if capacity_bound and r_cap else
           f"Coverage requires {fmt_num(rec_core['sites_coverage'], 0)} sites, which is "
           "enough for the traffic. ")
        + f"An important caveat: in GSM each carrier holds {TS_PER_CARRIER} timeslots; if the "
        "brief's channels are carriers, capacity is multiplied by "
        f"{TS_PER_CARRIER}, giving {gsm_users} calls per cell"
        + (", which is still not enough here. " if gsm_users < rec_core["active"] else ". ")
        + "Real-world dimensioning would use the Erlang B formula with a target blocking rate."))
    chart_w = Inches(6.9)
    if chart is not None:
        picture(s, chart, MARGIN, CONTENT_TOP, chart_w, CONTENT_BOTTOM - CONTENT_TOP)
    else:
        formula_box(s, MARGIN, CONTENT_TOP, chart_w, Inches(1.2),
                    ["Activity rate is zero: no simultaneous traffic to carry"], size=17)
    cx = MARGIN + chart_w + Inches(0.35)
    cw = SLIDE_W - MARGIN - cx
    half = (cw - Inches(0.2)) // 2
    color = OK if rec_core["capacity_ok"] else KO
    card(s, cx, CONTENT_TOP, half, Inches(1.2), fmt_num(max_d, 2) if max_d else "—",
         f"max subs/km² (N = {rec_core['N']})", color=color)
    card(s, cx + half + Inches(0.2), CONTENT_TOP, half, Inches(1.2),
         f"{fmt_num(r_cap, 2)} km" if r_cap else "—", "R needed (capacity)")
    card(s, cx, CONTENT_TOP + Inches(1.4), half, Inches(1.2),
         fmt_num(rec_core["sites_coverage"], 0), "sites (coverage)")
    card(s, cx + half + Inches(0.2), CONTENT_TOP + Inches(1.4), half, Inches(1.2),
         fmt_num(rec_core["sites_capacity"], 0), "sites (capacity)", color=color)
    bullets = []
    if all(c["max_density"] for c in cores):
        bullets.append("Max supportable density (subs/km²): " + " · ".join(
            f"**{fmt_num(c['max_density'], 2)}** (N = {c['N']})" for c in cores))
    bullets += [
        f"{fmt_num(p['zone_km2'], 0)} km² area: sizing is driven **by "
        f"{'capacity' if capacity_bound else 'coverage'}**",
        f"GSM: {TS_PER_CARRIER} TDMA slots / carrier ⇒ ×{TS_PER_CARRIER} if “channel” = "
        f"carrier ({gsm_users} calls/cell)",
    ]
    textbox(s, cx, CONTENT_TOP + Inches(2.85), cw, CONTENT_BOTTOM - CONTENT_TOP - Inches(2.85),
            bullets, size=14, bullets=True, spacing=6)


def slide_environment(deck: Deck, res: dict[str, Any], chart: Path,
                      envs: list[dict[str, Any]]) -> None:
    p = res["params"]
    rows = [["Environment", "n", "R (km)", "Area (km²)", "Sites (cov.)",
             f"SIR N = {p['N']} (dB)"]]
    for e in envs:
        rows.append([e["label"], fmt_num(e["n"], 1), fmt_num(e["R_km"], 2),
                     fmt_num(e["area_km2"], 0), fmt_num(e["sites_coverage"], 0),
                     (f"{fmt_num(e['SIR_dB'], 1)} · {'OK' if e['SIR_ok'] else 'KO'}",
                      OK if e["SIR_ok"] else KO)])
    s = deck.slide("Impact of the Environment", "Same link budget "
                   f"({fmt_num(res['link']['MAPL'], 1)} dB), different exponent n — "
                   f"{fmt_num(p['zone_km2'], 0)} km² area", notes=(
        "The environment acts through the path-loss exponent n. "
        + " ".join(f"{e['label']}, n = {fmt_num(e['n'], 1)}: R = {fmt_num(e['R_km'], 1)} km, "
                   f"{fmt_num(e['sites_coverage'], 0)} sites to cover the area, and an SIR of "
                   f"{fmt_num(e['SIR_dB'], 1)} dB with N = {p['N']}." for e in envs)
        + " There is an interesting paradox: urban areas need far more sites for coverage, "
        "but they give the best SIR, because distant interferers are attenuated more. Rural "
        "areas cover long distances with few sites but need a larger cluster to meet the SIR."))
    tbl_w = Inches(7.3)
    table(s, MARGIN, CONTENT_TOP + Inches(0.1), tbl_w, rows, [1.7, 0.7, 1.1, 1.4, 1.4, 1.6],
          row_h=0.6, size=15)
    top = CONTENT_TOP + Inches(0.1) + Inches(0.6 * len(rows)) + Inches(0.4)
    textbox(s, MARGIN, top, tbl_w, CONTENT_BOTTOM - top, [
        "n ↑ ⇒ **R ↓**: more sites to cover the same area",
        "n ↑ ⇒ **SIR ↑**: distant interferers are attenuated more",
        "Rural reaches far but needs a **larger cluster**",
    ], size=16, bullets=True, spacing=8)
    cx = MARGIN + tbl_w + Inches(0.35)
    picture(s, chart, cx, CONTENT_TOP, SLIDE_W - MARGIN - cx, CONTENT_BOTTOM - CONTENT_TOP)


def slide_limits(deck: Deck, res: dict[str, Any]) -> None:
    link = res["link"]
    s = deck.slide("Critical Analysis & Model Limitations", "A pre-dimensioning tool, to be "
                   "refined before any deployment", notes=(
        "This model is deliberately simplified, and we want to be transparent about its "
        "limits. Propagation: there is no fading or shadowing margin, whereas in practice we "
        "add 5 to 10 dB, which would shrink the radius noticeably. Perfect hexagons and flat "
        "terrain do not reflect reality. Interference: only the first tier is counted, which "
        "slightly overestimates the SIR, and uplink and downlink are handled with a single "
        f"budget, limited here by the {link['limiting_link']}. Traffic: one active subscriber "
        "is treated as one channel, with no Erlang B and no blocking rate, and the 8 GSM "
        "timeslots are not modelled. Next step: calibrate the model with drive-test "
        "measurements and a map-based prediction tool."))
    col_w = (CONTENT_W - Inches(0.6)) // 3
    cols = [
        ("Propagation", [
            "Pure log-distance: **no** shadowing / fading **margin**",
            "Perfect hexagons, **flat terrain**",
            f"Flat G_ant ({fmt_num(be.G_ANT_DB, 0)} dB), no cable losses",
        ]),
        ("Interference", [
            "**First tier only**: SIR slightly overestimated",
            "No **adjacent-channel** interference",
            f"Single budget: **{link['limiting_link']}** is limiting",
        ]),
        ("Traffic & capacity", [
            "Active user = 1 channel: **no Erlang B**, no blocking",
            f"**{TS_PER_CARRIER} TDMA slots** per GSM carrier ignored",
            "**Uniform** density over the whole area",
        ]),
    ]
    for k, (head, items) in enumerate(cols):
        x = MARGIN + k * (col_w + Inches(0.3))
        rect(s, x, CONTENT_TOP, col_w, Inches(3.6), LIGHT)
        rect(s, x, CONTENT_TOP, col_w, Inches(0.08), ACCENT)
        textbox(s, x + Inches(0.2), CONTENT_TOP + Inches(0.25), col_w - Inches(0.4),
                Inches(0.45), head, size=20, bold=True, color=ACCENT, spacing=0)
        textbox(s, x + Inches(0.2), CONTENT_TOP + Inches(0.85), col_w - Inches(0.4),
                Inches(2.65), items, size=16, bullets=True, spacing=12)
    formula_box(s, MARGIN, CONTENT_TOP + Inches(3.95), CONTENT_W, Inches(0.8), [
        "Next step: calibration with **drive-test measurements** and prediction on "
        "**digital maps** (terrain, clutter, fading)"], size=17)


def slide_conclusion(deck: Deck, res: dict[str, Any], rec_core: dict[str, Any]) -> None:
    p, core = res["params"], res["core"]
    n_rec = rec_core["N"]
    rec_ok = rec_core["SIR_ok"]
    sectorised = be.sir_db(n_rec, p["Pathloss_exp"]) + 10 * math.log10(be.N_INTERFERERS / 2)
    if not rec_ok:
        sir_note = (f"No cluster up to N = 100 reaches {fmt_num(p['SIR_min_dB'], 1)} dB with "
                    f"n = {fmt_num(p['Pathloss_exp'], 1)}: sectorisation is essential. ")
        rec_text = "No cluster ≤ 100 meets the threshold: **sectorise**"
    elif n_rec == p["N"]:
        sir_note = (f"The N = {n_rec} cluster meets the threshold with "
                    f"{fmt_num(rec_core['SIR_dB'], 1)} dB. ")
        rec_text = (f"Adopt **N = {n_rec}**: SIR {fmt_num(rec_core['SIR_dB'], 1)} dB "
                    f"≥ {fmt_num(p['SIR_min_dB'], 1)} dB")
    else:
        sir_note = (f"The N = {p['N']} cluster from the parameters "
                    + (f"does not meet the SIR threshold ({fmt_num(core['SIR_dB'], 1)} dB)"
                       if not core["SIR_ok"] else
                       f"is compliant ({fmt_num(core['SIR_dB'], 1)} dB) but oversized")
                    + f"; we recommend N = {n_rec}, the smallest compliant cluster, which gives "
                    f"{fmt_num(rec_core['SIR_dB'], 1)} dB and {rec_core['channels_min']} "
                    "guaranteed channels per cell. ")
        rec_text = (f"Adopt **N = {n_rec}**: SIR {fmt_num(rec_core['SIR_dB'], 1)} dB "
                    f"≥ {fmt_num(p['SIR_min_dB'], 1)} dB"
                    + (f" (N = {p['N']}: {fmt_num(core['SIR_dB'], 1)} dB, not enough)"
                       if not core["SIR_ok"] else
                       f", {rec_core['channels_min']} channels / cell instead of "
                       f"{core['channels_min']} with N = {p['N']}"))
    s = deck.slide("Conclusion & Recommendation", None, notes=(
        f"To conclude: coverage is achieved with {fmt_num(rec_core['R_km'], 1)} km cells, i.e. "
        f"{fmt_num(rec_core['sites_coverage'], 0)} sites for {fmt_num(p['zone_km2'], 0)} km². "
        + sir_note
        + ("Capacity, however, is the real bottleneck: "
           f"{num(rec_core['active'])} active users per cell for "
           f"{rec_core['channels_min']} channels. The network has to be densified to about "
           f"{fmt_num(rec_core['sites_capacity'], 0)} sites, or we combine sectorisation, the "
           f"{TS_PER_CARRIER} GSM timeslots and additional spectrum. "
           if not rec_core["capacity_ok"] else "Capacity is sufficient for the target "
           "density. ")
        + f"With three-sector sites, N = {n_rec} would give about {fmt_num(sectorised, 1)} dB, "
        "which opens the door to a smaller cluster and therefore more channels per cell. Next "
        "step: validate these figures with field measurements."))
    cw = (CONTENT_W - Inches(0.6)) // 4
    cards = [
        (f"{fmt_num(rec_core['R_km'])} km", "Cell radius", ACCENT),
        (f"N = {n_rec}", "Recommended cluster", OK if rec_ok else KO),
        (fmt_num(rec_core["sites_coverage"], 0), "Sites (coverage)", ACCENT),
        (fmt_num(rec_core["sites_capacity"], 0), "Sites (capacity)",
         OK if rec_core["capacity_ok"] else KO),
    ]
    for k, (value, label, color) in enumerate(cards):
        card(s, MARGIN + k * (cw + Inches(0.2)), Inches(1.4), cw, Inches(1.2), value, label,
             color)
    textbox(s, MARGIN, Inches(2.95), CONTENT_W, Inches(0.4), "Recommendations", size=20,
            bold=True, color=ACCENT)
    textbox(s, MARGIN, Inches(3.45), CONTENT_W, Inches(3.3), [
        rec_text,
        (f"**Capacity**: {num(rec_core['active'])} active users / cell for "
         f"{rec_core['channels_min']} channels ⇒ densify to "
         f"**{fmt_num(rec_core['sites_capacity'], 0)} sites** (R ≈ "
         f"{fmt_num(rec_core['max_radius_capacity_km'], 2)} km)")
        if not rec_core["capacity_ok"] else
        f"**Capacity** is sufficient: load {fmt_num(rec_core['load'] * 100, 0)} %",
        f"**Sectorise** (3 × 120°): ≈ {fmt_num(sectorised, 1)} dB at N = {n_rec}, headroom "
        "to reduce N",
        f"Use the **{TS_PER_CARRIER} TDMA slots** and size with **Erlang B**",
        "**Validate** with field measurements before deployment",
    ], size=17, bullets=True, spacing=10)


# --------------------------------------------------------------------------
# Assembly
# --------------------------------------------------------------------------

def build(out: Path = OUT_PPTX, presenters: tuple[str, ...] = DEFAULT_PRESENTERS) -> Path:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    p = be.load_params()
    res = be.compute(p)
    p = res["params"]
    core, cluster = res["core"], res["cluster"]
    table_motifs = [be.compute_core(p, n_cluster=n) for n in TABLE_MOTIFS if n <= p["N_f"]]
    sir_motifs = [be.compute_core(p, n_cluster=n)
                  for n in sorted({*be.COMPARISON_MOTIFS, p["N"]}) if n <= p["N_f"]]
    n_min = cluster["N_min_for_SIR"]
    # Recommendation: smallest compliant cluster (maximises channels per cell).
    n_rec = n_min if n_min is not None and n_min <= p["N_f"] else p["N"]
    rec_core = be.compute_core(p, n_cluster=n_rec)
    envs = res["comparison"]["environments"]

    charts = {
        "pl": chart_path_loss(res),
        "alloc": chart_allocation(p),
        "sir": chart_sir(p, sir_motifs),
        "density": chart_density(p, table_motifs) if p["T_act"] > 0 else None,
        "env": chart_environments(envs),
    }
    plan_png, plan_res = chart_plan(p, p["N"])
    plans = [(plan_png, plan_res, "Cluster from the parameters — "
              f"SIR {fmt_num(core['SIR_dB'])} dB, {ok_word(core['SIR_ok'])}")]
    if not core["SIR_ok"] and n_rec != p["N"]:
        min_png, min_res = chart_plan(p, n_rec)
        plans.append((min_png, min_res, "Smallest cluster meeting the "
                      f"{fmt_num(p['SIR_min_dB'], 1)} dB threshold — "
                      f"SIR {fmt_num(min_res['core']['SIR_dB'])} dB"))

    p1, p2, p3, p4 = presenters
    parts = [
        Part(1, "Introduction & Tool", p1,
             ["Objectives and approach", "Input parameters",
              "Tool architecture and web interface"],
             f"I will now hand over to {p2}, who will walk you through the radio models behind "
             "these numbers."),
        Part(2, "Radio Models", p2,
             ["Link budget and cell radius", "Frequency reuse and SIR",
              "Frequency allocation"],
             f"With the models in place, {p3} will now show you the results for the different "
             "cluster sizes."),
        Part(3, "Results", p3,
             [f"Comparison of N = {', '.join(str(n) for n in TABLE_MOTIFS)}",
              f"{PLAN_GRID} × {PLAN_GRID} cell plan" + ("s" if len(plans) > 1 else ""),
              "SIR validation"],
             f"{p4} will now look at how traffic and the environment change the picture, and "
             "conclude with our recommendation."),
        Part(4, "Analysis & Recommendation", p4,
             ["Impact of subscriber density", "Impact of the environment",
              "Limitations, conclusion and recommendation"],
             "Thank you for your attention — we are happy to take your questions."),
    ]
    parts[0].builders = [
        lambda d: slide_objectives(d, res),
        lambda d: slide_parameters(d, res),
        lambda d: slide_architecture(d, res),
    ] + ([lambda d: slide_interface(d, res)] if INTERFACE_PNG.exists() else [])
    parts[1].builders = [
        lambda d: slide_link_budget(d, res, charts["pl"]),
        lambda d: slide_reuse(d, res),
        lambda d: slide_allocation(d, res, charts["alloc"]),
    ]
    parts[2].builders = [lambda d: slide_comparison(d, res, table_motifs)] + [
        (lambda d, args=args: slide_plan(d, *args)) for args in plans
    ] + [lambda d: slide_validation(d, res, charts["sir"], sir_motifs)]
    parts[3].builders = [
        lambda d: slide_density(d, res, charts["density"], table_motifs, rec_core),
        lambda d: slide_environment(d, res, charts["env"], envs),
        lambda d: slide_limits(d, res),
        lambda d: slide_conclusion(d, res, rec_core),
    ]
    # Slide numbers: title + agenda open part 1, then each part = divider + its slides.
    nxt = 1
    for k, part in enumerate(parts):
        part.first = nxt
        nxt += (2 if k == 0 else 0) + 1 + len(part.builders)
        part.last = nxt - 1

    deck = Deck()
    opening = [slide_title(deck, res, parts), slide_agenda(deck, parts)]
    for k, part in enumerate(parts):
        deck.start_part(part, carry=opening if k == 0 else None)
        slide_divider(deck, part)
        for builder in part.builders:
            builder(deck)
        deck.end_part()
    assert len(deck.prs.slides) == parts[-1].last
    deck.save(out)
    return out


def parse_presenters(value: str) -> tuple[str, ...]:
    names = tuple(name.strip() for name in value.split(","))
    if len(names) != 4 or not all(names):
        raise argparse.ArgumentTypeError(
            f"expected exactly 4 non-empty comma-separated names, got {len(names)}: {value!r}")
    return names


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--presenters", type=parse_presenters, default=DEFAULT_PRESENTERS,
                        help='four presenter names, e.g. "Alice,Bob,Chloe,David" '
                             "(default: Presenter 1 … Presenter 4)")
    parser.add_argument("--out", type=Path, default=OUT_PPTX, help="output .pptx path")
    args = parser.parse_args()
    path = build(args.out, args.presenters)
    print(f"Presentation written: {path} ({len(Presentation(path).slides)} slides)")
    print(f"Charts: {CHART_DIR}")
