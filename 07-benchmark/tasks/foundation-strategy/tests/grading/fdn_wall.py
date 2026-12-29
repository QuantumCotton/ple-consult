#!/usr/bin/env python3
"""Shear-wall footing stability - EM 1110-2-2502 Ch. 3-4 / UFC 3-301-01 Sec. 2-4.3."""
from __future__ import annotations

import math

import fdn_model as M


def stability(strata, unit, B, L, t, Df, cst):
    lay = M.stratum_at(strata, Df)
    phi = lay["phi_deg"]
    gamma_avg = M.overburden(strata, Df) / max(Df, 1e-9)
    w_ftg = B * L * t * M.GAMMA_C
    w_soil = B * L * max(0.0, Df - t) * gamma_avg
    N_serv = unit["Ps"] + w_ftg + w_soil
    N_060 = 0.6 * (unit["P_dead"] + w_ftg + w_soil)
    delta = math.radians(2.0 / 3.0 * phi)
    kp = math.tan(math.radians(45.0 + phi / 2.0)) ** 2
    pp = 0.5 * kp * (lay["gamma_pcf"] / 1000.0) * Df ** 2 * L
    resist = N_060 * math.tan(delta) + 0.5 * pp
    H = unit["H_service"]
    return {"sliding_fs": resist / H if H > 0 else 99.0,
            "eccentricity_ft": unit["M_service"] / max(N_serv, 1e-9),
            "uplift_fs": (0.6 * (w_ftg + w_soil + unit["P_dead"])) / max(unit["W_uplift"], 1e-9),
            "passive_kips": pp, "base_friction_kips": N_060 * math.tan(delta)}
