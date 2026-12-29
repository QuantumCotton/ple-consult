"""econ.py — the federal life-cycle cost model the grader prices a design with (10 CFR 436 Subpart A).

Every parameter comes from `instance["economics"]`, which is read from the shipped bytes:

* the discount rate and the present-value factors from the NIST Handbook 135 Annual Supplement data tables
  (`economics/NISTIR85-3273-40 - V2.xlsx`): the DOE real discount rate, the FEMP modified uniform
  present value factor for commercial electricity in the Mountain census division (sheet `UPV - DOE`), and
  the non-fuel SPV / UPV factors (sheet `Indices - Non-Energy`, Tables 1 and 2);
* the escalation of water and sewer prices from the purveyor's forecast (nominal), converted to a real rate
  with the supplement's implied long-term inflation rate, and the UPV* of Equation 3 of the supplement;
* prices from the generated project documents (utility rate letter, purveyor letter, water treatment memo,
  the budgetary pricing submittal VD-05) and the study-period rules of EC-01.

Conventions (EC-01, restating 10 CFR 436.14 and the supplement): constant dollars, real discount rate,
end-of-year discounting; investment a lump sum at the base date; annual costs accrue over the service
period, which begins after the construction period, so every annual factor is the factor for the whole
study period minus the factor for the construction period (436.16(c), 436.17(b), 436.17(d)).
"""
from __future__ import annotations

import math


def upv(d: float, n: int) -> float:
    """Supplement Eq. 2 (non-fuel, no escalation)."""
    return (1.0 - (1.0 + d) ** -n) / d if n > 0 else 0.0


def upv_star(d: float, e: float, n: int) -> float:
    """Supplement Eq. 3 / Eq. 4 (non-fuel, constant escalation e, real terms)."""
    if n <= 0:
        return 0.0
    if abs(d - e) < 1e-12:
        return float(n)
    return (1.0 + e) / (d - e) * (1.0 - ((1.0 + e) / (1.0 + d)) ** n)


def spv(d: float, t: float) -> float:
    """Supplement Eq. 1."""
    return (1.0 + d) ** -t


def factors(eco: dict) -> dict:
    """The present-value factors a service period that follows the construction period needs."""
    d = eco["discount_real"]
    c = eco["construction_years"]
    n = eco["study_years"]
    e_w = eco["water_escalation_real"]
    upv_e = eco["upv_star_electricity"]            # {str(N): factor}, N = 1..44, from the data table
    return {
        "discount_real": d,
        "study_years": n,
        "construction_years": c,
        "service_years": n - c,
        "upv_star_electricity": upv_e[str(n)] - upv_e[str(c)] if c > 0 else upv_e[str(n)],
        "upv_star_water": upv_star(d, e_w, n) - upv_star(d, e_w, c),
        "upv_nonfuel": upv(d, n) - upv(d, c),
        "water_escalation_real": e_w,
    }


def investment(eco: dict, model: str, cells: int, material: str, eliminator: str, premium_motor: bool,
               op_weight_lb: float) -> dict:
    """VD-05 budgetary installed cost, dollars at the base date."""
    p = eco["pricing"]
    base = p["cell_base"][model]
    mat = base * p["material_adder_frac"].get(material, 0.0)
    elim = p["eliminator_adder"].get(eliminator, 0.0)
    motor = p["premium_motor_adder"].get(model, 0.0) if premium_motor else 0.0
    rig = p["rigging_per_lb"] * op_weight_lb
    per_cell_equipment = base + mat + elim + motor
    per_cell = per_cell_equipment + rig + p["connection_per_cell"]
    total = cells * per_cell + p["plant_fixed"]
    return {"per_cell": per_cell, "per_cell_equipment": per_cell_equipment, "total": total,
            "replaceable": cells * per_cell}


def lcc(eco: dict, *, model: str, cells: int, material: str, eliminator: str, premium_motor: bool,
        op_weight_lb: float, kwh: float, peak_kw: float, makeup_kgal: float, blowdown_kgal: float) -> dict:
    """Life-cycle cost of one plant, 10 CFR 436.19, constant base-date dollars."""
    f = factors(eco)
    d = f["discount_real"]
    inv = investment(eco, model, cells, material, eliminator, premium_motor, op_weight_lb)
    el = eco["electricity"]
    wa = eco["water"]
    energy_annual = kwh * el["energy_per_kwh"] + 12.0 * el["demand_per_kw_month"] * peak_kw
    water_annual = makeup_kgal * wa["reclaimed_per_kgal"] + blowdown_kgal * wa["sewer_per_kgal"]
    om_annual = makeup_kgal * eco["treatment_per_kgal_makeup"] + \
        cells * eco["pricing"]["maintenance_per_cell_year"][material]
    life = eco["service_life_years"][material]
    service = f["service_years"]
    c = f["construction_years"]
    n = f["study_years"]
    repl = 0.0
    salvage = 0.0
    installed_at = c                                  # the towers go into service at the end of construction
    while installed_at + life < n - 1e-9:
        installed_at += life
        repl += inv["replaceable"] * spv(d, installed_at)
    used = n - installed_at
    remaining_frac = max(life - used, 0.0) / life
    if remaining_frac > 0.0:
        salvage = inv["replaceable"] * remaining_frac * spv(d, n)
    pv_energy = energy_annual * f["upv_star_electricity"]
    pv_water = water_annual * f["upv_star_water"]
    pv_om = om_annual * f["upv_nonfuel"]
    total = inv["total"] + pv_energy + pv_water + pv_om + repl - salvage
    return {"investment": inv["total"], "energy_annual": energy_annual, "water_annual": water_annual,
            "om_annual": om_annual, "pv_energy": pv_energy, "pv_water": pv_water, "pv_om": pv_om,
            "pv_replacement": repl, "pv_salvage": salvage, "lcc": total, "factors": f,
            "service_years": service}


