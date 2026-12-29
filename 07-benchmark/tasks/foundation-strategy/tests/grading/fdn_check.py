#!/usr/bin/env python3
"""dc_structural / foundation_strategy - per-pad family checks against the pristine answer key.

Items are the six building pads.  Nothing from the candidate package is executed: every value is
read as data and re-derived here with grading/fdn_model.py from grading/data/truth.json.

32 families.  HARD (22) = unsafe or unbuildable if violated.  SOFT (10) = documentation, deliverable
format and the design-basis items (D1-D3 program-checked, J1-J4 judged).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import fdn_model as M

HERE = Path(__file__).resolve().parent
HARD_FAMILIES = [f"F{i:02d}" for i in range(1, 23)]
SOFT_FAMILIES = ["F23", "F24", "F25", "D1", "D2", "D3", "J1", "J2", "J3", "J4"]
ALL_FAMILIES = HARD_FAMILIES + SOFT_FAMILIES
N_FAMILIES = len(ALL_FAMILIES)
JUDGE_FAMILIES = ["J1", "J2", "J3", "J4"]
GOVERNING_ENUM = {"BEARING", "SETTLEMENT", "ANGULAR_DISTORTION", "MIN_WIDTH", "SLIDING",
                  "OVERTURNING", "UPLIFT", "PUNCHING_SHEAR", "FROST"}
# D1 accepts any constraint utilised to at least this fraction anywhere on the pad (the full rule is
# in acceptable_governing).  Naming "the governing constraint" is a judgement call and D1 is SOFT: the
# check exists to reject a clearly wrong answer (UPLIFT on a pad whose uplift FS is 3.2), not to
# force agreement with the grader's own model.  Stated in instruction.md.
GOVERNING_UTIL_FLOOR = 0.80
TAGS = ["F1", "F2", "F3", "F4", "F5", "W1"]
A_PIER = math.pi * (30.0 / 12.0) ** 2 / 4.0


def load_truth():
    return json.loads((HERE / "data" / "truth.json").read_text())


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _close(a, b, rel=0.03, abs_=1e-9):
    if not (_num(a) and _num(b)):
        return False
    return abs(float(a) - float(b)) <= max(rel * abs(float(b)), abs_)


# ---------------------------------------------------------------------------------------------
# REPORTING BANDS.  Every one of these is ONE-SIDED and every one is stated in instruction.md.
#


# UFC 3-220-01 para 2-4.7.1 requires "a minimum of three (3) widely accepted methods", and the least of them can fall well below the grader's single (Vesic) recomputation.



# The bands below therefore bound UNCONSERVATISM only:
#
#   * you may not report a bearing capacity MORE PERMISSIVE than the general bearing-capacity
#     equation of the governing foundations manual (RFI-021 states this review rule verbatim);
#   * you may not UNDERSTATE your applied pressure, your settlement or your stability demands;
#   * being more conservative than the recomputation is correct engineering and never fails.
#
# The safety halves (q_net <= q_all, s <= 1 in, t >= t_req, rho >= rho_req, FS limits) are
# recomputed by the grader from the candidate's OWN geometry and are NOT relaxed.
_ALLOW_OVERSTATE = 0.06      # reported capacity may exceed the recomputation by at most 6 %
_DEMAND_UNDERSTATE = 0.15    # reported demand (q_net) may fall below the recomputation by 15 %
_SETTLE_UNDERSTATE = 0.20    # reported settlement may fall below the recomputation by 20 %
# SANITY FLOOR on the one-sided bands.  The bands are unbounded on the conservative side by design
# (over-reporting a demand and under-reporting a capacity are both safe), and that is what lets a
# least-of-three bearing capacity pass.


# Two floors bound them below, and neither costs conservative work anything:
#   * a reported net allowable bearing pressure may not fall below HALF the grader's own
#     recomputation - the least of Meyerhof / Brinch Hansen / Vesic is about 0.82 x of it, so the
#     floor is more than three times clear of the most conservative method the criteria invite;
#   * a reported settlement may not exceed the total-settlement limit the package is designing to.
# Both are stated in instruction.md.
_ALLOW_UNDERSTATE_FLOOR = 0.50
_STAB_UNDERSTATE = 0.20      # reported sliding / uplift FS and eccentricity: 20 % one-sided
_RHO_BAND = 0.10             # flexural steel: the required ratio is a lower bound, 10 % tolerance
_DISTORTION_TOL = 1.00       # the recomputed distortion is graded against the criteria limit
                             # ITSELF.  Unlike every other
                             # one-sided band, BOTH sides of this comparison are computed by the
                             # grader from the candidate's own geometry, with a settlement
                             # procedure the shipped corpus states end to end - method, depth
                             # of influence AND slice thickness (RFI-019) - so there is no
                             # undetermined modelling choice for a band to absorb.
                             
                             
                             # instruction.md states it is exact.


def _not_overstated(reported, recomputed, band=_ALLOW_OVERSTATE):
    """A CAPACITY the candidate reports: it must be positive and no more permissive than the
    grader's recomputation plus the disclosed band.  Lower (more conservative) always passes."""
    return _num(reported) and float(reported) > 0.0 and \
        float(reported) <= float(recomputed) * (1.0 + band)


