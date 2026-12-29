"""Where every device goes, and what condition it is in.

**The count is exact by construction because nothing is placed at random.**
Every device comes from a rule, every rule is a function of geometry already in
the hall, and the criteria manual states each rule in one of three forms -- as a
drawn symbol, as a symbol on an enlarged plan, or as a KEYED NOTE that states
the rule and leaves the census to the reader. The third form is where this
family's difficulty actually lives, and it is the one grounded hardest:

    UFC 3-520-01 3-6.1.2 (shipped, public domain) is a literal
    room-geometry-to-receptacle-count rule table --
      "Mechanical equipment: Provide receptacle within 25 ft (7.6 m) of
       mechanical equipment on the interior and exterior of buildings"
      "All other rooms: One for every 25 ft (7.6 m) of wall space at the floor
       line."
    UFGS 28 31 76 3.2.3: manual stations "no farther than [1.5] m [5] feet from
    the exit door they serve".
    UFGS 28 31 76 3.2.5: "[In raised floor spaces, install the smoke detectors
    to protect[ 21 square meters 225 square feet per detector]]".

so the BUILDER'S OWN PLACEMENT RULES are restatements of shipped federal
criteria rather than house rules, which is what makes a keyed note a fair
question rather than a guessing game.

A device's MARK is what the engineer drew. Its CONDITION is where it ended up.
They are independent: two
marks can share a condition, and one mark can occur in three.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from . import scene as SC
from . import symbols as SY

#: UFC 3-520-01 3-6.1.2: "One for every 25 ft (7.6 m) of wall space at the floor
#: line", and "within 25 ft (7.6 m) of mechanical equipment".
WALL_PITCH_MM = 7600.0

#: UFGS 28 31 76 3.2.5, raised floor: 225 sq ft (21 m2) per detector. A 4.5 m
#: grid is 20.25 m2, inside it.
UF_DETECTOR_GRID_MM = 4500.0
#: Ceiling detectors: the project's own coverage, stated in the manual, with
#: NFPA 72's spacing table CITED by article and never reproduced.
CEIL_DETECTOR_GRID_MM = 9000.0

#: Mounting heights, mm AFF. UFGS 26 20 00 3.1.10: "Mount receptacles ... 460 mm
#: 18 inches above finished floor", measured "to center of device or outlet".
#: UFGS 28 31 76 3.2.3: manual stations at 1067-1117 mm to the operating handle.
MOUNT_MM = {
    "R1": 460.0, "R2": 460.0, "R3": 460.0, "R4": 460.0, "R5": 460.0,
    "R6": 460.0, "R7": 0.0, "R8": 1200.0,
    "J1": 2600.0, "P1": 2600.0,
    "F1": 2286.0, "F2": 2286.0, "F3": 1067.0,
    "F4": -1.0, "F5": -2.0, "F6": 2286.0, "D1": -3.0,
    SY.UNLISTED_MARK: 460.0,
}

#: How a mark reaches the reader. "drawn" = a glyph on a parent plan;
#: "enlarged" = a glyph on E-231 only, the parent plan draws the area empty;
#: "keynote" = no glyph anywhere, a keyed note states the rule.
DRAWN, ENLARGED, KEYNOTE, ADDED, DELETED = (
    "drawn", "enlarged", "keynote", "addendum_add", "addendum_del")


@dataclass
class Device:
    mark: str
    x: float
    y: float
    z: float
    condition: str
    source: str
    sheet: str = ""            # the sheet it is DRAWN on ("" for keynote devices)
    also_on: str = ""          # the second sheet, when it lies in the overlap band
    room: str = "HALL"
    note: int = 0              # the keyed note that requires it, if any
    tag: str = ""


# ------------------------------------------------------------------ helpers

def _cond(sc: SC.Scene, x: float, y: float, mark: str) -> str:
    """The CONDITION, from the device's own location. This is the function the
    solver has to reproduce by reading A-102 against E-002, and it is the only
    place in the family where the same mark becomes two different jobs."""
    if mark == "R7":
        return "ACCESS-FLOOR"
    if mark in ("F4",):
        return "CEILING"
    if mark == "F5":
        return "ACCESS-FLOOR"
    if mark == "R6":
        return "EMERGENCY"
    if mark == "R4":
        return "IG"
    if sc.is_damp(x, y):
        return "DAMP"
    w = sc.nearest_wall(x, y)
    if w.rated:
        return SC.RATED
    return "DRY-MASONRY" if w.construction == SC.MASONRY else "DRY-STUD"


#: Marks that live ABOVE the cabinets (ceiling) or BELOW the floor (plenum).
#: A rack does not obstruct them -- they are simply at a different elevation.


NOT_OBSTRUCTED = {"F4", "F5", "R7", "D1"}


def _ok(sc: SC.Scene, x: float, y: float, mark: str = "",
        pad: float = 450.0) -> bool:
    if not sc.inside(x, y, 250.0):
        return False
    if mark in NOT_OBSTRUCTED:
        return True
    return sc.clear_of_bodies(x, y, pad)


def _along_wall(sc: SC.Scene, w: SC.Wall, pitch: float, inset: float = 350.0
                ) -> list[tuple[float, float]]:
    """Points at `pitch` along a wall, pushed `inset` into the room so the glyph
    sits beside the wall line rather than on it."""
    n = max(1, int(w.length // pitch))
    nx, ny = w.inward()
    out = []
    for i in range(n):
        t = (i + 0.5) / n
        px, py = w.at(t)
        out.append((px + nx * inset, py + ny * inset))
    return out


def _free_near(sc: SC.Scene, x: float, y: float, mark: str,
               prefer: tuple[float, float], reach: float = 3600.0,
               pad: float = 450.0):
    """The nearest point to (x, y) that a glyph may occupy, searched along the
    preferred direction first and then laterally.

    A perimeter CRAH is 1.2 m wide and a hall wall can be most CRAH: pushing
    straight off the wall is not always enough, and stepping sideways along the
    wall is what a drafter does with a device that lands on a unit.
    """
    ux, uy = prefer
    n = (ux * ux + uy * uy) ** 0.5 or 1.0
    ux, uy = ux / n, uy / n
    lx, ly = -uy, ux                          # along the wall
    step = 600.0
    k = 1
    while k * step <= reach:
        for a in range(0, int(reach // step) + 1):
            for sgn in ((1,) if a == 0 else (1, -1)):
                px = x + ux * k * step + lx * a * step * sgn
                py = y + uy * k * step + ly * a * step * sgn
                if _ok(sc, px, py, mark, pad=pad):
                    return (px, py)
        k += 1
    return None


def _bay_lines(sc: SC.Scene) -> tuple[int, int]:
    """(bays across X, bays across Y) on the STRUCTURAL COLUMN GRID -- the
    census a keyed note asks for, and it is on A-101 and nowhere else."""
    return (max(1, int(round(sc.width / sc.column_grid_mm))),
            max(1, int(round(sc.depth / sc.column_grid_mm))))


# --------------------------------------------------------------- the rules
# Each returns a list of Device. The docstring of each IS the keyed note or the
# manual clause that states it, so corpus and builder cannot drift.

def place(sc: SC.Scene, dials: dict[str, Any]) -> list[Device]:
    marks = set(SY.marks_in_play(int(dials.get("lookalike_pairs", 3))))
    density = float(dials.get("device_density", 0.5))
    keynotes = int(dials.get("keynote_load", 2))
    enlarged = int(dials.get("enlarged_plans", 1))
    scope = bool(dials.get("scope_split", False))
    unlisted = bool(dials.get("unlisted_symbol", False))
    out: list[Device] = []

    def add(mark, x, y, source=DRAWN, room=None, note=0, push=(0.0, 0.0)):
        """Place one device, nudging it clear of furniture if it has to.

        The nudge is not cosmetic. A rule says "one at each structural column
        bay on the north and south walls"; a perimeter CRAH sits on that wall;
        without the nudge those devices would be silently DROPPED while the
        keyed note on the sheet still demands one per bay.
        **A placement rule that can silently produce nothing makes the corpus
        state a count the drawings cannot satisfy**, which is the one failure a
        family whose gate is exactness cannot survive. So the rule searches
        along its own push direction and the build asserts the census is
        non-empty for every rule that fired.
        """
        if mark not in marks and mark not in (SY.UNLISTED_MARK, "D1"):
            return
        px, py = float(x), float(y)
        if not _ok(sc, px, py, mark):
            # A KEYED-NOTE device is not optional. The note on the sheet says
            # one at each unit, so one at each unit has to land somewhere: it
            # searches further, and then with the glyph clearance relaxed,
            # before it gives up -- and `_assert_rules_produced` refuses the
            # build if any note still ends up with nothing.
            
            
            
            found = None
            if push[0] or push[1]:
                found = _free_near(sc, px, py, mark, push)
            if found is None and note:
                for reach, pad in ((7200.0, 450.0), (9600.0, 260.0),
                                   (12000.0, 120.0)):
                    for direction in (push, (0.0, 1.0), (0.0, -1.0),
                                      (1.0, 0.0), (-1.0, 0.0)):
                        if not (direction[0] or direction[1]):
                            continue
                        found = _free_near(sc, px, py, mark, direction,
                                           reach=reach, pad=pad)
                        if found is not None:
                            break
                    if found is not None:
                        break
            if found is None:
                return
            px, py = found
        c = _cond(sc, px, py, mark)
        out.append(Device(mark=mark, x=px, y=py,
                          z=MOUNT_MM.get(mark, 460.0), condition=c,
                          source=source, room=room or sc.room_at(px, py).tag,
                          note=note))

    # -- R1, drawn. UFC 3-520-01: one per 7.6 m of wall at the floor line, on
    #    the hall's own perimeter; plus one at each cabinet row end.
    pitch = WALL_PITCH_MM * (1.0 - 0.45 * density)      # density tightens it
    for w in sc.walls:
        if w.rated:
            continue
        for px, py in _along_wall(sc, w, pitch):
            add("R1", px, py)
    for row_id, (rx0, ry0, rx1, ry1) in sorted(sc.rows.items()):
        add("R1", rx0 - 700.0, (ry0 + ry1) / 2.0)
        add("R1", rx1 + 700.0, (ry0 + ry1) / 2.0)
        # and along the row's own rear aisle: UFC 3-520-01's "one for every
        # 25 ft of wall space at the floor line" applied to the cabinet line,
        # which is what a data hall actually does. This is the bulk of the
        # takeoff, and `device_density` is the pitch.
        step = WALL_PITCH_MM * (1.0 - 0.55 * density)
        x = rx0 + step / 2.0
        while x < rx1:
            add("R1", x, ry0 - 620.0)
            x += step

    # -- R2, drawn: one at each PDU position.
    for p in sc.pdus:
        add("R2", p["x"] + p["w"] + 700.0, p["y"] + p["d"] / 2.0)

    # -- R4 (IG), drawn: one at the east end of each cabinet row, at the row's
    #    network position.
    for row_id, (rx0, ry0, rx1, ry1) in sorted(sc.rows.items()):
        add("R4", rx1 + 1500.0, ry0 - 500.0)

    # -- R5 (WR), drawn: the entry vestibule, which A-102 designates DAMP.
    vest = next((r for r in sc.rooms if r.tag == "VEST"), None)
    if vest is not None:
        n = max(3, int((vest.y1 - vest.y0) // 1800.0))
        for i in range(n):
            add("R5", (vest.x0 + vest.x1) / 2.0,
                vest.y0 + (i + 0.5) * (vest.y1 - vest.y0) / n, room="VEST",
                push=(0.0, 600.0))

    # -- R3 (GFCI), drawn: the named rooms. UFC 3-520-01 3-6.1.2m, "All other
    #    rooms: One for every 25 ft (7.6 m) of wall space at the floor line",
    #    applied to the electrical/entry strip and the PDU gallery.
    for tag in ("ELEC", "PDUG"):
        rm = next((r for r in sc.rooms if r.tag == tag), None)
        if rm is None:
            continue
        n = max(2, int((rm.y1 - rm.y0) // (WALL_PITCH_MM * (1.0 - 0.4 * density))))
        for i in range(n):
            add("R3", (rm.x0 + rm.x1) / 2.0 - 250.0,
                rm.y0 + (i + 0.5) * (rm.y1 - rm.y0) / n, room=tag,
                push=(300.0, 600.0))

    # -- R6 (emergency), drawn: one at each egress door.
    for d in sc.doors:
        if d.egress:
            s = 1.0 if d.x <= sc.min_x + 2000 else -1.0
            add("R6", d.x + s * 900.0, d.y + 1400.0, push=(s * 500.0, 400.0))

    # -- J1, drawn: one at each structural column (the device raceway's own
    #    junction) and one every third bay along each row.
    for c in sc.columns:
        add("J1", c["x"] + c["w"] + 500.0, c["y"] + c["d"] + 500.0)
    for row_id, (rx0, ry0, rx1, ry1) in sorted(sc.rows.items()):
        step = max(3000.0, (rx1 - rx0) / max(2, int(3 + 4 * density)))
        x = rx0 + step / 2.0
        while x < rx1:
            add("J1", x, ry1 + 500.0)
            x += step

    # -- P1, drawn: one at each door, where the raceway penetrates the wall.
    for d in sc.doors:
        add("P1", d.x + (600.0 if d.x <= sc.min_x + 2000 else -600.0),
            d.y - 1500.0)

    # -- F2, drawn: one at each door and one at each cross-aisle head.
    for d in sc.doors:
        add("F2", d.x + (1100.0 if d.x <= sc.min_x + 2000 else -1100.0), d.y)
    if sc.cross_aisle_y:
        ca = (sc.cross_aisle_y[0] + sc.cross_aisle_y[1]) / 2.0
        add("F2", sc.min_x + 1000.0, ca)
        add("F2", sc.max_x - 1000.0, ca)

    # -- F3, drawn: one at each egress door. UFGS 28 31 76 3.2.3, within 1.5 m.
    for d in sc.doors:
        if d.egress:
            add("F3", d.x + (1400.0 if d.x <= sc.min_x + 2000 else -1400.0),
                d.y - 900.0)

    # -- F4, drawn: the ceiling detector grid.
    nx = max(1, int(sc.width // CEIL_DETECTOR_GRID_MM))
    ny = max(1, int(sc.depth // CEIL_DETECTOR_GRID_MM))
    for i in range(nx):
        for j in range(ny):
            add("F4", sc.min_x + (i + 0.5) * sc.width / nx,
                sc.min_y + (j + 0.5) * sc.depth / ny)

    # -- F5, drawn: the under-floor detector grid. UFGS 28 31 76 3.2.5.
    ux = max(1, int(sc.width // UF_DETECTOR_GRID_MM))
    uy = max(1, int(sc.depth // UF_DETECTOR_GRID_MM))
    for i in range(ux):
        for j in range(uy):
            add("F5", sc.min_x + (i + 0.5) * sc.width / ux,
                sc.min_y + (j + 0.5) * sc.depth / uy)

    # ---------------------------------------------------- the KEYED NOTES
    # Not drawn anywhere. Each note states a rule and the census is on another
    # sheet. This is the best difficulty in the family and the most grounded.
    if keynotes >= 1:
        # <1> one visible appliance at each structural column bay, N and S walls
        bx, _by = _bay_lines(sc)
        for i in range(bx):
            x = sc.min_x + (i + 0.5) * sc.width / bx
            add("F1", x, sc.min_y + 400.0, source=KEYNOTE, note=1,
                push=(0.0, 900.0))
            add("F1", x, sc.max_y - 400.0, source=KEYNOTE, note=1,
                push=(0.0, -900.0))
    if keynotes >= 2:
        # <2> one WEATHER-RESISTANT receptacle with an extra-duty while-in-use
        #     cover at each CRAH unit, within 7.6 m. Two shipped clauses meet
        #     here: UFC 3-520-01 3-6.1.2a puts a receptacle within 25 ft of
        #     mechanical equipment, and UFGS 26 20 00 2.12.2 makes it
        #     weather-resistant because A-102 designates the condensate apron
        #     damp. The note demands R5 and NOT R3, deliberately: a keyed note
        #     may only ever demand a mark that is on the sheets at every
        #     setting of `lookalike_pairs`, or the dial and the note can
        #     contradict each other (see `marks_in_play`).
        for c in sc.crahs:
            north = c["y"] < sc.min_y + 2000.0
            add("R5", c["x"] + c["w"] / 2.0,
                c["y"] + c["d"] + 800.0 if north else c["y"] - 800.0,
                source=KEYNOTE, note=2,
                push=(0.0, 700.0 if north else -700.0))
    if keynotes >= 3:
        # <3> one floor box in the access floor at each PDU
        for p in sc.pdus:
            add("R7", p["x"] - 900.0, p["y"] + p["d"] / 2.0,
                source=KEYNOTE, note=3)
    fired = [n for n, _m in KEYNOTE_MARKS if n <= keynotes]
    if keynotes >= 4:
        # <4> one junction box at each IN-ROW COOLING UNIT position shown in the
        #     bay sequence on A-601. A lovely cross-sheet census -- the CU term
        #     is defined in A-601's own schedule note 3 -- and the ONLY keyed
        #     note that is not available on every hall, because not every hall
        #     has in-row units. It ships only where it can be satisfied, and
        #     `keynotes_fired` records which notes actually went on the sheet.
        cu = [d for d in sc.racks if d.get("bay_kind") == "cu"]
        if cu:
            for d in cu:
                add("J1", d["x"] + d["w"] / 2.0, d["y"] + d["d"] + 450.0,
                    source=KEYNOTE, note=4, push=(0.0, 500.0))
        else:
            fired = [n for n in fired if n != 4]

    # ------------------------------------------- the ENLARGED-PLAN devices
    # The parent plan draws these areas EMPTY and cross-references E-231 (C7).
    if enlarged >= 1:
        gal = next(r for r in sc.rooms if r.tag == "PDUG")
        n = max(3, int(4 + 6 * density))
        for i in range(n):
            add("R1", (gal.x0 + gal.x1) / 2.0,
                gal.y0 + (i + 0.5) * (gal.y1 - gal.y0) / n, source=ENLARGED,
                room="PDUG")
    if enlarged >= 2:
        elec = next(r for r in sc.rooms if r.tag == "ELEC")
        n = max(2, int(3 + 4 * density))
        for i in range(n):
            add("J1", (elec.x0 + elec.x1) / 2.0 + 300.0,
                elec.y0 + (i + 0.6) * (elec.y1 - elec.y0) / n,
                source=ENLARGED, room="ELEC")
    if enlarged >= 3:
        for c in sc.crahs[:4]:
            add("P1", c["x"] + c["w"] / 2.0, c["y"] + c["d"] + 1600.0,
                source=ENLARGED)

    # ------------------------------------------------ the UNLISTED SYMBOL
    if unlisted:
        gal = next(r for r in sc.rooms if r.tag == "PDUG")
        add(SY.UNLISTED_MARK, (gal.x0 + gal.x1) / 2.0,
            sc.min_y + sc.depth * 0.22, room="PDUG")
        add(SY.UNLISTED_MARK, (gal.x0 + gal.x1) / 2.0,
            sc.min_y + sc.depth * 0.78, room="PDUG")

    # ------------------------------------------------------ the SCOPE SPLIT
    if scope:
        for c in sc.crahs:
            add("D1", c["x"] + c["w"] / 2.0, c["y"] + c["d"] / 2.0 + 1200.0)

    _dedupe(out)
    _assert_rules_produced(out, fired, enlarged, unlisted, scope)
    place.last_keynotes_fired = tuple(fired)          # type: ignore[attr-defined]
    return out


#: (note number, the mark it demands). EVERY ONE MUST BE IN `marks_in_play`'s
#: `always` list at every setting of `lookalike_pairs` -- a keyed note that
#: demands a mark the dial has switched off is a sheet asking for a device that
#: cannot exist, and the build refuses it below.
KEYNOTE_MARKS = ((1, "F1"), (2, "R5"), (3, "R7"), (4, "J1"))


def _assert_rules_produced(devs, fired, enlarged, unlisted, scope) -> None:
    """Every rule that FIRED must have produced at least one device.

    A keyed note on a sheet that no device satisfies is a corpus that states a
    count the drawings cannot meet. The build fails here rather than shipping
    it.
    """
    have = {d.mark for d in devs}
    notes_have = {d.note for d in devs if d.note}
    for n, mark in KEYNOTE_MARKS:
        if n in fired:
            assert n in notes_have, (
                f"keyed note <{n}> ({mark}) fired and placed NOTHING -- the "
                f"sheet would demand devices the plan cannot show")
    if enlarged >= 1:
        assert any(d.source == ENLARGED for d in devs), \
            "enlarged plans requested and no device was placed on one"
    if unlisted:
        assert SY.UNLISTED_MARK in have, "unlisted symbol requested, none placed"
    if scope:
        assert "D1" in have, "scope split requested, no duct detector placed"


def _dedupe(devs: list[Device], tol: float = 120.0) -> None:
    """SAME-MARK exact coincidences only -- one rule firing twice for one thing.

    **Not cross-mark**: the strobe rule puts one at the centre of
    each column bay on the south wall (x = 4000, y = 400) and the receptacle
    rule puts one every 7.6 m along the same wall (x = 4000, y = 350). Fifty
    millimetres apart, different disciplines, DIFFERENT SHEETS -- E-211 and
    E-201 -- so they cannot possibly occlude each other.

    Glyph-level collision is a property of a SHEET, not of the model, so it is
    resolved in `_dedupe_per_sheet` once the sheets are known.
    """
    kept: list[Device] = []
    for d in devs:
        # A device a KEYED NOTE requires is never deduped away. The note says
        # one at each unit and there are as many units as there are; two of
        # them 100 mm apart is a drawing problem to solve on the sheet, not a
        # licence to carry one device where the note demands two.
        if not d.note and any(
                k.mark == d.mark and abs(d.x - k.x) < tol
                and abs(d.y - k.y) < tol for k in kept):
            continue
        kept.append(d)
    devs[:] = kept


# ----------------------------------------------- sheets, bands and addenda

def assign_sheets(sc: SC.Scene, devs: list[Device], dials: dict[str, Any]) -> dict:
    """Split the drawn devices across the parent plans, and work out which ones
    fall in the overlap band either side of the match line.

    **Plotted size is the lever, so use
    the sheet count.** If one plan cannot carry the density at a legible glyph
    size, the parent plan is split into more sheets with match lines rather than
    the glyph being shrunk -- a real set does exactly that, and it makes the
    overlap-band trap natural rather than contrived.

    **The match line is drawn ON A STRUCTURAL COLUMN LINE**, which is where a
    drafter puts one, and the overlap band is a full bay wide.
    A match line has to be placed where the devices are, and on a column line
    they are.
    """
    n_sheets = max(1, int(dials.get("plan_sheets", 2)))
    overlap = str(dials.get("sheet_overlap", "populated"))

    # QUADRANTS, not vertical strips -- and this is a measurement, not a
    # preference. The plan's scale is set by the hall's DEPTH,
    # not its width: the drawing block is ~252 x 152 mm of paper, so a 30 x 21 m
    # hall cut into three vertical strips still plots at 1:141 because each
    # strip is still 21 m tall. Splitting in one axis buys NOTHING. Cut in both
    # and a 30 x 21 m hall in four goes to about 1:85, which is a 1.7x gain in
    # every glyph's model footprint and in every separation between glyphs.
    nx, ny = choose_grid(sc, n_sheets)
    xcuts = [_snap(sc, sc.min_x + (i + 1) * sc.width / nx, "x")
             for i in range(nx - 1)]
    ycuts = [_snap(sc, sc.min_y + (j + 1) * sc.depth / ny, "y")
             for j in range(ny - 1)]
    names = [f"E-2{i + 1:02d}" for i in range(nx * ny)]
    band = 0.0 if overlap == "none" else float(
        dials.get("band_mm", sc.column_grid_mm * 0.5))

    def cell(x, y):
        return (sum(1 for c in xcuts if x > c), sum(1 for c in ycuts if y > c))

    def name_of(i, j):
        return names[j * nx + i]

    power_class = {m for m, g in SY.GLYPHS.items() if g.sheet_class == "power"}
    power_class.add(SY.UNLISTED_MARK)

    # C7, applied structurally rather than hoped for: an area cross-referenced
    # to an enlarged plan is drawn EMPTY on its parent, so EVERY device in that
    # area moves to E-231 -- not only the ones a rule happened to mark enlarged.
    #
    
    
    
    
    
    enlarged_rooms = {d.room for d in devs if d.source == ENLARGED} - {"HALL"}
    if enlarged_rooms:
        for d in devs:
            if d.source == DRAWN and d.room in enlarged_rooms:
                d.source = ENLARGED

    for d in devs:
        if d.source == ENLARGED:
            d.sheet = "E-231"
            continue
        if d.mark not in power_class:
            if d.source in (DRAWN, ADDED):
                d.sheet = "E-211"
            continue
        if d.source not in (DRAWN, ADDED):
            continue
        i, j = cell(d.x, d.y)
        d.sheet = name_of(i, j)
        if overlap == "populated":
            for k, c in enumerate(xcuts):
                if abs(d.x - c) <= band / 2.0:
                    d.also_on = name_of(k + 1 if d.x <= c else k, j)
            for k, c in enumerate(ycuts):
                if abs(d.y - c) <= band / 2.0:
                    d.also_on = name_of(i, k + 1 if d.y <= c else k)

    _dedupe_per_sheet(sc, devs, nx, ny)
    return {"plan_sheets": names, "grid": [nx, ny], "xcuts": xcuts,
            "ycuts": ycuts, "band_mm": band,
            "in_band": sum(1 for d in devs if d.also_on)}


#: The coarsest scale a parent device plan may be drawn at. A floor plan on an
#: ANSI D sheet is drawn at 1:50 or 1:100 in practice; this family's plans
#: carry 3 mm device symbols and the count is read off them, so they are held
#: to the larger of the two.
TARGET_PLAN_DENOM = 50

#: The ways a hall may be cut across sheets, in order of how many sheets they
#: cost. At least two, always: the match line and the overlap band ARE
#: difficulty H3, and a single-sheet plan has neither.
GRIDS = ((2, 1), (1, 2), (2, 2), (3, 2), (2, 3), (3, 3))


def choose_grid(sc: SC.Scene, minimum: int) -> tuple[int, int]:
    """How many sheets across and down -- **chosen so the split earns itself.**

    A plan is split at a match line precisely so that each half can be drawn
    LARGER, so the count follows the scale --
    the fewest sheets whose cell reaches `TARGET_PLAN_DENOM` on the drawing
    block this renderer actually has, and the best available if none does.

    `plan_sheets` is a MINIMUM, so an instance can still ask for more
    sheets than the scale needs; it cannot ask for fewer.
    """
    from scripts.dc_model.dcsheet import draw
    from scripts.dc_model.dcsheet import style as S
    from . import ec_sheets as ES              # deferred: ec_sheets imports us

    _bx, _by, bw, bh = draw.blocks_rect()
    inner_w = (bw * S.PAGE_W_IN * 25.4
               - ES.MARGIN_MM["w"] - ES.MARGIN_MM["e"])
    inner_h = (bh * S.PAGE_H_IN * 25.4 - ES.MARGIN_MM["n"]
               - ES.MARGIN_MM["s"] - ES.BLOCK_FURNITURE_MM)
    best: tuple[int, tuple[int, int]] | None = None
    for nx, ny in GRIDS:
        if nx * ny < max(2, minimum):
            continue
        need = max(sc.width / nx / max(1.0, inner_w),
                   sc.depth / ny / max(1.0, inner_h))
        denom = next((v for v in draw.SCALE_LADDER if v >= need - 1e-9),
                     draw.SCALE_LADDER[-1])
        if best is None or denom < best[0]:
            best = (denom, (nx, ny))
        if denom <= TARGET_PLAN_DENOM:
            return (nx, ny)
    return best[1] if best else (2, 1)


def _snap(sc: SC.Scene, v: float, axis: str) -> float:
    """A match line goes on a STRUCTURAL COLUMN LINE, which is where a drafter
    puts one -- and where the devices are."""
    o = sc.min_x if axis == "x" else sc.min_y
    k = max(1, round((v - o) / sc.column_grid_mm))
    return o + k * sc.column_grid_mm


def _block_mm() -> tuple[float, float]:
    """The drawing block, in MILLIMETRES OF PAPER, read from the renderer.

    **Never hard-coded.** This one decides how far apart two glyphs have to be
    before one is dropped. Reading `dcsheet.style` and `dcsheet.draw.drawing_area()`
    means the next reformat carries through for free.
    """
    try:
        from scripts.dc_model.dcsheet import draw, style as S
        _x, _y, w, h = draw.drawing_area()
        return (w * S.PAGE_W_IN * 25.4, h * S.PAGE_H_IN * 25.4)
    except Exception:                                  # pragma: no cover
        return (252.0, 152.0)


def _dedupe_per_sheet(sc: SC.Scene, devs: list[Device], nx: int, ny: int) -> None:
    """Drop any device whose glyph would land on another's ON THE SAME SHEET.

    Separation is a function of the SHEET's plotted scale, because the glyph is
    a constant plotted size: at 1:141 a 4.5 mm glyph is 637 mm of building and
    at 1:85 it is 383 mm. The estimate here has to be close.

    The plan block is about 252 x 152 mm of paper and the axes hold an equal
    aspect, so the binding dimension is whichever of the window's two spans is
    larger relative to its own allowance -- and on a hall that is 21 m deep and
    10 m wide per sheet, it is the DEPTH. That is the whole reason
    `assign_sheets` cuts in both axes.
    """
    span_x = sc.width / max(1, nx) + 1800.0
    span_y = sc.depth / max(1, ny) + 1800.0
    bw, bh = _block_mm()
    denom = max(span_x / bw, span_y / bh)
    sep = 1.30 * SY.GLYPH_MM * denom
    seen: dict[str, list[Device]] = {}
    kept: list[Device] = []
    for d in devs:
        s = d.sheet or "KEYNOTE"
        near = sep if s.startswith("E-2") and s != "E-231" else (
            sep / 3.0 if s == "E-231" else 0.0)
        if near and any(abs(d.x - k.x) < near and abs(d.y - k.y) < near
                        for k in seen.get(s, [])):
            continue
        seen.setdefault(s, []).append(d)
        kept.append(d)
    devs[:] = kept


def apply_revision(sc: SC.Scene, devs: list[Device], dials: dict[str, Any]) -> dict:
    """The governing issue (C6).

    `cloud`    -- a revision cloud on the sheet AT ITS OWN ISSUE. Everything
                  inside it is already correct on the drawing; the cloud says
                  where to look and changes no count. It is there because a set
                  with an empty revision block does not read as a real set, and
                  because a reader who assumes a cloud always means "extra work"
                  is wrong exactly once.
    `addendum` -- ADD-02, dated AFTER the sheets' revision block, DELETES the
                  receptacles shown in one bay and ADDS quadraplex receptacles
                  in their place. A reader who takes the set as issued is wrong
                  in two directions at once.
    """
    sev = str(dials.get("revision_severity", "cloud"))
    info: dict[str, Any] = {"severity": sev, "cloud": None, "deleted": [],
                            "added": []}
    if sev == "none":
        return info

    # the clouded bay: the one containing the most drawn power devices
    bays: dict[str, list[Device]] = {}
    for d in devs:
        if d.source == DRAWN and SY.GLYPHS.get(d.mark, SY.UNLISTED_GLYPH).sheet_class == "power":
            bays.setdefault(sc.grid_bay(d.x, d.y), []).append(d)
    if not bays:
        return info
    bay = max(bays, key=lambda b: len(bays[b]))
    xs = [d.x for d in bays[bay]]; ys = [d.y for d in bays[bay]]
    info["cloud"] = {"bay": bay,
                     "box": [min(xs) - 900, min(ys) - 900, max(xs) + 900, max(ys) + 900]}
    if sev != "addendum":
        return info

    victims = [d for d in bays[bay] if d.mark == "R1"][:4]
    for d in victims:
        d.source = DELETED
    info["deleted"] = [[d.mark, d.x, d.y] for d in victims]
    for d in victims[:2]:
        nd = Device(mark="R2", x=d.x, y=d.y + 900.0, z=MOUNT_MM["R2"],
                    condition=_cond(sc, d.x, d.y + 900.0, "R2"),
                    source=ADDED, sheet=d.sheet, also_on=d.also_on, room=d.room)
        devs.append(nd)
        info["added"].append(["R2", nd.x, nd.y])
    return info


def counted(devs: Sequence[Device]) -> list[Device]:
    """The devices a correct takeoff carries: everything placed, minus what the
    addendum deleted. A device in the overlap band appears here ONCE, which is
    the whole of C1 and of family E-05."""
    return [d for d in devs if d.source != DELETED]


def census(devs: Sequence[Device]) -> dict[str, int]:
    out: dict[str, int] = {}
    for d in counted(devs):
        out[d.mark] = out.get(d.mark, 0) + 1
    return out


def by_pair(devs: Sequence[Device]) -> dict[tuple[str, str], int]:
    out: dict[tuple[str, str], int] = {}
    for d in counted(devs):
        k = (d.mark, d.condition)
        out[k] = out.get(k, 0) + 1
    return out


def by_sheet(devs: Sequence[Device]) -> dict[tuple[str, str], int]:
    """(sheet, mark) -> count, the unit family E-09 grades on. A device in the overlap band belongs to the sheet it
    is SCHEDULED on -- the one whose note does not call it reference only."""
    out: dict[tuple[str, str], int] = {}
    for d in counted(devs):
        out[(d.sheet or "KEYNOTE", d.mark)] = out.get((d.sheet or "KEYNOTE", d.mark), 0) + 1
    return out


def by_bay(sc: SC.Scene, devs: Sequence[Device]) -> dict[tuple[str, str, str, str], int]:
    out: dict[tuple[str, str, str, str], int] = {}
    for d in counted(devs):
        k = (d.sheet or "KEYNOTE", d.mark, sc.grid_bay(d.x, d.y), d.condition)
        out[k] = out.get(k, 0) + 1
    return out
