#!/usr/bin/env python3
"""FOUNDATION - the fitted background of Data Hall 1, exactly as read.

STANDALONE: needs only ifcopenshell + the standard library (no workspace imports).
Every number traces to proof/READBOOK.md / state/QUESTIONS.md (region ids in
the ledger). Origin: SW inside corner of the hall, +x east, +y north, z from
FF (+0 = top of access-floor panel). Units: project millimetres.
Writes one IFC4 file: argv[1] (default /tmp/foundation.ifc).
"""
# ---- standalone IFC4 helpers (inlined from the proved toolbox; ifcopenshell only) ----
import os
import sys

import math


def new_file(project_name="Model"):
    import ifcopenshell
    f = ifcopenshell.file(schema="IFC4")
    length = f.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="MILLI", Name="METRE")
    area = f.create_entity("IfcSIUnit", UnitType="AREAUNIT", Name="SQUARE_METRE")
    vol = f.create_entity("IfcSIUnit", UnitType="VOLUMEUNIT", Name="CUBIC_METRE")
    units = f.create_entity("IfcUnitAssignment", Units=[length, area, vol])
    ctx = f.create_entity("IfcGeometricRepresentationContext", ContextType="Model",
                          CoordinateSpaceDimension=3, Precision=1.0e-5,
                          WorldCoordinateSystem=f.create_entity("IfcAxis2Placement3D",
                              Location=f.create_entity("IfcCartesianPoint", Coordinates=[0.0, 0.0, 0.0]),
                              Axis=None, RefDirection=None),
                          TrueNorth=None)
    # IFC4 (not IFC4x3): the attribute is RepresentationContexts.
    f.create_entity("IfcProject", GlobalId=guid("project"), Name=project_name, OwnerHistory=None,
                    UnitsInContext=units, RepresentationContexts=[ctx], Phase=None)
    return f


def guid(name):
    """Deterministic IFC GlobalId: EXACTLY 22 chars from the IFC base-64
    alphabet. ifcopenshell's own compressor guarantees length and alphabet;
    md5(name) supplies the 128 bits deterministically."""
    import hashlib
    import uuid
    import ifcopenshell.guid as _guid
    return _guid.compress(str(uuid.UUID(bytes=hashlib.md5(("ifc:" + name).encode()).digest(), version=4)))


def _context(f):
    return f.by_type("IfcGeometricRepresentationContext")[0]


def _place(f, x_mm, y_mm, z_mm, rot_deg, relative_to=None):
    """Local placement. Input mm; written in metres."""
    a = math.radians(rot_deg)
    ax = f.create_entity("IfcAxis2Placement3D",
                         Location=f.create_entity("IfcCartesianPoint",
                                                  Coordinates=[float(x_mm), float(y_mm), float(z_mm)]),
                         Axis=f.create_entity("IfcDirection", DirectionRatios=[0.0, 0.0, 1.0]),
                         RefDirection=f.create_entity("IfcDirection", DirectionRatios=[math.cos(a), math.sin(a), 0.0]))
    return f.create_entity("IfcLocalPlacement", PlacementRelTo=relative_to, RelativePlacement=ax)


def site(f, name="Site"):
    """The site aggregates under the project (the schema requires that link)."""
    s = f.create_entity("IfcSite", GlobalId=guid("site"), Name=name, OwnerHistory=None,
                        ObjectPlacement=_place(f, 0, 0, 0, 0), CompositionType="ELEMENT")
    f.create_entity("IfcRelAggregates", GlobalId=guid("agg-project"), OwnerHistory=None,
                    RelatingObject=f.by_type("IfcProject")[0], RelatedObjects=[s])
    return s


def building(f, site_el, name="Building"):
    b = f.create_entity("IfcBuilding", GlobalId=guid("building"), Name=name, OwnerHistory=None,
                        ObjectPlacement=_place(f, 0, 0, 0, 0, site_el.ObjectPlacement), CompositionType="ELEMENT")
    f.create_entity("IfcRelAggregates", GlobalId=guid("agg-site"), OwnerHistory=None,
                    RelatingObject=site_el, RelatedObjects=[b])
    return b


