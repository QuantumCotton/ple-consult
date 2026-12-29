"""The device glyphs, and the point-symbol renderer that draws them.

**This module exists because `dc_model` has no point-symbol renderer at all.**
`dcsheet.style.SYMBOLS` describes nine equipment FOOTPRINT classes -- rack,
CRAH, PDU, column, tray -- drawn to scale as filled rectangles, and
`draw.legend_panel` draws area swatches of them. The only point device anywhere
in the renderer is the sprinkler head, drawn by a hand-written branch. Every
glyph here is new.

**Glyph size, line weight and text height follow the PUBLISHED DRAFTING
CONVENTION, not a size tuned to survive a vision pipeline.** The sheets must be what an engineer
actually sees, not what a vision pipeline finds easy.

So `GLYPH_MM` is the real plotted size of an electrical device symbol on a
construction document. If a
real 2.5 mm device symbol at 1:100 is hard to resolve at the effective
resolution, that is a true statement about the task, not something to
design away.

What that does NOT license is a symbol whose distinguishing feature is a
draughting accident. The look-alike pairs below differ the way real device
symbols differ -- a quadraplex is TWO BODIES, not a duplex with extra strokes;
a GFCI carries an outer ring; a pull box carries a full diagonal cross -- and
those are differences a drafter would recognise on paper at any size.

Geometry is authored in a UNIT BOX, [-0.5, 0.5] on both axes, and scaled to
model millimetres at draw time by ``GLYPH_MM * scale_denominator``. A glyph is
therefore a constant plotted size at every sheet scale, which is how a real
electrical plan works -- the symbol does not shrink when the plan does.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence


#:






#:


#: The plotted size of a device glyph, in MILLIMETRES ON THE PAPER.
#:
#: **3.0 mm, and it is the published subtitle rung, not a size chosen against
#: a downscale.** It is
#: what the
#: governing public-domain standard actually prints:
#:
#:   ERDC/ITL SR-23-1, A/E/C Graphics Standard Release 2.2 (August 2023,
#:   Distribution A) 5.1.2, Tables 5-2 and 5-3: the vertical-discipline
#:   plotted ladder is normal text 3/32 in. (2.4 mm), subtitle 1/8 in.
#:   (3 mm), title 3/16 in. (5 mm). "The text height and text width shall be
#:   assigned equal number values."
#:
#: and the floor a symbol may not go under is in the same standard:
#:
#:   SR-23-1 4.2.2: "Identifying letters within and around symbols must be
#:   legible at half normal size. Therefore, letter sizes for symbols shall be
#:   a minimum of 3/32 in. (2.4 mm) for that symbol."
#:
#: So a symbol has to be at least large enough to carry 2.4 mm lettering, and
#: the rung above that floor is 3 mm. **3.0 mm is the published figure, taken
#: as printed and in the standard's own metric rounding** -- SR-23-1 writes
#: 1/8 in. as 3 mm, not 3.175.
#:
#: **What is still NOT claimed.** Neither SR-23-1 nor SR-24-3 states a plotted
#: size for an architectural electrical DEVICE symbol in so many words; they
#: fix the lettering inside it, the pen it is drawn with (below) and the
#: annotation ladder it belongs to. ANSI Y32.9-1972, which SR-24-3's own
#: reference list names as the source of these shapes, is withdrawn and
#: unavailable. 3.0 mm is the published rung applied to this symbol class, and
#: an explicit device-symbol dimension is unavailable --
#: `GLYPH_MM_PROVISIONAL` stays True for that reason and no other.
GLYPH_MM = 3.0
GLYPH_MM_PROVISIONAL = True
GLYPH_MM_CONVENTION: float | None = 3.0
GLYPH_MM_SOURCE = ("ERDC/ITL SR-23-1 5.1.2 Tables 5-2/5-3 (subtitle rung, "
                   "1/8 in. = 3 mm) with the 4.2.2 floor of 3/32 in. (2.4 mm) "
                   "for lettering within a symbol; no published document "
                   "that could be found gives a dimension for the device symbol "
                   "itself")

#: The PEN a device symbol is drawn with, and this one IS published for exactly
#: this symbol class:
#:
#:   ERDC/ITL SR-24-3, A/E/C CAD Standard Release 6.2 (July 2024,
#:   Distribution A), Appendix, Discipline: Electrical, p. A63 --
#:     `E-POWR-WALL`  "Wall/floor outlets (receptacles and switches)"  0.50 mm
#:     `E-POWR-PANL`  "Panelboards, MCC, backing boards ..."           0.50 mm
#:     `E-POWR-IDEN`  "Identifier tags, symbol modifiers, and text"    0.35 mm
#:
#: so the body of a device symbol is drawn WIDE (0.50 mm) and a modifier on it
#: is drawn MEDIUM (0.35 mm).

#: SR-24-3 3.1.1 Table 3-1 is the ladder both widths come from.
PEN_DEVICE_MM = 0.50
PEN_MODIFIER_MM = 0.35
#: The unit-box span a glyph may use. Some glyphs (a circumscribed triangle, an
#: outer ring, the receptacle bars) deliberately reach outside +/-0.5, and the
#: crop box must be big enough to contain them.
GLYPH_EXTENT = 0.80


# ---------------------------------------------------------------- primitives
# Each primitive is a plain dict so a glyph is DATA -- picklable, hashable by
# repr, and describable in the legend without executing anything.

def _circle(r=0.5, fill=False, dash=None, lw=1.0):
    return {"k": "circle", "r": r, "fill": fill, "dash": dash, "lw": lw}


def _poly(pts, fill=False, close=True, lw=1.0):
    return {"k": "poly", "pts": tuple(pts), "fill": fill, "close": close, "lw": lw}


def _line(x0, y0, x1, y1, lw=1.0, colour=None):
    return {"k": "line", "p": (x0, y0, x1, y1), "lw": lw, "colour": colour}


def _wedge(a0, a1, r=0.5):
    return {"k": "wedge", "a": (a0, a1), "r": r}


def _tri(r=0.72, lw=1.0, fill=False):
    """An equilateral triangle, apex up, circumscribing a circle of radius r/2."""
    return _poly([(r * math.cos(math.radians(a)), r * math.sin(math.radians(a)))
                  for a in (90, 210, 330)], fill=fill, lw=lw)


def _sq(h=0.5, fill=False, lw=1.0):
    return _poly([(-h, -h), (h, -h), (h, h), (-h, h)], fill=fill, lw=lw)


def _bars(n, half=0.72):
    """The receptacle bars: n parallel horizontal strokes running the full
    width of the body and OUT past it, which is how a duplex receptacle is
    conventionally drawn and -- more to the point here -- is a difference that
    survives to 17 px, because it changes the glyph's silhouette."""
    if n == 1:
        ys = (0.0,)
    else:
        ys = tuple(-0.30 + 0.60 * i / (n - 1) for i in range(n))
    return [_line(-half, y, half, y, lw=1.0) for y in ys]


