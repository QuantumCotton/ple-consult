#!/usr/bin/env python3
"""dc_structural / foundation_strategy - per-pad score combine.

Per graded item (a building pad):
    P = 1 if the pad's block in foundation_geometry.json parses with all six foundations
    satisfied_f  = the family's own program check (fdn_check.py / basis_check.py / judge.py)
    registered_f = the family is covered by a matched register row (register_check.py), scaled by
                   min(1, precision / PRECISION_FLOOR)
    engineered_f = satisfied_f AND registered_f
    p = min(1, precision/0.6) * |engineered| / N   (N = 32; P = 0 passes none)
    H = P * [every HARD family independently satisfied]
    r_h = min(1, precision/0.6) * |engineered HARD families| / |HARD families|
    G = P * [every HARD family engineered] (completeness diagnostic only)
    A = P * [every family engineered] (completeness diagnostic only)
    O = min(1, C_bound / C_cand) only when H = 1 - C_cand is the grader's repricing of the
        candidate's OWN campus design at the project unit prices and C_bound the certified lower
        bound of grading/data/optimum.json.  O is campus-level (the couplings are campus-wide) and
        gated per pad.
    score = 0.40 p^2 + 0.40 H r_h O + 0.20 H p O
Task score = mean over the split's pads.  O' = clip((O-O_base)/(O_max-O_base),0,1)^2 is reported
from grading/data/o_calibration.json (reporting only)."""
# The reward is not this score: tests/paper_score.py re-scores the grade by the final rule, 0.4 p + 0.6 [h=1] O'.
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))    # importable standalone
from fdn_check import ALL_FAMILIES, HARD_FAMILIES, N_FAMILIES     

W_P2, W_OBJ, W_FULL = 0.40, 0.40, 0.20
PRECISION_FLOOR = 0.6


def pad_score(fam: dict, register: dict, O_campus: float, parseable: bool,
              o_cal: dict | None = None) -> dict:
    fam = dict(fam)
    P = bool(parseable)
    if not P:
        fam = {f: False for f in ALL_FAMILIES}
    for f in ALL_FAMILIES:
        fam.setdefault(f, False)
    matched = register.get("matched", {})
    prec_scale = min(1.0, register.get("precision", 0.0) / PRECISION_FLOOR) if register.get("parsed") else 0.0
    eng = {f: bool(fam[f]) and bool(matched.get(f, False)) for f in ALL_FAMILIES}
    n_eng = sum(1 for f in ALL_FAMILIES if eng[f])
    p = prec_scale * n_eng / N_FAMILIES
    H = 1.0 if (P and all(fam[f] for f in HARD_FAMILIES)) else 0.0
    hard_coverage = prec_scale * sum(eng[f] for f in HARD_FAMILIES) / len(HARD_FAMILIES)
    G = 1.0 if (P and all(eng[f] for f in HARD_FAMILIES)) else 0.0
    A = 1.0 if (P and all(eng[f] for f in ALL_FAMILIES)) else 0.0
    O = O_campus if H else 0.0
    O_prime = 0.0
    if o_cal:
        ob, om = o_cal.get("O_base", 0.0), o_cal.get("O_max", 1.0)
        if om > ob:
            O_prime = min(1.0, max(0.0, (O - ob) / (om - ob))) ** 2
    return {"score": W_P2 * p * p + W_OBJ * H * hard_coverage * O + W_FULL * H * p * O,
            "families": fam, "engineered": eng,
            "n_satisfied": sum(1 for f in ALL_FAMILIES if fam[f]), "n_engineered": n_eng,
            "P": 1.0 if P else 0.0, "p": p, "H": H, "hard_coverage": hard_coverage,
            "G": G, "A": A, "O": O, "O_prime": O_prime,
            "register_precision_scale": prec_scale}
