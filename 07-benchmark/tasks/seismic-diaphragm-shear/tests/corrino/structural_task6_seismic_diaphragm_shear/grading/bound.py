"""Certified lower bound on the installed cost of any feasible lateral design.

The bound is a relaxation of the real problem, so it is below the cost of every design that
actually satisfies the contract - and, because every relaxed term is strictly slack for a real
design, no submission can reach it.  Four relaxations, each of which can only lower the cost:

  R1  Demands are taken from the FLEXIBLE idealisation alone.  The design demand is the envelope
      of flexible, rigid and semi-rigid (DAP-2 6.3), so the flexible value is a lower bound on the
      demand of every element - and, unlike the other two branches, it does not depend on the deck
      attachment chosen, so it is a bound that holds uniformly over the whole design space.
  R2  Forces are computed with the seismic force-resisting system that gives the SMALLEST base
      shear (special precast, R = 5), while the detailing premium is charged at the CHEAPEST
      permitted system (intermediate precast).  No real design gets both.
  R3  The discrete catalogues are relaxed to their convex lower envelopes, so a design may buy a
      fractional capacity at the interpolated price.
  R4  The diaphragm deflection limit, the capital cap and the erection-stage scenarios are dropped.

Everything else (geometry, the as-built piers, the openings, the anchorage force) is exact.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import analysis as A
from . import checks as CK
from . import cost as C


def convex_envelope(pairs):
    """Lower convex envelope of (capacity, cost) points, as a piecewise-linear price function."""
    pts = sorted(set((float(c), float(p)) for c, p in pairs if c > 0))
    hull = []
    for pt in pts:
        while len(hull) >= 2:
            (x1, y1), (x2, y2) = hull[-2], hull[-1]
            x3, y3 = pt
            if (y2 - y1) * (x3 - x1) >= (y3 - y1) * (x2 - x1):
                hull.pop()
            else:
                break
        hull.append(pt)
    def price(cap):
        if cap <= 0:
            return 0.0
        if cap <= hull[0][0]:
            return hull[0][1] * cap / hull[0][0]
        for (x1, y1), (x2, y2) in zip(hull, hull[1:]):
            if cap <= x2:
                return y1 + (y2 - y1) * (cap - x1) / (x2 - x1)
        return hull[-1][1] * cap / hull[-1][0]
    return price


def compute(truth, scen_ids=None):
    scen_ids = scen_ids or [s["id"] for s in truth["scenarios"] if s["stage"] != "erection"]
    # R2: the lowest-force system for the demands
    low = "special_precast"
    cheap = min((k for k, v in truth["sfrs_catalogue"].items() if v["h_limit_sdc_d_ft"] >= truth["h_roof"]),
                key=lambda k: truth["sfrs_catalogue"][k]["detail_cost_per_panel"])

    base = {
        "sfrs": low,
        "design_format": "LRFD",
        "as_built_piers": truth["piers_asbuilt"],
        "deck_zones": {z: "P1" for z in truth["deck_zones"]},
        "collector_lines": {lid: "C1" for lid in truth["collector_lines"]},
        "wall_lines": {ln: {"joint_connector": "JC1", "connectors_per_joint": 2,
                            "base_anchor": "BA1", "wall_anchor": "WA1",
                            "wall_anchor_spacing_ft": 4.0} for ln in truth["wall_lines"]},
    }
    segs = A.build_segments(truth, truth["piers_asbuilt"])
    caps = CK.design_capacities(truth, base)

    sfrs = truth["sfrs_catalogue"][low]
    R, Ie = sfrs["R"], truth["seismic"]["ie"]
    sds, sd1, T, tl = truth["seismic"]["sds"], truth["seismic"]["sd1"], truth["Ta"], truth["seismic"]["tl"]
    cs_calc = sds / (R / Ie)
    cs_max = sd1 / (T * (R / Ie)) if T <= tl else sd1 * tl / (T * T * (R / Ie))
    cs = max(min(cs_calc, cs_max), max(0.044 * sds * Ie, 0.01))
    c_dia = min(max(cs, 0.2 * sds * Ie), 0.4 * sds * Ie)

    # ---- deck zones (R1 + R3) ----
    deck_price = convex_envelope([(truth["deck_phi"] * v["Sn_plf"], v["cost_psf"])
                                  for v in truth["deck_patterns"].values()])
    zone_need = {z: 0.0 for z in truth["deck_zones"]}
    chord_need = 0.0
    line_force = {ln: 0.0 for ln in truth["wall_lines"]}
    seg_force = {}
    for sid in scen_ids:
        scen = next(s for s in truth["scenarios"] if s["id"] == sid)
        segA = A.stage_a(truth, segs, base["wall_lines"])
        r = A.flexible_run(truth, base, scen, segA, segs, c_dia, cs)
        for z, q in r["zone_q_plf"].items():
            zone_need[z] = max(zone_need[z], q)
        chord_need = max(chord_need, r["chord_max_kip"])
        for ln, v in r["line_force_kip"].items():
            line_force[ln] = max(line_force[ln], v)
        for s_, v in r["seg_force_kip"].items():
            seg_force[s_] = max(seg_force.get(s_, 0.0), v)

    deck_cost = sum(C.zone_area(truth, z) * deck_price(q) for z, q in zone_need.items())

    # ---- chords and collectors (R1 + R3) ----
    steel_price = convex_envelope([(truth["material"]["phi_t"] * v["Pn_kip"], v["cost_plf"])
                                   for v in truth["collectors"].values()])
    o0 = sfrs["omega0"] - truth["omega0_flex_reduction"]
    coll_cost = 0.0
    for lid in ("CH-S", "CH-N", "CH-W", "CH-E"):
        axis, coord, c0, c1 = truth["collector_lines"][lid]
        coll_cost += (c1 - c0) * steel_price(chord_need)
    # the mandatory drag struts and opening framing, at the smallest catalogue member
    cheapest_plf = min(v["cost_plf"] for v in truth["collectors"].values() if v["A_in2"] > 0)
    for lid in truth["collector_lines"]:
        if lid.startswith("CH-"):
            continue
        need = lid.startswith("OP-")
        if not need:
            line = lid[3]
            need = any(o["width"] >= 12.0 for o in truth["openings_asbuilt"].get(line, []))
        if need:
            axis, coord, c0, c1 = truth["collector_lines"][lid]
            coll_cost += (c1 - c0) * cheapest_plf

    # ---- joint connectors and base anchors: exact minimum under the flexible forces ----
    jc_cost = ba_cost = 0.0
    joints = C.n_joints(truth, truth["piers_asbuilt"])
    panels = C.n_panels(truth, truth["piers_asbuilt"])
    for line in truth["wall_lines"]:
        best_j = None
        for key, jc in truth["joint_connectors"].items():
            for n in (0, 1, 2, 3, 4):
                if (jc["Vn_kip"] <= 0) != (n == 0):
                    continue
                wl = dict(base["wall_lines"])
                wl[line] = dict(base["wall_lines"][line], joint_connector=key, connectors_per_joint=n)
                segA = A.stage_a(truth, segs, wl)
                ok = True
                for sid_, sa in segA.items():
                    if sa["line"] != line or not sa["joint_shear"]:
                        continue
                    cap = truth["joint_phi"] * jc["Vn_kip"] * n
                    if max(sa["joint_shear"]) * seg_force.get(sid_, 0.0) > cap + 1e-9:
                        ok = False
                        break
                if ok:
                    c = joints.get(line, 0) * n * jc["cost_ea"]
                    best_j = c if best_j is None else min(best_j, c)
        jc_cost += best_j if best_j is not None else 0.0

        best_b = None
        for key, ba in truth["base_anchors"].items():
            cap = truth["anchor_phi"] * ba["Tn_kip"]
            segA = A.stage_a(truth, segs, base["wall_lines"])
            ok = True
            for sid_, sa in segA.items():
                if sa["line"] != line:
                    continue
                f = seg_force.get(sid_, 0.0)
                for k, M in enumerate(sa["panel_M"]):
                    Lp = sa["panel_len"][k]
                    T_ = (M / max(Lp * 12.0 * 0.8, 1.0) + sa["panel_N"][k]) * f
                    wpanel = truth["wall_psf"] * Lp * truth["h_panel"] / 1000.0
                    if T_ - 0.9 * wpanel / 2.0 > cap + 1e-9:
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                c = panels.get(line, 0) * ba["cost_ea"]
                best_b = c if best_b is None else min(best_b, c)
        ba_cost += best_b if best_b is not None else panels.get(line, 0) * \
            min(v["cost_ea"] for v in truth["base_anchors"].values())

    # ---- wall anchorage: demand is design-independent, so this term is exact ----
    wa_cost = 0.0
    for line in truth["wall_lines"]:
        plf = CK.wall_anchor_demand_plf(truth, line)
        axis, coord, (c0, c1) = truth["wall_lines"][line]
        best = None
        for key, wa in truth["wall_anchors"].items():
            for sp in truth["wall_anchor_spacings"]:
                if plf * sp / 1000.0 <= truth["anchor_phi"] * wa["Tn_kip"] + 1e-9:
                    c = (c1 - c0) / sp * wa["cost_ea"]
                    best = c if best is None else min(best, c)
        wa_cost += best if best is not None else 0.0

    detail = sum(panels.values()) * truth["sfrs_catalogue"][cheap]["detail_cost_per_panel"]

    parts = {"deck": deck_cost, "collectors": coll_cost, "joint_connectors": jc_cost,
             "base_anchors": ba_cost, "wall_anchors": wa_cost, "sfrs_detailing": detail}
    parts["total"] = sum(parts.values())
    parts["basis"] = {"demand_system": low, "cost_system": cheap, "c_dia": c_dia, "cs": cs,
                      "zone_need_plf": zone_need, "chord_need_kip": chord_need,
                      "scenarios": scen_ids}
    return parts


if __name__ == "__main__":
    HERE = Path(__file__).resolve().parent
    truth = json.loads((HERE / "data" / "truth.json").read_text())
    b = compute(truth)
    print(json.dumps({k: (round(v, 2) if isinstance(v, float) else v)
                      for k, v in b.items() if k != "basis"}, indent=1))
    (HERE / "data" / "bound.json").write_text(json.dumps(b, indent=1))