# -------------------------------------------------------------------- glyphs

@dataclass(frozen=True)
class Glyph:
    """One device symbol: what it looks like, what the legend calls it, and
    which discipline sheet it belongs on."""
    mark: str
    description: str          # worded to A/E/C Graphics Standard R2.0 4.2.1:
                              # general -> specific, comma separated
    parts: tuple
    sheet_class: str          # "power" | "fire"
    boxlike: bool = False     # drawn on the plan as a device, not an outlet


#: THE DICTIONARY. Order is the order the legend prints.
#:
#: Descriptions follow A/E/C Graphics Standard R2.0 4.2.1 verbatim: "in lieu of
#: wording the description of a convenience receptacle as WALL-MOUNTED, DUPLEX
#: RECEPTACLE, structure the wording as RECEPTACLE, DUPLEX, WALL-MOUNTED."
GLYPHS: dict[str, Glyph] = {
    "R1": Glyph("R1", "RECEPTACLE, DUPLEX, 20 A, 125 V, WALL-MOUNTED",
                (_circle(), *_bars(2)), "power"),
    # TWO BODIES. A double duplex / quadraplex is conventionally drawn as two
    # receptacle bodies, not as one body with twice the strokes: a drafter
    # draws two devices as two bodies.
    
    
    
    "R2": Glyph("R2", "RECEPTACLE, QUADRAPLEX, 20 A, 125 V, WALL-MOUNTED",
                ({"k": "circle", "r": 0.40, "fill": False, "dash": None,
                  "lw": 1.0, "dx": -0.36},
                 {"k": "circle", "r": 0.40, "fill": False, "dash": None,
                  "lw": 1.0, "dx": 0.36},
                 _line(-0.76, -0.16, 0.76, -0.16),
                 _line(-0.76, 0.16, 0.76, 0.16)), "power"),
    "R3": Glyph("R3", "RECEPTACLE, DUPLEX, GROUND-FAULT CIRCUIT INTERRUPTER, 20 A",
                (_circle(0.72), _circle(), *_bars(2, half=0.50)), "power"),
    "R4": Glyph("R4", "RECEPTACLE, DUPLEX, ISOLATED GROUND, 20 A, 125 V",
                (_tri(0.80), _circle(), *_bars(2, half=0.48)), "power"),
    "R5": Glyph("R5", "RECEPTACLE, DUPLEX, WEATHER-RESISTANT, WITH EXTRA-DUTY "
                      "WHILE-IN-USE COVER",
                (_sq(0.72), _circle(), *_bars(2, half=0.52)), "power"),
    "R6": Glyph("R6", "RECEPTACLE, DUPLEX, EMERGENCY BRANCH, 20 A, 125 V",
                (_circle(fill=True), _line(-0.72, -0.18, 0.72, -0.18, lw=1.4,
                                           colour="#ffffff"),
                 _line(-0.72, 0.18, 0.72, 0.18, lw=1.4, colour="#ffffff")),
                "power"),
    "R7": Glyph("R7", "BOX, OUTLET, FLOOR, TWO-GANG, IN ACCESS FLOOR",
                (_sq(0.55), _circle(0.30)), "power", boxlike=True),
    "R8": Glyph("R8", "RECEPTACLE, SINGLE, 50 A, 250 V, WALL-MOUNTED",
                (_circle(), _wedge(180, 360)), "power"),
    "J1": Glyph("J1", "BOX, JUNCTION, 100 MM SQUARE, CONCEALED",
                (_sq(0.42),), "power", boxlike=True),
    "P1": Glyph("P1", "BOX, PULL, 300 X 300 X 150 MM, SURFACE",
                (_sq(0.60), _line(-0.60, -0.60, 0.60, 0.60),
                 _line(-0.60, 0.60, 0.60, -0.60)), "power", boxlike=True),
    "F1": Glyph("F1", "APPLIANCE, NOTIFICATION, VISIBLE, WALL-MOUNTED",
                (_tri(0.78, lw=1.2),), "fire"),
    "F2": Glyph("F2", "APPLIANCE, NOTIFICATION, AUDIBLE-VISIBLE, WALL-MOUNTED",
                (_circle(0.72), _tri(0.60, lw=1.2)), "fire"),
    "F3": Glyph("F3", "STATION, MANUAL, FIRE ALARM, WALL-MOUNTED",
                (_sq(0.52, fill=True),), "fire", boxlike=True),
    "F4": Glyph("F4", "DETECTOR, SMOKE, PHOTOELECTRIC, CEILING-MOUNTED",
                (_circle(0.55), _line(-0.55, 0.0, 0.55, 0.0)), "fire"),
    "F5": Glyph("F5", "DETECTOR, SMOKE, PHOTOELECTRIC, IN ACCESS FLOOR",
                (_circle(0.55, dash=(1.4, 1.4)),
                 _line(-0.55, 0.0, 0.55, 0.0)), "fire"),
    "F6": Glyph("F6", "DETECTOR, SMOKE, PROJECTED BEAM, WALL-MOUNTED",
                (_circle(0.24), _line(-0.24, 0.0, 0.24, 0.0),
                 _circle(0.24), _line(-0.70, 0.0, -0.24, 0.0),
                 _line(0.24, 0.0, 0.70, 0.0)), "fire"),
    "D1": Glyph("D1", "DETECTOR, SMOKE, DUCT, FURNISHED UNDER DIVISION 23",
                (_poly([(-0.70, -0.34), (0.70, -0.34), (0.70, 0.34),
                        (-0.70, 0.34)]),
                 _line(-0.70, -0.34, 0.70, 0.34)), "fire", boxlike=True),
}

