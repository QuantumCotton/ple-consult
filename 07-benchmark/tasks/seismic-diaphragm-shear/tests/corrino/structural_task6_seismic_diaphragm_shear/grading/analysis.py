"""DAP-2 reference analysis: turn a design record into demands, for one scenario at a time.

The same functions produce the answer key and grade a submission.  Nothing here reads the
submission's reported numbers - those are compared against these results by `checks.py`.
"""
from __future__ import annotations

import math

import numpy as np

from .femodel import Diaphragm, PanelSeg, panel_edges, solve, wall_segment_model, FT

RIGID_MULT = 1.0e7
FLEX_MULT = 1.0e-5


# --------------------------------------------------------------------------------------
# Stage A - wall segments
# --------------------------------------------------------------------------------------
def build_segments(truth, piers_by_line):
    segs = {}
    for line, plist in piers_by_line.items():
        for p in plist:
            edges = panel_edges(p["start"], p["length"], truth["panel_w"])
            segs[p["id"]] = PanelSeg(
                seg_id=p["id"], line=line, start=p["start"], length=p["length"],
                kind=p.get("kind", "pier"), panel_edges=edges,
                open_h=(truth["spandrel_open_h"] if p.get("kind") == "spandrel" else 0.0))
    return segs


def stage_a(truth, segs, wall_design):
    """Lateral stiffness and internal state of every wall segment (per unit segment force)."""
    mat = truth["material"]
    out = {}
    for sid, seg in segs.items():
        wd = wall_design[seg.line]
        jc = truth["joint_connectors"][wd["joint_connector"]]
        k_joint = jc["k_kip_in"] * float(wd["connectors_per_joint"])
        res = wall_segment_model(seg, truth["h_roof"], truth["panel_t_in"], mat["Ec_ksi"],
                                 mat["Gc_ksi"], mat["cracked"], k_joint)
        res["line"] = seg.line
        res["start"] = seg.start
        res["length"] = seg.length
        res["Vn_joint_kip"] = jc["Vn_kip"] * float(wd["connectors_per_joint"])
        out[sid] = res
    return out


# --------------------------------------------------------------------------------------
# Stage B - the diaphragm, one scenario
# --------------------------------------------------------------------------------------
def _zone_lookup(truth, deck_zones, mult):
    zones = truth["deck_zones"]
    pats = truth["deck_patterns"]
    Aax = truth["protocol"]["deck_axial_kip_in"]

    def zone_of(xc, yc):
        for z, (x0, x1, y0, y1) in zones.items():
            if x0 - 1e-9 <= xc <= x1 + 1e-9 and y0 - 1e-9 <= yc <= y1 + 1e-9:
                gp = pats[deck_zones[z]]["Gp_kip_in"]
                return Aax * mult, gp * mult
        gp = pats[deck_zones["Z1"]]["Gp_kip_in"]
        return Aax * mult, gp * mult

    return zone_of


def _nodes_on_line(dia, axis, coord, c0, c1):
    """Mesh nodes lying on a grid line, ordered along the line."""
    ids, pos = [], []
    if axis == "Y":     # horizontal line y = coord
        j = int(round(coord / dia.mesh))
        if not (0 <= j <= dia.ny):
            return [], []
        for i in range(dia.nx + 1):
            x = dia.xs[i]
            if c0 - 1e-9 <= x <= c1 + 1e-9 and dia.nid[i, j] >= 0:
                ids.append(dia.nid[i, j])
                pos.append(x)
    else:               # vertical line x = coord
        i = int(round(coord / dia.mesh))
        if not (0 <= i <= dia.nx):
            return [], []
        for j in range(dia.ny + 1):
            y = dia.ys[j]
            if c0 - 1e-9 <= y <= c1 + 1e-9 and dia.nid[i, j] >= 0:
                ids.append(dia.nid[i, j])
                pos.append(y)
    return ids, pos