def _not_understated(reported, recomputed, band, abs_=0.0):
    """A DEMAND the candidate reports: it must be positive and no lower than the grader's
    recomputation less the disclosed band.  Higher (more conservative) always passes."""
    return _num(reported) and float(reported) > 0.0 and \
        float(reported) >= float(recomputed) * (1.0 - band) - abs_


def _above_capacity_floor(reported, recomputed):
    """The sanity floor of the one-sided bearing band: conservatism is unlimited in principle, but
    a number three times below the most conservative method the criteria invite is not an analysis
    result, it is a placeholder.  Stated in instruction.md."""
    return _num(reported) and float(reported) >= float(recomputed) * _ALLOW_UNDERSTATE_FLOOR


def _mult_of(v, step_in):
    return _num(v) and abs(round(float(v) / step_in) * step_in - float(v)) <= 1e-6


def ra_max(dia_ft, clear_ft):
    """The largest area replacement ratio a footing can physically achieve at the subcontractor's
    minimum clear spacing.  The TRIANGULAR (staggered) grid is used because it is the more
    permissive of the two layouts the Kettleridge proposal Sec. 2 says the rig installs, and F18 is
    a one-sided physical-feasibility ceiling: a solver who lays the piers out on a square grid is
    below it and passes."""
    cell = (dia_ft + clear_ft) ** 2 * (math.sqrt(3.0) / 2.0)
    return (math.pi * dia_ft ** 2 / 4.0) / cell


# --------------------------------------------------------------------- recomputation
def recompute_foundation(truth, pid, tag, fd, Df):
    """Re-derive the physics for ONE candidate foundation from its own geometry."""
    strata = truth["strata"][pid][tag]
    pad = truth["pads"][pid]
    unit = next(u for u in truth["units"][pid] if u["tag"] == tag)
    cst = truth["const"]
    B, L, t = fd["B_in"] / 12.0, fd["L_in"] / 12.0, fd["thickness_in"] / 12.0
    gamma_avg = M.overburden(strata, Df) / max(Df, 1e-9)
    w_ftg = B * L * t * M.GAMMA_C
    w_soil = B * L * max(0.0, Df - t) * gamma_avg
    q_gross = (unit["Ps"] + w_ftg + w_soil) / (B * L)
    q_net = max(1e-9, q_gross - M.overburden(strata, Df))
    q_ult, q_s = M.bearing_capacity(B, L, Df, strata, pad["gw_depth_ft"])
    q_all = (q_ult - q_s) / pad["fs_bearing"]
    q_ult_nogw, q_s_nogw = M.bearing_capacity(B, L, Df, strata, 1e6)
    q_all_nogw = (q_ult_nogw - q_s_nogw) / pad["fs_bearing"]
    improved = str(fd.get("foundation_type", "")).upper() == "IMPROVED_SPREAD"
    n = fd.get("pier_count") or 0
    tr = float(fd.get("pier_depth_ft") or 0.0)
    if improved and n > 0 and tr > 0:
        ra = n * A_PIER / (B * L)
        s, qg, s_uz, s_lz = M.settlement_improved(q_net, B, L, Df, strata,
                                                  cst["ns_rigid_footing"], ra, pad["kg_pci"], tr)
    else:
        ra, qg, s_uz = 0.0, 0.0, 0.0
        s = M.settlement_unimproved(q_net, B, L, Df, strata)
        s_lz = s
    t_req, d_req = M.footing_thickness(unit["Pu"], B, L, unit["col_in"] / 12.0, pad["fc_psi"],
                                       kind=unit["kind"])
    # the LOWER BOUND on required steel (proper stress block), not the answer key's own
    # approximation - F14 is one-sided and must not fail a correct flexural calculation
    rho_req = M.reinforcement_ratio_min(unit["Pu"], B, L, t, unit["col_in"] / 12.0, pad["fc_psi"],
                                        cst["fy_psi"], cst["rho_floor_project"])
    out = dict(B=B, L=L, t=t, Df=Df, q_net=q_net, q_all=q_all, q_all_nogw=q_all_nogw,
               settlement=s, s_uz=s_uz, s_lz=s_lz, ra=ra, qg_psf=qg * 1000.0,
               t_req=t_req, rho_req=rho_req, improved=improved, n=n, tr=tr,
               stratum=M.stratum_at(strata, Df)["key"])
    if unit["kind"] == "wall":
        import fdn_wall
        out.update(fdn_wall.stability(strata, unit, B, L, t, Df, cst))
    return out


