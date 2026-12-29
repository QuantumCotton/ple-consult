"""Grader for ct_heat_rejection_v2.

score_item = 0.30 p^2 + 0.45 G O + 0.25 A O   per plant in the graded split; task score = mean over plants.
(O counts only when every graded plant passes
all of its hard families, the package gate in grade().)
The objective is life-cycle net savings under 10 CFR 436 Subpart A (EC-01): O = clip(NS / NS_ref, 0, 1) with
NS = LCC(basic design) - LCC(design) and NS_ref the net savings of the best compliant design known for the plant
(grading/data/reference.json "ns_ref").  The certified
bound NS* = LCC(basic design) - LCC_lb stays in bound.json as
the certificate that NS_ref is close to the optimum (NS_ref <= NS*); it does not scale O, because it is set
by designs that fail a family, so no compliant design could reach O = 1.  The objective is also a hard family, H14: DC-02 4
requires the highest net savings, so a plant more than NS_TOL short of NS_ref fails the gate (28 families).  The grader recomputes the whole operating year from the
design scheduled on the submitted DXF with its own forward model (`ctphys`) and prices it with its own
economics (`econ`), never from the solver's numbers; the solver's numbers are checked for consistency by the
reporting families (S14, S16, S22, S26, S27).

All expectations come from grading/data/*.json (generated from the shipped corpus), never from the submission.
"""
from __future__ import annotations

import io
import json
import math
import re
import zipfile
from pathlib import Path

import ctphys as C
import econ as E
import schema as SC
from register_check import parse_register as parse_register_rows, score_register

HERE = Path(__file__).resolve().parent
GD = HERE.parent / "data"

# S15 is HARD.  DC-02 6.1 ("The number of cells MUST be a whole multiple of the
# number of chillers served") and PBS-P100 5.3.2.3 (matching cells, equalising lines) state it as a requirement,
# and the S15 name is kept so that the
# register map and the notes still refer to it.
HARD = ["H01_design_wetbulb", "H02_design_capability", "H03_model_envelope", "H04_flow_limits",
        "H05_redundancy", "H06_max_cycles", "H07_water_allocation", "H08_electrical_cap",
        "H09_fan_power", "H10_siting", "H11_structural", "H12_setpoint_floor", "H13_motor_efficiency",
        "S15_cell_matching", "H14_net_savings"]
SOFT = ["S14_calculation_report", "S16_water_balance", "S17_drift",
        "S18_materials", "S19_blowdown_controls", "S20_freeze_basis", "S21_sound",
        "S22_deliverable_format", "S23_register", "S24_design_basis", "S25_conflict_resolution",
        "S26_lcc_basis", "S27_lcc_report"]
FAMILIES = HARD + SOFT
# H06: a two-decimal rounding allowance only.

# Disclosed in the instruction.
COC_TOL = 0.01
# H14: a plant's net savings may fall short of the best compliant design known by
# at most this fraction.  Disclosed in the instruction.
NS_TOL = 0.01                           
# Score weights (a perfect plant scores 1.0)
W_P, W_G, W_A = 0.30, 0.45, 0.25
REGISTER_RECALL_FLOOR = 0.70            # disclosed in the instruction
OFFDESIGN_MIN_ROWS = 40                 # disclosed in the instruction
GOV_TIE = 0.004                         # DC-02 9: margins within this of the smallest are a tie
GOV_MARGIN_TOL = 0.004                  # DC-02 9: stated margin within this of the margin computed
                                        # from the workbook's own admitted quantities

CELL_KEYS = ["MODEL", "GPM", "FANHP", "MOTOREFF", "MOTORPOLES", "MOTORENCL", "ELIMINATOR", "DRIFT",
             "MATERIAL", "OPWEIGHT", "SOUNDLW"]
PLANT_KEYS = ["CELLS", "GPMTOTAL", "WBDESIGN", "CWSDESIGN", "RANGEDESIGN", "APPROACHDESIGN", "CWSMIN",
              "CWSOFFSET", "COC", "BASINCLR", "EVAPMETHOD", "BASINHEATER", "BLOWDOWNCTRL", "EQUALIZING"]
OFFDESIGN_COLS = ["wetbulb_f", "drybulb_f", "hours", "load_tons", "chillerson", "cellson", "cwflow_gpm",
                  "airflowratio", "fanplr", "range_f", "cws_f", "cwr_f", "chillerkw", "fankw", "pumpkw",
                  "totalkw", "makeup_gpm"]
DESIGNPOINT_KEYS = ["designwetbulb_f", "designload_tons", "heatrejection_btuh", "cwflow_gpm", "range_f",
                    "approach_f", "cws_f", "cwr_f", "waterflowratio", "cellsinservice",
                    "redundancywetbulb_f", "redundancycapacity_tons", "drybulb996_f"]
WATER_KEYS = ["evaporationmethod", "annualevaporation_kgal", "annualdrift_kgal", "annualblowdown_kgal",
              "annualmakeup_kgal", "peakdaymakeup_gal", "cyclesofconcentration", "maxallowablecoc",
              "scalingindexatcwr"]
LCC_KEYS = ["discountrate", "studyperiod_yr", "constructionperiod_yr", "upvstarelectricity", "upvstarwater",
            "upvnonfuel", "investment_usd", "annualenergycost_usd", "annualwatercost_usd", "annualomcost_usd",
            "pvenergy_usd", "pvwater_usd", "pvom_usd", "pvreplacement_usd", "pvsalvage_usd", "lcc_usd",
            "basicdesignlcc_usd", "netsavings_usd"]
ENERGY_KEYS = ["annualchillerenergy_kwh", "annualfanenergy_kwh", "annualpumpenergy_kwh",
               "annualplantenergy_kwh", "peakcoincidentdemand_kw", "mccsparecapacity_kw"]


def load_truth():
    inst = json.loads((GD / "instance.json").read_text())
    bound = json.loads((GD / "bound.json").read_text())
    # the net savings of the best compliant design known per plant, the
    # scale of O (reference.json, written with the reference design; bound.json is still a
    # valid certificate)
    ref = json.loads((GD / "reference.json").read_text())
    for pid in bound:
        if pid in ref:
            bound[pid]["ns_ref"] = ref[pid]["ns_ref"]
    return inst, bound


# ------------------------------------------------------------------------------------------ parsing
def _key(v) -> str:
    return str(v if v is not None else "").replace("\u00a0", " ").strip().lower()


def _num(v, default=None):
    try:
        if v is None or (isinstance(v, str) and not v.strip()):
            return default
        x = float(str(v).replace(",", "").replace("$", "").replace("%", "").strip())
        if math.isnan(x) or math.isinf(x):
            return default
        return x
    except (TypeError, ValueError):
        return default


def _is_rectangle(pts: list) -> bool:
    """Four distinct corners forming an axis-aligned rectangle (a closing repeat of the first is fine)."""
    q = list(pts)
    if len(q) == 5 and abs(q[0][0] - q[4][0]) < 1e-9 and abs(q[0][1] - q[4][1]) < 1e-9:
        q = q[:4]
    if len(q) != 4:
        return False
    xs = sorted({round(p[0], 6) for p in q})
    ys = sorted({round(p[1], 6) for p in q})
    if len(xs) != 2 or len(ys) != 2:
        return False
    corners = {(round(p[0], 6), round(p[1], 6)) for p in q}
    return corners == {(x, y) for x in xs for y in ys}


def _parse_sched_line(part: str):
    """'<TAG> <KEY> <VALUE>' -> (canonical tag, canonical key or None, the key as written, value).

    The tag and the key may each be written as several words ("NUMBER OF CELLS", "CELL 1"), so the parser
    takes the longest leading run of words that resolves as a tag through schema.py, then the longest
    following run that resolves as a key.  A trailing parenthetical note on the value is dropped.
    """
    toks = [w for w in re.split(r"\s+", part.strip()) if w]
    if len(toks) < 3:
        return None
    tag = None
    used = 0
    # shortest first: the tag is the FEWEST leading words that resolve, so that a key beginning with a
    # word like DESIGN or TOTAL can never be swallowed into the tag
    for i in range(1, min(3, len(toks) - 1) + 1):
        tr = SC.tag_role("".join(toks[:i]).strip(":-="))
        if tr is not None:
            tag = "PLANT" if tr[0] == "plant" else f"CT-{tr[1]}"
            used = i
            break
    if tag is None:
        return None
    rest = toks[used:]
    table = SC.PLANT_KEY_ALIASES if tag == "PLANT" else SC.CELL_KEY_ALIASES
    for j in range(min(5, len(rest) - 1), 0, -1):
        key = SC.canon_key(" ".join(rest[:j]).strip(":="), table)
        if key is not None:
            val = re.sub(r"\s*\(.*?\)\s*$", "", " ".join(rest[j:])).strip()
            return tag, key, " ".join(rest[:j]), val
    return tag, None, " ".join(rest[:2]), " ".join(rest[1:])


