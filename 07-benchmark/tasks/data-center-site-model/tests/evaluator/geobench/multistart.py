"""Multi-start optimization + re-baselining.

Single-start descent certifies only the incumbent's basin. This module:
  1. generates DIVERSE feasible starts (random placement is hopeless --
     measured 0/300 geometrically valid -- so starts are structured):
       - perturb-and-repair: large jumps (swap two buildings, relocate
         one to a random clear area, mirror across the parcel's x-mid),
         then a greedy repair loop driven by L2 verifier margins;
       - topology moves target discrete decisions (which building
         screens, which pocket holds which hall) that gradient descent
         cannot cross.
  2. runs the local optimizer from every start that repairs to
     FEASIBLE, plus a simulated-annealing pass as an independent second
     opinion.
  3. reports basin statistics and applies the re-baselining policy:
     adopt best-found as the new reference only if it beats the
     incumbent by >3% (below that, churn isn't worth re-auditing).

Usage: python3 -m geobench.multistart INSTANCE.json REF.json OUT_DIR
"""

from __future__ import annotations
import json
import copy
import math
import random
from .verify import verify
from .optimize import optimize, _shift_building, _cost

ADOPT_THRESHOLD = 0.03  # re-baseline only for >3% improvement


def _bbox(fp):
    xs = [p[0] for p in fp]
    ys = [p[1] for p in fp]
    return min(xs), min(ys), max(xs), max(ys)


def _move_to(layout, bid, nx, ny):
    L = copy.deepcopy(layout)
    for b in L["buildings"]:
        if b["id"] == bid:
            x0, y0, _, _ = _bbox(b["footprint"])
            dx, dy = nx - x0, ny - y0
            return _shift_building(layout, bid, dx, dy)
    return L


def _repair(layout, inst, rng, max_iters=60):
    """Greedy repair: read L2 diagnostics, nudge named offenders."""
    cur = copy.deepcopy(layout)
    for _ in range(max_iters):
        r = verify(cur, inst)
        if r["verdict"] == "FEASIBLE":
            return cur
        offenders = set()
        for layer in ("2_geometry",):
            for e in r["layers"].get(layer, {}).get("errors", []):
                for b in cur["buildings"]:
                    if b["id"] in e["detail"]:
                        offenders.add(b["id"])
        l3 = r["layers"].get("3_constraints", {})
        for c in l3.get("per_constraint", []):
            for v in c.get("violations", []):
                for b in cur["buildings"]:
                    if b["id"] in v["item"]:
                        offenders.add(b["id"])
        if not offenders:
            return None
        bid = rng.choice(sorted(offenders))
        step = rng.choice([4, 8, 12])
        dx, dy = rng.choice([(step, 0), (-step, 0), (0, step), (0, -step)])
        cand = _shift_building(cur, bid, dx, dy)
        # accept repair move if it reduces total violation count
        def n_viol(rep):
            n = len(rep["layers"].get("2_geometry", {}).get("errors", []))
            for c in rep["layers"].get("3_constraints",
                                       {}).get("per_constraint", []):
                n += len(c.get("violations", []))
            return n + (0 if rep["verdict"] != "SCHEMA_INVALID" else 99)
        if n_viol(verify(cand, inst)) <= n_viol(r):
            cur = cand
    return None