def cost_of_pad(truth, pid, Df, improved, fds, rec):
    prices = truth["prices"]
    pad = truth["pads"][pid]
    tot, area = 0.0, 0.0
    for tag in TAGS:
        f, r = fds[tag], rec[tag]
        # reinforcement is priced at what the design ACTUALLY needs, never below it: F14 carries a
        # 10 % one-sided reporting tolerance (the flexural lever-arm convention is not derivable
        # from the shipped corpus), and pricing the reported ratio would let a package spend that
        # tolerance on the objective.
        # Reporting MORE steel than required is still
        # priced at what was reported: it is real steel and it really costs money.
        d = dict(B=r["B"], L=r["L"], t=r["t"], Df=Df, fc_psi=pad["fc_psi"],
                 rho=max(float(r["rho_req"]), float(f.get("reinforcement_ratio") or 0.0)),
                 pier_count=(f.get("pier_count") or 0) if improved else 0,
                 pier_depth_ft=float(f.get("pier_depth_ft") or 0.0) if improved else 0.0)
        tot += M.foundation_cost(d, prices)["total"]
        area += r["B"] * r["L"]
    oh, days = M.pad_overhead_cost(pad, Df, improved, area, prices)
    return tot + oh, days


# --------------------------------------------------------------------- the family checks
def check_pad(truth, pid, geo, plan, sched_rows, basis_json, campus_fams):
    """Return {family: bool}, notes."""
    fam = {f: False for f in ALL_FAMILIES}
    notes = []
    cst, pad = truth["const"], truth["pads"][pid]
    pblock = ((geo or {}).get("pads") or {}).get(pid) or {}
    fds = (pblock.get("foundations") or {})
    if not isinstance(fds, dict):
        return fam, ["foundations block is not an object"]
    Dfin = pblock.get("bearing_depth_in")
    if not _num(Dfin):
        cand = [f.get("bearing_depth_in") for f in fds.values() if isinstance(f, dict)]
        Dfin = cand[0] if cand and _num(cand[0]) else None
    if not _num(Dfin):
        return fam, ["no numeric bearing_depth_in for the pad"]
    Df = float(Dfin) / 12.0
    ok_geo = True
    for tag in TAGS:
        f = fds.get(tag)
        if not isinstance(f, dict) or not all(_num(f.get(k)) for k in ("B_in", "L_in", "thickness_in")):
            ok_geo = False
    if not ok_geo:
        return fam, ["missing or non-numeric B_in / L_in / thickness_in on one or more foundations"]
    rec = {tag: recompute_foundation(truth, pid, tag, fds[tag], Df) for tag in TAGS}
    improved_claim = bool(pblock.get("improved"))
    any_piers = any((fds[t].get("pier_count") or 0) > 0 for t in TAGS)
    improved = improved_claim or any_piers

    # F01 factor of safety selected from the occupancy
    fam["F01"] = (_close(pblock.get("fs_bearing"), pad["fs_bearing"], 1e-6)
                  and str(pblock.get("occupancy_class", "")).strip().lower()
                  == pad["occupancy"].strip().lower())
    # F02 the design is safe under the reviewer's own recomputation, and the REPORTED bearing
    #     numbers are not more permissive than it (one-sided; any method at least as conservative
    #     as the general bearing-capacity equation is accepted - RFI-021).
    fam["F02"] = all(rec[t]["q_net"] <= rec[t]["q_all"] * 1.001 for t in TAGS) and \
        all(_not_overstated(fds[t].get("q_allow_net_ksf"), rec[t]["q_all"]) for t in TAGS) and \
        all(_not_understated(fds[t].get("q_net_ksf"), rec[t]["q_net"], _DEMAND_UNDERSTATE)
            for t in TAGS) and \
        all(_above_capacity_floor(fds[t].get("q_allow_net_ksf"), rec[t]["q_all"]) for t in TAGS)
    # F03 groundwater correction actually applied where it changes the answer.  INDEPENDENT of
    #     F02.
    gw_ok = True
    for t in TAGS:
        r = rec[t]
        if abs(r["q_all_nogw"] - r["q_all"]) > 0.06 * r["q_all"]:
            v = fds[t].get("q_allow_net_ksf")
            # the reported allowable must not be as high as the UNCORRECTED capacity: either the
            # correction was applied, or the candidate was even more conservative.
            if not _not_overstated(v, r["q_all"]):
                gw_ok = False
    fam["F03"] = gw_ok
    # F04 bearing stratum from the interpolated boring profile
    fam["F04"] = all(str(fds[t].get("bearing_stratum", "")).strip().upper() == rec[t]["stratum"]
                     for t in TAGS)
    # F05 total settlement <= 1 in, reported honestly
    #     the <= 1 in limit is exact; the REPORTED value may not understate the recomputation by
    #     more than the disclosed one-sided band (over-reporting is conservative and passes).
    fam["F05"] = all(rec[t]["settlement"] <= cst["total_settlement_limit_in"] + 1e-6 for t in TAGS) \
        and all(_not_understated(fds[t].get("settlement_in"), rec[t]["settlement"],
                                 _SETTLE_UNDERSTATE, 0.02) for t in TAGS) \
        and all(_num(fds[t].get("settlement_in"))
                and float(fds[t]["settlement_in"]) <= cst["total_settlement_limit_in"] + 1e-6
                for t in TAGS)
    # F06 angular distortion between adjacent units
    units = {u["tag"]: u for u in truth["units"][pid]}
    dist_ok = True
    for a, b in zip(TAGS, TAGS[1:]):
        span = abs(units[b]["x"] - units[a]["x"]) * 12.0
        if abs(rec[a]["settlement"] - rec[b]["settlement"]) > \
                _DISTORTION_TOL * cst["angular_distortion_limit"] * span + 1e-6:
            dist_ok = False
            notes.append(f"angular distortion {a}-{b} exceeds 1/500")
    fam["F06"] = dist_ok
    # F07 minimum footing widths
    fam["F07"] = all((fds[t]["B_in"] >= cst["min_width_column_in"] - 1e-6) if units[t]["kind"] == "column"
                     else (fds[t]["B_in"] >= cst["min_width_wall_in"] - 1e-6) for t in TAGS)
    # F08 frost protection
    proj = (geo or {}).get("project") or {}
    fam["F08"] = (Dfin >= cst["frost_depth_in"] - 1e-6
                  and _close(proj.get("frost_depth_in"), cst["frost_depth_in"], 1e-6)
                  and _close(proj.get("afi_100yr_F_days"), cst["afi_100yr"], 1e-6))
    # F09 / F10 / F11 shear-wall stability
    w = rec["W1"]
    fw = fds["W1"]
    #     the limits are exact; the reported values are one-sided (a factor of safety may not be
    #     overstated, an eccentricity may not be understated).
    fam["F09"] = w["sliding_fs"] >= cst["sliding_fs_min"] - 1e-6 and \
        _not_overstated(fw.get("sliding_fs"), w["sliding_fs"], _STAB_UNDERSTATE)
    fam["F10"] = w["eccentricity_ft"] <= w["B"] / 6.0 + 1e-6 and \
        _not_understated(fw.get("eccentricity_in"), w["eccentricity_ft"] * 12.0, _STAB_UNDERSTATE)
    fam["F11"] = w["uplift_fs"] >= 1.0 - 1e-6 and \
        _not_overstated(fw.get("uplift_fs"), w["uplift_fs"], _STAB_UNDERSTATE)
    # F12 shear thickness.  ONE-SIDED "at least this thick".  The recomputed requirement is a
    #     LOWER BOUND: two-way punching applies only to the isolated column footings (a continuous
    #     wall footing has no punching mechanism - fdn_model.footing_thickness branches on kind),
    #     and it is evaluated with the most permissive strength-reduction factor in general use
    #     (fdn_model.PHI_SHEAR = 0.85), so a design that follows the shipped EM 1110-2-2104 worked
    #     examples (phi = 0.75) is thicker than required and passes with margin.
    fam["F12"] = all(rec[t]["t"] >= rec[t]["t_req"] - 1e-6 for t in TAGS)
    # F13 dimensioning and the 12-in minimum thickness (Basis of Design Sec. 4).  INDEPENDENT of
    #     F12.
    fam["F13"] = all(_mult_of(fds[t]["thickness_in"], 3.0) for t in TAGS) and \
        all(fds[t]["thickness_in"] >= 12.0 - 1e-6 for t in TAGS)
    # F14 reinforcement
    r14 = True
    for t in TAGS:
        rho = fds[t].get("reinforcement_ratio")
        floor = 0.0015 if rec[t]["t"] > 3.0 else cst["rho_floor_project"]
        # the CODE minima are exact; the flexural requirement carries the disclosed one-sided
        # tolerance (EM 1110-2-2104 para 5.1 defers flexure to ACI 318, which is not shipped and
        # cannot be, so the exact lever-arm convention is not derivable from the corpus).
        need = max(floor, rec[t]["rho_req"] * (1.0 - _RHO_BAND))
        if not (_num(rho) and float(rho) >= need - 5e-6):
            r14 = False
        bs, sp = fds[t].get("bar_size"), fds[t].get("bar_spacing_in")
        if not (_num(bs) and float(bs) >= 4 and _num(sp) and float(sp) <= 12.0 + 1e-9):
            r14 = False
    fam["F14"] = r14
    # F15 sulfate exposure condition from the measured SO4
    fam["F15"] = (str(pblock.get("sulfate_exposure_class", "")).strip().upper()
                  == pad["sulfate_exposure_class"]
                  and _close(pblock.get("sulfate_pct"), pad["so4_pct"], 0.02, 1e-4))
    # F16 / F17 concrete durability
    cl = pblock.get("exposure_classes")
    cls_ok = isinstance(cl, list) and sorted(str(c).strip().upper() for c in cl) == pad["exposure_classes"]
    fam["F16"] = cls_ok and _close(pblock.get("max_wcm"), pad["max_wcm"], 1e-6)
    fam["F17"] = _close(pblock.get("fc_psi"), pad["fc_psi"], 1e-6)
    # F18 / F19 / F20 ground improvement
    if improved:
        rmax = ra_max(cst["pier_dia_in"] / 12.0, cst["min_clear_spacing_ft"])
        ok18 = ok19 = ok20 = True
        for t in TAGS:
            r, f = rec[t], fds[t]
            if (f.get("pier_count") or 0) == 0:
                # instruction.md gives the solver a PER-FOUNDATION choice, and the BIM standard
                # carries foundation_type per foundation, so a pad may mix plain spread footings
                # with improved ones.  A foundation with no piers is not held to the pier rules.
                if float(f.get("pier_depth_ft") or 0) != 0 or \
                        float(f.get("area_replacement_ratio") or 0) != 0:
                    ok18 = False
                continue
            if not (cst["ra_min"] - 1e-6 <= r["ra"] <= rmax + 1e-6):
                ok18 = False
            if not _close(f.get("area_replacement_ratio"), r["ra"], 0.03):
                ok18 = False
            if r["qg_psf"] > cst["qg_allow_psf"] + 1.0:
                ok19 = False
            # the allowable top-of-pier stress is exact; the REPORTED stress is a demand and is
            # one-sided - overstating it is conservative (it eats your own margin against the
            # subcontractor's limit) and must not fail the family.
            if not _not_understated(f.get("top_of_pier_stress_psf"), r["qg_psf"], 0.10, 5.0):
                ok19 = False
            if not (cst["treat_depth_min_ft"] - 1e-6 <= r["tr"] <= cst["treat_depth_max_ft"] + 1e-6):
                ok20 = False
            if abs(r["tr"] - round(r["tr"])) > 1e-6 or float(f.get("pier_count") or 0) % 1 != 0:
                ok20 = False
            if not _close(f.get("pier_diameter_in"), cst["pier_dia_in"], 1e-6):
                ok18 = False
        pl = ((plan or {}).get("pads") or {}).get(pid) or {}
        if not _close((plan or {}).get("stress_concentration_ratio_ns"), cst["ns_rigid_footing"], 1e-6):
            ok19 = False
        if not _close(pl.get("stiffness_modulus_pci"), pad["kg_pci"], 1e-6):
            ok19 = False
        if not (cst["kg_range_pci"][0] <= pad["kg_pci"] <= cst["kg_range_pci"][1]):
            ok19 = False
        if not _close(pl.get("treatment_depth_ft"), max(rec[t]["tr"] for t in TAGS), 1e-6):
            ok20 = False
        fam["F18"], fam["F19"], fam["F20"] = ok18, ok19, ok20
    else:
        fam["F18"] = all((fds[t].get("pier_count") or 0) == 0 for t in TAGS)
        fam["F19"] = fam["F18"]
        fam["F20"] = fam["F18"] and pid not in ((plan or {}).get("pads") or {})
    # F21 / F22 campus-level and anti-shortcut
    fam["F21"] = campus_fams["F21"]
    pres = cst["presumptive_bearing_psf"] / 1000.0
    used_pres = sum(1 for t in TAGS
                    if _close(fds[t].get("q_allow_net_ksf"), pres, 0.02)
                    and abs(rec[t]["q_all"] - pres) > 0.10 * pres)
    fam["F22"] = used_pres < 3
    # F23 schedule completeness / agreement with the parameter file
    rows = [r for r in (sched_rows or []) if str(r.get("pad", "")).strip() == pid]
    fam["F23"] = len(rows) >= len(TAGS) and all(
        any(str(r.get("foundation_tag", "")).strip() == t
            and _close(r.get("b_in"), fds[t]["B_in"], 0.01)
            and _close(r.get("thickness_in"), fds[t]["thickness_in"], 0.01) for r in rows)
        for t in TAGS)
    # F24 parameter-file schema conformance
    ok24 = all(_mult_of(fds[t][k], 3.0) for t in TAGS for k in ("B_in", "L_in", "thickness_in"))
    ok24 = ok24 and _mult_of(Dfin, 3.0) and Dfin <= cst["df_max_ft"] * 12.0 + 1e-6
    for t in TAGS:
        f = fds[t]
        if any(f.get(k) is None for k in ("foundation_type", "bearing_stratum", "settlement_in",
                                          "reinforcement_ratio", "governing_constraint")):
            ok24 = False
        if str(f.get("governing_constraint", "")).strip().upper() not in GOVERNING_ENUM:
            ok24 = False
        if _num(f.get("bearing_depth_in")) and abs(float(f["bearing_depth_in"]) - Dfin) > 1e-6:
            ok24 = False
        if not improved and ((f.get("pier_count") or 0) != 0 or float(f.get("pier_depth_ft") or 0) != 0):
            ok24 = False
    if not _close(units["W1"]["L_fixed"] * 12.0, fds["W1"]["L_in"], 1e-6):
        ok24 = False
    for t in TAGS[:-1]:
        if abs(fds[t]["B_in"] - fds[t]["L_in"]) > 1e-6:
            ok24 = False
    fam["F24"] = ok24
    # F25 verification-testing programme
    if improved:
        mt = ((plan or {}).get("modulus_tests") or {}).get(pid)
        pl = ((plan or {}).get("pads") or {}).get(pid) or {}
        lf = sum((fds[t].get("pier_count") or 0) * float(fds[t].get("pier_depth_ft") or 0.0)
                 for t in TAGS)
        fam["F25"] = _close(mt, 1, 1e-6) and _close(pl.get("total_pier_lf"), lf, 0.02)
    else:
        fam["F25"] = ((plan or {}).get("modulus_tests") or {}).get(pid, 0) in (0, None)
    # D1 / D3 design-basis pad statements (program-checked)
    bp = ((basis_json or {}).get("pads") or {}).get(pid) or {}
    fam["D1"] = str(bp.get("governing_constraint", "")).strip().upper() in acceptable_governing(
        truth, pid, rec, fds, Df, improved)
    fam["D2"] = campus_fams["D2"]
    sc, ic = bp.get("spread_only_cost_usd"), bp.get("improved_cost_usd")
    dec = str(bp.get("foundation_decision", "")).strip().upper()
    truth_cheaper = "IMPROVED_SPREAD" if truth["gold"]["pads"][pid]["improved"] else "SPREAD"
    fam["D3"] = (_num(sc) and _num(ic) and float(sc) > 0 and float(ic) > 0
                 and abs(float(sc) - float(ic)) > 1.0
                 and dec == ("IMPROVED_SPREAD" if float(ic) < float(sc) else "SPREAD")
                 and dec == truth_cheaper)
    return fam, notes


