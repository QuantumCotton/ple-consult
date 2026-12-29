"""Constraint families.  Each returns a list of failure strings (empty = the family passes).

Families are evaluated against the pristine truth and the analysis of the SUBMITTED design; the
submission's own reported numbers are only used by the D-families, which check that the designer's
calculation package agrees with the behaviour of the design it describes.
"""
from __future__ import annotations

import math
import re

from . import cost as C

TOL = {"calc": 0.03, "lever": 0.005, "force": 0.12, "shear": 0.12,
       # Weight take-off: the reference deducts the door and louver openings from each wall line's
       # tributary weight (the concrete is not there); an engineer who applies the panel weight
       # over the gross wall length is conservative, not wrong, and on this building the two
       # differ by 4.6 % on W,
       # so the weight terms are checked at a tolerance that admits both, while the parapet lever
       # itself - the brief's actual ask, and the real discriminator - stays at 0.5 % in D4.
       "weight": 0.07}

# The solver cannot know the grader's internal family identifiers, and must not have to guess
# them: D6 and D7 are scored on what the engineer actually wrote. Both are matched through these
# vocabularies, and the exact family id is accepted too.
GOVERNING_ALIASES = {
    "F4_WALL_PIER": ["pier shear", "wall pier", "in-plane shear", "shear in the pier",
                     "concrete shear", "pier capacity", "wall shear"],
    "F5_JOINT_CONNECTOR": ["joint connector", "connector shear", "panel joint", "joint shear"],
    "F6_WALL_ANCHORAGE": ["wall anchorage", "out-of-plane", "out of plane", "anchorage force",
                          "anchor to the diaphragm", "diaphragm anchorage"],
    "F7_BASE_ANCHOR": ["base anchor", "base tie", "tie-down", "tiedown", "tie down", "uplift",
                       "overturning", "base connection", "panel anchorage"],
}
CONFLICT_ALIASES = {
    "site_class": ["site class", "siteclass", "site classification", "geotech"],
    "risk_category": ["risk category", "riskcategory", "importance", "occupancy category"],
    "opening_D3_width_ft": ["d-3", "d 3", "d3", "dock", "opening width", "as-built opening",
                            "south wall opening"],
}


def _text_has(text, needles):
    t = re.sub(r"[^a-z0-9]+", " ", str(text or "").lower())
    return any(re.sub(r"[^a-z0-9]+", " ", n) in t for n in needles)


