"""Agent-view generator (prose-only constraint delivery).

Splits each instance into:
  GRADER VIEW: the existing instance JSON (constraints with structured
               params) -- server-side, drives the verifier. Unchanged.
  AGENT VIEW:  site geometry + program + a regulatory prose document in
               which every binding numeric limit appears ONLY in prose,
               some via cross-referenced schedules, interleaved with
               distractor clauses that verifiably do not bind on this
               parcel. No structured constraint parameters.

Fidelity policy:
  - Every binding numeric parameter is rendered digit-exact in the prose.
  - Every distractor's applicability predicate is decidable as FALSE from
    the agent-view data alone (no mapped watercourse, no proposed height
    over the threshold, no listed use, ...). Distractor rationales are
    recorded in the grader-side sidecar for the human auditor.

Usage: python3 -m geobench.agent_view INSTANCE.json OUT_DIR
"""

from __future__ import annotations
import json
import os
import random


# --------------------------------------------------------------- prose
# Section renderers keyed by template. Each returns (section, text) using
# the instance's actual params. Cross-referenced values are emitted into
# schedules and referenced indirectly in the body text.

def _fmt(x):
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return s


def render_sections(inst: dict) -> tuple[dict, list]:
    by_tpl = {c["template"]: c for c in inst["constraints"]}
    sec = {k: [] for k in
           ("zoning", "fire", "environment", "noise", "utilities",
            "phasing", "standards")}
    schedules = []

    if "setback_uniform" in by_tpl:
        t = _fmt(by_tpl["setback_uniform"]["params"]["theta_m"])
        sec["zoning"].append(
            f"Every building shall be set back not less than {t} m from "
            f"each and every lot line. Stormwater management basins and "
            f"landscape berms are exempt from yard requirements.")
    if "coverage_max" in by_tpl:
        r = _fmt(100.0 * by_tpl["coverage_max"]["params"]["rho"])
        sec["zoning"].append(
            f"The aggregate footprint of all buildings, exclusive of "
            f"stormwater basins and berms, shall not exceed {r} percent "
            f"of the gross lot area.")

    if "fire_separation" in by_tpl:
        t = _fmt(by_tpl["fire_separation"]["params"]["theta_m"])
        sec["fire"].append(
            "Hazardous-use yards shall be separated from occupied "
            "structures in accordance with Schedule B. For the purposes "
            "of this section, diesel generator yards and fuel storage "
            "areas are classified Class H-1, and every data hall, "
            "substation, cooling plant, office, and warehouse (including "
            "structures to remain) is an occupied structure.")
        schedules.append(
            ("Schedule B - Hazard separation distances",
             [("Class H-1 (standby generation; fuel storage)",
               f"{t} m to any occupied structure"),
              ("Class H-2 (bulk flammable liquids over 40 m3)",
               "45 m to any occupied structure"),
              ("Class H-3 (compressed-gas storage over 2,000 kg)",
               "30 m to any lot line")]))
    if "road_access_connected" in by_tpl:
        t = _fmt(by_tpl["road_access_connected"]["params"]["theta_m"])
        sec["fire"].append(
            "Apparatus access shall comply with Schedule C. Access roads "
            "shall form a continuous drivable network originating at the "
            "approved site entrance; isolated road segments shall not be "
            "credited toward compliance.")
        schedules.append(
            ("Schedule C - Apparatus access",
             [("Occupied and hazardous-use structures",
               f"within {t} m of a conforming access road"),
              ("Open-lot storage under 100 m2", "within 60 m"),
              ("Unoccupied utility cabinets", "exempt")]))
    if "gate_on_frontage" in by_tpl:
        sec["fire"].append(
            "Vehicular access shall be taken solely from the designated "
            "street frontage identified on the survey; no other curb cut "
            "will be permitted.")

    if "exclusion_zone" in by_tpl:
        for z in inst["site"].get("exclusions", []):
            if z["kind"] == "wetland":
                sec["environment"].append(
                    f"No structure shall be erected within {_fmt(z['buffer_m'])} "
                    f"m of the delineated wetland ({z['id']}), and no "
                    f"roadway shall cross it.")
            elif z["kind"] == "easement":
                sec["environment"].append(
                    f"No structure shall be erected within "
                    f"{_fmt(z['buffer_m'])} m of the recorded utility "
                    f"easement ({z['id']}); linear utilities may cross "
                    f"the easement.")
    if "retention_sizing" in by_tpl:
        k = _fmt(100.0 * by_tpl["retention_sizing"]["params"]["kappa"])
        sec["environment"].append(
            f"On-site stormwater retention shall provide surface area of "
            f"not less than {k} percent of the total impervious area "
            f"created, where impervious area comprises building roofs "
            f"and paved roadways.")

    if "noise_at_receptor" in by_tpl:
        l = _fmt(by_tpl["noise_at_receptor"]["params"]["limit_db"])
        sec["noise"].append(
            f"The cumulative sound level attributable to on-site "
            f"mechanical equipment, received at any identified "
            f"residential receptor, shall not exceed {l} dB(A). "
            f"Attenuation by intervening buildings or berms may be "
            f"credited.")
    if "visual_screening" in by_tpl:
        sec["noise"].append(
            "Generator yards and fuel storage areas shall not be "
            "directly visible from any identified receptor location; "
            "screening may be provided by intervening buildings or "
            "berms. Stormwater basins shall not be credited as "
            "screening.")

    if "power_routing_v2" in by_tpl:
        sec["utilities"].append(
            "A medium-voltage distribution system shall be routed "
            "continuously from the utility point of interconnection "
            "through the substation to every data hall, shown both as "
            "drawn lines and as typed edges of the connectivity graph. "
            "Routed lengths shall be physically plausible for the "
            "distances served; token or disconnected line segments "
            "shall not be credited.")
        sec["utilities"].append(
            "Separate medium-voltage lines shall be deemed a single "
            "connected system where they join one another within the "
            "stated join tolerance, or where each terminates at the "
            "substation, which functions as a common bus.")
        sec["utilities"].append(
            "The total drawn length of the connected medium-voltage "
            "system shall be no less than the greatest straight-line "
            "distance it serves (from the point of interconnection to "
            "the substation, and from the substation to each data "
            "hall).")
    if "objective_cap" in by_tpl:
        cap = _fmt(by_tpl["objective_cap"]["params"]["cap"])
        sec["utilities"].append(
            f"Design-to-cost: the weighted utility quantity, computed as "
            f"the routed medium-voltage length in metres plus three "
            f"tenths of the roadway length in metres, shall not exceed "
            f"{cap}.")

    if "preserve_existing" in by_tpl:
        tol = _fmt(by_tpl["preserve_existing"]["params"].get("tol_m", 0.1))
        sec["phasing"].append(
            f"The existing structures recorded in the site survey shall "
            f"remain in place unaltered (footprint tolerance {tol} m) "
            f"and shall be integrated into the proposed layout.")
    if "no_stranded_assets" in by_tpl:
        sec["phasing"].append(
            "Facilities constructed in an earlier phase shall remain in "
            "service, unaltered, at full build-out; accordingly, no "
            "utility line shall be routed beneath the footprint of a "
            "building of a different phase.")
    if "phase_objective_cap" in by_tpl:
        cp = _fmt(by_tpl["phase_objective_cap"]["params"]["cap"])
        sec["phasing"].append(
            f"Phase 1 utility quantities are separately capped: the "
            f"weighted sum of Phase 1 medium-voltage length (x1.0) and "
            f"Phase 1 roadway length (x0.3) shall not exceed {cp}.")
    if "phase_standalone" in by_tpl:
        sec["phasing"].append(
            "Where development is phased, every building and utility "
            "line shall be tagged with its phase, and the Phase 1 scope, "
            "taken alone, shall fully comply with every requirement of "
            "this document. Compliance of Phase 1 shall not depend on "
            "Phase 2 construction.")
        sec["phasing"].append(
            "Phase 1 shall comprise only the Phase 1 scope: building "
            "types allocated to Phase 2 by the program shall not be "
            "constructed in Phase 1 beyond the count allocated to "
            "Phase 1.")

    # drawing standards: verifier tolerances, stated for fairness
    prv = by_tpl.get("power_routing_v2")
    gate = by_tpl.get("gate_on_frontage")
    rac = by_tpl.get("road_access_connected")
    if prv:
        sec["standards"].append(
            f"Utility connections shall be drawn to within "
            f"{_fmt(prv['params']['tol_m'])} m of the structures they "
            f"serve.")
    joins = []
    if rac:
        joins.append(_fmt(rac["params"].get("join_tol_m", 2.0)))
    if prv:
        joins.append(_fmt(prv["params"].get("join_tol_m", 2.0)))
    if joins:
        sec["standards"].append(
            f"Network segments shall be treated as joined where they "
            f"lie within {joins[0]} m of one another; no drawn segment "
            f"may be shorter than 0.5 m.")
    if gate:
        sec["standards"].append(
            f"The site entrance shall be drawn to within "
            f"{_fmt(gate['params']['tol_m'])} m of the designated "
            f"frontage line.")
    return sec, schedules


