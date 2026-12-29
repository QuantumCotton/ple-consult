#!/usr/bin/env python3
"""dc_structural / eor_revision - constraint families and the per-item score.

Scoring rule:
  items          = the EOR review comments of the split's bid package(s)
                   (dev = BP-2, 16 comments; held-out = BP-3, 18 comments;
                   all = both packages, 34 comments, the default)
  P              = 1 if the package parses and the item's disposition row is present
  satisfied_f    = the family's own check; registered_f = at least one of the family's
                   requirement rows (register_map.json) is matched in constraint_register.xlsx
  engineered_f   = satisfied_f AND registered_f
  p              = min(1, precision/PRECISION_FLOOR) * |engineered| / 30
  G              = P * [every HARD family engineered]      (the objective gate)
  A              = P * [every family engineered]
  O              = min(1, lp_bound / cost_of_the_submitted_plan), only when G = 1
  score          = 0.40*p^2 + 0.40*G*O + 0.20*A*O ;  task score = mean over the split's items

HARD (17)
  F01 markup validity call                F02 response code (concur / non-concur / n-a)
  F03 primary sheet and view              F04 cross-reference closure set
  F05 issue state declared and admissible F06 revision mark alphabet and value
  F07 overflow option, set-wide           F08 sheet identifiers and added-sheet designators
  F09 callout integrity                   F10 issued index ordering
  F11 re-issue bundle capacity            F12 schedule and backcheck window
  F13 seals and checker independence      F14 revision-graphics layers (precedence resolution)
  F15 cost ledger recomputes              F16 no reproduced standard text, citations resolve
  D3  void markups listed with reasons
SOFT (13)
  S01 closure state per comment           S02 significance carried through
  S03 markup colour semantics             S04 Revision (Issue) block row order and DATE format
  S05 one over-arching description        S06 continuation sheet format
  S07 change number form and file naming  S08 issued index completeness
  D1  governing standards named           D2  basis ledger equals the recompute
  J1  layer conflict resolution (judged)  J2 issue-state decision (judged)
  J3  overflow option (judged)

D3 is HARD.  A markup that cannot direct a change (for
example one whose author is not registered in the professional field of the sheet, FAR
52.236-25 read with the reviewer roster) must be identified for the whole package, not only on
its own row; a design basis that omits a void markup lets a change through that no qualified
reviewer directed, so it gates the objective credit of every comment in the package.
D3 is a program check (basis_check.py), not a judged item.
"""
from __future__ import annotations

ROW_FAMILIES = ("F01", "F02", "F03", "F04", "S01", "S02", "S03")
PKG_HARD = ("F05", "F06", "F07", "F08", "F09", "F10", "F11", "F12", "F13", "F14", "F15", "F16")
PKG_SOFT = ("S04", "S05", "S06", "S07", "S08", "D1", "D2", "D3", "J1", "J2", "J3")
ALL_FAMILIES = ROW_FAMILIES + PKG_HARD + PKG_SOFT
HARD_FAMILIES = ("F01", "F02", "F03", "F04") + PKG_HARD + ("D3",)     
SOFT_FAMILIES = tuple(f for f in ALL_FAMILIES if f not in HARD_FAMILIES)
N_FAMILIES = len(ALL_FAMILIES)

PRECISION_FLOOR = 0.60          # stated in instruction.md
REGISTER_SCAN_CAP = 400         # stated in instruction.md
W_P2, W_OBJ, W_FULL = 0.40, 0.40, 0.20


def item_score(row_fams: dict, pkg_fams: dict, register: dict, P: bool, O_plan: float,
               o_cal: dict | None) -> dict:
    fams = dict(pkg_fams)
    fams.update(row_fams)
    assert set(fams) == set(ALL_FAMILIES), sorted(set(ALL_FAMILIES) ^ set(fams))
    matched = register.get("matched", {})
    scale = min(1.0, register.get("precision", 0.0) / PRECISION_FLOOR)
    engineered = {f: bool(fams[f]) and bool(matched.get(f)) for f in ALL_FAMILIES}
    n_eng = sum(engineered.values())
    p = (scale * n_eng / N_FAMILIES) if P else 0.0
    G = 1.0 if (P and all(engineered[f] for f in HARD_FAMILIES)) else 0.0
    A = 1.0 if (P and all(engineered.values())) else 0.0
    O = O_plan if G else 0.0
    score = W_P2 * p * p + W_OBJ * G * O + W_FULL * A * O
    O_prime = 0.0
    if o_cal:
        den = max(1e-9, o_cal["O_max"] - o_cal["O_base"])
        O_prime = max(0.0, min(1.0, (O - o_cal["O_base"]) / den)) ** o_cal.get("gamma", 2)
    return {"P": 1.0 if P else 0.0, "p": p, "G": G, "A": A, "O": O, "O_prime": O_prime,
            "score": score, "n_satisfied": sum(bool(v) for v in fams.values()),
            "n_engineered": n_eng, "families": fams, "engineered": engineered}
