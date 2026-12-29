#!/usr/bin/env python3
"""Building 4410 forward models — the three simulations whose results the project specifications must state.

Each model is the executable ground truth for one design concern.  The method each one implements is written out
for the solver in a generated basis memo shipped in `world_files/` (the memo states the method, never the answer):

  voltage drop / raceway fill   FDB-01 Feeder Design Basis          -> design_basis.xlsx sheet `Feeders`
  interior photometrics         PCB-01 Photometric Calculation Basis -> design_basis.xlsx sheet `Photometric`
  generator step loading        GSB-01 Generator Step-Load Basis     -> design_basis.xlsx sheet `StepLoad`

Every input is either geometry from `bim_model.py` (shipped as the IFC coordination model), a value from a
generated vendor data sheet, or a criterion from a shipped public-domain document.  Nothing here is typed in
from intuition: the grader re-runs these same functions against whatever design the solver declares.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
try:                       # builder tree: the geometry model itself
    import bim_model as bm          # noqa: E402
except ImportError:        # grading tree: the same geometry replayed from grading/data/geometry.json
    from . import geom as bm        # noqa: E402

# =============================================================================================== conductor data
# Generated vendor data sheet CDS-7 (copper, 600 V, XHHW-2, in steel or PVC conduit, 75 C).
# R and X are ohms per 1000 ft; `area` is the overall cross-sectional area of one insulated conductor (in^2);
# `amp75` is the 75 C ampacity of a single conductor in a raceway, not more than three current-carrying.
CONDUCTOR = {
    "12":  {"r": 2.00,  "x": 0.068, "area": 0.0181, "amp75": 20,  "ocpd": 20},
    "10":  {"r": 1.20,  "x": 0.063, "area": 0.0243, "amp75": 35,  "ocpd": 30},
    "8":   {"r": 0.78,  "x": 0.065, "area": 0.0437, "amp75": 50,  "ocpd": 50},
    "6":   {"r": 0.49,  "x": 0.064, "area": 0.0590, "amp75": 65,  "ocpd": 60},
    "4":   {"r": 0.31,  "x": 0.060, "area": 0.0814, "amp75": 85,  "ocpd": 85},
    "3":   {"r": 0.25,  "x": 0.059, "area": 0.0962, "amp75": 100, "ocpd": 100},
    "2":   {"r": 0.19,  "x": 0.057, "area": 0.1146, "amp75": 115, "ocpd": 110},
    "1":   {"r": 0.15,  "x": 0.057, "area": 0.1534, "amp75": 130, "ocpd": 125},
    "1/0": {"r": 0.12,  "x": 0.055, "area": 0.1825, "amp75": 150, "ocpd": 150},
    "2/0": {"r": 0.10,  "x": 0.054, "area": 0.2190, "amp75": 175, "ocpd": 175},
    "3/0": {"r": 0.077, "x": 0.052, "area": 0.2642, "amp75": 200, "ocpd": 200},
    "4/0": {"r": 0.062, "x": 0.051, "area": 0.3197, "amp75": 230, "ocpd": 225},
    "250": {"r": 0.052, "x": 0.052, "area": 0.3904, "amp75": 255, "ocpd": 250},
    "300": {"r": 0.044, "x": 0.051, "area": 0.4536, "amp75": 285, "ocpd": 300},
    "350": {"r": 0.038, "x": 0.050, "area": 0.5166, "amp75": 310, "ocpd": 300},
    "400": {"r": 0.033, "x": 0.049, "area": 0.5782, "amp75": 335, "ocpd": 350},
    "500": {"r": 0.027, "x": 0.048, "area": 0.6984, "amp75": 380, "ocpd": 400},
    "600": {"r": 0.023, "x": 0.048, "area": 0.8709, "amp75": 420, "ocpd": 450},
}
SIZE_ORDER = list(CONDUCTOR)

# Generated vendor data sheet RDS-1: raceway interior cross-sectional area, in^2, by trade size.
RACEWAY_AREA = {
    "EMT":  {0.5: 0.304, 0.75: 0.533, 1.0: 0.864, 1.25: 1.496, 1.5: 2.036, 2.0: 3.356, 2.5: 5.858,
             3.0: 8.846, 3.5: 11.545, 4.0: 14.753},
    "RMC":  {0.75: 0.549, 1.0: 0.887, 1.25: 1.526, 1.5: 2.071, 2.0: 3.408, 2.5: 4.866, 3.0: 7.499, 4.0: 12.882},
    "PVC40": {0.75: 0.480, 1.0: 0.799, 1.25: 1.526, 1.5: 2.071, 2.0: 3.291, 2.5: 4.695, 3.0: 7.268, 4.0: 12.554},
}
FILL_LIMIT = 0.40           # IES-26 4.6 (more than two conductors in a raceway)
PF = 0.90                   # design power factor, GLC-01 / FDB-01

# Raceway type per feeder as modelled (IES-26 4.5: underground and in-slab is PVC Schedule 40, the rest EMT;
# exposed in the mechanical and electrical rooms below 8 ft is RMC).
RACEWAY_TYPE = {f: "EMT" for f in bm.CONDUIT}
RACEWAY_TYPE.update({"MSB": "PVC40", "GEN-ATSL": "PVC40", "GEN-ATSE": "PVC40", "HM1": "RMC"})

# Calculated load on each feeder, amperes — from the panel schedules E-701 (connected load with the demand
# factors of GLC-01) and, for the transformer primaries, the transformer rating.
FEEDER_LOAD_A = {
    "MSB": 1250.0, "HM1": 310.0, "H1A": 165.0, "H2A": 150.0, "ATS-E": 208.0, "HE1": 185.0, "ATS-L": 60.0,
    "T-1A": 135.0, "LP1A": 312.0, "T-2A": 90.0, "LP2A": 208.0, "T-C1": 54.0, "LC1": 125.0,
    "T-E1": 54.0, "LE1": 125.0, "GEN-ATSL": 60.0, "GEN-ATSE": 208.0,
}
FEEDER_VOLTS = {f: (208.0 if f in ("LP1A", "LP2A", "LC1", "LE1") else 480.0) for f in FEEDER_LOAD_A}

# Maximum voltage drop, per cent of nominal.  UFC 3-501-01 3-2.7.1 sets 3 % feeder, 3 % branch, 5 % total for
# every feeder; the generated installation standard IES-26 4.7 tightens the emergency-system feeders to 2 %.
# (The VA PG-18-10 Lighting Design Manual is shipped as a distractor; its conflict is with the illuminance
# criteria of IES-26 11.6, not with these limits, and it does not govern an Army project either way.)
VD_FEEDER_MAX = 3.0
VD_FEEDER_MAX_EMERGENCY = 2.0
VD_TOTAL_MAX = 5.0
VD_BRANCH_ALLOWANCE = 3.0
EMERGENCY_FEEDERS = {"ATS-L", "GEN-ATSL", "T-E1", "LE1"}


def vd_limit(feeder: str) -> float:
    return VD_FEEDER_MAX_EMERGENCY if feeder in EMERGENCY_FEEDERS else VD_FEEDER_MAX


def vd_pct(feeder: str, sets: int, size: str, length_ft: float | None = None,
           load_a: float | None = None) -> float:
    """Three-phase feeder voltage drop, per cent of nominal, for `sets` parallel sets of `size` copper.

    VD = sqrt(3) * I * (R cos(theta) + X sin(theta)) * L / 1000 / sets, R and X from CDS-7 (FDB-01 para 3)."""
    c = CONDUCTOR[size]
    L = bm.route_length_ft(feeder) if length_ft is None else length_ft
    I = FEEDER_LOAD_A[feeder] if load_a is None else load_a
    sin_t = math.sqrt(max(0.0, 1 - PF * PF))
    drop = math.sqrt(3) * I * (c["r"] * PF + c["x"] * sin_t) * L / 1000.0 / max(1, sets)
    return 100.0 * drop / FEEDER_VOLTS[feeder]


TRADE_SIZES = [0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0]


def fill_pct(feeder: str, sets: int, size: str, raceway_in: float | None = None) -> float:
    """Raceway fill of one raceway of the modelled run: each parallel set occupies one raceway and carries
    3 phase conductors, 1 neutral and 1 equipment grounding conductor (FDB-01 para 4; the EGC is one catalogue
    size smaller for 250 kcmil and larger).  A design with more sets than the run has raceways is infeasible."""
    trade, n_raceways = bm.CONDUIT[feeder]
    if raceway_in is not None:
        trade = raceway_in
    rt = RACEWAY_TYPE[feeder]
    interior = RACEWAY_AREA[rt].get(trade)
    if not interior:
        return 999.0
    egc = size if SIZE_ORDER.index(size) < SIZE_ORDER.index("250") else SIZE_ORDER[SIZE_ORDER.index(size) - 1]
    per_set = 4 * CONDUCTOR[size]["area"] + CONDUCTOR[egc]["area"]
    if sets > n_raceways:                 # one parallel set per raceway; the run has only so many
        return 999.0
    return 100.0 * per_set / interior


def ampacity_a(sets: int, size: str) -> float:
    return sets * CONDUCTOR[size]["amp75"]


def feeder_feasible(feeder: str, sets: int, size: str, raceway_in: float | None = None) -> tuple[bool, dict]:
    v = vd_pct(feeder, sets, size)
    f = fill_pct(feeder, sets, size, raceway_in)
    a = ampacity_a(sets, size)
    ok = (v <= vd_limit(feeder) + 1e-9 and f <= FILL_LIMIT * 100 + 1e-9
          and a >= FEEDER_LOAD_A[feeder] - 1e-9 and sets <= bm.CONDUIT[feeder][1])
    return ok, {"vd_pct": round(v, 3), "fill_pct": round(f, 2), "ampacity_a": a,
                "load_a": FEEDER_LOAD_A[feeder], "length_ft": round(bm.route_length_ft(feeder), 2),
                "vd_limit": vd_limit(feeder),
                "raceway_in": raceway_in if raceway_in is not None else bm.CONDUIT[feeder][0]}


def modelled_raceway_adequate(feeder: str) -> bool:
    """True when at least one catalogue conductor satisfies ampacity, voltage drop and fill in the raceway the
    coordination model shows.  Where it is False the model is in error and the design must call for a larger
    raceway (FDB-01 para 5) — the solver has to detect that from the geometry, not be told."""
    return any(feeder_feasible(feeder, sets, size)[0]
               for sets in range(1, bm.CONDUIT[feeder][1] + 1) for size in SIZE_ORDER)


def required_raceway_in(feeder: str) -> float:
    """The smallest trade size in which this feeder can be made compliant (equals the modelled size when the
    model is adequate)."""
    if modelled_raceway_adequate(feeder):
        return bm.CONDUIT[feeder][0]
    for t in TRADE_SIZES:
        if t <= bm.CONDUIT[feeder][0]:
            continue
        if any(feeder_feasible(feeder, sets, size, t)[0]
               for sets in range(1, bm.CONDUIT[feeder][1] + 1) for size in SIZE_ORDER):
            return t
    raise SystemExit(f"{feeder}: no raceway size makes this feeder compliant")


def min_feasible(feeder: str) -> tuple[int, str, dict]:
    """Smallest total copper that satisfies ampacity, voltage drop and raceway fill for this feeder, in the
    raceway the design requires — the certified bound for the conductor-economy objective (exhaustive over the
    catalogue)."""
    rw = required_raceway_in(feeder)
    best = None
    for sets in range(1, bm.CONDUIT[feeder][1] + 1):
        for size in SIZE_ORDER:
            ok, info = feeder_feasible(feeder, sets, size, rw)
            if not ok:
                continue
            cu = sets * CONDUCTOR[size]["area"] * bm.route_length_ft(feeder)
            if best is None or cu < best[0]:
                best = (cu, sets, size, info)
    if best is None:
        raise SystemExit(f"{feeder}: no feasible conductor in the required raceway")
    return best[1], best[2], best[3]


# =============================================================================================== photometrics
# Generated luminaire catalogue (E-501 and the .ies photometric files shipped in 40_product_data/photometrics/).
# `rated_lm` is the rated lamp lumens written in the LM-63 header; `eff` is the luminaire efficiency, so the
# candela table integrates to rated_lm * eff — the value PCB-01 requires the calculation to use.
LUMINAIRE = {
    "L1": {"desc": "2 ft by 4 ft recessed LED troffer", "rated_lm": 4000, "eff": 0.95, "watts": 30.0,
           "exp": 1.4, "azi": 0.12, "phis": (0.0, 45.0, 90.0)},
    "L2": {"desc": "2 ft by 2 ft recessed LED troffer", "rated_lm": 2800, "eff": 0.95, "watts": 21.0,
           "exp": 1.3, "azi": 0.0, "phis": (0.0,)},
    "L3": {"desc": "4 ft suspended linear LED, direct", "rated_lm": 4800, "eff": 0.95, "watts": 36.0,
           "exp": 1.1, "azi": 0.18, "phis": (0.0, 45.0, 90.0)},
    "L4": {"desc": "6 in recessed LED downlight", "rated_lm": 1500, "eff": 0.95, "watts": 14.0,
           "exp": 3.2, "azi": 0.0, "phis": (0.0,)},
    "L5": {"desc": "4 ft surface LED strip", "rated_lm": 5200, "eff": 0.95, "watts": 40.0,
           "exp": 0.9, "azi": 0.22, "phis": (0.0, 45.0, 90.0)},
}
THETAS = tuple(float(t) for t in range(0, 95, 5))


def _shape(lt: str, theta: float, phi: float) -> float:
    s = LUMINAIRE[lt]
    if theta >= 90.0:
        return 0.0
    return math.cos(math.radians(theta)) ** s["exp"] * (1.0 + s["azi"] * math.cos(2 * math.radians(phi)))


_CT_CACHE: dict[str, dict] = {}


def candela_table(lt: str) -> dict[float, list[float]]:
    """{horizontal angle: [candela at each of THETAS]}, scaled so the integrated flux is rated_lm * eff."""
    if lt in _CT_CACHE:
        return _CT_CACHE[lt]
    s = LUMINAIRE[lt]
    raw = {p: [_shape(lt, t, p) for t in THETAS] for p in s["phis"]}
    flux = zonal_flux(raw)
    k = (s["rated_lm"] * s["eff"]) / flux
    _CT_CACHE[lt] = {p: [round(v * k, 1) for v in vals] for p, vals in raw.items()}
    return _CT_CACHE[lt]


def zonal_flux(table: dict[float, list[float]]) -> float:
    """Luminous flux of an LM-63 candela table, by the method PCB-01 para 2 states: for each vertical angle take
    the mean of the candela values over the horizontal angles (trapezoidal over 0-90 deg, quadrant symmetry),
    then sum 2*pi*(cos t1 - cos t2) times the mean of the two bounding zonal averages."""
    phis = sorted(table)
    mean = []
    for i in range(len(THETAS)):
        if len(phis) == 1:
            mean.append(table[phis[0]][i])
        else:
            acc = 0.0
            for a, b in zip(phis, phis[1:]):
                acc += (table[a][i] + table[b][i]) / 2.0 * (b - a)
            mean.append(acc / (phis[-1] - phis[0]))
    tot = 0.0
    for j in range(len(THETAS) - 1):
        t1, t2 = math.radians(THETAS[j]), math.radians(THETAS[j + 1])
        tot += 2 * math.pi * (math.cos(t1) - math.cos(t2)) * (mean[j] + mean[j + 1]) / 2.0
    return tot


def intensity(table: dict[float, list[float]], theta: float, phi: float) -> float:
    """Bilinear interpolation of the candela table at (theta, phi); phi folded into 0-90 by quadrant symmetry."""
    if theta >= 90.0:
        return 0.0
    phi = abs(phi) % 180.0
    if phi > 90.0:
        phi = 180.0 - phi
    phis = sorted(table)
    if len(phis) == 1:
        rows = [table[phis[0]]]
        wts = [1.0]
    else:
        hi = next((p for p in phis if p >= phi), phis[-1])
        lo = max([p for p in phis if p <= phi], default=phis[0])
        if hi == lo:
            rows, wts = [table[lo]], [1.0]
        else:
            f = (phi - lo) / (hi - lo)
            rows, wts = [table[lo], table[hi]], [1 - f, f]
    j = min(int(theta // 5), len(THETAS) - 2)
    ft = (theta - THETAS[j]) / 5.0
    return sum(w * (r[j] * (1 - ft) + r[j + 1] * ft) for r, w in zip(rows, wts))


# Room finish schedule A-601 (generated): surface reflectances by space kind.
REFLECTANCE = {
    "office": (0.80, 0.50, 0.20), "open_office": (0.80, 0.50, 0.20), "conference": (0.80, 0.50, 0.20),
    "training": (0.80, 0.50, 0.20), "lobby": (0.80, 0.45, 0.20), "break": (0.80, 0.50, 0.20),
    "corridor": (0.80, 0.50, 0.20), "toilet": (0.80, 0.60, 0.20), "janitor": (0.50, 0.50, 0.20),
    "storage": (0.50, 0.30, 0.20), "mechanical": (0.50, 0.30, 0.20), "electrical": (0.50, 0.30, 0.20),
    "communications": (0.80, 0.50, 0.20),
}
# Light loss factor and calculation grid: UFGS 26 51 00 PART 1, "Computer-generated Photometric Plans" —
# LLF 0.81 for LED luminaires, horizontal illuminance on a grid no coarser than one foot, uniformity taken as
# the ratio of average to minimum calculated illuminance, every target carrying a 10 per cent margin of error.
LLF_LED = 0.81
MARGIN = 0.10
WORKPLANE_FT = 2.5
GRID_SPACING_FT = 1.0
GRID_OFFSET_FT = 0.5

# Maintained illuminance targets and maximum uniformity ratio — generated installation standard IES-26 11.6.
TARGET_FC = {"office": 30, "open_office": 30, "conference": 30, "training": 30, "lobby": 20, "break": 20,
             "corridor": 10, "toilet": 10, "janitor": 10, "storage": 10, "electrical": 20, "mechanical": 20,
             "communications": 30}
UNIFORMITY_MAX = {"office": 3.0, "open_office": 3.0, "conference": 3.0, "training": 3.0, "lobby": 4.0,
                  "break": 4.0, "corridor": 4.0, "toilet": 4.0, "janitor": 6.0, "storage": 6.0,
                  "electrical": 4.0, "mechanical": 4.0, "communications": 3.0}
# Interior lighting power density cap, whole building, W/sf — IES-26 11.7 (building area method, office)
LPD_CAP_BUILDING = 0.285


def llf(kind: str) -> float:
    return LLF_LED


def grid_points(sp: bm.Space) -> list[tuple[float, float]]:
    def axis(a0, extent):
        n = int(math.floor((extent - 2 * GRID_OFFSET_FT) / GRID_SPACING_FT)) + 1
        return [a0 + GRID_OFFSET_FT + GRID_SPACING_FT * i for i in range(max(1, n))]
    return [(x, y) for y in axis(sp.y, sp.d) for x in axis(sp.x, sp.w)]


def photometry(sp: bm.Space, lum_type: str | None = None, qty: int | None = None) -> dict:
    """Average maintained illuminance, minimum and uniformity on the work plane of one space (PCB-01 para 5).

    Direct component: inverse-square-cosine from every luminaire in the space, with the candela value
    interpolated from the .ies table at the vertical angle from nadir and the horizontal angle measured from
    the luminaire's long axis (+X for every modelled luminaire).
    Interreflected component: the flux that does not reach the work plane directly, redistributed by the
    room's average reflectance -- E_i = rho/(1-rho) * (PHI*LLF - E_dir_avg*A_wp) / A_room.
    """
    lt = lum_type or sp.lum_type
    n = sp.qty if qty is None else qty
    tbl = candela_table(lt)
    F = llf(sp.kind)
    pts = grid_points(sp)
    # luminaire positions: the modelled grid if the quantity is unchanged, otherwise a re-laid-out uniform grid
    if qty is None or qty == sp.qty:
        lums = sp.luminaire_xy()
    else:
        cols = max(1, int(round(math.sqrt(n * sp.w / max(sp.d, 1e-6)))))
        cols = min(cols, n)
        rows = max(1, int(math.ceil(n / cols)))
        lums = [(sp.x + sp.w * (c + 0.5) / cols, sp.y + sp.d * (r + 0.5) / rows)
                for r in range(rows) for c in range(cols)][:n]
    h = sp.lum_z - WORKPLANE_FT
    if h <= 0:
        return {"avg_fc": 0.0, "min_fc": 0.0, "uniformity": 99.0, "n": n, "watts": 0.0}
    vals = []
    for (px, py) in pts:
        e = 0.0
        for (lx, ly) in lums:
            dx, dy = px - lx, py - ly
            d2 = dx * dx + dy * dy
            dist = math.sqrt(d2 + h * h)
            theta = math.degrees(math.atan2(math.sqrt(d2), h))
            phi = math.degrees(math.atan2(abs(dy), abs(dx))) if d2 > 1e-12 else 0.0
            e += intensity(tbl, theta, phi) * (h / dist) / (dist * dist)
        vals.append(e * F)
    a_wp = sp.area
    e_dir = sum(vals) / len(vals)
    phi_tot = zonal_flux(tbl) * n * F
    rho_c, rho_w, rho_f = REFLECTANCE[sp.kind]
    a_room = 2 * sp.area + 2 * sp.ceiling * (sp.w + sp.d)
    rho = (rho_c * sp.area + rho_f * sp.area + rho_w * 2 * sp.ceiling * (sp.w + sp.d)) / a_room
    lost = max(0.0, phi_tot - e_dir * a_wp)
    e_ind = rho / (1 - rho) * lost / a_room
    avg = e_dir + e_ind
    mn = min(vals) + e_ind
    return {"avg_fc": avg, "min_fc": mn, "uniformity": (avg / mn if mn > 1e-9 else 99.0), "n": n,
            "watts": n * LUMINAIRE[lt]["watts"], "e_direct": e_dir, "e_indirect": e_ind,
            "target_fc": TARGET_FC[sp.kind], "uniformity_max": UNIFORMITY_MAX[sp.kind],
            "lpd": n * LUMINAIRE[lt]["watts"] / sp.area}


def space_feasible(sp: bm.Space, lum_type: str, qty: int) -> tuple[bool, dict]:
    r = photometry(sp, lum_type, qty)
    ok = (r["avg_fc"] >= TARGET_FC[sp.kind] * (1 - MARGIN) - 1e-9) and \
         (r["uniformity"] <= UNIFORMITY_MAX[sp.kind] * (1 + MARGIN) + 1e-9)
    return ok, r


def min_power_space(sp: bm.Space, types=("L1", "L2", "L3", "L4", "L5")) -> tuple[str, int, float, dict]:
    """Least connected lighting power that meets this space's illuminance target and uniformity limit, over the
    catalogue and quantity -- the per-space term of the certified bound for the lighting-power objective."""
    best = None
    for lt in types:
        for qty in range(1, 241):
            ok, r = space_feasible(sp, lt, qty)
            if not ok:
                continue
            w = qty * LUMINAIRE[lt]["watts"]
            if best is None or w < best[2]:
                best = (lt, qty, w, r)
            break          # illuminance is monotone in qty, so the first feasible qty is the cheapest for lt
    return best


def building_lpd(design: dict[str, tuple[str, int]] | None = None) -> dict:
    """Whole-building interior lighting power density, W/sf (IES-26 11.7 building area method)."""
    tw = 0.0
    for sp in bm.SPACES:
        lt, q = design.get(sp.number, (sp.lum_type, sp.qty)) if design else (sp.lum_type, sp.qty)
        tw += q * LUMINAIRE[lt]["watts"]
    area = sum(s.area for s in bm.SPACES)
    return {"watts": tw, "area_sf": area, "lpd": tw / area, "cap": LPD_CAP_BUILDING}


# =============================================================================================== step loading
# Generated generator data sheet GEN-1-DS and the step-load basis memo GSB-01.
GEN = {"kw": 150.0, "pf": 0.8, "kva": 187.5, "xd2": 0.12, "freq_dip_limit": 5.0}
DIP_LIMIT_PCT = 15.0        # IES-26 10.7 maximum transient voltage dip on any load step
RECOVERY_LIMIT_S = 3.0      # IES-26 10.7 recovery to within 2 % of rated voltage

# Loads that transfer to the generator, from GLC-01 and the mechanical equipment schedule M-601.
# kva_run = running kVA; kva_start = starting (locked-rotor) kVA; ats = the transfer switch that serves it.
GEN_LOADS = {
    "EGRESS-LTG":  {"kva_run": 9.0,  "kva_start": 9.0,   "ats": "ATS-L", "desc": "egress and exit lighting"},
    "FIRE-ALARM":  {"kva_run": 3.0,  "kva_start": 3.0,   "ats": "ATS-L", "desc": "fire alarm and mass notification"},
    "COMM-MNS":    {"kva_run": 22.0, "kva_start": 22.0,  "ats": "ATS-L",
                    "desc": "mass notification system head end and emergency communications equipment, Communications Room 116"},
    "ELEV-CTRL":   {"kva_run": 6.0,  "kva_start": 6.0,   "ats": "ATS-L", "desc": "elevator controller and cab lighting"},
    "AHU-1":       {"kva_run": 26.0, "kva_start": 94.5,  "ats": "ATS-E", "desc": "AHU-1 supply fan, 15 hp, code G"},
    "AHU-2":       {"kva_run": 26.0, "kva_start": 94.5,  "ats": "ATS-E", "desc": "AHU-2 supply fan, 15 hp, code G"},
    "CHWP-1":      {"kva_run": 13.0, "kva_start": 47.3,  "ats": "ATS-E", "desc": "chilled water pump 1, 7.5 hp, code G"},
    "CHWP-2":      {"kva_run": 13.0, "kva_start": 47.3,  "ats": "ATS-E", "desc": "chilled water pump 2, 7.5 hp, code G"},
    "EF-1-4":      {"kva_run": 8.0,  "kva_start": 25.2,  "ats": "ATS-E", "desc": "exhaust fans EF-1 to EF-4, 2 hp each"},
    "RECEPT-HE1":  {"kva_run": 18.0, "kva_start": 18.0,  "ats": "ATS-E", "desc": "selected receptacle circuits on HE1"},
}


def step_dip_pct(step_kva_start: float, running_kva: float) -> float:
    """Transient voltage dip of one load step, GSB-01 para 3:
    dip % = 100 * X''d * kVA_step / (kVA_alt + X''d * (kVA_step + kVA_running))."""
    x = GEN["xd2"]
    return 100.0 * x * step_kva_start / (GEN["kva"] + x * (step_kva_start + running_kva))


def simulate_steps(sequence: list[list[str]]) -> dict:
    """Run a declared step sequence: `sequence[i]` is the list of load tags added at step i+1.
    Returns per-step starting kVA, running kVA before the step, dip and the recovery time GSB-01 para 4 gives
    (t = 0.6 s + 0.08 s per per-cent of dip), plus the feasibility verdict."""
    seen, running, steps, errs = set(), 0.0, [], []
    for i, grp in enumerate(sequence, 1):
        if not grp:
            errs.append(f"step {i} is empty")
            continue
        ks = 0.0
        for tag in grp:
            if tag not in GEN_LOADS:
                errs.append(f"step {i}: unknown load {tag}")
                continue
            if tag in seen:
                errs.append(f"step {i}: {tag} started twice")
                continue
            seen.add(tag)
            ks += GEN_LOADS[tag]["kva_start"]
        dip = step_dip_pct(ks, running)
        running += sum(GEN_LOADS[t]["kva_run"] for t in grp if t in GEN_LOADS)
        steps.append({"step": i, "loads": sorted(grp), "step_kva_start": round(ks, 2),
                      "running_kva_before": round(running - sum(GEN_LOADS[t]["kva_run"] for t in grp if t in GEN_LOADS), 2),
                      "voltage_dip_pct": round(dip, 3), "recovery_s": round(0.6 + 0.08 * dip, 3)})
    missing = sorted(set(GEN_LOADS) - seen)
    if missing:
        errs.append(f"loads never transferred: {missing}")
    # every Article 700 (ATS-L) load must be carried by the first step: it transfers within 10 s, and no
    # Article 702 (ATS-E) load may be in that step, because the optional standby switch transfers 30 s later
    # (IES-26 10.6)
    if sequence and any(GEN_LOADS[t]["ats"] == "ATS-L" for grp in sequence[1:] for t in grp if t in GEN_LOADS):
        errs.append("an ATS-L (Article 700) load is not in step 1")
    if sequence and any(GEN_LOADS[t]["ats"] == "ATS-E" for t in sequence[0] if t in GEN_LOADS):
        errs.append("an ATS-E (Article 702) load is in step 1, before the optional standby switch transfers")
    total_kw = sum(GEN_LOADS[t]["kva_run"] for t in seen) * GEN["pf"]
    over = [s for s in steps if s["voltage_dip_pct"] > DIP_LIMIT_PCT + 1e-9]
    if over:
        errs.append(f"steps over the {DIP_LIMIT_PCT} % dip limit: {[s['step'] for s in over]}")
    if total_kw > GEN["kw"] + 1e-9:
        errs.append(f"total running load {total_kw:.1f} kW exceeds the {GEN['kw']:.0f} kW rating")
    return {"steps": steps, "errors": errs, "feasible": not errs, "total_kw": round(total_kw, 2),
            "max_dip_pct": round(max((s["voltage_dip_pct"] for s in steps), default=0.0), 3)}


def min_step_count() -> int:
    """The certified minimum number of load steps: exhaustive over every ordered partition of the Article 702
    loads (the Article 700 group is step 1 by IES-26 10.6), smallest k for which a feasible sequence exists."""
    ls = [t for t, v in GEN_LOADS.items() if v["ats"] == "ATS-L"]
    rest = [t for t, v in GEN_LOADS.items() if v["ats"] == "ATS-E"]

    def partitions(items, k):
        if k == 1:
            yield [list(items)]
            return
        n = len(items)
        for mask in range(1, 1 << n):
            head = [items[i] for i in range(n) if mask >> i & 1]
            tail = [items[i] for i in range(n) if not mask >> i & 1]
            if len(tail) < k - 1:
                continue
            for rest_p in partitions(tail, k - 1):
                yield [head] + rest_p

    for k in range(1, len(rest) + 1):
        for part in partitions(rest, k):
            if simulate_steps([ls] + part)["feasible"]:
                return k + 1
    raise SystemExit("no feasible step sequence exists")


def min_steps_sequence() -> list[list[str]]:
    """A feasible sequence with the certified minimum number of steps (the ATS-L group first, then ATS-E loads
    packed greedily) — the reference sequence; a solver may deliver any feasible sequence."""
    ls = [t for t, v in GEN_LOADS.items() if v["ats"] == "ATS-L"]
    rest = sorted((t for t, v in GEN_LOADS.items() if v["ats"] == "ATS-E"),
                  key=lambda t: -GEN_LOADS[t]["kva_start"])
    seq, cur = [ls], []
    running = sum(GEN_LOADS[t]["kva_run"] for t in ls)
    for t in rest:
        trial = cur + [t]
        ks = sum(GEN_LOADS[x]["kva_start"] for x in trial)
        if step_dip_pct(ks, running) <= DIP_LIMIT_PCT and cur:
            cur = trial
        elif not cur:
            cur = trial
        else:
            seq.append(cur)
            running += sum(GEN_LOADS[x]["kva_run"] for x in cur)
            cur = [t]
    if cur:
        seq.append(cur)
    return seq


if __name__ == "__main__":
    print("== feeders: minimum feasible conductor (ampacity + VD + fill) ==")
    for f in bm.FEEDER_RUN:
        sets, size, info = min_feasible(f)
        flag = "" if modelled_raceway_adequate(f) else f"  <-- model raceway {bm.CONDUIT[f][0]} in inadequate"
        print(f"  {f:9s} L={info['length_ft']:7.1f} ft  {sets} x {size:>4s}  VD {info['vd_pct']:5.2f} %  "
              f"fill {info['fill_pct']:5.1f} % in {info['raceway_in']} in  amp {info['ampacity_a']:.0f}/{info['load_a']:.0f}{flag}")
    print("\n== photometrics: as modelled ==")
    for sp in bm.SPACES[:8] + [bm.SPACEMAP["110"]]:
        r = photometry(sp)
        print(f"  {sp.number:4s} {sp.kind:14s} {sp.lum_type} n={r['n']:3d}  avg {r['avg_fc']:6.1f} fc "
              f"(target {r['target_fc']}) U {r['uniformity']:.2f}  LPD {r['lpd']:.2f}")
    b = building_lpd()
    print(f"  building: {b['watts']:.0f} W / {b['area_sf']:.0f} sf = {b['lpd']:.3f} W/sf (cap {b['cap']})")
    print("\n== generator step loading, reference sequence ==")
    seq = min_steps_sequence()
    r = simulate_steps(seq)
    for s in r["steps"]:
        print(f"  step {s['step']}: {s['step_kva_start']:7.1f} kVA start, dip {s['voltage_dip_pct']:5.2f} %, "
              f"recovery {s['recovery_s']:.2f} s  {s['loads']}")
    print("  feasible:", r["feasible"], "| total kW", r["total_kw"], "| errors", r["errors"])


# ============================================================================================== fault currents
# Short-circuit study, SCB-01 Rev 1 method: per-unit complex impedances on a 1 MVA base, 3-phase bolted fault,
# prefault 1.0 pu, utility source and service transformer from UP-4410 Rev 2, cable R and X from CDS-7 over the
# routed length in the coordination model, dry-type transformer %Z and X/R from SCB-01, motor contribution
# 4 x FLA at each 480 V bus and every 480 V bus upstream, generator source excluded.
#
# The cable impedance depends on the conductors the *design* puts in the raceway, so this is evaluated
# against whatever feeder design the submission declares — the study and the feeder schedule have to agree.
def _base_z(v):
    return v * v / 1e6


def fault_currents(design: dict[str, tuple[int, str]]) -> dict[str, dict]:
    import cmath
    buses = bm.BUSES
    u = bm.UTILITY
    v = 480.0
    zb = _base_z(v)
    zu = (1.0 / u["fault_mva"]) * cmath.exp(1j * math.atan(u["xr"])) * zb
    zt = (u["xfmr_z_pct"] / 100.0 / (u["xfmr_kva"] / 1000.0)) * cmath.exp(1j * math.atan(u["xfmr_xr"])) * zb
    zmap = {"_XFMR": (zu + zt, 480.0)}

    def cable_z(tag):
        if tag not in design:
            return 0j
        sets, size = design[tag]
        c = CONDUCTOR[size]
        return complex(c["r"], c["x"]) * bm.route_length_ft(tag) / 1000.0 / max(1, sets)

    order, pending, known = [], list(buses), {"_XFMR"}
    while pending:
        moved = False
        for b in list(pending):
            if (b["fed_from"] or "_XFMR") in known:
                order.append(b); pending.remove(b); known.add(b["tag"]); moved = True
        if not moved:
            raise ValueError("one-line topology is not a tree")
    res = {}
    for b in order:
        z_up, v_up = zmap[b["fed_from"] or "_XFMR"]
        if b["xfmr"]:
            # primary feeder (source bus -> transformer, at the primary voltage), then the transformer, then the
            # secondary feeder (transformer -> panel, at the secondary voltage).  The primary-side impedance is
            # referred to the secondary by the square of the voltage ratio; the secondary feeder is not.
            zbs = _base_z(b["volts"])
            zx = (b["xfmr"]["z_pct"] / 100.0 / (b["xfmr"]["kva"] / 1000.0)) * cmath.exp(1j * math.atan(b["xfmr"]["xr"])) * zbs
            z = (z_up + cable_z(b["xfmr"]["tag"])) * (b["volts"] / v_up) ** 2 + zx + cable_z(b["tag"])
        else:
            z = z_up + cable_z(b["tag"])
        zmap[b["tag"]] = (z, b["volts"])
        res[b["tag"]] = {"isc_ka_sym": b["volts"] / math.sqrt(3) / abs(z) / 1000.0}
    bmap = {b["tag"]: b for b in buses}

    def downstream_480(tag):
        out = [tag]
        for b in buses:
            if b["fed_from"] == tag and b["volts"] == 480:
                out += downstream_480(b["tag"])
        return out
    for b in buses:
        m = 4.0 * sum(bmap[t]["motors_fla"] for t in downstream_480(b["tag"])) / 1000.0 if b["volts"] == 480 else 0.0
        res[b["tag"]]["motor_ka"] = m
        res[b["tag"]]["total_ka"] = res[b["tag"]]["isc_ka_sym"] + m
        res[b["tag"]]["volts"] = b["volts"]
    return res


def min_rating_ka(total_ka: float, volts: float) -> int:
    """Next standard short-circuit rating at or above the available fault current, not below the UFC 3-520-01
    Table 3-2 floor (14 kA at 480 V, 10 kA at 240 V and below)."""
    series = bm.STD_SCCR[480] if volts > 240 else bm.STD_SCCR[208]
    need = max(total_ka, 14 if volts > 240 else 10)
    for r in series:
        if r >= need - 1e-9:
            return r
    return series[-1]


def gold_feeder_design() -> dict[str, tuple[int, str]]:
    return {f: (lambda t: (t[0], t[1]))(min_feasible(f)) for f in bm.FEEDER_RUN}
