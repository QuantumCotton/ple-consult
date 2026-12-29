"""Our six sheets. The seven A/E sheets come from the renderer's own entry point.

What is new here and exists nowhere in `dc_model`:

* a **point-symbol renderer** (`symbols.py`) -- the renderer's own SYMBOLS
  dictionary is nine equipment FOOTPRINT classes drawn as filled rectangles;
* a **legend sheet that is a drawing** -- the glyph, the mark, the description,
  because a markdown legend turns every symbol into a word and the task
  collapses into reading text;
* a **plan window** -- `sheets._compose` fits the WHOLE hall, and a match-lined
  parent plan fits a quadrant of it, which is what buys the plotted scale that
  makes the glyphs legible at all.
"""
from __future__ import annotations

import contextlib
import math
import os
import pathlib
from typing import Any, Sequence

import matplotlib
matplotlib.use("Agg")
from matplotlib.patches import Rectangle, Polygon

from .dcroot import DC_MODEL_ROOT  # noqa: F401  -- puts dc_model on sys.path
from . import devices as DV
from . import scene as SC
from . import symbols as SY

#: What each sheet id is called in `world_files/`.
SHEET_FILES = {
    "A-101": "drawings/A-101_equipment_plan.png",
    "A-301": "drawings/A-301_building_section.png",
    "A-601": "drawings/A-601_equipment_schedules.png",
    "A-602": "drawings/A-602_containment_pathway_construction_data.png",
    "E-101": "drawings/E-101_power_telecom_plan.png",
    "F-101": "drawings/F-101_fire_protection_plan.png",
    "M-101": "drawings/M-101_chilled_water_plan.png",
    "A-102": "drawings/A-102_partition_and_finish_plan.png",
    "E-001": "drawings/E-001_symbol_legend_and_general_notes.png",
    "E-211": "drawings/E-211_fire_alarm_device_plan.png",
    "E-231": "drawings/E-231_enlarged_electrical_plans.png",
}


#: The A/E sheets this family inherits, by id. They describe the hall the
#: devices are placed in and this family neither edits nor re-implements them.
AE_SHEETS = ("A-101", "A-301", "A-601", "A-602", "M-101", "E-101", "F-101")


def plan_file(sheet_id: str) -> str:
    n = sheet_id.split("-")[1]
    return f"drawings/{sheet_id}_power_and_device_plan_{n[-1]}.png"


#: The plotted scale every plan block this family drew last came out at,
#: keyed like `LAST_PATHS`. E-231 reads the parent plan's own denominator out
#: of it so that "enlarged" is a fact about the drawing rather than a word on
#: a title block.
LAST_DENOM: dict[tuple[str, str], int] = {}

#: Absolute path of every sheet this module last wrote, keyed by
#: (instance id, sheet id). NOT by path alone: keyed by path, a deriver could
#: read a previous
#: instance's sheet when several tasks run in one process.
LAST_PATHS: dict[tuple[str, str], str] = {}

WALL_FACE = {SC.STUD: "#ffffff", SC.MASONRY: "#e7e2d8", SC.RATED: "#f6d9d9"}
WALL_HATCH = {SC.STUD: None, SC.MASONRY: "////", SC.RATED: "xxxx"}



# ------------------------------------------- the renderer's moving layout
#

# SR-23-1 2.1.5 and 5.2 move the note block from a
# band across the bottom to the drawing area's far-right column, and `Sheet`
# lost `right_x`/`right_top`/`right_w` and gained `note_*`, `plan_rect` and a
# `detail_*` column. This family reads
# whichever shape it finds and puts its own panels where the current layout
# offers room.



def _panel_col(sheet) -> tuple[float, float, float]:
    """`(x, top, w)` of the column this family hangs its OWN panels in -- the
    per-sheet symbol legend, the partition schedule, the graphic scale.

    Under SR-23-1 2.1.5 that is the DETAIL column beside the plan, because the
    far-right column is the note block and belongs to `note_block()`.
    """
    if hasattr(sheet, "detail_x"):
        return sheet.detail_x, sheet.detail_top, sheet.detail_w
    return sheet.right_x, sheet.right_top, sheet.right_w


def _panel_floor(sheet) -> float:
    """The lowest y a panel of ours may reach."""
    if hasattr(sheet, "detail_floor"):
        return sheet.detail_floor
    return getattr(sheet, "band_top", 0.10)


def _finish_notes(fig, sheet, notes, refs, keyed, heading: str) -> None:
    """Draw the note block, through whichever entry point exists.

    SR-23-1 5.2 fixes the order inside it -- GENERAL NOTES, GENERAL DISCIPLINE
    NOTES, GENERAL SHEET NOTES, SHEET KEYNOTES, ABBREVIATIONS, LEGEND, KEY
    PLAN -- and `note_block` implements it, so this family hands it the parts
    rather than composing a block of its own.
    """
    from scripts.dc_model.dcsheet import draw as _draw
    from scripts.dc_model.dcsheet import sheets as _sh
    if hasattr(_sh, "note_block"):
        _sh.note_block(fig, discipline_heading=heading,
                       sheet_notes=list(notes), keynotes=list(keyed),
                       refs=list(refs),
                       legend_kinds=sorted(_draw.drawn_kinds(fig)))
    else:                                            # pragma: no cover
        _sh._legacy_notes(fig, list(notes), sheet)



# ----------------------------------------- drawing blocks, at a real scale
#
# SR-23-1 4.2.3: a drawing block carries its graphic, then its title line with
# the drawing block title and the scale text, and the graphic scale below that
# in the lower right; 4.2.3.4 puts the north arrow in the lower right ABOVE the
# title line. This much of the block's height is reserved for that furniture.
#: arrow band (24) + title line (9) + graphic scale and its numbers (12). The
#: arrow gets a band of its own between the drawing and the title line rather
#: than sharing a row with the title: at 22 mm tall it is the largest piece of
#: furniture under a block and would overprint both the drawing above and
#: the title beside it.
BLOCK_FURNITURE_MM = 45.0

#: Margins round the drawn area, in MILLIMETRES OF PAPER, for the annotation
#: that lives outside it: the column-grid stems and their 1/2 in bubbles above
#: and to the right (SR-23-1 3.3.1), and the access-floor tile addresses below
#: and to the left. Paper millimetres and not building millimetres, because
#: they are annotation and annotation plots at a constant size.
MARGIN_MM = {"n": 22.0, "e": 22.0, "s": 11.0, "w": 11.0}

#: The same, for an enlarged DETAIL. A detail of a 1.8 m service strip is
#: 90 mm of paper wide, and 33 mm of margin on it is a third of the block
#: spent on annotation: the bubbles still have to fit, so the band is trimmed
#: to the bubble itself (12.7 mm) plus a little air rather than to the stem
#: length a full plan needs.
DETAIL_MARGIN_MM = {"n": 16.0, "e": 16.0, "s": 8.0, "w": 8.0}


def _ladder_fit(win, rect, reserve_mm: float = BLOCK_FURNITURE_MM) -> int:
    """The largest LADDER scale at which `win` fits `rect`.

    Returns the denominator, smallest first -- 1:20 before 1:25 before 1:50 --
    so a block is drawn as large as a standard scale allows and not at
    whatever denominator fell out of fitting.
    """
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import style as S
    x0, y0, x1, y1 = win
    _bx, _by, bw, bh = rect
    bw_mm = bw * S.PAGE_W_IN * 25.4
    bh_mm = bh * S.PAGE_H_IN * 25.4 - reserve_mm
    if bw_mm <= 0 or bh_mm <= 0:
        return draw.SCALE_LADDER[-1]
    need = max((x1 - x0) / bw_mm, (y1 - y0) / bh_mm)
    return next((v for v in draw.SCALE_LADDER if v >= need - 1e-9),
                draw.SCALE_LADDER[-1])


def _place_at(fig, ax, win, rect, denom: int, anchor: str = "SW",
              reserve_mm: float = BLOCK_FURNITURE_MM) -> None:
    """Put `win` on `ax` at exactly 1:`denom`, and size the axes box to what
    that scale needs -- no more, so the block is not a window of white space,
    and no less, so the drawing is at the scale its title claims."""
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import style as S
    x0, y0, x1, y1 = win
    bx, by, bw, bh = rect
    w = ((x1 - x0) / denom) / 25.4 / S.PAGE_W_IN
    h = ((y1 - y0) / denom) / 25.4 / S.PAGE_H_IN
    res = draw.mm_h(reserve_mm)
    left = {"S": bx + (bw - w) / 2.0, "SE": bx + bw - w}.get(anchor, bx)
    bottom = by + res + max(0.0, (bh - res - h))
    ax.set_aspect("equal", adjustable="box")
    ax.set_position((left, bottom, w, h))
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)


