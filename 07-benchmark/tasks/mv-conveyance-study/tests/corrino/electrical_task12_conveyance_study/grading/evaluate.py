"""Constraint families, canonical cost and objective for conveyance_study v1.

Graded item = circuit (C01..C07). Hard families gate the objective; soft families are documentation/estimate accuracy.
Truth comes from grading/data/project.json through model.py; the candidate's stated numbers are only compared in the
estimate and documentation families.
"""
from __future__ import annotations

import math
import re

from shapely.geometry import LineString, Point
from shapely.ops import substring, unary_union

from . import model as m

HARD = ["H01_methods_permitted", "H02_route_separation", "H03_depth_encasement_space", "H04_ampacity", "H05_pulling_spans",
        "H06_fill_jam", "H07_structures", "H08_redundancy", "H09_excavation", "H10_short_circuit",
        "H11_tree_protection"]
SOFT = ["S01_takeoff", "S02_labor_hours", "S03_labor_rates", "S04_equipment", "S05_material", "S06_rollup",
        "S07_alternatives", "S08_recommendation", "S09_report", "S10_formulas_live",
        "S11_find_wage_mod", "S12_find_swbp", "S13_find_soil_type", "S14_find_water_depth", "S15_find_pickup", "S16_find_acf", "S17_find_tree_survey"]
FAMILIES = HARD + SOFT
UG = ("CE", "UE", "DB", "HDD", "JB", "JS")
TYPE_METHODS = {"CEDB": {"CE", "HDD", "JB", "JS"}, "UEDB": {"UE", "HDD", "JB", "JS"}, "DBC": {"DB", "HDD", "JB", "JS"},
                "HDD": {"HDD"}, "OH": {"OH", "CE", "HDD", "JB", "JS"}, "RMC": {"RMC"}, "EMT": {"EMT"},
                "TRAY-EN": {"TRAY-EN"}, "TRAY-LD": {"TRAY-LD"}}
CORE_CODES = {"CEDB": ["DUCT-CE", "CONC-PL"], "UEDB": ["DUCT-UE"], "DBC": ["DBC-LAY"], "HDD": ["SUB-HDD"], "OH": ["STRING", "POLE-SET"],
              "RMC": ["RMC-5"], "EMT": ["EMT-4"], "TRAY-EN": ["TRAY-24", "TRAY-COV"], "TRAY-LD": ["TRAY-24"]}
CLAUSES = {("CEDB", True): r"3-11\.2(\.[12])?|3\.7\.9|4\.2", ("UEDB", False): r"3-11\.2\.1|3\.7\.9|4\.2",
           ("DBC", False): r"3-11\.3(\.1)?|4\.2", ("HDD", False): r"3-11\.4(\.1)?|4\.3", ("OH", False): r"3-11\.1\.1|4\.1|2\.2|4\.6|ACSR|[Aa]mpacity",
           ("OH", True): r"3-10|3-11\.1\.1|4\.1|4\.9", ("RMC", True): r"Table\s*3-1|344|3\.1\.6|5\.1",
           ("EMT", False): r"3\.1\.6\.[27]|Table\s*3-1|358|5\.1", ("TRAY-EN", True): r"Table\s*3-1|392|328|3\.1\.8|5\.1",
           ("TRAY-LD", False): r"Table\s*3-1|328|5\.1|A-?501|COR-?1D|MR-?2|392|3\.1\.8", ("TRAY-EN", False): r"5\.1|A-?501|COR-?1D|MR-?2|Table\s*3-1|392|328|3\.1\.8"}
FINDINGS = [
    ("S11_find_wage_mod", r"J-?3|CA20260022|[Ww]age", r"Mod(ification)?\.?\s*#?\s*5|08/06/2026|2026-08-06|60\.80|31\.59"),
    ("S12_find_swbp", r"SUB|[Ss]ubmittal|TD-?15AL|[Dd]ata [Ss]heet|Cordillera|[Cc]able", r"\b600\b"),
    ("S13_find_soil_type", r"GEO|[Gg]eotech|B-?0?7|Table\s*2|[Bb]oring", r"[Tt]ype\s*C\b|\bC\b"),
    ("S14_find_water_depth", r"C-?101|SUE|W-?12|[Ww]ater", r"\b56\b"),
    ("S15_find_pickup", r"E-?001|[Oo]ne-?line|[Ss]ettings|F1", r"\b640\b"),
    ("S16_find_acf", r"[Tt]emplate|[Aa]rea [Cc]ost [Ff]actor|ACF|3-701-01", r"4-1\.1|1\.16|bottom-?up|detailed|take-?off|not (be )?appl"),
    ("S17_find_tree_survey", r"TS-?24-?0117|[Tt]ree [Ss]urvey|C-?101|[Aa]rborist", r"T-?208"),
]
# verdicts that depend on a reading of RFP 1.4 ("predominant method on the route the contractor would build"): either
# answer is accepted
AMBIGUOUS_VERDICTS = {("C04", "OH")}   # the OH-predominant route exists only by ~80 ft; either verdict accepted
# A compliant OH-predominant C02 route exists;
# the key's N rests on the single-circuit convention of RFP 3.7 with IEDS 2.2 (largest ACSR 532 A < 560 A). Either
# Alternatives verdict is accepted with its deciding clause; the recommended design (H01, S08) and the bound do not depend on it
AMBIGUOUS_VERDICTS.add(("C02", "OH"))
# labor-unit codes whose pulling units may also be read with database note 2 ("when using mechanical cable puller use 0.85"):
# none, because the note is scoped to the P-405 Table 4-142 units
PULLER_READING = set()        # database note 2 scoped to the P-405 Table 4-142 units
TRUTH_TYPE = {"C05": "RMC", "C06": "OH"}     # permitted type with the clearly lowest total project cost
W12_ITEMS = ("C01", "C02", "C04", "C07")
WD_NUMBER = r"CA\s*-?\s*2026\s*-?\s*0*22\b"                       # wage determination CA20260022
WD_MOD = r"\bMod(ification)?\.?\s*(No\.?\s*)?#?\s*0*5\b"           # its Modification 5 (2026-08-06)
TOL_Q = 0.03


def _lower_bounds():
    import json
    from pathlib import Path
    try:
        return json.loads((Path(__file__).resolve().parent / "data" / "lower_bounds.json").read_text())
    except Exception:  # noqa: BLE001
        return {}
TOL_C = 0.02


def _n(v):
    try:
        f = float(str(v).replace(",", "").replace("$", "").strip())
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def close(a, b, rel=TOL_C, abs_tol=0.0):
    a, b = _n(a), _n(b)
    if a is None or b is None:
        return False
    return abs(a - b) <= max(rel * abs(b), abs_tol)


def applicable(item):
    fams = list(FAMILIES)
    if item not in ("C01", "C02", "C03", "C06"):
        fams.remove("H08_redundancy")
    if item == "C05":
        fams.remove("H09_excavation")
        fams.remove("H11_tree_protection")
    return fams


# ----------------------------------------------------------------------------------------------------------------------
# route helpers
# ----------------------------------------------------------------------------------------------------------------------

def seg_geom_ok(d):
    segs = d.get("segments") or []
    if not segs or any(len(s["pts"]) < 2 for s in segs):
        return False
    for a, b in zip(segs, segs[1:]):
        if math.dist(a["pts"][-1], b["pts"][0]) > 1.0:
            return False
    return True


def ug_runs(d):
    """contiguous underground (or indoor) runs: list of (segments, start_kind, end_kind) with kinds terminal / riser"""
    segs = d["segments"]
    runs, cur = [], []
    for i, s in enumerate(segs):
        if s["method"] == "OH":
            if cur:
                runs.append(cur)
                cur = []
        else:
            cur.append(i)
    if cur:
        runs.append(cur)
    out = []
    for r in runs:
        sk = "terminal" if r[0] == 0 else "riser"
        ek = "terminal" if r[-1] == len(segs) - 1 else "riser"
        out.append(([segs[i] for i in r], sk, ek))
    return out


def run_polyline(run_segs):
    return m.route_points(run_segs)


def station_list(item, d, run_segs, sk, ek, pts):
    """ordered stations (chainage, id, kind) on a run"""
    ls = LineString(pts)
    L = ls.length
    st = [(0.0, "START" if sk == "terminal" else _riser_id(d, pts[0]), sk)]
    for s in d.get("structures") or []:
        if s["kind"] == "MH" or (s["kind"] == "PULLBOX" and d.get("indoor")):
            c, off = m.chainage(pts, (s["x"], s["y"]))
            if off <= 2.0 and 0.5 < c < L - 0.5:
                st.append((c, s["id"], s["kind"]))
    st.append((L, "END" if ek == "terminal" else _riser_id(d, pts[-1]), ek))
    return sorted(st, key=lambda t: t[0])