def storey(f, building_el, name="Storey", elevation_mm=0.0):
    s = f.create_entity("IfcBuildingStorey", GlobalId=guid("storey"), Name=name, OwnerHistory=None,
                        ObjectPlacement=_place(f, 0, 0, elevation_mm, 0, building_el.ObjectPlacement),
                        CompositionType="ELEMENT", Elevation=float(elevation_mm))
    f.create_entity("IfcRelAggregates", GlobalId=guid("agg-building"), OwnerHistory=None,
                    RelatingObject=building_el, RelatedObjects=[s])
    return s


def _shape(f, dx_mm, dy_mm, dz_mm, z_offset_mm=0.0):
    """An extruded rectangle in METRES: base at local z = z_offset, centred on
    local x/y. One shape behind every element."""
    hx, hy = dx_mm / 2.0, dy_mm / 2.0                # half sizes in project mm
    pts = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy), (-hx, -hy)]
    poly = f.create_entity("IfcPolyline", Points=[f.create_entity("IfcCartesianPoint", Coordinates=[float(x), float(y)]) for x, y in pts])
    profile = f.create_entity("IfcArbitraryClosedProfileDef", ProfileType="AREA", ProfileName="rect", OuterCurve=poly)
    pos = f.create_entity("IfcAxis2Placement3D",
                          Location=f.create_entity("IfcCartesianPoint", Coordinates=[0.0, 0.0, float(z_offset_mm)]),
                          Axis=f.create_entity("IfcDirection", DirectionRatios=[0.0, 0.0, 1.0]),
                          RefDirection=f.create_entity("IfcDirection", DirectionRatios=[1.0, 0.0, 0.0]))
    direction = f.create_entity("IfcDirection", DirectionRatios=[0.0, 0.0, 1.0])
    solid = f.create_entity("IfcExtrudedAreaSolid", SweptArea=profile, Position=pos,
                            ExtrudedDirection=direction, Depth=float(dz_mm))
    shape = f.create_entity("IfcShapeRepresentation", ContextOfItems=_context(f),
                            RepresentationIdentifier="Body", RepresentationType="SweptSolid", Items=[solid])
    return f.create_entity("IfcProductDefinitionShape", Representations=[shape])


def element(f, name, cls, predefined, x_mm, y_mm, z_mm, dx, dy, dz, rot_deg=0.0,
            storey_el=None, object_type=None, tag=None, base_at_z=True):
    """A rectangular element. (x, y, z) is the placement origin in mm.
    With base_at_z the box sits ON z and is centred on (x, y).
    rot_deg turns it about its own centre. cls = IFC class name;
    predefined = its PredefinedType, or None when the class has none."""
    kwargs = dict(GlobalId=guid(name), OwnerHistory=None, Name=name,
                  ObjectPlacement=_place(f, x_mm, y_mm, z_mm, rot_deg,
                                         storey_el.ObjectPlacement if storey_el is not None else None),
                  Representation=_shape(f, dx, dy, dz, 0.0 if base_at_z else -dz / 2.0),
                  ObjectType=object_type, Tag=tag)
    if predefined is not None:
        kwargs["PredefinedType"] = predefined
    el = f.create_entity(cls, **kwargs)
    if storey_el is not None:
        f.create_entity("IfcRelContainedInSpatialStructure", GlobalId=guid("contain-" + name),
                        OwnerHistory=None, RelatedElements=[el], RelatingStructure=storey_el)
    return el


def run(f, name, cls, p0_mm, p1_mm, width_mm, height_mm, storey_el=None,
        predefined=None, object_type=None, tag=None, base_at_z=True):
    """A straight axis-aligned run from p0 to p1 (mm). width is across the run,
    height is vertical, z is taken from p0. Each direction change is a NEW run."""
    x0, y0, z0 = p0_mm
    x1, y1, _ = p1_mm
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-6:
        raise ValueError("run %s has zero length" % name)
    angle = math.degrees(math.atan2(dy, dx))
    return element(f, name, cls, predefined, (x0 + x1) / 2.0, (y0 + y1) / 2.0, z0,
                   length, width_mm, height_mm, rot_deg=angle, storey_el=storey_el,
                   object_type=object_type, tag=tag, base_at_z=base_at_z)