def scenario_forces(truth, scen, cs_dia, cs_wall, dia, segs, abs_box=None):
    """Consistent nodal load vector for a scenario, plus the total and the mass field."""
    nn = dia.nn
    F = np.zeros(2 * nn)
    m = np.zeros(nn)            # nodal mass proxy (kips of weight) for the torsion field
    d = 0 if scen["dir"] == "X" else 1
    roof_psf = truth["roof_dl_psf"]

    # roof dead load, consistent lumping (area/4 per corner)
    for (i, j, n0, n1, n2, n3) in dia.elems:
        a = (dia.xs[i + 1] - dia.xs[i]) * (dia.ys[j + 1] - dia.ys[j])
        w = roof_psf * a / 1000.0
        for n in (n0, n1, n2, n3):
            m[n] += w / 4.0

    # roof-top units
    for u in truth["rtus"] if scen["mass"] != "future" else truth["rtus"] + truth["rtus_future"]:
        x, y = u["xy"]
        if abs_box is not None:
            x0, x1, y0, y1 = abs_box
            if x0 <= x <= x1 and y0 <= y <= y1:
                continue
        i = int(round(x / dia.mesh))
        j = int(round(y / dia.mesh))
        i = min(max(i, 0), dia.nx)
        j = min(max(j, 0), dia.ny)
        if dia.nid[i, j] >= 0:
            m[dia.nid[i, j]] += u["w"]

    # perpendicular wall lines deliver their tributary weight into the diaphragm
    perp = truth["resist"]["Y" if scen["dir"] == "X" else "X"]
    for line in perp:
        axis, coord, (c0, c1) = truth["wall_lines"][line]
        ids, pos = _nodes_on_line(dia, axis, coord, c0, c1)
        if not ids:
            continue
        wpf = truth["wall_trib_plf"][line] / 1000.0      # kips per ft
        for k, n in enumerate(ids):
            lo = pos[k - 1] if k > 0 else pos[k]
            hi = pos[k + 1] if k < len(ids) - 1 else pos[k]
            trib = (hi - lo) / 2.0
            m[n] += wpf * trib

    F[d::2] += cs_dia * m

    # parallel (shear) wall lines: their own inertia goes straight into the wall springs
    par = truth["resist"][scen["dir"]]
    wall_direct = {}
    for line in par:
        # the WHOLE wall line's tributary weight is carried by its piers (the strips over openings
        # are carried by the panels beside them), so the full line weight is used, not the solid length
        tot = truth["wall_trib_kips"][line]
        if abs_box is not None:
            axis, coord, (c0, c1) = truth["wall_lines"][line]
            x0, x1, y0, y1 = abs_box
            if axis == "Y":
                frac = max(0.0, min(c1, x0) - c0) / (c1 - c0)
                tot *= frac
        wall_direct[line] = cs_wall * tot
    return F, m, wall_direct