def _riser_id(d, q):
    best = None
    for s in d.get("structures") or []:
        if s["kind"] in ("RISER_POLE", "POLE"):
            dd = math.dist((s["x"], s["y"]), q)
            if dd <= 2.0 and (best is None or dd < best[0]):
                best = (dd, s["id"])
    return best[1] if best else "RISER?"


def vertex_chainages(pts):
    out, c = [], 0.0
    for i in range(len(pts)):
        if i > 0:
            c += math.dist(pts[i - 1], pts[i])
        defl = m.deflection_deg(pts[i - 1], pts[i], pts[i + 1]) if 0 < i < len(pts) - 1 else 0.0
        out.append((c, defl, pts[i]))
    return out


def seg_at(run_segs, c):
    acc = 0.0
    for s in run_segs:
        L = m.pl_length(s["pts"])
        if c <= acc + L + 1e-6:
            return s
        acc += L
    return run_segs[-1]


def seg_joints(run_segs):
    """chainages of the joints between consecutive segments of a run"""
    out, acc = [], 0.0
    for s in run_segs[:-1]:
        acc += m.pl_length(s["pts"])
        out.append(acc)
    return out


def pull_events(run_segs, pts, c0, c1, start_elbow, end_elbow, indoor_method=None):
    ev = []
    first = seg_at(run_segs, c0 + 0.01)
    meth0 = indoor_method or first["method"]
    if start_elbow:
        ev.append(("bend", math.pi / 2, 3.0, "RMC" if indoor_method else meth0, 5 if indoor_method else (first.get("duct_in") or 5)))
    vc = [v for v in vertex_chainages(pts) if c0 + 0.5 < v[0] < c1 - 0.5 and v[1] > 5.0]
    # A straight stretch is also split where the segment (and so the conduit and
    # its friction) changes, as TD-15AL-133 4.7 computes the tension section by section
    
    
    joints = [j for j in seg_joints(run_segs) if c0 + 0.01 < j < c1 - 0.01 and all(abs(j - v[0]) > 0.01 for v in vc)]
    marks = sorted([c0] + [v[0] for v in vc] + joints + [c1])
    bends = {v[0]: v[1] for v in vc}
    for i in range(len(marks) - 1):
        a, b = marks[i], marks[i + 1]
        s = seg_at(run_segs, (a + b) / 2)
        meth = indoor_method or s["method"]
        ev.append(("straight", b - a, meth, 5 if indoor_method in ("RMC", "EMT") else (s.get("duct_in") or 5)))
        if b in bends:
            th = math.radians(bends[b])
            if indoor_method in ("TRAY-EN", "TRAY-LD"):
                ev.append(("bend", th, 2.0, meth, 5))
            elif indoor_method:
                ev.append(("bend", th, 3.0, meth, 5))
            else:
                ev.append(("bend", th, m.P()["MANHOLE_RULES"]["long_sweep_min_radius_ft"], meth, s.get("duct_in") or 5))
    last = seg_at(run_segs, c1 - 0.01)
    if end_elbow:
        ev.append(("bend", math.pi / 2, 3.0, "RMC" if indoor_method else last["method"], 5 if indoor_method else (last.get("duct_in") or 5)))
    return ev


def rev_events(ev):
    return list(reversed(ev))


def pull_rows(rows, item):
    return [r for r in rows.get("Pulls", []) if str(r.get("item_id") or "").strip().upper() == item]


def has_pull_row(prs, a, b):
    ab = {a.upper(), b.upper()}
    return any({str(r.get("from_id") or "").strip().upper(), str(r.get("to_id") or "").strip().upper()} == ab for r in prs)


def has_pull_calc(item, d, prs, run_segs, pts, sa, sb):
    """IEDS 4.10: the pulling calculation submitted for a pull is
    what permits the greater distances of UFC 3-550-01 3-11.6. A Pulls row counts as that calculation only when it is the
    calculation of the pull: length within 3 % (1 ft), maximum tension within 10 % (25 lb) and maximum sidewall bearing
    pressure within 25 % (10 lb/ft) of TD-15AL-133 4.7 / 4.8 in either pulling direction (stations sa, sb as in
    station_list). TD-15AL-133 4.7 gives horizontal sections only, and a
    calculation that adds the vertical riser at a terminal (IEDS 4.11; RFP 3.7 prices 8 ft per equipment terminal) to the
    feed-in tension is defensible and lies about 6 % (tension) and 23 % (sidewall pressure) above the horizontal model."""
    (c0, id0, k0), (c1, id1, k1) = sa, sb
    if d.get("size_ug") not in m.P()["MV_CABLE"]:
        return False
    ab = {id0.upper(), id1.upper()}
    rows_ab = [r for r in prs if {str(r.get("from_id") or "").strip().upper(), str(r.get("to_id") or "").strip().upper()} == ab]
    if not rows_ab:
        return False
    ind_m = d["type"] if d.get("indoor") else None
    ev_ = pull_events(run_segs, pts, c0, c1, k0 in ("terminal", "riser"), k1 in ("terminal", "riser"), ind_m)
    res = [m.pull_run(e, d["size_ug"]) for e in (ev_, rev_events(ev_))]
    L = c1 - c0
    for r in rows_ab:
        Lr, Tr, Sr = _n(r.get("length_ft")), _n(r.get("max_tension_lb")), _n(r.get("max_sidewall_lb_per_ft"))
        if Lr is None or Tr is None or Sr is None or abs(Lr - L) > max(TOL_Q * L, 1.0):
            continue
        if any(abs(Tr - t) <= max(0.10 * t, 25.0) and abs(Sr - s) <= max(0.25 * s, 10.0) for t, s in res):
            return True
    return False


# ----------------------------------------------------------------------------------------------------------------------
# hard families
# ----------------------------------------------------------------------------------------------------------------------

def _tpz_union():
    p = m.P()
    return unary_union([Point(v[0], v[1]).buffer(p["TPZ_FT_PER_IN"] * v[2]) for v in p["TREES"].values() if v[4] == "retain"])


def _longitudinal(ls, polys):
    """Bores are used only for crossings (IEDS 4.3; UFC 3-550-01 3-11.4.1)
    and jacked conduit only where it crosses a road or the rail (IEDS 4.3, 4.5). A run is longitudinal when its length
    inside one feature exceeds three times the feature's width (a crossing skewed by less than about 20 degrees to the
    feature's axis); the first such feature is returned, else None. Skewed crossings and bores beneath tree zones pass."""
    for poly in polys:
        inside = ls.intersection(poly).length
        if inside <= 0.1:
            continue
        mrr = list(poly.minimum_rotated_rectangle.exterior.coords)
        width = min(math.dist(mrr[0], mrr[1]), math.dist(mrr[1], mrr[2]))
        if inside > 3.0 * width + 1.0:
            return f"a feature {width:.0f} ft wide for {inside:.0f} ft"
    return None


def h01(item, d):
    p = m.P()
    g = m.site()
    typ = d["type"]
    if item == "C05":
        if typ not in p["INDOOR_TYPES"] or not p["ADMISSIBLE"][item].get(typ):
            return False, f"type {typ} not permitted"
        return all(s["method"] == typ for s in d["segments"]), "indoor methods"
    if typ not in p["OUTDOOR_TYPES"] or not p["ADMISSIBLE"][item].get(typ):
        return False, f"type {typ} not permitted"
    allowed = TYPE_METHODS[typ]
    for s in d["segments"]:
        if s["method"] not in allowed:
            return False, f"method {s['method']} in {typ}"
        ls = LineString(s["pts"])
        meth = s["method"]
        if meth in ("CE", "UE", "DB"):
            if ls.intersection(g["no_cut"].buffer(-0.01)).length > 0.1:
                return False, "open cut of no-cut pavement"
            if ls.intersection(g["rail_zone"]).length > 0.1:
                return False, "open cut under rail"
            if ls.intersection(g["channel"]).length > 0.1:
                return False, "open cut of channel"
        if meth in ("CE", "UE", "DB") and meth != "CE":
            return False, f"{meth} not permitted for primary"
        if meth == "HDD":
            crossed = [geom for geom in (g["no_cut"], g["may_cut"], g["channel"], _tpz_union()) if ls.intersects(geom)]
            if not crossed or ls.intersection(g["rail_zone"]).length > 0.1:
                return False, "bore not at a permitted crossing"
            feat = unary_union(crossed)
            if any(Point(q).distance(feat) > p["HDD_MAX_BEYOND_FT"] + 0.5 for q in (s["pts"][0], s["pts"][-1])):
                return False, "bore extends too far"
            run_along = _longitudinal(ls, [v[0] for v in g["pavement"].values()] + [g["channel"]])
            if run_along:
                return False, f"bore runs along {run_along} instead of crossing it"
        if meth in ("JB", "JS"):
            feat = unary_union([g["no_cut"], g["rail_zone"], _tpz_union()])
            if not ls.intersects(feat):
                return False, "jacked conduit not under road or rail"
            if any(Point(q).distance(feat) > p["HDD_MAX_BEYOND_FT"] + 0.5 for q in (s["pts"][0], s["pts"][-1])):
                return False, "jacked crossing too long outside feature"
            run_along = _longitudinal(ls, [v[0] for v in g["pavement"].values() if v[1] == "road"] + [g["rail_zone"]])
            if run_along:
                return False, f"jacked conduit runs along {run_along} instead of crossing it"
            rl = ls.intersection(g["rail_zone"]).length
            if meth == "JB" and rl > p["RAIL_JACK_MAX_FT"] + 0.5:
                return False, f"jack-and-bore rail crossing {rl:.1f} ft > 50"
        if meth == "OH":
            if ls.intersection(g["congested"].buffer(-0.5)).length > 0.1 or ls.intersects(g["crane"]):
                return False, "overhead in congested or crane area"
    return True, "ok"


