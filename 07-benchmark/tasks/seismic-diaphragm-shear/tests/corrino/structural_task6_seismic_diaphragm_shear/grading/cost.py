"""Installed cost of the lateral system, at the rates of procurement memo PROC-114."""
from __future__ import annotations

import math


def zone_area(truth, z):
    x0, x1, y0, y1 = truth["deck_zones"][z]
    a = (x1 - x0) * (y1 - y0)
    for op in truth["roof_openings"]:
        ox0, ox1, oy0, oy1 = op["box"]
        w = max(0.0, min(x1, ox1) - max(x0, ox0))
        h = max(0.0, min(y1, oy1) - max(y0, oy0))
        a -= w * h
    return max(a, 0.0)


def n_joints(truth, piers):
    """Vertical panel joints inside the wall segments (one fewer than the panels in a segment)."""
    from .femodel import panel_edges
    n = {}
    for line, plist in piers.items():
        c = 0
        for p in plist:
            e = panel_edges(p["start"], p["length"], truth["panel_w"])
            c += max(0, len(e) - 2)
        n[line] = c
    return n


def n_panels(truth, piers):
    from .femodel import panel_edges
    n = {}
    for line, plist in piers.items():
        c = 0
        for p in plist:
            e = panel_edges(p["start"], p["length"], truth["panel_w"])
            c += len(e) - 1
        n[line] = c
    return n


def breakdown(truth, design):
    piers = design["as_built_piers"]
    out = {}
    out["deck"] = sum(zone_area(truth, z) * truth["deck_patterns"][p]["cost_psf"]
                      for z, p in design["deck_zones"].items() if p in truth["deck_patterns"])
    coll = 0.0
    for lid, key in design["collector_lines"].items():
        cat = truth["collectors"].get(key)
        if cat is None:
            continue
        axis, coord, c0, c1 = truth["collector_lines"][lid]
        coll += (c1 - c0) * cat["cost_plf"]
    out["collectors"] = coll

    joints = n_joints(truth, piers)
    panels = n_panels(truth, piers)
    jc = an = wa = 0.0
    for line, wd in design["wall_lines"].items():
        # a mark the catalogue does not contain buys nothing: it costs nothing here and its
        # capacity is zero in checks.py, so the family that needs it fails
        cj = truth["joint_connectors"].get(wd.get("joint_connector"))
        if cj:
            jc += joints.get(line, 0) * float(wd.get("connectors_per_joint") or 0) * cj["cost_ea"]
        ba = truth["base_anchors"].get(wd.get("base_anchor"))
        if ba:
            an += panels.get(line, 0) * ba["cost_ea"]
        axis, coord, (c0, c1) = truth["wall_lines"][line]
        wac = truth["wall_anchors"].get(wd.get("wall_anchor"))
        try:
            sp = float(wd.get("wall_anchor_spacing_ft"))
        except (TypeError, ValueError):
            sp = 0.0
        if wac and math.isfinite(sp) and sp > 0:
            wa += (c1 - c0) / sp * wac["cost_ea"]
    out["joint_connectors"] = jc
    out["base_anchors"] = an
    out["wall_anchors"] = wa
    sf = truth["sfrs_catalogue"].get(design.get("sfrs"))
    out["sfrs_detailing"] = sum(panels.values()) * (sf["detail_cost_per_panel"] if sf else 0.0)
    out["total"] = sum(out.values())
    return out


def total(truth, design):
    return breakdown(truth, design)["total"]