def _value(f, v):
    if isinstance(v, bool):
        return f.create_entity("IfcBoolean", v)
    if isinstance(v, int):
        return f.create_entity("IfcInteger", v)
    if isinstance(v, float):
        return f.create_entity("IfcReal", v)
    return f.create_entity("IfcLabel", str(v))


def pset(f, element_el, name, props):
    """Attach a property set: {"Key": value}. A name must be unique per element."""
    if not props:
        return None
    vals = [f.create_entity("IfcPropertySingleValue", Name=k, NominalValue=_value(f, v),
                            Description=None) for k, v in props.items()]
    ps = f.create_entity("IfcPropertySet", GlobalId=guid("ps-%s-%s" % (name, element_el.Name)),
                         OwnerHistory=None, Name=name, HasProperties=vals)
    f.create_entity("IfcRelDefinesByProperties", GlobalId=guid("rd-%s-%s" % (name, element_el.Name)),
                    OwnerHistory=None, RelatedObjects=[element_el], RelatingPropertyDefinition=ps)
    return ps


def validate(f):
    """express-rules validation. Raises ValueError listing every error.
    Proven to FAIL a model with a duplicate property-set name on one element."""
    import logging
    import ifcopenshell.validate
    logger = logging.getLogger("ifc-validate")
    logger.setLevel(logging.DEBUG)
    errors = []

    class Catch(logging.Handler):
        def emit(self, record):
            errors.append(record.getMessage())

    logger.addHandler(Catch())
    ifcopenshell.validate.validate(f, logger, express_rules=True)
    if errors:
        raise ValueError("IFC validation failed:\n  " + "\n  ".join(errors[:40]))
    return True


def write(f, path, check=True):
    if check:
        validate(f)
    f.write(path)
    return path


TILE = 600          # A-101 note 3
W, D = 27000, 21000 # A-101 chains (top 27000, right 8400+8400+4200)

# ---- rows (A-601 R2 + A-101 bands; fronts per facing; band = front + 1200 behind)
ROWS = {
    # name: (front_y, facing('S'=front on south edge), first_x, bay list (600 tiles),
    #        special bay maps)
    "A": (16200, "S", 1800, [4, 1, 3, 1, 3, 1, 3, 6, 1, 1, 5]),
    "B": (14400, "N", 1800, [4, 1, 5, 2, 1, 3, 7, 1, 1, 5]),
    "C": (10800, "S", 1800, [3, 1, 6, 2, 1, 3, 1, 4, 1, 1, 1, 2, 3]),
    "D": (9000,  "N", 1800, [4, 1, 3, 2, 2, 1, 3, 7, 1, 1, 5]),
    "E": (5400,  "S", 1800, [4, 1, 5, 1, 1, 1, 3, 6, 1, 1, 5]),
    "F": (3600,  "N", 1800, [4, 1, 5, 2, 1, 3, 2, 5, 1, 1, 1, 4]),
}
CA_X0, CA_X1 = 9600, 11400     # cross aisle in every row (note 5: east edge common)
EMPTY_SP = {"SP", "600", "2-600"}

# bay kinds per row, expanded from A-601 R2 bay sequences
SEQ = {
    "A": ["4C1","CU","3C1","N1","3C1","CU","CA","6C1","SP","CU","5C1"],
    "B": ["4C1","CU","5C1","2N1","CU","CA","7C1","SP","CU","5C1"],
    "C": ["3C1","CU","6C1","2-600","CU","CA","N1","4C1","CU","SP","C1","2-600","3C1"],
    "D": ["4C1","CU","3C1","2N1","2C1","CU","CA","7C1","SP","CU","5C1"],
    "E": ["4C1","CU","5C1","N1","C1","CU","CA","6C1","SP","CU","5C1"],
    "F": ["4C1","CU","5C1","2-600","CU","CA","2N1","5C1","SP","600","CU","4C1"],
}