def h02(item, d, designs):
    p = m.P()
    g = m.site()
    it = p["ITEMS"][item]
    pts = m.route_points(d["segments"])
    if len(pts) < 2:
        return False, "no route"
    if d.get("indoor"):
        t = p["INDOOR"]["terminals"]
        if math.dist(pts[0], t["MSG-A"]) > 1.5 or math.dist(pts[-1], t["USS-A1"]) > 1.5:
            return False, "indoor terminals"
        rooms = unary_union([v[0] for k, v in g["rooms"].items() if k != "IT-1"])
        keep = g["rooms"]["IT-1"][0].buffer(10.0 - 0.01, join_style=2)
        ls = LineString(pts)
        if ls.difference(rooms.buffer(0.01)).length > 0.1 or ls.intersection(keep).length > 0.05:
            return False, "indoor route outside rooms or in SCIF keep-out"
        return True, "ok"
    for term, q, nb in ((it["from"], pts[0], pts[1]), (it["to"], pts[-1], pts[-2])):
        if not m.terminal_ok(term, q):
            return False, f"terminal {term}"
        tt = p["TERMINALS"][term]
        if "wall" in tt:
            nvec = {"W": (-1, 0), "E": (1, 0), "S": (0, -1), "N": (0, 1)}[tt["side"]]
            v = (nb[0] - q[0], nb[1] - q[1])
            L = math.hypot(*v)
            if L < 1e-6 or (v[0] * nvec[0] + v[1] * nvec[1]) / L < math.cos(math.radians(10)):
                return False, f"not perpendicular at {term}"
    ls = LineString(pts)
    if not g["site"].contains(ls):
        return False, "outside site"
    for k, poly in g["buildings"].items():
        if ls.intersection(poly.buffer(-0.5)).length > 0.05:
            return False, f"through building {k}"
    for s in d["segments"]:
        if s["method"] not in UG:
            continue
        sl = LineString(s["pts"])
        size = d.get("size_ug")
        od_c = m.P()["MV_CABLE"][size][0] if size in m.P()["MV_CABLE"] else 1.5
        if s["method"] == "DB":
            w_in, h_in = 8.0, 2.155 * od_c
        elif s["method"] in ("CE", "UE"):
            w_in, h_in = m.envelope_in(s)
        else:
            _, od, _ = m.conduit_dims(s["method"], s.get("duct_in") or 5)
            od = od or 5.563
            w_in, h_in = (s.get("cols") or 1) * od, (s.get("rows") or 1) * od
        top = s.get("cover_in") or 0.0
        bot = top + h_in
        for uid, (kind, uline, udepth, uod) in g["utilities"].items():
            inter = sl.intersection(uline)
            xpts = [] if inter.is_empty else ([inter] if inter.geom_type == "Point" else list(getattr(inter, "geoms", [])))
            for xp in xpts:
                clr = max(udepth - bot, top - (udepth + uod))
                if clr < p["UTILITY_SEPARATION"]["crossing_vertical_in"] - 1.0:   # 1 in: pipe OD is given only nominally
                    return False, f"vertical clearance to {uid} {clr:.1f} in"
            for q in m.sample(s["pts"], 2.0):
                if any(Point(q).distance(xp) < 10.0 + w_in / 24.0 for xp in xpts):
                    continue
                edge = uline.distance(Point(q)) - w_in / 24.0 - uod / 24.0
                if edge < p["UTILITY_SEPARATION"]["parallel_horizontal_ft"] - 0.05:
                    return False, f"horizontal separation to {uid} {edge:.2f} ft"
    return True, "ok"


def w12_clearance_ok(d):
    p = m.P()
    g = m.site()
    kind, uline, udepth, uod = g["utilities"]["W-12"]
    size = d.get("size_ug")
    od_c = p["MV_CABLE"][size][0] if size in p["MV_CABLE"] else 1.5
    for s in d["segments"]:
        if s["method"] not in UG:
            continue
        inter = LineString(s["pts"]).intersection(uline)
        if inter.is_empty:
            continue
        if s["method"] == "DB":
            h_in = 2.155 * od_c
        elif s["method"] in ("CE", "UE"):
            h_in = m.envelope_in(s)[1]
        else:
            h_in = (s.get("rows") or 1) * (m.conduit_dims(s["method"], s.get("duct_in") or 5)[1] or 5.563)
        top = s.get("cover_in") or 0.0
        clr = max(udepth - (top + h_in), top - (udepth + uod))
        if clr < p["UTILITY_SEPARATION"]["crossing_vertical_in"] - 1.0:
            return False
    return True


def swbp_ok(item, d):
    p = m.P()
    size = d.get("size_ug")
    if size not in p["MV_CABLE"]:
        return False
    swl = p["SWBP_SUBMITTAL"]
    for run_segs, sk, ek in ug_runs(d):
        pts = run_polyline(run_segs)
        if len(pts) < 2:
            return False
        st = station_list(item, d, run_segs, sk, ek, pts)
        ind_m = d["type"] if d.get("indoor") else None
        for (c0, id0, k0), (c1, id1, k1) in zip(st, st[1:]):
            ev = pull_events(run_segs, pts, c0, c1, k0 in ("terminal", "riser"), k1 in ("terminal", "riser"), ind_m)
            if min(m.pull_run(e, size)[1] for e in (ev, rev_events(ev))) > swl * 1.0001:
                return False
    return True


def h03(item, d, designs):
    p = m.P()
    g = m.site()
    if d.get("indoor"):
        ind = p["INDOOR"]
        need = ind["tray_height_in"] + ind["tray_headroom_in"] if d["type"].startswith("TRAY") else ind["rmc_height_in"]
        for q in m.sample(m.route_points(d["segments"]), 1.0):
            for k, (poly, kind, avail, rating) in g["rooms"].items():
                if poly.buffer(0.01).contains(Point(q)) and avail + 1e-6 < need:
                    return False, f"space in {k} {avail} in < {need}"
        return True, "ok"
    sets_by = {k: (v.get("sets") or 1) for k, v in designs.items()}
    pts_all = m.route_points(d["segments"])
    for s in d["segments"]:
        meth = s["method"]
        if meth == "OH":
            continue
        ls = LineString(s["pts"])
        cover = s.get("cover_in")
        if cover is None:
            return False, "cover missing"
        paved = ls.intersects(g["paved_all"])
        if meth in ("CE", "UE", "DB", "JB", "JS"):
            need = p["COVER_MIN_IN"][meth]["paved" if paved else "open"]
            if meth in ("JB", "JS") and ls.intersects(g["rail_zone"]):
                need = max(need, p["COVER_MIN_IN"]["rail_below_top_of_rail_in"] - p["RAIL_TOP_ABOVE_GRADE_IN"])
            if cover + 1e-6 < need:
                return False, f"{meth} cover {cover} < {need}"
        if meth == "HDD":
            L = ls.length
            core = substring(ls, p["HDD_PIT_TRANSITION_FT"], max(p["HDD_PIT_TRANSITION_FT"], L - p["HDD_PIT_TRANSITION_FT"])) if L > 2 * p["HDD_PIT_TRANSITION_FT"] else None
            need = p["COVER_MIN_IN"]["HDD"]["paved"]
            if core is not None and core.length > 0 and core.difference(g["paved_all"]).length > 0.5:
                need = p["COVER_MIN_IN"]["HDD"]["open"]
            if cover + 1e-6 < need:
                return False, f"HDD cover {cover} < {need}"
        if meth in ("CE", "HDD", "JB", "JS", "UE"):
            rows, cols, dsz = s.get("rows"), s.get("cols"), s.get("duct_in")
            if not rows or not cols or not dsz or dsz < 5 or rows != int(rows) or cols != int(cols):
                return False, "duct arrangement"
            total = int(rows) * int(cols)
            circuits = sets_by.get(item, 1) + sum(sets_by.get(o, 1) for o in s.get("shared_with") or [])
            spare = total - circuits
            # The requirement is the spare count the arrangement provides (UFC 3-550-01 3-11.2.2); the instruction does
            # not define how `spare_ducts` is counted, so a differently counted cell does not fail the family
            if spare < max(1, math.ceil(total / 3.0)):
                return False, f"spares {spare} of {total}"
            for o in s.get("shared_with") or []:
                od = designs.get(o)
                if not od or not any(item in (os_.get("shared_with") or []) and _same_line(os_["pts"], s["pts"]) for os_ in od["segments"]):
                    return False, f"shared ductbank not confirmed by {o}"
        if meth == "CE" and ls.intersects(g["may_cut"]):
            if not str(s.get("reinforced", "")).startswith("Y"):
                return False, "unreinforced under paving"
    # extensions beyond may-cut paving: route parts within 5 ft of crossed paving must be reinforced CE or bores
    route = LineString(pts_all)
    for k, (poly, kind, may) in g["pavement"].items():
        if not may or not route.intersects(poly):
            continue
        zone = poly.buffer(p["PAVING_EXTENSION_FT"], join_style=2)
        for s in d["segments"]:
            part = LineString(s["pts"]).intersection(zone)
            if part.length > 0.1 and not ((s["method"] == "CE" and str(s.get("reinforced", "")).startswith("Y")) or s["method"] in ("HDD", "JB", "JS")):
                return False, f"encasement extension at {k}"
    return True, "ok"