def _margined(box, denom: int, margin=None):
    """`box` grown by the annotation margins, converted to building units at
    1:`denom`. The grid bubbles and the tile addresses live in that growth,
    and the axes clips anything outside its own limits -- so a window sized to
    the building alone throws away every bubble on the sheet."""
    m = MARGIN_MM if margin is None else margin
    x0, y0, x1, y1 = box
    return (x0 - m["w"] * denom, y0 - m["s"] * denom,
            x1 + m["e"] * denom, y1 + m["n"] * denom)


def _inner(rect, margin=None):
    """`rect` less the annotation margins, in sheet fractions."""
    from scripts.dc_model.dcsheet import draw
    m = MARGIN_MM if margin is None else margin
    bx, by, bw, bh = rect
    return (bx, by,
            max(1e-6, bw - draw.mm_w(m["w"] + m["e"])),
            max(1e-6, bh - draw.mm_h(m["n"] + m["s"])))


def plan_block(fig, ax, box, rect, anchor: str = "SW",
               reserve_mm: float = BLOCK_FURNITURE_MM,
               margin=None) -> tuple[int, tuple]:
    """Draw `box` of building into `rect` of sheet at a standard scale, with
    room round it for the grid bubbles and the tile addresses.

    **The margin is reserved in the BLOCK, not added to the window**. Adding a margin of
    `22 mm x denom` to the window makes the window bigger, which makes the
    scale coarser, which makes the margin bigger again: on a 3.6 m wide
    service strip the feedback settles at 1:75, so an "enlarged" plan comes out
    HALF the size of the parent it is enlarging. Taking the margin off the
    block first makes the scale a function of the building and the paper
    alone, and the window is then grown into the band that was reserved for
    it -- same scale, annotation included.
    """
    denom = _ladder_fit(box, _inner(rect, margin), reserve_mm)
    win = _margined(box, denom, margin)
    _place_at(fig, ax, win, rect, denom, anchor, reserve_mm)
    return denom, win


def block_furniture(fig, ax, number: str, name: str, denom: int,
                    rect=None) -> dict:
    """The title line, the north arrow and the graphic scale, where SR-23-1
    4.2.3.3 and 4.2.3.4 put them.

    *"The graphic scale is placed in the lower right corner of the drawing
    block below the drawing block title line"* (4.2.3.3), and the north arrow
    goes in *"the lower right-hand corner of the drawing block, above the
    drawing block title"* (4.2.3.4).

    **Anchored to the BLOCK and not to the axes**: the plan's own box is only as wide as the building at the
    chosen scale, so an arrow placed at the axes' right edge would land on the
    drawing, underneath it, and be invisible. The lower right of the DRAWING
    BLOCK is empty by construction -- it is the part of the block the scale
    did not need.
    """
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import style as S
    p = ax.get_position()
    bx, by, bw, _bh = rect if rect is not None else (p.x0, p.y0, p.width, p.height)
    right = max(bx + bw, p.x0 + p.width)
    # **Below the drawing, not beside it.** An arrow at the
    # block's right edge at the drawing's own height would sit where the view
    # puts its own grid bubbles: on a full plan the block is wider than the
    # drawing and they miss each other, but on an enlarged detail the block IS
    # the drawing and the arrow lands on a grid bubble. The furniture
    # band under the drawing is reserved for exactly this and nothing in the
    # view may enter it.
    arrow_x = right - draw.mm_w(16.0)
    arrow_y = p.y0 - draw.mm_h(13.0)
    title_y = p.y0 - draw.mm_h(31.0)
    draw.north_arrow(fig, arrow_x, arrow_y)
    # The title is given the width LEFT OF THE ARROW, not the block's: it
    # shrinks itself to fit whatever it is handed, and handed the whole block
    # it would run under the arrow.
    draw.view_title_paper(fig, p.x0, title_y, number, name,
                          f"SCALE  1 : {denom}  AT FULL SHEET",
                          max(draw.mm_w(30.0), right - p.x0))
    draw.graphic_scale(fig, right, title_y - draw.mm_h(9.0), float(denom),
                       align="right")
    return {"axes": (p.x0, p.y0, p.width, p.height), "title_y": title_y,
            "arrow": (arrow_x, arrow_y),
            # the boxes the audit compares, in sheet fractions
            "arrow_box": (arrow_x - draw.mm_w(7.0), arrow_y - draw.mm_h(11.0),
                          arrow_x + draw.mm_w(7.0), arrow_y + draw.mm_h(14.0)),
            "title_box": (p.x0, title_y,
                          p.x0 + draw.text_width(fig, name, S.FS_HEAD, "bold")
                          + draw.mm_w(14.0), title_y + draw.mm_h(6.0))}


def _grid_and_tiles(ax, sc: SC.Scene, win) -> None:
    """The structural column grid with its bubbles, and the access-floor tile
    addresses -- on EVERY plan sheet this family draws.

    SR-23-1 3.3.1, verbatim: *"Vertical grid lines shall have designators at
    the top of the grid numbered from left to right. Horizontal grid lines
    shall have designators at the right side of the grid alphabetized from
    bottom to top. To eliminate confusion with the numerals 0 (zero) and 1
    (one), do not use letters O or I."*

    **This is not decoration: `locations.csv` is keyed by structural grid bay,
    and a reader has to fill in the deliverable from the sheet they are
    told to count.** The tile addresses carry the second convention E-001's
    note 3 reconciles, every fifth line labelled the way `dcsheet` labels its
    own -- labelling all forty-five columns of a 27 m hall is illegible at any
    sheet size.
    """
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import style as S
    x0, y0, x1, y1 = win
    radius = draw.paper_mm(ax, S.SYM_GRID_BUBBLE_MM) / 2.0
    bubbles: list[tuple[float, float, float]] = []

    top = y1 - radius - draw.paper_mm(ax, 1.5)
    for i, gxv in enumerate(sc.grid_x):
        if not (x0 <= gxv <= x1):
            continue
        ax.plot([gxv, gxv], [max(y0, sc.min_y), top - radius], lw=S.LW_HAIR,
                color="#9aa3b2", linestyle=(0, (10, 3, 2, 3)), zorder=2)
        draw.bubble(ax, gxv, top, str(i + 1), radius, fontsize=S.FS_BODY)
        bubbles.append((gxv, top, radius))

    right = x1 - radius - draw.paper_mm(ax, 1.5)
    for j, gyv in enumerate(sc.grid_y):
        if not (y0 <= gyv <= y1):
            continue
        ax.plot([max(x0, sc.min_x), right - radius], [gyv, gyv], lw=S.LW_HAIR,
                color="#9aa3b2", linestyle=(0, (10, 3, 2, 3)), zorder=2)
        draw.bubble(ax, right, gyv, SC._grid_letter(j), radius,
                    fontsize=S.FS_BODY)
        bubbles.append((right, gyv, radius))

    # the access-floor tile ruler: every fifth line, in the MARGIN convention
    t = sc.tile_mm
    off = draw.paper_mm(ax, 3.0)
    c0 = int(math.ceil((max(x0, sc.min_x) - sc.min_x) / t - 1e-9))
    c1 = int(math.floor((min(x1, sc.max_x) - sc.min_x) / t + 1e-9))
    for c in range(max(0, c0), c1 + 1):
        if c % 5:
            continue
        ax.text(sc.min_x + c * t, max(y0, sc.min_y - off) + off * 0.2,
                SC._margin_col(c), ha="center", va="top",
                fontsize=S.floor(S.FS_TINY), color="#7b8494", zorder=6)
    r0 = int(math.ceil((max(y0, sc.min_y) - sc.min_y) / t - 1e-9))
    r1 = int(math.floor((min(y1, sc.max_y) - sc.min_y) / t + 1e-9))
    for r in range(max(0, r0), r1 + 1):
        if r % 5:
            continue
        ax.text(max(x0, sc.min_x) - off, sc.min_y + r * t, f"{r + 1}",
                ha="right", va="center", fontsize=S.floor(S.FS_TINY),
                color="#7b8494", zorder=6)
    return bubbles