def run_scenario(truth, design, scen, segA, segs, idealization, cs_dia, cs_wall):
    """Solve one scenario under one diaphragm idealization; return demands."""
    abs_box = truth["erection"]["deck_absent_box"] if scen["stage"] == "erection" else None
    openings = [op["box"] for op in truth["roof_openings"]]
    dia = Diaphragm(truth["lx"], truth["ly"], truth["protocol"]["mesh_ft"], openings, abs_box)

    mult = {"rigid": RIGID_MULT, "flexible": FLEX_MULT, "semirigid": 1.0}[idealization]
    zone_of = _zone_lookup(truth, design["deck_zones"], mult)

    # bars: chords, collectors and drag struts the designer populated
    bars, bar_lines = [], {}
    for lid, key in design["collector_lines"].items():
        cat = truth["collectors"][key]
        if cat["A_in2"] <= 0:
            continue
        axis, coord, c0, c1 = truth["collector_lines"][lid]
        ids, pos = _nodes_on_line(dia, axis, coord, c0, c1)
        EA = truth["material"]["Es_ksi"] * cat["A_in2"]
        seq = []
        for k in range(len(ids) - 1):
            bars.append((ids[k], ids[k + 1], EA))
            seq.append((ids[k], ids[k + 1], pos[k], pos[k + 1]))
        bar_lines[lid] = (seq, cat, axis)

    # springs: EVERY wall segment is in the model, each resisting in its own plane.  The lines
    # perpendicular to the applied direction are what resist the plan rotation of the diaphragm
    # (DAP-2 5.3); leaving them out turns rigid-body rotation into a zero-energy mode and the
    # rigid idealisation degenerates to the tributary answer.
    par = truth["resist"][scen["dir"]]
    springs, spring_nodes = [], {}
    for sid, seg in segs.items():
        line_axis = truth["wall_lines"][seg.line][0]
        dirv = (1.0, 0.0) if line_axis == "Y" else (0.0, 1.0)
        if scen["stage"] == "erection" and abs_box is not None:
            x0, x1, y0, y1 = abs_box
            axis, coord, _ = truth["wall_lines"][seg.line]
            lo, hi = seg.start, seg.start + seg.length
            if axis == "Y" and lo >= x0 - 1e-9:
                continue                      # that stretch has no diaphragm yet
        axis, coord, (c0, c1) = truth["wall_lines"][seg.line]
        ids, pos = _nodes_on_line(dia, axis, coord, seg.start, seg.start + seg.length)
        if not ids:
            continue
        k = segA[sid]["k_seg"]
        wts = []
        for kk in range(len(ids)):
            lo = pos[kk - 1] if kk > 0 else pos[kk]
            hi = pos[kk + 1] if kk < len(ids) - 1 else pos[kk]
            wts.append(max((hi - lo) / 2.0, 1e-6))
        s = sum(wts)
        for kk, n in enumerate(ids):
            springs.append((n, dirv, k * wts[kk] / s))
        spring_nodes[sid] = (ids, [k * w / s for w in wts])

    K = dia.assemble(zone_of, truth["deck_patterns"], bars, springs)
    F, m, wall_direct = scenario_forces(truth, scen, cs_dia, cs_wall, dia, segs, abs_box)

    # the parallel walls' own inertia, applied at their spring nodes
    d = 0 if scen["dir"] == "X" else 1
    for line, tot in wall_direct.items():
        ids_all, k_all = [], []
        for sid, (ids, ks) in spring_nodes.items():
            if segs[sid].line == line:
                ids_all += ids
                k_all += ks
        ktot = sum(k_all)
        if ktot <= 0:
            continue
        for n, kk in zip(ids_all, k_all):
            F[2 * n + d] += tot * kk / ktot

    # accidental torsion: a plan moment applied as a mass-proportional rotational field
    B = truth["ly"] if scen["dir"] == "X" else truth["lx"]
    V_tot = float(F[d::2].sum())
    Mt = scen["ecc"] * truth["protocol"]["accidental_ecc"] * B * V_tot        # kip-ft
    if abs(Mt) > 0:
        cx = float((m * dia.xy[:, 0]).sum() / max(m.sum(), 1e-9))
        cy = float((m * dia.xy[:, 1]).sum() / max(m.sum(), 1e-9))
        rx = dia.xy[:, 0] - cx
        ry = dia.xy[:, 1] - cy
        fx = -m * ry
        fy = m * rx
        Mz = float((rx * fy - ry * fx).sum())
        if abs(Mz) > 1e-9:
            a = Mt / Mz
            F[0::2] += a * fx
            F[1::2] += a * fy

    u = solve(K, F)

    # ---- demands ----
    q = dia.element_shear(u, zone_of, truth["deck_patterns"])
    # DAP-2 6.1: the design unit shear of a zone is the largest SECTION mean, not the largest single
    # element - a single element at a re-entrant corner is a stress concentration, not a design shear.
    zone_cells = {z: [] for z in truth["deck_zones"]}
    for (i, j), v in q.items():
        xc = 0.5 * (dia.xs[i] + dia.xs[i + 1])
        yc = 0.5 * (dia.ys[j] + dia.ys[j + 1])
        for z, (x0, x1, y0, y1) in truth["deck_zones"].items():
            if x0 - 1e-9 <= xc <= x1 + 1e-9 and y0 - 1e-9 <= yc <= y1 + 1e-9:
                zone_cells[z].append((i, j, abs(v)))
                break
    zone_q = {}
    for z, cells in zone_cells.items():
        if not cells:
            zone_q[z] = 0.0
            continue
        by_i, by_j = {}, {}
        for (i, j, v) in cells:
            by_i.setdefault(i, []).append(v)
            by_j.setdefault(j, []).append(v)
        best = 0.0
        for grp in (by_i, by_j):
            for _, vs in grp.items():
                best = max(best, sum(vs) / len(vs))
        zone_q[z] = best

    seg_force, seg_disp = {}, {}
    for sid, (ids, ks) in spring_nodes.items():
        dd = 0 if truth["wall_lines"][segs[sid].line][0] == "Y" else 1
        f = 0.0
        dmax = 0.0
        for n, kk in zip(ids, ks):
            ud = u[2 * n + dd]
            f += kk * ud
            dmax = max(dmax, abs(ud))
        seg_force[sid] = abs(f)
        seg_disp[sid] = dmax

    line_force = {}
    for line in truth["wall_lines"]:
        line_force[line] = sum(v for sid, v in seg_force.items() if segs[sid].line == line)

    bar_axial = {}
    for lid, (seq, cat, axis) in bar_lines.items():
        EA = truth["material"]["Es_ksi"] * cat["A_in2"]
        worst = 0.0
        for (n0, n1, p0, p1) in seq:
            L = abs(p1 - p0) * FT
            if L < 1e-9:
                continue
            if axis == "Y":
                du = u[2 * n1] - u[2 * n0]
            else:
                du = u[2 * n1 + 1] - u[2 * n0 + 1]
            worst = max(worst, abs(EA * du / L))
        bar_axial[lid] = worst

    # diaphragm deflection relative to the supporting wall lines
    disp = u[d::2]
    par_disp = [v for sid, v in seg_disp.items() if segs[sid].line in par]
    wall_disp = float(np.mean(par_disp)) if par_disp else 0.0
    dia_defl = float(np.max(np.abs(disp)) - wall_disp) if len(disp) else 0.0

    # drift check quantities: elastic wall displacement
    delta_e = max(par_disp) if par_disp else 0.0
    dmax_edge = max(par_disp) if par_disp else 0.0
    davg_edge = float(np.mean(par_disp)) if par_disp else 0.0

    return {"zone_q_plf": {z: v * 1000.0 for z, v in zone_q.items()},
            "seg_force_kip": seg_force, "line_force_kip": line_force,
            "bar_axial_kip": bar_axial, "delta_e_in": delta_e,
            "dia_defl_in": dia_defl, "V_total_kip": V_tot,
            "dmax_in": dmax_edge, "davg_in": davg_edge,
            "seg_disp_in": seg_disp, "Mt_kipft": Mt}