#: Marks that are in the legend and have NO instance anywhere (C4).
LEGEND_ONLY = ("R8", "F6")

#: The glyph drawn on a plan that is in NO legend entry (C3). It is a deliberate
#: near-miss of R7 -- a square with an inscribed DIAMOND rather than a circle --
#: so that folding it into R7 is the tempting mistake.
UNLISTED_MARK = "ZZ"
UNLISTED_GLYPH = Glyph(
    "ZZ", "(not in the legend)",
    (_sq(0.55), _poly([(0.0, -0.32), (0.32, 0.0), (0.0, 0.32), (-0.32, 0.0)])),
    "power", boxlike=True)

#: The confusable pairs, IN THE ORDER THE `lookalike_pairs` DIAL TURNS THEM ON.
#: Each entry is (a, b, what the difference is) and every difference is a
#: whole-glyph one, for the reason in the module docstring.
LOOKALIKE_PAIRS: tuple[tuple[str, str, str], ...] = (
    ("R1", "R2", "two bars against four"),
    ("F1", "F2", "a bare triangle against a triangle inside a circle"),
    ("R1", "R3", "a bare body against a body inside an outer ring"),
    ("J1", "P1", "a plain square against a larger square with a full X"),
    ("R1", "R4", "a bare body against a body inside a triangle"),
    ("F4", "F5", "a solid outline against a dashed one"),
)