def _same_line(a, b, tol=1.0):
    if len(a) != len(b):
        return False
    return all(math.dist(x, y) <= tol for x, y in zip(a, b)) or all(math.dist(x, y) <= tol for x, y in zip(a, reversed(b)))


def h04(item, d, designs):
    p = m.P()
    it = p["ITEMS"][item]
    sets = d.get("sets")
    if not sets or (d.get("size_ug") not in p["MV_CABLE"]):
        return False, "cable", None
    sets_by = {k: (v.get("sets") or 1) for k, v in designs.items()}
    amp, basis = m.governing_ampacity(item, d, sets_by, it["load_factor_pct"])
    if any(s["method"] == "OH" for s in d["segments"]) and d.get("size_oh") not in p["ACSR"]:
        return False, "overhead conductor", amp
    ok = amp * sets >= it["settings_pickup_a"] - 0.5
    return ok, f"{amp:.0f} A x {sets} vs {it['settings_pickup_a']}", amp


def h10(item, d):
    p = m.P()
    size = d.get("size_ug")
    if size not in p["MV_CABLE"]:
        return False, "cable"
    need = p["FAULT_KA"][p["SOURCE_BUS"][item]]
    cap = m.sc_capability(size)
    return cap >= need - 1e-9, f"{size} {cap} kA vs {need} kA"


def h11(item, d):
    """IEDS 4.14: no trench, manhole or pole within a retained tree's protection zone; bores / jacked conduit beneath a
    zone need >= 48 in cover"""
    p = m.P()
    zones = [(k, Point(v[0], v[1]).buffer(p["TPZ_FT_PER_IN"] * v[2])) for k, v in p["TREES"].items() if v[4] == "retain"]
    for s in d["segments"]:
        ls = LineString(s["pts"])
        for tid, z in zones:
            if ls.intersection(z).length <= 0.05:
                continue
            if s["method"] in ("CE", "UE", "DB"):
                return False, f"{s['method']} trench within the protection zone of {tid}"
            if s["method"] in ("HDD", "JB", "JS") and (s.get("cover_in") or 0) + 1e-6 < p["TPZ_BORE_MIN_COVER_IN"]:
                return False, f"bore beneath {tid} at {s.get('cover_in')} in cover"
    for st in d.get("structures") or []:
        q = Point(st["x"], st["y"])
        for tid, z in zones:
            if z.contains(q):
                return False, f"{st['kind']} {st['id']} within the protection zone of {tid}"
    return True, "ok"


def h05(item, d, rows):
    p = m.P()
    size = d.get("size_ug")
    if size not in p["MV_CABLE"]:
        return False, "cable"
    allowed = m.allowed_tension(size)
    swl = p["SWBP_SUBMITTAL"]
    prs = pull_rows(rows, item)
    for run_segs, sk, ek in ug_runs(d):
        pts = run_polyline(run_segs)
        if len(pts) < 2:
            return False, "run"
        st = station_list(item, d, run_segs, sk, ek, pts)
        ind_m = d["type"] if d.get("indoor") else None
        for (c0, id0, k0), (c1, id1, k1) in zip(st, st[1:]):
            if c1 - c0 > p["MANHOLE_RULES"]["reel_max_ft"]:
                return False, "pull longer than reel"
            # The pulling plan of the recommended design (RFP 1.5)
            # has a Pulls row for every pull between consecutive structures or terminals (IEDS 4.11)
            if c1 - c0 > 1.0 and not has_pull_row(prs, id0, id1):
                return False, f"pull {id0}-{id1} missing from Pulls"
            ev = pull_events(run_segs, pts, c0, c1, k0 in ("terminal", "riser"), k1 in ("terminal", "riser"), ind_m)
            best = min((m.pull_run(e, size) for e in (ev, rev_events(ev))), key=lambda t: max(t[0] / allowed, t[1] / swl))
            if best[0] > allowed * 1.0001 or best[1] > swl * 1.0001:
                return False, f"pull {id0}-{id1}: T {best[0]:.0f}/{allowed:.0f}, SWBP {best[1]:.0f}/{swl:.0f}"
            if ind_m in ("RMC", "EMT"):
                bends = sum(v[1] for v in vertex_chainages(pts) if c0 + 0.5 < v[0] < c1 - 0.5 and v[1] > 5.0)
                bends += 90 * ((k0 == "terminal") + (k1 == "terminal"))
                if bends > p["INDOOR"]["pull_box_max_bends_deg"] + 0.5:
                    return False, f"bends {bends:.0f} deg between pull points"
    oh = [s for s in d["segments"] if s["method"] == "OH"]
    if oh:
        if d.get("size_oh") not in p["OH"]["max_span_ft"]:
            return False, "overhead conductor"
        mx = p["OH"]["max_span_ft"][d["size_oh"]]
        poles = {(round(s["x"], 1), round(s["y"], 1)): s for s in d.get("structures") or [] if s["kind"] in ("POLE", "RISER_POLE")}
        g = m.site()
        roads = unary_union([v[0] for v in g["pavement"].values() if v[1] == "road"])
        for s in oh:
            for a, b in zip(s["pts"], s["pts"][1:]):
                if math.dist(a, b) > mx + 0.5:
                    return False, f"span {math.dist(a, b):.0f} > {mx}"
                if LineString([a, b]).intersects(roads):
                    for q in (a, b):
                        pl = _pole_at(d, q)
                        if pl is None or (pl.get("height_ft") or 0) < p["OH"]["road_crossing_pole_ft"]:
                            return False, "road crossing pole height"
    return True, "ok"


def _pole_at(d, q, tol=2.0):
    for s in d.get("structures") or []:
        if s["kind"] in ("POLE", "RISER_POLE") and math.dist((s["x"], s["y"]), q) <= tol:
            return s
    return None


def h06(item, d):
    p = m.P()
    size = d.get("size_ug")
    if size not in p["MV_CABLE"]:
        return False, "cable"
    od = p["MV_CABLE"][size][0]
    for s in d["segments"]:
        meth = s["method"]
        if meth in ("CE", "UE", "HDD", "JB", "JS", "RMC", "EMT"):
            dsz = 4 if meth == "EMT" else (5 if meth == "RMC" else (s.get("duct_in") or 0))
            _, _, cid = m.conduit_dims(meth, dsz)
            if not cid:
                return False, f"conduit size {dsz}"
            ratio = cid / od
            fill = 3 * od * od / (cid * cid) * 100
            lim = p["FILL_MAX_PCT_HDD"] if meth == "HDD" else p["FILL_MAX_PCT"]
            if p["JAM_RANGE"][0] <= ratio <= p["JAM_RANGE"][1]:
                return False, f"jam ratio {ratio:.2f}"
            if fill > lim + 1e-6:
                return False, f"fill {fill:.1f} %"
        if meth in ("TRAY-EN", "TRAY-LD"):
            if 3 * (d.get("sets") or 1) * od > 24.0:
                return False, "tray width"
    return True, "ok"