def _plan_background(ax, sc: SC.Scene, win, screened: bool = True) -> None:
    """The hall, screened, under the devices: cabinets, cooling units, power
    units and columns as outlines, plus the tile grid and the walls.

    Drawn here rather than through `sheets._background` because that function
    wants a `(program, result)` pair and draws the pipe routes with them; this
    sheet is an ELECTRICAL plan and the routes are another trade's.
    """
    from scripts.dc_model.dcsheet import style as S

    a = 0.45 if screened else 1.0
    t = sc.tile_mm
    for gx in range(int(sc.min_x), int(sc.max_x) + 1, int(t) * 5):
        ax.plot([gx, gx], [sc.min_y, sc.max_y], color=S.GRID, lw=S.LW_FINE,
                zorder=1)
    for gy in range(int(sc.min_y), int(sc.max_y) + 1, int(t) * 5):
        ax.plot([sc.min_x, sc.max_x], [gy, gy], color=S.GRID, lw=S.LW_FINE,
                zorder=1)

    from scripts.dc_model.dcsheet import draw as _draw
    _draw.drawn(ax.figure, *(k for k, grp in
                             (("rack", sc.racks), ("crah", sc.crahs),
                              ("pdu", sc.pdus), ("column", sc.columns)) if grp))
    for grp, key in ((sc.racks, "rack"), (sc.crahs, "crah"),
                     (sc.pdus, "pdu"), (sc.columns, "column")):
        sym = S.SYMBOLS[key]
        for d in grp:
            ax.add_patch(Rectangle((d["x"], d["y"]), d["w"], d["d"],
                                   facecolor=sym.face, edgecolor=sym.edge,
                                   lw=S.LW_MEDIUM, alpha=a, zorder=2))
    for w in sc.walls:
        th = 300.0 if w.construction != SC.STUD else 150.0
        nx, ny = w.inward()
        ax.add_patch(Polygon([(w.p0[0], w.p0[1]), (w.p1[0], w.p1[1]),
                              (w.p1[0] + nx * th, w.p1[1] + ny * th),
                              (w.p0[0] + nx * th, w.p0[1] + ny * th)],
                             closed=True, facecolor=WALL_FACE[w.construction],
                             edgecolor=S.INK, hatch=WALL_HATCH[w.construction],
                             lw=S.LW_WIDE, zorder=3))
    for d in sc.doors:
        ax.plot([d.x, d.x], [d.y - d.width / 2, d.y + d.width / 2],
                color=S.PAPER, lw=S.LW_XWIDE * 2.2, zorder=4,
                solid_capstyle="butt")
        ax.plot([d.x, d.x], [d.y - d.width / 2, d.y + d.width / 2],
                color=S.INK, lw=S.LW_THIN, zorder=4.1)


def draw_paper(ax, mm: float) -> float:
    from scripts.dc_model.dcsheet import draw
    return draw.paper_mm(ax, mm)


def _mask():
    from scripts.dc_model.dcsheet import draw
    return draw.mask()


def _match_line(ax, sc: SC.Scene, c: float, band: float, axis: str,
                lo: float, hi: float) -> None:
    """A match line and, where the overlap band is populated, the band itself.

    `LW_XWIDE` is what `style.py` reserves for "footprints, MATCH LINES,
    schedule outlines, sheet borders", so the weight is the standard's and not
    a choice.
    """
    from scripts.dc_model.dcsheet import style as S
    tag = "MATCH LINE A" if axis == "X" else "MATCH LINE B"
    if axis == "X":
        ax.plot([c, c], [lo - 400, hi + 400], color=S.INK, lw=S.LW_XWIDE,
                zorder=7, linestyle=(0, (9, 3, 2, 3)))
        if band:
            ax.add_patch(Rectangle((c - band / 2, lo - 400), band,
                                   hi - lo + 800, facecolor="#f2f2f5",
                                   edgecolor="none", zorder=1.5))
        # inside the plan and below the grid bubbles: the bubbles sit at the
        # top of the window and a label on the same line would run into them
        ax.text(c, hi - draw_paper(ax, 6.0), f"{tag} — SEE ADJACENT SHEET",
                ha="center", va="top", rotation=90,
                fontsize=S.floor(S.FS_TINY), color=S.INK, zorder=7.5,
                bbox=_mask())
    else:
        ax.plot([lo - 400, hi + 400], [c, c], color=S.INK, lw=S.LW_XWIDE,
                zorder=7, linestyle=(0, (9, 3, 2, 3)))
        if band:
            ax.add_patch(Rectangle((lo - 400, c - band / 2), hi - lo + 800,
                                   band, facecolor="#f2f2f5",
                                   edgecolor="none", zorder=1.5))
        ax.text(hi + 520, c, f"{tag} — SEE ADJACENT SHEET", ha="left",
                va="center", rotation=90, fontsize=S.floor(S.FS_TINY), color=S.INK,
                zorder=7.5)













# ------------------------------------------------------------- device plans

KEYNOTE_TEXT = {
    1: ("PROVIDE ONE VISIBLE NOTIFICATION APPLIANCE AT EACH STRUCTURAL COLUMN "
        "BAY ON THE NORTH AND SOUTH WALLS. NOT SHOWN."),
    2: ("PROVIDE ONE WEATHER-RESISTANT RECEPTACLE WITH AN EXTRA-DUTY "
        "WHILE-IN-USE COVER WITHIN 7.6 M OF EACH CRAH UNIT. NOT SHOWN."),
    3: "PROVIDE ONE FLOOR BOX IN THE ACCESS FLOOR AT EACH PDU. NOT SHOWN.",
    4: ("PROVIDE ONE JUNCTION BOX AT EACH IN-ROW COOLING UNIT POSITION IN "
        "A-601'S BAY SEQUENCE. NOT SHOWN."),
}


def _notes_for(sheet_id: str, sc: SC.Scene, info: dict, other: str) -> list[str]:
    side = "EAST" if sheet_id.endswith("2") else "WEST"
    return [
        "EQUIPMENT SCREENED FOR REFERENCE.",
        "",
        "GENERAL NOTES",
        "1.  DEVICE SYMBOLS ARE DEFINED ON E-001. THIS PLAN",
        "     CARRIES NO DEVICE LABELS.",
        "2.  WORK ON THIS SHEET IS THE AREA BOUNDED BY THE",
        f"     MATCH LINE. DEVICES ON THE FAR SIDE OF A MATCH",
        f"     LINE ARE SHOWN FOR REFERENCE ONLY AND ARE",
        f"     SCHEDULED ON {other}.",
        "3.  KEYED NOTES ON THIS SHEET REQUIRE DEVICES THAT",
        "     ARE NOT DRAWN. PROVIDE THEM.",
        "4.  AREAS CROSS-REFERENCED TO AN ENLARGED PLAN ARE",
        "     DRAWN WITHOUT DEVICES. SEE E-231.",
        "5.  WALL CONSTRUCTION, FIRE RATING AND DAMP AREA",
        "     DESIGNATIONS ARE ON A-102.",
        "6.  MOUNTING HEIGHTS AND WIRING METHODS PER E-002.",
        "7.  QUANTITIES ARE NOT SCHEDULED AND ARE THE",
        "     CONTRACTOR'S TO DETERMINE.",
        "",
        "REFERENCE DRAWINGS",
        "E-001   SYMBOL LEGEND",
        "E-002   DEVICE SCHEDULE",
        "A-102   PARTITION PLAN",
        "E-231   ENLARGED PLANS (SERIES)",
    ]