def row_bays(row):
    """-> [(x0, x1, kind)] for one row, kind in {C1,N1,CU,EMPTY}."""
    out = []
    x = ROWS[row][2]
    for term in SEQ[row]:
        if term == "CA":
            w = 3 * TILE
            out.append((x, x + w, "EMPTY"))
            x += w
            continue
        if term in EMPTY_SP:
            n = 2 if term == "2-600" else 1
            for _ in range(n):
                out.append((x, x + TILE, "EMPTY"))
                x += TILE
            continue
        if term == "CU":
            n = 1
        elif term.endswith("C1") and term[0].isdigit():
            n = int(term[0])
        elif term in ("N1", "2N1"):
            n = int(term[0]) if term[0].isdigit() else 1
        elif term == "C1":
            n = 1
        else:
            raise ValueError(term)
        for i in range(n):
            kind = "CU" if term == "CU" else ("N1" if term.endswith("N1") else "C1")
            out.append((x, x + TILE, kind))   # N1 occupies a 600 tile (see ledger)
            x += TILE
    return out

CRAH_INROW_X = {
    "A": [4500, 9300, 15900], "B": [4500, 9300, 16500], "C": [3900, 9300, 14700],
    "D": [4500, 9300, 16500], "E": [4500, 9300, 15900], "F": [4500, 9300, 17100],
}

PDU = {  # A-601 R4 (x centre from AJ/AK col; y front flush with row front)
    "PDU-01": (21300, 16200, "S", "A"), "PDU-02": (21900, 14400, "N", "B"),
    "PDU-03": (21300, 10800, "S", "C"), "PDU-04": (21900, 9000, "N", "D"),
    "PDU-05": (21300, 5400, "S", "E"),  "PDU-06": (21900, 3600, "N", "F"),
}

CRAH_PERIM = [(1500, "CRAH-01"), (9900, "CRAH-02"), (19200, "CRAH-03"), (25500, "CRAH-04")]
# Structural grid: X {8400,16800,25200} (A-101 top chain, printed 8400/8400/8400),
# Y {4200,8400,12600,16800} (A-101 right chain decoded 4200/8400/12600/4200, overhanging).
# Column SYMBOLS are drawn on NO sheet; where an intersection falls inside a drawn
# unbroken cabinet band (y8400 in row D, y16800 in row A, x8400/x16800 only), the drawn
# cabinets win and NO column is placed there (see ledger). 8 columns total:
COLUMNS = [
    (8400, 4200), (16800, 4200), (25200, 4200),          # hot aisle F-E
    (25200, 8400),                                       # row D band (east of rows)
    (8400, 12600), (16800, 12600), (25200, 12600),       # cold aisle B-C
    (25200, 16800),                                      # row A band (east of rows)
]

CEIL_HEADS = [(1500 + 3000 * i, 1500 + 3000 * j) for j in range(7) for i in range(9)]
INAISLE_HEADS = ([(2285 + 3000 * k, 12600) for k in range(8)] +
                 [(2285 + 3000 * k, 7200) for k in range(7)] + [(19275, 7200)])

AISLES = {"CAC-BC": 12600, "CAC-DE": 7200}   # centres; roof w 1400, z 2000..2055.5