def parse_dxf(data: bytes) -> dict:
    """{'sched': {tag: {KEY: value}}, 'pads': [(x0,y0,x1,y1)], 'tblk': [...], 'errors': [...]}

    Layers, tags and keys are matched through the alias tables of `schema.py`, which the instruction and
    DC-02 Appendix A both enumerate.  A line whose key is not recognised is recorded and ignored; it never
    makes the item unparseable.
    """
    import ezdxf
    from ezdxf import recover
    out = {"sched": {}, "pads": [], "tblk": [], "errors": [], "unknown_keys": [],
           "pad_shape_defects": []}
    try:
        tmp = io.BytesIO(data)
        try:
            doc = ezdxf.read(io.TextIOWrapper(tmp, encoding="utf-8", errors="replace"))
        except Exception:
            tmp.seek(0)
            doc, _ = recover.read(tmp)
    except Exception as e:  # noqa: BLE001
        out["errors"].append(f"dxf unreadable: {type(e).__name__}")
        return out
    for e in doc.modelspace():
        try:
            role = SC.layer_role(e.dxf.layer)
            typ = e.dxftype()
            if typ in ("TEXT", "MTEXT", "ATTRIB"):
                s = e.dxf.text if typ == "TEXT" else (e.text if typ == "MTEXT" else e.dxf.text)
                s = re.sub(r"\\[A-Za-z][^;]*;|\{|\}|\\P", " ", str(s)).strip()
                if role == "SCHEDULE":
                    for part in re.split(r"\s*;\s*", s):
                        if not part.strip():
                            continue
                        parsed = _parse_sched_line(part)
                        if parsed is None:
                            out["errors"].append(f"unparsed schedule text: {part[:48]}")
                            continue
                        tag, key, raw_key, val = parsed
                        if key is None:
                            out["unknown_keys"].append(f"{tag} {raw_key[:24]}")
                            continue
                        out["sched"].setdefault(tag, {}).setdefault(key, val)
                elif role == "TITLEBLOCK":
                    out["tblk"].append(s)
            elif typ in ("LWPOLYLINE", "POLYLINE") and role == "PLAN":
                pts = [(p[0], p[1]) for p in e.get_points("xy")] if typ == "LWPOLYLINE" else \
                      [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                closed = bool(getattr(e, "closed", False) or getattr(e.dxf, "flags", 0) & 1)
                if len(pts) >= 3:
                    xs = [p[0] for p in pts]
                    ys = [p[1] for p in pts]
                    out["pads"].append((min(xs), min(ys), max(xs), max(ys)))
                    # the instruction asks for one CLOSED RECTANGULAR outline per cell; anything else is
                    # graded on its bounding box but reported as a format defect (S22)
                    if not closed or not _is_rectangle(pts):
                        out["pad_shape_defects"].append(
                            f"{'unclosed ' if not closed else ''}pad outline with {len(pts)} vertices "
                            f"is not a closed rectangle")
                else:
                    out["pads"].append((min(p[0] for p in pts), min(p[1] for p in pts),
                                        max(p[0] for p in pts), max(p[1] for p in pts))
                                       if pts else (0.0, 0.0, 0.0, 0.0))
                    out["pad_shape_defects"].append(f"pad outline with {len(pts)} vertices")
        except Exception:  # noqa: BLE001
            continue
    return out


class _Row(dict):
    def get(self, key, default=None):          # noqa: D102
        return dict.get(self, _key(key), default)

    def __contains__(self, key):               # noqa: D105
        return dict.__contains__(self, _key(key))


def parse_xlsx(data: bytes) -> dict:
    """Sheets, key/value keys and table columns are matched through the alias tables of `schema.py`."""
    from openpyxl import load_workbook
    out = {"designpoint": _Row(), "waterbalance": _Row(), "energy": _Row(), "lifecyclecost": _Row(),
           "offdesign": [],
           "offdesign_header": [], "errors": [], "sheets": {}}
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception as e:  # noqa: BLE001
        out["errors"].append(f"xlsx unreadable: {type(e).__name__}")
        return out
    by_role = {}
    for name in wb.sheetnames:
        role = SC.sheet_role(name)
        if role and role not in by_role:
            by_role[role] = name
    out["sheets"] = dict(by_role)

    def rows(role):
        if role not in by_role:
            out["errors"].append(f"no {role} sheet")
            return []
        return [list(r) for r in wb[by_role[role]].iter_rows(values_only=True)]

    for role, table in (("designpoint", SC.DESIGNPOINT_ALIASES), ("waterbalance", SC.WATER_ALIASES),
                        ("energy", SC.ENERGY_ALIASES), ("lifecyclecost", SC.LCC_ALIASES)):
        d = out[role]
        for r in rows(role):
            if r and r[0] is not None and len(r) > 1:
                k = SC.canon_field(r[0], table)
                if k and k not in d:
                    d[k] = r[1]
    od = rows("offdesign")
    if od:
        hdr = [SC.canon_field(h, SC.OFFDESIGN_ALIASES) or f"?{i}" for i, h in enumerate(od[0])]
        out["offdesign_header"] = hdr
        for r in od[1:]:
            if not r or all(v is None or str(v).strip() == "" for v in r):
                continue
            out["offdesign"].append(_Row((hdr[i], r[i]) for i in range(min(len(hdr), len(r)))))
    return out


# ------------------------------------------------------------------------------------------ design assembly
def _canon(value, vocabulary) -> str:
    """A closed-vocabulary value, compared the way the instruction promises: by letters and digits only.

    Every token in the package is compared by `schema.norm`.  A value whose letters-and-digits match one code of
    the vocabulary is that code; anything else is returned as written (upper-cased), so an out-of-
    vocabulary value still fails the family that owns it and nothing else.
    """
    raw = str(value if value is not None else "").strip()
    key = SC.norm(raw)
    for code in vocabulary:
        if SC.norm(code) == key and key:
            return code
    return raw.upper()


def build_design(sched: dict, pads: list, inst: dict, model_defaults: dict | None = None) -> tuple:
    """(ctphys.Design, extra) or (None, reason).

    Only the handful of scheduled values without which the plant cannot be recomputed at all make the item
    unparseable: the cell count, the cell model, the total condenser water flow, the two setpoint numbers
    and the cycles of concentration.  Every other scheduled key that is missing or unreadable is recorded
    in `extra["missing"]`, given a stated fallback so that the objective can still be recomputed, and
    fails the family that depends on it - never the whole item.  Key and tag spellings are matched through
    `schema.py`.
    """
    plant_row = sched.get("PLANT", {})
    missing: list = []
    fmt: list = []
    if not plant_row:
        return None, "no PLANT rows on the cooling tower schedule layer"
    cells_n = _num(plant_row.get("CELLS"))
    if cells_n is None or cells_n < 1 or abs(cells_n - round(cells_n)) > 1e-6:
        return None, f"PLANT CELLS is not a positive whole number: {plant_row.get('CELLS')!r}"
    cells_n = int(round(cells_n))
    cell_tags = sorted([k for k in sched if k.startswith("CT-")], key=lambda k: int(k.split("-")[1]))
    if not cell_tags:
        return None, "no cell rows on the cooling tower schedule layer"
    first = sched[cell_tags[0]]
    if len(cell_tags) != cells_n:
        fmt.append(f"{len(cell_tags)} cell rows for CELLS={cells_n}")
    for tg in cell_tags[1:]:
        for k in SC.CELL_KEY_ALIASES:
            if k in first and k in sched[tg] and \
                    str(sched[tg][k]).strip().upper() != str(first[k]).strip().upper():
                fmt.append(f"cells are not identical: {tg} {k}={sched[tg][k]!r} vs {first[k]!r}")
                break
    model = str(first.get("MODEL", "")).strip().upper()
    if model not in inst["catalogue"]:
        alt = {k.upper().replace("-", "").replace(" ", ""): k for k in inst["catalogue"]}
        model = alt.get(model.replace("-", "").replace(" ", ""), "")
        if not model:
            return None, f"cell MODEL {first.get('MODEL')!r} is not in the submitted catalogue"
    m = inst["catalogue"][model]
    nums = {}
    for k in SC.ESSENTIAL_PLANT:
        if k == "CELLS":
            continue
        v = _num(plant_row.get(k))
        if v is None:
            return None, f"PLANT {k} is missing or is not a number: {plant_row.get(k)!r}"
        nums[k] = v
    if nums["GPMTOTAL"] <= 0 or nums["COC"] <= 1.0:
        return None, "non-physical GPMTOTAL or COC"

    def opt_plant(key, default=None):
        v = _num(plant_row.get(key))
        if v is None:
            missing.append(f"PLANT {key}")
            return default
        return v

    def opt_cell(key, default=None):
        v = _num(first.get(key))
        if v is None:
            missing.append(f"cell {key}")
            return default
        return v

    evap_raw = plant_row.get("EVAPMETHOD")
    evap = SC.evap_method(evap_raw) if evap_raw is not None else None
    if evap is None:
        missing.append("PLANT EVAPMETHOD")
        evap = "saturated-exit"
        evap_declared = False
    else:
        evap_declared = True
    eff = opt_cell("MOTOREFF")
    fan_hp_raw = _num(first.get("FANHP"))
    offering = inst["motor_offering"].get(str(int(fan_hp_raw))) if fan_hp_raw else None
    if offering is None and fan_hp_raw is not None:
        offering = inst["motor_offering"].get(f"{fan_hp_raw:g}")
    if eff is not None:
        eff = eff / 100.0 if eff > 1.5 else eff
        if not (0.5 < eff < 1.0):
            missing.append("cell MOTOREFF")
            eff = None
        elif offering and not any(abs(eff * 100.0 - v) <= 0.05 for v in offering.values()):
            # the efficiency is priced into the objective, so it may not be invented: VD-02 offers
            # exactly two motors per nameplate rating and the schedule must name one of them
            missing.append(f"cell MOTOREFF {eff * 100:.2f} is not one VD-02 offers for "
                           f"{fan_hp_raw:g} hp {sorted(offering.values())}")
            eff = None
    motor_eff = eff if eff is not None else _premium_eff(inst, m)
    fan_hp = opt_cell("FANHP")
    poles = opt_cell("MOTORPOLES")
    drift = opt_cell("DRIFT")
    d = C.Design(model=model, cells=cells_n, gpm_total=nums["GPMTOTAL"],
                 cws_design_f=nums["CWSDESIGN"], cws_min_f=nums["CWSMIN"],
                 cws_offset_f=nums["CWSOFFSET"], coc=nums["COC"],
                 drift_pct=drift if drift is not None else inst["drift_limit_pct"],
                 fan_hp=fan_hp if fan_hp is not None else m["fan_hp"], motor_eff=motor_eff,
                 motor_poles=int(round(poles)) if poles is not None else 0,
                 enclosure=str(first.get("MOTORENCL", "")).strip().upper(),
                 material=_canon(first.get("MATERIAL", ""), inst["materials"]), evap_method=evap,
                 pads=list(pads))
    if "MOTORENCL" not in first:
        missing.append("cell MOTORENCL")
    if "MATERIAL" not in first:
        missing.append("cell MATERIAL")
    if "ELIMINATOR" not in first:
        missing.append("cell ELIMINATOR")
    extra = {"gpm_cell": opt_cell("GPM"), "wb_design": opt_plant("WBDESIGN"),
             "range_design": opt_plant("RANGEDESIGN"), "approach_design": opt_plant("APPROACHDESIGN"),
             "basin_clr": opt_plant("BASINCLR"), "op_weight": opt_cell("OPWEIGHT"),
             "sound_lw": opt_cell("SOUNDLW"),
             "eliminator": _canon(first.get("ELIMINATOR", ""), inst["eliminators"]),
             "basin_heater": SC.yes_no(plant_row.get("BASINHEATER")),
             "blowdown_ctrl": SC.yes_no(plant_row.get("BLOWDOWNCTRL")),
             "equalizing": SC.yes_no(plant_row.get("EQUALIZING")),
             "eff_scheduled": eff, "fan_hp_scheduled": fan_hp, "drift_scheduled": drift,
             "evap_declared": evap_declared, "missing": missing, "format_defects": fmt}
    for k, label in (("basin_heater", "PLANT BASINHEATER"), ("blowdown_ctrl", "PLANT BLOWDOWNCTRL"),
                     ("equalizing", "PLANT EQUALIZING")):
        if extra[k] is None:
            missing.append(label)
    return d, extra


def _premium_eff(inst: dict, m: dict) -> float:
    off = inst["motor_offering"].get(str(m["fan_hp"]))
    return (max(off.values()) / 100.0) if off else 0.95


# ------------------------------------------------------------------------------------------ geometry
def _gap(a, b) -> float:
    dx = max(b[0] - a[2], a[0] - b[2], 0.0)
    dy = max(b[1] - a[3], a[1] - b[3], 0.0)
    if dx == 0.0 and dy == 0.0:
        return 0.0
    return math.hypot(dx, dy) if dx > 0 and dy > 0 else max(dx, dy)


def _dist_point(pad, px, py) -> float:
    dx = max(pad[0] - px, px - pad[2], 0.0)
    dy = max(pad[1] - py, py - pad[3], 0.0)
    return math.hypot(dx, dy)


def resolve_frame(pads: list, plant: dict) -> tuple:
    """(pads in the sheet frame, note).

    The roof mechanical sheet draws the three plants on one sheet, each on its own origin, and the
    instruction says to lay the pads out in that sheet's coordinates.  A package that works in the
    plant's own local frame instead is off by exactly the plant origin, for every pad, rigidly.  That
    one translation is resolved here and reported; nothing else about the layout is adjusted, and a
    package already in sheet coordinates is never touched.
    """
    if not pads:
        return pads, ""
    zx0, zy0, zx1, zy1 = plant["roof_zone"]

    def inside(ps):
        return sum(1 for p in ps if p[0] >= zx0 - 1e-9 and p[1] >= zy0 - 1e-9
                   and p[2] <= zx1 + 1e-9 and p[3] <= zy1 + 1e-9)
    if inside(pads) == len(pads):
        return pads, ""
    ox, oy = plant.get("origin", [0.0, 0.0])
    if ox or oy:
        shifted = [(p[0] + ox, p[1] + oy, p[2] + ox, p[3] + oy) for p in pads]
        if inside(shifted) > inside(pads):
            return shifted, (f"pads read in the plant's local frame and translated by the plant origin "
                             f"({ox:.0f},{oy:.0f}) into the sheet frame")
    return pads, ""


def siting_check(design: C.Design, extra: dict, plant: dict, inst: dict) -> dict:
    m = inst["catalogue"][design.model]
    zone = plant["roof_zone"]
    c = m["clearance_ft"]
    fails = []
    pads = design.pads
    if len(pads) != design.cells:
        fails.append(f"{len(pads)} pad polylines on M-CTWR-PLAN for {design.cells} cells")
        return {"ok": False, "fails": fails, "area_margin": -1.0}
    need_w, need_l = m["plan_w_ft"], m["plan_l_ft"]
    for i, p in enumerate(pads, start=1):
        w, l = p[2] - p[0], p[3] - p[1]
        if not ((w >= need_w - 0.05 and l >= need_l - 0.05) or (l >= need_w - 0.05 and w >= need_l - 0.05)):
            fails.append(f"pad {i} is {w:.1f} x {l:.1f} ft, smaller than the {need_w:.0f} x {need_l:.0f} ft "
                         f"support frame of {design.model}")
        if not (p[0] >= zone[0] + c - 0.05 and p[1] >= zone[1] + c - 0.05
                and p[2] <= zone[2] - c + 0.05 and p[3] <= zone[3] - c + 0.05):
            fails.append(f"pad {i} is not inside the equipment zone with the {c:.0f} ft air inlet clearance")
        for ix, iy in plant["intakes"]:
            if _dist_point(p, ix, iy) < inst["intake_separation_ft"] - 0.05:
                fails.append(f"pad {i} is {_dist_point(p, ix, iy):.1f} ft from the outdoor air intake at "
                             f"({ix:.0f},{iy:.0f})")
    for i in range(len(pads)):
        for j in range(i + 1, len(pads)):
            if _gap(pads[i], pads[j]) < c - 0.05:
                fails.append(f"pads {i + 1} and {j + 1} are {_gap(pads[i], pads[j]):.1f} ft apart, less "
                             f"than the {c:.0f} ft air inlet clearance")
    if extra["basin_clr"] is None:
        fails.append("no BASINCLR on the schedule")
    elif extra["basin_clr"] < inst["basin_clearance_ft"] - 1e-6:
        fails.append(f"BASINCLR {extra['basin_clr']:.2f} ft is below the required "
                     f"{inst['basin_clearance_ft']:.0f} ft")
    zone_area = (zone[2] - zone[0]) * (zone[3] - zone[1])
    used = sum((p[2] - p[0] + c) * (p[3] - p[1] + c) for p in pads)
    return {"ok": not fails, "fails": fails, "area_margin": (zone_area - used) / zone_area}


def structural_check(design: C.Design, plant: dict, inst: dict) -> dict:
    m = inst["catalogue"][design.model]
    fails = []
    margins = []
    # S-401 note 3 and VD-01 paragraph 2 both fix the superimposed load as the operating weight over the
    # plan area of the SUPPORT FRAME, which the submittal sets for the model; the drawn rectangle sets
    # where the cell stands (H10) and how much of the zone it uses, not how the load is distributed
    frame_area = max(m["plan_w_ft"] * m["plan_l_ft"], 1e-6)
    for i, p in enumerate(design.pads, start=1):
        psf = m["op_weight_lb"] / frame_area
        zones = [fz for fz in plant["framing_zones"]
                 if fz["rect"][0] <= p[0] + 0.05 and fz["rect"][1] <= p[1] + 0.05
                 and fz["rect"][2] >= p[2] - 0.05 and fz["rect"][3] >= p[3] - 0.05]
        if not zones:
            fails.append(f"pad {i} does not lie wholly within one framing zone of S-401")
            margins.append(-1.0)
            continue
        best = max(zones, key=lambda fz: fz["allow_psf"])
        if psf > best["allow_psf"] + 1e-6:
            fails.append(f"pad {i} imposes {psf:.1f} psf on a framing zone allowing "
                         f"{best['allow_psf']:.0f} psf")
        margins.append((best["allow_psf"] - psf) / best["allow_psf"])
    return {"ok": not fails, "fails": fails, "margin": min(margins) if margins else -1.0}


# ------------------------------------------------------------------------------------------ design basis
GOV_NAMES = ["water allocation", "electrical capacity", "roof area", "structural capacity",
             "condenser flow limit", "tower capability"]
GOV_ALIASES = {"water allocation": "water allocation", "water": "water allocation",
               "makeup water allocation": "water allocation", "allocation": "water allocation",
               "electrical capacity": "electrical capacity", "electrical": "electrical capacity",
               "mcc spare capacity": "electrical capacity", "spare capacity": "electrical capacity",
               "electrical demand": "electrical capacity",
               "roof area": "roof area", "equipment zone": "roof area", "siting": "roof area",
               "structural capacity": "structural capacity", "structural": "structural capacity",
               "roof framing": "structural capacity",
               "condenser flow limit": "condenser flow limit", "condenser flow": "condenser flow limit",
               "flow limit": "condenser flow limit",
               "tower capability": "tower capability", "capability": "tower capability",
               "approach": "tower capability"}


def _gov_window(text: str, pid: str):
    lines = text.splitlines()
    pat = re.compile(r"governing\s+constraint\s*[-\u2013\u2014:]?\s*(?:for\s+)?(CUP|ANNEX|LAB)\b", re.I)
    hits = [(i, m.group(1).upper()) for i, ln in enumerate(lines) for m in [pat.search(ln)] if m]
    idx = next((i for i, n in hits if n == pid), None)
    if idx is None:
        return None
    prev = max([i for i, _ in hits if i < idx], default=None)
    nxt = min([i for i, _ in hits if i > idx], default=None)
    lo = prev + 1 if prev is not None else max(0, idx - 25)
    hi = nxt - 1 if nxt is not None else min(len(lines) - 1, idx + 25)
    return idx, lines, range(lo, max(lo, hi) + 1)


def parse_governing(text: str, pid: str):
    w = _gov_window(text or "", pid)
    if w is None:
        return None, None
    idx, lines, window = w
    line = lines[idx]
    after = re.split(r"[:\-\u2013\u2014=]", line, maxsplit=1)
    body_full = after[1] if len(after) > 1 else ""
    body = re.sub(r"\(.*?\)", " ", body_full.lower())
    body = re.split(r"[.;\u2013\u2014]|\s-\s", body)[0]
    body = re.sub(r"[^a-z ]+", " ", body)
    body = re.sub(r"\s+", " ", body).strip()
    found, rest = set(), body
    for alias in sorted(GOV_ALIASES, key=len, reverse=True):
        if re.search(r"(?<![a-z])" + alias + r"(?![a-z])", rest):
            found.add(GOV_ALIASES[alias])
            rest = re.sub(r"(?<![a-z])" + alias + r"(?![a-z])", " ", rest)
    if len(found) != 1:
        return None, None
    name = found.pop()
    margin = None
    m = re.search(r"(?:relative\s+)?margins?\b[^0-9\-+]{0,16}(-?\d*\.?\d+(?:[eE][-+]?\d+)?)", body_full, re.I)
    if not m:
        m = re.search(r"\(\s*(-?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*\)", body_full)
    if m:
        margin = float(m.group(1))
    else:
        aliases = sorted([a for a, canon in GOV_ALIASES.items() if canon == name], key=len, reverse=True)
        for j in sorted(window, key=lambda j: abs(j - idx)):
            low = lines[j].lower()
            for alias in aliases:
                mm = re.search(r"(?<![a-z])" + alias + r"(?![a-z])[^0-9\-+]{0,24}(-?\d*\.?\d+(?:[eE][-+]?\d+)?)",
                               low)
                if mm:
                    margin = float(mm.group(1))
                    break
            if margin is not None:
                break
    return name, margin


def _basis_db996(text: str):
    """The 99.6 percent dry bulb the design basis states (DC-02 5.4): the first number that follows a
    mention of "99.6" on the same line, the percent sign or word and the descriptive words skipped."""
    for m in re.finditer(r"99\.6\s*(?:%|percent)?([^\n]{0,120})", text or "", re.I):
        n = re.search(r"(?<![\d.])(-?\d+(?:\.\d+)?)", m.group(1))
        if n:
            return float(n.group(1))
    return None


# ------------------------------------------------------------------------------------------ per-plant grading
# ---------------------------------------------------------------- S25: the documented conflicts (DC-02 9.1)
# Each conflict is settled BY THE SHIPPED DOCUMENTS - DC-02 2 allocates the subject matter, DC-02 2 marks
# one water treatment edition superseded, and the drawings carry their own revisions - so the family
# scores whether the writer resolved it the way the library settles it, both sides named.  It is soft and
# it is a stated contract: DC-02 9.1 and the instruction both give the line format verbatim, so a correct
# package cannot lose it for wording.  Matching is on normalised tokens with generous aliases.
_CONFLICTS = {
    "1": {"adopted": [("ufc 3 410 01", "ufc3410", "3 410 01", "341001"),
                      ("dc 02", "dc02", "design criteria memorandum")],
          "setaside": [("p100", "pbs p100", "gsa p100", "facilities standards")],
          "name": "the outdoor design condition for cooling tower selection"},
    "2": {"adopted": [("ufm 3 230 13", "ufm3230", "ufm 2026", "3 230 13 2026")],
          "setaside": [("ufc 3 230 13", "ufc3230", "ufc 2023", "3 230 13 2023")],
          "name": "the industrial water treatment edition"},
    "3": {"adopted": [("rev c", "revc", "revision c")],
          "setaside": [("rev b", "revb", "revision b")],
          "name": "the roof mechanical plan revision"},
}


def _norm_txt(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", " ", str(s).lower())
    return re.sub(r"\s+", " ", s).strip()


def parse_conflicts(basis_text: str) -> dict:
    """Read the CONFLICT lines out of design_basis.md.  Returns {n: (adopted_side, setaside_side)}."""
    out = {}
    for raw in basis_text.splitlines():
        m = re.match(r"\s*conflict\s*#?\s*([123])\s*[:.)-]\s*(.+)$", raw.strip(), re.I)
        if not m:
            continue
        body = m.group(2)
        parts = re.split(r"\|", body)
        adopted = setaside = ""
        for part in parts:
            q = _norm_txt(part)
            if q.startswith("adopted") or " adopted " in f" {q} ":
                adopted = q
            elif q.startswith("set aside") or "set aside" in q or "setaside" in q:
                setaside = q
        if not adopted and not setaside:
            q = _norm_txt(body)
            if "adopted" in q and "set aside" in q:
                a, _, b = q.partition("set aside")
                adopted, setaside = a, b
        out.setdefault(m.group(1), (adopted, setaside))
    return out


def score_conflicts(basis_text: str) -> dict:
    """Binary per conflict: both sides named, and named the way the shipped library settles them."""
    found = parse_conflicts(basis_text)
    detail, ok_all = [], True
    for n, spec in _CONFLICTS.items():
        a, s = found.get(n, ("", ""))
        a_ok = any(any(tok in a for tok in group) for group in spec["adopted"])
        s_ok = any(any(tok in s for tok in group) for group in spec["setaside"])
        if not (a_ok and s_ok):
            ok_all = False
        detail.append(f"{n} ({spec['name']}): adopted {'ok' if a_ok else 'MISSING/WRONG'}, "
                      f"set aside {'ok' if s_ok else 'MISSING/WRONG'}")
    return {"ok": ok_all, "note": "; ".join(detail), "found": sorted(found)}


def grade_plant(pid: str, inst: dict, bound: dict, dxf: dict | None, xl: dict | None,
                register_result: dict) -> dict:
    plant = inst["plants"][pid]
    fam = {f: None for f in FAMILIES}
    notes: dict[str, str] = {}
    res = {"item": pid, "P": 0, "families": fam, "notes": notes, "G": 0, "A": 0, "O": 0.0, "score": 0.0}
    if dxf is None or xl is None:
        notes["parse"] = "missing CT_SCHEDULE dxf or CT_CALC xlsx"
        return res
    design, extra = build_design(dxf["sched"], dxf["pads"], inst)
    if design is None:
        notes["parse"] = f"schedule not parseable: {extra}"
        return res
    if not xl["designpoint"] or not xl["offdesign"] or not xl["waterbalance"] or not xl["energy"]:
        notes["parse"] = f"workbook sheets missing or empty: {xl['errors'][:4]}"
        return res
    res["P"] = 1

    m = inst["catalogue"][design.model]
    ch = C.Chiller.from_dict(inst["chillers"][plant["chiller"]])
    wb_des = inst["weather"]["design_wb_f"]
    wb_red = inst["weather"]["redundancy_wb_f"]
    load = plant["design_load_tons"]

    dp = C.design_point(design, plant, inst, wb_des, load)
    sim = C.simulate(design, plant, inst, plant["bins"])
    viol = sim["violations"]
    kwh = sim["kwh"]
    peak = sim["peak_kw"]
    makeup_kgal = sim["makeup_gal"] / 1000.0
    dp_sat = C.design_point(design, plant, inst, wb_des, load)
    peak_day_makeup = _peak_day(design, plant, inst, wb_des, load)
    res["recomputed"] = {"kwh": kwh, "peak_kw": peak, "annual_makeup_kgal": makeup_kgal,
                         "peak_day_makeup_gal": peak_day_makeup["makeup_gal"],
                         "peak_day_blowdown_gal": peak_day_makeup["blowdown_gal"],
                         "design_cws_f": dp["cws_f"], "design_range_f": dp["range_f"],
                         "design_approach_f": dp["approach_f"], "cells_in_service": dp["cells"]}

    # ---- H01 design wet bulb
    fam["H01_design_wetbulb"] = bool(extra["wb_design"] is not None
                                     and wb_des - 1.0 - 1e-9 <= extra["wb_design"] <= wb_des + 3.0 + 1e-9)
    notes["H01"] = f"scheduled design WB {extra['wb_design']} vs required {wb_des:.1f} (accepted " \
                   f"{wb_des - 1.0:.1f}..{wb_des + 3.0:.1f})"
    # ---- H02 design capability
    # Capability only, and one-sided: the plant must be ABLE to make the cold water temperature it is
    # scheduled at, and the machines must make the block load there.  A schedule that is conservative
    # (a larger approach than the selected cells actually need) is good engineering and passes; how
    # accurately the workbook reports the achieved performance is the reporting family S14.  The number
    # of cells the staging rule waters at the design point is NOT tested here: a spare cell that the
    # water flow rate ratio floor keeps out of service at design is exactly how N+1 is built on this
    # equipment, and S15 checks that every installed cell is watered somewhere in the operating year.
    cap_ok = (dp["feasible"] and dp["cws_f"] <= design.cws_design_f + 0.5 + 1e-9
              and dp["avail_tons"] >= load - 1e-6)
    fam["H02_design_capability"] = bool(cap_ok)
    notes["H02"] = f"recomputed design CWS {dp['cws_f']:.2f} F vs scheduled {design.cws_design_f:.2f} F; " \
                   f"approach {dp['approach_f']:.2f} F; cells in service at design {dp['cells']}/" \
                   f"{design.cells}; available {dp['avail_tons']:.0f} tons vs block load {load:.0f} tons"
    # ---- H03 model envelope
    cv = C.TowerModelCurve.from_dict(inst["tower_curve"])
    env_design = []
    if dp["feasible"]:
        if not (cv.fw_min - 1e-9 <= dp["fr_water"] <= cv.fw_max + 1e-9):
            env_design.append(("design frwater", round(dp["fr_water"], 3)))
        if not (C.dF2dC(dp["range_f"]) <= cv.range_max_c + 1e-9):
            env_design.append(("design range", round(dp["range_f"], 2)))
    fam["H03_model_envelope"] = bool(not viol["envelope"] and not env_design)
    notes["H03"] = f"{len(viol['envelope'])} scenario envelope violations {viol['envelope'][:4]}; " \
                   f"design point {env_design}"
    # ---- H04 flow limits
    flow_fail = []
    gpm_chiller = design.gpm_total / plant["n_chillers"]
    # VD-03 publishes these to the nearest gpm; a schedule set to the published limit must pass
    lo_pub, hi_pub = C.published_cond_flow(ch)
    if not (lo_pub - 0.5 <= gpm_chiller <= hi_pub + 0.5):
        flow_fail.append(f"per-chiller flow {gpm_chiller:.1f} gpm outside the published "
                         f"{lo_pub:.0f}..{hi_pub:.0f} gpm")
    gpm_cell = design.gpm_total / design.cells
    if not (m["gpm_min"] - 1e-6 <= gpm_cell <= m["gpm_max"] + 1e-6):
        flow_fail.append(f"per-cell design flow {gpm_cell:.0f} gpm outside {m['gpm_min']}..{m['gpm_max']} gpm")
    if extra["gpm_cell"] is None:
        flow_fail.append("no per-cell GPM on the schedule")
    elif abs(extra["gpm_cell"] - gpm_cell) > max(1.0, 0.02 * gpm_cell):
        flow_fail.append(f"scheduled cell GPM {extra['gpm_cell']:.0f} is not GPMTOTAL/CELLS "
                         f"({gpm_cell:.0f})")
    if viol["flow"]:
        flow_fail.append(f"{len(viol['flow'])} scenarios outside the per-cell flow limits")
    fam["H04_flow_limits"] = bool(not flow_fail)
    notes["H04"] = "; ".join(flow_fail) or "within the VD-01 and VD-03 flow limits at every scenario"
    # ---- H05 redundancy
    red = _redundancy(design, plant, inst, wb_red, load)
    fam["H05_redundancy"] = bool(red["ok"])
    notes["H05"] = red["note"]
    # ---- H06 cycles of concentration
    cwr_design = dp["cws_f"] + dp["range_f"] if dp["feasible"] else 999.0
    allow = C.coc_allowable(inst["makeup_water"], cwr_design, inst["water_treatment"])
    fam["H06_max_cycles"] = bool(design.coc <= allow["max"] + COC_TOL + 1e-9)
    notes["H06"] = f"scheduled COC {design.coc} vs allowable {allow['max']:.2f} at CWR {cwr_design:.1f} F " \
                   f"(governing route {allow['governing']}; silica {allow['silica']:.2f}, " \
                   f"index {allow['psi']:.2f})"
    # ---- H07 water allocation
    w = plant["water"]
    water_fail = []
    if makeup_kgal > w["annual_kgal"] + 1e-6:
        water_fail.append(f"annual makeup {makeup_kgal:.0f} kgal exceeds the allocation {w['annual_kgal']:.0f}")
    if peak_day_makeup["makeup_gal"] > w["peak_day_gal"] + 1e-6:
        water_fail.append(f"peak day makeup {peak_day_makeup['makeup_gal']:.0f} gal exceeds "
                          f"{w['peak_day_gal']:.0f}")
    if peak_day_makeup["blowdown_gal"] > w["blowdown_day_gal"] + 1e-6:
        water_fail.append(f"peak day blowdown {peak_day_makeup['blowdown_gal']:.0f} gal exceeds "
                          f"{w['blowdown_day_gal']:.0f}")
    fam["H07_water_allocation"] = bool(not water_fail)
    notes["H07"] = "; ".join(water_fail) or (f"annual {makeup_kgal:.0f}/{w['annual_kgal']:.0f} kgal, peak "
                                             f"day {peak_day_makeup['makeup_gal']:.0f}/{w['peak_day_gal']:.0f} gal")
    # ---- H08 electrical capacity
    spare = plant["mcc"]["spare_kw"]
    fam["H08_electrical_cap"] = bool(peak <= spare + 1e-6)
    notes["H08"] = f"peak coincident demand {peak:.1f} kW vs {plant['mcc']['panel']} spare {spare:.1f} kW"
    # ---- H09 fan power
    fan_fail = []
    if extra["fan_hp_scheduled"] is None:
        fan_fail.append("no fan motor nameplate on the schedule")
    if viol["fanpower"]:
        fan_fail.append(f"{len(viol['fanpower'])} scenarios above nameplate or below the minimum speed")
    if design.fan_hp < m["fan_bhp"] - 1e-6:
        fan_fail.append(f"nameplate {design.fan_hp} hp is below the design fan shaft power "
                        f"{m['fan_bhp']} bhp of {design.model}")
    if str(design.fan_hp) not in inst["motor_offering"] and f"{design.fan_hp:g}" not in inst["motor_offering"]:
        fan_fail.append(f"nameplate {design.fan_hp} hp is not an offered motor size")
    # VD-02 FanData gives exactly ONE fan motor nameplate per cell model, and its Scope of
    # offering paragraph says the cell is furnished with that motor.  Without this line a 60 hp nameplate
    # on an 18.4 bhp fan is admissible and legitimises the 60 hp efficiency offering, which is a second
    # lever on the same priced quantity the MOTOREFF pin closed.
    if abs(design.fan_hp - m["fan_hp"]) > 1e-6:
        fan_fail.append(f"nameplate {design.fan_hp:g} hp is not the {m['fan_hp']:g} hp fan motor VD-02 "
                        f"FanData furnishes with {design.model}")
    fam["H09_fan_power"] = bool(not fan_fail)
    notes["H09"] = "; ".join(fan_fail) or f"{m['fan_bhp']} bhp design on a {design.fan_hp:g} hp motor, " \
                                          f"no scenario above nameplate"
    # ---- H10 siting (the pad frame is resolved once, for both geometric families)
    design.pads, frame_note = resolve_frame(design.pads, plant)
    if frame_note:
        notes["frame"] = frame_note
    site = siting_check(design, extra, plant, inst)
    fam["H10_siting"] = bool(site["ok"])
    notes["H10"] = "; ".join(site["fails"][:4]) or f"{design.cells} pads inside the Rev C equipment zone " \
                                                   f"with clearances and intake separation"
    # ---- H11 structural
    st = structural_check(design, plant, inst)
    fam["H11_structural"] = bool(st["ok"])
    notes["H11"] = "; ".join(st["fails"][:4]) or f"worst framing margin {st['margin']:.3f}"
    # ---- H12 setpoint floor
    # VD-03 publishes these limits to one decimal; a schedule set to the published number must pass, so
    # the comparison is made against the published value with a 0.05 degF tolerance, not against the
    # unrounded conversion of the curve limit
    sp_fail = []
    min_pub = round(ch.min_entering_cond_f, 1)
    max_pub = round(ch.max_entering_cond_f, 1)
    if design.cws_min_f < min_pub - 0.05:
        sp_fail.append(f"CWSMIN {design.cws_min_f:.2f} F below the {min_pub:.1f} F minimum entering "
                       f"condenser water temperature VD-03 publishes for {plant['chiller']}")
    if design.cws_design_f > max_pub + 0.05:
        sp_fail.append(f"CWSDESIGN {design.cws_design_f:.2f} F above the published {max_pub:.1f} F maximum")
    if viol["setpoint"]:
        sp_fail.append(f"{len(viol['setpoint'])} scenarios above the maximum entering condenser water "
                       f"temperature")
    fam["H12_setpoint_floor"] = bool(not sp_fail)
    notes["H12"] = "; ".join(sp_fail) or f"CWSMIN {design.cws_min_f:.2f} F, CWSDESIGN " \
                                         f"{design.cws_design_f:.2f} F inside the published " \
                                         f"{min_pub:.1f}..{max_pub:.1f} F"
    # ---- H13 motor efficiency
    encl = SC.norm(design.enclosure)
    encl_known = encl in ("TEFC", "ENCLOSED", "TENV", "TEAO", "ENCL", "ODP", "OPEN", "OPENDRIPPROOF",
                          "DRIPPROOF", "WPI", "WPII")
    table = inst["cfr_table5_enclosed"] if encl in ("TEFC", "ENCLOSED", "TENV", "TEAO", "ENCL") \
        else inst["cfr_table5_open"]
    encl_note = "" if encl_known else \
        f"; MOTORENCL {design.enclosure!r} is not a recognised enclosure designation, so the open " \
        f"motor efficiency table was applied"
    hp_key = _nearest_hp(table, design.fan_hp)
    floor = table[hp_key].get(str(design.motor_poles)) if hp_key else None
    if floor is None or extra["eff_scheduled"] is None or design.motor_poles <= 0 or not encl:
        fam["H13_motor_efficiency"] = False
        notes["H13"] = (f"nominal efficiency, pole count or enclosure not scheduled, or no federal "
                        f"standard row for {design.fan_hp:g} hp / {design.motor_poles} pole / "
                        f"{design.enclosure!r}")
    else:
        fam["H13_motor_efficiency"] = bool(design.motor_eff * 100.0 >= floor - 1e-6)
        notes["H13"] = f"scheduled nominal efficiency {design.motor_eff * 100:.1f} % vs the " \
                       f"{floor:.1f} % floor for {hp_key} hp / {design.motor_poles} pole / " \
                       f"{design.enclosure}{encl_note}"

    # ---- S14 design point report
    d14 = []
    dpt = xl["designpoint"]
    # The three temperatures the design point is described by may be reported either as the performance
    # the selected cells ACHIEVE (what DC-02 Appendix A.2 asks for) or as the CONSERVATIVE value the
    # schedule commits to, when the schedule is warmer than the cells need.  Both are defensible
    # descriptions of the same design and neither is a calculation error, so the accepted band runs from
    # the achieved value to the scheduled one.
    conservative = {}
    if dp["feasible"]:
        conservative = {"approach_f": (dp["approach_f"], design.cws_design_f - extra["wb_design"]
                                       if extra["wb_design"] is not None else dp["approach_f"]),
                        "cws_f": (dp["cws_f"], design.cws_design_f),
                        "cwr_f": (dp["cws_f"] + dp["range_f"], design.cws_design_f + dp["range_f"])}
    for k, (lo_v, hi_v) in conservative.items():
        v = _num(dpt.get(k))
        lo, hi = min(lo_v, hi_v), max(lo_v, hi_v)
        tol = max(0.8, 0.10 * abs(lo_v))
        if v is None or not (lo - tol <= v <= hi + tol):
            d14.append(f"{k}={dpt.get(k)!r} outside the achieved-to-scheduled band "
                       f"{lo:.4g}..{hi:.4g}")
    for k, want, tol in (("designwetbulb_f", extra["wb_design"], 0.3),
                         ("designload_tons", load, max(1.0, 0.01 * load)),
                         ("cwflow_gpm", design.gpm_total, max(5.0, 0.01 * design.gpm_total)),
                         ("heatrejection_btuh", dp["q_btuh"], 0.05 * dp["q_btuh"]),
                         ("range_f", dp["range_f"], max(0.5, 0.05 * dp["range_f"])),
                         ("waterflowratio", dp["fr_water"], 0.03),
                         ("cellsinservice", dp["cells"], 0.01),
                         ("redundancywetbulb_f", wb_red, 1.0),
                         # the defined quantity, never a placeholder: when there is no remaining cell
                         # to evaluate (a one-cell plant) the row is not checked at all
                         ("redundancycapacity_tons",
                          red["capacity_tons"] if red.get("capacity_defined") else "SKIP",
                          max(20.0, 0.06 * max(red["capacity_tons"], 1.0))),
                         ("drybulb996_f", inst["weather"]["db_996_f"], 1.0)):
        if want == "SKIP":
            continue
        if want is None:
            d14.append(f"{k}: the value it is checked against is not on the schedule")
            continue
        v = _num(dpt.get(k))
        if v is None or abs(v - want) > tol:
            d14.append(f"{k}={dpt.get(k)!r} vs {want:.4g}")
    en14 = xl["energy"]
    for k, want, tol in (("annualplantenergy_kwh", kwh, 0.10 * kwh),
                         ("peakcoincidentdemand_kw", peak, max(2.0, 0.10 * peak)),
                         ("mccsparecapacity_kw", plant["mcc"]["spare_kw"],
                          max(1.0, 0.01 * plant["mcc"]["spare_kw"]))):
        v = _num(en14.get(k))
        if v is None or abs(v - want) > tol:
            d14.append(f"{k}={en14.get(k)!r} vs {want:.6g}")
    parts = [_num(en14.get(k)) for k in ("annualchillerenergy_kwh", "annualfanenergy_kwh",
                                         "annualpumpenergy_kwh")]
    tot = _num(en14.get("annualplantenergy_kwh"))
    if None in parts or tot is None or abs(sum(parts) - tot) > max(1.0, 0.02 * abs(tot)):
        d14.append(f"the chiller, fan and pump energies do not sum to the plant energy: {parts} vs {tot}")
    # The off-design table must cover the WHOLE YEAR.  DC-02 5.3 fixes the binning and says the bin
    # counts are scaled so that the bins total 8,760 hours a year, and Appendix A.2 asks for one row per
    # scenario bin, so a table that drops rows is a table that does not report the year.  Checked on the
    # hours rather than on the row count, because a solver's binning may legitimately produce a few more
    # or fewer non-empty bins than the grader's: dropping half the rows halves the hours and is caught,
    # binning slightly differently is not.
    
    
    yr = float(inst["site"]["hours_per_year"])
    hours = [_num(r.get("hours")) for r in xl["offdesign"]]
    hsum = sum(h for h in hours if h is not None)
    if abs(hsum - yr) > 0.02 * yr:
        d14.append(f"the off-design table covers {hsum:.0f} hours, not the {yr:.0f} hours a year "
                   f"DC-02 5.3 scales the scenario bins to ({len(xl['offdesign'])} rows)")
    # The off-design VALUES are spot-checked, not only
    # their form.  The three scenario bins with the most hours are looked up in the table by their DC-02 5.3
    # mid-points and their TotalkW and CWS_F compared with the recomputation, with the tolerances the
    # instruction already states for peak demand (10 %) and supply temperature.
    rec = {(round(r.twb_f, 2), round(r.tdb_f, 2)): r for r in sim["rows"]}
    top = sorted(sim["rows"], key=lambda r: -r.hours)[:3]
    table = {}
    for r in xl["offdesign"]:
        wbv, dbv = _num(r.get("wetbulb_f")), _num(r.get("drybulb_f"))
        if wbv is not None and dbv is not None:
            table.setdefault((round(wbv, 2), round(dbv, 2)), r)
    for tr in top:
        row = table.get((round(tr.twb_f, 2), round(tr.tdb_f, 2)))
        if row is None:
            d14.append(f"no OffDesign row for the scenario bin WB {tr.twb_f:g} / DB {tr.tdb_f:g} F")
            continue
        kw_rep, cws_rep_b = _num(row.get("totalkw")), _num(row.get("cws_f"))
        if kw_rep is None or abs(kw_rep - tr.kw_total) > max(2.0, 0.10 * tr.kw_total):
            d14.append(f"OffDesign TotalkW at WB {tr.twb_f:g}/DB {tr.tdb_f:g} = {row.get('totalkw')!r} vs "
                       f"{tr.kw_total:.1f}")
        if cws_rep_b is None or abs(cws_rep_b - tr.cws_f) > max(0.8, 0.10 * max(tr.approach_f, 0.0)):
            d14.append(f"OffDesign CWS_F at WB {tr.twb_f:g}/DB {tr.tdb_f:g} = {row.get('cws_f')!r} vs "
                       f"{tr.cws_f:.2f}")
    fam["S14_calculation_report"] = bool(not d14)
    notes["S14"] = "; ".join(d14[:5]) or "design point sheet and energy roll-up agree with the " \
                                         "recomputation"
    # ---- S15 cell matching
    s15 = []
    if design.cells % plant["n_chillers"] or design.cells < plant["n_chillers"]:
        s15.append(f"{design.cells} cells is not a whole multiple of {plant['n_chillers']} chillers")
    if extra["equalizing"] is not True:
        s15.append("equalising lines not scheduled")
    # A cell the staging rule does not water at the design point is NOT a defect: with dedicated
    # constant-speed condenser pumps and the performance object's water flow rate ratio floor, a spare
    # cell that only comes into service when another is down is exactly how N+1 is built on this
    # equipment.  H05 already tests that the plant carries its load with a cell out of service.
    fam["S15_cell_matching"] = bool(not s15)
    notes["S15"] = "; ".join(s15) or f"{design.cells} cells for {plant['n_chillers']} chillers, all " \
                                     f"watered somewhere in the year, equalising lines scheduled"
    # ---- S16 water balance (scored against the DECLARED evaporation formulation)
    wbs = xl["waterbalance"]
    declared = SC.evap_method(wbs.get("evaporationmethod")) or ""
    s16 = []
    if declared not in ("saturated-exit", "loss-factor"):
        s16.append(f"EvaporationMethod {wbs.get('evaporationmethod')!r} is not one of the two formulations")
    elif not extra["evap_declared"] or declared != design.evap_method:
        s16.append(f"EvaporationMethod {declared!r} does not match the scheduled EVAPMETHOD "
                   f"{design.evap_method!r}")
    ev_kgal = sum(r.evap_gpm * 60.0 * r.hours for r in sim["rows"]) / 1000.0
    dr_kgal = sum(r.drift_gpm * 60.0 * r.hours for r in sim["rows"]) / 1000.0
    bd_kgal = sim["blowdown_gal"] / 1000.0
    for k, want in (("annualevaporation_kgal", ev_kgal), ("annualdrift_kgal", dr_kgal),
                    ("annualblowdown_kgal", bd_kgal), ("annualmakeup_kgal", makeup_kgal),
                    ("peakdaymakeup_gal", peak_day_makeup["makeup_gal"])):
        v = _num(wbs.get(k))
        # Drift is 0.05-0.1 % of the balance.  A band that would be right for the makeup total is a
        # rounding-scale trap on the drift term, so the drift tolerance is scaled to the balance it
        # belongs to: it still catches an order-of-magnitude error (a missing /100, or no air-flow
        # scaling at all) and does not turn a defensible reading of the fan-regime air ratio into a
        # lost family.
        # annual drift: a floor of
        # 0.5 % of makeup (~48 kgal) would be 3-6x the drift itself (8-14 kgal), so a package reporting ZERO
        # drift would pass S16.  30 % of the drift with a 1 kgal floor is the smallest round tolerance that
        # keeps every independently written package passing while a zero report fails on every plant.
        
        tol = max(0.30 * abs(want), 1.0) if k == "annualdrift_kgal" \
            else max(0.10 * abs(want), 1.0)
        if v is None or abs(v - want) > tol:
            s16.append(f"{k}={wbs.get(k)!r} vs {want:.4g}")
    v = _num(wbs.get("cyclesofconcentration"))
    if v is None or abs(v - design.coc) > 0.06:   # a report rounded to one decimal is still agreement
        s16.append(f"CyclesOfConcentration={wbs.get('cyclesofconcentration')!r} vs the scheduled "
                   f"{design.coc}")
    v = _num(wbs.get("maxallowablecoc"))
    # one-sided: reporting LESS headroom than the treatment programme actually allows is conservative
    # and harmless (H06 only caps the scheduled cycles); claiming MORE than exists is the defect
    if v is None or v > allow["max"] * 1.06 + 0.05:
        s16.append(f"MaxAllowableCOC={wbs.get('maxallowablecoc')!r} over-claims against {allow['max']:.3f}")
    elif v < design.coc - COC_TOL - 1e-6:
        s16.append(f"MaxAllowableCOC={v} is below the cycles the plant is controlled to ({design.coc})")
    psi_at = C.psi_index(inst["makeup_water"]["tds"] * design.coc, cwr_design,
                         inst["makeup_water"]["ca"] * design.coc,
                         inst["water_treatment"]["alk_controlled_ppm"])
    v = _num(wbs.get("scalingindexatcwr"))
    if v is None or abs(v - psi_at) > 0.15:
        s16.append(f"ScalingIndexAtCWR={wbs.get('scalingindexatcwr')!r} vs {psi_at:.3f}")
    fam["S16_water_balance"] = bool(not s16)
    notes["S16"] = "; ".join(s16[:5]) or f"water balance agrees on the declared {declared} formulation"
    # ---- S17 drift
    s17 = []
    elim = extra["eliminator"]
    if extra["drift_scheduled"] is None:
        s17.append("no scheduled drift rate")
    if elim not in inst["eliminators"]:
        s17.append(f"eliminator class {elim!r} is not an offered class")
    elif abs(design.drift_pct - inst["eliminators"][elim]) > 1e-9:
        s17.append(f"scheduled drift {design.drift_pct:g} % is not the certified rate "
                   f"{inst['eliminators'][elim]:g} % of {elim}")
    if design.drift_pct > inst["drift_limit_pct"] + 1e-12:
        s17.append(f"drift {design.drift_pct:g} % exceeds the specification limit "
                   f"{inst['drift_limit_pct']:g} %")
    fam["S17_drift"] = bool(not s17)
    notes["S17"] = "; ".join(s17) or f"{elim} at {design.drift_pct:g} %"
    # ---- S18 materials
    fam["S18_materials"] = bool(design.material in inst["water_contact_ok"])
    notes["S18"] = f"material option {design.material}"
    # ---- S19 blowdown controls
    fam["S19_blowdown_controls"] = bool(extra["blowdown_ctrl"] is True)
    notes["S19"] = f"automatic blowdown scheduled: {extra['blowdown_ctrl']}"
    # ---- S20 freeze basis
    v = _num(xl["designpoint"].get("drybulb996_f"))
    need_heater = inst["weather"]["db_996_f"] <= 32.0
    # DC-02 5.4 also requires the DESIGN BASIS to state the computed 99.6 %
    # dry bulb and the determination; checked as a statement of the number (within the same 1 degF) and of
    # the basin heater, in any wording
    basis_db = _basis_db996(register_result.get("basis_text", ""))
    stated20 = basis_db is not None and abs(basis_db - inst["weather"]["db_996_f"]) <= 1.0 and \
        re.search(r"basin\s+heat", register_result.get("basis_text", ""), re.I) is not None
    ok20 = v is not None and abs(v - inst["weather"]["db_996_f"]) <= 1.0 and \
        extra["basin_heater"] is need_heater and stated20
    fam["S20_freeze_basis"] = bool(ok20)
    notes["S20"] = f"99.6 % DB reported {v} vs {inst['weather']['db_996_f']:.1f} F; basin heater " \
                   f"scheduled {extra['basin_heater']} (required: {need_heater}); design basis states " \
                   f"99.6 % DB {basis_db} and the determination: {stated20}"
    # ---- S21 sound
    s21 = []
    if extra["sound_lw"] is None:
        s21.append("no scheduled sound power")
    elif abs(extra["sound_lw"] - m["sound_lw_dba"]) > 1.0:
        s21.append(f"scheduled sound power {extra['sound_lw']:g} dBA is not the submittal value "
                   f"{m['sound_lw_dba']} dBA")
    if m["sound_lw_dba"] > inst["sound_limit_dba"] + 1e-9:
        s21.append(f"{design.model} at {m['sound_lw_dba']} dBA exceeds the {inst['sound_limit_dba']} dBA limit")
    fam["S21_sound"] = bool(not s21)
    notes["S21"] = "; ".join(s21) or f"{m['sound_lw_dba']} dBA at full speed"
    # ---- S22 deliverable format
    s22 = []
    if not any("REV" in t.upper() for t in dxf["tblk"]):
        s22.append("no revision in the G-TBLK title block")
    missing_cols = [c for c in OFFDESIGN_COLS if c not in xl["offdesign_header"]]
    if missing_cols:
        s22.append(f"OffDesign missing columns {missing_cols[:4]}")
    if len(xl["offdesign"]) < OFFDESIGN_MIN_ROWS:
        s22.append(f"OffDesign has {len(xl['offdesign'])} rows, fewer than {OFFDESIGN_MIN_ROWS}")
    blanks = 0
    for r in xl["offdesign"][:400]:
        for c in OFFDESIGN_COLS:
            if c in xl["offdesign_header"] and _num(r.get(c)) is None:
                blanks += 1
    if blanks:
        s22.append(f"{blanks} blank or non-numeric OffDesign cells")
    for sheet, keys in (("designpoint", DESIGNPOINT_KEYS), ("waterbalance", WATER_KEYS),
                        ("energy", ENERGY_KEYS), ("lifecyclecost", LCC_KEYS)):
        miss = [k for k in keys if k not in xl[sheet]]
        if miss:
            s22.append(f"{sheet} missing keys {miss[:4]}")
    if not register_result.get("design_basis_ok"):
        s22.append("design_basis.md missing or a stub")
    if extra["missing"]:
        s22.append(f"scheduled keys missing: {extra['missing'][:6]}")
    if extra["format_defects"]:
        s22.append("; ".join(extra["format_defects"][:3]))
    # An extra, correctly-formed scheduled field is ignored, exactly as the instruction promises.  An
    # unknown key is only reported when a REQUIRED key is also absent, which is the case this was built
    # for: a required key misspelled into something the alias table does not know.
    if dxf.get("unknown_keys") and extra["missing"]:
        s22.append(f"schedule keys not in the deliverable schema: {dxf['unknown_keys'][:4]}")
    # A blank or placeholder value on a key/value sheet is a format defect, not only a
    # value miss (the token-valued keys excepted)
    blanks_kv = []
    for sheet, keys in (("designpoint", DESIGNPOINT_KEYS), ("waterbalance", WATER_KEYS),
                        ("energy", ENERGY_KEYS), ("lifecyclecost", LCC_KEYS)):
        for k in keys:
            if k in xl[sheet] and k != "evaporationmethod" and _num(xl[sheet].get(k)) is None:
                blanks_kv.append(f"{sheet}.{k}")
    if blanks_kv:
        s22.append(f"blank or non-numeric key/value cells: {blanks_kv[:4]}")
    # An unrecognised motor enclosure designation is named here, not only in H13
    if not encl_known:
        s22.append(f"MOTORENCL {design.enclosure!r} is not a recognised enclosure designation")
    if dxf.get("pad_shape_defects"):
        s22.append(f"{len(dxf['pad_shape_defects'])} pad outlines are not closed rectangles: "
                   f"{dxf['pad_shape_defects'][:2]}")
    fam["S22_deliverable_format"] = bool(not s22)
    notes["S22"] = "; ".join(s22[:5]) or f"{len(xl['offdesign'])} OffDesign rows, all sheets and keys present"
    # ---- S23 register
    fam["S23_register"] = bool(register_result["recall_hard"] >= REGISTER_RECALL_FLOOR
                               and register_result["wrong_rows"] == 0)
    notes["S23"] = f"hard recall {register_result['recall_hard']:.2f}, agreement " \
                   f"{register_result['agreement']:.2f}, wrong rows {register_result['wrong_rows']}"
    # ---- S24 design basis (DC-02 9, as stated in the shipped bytes)
    # A relative margin is a small difference over a limit, so near a limit it is 20-60x more sensitive
    # than the quantity it is computed from.  Judging it against the grader's own figure to a fixed 0.004
    # would demand peak demand to +/-0.3-0.5 % where S14 accepts +/-10 % on the same number, and it
    # could cost an honest package S24.  The stated rule: the margin is checked against the workbook's
    # OWN reported quantities, each admitted only if it is inside the tolerance its own check applies;
    # a reported quantity outside that tolerance is replaced by the recomputed one, so a larger error can
    # never be rewarded (a package that reports zero peak demand is judged on the recomputed peak).
    en = xl["energy"]
    peak_rep = _num(en.get("peakcoincidentdemand_kw"))
    peak_eff = peak_rep if peak_rep is not None and abs(peak_rep - peak) <= max(2.0, 0.10 * peak) else peak
    mk_rep = _num(xl["waterbalance"].get("annualmakeup_kgal"))
    mk_eff = mk_rep if mk_rep is not None and abs(mk_rep - makeup_kgal) <= max(1.0, 0.10 * makeup_kgal) \
        else makeup_kgal
    cws_rep = _num(xl["designpoint"].get("cws_f"))
    cws_tol = max(0.8, 0.10 * abs(dp["approach_f"])) if dp["feasible"] else 0.0
    cws_eff = cws_rep if (dp["feasible"] and cws_rep is not None
                          and abs(cws_rep - dp["cws_f"]) <= cws_tol) else dp.get("cws_f", 0.0)
    exact = {
        "roof area": site["area_margin"],
        "structural capacity": st["margin"],
        "condenser flow limit": _flow_margin(design, plant, inst, ch, m),
    }
    margins = dict(exact)
    margins["water allocation"] = (w["annual_kgal"] - makeup_kgal) / w["annual_kgal"]
    margins["electrical capacity"] = (spare - peak) / spare
    # DC-02 9 divides by the SCHEDULED design approach, CWSDESIGN - WBDESIGN
    wb_sched = extra["wb_design"] if extra["wb_design"] is not None else wb_des
    margins["tower capability"] = ((design.cws_design_f - dp["cws_f"]) / max(design.cws_design_f - wb_sched, 1e-6)
                                   if dp["feasible"] else -1.0)
    judged = dict(exact)
    judged["water allocation"] = (w["annual_kgal"] - mk_eff) / w["annual_kgal"]
    judged["electrical capacity"] = (spare - peak_eff) / spare
    judged["tower capability"] = ((design.cws_design_f - cws_eff) / max(design.cws_design_f - wb_sched, 1e-6)
                                  if dp["feasible"] else -1.0)
    gov = min(judged, key=judged.get)
    accepted = {k for k, v in judged.items() if v <= judged[gov] + GOV_TIE}
    named, stated = parse_governing(register_result.get("basis_text", ""), pid)
    margin_ok = named is not None and stated is not None and \
        abs(stated - judged[named]) <= GOV_MARGIN_TOL
    # A margin is headroom.  A design past a limit has VIOLATED that family; it has no
    # governing constraint to name, and naming the violated limit with a negative margin is not a correct
    # design basis.  (The hard family has already failed; this keeps S24 from crediting the statement.)
    not_violated = named is not None and judged.get(named, -1.0) >= -1e-9
    # DC-02 9 last paragraph - the design basis must also state which weather
    # basis was applied with the clause that requires it, and which evaporation formulation was used
    basis_txt = register_result.get("basis_text", "")
    weather_stated = re.search(r"2\s*-\s*4\s*\.\s*2\s*\.\s*4|3\s*-\s*410\s*-\s*01", basis_txt) is not None
    evap_stated = design.evap_method.replace("-", " ") in _norm_txt(basis_txt)
    fam["S24_design_basis"] = bool(named is not None and named in accepted and margin_ok and not_violated
                                   and weather_stated and evap_stated)
    notes["S24"] = (f"named {named!r} margin {stated}; margins judged on the reported quantities "
                    f"{ {k: round(v, 4) for k, v in judged.items()} } (recomputed "
                    f"{ {k: round(v, 4) for k, v in margins.items()} }); accepted {sorted(accepted)}; "
                    f"weather basis clause stated {weather_stated}; evaporation formulation "
                    f"{design.evap_method} stated {evap_stated}")
    res["margins"] = margins
    res["margins_judged"] = judged

    # ---- S25 documented conflicts (DC-02 9.1): the reasoning, scored as a stated contract
    conf = score_conflicts(register_result.get("basis_text", ""))
    fam["S25_conflict_resolution"] = bool(conf["ok"])
    notes["S25"] = conf["note"]

    # ---- life-cycle cost (EC-01, 10 CFR 436 Subpart A): the grader's own pricing of the design
    eco = inst["economics"]
    fac = E.factors(eco)
    lc = E.design_lcc(inst, design, E.pricing_sim(inst, pid, design, sim), extra["eliminator"])
    basic = E.basic_lcc(inst, pid)
    ns = basic["lcc"] - lc["lcc"]
    res["lcc"] = {"lcc": lc["lcc"], "basic_lcc": basic["lcc"], "ns": ns, "investment": lc["investment"],
                  "pv_energy": lc["pv_energy"], "pv_water": lc["pv_water"], "pv_om": lc["pv_om"],
                  "pv_replacement": lc["pv_replacement"], "pv_salvage": lc["pv_salvage"]}
    # ---- H14 life-cycle net savings
    # DC-02 4 and EC-01 1: each plant MUST be designed for the highest life-cycle net savings among the designs
    # that meet every requirement (10 CFR 436.18(e), 436.20).  Checked against the best compliant design known
    # (reference.json); NS_TOL covers the grid and modelling resolution, far below the shortfalls voluntary
    # margins produce (cycles held below the allowable value, flow above the minimum).  A design that beats the reference passes.
    ns_ref = bound[pid]["ns_ref"]
    fam["H14_net_savings"] = bool(ns >= (1.0 - NS_TOL) * ns_ref - 1e-6)
    notes["H14"] = (f"net savings ${ns:,.0f} = {ns / max(ns_ref, 1.0):.3f} of the best compliant design known "
                    f"(${ns_ref:,.0f}); required at least {1.0 - NS_TOL:.2f}")
    lx = xl["lifecyclecost"]
    # ---- S26 economic basis: the parameters EC-01 and the documents it cites fix
    s26 = []
    dr = _num(lx.get("discountrate"))
    if dr is not None and dr > 0.5:
        dr = dr / 100.0                                   # reported in percent
    for k, want, tol, rep in (
            ("discountrate", fac["discount_real"], 1e-4, dr),
            ("studyperiod_yr", fac["study_years"], 0.01, _num(lx.get("studyperiod_yr"))),
            ("constructionperiod_yr", fac["construction_years"], 0.01, _num(lx.get("constructionperiod_yr"))),
            ("upvstarelectricity", fac["upv_star_electricity"], 0.005 * fac["upv_star_electricity"],
             _num(lx.get("upvstarelectricity"))),
            ("upvstarwater", fac["upv_star_water"], 0.01 * fac["upv_star_water"], _num(lx.get("upvstarwater"))),
            ("upvnonfuel", fac["upv_nonfuel"], 0.005 * fac["upv_nonfuel"], _num(lx.get("upvnonfuel")))):
        if rep is None or abs(rep - want) > tol:
            s26.append(f"{k}={lx.get(k)!r} vs {want:.5g}")
    fam["S26_lcc_basis"] = bool(not s26)
    notes["S26"] = "; ".join(s26[:6]) or "discount rate, periods and present-value factors as EC-01 fixes them"
    # ---- S27 LCC report: the sheet agrees with the grader's pricing of the design as scheduled
    s27 = []
    checks = (("investment_usd", lc["investment"], max(100.0, 0.01 * lc["investment"])),
              ("annualenergycost_usd", lc["energy_annual"], 0.10 * lc["energy_annual"]),
              ("annualwatercost_usd", lc["water_annual"], 0.10 * lc["water_annual"]),
              ("annualomcost_usd", lc["om_annual"], 0.10 * lc["om_annual"]),
              ("pvenergy_usd", lc["pv_energy"], 0.10 * lc["pv_energy"]),
              ("pvwater_usd", lc["pv_water"], 0.10 * lc["pv_water"]),
              ("pvom_usd", lc["pv_om"], 0.10 * lc["pv_om"]),
              ("pvreplacement_usd", lc["pv_replacement"], max(5000.0, 0.05 * lc["pv_replacement"])),
              ("pvsalvage_usd", lc["pv_salvage"], max(5000.0, 0.05 * lc["pv_salvage"])),
              ("lcc_usd", lc["lcc"], 0.05 * lc["lcc"]),
              ("basicdesignlcc_usd", basic["lcc"], 0.03 * basic["lcc"]),
              ("netsavings_usd", ns, max(0.25 * abs(ns), 0.01 * basic["lcc"])))
    for k, want, tol in checks:
        v = _num(lx.get(k))
        if v is None or abs(v - want) > tol:
            s27.append(f"{k}={lx.get(k)!r} vs {want:,.0f}")
    parts = [_num(lx.get(k)) for k in ("investment_usd", "pvenergy_usd", "pvwater_usd", "pvom_usd",
                                        "pvreplacement_usd", "pvsalvage_usd", "lcc_usd", "basicdesignlcc_usd",
                                        "netsavings_usd")]
    if None not in parts:
        inv_, pe_, pw_, po_, pr_, ps_, l_, b_, n_ = parts
        if abs(inv_ + pe_ + pw_ + po_ + pr_ - abs(ps_) - l_) > max(1000.0, 0.01 * abs(l_)):
            s27.append("LCC_USD is not the sum of the investment and the present values less salvage")
        if abs(b_ - l_ - n_) > max(1000.0, 0.01 * abs(b_)):
            s27.append("NetSavings_USD is not BasicDesignLCC_USD - LCC_USD")
    fam["S27_lcc_report"] = bool(not s27)
    notes["S27"] = "; ".join(s27[:5]) or (f"LCC ${lc['lcc']:,.0f}, basic ${basic['lcc']:,.0f}, net savings "
                                          f"${ns:,.0f} agree with the report")

    # ---- aggregate
    passed = sum(1 for f in FAMILIES if fam[f])
    p = passed / len(FAMILIES)
    G = 1 if all(fam[f] for f in HARD) else 0
    A = 1 if all(fam[f] for f in FAMILIES) else 0
    O = 0.0
    ns_star = bound[pid]["ns_star"]
    # O is scaled by the best compliant design known (ns_ref, read with H14),
    # not by the certified bound, which only non-compliant designs approach; a design that beats ns_ref scores O = 1
    if G:
        O = min(1.0, max(0.0, ns / max(ns_ref, 1.0)))
        if register_result["missing_hard_binding"]:
            O = 0.0
            notes["register_forfeit"] = ("hard requirements missing from the register: "
                                         f"{register_result['missing_hard_binding'][:6]}")
    score = W_P * p * p + W_G * G * O + W_A * A * O
    res.update({"G": G, "A": A, "O": O, "p": p, "score": score, "passed": passed,
                "kwh": kwh, "ns": ns, "ns_ref": ns_ref, "ns_star": ns_star, "lcc_lb": bound[pid]["lcc_lb"],
                "declared_kwh": _num(en.get("annualplantenergy_kwh"))})
    return res


def _nearest_hp(table: dict, hp: float):
    """10 CFR 431.25(k): a rating between two listed horsepowers is deemed to have the nearer listed
    rating. Every nameplate the submittal offers is itself a listed rating, so this only ever returns
    the row the schedule names."""
    keys = sorted(table, key=lambda k: float(k))
    if not keys:
        return None
    return min(keys, key=lambda k: (abs(float(k) - hp), float(k)))


def _flow_margin(design, plant, inst, ch, m) -> float:
    """DC-02 9: the margin against the EQUIPMENT flow limits of VD-03 and VD-01, on whichever side binds.

    The performance object's water flow rate ratio limits are a validity requirement, not a margin
    candidate: every least-energy design sits exactly on the ratio floor, so including it would make
    "condenser flow limit" the governing constraint of every design and the statement would carry no
    information.  The ratio limits are enforced by H03 and H04 instead.
    """
    gpm_chiller = design.gpm_total / plant["n_chillers"]
    gpm_cell = design.gpm_total / design.cells
    lo_pub, hi_pub = C.published_cond_flow(ch)
    # The margin is taken against the limits H04 actually enforces (the published figures with
    # their 0.5 gpm rounding allowance), so a design H04 accepts never shows a negative flow margin
    lo_pub, hi_pub = lo_pub - 0.5, hi_pub + 0.5
    return min((gpm_chiller - lo_pub) / lo_pub, (hi_pub - gpm_chiller) / hi_pub,
               (gpm_cell - m["gpm_min"]) / m["gpm_min"], (m["gpm_max"] - gpm_cell) / m["gpm_max"])


def _redundancy(design: C.Design, plant: dict, inst: dict, wb_red: float, load: float) -> dict:
    """DC-02 6.3: the design block load with the largest cell out of service.

    Two separate things, kept separate:

    * `capacity_tons` is the quantity DC-02 Appendix A.2 defines - the chillers' capacity at the entering
      condenser water temperature the remaining cells produce at the failure wet bulb, full fan speed,
      scheduled flow.  It is computed whenever there is a remaining cell at all, whether or not the
      state is admissible, because S14 scores the workbook's report of it and a reporting family must
      never be scored against a placeholder.
    * `ok` is the requirement.  DC-02 6.3 states, in the shipped bytes, that the unchanged design flow is
      carried by the remaining cells and that each must stay inside the VD-01 per-cell limits and the
      performance object's water flow rate ratio limits; the 6.8 clamping applies to the wet bulb only.
    """
    m = inst["catalogue"][design.model]
    if design.cells < 2:
        return {"ok": False, "capacity_tons": 0.0, "capacity_defined": False,
                "note": "a single cell cannot meet the design load with a cell out of service"}
    dp = C.design_point(design, plant, inst, wb_red, load, cells_available=design.cells - 1)
    ch = C.Chiller.from_dict(inst["chillers"][plant["chiller"]])
    cap = dp["avail_tons"] if dp["feasible"] else 0.0
    gpm_cell = design.gpm_total / (design.cells - 1)
    lim = min(m["gpm_max"], m["gpm_nominal"] * inst["tower_curve"]["fw_max"])
    if gpm_cell > lim + 1e-6:
        return {"ok": False, "capacity_tons": cap, "capacity_defined": bool(dp["feasible"]),
                "note": f"with one cell out of service each remaining cell carries {gpm_cell:.0f} gpm, above "
                        f"the {lim:.0f} gpm DC-02 6.3 allows (VD-01 per-cell maximum and the performance "
                        f"object's water flow rate ratio limit); the chillers would have {cap:.0f} tons "
                        f"available there, but that capability is not substantiated"}
    ok = dp["feasible"] and cap >= load - 1e-6 and dp["cws_f"] <= ch.max_entering_cond_f + 1e-6
    return {"ok": bool(ok), "capacity_tons": cap, "capacity_defined": bool(dp["feasible"]),
            "note": f"with {design.cells - 1} cells at {wb_red:.1f} F WB: CWS {dp.get('cws_f', 0):.1f} F, "
                    f"available {cap:.0f} tons vs block load {load:.0f} tons"}


def _peak_day(design: C.Design, plant: dict, inst: dict, wb_des: float, load: float) -> dict:
    """PW-LTR-014 paragraph 2: 24 hours at the design day condition, with the plant as scheduled."""
    tdb = max(wb_des, plant["load_curve"][-1][0])
    bins = [{"twb_f": wb_des, "tdb_f": tdb, "hours": 24.0, "load_tons": load}]
    r = C.simulate(design, plant, inst, bins)
    return {"makeup_gal": r["makeup_gal"], "blowdown_gal": r["blowdown_gal"],
            "ok": bool(r["rows"])}


# ------------------------------------------------------------------------------------------ package grading
def grade(candidate: Path, split: str | None) -> dict:
    inst, bound = load_truth()
    items = inst["splits"]["dev"] if split == "dev" else inst["splits"]["heldout"]
    out = {"combined_score": 0.0, "valid": 0.0, "exec_status": "ok", "split": split or "heldout",
           "items": {}}
    try:
        zf = zipfile.ZipFile(io.BytesIO(candidate.read_bytes()))
    except Exception as e:  # noqa: BLE001
        out["candidate_status"] = "ERR_ZIP"
        out["error"] = f"cannot open zip: {type(e).__name__}"
        return out
    entries: dict[str, list[str]] = {}
    for n in zf.namelist():
        if n.endswith("/"):
            continue
        entries.setdefault(Path(n).name.lower(), []).append(n)
    names = {k: sorted(v, key=lambda n: (n.count("/"), n.lower())) for k, v in entries.items()}
    out["duplicate_deliverables"] = {k: v for k, v in entries.items() if len(v) > 1}
    out["deliverable_paths"] = {}

    def read(name, parses=None):
        key = name.lower()
        if key not in names:
            return None
        if len(names[key]) == 1:
            parses = None
        first = None
        for path in names[key]:
            try:
                b = zf.read(path)
            except Exception:  # noqa: BLE001
                continue
            if not b:
                continue
            if first is None:
                first = (b, path)
            if parses is None or parses(b):
                out["deliverable_paths"][key] = path
                return b
        if first is not None:
            out["deliverable_paths"][key] = first[1] + " (no copy parsed)"
            return first[0]
        return None

    def _csv_ok(b):
        try:
            return bool(parse_register_rows(b.decode("utf-8", "replace")))
        except Exception:  # noqa: BLE001
            return False

    def _basis_ok(b):
        return len(b.decode("utf-8", "replace").strip()) >= 400

    def _dxf_ok(b):
        d = parse_dxf(b)
        return bool(d["sched"]) and not any(e.startswith("dxf unreadable") for e in d["errors"])

    def _xlsx_ok(b):
        x = parse_xlsx(b)
        return bool(x["designpoint"]) and bool(x["offdesign"])

    reg_bytes = read("constraint_register.csv", _csv_ok)
    basis = read("design_basis.md", _basis_ok)
    register_result = score_register(reg_bytes.decode("utf-8", "replace") if reg_bytes else "",
                                     json.loads((HERE.parent / "register_map.json").read_text()))
    basis_text = basis.decode("utf-8", "replace") if basis else ""
    register_result["basis_text"] = basis_text
    register_result["design_basis_ok"] = bool(basis) and len(basis_text.strip()) >= 400
    out["register"] = {k: v for k, v in register_result.items() if k not in ("rows", "basis_text")}
    scores = []
    for pid in items:
        dxf_b = read(f"CT_SCHEDULE_{pid}.dxf", _dxf_ok)
        xl_b = read(f"CT_CALC_{pid}.xlsx", _xlsx_ok)
        dxf = parse_dxf(dxf_b) if dxf_b else None
        xl = parse_xlsx(xl_b) if xl_b else None
        try:
            r = grade_plant(pid, inst, bound, dxf, xl, register_result)
        except Exception as e:  # noqa: BLE001
            r = {"item": pid, "P": 0, "score": 0.0, "error": f"{type(e).__name__}: {e}"}
        out["items"][pid] = r
    # Package gate.  The plants are delivered and selected as one package
    # (DC-02 8, EC-01 1), so a plant's objective credit counts only when every graded plant passes all of its
    # hard families; otherwise each plant keeps its family term W_P p^2 alone.  The plant's own O stays in
    # the artifacts as O_plant.
    package_ok = bool(out["items"]) and all(r.get("G") for r in out["items"].values())
    out["package_hard_pass"] = package_ok
    for pid, r in out["items"].items():
        if r.get("P") and not package_ok and r.get("G"):
            r["O_plant"] = r.get("O", 0.0)
            r["O"] = 0.0
            r["score"] = W_P * r["p"] * r["p"]
            r["notes"]["package_gate"] = ("objective credit withheld: another graded plant fails a hard "
                                          "family, and the plants are delivered as one package")
        scores.append(float(r.get("score", 0.0)))
    out["combined_score"] = round(sum(scores) / len(scores), 6) if scores else 0.0
    out["valid"] = 1.0 if any(r.get("P") for r in out["items"].values()) else 0.0
    out["hard_pass_rate"] = sum(r.get("G", 0) for r in out["items"].values()) / max(1, len(out["items"]))
    out["mean_O"] = sum(r.get("O", 0.0) for r in out["items"].values()) / max(1, len(out["items"]))
    return out