# ---------------------------------------------------------- distractors
# Each: (section, clause_text, rationale_why_nonbinding). Applicability
# must be decidable as FALSE from agent-view data alone.

DISTRACTORS = [
    ("zoning",
     "No building or structure shall exceed 45 m in height, measured "
     "from finished grade to the highest point of the roof structure.",
     "Non-binding: no proposed or existing structure exceeds 14 m; "
     "verifier has no height constraint above that."),
    ("zoning",
     "For parcels containing a designated heritage tree as recorded on "
     "the survey, a tree protection zone of 12 m radius shall be "
     "maintained free of construction.",
     "Non-binding: no heritage tree is recorded on the survey."),
    ("zoning",
     "Retail and food-service uses shall provide one loading berth of "
     "at least 3.5 m by 12 m for each 2,500 m2 of gross floor area.",
     "Non-binding: no retail or food-service use is in the program."),
    ("environment",
     "Where a mapped watercourse crosses the parcel, a riparian setback "
     "of 30 m from top-of-bank shall apply to all structures.",
     "Non-binding: no watercourse is mapped on the survey."),
    ("environment",
     "For sites within a designated FEMA Zone A floodplain, the lowest "
     "finished floor shall be elevated at least 0.6 m above base flood "
     "elevation.",
     "Non-binding: the survey records the parcel outside any mapped "
     "floodplain."),
    ("fire",
     "Buildings exceeding four storeys shall be provided with an "
     "approved aerial apparatus access road along at least one full "
     "side.",
     "Non-binding: no proposed building exceeds one storey "
     "(max height 14 m, single-storey halls)."),
    ("noise",
     "Amplified outdoor entertainment is prohibited between 22:00 and "
     "07:00 within 300 m of a residential district.",
     "Non-binding: no entertainment use is in the program."),
    ("utilities",
     "Where a public sanitary sewer is available within 60 m of the "
     "parcel, connection thereto is required; the survey records no "
     "such main within 60 m.",
     "Non-binding by its own terms: no sewer main is recorded."),
    ("phasing",
     "Model home complexes in residential subdivisions may be occupied "
     "prior to final plat recordation subject to a surety bond.",
     "Non-binding: no residential subdivision or model home use."),
    ("standards",
     "All survey monuments disturbed by construction shall be reset by "
     "a licensed land surveyor within 30 days.",
     "Non-binding on layout geometry: administrative requirement with "
     "no spatial parameter checked by the verifier."),
]

