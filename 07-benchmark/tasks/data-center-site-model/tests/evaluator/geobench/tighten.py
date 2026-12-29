"""Auto-tightener: collapse constraint slack to a target margin.

For each metric parameter with a known monotone hardness direction,
binary-search the value at which the reference solution sits exactly on
the feasibility boundary, then back off by a small target slack. The
resulting bundle admits the reference but (empirically) almost nothing
else -- the near-measure-zero regime.

Monotone directions (harder ->):
  setback_uniform.theta_m        up
  fire_separation.theta_m        up
  retention_sizing.kappa         up
  coverage_max.rho               down
  road_access_connected.theta_m  down
  noise_at_receptor.limit_db     down

Usage:
  python3 -m geobench.tighten INSTANCE.json REFERENCE.json OUT.json \
      [--slack-m 1.0] [--slack-db 0.5] [--slack-ratio 0.005]
"""

from __future__ import annotations
import json
import copy
from .schemas import Layout, Instance
from .constraints import run_constraint, REGISTRY, render_nl

# (template, param, direction, kind) kind in {m, db, ratio}
TIGHTENABLE = [
    ("setback_uniform", "theta_m", "up", "m"),
    ("fire_separation", "theta_m", "up", "m"),
    ("retention_sizing", "kappa", "up", "ratio"),
    ("coverage_max", "rho", "down", "ratio"),
    ("road_access_connected", "theta_m", "down", "m"),
    ("noise_at_receptor", "limit_db", "down", "db"),
    ("objective_cap", "cap", "down", "m"),
]
BOUNDS = {"theta_m": (0.5, 120.0), "kappa": (0.01, 0.9),
          "rho": (0.01, 0.95), "limit_db": (20.0, 90.0),
          "cap": (10.0, 5000.0)}


def _passes(tpl, layout, inst, params):
    return not run_constraint(tpl, layout, inst, params)


def boundary_value(tpl, param, direction, layout, inst, base_params,
                   iters=45):
    """Binary search the boundary parameter value for the reference."""
    lo, hi = BOUNDS[param]
    p = dict(base_params)

    def ok(v):
        p[param] = v
        return _passes(tpl, layout, inst, p)

    if direction == "up":  # passes for v <= boundary
        if not ok(lo):
            return None
        a, b = lo, hi
        if ok(b):
            return b
        for _ in range(iters):
            m = (a + b) / 2
            if ok(m):
                a = m
            else:
                b = m
        return a
    else:  # passes for v >= boundary
        if not ok(hi):
            return None
        a, b = lo, hi
        if ok(a):
            return a
        for _ in range(iters):
            m = (a + b) / 2
            if ok(m):
                b = m
            else:
                a = m
        return b


def tighten(inst_d: dict, ref_d: dict, slack_m=1.0, slack_db=0.5,
            slack_ratio=0.005) -> tuple[dict, list]:
    inst_obj = Instance.from_dict(inst_d)
    layout = Layout.from_dict(ref_d)
    out = copy.deepcopy(inst_d)
    slack = {"m": slack_m, "db": slack_db, "ratio": slack_ratio}
    log = []
    for c in out["constraints"]:
        for tpl, param, direction, kind in TIGHTENABLE:
            if c["template"] != tpl or param not in c["params"]:
                continue
            bnd = boundary_value(tpl, param, direction, layout, inst_obj,
                                 c["params"])
            if bnd is None:
                log.append((c["id"], param, "SKIP: reference fails at "
                                            "loosest bound"))
                continue
            old = c["params"][param]
            nd = 3 if kind == "ratio" else 2
            new = round(bnd - slack[kind], nd) if direction == "up" \
                else round(bnd + slack[kind], nd)
            c["params"][param] = new
            c["nl"] = render_nl(tpl, c["params"], 0)
            log.append((c["id"], param,
                        f"{old} -> {new} (boundary {round(bnd, nd)}, "
                        f"slack {slack[kind]}{'' if kind=='ratio' else kind})"))
    return out, log


def main(inst_path, ref_path, out_path, slack_m=1.0, slack_db=0.5,
         slack_ratio=0.005):
    with open(inst_path) as f:
        inst_d = json.load(f)
    with open(ref_path) as f:
        ref_d = json.load(f)
    tightened, log = tighten(inst_d, ref_d, slack_m, slack_db, slack_ratio)
    for entry in log:
        print(" ", *entry)
    # existence screen: reference must remain feasible under tightened bundle
    from .verify import verify
    verdict = verify(ref_d, tightened)["verdict"]
    print("existence screen:", verdict)
    assert verdict == "FEASIBLE", "tightened bundle rejects its own reference"
    with open(out_path, "w") as f:
        json.dump(tightened, f, indent=2)
    print("wrote", out_path)


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    kw = {}
    if "--slack-m" in args:
        kw["slack_m"] = float(args[args.index("--slack-m") + 1])
    if "--slack-db" in args:
        kw["slack_db"] = float(args[args.index("--slack-db") + 1])
    if "--slack-ratio" in args:
        kw["slack_ratio"] = float(args[args.index("--slack-ratio") + 1])
    main(args[0], args[1], args[2], **kw)
