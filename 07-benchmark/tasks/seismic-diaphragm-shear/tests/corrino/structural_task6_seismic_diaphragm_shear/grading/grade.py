"""grade(submission_zip, split) -> metrics.

    score_item = 0.40 p^2 + 0.40 G O + 0.20 A O

p  = engineered families / N, where a family is ENGINEERED on an item when it is satisfied on that
     item AND every hard requirement that governs it appears in the solver's constraint register.
G  = the item is parseable and every HARD family is engineered.
A  = the item is parseable and every family is engineered.
O  = clip(C_bound / C_design, 0, 1) on the installed cost of the lateral scope, paid only when
     G = 1 on the item and the design is hard-feasible on EVERY scenario (the certified bound
     bounds fully feasible designs, so a design that is feasible on only part of the split may not
     be credited against it).

Every exit path writes a numeric score and a machine-readable status, and the entrypoint
exits 0.
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

from . import analysis as A
from . import checks as CK
from . import cost as C
from . import register as REG
from . import submission as SUB

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

HARD = ["G1_SFRS_PERMITTED", "G2_SFRS_COEFFS", "G3_SEISMIC_BASIS", "G4_ASBUILT_PIERS",
        "G5_DECK_ZONES", "G6_CHORDS_PRESENT", "G7_COLLECTORS_AT_OPENINGS", "G8_OPENING_FRAMING",
        "G9_CONNECTOR_FAMILY", "G10_SUBDIAPHRAGM", "G12_CAPITAL_CAP", "G15_ERECTION_BRACING",
        "F1_DECK_SHEAR", "F2_COLLECTOR", "F3_CHORD", "F4_WALL_PIER", "F5_JOINT_CONNECTOR",
        "F6_WALL_ANCHORAGE", "F7_BASE_ANCHOR", "F9_DIAPHRAGM_DEFLECTION", "D4_PARAPET_TRANSFER"]
SOFT = ["G11_ANCHOR_SPACING", "G13_DXF", "G14_XLSX", "F8_DRIFT", "F10_TORSION_AMPLIFICATION",
        "D1_CALC_AGREEMENT", "D2_WALL_FORCES", "D3_UNIT_SHEAR", "D5_ASD_LRFD", "D6_CONFLICTS",
        "D7_GOVERNING", "D8_COST_AGREEMENT", "D9_REGISTER_QUALITY"]
FAMILIES = HARD + SOFT
# families whose verdict depends on the scenario; the rest are properties of the design
PER_ITEM = {"F1_DECK_SHEAR", "F2_COLLECTOR", "F3_CHORD", "F4_WALL_PIER", "F5_JOINT_CONNECTOR",
            "F6_WALL_ANCHORAGE", "F7_BASE_ANCHOR", "F8_DRIFT", "F9_DIAPHRAGM_DEFLECTION",
            "F10_TORSION_AMPLIFICATION"}


def _load(name):
    return json.loads((DATA / name).read_text())


def _deliverable_families(truth, sub):
    """G13/G14: the deliverable is in the format the criteria ask for."""
    f = {}
    import re as _re
    def _n(x):
        return _re.sub(r"[^A-Z0-9]+", " ", str(x).upper()).strip()
    missing = {s for s in SUB.REQUIRED_SHEETS if _n(s) not in {_n(x) for x in sub.sheets}}
    f["G14_XLSX"] = [] if not missing else [f"calculation workbook has no {s} sheet"
                                            for s in sorted(missing)]
    bad = []
    missing_l = {l for l in SUB.REQUIRED_LAYERS if _n(l) not in {_n(x) for x in sub.dxf_layers}}
    if missing_l:
        bad += [f"drawing has no {l} layer" for l in sorted(missing_l)]
    txt = " ".join(t for _, t in sub.dxf_texts).upper()
    for need in ("REV", "W_PX", "F_X"):
        if need.replace("_", "") not in txt.replace("_", "").replace(" ", ""):
            bad.append(f"drawing carries no {need} annotation")
    for d in ("E-W", "N-S"):
        if d not in txt and d.replace("-", "") not in txt.replace("-", ""):
            bad.append(f"drawing has no {d} loading direction plan")
    f["G13_DXF"] = bad
    return f


def grade(zip_path: str, split: str = "heldout") -> dict:
    truth = _load("truth.json")
    rmap = _load("register_map.json")
    bound = _load("bound.json")
    items = truth["splits"][split]
    metrics = {"split": split, "items": items, "exec_status": "ok", "status": "ok",
               "families": FAMILIES, "hard_families": HARD}

    sub = SUB.load(zip_path)
    if not sub.parse_ok:
        metrics.update({"combined_score": 0.0, "parse_ok": False, "parse_errors": sub.errors[:8],
                        "mean_p": 0.0, "hard_pass_rate": 0.0, "mean_objective": 0.0,
                        "per_item": {i: 0.0 for i in items}})
        return metrics
    errs = SUB.normalise_design(sub, truth)
    if errs:
        metrics.update({"combined_score": 0.0, "parse_ok": False, "parse_errors": errs[:8],
                        "mean_p": 0.0, "hard_pass_rate": 0.0, "mean_objective": 0.0,
                        "per_item": {i: 0.0 for i in items}})
        return metrics
    metrics["parse_ok"] = True
    design = sub.design

    matched, rmetrics = REG.score(rmap, sub.register_rows)
    metrics["register"] = {k: v for k, v in rmetrics.items() if k not in ("matched",)}
    unreg = REG.unregistered_families(rmap, matched)

    ana = A.analyse(truth, design)
    costs = C.breakdown(truth, design)
    caps = CK.design_capacities(truth, design)

    fam_static = CK.geometric(truth, design, costs)
    fam_static.update(_deliverable_families(truth, sub))
    fam_static.update(CK.basis_families(truth, design, ana, items, costs))
    # The precision term counts rows that should NOT have been filed - a superseded report,
    # another building, another load case - and never penalises extra correct rows.
    fam_static["D9_REGISTER_QUALITY"] = (
        [f"register cites {w}" for w in rmetrics["wrong_examples"]]
        + ([f"register recall {rmetrics['recall']:.2f} is below the 0.60 floor stated in the "
            f"instruction"] if rmetrics["recall"] < 0.60 else []))

    per_item_fail = {}
    for sid in truth["splits"]["dev"] + truth["splits"]["heldout"]:
        per_item_fail[sid] = CK.scenario_families(truth, design, ana, sid, caps)

    # hard-feasible on EVERY scenario, which is what the certified bound bounds
    all_hard_ok = True
    for sid, fams in per_item_fail.items():
        for k in HARD:
            if fams.get(k):
                all_hard_ok = False
        for k in HARD:
            if fam_static.get(k):
                all_hard_ok = False

    C_design = costs["total"]
    O_raw = min(max(bound["total"] / C_design, 0.0), 1.0) if C_design > 0 else 0.0
    O = O_raw if all_hard_ok else 0.0

    per_item, p_list, g_list, o_list = {}, [], [], []
    fam_detail = {}
    for sid in items:
        fams = {}
        for k in FAMILIES:
            fail = list(fam_static.get(k, [])) if k not in PER_ITEM else []
            if k in PER_ITEM:
                fail = list(per_item_fail[sid].get(k, []))
            engineered = not fail and k not in unreg
            fams[k] = {"ok": not fail, "engineered": engineered,
                       "why": (fail[:2] if fail else
                               ([f"requirements not in the register: {','.join(unreg[k])}"]
                                if k in unreg else []))}
        p = sum(1 for k in FAMILIES if fams[k]["engineered"]) / len(FAMILIES)
        G = 1.0 if all(fams[k]["engineered"] for k in HARD) else 0.0
        Aflag = 1.0 if all(fams[k]["engineered"] for k in FAMILIES) else 0.0
        s = 0.40 * p * p + 0.40 * G * O + 0.20 * Aflag * O
        per_item[sid] = s
        p_list.append(p)
        g_list.append(G)
        o_list.append(O if G else 0.0)
        fam_detail[sid] = {k: v for k, v in fams.items() if not v["engineered"]}

    metrics.update({
        "combined_score": sum(per_item.values()) / len(per_item) if per_item else 0.0,
        "per_item": per_item,
        "mean_p": sum(p_list) / len(p_list) if p_list else 0.0,
        "hard_pass_rate": sum(g_list) / len(g_list) if g_list else 0.0,
        "mean_objective": sum(o_list) / len(o_list) if o_list else 0.0,
        "objective_raw": O_raw,
        "hard_feasible_all_scenarios": all_hard_ok,
        "installed_cost_usd": C_design,
        "cost_breakdown": costs,
        "certified_bound_usd": bound["total"],
        "unengineered": fam_detail,
        "unregistered_families": unreg,
        # aliases the frozen entrypoint prints
        "hard_rate": sum(g_list) / len(g_list) if g_list else 0.0,
        "installed_cost": C_design,
        "feasible_all_scenarios": all_hard_ok,
    })
    return metrics


def main(argv):
    out = {"combined_score": 0.0, "exec_status": "ERR_EXEC", "per_item": {}}
    try:
        zip_path = argv[1]
        split = argv[2] if len(argv) > 2 else "heldout"
        out = grade(zip_path, split)
    except Exception:                              # noqa: BLE001
        out["exec_status"] = "ERR_EXEC"
        out["traceback"] = traceback.format_exc()[-1500:]
    dest = None
    for i, a in enumerate(argv):
        if a == "--out" and i + 1 < len(argv):
            dest = argv[i + 1]
    txt = json.dumps(out, indent=1, default=float)
    if dest:
        Path(dest).write_text(txt)
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
