"""conveyance_study v1 - engineering and estimating engine used by the grader, the gold design and the baselines.

Pure functions of (project data, a design). Nothing here reads the candidate workbook; parse.py turns the workbook into
the plain dict consumed here.

design item (dict):
  type            recommended conveyance type (CEDB, OH, RMC, ...)
  size_ug, sets   MV cable size and parallel sets (per set = 3 single conductors in one duct / raceway)
  size_oh         ACSR size for overhead portions (or None)
  segments        [{method, pts[(x,y)], cover_in, rows, cols, duct_in, spare, shared_with[str], reinforced,
                    soil, protective, slope, dewater}]   (route = concatenation of segment polylines)
  structures      [{id, kind (MH | POLE | RISER_POLE | PULLBOX), x, y, height_ft, guys, deadend, protective, slope}]
"""
from __future__ import annotations

import json
import math
from datetime import date
from functools import lru_cache
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

DATA = Path(__file__).resolve().parent / "data" / "project.json"


@lru_cache(maxsize=1)
def P() -> dict:
    return json.loads(DATA.read_text())


# ======================================================================================================================
# geometry
# ======================================================================================================================

def rect(r):
    return box(min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3]))


@lru_cache(maxsize=1)
def site():
    p = P()
    g = {"buildings": {k: rect(v) for k, v in p["BUILDINGS"].items()},
         "pavement": {k: (rect(v[:4]), v[4], bool(v[5])) for k, v in p["PAVEMENT"].items()}}
    r = p["RAIL"]
    half = r["gauge_ft"] / 2.0
    g["rail_rails"] = box(r["x0"], r["y"] - half, r["x1"], r["y"] + half)
    g["rail_zone"] = box(r["x0"] - 0.0, r["y"] - half - r["encasement_beyond_rail_ft"], r["x1"], r["y"] + half + r["encasement_beyond_rail_ft"])
    c = p["CHANNEL"]
    g["channel"] = rect(c["poly"])
    g["channel_buffer"] = rect(c["poly"]).buffer(c["buffer_ft"], join_style=2)
    g["congested"] = Polygon(p["CONGESTED_AREA"])
    g["crane"] = rect(p["CRANE_AREA"])
    g["site"] = box(p["SITE"]["xmin"], p["SITE"]["ymin"], p["SITE"]["xmax"], p["SITE"]["ymax"])
    g["paved_all"] = unary_union([v[0] for v in g["pavement"].values()])
    g["no_cut"] = unary_union([v[0] for v in g["pavement"].values() if not v[2]])
    g["may_cut"] = unary_union([v[0] for v in g["pavement"].values() if v[2]])
    g["fueling"] = [Point(*v) for v in p["FUELING_POINTS"].values()]
    g["utilities"] = {k: (v[0], LineString(v[2]), float(v[4]), float(v[5])) for k, v in p["UTILITIES"].items()}   # SUE governs
    rooms = p["INDOOR"]["rooms"]
    g["rooms"] = {k: (rect(v[:4]), v[4], float(v[5]), int(v[6])) for k, v in rooms.items()}
    return g


def pl_length(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)) if len(pts) > 1 else 0.0


def route_points(segments):
    pts = []
    for s in segments:
        for q in s["pts"]:
            q = (float(q[0]), float(q[1]))
            if not pts or math.dist(pts[-1], q) > 1e-6:
                pts.append(q)
    return pts