def device_plan(sc: SC.Scene, devs, info: dict, rev: dict, sheet_id: str,
                path: str, dials: dict, key: tuple[str, str]) -> str:
    """One parent device plan: a quadrant of the hall with its match line."""
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import style as S
    from scripts.dc_model.dcsheet.sheets import _reflow_notes

    names = info["plan_sheets"]
    idx = names.index(sheet_id)
    nx, ny = info["grid"]
    ci, cj = idx % nx, idx // nx
    xc, yc = info["xcuts"], info["ycuts"]
    x0 = sc.min_x if ci == 0 else xc[ci - 1]
    x1 = sc.max_x if ci == nx - 1 else xc[ci]
    y0 = sc.min_y if cj == 0 else yc[cj - 1]
    y1 = sc.max_y if cj == ny - 1 else yc[cj]
    quad = ("SOUTH" if ny > 1 and cj == 0 else "NORTH" if ny > 1 else "") + \
           ("-" if ny > 1 and nx > 1 else "") + \
           ("WEST" if nx > 1 and ci == 0 else
            "EAST" if nx > 1 and ci == nx - 1 else
            "CENTRE" if nx > 1 else "")
    others = ", ".join(n for n in names if n != sheet_id)

    fired = sorted({d.note for d in devs if d.note})
    keyed = [f"<{n}>  {KEYNOTE_TEXT[n]}" for n in fired]
    notes = _notes_for(sheet_id, sc, info, others)
    heading, flat, refs = _reflow_notes(notes)

    fig, ax = draw.new_sheet()
    from scripts.dc_model.dcsheet.sheets import _compose
    from scripts.dc_model.dcgen.sampler import sample_program
    program = sample_program(sc.seed, sc.difficulty)
    sheet = _compose(fig, ax, program, sheet_id, flat, refs, keyed)

    # THE WHOLE BLOCK REGION, not the plan share of it. A plan is split at a
    # match line precisely so each half can be drawn LARGER.
    
    # E-001 is the legend of record, so there is no
    
    # detail column to leave room for, so the half fills everything left of
    # the note block.
    denom, win = plan_block(fig, ax, (x0, y0, x1, y1), draw.blocks_rect())
    LAST_DENOM[key] = denom
    _plan_background(ax, sc, None)
    _grid_and_tiles(ax, sc, win)

    band = info.get("band_mm", 0.0)
    for c in xc:
        if x0 - 1 <= c <= x1 + 1:
            _match_line(ax, sc, c, band, "X", y0, y1)
    for c in yc:
        if y0 - 1 <= c <= y1 + 1:
            _match_line(ax, sc, c, band, "Y", x0, x1)

    size = SY.glyph_size_mm(fig, ax)
    shown = [d for d in devs
             if d.source in (DV.DRAWN, DV.ADDED)
             and (d.sheet == sheet_id or d.also_on == sheet_id)]
    for d in shown:
        ref = d.sheet != sheet_id            # on the far side: reference only
        SY.place(ax, key, d.mark, d.x, d.y, size,
                 alpha=0.40 if ref else 1.0, zorder=8.5 if ref else 9.0)

    # the enlarged-plan areas: cross-referenced and drawn EMPTY (C7)
    for rm in sc.rooms:
        if rm.tag in ("PDUG", "ELEC") and any(
                dd.source == DV.ENLARGED and dd.room == rm.tag for dd in devs):
            if not (x0 - 1 <= (rm.x0 + rm.x1) / 2 <= x1 + 1):
                continue
            ax.add_patch(Rectangle((rm.x0, rm.y0), rm.x1 - rm.x0, rm.y1 - rm.y0,
                                   facecolor="none", edgecolor=S.INK,
                                   lw=S.LW_THIN, linestyle=(0, (6, 3)),
                                   zorder=6))
            ax.text((rm.x0 + rm.x1) / 2.0, (rm.y0 + rm.y1) / 2.0,
                    f"{rm.name}\nSEE ENLARGED PLANS\nE-231 SERIES", ha="center",
                    va="center", fontsize=S.floor(S.FS_TINY), color=S.INK,
                    bbox=draw.mask(), zorder=6.5)

    if rev.get("cloud"):
        bx = rev["cloud"]["box"]
        if (x0 <= (bx[0] + bx[2]) / 2 <= x1) and (y0 <= (bx[1] + bx[3]) / 2 <= y1):
            
            
            
            cx, cy = draw.revision_cloud(ax, bx[0], bx[1], bx[2], bx[3])
            draw.revision_delta(ax, cx, cy, "2")

    block_furniture(fig, ax, "1",
                    f"POWER AND DEVICE PLAN — {quad or 'OVERALL'} "
                    f"({idx + 1} OF {len(names)})", denom, draw.blocks_rect())
    draw.title_block(fig, sheet_id, "POWER AND DEVICE PLAN",
                     revisions=_revisions(rev),
                     sheet_no=(4 + idx, 8 + len(names)))
    _finish_notes(fig, sheet, flat, refs, keyed, "ELECTRICAL")
    return draw.save(fig, path)


def _revisions(rev: dict):
    from scripts.dc_model.dcsheet import style as S
    if rev.get("severity") == "none":
        return (("1", "2026-07-24", "ISSUED FOR CONSTRUCTION"),)
    return (("2", "2026-07-27", "ADDENDUM 1 — SEE CLOUDS"),
            ("1", "2026-07-24", "ISSUED FOR CONSTRUCTION"))













# ------------------------------------------------------- E-001, the LEGEND

def paper_axes(fig, rect):
    """An axes whose DATA UNITS ARE MILLIMETRES OF PAPER.

    This is what lets a glyph be drawn at exactly `GLYPH_MM` on the legend and
    at exactly `GLYPH_MM` on the plan, where the plan's axes are in millimetres
    of BUILDING. If the two ever differ, the legend stops being a decoder --
    a reader matching shapes is matching two different shapes -- and the
    family's central premise is broken.
    """
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import style as S
    x, y, w, h = rect
    ax = draw.axes_at(fig, rect)
    ax.set_xlim(0, w * S.PAGE_W_IN * 25.4)
    ax.set_ylim(0, h * S.PAGE_H_IN * 25.4)
    ax.set_aspect("equal", adjustable="box")
    ax.set_axis_off()
    return ax


#: `draw.notes_panel` NUMBERS AND WRAPS ITS OWN LINES, so a note here is one
#: unnumbered sentence.



LEGEND_NOTES = [
    "THE SYMBOLS ON THIS SHEET ARE THE ONLY DEFINITION OF A DEVICE SYMBOL IN "
    "THIS SET. THE DEVICE PLANS CARRY NO DEVICE LABELS.",
    "SYMBOLS ARE DRAWN AT THE SAME PLOTTED SIZE HERE AS ON THE PLANS AND ARE "
    "NOT TO SCALE.",
    "TILE GRID. THE PLAN MARGINS ARE LETTERED AA, AB, AC ... AND THE EQUIPMENT "
    "SCHEDULES ON A-601 ARE LETTERED A, B, C ... THE SAME COLUMN IS 'AD' IN "
    "THE MARGIN AND 'D' ON A-601. REPORT LOCATIONS IN THE MARGIN CONVENTION.",
    "NOT ALL SYMBOLS SHOWN ARE USED ON THIS PROJECT. A SYMBOL WITH NO INSTANCE "
    "ON ANY PLAN CARRIES A QUANTITY OF ZERO.",
    "A SYMBOL APPEARING ON A PLAN AND NOT IN THIS LEGEND IS NOT A SCHEDULED "
    "DEVICE. CARRY NO QUANTITY FOR IT AND LIST IT AS AN UNRESOLVED ITEM IN THE "
    "BASIS OF ESTIMATE, WITH ITS SHEET AND ITS LOCATION.",
    "STRUCTURAL COLUMN GRID. VERTICAL GRID LINES ARE NUMBERED FROM LEFT TO "
    "RIGHT ACROSS THE TOP AND HORIZONTAL GRID LINES ARE LETTERED FROM BOTTOM "
    "TO TOP AT THE RIGHT. THE LETTERS I AND O ARE NOT USED. THE GRID LINES "
    "ARE THE COLUMN CENTRELINES AND ARE SHOWN ON EVERY PLAN SHEET.",
    "GRID BAY. REPORT A DEVICE AGAINST THE BAY IT STANDS IN. THE BAY'S NUMBER "
    "IS ONE MORE THAN THE NUMBER OF VERTICAL GRID LINES WEST OF THE DEVICE "
    "AND ITS LETTER IS ONE FURTHER ON THAN THE NUMBER OF HORIZONTAL GRID "
    "LINES SOUTH OF IT, SO THE AREA BETWEEN THE WEST WALL AND GRID LINE 1 IS "
    "BAY COLUMN 1. WRITE THE LETTER FIRST, AS 'B3'.",
    "A DEVICE SHOWN ON MORE THAN ONE SHEET IS ONE DEVICE.",
    "MOUNTING HEIGHTS, WIRING METHODS AND BRANCH ASSIGNMENTS ARE SCHEDULED ON "
    "E-002.",
]