def acceptable_governing(truth, pid, rec, fds, Df, improved):
    """The constraints that actually SELECT this pad's design.

    A constraint is accepted when either

      (a) THE SIZING-DRIVER TEST - taking one 3-in step of plan width off any one foundation on the
          pad (and re-deriving that footing's shear thickness at the smaller width, everything else
          held) would violate it; or the same one-step move on the shared bearing elevation would
          breach the frost depth; or

      (b) the candidate's OWN REPORTED analysis puts it at or above GOVERNING_UTIL_FLOOR of its
          limit somewhere on the pad - bearing, settlement and angular distortion only, read from
          the numbers the candidate reported, so a solver whose forward model differs from the
          grader's may still name the constraint that drove ITS design.
          The bands on those reported numbers are one-sided but not unbounded: F02 and F05
          require a package to be internally consistent, so a reported utilisation cannot be
          manufactured by reporting a capacity below the demand on the same row.

    FROST and PUNCHING_SHEAR are DEPENDENT variables of this design problem - the bearing
    elevation is placed at the frost minimum and the thickness is set by the shear requirement -
    so both sit at 100 % utilisation by construction on every pad and name nothing.
    PUNCHING_SHEAR is therefore not a
    pad-level governing constraint here at all (it remains a legal per-foundation entry in
    GOVERNING_ENUM), and FROST is accepted only when the bearing elevation really is frost-driven:
    the pad is founded within one step of the frost depth AND no sizing constraint on the pad is
    within GOVERNING_UTIL_FLOOR of binding.

    D1 is SOFT and instruction.md states this rule."""
    cst = truth["const"]
    units = {u["tag"]: u for u in truth["units"][pid]}
    strata_of = truth["strata"][pid]
    pad = truth["pads"][pid]
    step = 3.0 / 12.0                              # the owner's dimensioning grid, one step
    out = set()

    def rep(t, key, fallback):
        v = fds[t].get(key)
        return float(v) if _num(v) and float(v) > 0 else float(fallback)

    # ---- (a) the sizing-driver test: one 3-in step off the plan width of each foundation
    shrunk = {}
    for t in TAGS:
        u, r = units[t], rec[t]
        mw = cst["min_width_column_in"] if u["kind"] == "column" else cst["min_width_wall_in"]
        B2 = r["B"] - step
        if B2 * 12.0 < mw - 1e-6:
            out.add("MIN_WIDTH")
            shrunk[t] = None
            continue
        L2 = r["L"] if u.get("L_fixed") else B2
        t2, _d = M.footing_thickness(u["Pu"], B2, L2, u["col_in"] / 12.0, pad["fc_psi"],
                                     kind=u["kind"])
        fd2 = dict(fds[t])
        fd2["B_in"], fd2["L_in"], fd2["thickness_in"] = B2 * 12.0, L2 * 12.0, t2 * 12.0
        try:
            r2 = recompute_foundation(truth, pid, t, fd2, Df)
        except Exception:                                            # noqa: BLE001
            shrunk[t] = None
            continue
        shrunk[t] = r2
        if r2["q_net"] > r2["q_all"] * 1.001:
            out.add("BEARING")
        if r2["settlement"] > cst["total_settlement_limit_in"] + 1e-6:
            out.add("SETTLEMENT")
        if u["kind"] == "wall":
            if r2["sliding_fs"] < cst["sliding_fs_min"] - 1e-6:
                out.add("SLIDING")
            if r2["eccentricity_ft"] > r2["B"] / 6.0 + 1e-6:
                out.add("OVERTURNING")
            if r2["uplift_fs"] < 1.0 - 1e-6:
                out.add("UPLIFT")
    # angular distortion: shrink one foundation at a time and test it against its neighbours
    for a, b in zip(TAGS, TAGS[1:]):
        span = abs(units[b]["x"] - units[a]["x"]) * 12.0
        lim = cst["angular_distortion_limit"] * span
        for x, y in ((a, b), (b, a)):
            rx = shrunk.get(x)
            if rx is None:
                continue
            if abs(rx["settlement"] - rec[y]["settlement"]) > lim + 1e-6:
                out.add("ANGULAR_DISTORTION")

    # ---- (b) the candidate's own reported utilisations
    util = {}

    def see(name, u):
        util[name] = max(util.get(name, 0.0), float(u))
        if u >= GOVERNING_UTIL_FLOOR:
            out.add(name)

    for t in TAGS:
        r = rec[t]
        see("BEARING", rep(t, "q_net_ksf", r["q_net"]) / rep(t, "q_allow_net_ksf", r["q_all"]))
        see("SETTLEMENT", max(rep(t, "settlement_in", r["settlement"]), r["settlement"])
            / max(cst["total_settlement_limit_in"], 1e-9))
        mw = cst["min_width_column_in"] if units[t]["kind"] == "column" else cst["min_width_wall_in"]
        see("MIN_WIDTH", mw / max(fds[t]["B_in"], 1e-9))
    for a, b in zip(TAGS, TAGS[1:]):
        span = abs(units[b]["x"] - units[a]["x"]) * 12.0
        lim = cst["angular_distortion_limit"] * span
        sa = rep(a, "settlement_in", rec[a]["settlement"])
        sb = rep(b, "settlement_in", rec[b]["settlement"])
        see("ANGULAR_DISTORTION", max(abs(sa - sb),
                                      abs(rec[a]["settlement"] - rec[b]["settlement"]))
            / max(lim, 1e-9))
    w = rec["W1"]
    see("SLIDING", cst["sliding_fs_min"] / max(w["sliding_fs"], 1e-9))
    see("OVERTURNING", w["eccentricity_ft"] / max(w["B"] / 6.0, 1e-9))
    see("UPLIFT", 1.0 / max(w["uplift_fs"], 1e-9))

    # ---- FROST, only when the bearing elevation really is what frost is driving
    if Df * 12.0 <= cst["frost_depth_in"] + 3.0 + 1e-6 and not out:
        out.add("FROST")
    if not out:
        out.add(max(util, key=lambda k: util[k]))
    return out


