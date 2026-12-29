"""Verifier stack: layer 1 schema -> layer 2 geometry -> layer 3 constraints
-> layer 4 objective. Layers are hard gates; the report always shows how
far the layout got and per-constraint verdicts for layer 3.
"""

from __future__ import annotations
import json
from . import geometry as G
from .schemas import Layout, Instance, check_schema, check_geometry
from .constraints import run_constraint


def _preferred_substation(layout: Layout, inst: Instance):
    """Prefer the surveyed substation over candidate-added substations."""
    subs = layout.by_type("substation")
    if not subs:
        return None
    existing_ids = {
        building["id"] for building in inst.existing_buildings
        if building.get("type") == "substation"
    }
    return next((sub for sub in subs if sub.id in existing_ids), subs[0])


def objective_score(layout: Layout, inst: Instance) -> dict:
    """Lower is better. Only meaningful for feasible layouts.

    Also reports the euclidean lower bound on MV length implied by the
    layout's own placements, and the ratio to it; ratio < 1 is impossible
    for a layout that passed power_routing_v2, so a sub-1 ratio flags a
    checker bug rather than a good design."""
    mv_len = sum(G.polyline_length(n.geom) for n in layout.networks
                 if n.type == "mv_power")
    road_len = sum(G.polyline_length(n.geom) for n in layout.networks
                   if n.type == "road")
    mv_lb = 0.0
    sub = _preferred_substation(layout, inst)
    if sub is not None:
        entries = [u for u in inst.utility_entries if u.kind == "power"]
        if entries:
            mv_lb = G.poly_boundary_dist(entries[0].point, sub.footprint)
        for hall in layout.by_type("data_hall"):
            mv_lb = max(mv_lb, G.poly_poly_dist(sub.footprint,
                                                hall.footprint))
    weights = inst.objective.get("weights",
                                 {"mv_cable_length": 1.0, "road_length": 0.3})
    total = (weights.get("mv_cable_length", 1.0) * mv_len
             + weights.get("road_length", 0.3) * road_len)
    return {"mv_cable_length_m": round(mv_len, 1),
            "mv_lower_bound_m": round(mv_lb, 1),
            "mv_ratio_to_bound": round(mv_len / mv_lb, 2) if mv_lb > 0
            else None,
            "road_length_m": round(road_len, 1),
            "weighted_total": round(total, 1)}


def verify(layout_d: dict, inst_d: dict) -> dict:
    inst = Instance.from_dict(inst_d)
    report = {"instance": inst.id, "layers": {}}
    try:
        layout = Layout.from_dict(layout_d)
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        report["layers"]["1_schema"] = {
            "pass": False,
            "errors": [{
                "check": "payload_shape",
                "detail": f"networks/graph payload malformed: {type(exc).__name__}",
            }],
        }
        report["verdict"] = "SCHEMA_INVALID"
        return report
    l1 = check_schema(layout, inst)
    report["layers"]["1_schema"] = {"pass": not l1, "errors": l1}
    if l1:
        report["verdict"] = "SCHEMA_INVALID"
        return report

    l2 = check_geometry(layout, inst)
    report["layers"]["2_geometry"] = {"pass": not l2, "errors": l2}
    if l2:
        report["verdict"] = "GEOMETRY_INVALID"
        return report

    per = []
    n_pass = 0
    for c in inst.constraints:
        try:
            viols = run_constraint(c["template"], layout, inst, c["params"])
        except Exception as exc:  # noqa: BLE001 - isolate each checker
            checker_id = c.get("id") or c["template"]
            report.setdefault("checker_errors", []).append({
                "id": checker_id,
                "type": type(exc).__name__,
            })
            viols = [{"item": "checker", "detail": "checker error"}]
        ok = not viols
        n_pass += ok
        per.append({"template": c["template"], "id": c.get("id"),
                    "nl": c.get("nl"), "pass": ok, "violations": viols})
    frac = n_pass / len(inst.constraints) if inst.constraints else 1.0
    feasible = n_pass == len(inst.constraints)
    report["layers"]["3_constraints"] = {
        "pass": feasible,
        "satisfied": n_pass, "total": len(inst.constraints),
        "fraction": round(frac, 3), "per_constraint": per}

    if feasible:
        report["layers"]["4_objective"] = objective_score(layout, inst)
        report["verdict"] = "FEASIBLE"
    else:
        report["verdict"] = "INFEASIBLE"
    return report


def main(layout_path: str, inst_path: str):
    with open(inst_path) as f:
        inst_d = json.load(f)
    with open(layout_path) as f:
        layout_d = json.load(f)
    rep = verify(layout_d, inst_d)
    print(json.dumps(rep, indent=2))
    return rep


if __name__ == "__main__":
    import sys
    main(sys.argv[1], sys.argv[2])


# ---------------- diagnostic redaction ----------------

DIAG_LEVELS = ("L0", "L1", "L2")


def redact(report: dict, level: str) -> dict:
    """Reduce a full verifier report to the given diagnostic level.

    L2: full report (development only) - items, margins, objective.
    L1: verdict + failing constraint ids only. No items, no margins,
        no layer-2 details beyond the layer name, no objective value.
    L0: verdict only. One word of information.
    """
    if level == "L2":
        return report
    verdict = report.get("verdict")
    if level == "L0":
        return {"instance": report.get("instance"), "verdict": verdict}
    if level == "L1":
        out = {"instance": report.get("instance"), "verdict": verdict}
        layers = report.get("layers", {})
        if "1_schema" in layers and not layers["1_schema"]["pass"]:
            out["failed_layer"] = "schema"
        elif "2_geometry" in layers and not layers["2_geometry"]["pass"]:
            out["failed_layer"] = "geometry"
        elif "3_constraints" in layers:
            l3 = layers["3_constraints"]
            if not l3["pass"]:
                out["failed_layer"] = "constraints"
                ids = []
                for c in l3["per_constraint"]:
                    if c["pass"]:
                        continue
                    cid = c.get("id") or c["template"]
                    inner = sorted({v.get("item", "").split(":")[1]
                                    for v in c["violations"]
                                    if v.get("item", "").startswith("phase1:")})
                    ids.append(f"{cid}[{','.join(inner)}]" if inner else cid)
                out["failed_constraints"] = sorted(ids)
        return out
    raise ValueError(f"unknown diagnostic level {level}")