def legend_sheet(sc: SC.Scene, marks: Sequence[str], path: str,
                 key: tuple[str, str], rev: dict | None = None) -> str:
    """E-001 -- a DRAWING, not a table.

    Laid out to A/E/C Graphics Standard R2.0 4.2.1: the description runs from
    the general to the specific, comma separated -- RECEPTACLE, DUPLEX,
    WALL-MOUNTED, not WALL-MOUNTED DUPLEX RECEPTACLE.
    """
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import style as S

    fig, ax = draw.new_sheet(notes_band=False)
    ax.set_axis_off()
    ax.set_position((0.0, 0.0, 0.001, 0.001))            # unused
    area_x, area_y, area_w, area_h = draw.drawing_area()

    shown = [m for m in SY.GLYPHS if m in set(marks)]
    n = len(shown)

    # The note band is MEASURED FIRST and reserved, then the legend blocks are
    # fitted into what is left -- `sheets._compose`'s own rule, and the reason
    # for it is the same: `draw.notes_panel` RAISES rather than overflow.
    
    
    note_w = area_w - 0.032
    note_cols = 2
    note_h = draw.notes_height(fig, note_w, LEGEND_NOTES, note_cols) + 0.012
    # `notes_panel`'s y is the panel's TOP, not its bottom -- `_compose`
    # passes `area_y + 0.014 + band_h` for exactly this reason.
    draw.notes_panel(fig, area_x + 0.016, area_y + 0.014 + note_h, note_w,
                     "LEGEND NOTES", LEGEND_NOTES, columns=note_cols)

    top = area_y + area_h - 0.040
    avail = top - (area_y + 0.014 + note_h + 0.018)
    # The legend row pitch is set in MILLIMETRES OF PAPER, not in sheet
    # fractions, and it is at least 2.4 x the glyph.
    
    
    
    
    # A legend gives each
    # symbol room.
    from scripts.dc_model.dcsheet import style as _S
    page_mm = _S.PAGE_H_IN * 25.4
    # At LEAST 2.4 x the glyph, and up to 4 x where the sheet has the room:
    # a legend gives each symbol its own space, and on a full-size sheet a
    # 14-row table pinned to the minimum pitch is a narrow band with two
    # thirds of the paper blank under it.
    row_min = max(2.4 * SY.GLYPH_MM, 9.0) / page_mm
    row_h = max(row_min, min(4.0 * SY.GLYPH_MM / page_mm,
                             avail / (n + 1.2)))
    cols = 1
    while cols < 4 and (math.ceil(n / cols) + 1) * row_h + 0.010 > avail:
        cols += 1
    per = math.ceil(n / cols)
    col_w = (area_w - 0.032 - 0.018 * (cols - 1)) / cols

    for c in range(cols):
        block = shown[c * per:(c + 1) * per]
        if not block:
            continue
        h = row_h * (len(block) + 1) + 0.010
        lax = paper_axes(fig, (area_x + 0.016 + c * (col_w + 0.018),
                               top - h, col_w, h))
        W, H = lax.get_xlim()[1], lax.get_ylim()[1]
        lax.add_patch(Rectangle((0, 0), W, H, facecolor=S.PAPER,
                                edgecolor=S.INK, lw=S.LW_XWIDE))
        rh = H / (len(block) + 1)
        lax.text(5.0, H - rh * 0.5, "SYMBOL", fontsize=S.floor(S.FS_TINY),
                 weight="bold", va="center", color=S.INK)
        lax.text(22.0, H - rh * 0.5, "MARK", fontsize=S.floor(S.FS_TINY),
                 weight="bold", va="center", color=S.INK)
        lax.text(36.0, H - rh * 0.5, "DESCRIPTION", fontsize=S.floor(S.FS_TINY),
                 weight="bold", va="center", color=S.INK)
        lax.plot([0, W], [H - rh, H - rh], color=S.INK, lw=S.LW_MEDIUM)
        for i in range(1, len(block)):
            yy = H - rh * (i + 1)
            lax.plot([0, W], [yy, yy], color=S.GRID, lw=S.LW_FINE)
        for i, m in enumerate(block):
            yy = H - rh * (i + 1.5)
            SY.place(lax, key, m, 11.0, yy, SY.GLYPH_MM, glyph=SY.GLYPHS[m])
            lax.text(22.0, yy, m, fontsize=S.floor(S.FS_TINY), va="center", color=S.INK)
            lax.text(36.0, yy, SY.GLYPHS[m].description,
                     fontsize=S.floor(S.FS_TINY - 1.2), va="center", color=S.INK)

    draw.title_block(fig, "E-001", "SYMBOL LEGEND AND\nGENERAL NOTES",
                     revisions=_revisions(rev or {}), sheet_no=(3, 12))
    return draw.save(fig, path)


def control_sheet(marks: Sequence[str], path: str,
                  key: tuple[str, str]) -> str:
    """Every glyph on blank paper at its plotted size -- a PROBE ARTEFACT, not
    a corpus document, and it never reaches `world_files/`.

    It exists because "does the legend draw the same shape as a plan does"
    cannot be answered by cropping a plan: a plan crop is mostly screened
    cabinet, tile grid and wall hatch, so comparing it against a legend crop
    measures the background and not the symbol. This draws the same glyphs on
    nothing, so the comparison is between two symbols.
    """
    from scripts.dc_model.dcsheet import draw
    fig, ax = draw.new_sheet(zones=False, notes_band=False)
    ax.set_position((0.0, 0.0, 0.001, 0.001))
    gax = paper_axes(fig, (0.05, 0.05, 0.90, 0.90))
    W, H = gax.get_xlim()[1], gax.get_ylim()[1]
    per = 8
    for i, m in enumerate(marks):
        gx = 20.0 + (i % per) * (W - 40.0) / per
        gy = H - 20.0 - (i // per) * 20.0
        SY.place(gax, key, m, gx, gy, SY.GLYPH_MM,
                 glyph=SY.GLYPHS.get(m) or SY.UNLISTED_GLYPH)
    return draw.save(fig, path)


# ------------------------------------------- A-102, the PARTITION PLAN
#
# THE BIGGEST THING THIS FAMILY INVENTS. `dc_model` has no wall,
# no door, no opening and exactly one room, so every CONDITION a device can be
# in is published here and nowhere else: wall construction, fire rating, damp
# designation, the rooms and the doors. Without this sheet there is no
# condition, without a condition there is no assembly, and without an assembly
# there is no money.

A102_NOTES = [
    "GENERAL NOTES",
    "1.  THIS SHEET DEFINES PARTITION CONSTRUCTION, FIRE RATING, ROOM NAMES AND",
    "     DAMP AREA DESIGNATIONS. IT SCHEDULES NO QUANTITY OF ANYTHING.",
    "2.  PARTITION TYPE P1 IS A STEEL STUD AND GYPSUM BOARD PARTITION. OUTLET BOXES",
    "     IN P1 ARE 100 MM SQUARE WITH A RAISED PLASTER RING.",
    "3.  PARTITION TYPE P2 IS NOMINAL 200 MM CONCRETE MASONRY. OUTLET BOXES IN P2",
    "     ARE MASONRY BOXES. A PLASTER RING IS NOT USED IN MASONRY.",
    "4.  PARTITION TYPE P3 IS A TWO-HOUR FIRE-RATED ASSEMBLY. PENETRATIONS ARE",
    "     FIRESTOPPED. SEE SPECIFICATION SECTION 07 84 00.",
    "5.  AREAS HATCHED DAMP ARE DAMP LOCATIONS. THE CONDENSATE APRON OF EACH",
    "     PERIMETER COOLING UNIT AND THE ENTRY VESTIBULE ARE DAMP LOCATIONS.",
    "6.  NO AREA ON THIS PROJECT IS A WET LOCATION.",
    "7.  DEVICE SYMBOLS ARE ON E-001. MOUNTING HEIGHTS ARE ON E-002.",
    "8.  DO NOT SCALE THIS DRAWING.",
]

PARTITION_TYPE = {SC.STUD: "P1", SC.MASONRY: "P2", SC.RATED: "P3"}
PARTITION_DESC = {
    "P1": ("STEEL STUD AND GYPSUM BOARD", "NOT RATED"),
    "P2": ("200 MM CONCRETE MASONRY", "NOT RATED"),
    "P3": ("TWO-HOUR FIRE-RATED ASSEMBLY", "2 HOUR"),
}


def partition_plan(sc: SC.Scene, path: str, key: tuple[str, str]) -> str:
    """A-102 -- the walls, the rooms, the doors and the damp areas."""
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import style as S
    from scripts.dc_model.dcsheet.sheets import _compose, _reflow_notes
    from scripts.dc_model.dcgen.sampler import sample_program

    heading, flat, refs = _reflow_notes(A102_NOTES)
    fig, ax = draw.new_sheet()
    program = sample_program(sc.seed, sc.difficulty)
    sheet = _compose(fig, ax, program, "A-102", flat, refs, [])
    denom, win = plan_block(fig, ax, (sc.min_x, sc.min_y, sc.max_x, sc.max_y),
                            draw.blocks_rect())
    _plan_background(ax, sc, None)
    _grid_and_tiles(ax, sc, win)

    # the damp areas, hatched, over the background and under the room tags
    for x0, y0, x1, y1 in sc.damp_zones:
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor="none",
                               edgecolor=S.INK, hatch="...", lw=S.LW_THIN,
                               zorder=5))
    for rm in sc.rooms:
        if rm.damp:
            ax.add_patch(Rectangle((rm.x0, rm.y0), rm.x1 - rm.x0, rm.y1 - rm.y0,
                                   facecolor="none", edgecolor=S.INK,
                                   hatch="...", lw=S.LW_THIN, zorder=5))
    for rm in sc.rooms:
        tag = f"{rm.name}\n{rm.tag}"
        if rm.damp:
            tag += "\nDAMP LOCATION"
        ax.text((rm.x0 + rm.x1) / 2.0, (rm.y0 + rm.y1) / 2.0, tag,
                ha="center", va="center", fontsize=S.floor(S.FS_TINY),
                color=S.INK, bbox=draw.mask(), zorder=6.5)
    for w in sc.walls:
        mx, my = (w.p0[0] + w.p1[0]) / 2.0, (w.p0[1] + w.p1[1]) / 2.0
        nx, ny = w.inward()
        off = draw.paper_mm(ax, 6.0)
        ax.text(mx + nx * off, my + ny * off, PARTITION_TYPE[w.construction],
                ha="center", va="center", fontsize=S.floor(S.FS_TINY),
                color=S.INK, bbox=draw.mask(), zorder=7)
    for d in sc.doors:
        ax.text(d.x, d.y + d.width / 2.0 + draw.paper_mm(ax, 2.0), d.tag,
                ha="center", va="bottom", fontsize=S.floor(S.FS_TINY),
                color=S.INK, bbox=draw.mask(), zorder=7)
    for c in sc.crahs:
        if c.get("placement") == "perimeter":
            ax.text(c["x"] + c["w"] / 2.0, c["y"] + c["d"] / 2.0, "DAMP",
                    ha="center", va="center", fontsize=S.floor(S.FS_TINY),
                    color=S.INK, zorder=7)

    # The partition and door schedules go in the note block column, under the
    # notes: SR-23-1 5.2 gives the note block the sheet's tabular matter, and
    # the drawing area is for the drawing.
    nx0, _ny, nw, _nh = draw.note_block_rect()
    y = draw.schedule_panel(
        fig, nx0, draw.key_plan_rect()[1] + draw.key_plan_rect()[3]
        + draw.mm_h(34.0), nw, "PARTITION SCHEDULE",
        ("TYPE", "CONSTRUCTION", "RATING"),
        [(t, *PARTITION_DESC[t]) for t in ("P1", "P2", "P3")])
    draw.schedule_panel(
        fig, nx0, y - draw.mm_h(3.0), nw, "DOOR SCHEDULE",
        ("MARK", "WIDTH", "IN", "EGRESS"),
        [(d.tag, f"{d.width:.0f}", d.wall, "YES" if d.egress else "NO")
         for d in sc.doors])

    block_furniture(fig, ax, "1", "PARTITION AND FINISH PLAN", denom,
                    draw.blocks_rect())
    draw.title_block(fig, "A-102", "PARTITION AND\nFINISH PLAN",
                     revisions=S.REVISIONS, sheet_no=(2, 12))
    _finish_notes(fig, sheet, flat, refs, [], "ARCHITECTURAL")
    return draw.save(fig, path)


