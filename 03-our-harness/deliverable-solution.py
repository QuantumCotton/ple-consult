#!/usr/bin/env python3
"""Meridian Data Center - Data Hall 1 (dc_model hall_seed000_d000).

STANDALONE: needs only ifcopenshell + the standard library (no workspace imports).
Coordinated IFC4 model: the fitted background rebuilt exactly as read from the
seven-sheet drawing set (read by the sheetkit METHOD; every number traced in
proof/READBOOK.md and state/QUESTIONS.md) plus three clash-free services.
Build: /usr/bin/python3 solution.py [out.ifc]   (default ./model.ifc next to this file)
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


TILE = 600
W, D = 27000, 21000

# ---------------- background literals (foundation, accepted & verified) --------
ROWS = {
    "A": (16200, "S"), "B": (14400, "N"), "C": (10800, "S"),
    "D": (9000, "N"), "E": (5400, "S"), "F": (3600, "N"),
}
SEQ = {
    "A": ["4C1","CU","3C1","N1","3C1","CU","CA","6C1","SP","CU","5C1"],
    "B": ["4C1","CU","5C1","2N1","CU","CA","7C1","SP","CU","5C1"],
    "C": ["3C1","CU","6C1","2-600","CU","CA","N1","4C1","CU","SP","C1","2-600","3C1"],
    "D": ["4C1","CU","3C1","2N1","2C1","CU","CA","7C1","SP","CU","5C1"],
    "E": ["4C1","CU","5C1","N1","C1","CU","CA","6C1","SP","CU","5C1"],
    "F": ["4C1","CU","5C1","2-600","CU","CA","2N1","5C1","SP","600","CU","4C1"],
}
EMPTY_SP = {"SP", "600", "2-600"}
CRAH_INROW_X = {
    "A": [4500, 9300, 15900], "B": [4500, 9300, 16500], "C": [3900, 9300, 14700],
    "D": [4500, 9300, 16500], "E": [4500, 9300, 15900], "F": [4500, 9300, 17100],
}
PDU = {
    "PDU-01": (21300, 16200, "S", "A"), "PDU-02": (21900, 14400, "N", "B"),
    "PDU-03": (21300, 10800, "S", "C"), "PDU-04": (21900, 9000, "N", "D"),
    "PDU-05": (21300, 5400, "S", "E"),  "PDU-06": (21900, 3600, "N", "F"),
}
CRAH_PERIM = [(1500, "CRAH-01"), (9900, "CRAH-02"), (19200, "CRAH-03"), (25500, "CRAH-04")]
COLUMNS = [
    (8400, 4200), (16800, 4200), (25200, 4200),
    (25200, 8400),
    (8400, 12600), (16800, 12600), (25200, 12600),
    (25200, 16800),
]
CEIL_HEADS = [(1500 + 3000 * i, 1500 + 3000 * j) for j in range(7) for i in range(9)]
INAISLE_HEADS = ([(2285 + 3000 * k, 12600) for k in range(8)] +
                 [(2285 + 3000 * k, 7200) for k in range(7)] + [(19275, 7200)])
AISLES = {"CAC-BC": 12600, "CAC-DE": 7200}


def row_bays(row):
    out = []
    x = 1800
    for term in SEQ[row]:
        if term == "CA":
            out.append((x, x + 1800, "EMPTY")); x += 1800
            continue
        if term in EMPTY_SP:
            for _ in range(2 if term == "2-600" else 1):
                out.append((x, x + TILE, "EMPTY")); x += TILE
            continue
        if term == "CU":
            n, kind = 1, "CU"
        elif term.endswith("C1") and term[0].isdigit():
            n, kind = int(term[0]), "C1"
        elif term.endswith("N1"):
            n, kind = (int(term[0]) if term[0].isdigit() else 1), "N1"
        elif term == "C1":
            n, kind = 1, "C1"
        else:
            raise ValueError(term)
        for _ in range(n):
            out.append((x, x + TILE, kind)); x += TILE
    return out


def relocate_head(cx, cy):
    for gx, gy in COLUMNS:
        if abs(cx - gx) <= 330 and abs(cy - gy) <= 330:
            sx = 1 if cx >= gx else -1
            sy = 1 if cy >= gy else -1
            return (gx + sx * 450, gy + sy * 450)
    return (cx, cy)


# ---------------- service routes (ruled tiers; corridors clash-verified) --------
BUS_Z, BUS_H = 2600, 147           # busway tier 2600..2747 (z = box base)
TRAY_Z, TRAY_H = -182, 127         # tray in plenum: -182..-55 (20 below panel)
PIPE_Z, PIPE_OD = 2757, 168.3      # CHW tier 2757..2925.3 (z = box base)
ROW_CENTRE = {"A": 16800, "B": 13800, "C": 11400, "D": 8400, "E": 6000, "F": 3000}
ROW_END = {"A": 19200, "B": 19800, "C": 19200, "D": 19800, "E": 19200, "F": 19800}
# CHW headers offset to the aisle side of each row (out of the PDU 110.26(E) zone
# and off the columns; every point of every row stays within 2190 <= 2500):
CHW_Y = {"A": 15600, "B": 15000, "C": 10200, "D": 9600, "E": 4800, "F": 4590}


def build(path):
    f = new_file("Meridian Data Center - Data Hall 1")
    storey_el = storey(f, building(f, site(f), "Data Hall 1"), "Finished Floor", 0)
    el = {}

    # ---- shell
    el["floor"] = element(f, "ACCESS-FLOOR-PANEL", "IfcSlab", "FLOOR",
                              W / 2, D / 2, -35, W, D, 35, storey_el=storey_el)
    pset(f, el["floor"], "Pset_DCM_AccessFloor", {"Thickness": 35, "Tile": 600,
                                                      "PlenumVoid": 865})
    el["slab"] = element(f, "STRUCTURAL-SLAB", "IfcSlab", "BASESLAB",
                             W / 2, D / 2, -900, W, D, 200, storey_el=storey_el)
    for name, cx, cy, dx, dy in [("WALL-S", W / 2 + 200, -100, W + 400, 200),
                                 ("WALL-N", W / 2 + 200, D + 100, W + 400, 200),
                                 ("WALL-W", -100, D / 2, 200, D),
                                 ("WALL-E", W + 100, D / 2, 200, D)]:
        el[name] = element(f, name, "IfcWall", "SOLIDWALL", cx, cy, 0, dx, dy, 3600,
                               storey_el=storey_el)

    # ---- columns
    for i, (cx, cy) in enumerate(COLUMNS, 1):
        nm = "COL-%02d" % i
        el[nm] = element(f, nm, "IfcColumn", "COLUMN", cx, cy, 0, 600, 600, 3600,
                             storey_el=storey_el)
        pset(f, el[nm], "Pset_DCM_Structure", {"GridX": cx, "GridY": cy})

    # ---- cabinets
    idx = {r: 0 for r in ROWS}
    for row in ROWS:
        front, face = ROWS[row]
        cy = front + 600 if face == "S" else front - 600
        for (x0, x1, kind) in row_bays(row):
            if kind in ("EMPTY", "CU"):
                continue
            idx[row] += 1
            nm = "RACK-%s%02d" % (row, idx[row])
            el[nm] = element(f, nm, "IfcFurniture", "USERDEFINED", (x0 + x1) / 2, cy,
                                 0, x1 - x0, 1200, 2000, storey_el=storey_el,
                                 object_type="Rack")
            pset(f, el[nm], "Pset_DCM_Rack", {"Row": row, "Width": x1 - x0,
                                                  "Depth": 1200, "Height": 2000,
                                                  "Facing": face, "RU": 42})

    # ---- in-row CRAH
    for row in ROWS:
        front, face = ROWS[row]
        cy = front + 600 if face == "S" else front - 600
        for k, cx in enumerate(CRAH_INROW_X[row], 1):
            nm = "CRAH-%s-%02d" % (row, k)
            el[nm] = element(f, nm, "IfcUnitaryEquipment", "USERDEFINED", cx, cy, 0,
                                 600, 1200, 2000, storey_el=storey_el, object_type="CRAH-InRow")
            pset(f, el[nm], "Pset_DCM_CRAH", {"Row": row, "Facing": face,
                                                  "Placement": "IN-ROW", "Capacity": 50})

    # ---- PDUs
    for name, (cx, front, face, row) in PDU.items():
        cy = front + 406.5 if face == "S" else front - 406.5
        el[name] = element(f, name, "IfcElectricDistributionBoard", "SWITCHBOARD",
                               cx, cy, 0, 762, 813, 1959, storey_el=storey_el)
        pset(f, el[name], "Pset_DCM_PDU", {"ServesRow": row, "Rating": "225KVA",
                                               "Facing": face, "FrontY": front})

    # ---- perimeter CRAH
    for cx, tag in CRAH_PERIM:
        el[tag] = element(f, tag, "IfcUnitaryEquipment", "USERDEFINED",
                              cx, 1050, 0, 1200, 900, 2000, storey_el=storey_el,
                              object_type="CRAH-Perimeter")
        pset(f, el[tag], "Pset_DCM_CRAH", {"Placement": "PERIMETER", "Facing": "NORTH",
                                               "Capacity": 100, "Service": "DN100"})

    # ---- containment (roof panels skip a collar at piercing columns)
    for tag, cy in AISLES.items():
        pierces = sorted([cx for cx, cyy in COLUMNS if abs(cyy - cy) <= 700])
        k = 1
        for (x0, x1) in [(0, 9600), (11400, 27000)]:
            cur = x0
            for pcx in [p for p in pierces if x0 + 350 < p < x1 - 350]:
                if pcx - 350 > cur:
                    nm = "%s-ROOF-%d" % (tag, k); k += 1
                    el[nm] = element(f, nm, "IfcRoof", "FLAT_ROOF",
                                         (cur + pcx - 350) / 2, cy, 2000,
                                         (pcx - 350) - cur, 1400, 55.5, storey_el=storey_el)
                    pset(f, el[nm], "Pset_DCM_Containment",
                             {"Aisle": tag, "Width": 1400, "Underside": 2000})
                cur = pcx + 350
            if x1 > cur:
                nm = "%s-ROOF-%d" % (tag, k); k += 1
                el[nm] = element(f, nm, "IfcRoof", "FLAT_ROOF", (cur + x1) / 2, cy,
                                     2000, x1 - cur, 1400, 55.5, storey_el=storey_el)
                pset(f, el[nm], "Pset_DCM_Containment",
                         {"Aisle": tag, "Width": 1400, "Underside": 2000})
        for part, cx in enumerate([10050, 10950], 1):
            nm = "%s-DOOR-%d" % (tag, part)
            el[nm] = element(f, nm, "IfcDoor", "DOOR", cx, cy, 0, 60, 1400, 2555.5,
                                 storey_el=storey_el)

    # ---- sprinklers
    for i, (cx0, cy0) in enumerate(CEIL_HEADS, 1):
        cx, cy = relocate_head(cx0, cy0)
        nm = "HEAD-C%02d" % i
        el[nm] = element(f, nm, "IfcBuildingElementProxy", None, cx, cy, 3400,
                             60, 60, 160, storey_el=storey_el, object_type="Sprinkler")
        pset(f, el[nm], "Pset_DCM_Sprinkler", {"Kind": "CEILING", "DeflectorZ": 3490})
    for i, (cx0, cy0) in enumerate(INAISLE_HEADS, 1):
        cx, cy = relocate_head(cx0, cy0)
        nm = "HEAD-A%02d" % i
        el[nm] = element(f, nm, "IfcBuildingElementProxy", None, cx, cy, 1830,
                             60, 60, 160, storey_el=storey_el, object_type="Sprinkler")
        pset(f, el[nm], "Pset_DCM_Sprinkler", {"Kind": "IN-AISLE", "DeflectorZ": 1890})

    # ================= SERVICES =================
    # BUSWAY (BW-1 128x147), overhead tier centre 2673.5
    z = BUS_Z
    run(f, "BUS-MAIN", "IfcCableCarrierSegment", (1050, 150, z), (1050, 16800, z),
            128, BUS_H, storey_el=storey_el)
    for r in ROWS:
        y = ROW_CENTRE[r]
        xe = ROW_END[r]
        run(f, "BUS-STUB-%s" % r, "IfcCableCarrierSegment", (1114, y, z), (1800, y, z),
                128, BUS_H, storey_el=storey_el)
        run(f, "BUS-HDR-%s" % r, "IfcCableCarrierSegment", (1800, y, z), (xe, y, z),
                128, BUS_H, storey_el=storey_el)

    # CABLE TRAY (CT-1 683x127), plenum tier centre -118.5
    z = TRAY_Z
    run(f, "TRAY-MAIN", "IfcCableCarrierSegment", (1050, 150, z), (1050, 16800, z),
            683, TRAY_H, storey_el=storey_el)
    for r in ROWS:
        y = ROW_CENTRE[r]
        xe = ROW_END[r]
        run(f, "TRAY-STUB-%s" % r, "IfcCableCarrierSegment", (1391.5, y, z), (1800, y, z),
                683, TRAY_H, storey_el=storey_el)
        run(f, "TRAY-HDR-%s" % r, "IfcCableCarrierSegment", (1800, y, z), (xe, y, z),
                683, TRAY_H, storey_el=storey_el)

    # CHW (DN100 OD168.3 incl. 25 insulation), overhead tier centre 2841.15;
    # supply at x950, return at x1150; gallery header reaches all 4 perimeter CRAHs.
    z = PIPE_Z
    CHW_RET_DY = 450   # return header 450 north of supply header / below-floor sub-tier
    for tag, xmain, xedge, zbase in (("SUP", 907, 991, z), ("RET", 1480, 1564.2, -450)):
        run(f, "CHW-%s-MAIN" % tag, "IfcPipeSegment",
                (xmain, 150, zbase), (xmain, 16800, zbase), PIPE_OD, PIPE_OD,
                storey_el=storey_el, predefined="USERDEFINED",
                object_type="ChilledWater")
        gy = 1050 if tag == "SUP" else 850
        zg = z if tag == "SUP" else -450
        xg = 26100 if tag == "SUP" else 25800
        gx0 = 991 if tag == "SUP" else 1564.2
        run(f, "CHW-%s-GALHDR" % tag, "IfcPipeSegment",
                (gx0, gy, zg), (xg, gy, zg), PIPE_OD, PIPE_OD,
                storey_el=storey_el, predefined="USERDEFINED",
                object_type="ChilledWater")
        for r in ROWS:
            y = CHW_Y[r] + (CHW_RET_DY if tag == "RET" else 0)
            ze = zg if tag == "RET" else z
            xe = ROW_END[r]
            run(f, "CHW-%s-STUB-%s" % (tag, r), "IfcPipeSegment",
                    (xedge, y, ze), (1800, y, ze), PIPE_OD, PIPE_OD,
                    storey_el=storey_el, predefined="USERDEFINED",
                    object_type="ChilledWater")
            run(f, "CHW-%s-HDR-%s" % (tag, r), "IfcPipeSegment",
                    (1800, y, ze), (xe, y, ze), PIPE_OD, PIPE_OD,
                    storey_el=storey_el, predefined="USERDEFINED",
                    object_type="ChilledWater")

    write(f, path)
    return path




if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "model.ifc")
    p = build(out)
    print("wrote", p)
