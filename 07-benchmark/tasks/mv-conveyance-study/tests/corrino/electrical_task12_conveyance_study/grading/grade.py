"""grade(submission.zip, split) -> metrics  (tiered score), conveyance_study v1

  per graded item (circuit):  P parseable; p = families passed / applicable families; G = P * all hard; A = P * all
  O = min(1, LB_item / C_item): C_item = total project cost of the recommended design recomputed from its geometry with
      the true unit data (model.takeoff / price_takeoff / rollup); LB_item = certified relaxation (data/lower_bounds.json),
      only when G = 1; forfeited (0) when a hard requirement binding the item is missing from the register
  score = 0.20 p^2 + 0.50 G O + 0.30 A O ;  task score = mean over the split's items
  (a fully compliant package keeps less credit without a competitive cost, and a perfect package scores min(1, LB/C))
"""
from __future__ import annotations

import json
from pathlib import Path

from . import evaluate as ev
from . import model as m
from . import parse as ps
from . import register as rg

DATA = Path(__file__).resolve().parent / "data"


def _json(name):
    try:
        return json.loads((DATA / name).read_text())
    except Exception:  # noqa: BLE001
        return None


def grade(zip_path: str, split: str = "heldout") -> dict:
    p = m.P()
    items = p["DEV_ITEMS"] if split == "dev" else p["HELDOUT_ITEMS"]
    out = {"combined_score": 0.0, "parse_ok": False, "split": split, "exec_status": "ok", "items": items}
    parsed = ps.parse(zip_path)
    out["parse_errors"] = parsed.get("errors", [])[:5]
    if not parsed.get("designs") and not parsed.get("rows"):
        return out
    out["parse_ok"] = bool(parsed["parse_ok"])
    designs = parsed.get("designs") or {}
    ev.annotate_shares(designs)
    rows = parsed.get("rows") or {}
    reg = rg.score(rows.get("Register"))
    lbs = _json("lower_bounds.json") or {}
    cal = _json("calibration.json")
    def run_all():
        res = {}
        for it in p["ITEMS"]:
            try:
                res[it] = ev.evaluate_item(it, parsed, designs)
            except Exception as e:  # noqa: BLE001 - a hostile design must not crash the item
                res[it] = {"P": 0, "families": {f: False for f in ev.applicable(it)}, "notes": {"error": type(e).__name__}, "priced": None}
        return res
    results = run_all()
    # shared ductbanks / manholes are allocated only among items whose own hard families pass (no phantom partners)
    valid = {it for it, r in results.items() if r.get("P") and all(r["families"].get(f) for f in ev.applicable(it) if f in ev.HARD)}
    shared = any((s.get("_k") or 1) > 1 for d in designs.values() for s in (d.get("segments") or []) + (d.get("structures") or []))
    if shared:
        ev.annotate_shares(designs, valid)
        results = run_all()
    # bond rate from the canonical subtotals of all recommended designs present
    subtotal = sum(r["priced"]["direct"] * m.premarkup_factor() for r in results.values() if r.get("priced"))
    bond = m.bond_rate_for(subtotal)
    per_item, scores = {}, []
    fam_pass, fam_n = {}, {}
    for it in items:
        r = results[it]
        fams, P_ = r["families"], r["P"]
        app = ev.applicable(it)
        pfrac = (sum(1 for f in app if fams.get(f)) / len(app)) if P_ else 0.0
        hard = [f for f in app if f in ev.HARD]
        G = int(bool(P_) and all(fams.get(f) for f in hard))
        A = int(bool(P_) and all(fams.get(f) for f in app))
        cost = None
        if G and r.get("priced"):
            d = designs[it]
            cost = m.rollup(r["priced"]["direct"], bond, m.pl_length(m.route_points(d["segments"])))["tpc"]
        lb = (lbs.get(it) or {}).get("tpc")
        O_raw = min(1.0, lb / cost) if (G and cost and lb) else 0.0
        missing = reg["missing_by_item"].get(it, [])
        O = 0.0 if missing else O_raw
        s = 0.20 * pfrac ** 2 + 0.50 * G * O + 0.30 * A * O     
        scores.append(s)
        for f in app:
            fam_pass[f] = fam_pass.get(f, 0) + int(bool(fams.get(f)))
            fam_n[f] = fam_n.get(f, 0) + 1
        per_item[it] = {"score": round(s, 6), "P": P_, "p": round(pfrac, 4), "G": G, "A": A, "O_raw": round(O_raw, 4),
                        "O": round(O, 4), "cost_usd": round(cost, 2) if cost else None, "lower_bound_usd": lb,
                        "failed": [f for f in app if not fams.get(f)], "register_missing": missing,
                        "notes": {k: str(v)[:200] for k, v in (r.get("notes") or {}).items()}}
    n = len(items)
    mean_O = sum(v["O_raw"] for v in per_item.values()) / n if n else 0.0
    O_prime = None
    if cal and cal.get("O_max", 0) > cal.get("O_base", 0):
        O_prime = max(0.0, min(1.0, (mean_O - cal["O_base"]) / (cal["O_max"] - cal["O_base"]))) ** cal.get("gamma", 2.0)
    out.update({
        "combined_score": sum(scores) / n if n else 0.0,
        "mean_p": sum(v["p"] for v in per_item.values()) / n if n else 0.0,
        "hard_pass_rate": sum(v["G"] for v in per_item.values()) / n if n else 0.0,
        "full_compliance_rate": sum(v["A"] for v in per_item.values()) / n if n else 0.0,
        "objective_raw": mean_O, "objective_calibrated": O_prime,
        "mean_objective": sum(v["O"] for v in per_item.values()) / n if n else 0.0,
        "register_recall_hard": reg["recall_hard"], "register_missing_hard": reg["missing_hard"],
        "register_wrong_rows": reg["wrong_rows"], "register_wrong_row_kinds": reg["wrong_row_kinds"],
        "register_rows_filed": reg["rows_filed"],
        "findings_found": ev.findings_found(rows.get("Findings")),
        "families_satisfied": {f: fam_pass[f] / fam_n[f] for f in fam_pass},
        "families_registered": reg["matched"],
        "bond_rate": bond,
        "per_item": per_item,
    })
    return out