# ------------------------------------------ E-211, the FIRE ALARM PLAN

FA_NOTES = [
    "GENERAL NOTES",
    "1.  DEVICE SYMBOLS ARE DEFINED ON E-001. THIS PLAN CARRIES NO DEVICE LABELS.",
    "2.  KEYED NOTES ON THIS SHEET REQUIRE DEVICES THAT ARE NOT DRAWN. PROVIDE THEM.",
    "3.  CEILING AND UNDER-FLOOR DETECTORS ARE SHOWN ON THIS SHEET ONLY.",
    "4.  MOUNTING HEIGHTS PER E-002. WALL CONSTRUCTION AND RATING PER A-102.",
    "5.  QUANTITIES ARE NOT SCHEDULED AND ARE THE CONTRACTOR'S TO DETERMINE.",
]


def fire_alarm_plan(sc: SC.Scene, devs, rev: dict, path: str,
                    key: tuple[str, str]) -> str:
    """E-211 -- notification appliances, detectors and manual stations, over
    the whole hall. A separate discipline sheet, which is why the same device
    is never on both this and a power plan."""
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import style as S
    from scripts.dc_model.dcsheet.sheets import _compose, _reflow_notes
    from scripts.dc_model.dcgen.sampler import sample_program

    shown = [d for d in devs if d.sheet == "E-211" and d.source in (DV.DRAWN, DV.ADDED)]
    fired = sorted({d.note for d in devs if d.note and
                    SY.GLYPHS.get(d.mark, SY.UNLISTED_GLYPH).sheet_class == "fire"})
    keyed = [f"<{n}>  {KEYNOTE_TEXT[n]}" for n in fired]
    heading, flat, refs = _reflow_notes(FA_NOTES)
    fig, ax = draw.new_sheet()
    program = sample_program(sc.seed, sc.difficulty)
    sheet = _compose(fig, ax, program, "E-211", flat, refs, keyed)
    denom, win = plan_block(fig, ax, (sc.min_x, sc.min_y, sc.max_x, sc.max_y),
                            draw.blocks_rect())
    _plan_background(ax, sc, None)
    _grid_and_tiles(ax, sc, win)
    size = SY.glyph_size_mm(fig, ax)
    for d in shown:
        SY.place(ax, key, d.mark, d.x, d.y, size)
    block_furniture(fig, ax, "1", "FIRE ALARM DEVICE PLAN", denom,
                    draw.blocks_rect())
    draw.title_block(fig, "E-211", "FIRE ALARM\nDEVICE PLAN",
                     revisions=_revisions(rev), sheet_no=(9, 12))
    _finish_notes(fig, sheet, flat, refs, keyed, "FIRE ALARM")
    return draw.save(fig, path)


# -------------------------------------- E-231, the ENLARGED PLANS

ENL_NOTES = [
    "GENERAL NOTES",
    "1.  THESE ENLARGED PLANS CARRY THE DEVICES IN THE AREAS CROSS-REFERENCED",
    "     ON THE PARENT PLANS. THOSE AREAS ARE DRAWN WITHOUT DEVICES ON THE",
    "     PARENT PLANS. COUNT THE DEVICES IN THESE AREAS FROM THIS SHEET.",
    "2.  DEVICE SYMBOLS ARE DEFINED ON E-001.",
    "3.  MOUNTING HEIGHTS PER E-002. WALL CONSTRUCTION AND RATING PER A-102.",
]


#: What "enlarged" has to mean on E-231: every detail is drawn at a scale at
#: least this much larger than the parent plan it is enlarged from. SR-23-1
#: 4.2.3 gives every drawing block its own title and scale, so an "enlarged
#: plan" at the parent's own denominator is a drawing block that says
#: something untrue about itself.
ENLARGEMENT_FACTOR = 2.0

#: The scales an enlarged electrical plan is drawn at.
ENLARGED_LADDER = (20, 25, 50)


def _split_window(box, parts: int) -> list[tuple]:
    """`box` cut into `parts` along its LONGER axis, each piece overlapping its
    neighbour by nothing -- a detail is a detail of a region, and two details
    that share devices would make the same device appear twice on one sheet."""
    x0, y0, x1, y1 = box
    if parts <= 1:
        return [tuple(box)]
    if (y1 - y0) >= (x1 - x0):
        step = (y1 - y0) / parts
        return [(x0, y0 + k * step, x1, y0 + (k + 1) * step)
                for k in range(parts)]
    step = (x1 - x0) / parts
    return [(x0 + k * step, y0, x0 + (k + 1) * step, y1)
            for k in range(parts)]


#: Any two pieces of sheet furniture closer than this, in millimetres of
#: paper, are reported as a collision by `audit_collisions`.
COLLISION_CLEARANCE_MM = 1.0