def analyse(truth, design):
    """Full analysis of a design: every scenario, enveloped over the three idealizations."""
    sfrs = truth["sfrs_catalogue"][design["sfrs"]]
    R, Ie = sfrs["R"], truth["seismic"]["ie"]
    sds, sd1, T, tl = truth["seismic"]["sds"], truth["seismic"]["sd1"], truth["Ta"], truth["seismic"]["tl"]
    cs_calc = sds / (R / Ie)
    cs_max = sd1 / (T * (R / Ie)) if T <= tl else sd1 * tl / (T * T * (R / Ie))
    cs_min = max(0.044 * sds * Ie, 0.01)
    cs = max(min(cs_calc, cs_max), cs_min)
    c_lo, c_hi = 0.2 * sds * Ie, 0.4 * sds * Ie
    c_dia = min(max(cs, c_lo), c_hi)

    piers = design["as_built_piers"]
    segs = build_segments(truth, piers)
    segA = stage_a(truth, segs, design["wall_lines"])

    res = {"cs": cs, "c_dia": c_dia, "T": T, "R": R, "segA": segA, "scen": {}}
    for scen in truth["scenarios"]:
        env = {}
        f = truth["erection"]["seismic_factor"] if scen["stage"] == "erection" else 1.0
        for ideal in truth["protocol"]["envelope"]:
            if ideal == "flexible":
                env[ideal] = flexible_run(truth, design, scen, segA, segs, c_dia * f, cs * f)
            else:
                env[ideal] = run_scenario(truth, design, scen, segA, segs, ideal, c_dia * f, cs * f)
        e = {"per_ideal": env}
        # envelope: worst of the three for every demand
        e["zone_q_plf"] = {z: max(env[i]["zone_q_plf"][z] for i in env) for z in truth["deck_zones"]}
        keys = set().union(*[set(env[i]["seg_force_kip"]) for i in env])
        e["seg_force_kip"] = {s: max(env[i]["seg_force_kip"].get(s, 0.0) for i in env) for s in keys}
        lkeys = set().union(*[set(env[i]["line_force_kip"]) for i in env])
        e["line_force_kip"] = {l: max(env[i]["line_force_kip"].get(l, 0.0) for i in env) for l in lkeys}
        bkeys = set().union(*[set(env[i]["bar_axial_kip"]) for i in env])
        e["bar_axial_kip"] = {b: max(env[i]["bar_axial_kip"].get(b, 0.0) for i in env) for b in bkeys}
        # forces are enveloped; DEFLECTIONS are only meaningful in the real-stiffness model
        # (DAP-2 6.2: serviceability and drift are checked on the semi-rigid model), and the
        # torsional amplification is read from the RIGID model, where torsion is distributed.
        e["V_total_kip"] = max(env[i]["V_total_kip"] for i in env)
        e["delta_e_in"] = env["semirigid"]["delta_e_in"]
        e["dia_defl_in"] = env["semirigid"]["dia_defl_in"]
        e["dmax_in"] = env["rigid"]["dmax_in"]
        e["davg_in"] = env["rigid"]["davg_in"]
        e["ax"] = _amplification(e["dmax_in"], e["davg_in"])
        res["scen"][scen["id"]] = e

    # orthogonal combination scenarios: 100 % of the scenario direction + 30 % of the other
    for scen in truth["scenarios"]:
        if not scen.get("ortho"):
            continue
        mate = _ortho_mate(truth, scen)
        if mate is None:
            continue
        a = res["scen"][scen["id"]]
        b = res["scen"][mate]
        a["zone_q_plf"] = {z: a["zone_q_plf"][z] + 0.3 * b["zone_q_plf"].get(z, 0.0)
                           for z in a["zone_q_plf"]}
        for s in a["seg_force_kip"]:
            a["seg_force_kip"][s] = a["seg_force_kip"][s] + 0.3 * b["seg_force_kip"].get(s, 0.0)
        for l in a["line_force_kip"]:
            a["line_force_kip"][l] = a["line_force_kip"][l] + 0.3 * b["line_force_kip"].get(l, 0.0)
        for bb in a["bar_axial_kip"]:
            a["bar_axial_kip"][bb] = a["bar_axial_kip"][bb] + 0.3 * b["bar_axial_kip"].get(bb, 0.0)
    return res