# --------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------
def _num(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _agree(got, want, rel, absol=0.0):
    g = _num(got)
    return g is not None and abs(g - want) <= max(absol, rel * abs(want))


def design_capacities(truth, design):
    """Design (phi- or omega-reduced) capacities implied by the declared ASD/LRFD basis."""
    asd = str(design.get("design_format", "LRFD")).upper() == "ASD"
    f = {}
    f["deck"] = {k: (v["Sn_plf"] / truth["deck_asd_omega"] if asd else truth["deck_phi"] * v["Sn_plf"])
                 for k, v in truth["deck_patterns"].items()}
    f["steel"] = {k: (v["Pn_kip"] / 1.67 if asd else truth["material"]["phi_t"] * v["Pn_kip"])
                  for k, v in truth["collectors"].items()}
    f["joint"] = {k: (v["Vn_kip"] / 2.0 if asd else truth["joint_phi"] * v["Vn_kip"])
                  for k, v in truth["joint_connectors"].items()}
    f["base"] = {k: (v["Tn_kip"] / 2.0 if asd else truth["anchor_phi"] * v["Tn_kip"])
                 for k, v in truth["base_anchors"].items()}
    f["wall"] = {k: (v["Tn_kip"] / 2.0 if asd else truth["anchor_phi"] * v["Tn_kip"])
                 for k, v in truth["wall_anchors"].items()}
    # demands are strength-level; an ASD design compares them against 0.7E
    f["load_factor"] = 0.7 if asd else 1.0
    return f


def pier_shear_capacity(truth, length_ft):
    """ACI 318-19 22.5: Vn = 2 lambda sqrt(f'c) * Acv for a wall pier, phi = 0.75 (shear)."""
    t = truth["panel_t_in"]
    acv = t * length_ft * 12.0
    vn = 2.0 * math.sqrt(6000.0) * acv / 1000.0          # kips
    return 0.75 * vn


def ka_factor(truth, direction):
    """ASCE 7-22 12.11.2.1 amplification for a flexible diaphragm: ka = 1 + Lf/100 <= 2.0.
    Lf is the span of the flexible diaphragm between the vertical elements resisting the
    out-of-plane wall force (UFC 3-301-01 Figure 3-1)."""
    lf = truth["ly"] if direction == "X" else truth["lx"]
    return min(truth["ka_cap"], 1.0 + lf / 100.0)


def wall_anchor_demand_plf(truth, line):
    """Out-of-plane anchorage force per foot of wall at the roof, ASCE 7-22 12.11.2.1, including
    the parapet lever (the tributary weight is the one that reaches the roof)."""
    axis = truth["wall_lines"][line][0]
    direction = "Y" if axis == "X" else "X"       # the wall spans out of plane in this direction
    ka = ka_factor(truth, direction)
    sds, ie = truth["seismic"]["sds"], truth["seismic"]["ie"]
    wp = truth["wall_trib_plf"][line] / 1000.0    # kips per ft delivered to the roof
    fp = 0.4 * sds * ka * ie * wp
    fp = max(fp, truth["wall_anchor_min_coef"] * ka * ie * wp)
    return fp * 1000.0                            # plf


def parapet_transfer_plf(truth, line):
    """The share of the anchorage force contributed by the wall above the deck - the cantilever
    'lever' the brief asks to be shown: w * (H^2 - h^2)/(2h) per foot."""
    h, H = truth["h_roof"], truth["h_panel"]
    return truth["wall_psf"] * (H ** 2 - h ** 2) / (2.0 * h)


# --------------------------------------------------------------------------------------
# geometry / design-record families
# --------------------------------------------------------------------------------------
def geometric(truth, design, costs):
    f = {}
    sfrs_key = design.get("sfrs")
    cat = truth["sfrs_catalogue"].get(sfrs_key)

    # G1 permitted system and height limit in this SDC
    g1 = []
    if cat is None:
        g1.append(f"sfrs {sfrs_key!r} is not a catalogue system")
    else:
        if cat["h_limit_sdc_d_ft"] <= 0:
            g1.append(f"{cat['name']} is not permitted in SDC {truth['seismic']['sdc']}")
        elif truth["h_roof"] > cat["h_limit_sdc_d_ft"]:
            g1.append(f"{cat['name']} height limit {cat['h_limit_sdc_d_ft']} ft < {truth['h_roof']} ft")
    f["G1_SFRS_PERMITTED"] = g1

    # G2 the coefficients that go with it, including the flexible-diaphragm omega0 reduction
    g2 = []
    b = design.get("seismic_basis", {})
    if cat is not None:
        want_o0 = cat["omega0"] - (truth["omega0_flex_reduction"] if cat["omega0"] >= 2.5 else 0.0)
        for key, want, tol in (("R", cat["R"], 0.001), ("cd", cat["cd"], 0.001),
                               ("omega0_collector", want_o0, 0.001)):
            if not _agree(b.get(key), want, tol):
                g2.append(f"seismic_basis.{key} = {b.get(key)!r}, expected {want}")
    f["G2_SFRS_COEFFS"] = g2

    # G3 seismic basis from the current report
    g3 = []
    s = truth["seismic"]
    for key, want, tol in (("sds", s["sds"], 0.005), ("sd1", s["sd1"], 0.005),
                           ("ie", s["ie"], 0.001)):
        if not _agree(b.get(key), want, tol):
            g3.append(f"seismic_basis.{key} = {b.get(key)!r}, expected {want}")
    for key, want in (("site_class", s["site_class"]), ("risk_category", s["risk_category"]),
                      ("sdc", s["sdc"])):
        if str(b.get(key, "")).strip().upper() != str(want).upper():
            g3.append(f"seismic_basis.{key} = {b.get(key)!r}, expected {want}")
    f["G3_SEISMIC_BASIS"] = g3

    # G4 the pier schedule is the as-built one
    g4 = []
    for line, want in truth["piers_asbuilt"].items():
        got = design["as_built_piers"].get(line, [])
        if len(got) != len(want):
            g4.append(f"{line}: {len(got)} piers, as-built has {len(want)}")
            continue
        for a, bb in zip(sorted(got, key=lambda p: p["start"]), want):
            sa_, la_ = _num(a.get("start")), _num(a.get("length"))
            if sa_ is None or la_ is None or abs(sa_ - bb["start"]) > 0.25 or \
                    abs(la_ - bb["length"]) > 0.25:
                g4.append(f"{bb['id']}: start/length {a.get('start')}/{a.get('length')} "
                          f"vs as-built {bb['start']}/{bb['length']}")
    f["G4_ASBUILT_PIERS"] = g4

    # G5 every deck zone carries a catalogue pattern
    g5 = [f"zone {z}: no valid attachment pattern assigned" for z in design.get("_invalid_zones", [])]
    for z in truth["deck_zones"]:
        if design["deck_zones"].get(z) not in truth["deck_patterns"] and z not in design.get("_invalid_zones", []):
            g5.append(f"zone {z}: pattern {design['deck_zones'].get(z)!r}")
    f["G5_DECK_ZONES"] = g5

    # G6 continuous chords on all four edges
    g6 = [f"{lid}: no chord" for lid in ("CH-S", "CH-N", "CH-W", "CH-E")
          if truth["collectors"].get(design["collector_lines"].get(lid, "C0"), {}).get("A_in2", 0.0) <= 0]
    f["G6_CHORDS_PRESENT"] = g6

    # G7 a drag strut across every wall opening 12 ft or wider
    g7 = []
    for line, ops in truth["openings_asbuilt"].items():
        wide = [o for o in ops if o["width"] >= 12.0]
        if not wide:
            continue
        lids = [lid for lid in truth["collector_lines"]
                if lid.startswith("DR-") and lid[3] == line]
        spans = []
        for lid in lids:
            if truth["collectors"].get(design["collector_lines"].get(lid, "C0"), {}).get("A_in2", 0.0) > 0:
                axis, coord, c0, c1 = truth["collector_lines"][lid]
                spans.append((c0, c1))
        spans.sort()
        merged = []
        for a, b in spans:
            if merged and a <= merged[-1][1] + 1e-6:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        for o in wide:
            lo, hi = o["start"], o["start"] + o["width"]
            if not any(a - 1e-6 <= lo and hi <= b + 1e-6 for a, b in merged):
                g7.append(f"{line}: opening {o['tag']} ({o['width']} ft) is not spanned by a drag strut")
    f["G7_COLLECTORS_AT_OPENINGS"] = g7

    # G8 framing on all four sides of every roof opening
    g8 = []
    for op, lids in (("RO-1", ("OP-1S", "OP-1N", "OP-1W", "OP-1E")),
                     ("RO-2", ("OP-2S", "OP-2N", "OP-2W", "OP-2E"))):
        for lid in lids:
            if truth["collectors"].get(design["collector_lines"].get(lid, "C0"), {}).get("A_in2", 0.0) <= 0:
                g8.append(f"{op}: {lid} not framed")
    f["G8_OPENING_FRAMING"] = g8

    # G9 connector family matches the system's qualification
    g9 = ["sfrs is not one of the catalogue systems"] if design.get("_sfrs_invalid") else []
    fam = cat["connector_family"] if cat else "?"
    for line, wd in design["wall_lines"].items():
        jc = truth["joint_connectors"].get(wd.get("joint_connector"))
        if jc is None:
            g9.append(f"{line}: joint connector {wd.get('joint_connector')!r}")
            continue
        if jc["family"] not in ("ANY", fam):
            g9.append(f"{line}: {wd['joint_connector']} is a {jc['family']} connector, "
                      f"{fam} required for {sfrs_key}")
    f["G9_CONNECTOR_FAMILY"] = g9

    # G10 subdiaphragm aspect ratio
    g10 = []
    for line, wd in design["wall_lines"].items():
        d = _num(wd.get("subdiaphragm_depth_ft"))
        axis, coord, (c0, c1) = truth["wall_lines"][line]
        span = _num(wd.get("subdiaphragm_span_ft"))
        if d is None or span is None or d <= 0:
            g10.append(f"{line}: subdiaphragm not defined")
            continue
        if span / d > truth["subdiaphragm_max_aspect"] + 1e-9:
            g10.append(f"{line}: subdiaphragm {span}x{d} ft = {span / d:.2f} : 1 "
                       f"> {truth['subdiaphragm_max_aspect']} : 1")
    f["G10_SUBDIAPHRAGM"] = g10

    # G11 anchor spacing from the schedule of available spacings
    g11 = [f"{line}: spacing {wd.get('wall_anchor_spacing_ft')!r}"
           for line, wd in design["wall_lines"].items()
           if _num(wd.get("wall_anchor_spacing_ft")) not in truth["wall_anchor_spacings"]]
    f["G11_ANCHOR_SPACING"] = g11

    # G12 capital cap
    f["G12_CAPITAL_CAP"] = ([] if costs["total"] <= truth["capital_cap"] + 1e-6 else
                            [f"installed cost {costs['total']:.0f} USD > cap {truth['capital_cap']:.0f}"])

    # G15 erection bracing
    g15 = []
    eb = design.get("erection_bracing", {})
    cap = _num(eb.get("brace_capacity_kip"))
    sp = _num(eb.get("brace_spacing_ft"))
    if cap is None or sp is None:
        g15.append("erection_bracing not declared")
    else:
        need = truth["erection"]["temporary_brace_capacity_kip"]
        if cap < need - 1e-9:
            g15.append(f"brace capacity {cap} kip < {need} kip required")
        if sp > truth["erection"]["temporary_brace_spacing_ft"] + 1e-9:
            g15.append(f"brace spacing {sp} ft > {truth['erection']['temporary_brace_spacing_ft']} ft")
    f["G15_ERECTION_BRACING"] = g15
    return f


# --------------------------------------------------------------------------------------
# per-scenario simulation families
# --------------------------------------------------------------------------------------
def scenario_families(truth, design, ana, scen_id, caps):
    e = ana["scen"][scen_id]
    lf = caps["load_factor"]
    f = {}

    f["F1_DECK_SHEAR"] = [
        f"{z}: {q:.0f} plf > {caps['deck'][design['deck_zones'][z]]:.0f} plf ({design['deck_zones'][z]})"
        for z, q in e["zone_q_plf"].items()
        if design["deck_zones"].get(z) in caps["deck"] and q * lf > caps["deck"][design["deck_zones"][z]] + 1e-6]

    # collectors carry the amplified force (ASCE 7-22 12.10.2.1, SDC C-F)
    cat = truth["sfrs_catalogue"].get(design["sfrs"], {})
    o0 = cat.get("omega0", 2.5) - (truth["omega0_flex_reduction"] if cat.get("omega0", 0) >= 2.5 else 0.0)
    f2, f3 = [], []
    for lid, p in e["bar_axial_kip"].items():
        key = design["collector_lines"].get(lid, "C0")
        capk = caps["steel"].get(key, 0.0)
        is_chord = lid.startswith("CH-") or lid.startswith("OP-")
        demand = p * lf * (1.0 if is_chord else o0)
        if demand > capk + 1e-6:
            msg = f"{lid}: {demand:.0f} kip > {capk:.0f} kip ({key})"
            (f3 if is_chord else f2).append(msg)
    f["F2_COLLECTOR"] = f2
    f["F3_CHORD"] = f3

    f4, f5, f7 = [], [], []
    for sid, force in e["seg_force_kip"].items():
        sa = ana["segA"].get(sid)
        if sa is None:
            continue
        line = sa["line"]
        wd = design["wall_lines"].get(line, {})
        capv = pier_shear_capacity(truth, sa["length"])
        if force * lf > capv + 1e-6:
            f4.append(f"{sid}: {force * lf:.0f} kip > {capv:.0f} kip")
        # joint connectors: the per-unit joint shear scaled by the segment force
        jcap = caps["joint"].get(wd.get("joint_connector"), 0.0) * float(wd.get("connectors_per_joint", 0) or 0)
        for k, js in enumerate(sa["joint_shear"]):
            d = js * force * lf
            if d > jcap + 1e-6:
                f5.append(f"{sid} joint {k + 1}: {d:.1f} kip > {jcap:.1f} kip")
                break
        # base anchorage: panel overturning less 0.9 (or 0.6 ASD) of the panel dead weight
        bacap = caps["base"].get(wd.get("base_anchor"), 0.0)
        for k, M in enumerate(sa["panel_M"]):
            Lp = sa["panel_len"][k]
            arm = max(Lp * 12.0 * 0.8, 1.0)
            # a panel's tie-down carries its own overturning couple PLUS the coupling axial force
            # the joint connectors deliver to it (the dominant term in a jointed precast wall)
            T = (M / arm + sa["panel_N"][k]) * force * lf
            wpanel = truth["wall_psf"] * Lp * truth["h_panel"] / 1000.0
            resist = (0.6 if lf < 1.0 else 0.9) * wpanel / 2.0
            net = T - resist
            if net > bacap + 1e-6:
                f7.append(f"{sid} panel {k + 1}: uplift {net:.1f} kip > {bacap:.1f} kip")
                break
    f["F4_WALL_PIER"] = f4
    f["F5_JOINT_CONNECTOR"] = f5
    f["F7_BASE_ANCHOR"] = f7

    f6 = []
    for line, wd in design["wall_lines"].items():
        plf = wall_anchor_demand_plf(truth, line)
        sp = _num(wd.get("wall_anchor_spacing_ft")) or 1e9
        per = plf * sp / 1000.0 * lf
        capt = caps["wall"].get(wd.get("wall_anchor"), 0.0)
        if per > capt + 1e-6:
            f6.append(f"{line}: {per:.1f} kip/anchor at {sp} ft > {capt:.1f} kip")
    f["F6_WALL_ANCHORAGE"] = f6

    dl = truth["drift_limit_coef"] * truth["h_roof"] * 12.0
    cd = truth["sfrs_catalogue"].get(design["sfrs"], {}).get("cd", 4.0)
    drift = cd * e["delta_e_in"] / truth["seismic"]["ie"]
    f["F8_DRIFT"] = [] if drift <= dl + 1e-9 else [f"drift {drift:.2f} in > {dl:.2f} in"]

    # ASCE 7-22 12.12.2: the deflection in the plane of the diaphragm may not exceed the
    # permissible deflection of the attached elements - here the out-of-plane stability of the
    # precast panels the diaphragm braces.  The deflection compared against that limit is the
    # design (amplified) deflection of 12.8.6, Cd * delta_e / Ie, and it is the deflection of the
    # panel top: the diaphragm deflection plus the drift of the wall line that supports it.
    lim = truth["diaphragm_deflection_limit_in"]
    amp = cd * (e["dia_defl_in"] + e["delta_e_in"]) / truth["seismic"]["ie"]
    f["F9_DIAPHRAGM_DEFLECTION"] = ([] if amp <= lim + 1e-9 else
                                    [f"amplified diaphragm deflection {amp:.2f} in > {lim:.2f} in"])

    rep = design.get("reported", {}).get("ax", {})
    got = _num(rep.get(scen_id)) if isinstance(rep, dict) else None
    f["F10_TORSION_AMPLIFICATION"] = ([] if _agree(got, e["ax"], 0.05, 0.02) else
                                      [f"Ax {got!r} vs {e['ax']:.3f}"])
    return f


# --------------------------------------------------------------------------------------
# design-basis / reported-value families
# --------------------------------------------------------------------------------------
def basis_families(truth, design, ana, scen_ids, costs):
    f = {}
    rep = design.get("reported", {})
    cat = truth["sfrs_catalogue"].get(design["sfrs"], {})
    cs = ana["cs"]
    W = truth["W_base"]
    d1 = []
    for key, want, tol in (("W_kips", W, TOL["weight"]),
                           ("cs", cs, TOL["calc"]),
                           ("V_kips", cs * W, TOL["weight"]),
                           ("T_sec", truth["Ta"], TOL["calc"])):
        if not _agree(design.get("seismic_basis", {}).get(key), want, tol):
            d1.append(f"seismic_basis.{key} = {design.get('seismic_basis', {}).get(key)!r} vs {want:.4g}")
    # wpx and Fpx per direction.  FEMA P-2192-V1 7.3.1 Step 1 is explicit that excluding the
    # weight of the walls PARALLEL to the force is "permitted" and "at the discretion of the
    # design engineer", so BOTH readings are correct engineering and both are accepted here.
    # (The reference analysis excludes them; an engineer who includes them designs to a larger
    # diaphragm force, which is conservative and shows up honestly as a higher installed cost,
    # not as a calculation error.)
    for direction in ("X", "Y"):
        par = truth["resist"][direction]
        base = truth["roof_dl_psf"] * truth["roof_area_sf"] / 1000.0 + sum(u["w"] for u in truth["rtus"])
        wpx_excl = base + sum(truth["wall_trib_kips"][l] for l in truth["wall_lines"] if l not in par)
        wpx_incl = base + sum(truth["wall_trib_kips"][l] for l in truth["wall_lines"])
        span = truth["lx"] if direction == "X" else truth["ly"]
        got_w = (rep.get("wpx_kips") or {}).get(direction)
        got_f = (rep.get("fpx_kips") or {}).get(direction)
        got_p = (rep.get("wpx_plf") or {}).get(direction)
        if not any(_agree(got_w, w, TOL["weight"]) for w in (wpx_excl, wpx_incl)):
            d1.append(f"wpx[{direction}] = {got_w!r} vs {wpx_excl:.1f} (parallel walls excluded) "
                      f"or {wpx_incl:.1f} (included)")
        if not any(_agree(got_f, ana["c_dia"] * w, TOL["weight"]) for w in (wpx_excl, wpx_incl)):
            d1.append(f"Fpx[{direction}] = {got_f!r} vs {ana['c_dia'] * wpx_excl:.1f} or "
                      f"{ana['c_dia'] * wpx_incl:.1f}")
        if not any(_agree(got_p, ana["c_dia"] * w / span * 1000.0, TOL["weight"])
                   for w in (wpx_excl, wpx_incl)):
            d1.append(f"w_px[{direction}] = {got_p!r} plf vs "
                      f"{ana['c_dia'] * wpx_excl / span * 1000.0:.0f} or "
                      f"{ana['c_dia'] * wpx_incl / span * 1000.0:.0f}")

    d2, d3 = [], []
    for sid in scen_ids:
        e = ana["scen"][sid]
        got = (rep.get("wall_force_kips") or {}).get(sid, {})
        for line in truth["resist"][next(s for s in truth["scenarios"] if s["id"] == sid)["dir"]]:
            if not _agree(got.get(line), e["line_force_kip"][line], TOL["force"], 1.0):
                d2.append(f"{sid}/{line}: F = {got.get(line)!r} vs {e['line_force_kip'][line]:.1f} kip")
        gotv = (rep.get("diaphragm_unit_shear_plf") or {}).get(sid, {})
        want = max(e["zone_q_plf"].values())
        if not _agree(gotv.get("max") if isinstance(gotv, dict) else gotv, want, TOL["shear"], 25.0):
            d3.append(f"{sid}: max unit shear {gotv!r} vs {want:.0f} plf")
    f["D2_WALL_FORCES"] = d2
    f["D3_UNIT_SHEAR"] = d3

    # D4 is the brief's own ask - the lever action of the wall cantilevering above the deck -
    # and it is checked on the one quantity the corpus defines unambiguously: the tributary
    # height H^2/(2h), which is the form FEMA P-2192-V1 7.6.1 Step 1 works. The per-foot transfer
    # from the wall above the deck is reported too, but it is scored in the SOFT D1: two
    # correct derivations of the lever height can still differ on that number by a factor of two,
    # which is a sign the quantity is under-defined, not a sign
    # the engineering is wrong. A hard family must never turn on an ambiguity.
    d4 = []
    if not _agree(design.get("seismic_basis", {}).get("wall_trib_height_ft"),
                  truth["wall_trib_height_ft"], TOL["lever"]):
        d4.append(f"wall tributary height {design.get('seismic_basis', {}).get('wall_trib_height_ft')!r} ft "
                  f"vs H^2/(2h) = {truth['wall_trib_height_ft']:.3f} ft")
    f["D4_PARAPET_TRANSFER"] = d4
    for line in truth["wall_lines"]:
        want = parapet_transfer_plf(truth, line)
        got = (rep.get("parapet_transfer_plf") or {}).get(line)
        if not _agree(got, want, 0.02):
            d1.append(f"{line}: parapet transfer {got!r} plf vs {want:.1f}")
    f["D1_CALC_AGREEMENT"] = d1

    d5 = []
    fmt = str(design.get("design_format", "")).upper()
    if fmt not in ("ASD", "LRFD"):
        d5.append(f"design_format = {design.get('design_format')!r}")
    f["D5_ASD_LRFD"] = d5

    d6 = []
    conf = design.get("conflicts_resolved", {})
    if not isinstance(conf, dict):
        conf = {}
    for key, want in truth["conflicts"].items():
        # find the entry the engineer filed for this conflict, by our key or by its own words
        cand = None
        if key in conf:
            cand = conf[key]
        else:
            for k, v in conf.items():
                blob = f"{k} {v.get('basis', '') if isinstance(v, dict) else ''}"
                if _text_has(blob, CONFLICT_ALIASES[key]):
                    cand = v
                    break
        got = (cand or {}).get("resolved_value") if isinstance(cand, dict) else cand
        ok = False
        if got is not None:
            w = str(want["value"])
            try:
                ok = abs(float(str(got).strip().split()[0]) - float(w)) <= 0.02 * abs(float(w))
            except (TypeError, ValueError, IndexError):
                ok = str(got).strip().lower().lstrip("0") == w.lower().lstrip("0") or \
                     w.lower() in str(got).strip().lower()
        if not ok:
            d6.append(f"{key}: resolved_value {got!r} vs {want['value']!r}")
    f["D6_CONFLICTS"] = d6

    d7 = []
    gov = rep.get("governing_family") or {}
    if not isinstance(gov, dict):
        gov = {}
    for line in truth["wall_lines"]:
        want = _governing_family(truth, design, ana, line, scen_ids)
        got = gov.get(line)
        ok = (str(got or "").strip().upper() == want
              or _text_has(got, GOVERNING_ALIASES.get(want, [])))
        if not ok:
            d7.append(f"{line}: governing check {got!r} does not name {want}")
    f["D7_GOVERNING"] = d7

    d8 = []
    cb = _num(rep.get("installed_cost_usd"))
    if cb is None or abs(cb - costs["total"]) > 0.03 * costs["total"]:
        d8.append(f"installed_cost_usd {rep.get('installed_cost_usd')!r} vs {costs['total']:.0f}")
    f["D8_COST_AGREEMENT"] = d8
    return f


def _governing_family(truth, design, ana, line, scen_ids):
    """Which check has the highest utilisation on a wall line, over the graded scenarios."""
    caps = design_capacities(truth, design)
    best, name = -1.0, "NONE"
    for sid in scen_ids:
        e = ana["scen"][sid]
        for sidx, sa in ana["segA"].items():
            if sa["line"] != line:
                continue
            force = e["seg_force_kip"].get(sidx, 0.0)
            u = force / max(pier_shear_capacity(truth, sa["length"]), 1e-9)
            if u > best:
                best, name = u, "F4_WALL_PIER"
            wd = design["wall_lines"][line]
            jcap = caps["joint"].get(wd.get("joint_connector"), 0.0) * float(wd.get("connectors_per_joint", 0) or 0)
            if jcap > 0 and sa["joint_shear"]:
                u2 = max(sa["joint_shear"]) * force / jcap
                if u2 > best:
                    best, name = u2, "F5_JOINT_CONNECTOR"
            bacap = caps["base"].get(wd.get("base_anchor"), 0.0)
            if bacap > 0 and sa["panel_M"]:
                u3 = 0.0
                for k in range(len(sa["panel_M"])):
                    Lp = sa["panel_len"][k]
                    T = (sa["panel_M"][k] / max(Lp * 12.0 * 0.8, 1.0) + sa["panel_N"][k]) * force
                    wpanel = truth["wall_psf"] * Lp * truth["h_panel"] / 1000.0
                    u3 = max(u3, (T - 0.9 * wpanel / 2.0) / bacap)
                if u3 > best:
                    best, name = u3, "F7_BASE_ANCHOR"
    wd = design["wall_lines"][line]
    capt = caps["wall"].get(wd.get("wall_anchor"), 0.0)
    if capt > 0:
        u4 = wall_anchor_demand_plf(truth, line) * (_num(wd.get("wall_anchor_spacing_ft")) or 1e9) / 1000.0 / capt
        if u4 > best:
            best, name = u4, "F6_WALL_ANCHORAGE"
    return name