#: How many sheets the E-231 series may run to. A real set adds a sheet when
#: the details do not fit one; it does not shrink the details until they do.
#: With the pieces packed in rows this rarely binds -- it is the guard against
#: a pathological hall, not the normal path.
MAX_ENLARGED_SHEETS = 3


def _detail_layout(areas, n_modules: int, module_mm: float, block_h_mm: float,
                   parent_denom: int) -> tuple[int, int, list]:
    """Choose the scale, the number of block ROWS per sheet, and the pieces.

    Returns `(denominator, rows_per_sheet, [(label, box, columns), ...])`.

    **Rows are the fix for the packing.** Cutting the block
    region into two or three rows makes each piece shorter and wider-packed,
    and the pieces then tile the drawing area left to right and top to bottom
    the way a real details sheet does.

    The search is over (scale, rows) and it minimises SHEETS first and then
    prefers the larger scale, subject to the scale being a genuine
    enlargement of the parent.
    """
    best = None
    for target in ENLARGED_LADDER:
        if target >= parent_denom:
            continue                       # not an enlargement; keep looking
        # One row leaves a details sheet three-quarters empty and two fills
        # it; three fragments a 21 m strip into nine 2.6 m slices, which is
        # more detail than the reader asked for. Two is the cap and the
        # tiebreak below prefers it.
        for rows in (1, 2):
            row_h_mm = block_h_mm / rows
            inner_h = (row_h_mm - DETAIL_MARGIN_MM["n"] - DETAIL_MARGIN_MM["s"]
                       - BLOCK_FURNITURE_MM)
            if inner_h <= 10.0:
                continue
            pieces: list[tuple[str, tuple, int]] = []
            for name, box in areas:
                w, h = box[2] - box[0], box[3] - box[1]
                cols = max(1, int(math.ceil(
                    (w / target + DETAIL_MARGIN_MM["w"] + DETAIL_MARGIN_MM["e"])
                    / module_mm)))
                if cols > n_modules:
                    pieces = []
                    break
                need = max(1, int(math.ceil((h / target) / inner_h)))
                for k, piece in enumerate(_split_window(box, need)):
                    label = name if need == 1 else f"{name} — {k + 1} OF {need}"
                    pieces.append((label, piece, cols))
            if not pieces:
                continue
            sheets = _pack(pieces, n_modules, rows)
            if sheets is None:
                continue
            # fewest sheets, then the largest scale, then the DENSEST
            # packing: a layout that fills the drawing area beats one that
            # leaves two thirds of it blank for the same sheet count.
            score = (len(sheets), target, -rows)
            if best is None or score < best[0]:
                best = (score, target, rows, pieces)
    if best is None:
        # no enlargement is reachable: draw at the parent's scale and let each
        # title say the scale it is actually at
        cols = max(1, n_modules // max(1, len(areas)))
        return parent_denom, 1, [(n, b, cols) for n, b in areas]
    return best[1], best[2], best[3]


def _pack(pieces, n_modules: int, rows: int):
    """Tile `pieces` left to right across the module grid, then down, then on
    to the next sheet. Returns the sheets as lists of
    `(label, box, columns, column index, row index)`, or None past the cap."""
    sheets: list[list] = [[]]
    col = row = 0
    for label, box, cols in pieces:
        if col + cols > n_modules:
            col = 0
            row += 1
        if row >= rows:
            if len(sheets) >= MAX_ENLARGED_SHEETS:
                return None
            sheets.append([])
            col = row = 0
        sheets[-1].append((label, box, cols, col, row))
        col += cols
    return sheets


def audit_collisions(fig, items, tag: str) -> list[str]:
    """Nothing in a view may enter its furniture band, and no north arrow may
    land on a grid bubble.

    A drawing
    that overprints its own annotation is not a drawing an engineer would
    accept.
    """
    from scripts.dc_model.dcsheet import draw
    bad: list[str] = []
    clear = draw.mm_h(COLLISION_CLEARANCE_MM)
    for entry in items:
        furniture, bubbles, ax, name = entry
        # 1. the view may not cross its own title line
        pos = ax.get_position()
        if pos.y0 < furniture["title_y"] + clear:
            bad.append(f"{tag}: view {name!r} reaches y={pos.y0:.4f}, below "
                       f"its title line at {furniture['title_y']:.4f}")
        # 2. the north arrow may not overprint the drawing block title.
        #    BOTH AXES: the
        #    arrow and the title are on different rows of the furniture band,
        #    so comparing their x extents alone would call every detail a
        #    collision and refuse a sheet that is correct.
        ab = furniture.get("arrow_box")
        tb = furniture.get("title_box")
        if ab and tb and ab[0] < tb[2] and tb[0] < ab[2] \
                and ab[1] < tb[3] and tb[1] < ab[3]:
            bad.append(f"{tag}: north arrow of view {name!r} overprints its "
                       f"own drawing block title")
        # 3. ...nor land on a grid bubble
        axp, ayp = furniture["arrow"]
        for gx, gy, r in bubbles:
            px, py = ax.transData.transform((gx, gy))
            bx = px / (fig.get_figwidth() * fig.dpi)
            by = py / (fig.get_figheight() * fig.dpi)
            rw = draw.mm_w(12.7) / 2.0 + draw.mm_w(11.0)
            rh = draw.mm_h(12.7) / 2.0 + draw.mm_h(11.0)
            if abs(bx - axp) < rw and abs(by - ayp) < rh:
                bad.append(f"{tag}: north arrow of view {name!r} overlaps a "
                           f"grid bubble")
                break
    return bad


def enlarged_plans(sc: SC.Scene, devs, path: str, key: tuple[str, str],
                   rev: dict, parent_denom: int = 50) -> list[str]:
    """The E-231 series -- the dense areas, ACTUALLY ENLARGED and PACKED.

    The block region is cut into ROWS as well as columns and the pieces
    tile it left to right and then down, the way a details sheet is laid out.
    `_detail_layout` searches (scale, rows) and takes the fewest sheets,
    preferring the larger scale among equals. Each piece gets its own drawing
    block with its own title, scale text, north arrow and graphic scale
    (SR-23-1 4.2.3), its own grid bubbles and tile addresses, and
    `audit_collisions` refuses the build if any of them overprint.
    """
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import style as S
    from scripts.dc_model.dcsheet.sheets import _compose, _reflow_notes
    from scripts.dc_model.dcgen.sampler import sample_program

    rooms = [r for r in sc.rooms
             if any(d.source == DV.ENLARGED and d.room == r.tag for d in devs)]
    extra = [d for d in devs if d.source == DV.ENLARGED and
             d.room not in {r.tag for r in rooms}]

    areas: list[tuple[str, tuple]] = []
    for r in rooms:
        areas.append((r.name, (r.x0 - 300.0, r.y0 - 300.0,
                               r.x1 + 300.0, r.y1 + 300.0)))
    if extra:
        xs = [d.x for d in extra]
        ys = [d.y for d in extra]
        areas.append(("COOLING UNIT PULL BOXES",
                      (min(xs) - 1200.0, min(ys) - 1200.0,
                       max(xs) + 1200.0, max(ys) + 1200.0)))
    if not areas:
        areas = [("DATA HALL", (sc.min_x, sc.min_y, sc.max_x, sc.max_y))]

    probe, _ax = draw.new_sheet()
    bx, by, bw, bh = draw.blocks_rect()
    mw = draw.module_w()
    plt_close(probe)
    n_modules = max(1, int(bw / mw + 1e-9))
    module_mm = mw * S.PAGE_W_IN * 25.4
    block_h_mm = bh * S.PAGE_H_IN * 25.4
    target, rows, pieces = _detail_layout(areas, n_modules, module_mm,
                                          block_h_mm, parent_denom)
    packed = _pack(pieces, n_modules, rows) or [
        [(n, b, c, 0, 0) for n, b, c in pieces[:1]]]

    heading, flat, refs = _reflow_notes(ENL_NOTES)
    paths: list[str] = []
    number = 1
    problems: list[str] = []
    for sheet_index, items in enumerate(packed):
        if not items:
            continue
        sheet_id = f"E-2{31 + sheet_index}"
        fig, ax = draw.new_sheet()
        program = sample_program(sc.seed, sc.difficulty)
        sheet = _compose(fig, ax, program, sheet_id, flat, refs, [])
        ax.set_axis_off()
        ax.set_position((0.0, 0.0, 0.001, 0.001))        # unused: blocks below
        audit: list = []
        for name, box, cols, col, row in items:
            row_h = bh / rows
            rect = (bx + col * mw, by + (rows - 1 - row) * row_h,
                    cols * mw - draw.mm_w(3.0), row_h)
            dax = draw.axes_at(fig, rect)
            denom, win = plan_block(fig, dax, box, rect, anchor="S",
                                    margin=DETAIL_MARGIN_MM)
            _plan_background(dax, sc, None)
            # NOTE the window is NOT re-set here. `plan_block` placed the box
            # and the limits together, and setting the limits again on an
            # equal-aspect box-adjustable axes makes matplotlib re-derive the
            # box at draw time, and the drawing can then run down through its own
            # drawing block title.
            bubbles = _grid_and_tiles(dax, sc, win) or []
            size = SY.glyph_size_mm(fig, dax)
            for d in devs:
                if d.source == DV.ENLARGED and box[0] <= d.x <= box[2] \
                        and box[1] <= d.y <= box[3]:
                    SY.place(dax, key, d.mark, d.x, d.y, size)
            furniture = block_furniture(fig, dax, str(number), name, denom,
                                        rect)
            audit.append((furniture, bubbles, dax, name))
            number += 1
        problems += audit_collisions(fig, audit, sheet_id)
        draw.title_block(fig, sheet_id, "ENLARGED\nELECTRICAL PLANS",
                         revisions=_revisions(rev),
                         sheet_no=(10 + sheet_index, 12 + len(packed) - 1))
        _finish_notes(fig, sheet, flat, refs, [], "ELECTRICAL")
        paths.append(draw.save(fig, path.replace("E-231", sheet_id)))
    if problems:
        raise AssertionError("E-231 series collisions: " + "; ".join(problems))
    return paths


def plt_close(fig):
    import matplotlib.pyplot as plt
    plt.close(fig)


# ------------------------------------------------------ the entry point

#: **200 dpi.** On ANSI D that is 6,800 x 4,400
#: px. `style.DPI = 100` would be a half-size
#: print of a full-size sheet.
#: An agent that then downsamples has made its own choice; the set is
#: issued at plot density.
SHEET_DPI = 200


def render_sheets(sc: SC.Scene, devs, info: dict, rev: dict, dials: dict,
                  instance_id: str) -> dict[str, bytes]:
    """Every sheet in the set, as ``{world_files path: png bytes}``.

    The seven A/E sheets come from the renderer's own entry point UNCHANGED;
    the six of ours are drawn here.

    `key` is `(instance id, sheet id)` from the first line, NOT the path, so a
    deriver cannot read a PREVIOUS instance's sheet when several tasks run in
    one process.
    """
    import tempfile
    from scripts.dc_model.dcgen.build import build
    from scripts.dc_model.dcgen.sampler import sample_program
    from scripts.dc_model.dcsheet import style as S
    from scripts.dc_model.dcsheet.render import render_instance

    tmp = tempfile.mkdtemp(prefix="ec_sheets_")
    out: dict[str, bytes] = {}

    # THE SEVEN A/E SHEETS, from the renderer's own entry point.
    #
    # `lighting.dcsheets.render_sheets(seed, difficulty)` renders the same
    
    
    # seven through `dcsheet.render.render_instance` and then draws two
    # coordination sheets of its own that this family does not ship.
    
    
    
    #
    # `render_instance` takes the sheet ids it should draw, and the result is the same
    
    # seven sheets.
    program = sample_program(sc.seed, sc.difficulty)
    result = build(program, os.path.join(tmp, "h.ifc"))
    was_dpi = S.DPI
    S.DPI = SHEET_DPI
    try:
        with _ae_compat():
            written = render_instance(program, result, tmp, sheet_ids=AE_SHEETS)
        return _render_ours(sc, devs, info, rev, dials, instance_id, tmp,
                            written, out)
    finally:
        S.DPI = was_dpi


def _render_ours(sc, devs, info, rev, dials, instance_id, tmp, written, out):
    from scripts.dc_model.dcsheet import draw
    for sheet_id, src in written.items():
        rel = SHEET_FILES.get(sheet_id)
        if rel:
            out[rel] = pathlib.Path(src).read_bytes()
            LAST_PATHS[(instance_id, sheet_id)] = str(src)

    def put(sheet_id: str, rel: str, fn) -> None:
        p = fn(os.path.join(tmp, f"{sheet_id}.png"))
        LAST_PATHS[(instance_id, sheet_id)] = str(p)
        out[rel] = pathlib.Path(p).read_bytes()

    marks = [m for m in SY.GLYPHS if m in set(_legend_marks(devs, dials))]
    put("A-102", SHEET_FILES["A-102"],
        lambda p: partition_plan(sc, p, (instance_id, "A-102")))
    put("E-001", SHEET_FILES["E-001"],
        lambda p: legend_sheet(sc, marks, p, (instance_id, "E-001"), rev))
    for sheet_id in info["plan_sheets"]:
        put(sheet_id, plan_file(sheet_id),
            lambda p, s=sheet_id: device_plan(sc, devs, info, rev, s, p, dials,
                                              (instance_id, s)))
    put("E-211", SHEET_FILES["E-211"],
        lambda p: fire_alarm_plan(sc, devs, rev, p, (instance_id, "E-211")))
    if any(d.source == DV.ENLARGED for d in devs):
        # the enlarged plans have to know the scale they are enlarging FROM,
        # or "enlarged" is a word on a title block rather than a fact about
        # the drawing -- and they may run to more than one sheet
        parent = LAST_DENOM.get((instance_id, info["plan_sheets"][0]), 50)
        for made in enlarged_plans(sc, devs, os.path.join(tmp, "E-231.png"),
                                   (instance_id, "E-231"), rev,
                                   parent_denom=parent):
            sid = pathlib.Path(made).stem
            LAST_PATHS[(instance_id, sid)] = str(made)
            out[f"drawings/{sid}_enlarged_electrical_plans.png"] = \
                pathlib.Path(made).read_bytes()
    return out


def _legend_marks(devs, dials) -> list[str]:
    n = int(dials.get("lookalike_pairs", 3))
    out = list(SY.marks_in_play(n))
    for m in SY.LEGEND_ONLY:
        if m not in out:
            out.append(m)
    if any(d.mark == "D1" for d in devs) and "D1" not in out:
        out.append("D1")
    return out


@contextlib.contextmanager
def _ae_compat():
    """Render the seven inherited A/E sheets across a `dcsheet` change.

    `draw.graphic_scale` takes a required `denominator` argument that not
    every caller passes, and a call without it raises `TypeError`.

    The fix is to shim the
    attribute for the duration of the call and restore it in a `finally`, so
    nothing is edited and nothing is left changed.

    **The shim adapts by CATCHING rather than by inspecting**: forwarding everything and
    retrying only on the one error survives a signature that is still moving,
    and it becomes a no-op the moment the two sides agree.
    """
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import sheets as _sh
    original = draw.graphic_scale

    def shim(*a, **kw):
        try:
            return original(*a, **kw)
        except TypeError as exc:
            if "denominator" not in str(exc):
                raise
            a2 = list(a)
            while len(a2) < 4:
                a2.append(100.0)
            return original(*a2, **kw)

    # SR-23-1 2.1.5 moved the note block to the drawing area's far-right
    # column, and `Sheet` lost `right_x` / `right_top` / `right_w` with it.
    # `dcsheet`'s own sheet functions were updated; `lighting.dcsheets`'s two
    # coordination sheets were not, and they are drawn on the way to the seven
    # A/E sheets this family imports, so the
    # three old names are added to the CLASS for the duration of the call and
    # removed afterwards -- mapped onto the detail column, which is where a
    # panel that used to hang off `right_x` now belongs. This family does not
    # ship MC-101 or MC-102 and does not care what they look like; it cares
    # that drawing them does not raise on the way past.
    added = []
    if not hasattr(_sh.Sheet, "right_x"):
        for name, src in (("right_x", "detail_x"), ("right_w", "detail_w"),
                          ("right_top", "detail_top")):
            setattr(_sh.Sheet, name,
                    property(lambda self, _s=src: getattr(self, _s)))
            added.append(name)

    draw.graphic_scale = shim
    try:
        yield
    finally:
        draw.graphic_scale = original
        for name in added:
            try:
                delattr(_sh.Sheet, name)
            except AttributeError:                   # pragma: no cover
                pass
