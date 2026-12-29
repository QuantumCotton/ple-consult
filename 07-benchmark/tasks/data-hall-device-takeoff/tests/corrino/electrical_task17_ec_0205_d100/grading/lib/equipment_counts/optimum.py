"""The purchase: which legal assembly each (mark, condition) pair takes, what
the job therefore needs, and what that costs at the price list's quantity bands.

    minimise   sum over (item, band) of  rate[i,b] * y[i,b]
    such that  every pair takes exactly one LEGAL assembly
               y sums to the REQUIRED quantity of the item
               exactly one band per item, and the quantity must LIE IN it

``count[p]`` is a CONSTANT the sampler computed. **This module counts nothing;
it chooses.** The band constraints are the linearisation of a concave staircase
price and they are the GLOBAL COUPLING: without
them every pair takes its own cheapest legal assembly independently and the
optimum is a per-item corner.

**Cartons and spare stock are CONSTRAINTS, not objective terms**: putting a packing problem
next to an estimating problem makes the objective measure the packing. This module
minimises the required quantity at the band rate that quantity earns. The
carton plan and the spare stock are computed afterwards, deterministically, and
are graded by E-18 and E-19 rather than priced.

Three bounds, every one a valid floor, and ``pick_bound`` applies the
rule: **ship the tightest bound that is a valid
floor and is NOT attained by the gold**, checked rather than assumed.

``B1`` the full LP relaxation -- fractional assembly AND fractional band. With
       the band variables relaxed the LP prices nearly every unit at the 100+
       rate however few units the job needs, so B1 is loose by roughly the band
       spread. Unattainable.
``B2`` LP with INTEGER BANDS and fractional assembly. Strictly below the gold
       exactly where a pair straddles a band threshold: a fractional share of
       one assembly can tip a shared item over a break that no integral choice
       reaches cheaply. It is the one the family is
       designed around.
``B3`` the frozen MILP dual bound: branching forces fractional edges to 0/1, which can only raise each
       open subproblem's optimum, so the minimum over open nodes is a valid
       floor at any time limit. A timeout costs tightness, never validity.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from . import criteria as C
from . import materials as M

#: A quantity no item can exceed, used as the last band's big-M.
BIG_Q = 1.0e5


def _model(truth: dict) -> dict:
    pairs = truth["pairs"]
    cat = {c["id"]: c for c in truth["catalogue"]}
    items = [c["id"] for c in truth["catalogue"]]
    ni = len(items)
    nb = len(cat[items[0]]["breaks"]) if ni else 0

    cols: list[tuple[int, int]] = []          # (pair index, assembly index)
    for pi, p in enumerate(pairs):
        for ai in range(len(p["assemblies"])):
            cols.append((pi, ai))
    nx = len(cols)
    if not nx or not ni:
        raise RuntimeError("no pairs or no catalogue items to price")

    # variable layout: x | Q | y | z
    o_x, o_Q = 0, nx
    o_y, o_z = nx + ni, nx + ni + ni * nb
    n_var = nx + ni + 2 * ni * nb

    obj = np.zeros(n_var)
    for k, t in enumerate(items):
        for b in range(nb):
            obj[o_y + k * nb + b] = cat[t]["rates"][b]

    rows: list[np.ndarray] = []
    lo: list[float] = []
    hi: list[float] = []

    def add(row, l, h):
        rows.append(row), lo.append(l), hi.append(h)

    # (A) one assembly per pair
    for pi in range(len(pairs)):
        r = np.zeros(n_var)
        for j, (p, _a) in enumerate(cols):
            if p == pi:
                r[o_x + j] = 1.0
        add(r, 1.0, 1.0)

    # (B) the required quantity of each item:  Q[i] = sum count*use*x
    for k, t in enumerate(items):
        r = np.zeros(n_var)
        r[o_Q + k] = 1.0
        for j, (pi, ai) in enumerate(cols):
            mult = pairs[pi]["assemblies"][ai].get(t, 0)
            if mult:
                r[o_x + j] = -float(pairs[pi]["count"] * mult)
        add(r, 0.0, 0.0)

    # (C) the quantity is priced in exactly the band it lies in
    for k in range(ni):
        r = np.zeros(n_var)
        for b in range(nb):
            r[o_y + k * nb + b] = 1.0
        r[o_Q + k] = -1.0
        add(r, 0.0, 0.0)

    # (D) one band per item
    for k in range(ni):
        r = np.zeros(n_var)
        for b in range(nb):
            r[o_z + k * nb + b] = 1.0
        add(r, 1.0, 1.0)

    # (E)/(F) the band must be EARNED and not exceeded. `breaks` is per ITEM,
    # because a real distributor's schedule breaks at carton multiples of the
    # item and not at one global ladder -- see `sampler._price_breaks`.
    for k, t in enumerate(items):
        brk = cat[t]["breaks"]
        for b in range(nb):
            # The FIRST band's threshold is 0 inside the model and 1 on the
            # printed price list. An item that no chosen assembly uses has a
            # required quantity of ZERO, and `sum_b z = 1` with a threshold of
            # 1 would then force every catalogue item to be used at least once
            # -- which would make an instance infeasible or report a gold DEARER than
            # the corner optimum. A price
            # list says "1-24" because you cannot buy nought of something; a
            # covering model has to be allowed to buy nought.
            thr = 0.0 if b == 0 else float(brk[b])
            ub = float(brk[b + 1] - 1) if b + 1 < nb else BIG_Q
            r = np.zeros(n_var)
            r[o_y + k * nb + b] = 1.0
            r[o_z + k * nb + b] = -thr
            add(r, 0.0, np.inf)
            r = np.zeros(n_var)
            r[o_y + k * nb + b] = 1.0
            r[o_z + k * nb + b] = -ub
            add(r, -np.inf, 0.0)

    lb = np.zeros(n_var)
    ub = np.full(n_var, np.inf)
    ub[o_x:o_x + nx] = 1.0
    ub[o_z:] = 1.0

    A = np.vstack(rows)
    return {"A": A, "lo": np.array(lo), "hi": np.array(hi), "obj": obj,
            "lb": lb, "ub": ub, "cols": cols, "items": items, "nb": nb,
            "cat": cat, "o_x": o_x, "o_Q": o_Q, "o_y": o_y, "o_z": o_z,
            "n_var": n_var, "n_rows": int(A.shape[0])}


def _integrality(m: dict, x: bool, z: bool) -> np.ndarray:
    v = np.zeros(m["n_var"])
    if x:
        v[m["o_x"]:m["o_x"] + len(m["cols"])] = 1
    if z:
        v[m["o_z"]:] = 1
    return v


def _run(m: dict, integrality, time_limit: float, gap: float = 1e-9):
    return milp(c=m["obj"],
                constraints=[LinearConstraint(m["A"], m["lo"], m["hi"])],
                integrality=integrality,
                bounds=Bounds(m["lb"], m["ub"]),
                options={"time_limit": time_limit, "mip_rel_gap": gap})


# ------------------------------------------------------------------ the gold

def purchase(required: float, cart: int, spare: float) -> int:
    """E-18 and E-19 together: the smallest whole number of cartons that covers
    the requirement plus the owner's spare stock. The OPR says to round spare
    stock UP to the next whole carton, so there is exactly one answer -- which
    is why E-18 and E-19 have no tolerance and no legitimate disagreement."""
    if required <= 0:
        return 0
    need = required * (1.0 + spare)
    return int(math.ceil(need / cart - 1e-9)) * int(cart)


def price_of(truth: dict, required: dict[str, float]) -> dict:
    """What a set of REQUIRED quantities costs at the shipped price list.

    The one definition of the basket cost in the family: the sampler's gold,
    the grader's recomputation of a candidate, and every exploit all go through
    here, so no two of them can disagree about what a bill is worth.
    """
    cat = {c["id"]: c for c in truth["catalogue"]}
    spare = float(truth["spare_fraction"])
    lines: dict[str, dict] = {}
    cost = 0.0
    for it, req in sorted(required.items()):
        c = cat.get(it)
        if c is None or req <= 0:
            continue
        b = band_of(c["breaks"], req)
        rate = float(c["rates"][b])
        buy = purchase(req, int(c["carton"]), spare)
        lines[it] = {"required": int(round(req)), "band": b,
                     "band_label": label_of(c["breaks"], b), "rate": rate,
                     "extended": round(req * rate, 2),
                     "carton": int(c["carton"]), "purchased": buy,
                     "spare_units": int(buy - round(req))}
        cost += req * rate
    return {"lines": lines, "cost": round(cost, 2)}


def band_of(breaks, qty: float) -> int:
    b = 0
    for k, thr in enumerate(breaks):
        if qty >= thr - 1e-9:
            b = k
    return b


def label_of(breaks, k: int) -> str:
    lo = breaks[k]
    return f"{lo}-{breaks[k + 1] - 1}" if k + 1 < len(breaks) else f"{lo}+"


def required_for(truth: dict, choice: dict[str, int]) -> dict[str, float]:
    out: dict[str, float] = {}
    for p in truth["pairs"]:
        a = p["assemblies"][int(choice[M.key(p["mark"], p["condition"])])]
        for it, mult in a.items():
            out[it] = out.get(it, 0.0) + p["count"] * mult
    return out


def _choice_from_x(truth: dict, m: dict, xvec) -> dict[str, int]:
    choice: dict[str, int] = {}
    for pi, p in enumerate(truth["pairs"]):
        best, bv = 0, -1.0
        for j, (q, a) in enumerate(m["cols"]):
            if q == pi and xvec[m["o_x"] + j] > bv:
                best, bv = a, xvec[m["o_x"] + j]
        choice[M.key(p["mark"], p["condition"])] = int(best)
    return choice


def isolated_cheapest(truth: dict) -> dict[str, int]:
    """Each pair's own cheapest legal assembly at the 1-band rate, ignoring
    everybody else. The corner optimum the coupling is supposed to beat, and
    the baseline `pairs_off_isolated_cheapest` is measured against."""
    cat = {c["id"]: c for c in truth["catalogue"]}
    out: dict[str, int] = {}
    for p in truth["pairs"]:
        costs = [sum(cat[i]["rates"][0] * n for i, n in a.items())
                 for a in p["assemblies"]]
        out[M.key(p["mark"], p["condition"])] = int(np.argmin(costs))
    return out


# ----------------------------------------------------------------- the solve

def solve(truth: dict, time_limit: float = 600.0) -> dict:
    m = _model(truth)
    out: dict[str, Any] = {
        "n_pairs": len(truth["pairs"]), "n_cols": len(m["cols"]),
        "n_items": len(m["items"]), "n_vars": m["n_var"], "n_rows": m["n_rows"],
    }

    r1 = _run(m, _integrality(m, False, False), time_limit)
    if not r1.success:
        raise RuntimeError(f"B1 LP relaxation failed: {r1.message}")
    out["B1_lp"] = float(r1.fun)

    r2 = _run(m, _integrality(m, False, True), time_limit)
    out["B2_bands"] = float(r2.fun) if r2.success else None

    r3 = _run(m, _integrality(m, True, True), time_limit)
    if r3.x is None:
        raise RuntimeError(f"the MILP found no feasible assembly: {r3.message}")
    out["B3_dual"] = float(getattr(r3, "mip_dual_bound", r3.fun) or r3.fun)
    out["milp_status"] = str(r3.message)
    out["milp_objective"] = float(r3.fun)

    choice = _choice_from_x(truth, m, r3.x)
    req = required_for(truth, choice)
    priced = price_of(truth, req)
    out["choice"] = choice
    out["required"] = {k: int(round(v)) for k, v in req.items()}
    out["lines"] = priced["lines"]
    out["gold_cost"] = priced["cost"]

    # DID THE COUPLING BIND? Answered by
    # measurement rather than by claim: how many pairs took something other
    # than their own cheapest legal assembly, and what the corner optimum costs.
    iso = isolated_cheapest(truth)
    out["pairs_off_isolated_cheapest"] = sum(
        1 for k in choice if choice[k] != iso[k])
    corner = price_of(truth, required_for(truth, iso))
    out["corner_cost"] = corner["cost"]
    out["coupling_gain"] = round(corner["cost"] - priced["cost"], 2)
    out["band_census"] = {}
    for v in priced["lines"].values():
        out["band_census"][v["band_label"]] = \
            out["band_census"].get(v["band_label"], 0) + 1
    out["purchase_total_units"] = sum(v["purchased"] for v in priced["lines"].values())
    out.update(pick_bound(out))
    return out


def pick_bound(out: dict) -> dict:
    """The bound rule, applied and CHECKED rather than
    assumed: ship the TIGHTEST bound that is a valid floor and is NOT attained
    by the gold. "Not attained" means `gold_cost > bound * (1 + 1e-9)`."""
    gold = float(out["gold_cost"])
    cands = [(k, out.get(k)) for k in ("B3_dual", "B2_bands", "B1_lp")]
    cands = [(k, float(v)) for k, v in cands if v is not None and v > 0]
    cands.sort(key=lambda kv: -kv[1])              # tightest (largest) first
    ratios = {k: round(gold / v, 6) for k, v in cands}

    # A bound counts as ATTAINED unless the gold clears it by a MATERIAL
    # margin. A bound $0.10 below a $17,144 gold is
    # a separation of six parts per million, which is HiGHS's own tolerance
    # and not a fact about the problem; shipping it would hand the gold
    # O = 1.0000 and call a rounding difference an optimality gap. The
    # margin is the one E-21 already uses for the same reason: the greater of
    # $1.00 and 0.1 %.
    def material(v: float) -> bool:
        return gold - v > max(C.TOL_TOTAL_USD, C.TOL_TOTAL_FRAC * gold)

    attained = [k for k, v in cands if not material(v)]
    for k, v in cands:
        if material(v):
            return {"bound": v, "bound_kind": k, "bound_ratio": round(gold / v, 6),
                    "bound_ratios": ratios, "bound_attained": attained}
    # Every bound is attained: the gold IS the optimum and O saturates at 1.
    # Say so rather than manufacturing headroom.
    k, v = cands[-1]
    return {"bound": v, "bound_kind": k, "bound_ratio": round(gold / v, 6),
            "bound_ratios": ratios, "bound_attained": attained, "saturated": True}