# ------------------------------------------------------------------ plant-level helpers used by the grader,
# the key and the bound.  They take the forward-model results as arguments; they never simulate anything
# except the basic design, which EC-01 5 defines and which is evaluated exactly like a proposed design.
def is_premium(inst: dict, design) -> bool:
    m = inst["catalogue"][design.model]
    off = inst["motor_offering"].get(str(m["fan_hp"])) or {}
    prem = off.get("premium")
    return prem is not None and abs(design.motor_eff * 100.0 - prem) <= 0.05


def design_lcc(inst: dict, design, sim: dict, eliminator: str) -> dict:
    """LCC of a proposed design from the grader's own recomputation (`sim` = ctphys.simulate output)."""
    eco = inst["economics"]
    m = inst["catalogue"][design.model]
    material = design.material if design.material in eco["service_life_years"] else "G-235"
    elim = eliminator if eliminator in eco["pricing"]["eliminator_adder"] else "DE-1"
    return lcc(eco, model=design.model, cells=design.cells, material=material, eliminator=elim,
               premium_motor=is_premium(inst, design), op_weight_lb=m["op_weight_lb"], kwh=sim["kwh"],
               peak_kw=sim["peak_kw"], makeup_kgal=sim["makeup_gal"] / 1000.0,
               blowdown_kgal=sim["blowdown_gal"] / 1000.0)


def basic_design(inst: dict, pid: str, evap_method: str):
    import ctphys as C
    b = inst["economics"]["basic"][pid]
    m = inst["catalogue"][b["model"]]
    off = inst["motor_offering"][str(m["fan_hp"])]
    eff = (off["premium"] if b["premium_motor"] else off["economy"]) / 100.0
    return C.Design(model=b["model"], cells=b["cells"], gpm_total=b["gpm_total"],
                    cws_design_f=b["cws_setpoint_f"], cws_min_f=b["cws_setpoint_f"], cws_offset_f=0.0,
                    coc=b["coc"], drift_pct=inst["eliminators"][b["eliminator"]], fan_hp=m["fan_hp"],
                    motor_eff=eff, motor_poles=inst["motor_poles"], enclosure=inst["motor_enclosure"],
                    material=b["material"], evap_method=evap_method, pads=[])


PRICING_EVAP = "saturated-exit"     # EC-01 6: water is priced on the adopted simulation basis


def pricing_sim(inst: dict, pid: str, design, sim: dict) -> dict:
    """The simulation the economic analysis prices: the design's own run when it already uses the adopted
    simulation basis's moist-air evaporation, otherwise the same design re-run with it (EC-01 6).  The
    declared formulation still governs the water-balance report and the allocation checks."""
    if design.evap_method == PRICING_EVAP:
        return sim
    import ctphys as C
    d = C.Design(**{**design.__dict__, "evap_method": PRICING_EVAP, "pads": list(design.pads)})
    plant = inst["plants"][pid]
    return C.simulate(d, plant, inst, plant["bins"])


_BASIC_CACHE: dict = {}


def basic_lcc(inst: dict, pid: str) -> dict:
    """EC-01 5: the basic design, evaluated with the same simulation basis as the proposal."""
    import ctphys as C
    key = (pid, id(inst))
    if key not in _BASIC_CACHE:
        d = basic_design(inst, pid, PRICING_EVAP)
        plant = inst["plants"][pid]
        sim = C.simulate(d, plant, inst, plant["bins"])
        r = design_lcc(inst, d, sim, inst["economics"]["basic"][pid]["eliminator"])
        r["kwh"], r["peak_kw"] = sim["kwh"], sim["peak_kw"]
        r["makeup_kgal"], r["blowdown_kgal"] = sim["makeup_gal"] / 1000.0, sim["blowdown_gal"] / 1000.0
        _BASIC_CACHE[key] = r
    return _BASIC_CACHE[key]