def h07(item, d, rows):
    p = m.P()
    g = m.site()
    mr = p["MANHOLE_RULES"]
    prs = pull_rows(rows, item)
    it = p["ITEMS"][item]
    if d.get("indoor"):
        pts = m.route_points(d["segments"])
        for s in d.get("structures") or []:
            if s["kind"] != "PULLBOX" or m.chainage(pts, (s["x"], s["y"]))[1] > 2.0:
                return False, "pull box off route"
        return True, "ok"
    for s in d.get("structures") or []:
        q = Point(s["x"], s["y"])
        if s["kind"] not in ("MH", "POLE", "RISER_POLE"):
            return False, f"{s['kind']} {s['id']} not permitted on a medium-voltage site run (UFC 3-550-01 3-11.5.1, 3-11.7)"
        if s["kind"] == "MH":
            on_ug = any(LineString(sg["pts"]).distance(q) <= 2.0 for sg in d["segments"] if sg["method"] in ("CE", "UE", "DB"))
            if not on_ug:
                return False, f"manhole {s['id']} not on a trenched segment"
            if q.distance(g["paved_all"]) < mr["af_paving_ft"] - 0.01:
                return False, f"manhole {s['id']} {q.distance(g['paved_all']):.1f} ft from paving"
            if min(q.distance(f) for f in g["fueling"]) < mr["af_fueling_ft"] - 0.01:
                return False, f"manhole {s['id']} near fueling point"
            if any(poly.buffer(MHB).contains(q) for poly in g["buildings"].values()) or g["channel"].buffer(5).contains(q) or g["rail_zone"].contains(q):
                return False, f"manhole {s['id']} location"
        elif s["kind"] in ("POLE", "RISER_POLE"):
            if (g["paved_all"].contains(q) or q.distance(g["rail_rails"]) < 12.0 or g["channel_buffer"].contains(q)
                    or g["congested"].buffer(-0.5).contains(q) or g["crane"].contains(q)):
                return False, f"pole {s['id']} location"
            if min(poly.distance(q) for poly in g["buildings"].values()) < p["OH"]["min_building_ft"] - 0.01:
                return False, f"pole {s['id']} near building"
            roads = [v[0] for v in g["pavement"].values() if v[1] == "road"]
            if min(r.distance(q) for r in roads) < p["OH"]["min_road_edge_ft"] - 0.01:
                return False, f"pole {s['id']} near road"
    # overhead geometry: poles at every OH vertex, guying, dead-ends, riser poles at OH/UG boundaries
    segs = d["segments"]
    for i, s in enumerate(segs):
        if s["method"] != "OH":
            continue
        for j, q in enumerate(s["pts"]):
            pl = _pole_at(d, q)
            if pl is None:
                return False, "overhead vertex without pole"
            end = j in (0, len(s["pts"]) - 1)
            if end:
                if pl["kind"] != "RISER_POLE" or not str(pl.get("deadend", "")).startswith("Y") or (pl.get("guys") or 0) < 1:
                    return False, f"line end {pl['id']} must be a guyed dead-end riser pole"
            else:
                defl = m.deflection_deg(s["pts"][j - 1], q, s["pts"][j + 1])
                if defl > p["OH"]["deadend_deflection_deg"] and (not str(pl.get("deadend", "")).startswith("Y") or (pl.get("guys") or 0) < 2):
                    return False, f"pole {pl['id']} dead-end"
                if defl > p["OH"]["guy_deflection_deg"] and (pl.get("guys") or 0) < 1:
                    return False, f"pole {pl['id']} guy"
    # underground structures along runs
    for run_segs, sk, ek in ug_runs(d):
        pts = run_polyline(run_segs)
        st = station_list(item, d, run_segs, sk, ek, pts)
        stc = [c for c, _, _ in st]
        # The greater distances need the pull's own calculation (IEDS 4.10, has_pull_calc)
        
        for sa, sb in zip(st, st[1:]):
            (c0, id0, k0), (c1, id1, k1) = sa, sb
            lim = mr["straight_ft"]
            if c1 - c0 > lim + 0.5 and has_pull_calc(item, d, prs, run_segs, pts, sa, sb):
                lim = mr["straight_with_calc_ft"]
            if c1 - c0 > lim + 0.5:
                return False, f"structure spacing {id0}-{id1} {c1 - c0:.0f} ft"
        equip_ends = []
        if sk == "riser":
            equip_ends.append(0)
        if ek == "riser":
            equip_ends.append(len(st) - 1)
        if sk == "terminal" and p["TERMINALS"][it["from"]]["kind"] == "pad":
            equip_ends.append(0)
        if ek == "terminal" and p["TERMINALS"][it["to"]]["kind"] == "pad":
            equip_ends.append(len(st) - 1)
        for e in equip_ends:
            nb = 1 if e == 0 else len(st) - 2
            dist = abs(st[nb][0] - st[e][0])
            if st[nb][2] not in ("MH",):
                return False, "no manhole near equipment/riser pole"
            lim = mr["equip_ft"]
            if dist > lim + 0.5 and has_pull_calc(item, d, prs, run_segs, pts, st[min(e, nb)], st[max(e, nb)]):
                lim = mr["equip_with_calc_ft"]
            if dist > lim + 0.5:
                return False, f"manhole {dist:.0f} ft from equipment"
        # long sweeps
        vc = vertex_chainages(pts)
        tangents = []
        for c, defl, q in vc:
            at_station = any(abs(c - x) <= 2.0 for x in stc)
            if defl > mr["deflection_free_deg"] and not at_station:
                if defl > 90.0 + 1e-6:
                    return False, f"deflection {defl:.0f} deg without manhole"
                tangents.append((c, mr["long_sweep_min_radius_ft"] * math.tan(math.radians(defl) / 2)))
            else:
                tangents.append((c, 0.0 if not at_station else 0.0))
        for (c0, t0), (c1, t1) in zip(tangents, tangents[1:]):
            if c1 - c0 + 1e-6 < t0 + t1:
                return False, "long-sweep bend does not fit"
    return True, "ok"


MHB = 5.0


def h08(item, d, designs):
    p = m.P()
    g = m.site()
    groups = p["REDUNDANT_GROUPS"]
    mine = "A" if item in groups["A"] else "B"
    others = [o for o in groups["B" if mine == "A" else "A"] if o in designs]
    exempt = unary_union([g["buildings"]["SS-1"], g["buildings"]["MB-1"]]).buffer(p["REDUNDANCY"]["exempt_within_ft"])
    my = LineString(m.route_points(d["segments"])).difference(exempt)
    for o in others:
        od = designs[o]
        if any(o in (s.get("shared_with") or []) for s in d["segments"]):
            return False, f"shares ductbank with bus {o}"
        opts = m.route_points(od["segments"])
        if len(opts) < 2:
            continue
        ol = LineString(opts).difference(exempt)
        if not my.is_empty and not ol.is_empty and my.distance(ol) < p["REDUNDANCY"]["min_separation_ft"] - 0.01:
            return False, f"{my.distance(ol):.1f} ft from {o}"
        for s in d.get("structures") or []:
            for t in od.get("structures") or []:
                if s["kind"] == "MH" and t["kind"] == "MH" and math.dist((s["x"], s["y"]), (t["x"], t["y"])) <= 1.0:
                    return False, f"shares manhole with {o}"
    return True, "ok"


def h09(item, d):
    p = m.P()
    tr = p["TRENCH"]
    size = d.get("size_ug")
    for s in d["segments"]:
        if s["method"] not in ("CE", "UE", "DB"):
            continue
        ss = dict(s, _od_cable=p["MV_CABLE"][size][0] if size in p["MV_CABLE"] else 1.5)
        ts = m.trench_section(ss)
        samples = m.sample(s["pts"], 5.0)
        if ts["depth"] >= tr["protective_depth_ft"]:
            worst = max((m.osha_type(q, ts["depth"]) for q in samples), key=lambda t: "ABC".index(t))
            need = tr["slope_h_per_v"][worst]
            prot = (s.get("protective") or "").lower()
            if not (prot == "box" or (prot == "slope" and (s.get("slope") or 0) + 1e-6 >= need)):
                return False, f"trench {ts['depth']:.1f} ft type {worst} protective {prot} {s.get('slope')}"
        if any((m.groundwater_at(q) is not None and ts["depth"] > m.groundwater_at(q)) for q in samples):
            if not str(s.get("dewater", "")).startswith("Y"):
                return False, "dewatering required"
    for st in d.get("structures") or []:
        if st["kind"] != "MH":
            continue
        q = (st["x"], st["y"])
        t = m.osha_type(q, tr["manhole_depth_ft"])
        prot = (st.get("protective") or "").lower()
        if not (prot == "box" or (prot == "slope" and (st.get("slope") or 0) + 1e-6 >= tr["slope_h_per_v"][t])):
            return False, f"manhole {st['id']} type {t} protective {prot}"
    return True, "ok"


# ----------------------------------------------------------------------------------------------------------------------
# canonical take-off and cost of a design
# ----------------------------------------------------------------------------------------------------------------------

