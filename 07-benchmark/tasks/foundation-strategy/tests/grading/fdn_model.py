#!/usr/bin/env python3
"""dc_structural / foundation_strategy - the executable foundation model.

Everything the grader computes comes from this module.  Every formula traces to a
page that is SHIPPED in world_files/ (the page is named in the docstring of each function):

  bearing capacity      UFC 3-220-20 (DM 7.2) Sec. 5-3, general bearing-capacity equation with the
                        Vesic N-factors and the shape / depth / groundwater corrections
  settlement            UFC 3-220-20 Sec. 5-4 layered elastic compression with the 2:1 (approximate)
                        stress distribution;  FHWA GEC 13 Vol I Eq. 5-14 (s = dq H / E)
  aggregate piers       FHWA GEC 13 Vol I Sec. 4.2.3, Eq. 5-11 / 5-12 / 5-13 (two-layer method),
                        n_s = 10 for rigid footings and k_g in 75-360 pci (Sec. 4.2.1 / 4.2.3.1),
                        minimum area replacement ratio R_a = 0.33
  settlement limits     UFC 3-220-01 Sec. 2-4.7.1 (1808.2): total <= 1 in, angular distortion
                        <= 1/500 between ADJACENT foundation units, minimum widths 24 in / 18 in
  factors of safety     UFC 3-220-01 Table 2-3 by STRUCTURE (occupancy); sliding FS >= 2.0 Sec. 2-4.6.3
  sliding / overturning EM 1110-2-2502 Ch. 3-4 (base friction delta = 2/3 phi, at most half the
                        available passive resistance mobilised, resultant in the middle third)
  footing structure     EM 1110-2-2104 (two-way and one-way shear, flexure) with the UFC 3-220-01
                        Sec. 2-4.7.7 minimum reinforcement rule
  concrete durability   UFGS 03 30 00 Sec. 2.5.2.2 / 2.5.2.4 / 2.5.2.6 (max w/cm, min f'c by class)
  sulfate class         EM 1110-2-2000 Table 2-2 (soil SO4 0.10-0.20 % moderate, > 0.20 % severe)

Units: length ft, force kips, stress ksf, settlement inches, money USD.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent

GAMMA_C = 0.150            # kcf, reinforced concrete
STEEL_DENSITY = 490.0      # pcf
IN = 1.0 / 12.0

# ---------------------------------------------------------------- bearing capacity (UFC 3-220-20 5-3)


def vesic_factors(phi_deg: float):
    """N_q, N_c, N_gamma - UFC 3-220-20 Sec. 5-3 / Figure 5-5 (Vesic)."""
    p = math.radians(phi_deg)
    nq = math.exp(math.pi * math.tan(p)) * math.tan(math.radians(45 + phi_deg / 2.0)) ** 2
    nc = (nq - 1.0) / math.tan(p) if phi_deg > 0 else 5.14
    ng = 2.0 * (nq + 1.0) * math.tan(p)
    return nq, nc, ng


def bearing_capacity(B, L, Df, strata, gw_depth):
    """Gross ultimate bearing capacity q_ult (ksf), UFC 3-220-20 Sec. 5-3.

    Shape factors s_c = 1 + (B/L)(N_q/N_c), s_q = 1 + (B/L) tan phi, s_gamma = 1 - 0.4 B/L;
    depth factors d_q = 1 + 2 tan phi (1 - sin phi)^2 (Df/B) (capped at Df/B = 1),
    d_c = d_q - (1 - d_q)/(N_c tan phi), d_gamma = 1.
    Groundwater correction: effective surcharge q and effective unit weight in the B-term follow the
    three cases of Sec. 5-3 (water above the base, within B below the base, or deeper than B).
    """
    lay = stratum_at(strata, Df)
    phi, c = lay["phi_deg"], lay["c_ksf"]
    nq, nc, ng = vesic_factors(phi)
    bl = min(1.0, B / L)
    sc = 1.0 + bl * (nq / nc)
    sq = 1.0 + bl * math.tan(math.radians(phi))
    sg = max(0.6, 1.0 - 0.4 * bl)
    k = min(1.0, Df / B)
    dq = 1.0 + 2.0 * math.tan(math.radians(phi)) * (1.0 - math.sin(math.radians(phi))) ** 2 * k
    dc = dq - (1.0 - dq) / (nc * math.tan(math.radians(phi))) if phi > 0 else 1.0 + 0.4 * k
    dg = 1.0
    # effective surcharge at founding level
    q = 0.0
    z = 0.0
    for s in strata:
        top, bot = s["top_ft"], min(s["bot_ft"], Df)
        if bot <= top:
            continue
        g = s["gamma_pcf"] / 1000.0
        seg_top, seg_bot = top, bot
        if gw_depth >= seg_bot:
            q += g * (seg_bot - seg_top)
        elif gw_depth <= seg_top:
            q += (g - 0.0624) * (seg_bot - seg_top)
        else:
            q += g * (gw_depth - seg_top) + (g - 0.0624) * (seg_bot - gw_depth)
        z = bot
        if bot >= Df:
            break
    gam = lay["gamma_pcf"] / 1000.0
    if gw_depth <= Df:
        gam_eff = gam - 0.0624
    elif gw_depth >= Df + B:
        gam_eff = gam
    else:
        gam_eff = (gam - 0.0624) + (gw_depth - Df) / B * 0.0624
    return c * nc * sc * dc + q * nq * sq * dq + 0.5 * gam_eff * B * ng * sg * dg, q


def stratum_at(strata, depth):
    for s in strata:
        if s["top_ft"] <= depth < s["bot_ft"]:
            return s
    return strata[-1]


def overburden(strata, depth):
    """Total (not effective) overburden pressure, ksf."""
    q = 0.0
    for s in strata:
        bot = min(s["bot_ft"], depth)
        if bot > s["top_ft"]:
            q += s["gamma_pcf"] / 1000.0 * (bot - s["top_ft"])
    return q


# ---------------------------------------------------------------------------- settlement

def dsigma(q_net, B, L, z):
    """2:1 approximate stress distribution beneath a rectangular footing (UFC 3-220-20 Sec. 5-4)."""
    return q_net * (B * L) / ((B + z) * (L + z))


DZ = 0.25                      # slice thickness for the layered compression integral, ft


def z_max_for(B):
    """Depth of influence carried in the settlement integral (ft): 4B, never less than 40 ft.
    Directed by RFI-019 in the shipped RFI log ("carry the compression integral to a depth of four
    times the footing width below the bearing surface, and in no case less than 40 ft")."""
    return max(4.0 * B, 40.0)


def settle_kernel(B, L, Df, strata):
    """Suffix sums of (dsigma/q_net) dz / E, so settlement(z_start) = q_net * suffix[z_start]."""
    n = int(z_max_for(B) / DZ)
    contrib = []
    for j in range(n):
        zc = (j + 0.5) * DZ
        lay = stratum_at(strata, Df + zc)
        contrib.append((B * L) / ((B + zc) * (L + zc)) * DZ / lay["es_ksf"] * 12.0)
    suf = [0.0] * (n + 1)
    for j in range(n - 1, -1, -1):
        suf[j] = suf[j + 1] + contrib[j]
    return suf


def settlement_unimproved(q_net, B, L, Df, strata, z_start=0.0):
    """Layered elastic compression, GEC 13 Eq. 5-14 applied slice-by-slice: s = sum dq H / E."""
    suf = settle_kernel(B, L, Df, strata)
    j = min(len(suf) - 1, int(round(z_start / DZ)))
    return q_net * suf[j]


def rap_top_of_pier_stress(q_net, ns, ra):
    """FHWA GEC 13 Vol I Eq. 5-12: q_g = q n_s / (n_s R_a - R_a + 1)  [ksf in, ksf out]."""
    return q_net * ns / (ns * ra - ra + 1.0)


def settlement_improved(q_net, B, L, Df, strata, ns, ra, kg_pci, treat_ft):
    """GEC 13 Eq. 5-11: s_tot = s_uz + s_lz, with s_uz = q_g / k_g (Eq. 5-13) and s_lz the layered
    elastic compression below the reinforced zone (Eq. 5-14)."""
    qg = rap_top_of_pier_stress(q_net, ns, ra)                 # ksf
    s_uz = (qg * 1000.0 / 144.0) / kg_pci                      # psi / pci = inches
    s_lz = settlement_unimproved(q_net, B, L, Df, strata, z_start=treat_ft)
    return s_uz + s_lz, qg, s_uz, s_lz


# ------------------------------------------------------------------- footing structural design

PHI_SHEAR = 0.85           # strength-reduction factor carried in the grader's LOWER-BOUND shear
                           # recomputation.  It is deliberately the MOST PERMISSIVE value in general
                           # use: the shipped EM 1110-2-2104 worked examples (App. D.6-D.8) use
                           # phi = 0.75, so a design that follows the shipped manual is thicker than
                           # this recomputation requires and passes F12 with margin.  F12 is a
                           # one-sided "at least this thick" test (fdn_check.py), never an agreement
                           # test, and its tolerance is disclosed in instruction.md.


def footing_thickness(Pu, B, L, col_ft, fc_psi, min_t_ft=1.0, kind="column"):
    """Minimum thickness from shear, EM 1110-2-2104 Ch. 5 / App. D, v_c = 4 sqrt(f'c) for two-way
    and 2 sqrt(f'c) for one-way, plus the 4 in cover + bar allowance of the Basis of Design Sec. 3.

    kind == "column"  isolated spread footing: BOTH two-way (punching on a perimeter b0 = 4(c+d)
                      around the column) and one-way (at d from the column face) apply.
    kind == "wall"    CONTINUOUS strip footing under a wall: there is no two-way punching mechanism
                      - the wall load is a line load, not a concentrated load, and no cone can
                      punch through - so ONE-WAY shear at d from the wall face governs alone.
    """
    qu = Pu / (B * L)                       # ksf
    cover = 4.0 * IN
    two_way = (str(kind).strip().lower() != "wall")
    d = 0.75
    for _ in range(400):
        ok = True
        if two_way:
            bo = 4.0 * (col_ft + d)
            vu2 = Pu - qu * (col_ft + d) ** 2
            vc2 = PHI_SHEAR * 4.0 * math.sqrt(fc_psi) * bo * d * 144.0 / 1000.0
            ok = ok and vc2 >= vu2
        # one-way (critical section d from the face)
        a = max(0.0, (B - col_ft) / 2.0 - d)
        vu1 = qu * a * L
        vc1 = PHI_SHEAR * 2.0 * math.sqrt(fc_psi) * L * d * 144.0 / 1000.0
        ok = ok and vc1 >= vu1
        if ok:
            break
        d += 0.02
    t = max(min_t_ft, d + cover)
    t = math.ceil(t * 12.0 / 3.0) * 3.0 / 12.0        # dimensioned to the nearest 3 in (BOD Sec. 4)
    return t, d


def reinforcement_ratio(Pu, B, L, t, col_ft, fc_psi, fy_psi, rho_floor_project):
    """Flexural steel (EM 1110-2-2104 Ch. 5) with the UFC 3-220-01 Sec. 2-4.7.7 minimum:
    for footings thicker than 3 ft, rho >= 0.0015 in each direction."""
    qu = Pu / (B * L)
    arm = (B - col_ft) / 2.0
    mu = qu * L * arm ** 2 / 2.0                     # kip-ft
    d = max(0.25, t - 4.0 * IN)
    # As from Mu = phi As fy (d - a/2), iterate
    a_s = 0.0
    for _ in range(60):
        a = a_s * fy_psi / 1000.0 / (0.85 * fc_psi / 1000.0 * L * 12.0) / 12.0 if a_s > 0 else 0.0
        denom = 0.9 * fy_psi / 1000.0 * max(0.05, d - a / 2.0)
        a_s = mu / denom if denom > 0 else 0.0       # in^2 -> kips*ft/(ksi*ft) = in^2? normalise below
        break
    as_in2 = mu * 12.0 / (0.9 * (fy_psi / 1000.0) * max(0.05, d * 12.0 - 1.5))
    rho_req = as_in2 / (L * 12.0 * t * 12.0)
    floor = 0.0015 if t > 3.0 else rho_floor_project
    return max(rho_req, floor, 0.0015 if t > 3.0 else 0.0)


def reinforcement_ratio_min(Pu, B, L, t, col_ft, fc_psi, fy_psi, rho_floor_project):
    """The LOWER BOUND on the flexural steel ratio that F12/F14 grade against.

    Same Mu, but with the proper rectangular stress block  As fy (d - a/2) = Mu / phi,
    a = As fy / (0.85 f'c b)  - the defensible calculation, and a more permissive one than the
    (d - 1.5 in) approximation `reinforcement_ratio` uses for the answer key's own design.  Grading
    against the permissive end is what makes F14 a one-sided "at least this much steel" test:
    EM 1110-2-2104 para 5.1 defers flexure to ACI 318, which is not shipped and cannot be, so the
    exact lever-arm convention is not derivable from the corpus and must not be able to fail a
    solver who computes it correctly."""
    qu = Pu / (B * L)
    arm = (B - col_ft) / 2.0
    mu = qu * L * arm ** 2 / 2.0                        # kip-ft
    d_in = max(3.0, (t - 4.0 * IN) * 12.0)
    b_in = L * 12.0
    fy_ksi, fc_ksi = fy_psi / 1000.0, fc_psi / 1000.0
    a_s = mu * 12.0 / (0.9 * fy_ksi * (d_in - 1.5))
    for _ in range(50):
        a = a_s * fy_ksi / (0.85 * fc_ksi * b_in)
        a_s = mu * 12.0 / (0.9 * fy_ksi * max(0.5, d_in - a / 2.0))
    rho_req = a_s / (b_in * t * 12.0)
    floor = 0.0015 if t > 3.0 else rho_floor_project
    return max(rho_req, floor, 0.0015 if t > 3.0 else 0.0)


# ------------------------------------------------------------------- exposure classes / concrete

def sulfate_class(so4_pct: float) -> str:
    """EM 1110-2-2000 Table 2-2 thresholds -> UFGS 03 30 00 Sec. 2.5.2.4 exposure class."""
    if so4_pct > 0.20:
        return "S2"
    if so4_pct >= 0.10:
        return "S1"
    return "S0"


UFGS_CLASS = {                       # (max w/cm or None, min f'c psi)  UFGS 03 30 00 Sec. 2.5.2
    "F0": (None, 2500), "F1": (0.55, 3500), "F2": (0.45, 4500), "F3": (0.40, 5000),
    "S0": (None, 2500), "S1": (0.50, 4000), "S2": (0.45, 4500),
    "W0": (None, 2500), "W1": (0.50, 4000), "W2": (0.50, 4000),
    "C0": (None, 2500), "C1": (None, 2500), "C2": (0.40, 5000),
}
FC_MENU = [3000, 4000, 4500, 5000]


def concrete_requirements(classes):
    """Governing max w/cm (the smallest) and minimum f'c (the largest) over the assigned classes,
    then the lowest strength on the project mix menu that meets it."""
    wcm = min([UFGS_CLASS[c][0] for c in classes if UFGS_CLASS[c][0] is not None], default=None)
    fc_min = max(UFGS_CLASS[c][1] for c in classes)
    fc = next(f for f in FC_MENU if f >= fc_min)
    return wcm, fc


# ------------------------------------------------------------------------------- cost


def excavation_volume(B, L, Df, slope_trigger_ft, slope_ratio):
    """Neat excavation plus the OSHA side-slope wedge required above slope_trigger_ft
    (UFGS 31 00 00 Part 3 / UFC 3-220-20 Ch. 2 open-cut)."""
    over = 1.0                       # ft of working room each side
    b, l = B + 2 * over, L + 2 * over
    if Df <= slope_trigger_ft:
        return b * l * Df / 27.0
    h = Df
    top_b, top_l = b + 2 * slope_ratio * h, l + 2 * slope_ratio * h
    v = h / 6.0 * (b * l + top_b * top_l + (b + top_b) * (l + top_l))
    return v / 27.0


def foundation_cost(fd, prices):
    """Direct cost of one foundation: concrete, reinforcement, excavation, backfill, piers."""
    B, L, t, Df = fd["B"], fd["L"], fd["t"], fd["Df"]
    vol_cy = B * L * t / 27.0
    conc = vol_cy * prices["concrete_usd_per_cy"][str(fd["fc_psi"])]
    steel_lb = 2.0 * fd["rho"] * B * L * t * STEEL_DENSITY
    rebar = steel_lb * prices["rebar_usd_per_lb"]
    exc_cy = excavation_volume(B, L, Df, prices["slope_trigger_ft"], prices["slope_ratio"])
    exc = exc_cy * prices["excavation_usd_per_cy"]
    backfill = max(0.0, exc_cy - vol_cy) * prices["backfill_usd_per_cy"]
    piers = fd.get("pier_count", 0) * fd.get("pier_depth_ft", 0.0) * prices["rap_usd_per_lf"]
    return {"concrete": conc, "rebar": rebar, "excavation": exc, "backfill": backfill,
            "piers": piers, "total": conc + rebar + exc + backfill + piers,
            "concrete_cy": vol_cy, "excavation_cy": exc_cy, "steel_lb": steel_lb,
            "pier_lf": fd.get("pier_count", 0) * fd.get("pier_depth_ft", 0.0)}


def dewatering_days(Df, gw_depth, prices):
    if Df <= gw_depth:
        return 0
    return int(math.ceil((Df - gw_depth) * prices["dewatering_days_per_ft"]))


def pad_overhead_cost(pad, Df, improved, area_sf, prices):
    days = dewatering_days(Df, pad["gw_depth_ft"], prices)
    c = days * prices["dewatering_usd_per_day"]
    if improved:
        c += prices["modulus_test_usd"] * prices["modulus_tests_per_pad"]
        c += area_sf / 9.0 * prices["platform_usd_per_sy"]
    return c, days


def rigs_required(n_pads_improved, pads_per_rig):
    return int(math.ceil(n_pads_improved / pads_per_rig)) if n_pads_improved else 0