def deflection_deg(a, b, c):
    v1 = (b[0] - a[0], b[1] - a[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    n1, n2 = math.hypot(*v1), math.hypot(*v2)
    if n1 < 1e-9 or n2 < 1e-9:
        return 0.0
    cosang = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
    return math.degrees(math.acos(cosang))


def chainage(pts, q):
    """distance along the polyline of the projection of q, and the offset"""
    ls = LineString(pts)
    return ls.project(Point(q)), ls.distance(Point(q))


def terminal_ok(term_id, q, first_leg_dir=None, tol=1.5):
    t = P()["TERMINALS"][term_id]
    if "pt" in t:
        return math.dist(t["pt"], q) <= tol
    wall = LineString(t["wall"])
    return wall.distance(Point(q)) <= tol


def terminal_point(term_id):
    t = P()["TERMINALS"][term_id]
    if "pt" in t:
        return tuple(t["pt"])
    (x0, y0), (x1, y1) = t["wall"]
    return ((x0 + x1) / 2.0, (y0 + y1) / 2.0)


# ======================================================================================================================
# soil, thermal, groundwater (nearest boring governs - geotech report)
# ======================================================================================================================

def nearest_boring(q):
    b = P()["BORINGS"]
    return min(b, key=lambda k: math.dist((b[k][0], b[k][1]), q))


def rho_at(q):
    return float(P()["BORINGS"][nearest_boring(q)][2])


def groundwater_at(q):
    g = P()["BORINGS"][nearest_boring(q)][3]
    return None if g is None else float(g)


def osha_type(q, depth_ft):
    """29 CFR 1926 Subpart P App. A from the governing log: UCS >= 1.5 tsf A (never for fill), 0.5-1.5 B, <= 0.5 or
    granular or below groundwater C; worst layer within the excavation depth."""
    _, _, _, gw, layers = P()["BORINGS"][nearest_boring(q)]
    worst = "A"
    order = {"A": 0, "B": 1, "C": 2}
    for top, bot, uscs, ucs in layers:
        if top >= depth_ft:
            continue
        granular = uscs.split()[0] in ("SP", "SM", "SW", "GP", "GW", "GM")
        if granular or ucs is None or ucs <= 0.5:
            t = "C"
        elif ucs >= 1.5 and "fill" not in uscs:
            t = "A"
        else:
            t = "B"
        if gw is not None and depth_ft > gw and bot > gw:
            t = "C"
        worst = t if order[t] > order[worst] else worst
    return worst


def sample(pts, step=5.0):
    out = []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        n = max(1, int(math.dist(a, b) // step))
        for k in range(n + 1):
            out.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))
    return out


# ======================================================================================================================
# conduits, envelopes, ampacity
# ======================================================================================================================

def conduit_dims(method, size_in):
    p = P()
    ctype = p["METHOD_CONDUIT"].get(method)
    if ctype is None:
        return None, None, None
    d = p["CONDUITS"][ctype].get(str(int(size_in)))
    if d is None:
        return ctype, None, None
    return ctype, float(d[0]), float(d[1])


def envelope_in(seg):
    """(width, height) in inches of the duct arrangement including concrete cover for CE"""
    _, od, _ = conduit_dims(seg["method"], seg.get("duct_in") or 5)
    od = od or 5.563
    rows, cols = max(1, int(seg.get("rows") or 1)), max(1, int(seg.get("cols") or 1))
    w = cols * od + (cols - 1) * 3.0
    h = rows * od + (rows - 1) * 3.0
    if seg["method"] == "CE":
        w, h = w + 6.0, h + 6.0
    return w, h


def _next_ge(options, v):
    for o in sorted(options):
        if o >= v - 1e-9:
            return o
    return None


def ampacity_ug(size, method, n_circuits, rho, depth_in, lf):
    p = P()
    A = p["AMPACITY"]
    rho_c = _next_ge(p["AMP_RHO"], rho)
    lf_c = _next_ge(p["AMP_LF"], lf)
    amb = _next_ge(p["AMP_AMBIENT_EARTH"], p["EARTH_AMBIENT_C"])
    if rho_c is None or lf_c is None or amb is None:
        return 0.0
    amb_f = A["ambient_corr"][size][str(amb)]
    if method in ("CE", "UE"):
        n_c = _next_ge(p["AMP_N"], n_circuits)
        d_c = _next_ge(p["AMP_DEPTH_IN"], depth_in)
        if n_c is None or d_c is None:
            return 0.0
        return A["ductbank"][size][f"{n_c}|{rho_c}|{lf_c}"] * A["depth_corr"][size][str(d_c)] * amb_f
    if method in ("HDD", "JB", "JS"):
        d_c = _next_ge(p["AMP_DEPTH_IN"], depth_in)
        if d_c is None:
            return 0.0
        return A["single"][size][f"{rho_c}|{d_c}|{lf_c}"] * amb_f
    if method == "DB":
        d_c = _next_ge(p["AMP_DEPTH_IN"], depth_in)
        if d_c is None:
            return 0.0
        return A["dbc"][size][f"{rho_c}|{lf_c}"] * A["depth_corr"][size][str(d_c)] * amb_f
    return 0.0


def sc_capability(size):
    p = P()
    t = _next_ge(p["SC_DURATIONS_S"], p["BACKUP_CLEARING_S"])
    return float(p["SC_CAPABILITY_KA"][size][str(t)])


def ampacity_air(size, kind):
    p = P()
    a = _next_ge(p["AMP_AMBIENT_AIR"], p["INDOOR"]["ambient_c"])
    return float(p["AMPACITY"]["air"][size][f"{kind}|{a}"])


def ampacity_acsr(size_oh):
    return float(P()["AMPACITY"]["acsr"][size_oh]["40"])


def segment_circuits(seg, sets_by_item, item):
    n = sets_by_item.get(item, 1)
    for o in seg.get("shared_with") or []:
        n += sets_by_item.get(o, 1)
    return n


def governing_ampacity(item, d, sets_by_item, lf):
    """per-set ampacity at the worst segment (UG), ACSR for overhead, air for indoor. Bores and jacked crossings are
    ignored when their total length is at most 25 % of the underground run (UFC 3-550-01 B-2.1; IEDS 4.6)."""
    segs = d["segments"]
    size = d.get("size_ug")
    vals = []
    if d.get("indoor"):
        kinds = {"TRAY-EN": "tray", "TRAY-LD": "tray", "RMC": "conduit", "EMT": "conduit"}
        for s in segs:
            k = kinds.get(s["method"])
            if k and size:
                vals.append(ampacity_air(size, k))
        return min(vals) if vals else 0.0, None
    ug = [s for s in segs if s["method"] in ("CE", "UE", "DB", "HDD", "JB", "JS")]
    ug_len = sum(pl_length(s["pts"]) for s in ug)
    bore_len = sum(pl_length(s["pts"]) for s in ug if s["method"] in ("HDD", "JB", "JS"))
    skip_bores = ug_len > 0 and bore_len <= 0.25 * ug_len
    worst = None
    for s in ug:
        if skip_bores and s["method"] in ("HDD", "JB", "JS"):
            continue
        if not size:
            return 0.0, None
        rho = max(rho_at(q) for q in sample(s["pts"], 10.0))
        depth = float(s.get("cover_in") or 0)
        n = segment_circuits(s, sets_by_item, item)
        a = ampacity_ug(size, s["method"], n, rho, depth, lf)
        if worst is None or a < worst[0]:
            worst = (a, {"method": s["method"], "rho": rho, "depth_in": depth, "circuits": n})
    ug_amp = worst[0] if worst else None
    oh = [s for s in segs if s["method"] == "OH"]
    oh_amp = ampacity_acsr(d["size_oh"]) if (oh and d.get("size_oh") in P()["ACSR"]) else (0.0 if oh else None)
    cands = [v for v in (ug_amp, oh_amp) if v is not None]
    return (min(cands) if cands else 0.0), (worst[1] if worst else None)


# ======================================================================================================================
# pulling
# ======================================================================================================================

def pull_params(size, method, duct_in):
    p = P()
    od_c, w1 = p["MV_CABLE"][size]
    ctype, _, cid = conduit_dims(method, duct_in)
    f = p["FRICTION"]["TRAY"] if method in ("TRAY-EN", "TRAY-LD") else p["FRICTION"].get(ctype or "", 0.35)
    if method in ("TRAY-EN", "TRAY-LD") or cid is None:
        return {"wc": 1.0, "f": f, "W": 3 * w1, "config": "tray", "ratio": None}
    ratio = cid / od_c
    x = od_c / (cid - od_c) if cid > od_c else 10.0
    if ratio < p["JAM_RANGE"][0]:
        wc = 1.0 / math.sqrt(max(1e-6, 1 - x * x)) if x < 1 else 10.0
        cfg = "triangular"
    else:
        wc = 1 + (4.0 / 3.0) * x * x
        cfg = "cradled"
    return {"wc": wc, "f": f, "W": 3 * w1, "config": cfg, "ratio": ratio}


def swbp(T, R, pp):
    if pp["config"] == "triangular":
        return pp["wc"] * T / (2 * R)
    if pp["config"] == "cradled":
        return (3 * pp["wc"] - 2) * T / (3 * R)
    return T / R


def allowed_tension(size):
    p = P()
    return min(p["PULL_K_LB_PER_CMIL"] * p["KCMIL"][size] * 1000.0 * 2, p["PULL_EYE_MAX_LB"])


def pull_run(events, size):
    """events: list of ('straight', L, method, duct_in) | ('bend', theta_rad, R, method, duct_in); returns max T, max SWBP"""
    T = P()["FEED_IN_TENSION_LB"]
    maxT, maxS = T, 0.0
    for e in events:
        if e[0] == "straight":
            pp = pull_params(size, e[2], e[3])
            T = T + pp["wc"] * pp["f"] * pp["W"] * e[1]
        else:
            pp = pull_params(size, e[3], e[4])
            T = T * math.exp(pp["wc"] * pp["f"] * e[1])
            maxS = max(maxS, swbp(T, e[2], pp))
        maxT = max(maxT, T)
    return maxT, maxS


# ======================================================================================================================
# rates and pricing
# ======================================================================================================================

def loaded_rate(cls):
    p = P()
    wd, _, base, fringe, wc = p["WAGE"]["classes"][cls]
    b = p["PAYROLL_BURDEN"]
    pct = b["FICA"] + b["FUTA"] + b["CA_SUI"] + b["workers_comp_per_100"][wc]
    return base * (1 + pct / 100.0) + fringe


def equipment_rate(eid):
    p = P()
    if eid in p["RENTALS"]:
        return float(p["RENTALS"][eid][1])
    _, fuel, total, depr, fccm, fuelc, fog, tw, tr, rep = p["EQUIPMENT"][eid]
    ratio = p["JOBSITE_FUEL"][fuel] / p["EP_FUEL_BASE"][fuel]
    if abs(ratio - 1.0) <= 0.10:
        return float(total)
    return total - fuelc - fog + (fuelc + fog) * ratio


def crew_rates(crew):
    p = P()
    labor, equip = p["CREWS"][crew]
    size = sum(c for _, c in labor)
    lab = sum(loaded_rate(k) * c for k, c in labor) / size
    eq = sum(equipment_rate(e) * c for e, c in equip)      # $ per crew-hour
    return size, lab, eq


def unit_mh(code, size_oh=None):
    p = P()
    desc, unit, mh, basis, crew, ref = p["LABOR_UNITS"][code]
    m = float(mh)
    if code == "STRING" and size_oh in ("336.4", "477"):
        m = 0.0328
    if basis == "P405":
        m = m * p["P405_EFFICIENCY"] / p["CONTRACTOR_EFFICIENCY"]
    if code in ("PULL-MV", "DBC-LAY"):          # P-405 Table 4-142 units; note 6 (mechanical cable puller)
        m *= p["MULTIPLIERS"]["mechanical_puller"]
    if code in ("XARM", "GUY", "STRING"):
        m *= p["MULTIPLIERS"]["bucket_truck"]
    return m


def labor_line(code, qty, size_oh=None):
    """-> MH, labor $, equipment $"""
    crew = P()["LABOR_UNITS"][code][4]
    size, lab, eq = crew_rates(crew)
    mh = qty * unit_mh(code, size_oh)
    return mh, mh * lab, mh / size * eq


def material_cost(code, qty):
    p = P()
    desc, unit, price, waste, indexed = p["MATERIALS"][code]
    f = (1 + waste / 100.0) * (1 + p["SALES_TAX_PCT"] / 100.0)
    if indexed:
        f *= p["PPI"]["latest"] / p["PPI"]["base"]
    return qty * price * f


def _d(s):
    y, m, dd = (int(x) for x in s.split("-"))
    return date(y, m, dd)


def spi_factor(day: str):
    pts = [(_d(a), b) for a, b in P()["SPI_FACTORS"]]
    t = _d(day)
    for (d0, f0), (d1, f1) in zip(pts, pts[1:]):
        if d0 <= t <= d1:
            return f0 + (f1 - f0) * (t - d0).days / (d1 - d0).days
    return pts[-1][1]


def escalation_factor():
    pr = P()["PROJECT"]
    return spi_factor(pr["construction_midpoint"]) / spi_factor(pr["study_date"])


def profit_pct():
    p = P()
    pr, mk = p["PROJECT"], p["MARKUPS"]
    total = 0.0
    for name, rate, w in mk["profit_factors"]:
        if w is None:
            if name == "Size of the Job":
                a = pr["programmed_amount_usd"]
                w = 0.12 if a <= 100_000 else (0.12 - 0.07 * (a - 100_000) / 4_900_000 if a <= 5_000_000 else (0.04 if a <= 10_000_000 else 0.03))
            elif name == "Period of Performance":
                mo = pr["duration_months"]
                w = 0.12 if mo >= 24 else 0.03 + 0.09 * (mo - 1) / 23.0
            elif name == "Subcontracting":
                s = pr["subcontracted_pct"]
                w = 0.03 if s >= 80 else 0.12 - 0.09 * s / 80.0
        total += rate * w
    return total


def bond_premium(amount):
    mk = P()["MARKUPS"]
    prev, prem = 0.0, 0.0
    for upper, per_m in mk["bond_tiers"]:          # cumulative band upper bounds, as in the surety rate letter
        take = min(amount, upper) - prev
        if take <= 0:
            break
        prem += take * per_m / 1000.0
        prev = upper
    months = P()["PROJECT"]["duration_months"] - mk["bond_stipulated_months"]
    return prem * (1 + max(0, months) * mk["bond_surcharge_pct_per_month"] / 100.0)


def rollup(direct, bond_rate, length_ft):
    mk = P()["MARKUPS"]
    jooh = direct * mk["JOOH_pct"] / 100.0
    hooh = (direct + jooh) * mk["HOOH_pct"] / 100.0
    profit = (direct + jooh + hooh) * profit_pct() / 100.0
    sub = direct + jooh + hooh + profit
    bond = sub * bond_rate
    esc = (sub + bond) * (escalation_factor() - 1.0)
    contract = sub + bond + esc
    cont = contract * mk["design_contingency_pct"] / 100.0
    sioh = (contract + cont) * mk["SIOH_pct"] / 100.0
    tpc = contract + cont + sioh
    return {"direct": direct, "jooh": jooh, "hooh": hooh, "profit": profit, "bond": bond, "escalation": esc,
            "contract": contract, "contingency": cont, "sioh": sioh, "tpc": tpc,
            "cost_per_lf": tpc / length_ft if length_ft > 0 else 0.0}


def premarkup_factor():
    mk = P()["MARKUPS"]
    return (1 + mk["JOOH_pct"] / 100.0) * (1 + mk["HOOH_pct"] / 100.0) * (1 + profit_pct() / 100.0)


def bond_rate_for(total_subtotal):
    return bond_premium(total_subtotal) / total_subtotal if total_subtotal > 0 else 0.0


# ======================================================================================================================
# canonical take-off of a design (RFP 01 11 00 Part 3 conventions)
# ======================================================================================================================

LABOR_MATERIAL = {"DUCT-CE": None, "DUCT-UE": None, "SPACER": None, "CONC-PL": "CONC-3000", "REBAR": "REBAR-4",
                  "GND-DB": "GND-4/0", "TAPE": "TAPE-DET", "PAVE-CUT": "ASPHALT", "MH-SET": "MH-PRECAST", "MH-BASE": "ROCK-BASE",
                  "SAND-BED": "SAND", "TERM-MV": "TERM-KIT", "SPLICE-MV": "SPLICE-KIT", "FIREPROOF": "FIRETAPE",
                  "XARM": "XARM-ASSY", "GUY": "GUY-ASSY", "RISER": "RISER-ASSY", "RMC-5": "RGS-5", "EMT-4": "EMT-4IN",
                  "ELBOW-5": "ELBOW-RGS5", "PBOX": "PBOX-36", "TRAY-COV": "TRAY-COV-24", "TRAY-BOND": "BOND-2",
                  "FIRE-SLV": "FIRE-SLV-4", "FIRE-RMC": "FIRESTOP-RMC5", "SEISMIC": "SEISMIC-BR", "TERM-IN": "TERM-KIT"}

MH_OUT = (7.33, 9.33)     # precast manhole outside plan dimensions, ft


def add(q, k, v):
    if v:
        q[k] = q.get(k, 0.0) + v


def trench_section(seg):
    """-> dict bottom width ft, depth ft, excavation sf per lf, envelope sf, fill sf"""
    p = P()
    tr = p["TRENCH"]
    m = seg["method"]
    cover = float(seg.get("cover_in") or 0)
    if m == "DB":
        size_od = seg.get("_od_cable", 1.5)
        w_in = tr["db_trench_width_in"]
        h_in = 2.155 * size_od
        depth_in = cover + h_in + tr["bedding_in"]
        env_sf = 0.0
        sand_sf = w_in * (h_in + 2 * tr["bedding_in"]) / 144.0
    else:
        w_env, h_env = envelope_in(seg)
        w_in = w_env + 2 * tr["side_clearance_in"]
        depth_in = cover + h_env + tr["bedding_in"]
        env_sf = w_env * h_env / 144.0
        sand_sf = 0.0
        if m == "UE":
            sand_sf = (w_in * (h_env + tr["ue_sand_in"] + tr["bedding_in"])) / 144.0 - env_sf
    bw, d = w_in / 12.0, depth_in / 12.0
    slope = 0.0
    if d >= tr["protective_depth_ft"] and (seg.get("protective") or "").lower() == "slope":
        slope = float(seg.get("slope") or 0.0)
    exc_sf = (bw + slope * d) * d
    return {"bw": bw, "depth": d, "exc_sf": exc_sf, "env_sf": env_sf, "sand_sf": sand_sf, "slope": slope}


def paved_length(pts, geom):
    ls = LineString(pts)
    return ls.intersection(geom).length if not ls.intersection(geom).is_empty else 0.0


def takeoff(item, d, sets_by_item=None):
    """canonical quantities {code: qty} for labor-unit codes and material codes, plus subcontract $ under 'SUB-*'"""
    p = P()
    g = site()
    sets_by_item = sets_by_item or {}
    q = {}
    size = d.get("size_ug")
    sets = int(d.get("sets") or 1)
    segs = d["segments"]
    structs = d.get("structures") or []
    if d.get("indoor"):
        return takeoff_indoor(item, d)
    ug_len = 0.0
    shared_done = set()
    for s in segs:
        m = s["method"]
        L = pl_length(s["pts"])
        if m == "OH":
            continue
        ug_len += L
        kfac = max(1, int(s.get("_k") or 1))

        def addk(k, v, _f=kfac):
            add(q, k, v / _f)
        n_d = max(1, int(s.get("rows") or 1) * int(s.get("cols") or 1)) if m != "DB" else 0
        dsz = int(s.get("duct_in") or 5)
        owner_share = True
        key = None
        if s.get("shared_with"):
            key = (tuple(sorted([item] + list(s["shared_with"]))), tuple(map(tuple, s["pts"])))
        if m in ("CE", "UE", "DB"):
            if size and m == "DB":
                s = dict(s, _od_cable=p["MV_CABLE"][size][0])
            ts = trench_section(s)
            addk("EX-TRCH" if m == "DB" else "EX-MACH", L if m == "DB" else ts["exc_sf"] * L / 27.0)
            if m == "DB":
                addk("BF-COMP", (ts["exc_sf"] - ts["sand_sf"]) * L / 27.0)
            else:
                addk("BF-COMP", (ts["exc_sf"] - ts["env_sf"] - ts["sand_sf"]) * L / 27.0)
            if ts["sand_sf"] > 0:
                addk("SAND-BED", ts["sand_sf"] * L / 27.0)
                addk("SAND", ts["sand_sf"] * L / 27.0)
            if m == "CE":
                ctype, od, _ = conduit_dims("CE", dsz)
                w_env, h_env = envelope_in(s)
                conc_sf = (w_env * h_env - n_d * math.pi / 4 * od * od) / 144.0
                addk("CONC-PL", conc_sf * L / 27.0)
                addk("CONC-3000", conc_sf * L / 27.0)
                if str(s.get("reinforced", "")).upper().startswith("Y"):
                    bars = 4 if w_env <= 30 else 6
                    tie_ft = (2 * (w_env - 3) + 2 * (h_env - 3)) / 12.0
                    lb = bars * 0.668 * L + tie_ft * 0.376 * (math.floor(L / 3.0) + 1)
                    addk("REBAR", lb)
                    addk("REBAR-4", lb)
            if m in ("CE", "UE"):
                addk("DUCT-CE" if m == "CE" else "DUCT-UE", n_d * L)
                addk(f"{'EB20' if m == 'CE' else 'SCH40'}-{dsz}", n_d * L)
                addk("SPACER", n_d * (math.floor(L / 5.0) + 1))
                addk("GND-DB", L)
                addk("GND-4/0", L)
            addk("TAPE", L)
            addk("TAPE-DET", L)
            pl = paved_length(s["pts"], g["may_cut"]) + paved_length(s["pts"], g["no_cut"])
            if pl > 0:
                top_w = ts["bw"] + 2 * ts["slope"] * ts["depth"]
                sy = pl * (top_w + 2.0) / 9.0
                addk("PAVE-CUT", sy)
                addk("ASPHALT", sy)
            gw_len = 0.0
            for a, b in zip(s["pts"], s["pts"][1:]):
                mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                gw = groundwater_at(mid)
                if gw is not None and ts["depth"] > gw:
                    gw_len += math.dist(a, b)
            addk("DEWATER", gw_len)
            if (s.get("protective") or "").lower() == "box" and ts["depth"] >= p["TRENCH"]["protective_depth_ft"]:
                addk("TBOX", L)
        elif m == "HDD":
            sc = p["SUBCONTRACTS"]["HDD"]
            nb = min([k for k in (2, 4, 6) if k >= n_d] or [6])
            footage = sc["per_lf"][str(nb)] * L * (1 + (sc["deep_surcharge_pct"] / 100.0 if float(s.get("cover_in") or 0) > sc["deep_threshold_in"] else 0.0))
            addk("SUB-HDD", max(sc["min_per_bore"], footage + sc["pits_per_bore"]))
        elif m == "JB":
            sc = p["SUBCONTRACTS"]["JB"]
            addk("SUB-JB", sc["per_lf_first"] * L + sc["per_lf_each_additional"] * (n_d - 1) * L + sc["pits_per_crossing"])
            addk(f"RGS-{dsz}", n_d * L)
        elif m == "JS":
            sc = p["SUBCONTRACTS"]["JS"]
            addk("SUB-JS", sc["per_lf_casing"] * L + sc["per_lf_each_conduit"] * n_d * L + sc["pits_per_crossing"])
            addk(f"RGS-{dsz}", n_d * L)
    # structures
    n_mh = 0
    riser_poles = 0
    for st in structs:
        k = st["kind"]
        kfac = max(1, int(st.get("_k") or 1))

        def addk(kk, v, _f=kfac):
            add(q, kk, v / _f)
        if k == "MH":
            n_mh += 1
            addk("MH-SET", 1)
            addk("MH-PRECAST", 1)
            bw, bl = MH_OUT[0] + 2 * p["TRENCH"]["manhole_pit_clear_ft"], MH_OUT[1] + 2 * p["TRENCH"]["manhole_pit_clear_ft"]
            h = p["TRENCH"]["manhole_depth_ft"]
            sl = float(st.get("slope") or 0.0) if (st.get("protective") or "").lower() == "slope" else 0.0
            tw, tl = bw + 2 * sl * h, bl + 2 * sl * h
            vol = h / 6.0 * (bw * bl + tw * tl + 4 * ((bw + tw) / 2) * ((bl + tl) / 2)) / 27.0
            base_cy = bw * bl * 0.5 / 27.0
            addk("EX-MACH", vol)
            addk("MH-BASE", base_cy)
            addk("ROCK-BASE", base_cy)
            addk("BF-COMP", vol - (MH_OUT[0] * MH_OUT[1] * h) / 27.0 - base_cy)
            gw = groundwater_at((st["x"], st["y"]))
            if gw is not None and h > gw:
                addk("DEWATER", 25.0)
            if (st.get("protective") or "").lower() == "box":
                addk("TBOX", 20.0)
        elif k in ("POLE", "RISER_POLE"):
            hgt = int(st.get("height_ft") or 45)
            addk("POLE-SET", 1)
            addk(f"POLE-{50 if hgt >= 50 else 45}", 1)
            addk("POLE-HOLE", 1)
            xa = 2 if str(st.get("deadend", "")).upper().startswith("Y") else 1
            addk("XARM", xa)
            addk("XARM-ASSY", xa)
            gy = int(st.get("guys") or 0)
            addk("GUY", gy)
            addk("GUY-ASSY", gy)
            if k == "RISER_POLE":
                riser_poles += 1
                addk("RISER", sets)
                addk("RISER-ASSY", sets)
    # overhead conductors
    oh_len = sum(pl_length(s["pts"]) for s in segs if s["method"] == "OH")
    if oh_len > 0 and d.get("size_oh"):
        add(q, "STRING", 3 * oh_len * 1.015)
        add(q, f"ACSR-{d['size_oh']}", 3 * oh_len * 1.015)
    # MV cable in the underground portions
    if size and ug_len > 0:
        # equipment terminals are the route ends reached by an underground segment (overhead designs still dip to the
        # substation / pad / building); riser poles carry their own terminations in RISER
        terminal_ends = int(segs[0]["method"] != "OH") + int(segs[-1]["method"] != "OH") if segs else 2
        slack = p["SLACK"]
        circuit_ft = sets * (ug_len + n_mh * slack["per_manhole_ft"] + terminal_ends * (slack["termination_ft"] + slack["riser_ft"])
                             + riser_poles * slack["riser_pole_ft"])
        db_circuit = sets * sum(pl_length(s["pts"]) for s in segs if s["method"] == "DB")
        code = "PULL-MV" if p["KCMIL"][size] <= 211.6 else "PULL-MV-L"
        add(q, "DBC-LAY", min(db_circuit, circuit_ft))
        add(q, code, max(0.0, circuit_ft - db_circuit))
        add(q, f"CBL-{size}", 3 * circuit_ft)
        add(q, "TERM-MV", 3 * sets * terminal_ends)
        add(q, "TERM-KIT", 3 * sets * terminal_ends)
        splices = max(0, math.ceil(circuit_ft / sets / p["MANHOLE_RULES"]["reel_max_ft"]) - 1) * 3 * sets
        add(q, "SPLICE-MV", splices)
        add(q, "SPLICE-KIT", splices)
        add(q, "FIREPROOF", 3 * sets * 12.0 * n_mh)
        add(q, "FIRETAPE", 3 * sets * 12.0 * n_mh)
    return q


def wall_crossings(pts):
    """rated wall crossings for indoor routes: list of fire ratings (hr) of room boundaries crossed"""
    g = site()
    out = []
    samples = sample(pts, 0.5)

    def room_of(q):
        for k, (poly, kind, avail, rating) in g["rooms"].items():
            if poly.buffer(1e-6).contains(Point(q)):
                return k
        return None
    prev = room_of(samples[0]) if samples else None
    for q in samples[1:]:
        r = room_of(q)
        if r is not None and prev is not None and r != prev:
            out.append(max(g["rooms"][r][3], g["rooms"][prev][3]))
        if r is not None:
            prev = r
    return out


def takeoff_indoor(item, d):
    p = P()
    ind = p["INDOOR"]
    q = {}
    size = d.get("size_ug")
    sets = int(d.get("sets") or 1)
    pts = route_points(d["segments"])
    L = pl_length(pts)
    rise = 2 * ind["rise_ft_each_end"]
    method = d["segments"][0]["method"] if d["segments"] else "RMC"
    n_bends = sum(1 for i in range(1, len(pts) - 1) if deflection_deg(pts[i - 1], pts[i], pts[i + 1]) > 5.0)
    crossings = [r for r in wall_crossings(pts) if r >= 1]
    n_pbox = sum(1 for s in d.get("structures") or [] if s["kind"] == "PULLBOX")
    if method in ("RMC", "EMT"):
        code = "RMC-5" if method == "RMC" else "EMT-4"
        add(q, code, sets * (L + rise))
        add(q, "RGS-5" if method == "RMC" else "EMT-4IN", sets * (L + rise))
        add(q, "ELBOW-5", sets * (n_bends + 2))
        add(q, "ELBOW-RGS5", sets * (n_bends + 2))
        add(q, "FIRE-RMC", sets * len(crossings))
        add(q, "FIRESTOP-RMC5", sets * len(crossings))
    else:
        add(q, "TRAY-24", L)
        add(q, "TRAY-24-SB" if method == "TRAY-EN" else "TRAY-24-LD", L)
        if method == "TRAY-EN":
            add(q, "TRAY-COV", L)
            add(q, "TRAY-COV-24", L)
        add(q, "TRAY-BOND", L)
        add(q, "BOND-2", L)
        add(q, "RMC-5", sets * rise)
        add(q, "RGS-5", sets * rise)
        add(q, "ELBOW-5", sets * 2)
        add(q, "ELBOW-RGS5", sets * 2)
        if size:
            od = p["MV_CABLE"][size][0]
            sleeve_id = p["CONDUITS"]["RGS"]["4"][1]
            n_sl = math.ceil(3 * sets * math.pi / 4 * od * od / (ind["fire_sleeve_fill_pct"] / 100.0 * math.pi / 4 * sleeve_id ** 2))
            add(q, "FIRE-SLV", n_sl * sum(1 for r in crossings if r >= 2) + 0)
            add(q, "FIRE-SLV-4", n_sl * sum(1 for r in crossings if r >= 2))
            add(q, "FIRE-RMC", sets * sum(1 for r in crossings if r == 1))
            add(q, "FIRESTOP-RMC5", sets * sum(1 for r in crossings if r == 1))
    add(q, "PBOX", n_pbox)
    add(q, "PBOX-36", n_pbox)
    nb = math.ceil(L / ind["brace_transverse_ft"]) + math.ceil(L / ind["brace_longitudinal_ft"])
    add(q, "SEISMIC", nb)
    add(q, "SEISMIC-BR", nb)
    if size:
        circuit_ft = sets * (L + rise + 2 * p["SLACK"]["termination_ft"])
        add(q, "PULL-IN", circuit_ft)
        add(q, f"CBL-{size}", 3 * circuit_ft)
        add(q, "TERM-IN", 6 * sets)
        add(q, "TERM-KIT", 6 * sets)
    # fire material pairing for RMC crossings
    if "FIRE-RMC" in q and method in ("RMC", "EMT"):
        pass
    return q


def price_takeoff(q, size_oh=None):
    """-> dict with labor_mh, labor, equipment, material, subcontract, direct and per-code breakdown"""
    p = P()
    out = {"labor_mh": 0.0, "labor": 0.0, "equipment": 0.0, "material": 0.0, "subcontract": 0.0, "lines": {}}
    for code, qty in q.items():
        if code.startswith("SUB-"):
            out["subcontract"] += qty
            out["lines"][code] = {"sub": qty}
        elif code in p["LABOR_UNITS"]:
            mh, lab, eq = labor_line(code, qty, size_oh)
            out["labor_mh"] += mh
            out["labor"] += lab
            out["equipment"] += eq
            out["lines"][code] = {"mh": mh, "labor": lab, "equipment": eq}
        elif code in p["MATERIALS"]:
            c = material_cost(code, qty)
            out["material"] += c
            out["lines"][code] = {"material": c}
    out["direct"] = out["labor"] + out["equipment"] + out["material"] + out["subcontract"]
    return out


# ======================================================================================================================
# lower bound (relaxation) per item - certified: every relaxed element is <= its value in any admissible design
# ======================================================================================================================

def shortest_free_path(a, b, obstacles, step=None):
    """visibility-graph shortest path between a and b around polygon obstacles (vertex graph)"""
    import heapq
    polys = [o.buffer(0.01, join_style=2) for o in obstacles]
    nodes = [a, b]
    for o in polys:
        for c in list(o.exterior.coords)[:-1]:
            nodes.append((c[0], c[1]))
    blocked = unary_union([o.buffer(-0.02, join_style=2) for o in polys]) if polys else None

    def vis(u, v):
        if math.dist(u, v) < 1e-9:
            return False
        seg = LineString([u, v])
        return blocked is None or not seg.intersects(blocked)
    n = len(nodes)
    dist = [math.inf] * n
    dist[0] = 0.0
    pq = [(0.0, 0)]
    while pq:
        dd, u = heapq.heappop(pq)
        if u == 1:
            return dd
        if dd > dist[u]:
            continue
        for v in range(n):
            if v != u and vis(nodes[u], nodes[v]):
                nd = dd + math.dist(nodes[u], nodes[v])
                if nd < dist[v]:
                    dist[v] = nd
                    heapq.heappush(pq, (nd, v))
    return math.dist(a, b)