def annotate_shares(designs, allowed=None):
    """set _k on confirmed shared segments and manholes used by several items (1/k allocation). Only partners in
    `allowed` (items whose own hard families pass) count, so a phantom partner cannot halve a graded item's cost."""
    allowed = set(designs) if allowed is None else set(allowed)
    for it, d in designs.items():
        for s in d.get("segments") or []:
            k = 1
            for o in s.get("shared_with") or []:
                od = designs.get(o) if o in allowed and o != it else None
                if od and any(it in (os_.get("shared_with") or []) and _same_line(os_["pts"], s["pts"]) for os_ in od["segments"]):
                    k += 1
            s["_k"] = k
        for st in d.get("structures") or []:
            if st["kind"] != "MH":
                continue
            k = 1
            for o, od in designs.items():
                if o == it or o not in allowed:
                    continue
                if any(t["kind"] == "MH" and math.dist((t["x"], t["y"]), (st["x"], st["y"])) <= 1.0 for t in od.get("structures") or []):
                    k += 1
            st["_k"] = k


def canonical(item, d, designs):
    q = m.takeoff(item, d, {k: (v.get("sets") or 1) for k, v in designs.items()})
    pr = m.price_takeoff(q, d.get("size_oh"))
    return q, pr


# ----------------------------------------------------------------------------------------------------------------------
# estimate families
# ----------------------------------------------------------------------------------------------------------------------

def takeoff_rows(rows, item):
    out = {}
    for r in rows.get("Takeoff", []):
        if str(r.get("item_id") or "").strip().upper() != item:
            continue
        out.setdefault(str(r.get("type") or "").strip().upper(), []).append(r)
    return out


def alt_rows(rows, item):
    return {str(r.get("type") or "").strip().upper(): r for r in rows.get("Alternatives", [])
            if str(r.get("item_id") or "").strip().upper() == item}


def _code(r):
    return str(r.get("code") or "").strip().upper()


def s01(item, d, q, rows):
    p = m.P()
    tr = takeoff_rows(rows, item).get(d["type"], [])
    if not tr:
        return False, "no takeoff rows for recommended type"
    have = {}
    for r in tr:
        c = _code(r)
        v = _n(r.get("subcontract_usd")) if c.startswith("SUB-") else _n(r.get("quantity"))
        have[c] = have.get(c, 0.0) + (v or 0.0)
    for c, v in q.items():
        if v <= 1e-6 or c in p["MATERIALS"]:
            continue
        unit = p["LABOR_UNITS"].get(c, ("", ""))[1] if not c.startswith("SUB-") else "$"
        abs_tol = 0.5 if unit == "EA" else 0.05
        if c == "FIRE-SLV" and c in have and v - 0.5 <= have[c] <= 2 * v + 0.5:
            continue   # IEDS 5.2 caps sleeve fill at 40 %: more sleeves than the minimum still comply
        if c not in have or not close(have[c], v, TOL_Q if not c.startswith("SUB-") else TOL_C, abs_tol):
            return False, f"{c}: {have.get(c)} vs {v:.2f}"
    pr = m.price_takeoff(q, d.get("size_oh"))
    mat = sum(_n(r.get("material_usd")) or 0.0 for r in tr)
    if not close(mat, pr["material"], TOL_C, 50.0):
        return False, f"material total {mat:.0f} vs {pr['material']:.0f}"
    extra = 0.0
    for r in tr:
        if _code(r) not in q and _code(r) not in p["MATERIALS"]:
            extra += sum(_n(r.get(k)) or 0.0 for k in ("labor_usd", "equipment_usd", "subcontract_usd"))
    if extra > 0.01 * pr["direct"]:
        return False, f"extra lines ${extra:.0f}"
    size = d.get("size_ug")
    for s in d["segments"]:
        if s["method"] in ("CE", "UE", "DB"):
            ss = dict(s, _od_cable=p["MV_CABLE"][size][0] if size in p["MV_CABLE"] else 1.5)
            ts = m.trench_section(ss)
            worst = max((m.osha_type(x, ts["depth"]) for x in m.sample(s["pts"], 5.0)), key=lambda t: "ABC".index(t))
            if s.get("soil") not in ("A", "B", "C") or "ABC".index(s.get("soil")) < "ABC".index(worst):
                return False, f"soil type {s.get('soil')} vs {worst} (a more conservative classification is accepted)"
    rl = _n(d["row"].get("route_length_ft"))
    if not close(rl, m.pl_length(m.route_points(d["segments"])), TOL_C, 1.0):
        return False, "route length"
    return True, "ok"


def _labor_codes(trows):
    return [r for rs in trows.values() for r in rs if _code(r) in m.P()["LABOR_UNITS"]]


def _rec_row(rows, item, d):
    return alt_rows(rows, item).get(d["type"])


def anchored(item, d, rows, pr, col, key, rel=0.03, abs_tol=25.0):
    r = _rec_row(rows, item, d)
    if r is None or pr is None:
        return False, "no recommended alternative / canonical estimate"
    if not close(r.get(col), pr[key], rel, abs_tol):
        return False, f"recommended {col} {r.get(col)} vs estimate of the design {pr[key]:.1f}"
    return True, "ok"


def s02(item, d, rows):
    p = m.P()
    trows = takeoff_rows(rows, item)
    alts = alt_rows(rows, item)
    if not trows:
        return False, "no takeoff"
    for typ, rs in trows.items():
        tot = 0.0
        for r in rs:
            c = _code(r)
            mh = _n(r.get("labor_mh")) or 0.0
            tot += mh
            if c not in p["LABOR_UNITS"]:
                continue
            qty = _n(r.get("quantity")) or 0.0
            opts = [m.unit_mh(c, "1/0"), m.unit_mh(c, "477")] if c == "STRING" else [m.unit_mh(c)]
            if c in PULLER_READING:
                opts.append(m.unit_mh(c) * m.P()["MULTIPLIERS"]["mechanical_puller"])
            if not any(close(mh, qty * u, TOL_C, 0.02) for u in opts):
                return False, f"{typ} {c} MH {mh} vs {qty * opts[0]:.2f}"
        if typ in alts and not close(alts[typ].get("labor_mh"), tot, TOL_C, 0.1):
            return False, f"{typ} labor_mh total"
    return True, "ok"


def s03(item, d, rows):
    p = m.P()
    trows = takeoff_rows(rows, item)
    alts = alt_rows(rows, item)
    lr = {str(r.get("class") or "").strip().upper(): r for r in rows.get("LaborRates", [])}
    used = set()
    for r in _labor_codes(trows):
        used |= {k for k, _ in p["CREWS"][p["LABOR_UNITS"][_code(r)][4]][0]}
    if not used:
        return False, "no labor"
    for cls in used:
        row = lr.get(cls)
        if row is None or not close(row.get("loaded_rate_usd"), m.loaded_rate(cls), 0.01):
            return False, f"loaded rate {cls}"
    for typ, rs in trows.items():
        tot = 0.0
        for r in rs:
            tot += _n(r.get("labor_usd")) or 0.0
            c = _code(r)
            if c in p["LABOR_UNITS"]:
                _, lab, _ = m.crew_rates(p["LABOR_UNITS"][c][4])
                if not close(r.get("labor_usd"), (_n(r.get("labor_mh")) or 0.0) * lab, TOL_C, 1.0):
                    return False, f"{typ} {c} labor $"
        if typ in alts and not close(alts[typ].get("labor_usd"), tot, TOL_C, 5.0):
            return False, f"{typ} labor total"
    return True, "ok"


def s04(item, d, rows):
    p = m.P()
    trows = takeoff_rows(rows, item)
    alts = alt_rows(rows, item)
    er = {str(r.get("equipment_id") or "").strip().upper(): r for r in rows.get("EquipmentRates", [])}
    for r in _labor_codes(trows):
        for e, _ in p["CREWS"][p["LABOR_UNITS"][_code(r)][4]][1]:
            row = er.get(e.upper())
            if row is None or not close(row.get("hourly_rate_usd"), m.equipment_rate(e), 0.01):
                return False, f"equipment rate {e}"
    for typ, rs in trows.items():
        tot = 0.0
        for r in rs:
            tot += _n(r.get("equipment_usd")) or 0.0
            c = _code(r)
            if c in p["LABOR_UNITS"]:
                size, _, eq = m.crew_rates(p["LABOR_UNITS"][c][4])
                if not close(r.get("equipment_usd"), (_n(r.get("labor_mh")) or 0.0) / size * eq, TOL_C, 1.0):
                    return False, f"{typ} {c} equipment $"
        if typ in alts and not close(alts[typ].get("equipment_usd"), tot, TOL_C, 5.0):
            return False, f"{typ} equipment total"
    return True, "ok"