def pairs_for(n: int) -> tuple[tuple[str, str, str], ...]:
    return LOOKALIKE_PAIRS[:max(0, min(n, len(LOOKALIKE_PAIRS)))]


def marks_in_play(n_pairs: int) -> tuple[str, ...]:
    """Every mark a given `lookalike_pairs` setting puts on the sheets, plus the
    marks that are always there. Turning the dial DOWN removes the second member
    of the pair from the plans -- it is never silently redrawn as something
    else, because that would make the count ambiguous rather than easier."""
    # Every mark a KEYED NOTE can demand lives here, at every dial setting.
    # `devices.KEYNOTE_MARKS` is checked against this list at import.
    always = ["R1", "R3", "R5", "R6", "R7", "J1", "F1", "F3", "F4"]
    for a, b, _why in pairs_for(n_pairs):
        for m in (a, b):
            if m not in always:
                always.append(m)
    return tuple(always)


# ------------------------------------------------------------------ renderer

#: Every glyph this module has drawn, per sheet path, as
#: (mark, x_mm, y_mm, size_mm). THE DERIVER READS THIS, so it is the record
#: that a symbol was actually put on the sheet rather than merely intended.
#:
#: Keyed by (sheet path, instance id) and NOT by path alone, so a deriver
#: cannot read a PREVIOUS INSTANCE's sheet when several tasks run in one
#: process.

SYMBOL_LAYER: dict[tuple[str, str],
                   list[tuple[str, float, float, float, float, float, float]]] = {}


def glyph_size_mm(fig, ax) -> float:
    """The glyph's size in the DATA UNITS of this axes: a constant plotted size
    turned into drawing units by the sheet's own scale.

    `draw.paper_mm` is the renderer's own conversion and is used rather than
    re-derived, so a change to how `dcsheet` measures the page carries through
    here for free.
    """
    from scripts.dc_model.dcsheet import draw
    return draw.paper_mm(ax, GLYPH_MM)