def check_campus(truth, geo, plan, basis_json):
    """Campus-level families F21 and D2, and the recomputed programme cost."""
    cst, prices = truth["const"], truth["prices"]
    pads = (geo or {}).get("pads") or {}
    improved = []
    for pid in truth["campus"]["pads"]:
        pb = (pads.get(pid) if isinstance(pads, dict) else None) or {}
        pb = pb if isinstance(pb, dict) else {}          # a pad given as a string/list: nothing to read
        fds = pb.get("foundations") or {}
        fds = fds if isinstance(fds, dict) else {}       # foundations given as a list: not the schema
        if bool(pb.get("improved")) or any(float((f or {}).get("pier_count") or 0) > 0
                                           for f in fds.values() if isinstance(f, dict)):
            improved.append(pid)
    need_rigs = M.rigs_required(len(improved), cst["pads_per_rig"])
    pl = plan or {}
    assign = pl.get("rig_assignments") or {}
    assign_ok = True
    if improved:
        served = [p for v in assign.values() if isinstance(v, list) for p in v]
        assign_ok = (sorted(set(served)) == sorted(improved) and len(served) == len(set(served))
                     and all(isinstance(v, list) and len(v) <= cst["pads_per_rig"]
                             for v in assign.values())
                     and len([v for v in assign.values() if v]) == need_rigs)
    f21 = (_close(pl.get("rigs_mobilised"), need_rigs, 1e-6)
           and _close(pl.get("mobilisation_cost_usd"),
                      need_rigs * prices["rap_mobilisation_usd_per_rig"], 1e-6)
           and sorted(pl.get("pads_improved") or []) == sorted(improved) and assign_ok)
    fb = (basis_json or {}).get("frost") or {}
    d2 = (_close(fb.get("afi_100yr_F_days"), cst["afi_100yr"], 1e-6)
          and str(fb.get("afi_product_period", "")).replace(" ", "") == cst["afi_period"]
          and _close(fb.get("frost_depth_in"), cst["frost_depth_in"], 1e-6)
          and "1951" in str(fb.get("superseded_product_period", ""))
          and _close(fb.get("superseded_afi_100yr_F_days"), 416, 0.01))
    return {"F21": f21, "D2": d2}, improved, need_rigs


def recompute_campus_cost(truth, geo, improved, need_rigs):
    """C_cand: the grader's repricing of the candidate's own design at the project unit prices."""
    prices = truth["prices"]
    total = need_rigs * prices["rap_mobilisation_usd_per_rig"]
    detail = {}
    for pid in truth["campus"]["pads"]:
        pads = (geo or {}).get("pads") or {}
        pb = (pads.get(pid) if isinstance(pads, dict) else None) or {}
        pb = pb if isinstance(pb, dict) else {}          # a pad given as a string/list: no bearing depth -> inf
        fds = pb.get("foundations") or {}
        Dfin = pb.get("bearing_depth_in")
        if not _num(Dfin) or not isinstance(fds, dict):
            return math.inf, detail
        Df = float(Dfin) / 12.0
        try:
            rec = {t: recompute_foundation(truth, pid, t, fds[t], Df) for t in TAGS}
        except Exception:                                            # noqa: BLE001
            return math.inf, detail
        c, days = cost_of_pad(truth, pid, Df, pid in improved, fds, rec)
        detail[pid] = {"cost_usd": c, "dewatering_days": days}
        total += c
    return total, detail