def _ortho_mate(truth, scen):
    """The companion run supplying the 30 % orthogonal component (same mass case, same sign)."""
    for s in truth["scenarios"]:
        if s["dir"] != scen["dir"] and s["mass"] == scen["mass"] and not s.get("ortho") \
                and s["stage"] == scen["stage"] and s["ecc"] == scen["ecc"]:
            return s["id"]
    for s in truth["scenarios"]:
        if s["dir"] != scen["dir"] and s["mass"] == scen["mass"] and not s.get("ortho"):
            return s["id"]
    return None


def _amplification(dmax, davg):
    """ASCE 7-22 12.8.4.3 torsional amplification factor Ax, capped at 3.0."""
    if davg <= 1e-12:
        return 1.0
    r = dmax / davg
    if r <= 1.2:
        return 1.0
    return float(min(3.0, (r / 1.2) ** 2))


# --------------------------------------------------------------------------------------
# The flexible idealisation is a distribution rule, not a physical model: the diaphragm is
# taken as a simple beam spanning between the two wall lines that resist the direction of
# loading, exactly as in FEMA P-2192-V1 Section 7.6.1.  (Running the membrane FE with a
# near-zero shear rigidity is not the same thing - it leaves the interior of the mesh almost
# unrestrained and the solution is numerical noise.)
# --------------------------------------------------------------------------------------
def _span_geometry(truth, direction):
    """(span coordinate axis, span length, depth axis, gross depth, the two resisting lines)."""
    if direction == "X":
        return "y", truth["ly"], "x", truth["lx"], truth["resist"]["X"]
    return "x", truth["lx"], "y", truth["ly"], truth["resist"]["Y"]


def _depth_at(truth, direction, s):
    """Net diaphragm depth at a section, less any roof opening the section cuts."""
    gross = truth["lx"] if direction == "X" else truth["ly"]
    cut = 0.0
    for op in truth["roof_openings"]:
        x0, x1, y0, y1 = op["box"]
        if direction == "X":
            if y0 - 1e-9 <= s <= y1 + 1e-9:
                cut += x1 - x0
        else:
            if x0 - 1e-9 <= s <= x1 + 1e-9:
                cut += y1 - y0
    return max(gross - cut, 1.0)