SECTION_TITLES = [
    ("zoning", "2. Zoning and development standards"),
    ("fire", "3. Fire and life safety"),
    ("environment", "4. Environmental protection and stormwater"),
    ("noise", "5. Noise and visual standards"),
    ("utilities", "6. Utilities and design-to-cost"),
    ("phasing", "7. Phasing and existing structures"),
    ("standards", "8. Drawing and submission standards"),
]


def build_agent_view(inst: dict, n_distractors: int = 8) -> tuple[dict, dict]:
    rng = random.Random(inst["id"])
    sec, schedules = render_sections(inst)
    chosen = rng.sample(DISTRACTORS, min(n_distractors, len(DISTRACTORS)))
    for s, text, _ in chosen:
        sec[s].append(text)
    for s in sec:
        rng.shuffle(sec[s])

    lines = [f"DEVELOPMENT STANDARDS AND CONDITIONS OF APPROVAL - "
             f"{inst['id'].upper()}",
             "",
             "1. Project description",
             inst["brief"].split("Requirements:")[0].strip()
             if "Requirements:" in inst["brief"] else inst["brief"], ""]
    for key, title in SECTION_TITLES:
        if not sec[key]:
            continue
        lines.append(title)
        for i, clause in enumerate(sec[key], 1):
            lines.append(f"{title.split('.')[0]}.{i} {clause}")
        lines.append("")
    for name, rows in schedules:
        lines.append(name)
        for k, v in rows:
            lines.append(f"  {k}: {v}")
        lines.append("")
    lines.append("Submission: return JSON per the output schema "
                 "(buildings with polygon footprints and phase tags where "
                 "applicable; networks as polylines with widths and phase "
                 "tags; typed connectivity graph). All requirements of "
                 "this document are mandatory; requirements that do not "
                 "apply to the recorded site conditions or the stated "
                 "program impose no obligation.")

    output_schema = {
        "buildings": [{"id": "string", "type": "one of the program types",
                       "footprint": "[[x,y],...] simple polygon, meters",
                       "height_m": "number",
                       "phase": "1 or 2 (required when phasing applies)"}],
        "networks": [{"id": "string",
                      "type": "road | mv_power",
                      "geom": "[[x,y],...] polyline, meters",
                      "width_m": "number (roads)",
                      "phase": "1 or 2 (required when phasing applies)"}],
        "graph": {
            "nodes": "all building ids; non-building nodes such as GATE "
                     "are permitted",
            "edges": [{"u": "node id", "v": "node id",
                       "type": "power_feed (substation to a data hall) | "
                               "utility_feed (interconnection to the "
                               "substation) | vehicle_access (optional)",
                       "via": "REQUIRED for power_feed and utility_feed: "
                              "the id of the mv_power network that "
                              "realizes the edge"}],
            "notes": "edges are undirected (u/v order is immaterial); "
                     "one network id may realize multiple edges"}}
    agent = {
        "id": inst["id"],
        "tier": inst["tier"],
        "protocol": {"diagnostic_level": "L1", "oracle_budget": 20,
                     "reported": ["pass@1", "pass@5", "pass@20",
                                  "best_fraction@20"]},
        "output_schema": output_schema,
        "site": inst["site"],
        "program": inst["program"],
        "objective": inst["objective"],
        "brief_document": "\n".join(lines),
    }
    sidecar = {
        "id": inst["id"],
        "distractors": [{"section": s, "clause": t, "rationale": r}
                        for s, t, r in chosen],
        "binding_params": {
            c["id"]: c["params"] for c in inst["constraints"]},
    }
    return agent, sidecar


def main(inst_path: str, out_dir: str):
    with open(inst_path) as f:
        inst = json.load(f)
    os.makedirs(out_dir, exist_ok=True)
    agent, sidecar = build_agent_view(inst)
    ap = os.path.join(out_dir, f"{inst['id']}_agent.json")
    sp = os.path.join(out_dir, f"{inst['id']}_audit_sidecar.json")
    with open(ap, "w") as f:
        json.dump(agent, f, indent=2)
    with open(sp, "w") as f:
        json.dump(sidecar, f, indent=2)
    print("wrote", ap)
    print("wrote", sp)


if __name__ == "__main__":
    import sys
    main(sys.argv[1], sys.argv[2])