def gen_starts(inst, ref, n=8, seed=13):
    """Structured start candidates (pre-repair)."""
    rng = random.Random(seed)
    parcel = inst["site"]["parcel"]
    xmid = (min(p[0] for p in parcel) + max(p[0] for p in parcel)) / 2
    movable = [b["id"] for b in ref["buildings"]
               if not b["id"].startswith("EX_")]
    out = []
    # mirror across x-mid
    m = copy.deepcopy(ref)
    for b in m["buildings"]:
        if not b["id"].startswith("EX_"):
            b["footprint"] = [[2 * xmid - x, y] for x, y in b["footprint"]]
            b["footprint"].reverse()
    for nnet in m["networks"]:
        nnet["geom"] = [[2 * xmid - x, y] for x, y in nnet["geom"]]
    out.append(("mirror_x", m))
    # pairwise swaps of same-ish-size buildings (topology moves)
    for _ in range(max(2, n // 2)):
        a, b = rng.sample(movable, 2)
        L = copy.deepcopy(ref)
        fa = next(x for x in L["buildings"] if x["id"] == a)["footprint"]
        fb = next(x for x in L["buildings"] if x["id"] == b)["footprint"]
        ax, ay, _, _ = _bbox(fa)
        bx, by, _, _ = _bbox(fb)
        L = _move_to(L, a, bx, by)
        L = _move_to(L, b, ax, ay)
        out.append((f"swap_{a}_{b}", L))
    # random relocations of one building
    x0 = min(p[0] for p in parcel) + 20
    x1 = max(p[0] for p in parcel) - 60
    y0 = min(p[1] for p in parcel) + 20
    y1 = max(p[1] for p in parcel) - 60
    for _ in range(max(2, n // 2)):
        bid = rng.choice(movable)
        L = _move_to(ref, bid, rng.uniform(x0, x1), rng.uniform(y0, y1))
        out.append((f"relocate_{bid}", L))
    return out[:n]


def anneal(inst, ref, iters=250, t0=25.0, seed=7):
    """Simulated annealing over the same move set; second opinion."""
    rng = random.Random(seed)
    cur = copy.deepcopy(ref)
    cur_cost = _cost(verify(cur, inst))
    best, best_cost = copy.deepcopy(cur), cur_cost
    bids = [b["id"] for b in cur["buildings"]
            if not b["id"].startswith("EX_")]
    for i in range(iters):
        T = t0 * (1 - i / iters) + 0.5
        bid = rng.choice(bids)
        step = rng.choice([2, 4, 8])
        dx, dy = rng.choice([(step, 0), (-step, 0), (0, step), (0, -step)])
        cand = _shift_building(cur, bid, dx, dy)
        r = verify(cand, inst)
        if r["verdict"] != "FEASIBLE":
            continue
        c = _cost(r)
        if c < cur_cost or rng.random() < math.exp((cur_cost - c) / T):
            cur, cur_cost = cand, c
            if c < best_cost:
                best, best_cost = copy.deepcopy(cand), c
    return best, best_cost


def multistart(inst: dict, ref: dict, n_starts=8, seed=13,
               opt_steps=(6.0, 3.0), opt_rounds=6, sa_iters=200):
    rng = random.Random(seed)
    incumbent_cost = _cost(verify(ref, inst))
    basins = [{"start": "incumbent", "cost": incumbent_cost}]
    best, best_cost = ref, incumbent_cost
    for name, cand in gen_starts(inst, ref, n=n_starts, seed=seed):
        feas = cand if verify(cand, inst)["verdict"] == "FEASIBLE" \
            else _repair(cand, inst, rng)
        if feas is None:
            basins.append({"start": name, "cost": None})
            continue
        opt, _, c = optimize(inst, feas, steps=opt_steps,
                             max_rounds=opt_rounds, verbose=False)
        basins.append({"start": name, "cost": round(c, 1)})
        if c < best_cost - 1e-6:
            best, best_cost = opt, c
    sa_best, sa_cost = anneal(inst, ref, iters=sa_iters, seed=seed + 1)
    basins.append({"start": "sa", "cost": round(sa_cost, 1)})
    if sa_cost < best_cost - 1e-6:
        best, best_cost = sa_best, sa_cost
    reached = [b["cost"] for b in basins if b["cost"] is not None]
    stats = {
        "incumbent_cost": round(incumbent_cost, 1),
        "best_cost": round(best_cost, 1),
        "improvement_pct": round(100 * (incumbent_cost - best_cost)
                                 / incumbent_cost, 2),
        "n_starts": len(basins) - 2,
        "n_feasible_basins": len(reached),
        "median_cost": round(sorted(reached)[len(reached) // 2], 1),
        "basins": basins,
        "adopt": (incumbent_cost - best_cost) / incumbent_cost
        > ADOPT_THRESHOLD,
    }
    return best, stats


def main(inst_path, ref_path, out_dir):
    import os
    inst = json.load(open(inst_path))
    ref = json.load(open(ref_path))
    best, stats = multistart(inst, ref)
    iid = inst["id"]
    os.makedirs(out_dir, exist_ok=True)
    json.dump(stats, open(os.path.join(out_dir, f"{iid}_basins.json"), "w"),
              indent=2)
    print(json.dumps({k: v for k, v in stats.items() if k != "basins"},
                     indent=2))
    if stats["adopt"]:
        json.dump(best, open(os.path.join(out_dir,
                                          f"{iid}_new_reference.json"), "w"),
                  indent=2)
        print("ADOPT: wrote improved reference")


if __name__ == "__main__":
    import sys
    main(sys.argv[1], sys.argv[2], sys.argv[3])