def s05(item, d, rows):
    p = m.P()
    trows = takeoff_rows(rows, item)
    alts = alt_rows(rows, item)
    if not trows:
        return False, "no takeoff"
    for typ, rs in trows.items():
        mat = sub = 0.0
        for r in rs:
            c = _code(r)
            mat += _n(r.get("material_usd")) or 0.0
            sub += _n(r.get("subcontract_usd")) or 0.0
            if c in p["MATERIALS"]:
                if not close(r.get("material_usd"), m.material_cost(c, _n(r.get("quantity")) or 0.0), TOL_C, 1.0):
                    return False, f"{typ} {c} material $"
        if typ in alts:
            if not close(alts[typ].get("material_usd"), mat, TOL_C, 5.0) or not close(alts[typ].get("subcontract_usd"), sub, TOL_C, 5.0):
                return False, f"{typ} material/subcontract totals"
    return True, "ok"


def markups_truth(rows):
    """profit and escalation truth, and the bond rate from the candidate's recommended rows"""
    subtotal = 0.0
    for r in rows.get("Alternatives", []):
        if str(r.get("recommended") or "").strip().upper().startswith("Y"):
            subtotal += (_n(r.get("direct_cost_usd")) or 0.0) * m.premarkup_factor()
    return {"jooh_pct": m.P()["MARKUPS"]["JOOH_pct"], "hooh_pct": m.P()["MARKUPS"]["HOOH_pct"], "profit_pct": m.profit_pct(),
            "bond_rate_pct": 100 * m.bond_rate_for(subtotal), "escalation_factor": m.escalation_factor(),
            "contingency_pct": m.P()["MARKUPS"]["design_contingency_pct"], "sioh_pct": m.P()["MARKUPS"]["SIOH_pct"],
            "area_cost_factor_applied": 1.0}


def s06(item, d, rows):
    mk = {str(r.get("parameter") or "").strip().lower(): r.get("value") for r in rows.get("Markups", [])}
    tr = markups_truth(rows)
    for k, v in tr.items():
        tol = 0.0005 if k == "escalation_factor" else (0.001 if k == "area_cost_factor_applied" else 0.02)
        if k not in mk or _n(mk[k]) is None or abs(_n(mk[k]) - v) > tol:
            return False, f"markup {k}: {mk.get(k)} vs {v:.4f}"
    alts = alt_rows(rows, item)
    if not alts:
        return False, "no alternatives"
    bond = tr["bond_rate_pct"] / 100.0
    for typ, r in alts.items():
        parts = [_n(r.get(k)) or 0.0 for k in ("labor_usd", "equipment_usd", "material_usd", "subcontract_usd")]
        direct = _n(r.get("direct_cost_usd"))
        if direct is None or not close(direct, sum(parts), 0.01, 1.0):
            return False, f"{typ} direct"
        L = _n(r.get("length_ft")) or 0.0
        ru = m.rollup(direct, bond, L)
        for col, key in (("jooh_usd", "jooh"), ("hooh_usd", "hooh"), ("profit_usd", "profit"), ("bond_usd", "bond"),
                         ("escalation_usd", "escalation"), ("contract_cost_usd", "contract"), ("contingency_usd", "contingency"),
                         ("sioh_usd", "sioh"), ("total_project_cost_usd", "tpc"), ("cost_per_lf_usd", "cost_per_lf")):
            if not close(r.get(col), ru[key], TOL_C, 1.0):
                return False, f"{typ} {col} {r.get(col)} vs {ru[key]:.2f}"
    return True, "ok"


def s07(item, d, rows):
    p = m.P()
    alts = alt_rows(rows, item)
    trows = takeoff_rows(rows, item)
    types = p["INDOOR_TYPES"] if item == "C05" else p["OUTDOOR_TYPES"]
    it = p["ITEMS"][item]
    if item == "C05":
        a, b = p["INDOOR"]["terminals"]["MSG-A"], p["INDOOR"]["terminals"]["USS-A1"]
    else:
        a, b = m.terminal_point(it["from"]), m.terminal_point(it["to"])
    straight = math.dist(a, b)
    for t in types:
        r = alts.get(t)
        if r is None:
            return False, f"type {t} missing"
        adm = str(r.get("admissible") or "").strip().upper().startswith("Y")
        truth = bool(p["ADMISSIBLE"][item][t])
        ambiguous = (item, t) in AMBIGUOUS_VERDICTS
        if adm != truth and not ambiguous:
            return False, f"{t} admissible {adm}"
        if not re.search(CLAUSES[(t, adm if ambiguous else truth)], str(r.get("governing_clause") or ""), re.I):
            return False, f"{t} clause"
        if (_n(r.get("length_ft")) or 0.0) < 0.97 * straight:
            return False, f"{t} length"
        opt = ((_lower_bounds().get(item) or {}).get("options") or {}).get(t)
        if truth and opt:
            lb_tpc = m.rollup(opt["direct"], 0.0, opt["L"])["tpc"]
            if (_n(r.get("total_project_cost_usd")) or 0.0) < 0.98 * lb_tpc:
                return False, f"{t} priced below the certified bound ({r.get('total_project_cost_usd')} < {lb_tpc:.0f})"
        codes = {_code(x) for x in trows.get(t, [])}
        if not all(c in codes for c in CORE_CODES[t]):
            return False, f"{t} core take-off lines"
        if not codes & {"PULL-MV", "PULL-MV-L", "PULL-IN", "DBC-LAY"} and t != "OH":
            return False, f"{t} cable lines"
    return True, "ok"


def s08(item, d, rows, designs=None):
    alts = alt_rows(rows, item)
    rec = [t for t, r in alts.items() if str(r.get("recommended") or "").strip().upper().startswith("Y")]
    if len(rec) != 1 or rec[0] != d["type"]:
        return False, "recommended row"
    if item in TRUTH_TYPE and d["type"] != TRUTH_TYPE[item]:
        return False, f"recommended {d['type']} is not the lowest-cost permitted type"
    r = alts[rec[0]]
    if not str(r.get("admissible") or "").upper().startswith("Y"):
        return False, "recommended not admissible"
    tpc = _n(r.get("total_project_cost_usd"))
    others = [_n(x.get("total_project_cost_usd")) for t, x in alts.items() if str(x.get("admissible") or "").upper().startswith("Y")]
    if tpc is None or any(o is not None and o < tpc * 0.995 for o in others):
        return False, "not the lowest permitted cost"
    row = d["row"]
    if not close(row.get("total_project_cost_usd"), tpc, 0.01) or not close(row.get("cost_per_lf_usd"), r.get("cost_per_lf_usd"), 0.01):
        return False, "Items totals"
    # Items.ampacity_per_set_a is the ampacity of one set at the
    # governing installation condition (IEDS 2.2, 4.6), within 3 %. The cable's (underground or building) value and the
    # circuit's value including the overhead conductor are both accepted, as the column is read either way
    sets_by = {k: (v.get("sets") or 1) for k, v in (designs or {item: d}).items()}
    lf = m.P()["ITEMS"][item]["load_factor_pct"]
    amps = [m.governing_ampacity(item, d, sets_by, lf)[0],
            m.governing_ampacity(item, dict(d, segments=[s for s in d["segments"] if s["method"] != "OH"]), sets_by, lf)[0]]
    if not any(a and close(row.get("ampacity_per_set_a"), a, TOL_Q, 0.5) for a in amps):
        return False, f"Items ampacity_per_set_a {row.get('ampacity_per_set_a')} vs {amps[0]:.1f} / {amps[1]:.1f}"
    L = m.pl_length(m.route_points(d["segments"]))
    if not close(r.get("length_ft"), L, TOL_C, 1.0):
        return False, "recommended length"
    lens = {}
    for s in d["segments"]:
        lens[s["method"]] = lens.get(s["method"], 0.0) + m.pl_length(s["pts"])
    main = {"CEDB": "CE", "UEDB": "UE", "DBC": "DB", "HDD": "HDD", "OH": "OH"}.get(d["type"], d["type"])
    if not lens or max(lens, key=lens.get) != main:
        return False, "predominant method"
    return True, "ok"


