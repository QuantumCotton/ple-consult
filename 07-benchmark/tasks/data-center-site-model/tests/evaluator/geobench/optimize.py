"""Optimize-then-cap: local search on a feasible reference.

Moves:
  - shift a building by +-step in x or y, dragging along any mv_power
    vertex within attach-tolerance of that building (so feeds stay
    attached);
  - simplify a cable: try deleting an interior vertex.
Accept a move only if the FULL verifier still returns FEASIBLE and the
weighted objective strictly decreases. Steps anneal 8 -> 4 -> 2 -> 1 m.

The optimizer uses the same verifier as scoring (no separate physics),
so its output is feasible by construction. Caps are then set at
optimized cost x (1 + slack), never closer, because a cap as tight as 0.26% would forbid even
legitimate alternative topologies.

Usage: python3 -m geobench.optimize INSTANCE.json REF.json OUT_REF.json
"""

from __future__ import annotations
import json
import copy
from .verify import verify
from . import geometry as G

ATTACH_TOL = 6.0  # slightly above checker tol so attached endpoints drag


def _cost(report):
    o = report["layers"].get("4_objective")
    return o["weighted_total"] if o else float("inf")


def _shift_building(layout, bid, dx, dy):
    L = copy.deepcopy(layout)
    fp = None
    for b in L["buildings"]:
        if b["id"] == bid:
            b["footprint"] = [[x + dx, y + dy] for x, y in b["footprint"]]
            fp_old = [(x - dx, y - dy) for x, y in
                      [tuple(p) for p in b["footprint"]]]
            fp = fp_old
    if fp is None:
        return L
    for n in L["networks"]:
        if n["type"] != "mv_power":
            continue
        for i in (0, len(n["geom"]) - 1):
            v = tuple(n["geom"][i])
            if G.poly_boundary_dist(v, fp) <= ATTACH_TOL:
                n["geom"][i] = [v[0] + dx, v[1] + dy]
    return L


def _simplify_cable(layout, nid, vi):
    L = copy.deepcopy(layout)
    for n in L["networks"]:
        if n["id"] == nid and len(n["geom"]) > 2 and 0 < vi < len(n["geom"]) - 1:
            del n["geom"][vi]
    return L


def optimize(inst: dict, ref: dict, steps=(8.0, 4.0, 2.0, 1.0),
             max_rounds=40, verbose=True) -> tuple[dict, float, float]:
    cur = copy.deepcopy(ref)
    r0 = verify(cur, inst)
    assert r0["verdict"] == "FEASIBLE", "optimizer needs a feasible start"
    best = _cost(r0)
    start = best
    bids = [b["id"] for b in cur["buildings"]]
    for step in steps:
        for _ in range(max_rounds):
            improved = False
            for bid in bids:
                for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step)):
                    cand = _shift_building(cur, bid, dx, dy)
                    r = verify(cand, inst)
                    if r["verdict"] == "FEASIBLE" and _cost(r) < best - 1e-6:
                        cur, best, improved = cand, _cost(r), True
            for n in list(cur["networks"]):
                if n["type"] != "mv_power":
                    continue
                for vi in range(1, max(1, len(n["geom"]) - 1)):
                    cand = _simplify_cable(cur, n["id"], vi)
                    r = verify(cand, inst)
                    if r["verdict"] == "FEASIBLE" and _cost(r) < best - 1e-6:
                        cur, best, improved = cand, _cost(r), True
            if not improved:
                break
        if verbose:
            print(f"  step {step:>4} m -> cost {best:.1f}")
    return cur, start, best


def main(inst_path, ref_path, out_path):
    inst = json.load(open(inst_path))
    ref = json.load(open(ref_path))
    out, start, best = optimize(inst, ref)
    print(f"optimized: {start:.1f} -> {best:.1f} "
          f"({100 * (start - best) / start:.1f}% reduction)")
    json.dump(out, open(out_path, "w"), indent=2)
    print("wrote", out_path)


if __name__ == "__main__":
    import sys
    main(sys.argv[1], sys.argv[2], sys.argv[3])