def draw_glyph(ax, glyph: Glyph, x: float, y: float, size: float,
               ink: str | None = None, zorder: float = 9.0,
               alpha: float = 1.0) -> None:
    """Draw one glyph centred on (x, y), `size` model-mm across the unit box."""
    from matplotlib.patches import Circle, Polygon, Wedge
    from matplotlib.lines import Line2D
    from scripts.dc_model.dcsheet import style as S

    ink = ink or S.INK
    s = size

    for part in glyph.parts:
        k = part["k"]
        # SR-24-3's electrical layer table: the DEVICE is drawn with the Wide
        # pen and an identifier or symbol modifier with the Medium one. A part
        # declaring `lw` below 1.0 is a modifier and takes the lighter pen.
        base = S.LW_WIDE if part.get("lw", 1.0) >= 1.0 else S.LW_MEDIUM
        lw = base * part.get("lw", 1.0)
        if k == "circle":
            kw: dict[str, Any] = {}
            if part.get("dash"):
                kw["linestyle"] = (0, tuple(d * s / 12.0 for d in part["dash"]))
            ax.add_patch(Circle((x + part.get("dx", 0.0) * s,
                                 y + part.get("dy", 0.0) * s), part["r"] * s,
                                fill=bool(part["fill"]),
                                facecolor=ink if part["fill"] else "none",
                                edgecolor=ink, lw=lw, zorder=zorder,
                                alpha=alpha, **kw))
        elif k == "poly":
            pts = [(x + px * s, y + py * s) for px, py in part["pts"]]
            ax.add_patch(Polygon(pts, closed=part.get("close", True),
                                 fill=bool(part["fill"]),
                                 facecolor=ink if part["fill"] else "none",
                                 edgecolor=ink, lw=lw, zorder=zorder,
                                 alpha=alpha))
        elif k == "line":
            x0, y0, x1, y1 = part["p"]
            ax.add_line(Line2D([x + x0 * s, x + x1 * s], [y + y0 * s, y + y1 * s],
                               color=part.get("colour") or ink, lw=lw,
                               zorder=zorder + 0.1, alpha=alpha,
                               solid_capstyle="butt"))
        elif k == "wedge":
            a0, a1 = part["a"]
            ax.add_patch(Wedge((x, y), part["r"] * s, a0, a1, facecolor=ink,
                               edgecolor=ink, lw=lw, zorder=zorder, alpha=alpha))
        else:                                    # pragma: no cover
            raise ValueError(f"unknown glyph primitive {k!r}")


def place(ax, key: tuple[str, str], mark: str, x: float, y: float,
          size: float, glyph: Glyph | None = None, **kw) -> None:
    """Draw a glyph AND record it in the symbol layer.

    Everything on a device plan goes through here; nothing draws a device any
    other way, which is what makes the layer a complete record rather than a
    hopeful one.

    The record carries the glyph's position and size **in figure fractions as
    well as in drawing units**, because the drawing units of the legend sheet
    are millimetres of PAPER and of a plan sheet are millimetres of BUILDING,
    and the only thing the two have in common is where the ink lands on the
    page. It is needed after the figure has been closed by `draw.save`, so it is
    computed here and not there.
    """
    g = glyph or (UNLISTED_GLYPH if mark == UNLISTED_MARK else GLYPHS[mark])
    draw_glyph(ax, g, x, y, size, **kw)
    fig = ax.figure
    wpx = fig.get_figwidth() * fig.dpi
    hpx = fig.get_figheight() * fig.dpi
    (px0, py0), (px1, _py1) = ax.transData.transform([(x, y), (x + size, y)])
    SYMBOL_LAYER.setdefault(key, []).append(
        (mark, float(x), float(y), float(size),
         float(px0 / wpx), float(py0 / hpx), float(abs(px1 - px0) / wpx)))