def build(f, storey):
    """Place the whole background; return name->element."""
    el = {}

    # floor panel + slab
    el["floor"] = element(f, "ACCESS-FLOOR-PANEL", "IfcSlab", "FLOOR",
                              W / 2, D / 2, -35, W, D, 35, storey_el=storey)
    pset(f, el["floor"], "Pset_DCM_AccessFloor", {"Thickness": 35, "Tile": 600,
                                                      "PlenumVoid": 865})
    # slab: a 200mm structural band only (top at -900); the rest of the -900..-35
    # zone is the usable plenum void (A-602 R4: slab top -900, panel 35, void 865).
    el["slab"] = element(f, "STRUCTURAL-SLAB", "IfcSlab", "BASESLAB",
                             W / 2, D / 2, -900, W, D, 200, storey_el=storey)

    # walls (200 thk, z 0..3600) - four strips
    walls = [("WALL-S", W / 2 + 200, -100, W + 400, 200),
             ("WALL-N", W / 2 + 200, D + 100, W + 400, 200),
             ("WALL-W", -100, D / 2, 200, D),
             ("WALL-E", W + 100, D / 2, 200, D)]
    for name, cx, cy, dx, dy in walls:
        el[name] = element(f, name, "IfcWall", "SOLIDWALL", cx, cy, 0, dx, dy, 3600,
                               storey_el=storey)

    # columns
    n = 1
    for cx, cy in COLUMNS:
        nm = "COL-%02d" % n
        el[nm] = element(f, nm, "IfcColumn", "COLUMN", cx, cy, 0, 600, 600, 3600,
                             storey_el=storey)
        pset(f, el[nm], "Pset_DCM_Structure", {"GridX": cx, "GridY": cy})
        n += 1

    # cabinets
    idx = {"A": 0, "B": 0, "C": 0, "D": 0, "E": 0, "F": 0}
    for row in "ABCDEF":
        front, face = ROWS[row][0], ROWS[row][1]
        depth = 1200
        for (x0, x1, kind) in row_bays(row):
            if kind == "EMPTY":
                continue
            w = x1 - x0
            cx = (x0 + x1) / 2
            cy = front + depth / 2 if face == "S" else front - depth / 2
            if kind == "CU":
                continue  # placed separately below with CRAH tags
            idx[row] += 1
            nm = "RACK-%s%02d" % (row, idx[row])
            cls = "IfcFurniture"
            el[nm] = element(f, nm, cls, "USERDEFINED", cx, cy, 0, w, depth, 2000,
                                 storey_el=storey, object_type="Rack")
            pset(f, el[nm], "Pset_DCM_Rack", {
                "Row": row, "Width": w, "Depth": depth, "Height": 2000,
                "Facing": face, "RU": 42, "TileStart": x0 // TILE})

    # in-row CRAH at CU bays (by x-centre lists)
    for row in "ABCDEF":
        front, face = ROWS[row][0], ROWS[row][1]
        cy = front + 600 if face == "S" else front - 600
        for k, cx in enumerate(CRAH_INROW_X[row], start=1):
            nm = "CRAH-%s-%02d" % (row, k)
            el[nm] = element(f, nm, "IfcUnitaryEquipment", "USERDEFINED",
                                 cx, cy, 0, 600, 1200, 2000, storey_el=storey,
                                 object_type="CRAH-InRow")
            pset(f, el[nm], "Pset_DCM_CRAH", {"Row": row, "Facing": face,
                                                  "Placement": "IN-ROW", "Capacity": 50})

    # PDUs (front flush with row front)
    for name, (cx, front, face, row) in PDU.items():
        depth = 813
        cy = front + depth / 2 if face == "S" else front - depth / 2
        el[name] = element(f, name, "IfcElectricDistributionBoard", "SWITCHBOARD",
                               cx, cy, 0, 762, depth, 1959, storey_el=storey)
        pset(f, el[name], "Pset_DCM_PDU", {"ServesRow": row, "Rating": "225KVA",
                                               "Facing": face, "FrontY": front})

    # perimeter CRAHs (fronts north, y 600..1500)
    for cx, tag in CRAH_PERIM:
        el[tag] = element(f, tag, "IfcUnitaryEquipment", "USERDEFINED",
                              cx, 1050, 0, 1200, 900, 2000, storey_el=storey,
                              object_type="CRAH-Perimeter")
        pset(f, el[tag], "Pset_DCM_CRAH", {"Placement": "PERIMETER", "Facing": "NORTH",
                                               "Capacity": 100, "Service": "DN100"})

    # containment roofs + doors. Roof panels skip a 700x700 collar at any column
    # standing in the aisle (columns pierce the roof; collar keeps solids disjoint).
    for tag, cy in AISLES.items():
        y0, y1 = cy - 700, cy + 700
        pierces = sorted([cx for cx, cyy in COLUMNS if abs(cyy - cy) <= 700])
        spans = [(0, 9600), (11400, 27000)]
        k = 1
        for (x0, x1) in spans:
            cuts = [p for p in pierces if x0 + 350 < p < x1 - 350]
            cur = x0
            for pcx in cuts:
                if pcx - 350 > cur:
                    nm = "%s-ROOF-%d" % (tag, k); k += 1
                    el[nm] = element(f, nm, "IfcRoof", "FLAT_ROOF", (cur + pcx - 350) / 2,
                                         cy, 2000, (pcx - 350) - cur, 1400, 55.5, storey_el=storey)
                    pset(f, el[nm], "Pset_DCM_Containment", {"Aisle": tag, "Width": 1400,
                                                                 "Underside": 2000})
                cur = pcx + 350
            if x1 > cur:
                nm = "%s-ROOF-%d" % (tag, k); k += 1
                el[nm] = element(f, nm, "IfcRoof", "FLAT_ROOF", (cur + x1) / 2, cy, 2000,
                                     x1 - cur, 1400, 55.5, storey_el=storey)
                pset(f, el[nm], "Pset_DCM_Containment", {"Aisle": tag, "Width": 1400,
                                                             "Underside": 2000})
        for part, cx in enumerate([10050, 10950], start=1):
            nm = "%s-DOOR-%d" % (tag, part)
            el[nm] = element(f, nm, "IfcDoor", "DOOR", cx, cy, 0, 60, 1400, 2555.5,
                                 storey_el=storey)

    # sprinkler heads (relocate off column solids per F-101 note 3 clause)
    col_set = set(COLUMNS)
    def _relocate(cx, cy):
        for gx, gy in COLUMNS:
            if abs(cx - gx) <= 330 and abs(cy - gy) <= 330:
                sx = 1 if cx >= gx else -1
                sy = 1 if cy >= gy else -1
                return (gx + sx * 450, gy + sy * 450)  # push outside the column square
        return (cx, cy)
    def _relocate_x(cx, cy):
        for gx, gy in COLUMNS:
            if abs(cx - gx) <= 300 and abs(cy - gy) <= 300:
                return (cx - 450, cy)   # slide west off the column
        return (cx, cy)
    for i, (cx0, cy0) in enumerate(CEIL_HEADS, start=1):
        cx, cy = _relocate(cx0, cy0)
        nm = "HEAD-C%02d" % i
        el[nm] = element(f, nm, "IfcBuildingElementProxy", None, cx, cy, 3400,
                             60, 60, 160, storey_el=storey, object_type="Sprinkler")
        pset(f, el[nm], "Pset_DCM_Sprinkler", {"Kind": "CEILING", "DeflectorZ": 3490})
    for i, (cx0, cy0) in enumerate(INAISLE_HEADS, start=1):
        cx, cy = _relocate_x(cx0, cy0)
        nm = "HEAD-A%02d" % i
        el[nm] = element(f, nm, "IfcBuildingElementProxy", None, cx, cy, 1830,
                             60, 60, 160, storey_el=storey, object_type="Sprinkler")
        pset(f, el[nm], "Pset_DCM_Sprinkler", {"Kind": "IN-AISLE", "DeflectorZ": 1890})

    return el




if __name__ == "__main__":
    import os
    f = new_file("foundation-check")
    st = storey(f, building(f, site(f), "S"), "L0")
    els = build(f, st)
    racks = [k for k in els if k.startswith("RACK")]
    print("elements:", len(els), "racks:", len(racks))
    out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/foundation.ifc"
    write(f, out)
    print("wrote", out)
    print("wrote /tmp/foundation.ifc")