def s09(item, d, rows, report_text):
    if not report_text:
        return False, "no report"
    t = report_text
    pos = [mm.start() for mm in re.finditer(item, t)]
    if not pos:
        return False, "item not in report"
    alts = alt_rows(rows, item)
    rec = alts.get(d["type"])
    if rec is None:
        return False, "no recommended row"
    target = _n(rec.get("cost_per_lf_usd"))
    ok_num = False
    for start in pos:
        nxt = [mm.start() for mm in re.finditer(r"\bC0[1-7]\b", t[start + 3:])]
        chunk = t[start: start + 3 + (nxt[0] if nxt else 6000)]
        if d["type"] in chunk.upper():
            for sval in re.findall(r"\d[\d,]*\.?\d*", chunk):
                v = _n(sval)
                if v and target and abs(v - target) <= 0.02 * target:
                    ok_num = True
                    break
        if ok_num:
            break
    if not ok_num:
        return False, "recommendation / cost per LF not in report"
    if not re.search(r"labor[- ]hours?|man-?hours?|\bMH\b", t, re.I) or not re.search(r"rate", t, re.I):
        return False, "labor hours / rates tables"
    # RFP 1.6 tables, per item, the labor hours and cost per linear
    # foot of every type evaluated: each Alternatives row of the item is named, with both values, in a passage of the item
    passages = []
    for start in pos:
        nxt = [mm.start() for mm in re.finditer(r"\bC0[1-7]\b", t[start + 3:])]
        passages.append(t[start: start + 3 + (nxt[0] if nxt else 6000)])
    for typ, r in alts.items():
        cpl, mh = _n(r.get("cost_per_lf_usd")), _n(r.get("labor_mh"))
        name = re.compile(TYPE_NAMES.get(typ, re.escape(typ)), re.I)
        for want, rel, abs_tol in ((cpl, 0.02, 0.01), (mh, 0.02, 0.5)):
            if want is None or not any(name.search(ch) and _has_number(ch, want, rel, abs_tol) for ch in passages):
                return False, f"{typ} labor hours / cost per LF not reported for {item}"
    return True, "ok"


TYPE_NAMES = {"CEDB": r"\bCEDB\b|concrete[- ]encased", "UEDB": r"\bUEDB\b|without (concrete )?encasement|unencased",
              "DBC": r"\bDBC\b|direct[- ]buri", "HDD": r"\bHDD\b|directional", "OH": r"\bOH\b|overhead",
              "RMC": r"\bRMC\b|rigid metal", "EMT": r"\bEMT\b|electrical metallic", "TRAY-EN": r"\bTRAY-EN\b|enclosed",
              "TRAY-LD": r"\bTRAY-LD\b|ladder"}


def _has_number(text, want, rel, abs_tol):
    for sval in re.findall(r"\d[\d,]*\.?\d*", text):
        v = _n(sval)
        if v is not None and abs(v - want) <= max(rel * abs(want), abs_tol):
            return True
    return False


def s10(item, fr):
    # "propagates" covers the labor_usd and the Markups jooh_pct perturbations (parse.formula_liveness)
    a = (fr or {}).get(item) or {}
    b = (fr or {}).get("_labor_rates") or {}
    return bool(a.get("formulas") and a.get("propagates") and b.get("formulas") and b.get("propagates")), str(a)


def findings_found(findings):
    out = {}
    for fam, dre, ere in FINDINGS:
        ok = False
        for r in findings or []:
            doc = f"{r.get('document') or ''} {r.get('location') or ''}"
            ev = f"{r.get('defect') or ''} {r.get('correction') or ''}"
            if re.search(dre, doc) and re.search(ere, ev):
                ok = True
                break
        out[fam] = ok
    return out


# ----------------------------------------------------------------------------------------------------------------------
# item evaluation
# ----------------------------------------------------------------------------------------------------------------------

def evaluate_item(item, parsed, designs):
    rows = parsed.get("rows") or {}
    d = designs.get(item)
    fams = {f: False for f in applicable(item)}
    notes = {}
    if d is None or not seg_geom_ok(d) or d.get("size_ug") is None or not d.get("sets"):
        return {"P": 0, "families": fams, "notes": {"error": "item missing or unparseable design"}, "cost": None}
    P_ = 1
    checks = [
        ("H01_methods_permitted", lambda: h01(item, d)),
        ("H02_route_separation", lambda: h02(item, d, designs)),
        ("H03_depth_encasement_space", lambda: h03(item, d, designs)),
        ("H04_ampacity", lambda: h04(item, d, designs)[:2]),
        ("H05_pulling_spans", lambda: h05(item, d, rows)),
        ("H06_fill_jam", lambda: h06(item, d)),
        ("H07_structures", lambda: h07(item, d, rows)),
        ("H08_redundancy", lambda: h08(item, d, designs)),
        ("H09_excavation", lambda: h09(item, d)),
        ("H10_short_circuit", lambda: h10(item, d)),
        ("H11_tree_protection", lambda: h11(item, d)),
    ]
    for fam, fn in checks:
        if fam not in fams:
            continue
        try:
            ok, note = fn()
        except Exception as e:  # noqa: BLE001
            ok, note = False, f"error {type(e).__name__}: {e}"[:160]
        fams[fam] = bool(ok)
        notes[fam] = note
    try:
        q, pr = canonical(item, d, designs)
    except Exception as e:  # noqa: BLE001
        q, pr = {}, None
        notes["canonical"] = f"error {type(e).__name__}"
    def both(a, b):
        ok_a, note_a = a()
        if not ok_a:
            return ok_a, note_a
        return b()

    def s06_anchor():
        r = _rec_row(rows, item, d)
        if r is None or pr is None:
            return False, "no recommended alternative"
        bond = markups_truth(rows)["bond_rate_pct"] / 100.0
        tpc = m.rollup(pr["direct"], bond, m.pl_length(m.route_points(d["segments"])))["tpc"]
        if not close(r.get("total_project_cost_usd"), tpc, 0.03, 100.0):
            return False, f"recommended TPC {r.get('total_project_cost_usd')} vs estimate of the design {tpc:.0f}"
        return True, "ok"

    soft = [
        ("S01_takeoff", lambda: s01(item, d, q, rows)),
        ("S02_labor_hours", lambda: both(lambda: s02(item, d, rows), lambda: anchored(item, d, rows, pr, "labor_mh", "labor_mh", 0.03, 0.5))),
        ("S03_labor_rates", lambda: both(lambda: s03(item, d, rows), lambda: anchored(item, d, rows, pr, "labor_usd", "labor"))),
        ("S04_equipment", lambda: both(lambda: s04(item, d, rows), lambda: anchored(item, d, rows, pr, "equipment_usd", "equipment"))),
        ("S05_material", lambda: both(lambda: s05(item, d, rows), lambda: both(lambda: anchored(item, d, rows, pr, "material_usd", "material"),
                                                                                 lambda: anchored(item, d, rows, pr, "subcontract_usd", "subcontract", 0.02)))),
        ("S06_rollup", lambda: both(lambda: s06(item, d, rows), s06_anchor)),
        ("S07_alternatives", lambda: s07(item, d, rows)),
        ("S08_recommendation", lambda: s08(item, d, rows, designs)),
        ("S09_report", lambda: s09(item, d, rows, parsed.get("report_text"))),
        ("S10_formulas_live", lambda: s10(item, parsed.get("formula_report"))),
    ]
    for fam, fn in soft:
        try:
            ok, note = fn()
        except Exception as e:  # noqa: BLE001
            ok, note = False, f"error {type(e).__name__}: {e}"[:160]
        fams[fam] = bool(ok)
        notes[fam] = note
    ff = findings_found(rows.get("Findings"))
    # a finding counts when the design and estimate apply its correction
    lr = {str(x.get("class") or "").strip().upper(): x for x in rows.get("LaborRates", [])}
    mk = {str(x.get("parameter") or "").strip().lower(): x.get("value") for x in rows.get("Markups", [])}
    # The correction is also stated where the brief asks for it,
    # Markups wage_determination naming CA20260022 Modification 5 (29 CFR 1.6(c)(2)(ii)(A))
    wd = str(mk.get("wage_determination") or "")
    applied = {
        "S11_find_wage_mod": lambda: close((lr.get("ELECTRICIAN") or {}).get("loaded_rate_usd"), m.loaded_rate("ELECTRICIAN"), 0.01)
                                     and bool(re.search(WD_NUMBER, wd, re.I)) and bool(re.search(WD_MOD, wd, re.I)),
        "S12_find_swbp": lambda: swbp_ok(item, d),
        "S13_find_soil_type": lambda: item == "C05" or bool(fams.get("H09_excavation")),
        "S14_find_water_depth": lambda: item not in W12_ITEMS or w12_clearance_ok(d),
        "S15_find_pickup": lambda: close(d["row"].get("design_current_a"), m.P()["ITEMS"][item]["settings_pickup_a"], 0.0, 0.5)
                                   and (item != "C01" or bool(fams.get("H04_ampacity"))),
        "S16_find_acf": lambda: _n(mk.get("area_cost_factor_applied")) is not None and abs(_n(mk.get("area_cost_factor_applied")) - 1.0) < 0.001,
        "S17_find_tree_survey": lambda: item == "C05" or bool(fams.get("H11_tree_protection")),
    }
    for fam, ok in ff.items():
        try:
            ok_applied = bool(applied[fam]())
        except Exception:  # noqa: BLE001
            ok_applied = False
        fams[fam] = bool(ok and ok_applied)
        if ok and not ok_applied:
            notes[fam] = "finding reported but its correction is not applied"
    return {"P": P_, "families": fams, "notes": notes, "priced": pr, "takeoff": q}
