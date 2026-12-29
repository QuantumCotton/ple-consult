"""The hall as this family needs it -- AND the architecture it has to invent.

`dc_model` gives a furnished room and nothing that encloses it. A generated IFC
contains IfcFurniture, IfcFireSuppressionTerminal, IfcUnitaryEquipment,
IfcColumn, IfcElectricDistributionBoard and IfcCovering, and **exactly one
IfcSpace**, "DATA HALL 1". There is no IfcWall, no IfcDoor, no IfcOpeningElement
and no second room anywhere in the generator.

That matters here because **every condition a
device can be in is a property of a wall**: stud or masonry, fire-rated or not,
damp or dry, inside a room or in the hall. No walls means no conditions, no
conditions means no assemblies, and no assemblies means no money. So this module
invents them, and `A-102` publishes them.

Nothing invented is a free parameter. Every wall segment, room, door and damp
zone is derived from figures already in the `HallProgram` and `BuildResult`:
the footprint polygon, `row_start_x_mm` (the west service strip, 1800 = three
tiles), the east PDU zone, the cross-aisle position, the CRAH footprints and the
column grid. Change the seed and they all move.

Conventions are dc_model's own and are not restated anywhere else: millimetres,
finished floor = 0 = top of the 35 mm access panel, the hall's south-west
internal corner at the model origin, and element x/y is the MIN CORNER of the
bounding box (a column at x = 8100 with size 600 has its centre on the 8400
column grid line).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from .dcroot import DC_MODEL_ROOT  # noqa: F401  -- puts dc_model on sys.path

#: The access-floor panel. dc_model builds the plenum as z in
#: [-raised_floor_mm, -35] with the panel top face at z = 0.
PANEL_MM = 35.0

#: Wall constructions, and the condition a device mounted in one takes.
STUD, MASONRY, RATED = "STUD", "MASONRY", "RATED-2HR"


@dataclass(frozen=True)
class Body:
    """One solid thing a glyph may not be drawn on top of, in plan."""
    name: str
    kind: str
    x: float          # min corner
    y: float
    w: float
    d: float
    h: float = 0.0

    @property
    def cx(self) -> float:
        return self.x + self.w / 2.0

    @property
    def cy(self) -> float:
        return self.y + self.d / 2.0

    def contains(self, px: float, py: float, pad: float = 0.0) -> bool:
        return (self.x - pad <= px <= self.x + self.w + pad
                and self.y - pad <= py <= self.y + self.d + pad)


@dataclass(frozen=True)
class Wall:
    """One straight perimeter or partition segment, with its construction.

    `p0 -> p1` runs so that the INSIDE of the hall is on the left of the
    direction of travel -- dc_model's footprint polygon is counter-clockwise, so
    for d = p1 - p0 the left normal (-dy, dx) points inward, and
    `build._ray_to_wall` already walks it that way.
    """
    tag: str
    p0: tuple[float, float]
    p1: tuple[float, float]
    construction: str
    rated: bool = False

    @property
    def length(self) -> float:
        return abs(self.p1[0] - self.p0[0]) + abs(self.p1[1] - self.p0[1])

    @property
    def axis(self) -> str:
        return "X" if abs(self.p1[0] - self.p0[0]) >= abs(self.p1[1] - self.p0[1]) else "Y"

    def inward(self) -> tuple[float, float]:
        dx, dy = self.p1[0] - self.p0[0], self.p1[1] - self.p0[1]
        n = (dx * dx + dy * dy) ** 0.5 or 1.0
        return (-dy / n, dx / n)

    def at(self, t: float) -> tuple[float, float]:
        return (self.p0[0] + t * (self.p1[0] - self.p0[0]),
                self.p0[1] + t * (self.p1[1] - self.p0[1]))


@dataclass(frozen=True)
class Door:
    tag: str
    x: float
    y: float
    width: float
    wall: str
    egress: bool


@dataclass(frozen=True)
class Room:
    """A named area on A-102. The hall itself is one; the two service strips
    dc_model already RESERVES as widths (but never names) are the others."""
    tag: str
    name: str
    x0: float
    y0: float
    x1: float
    y1: float
    damp: bool = False

    def contains(self, px: float, py: float) -> bool:
        return self.x0 <= px <= self.x1 and self.y0 <= py <= self.y1


@dataclass
class Scene:
    seed: int
    difficulty: float
    min_x: float
    min_y: float
    max_x: float
    max_y: float
    tile_mm: float
    raised_floor_mm: float
    clear_height_mm: float
    column_grid_mm: float
    column_size_mm: float
    cross_aisle_y: tuple[float, float] | None
    bodies: list[Body] = field(default_factory=list)
    walls: list[Wall] = field(default_factory=list)
    doors: list[Door] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)
    damp_zones: list[tuple[float, float, float, float]] = field(default_factory=list)
    racks: list[dict] = field(default_factory=list)
    crahs: list[dict] = field(default_factory=list)
    pdus: list[dict] = field(default_factory=list)
    columns: list[dict] = field(default_factory=list)
    rows: dict[str, tuple[float, float, float, float]] = field(default_factory=dict)

    # -------------------------------------------------------------- geometry
    @property
    def width(self) -> float:
        return self.max_x - self.min_x

    @property
    def depth(self) -> float:
        return self.max_y - self.min_y

    def inside(self, px: float, py: float, pad: float = 0.0) -> bool:
        return (self.min_x + pad <= px <= self.max_x - pad
                and self.min_y + pad <= py <= self.max_y - pad)

    def clear_of_bodies(self, px: float, py: float, pad: float = 0.0) -> bool:
        return not any(b.contains(px, py, pad) for b in self.bodies)

    def room_at(self, px: float, py: float) -> Room:
        for r in self.rooms:
            if r.tag != "HALL" and r.contains(px, py):
                return r
        return next(r for r in self.rooms if r.tag == "HALL")

    def is_damp(self, px: float, py: float) -> bool:
        if self.room_at(px, py).damp:
            return True
        return any(x0 <= px <= x1 and y0 <= py <= y1
                   for x0, y0, x1, y1 in self.damp_zones)

    def nearest_wall(self, px: float, py: float) -> Wall:
        def dist(w: Wall) -> float:
            if w.axis == "X":
                lo, hi = sorted((w.p0[0], w.p1[0]))
                dx = 0.0 if lo <= px <= hi else min(abs(px - lo), abs(px - hi))
                return abs(py - w.p0[1]) + dx
            lo, hi = sorted((w.p0[1], w.p1[1]))
            dy = 0.0 if lo <= py <= hi else min(abs(py - lo), abs(py - hi))
            return abs(px - w.p0[0]) + dy
        return min(self.walls, key=dist)

    # ---------------------------------------------------------- the tile grid
    def tile_label(self, px: float, py: float) -> str:
        """The PLAN MARGIN convention -- `dcsheet.sheets._tile_column` letters
        the margins AA, AB, ... while `dcgen.units.TileGrid.label` letters
        A, B, ... Z, AA and that is what `Rack.tile` carries onto A-601. The two
        disagree, and E-001 states the
        equivalence as a two-row table. `locations.csv` uses THIS one, the one
        printed on the ruler above the plan."""
        c = int((px - self.min_x) // self.tile_mm)
        r = int((py - self.min_y) // self.tile_mm)
        return f"{_margin_col(c)}{r + 1:02d}"

    # --------------------------------------------- the structural column grid
    @property
    def grid_x(self) -> list[float]:
        """The vertical structural grid lines, from the COLUMNS THEMSELVES.

        Not `min_x + i * column_grid_mm`, which is wrong twice over on every hall:
        `dc_model` sets its columns out at 8,550 / 16,950 / 25,350 on a 8,400
        grid, so those lines would be 150 mm off every column, **and there is no
        column on the west or south wall at all** -- so line 1 would be drawn on
        top of the perimeter wall, where it reads as a doubled wall line carrying
        a bubble that identifies nothing.
        """
        out = sorted({round(c["x"] + c["w"] / 2.0, 1) for c in self.columns})
        return out or [self.min_x + i * self.column_grid_mm
                       for i in range(1, int(self.width // self.column_grid_mm) + 1)]

    @property
    def grid_y(self) -> list[float]:
        out = sorted({round(c["y"] + c["d"] / 2.0, 1) for c in self.columns})
        return out or [self.min_y + j * self.column_grid_mm
                       for j in range(1, int(self.depth // self.column_grid_mm) + 1)]

    def grid_bay(self, px: float, py: float) -> str:
        """The STRUCTURAL COLUMN BAY a point is in: the unit `locations.csv`
        aggregates to.

        A bay, not a tile. A 600 mm tile would make `locations.csv` a
        transcription of positions; a structural bay is the unit an estimator
        actually reports against and there are 12-30 of them in a hall.

        **Lettered up and numbered across, per the published convention**:

            ERDC/ITL SR-23-1 (A/E/C Graphics Standard R2.2) 3.3.1: "Vertical
            grid lines shall have designators at the top of the grid numbered
            from left to right. Horizontal grid lines shall have designators at
            the right side of the grid alphabetized from bottom to top. To
            eliminate confusion with the numerals 0 (zero) and 1 (one), do not
            use letters O or I."

        So the letter comes from the Y index and the number from the X index,
        and I and O are skipped. A bay is named by the grid lines that bound
        it, letter first, which is what an estimator writes.

        **The bay a point is in is counted off the DRAWN grid lines**: its
        number is one more than the number of vertical grid lines west of it,
        its letter one further on than the number of horizontal lines south of
        it. So the strip between the west wall and grid line 1 is bay column
        1, between lines 1 and 2 is column 2, and so on -- which is exactly
        what a reader gets by counting bubbles on the sheet. E-001 note 4
        states it.
        """
        i = sum(1 for v in self.grid_x if v < px - 1e-6)   # across: NUMBERED
        j = sum(1 for v in self.grid_y if v < py - 1e-6)   # up: LETTERED
        return f"{_grid_letter(j)}{i + 1}"


#: SR-23-1 3.3.1: "do not use letters O or I".
_GRID_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"


def _grid_letter(j: int) -> str:
    """The building column grid's letter for the j-th line from the bottom,
    skipping I and O and doubling past Z (AA, AB, ...)."""
    n = len(_GRID_LETTERS)
    if j < n:
        return _GRID_LETTERS[j]
    return _GRID_LETTERS[j // n - 1] + _GRID_LETTERS[j % n]


def _margin_col(i: int) -> str:
    """AA, AB, ... AZ, BA -- `dcsheet.sheets._tile_column`'s convention."""
    return "A" + chr(ord("A") + (i % 26)) if i < 26 else \
        chr(ord("A") + i // 26) + chr(ord("A") + i % 26)


# ------------------------------------------------------------------- loading

def load(seed: int, difficulty: float) -> Scene:
    from scripts.dc_model.dcgen.sampler import sample_program
    from scripts.dc_model.dcgen.build import build
    import os
    import tempfile
    program = sample_program(seed, difficulty)
    result = build(program, os.path.join(tempfile.mkdtemp(prefix="ec_hall_"), "h.ifc"))
    return from_build(program, result)


def from_build(program, result) -> Scene:
    xs = [p[0] for p in program.footprint_mm]
    ys = [p[1] for p in program.footprint_mm]
    sc = Scene(seed=program.seed, difficulty=float(program.knobs.get("difficulty", 0.0)),
               min_x=min(xs), min_y=min(ys), max_x=max(xs), max_y=max(ys),
               tile_mm=program.tile.pitch_mm,
               raised_floor_mm=program.raised_floor_mm,
               clear_height_mm=program.clear_height_mm,
               column_grid_mm=program.column_grid_mm,
               column_size_mm=program.column_size_mm,
               cross_aisle_y=program.cross_aisle_mm)

    def rec(o, kind):
        w = getattr(o, "width_mm", getattr(o, "size_mm", 600.0))
        d = getattr(o, "depth_mm", getattr(o, "size_mm", 600.0))
        return {"name": o.name, "kind": kind, "x": o.x_mm, "y": o.y_mm,
                "w": w, "d": d, "h": getattr(o, "height_mm", 0.0)}

    for o in result.racks:
        r = rec(o, "rack"); r["row_id"] = o.row_id; r["tile"] = o.tile
        r["bay_kind"] = o.bay_kind
        sc.racks.append(r)
    for o in result.crahs:
        c = rec(o, "crah"); c["placement"] = o.placement
        sc.crahs.append(c)
    for o in result.pdus:
        p = rec(o, "pdu"); p["serves_row"] = o.serves_row
        sc.pdus.append(p)
    for o in result.columns:
        sc.columns.append(rec(o, "column"))

    sc.bodies = [Body(d["name"], d["kind"], d["x"], d["y"], d["w"], d["d"], d["h"])
                 for grp in (sc.racks, sc.crahs, sc.pdus, sc.columns) for d in grp]

    # rows, as (x0, y0, x1, y1) -- the anchor most receptacle rules hang off
    for d in sc.racks:
        b = sc.rows.get(d["row_id"])
        box = (d["x"], d["y"], d["x"] + d["w"], d["y"] + d["d"])
        sc.rows[d["row_id"]] = box if b is None else (
            min(b[0], box[0]), min(b[1], box[1]), max(b[2], box[2]), max(b[3], box[3]))

    _invent_architecture(sc, program)
    _assert_invariants(sc)
    return sc


# ------------------------------------------------- the architecture we invent

def _invent_architecture(sc: Scene, program) -> None:
    x0, y0, x1, y1 = sc.min_x, sc.min_y, sc.max_x, sc.max_y
    strip_x = x0 + float(program.row_start_x_mm)        # 1800 = three tiles
    east_x = x1 - 3600.0                                 # 6 * TILE, the PDU zone

    # -- rooms. Both strips are widths dc_model already RESERVES and never names.
    sc.rooms = [
        Room("HALL", "DATA HALL 1", strip_x, y0, east_x, y1),
        Room("ELEC", "ELECTRICAL / ENTRY", x0, y0, strip_x, y1, damp=False),
        Room("PDUG", "PDU GALLERY", east_x, y0, x1, y1, damp=False),
    ]
    # the entry vestibule, the one indoor damp area: the south end of the west
    # strip, where the loading route comes in
    vest_y = y0 + max(6000.0, sc.depth / 3.0)
    sc.rooms.append(Room("VEST", "ENTRY VESTIBULE", x0, y0, strip_x, vest_y,
                         damp=True))

    # -- damp zones: the condensate apron of every perimeter CRAH
    sc.damp_zones = [(c["x"] - 600.0, c["y"] - 600.0,
                      c["x"] + c["w"] + 600.0, c["y"] + c["d"] + 600.0)
                     for c in sc.crahs if c.get("placement") == "perimeter"]

    # -- walls. The footprint's four sides, with the two long ones masonry and
    #    the two short ones stud; plus the ONE rated partition, which is the
    #    line between the electrical/entry strip and the hall proper. A 2-hour
    #    separation there is what a real set does and it is the only place a
    #    rated wall can be without inventing a second storey.
    long_axis_x = sc.width >= sc.depth
    sc.walls = [
        Wall("W-S", (x0, y0), (x1, y0), MASONRY if long_axis_x else STUD),
        Wall("W-E", (x1, y0), (x1, y1), STUD if long_axis_x else MASONRY),
        Wall("W-N", (x1, y1), (x0, y1), MASONRY if long_axis_x else STUD),
        Wall("W-W", (x0, y1), (x0, y0), STUD if long_axis_x else MASONRY),
        Wall("P-R1", (strip_x, y0), (strip_x, y1), RATED, rated=True),
    ]

    # -- doors. One at each end of the rated partition, one into the PDU
    #    gallery, and one at each cross-aisle head on the east wall.
    dw = 1800.0
    sc.doors = [
        Door("D-01", strip_x, y0 + 1500.0 + dw / 2.0, dw, "P-R1", egress=True),
        Door("D-02", strip_x, y1 - 1500.0 - dw / 2.0, dw, "P-R1", egress=True),
        Door("D-03", east_x, (y0 + y1) / 2.0, dw, "P-R1", egress=False),
        Door("D-04", x0, vest_y / 2.0 + y0 / 2.0, dw, "W-W", egress=True),
    ]
    if sc.cross_aisle_y:
        ca = (sc.cross_aisle_y[0] + sc.cross_aisle_y[1]) / 2.0
        sc.doors.append(Door("D-05", x1, ca, dw, "W-E", egress=True))


def _assert_invariants(sc: Scene) -> None:
    """Cheap, and they would all have been silent bugs.

    dc_model's own `build.self_check` refuses any element whose plan box leaves
    the footprint polygon; nothing here goes through that gate, so the
    equivalent checks are made here or not at all.
    """
    assert sc.width > 0 and sc.depth > 0, "degenerate footprint"
    assert sc.racks and sc.columns and sc.pdus, "hall has no anchors to place against"
    assert sc.tile_mm > 0 and sc.column_grid_mm > 0
    for r in sc.rooms:
        assert r.x0 < r.x1 and r.y0 < r.y1, f"empty room {r.tag}"
        assert sc.min_x - 1 <= r.x0 and r.x1 <= sc.max_x + 1, f"room {r.tag} outside"
    for w in sc.walls:
        assert w.length > 0, f"zero-length wall {w.tag}"
    for d in sc.doors:
        assert sc.inside(d.x, d.y, -1.0), f"door {d.tag} outside the footprint"
    assert sum(1 for w in sc.walls if w.rated) == 1, "exactly one rated partition"


def summary(sc: Scene) -> dict[str, Any]:
    return {"seed": sc.seed, "hall_mm": [sc.width, sc.depth],
            "racks": len(sc.racks), "crahs": len(sc.crahs), "pdus": len(sc.pdus),
            "columns": len(sc.columns), "rows": len(sc.rows),
            "walls": len(sc.walls), "doors": len(sc.doors),
            "rooms": len(sc.rooms), "damp_zones": len(sc.damp_zones),
            "column_grid_mm": sc.column_grid_mm,
            "raised_floor_mm": sc.raised_floor_mm,
            "clear_height_mm": sc.clear_height_mm,
            "cross_aisle": sc.cross_aisle_y}