def flexible_run(truth, design, scen, segA, segs, cs_dia, cs_wall, nstep=360):
    """Classical flexible-diaphragm distribution: simple beam between the resisting wall lines."""
    direction = scen["dir"]
    axis, span, _, gross_depth, par = _span_geometry(truth, direction)
    abs_box = truth["erection"]["deck_absent_box"] if scen["stage"] == "erection" else None

    ds = span / nstep
    s_mid = np.array([(i + 0.5) * ds for i in range(nstep)])
    w = np.zeros(nstep)       # kips per ft of span

    # roof dead load: the net deck width at each section
    for i, s in enumerate(s_mid):
        live = _depth_at(truth, direction, s)
        if abs_box is not None:
            x0, x1, y0, y1 = abs_box
            if direction == "X":
                live -= (x1 - x0)
            elif y0 - 1e-9 <= s <= y1 + 1e-9 and x0 <= 0:
                live = live
        w[i] += truth["roof_dl_psf"] * max(live, 0.0) / 1000.0

    if abs_box is not None and direction == "Y":
        # the deck east of the line is absent: the span still runs 0..lx but has no deck there
        x0, x1, y0, y1 = abs_box
        for i, s in enumerate(s_mid):
            if x0 - 1e-9 <= s <= x1 + 1e-9:
                w[i] = 0.0

    # roof-top units, smeared over one step
    units = truth["rtus"] + (truth["rtus_future"] if scen["mass"] == "future" else [])
    for u in units:
        x, y = u["xy"]
        s = y if direction == "X" else x
        if abs_box is not None:
            x0, x1, y0, y1 = abs_box
            if x0 <= x <= x1 and y0 <= y <= y1:
                continue
        i = min(max(int(s / ds), 0), nstep - 1)
        w[i] += u["w"] / ds

    # the wall lines perpendicular to the load deliver their tributary weight along the span
    perp = truth["resist"]["Y" if direction == "X" else "X"]
    for line in perp:
        plf = truth["wall_trib_plf"][line] / 1000.0
        keep = np.ones(nstep)
        if abs_box is not None:
            x0, x1, y0, y1 = abs_box
            for i, s in enumerate(s_mid):
                if direction == "Y" and x0 - 1e-9 <= s <= x1 + 1e-9:
                    keep[i] = 0.0
        w += plf * keep

    w = w * cs_dia
    # reactions of the simple beam
    Wtot = float((w * ds).sum())
    Mtot = float((w * s_mid * ds).sum())
    R_far = Mtot / span            # reaction at s = span
    R_near = Wtot - R_far

    lines_sorted = sorted(par, key=lambda l: truth["wall_lines"][l][1])
    near, far = lines_sorted[0], lines_sorted[-1]
    line_force = {l: 0.0 for l in truth["wall_lines"]}
    line_force[near] = R_near
    line_force[far] = R_far
    for line in par:
        tot = truth["wall_trib_kips"][line]
        if abs_box is not None:
            a2, b2, c2, d2 = abs_box
            ax, coord, (c0, c1) = truth["wall_lines"][line]
            if ax == "Y":
                tot *= max(0.0, min(c1, a2) - c0) / (c1 - c0)
        line_force[line] += cs_wall * tot

    # shear and moment diagrams
    V = R_near - np.cumsum(w * ds) + 0.5 * w * ds
    M = R_near * s_mid - np.cumsum(w * ds * s_mid) + 0.5 * w * ds * s_mid
    v_plf, chord = np.zeros(nstep), np.zeros(nstep)
    for i, s in enumerate(s_mid):
        d_eff = _depth_at(truth, direction, s)
        v_plf[i] = abs(V[i]) / d_eff * 1000.0
        chord[i] = abs(M[i]) / d_eff

    zone_q = {}
    for z, (x0, x1, y0, y1) in truth["deck_zones"].items():
        lo, hi = (y0, y1) if direction == "X" else (x0, x1)
        sel = (s_mid >= lo - 1e-9) & (s_mid <= hi + 1e-9)
        zone_q[z] = float(v_plf[sel].max()) if sel.any() else 0.0

    seg_force = {}
    for sid, seg in segs.items():
        if seg.line not in par:
            seg_force[sid] = 0.0
            continue
        ks = [segA[s]["k_seg"] for s in segA if segs[s].line == seg.line]
        ktot = sum(ks) or 1.0
        seg_force[sid] = line_force[seg.line] * segA[sid]["k_seg"] / ktot

    bar_axial = {}
    cmax = float(chord.max())
    for lid, key in design["collector_lines"].items():
        cat = truth["collectors"][key]
        if cat["A_in2"] <= 0:
            continue
        ax, coord, c0, c1 = truth["collector_lines"][lid]
        runs_along = "X" if ax == "Y" else "Y"
        bar_axial[lid] = cmax if runs_along == ("X" if direction == "X" else "Y") else 0.0

    return {"zone_q_plf": zone_q, "seg_force_kip": seg_force, "line_force_kip": line_force,
            "bar_axial_kip": bar_axial, "delta_e_in": 0.0, "dia_defl_in": 0.0,
            "V_total_kip": float(sum(line_force.values())), "dmax_in": 0.0, "davg_in": 0.0,
            "seg_disp_in": {}, "Mt_kipft": 0.0, "chord_max_kip": cmax,
            "v_plf_max": float(v_plf.max()), "w_plf": float((w * 1000.0).mean())}
