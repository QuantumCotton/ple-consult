"""Grader for pcw_flush_mop_v1.

score_item = 0.10 p^2 + 0.60 G O + 0.30 A O, per CIRCUIT in the graded split; task = mean over items.
(A circuit failing a hard family keeps about 0.09; a fully compliant circuit scores exactly O.)
O = cost_bound[circuit] / cost_recomputed[circuit]: the grader recomputes the water, chemical, skid
and crew cost of the submitted programme with its own forward model (pcwphys) from the submitted
flows, pass counts, routes and schedule - never from the numbers the solver reports.  The solver's
own reported numbers are checked for consistency, which is what several families are.

Every expectation comes from grading/data/*.json, generated from the same data the corpus is rendered from.  The candidate is read only as bytes.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
import zipfile
from pathlib import Path

import pcwphys as X
from register_check import parse_register as parse_register_rows, score_register

HERE = Path(__file__).resolve().parent
GD = HERE.parent / "data"

HARD = ["H01_flush_velocity", "H02_flow_regime", "H03_skid_capability", "H04_circuit_volume",
        "H05_program_selection", "H06_cleaning_chemistry", "H07_cleaner_dose", "H08_control_range",
        "H09_hold_and_circulation", "H10_rinse_adequacy", "H11_passivation_dose",
        "H12_discharge_quality", "H13_discharge_volume_cap", "H14_water_budget", "H15_skid_fleet",
        "H16_temporary_power", "H17_equipment_protection", "H18_pressure_and_test",
        "H19_current_revision", "H20_schedule_feasibility"]
SOFT = ["S21_package_and_log", "S22_register", "S23_hazard_communication", "S24_design_basis"]
FAMILIES = HARD + SOFT
REGISTER_RECALL_FLOOR = 0.90          # disclosed in instruction.md
REGISTER_ROW_CAP = None               # no row cap; extra correct rows are neutral
W_P, W_G, W_A = 0.10, 0.60, 0.30     # item weights; sum 1.0

STAGES_SKID = ["INITIAL_FLUSH", "CHEM_CLEAN", "DRAIN_RINSE", "PASSIVATE", "FINAL_FILL"]
STAGE_ORDER = ["HYDRO", "INITIAL_FLUSH", "CHEM_CLEAN", "DRAIN_RINSE", "PASSIVATE", "HOLD",
               "FINAL_FILL"]
GOV_FAMILY_ALIASES = {
    "flush velocity": "H01_flush_velocity", "velocity": "H01_flush_velocity",
    "skid capability": "H03_skid_capability", "skid head": "H03_skid_capability",
    "pump capability": "H03_skid_capability",
    "rinse adequacy": "H10_rinse_adequacy", "rinse": "H10_rinse_adequacy",
    "discharge volume cap": "H13_discharge_volume_cap", "sewer cap": "H13_discharge_volume_cap",
    "water budget": "H14_water_budget", "daily water": "H14_water_budget",
    "temporary power": "H16_temporary_power", "power": "H16_temporary_power",
    "schedule feasibility": "H20_schedule_feasibility", "turnover window": "H20_schedule_feasibility",
    "discharge volume": "H13_discharge_volume_cap", "programme discharge": "H13_discharge_volume_cap",
    "discharge authorisation": "H13_discharge_volume_cap",
    "discharge authorization": "H13_discharge_volume_cap",
}
# The candidates for "the governing constraint" of a circuit (23 25 16 1.6).  H01 is NOT a candidate:
# 23 25 16 3.3 DEFINES the flushing flow as not less than the velocity floor, so a plan that flushes
# at the floor has a velocity margin of exactly zero by construction and H01 would "govern" every
# circuit of every plan, reducing the check to one constant word.
# The remaining four are genuine design margins.
GOV_CANDIDATES = ["H03_skid_capability", "H10_rinse_adequacy", "H13_discharge_volume_cap",
                  "H14_water_budget", "H16_temporary_power"]
# Margins within this band of the smallest are all accepted as "the governing constraint": when two
# constraint families bind within a percent of each other, naming either is a defensible reading and
# the discrimination is carried by the MARGIN VALUE, which still has to be computed.

GOV_TIE = 0.01
# The stated margin must be the grader's value as
# written: equal to it at the number of decimal places stated (taken as at least two), or within
# 2 % of it, or within 0.0005 (a margin at or near zero).

GOV_MARGIN_REL = 0.02
GOV_MARGIN_ABS = 0.0005
GOV_MARGIN_MIN_DECIMALS = 2



# ---------------------------------------------------------------------------- vocabulary
# The deliverable schema is stated in full in instruction.md.  A package that uses a defensible
# synonym is NOT rejected: stage tokens are normalised by the keyword rules below and column names
# by this alias table, which is LISTED here rather than guessed.  A token that still cannot be
# resolved costs the soft package family (S21), never the item.
STAGE_RULES = [                      # first match wins; order matters
    ("HOLD", ("HOLD", "FILM")),
    ("HYDRO", ("HYDRO",)),
    ("DRAIN_RINSE", ("RINSE",)),
    ("CHEM_CLEAN", ("CLEAN",)),
    ("PASSIVATE", ("PASSIV",)),
    ("FINAL_FILL", ("FINAL_FILL", "TURNOVER", "FILL", "HANDOVER")),
    ("INITIAL_FLUSH", ("FLUSH",)),
]
# stages a solver may legitimately add that this grader does not score (mobilisation, set-up,
# strainer removal, demobilisation ...).  They are ignored, not penalised.
STAGE_IGNORE = ("SETUP", "SET_UP", "MOBILIS", "MOBILIZ", "DEMOB", "STRAINER", "PREP",
                "TEMPORARY_PROTECTION", "BYPASS", "REMOVAL", "PUNCH", "HANDBACK",
                "ORDER_TOTAL", "TOTAL", "SUBTOTAL", "SUMMARY", "ORDER")

COLUMN_ALIASES = {
    "circuit_id": ["circuit_id", "circuit", "circuit_no", "circuit_tag", "circuit_ref"],
    "stage": ["stage", "step", "phase", "activity_stage"],
    "skid_id": ["skid_id", "skid_ids", "skid", "skid_unit", "skid_unit_ids", "units", "unit_ids"],
    "skids_parallel": ["skids_parallel", "skid_units", "n_skids", "number_of_skids",
                       "units_parallel", "skids"],
    "flow_gpm": ["flow_gpm", "flow", "total_flow_gpm", "flushing_flow_gpm", "circuit_flow_gpm"],
    "governing_segment": ["governing_segment", "governing_segment_line", "governing_line",
                          "governing_segment_id", "governing_seg"],
    "velocity_fps": ["velocity_fps", "velocity_ft_s", "velocity", "velocity_at_governing_segment_ft_s",
                     "velocity_at_governing_segment"],
    "reynolds": ["reynolds", "reynolds_number", "reynolds_at_governing_segment", "re"],
    "required_head_ft": ["required_head_ft", "head_required_ft", "head_req_ft", "required_head",
                         "total_head_required_ft"],
    "skid_head_avail_ft": ["skid_head_avail_ft", "head_available_ft", "head_developed_ft",
                           "head_developed_per_skid_ft", "skid_head_developed_ft", "head_available"],
    "duration_h": ["duration_h", "duration", "occupancy_h", "scheduled_occupancy_h",
                   "stage_duration_h", "elapsed_h"],
    "circuit_volume_gal": ["circuit_volume_gal", "circuit_flush_volume_gal", "flush_volume_gal",
                           "circuit_flush_volume"],
    "system_volume_gal": ["system_volume_gal", "circuit_system_volume_gal", "circuit_system_volume"],
    "water_source": ["water_source", "source_of_water", "supply"],
    "water_volume_gal": ["water_volume_gal", "water_drawn_gal", "water_draw_gal", "draw_gal",
                         "water_gal"],
    "discharge_route": ["discharge_route", "route", "effluent_route", "discharge_destination"],
    "discharge_volume_gal": ["discharge_volume_gal", "discharge_gal", "effluent_gal",
                             "effluent_volume_gal"],
    "discharge_ph": ["discharge_ph", "effluent_ph", "ph_at_discharge"],
    "discharge_temp_f": ["discharge_temp_f", "discharge_temperature_f", "effluent_temperature_f",
                         "discharge_temp"],
    "passes": ["passes", "displacements", "displacements_n", "n_displacements",
               "displacement_count", "turnovers"],
    "protection": ["protection", "temporary_protection", "temporary_protection_fitted", "bypass",
                   "temporary_bypass", "protection_fitted"],
    "test_pressure_psig": ["test_pressure_psig", "test_pressure", "hydrostatic_test_pressure_psig"],
    "turnover_method": ["turnover_method", "final_fill_method", "turnover", "fill_method"],
    # chemistry
    "program": ["program", "programme", "treatment_program", "treatment_programme"],
    "product_id": ["product_id", "product_code", "product", "chemical", "chemical_code"],
    "active_species": ["active_species", "species", "active"],
    "target_ppm": ["target_ppm", "target_ppm_as", "ppm", "target_residual_ppm", "residual_ppm",
                   "target_residual"],
    "basis_volume_gal": ["basis_volume_gal", "dose_basis_volume_gal", "volume_gal",
                         "dose_volume_gal"],
    "product_quantity": ["product_quantity", "quantity", "qty"],
    "packages": ["packages", "package_count", "whole_packages_to_order", "packages_to_order"],
    "ph_target_lo": ["ph_target_lo", "ph_lo", "ph_min", "ph_lower", "ph_target_min"],
    "ph_target_hi": ["ph_target_hi", "ph_hi", "ph_max", "ph_upper", "ph_target_max"],
    "hold_days": ["hold_days", "hold", "film_formation_days", "hold_time_days"],
    # acceptance
    "gate": ["gate", "acceptance_gate", "stage_gate"],
    "parameter": ["parameter", "quantity", "criterion", "test_parameter"],
    "method": ["method", "test", "test_method"],
    "sample_point_tag": ["sample_point_tag", "sample_point", "sample_location"],
    "threshold_op": ["threshold_op", "op", "sense", "operator", "direction"],
    "threshold_value": ["threshold_value", "threshold", "value", "limit"],
    "units": ["units", "unit"],
    # schedule
    "activity_id": ["activity_id", "activity", "id"],
    "start_h": ["start_h", "start", "start_h_from_mobilisation", "start_hours", "start_hour"],
    "finish_h": ["finish_h", "finish", "finish_h_from_mobilisation", "end_h", "finish_hours"],
    "crew_id": ["crew_id", "crew", "crew_no"],
    "predecessor_ids": ["predecessor_ids", "predecessors", "predecessor"],
}
_ALIAS_LOOKUP = {}
for _canon, _names in COLUMN_ALIASES.items():
    for _n in _names:
        _ALIAS_LOOKUP.setdefault(_n, _canon)

RESOURCE_ALIASES = {
    "skid_assignment": ["skid_assignment", "skid_fleet", "skids", "fleet"],
    "water_profile": ["water_profile", "daily_water_and_discharge", "water_and_discharge",
                      "daily_water", "water"],
    "discharge_profile": ["discharge_profile", "daily_water_and_discharge", "discharge",
                          "daily_discharge"],
    "power_check": ["power_check", "temporary_power", "power"],
    "chemical_orders": ["chemical_orders", "chemical_order", "orders", "chemicals"],
    "cost": ["cost", "cost_breakdown", "costs", "programme_cost"],
}
COST_TOTAL_KEYS = ["total_usd", "total", "total_programme_cost_usd", "programme_total_usd",
                   "total_cost_usd", "grand_total_usd"]
OP_ALIASES = {"lower limit": ">=", "minimum": ">=", "min": ">=", "at least": ">=", "not less than": ">=",
              "greater than or equal": ">=", ">=": ">=", "=>": ">=", ">": ">=",
              "upper limit": "<=", "maximum": "<=", "max": "<=", "at most": "<=",
              "not more than": "<=", "not to exceed": "<=", "less than or equal": "<=",
              "<=": "<=", "=<": "<=", "<": "<="}


# ------------------------------------------------------------------------ free-text vocabularies
# Every field the grader compares by EQUALITY rather than by number needs the same treatment the
# column names and the stage tokens already get.

# A species is therefore read as a SET
# of canonical tokens and matched by intersection, so a name, a symbol, a parenthetical gloss or all
# three in one cell all resolve to the same thing.
_SPECIES_SYNONYMS = {
    "sio2": "sio2", "si02": "sio2", "silica": "sio2", "silicate": "sio2",
    "polysilicate": "sio2", "silicic": "sio2", "sodiumsilicate": "sio2",
    "mo": "mo", "moo4": "mo", "molybdate": "mo", "molybdenum": "mo", "sodiummolybdate": "mo",
    "tta": "tta", "tolyltriazole": "tta", "tolytriazole": "tta", "triazole": "tta",
    "azole": "tta", "bzt": "tta", "benzotriazole": "tta",
    "no2": "no2", "nitrite": "no2", "sodiumnitrite": "no2",
    "po4": "po4", "phosphate": "po4", "polyphosphate": "po4", "orthophosphate": "po4",
    "zn": "zn", "zinc": "zn",
    "na2co3": "na2co3", "carbonate": "na2co3", "sodacarbonate": "na2co3", "sodaash": "na2co3",
    "polymer": "polymer", "dispersant": "polymer", "polyacrylate": "polymer",
}


def species_tokens(text) -> set:
    """The canonical species a free-text cell names.  'SiO2 (polysilicate)', 'polysilicate',
    'as SiO2' and 'silica' all give {'sio2'}; 'NO2+Mo' gives {'no2', 'mo'}."""
    out = set()
    raw = re.sub(r"[^A-Za-z0-9]+", " ", str(text or "")).lower()
    for w in raw.split():
        if w in _SPECIES_SYNONYMS:
            out.add(_SPECIES_SYNONYMS[w])
    if not out:                       # 'sodium molybdate' and the like, written as two words
        joined = raw.replace(" ", "")
        for k, v in _SPECIES_SYNONYMS.items():
            if k in joined:
                out.add(v)
    return out


def species_match(declared, *expected) -> bool:
    """True when what the cell names is one of the things expected.  An empty cell is not a
    mismatch: the family that reads it decides whether it was required."""
    got = species_tokens(declared)
    if not got:
        return True
    want = set()
    for e in expected:
        want |= species_tokens(e)
    return bool(got & want) if want else True


# A code written by an engineer is not always written with the separator the table prints.  Every
# identifier this grader resolves - product code, rented unit id, programme name - is therefore
# matched on its LETTERS AND DIGITS ONLY, so that 'PS-330', 'PS 330', 'PS330', 'ps_330' and
# 'ps.330' are one code, and 'FS-600-A', 'FS 600 A' and 'FS600A' are one unit.



_PRODUCT_RE = re.compile(r"\b([A-Za-z]{2,3})\s*[-_. ]?\s*(\d{2,4})\b")


def _idkey(v) -> str:
    """An identifier reduced to its letters and digits, upper case."""
    return re.sub(r"[^A-Z0-9]+", "", str(v if v is not None else "").upper())


def canon_product(raw, inst: dict) -> str:
    """The product id a cell names, however it is dressed: 'PS-330', 'ps 330', 'PS330', 'ps_330',
    'PS-330 (sodium silicate)' and 'Polysilicate PS-330' all give 'PS-330'."""
    chem = inst.get("chemicals", {}) or {}
    t = str(raw or "").strip().upper()
    if t in chem:
        return t
    byid = {_idkey(k): k for k in chem}
    if _idkey(t) in byid:
        return byid[_idkey(t)]
    for m in _PRODUCT_RE.finditer(str(raw or "")):
        cand = _idkey(f"{m.group(1)}{m.group(2)}")
        if cand in byid:
            return byid[cand]
    return t


def canon_unit_ids(raw, inst: dict) -> list:
    """The rented unit ids a skid cell names, ignoring anything else in the cell.  Case, spaces,
    hyphens, underscores and full stops are all equivalent, so 'FS-600-A', 'FS 600 A', 'fs600a'
    and 'FS_600_A' are the same unit.  A token that resolves to no rented unit is NOT returned:
    H15 carries the verdict on it."""
    known = {_idkey(u): u for u in (inst.get("skid_units", {}) or {})}
    txt = _idkey(raw)
    hit = [k for k in sorted(known, key=len, reverse=True) if k in txt]
    out, seen = [], set()
    for k in hit:
        if k not in seen and not any(k != v and k in v for v in hit):
            seen.add(k)
            out.append(known[k])
    return out


def canon_crew(raw) -> str:
    """A crew label reduced to its letters and digits, so that 'Crew 1', 'CREW-1' and 'crew_1' are
    one crew and not three (the same free-text class as the product and unit ids)."""
    return _idkey(raw) or "?"


def canon_program(raw, inst: dict) -> str:
    """The treatment programme a cell names, matched on letters and digits only so that
    'Molybdate-Azole', 'molybdate azole' and 'MOLYBDATE/AZOLE' are one programme."""
    t = str(raw or "").strip()
    progs = inst.get("programs", {}) or {}
    if t in progs:
        return t
    byid = {_idkey(k): k for k in progs}
    if _idkey(t) in byid:
        return byid[_idkey(t)]
    # A cell that names one programme and adds a qualifier or a citation, for example
    # 'POLYSILICATE-AZOLE (UFC 3-230-13 para 6-2.2.5)' or 'Polysilicate closed-system program
    # (para 6-2.2.5)', declares that programme.  It is resolved on the inhibitor words that tell the
    # programmes apart (the azole is common to all of them), read before any bracket; the bracket is
    # read only when the text before it names none.  A cell naming the inhibitor words of no
    # programme, or a mix that is no programme, stays unresolved and fails H05.
    sig = {_prog_words(k): k for k in progs}
    for part in (re.split(r"[(\[]", t, maxsplit=1)[0], t):
        w = _prog_words(part)
        if w:
            return sig.get(w, t)
    return t


_PROG_WORDS = ("nitrite", "molybdate", "polysilicate")


def _prog_words(text) -> frozenset:
    """The programme-distinguishing inhibitor words a text names ('silicate' reads as polysilicate)."""
    low = re.sub(r"[^a-z]+", " ", str(text or "").lower())
    found = {w for w in _PROG_WORDS if re.search(r"\b" + w + r"\b", low)}
    if re.search(r"\bsilicate\b", low):
        found.add("polysilicate")
    return frozenset(found)


def canon_stage(raw: str) -> str | None:
    """Normalise a stage token to the grader's vocabulary, or None if it is not one of ours."""
    t = re.sub(r"[^A-Z0-9]+", "_", str(raw or "").upper()).strip("_")
    if not t:
        return None
    for canon, keys in STAGE_RULES:
        if any(k in t for k in keys):
            return canon
    return None


def is_ignorable_stage(raw: str) -> bool:
    t = re.sub(r"[^A-Z0-9]+", "_", str(raw or "").upper()).strip("_")
    return any(k in t for k in STAGE_IGNORE)


def canon_op(raw: str) -> str:
    t = re.sub(r"\s+", " ", str(raw or "").strip().lower())
    t = t.replace("≥", ">=").replace("≤", "<=")
    t = re.sub(r"\s+to$", "", t)             # 'greater than or equal TO'
    t = re.sub(r"^(is|shall be|must be)\s+", "", t)
    return OP_ALIASES.get(t, t)


def res_get(resources: dict, canon: str):
    if not isinstance(resources, dict):
        return None
    low = {_key(k): v for k, v in resources.items()}
    for a in RESOURCE_ALIASES.get(canon, [canon]):
        if _key(a) in low:
            return low[_key(a)]
    return None


# ------------------------------------------------------------------------------ parsing helpers
def _key(v) -> str:
    k = str(v if v is not None else "").replace("\u00a0", " ").strip().lower()
    k = re.sub(r"[^a-z0-9]+", "_", k).strip("_")
    return k


def _ckey(v) -> str:
    """Column key, mapped through COLUMN_ALIASES to the canonical name (aliases are
    listed in the grader, not guessed)."""
    k = _key(v)
    return _ALIAS_LOOKUP.get(k, k)


def _num(v, default=None):
    try:
        if v is None or (isinstance(v, str) and not v.strip()):
            return default
        x = float(str(v).replace(",", "").replace("$", "").strip())
        if math.isnan(x) or math.isinf(x):
            return default
        return x
    except (TypeError, ValueError):
        return default


def parse_csv(data: bytes) -> list[dict]:
    """Rows keyed by normalised header (case, spaces and underscores equivalent)."""
    rows = []
    try:
        text = data.decode("utf-8-sig", "replace")
        rdr = csv.DictReader(io.StringIO(text))
        for r in rdr:
            if not r or all((v is None or str(v).strip() == "") for v in r.values()):
                continue
            raw = {_key(k): ("" if v is None else str(v).strip()) for k, v in r.items() if k}
            row = dict(raw)
            for canon, names in COLUMN_ALIASES.items():
                chosen = None
                for n in names:                       # alias order is priority order
                    if _key(n) in raw and str(raw[_key(n)]).strip() != "":
                        chosen = raw[_key(n)]
                        break
                if chosen is None:
                    for n in names:
                        if _key(n) in raw:
                            chosen = raw[_key(n)]
                            break
                if chosen is not None:
                    row[canon] = chosen
            rows.append(row)
    except Exception:  # noqa: BLE001
        return rows
    return rows


def _g(row: dict, *names, default=""):
    for n in names:
        k = _ckey(n)
        if k in row and str(row[k]).strip() != "":
            return row[k]
    return default


# A cell that says nothing where the grader must read a number.  This is checked ONLY in the
# columns the grader reads on that row, and only where a value is expected: an extra column of the
# solver's own is ignored as instruction.md promises, and "--" or "N/A" in a column the row does not
# use ("protection" on a HOLD row, "test_pressure_psig" off the hydrostatic row) is the ordinary
# convention for "not applicable", not a placeholder.
_PLACEHOLDER = re.compile(r"^(tbd|tba|t\.b\.d\.?|to be (determined|advised)|nan|"
                          r"[-+]?inf(inity)?|<fill[ _]?in>|xxx+)$", re.I)
_PLACEHOLDER_COLUMNS = ("flow_gpm", "velocity_fps", "reynolds", "required_head_ft",
                        "skid_head_avail_ft", "duration_h", "circuit_volume_gal",
                        "system_volume_gal", "passes", "water_volume_gal",
                        "discharge_volume_gal", "discharge_ph", "discharge_temp_f",
                        "target_ppm", "product_quantity", "basis_volume_gal", "ph_target_lo",
                        "ph_target_hi", "threshold_value", "start_h", "finish_h")


def _has_placeholder(rows: list[dict]) -> bool:
    keys = {_ckey(k) for k in _PLACEHOLDER_COLUMNS}
    for r in rows:
        for k, v in r.items():
            if _ckey(k) in keys and _PLACEHOLDER.match(str(v).strip()):
                return True
    return False


# ------------------------------------------------------------------------------ plan assembly
class Plan:
    """The submitted programme, parsed and indexed; nothing here is trusted, only read."""

    def __init__(self, flush, chem, accept, sched, res, mop, inst):
        self.inst = inst
        self.flush_rows = flush
        self.chem_rows = chem
        self.accept_rows = accept
        self.sched_rows = sched
        self.resources = res
        self.mop = mop
        self.flush = {}
        self.unrecognised = {}
        for r in flush:
            cid = _g(r, "circuit_id").upper()
            raw = _g(r, "stage")
            st = canon_stage(raw)
            if not cid:
                continue
            if st is None:
                if raw and not is_ignorable_stage(raw):
                    self.unrecognised.setdefault(cid, set()).add(str(raw)[:40])
                continue
            self.flush.setdefault(cid, {}).setdefault(st, r)
        self.chem = {}
        self.sched = {}
        for r in sched:
            cid = _g(r, "circuit_id").upper()
            if cid:
                self.sched.setdefault(cid, []).append(r)
        # A HYDRO row that records a test NOT performed - zero duration, or no duration at all with
        # no effluent - is the solver's way of writing "tested and accepted in CX-02; not retested"
        # under "one row per circuit and stage".  It is read exactly as an omitted HYDRO row, by
        # every family (H12, H13, H14, H18, H20, cost), and kept aside for the record.  A row with a
        # positive duration, or one the schedule gives a HYDRO activity of positive span, is still a
        # test and is checked as one.
        self.hydro_not_performed = {}
        for cid, stages in self.flush.items():
            r = stages.get("HYDRO")
            if r is not None and self._hydro_row_not_performed(cid, r):
                self.hydro_not_performed[cid] = stages.pop("HYDRO")
        self.chem_summary = {}
        for r in chem:
            cid = _g(r, "circuit_id").upper()
            if not cid:
                continue
            raw = _g(r, "stage")
            if raw and canon_stage(raw) is None and is_ignorable_stage(raw):
                # a roll-up or order-total row, not a dosing instruction
                self.chem_summary.setdefault(cid, []).append(r)
                continue
            self.chem.setdefault(cid, []).append(r)
        self.accept = {}
        for r in accept:
            cid = _g(r, "circuit_id").upper()
            if cid:
                self.accept.setdefault(cid, []).append(r)
        self.turnover = {}
        for cid, stages in self.flush.items():
            m = ""
            for r in list(stages.values()):
                m = _g(r, "turnover_method") or m
            if not m:
                ff = stages.get("FINAL_FILL", {})
                d = _num(_g(ff, "discharge_volume_gal"), None)
                route = str(_g(ff, "discharge_route")).upper()
                # inferred when not declared: no effluent at turnover means the charge was retained
                m = ("RETAIN_AND_TOP_UP" if (d is not None and d <= 1.0) or "RETAIN" in route
                     or "NO DISCHARGE" in route else "DRAIN_AND_REFILL")
            t = re.sub(r"[^A-Z]+", "", str(m).upper())
            self.turnover[cid] = ("RETAIN_AND_TOP_UP"
                                  if any(w in t for w in ("RETAIN", "TOP", "KEEP", "NODRAIN",
                                                          "NOTDRAIN", "MAINTAIN", "LEAVEFULL",
                                                          "HOLDCHARGE", "CARRYOVER"))
                                  else "DRAIN_AND_REFILL")

    _NOT_STATED = {"", "NONE", "N/A", "NA", "-", "--"}

    def _hydro_row_not_performed(self, cid, r) -> bool:
        """True when a HYDRO row says no test is performed: duration_h == 0, or a duration cell that
        is blank / NONE / N/A with no start-finish on the row and no discharge.  Never true when
        the schedule files a HYDRO activity of positive span for the circuit - that is a test."""
        for row in self.sched.get(cid, []):
            if canon_stage(_g(row, "stage")) == "HYDRO":
                a, b = _num(_g(row, "start_h"), None), _num(_g(row, "finish_h"), None)
                if a is not None and b is not None and b - a > 1e-9:
                    return False
        d = _num(_g(r, "duration_h"), None)
        if d is not None:
            return abs(d) <= 1e-9
        if str(_g(r, "duration_h")).strip().upper() not in self._NOT_STATED:
            return False
        if _num(_g(r, "start_h"), None) is not None and _num(_g(r, "finish_h"), None) is not None:
            return False
        dv = _num(_g(r, "discharge_volume_gal"), None)
        route = str(_g(r, "discharge_route")).upper()
        return (dv is None or abs(dv) <= 1e-9) and not any(
            w in route for w in ("SEWER", "HAUL", "TANKER"))

    # -- per-stage quantities the grader recomputes -------------------------------------------
    def passes(self, cid, stage, default=None):
        """The number of displacements the solver declared for this stage.  If the column is absent
        the count is inferred from the declared water or effluent volume against the circuit flush
        volume (both are the solver's own statements of its decision), and only then defaults."""
        r = self.flush.get(cid, {}).get(stage)
        if r is None:
            return default
        n = _num(_g(r, "passes"), None)
        if n is not None and n >= 0:
            return n
        vf = self.inst["circuits"].get(cid, {}).get("flush_volume_gal", 0.0)
        for col in ("discharge_volume_gal", "water_volume_gal"):
            v = _num(_g(r, col), None)
            if v is not None and vf > 0:
                k = round(v / vf)
                if k >= 1 and abs(v / vf - k) < 0.08:
                    return float(k)
        return default

    def duration(self, cid, stage):
        r = self.flush.get(cid, {}).get(stage)
        if r is None:
            return None
        d = _num(_g(r, "duration_h"), None)
        if d is not None:
            return d
        a, b = _num(_g(r, "start_h"), None), _num(_g(r, "finish_h"), None)
        if a is not None and b is not None and b >= a:
            return b - a
        for row in self.sched.get(cid, []):
            if canon_stage(_g(row, "stage")) == stage:
                a, b = _num(_g(row, "start_h"), None), _num(_g(row, "finish_h"), None)
                if a is not None and b is not None and b >= a:
                    return b - a
        return None

    def declared_program(self, cid, inst):
        """(programme, passivation species) the plan declares for this circuit, falling back to the
        reference's own choice when it declares none or an unknown one."""
        c = inst["circuits"].get(cid, {})
        want = None
        for r in self.chem.get(cid, []):
            st = canon_stage(_g(r, "stage"))
            if st in ("PASSIVATE", "FINAL_FILL") and _g(r, "program"):
                want = _g(r, "program")
                break
        key = canon_program(want, inst) if want else None
        if key not in inst["programs"]:
            key = c.get("program", "molybdate-azole")
        return key, inst.get("passivation_for", {}).get(key, c.get("passivation", "molybdate"))

    def cascade_donor(self, cid):
        src = str(_g(self.flush.get(cid, {}).get("DRAIN_RINSE", {}), "water_source")).upper()
        if "CASCAD" not in src:
            return None
        m = re.search(r"CASCAD\w*[^A-Z0-9]{0,40}?FROM[^A-Z0-9]{0,20}(C[0-9])", src) or \
            re.search(r"CASCAD\w*.{0,60}?\b(C[0-9])\b", src)
        d = m.group(1) if m else None
        return d if d != cid else None

    def flow(self, cid, stage):
        r = self.flush.get(cid, {}).get(stage)
        return _num(_g(r, "flow_gpm", "flow")) if r else None

    def skid(self, cid, stage):
        r = self.flush.get(cid, {}).get(stage)
        if r is None:
            return None, 0
        sid = _g(r, "skid_id", "skid").upper()
        n = _num(_g(r, "skids_parallel", "n_skids"), 1) or 1
        return sid, int(n)


def skid_type_of(sid: str, inst: dict):
    """Unit ids in a skid_id cell ('FS-600-A+FS-600-B'); returns (type, [units]) or (None, []).

    Only ids that resolve to a RENTED unit are returned.  A cell that names something else - the
    token `NONE` the instruction tells solvers to write on a non-pumped row, a blank, a model name
    such as `FS-600`, or a unit that was never rented - yields no units at all, so nothing
    downstream ever indexes the fleet with a token the candidate invented.  H15 is what reports it."""
    raw = [u.strip() for u in re.split(r"[+,/&]| and ", str(sid or "")) if u.strip()]
    units, unresolved = [], []
    for tok in raw:
        got = canon_unit_ids(tok, inst)            # 'FS-600-B (2 x FS-600)' -> ['FS-600-B']
        if got:
            units.extend(u for u in got if u not in units)
        else:
            unresolved.append(tok)
    if not units:
        units = canon_unit_ids(sid, inst)          # last resort: read the cell as one phrase
        if units:
            unresolved = []
    types = {inst["skid_units"].get(u) for u in units}
    if not units or None in types or unresolved:
        return None, units
    # A set of rented units of more than one model is a valid parallel set
    # (23 25 16 cl.3.2 e; VD-01 / VD-02 "units may be manifolded in parallel"); it resolves to
    # "MIXED" and every consumer reads each unit's own model from inst["skid_units"]
    return (types.pop() if len(types) == 1 else "MIXED"), units


def units_kw(units, inst: dict) -> float:
    """Connected load of a set of rented units, each at its own model's rating."""
    return sum(inst["skids"][inst["skid_units"][u]]["kw"] for u in units)


# ------------------------------------------------------------------------------ recomputation

def pumping_hours(stage: str, c: dict, inst: dict, n_flush: float, n_rinse: float, q,
                  turnover: str = "RETAIN_AND_TOP_UP") -> float:
    """Attended crew time the grader credits for a stage (23 25 16 cl.3.10.b): the time the declared
    flow takes to move the volume that passes through the skid, plus the circulation and
    recirculation periods the criteria document requires.  Unattended standby inside a longer
    scheduled occupancy, and the unattended film-formation hold, are not crew time."""
    S = inst["standards"]
    vf, vs = c["flush_volume_gal"], c["system_volume_gal"]
    if stage == "HYDRO":
        return inst["project"]["hydro"]["hold_min"] / 60.0
    if q is None or q <= 0:
        return 0.0
    t = lambda v: v / (q * 60.0)                                      # noqa: E731
    if stage == "INITIAL_FLUSH":
        return t(max(n_flush, 0.0) * vf)
    if stage == "CHEM_CLEAN":
        return max(S["clean_circulation_h"], t(vf))
    if stage == "DRAIN_RINSE":
        return t(max(n_rinse, 0.0) * vf)
    if stage == "PASSIVATE":
        return t(vf) + S["refill_recirc_min"] / 60.0
    if stage == "FINAL_FILL":
        fill = (vs - vf) if turnover == "RETAIN_AND_TOP_UP" else vs
        return t(max(fill, 0.0)) + S["refill_recirc_min"] / 60.0
    return 0.0


def recompute_circuit(cid: str, plan: Plan, inst: dict) -> dict:
    """Grader-side forward model of one circuit's programme: volumes, durations, cost pieces."""
    c = inst["circuits"][cid]
    P = inst["project"]
    vf = c["flush_volume_gal"]
    vs = c["system_volume_gal"]
    out = {"stages": {}, "water_gal": 0.0, "sewer_gal": 0.0, "haul_gal": 0.0,
           "skid_hours": 0.0, "crew_hours": 0.0, "errors": []}
    n_flush = plan.passes(cid, "INITIAL_FLUSH", 0) or 0
    n_rinse = plan.passes(cid, "DRAIN_RINSE", 0) or 0
    cascade = 1 if plan.cascade_donor(cid) else 0
    # what this circuit DONATES: one FLUSH volume of whichever circuit cascades from it, and never
    # more than one of its OWN displacements - a donor cannot transfer water it never held
    # (23 25 16 cl.3.9: "a donor's FLUSH volume must be not less than its receiver's").  H20 fails
    # the cascade outright; the clamp keeps the accounting sound whichever way the rule is read.
    donated = 0.0
    for other in inst["order"]:
        if other != cid and plan.cascade_donor(other) == cid:
            donated = min(inst["circuits"][other]["flush_volume_gal"], vf)
            break
    for stage in STAGE_ORDER:
        r = plan.flush.get(cid, {}).get(stage)
        if r is None:
            continue
        if stage == "HYDRO":
            water, disch = vf, vf
        elif stage == "INITIAL_FLUSH":
            water, disch = n_flush * vf, n_flush * vf
        elif stage == "CHEM_CLEAN":
            water, disch = vf, vf
        elif stage == "DRAIN_RINSE":
            # the circuit is left full after the last displacement, so it is not drained; and the
            # volume donated to a cascade leaves as a transfer, not as effluent (23 25 16 cl.3.9)
            water = max(0.0, n_rinse - cascade) * vf
            disch = max(0.0, (n_rinse - 1) * vf - donated)
        elif stage in ("PASSIVATE", "HOLD"):
            # the passivation charge is dosed into the water standing in the circuit after the
            # rinse; it is not a fresh fill (23 25 16 cl.3.9)
            water, disch = 0.0, 0.0
        elif plan.turnover.get(cid) == "RETAIN_AND_TOP_UP":
            water, disch = max(0.0, vs - vf), 0.0
        else:                                   # DRAIN_AND_REFILL
            water, disch = vs, vf
        route = str(_g(r, "discharge_route")).upper()
        dur = plan.duration(cid, stage) or 0.0
        out["stages"][stage] = {"water_gal": water, "discharge_gal": disch, "route": route,
                                "duration_h": dur}
        out["water_gal"] += water
        if disch > 0:
            if "HAUL" in route or "TANKER" in route:
                out["haul_gal"] += disch
            else:
                out["sewer_gal"] += disch
        q = plan.flow(cid, stage) if stage in STAGES_SKID else None
        pump = pumping_hours(stage, c, inst, n_flush, n_rinse, q,
                             plan.turnover.get(cid, "RETAIN_AND_TOP_UP"))
        out["stages"][stage]["pumping_h"] = pump
        out["crew_hours"] += pump
        if stage in STAGES_SKID:
            sid, nsk = plan.skid(cid, stage)
            stype, units = skid_type_of(sid, inst)
            out["skid_hours"] += dur * max(1, len(units))
    out["n_flush"] = n_flush
    out["n_rinse"] = n_rinse
    out["cascade"] = cascade
    out["donated_gal"] = donated
    return out


def declared_passivation_ppm(plan, cid: str, inst: dict, pas: str):
    """The residual the plan declares for the passivation charge of this circuit."""
    tab = inst["passivation_table"].get(pas, {})
    for r in plan.chem.get(cid, []):
        k = inst["chemicals"].get(canon_product(_g(r, "product_id"), inst), {})
        if canon_stage(_g(r, "stage")) == "PASSIVATE" and k.get("role") == "inhibitor":
            v = _num(_g(r, "target_ppm"), None)
            if v is not None and v > 0:
                return v
    return float(tab.get("lo", 0.0))


def effective_ppm(ppm, duty: str, c: dict, inst: dict, prog: str, pas: str, turnover: str,
                  already: float = None):
    """The residual a dose actually has to ADD.  Under RETAIN_AND_TOP_UP the passivation charge is
    still standing in the circuit at turnover, so the maintenance top-up buys only the difference
    between the maintenance residual and the residual already there (23 25 16 cl.3.8); under
    DRAIN_AND_REFILL it buys the whole maintenance residual."""
    if ppm is None:
        return None
    if duty != "maintenance inhibitor" or turnover != "RETAIN_AND_TOP_UP":
        return ppm
    tab = inst["passivation_table"].get(pas, {})
    spec = inst["programs"].get(prog, {})
    if str(tab.get("as", "")).lower() != str(spec.get("species", "")).lower():
        return ppm
    return max(ppm - (already if already is not None else float(tab.get("lo", 0.0))), 0.0)


def _check_dose_row(r: dict, ppm, c: dict, inst: dict, P: dict, viol: list, label: str,
                    eff=None) -> None:
    """Every dosed row states the SYSTEM volume it is referred to, the quantity that implies and the
    whole packages that implies (23 25 16 cl.3.5).  Left unchecked, a row could declare no basis at
    all and the package would still pass every family."""
    ch = inst["chemicals"].get(canon_product(_g(r, "product_id"), inst))
    if ch is None or ppm is None:
        return
    need = c["system_volume_gal"]
    basis = _num(_g(r, "basis_volume_gal"), None)
    qty = _num(_g(r, "product_quantity"))
    if basis is None or abs(basis - need) > P["volume_tol"] * need:
        viol.append(f"{label} basis volume {basis} is not the circuit system volume ({need:.0f})")
    # the quantity may be stated for the full residual or, where the charge is retained, for the
    # increment the top-up actually adds; both are right, so either passes
    wants = {X.product_quantity(ppm, need, ch)}
    if eff is not None:
        # an increment of zero is a real answer: the retained charge already carries the residual,
        # so the top-up adds nothing and the row's quantity is 0
        wants.add(X.product_quantity(eff, need, ch) if eff > 0 else 0.0)
    # 3 % of a 0.065 gal dose is 0.002 gal; a quantity filed to the two decimals of any
    # order sheet must not fail, so the tolerance has an absolute floor of half the last decimal
    if qty is None or not any(abs(qty - w) <= _dose_tol(w, P) + 1e-9 for w in wants):
        viol.append(f"{label} quantity {qty} vs "
                    f"{'/'.join(f'{w:.2f}' for w in sorted(wants))} {ch['unit']}")


def required_dose_basis(role: str, stage: str, c: dict) -> float:
    """The volume 23 25 16 cl.3.4 and cl.3.5 refer a dose to: the SYSTEM volume, for every dosed
    species.  The grader prices on THIS basis, never on the one the plan declares, so a row that
    understates or omits its basis cannot buy a cheaper programme."""
    return c["system_volume_gal"]


def recompute_chem_cost(cid: str, plan: Plan, inst: dict, prog: str = None,
                        pas: str = None) -> dict:
    """Price the chemical charge the CIRCUIT requires, on the grader's own basis and with the
    corpus's own product for each role.

    The cost is a function of the circuit, the declared treatment programme and the declared
    residuals - every one of which a hard family already constrains.  It does NOT read the declared
    basis, quantity, package count or product code, so none of those can buy a cheaper programme.
    It prices what the circuit needs rather than what the row claims.
    """
    c = inst["circuits"][cid]
    S = inst["standards"]
    ch = inst["chemicals"]
    vs = c["system_volume_gal"]
    prog = prog or c["program"]
    pas = pas or inst.get("passivation_for", {}).get(prog, c["passivation"])
    spec = inst["programs"][prog]
    tab = inst["passivation_table"][pas]
    rows = plan.chem.get(cid, [])

    def declared(role_or_stage, lo, hi, default):
        """The residual the plan declares for this duty, clipped into the permitted band; the band
        minimum when it declares none, so omitting a row is never cheaper."""
        for r in rows:
            k = ch.get(canon_product(_g(r, "product_id"), inst), {})
            st = canon_stage(_g(r, "stage")) or ""
            if role_or_stage == "dispersant" and k.get("role") != "dispersant":
                continue
            if role_or_stage == "azole" and k.get("role") != "azole":
                continue
            if role_or_stage == "PASSIVATE" and not (st == "PASSIVATE"
                                                     and k.get("role") == "inhibitor"):
                continue
            if role_or_stage == "FINAL_FILL" and not (st == "FINAL_FILL"
                                                      and k.get("role") == "inhibitor"):
                continue
            v = _num(_g(r, "target_ppm"), None)
            if v is not None and v > 0:
                return min(max(v, lo), hi)
        return default

    charge = []
    cl = ch[c["cleaner"]]
    charge.append((c["cleaner"], cl["dose_gal_per_kgal"] * vs / 1000.0, "cleaner"))
    ppm = declared("dispersant", S["dispersant_ppm_lo"], 20.0, S["dispersant_ppm_lo"])
    charge.append(("PD-45", X.product_quantity(ppm, vs, ch["PD-45"]), "dispersant"))
    pid = "MO-500" if tab["as"] == "Mo" else "PS-330"
    ppm = declared("PASSIVATE", tab["lo"], tab["hi"], tab["lo"])
    charge.append((pid, X.product_quantity(ppm, vs, ch[pid]), "passivation inhibitor"))
    mid = "MO-500" if spec["species"] == "Mo" else "PS-330"
    ppm = declared("FINAL_FILL", spec["lo"], spec["hi"], spec["lo"])
    if (plan.turnover.get(cid, "RETAIN_AND_TOP_UP") == "RETAIN_AND_TOP_UP"
            and str(tab["as"]).lower() == str(spec["species"]).lower()):
        # cl.3.8: the retained charge is topped up, not replaced
        ppm = max(ppm - declared_passivation_ppm(plan, cid, inst, pas), 0.0)
    charge.append((mid, X.product_quantity(ppm, vs, ch[mid]), "maintenance inhibitor"))
    if c["has_copper"]:
        ppm = declared("azole", S["tta_min_ppm"], 20.0, S["tta_min_ppm"])
        charge.append(("TA-90", X.product_quantity(ppm, vs, ch["TA-90"]), "azole"))

    total, detail = 0.0, []
    for pid, qty, duty in charge:
        k = ch[pid]
        pk = X.packages(qty, k) if qty > 0 else 0
        total += pk * k["usd"]
        detail.append({"product_id": pid, "duty": duty, "basis_gal": round(vs, 1),
                       "qty": round(qty, 4), "packages": pk, "usd": pk * k["usd"]})
    return {"usd": total, "detail": detail}


def _minimum_ppm_for(ch: dict, c: dict, inst: dict, stage: str) -> float:
    """The smallest residual the corpus permits for this product's role on this circuit."""
    S = inst["standards"]
    role = ch.get("role", "")
    if role == "dispersant":
        return S["dispersant_ppm_lo"]
    if role == "azole":
        return S["tta_min_ppm"]
    if role == "inhibitor":
        species = str(ch.get("species", "")).lower()
        if stage == "PASSIVATE":
            for tab in inst["passivation_table"].values():
                if tab["as"].lower() == species:
                    return tab["lo"]
        for spec in inst["programs"].values():
            if str(spec["species"]).lower() == species:
                return spec["lo"]
    return 0.0


def discharge_quality(stage: str, c: dict, inst: dict, pas: str) -> tuple:
    """The pH and temperature of what a stage actually discharges, from the corpus - never from the
    plan.  A check that reads the solver's declared figure cannot fail on it: writing an in-window
    number over an out-of-window effluent would pass, and writing the true value could lose to a
    false one.

      hydrostatic test, initial flush   the makeup water standing in the circuit (SW-02)
      chemical cleaning, rinse          the SPENT cleaning solution the circuit carries out, at the
                                        pH VD-06 Note 3 states for that product - the rinse's
                                        first displacement carries it, and the limit must be met
                                        by the worst of the rinse effluent
      turnover, drained                 the passivation charge, at the top of the band the declared
                                        programme is held to (Tables 5-14 / 5-15)
    Nothing in the corpus heats the water, so every discharge leaves at the design flush-water
    temperature (23 25 16 cl.3.2, SW-02)."""
    P = inst["project"]
    t = P.get("water_temp_f", P["makeup"]["temp_f"])
    if stage in ("CHEM_CLEAN", "DRAIN_RINSE"):
        return inst["spent_ph"].get(c["cleaner"], P["makeup"]["ph"]), t
    if stage == "FINAL_FILL":
        tab = inst["passivation_table"].get(pas, {})
        return tab.get("ph_hi", P["makeup"]["ph"]), t
    return P["makeup"]["ph"], t


# ------------------------------------------------------------------------------ amendments
# Site constraints issued after the base documents: a reduced water allocation on named days, a
# skid unit on hire only from (or until) a given hour, a revised discharge authorisation, a power
# feeder shared between locations or with another trade.  They live in
# instance.json -> project.amendments, written from the same amendment data
# the corpus renders as a site instruction.  The block is optional: absent or empty, every
# check below reduces exactly to the base rule.
#
#   "amendments": {
#     "water_by_day":  {"3": {"daily_allocation_gal": 6000, "truck_max_gal_per_day": 0,
#                             "ref": "SI-04"}},
#     "skid_availability": {"SK-B2": {"from_h": 48, "to_h": null, "ref": "SI-05"}},
#     "sewer": {"programme_cap_gal": 38000, "daily_cap_gal": 9000, "ref": "DA-02 Rev B"},
#     "sewer_by_day": {"5": {"daily_cap_gal": 0, "ref": "DA-02 Rev B cl.4"}},
#     "feeders": [{"id": "TP-2", "kw": 60, "locations": ["MER-1", "MER-2"], "ref": "SI-06",
#                  "external_loads": [{"start_h": 30, "finish_h": 42, "kw": 25,
#                                      "by": "electrical - welding"}]}]
#   }
#
# Day keys count calendar days from mobilisation (day 0 = hours 0-24), the same day index
# daily_water_profile() uses.  A revised discharge authorisation SUPERSEDES the sewer block key
# by key, so its pH, temperature and price terms reach H12 and the costing as well as H13.

def _amend(inst: dict) -> dict:
    return inst["project"].get("amendments") or {}


def apply_amendments(inst: dict) -> dict:
    """Validate project.amendments and fold the superseding ones into the project block.

    A malformed amendment is a fault in the GRADER's data, not in the candidate, so it raises
    instead of quietly failing every package."""
    A = _amend(inst)
    P = inst["project"]
    known = {"water_by_day", "skid_availability", "sewer", "sewer_by_day", "feeders"}
    extra = set(A) - known
    if extra:
        raise ValueError(f"project.amendments has unknown keys {sorted(extra)}")
    for d, o in (A.get("water_by_day") or {}).items():
        int(d)
        if not set(o) & {"daily_allocation_gal", "truck_max_gal_per_day"}:
            raise ValueError(f"amendments.water_by_day[{d}] changes nothing")
    for u, o in (A.get("skid_availability") or {}).items():
        if u not in inst["skid_units"]:
            raise ValueError(f"amendments.skid_availability names {u!r}, which is not on hire "
                             f"(skid_units: {sorted(inst['skid_units'])})")
        lo, hi = o.get("from_h") or 0.0, o.get("to_h")
        if hi is not None and hi <= lo:
            raise ValueError(f"amendments.skid_availability[{u}] is never available")
    if A.get("sewer"):
        P["sewer"] = {**P["sewer"], **{k: v for k, v in A["sewer"].items() if k != "ref"}}
    for d in (A.get("sewer_by_day") or {}):
        int(d)
    locs = set(P["power"])
    for fd in A.get("feeders") or []:
        bad = set(fd["locations"]) - locs
        if bad:
            raise ValueError(f"feeder {fd.get('id')} names unknown locations {sorted(bad)}")
    return inst


def water_limits_for_day(inst: dict, d: int) -> tuple[float, float]:
    """(metered allocation, trucked maximum) for calendar day d, after any amendment."""
    w = inst["project"]["water"]
    o = (_amend(inst).get("water_by_day") or {}).get(str(d)) or {}
    return (float(o.get("daily_allocation_gal", w["daily_allocation_gal"])),
            float(o.get("truck_max_gal_per_day", w["truck_max_gal_per_day"])))


def sewer_daily_cap(inst: dict, d: int):
    """The sewer cap for calendar day d, or None when the authorisation sets no daily cap."""
    o = (_amend(inst).get("sewer_by_day") or {}).get(str(d)) or {}
    v = o.get("daily_cap_gal", inst["project"]["sewer"].get("daily_cap_gal"))
    return None if v is None else float(v)


def daily_water_profile(plan: Plan, inst: dict) -> dict:
    """Spread every stage's grader-recomputed water draw and effluent over the calendar days the
    ACTIVITIES filed for that stage actually occupy (SW-01 cl.2, 23 25 16 cl.3.9).

    The stage's water is the grader's own figure and is counted ONCE.  It is divided between the
    stage's activities in proportion to each activity's DURATION - the same proportional convention
    cl.3.9 uses throughout, and the one the crew ledger uses for attended hours - and each
    activity's share is then prorated across the calendar days THAT ACTIVITY spans.

    Splitting a stage
    into sub-activities cannot multiply the draw, because the shares sum to the stage's one figure.
    Straddling midnight cannot dodge the daily cap, because an activity's own hours decide its own
    days.  The solver can PLACE the draw:
    filing a stage as several activities on separate days puts the water on those days instead of
    smearing it across the idle gaps between them.  instruction.md promises exactly that, and an
    honest package that relies on it must not lose H14.

    Placing the draw is not free: an activity that holds a day also holds the rented unit for those
    hours and opens the crew-shifts it touches, which cl.3.10 a and b charge for.
    """
    days: dict[int, float] = {}
    sewer_days: dict[int, float] = {}
    rec_all = getattr(plan, "_rec", {})
    for cid in inst["order"]:
        rec = rec_all.get(cid)
        if not rec:
            continue
        by_stage: dict[str, list] = {}
        for stage, s0, f0, _crew, _sid in _sched_spans(plan, cid):
            by_stage.setdefault(stage, []).append((s0, f0))
        for stage, st in rec["stages"].items():
            water, disch, route = st["water_gal"], st["discharge_gal"], st["route"]
            if water <= 0 and disch <= 0:
                continue
            acts = by_stage.get(stage) or []
            if not acts:                      # no schedule row: fall back to the plan row's window
                r = plan.flush.get(cid, {}).get(stage, {})
                a = _num(_g(r, "start_h"), None)
                b = _num(_g(r, "finish_h"), None)
                if a is None or b is None or b < a:
                    continue
                acts = [(a, b)]
            total = sum(max(f - s, 0.0) for s, f in acts)
            sewered = disch > 0 and not ("HAUL" in route or "TANKER" in route)
            for s0, f0 in acts:
                dur = max(f0 - s0, 0.0)
                share = (dur / total) if total > 1e-12 else (1.0 / len(acts))
                d0, d1 = int(s0 // 24), int(max(s0, f0 - 1e-9) // 24)
                for d in range(d0, d1 + 1):
                    lo, hi = max(s0, d * 24.0), min(f0, (d + 1) * 24.0)
                    frac = (max(0.0, hi - lo) / dur) if dur > 1e-12 else (1.0 if d == d0 else 0.0)
                    if frac <= 0.0:
                        continue
                    days[d] = days.get(d, 0.0) + water * share * frac
                    if sewered:
                        sewer_days[d] = sewer_days.get(d, 0.0) + disch * share * frac
    return {"water_by_day": days, "sewer_by_day": sewer_days}


def water_cost(rec_by_circuit: dict, profile: dict, inst: dict) -> dict:
    """Metered water up to the daily allocation, the excess trucked (SW-01); apportioned to the
    circuits in proportion to their own draw so that every item carries its own share."""
    w = inst["project"]["water"]
    total = sum(r["water_gal"] for r in rec_by_circuit.values())
    metered = 0.0
    for d, v in profile["water_by_day"].items():
        metered += min(v, water_limits_for_day(inst, d)[0])
    metered = min(metered, total)
    trucked = max(0.0, total - metered)
    blend = ((metered * w["municipal_usd_per_kgal"] + trucked * w["truck_usd_per_kgal"]) /
             max(total, 1e-9)) / 1000.0
    return {"usd_per_gal": blend, "metered_gal": metered, "trucked_gal": trucked,
            "total_gal": total}


def _split_periods(s: float, f: float, width: float) -> list[tuple[int, float]]:
    """The fixed periods of `width` hours from mobilisation that [s, f) touches, and the hours of
    [s, f) that fall in each.  A zero-length activity touches the single period it starts in."""
    if f <= s + 1e-12:
        return [(int(math.floor(s / width)), 0.0)]
    out = []
    k = int(math.floor(s / width))
    while k * width < f - 1e-12:
        lo, hi = max(s, k * width), min(f, (k + 1) * width)
        if hi > lo + 1e-12:
            out.append((k, hi - lo))
        k += 1
    return out or [(int(math.floor(s / width)), 0.0)]


def _merge_spans(iv: list[tuple[float, float]]) -> list[tuple[float, float]]:
    m: list[tuple[float, float]] = []
    for s, f in sorted(iv):
        if m and s <= m[-1][1] + 1e-9:
            m[-1] = (m[-1][0], max(m[-1][1], f))
        else:
            m.append((s, f))
    return m


def _sched_spans(plan: Plan, cid: str) -> list[tuple[str, float, float, str, str]]:
    """(stage, start, finish, crew, skid_id) for every schedule activity of one circuit that names a
    stage of the programme and carries a usable window."""
    out = []
    for r in plan.sched.get(cid, []):
        stage = canon_stage(_g(r, "stage"))
        if stage is None:
            continue
        s, f = _num(_g(r, "start_h")), _num(_g(r, "finish_h"))
        if s is None or f is None or f < s - 1e-9:
            continue
        out.append((stage, s, f, canon_crew(_g(r, "crew_id")),
                    str(_g(r, "skid_id", "skid")).strip()))
    return out


def resource_ledger(plan: Plan, inst: dict, rec: dict) -> dict:
    """23 25 16 cl.3.10 a and b: the flush fleet and the commissioning crew are HIRED BY THE
    PROGRAMME, not by the job.

      * a rented unit is charged once for each calendar day - the 24-hour period [24k, 24k+24) from
        mobilisation - on which it is held anywhere on the programme, however many circuits it
        serves that day;
      * a crew is charged once for each 12-hour shift [12k, 12k+12) in which it attends anything,
        however many circuits it attends in it;
      * each period's charge is then APPORTIONED to the circuits in proportion to the hours each
        held that unit, or was attended by that crew, inside the period.

    A stage's attended hours are spread over the hours its activities occupy in each shift, the same
    proportional convention cl.3.9 uses for the daily water draw.  Two circuits that share a unit-day
    or a crew-shift each pay a fraction of it, so the programme is cheaper when the schedule packs
    them together - and a circuit whose work is smeared thinly across many days pays for all of them.
    This is what couples the eight circuits: neither line can be priced from one circuit alone."""
    P = inst["project"]
    day: dict[tuple[str, int], dict[str, float]] = {}
    shift: dict[tuple[str, int], dict[str, float]] = {}
    out_clamped: dict[str, float] = {}
    for cid in inst["order"]:
        acts = _sched_spans(plan, cid)
        units: dict[str, list[tuple[float, float]]] = {}
        rows_by_stage: dict[str, list[tuple[float, float, str]]] = {}
        for stage, s, f, crew, sid in acts:
            if stage in STAGES_SKID:
                _t, uu = skid_type_of(sid, inst)
                for u in uu:
                    units.setdefault(u, []).append((s, f))
            rows_by_stage.setdefault(stage, []).append((s, f, crew))
        c = inst["circuits"][cid]
        # A unit is held for exactly the hours the schedule books it for - no more.
        
        
        
        # H20's own span check refuses a
        # stage written shorter than its declared flow needs.
        for u, iv in units.items():
            for s, f in _merge_spans(iv):
                for k, h in _split_periods(s, f, 24.0):
                    d = day.setdefault((u, k), {})
                    d[cid] = d.get(cid, 0.0) + h
        for stage, rows in rows_by_stage.items():
            att = pumping_hours(stage, c, inst, rec[cid]["n_flush"], rec[cid]["n_rinse"],
                                plan.flow(cid, stage) if stage in STAGES_SKID else None,
                                plan.turnover.get(cid, "RETAIN_AND_TOP_UP"))
            if att <= 1e-12:
                continue                      # an unattended stage charges no shift (cl.3.10.b)
            # The stage's attended hours are apportioned between its activities in proportion to
            # the hours each OCCUPIES.  The apportionment is a RATIO - a shift is charged whole
            # however much of it is worked (cl.3.10 b) - so scaling these shares cannot change
            # what the programme pays; what they decide is which circuits share a shift and in
            # what proportion, and whether `shift_load` says the shift was overfilled.
            #
            # `a_row` is held at the length of the activity that carries it, because a crew cannot
            # attend an activity for longer than the activity lasts.  H09 and H20 test the OCCUPIED hours,
            
            
            
            # so the clamp can only ever
            # absorb the reporting tolerance they allow (2 %, floor 0.25 h) - and the hours it does
            # absorb are reported in `clamped_h` rather than discarded quietly.
            span = sum(f - s for s, f, _cr in rows)
            for s, f, crew in rows:
                a_row = att * ((f - s) / span) if span > 1e-12 else att / len(rows)
                if f > s and a_row > f - s:
                    out_clamped[cid] = out_clamped.get(cid, 0.0) + (a_row - (f - s))
                    a_row = f - s
                parts = _split_periods(s, f, 12.0)
                tp = sum(h for _k, h in parts)
                for k, h in parts:
                    sh = shift.setdefault((crew, k), {})
                    sh[cid] = sh.get(cid, 0.0) + (a_row * h / tp if tp > 1e-12
                                                  else a_row / len(parts))
    zero = {cid: 0.0 for cid in inst["order"]}
    out = {"skid_usd": dict(zero), "skid_days": dict(zero),
           "crew_usd": dict(zero), "crew_shifts": dict(zero),
           "unit_days": len(day), "crew_shifts_total": len(shift),
           "day_load": {}, "shift_load": {},
           "clamped_h": {k: round(v, 4) for k, v in out_clamped.items() if v > 1e-9}}
    # A period that was opened is CHARGED, whole, whatever was booked in it: a unit held for a
    # zero-length activity still costs its day and a crew called out for one still costs its
    # shift, so a stage cannot be held open at no cost by filing
    
    # it as zero-length activities.  When no hours were booked the
    # charge is split equally between the circuits that opened the period.
    for (u, k), share in day.items():
        ty = inst["skid_units"].get(u)
        if ty is None or ty not in inst["skids"]:
            continue                                  # not a rented unit; H15 carries the verdict
        rate = inst["skids"][ty]["usd_per_day"]
        tot = sum(share.values())
        out["day_load"][f"{u}|{k}"] = round(tot, 4)
        for cid, h in share.items():
            w = (h / tot) if tot > 1e-12 else (1.0 / len(share))
            out["skid_usd"][cid] += rate * w
            out["skid_days"][cid] += w
    for (cr, k), share in shift.items():
        tot = sum(share.values())
        out["shift_load"][f"{cr}|{k}"] = round(tot, 4)
        for cid, h in share.items():
            w = (h / tot) if tot > 1e-12 else (1.0 / len(share))
            out["crew_usd"][cid] += P["crew_usd_per_shift"] * w
            out["crew_shifts"][cid] += w
    return out


def recompute_cost(plan: Plan, inst: dict) -> dict:
    P = inst["project"]
    rec = {cid: recompute_circuit(cid, plan, inst) for cid in inst["order"]}
    plan._rec = rec
    prof = daily_water_profile(plan, inst)
    wc = water_cost(rec, prof, inst)
    led = resource_ledger(plan, inst, rec)
    plan._ledger = led
    out = {"circuits": {}, "profile": prof, "water": wc, "ledger": led, "total_usd": 0.0}
    for cid in inst["order"]:
        r = rec[cid]
        chem = recompute_chem_cost(cid, plan, inst, *plan.declared_program(cid, inst))
        cost = {"water_usd": r["water_gal"] * wc["usd_per_gal"],
                "sewer_usd": r["sewer_gal"] / 1000.0 * P["sewer"]["usd_per_kgal"],
                "haul_usd": r["haul_gal"] / 1000.0 * P["sewer"]["haul_usd_per_kgal"],
                "chemicals_usd": chem["usd"],
                "skid_usd": led["skid_usd"][cid], "skid_days": led["skid_days"][cid],
                "crew_usd": led["crew_usd"][cid], "crew_shifts": led["crew_shifts"][cid]}
        cost["total_usd"] = sum(v for k, v in cost.items() if k.endswith("_usd"))
        out["circuits"][cid] = {"recompute": r, "chem": chem, "cost": cost}
        out["total_usd"] += cost["total_usd"]
    return out


# ------------------------------------------------------------------------------ family checks
def grade_circuit(cid: str, plan: Plan, inst: dict, bound: dict, costs: dict,
                  globals_: dict, register_result: dict) -> dict:
    """Grade one circuit.  An unexpected exception inside a family check FAILS THE FAMILIES IT
    LEFT UNDECIDED, with the exception text in the notes - it does not make the whole package
    unreadable."""
    carrier: dict = {}
    try:
        return _grade_circuit(cid, plan, inst, bound, costs, globals_, register_result, carrier)
    except Exception as e:  # noqa: BLE001
        fam = carrier.get("fam") or {f: None for f in FAMILIES}
        notes = carrier.get("notes") or {}
        res = carrier.get("res") or {"item": cid, "P": 1, "families": fam, "notes": notes}
        crashed = [f for f in FAMILIES if fam.get(f) is None]
        for f in crashed:
            fam[f] = False
        notes["exception"] = (f"check raised {type(e).__name__}: {e}; the families it left "
                              f"undecided fail: {crashed}")
        act = 0.0
        try:
            act = costs["circuits"][cid]["cost"]["total_usd"]
        except Exception:  # noqa: BLE001
            pass
        passed = sum(1 for f in FAMILIES if fam.get(f))
        pr = passed / len(FAMILIES)
        res.update({"families": fam, "notes": notes, "P": res.get("P", 1), "G": 0, "A": 0,
                    "O": 0.0, "O_prime": 0.0, "p": pr, "passed": passed,
                    "score": W_P * pr * pr, "cost_usd": act})
        return res


def _cleaner_used(plan: "Plan", cid: str, inst: dict, c: dict) -> str:
    """The cleaning product the plan doses on this circuit (the first chemistry row whose product is
    a cleaner), or the circuit's scheduled cleaner when the plan names none."""
    for r in plan.chem.get(cid, []):
        pid = canon_product(_g(r, "product_id"), inst)
        if inst["chemicals"].get(pid, {}).get("role") == "cleaner":
            return pid
    return c.get("cleaner")


def _filter_ratings_um(text: str) -> list:
    """Every filtration rating a cell states, in micron: '50 micron', '50-micron', '50 um', '50 µm',
    '25 micrometre', and a mesh count read as its opening (40 mesh is the 380 micron of VD-05;
    other counts by 15,200 / mesh, the same wire proportion)."""
    t = str(text or "").lower().replace("μ", "µ")
    out = [float(x) for x in re.findall(
        r"(\d+(?:\.\d+)?)\s*-?\s*(?:microns?|micrometres?|micrometers?|µm|um)\b", t)]
    out += [15200.0 / float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*-?\s*mesh\b", t)
            if float(x) > 0]
    return out


_FILTER_WORDS = re.compile(r"filt(?:er|ers|ration|ered)\b|cartridge|bag\s+filter", re.I)
_TURNOVER_WORDS = re.compile(r"turnover|final[\s_-]*fill|refill|re-fill|top[\s-]*up|fill(?:ing)?\b|"
                             r"spools?\s+(?:are\s+)?removed|back\s+in(?:to)?\s+(?:the\s+)?"
                             r"(?:path|circuit|service)|return(?:ed)?\s+to\s+(?:the\s+)?"
                             r"(?:path|circuit|service)|reinstat", re.I)


_LEAK = re.compile(r"\bleak|\bjoints?\b.*\b(?:test|pressur|tight)|\b(?:test|pressur)\w*\b.*\bjoints?\b|"
                   r"reinstat\w*\s+(?:joint|flange|connection)", re.I)


def _is_leak_row(r: dict) -> bool:
    """An acceptance-matrix row that records a leak test of the remade joints.  The hydrostatic
    test's own row ("no visible leakage") is not one, unless it names the remade joints."""
    t = " ".join(str(_g(r, k)) for k in ("gate", "parameter", "method"))
    if re.search(r"hydro", t, re.I) and not re.search(
            r"joint|remade|re-made|reinstat|spool|flange|bypass", t, re.I):
        return False
    return bool(_LEAK.search(t))


_LEAK_TEXT = re.compile(r"leak(?:age)?[\s_-]*(?:test|check)|check(?:ed|ing)?\s+for\s+leaks?|"
                        r"leak[\s-]*tight|pressure[\s_-]*test\w*\s+(?:of|on)\s+(?:the\s+)?"
                        r"(?:remade|re-made|reinstated|spool|flange|joint)", re.I)
_LEAK_OBJECT = re.compile(r"joint|flange|spool|bypass|reinstat|remade|re-made|23\s*21\s*16|cl\.?\s*3\.3",
                          re.I)
# the acceptance wording of the test itself ("no visible leakage", "no loss of pressure") is not a
# negation of the test; it is removed before the negation is looked for
_LEAK_ACCEPT_WORDING = re.compile(r"\b(?:with\s+)?no\s+(?:visible\s+)?(?:leak(?:age|s)?|loss(?:\s+of\s+"
                                  r"pressure)?)\b", re.I)
_LEAK_NEGATED = re.compile(r"\b(?:no|not|without|never)\b[^.;]{0,40}leak|leak[^.;]{0,80}\b(?:not\s+"
                           r"(?:required|needed|owed|applicable|performed|necessary)|omitted|"
                           r"unnecessary|waived|dispensed)", re.I)


def _leak_negated(t: str) -> bool:
    return bool(_LEAK_NEGATED.search(_LEAK_ACCEPT_WORDING.sub(" ", t)))


def _leak_planned(plan: "Plan", cid: str, c: dict, ff_row: dict) -> bool:
    """A leak test of the remade joints planned outside the matrix: named on the circuit's
    FINAL_FILL row, or in an MOP.md sentence that names the joints (or spools, or the clause) and
    either names this circuit or one of its bypassed components, or speaks of every circuit."""
    row = " ".join(str(v) for v in (ff_row or {}).values())
    if _LEAK_TEXT.search(row) and not _leak_negated(row):
        return True
    refs = re.compile(r"\b(?:" + "|".join([re.escape(cid)] + [re.escape(e["tag"]) for e in
                                           c["equipment"] if e["bypassable"]]) + r")\b|"
                      r"\b(?:every|all|each)\b[^.;]{0,60}\b(?:circuits?|joints?|flanges?|spools?)",
                      re.I)
    for s in re.split(r"(?<=[.;])\s+|\n+", str(plan.mop or "")):
        if (_LEAK_TEXT.search(s) and _LEAK_OBJECT.search(s) and
                (refs.search(s) or not _CIRCUIT_REF.search(s)) and not _leak_negated(s)):
            return True
    return False


# The reinstatement is read from the spools (or the components) and
# the verb together, so "strainer cleaned and reinstated" or "hose returned to the circuit" is not
# mistaken for it
def _components_back(row: dict, c: dict) -> bool:
    """The stage row says the bypass spools are out and the components back in the path."""
    t = " ".join(str(v) for v in (row or {}).values())
    tags = [re.escape(e["tag"]) for e in c["equipment"] if e["bypassable"]]
    obj = r"(?:" + "|".join(tags + [r"components?", r"equipment"]) + r")"
    pats = [r"\b(?:bypass\s+)?spools?\b[^.;,]{0,60}\b(?:removed|taken\s+out|out\b|lifted)",
            r"\b(?:remove[sd]?|take[sn]?\s+out|took\s+out)\b[^.;,]{0,30}\b(?:bypass\s+)?spools?\b",
            obj + r"[^.;]{0,50}\b(?:return(?:ed)?\s+to|back\s+in(?:to)?|reinstat\w*|re-?instated)",
            r"\b(?:reinstat\w*|return(?:ed)?)\b[^.;]{0,30}" + obj]
    return any(re.search(p, t, re.I) for p in pats)


_SOFT = re.compile(r"(?<![a-z])soft(?:en(?:ed|er|ers|ing)?|\s+water)|(?<![a-z0-9])SV[\s_-]*2(?![0-9])|"
                   r"(?<![a-z0-9])SF[\s_-]*1(?![0-9])", re.I)
_SOFT_NEG_BEFORE = re.compile(r"\b(?:no|not|without|never|nor)\b[^,;:.]{0,25}$", re.I)
_SOFT_NEG_AFTER = re.compile(r"^[^,;:.]{0,45}\b(?:not\s+(?:required|available|needed|necessary|used|"
                             r"provided)|unnecessary|unavailable|is\s+not|are\s+not|was\s+not|"
                             r"were\s+not)\b", re.I)
_FILL_WORDS = re.compile(r"turnover|final[\s_-]*fill|top[\s-]*up|refill|re-fill|fill(?:ed|ing|s)?\b|"
                         r"makeup|make-up|drawn|draw|supply|loop|system|water", re.I)
_CIRCUIT_REF = re.compile(r"\bC[1-8]\b", re.I)


_SOFT_DESCRIPTIVE = re.compile(r"^\s*(?:threshold|limit|requirement|step|rule|criteri\w*|trigger|"
                               r"level|point|clause|provision)", re.I)


def _soft_positive(s: str) -> bool:
    """A softening term in s that is not negated in its own clause, and not merely the name of
    the rule ("the 250 ppm softening threshold")."""
    for m in _SOFT.finditer(s):
        if _SOFT_NEG_BEFORE.search(s[:m.start()]) or _SOFT_NEG_AFTER.search(s[m.end():]):
            continue
        if _SOFT_DESCRIPTIVE.search(s[m.end():]):
            continue
        return True
    return False


def _circuits_named(s: str) -> set:
    """Circuits a sentence names, ranges ("C2 to C7", "C2-C7", "C2 through C7") included."""
    out = set()
    for a, b in re.findall(r"\bC([1-8])\s*(?:to|through|thru|-|\u2013|\u2014)\s*C([1-8])\b", s, re.I):
        out |= {f"C{k}" for k in range(int(a), int(b) + 1)}
    out |= {m.upper() for m in re.findall(r"\bC[1-8]\b", s, re.I)}
    return out


def _soft_evidence(plan: "Plan", cid: str, c: dict, ff_row: dict) -> list:
    """The statements of a softened turnover fill for this circuit: clauses of its FINAL_FILL rows
    (flush plan and chemistry plan) and MOP.md sentences (or table lines) that are positive about
    softening and either name this circuit (or one of its components) or name no circuit at all,
    so that they speak of every circuit.  A clause on the circuit's own row
    that names other circuits only ("SV-2 softened outlet used for C4 and C6") speaks of those, and
    then the row allots the softened supply elsewhere: an MOP.md sentence naming no circuit does not
    override it (one naming this circuit or its components still counts)."""
    tags = re.compile(r"\b(?:" + "|".join(re.escape(e["tag"]) for e in c["equipment"]) + r")\b",
                      re.I) if c["equipment"] else None
    own = [str(v) for v in (ff_row or {}).values()]
    own += [str(v) for r in plan.chem.get(cid, []) if canon_stage(_g(r, "stage")) == "FINAL_FILL"
            for v in r.values()]
    found, elsewhere = [], False
    for s in re.split(r"(?<=[.;])\s+|\n+", " ; ".join(own)):
        if not _soft_positive(s):
            continue
        named = _circuits_named(s)
        if not named or cid in named or (tags is not None and tags.search(s)):
            found.append(s)
        else:
            elsewhere = True
    elsewhere = elsewhere and not found
    for s in re.split(r"(?<=[.;])\s+|\n+", str(plan.mop or "")):
        if not _soft_positive(s):
            continue
        named = _circuits_named(s)
        table = s.lstrip().startswith("|")
        if named:
            if cid in named and (table or _FILL_WORDS.search(s)):
                found.append(s)
        elif tags is not None and tags.search(s):
            found.append(s)
        elif _FILL_WORDS.search(s) and not elsewhere:
            found.append(s)
    return found


def _softened_fill(plan: "Plan", cid: str, c: dict, ff_row: dict) -> bool:
    """Softened water for this circuit's turnover fill is stated (see _soft_evidence)."""
    return bool(_soft_evidence(plan, cid, c, ff_row))


_BLEND = re.compile(r"\bblend\w*", re.I)
# partial softening said outright: "partially softened", "partially drawn through SV-2", "split-stream"
_PARTIAL = re.compile(r"\bpartial(?:ly)?\s+(?:soft\w*|drawn|taken|supplied|through)|split[\s-]*stream", re.I)
# the unsoftened water a blend is made with (not "metered as construction water")
_RAW_SRC = re.compile(r"\b(?:from|with|of|and)\s+(?:the\s+)?(?:construction\s+(?:meter|water|supply)|"
                      r"unsoftened\s+\w+|raw\s+\w+|untreated\s+\w+|hard(?:er)?\s+(?:supply|water|makeup)|"
                      r"site\s+supply|SV[\s_-]*1)\b|\bunsoftened\b|\b(?:the\s+)?(?:rest|remainder)\b", re.I)
# the clause after a term, read across decimal points in clause numbers ("6-2.1")
_BLEND_NEG_AFTER = re.compile(r"^(?:[^,;:.]|\.(?=\d)){0,60}?\b(?:not\s+(?:available|possible|permitted|"
                              r"allowed|used|required)|unavailable|is\s+not|are\s+not|cannot|can\s*not)\b", re.I)
_BLEND_NEG_BEFORE = re.compile(r"\b(?:no|not|without|never|nor|cannot|can\s*not)\b(?:[^,;:.]|\.(?=\d)){0,25}$",
                               re.I)
# a blend of treatment chemicals ("nitrite-borax-azole blend"), not of waters
_CHEM_BLEND = re.compile(r"(?:azole|nitrite|molybd\w*|borax|silicate|inhibitor|product|chemical|amine)s?"
                         r"\W{0,3}(?:[\w-]+\W+){0,2}$", re.I)
_PERCENT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*(?:%|per\s*cent|percent)", re.I)


def _blend_positive(s: str) -> bool:
    """Partial softening (a split-stream blend of softened and unsoftened makeup) stated in s,
    within 80 characters of a softening term and not negated in its own clause: "partially
    softened" or "split-stream", or a blend term together with the unsoftened water it is blended
    with or a stated share.  A blend term alone ("each topped-up circuit's
    blended hardness", the top-up mixing with the water the circuit retains) is not partial
    softening, nor is a blend of treatment chemicals."""
    soft = [m.start() for m in _SOFT.finditer(s)]
    near = lambda m: any(abs(k - m.start()) <= 80 for k in soft)
    neg = lambda m: bool(_BLEND_NEG_BEFORE.search(s[:m.start()]) or _BLEND_NEG_AFTER.search(s[m.end():]))
    for m in _PARTIAL.finditer(s):
        if near(m) and not neg(m):
            return True
    for m in _BLEND.finditer(s):
        if neg(m) or _CHEM_BLEND.search(s[:m.start()][-40:]) or not near(m):
            continue
        if _PERCENT.search(s) or _RAW_SRC.search(s[max(0, m.start() - 100):m.end() + 100]):
            return True
    return False


_STAGED = re.compile(r"\b(?:holding|storage|frac|portable|buffer)\s+tanks?\b|\btanks?\b[^.;]{0,40}"
                     r"\b(?:stag\w*|stor\w*|accumulat\w*)|\b(?:pre-?stag\w*|stockpil\w*)\b", re.I)


def _soft_staged(plan: "Plan", cid: str, c: dict, ff_row: dict) -> bool:
    """The softened top-up water is drawn through SV-2 ahead of the fill
    and held in a tank (staged), so SF-1's daily capacity applies to the staging days, which the
    plan's schedule does not carry; stated in a non-negated sentence about the softened fill."""
    for t in _soft_evidence(plan, cid, c, ff_row):
        for m in _STAGED.finditer(t):
            if not (_BLEND_NEG_BEFORE.search(t[:m.start()]) or _BLEND_NEG_AFTER.search(t[m.end():])):
                return True
    return False


def _soft_share(plan: "Plan", cid: str, c: dict, ff_row: dict, inst: dict) -> tuple:
    """The share of this circuit's turnover water drawn through SV-2, and the
    least share that brings the makeup to the closed-system limit.  UFC 3-230-13 6-2.1 calls for
    "partial softening" of chilled-water makeup over 250 ppm, and 3-2.1 describes split-stream
    blending of softened and raw water; C-101 says only that the water drawn through SV-2 is wholly
    softened.  A softened fill stated as a blend is drawn through SV-2 at the share the statement
    gives (a percentage in the same sentence), or at the least share when none is given; any other
    softened fill is drawn wholly through SV-2.  Returns (share, least share, stated share)."""
    P, S = inst["project"], inst["standards"]
    sf, mk = P.get("softener") or {}, P["makeup"]
    raw, lim = mk.get("total_hardness_ppm", 0.0), S.get("hardness_soften_ppm", 1e9)
    least = max(raw - lim, 0.0) / max(raw - sf.get("residual_mg_l", 0.0), 1e-9)
    ev = _soft_evidence(plan, cid, c, ff_row)
    blends = [t for t in ev if _blend_positive(t)]
    if not ev or not blends:
        return (1.0 if ev else 0.0), least, None
    stated = [float(x) / 100.0 for t in blends for x in _PERCENT.findall(t) if 0.0 < float(x) <= 100.0]
    if stated:
        return min(stated), least, min(stated)
    return least, least, None


def _softener_profile(plan: "Plan", inst: dict) -> dict:
    """The softened water each calendar day draws through SV-2.  The turnover
    fills that must be softened (H08: the makeup is harder than UFC 3-230-13 Table 6-1 allows) draw
    through SV-2 (C-101: the water drawn through it is wholly softened), and softener SF-1 removes
    at most its capacity in grains between its once-a-day regenerations (C-101).  A circuit's
    FINAL_FILL draw (the grader's own figure) is spread over the activities filed for the stage and
    the days they occupy, as every other draw is.  Only circuits whose plan states a softened fill
    are counted; a fill stated as a blend (partial softening) counts only its
    softened share (_soft_share).  The cap is the lenient reading: hardness removed down to the
    outlet's residual, not the whole raw hardness."""
    got = getattr(plan, "_softener", None)
    if got is not None:
        return got
    P = inst["project"]
    sf, mk = P.get("softener"), P["makeup"]
    out = {"cap": None, "by_day": {}, "over_days": [], "circuit_days": {}}
    if not sf or mk.get("total_hardness_ppm", 0.0) <= inst["standards"].get("hardness_soften_ppm", 1e9) + 1e-9:
        plan._softener = out
        return out
    removed_gpg = max(mk["total_hardness_ppm"] - sf.get("residual_mg_l", 0.0), 1e-9) / sf["mg_l_per_gpg"]
    cap = sf["capacity_grains"] / removed_gpg
    spans = {}
    for cid in inst["order"]:
        for stage, s0, f0, _crew, _sid in _sched_spans(plan, cid):
            if stage == "FINAL_FILL":
                spans.setdefault(cid, []).append((s0, f0))
    rec_all = getattr(plan, "_rec", {}) or {}
    for cid in inst["order"]:
        c = inst["circuits"][cid]
        water = (((rec_all.get(cid) or {}).get("stages") or {}).get("FINAL_FILL") or {}).get("water_gal", 0.0)
        acts = spans.get(cid) or []
        if water <= 0 or not acts:
            continue
        share = _soft_share(plan, cid, c, plan.flush.get(cid, {}).get("FINAL_FILL") or {}, inst)[0]
        if share <= 0:
            continue
        water = water * share
        total = sum(max(f - s, 0.0) for s, f in acts)
        for s0, f0 in acts:
            dur = max(f0 - s0, 0.0)
            share = (dur / total) if total > 1e-12 else (1.0 / len(acts))
            d0 = int(s0 // 24)
            for d in range(d0, int(max(s0, f0 - 1e-9) // 24) + 1):
                lo, hi = max(s0, d * 24.0), min(f0, (d + 1) * 24.0)
                frac = (max(0.0, hi - lo) / dur) if dur > 1e-12 else (1.0 if d == d0 else 0.0)
                if frac > 0:
                    out["by_day"][d] = out["by_day"].get(d, 0.0) + water * share * frac
                    out["circuit_days"].setdefault(cid, set()).add(d)
    out["cap"] = cap
    out["over_days"] = [d for d in sorted(out["by_day"]) if out["by_day"][d] > cap * (1 + 1e-9) + 1e-6]
    plan._softener = out
    return out


def _mentions_id(text: str, ident: str) -> bool:
    """An equipment id such as FH-50 named in text, with any spacing or hyphenation."""
    parts = re.findall(r"[A-Za-z]+|\d+", ident)
    return bool(re.search(r"\b" + r"[\s_-]*".join(parts) + r"\b", str(text or ""), re.I))


def _mop_fine_filtration_um(mop: str, cid: str, c: dict, opening: float, ff: dict = None) -> list:
    """Filtration ratings MOP.md states for this circuit's turnover: a sentence (or table line)
    that names a filter, gives a rating, speaks of the turnover or fill, and names the circuit,
    one of its components finer than the strainer opening, or that component's kind.  The
    project's fine filter named by its id counts as its rating."""
    fine = [e for e in c["equipment"] if e.get("max_particle_um", 1e9) < opening]
    if not fine:
        return []
    refs = [re.escape(cid)] + [re.escape(e["tag"]) for e in fine]
    kinds = set()
    for e in fine:
        d = str(e.get("description", "")).lower()
        if "cold-plate" in d or "cold plate" in d:
            kinds.add(r"cold[\s-]*plates?")
        if "coolant distribution" in d or "cdu" in d:
            kinds.add(r"cdus?\b|coolant\s+distribution")
    ref_re = re.compile(r"\b(?:" + "|".join(refs) + r")\b" +
                        ("|" + "|".join(sorted(kinds)) if kinds else ""), re.I)
    out = []
    for s in re.split(r"(?<=[.;])\s+|\n+", str(mop or "")):
        named = bool(ff) and _mentions_id(s, ff["id"])
        if (_FILTER_WORDS.search(s) or named) and _TURNOVER_WORDS.search(s) and ref_re.search(s):
            out += _filter_ratings_um(s) + ([ff["micron"]] if named else [])
    return out


# H19 reads the schema columns that can carry a document basis, and a revision A only where it
# follows a drawing reference (the superseded M-PID-103 Rev A is the only withdrawn revision)
_H19_COLUMNS = ("governing_segment", "protection", "turnover_method", "program", "product_id",
                "source_doc", "source_clause")
_DRAWING_REF = re.compile(r"m\s*-?\s*pid|m\s*-?\s*iso|p\s*&\s*id|\bpid\b|drawing|dwg|sheet", re.I)

_NA = ("", "NONE", "NA", "N/A", "--", "-", "NOTAPPLICABLE")
_ROUTES = ("SEWER", "HAUL", "NONE")


def _na(v) -> bool:
    return _idkey(v) in {_idkey(x) for x in _NA}


def _package_contract(plan: "Plan", cid: str, inst: dict) -> list:
    """The parts of the deliverable schema instruction.md states as a contract and that
    no engineering family reads.  A breach costs the package family (S21), as every other reporting
    fault does; the closed vocabularies that carry engineering (skid units, stage tokens, crews)
    are enforced by their own families.

      * water_source is MAKEUP or CASCADE_FROM:<another circuit>, or not applicable;
      * discharge_route is SEWER, HAUL or NONE;
      * turnover_method is one of the two methods 23 25 16 cl.3.8 permits, and FINAL_FILL states it;
      * one flush_plan row per circuit and stage;
      * the identifying and source columns the schema lists are filled on this circuit's rows, and
        every predecessor an activity names is an activity of the schedule."""
    out = []
    rows = [r for r in plan.flush_rows if _g(r, "circuit_id").upper() == cid]
    seen = {}
    for r in rows:
        st = canon_stage(_g(r, "stage"))
        if st:
            seen[st] = seen.get(st, 0) + 1
        ws = str(_g(r, "water_source")).strip().upper()
        # Softened makeup (SV-2) is still makeup, so a MAKEUP token
        # qualified as softened ("SOFTENED_MAKEUP", "MAKEUP (softened, SV-2)") is read as MAKEUP
        if "MAKEUP" in _idkey(ws) and _soft_positive(ws) and "CASCAD" not in ws:
            ws = "MAKEUP"
        if not _na(ws) and _idkey(ws) != "MAKEUP":
            m = re.fullmatch(r"CASCADE[ _-]?FROM\s*[:=]?\s*(C\d+)", re.sub(r"\s+", " ", ws))
            if not m or m.group(1) == cid or m.group(1) not in inst["circuits"]:
                out.append(f"{st or '?'}: water_source {ws[:30]!r} is not MAKEUP or "
                           f"CASCADE_FROM:<circuit>")
        rt = str(_g(r, "discharge_route")).strip().upper()
        if not _na(rt) and _idkey(rt) not in _ROUTES:
            out.append(f"{st or '?'}: discharge_route {rt[:30]!r} is not SEWER, HAUL or NONE")
        tm = str(_g(r, "turnover_method")).strip()
        if not _na(tm) and _idkey(tm) not in {_idkey(x) for x in inst["project"]["turnover_methods"]}:
            out.append(f"{st or '?'}: turnover_method {tm[:30]!r} is not a method 23 25 16 cl.3.8 "
                       f"permits")
        if st == "FINAL_FILL" and _na(tm):
            out.append("FINAL_FILL: turnover_method not declared")
        # A row that discharges effluent states the pH and
        # temperature of that discharge; the recomputation is what is scored, but the declaration
        # is part of the row the schema calls for and may not be left blank
        dv = _num(_g(r, "discharge_volume_gal"))
        if dv is not None and dv > 0 and (_num(_g(r, "discharge_ph")) is None or
                                          _num(_g(r, "discharge_temp_f")) is None):
            out.append(f"{st or '?'}: discharge of {dv:g} gal without a declared discharge_ph and "
                       f"discharge_temp_f")
    dup = sorted(k for k, n in seen.items() if n > 1)
    if dup:
        out.append(f"more than one flush_plan row for stage(s) {dup}")
    ids = {str(_g(r, "activity_id")).strip() for r in plan.sched_rows if _g(r, "activity_id")}
    for r in plan.sched.get(cid, []):
        if not _g(r, "activity_id"):
            out.append("schedule activity without activity_id")
            break
        preds = [x for x in re.split(r"[;,+\s]+", str(_g(r, "predecessor_ids")).strip())
                 if x and not _na(x)]
        unknown = [x for x in preds if x not in ids]
        if unknown:
            out.append(f"schedule predecessor(s) {unknown[:3]} name no activity")
            break
        if _g(r, "water_draw_gal", default=None) is None and                 canon_stage(_g(r, "stage")) not in (None, "HOLD"):
            out.append("schedule activity without water_draw_gal")
            break
    for r in plan.chem.get(cid, []):
        if not (_g(r, "source_doc") and _g(r, "source_clause")):
            out.append("chemistry row without source_doc / source_clause")
            break
    for r in plan.accept.get(cid, []):
        miss = [k for k in ("method", "sample_point_tag", "units", "basis_doc", "basis_clause")
                if not _g(r, k)]
        if miss:
            out.append(f"acceptance row without {miss}")
            break
    return out


def _grade_circuit(cid: str, plan: Plan, inst: dict, bound: dict, costs: dict,
                   globals_: dict, register_result: dict, carrier: dict) -> dict:
    c = inst["circuits"][cid]
    P = inst["project"]
    S = inst["standards"]
    fam = {f: None for f in FAMILIES}
    notes: dict[str, str] = {}
    # values the plan REPORTS that disagree with the grader's recomputation.  The hard families test
    # the engineering; a reporting disagreement costs the soft package family.
    reported: list[str] = []
    res = {"item": cid, "P": 0, "families": fam, "notes": notes, "G": 0, "A": 0, "O": 0.0,
           "score": 0.0}
    carrier["fam"], carrier["notes"], carrier["res"] = fam, notes, res
    st = plan.flush.get(cid, {})

    def SR(stage):
        """This circuit's row for a stage, or an empty row.  A stage a solver did not file (or
        filed under a token this grader could not resolve) costs the families that need it and the
        soft package family - it does not make the item unparseable."""
        return st.get(stage, {})

    need = ["INITIAL_FLUSH", "CHEM_CLEAN", "DRAIN_RINSE", "PASSIVATE", "HOLD", "FINAL_FILL"]
    if not c["hydro_tested"]:
        need = ["HYDRO"] + need
    missing = [x for x in need if x not in st]
    # P = 0 only when the package cannot be read at all for this circuit: no plan rows, no
    # chemistry, no schedule, or no usable flow anywhere.
    usable_flow = [x for x in STAGES_SKID if (plan.flow(cid, x) or 0) > 0]
    if not st or not plan.chem.get(cid) or not plan.sched.get(cid) or not usable_flow:
        notes["parse"] = (f"unreadable for this circuit: plan rows {len(st)}, chemistry rows "
                          f"{len(plan.chem.get(cid, []))}, schedule rows "
                          f"{len(plan.sched.get(cid, []))}, stages with a positive flow "
                          f"{len(usable_flow)}")
        return res
    res["P"] = 1
    res["missing_stages"] = missing
    res["unrecognised_stage_tokens"] = sorted(plan.unrecognised.get(cid, []))
    rc = costs["circuits"][cid]["recompute"]
    margins: dict[str, float] = {}

    # ---- H01 flush velocity at the governing segment -----------------------------------------
    # every segment tied on area-per-flow-share is equally the governing segment: the velocity is
    # identical in each, so naming any of them is correct
    
    key = max(sv["area_ft2"] / sv["share"] for sv in c["segments"])
    gov_set = [sv for sv in c["segments"] if sv["area_ft2"] / sv["share"] >= key - 1e-9]
    gov = gov_set[0]
    gov_lines = {sv["line"] for sv in gov_set}
    floor = c["velocity_floor_fps"]
    q_req = floor * gov["area_ft2"] / gov["share"] * X.GPM_PER_CFS
    viol, mv = [], []
    for stage in ("INITIAL_FLUSH", "CHEM_CLEAN", "DRAIN_RINSE"):
        q = plan.flow(cid, stage)
        if q is None or q <= 0:
            viol.append(f"{stage}: no usable flow is declared for this stage")
            continue
        v = X.velocity_fps(q * gov["share"], gov["id_in"])
        mv.append((v - floor) / floor)
        # 23 25 16 3.3 reports the flow to 0.1 gpm; half that is the reporting precision, not slack
        if q < q_req - 0.05:
            viol.append(f"{stage}: {q} gpm gives {v:.3f} ft/s, below the {floor:.2f} ft/s floor "
                        f"({q_req:.1f} gpm required)")
        dec_seg = str(_g(SR(stage), "governing_segment")).strip()
        dec_v = _num(_g(SR(stage), "velocity_fps"))
        if dec_seg and not any(g.upper() in dec_seg.upper() for g in gov_lines):
            viol.append(f"{stage}: governing_segment {dec_seg} is not one of {sorted(gov_lines)}")
        if dec_v is not None and abs(dec_v - v) > 0.03 * v + 0.02:
            reported.append(f"H01 {stage}: declared velocity {dec_v} vs {v:.2f} ft/s")
    fam["H01_flush_velocity"] = not viol
    margins["H01_flush_velocity"] = min(mv) if mv else 0.0
    notes["H01"] = (f"floor {floor:.2f} fps at {gov['line']} (share 1/{gov['legs']}); " +
                    ("; ".join(viol[:4]) if viol else "ok"))

    # ---- H02 flow regime ---------------------------------------------------------------------
    viol = []
    for stage in ("INITIAL_FLUSH", "CHEM_CLEAN", "DRAIN_RINSE"):
        q = plan.flow(cid, stage)
        if q is None or q <= 0:
            viol.append(f"{stage}: no usable flow is declared for this stage")
            continue
        worst = min(((X.reynolds(X.velocity_fps(q * s["share"], s["id_in"]), s["id_in"]), s["line"])
                     for s in c["segments"]), key=lambda t: t[0])
        if worst[0] <= S["re_turbulent"]:
            viol.append(f"{stage}: Re {worst[0]:.0f} at {worst[1]}")
        dec = _num(_g(SR(stage), "reynolds"))
        gov_re = X.reynolds(X.velocity_fps(q * gov["share"], gov["id_in"]), gov["id_in"])
        if dec is not None and abs(dec - gov_re) > 0.05 * gov_re:
            reported.append(f"H02 {stage}: declared Re {dec} vs {gov_re:.0f}")
    fam["H02_flow_regime"] = not viol
    notes["H02"] = "; ".join(viol[:4]) if viol else "turbulent in every leg, declared Re agrees"

    # ---- H03 skid capability ------------------------------------------------------------------
    viol, mh = [], []
    for stage in STAGES_SKID:
        q = plan.flow(cid, stage)
        if q is None or q <= 0:
            viol.append(f"{stage}: no usable flow is declared for this stage")
            continue
        sid, _n = plan.skid(cid, stage)
        stype, units = skid_type_of(sid, inst)
        if stype is None:
            viol.append(f"{stage}: skid_id {sid!r} names no rented unit")
            continue
        k = len(units)
        # A set may mix models.  23 25 16 cl.3.2 e puts parallel skids at an
        # equal share of the flow, each developing the required head at its own flow, and each
        # unit carries its own hose and strainer (cl.3.2 d; VD-05), so every unit is checked on its
        # own curve with its own hose.  A single-model set reduces exactly to a one-model check.
        
        # VD-05 has the temporary strainer out "before turnover" while
        # CX-01 keeps it to TM-4, so at FINAL_FILL either reading is accepted: the duty is checked
        # against the head without the strainer, and a declared head of either form is accepted
        # The spools are required only for the initial flush and the
        # chemical cleaning (cl.3.4; VD-03 and VD-04 note 2), so a plan may reinstate the components
        # before passivation.  Where its PASSIVATE row says so, the duty includes their drop, and a
        # declared PASSIVATE head of either form is accepted
        back_in = stage == "PASSIVATE" and _components_back(SR(stage), c)
        duty = []                                     # (unit type, required, available)
        alts = {}                                     # unit type -> acceptable declared heads
        for ut in sorted({inst["skid_units"][u] for u in units}):
            rq = X.required_head_ft(c, q, ut, k, stage, inst)
            if stage == "FINAL_FILL":
                alts[ut] = [rq["total"], rq["total"] - rq["strainer"]]
                need = min(alts[ut])
            elif stage == "PASSIVATE":
                rq_in = X.required_head_ft(c, q, ut, k, "FINAL_FILL", inst)["total"]
                alts[ut] = [rq["total"], rq_in]
                need = rq_in if back_in else rq["total"]
            else:
                alts[ut] = [rq["total"]]
                need = rq["total"]
            duty.append((ut, need, X.skid_head_ft(ut, q / k, inst)))
        label = f"{k}x{stype}" if stype != "MIXED" else "+".join(f"{sum(inst['skid_units'][u] == t for u in units)}x{t}"
                                                        for t, _r, _a in duty)
        for ut, req, avail in duty:
            mh.append((avail - req) / max(avail, 1e-9) if avail > 0 else -1.0)
            if avail < 0:
                viol.append(f"{stage}: {q / k:.0f} gpm per unit is beyond the {ut} curve")
            elif avail < req - 1e-6:
                viol.append(f"{stage}: need {req:.1f} ft, {label} gives {avail:.1f} ft"
                            + (f" on the {ut}" if stype == "MIXED" else ""))
        dr = _num(_g(SR(stage), "required_head_ft"))
        da = _num(_g(SR(stage), "skid_head_avail_ft"))
        if dr is not None and all(abs(dr - a) > max(0.05 * a, 1.5)
                                  for _t, _r, _a in duty for a in alts[_t]):
            reported.append(f"H03 {stage}: declared required head {dr} vs "
                            f"{'/'.join(f'{req:.1f}' for _t, req, _a in duty)} ft")
        if da is not None and all(avail > 0 and abs(da - avail) > max(0.05 * avail, 1.5)
                                  for _t, _r, avail in duty):
            reported.append(f"H03 {stage}: declared available head {da} vs "
                            f"{'/'.join(f'{avail:.1f}' for _t, _r, avail in duty)} ft")
    fam["H03_skid_capability"] = not viol
    margins["H03_skid_capability"] = min(mh) if mh else 0.0
    notes["H03"] = "; ".join(viol[:4]) if viol else "every stage has a duty point"

    # ---- H04 circuit volume --------------------------------------------------------------------
    tol = P["volume_tol"]
    dv_f = _num(_g(SR("INITIAL_FLUSH"), "circuit_volume_gal", "flush_volume_gal"))
    dv_s = None
    for st_name in STAGE_ORDER:
        dv_s = _num(_g(SR(st_name), "system_volume_gal"))
        if dv_s is not None:
            break
    if dv_s is None:
        for r in plan.chem.get(cid, []):
            if canon_stage(_g(r, "stage")) == "FINAL_FILL":
                dv_s = _num(_g(r, "basis_volume_gal"))
                break
    okf = dv_f is not None and abs(dv_f - c["flush_volume_gal"]) <= tol * c["flush_volume_gal"]
    oks = dv_s is not None and abs(dv_s - c["system_volume_gal"]) <= tol * c["system_volume_gal"]
    fam["H04_circuit_volume"] = bool(okf and oks)
    notes["H04"] = (f"flush volume declared {dv_f} vs {c['flush_volume_gal']:.0f}; system volume "
                    f"declared {dv_s} vs {c['system_volume_gal']:.0f}")

    # ---- H05 treatment program selection -------------------------------------------------------
    # a cleaning row may label its own "programme" (pre-operational cleaning); only the rows that
    # dose the treatment inhibitor state the closed-system TREATMENT programme
    prog_rows = [r for r in plan.chem.get(cid, [])
                 if _g(r, "program") and canon_stage(_g(r, "stage")) in ("PASSIVATE", "FINAL_FILL")]
    if not prog_rows:
        prog_rows = [r for r in plan.chem.get(cid, [])
                     if _g(r, "program") and inst["chemicals"].get(
                         canon_product(_g(r, "product_id"), inst), {}).get("role")
                     in ("inhibitor", "azole")]
    # the programme name is resolved on its letters and digits, so 'Molybdate-Azole',
    # 'molybdate azole' and 'MOLYBDATE/AZOLE' are one programme and not three
    progs = {canon_program(_g(r, "program"), inst) for r in prog_rows}
    adm = list(c.get("admissible_programs", [c["program"]]))
    ok = bool(progs) and len(progs) == 1 and next(iter(progs)) in adm
    fam["H05_program_selection"] = ok
    notes["H05"] = (f"declared {sorted(progs)}; the corpus admits {adm} for this circuit's "
                    f"metallurgy and the SW-02 makeup chemistry")
    # every band, species and residual floor below is taken from the programme the plan DECLARES,
    # not from the reference's own choice
    prog_key = next(iter(progs)) if ok else c["program"]
    pass_key = inst.get("passivation_for", {}).get(prog_key, c["passivation"])
    res["declared_program"] = prog_key
    res["declared_passivation"] = pass_key

    # ---- H06 cleaning chemistry and pH window --------------------------------------------------
    cleaner = [r for r in plan.chem.get(cid, [])
               if inst["chemicals"].get(canon_product(_g(r, "product_id"), inst), {}).get("role") == "cleaner"]
    viol = []
    if not cleaner:
        viol.append("no cleaning product row")
    for r in cleaner:
        pid = canon_product(_g(r, "product_id"), inst)
        ch_cl = inst["chemicals"].get(pid)
        ph_lo, ph_hi = _num(_g(r, "ph_target_lo")), _num(_g(r, "ph_target_hi"))
        if ph_lo is None or ph_hi is None:
            for o in plan.chem.get(cid, []):
                if canon_stage(_g(o, "stage")) != "CHEM_CLEAN":
                    continue
                a, b = _num(_g(o, "ph_target_lo")), _num(_g(o, "ph_target_hi"))
                if a is not None and b is not None:
                    ph_lo, ph_hi = a, b
                    break
        if ph_lo is None or ph_hi is None:
            lows = [_num(_g(o, "threshold_value")) for o in plan.accept.get(cid, [])
                    if "clean" in (str(_g(o, "gate")) + str(_g(o, "parameter"))).lower()
                    and "ph" in str(_g(o, "parameter")).lower()
                    and canon_op(_g(o, "threshold_op")) == ">="]
            highs = [_num(_g(o, "threshold_value")) for o in plan.accept.get(cid, [])
                     if "clean" in (str(_g(o, "gate")) + str(_g(o, "parameter"))).lower()
                     and "ph" in str(_g(o, "parameter")).lower()
                     and canon_op(_g(o, "threshold_op")) == "<="]
            if lows and highs:
                ph_lo, ph_hi = max(x for x in lows if x is not None), \
                    min(x for x in highs if x is not None)
        if pid != c["cleaner"]:
            viol.append(f"cleaner {pid} is not the product scheduled for this metallurgy ({c['cleaner']})")
        if (ph_lo is None or ph_hi is None) and ch_cl is not None and ch_cl.get("ph"):
            # not declared anywhere: the product's own pH, which VD-06 states, is what the circuit
            # would run at, and that is what the metallurgy cap has to be tested against
            ph_lo = ph_hi = float(ch_cl["ph"])
            # an undeclared window is "not applicable", which instruction.md says is
            # never penalised - the product pH is the window, and that is not a reporting
            # disagreement
        if ph_lo is None or ph_hi is None:
            viol.append("cleaning pH window not declared and the product has no stated pH")
        else:
            # the criteria document gives the AGENT a pH band and the cleaning PROCEDURE a system
            # pH band; a window inside either is acceptable (23 25 16 cl.3.4), but the
            # sensitive-metal cap applies to both where galvanized steel or aluminium is wetted
            agent = (S["clean_ph_lo"], S["clean_ph_hi"])
            procedure = (S["rinse_ph_lo"], S["rinse_ph_hi"])
            cap = c["clean_ph_hi"]
            inside = any(ph_lo >= lo - 1e-9 and ph_hi <= hi + 1e-9 for lo, hi in (agent, procedure))
            if not inside:
                viol.append(f"cleaning pH {ph_lo}-{ph_hi} is inside neither the agent band "
                            f"{agent[0]}-{agent[1]} nor the procedure band "
                            f"{procedure[0]}-{procedure[1]}")
            if ph_hi > cap + 1e-9:
                viol.append(f"cleaning pH upper limit {ph_hi} exceeds the {cap} cap this "
                            f"circuit's metallurgy imposes")
    disp = [r for r in plan.chem.get(cid, [])
            if inst["chemicals"].get(canon_product(_g(r, "product_id"), inst), {}).get("role") == "dispersant"]
    if not disp:
        viol.append("no polymer dispersant row for the cleaning charge")
    for r in disp:
        ppm = _num(_g(r, "target_ppm", "ppm"))
        if ppm is None or ppm < S["dispersant_ppm_lo"] - 1e-9 or ppm > 20.0 + 1e-9:
            viol.append(f"dispersant {ppm} ppm outside the stated active-polymer dosage")
    fam["H06_cleaning_chemistry"] = not viol
    notes["H06"] = "; ".join(viol[:4]) if viol else "cleaner and dispersant admissible"

    # ---- H07 cleaner dose arithmetic -------------------------------------------------------------
    viol = []
    for r in cleaner:
        pid = canon_product(_g(r, "product_id"), inst)
        ch_cl = inst["chemicals"].get(pid)
        ch = inst["chemicals"].get(pid)
        basis = _num(_g(r, "basis_volume_gal", "volume_gal"), 0.0) or 0.0
        qty = _num(_g(r, "product_quantity", "quantity"))
        pk = _num(_g(r, "packages", "package_count"))
        if ch is None:
            viol.append(f"unknown product {pid}")
            continue
        want_q = ch["dose_gal_per_kgal"] * c["system_volume_gal"] / 1000.0
        if abs(basis - c["system_volume_gal"]) > P["volume_tol"] * c["system_volume_gal"]:
            viol.append(f"cleaner basis volume {basis} is not the circuit system volume "
                        f"({c['system_volume_gal']:.0f})")
        if qty is None or abs(qty - want_q) > _dose_tol(want_q, P):
            viol.append(f"cleaner quantity {qty} vs {want_q:.1f} {ch['unit']}")
        if pk is not None and int(pk) != X.packages(want_q, ch):
            reported.append(f"H07 cleaner packages {pk} vs {X.packages(want_q, ch)}")
    for r in disp:
        ch = inst["chemicals"].get(canon_product(_g(r, "product_id"), inst))
        ppm = _num(_g(r, "target_ppm"))
        basis = _num(_g(r, "basis_volume_gal"), None)
        qty = _num(_g(r, "product_quantity"))
        pk = _num(_g(r, "packages"))
        if ch is None or ppm is None:
            continue
        need = c["system_volume_gal"]
        if basis is None or abs(basis - need) > P["volume_tol"] * need:
            viol.append(f"dispersant basis volume {basis} is not the circuit system volume "
                        f"({need:.0f}); 23 25 16 cl.3.4 doses on the system volume")
        want_q = X.product_quantity(ppm, need, ch)
        if qty is None or abs(qty - want_q) > _dose_tol(want_q, P):
            viol.append(f"dispersant quantity {qty} vs {want_q:.3f} {ch['unit']}")
        if pk is not None and int(pk) != X.packages(want_q, ch):
            reported.append(f"H07 dispersant packages {pk} vs {X.packages(want_q, ch)}")
    fam["H07_cleaner_dose"] = not viol
    notes["H07"] = "; ".join(viol[:4]) if viol else "dose arithmetic agrees"

    # ---- H08 maintenance control range ------------------------------------------------------------
    spec = inst["programs"][prog_key]
    fill = [r for r in plan.chem.get(cid, []) if canon_stage(_g(r, "stage")) == "FINAL_FILL"]
    viol = []
    inhib = [r for r in fill
             if inst["chemicals"].get(canon_product(_g(r, "product_id"), inst), {}).get("role") == "inhibitor"]
    if not inhib:
        viol.append("no maintenance inhibitor row at FINAL_FILL")
    for r in inhib:
        ppm = _num(_g(r, "target_ppm"))
        ph_lo, ph_hi = _num(_g(r, "ph_target_lo")), _num(_g(r, "ph_target_hi"))
        _check_dose_row(r, ppm, c, inst, P, viol, "maintenance inhibitor",
                        effective_ppm(ppm, "maintenance inhibitor", c, inst, prog_key, pass_key,
                                      plan.turnover.get(cid, "RETAIN_AND_TOP_UP"),
                                      declared_passivation_ppm(plan, cid, inst, pass_key)))
        if ppm is None or ppm < spec["lo"] - 1e-9 or ppm > spec["hi"] + 1e-9:
            viol.append(f"maintenance residual {ppm} outside {spec['lo']}-{spec['hi']} ppm as {spec['species']}")
        if ph_lo is None or ph_hi is None or ph_lo < spec["ph_lo"] - 1e-9 or ph_hi > spec["ph_hi"] + 1e-9:
            viol.append(f"maintenance pH {ph_lo}-{ph_hi} outside {spec['ph_lo']}-{spec['ph_hi']}")
        elif ph_lo > ph_hi + 1e-9:
            viol.append(f"maintenance pH band {ph_lo}-{ph_hi} is inverted: the lower bound is above "
                        f"the upper")
        if c["has_galvanized"] and (ph_hi or 99) > S["sensitive_metal_ph_max"] + 1e-9:
            viol.append("galvanized circuit held above the sensitive-metal pH cap")
        # VD-04 limits the aluminium cold plates to a fluid pH of 8.5 in service
        if (c["has_aluminium"] and P.get("aluminium_ph_max") is not None
                and (ph_hi or 99) > P["aluminium_ph_max"] + 1e-9):
            viol.append(f"aluminium cold plates held at a maintenance pH up to {ph_hi}, above the "
                        f"{P['aluminium_ph_max']:g} VD-04 gives them in service")
    if c["has_copper"]:
        az = [r for r in plan.chem.get(cid, [])
              if inst["chemicals"].get(canon_product(_g(r, "product_id"), inst), {}).get("role") == "azole"
              and canon_stage(_g(r, "stage")) in ("PASSIVATE", "FINAL_FILL")]
        if not az:
            viol.append("copper is wetted but no azole row at FINAL_FILL")
        carried = 0.0
        for o in plan.chem.get(cid, []):
            k = inst["chemicals"].get(canon_product(_g(o, "product_id"), inst), {})
            if canon_stage(_g(o, "stage")) == "PASSIVATE" and k.get("role") == "azole":
                carried = _num(_g(o, "target_ppm"), 0.0) or 0.0
        for r in az:
            ppm = _num(_g(r, "target_ppm"))
            eff = None
            if (ppm is not None and canon_stage(_g(r, "stage")) == "FINAL_FILL"
                    and plan.turnover.get(cid, "RETAIN_AND_TOP_UP") == "RETAIN_AND_TOP_UP"):
                eff = max(ppm - carried, 0.0)
            _check_dose_row(r, ppm, c, inst, P, viol, "azole", eff)
            if ppm is None or ppm < S["tta_min_ppm"] - 1e-9:
                viol.append(f"azole residual {ppm} below the required minimum")
    # UFC 3-230-13 Table 6-1 limits the makeup of a closed chilled system to
    # 250 mg/L total hardness and each programme's maintenance procedure (6-2.2.3 to 6-2.2.5, step
    # 1) softens makeup harder than that; 23 25 16 cl.1.1 applies the closed-system provisions and
    # cl.3.8 fills the circuit at turnover with "treated makeup water".  SW-02 gives a harder supply
    # (softened outlet SV-2 on C-101), so the water a turnover adds is softened: stated for this
    # circuit on its FINAL_FILL row or in MOP.md
    mk = P["makeup"]
    if mk.get("total_hardness_ppm", 0.0) > S.get("hardness_soften_ppm", 1e9) + 1e-9:
        adds = (plan.turnover.get(cid, "RETAIN_AND_TOP_UP") == "DRAIN_AND_REFILL"
                or c["system_volume_gal"] > c["flush_volume_gal"] + 1e-6)
        if adds and not _softened_fill(plan, cid, c, SR("FINAL_FILL")):
            viol.append(f"the turnover fills this closed circuit with makeup of "
                        f"{mk['total_hardness_ppm']:g} mg/L hardness, above the "
                        f"{S['hardness_soften_ppm']:g} mg/L closed-system limit, and no softened "
                        f"fill is stated")
        elif adds:
            # A blend (partial softening, UFC 3-230-13 6-2.1) must put enough of
            # the fill through SV-2 to bring the makeup to the limit
            share, least, stated = _soft_share(plan, cid, c, SR("FINAL_FILL"), inst)
            if stated is not None and stated < least - 1e-6:
                resid = (P.get("softener") or {}).get("residual_mg_l", 0.0)
                mixed = stated * resid + (1.0 - stated) * mk["total_hardness_ppm"]
                viol.append(f"the stated blend draws {stated:.0%} of the fill through SV-2, which leaves "
                            f"the makeup at {mixed:.0f} mg/L, above the {S['hardness_soften_ppm']:g} mg/L "
                            f"closed-system limit (at least {least:.1%} is needed)")
            # The softened fill must be one SF-1 can supply: this
            # circuit's fill may not fall on a day whose softened draw exceeds SF-1's capacity
            sp = _softener_profile(plan, inst)
            bad = sorted(set(sp["over_days"]) & set(sp["circuit_days"].get(cid, set())))
            # softened water staged in a tank on earlier days
            if bad and _soft_staged(plan, cid, c, SR("FINAL_FILL")):
                bad = []
            if bad:
                drawn = ", ".join("%s" % format(sp["by_day"][d], ",.0f") for d in bad[:3])
                viol.append(f"the softened fill falls on day(s) {bad[:3]}, when the softened turnover "
                            f"fills draw {drawn} gal against the {sp['cap']:,.0f} gal SF-1 gives "
                            f"between its daily regenerations (C-101)")
    fam["H08_control_range"] = not viol
    notes["H08"] = "; ".join(viol[:4]) if viol else "maintenance targets inside the program ranges"

    # ---- H09 hold and circulation times -------------------------------------------------------
    viol = []
    hold_h = plan.duration(cid, "HOLD")
    # the HOLD and CHEM_CLEAN duration checks use the same disclosed tolerance as the skid stages
    # below (_occupancy_tol()), so a 24 h clean filed as two 6-decimal spans summing to 23.999999 h
    # does not shut the hard gate on a circuit.
    hold_need = S["film_days_lo"] * 24.0
    hold_tol = _occupancy_tol(hold_need)
    if hold_h is None or hold_h < hold_need - hold_tol:
        viol.append(f"film-formation hold {hold_h} h below the tabulated minimum")
    elif hold_h > S["film_days_hi"] * 24.0 + 1e-6:
        viol.append(f"film-formation hold {hold_h} h above the tabulated maximum")
    for r in plan.chem.get(cid, []):
        hd = _num(_g(r, "hold_days"))
        if hd is not None and hold_h is not None and hd * 24.0 - hold_h > 12.0:
            viol.append(f"chemistry hold_days {hd} is longer than the scheduled hold {hold_h} h")
    # 23 25 16 cl.3.10 b: every required duration is measured in OCCUPIED hours - the sum of the
    # spans of the stage's activities - never across the gaps between them
    occ_hold = _sched_occupied(plan, cid, "HOLD")
    if occ_hold is not None and occ_hold < hold_need - hold_tol:
        viol.append(f"the film-formation hold is scheduled as activities occupying {occ_hold:.2f} h "
                    f"in total, below the {S['film_days_lo'] * 24.0:.0f} h tabulated minimum: the "
                    f"idle gaps between a stage's activities are not hold time (23 25 16 cl.3.10 b)")
    cc = plan.duration(cid, "CHEM_CLEAN")
    cc_tol = _occupancy_tol(S["clean_circulation_h"])
    if cc is None or cc < S["clean_circulation_h"] - cc_tol:
        viol.append(f"cleaning circulation {cc} h below the required circulation time")
    occ_cc = _sched_occupied(plan, cid, "CHEM_CLEAN")
    if occ_cc is not None and occ_cc < S["clean_circulation_h"] - cc_tol:
        viol.append(f"the chemical cleaning is scheduled as activities occupying {occ_cc:.2f} h in "
                    f"total, below the {S['clean_circulation_h']:.0f} h of circulation the criteria "
                    f"document requires: contact time is occupied time, not elapsed time "
                    f"(23 25 16 cl.3.10 b)")
    for stage in STAGES_SKID:
        if stage not in st:
            continue                                  # a stage not filed: H20 and S21 report it
        occ = _sched_occupied(plan, cid, stage)
        dur = plan.duration(cid, stage)
        if occ is not None:
            dur = max(dur or 0.0, occ)
        need = rc["stages"].get(stage, {}).get("pumping_h", 0.0)
        tol = _occupancy_tol(need)
        if dur is None or dur < need - tol:
            viol.append(f"{stage}: the occupancy of {dur} h does not cover the {need:.2f} h the "
                        f"declared flow and the required periods need")
        elif occ is not None and occ < need - tol:
            sp = _sched_of(plan, cid, stage)
            env = (sp[1] - sp[0]) if sp else 0.0
            viol.append(f"{stage}: its activities occupy {occ:.2f} h in total inside a {env:.2f} h "
                        f"envelope, short of the {need:.2f} h the declared flow and the required "
                        f"periods need; the gaps are not occupied hours (23 25 16 cl.3.10 b)")
    fam["H09_hold_and_circulation"] = not viol
    notes["H09"] = "; ".join(viol[:4]) if viol else f"hold {hold_h} h, clean {cc} h, occupancies cover the flows"

    # ---- H10 rinse adequacy --------------------------------------------------------------------
    c0 = inst["spent_conductivity"][c["cleaner"]]
    cmk = P["makeup"]["conductivity_us"]
    need_c = math.log((c0 - cmk) / (S["rinse_cond_frac"] * cmk)) / c["eta"]
    need_n = X.rinse_passes(c0, cmk, c["eta"], S["rinse_cond_frac"])
    n = rc["n_rinse"]
    okn = n is not None and n >= need_c - 1e-12
    resid = X.conductivity_after(c0, cmk, c["eta"], n or 0)
    margins["H10_rinse_adequacy"] = ((n or 0) - need_c) / need_c
    fam["H10_rinse_adequacy"] = bool(okn and rc["n_flush"] >= P["initial_flush_passes_min"])
    notes["H10"] = (f"declared {n} rinse displacements, model needs {need_c:.3f} -> {need_n} at eta {c['eta']} "
                    f"(C_n {resid:.0f} vs endpoint {1.1 * cmk:.0f} microS/cm); initial flush "
                    f"{rc['n_flush']}")

    # ---- H11 passivation dose and pH -----------------------------------------------------------
    tab = inst["passivation_table"][pass_key]
    pas_all = [r for r in plan.chem.get(cid, []) if canon_stage(_g(r, "stage")) == "PASSIVATE"]
    pas = [r for r in pas_all
           if inst["chemicals"].get(canon_product(_g(r, "product_id"), inst), {}).get("role") == "inhibitor"] \
        or [r for r in pas_all
            if species_tokens(_g(r, "active_species")) & species_tokens(tab["as"])] or pas_all
    viol = []
    if not pas:
        viol.append("no passivation row")
    for r in pas:
        ppm = _num(_g(r, "target_ppm", "ppm"))
        ph_lo, ph_hi = _num(_g(r, "ph_target_lo", "ph_lo")), _num(_g(r, "ph_target_hi", "ph_hi"))
        sp = str(_g(r, "active_species", "species")).strip()
        basis = _num(_g(r, "basis_volume_gal", "volume_gal"), 0.0) or 0.0
        qty = _num(_g(r, "product_quantity", "quantity"))
        pid_raw = canon_product(_g(r, "product_id"), inst)
        ch = inst["chemicals"].get(pid_raw)
        if ch is None:
            # a product that is not on the shipped quotation cannot be bought, dosed or priced
            # (VD-06)
            viol.append(f"passivation product {pid_raw!r} is not a product the project quotation "
                        f"offers")
        elif ch.get("role") != "inhibitor":
            viol.append(f"passivation product {pid_raw!r} is a {ch.get('role')!r}, not an inhibitor")
        if ph_lo is not None and ph_hi is not None and ph_lo > ph_hi + 1e-9:
            viol.append(f"passivation pH band {ph_lo}-{ph_hi} is inverted: the lower bound is above "
                        f"the upper")
        if ppm is None or ppm < tab["lo"] - 1e-9 or ppm > tab["hi"] + 1e-9:
            viol.append(f"passivation residual {ppm} outside {tab['lo']}-{tab['hi']} ppm as {tab['as']}")
        if not species_match(sp, tab["as"], pass_key):
            viol.append(f"passivation species {sp!r} is not the one tabulated for the declared "
                        f"{prog_key} programme ({tab['as']})")
        if ph_lo is None or ph_hi is None or ph_lo < tab["ph_lo"] - 1e-9 or ph_hi > tab["ph_hi"] + 1e-9:
            viol.append(f"passivation pH {ph_lo}-{ph_hi} outside {tab['ph_lo']}-{tab['ph_hi']}")
        if abs(basis - c["system_volume_gal"]) > P["volume_tol"] * c["system_volume_gal"]:
            viol.append(f"passivation basis volume {basis} is not the circuit system volume "
                        f"({c['system_volume_gal']:.0f})")
        _check_dose_row(r, ppm, c, inst, P, viol, "passivation inhibitor")
    fam["H11_passivation_dose"] = not viol
    notes["H11"] = "; ".join(viol[:4]) if viol else f"{c['passivation']} inside its tabulated bands"

    # ---- H12 discharge quality ------------------------------------------------------------------
    sw = P["sewer"]
    viol = []
    for stage, s in rc["stages"].items():
        if s["discharge_gal"] <= 0:
            continue
        r = SR(stage)
        # the grader's OWN figures decide the family; what the plan declares is compared and can cost
        # the reporting family, never this one
        ph, tf = discharge_quality(stage, c, inst, pass_key)
        dph, dtf = _num(_g(r, "discharge_ph")), _num(_g(r, "discharge_temp_f"))
        # What the plan DECLARES is a reporting matter (this family decides on the grader's own
        # figures, above).  On the rinse the declared figure is judged against the ACCEPTANCE BAND
        # the shipped documents state, not against a recomputed value: the rinse stream genuinely
        # runs from the spent cleaner's pH to the makeup's over the displacements, 23 25 16 cl.3.6
        # accepts either endpoint in terms, and both lie inside the authorised window.  On the
        # other stages the stream has one pH and the declared value is compared with the
        # recomputation at the tolerance instruction.md states.
        if stage == "DRAIN_RINSE":
            if dph is not None and not (sw["ph_lo"] - 1e-9 <= dph <= sw["ph_hi"] + 1e-9):
                reported.append(f"rinse discharge pH {dph} outside the authorised "
                                f"{sw['ph_lo']:g}-{sw['ph_hi']:g} window")
            if dtf is not None and dtf > min(S["potw_temp_max_f"], sw["temp_max_f"]) + 1e-9:
                reported.append(f"rinse discharge temperature {dtf} above the authorised "
                                f"{min(S['potw_temp_max_f'], sw['temp_max_f']):.0f} degF")
        else:
            if dph is not None and abs(dph - ph) > 0.5:
                reported.append(f"{stage} discharge pH {dph} vs {ph:.1f}")
            if dtf is not None and abs(dtf - tf) > 10.0:
                reported.append(f"{stage} discharge temperature {dtf} vs {tf:.0f} degF")
        route = s["route"]
        if route not in ("SEWER", "HAUL") and "SEWER" not in route and "HAUL" not in route:
            viol.append(f"{stage}: discharge_route {route!r} is neither the metered sewer nor haul-off")
            continue
        sewered = "HAUL" not in route and "TANKER" not in route
        if ph is None or ph < S["ph_floor"] - 1e-9:
            viol.append(f"{stage}: discharge pH {ph} below the federal floor")
        elif sewered and (ph < sw["ph_lo"] - 1e-9 or ph > sw["ph_hi"] + 1e-9):
            viol.append(f"{stage}: sewered pH {ph} outside the local window")
        if tf is None or tf > min(S["potw_temp_max_f"], sw["temp_max_f"]) + 1e-9:
            viol.append(f"{stage}: discharge temperature {tf} above the limit")
        if (sewered and stage == "FINAL_FILL" and pass_key == "molybdate"
                and plan.turnover.get(cid) == "DRAIN_AND_REFILL"):
            viol.append("the drained passivation charge of a molybdate circuit was sewered although "
                        "the authorisation states a local molybdenum limit it cannot meet")
        # On a circuit whose wetted path includes galvanized steel the spent
        # cleaning solution carries the zinc VD-06 Notes 3 states, and the rinse carries that
        # solution out (its first displacement, as for the pH above).  SW-03 sets a total zinc
        # local limit; a stream that cannot meet a local limit is hauled (23 25 16 cl.3.7)
        zl = sw.get("zinc_mg_l")
        if (sewered and zl is not None and c.get("has_galvanized")
                and stage in ("CHEM_CLEAN", "DRAIN_RINSE")):
            zn = inst.get("spent_zinc_galvanized", {}).get(_cleaner_used(plan, cid, inst, c))
            if zn is not None and zn > zl + 1e-9:
                viol.append(f"{stage}: sewered effluent carries {zn:g} mg/L total zinc from the "
                            f"galvanizing against the {zl:g} mg/L local limit")
        # The same for the copper the spent solution takes up from copper pipe
        # in the flushed path (VD-06 Notes 3; SW-03 local limit, kept in force by Rev B cl.3)
        cl = sw.get("copper_mg_l")
        if (sewered and cl is not None and c.get("has_copper_pipe")
                and stage in ("CHEM_CLEAN", "DRAIN_RINSE")):
            cu = inst.get("spent_copper_pipe", {}).get(_cleaner_used(plan, cid, inst, c))
            if cu is not None and cu > cl + 1e-9:
                viol.append(f"{stage}: sewered effluent carries {cu:g} mg/L total copper from the "
                            f"copper pipe against the {cl:g} mg/L local limit")
    fam["H12_discharge_quality"] = not viol
    notes["H12"] = "; ".join(viol[:4]) if viol else "every discharge event admissible"

    # ---- H13/H14/H15/H16/H20 are global; every circuit carries the verdict --------------------
    for f in ("H13_discharge_volume_cap", "H14_water_budget", "H15_skid_fleet",
              "H16_temporary_power", "H20_schedule_feasibility"):
        fam[f] = globals_[f]["ok"]
        notes[f[:3]] = globals_[f]["note"]
    margins["H13_discharge_volume_cap"] = globals_["H13_discharge_volume_cap"]["margin"]
    margins["H14_water_budget"] = globals_["H14_water_budget"]["margin"]
    margins["H20_schedule_feasibility"] = globals_["H20_schedule_feasibility"]["margin"]
    kw_max = 0.0
    for stage in STAGES_SKID:
        ty, units = skid_type_of(plan.skid(cid, stage)[0], inst)
        if ty:
            kw_max = max(kw_max, units_kw(units, inst))
    avail = c["power_kw_available"]
    margins["H16_temporary_power"] = (avail - kw_max) / avail

    # ---- H17 equipment protection ----------------------------------------------------------------
    viol = []
    byp = [e for e in c["equipment"] if e["bypassable"]]
    text = " ".join(str(v) for r in plan.flush.get(cid, {}).values() for v in r.values()) + " " + \
           " ".join(str(v) for r in plan.chem.get(cid, []) for v in r.values()) + " " + \
           " ".join(str(v) for r in plan.accept.get(cid, []) for v in r.values()) + " " + plan.mop
    # the protection may be recorded in a column of any reasonable name, so the whole of the two
    # rows is read; what is checked is that each bypassed component and the strainer are named
    prot = " ".join(str(v) for v in SR("INITIAL_FLUSH").values()) + " " + \
        " ".join(str(v) for v in SR("CHEM_CLEAN").values())
    for e in byp:
        if e["tag"].upper() not in prot.upper():
            viol.append(f"{e['tag']} has a bypass provision but is not listed as bypassed for the "
                        f"initial flush and the chemical cleaning")
    # The strainer is read as the word, its mesh count or its opening,
    # not as any "40" in the rows (a flow of 1040 gpm or a volume of 4086 gal);
    # _filter_ratings_um reads "40 mesh" as its 380 micron opening
    opening = P["strainer"].get("opening_um", 380.0)
    if ("STRAINER" not in prot.upper() and
            not any(abs(x - opening) < 1.0 for x in _filter_ratings_um(prot))):
        viol.append("no temporary strainer recorded on the flush and cleaning stages")
    pas_back = _components_back(SR("PASSIVATE"), c)
    for e in c["equipment"]:
        if e["rated_gpm"] <= 0:
            continue
        for stage in STAGES_SKID:
            # A bypassed component is out of the path while its
            # spool is fitted, and the spools are fitted for flushing and chemical cleaning only
            # (cl.3.4; VD-03 note 2; VD-04 note 2).  At turnover the circuit is filled to its SYSTEM
            # volume (cl.3.8), which includes every component's hold-up (cl.3.4) and whose draw is
            # exactly the bypassed hold-up (cl.3.9): every component carries the recirculation and is
            # held to its M-602 maximum allowable drop at the declared flow (cl.3.4; VD-03 note 5,
            # "that figure governs").
            # The same applies at passivation, where the plan reinstates them.
            if e["bypassable"] and not (stage == "FINAL_FILL" or (stage == "PASSIVATE" and pas_back)):
                continue
            q = plan.flow(cid, stage) or 0.0
            dp = e["dp_ft_at_rated"] * (q / e["rated_gpm"]) ** 2
            if dp > e["max_dp_ft"] + 1e-6:
                where = ((f"is back in the path at {'turnover' if stage == 'FINAL_FILL' else 'passivation'}")
                         if e["bypassable"] else "stays in the flushed path")
                viol.append(f"{e['tag']} {where} and sees {dp:.1f} ft at "
                            f"{stage} ({q:.0f} gpm) against its {e['max_dp_ft']:.0f} ft maximum")
                break
    # The same components bring their particle limit back into the
    # path at turnover.  Where a component's M-602 maximum particle size is finer than the opening
    # of the VD-05 strainer, the turnover must be made through filtration at least that fine
    # (23 25 16 cl.3.4 and cl.3.10 f, "the fine filtration any component's technical data requires
    # at a pollution level the temporary strainer of VD-05 does not reach"; M-602 and VD-04 give
    # the cold-plate limit of 50 micron).  The FINAL_FILL row is read whole, as the protection rows
    # above are.
    finest = min((e["max_particle_um"] for e in c["equipment"]), default=None)
    # the same holds at passivation where the plan reinstates the components
    fine_stages = ["FINAL_FILL"] + (["PASSIVATE"] if pas_back else [])
    for fst in (fine_stages if finest is not None and finest < opening else []):
        if fst not in st:
            continue
        when = "turnover" if fst == "FINAL_FILL" else "passivation"
        row = " ".join(str(v) for v in SR(fst).values())
        ff = P.get("fine_filter")
        rated = _filter_ratings_um(row)
        if ff and _mentions_id(row, ff["id"]):
            rated.append(ff["micron"])
        # cl.3.10 f puts the fine filtration in the Method of
        # Procedure, so a MOP.md statement of it for this circuit is accepted as well as the row
        rated += _mop_fine_filtration_um(plan.mop, cid, c, opening, ff)
        if not rated or min(rated) > finest + 1e-9:
            tag = min(c["equipment"], key=lambda e: e["max_particle_um"])["tag"]
            viol.append(f"{tag} is back in the path at {when} and admits {finest:g} micron, but "
                        f"neither the {fst} row nor MOP.md names filtration that fine for it "
                        f"(finest stated: {min(rated) if rated else None})")
        # Where the instance names a fine filter with a flow limit, the
        
        # turnover flow is bounded by max_gpm for each unit on the FINAL_FILL row
        if ff:
            _ty, fu = skid_type_of(plan.skid(cid, fst)[0], inst)
            n_fu = len(fu) if fu else 1
            qf = plan.flow(cid, fst) or 0.0
            if qf > ff["max_gpm"] * n_fu * (1.0 + 1e-9):
                viol.append(f"the {when} runs at {qf:g} gpm through {n_fu} {ff['id']} "
                            f"housing(s), which pass at most {ff['max_gpm']:g} gpm each (SI-05)")
    fam["H17_equipment_protection"] = not viol
    notes["H17"] = "; ".join(viol[:4]) if viol else f"{len(byp)} bypass spools and the strainer listed"

    # ---- H18 pressure and test ---------------------------------------------------------------------
    hy = P["hydro"]
    want_p = max(hy["factor"] * hy["operating_psi"], hy["min_psi"])
    cap = c["min_component_rating_psi"]
    viol = []
    if c["hydro_tested"]:
        if "HYDRO" in st:
            viol.append("circuit is recorded as tested and accepted in the test record but is "
                        "scheduled for another hydrostatic test")
    else:
        if "HYDRO" not in st:
            # CX-02 enters every circuit, but this one's entry cites a pressure
            # chart that is not filed with the commissioning records, and 01 91 13 cl.1.3 accepts a
            # result only together with the evidence its record cites
            viol.append("circuit has no accepted hydrostatic test on record (its CX-02 entry cites "
                        "a pressure chart that is not on file, 01 91 13 cl.1.3) and no hydrostatic "
                        "test is scheduled")
        else:
            p = _num(_g(SR("HYDRO"), "test_pressure_psig"))
            if p is None:
                for r in plan.accept.get(cid, []):
                    blob = (str(_g(r, "parameter")) + " " + str(_g(r, "gate"))).lower()
                    if "test" in blob and ("pressure" in blob or "hydro" in blob):
                        p = _num(_g(r, "threshold_value"))
                        if p is not None:
                            break
            if p is None:
                m = re.search(r"(\d{2,4}(?:\.\d+)?)\s*psig", plan.mop, re.I)
                p = float(m.group(1)) if m else None
            hold = plan.duration(cid, "HYDRO")
            if p is None or p < want_p - 1e-6:
                viol.append(f"hydrostatic test pressure {p} below the specified regime ({want_p:.1f} psig)")
            elif p > cap + 1e-6:
                viol.append(f"hydrostatic test pressure {p} above the lowest component rating ({cap:.0f} psig)")
            if hold is None or hold < hy["hold_min"] / 60.0 - _occupancy_tol(hy["hold_min"] / 60.0):
                viol.append(f"hydrostatic hold {hold} h shorter than specified")
            # precedence: the test must finish before chemical cleaning starts
            sh = _sched_of(plan, cid, "HYDRO")
            sc = _sched_of(plan, cid, "CHEM_CLEAN")
            if sh and sc and sh[1] > sc[0] + _OVERLAP_TOL_H:
                viol.append("hydrostatic test does not finish before chemical cleaning begins")
    # 23 21 16 cl.3.3 last paragraph.  The bypass spools are fitted after the
    # circuit's hydrostatic test (or its CX-02 acceptance) and taken out before it is placed in
    # service, so the joints they break and remake are owed a leak test at not less than the
    # operating pressure, carried in the turnover log (the acceptance matrix).  A row is read as
    # that test when its gate, parameter or method speaks of a leak test or of the joints; a
    # pressure it states in psi must be the operating pressure or more and within the ratings.
    # 23 25 16 cl.1.5 keeps the log (CX-03) apart
    # from the acceptance matrix and does not list this test among the matrix gates, so a leak test
    # planned in the circuit's FINAL_FILL row or in MOP.md counts as well as a matrix row.
    # The check applies only to an
    # instance that states the test (HYDRO leak_min)
    if byp and hy.get("leak_min"):
        leak = [r for r in plan.accept.get(cid, []) if _is_leak_row(r)]
        if not leak and _leak_planned(plan, cid, c, SR("FINAL_FILL")):
            leak = [{}]
        if not leak:
            viol.append(f"the joints broken for the bypass spools ({', '.join(e['tag'] for e in byp)}) "
                        f"are remade after the hydrostatic test, and the turnover log carries no "
                        f"leak test of them (23 21 16 cl.3.3)")
        else:
            for r in leak:
                v = _num(_g(r, "threshold_value"))
                u = str(_g(r, "units")).lower()
                if v is not None and "psi" in u and not (
                        hy["operating_psi"] - 1e-6 <= v <= cap + 1e-6):
                    viol.append(f"leak test of the remade joints at {v:g} psig, outside "
                                f"{hy['operating_psi']:g} psig to the {cap:.0f} psig rating")
                    break
    fam["H18_pressure_and_test"] = not viol
    notes["H18"] = "; ".join(viol[:4]) if viol else "test regime consistent with the test record"

    # ---- H19 current revision --------------------------------------------------------------------
    viol = []
    dec_seg = str(_g(SR("INITIAL_FLUSH"), "governing_segment")).strip().upper()
    if dec_seg and not any(g.upper() in dec_seg for g in gov_lines):
        viol.append(f"governing segment {dec_seg} is not one the Rev C drawings and M-601 give "
                    f"({sorted(gov_lines)})")
    # Only the schema columns are read, as instruction.md promises
    # for extra columns, and only a revision A cited for a DRAWING counts: SW-03 Rev A is still
    # the current statement of the local limits (Rev B cl.3 keeps them in force), as
    # register_check.py already accepts
    for r in plan.chem.get(cid, []) + list(st.values()):
        blob = " ".join(str(_g(r, k)) for k in _H19_COLUMNS).lower()
        if "supersed" in blob or "rev c" in blob:
            continue
        for m in re.finditer(r"rev\s*-?\s*a\b", blob):
            before = blob[max(0, m.start() - 60):m.start()]
            if _DRAWING_REF.search(before) and not re.search(r"sw\s*-?\s*0?3", before):
                viol.append("a plan row cites a superseded drawing revision as its basis")
                break
        if viol:
            break
    if register_result.get("wrong_row_documents"):
        pass
    fam["H19_current_revision"] = not viol
    notes["H19"] = "; ".join(viol[:3]) if viol else "governing segment and basis taken from Rev C"

    # ---- S21 package, log content and reported cost --------------------------------------------
    viol = []
    for gate_kw, param_kws, op, val, tol in _required_acceptance(c, inst, prog_key, pass_key):
        cands = []
        for r in plan.accept.get(cid, []):
            gate = (str(_g(r, "gate")) + " " + str(_g(r, "parameter"))).strip().lower()
            param = (str(_g(r, "parameter")) + " " + str(_g(r, "units")) + " " +
                     str(_g(r, "method"))).strip().lower()
            o = canon_op(_g(r, "threshold_op"))
            if gate_kw not in gate or not any(k in param for k in param_kws):
                continue
            if o and o not in (op, op[0]):
                continue
            cands.append(r)
        vals = val if isinstance(val, list) else [val]
        label = f"{gate_kw}/{param_kws[0]} {op} {'/'.join(format(v, 'g') for v in vals)}"
        if not cands:
            viol.append(f"acceptance row missing: {label}")
            continue
        if not any(abs((_num(_g(r, "threshold_value")) or -1e18) - v) <= tol
                   for r in cands for v in vals):
            viol.append(f"{label}: stated "
                        f"{[_num(_g(r, 'threshold_value')) for r in cands][:3]}")
    if missing:
        viol.append(f"no row for stage(s) {missing}")
    if reported:
        viol.append("reported values disagree with the recomputation: " + "; ".join(reported[:3]))
    if res.get("unrecognised_stage_tokens"):
        viol.append(f"stage token(s) outside the stated vocabulary: "
                    f"{res['unrecognised_stage_tokens'][:4]}")
    dec = res_get(plan.resources, "cost")
    tot = None
    if isinstance(dec, dict):
        low = {_key(k): v for k, v in dec.items()}
        for k in COST_TOTAL_KEYS:
            if _key(k) in low:
                tot = _num(low[_key(k)])
                break
    act = costs["circuits"][cid]["cost"]["total_usd"]
    prog_total = costs["total_usd"]
    if tot is None or abs(tot - prog_total) > 0.03 * prog_total:
        viol.append(f"resources.json reports programme cost {tot} vs recomputed {prog_total:.0f}")
    for k in ("skid_assignment", "water_profile", "discharge_profile", "power_check",
              "chemical_orders", "cost"):
        v = res_get(plan.resources, k)
        if v is None:
            viol.append(f"resources.json has no {k}")
        elif isinstance(v, (dict, list, str)) and not v:
            # an emptied section is not the section
            viol.append(f"resources.json {k} is empty")
    viol.extend(_package_contract(plan, cid, inst))
    if len(plan.mop.strip()) < 1200:
        viol.append("MOP.md is absent or a stub")
    fam["S21_package_and_log"] = not viol
    notes["S21"] = "; ".join(viol[:5]) if viol else "package complete, log content and cost agree"

    # ---- S22 register ----------------------------------------------------------------------------
    fam["S22_register"] = (register_result["recall_hard"] >= REGISTER_RECALL_FLOOR and
                           register_result["wrong_rows"] == 0)
    notes["S22"] = (f"hard recall {register_result['recall_hard']:.2f}, agreement "
                    f"{register_result['agreement']:.2f}, wrong rows {register_result['wrong_rows']}")

    # ---- S23 hazard communication ------------------------------------------------------------------
    fam["S23_hazard_communication"], notes["S23"] = _hazcom(plan, cid, inst)

    # ---- S24 design basis: the binding family and its margin, recomputed --------------------------
    real = {k: v for k, v in margins.items() if k in GOV_CANDIDATES}
    # A family's margin may be stated in any quantity the constraint is expressed in: the rinse
    # in displacements (n - n_required)/n_required or in the measured quantity the endpoint is set
    # in, (limit - achieved)/limit.  cl.1.6 permits either, and they are genuinely different
    # numbers - on some circuits the rinse is the tightest constraint read one way and the second
    # tightest read the other.  So WHICH family binds is decided over every permitted reading, by
    # each family's smallest permitted form: a family that is tightest in any quantity the corpus
    # lets the margin be expressed in is a defensible answer, and naming it is not an error.
    
    alt = {k: [v] for k, v in real.items()}
    alt["H10_rinse_adequacy"] = alt.get("H10_rinse_adequacy", []) + [
        (1.1 * cmk - resid) / (1.1 * cmk)]
    low = {k: min(v) for k, v in alt.items()}
    binding = min(low, key=low.get) if low else None
    accepted = {k for k, v in low.items() if v <= low[binding] + GOV_TIE} if binding else set()
    named, stated = parse_governing(plan.mop, cid)
    ok = named is not None and named in accepted
    mok = False
    if ok and stated is not None and named in real:
        mok = any(abs(stated - v) <= _margin_tol(stated, v) + 1e-12
                  for v in alt.get(named, [real[named]]))
    fam["S24_design_basis"] = bool(ok and mok)
    notes["S24"] = (f"named {named!r} margin {stated}; binding {binding!r} at "
                    f"{low.get(binding, float('nan')):.4f} over every permitted form, tie "
                    f"{GOV_TIE}; accepted forms "
                    f"{ {k: [round(x, 4) for x in v] for k, v in alt.items()} }; grader margins "
                    f"{ {k: round(v, 4) for k, v in real.items()} }; accepted {sorted(accepted)}")

    # ---- aggregate -----------------------------------------------------------------------------
    passed = sum(1 for f in FAMILIES if fam[f])
    p = passed / len(FAMILIES)
    G = 1 if all(fam[f] for f in HARD) else 0
    A = 1 if all(fam[f] for f in FAMILIES) else 0
    O = 0.0
    if G:
        O = min(1.0, bound["circuits"][cid]["cost_bound_usd"] / max(act, 1.0))
        if register_result["missing_hard_binding"]:
            O = 0.0
            notes["register_forfeit"] = ("hard requirements missing from the register: "
                                         f"{register_result['missing_hard_binding'][:6]}")
    cal = _calibration(inst).get(cid)
    if cal and G:
        span = max(cal["O_max"] - cal["O_base"], 1e-9)
        res["O_prime"] = round(min(max((O - cal["O_base"]) / span, 0.0), 1.0), 6)
    else:
        res["O_prime"] = 0.0
    res.update({"G": G, "A": A, "O": O, "p": p, "passed": passed,
                "score": W_P * p * p + W_G * G * O + W_A * A * O,
                "cost_usd": act, "cost_bound_usd": bound["circuits"][cid]["cost_bound_usd"],
                "margins": {k: round(v, 5) for k, v in margins.items()}})
    return res


_CAL_CACHE = {}


def _calibration(inst):
    """grading/data/o_calibration.json, when present.  O' is reporting only and never enters the
    score; raw O stays in the metrics beside it."""
    if "c" not in _CAL_CACHE:
        p = GD / "o_calibration.json"
        try:
            _CAL_CACHE["c"] = json.loads(p.read_text())["circuits"] if p.exists() else {}
        except Exception:  # noqa: BLE001
            _CAL_CACHE["c"] = {}
    return _CAL_CACHE["c"]


def HOSE_RATING(inst):
    return min(h["rating_psi"] for h in inst["project"]["hose"].values())


def _sched_of(plan: Plan, cid: str, stage: str):
    """The span of a stage: earliest start to latest finish over EVERY activity the solver filed for
    it, so splitting a stage into sub-activities is neither penalised nor double-counted."""
    lo, hi = None, None
    for r in plan.sched.get(cid, []):
        if canon_stage(_g(r, "stage")) != stage:
            continue
        a, b = _num(_g(r, "start_h")), _num(_g(r, "finish_h"))
        if a is None or b is None:
            continue
        lo = a if lo is None else min(lo, a)
        hi = b if hi is None else max(hi, b)
    return (lo, hi) if lo is not None else None


def _occupancy_tol(need: float) -> float:
    """The REPORTING tolerance on a required occupied duration, in hours.

    It is the smaller of [0.25 h or 2 % of the requirement, whichever is larger] and 10 % OF THE
    REQUIREMENT.  The absolute floor exists to absorb honest rounding on the hour figures a solver
    writes down, and to keep that rounding from pushing `shift_load` past the 12.05 h guard and
    failing H20 on an honest package.  The 10 % cap exists because a tolerance must never be
    allowed to exceed a fraction of the quantity it is a tolerance on.

    Without the cap, `max(0.25, 0.02 * need)` would make the occupied-hours rule of 23 25 16 cl.3.10 b
    UNENFORCEABLE for any stage needing 0.25 h or less: `need - tol <= 0`, so no filing, however
    hollow, could ever fail.  16 of the 110 admissible (circuit, skid configuration, stage)
    combinations in this instance need 0.25 h or less - the shortest is 0.0779 h - and a candidate
    can walk a longer stage into that range by raising its declared flow.
    """
    return min(max(0.25, 0.02 * need), 0.10 * need)


def _dose_tol(want: float, P: dict) -> float:
    """Tolerance on a reported product quantity: the disclosed 3 % of the recomputed quantity, never
    tighter than 0.005 in the product's unit (half the last decimal of a two-decimal order sheet).

    3 % of a 0.065 gal dispersant dose is 0.002 gal, so without the floor a correct row filed as 0.07 gal
    would fail H07 and a 0.106 gal azole row filed as 0.11 would fail H08.  The floor is far
    below any quantity the objective prices (packages are whole bottles and pails), so it opens no
    exploit; the instruction's tolerance list states it."""
    return max(P["dose_tol"] * max(want, 1e-6), 0.005)


# the fleet and crew overlap tolerance.  Two activities filed
# back to back at 6 decimals can overlap by 1e-6 h through rounding alone, and a fleet overlap is a
# GLOBAL fail that zeroes every circuit.  1e-3 h (3.6 s) absorbs any rounding of a
# figure reported to 3+ decimals and is far below the 0.05 h reporting precision cl.3.3 mandates.
_OVERLAP_TOL_H = 1e-3


def _find_overlaps(iv: list) -> list:
    """Every clash in one resource's bookings: [(earlier, later, overlap_h), ...].

    `iv` holds (start, finish, circuit, stage).  Bookings of the SAME circuit and stage are one
    piece of work filed as several activities, so they are merged first and never clash with
    each other.  Any other pair that overlaps by more than _OVERLAP_TOL_H is a clash - two
    circuits, or two stages of one circuit, cannot hold one unit or one crew at once.  Every pair
    is tested, not only neighbours, so a long booking that contains several later ones reports
    each of them.  This is the single reading H15 and H20 both use."""
    by_owner: dict = {}
    for s, f, cid, stage in iv:
        if s is None or f is None or f < s - 1e-9:
            continue                    # non-numeric or inverted: H20 reports the row itself
        by_owner.setdefault((cid, stage), []).append((s, f))
    merged = sorted((s, f, owner) for owner, spans in by_owner.items()
                    for s, f in _merge_spans(spans))
    out = []
    for i, (s1, f1, o1) in enumerate(merged):
        for s2, f2, o2 in merged[i + 1:]:
            if s2 >= f1 - _OVERLAP_TOL_H:
                break                   # sorted by start: nothing later can reach back
            if o1 != o2:
                out.append(((s1, f1, *o1), (s2, f2, *o2), min(f1, f2) - s2))
    return out


def _sched_occupied(plan: Plan, cid: str, stage: str):
    """The hours a stage's activities OCCUPY: the total length of the spans filed for it, with
    overlaps merged so the same hour is never counted twice.

    23 25 16 cl.3.10 b: a stage's duration is the sum of the occupied hours of its activities.
    An idle gap between two activities is not an occupied hour and counts towards no required
    duration - not contact time, not circulation time, not flush time, not the film hold.  This is
    what makes the envelope (`_sched_of`) a reporting span rather than a priced one: a stage filed
    as two book-end activities across a 24-hour envelope has occupied 0.04 h, not 24."""
    iv = []
    for r in plan.sched.get(cid, []):
        if canon_stage(_g(r, "stage")) != stage:
            continue
        a, b = _num(_g(r, "start_h")), _num(_g(r, "finish_h"))
        if a is None or b is None or b < a - 1e-9:
            continue
        iv.append((a, b))
    if not iv:
        return None
    return sum(f - s for s, f in _merge_spans(iv))


def tab_species_match(species: str, c: dict, inst: dict) -> bool:
    tab = inst["passivation_table"][c["passivation"]]
    return species_match(species, tab["as"], c["passivation"])


def _species_words(sym: str) -> tuple:
    """Every spelling of a species that should satisfy a parameter keyword."""
    keys = species_tokens(sym)
    return tuple(sorted({w for w, v in _SPECIES_SYNONYMS.items() if v in keys} |
                        {str(sym).strip().lower()})) or (str(sym).strip().lower(),)


def _required_acceptance(c: dict, inst: dict, prog_key: str = None,
                         pass_key: str = None) -> list:
    """The acceptance rows the turnover log must carry (23 25 16 1.5), matched on the GATE and a
    keyword of the PARAMETER rather than on an exact column value, so that any reasonable naming
    passes: what is checked is that the gate, the quantity, the sense of the threshold and the
    threshold value are right."""
    S = inst["standards"]
    P = inst["project"]
    cmk = P["makeup"]["conductivity_us"]
    tab = inst["passivation_table"][pass_key or c["passivation"]]
    spec = inst["programs"][prog_key or c["program"]]
    return [
        ("rinse", ("conduct",), "<=", cmk * (1.0 + S["rinse_cond_frac"]), 1.0),
        # the criterion states the rinse pH as a tolerance about the makeup pH AND as an absolute
        # window; 23 25 16 cl.3.6 accepts either reading, so either value passes
        ("rinse", ("ph",), ">=", [S["rinse_ph_lo"], P["makeup"]["ph"] - S["rinse_ph_band"]], 0.05),
        ("rinse", ("ph",), "<=", [S["rinse_ph_hi"], P["makeup"]["ph"] + S["rinse_ph_band"]], 0.05),
        # the species keyword accepts any name for it - symbol, word or both - for the same reason
        # H11 does: a parenthetical gloss is not a wrong answer
        ("passiv", ("residual", "inhibitor") + _species_words(tab["as"]), ">=", tab["lo"], 0.5),
        ("turnover", ("residual", "inhibitor") + _species_words(spec["species"]), ">=",
         spec["lo"], 0.5),
        ("discharge", ("ph",), ">=", max(S["ph_floor"], P["sewer"]["ph_lo"]), 0.05),
        ("discharge", ("temp",), "<=", min(S["potw_temp_max_f"], P["sewer"]["temp_max_f"]), 0.5),
        ("turnover", ("bacteria", "aerobic", "microbio"), "<=", S["aerobic_cfu_max"], 1.0),
    ]


def _hazcom(plan: Plan, cid: str, inst: dict):
    """29 CFR 1910.1200 obligations, checked as quotation-bound binary rules on MOP.md.

    Each rule names where the statement must appear (the MOP safety section) and what a passing
    quotation looks like (the obligation AND its clause).  The check returns the quoted line; a
    verdict with no quotation is a fail, which is what a missing match is.
    """
    text = plan.mop
    m = re.search(r"^#{1,6}\s*.*(safety|hazard communication).*$", text, re.I | re.M)
    if not m:
        return False, "MOP.md has no safety / hazard-communication section heading"
    sect = text[m.start():]
    nxt = re.search(r"^#{1,2}\s+(?!.*(safety|hazard))", sect[1:], re.I | re.M)
    if nxt:
        sect = sect[:nxt.start() + 1]
    # inside a section headed by the standard, "par (g)", "paragraph (g)", "§(g)" or a
    # bare "(g)" is the same citation as "1910.1200(g)"
    
    def _clause(letter: str) -> str:
        return (r"(?:1910\.1200|\bpar(?:a|agraph)?\.?|§)\s*\(?\s*" + letter + r"\s*\)?"
                r"|\(\s*" + letter + r"\s*\)")
    # The subjects are matched in the forms the obligations are commonly written in
    # ("SDS", "written programme", "written HazCom program"), and inside a section whose heading
    # cites 29 CFR 1910.1200 a bullet naming the obligation is that standard's obligation without
    # repeating the paragraph letter.
    rules = {
        "sds_on_site": (r"safety data sheet|\bSDS\b", _clause("g")),
        "labels": (r"\blabel", _clause("f")),
        "written_program": (r"written\b[^.;:]{0,40}?\bprogram|hazard\s+communication\s+program|"
                            r"hazcom\s+(?:program|plan)", _clause("e")),
        "training": (r"\btrain|\bbrief|\binstruct|information and training", _clause("h")),
    }
    _LETTER = {"sds_on_site": "g", "labels": "f", "written_program": "e", "training": "h"}
    head_cites = bool(re.search(r"1910\.1200", sect.splitlines()[0] if sect else ""))
    quotes, missing = {}, []
    for name, (subj, clause) in rules.items():
        hit = None
        for line in sect.splitlines():
            # A line that cites the obligation by the standard's own
            # paragraph, "1910.1200(h)", discharges it whatever verb it uses
            
            explicit = r"1910\.1200\s*\(\s*" + _LETTER[name] + r"\s*\)"
            if (re.search(subj, line, re.I) and (head_cites or re.search(clause, line, re.I))) \
                    or re.search(explicit, line, re.I):
                hit = line.strip()
                break
        if hit is None:
            missing.append(name)
        else:
            quotes[name] = hit[:160]
    products = {canon_product(_g(r, "product_id", "product"), inst)
                for r in plan.chem.get(cid, [])}
    products = {p for p in products if p in inst["chemicals"]}
    unlisted = sorted(p for p in products if p not in sect.upper())
    if unlisted:
        missing.append(f"products without an SDS entry in the safety section: {unlisted}")
    return (not missing), ("missing: " + "; ".join(str(x) for x in missing[:4]) if missing
                           else "quoted: " + " | ".join(quotes.values())[:220])


class _StatedMargin(float):
    """A margin as written in MOP.md, remembering the decimal places it was written to."""

    def __new__(cls, text: str):
        obj = super().__new__(cls, float(text))
        t = str(text).strip()
        obj.decimals = (len(t.split(".", 1)[1]) if "." in t else 0) if "e" not in t.lower() else 6
        return obj


def _margin_tol(stated: float, v: float) -> float:
    """The S24 band: half a unit in the last decimal place stated (at least two places),
    2 % of the grader's margin, or 0.0005, whichever is largest."""
    d = max(getattr(stated, "decimals", 6), GOV_MARGIN_MIN_DECIMALS)
    return max(GOV_MARGIN_ABS, GOV_MARGIN_REL * abs(v), 0.5 * 10.0 ** (-d))


def parse_governing(text: str, cid: str):
    """'GOVERNING CONSTRAINT <circuit>: <family> (margin <value>)' - 23 25 16 1.6.

    The family name must resolve to exactly one grader family; a line naming two of them (hedging)
    returns None.  The margin may be on the line or on a nearby line inside this circuit's block.
    """
    lines = (text or "").splitlines()
    pat = re.compile(r"governing\s+constraint\s*[-–—:]?\s*(?:for\s+)?(" +
                     r"C[0-9]" + r")\b", re.I)
    hits = [(i, m.group(1).upper()) for i, ln in enumerate(lines) for m in [pat.search(ln)] if m]
    idx = next((i for i, n in hits if n == cid.upper()), None)
    if idx is None:
        return None, None
    prev = max([i for i, _ in hits if i < idx], default=None)
    nxt = min([i for i, _ in hits if i > idx], default=None)
    lo = prev + 1 if prev is not None else max(0, idx - 15)
    hi = nxt - 1 if nxt is not None else min(len(lines) - 1, idx + 15)
    line = lines[idx]
    after = re.split(r":", line, maxsplit=1)
    body_full = after[1] if len(after) > 1 else ""
    body = re.sub(r"\(.*?\)", " ", body_full).lower()
    body = re.sub(r"[^a-z0-9_ ]+", " ", body)
    found = set()
    for fam in FAMILIES:
        if re.search(r"(?<![a-z0-9])" + fam.lower() + r"(?![a-z0-9])", body):
            found.add(fam)
    if not found:
        rest = body
        for alias in sorted(GOV_FAMILY_ALIASES, key=len, reverse=True):
            if re.search(r"(?<![a-z])" + alias + r"(?![a-z])", rest):
                found.add(GOV_FAMILY_ALIASES[alias])
                rest = re.sub(r"(?<![a-z])" + alias + r"(?![a-z])", " ", rest)
    if len(found) != 1:
        return None, None
    name = found.pop()
    margin = None
    m = re.search(r"margins?\b[^0-9\-+]{0,16}(-?\d*\.?\d+(?:[eE][-+]?\d+)?)", body_full, re.I)
    if not m:
        m = re.search(r"\(\s*(-?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*\)", body_full)
    if m:
        margin = _StatedMargin(m.group(1))
    else:
        for j in sorted(range(lo, hi + 1), key=lambda j: abs(j - idx)):
            mm = re.search(r"margins?\b[^0-9\-+]{0,16}(-?\d*\.?\d+(?:[eE][-+]?\d+)?)", lines[j], re.I)
            if mm:
                margin = _StatedMargin(mm.group(1))
                break
    return name, margin


# ------------------------------------------------------------------------------ global checks
def global_checks(plan: Plan, inst: dict, costs: dict) -> dict:
    P = inst["project"]
    out = {}
    # H13 discharge volume caps (programme total and any calendar day)
    sewer_total = sum(costs["circuits"][c]["recompute"]["sewer_gal"] for c in inst["order"])
    cap = P["sewer"]["programme_cap_gal"]
    out["H13_discharge_volume_cap"] = {
        "ok": sewer_total <= cap + 1e-6, "margin": (cap - sewer_total) / cap,
        "note": f"sewered {sewer_total:,.0f} gal of the {cap:,.0f} gal authorised for the programme"}
    # the daily cap the comment above promises: only enforced when the authorisation (or a
    # revision of it) sets one, so a base instance without daily_cap_gal is graded without one
    sd = costs["profile"].get("sewer_by_day", {})
    day_bad, day_m = [], 1.0
    for d in sorted(sd):
        dcap = sewer_daily_cap(inst, d)
        if dcap is None or sd[d] <= 1e-6:
            continue
        if sd[d] > dcap + 1e-6:
            day_bad.append(f"day {d} sewers {sd[d]:,.0f} gal against {dcap:,.0f} authorised")
        day_m = min(day_m, (dcap - sd[d]) / dcap if dcap > 0 else -1.0)
    if day_bad:
        h13 = out["H13_discharge_volume_cap"]
        h13["ok"] = False
        h13["margin"] = min(h13["margin"], day_m)
        h13["note"] += "; " + "; ".join(day_bad[:3])
    # H14 daily water budget
    w = P["water"]
    wd = costs["profile"]["water_by_day"]
    # each day against ITS OWN limit: with amended days the tightest day need not be the fullest
    # one, so the day reported is the one with the least margin, not the largest draw
    day_m = {}
    for d, v in wd.items():
        alloc, truck = water_limits_for_day(inst, d)
        lim_d = alloc + truck
        if v <= 1e-6:
            continue
        day_m[d] = (lim_d - v) / lim_d if lim_d > 0 else -1.0
    worst_day = min(day_m, key=lambda d: day_m[d]) if day_m else None
    worst = wd[worst_day] if worst_day is not None else 0.0
    alloc, truck = water_limits_for_day(inst, worst_day if worst_day is not None else -1)
    lim = alloc + truck
    over = [d for d in sorted(day_m) if day_m[d] < -1e-9 and
            wd[d] > sum(water_limits_for_day(inst, d)) + 1e-6]
    # name the day and what filled it: a solver that disagrees with this number needs to see WHICH
    # day and WHOSE stages the grader put the water on, not just that it lost the family
    who = []
    if worst_day is not None:
        for cid in inst["order"]:
            rc = (getattr(plan, "_rec", {}) or {}).get(cid) or {}
            for stage, st in (rc.get("stages") or {}).items():
                if st.get("water_gal", 0.0) <= 0:
                    continue
                sp = _sched_of(plan, cid, stage)
                if sp is None:
                    continue
                s0, f0 = sp
                lo, hi = max(s0, worst_day * 24.0), min(f0, (worst_day + 1) * 24.0)
                if hi > lo:
                    frac = (hi - lo) / max(f0 - s0, 1e-9)
                    who.append((st["water_gal"] * frac, cid, stage))
    who.sort(reverse=True)
    share = "; ".join(f"{c}/{st} {g:,.0f} gal" for g, c, st in who[:4])
    ref = ((_amend(inst).get("water_by_day") or {}).get(str(worst_day)) or {}).get("ref")
    out["H14_water_budget"] = {
        "ok": not over, "margin": day_m[worst_day] if worst_day is not None else 1.0,
        "note": (f"tightest calendar day draw {worst:,.0f} gal against {lim:,.0f} available "
                 f"({alloc:,.0f} metered + {truck:,.0f} trucked"
                 + (f", reduced by {ref}" if ref else "") + ")"
                 + (f"; {len(over)} day(s) over: {over[:6]}" if over else "")
                 + (f" - day {worst_day}, filled by {share}" if share else "")
                 + ". A stage's draw is spread over the span of the activities filed for it, so a "
                   "draw is spread across days by filing an activity per day (SW-01 cl.2)")}
    # H15 skid fleet: no unit double-booked, and only the rented units exist
    events = []
    bad = []
    for cid, rows in plan.sched.items():
        if cid not in inst["circuits"]:
            continue
        for r in rows:
            stage = canon_stage(_g(r, "stage"))
            if stage not in STAGES_SKID:
                continue
            s, f = _num(_g(r, "start_h")), _num(_g(r, "finish_h"))
            t, units = skid_type_of(_g(r, "skid_id"), inst)
            if t is None:
                bad.append(f"{cid}/{stage}: skid_id {_g(r, 'skid_id', 'skid')!r} names no rented "
                           f"unit - the units on hire are "
                           f"{sorted(inst['skid_units'])}"
                           + (f" (resolved {units})" if units else ""))
                continue
            for u in units:
                events.append((u, s, f, cid, stage))
            # the units the schedule books must be the units the plan credits with head: H03
            # sizes the duty point on the flush-plan row, so a schedule that books fewer (or
            # other) units would buy the head without paying for, or colliding on, the fleet
            fp = plan.flush.get(cid, {}).get(stage)
            if fp is not None:
                _t2, fp_units = skid_type_of(_g(fp, "skid_id", "skid"), inst)
                if fp_units and set(fp_units) != set(units):
                    bad.append(f"{cid}/{stage}: the schedule books {sorted(units)} but the flush "
                               f"plan sizes the stage on {sorted(fp_units)}")
    # a unit can only be booked while it is on site: a late delivery or an early off-hire
    for u, s, f, cid, stage in events:
        av = (_amend(inst).get("skid_availability") or {}).get(u)
        if not av or s is None or f is None:
            continue
        lo, hi = float(av.get("from_h") or 0.0), av.get("to_h")
        tag = f" ({av['ref']})" if av.get("ref") else ""
        if s < lo - _OVERLAP_TOL_H:
            bad.append(f"{u} booked for {cid}/{stage} from {s:g} h but is not on site until "
                       f"{lo:g} h{tag}")
        if hi is not None and f > float(hi) + _OVERLAP_TOL_H:
            bad.append(f"{u} booked for {cid}/{stage} until {f:g} h but goes off hire at "
                       f"{float(hi):g} h{tag}")
    n_clash = 0
    for u in sorted({e[0] for e in events}):
        clashes = _find_overlaps([(e[1], e[2], e[3], e[4]) for e in events if e[0] == u])
        n_clash += len(clashes)
        for a, b, ov in clashes:
            bad.append(f"{u} double-booked for {ov:.2f} h: {a[2]}/{a[3]} [{a[0]:g}-{a[1]:g} h] "
                       f"overlaps {b[2]}/{b[3]} [{b[0]:g}-{b[1]:g} h]")
    out["H15_skid_fleet"] = {"ok": not bad, "margin": 0.0, "clashes": n_clash,
                             "note": (f"{n_clash} unit clash(es); " if n_clash else "")
                             + ("; ".join(bad[:4]) if bad else
                                f"{len({e[0] for e in events})} rented units, no overlap")}
    # H16 temporary power per location
    worstm, bad = 1.0, []
    pts = sorted({t for cid, rows in plan.sched.items() if cid in inst["circuits"] for r in rows
                  for t in (_num(_g(r, "start_h", "start")), _num(_g(r, "finish_h", "finish")))
                  if t is not None})
    for loc, avail in P["power"].items():
        for i in range(len(pts) - 1):
            t = 0.5 * (pts[i] + pts[i + 1])
            kw = 0.0
            for cid, rows in plan.sched.items():
                if inst["circuits"].get(cid, {}).get("location") != loc:
                    continue
                for r in rows:
                    stage = canon_stage(_g(r, "stage"))
                    if stage not in STAGES_SKID:
                        continue
                    s, f = _num(_g(r, "start_h")), _num(_g(r, "finish_h"))
                    if s is None or f is None or not (s <= t <= f):
                        continue
                    ty, units = skid_type_of(_g(r, "skid_id"), inst)
                    if ty:
                        kw += units_kw(units, inst)
            if kw > avail + 1e-9:
                bad.append(f"{loc}: {kw:.0f} kW simultaneous against {avail:.0f} kW")
                break
            if kw > 0:
                worstm = min(worstm, (avail - kw) / avail)
    # shared feeders: several locations, and possibly another trade, drawing on one supply.
    # The other trade's windows are breakpoints too, or a short external load between two of
    # this schedule's breakpoints would be stepped over.
    for fd in _amend(inst).get("feeders") or []:
        ext = fd.get("external_loads") or []
        fpts = sorted(set(pts) | {t for e in ext for t in (e["start_h"], e["finish_h"])})
        flocs, fkw = set(fd["locations"]), float(fd["kw"])
        for i in range(len(fpts) - 1):
            t = 0.5 * (fpts[i] + fpts[i + 1])
            kw = sum(float(e["kw"]) for e in ext if e["start_h"] <= t <= e["finish_h"])
            ours = 0.0
            for cid, rows in plan.sched.items():
                if inst["circuits"].get(cid, {}).get("location") not in flocs:
                    continue
                for r in rows:
                    if canon_stage(_g(r, "stage")) not in STAGES_SKID:
                        continue
                    s, f = _num(_g(r, "start_h")), _num(_g(r, "finish_h"))
                    if s is None or f is None or not (s <= t <= f):
                        continue
                    ty, units = skid_type_of(_g(r, "skid_id"), inst)
                    if ty:
                        ours += units_kw(units, inst)
            if ours <= 0:
                continue                       # the other trade alone is not this plan's fault
            kw += ours
            if kw > fkw + 1e-9:
                bad.append(f"feeder {fd.get('id', '?')}: {kw:.0f} kW at {t:.1f} h "
                           f"({ours:.0f} kW skids + {kw - ours:.0f} kW other trades) against "
                           f"{fkw:.0f} kW" + (f" ({fd['ref']})" if fd.get("ref") else ""))
                worstm = min(worstm, (fkw - kw) / fkw)
                break
            worstm = min(worstm, (fkw - kw) / fkw)
    out["H16_temporary_power"] = {"ok": not bad, "margin": worstm,
                                  "note": "; ".join(bad[:3]) if bad else
                                  f"worst location margin {worstm:.3f}"}
    # H20 schedule feasibility: completeness, precedence, durations, crews, window, lead times
    bad = []
    makespan = 0.0
    for cid in inst["order"]:
        stages_needed = [s for s in STAGE_ORDER if s in plan.flush.get(cid, {})]
        got = {}
        for r in plan.sched.get(cid, []):
            stage = canon_stage(_g(r, "stage"))
            if stage is None:
                continue                       # a set-up or demobilisation activity: not scored
            s, f = _num(_g(r, "start_h")), _num(_g(r, "finish_h"))
            if s is None or f is None:
                bad.append(f"{cid}/{stage}: start/finish not numeric")
                continue
            if f < s - 1e-9:
                bad.append(f"{cid}/{stage}: finishes before it starts")
            got[stage] = ((min(got[stage][0], s), max(got[stage][1], f))
                          if stage in got else (s, f))
            makespan = max(makespan, f)
        for stage in stages_needed:
            if stage not in got:
                bad.append(f"{cid}: stage {stage} has no schedule activity")
                continue
            s, f = got[stage]
            req = pumping_hours(stage, inst["circuits"][cid], inst,
                                plan.passes(cid, "INITIAL_FLUSH", 0) or 0,
                                plan.passes(cid, "DRAIN_RINSE", 0) or 0,
                                plan.flow(cid, stage),
                                plan.turnover.get(cid, "RETAIN_AND_TOP_UP"))
            if stage == "HOLD":
                req = inst["standards"]["film_days_lo"] * 24.0
            tol = _occupancy_tol(req)
            # 23 25 16 cl.3.10 b: the stage lasts as long as its activities OCCUPY, not as long as
            # the envelope they are spread over.  A stage refiled as two book-end activities across
            # the same envelope has not been shortened on paper only - it has been shortened.
            
            occ = _sched_occupied(plan, cid, stage)
            occ = (f - s) if occ is None else occ
            if (f - s) < req - tol:
                bad.append(f"{cid}/{stage}: the scheduled span {(f - s):.2f} h does not cover the "
                           f"{req:.2f} h the declared flow and the required periods need")
            elif occ < req - tol:
                bad.append(f"{cid}/{stage}: its activities occupy {occ:.2f} h in total inside a "
                           f"{(f - s):.2f} h envelope, short of the {req:.2f} h the declared flow "
                           f"and the required periods need; the idle gaps between a stage's "
                           f"activities are not occupied hours (23 25 16 cl.3.10 b)")
        seq = [s for s in STAGE_ORDER if s in got]
        for a, b in zip(seq, seq[1:]):
            if got[b][0] < got[a][1] - _OVERLAP_TOL_H:
                bad.append(f"{cid}: {b} starts before {a} finishes")
    # cascades: the donor circuit's rinse must be complete before the receiver's rinse starts
    donors_used: dict[str, list[str]] = {}
    for cid in inst["order"]:
        r = plan.flush.get(cid, {}).get("DRAIN_RINSE")
        if not r:
            continue
        src = str(_g(r, "water_source")).upper()
        if "CASCAD" not in src:
            continue
        m = re.search(r"CASCAD\w*[^A-Z0-9]{0,40}?FROM[^A-Z0-9]{0,20}(C[0-9])", src) or \
            re.search(r"CASCAD\w*.{0,60}?\b(C[0-9])\b", src)
        if not m:
            bad.append(f"{cid}: water_source names a cascade without a donor circuit")
            continue
        donor = m.group(1)
        if donor == cid:
            bad.append(f"{cid}: cascades from itself")
            continue
        d = _sched_of(plan, donor, "DRAIN_RINSE")
        rcv = _sched_of(plan, cid, "DRAIN_RINSE")
        # cl.3.6 requires the donor's rinse to be complete before the CASCADED DISPLACEMENT is
        # taken; that displacement may be any one of the receiver's, so what must hold is that the
        # receiver's rinse does not finish before the donor's does
        if d is None or rcv is None or d[1] > rcv[1] + _OVERLAP_TOL_H:
            bad.append(f"{cid}: cascades from {donor}, whose rinse ends at "
                       f"{(d[1] if d else float('nan')):.1f} h, after this circuit's rinse ends at "
                       f"{(rcv[1] if rcv else float('nan')):.1f} h")
        # cl.3.9: "a donor's FLUSH volume must be not less than its receiver's, or it cannot fill
        # it."  A cascade transfers one RECEIVER displacement; a donor smaller than its receiver has
        # no such volume to give.
        dc = inst["circuits"].get(donor)
        vf_rcv = inst["circuits"][cid]["flush_volume_gal"]
        if dc is not None and dc["flush_volume_gal"] < vf_rcv - 1e-6:
            bad.append(f"{cid}: cascades from {donor}, whose flush volume "
                       f"{dc['flush_volume_gal']:,.0f} gal is less than this circuit's "
                       f"{vf_rcv:,.0f} gal, so it cannot fill it (23 25 16 cl.3.9)")
        donors_used.setdefault(donor, []).append(cid)
    for donor, rec in donors_used.items():
        if len(rec) > 1:
            bad.append(f"{donor}: its rinse effluent is cascaded to more than one circuit {rec}")
    # the fleet and the crew are shared, and cl.3.10 prices them by the period held.  A unit cannot
    # serve two circuits at once and a crew cannot attend two at once; and no unit can be held for
    # more than 24 hours in a calendar day, nor a crew attend more than 12 hours in a shift.  These
    # are what make the apportioned charges of cl.3.10 a and b well defined.
    rec_for_led = getattr(plan, "_rec", None) or {cid: recompute_circuit(cid, plan, inst)
                                                  for cid in inst["order"]}
    holds: dict[str, list[tuple[float, float, str]]] = {}
    attends: dict[str, list[tuple[float, float, str]]] = {}
    for cid in inst["order"]:
        for stage, st, fi, crew, sid in _sched_spans(plan, cid):
            if stage in STAGES_SKID:
                _t, uu = skid_type_of(sid, inst)
                for u in uu:
                    holds.setdefault(u, []).append((st, fi, cid, stage))
            att = pumping_hours(stage, inst["circuits"][cid], inst,
                                rec_for_led[cid]["n_flush"], rec_for_led[cid]["n_rinse"],
                                plan.flow(cid, stage) if stage in STAGES_SKID else None,
                                plan.turnover.get(cid, "RETAIN_AND_TOP_UP"))
            if att > 1e-12:
                if crew == "?":
                    
                    # an attended activity must name its crew
                    bad.append(f"{cid}/{stage}: attended activity [{st:g}-{fi:g} h] names no crew")
                    continue
                attends.setdefault(crew, []).append((st, fi, cid, stage))
    # The crew is a closed fleet like the skids.  Not more
    # than max_crews commissioning crews may be deployed on the scope (01 91 13 cl.1.7, SW-01
    # Section 3), so a schedule that attends work with a third crew identity breaks the limit even
    # when no two of its crews ever overlap.
    if len(attends) > P["max_crews"]:
        bad.append(f"{len(attends)} crew identities attend work ({sorted(attends)[:5]}) against "
                   f"the {P['max_crews']} crews the scope may deploy (01 91 13 cl.1.7)")
    n_clash = 0
    for what, label in ((holds, "skid unit"), (attends, "crew")):
        for who in sorted(what):
            for a, b, ov in _find_overlaps(what[who]):
                n_clash += 1
                bad.append(f"{label} {who} is booked on {a[2]}/{a[3]} [{a[0]:g}-{a[1]:g} h] and "
                           f"{b[2]}/{b[3]} [{b[0]:g}-{b[1]:g} h] at once ({ov:.2f} h overlap)")
    # the ledger the CHECK reads is the ledger the COST was priced from, not a second one built
    # here: a check must look at what is priced, or it can pass on something else
    led_probe = costs.get("ledger") or resource_ledger(plan, inst, rec_for_led)
    # Guards on the apportionment of cl.3.10 a and b: a period cannot hold more work than it has
    # hours.  Exclusivity above is what actually enforces this, so these only fire on something
    # exclusivity missed.  The allowance is the reporting precision 23 25 16 cl.3.3 mandates, so a
    # plan that SATURATES a unit-day or a crew-shift exactly - which is the natural optimum, since
    # the period is charged whole - is feasible, not infeasible.
    tol_h = 0.05
    for k, v in led_probe["day_load"].items():
        if v > 24.0 + tol_h:
            bad.append(f"unit-day {k} is held for {v:.2f} h, more than the 24 h in a day")
            break
    for k, v in led_probe["shift_load"].items():
        if v > P["shift_h"] + tol_h:
            bad.append(f"crew-shift {k} is charged {v:.2f} attended hours, more than the "
                       f"{P['shift_h']:.0f} h in a shift")
            break
    # crews
    for i in range(max(0, len(pts) - 1)):
        t = 0.5 * (pts[i] + pts[i + 1])
        crews = set()
        for cid, rows in plan.sched.items():
            for r in rows:
                stage = canon_stage(_g(r, "stage"))
                if stage is None or stage == "HOLD":
                    continue                  # the film hold is unattended (cl.3.10 b)
                s, f = _num(_g(r, "start_h")), _num(_g(r, "finish_h"))
                if s is not None and f is not None and s <= t <= f:
                    crews.add(canon_crew(_g(r, "crew_id")))
        if len(crews) > P["max_crews"]:
            bad.append(f"{len(crews)} crews deployed at hour {t:.1f}, limit {P['max_crews']}")
            break
    if makespan > P["window_h"] + 1e-6:
        bad.append(f"makespan {makespan:.0f} h exceeds the turnover window {P['window_h']:.0f} h")
    # chemical lead times, from resources.json
    orders = res_get(plan.resources, "chemical_orders") or []
    if isinstance(orders, dict):
        orders = list(orders.values())
    first_use = {}
    for cid in inst["order"]:
        for r in plan.chem.get(cid, []):
            pid = canon_product(_g(r, "product_id"), inst)
            stage = canon_stage(_g(r, "stage"))
            if stage is None:
                continue          # the row does not name a dosing stage; nothing to date it from
            sc = _sched_of(plan, cid, stage)
            if sc:
                first_use[pid] = min(first_use.get(pid, 1e18), sc[0] / 24.0)
    for pid, day in first_use.items():
        ch = inst["chemicals"].get(pid)
        if ch is None:
            continue
        o = None
        for x in (orders or []):
            if not isinstance(x, dict):
                continue
            low = {_key(k): v for k, v in x.items()}
            name = ""
            for k in ("product_id", "product_code", "product", "chemical", "code"):
                if _key(k) in low:
                    name = str(low[_key(k)]).upper()
                    break
            if pid in name:
                o = low
                break
        if o is None:
            bad.append(f"no order recorded for {pid}")
            continue
        ob = None
        for k in ("order_by_day", "order_by_day_from_mobilisation", "order_by",
                  "order_day", "order_by_day_from_mobilization"):
            if _key(k) in o:
                ob = _num(o[_key(k)])
                break
        if ob is None or ob + ch["lead_days"] > day + 1e-9:
            bad.append(f"{pid}: ordered day {ob} with {ch['lead_days']} d lead, first used day {day:.1f}")
    out["H20_schedule_feasibility"] = {
        "ok": not bad, "margin": (P["window_h"] - makespan) / P["window_h"], "clashes": n_clash,
        "note": "; ".join(bad[:6]) if bad else f"feasible, makespan {makespan:.0f} h of {P['window_h']:.0f}"}
    return out


# ------------------------------------------------------------------------------ package grading
def grade(candidate: Path, split: str | None) -> dict:
    inst = apply_amendments(json.loads((GD / "instance.json").read_text()))
    bound = json.loads((GD / "bound.json").read_text())
    items = inst["splits"]["dev"] if split == "dev" else inst["splits"]["heldout"]
    out = {"combined_score": 0.0, "valid": 0.0, "exec_status": "ok", "split": split or "heldout",
           "items": {}}
    try:
        zf = zipfile.ZipFile(io.BytesIO(candidate.read_bytes()))
    except Exception as e:  # noqa: BLE001
        out["candidate_status"] = "ERR_ZIP"
        out["error"] = f"cannot open zip: {type(e).__name__}"
        return out
    entries: dict[str, list[str]] = {}
    for n in zf.namelist():
        if n.endswith("/"):
            continue
        entries.setdefault(Path(n).name.lower(), []).append(n)
    names = {k: sorted(v, key=lambda n: (n.count("/"), n.lower())) for k, v in entries.items()}
    out["duplicate_deliverables"] = {k: v for k, v in entries.items() if len(v) > 1}
    out["deliverable_paths"] = {}

    def read(name, parses=None):
        key = name.lower()
        if key not in names:
            return None
        if len(names[key]) == 1:
            parses = None
        first = None
        for path in names[key]:
            try:
                b = zf.read(path)
            except Exception:  # noqa: BLE001
                continue
            if not b:
                continue
            if first is None:
                first = (b, path)
            if parses is None or parses(b):
                out["deliverable_paths"][key] = path
                return b
        if first is not None:
            out["deliverable_paths"][key] = first[1] + " (no copy parsed)"
            return first[0]
        return None

    def _csv_ok(b):
        try:
            return bool(parse_csv(b))
        except Exception:  # noqa: BLE001
            return False

    def _json_ok(b):
        try:
            return isinstance(json.loads(b.decode("utf-8", "replace")), dict)
        except Exception:  # noqa: BLE001
            return False

    def _md_ok(b):
        return len(b.decode("utf-8", "replace").strip()) >= 1200

    flush = parse_csv(read("flush_plan.csv", _csv_ok) or b"")
    chem = parse_csv(read("chemistry_plan.csv", _csv_ok) or b"")
    accept = parse_csv(read("acceptance_matrix.csv", _csv_ok) or b"")
    sched = parse_csv(read("schedule.csv", _csv_ok) or b"")
    reg_bytes = read("constraint_register.csv", _csv_ok)
    res_bytes = read("resources.json", _json_ok)
    mop_bytes = read("mop.md", _md_ok)
    try:
        resources = json.loads(res_bytes.decode("utf-8", "replace")) if res_bytes else {}
        if not isinstance(resources, dict):
            resources = {}
    except Exception:  # noqa: BLE001
        resources = {}
    mop = mop_bytes.decode("utf-8", "replace") if mop_bytes else ""

    register_result = score_register(
        reg_bytes.decode("utf-8", "replace") if reg_bytes else "",
        json.loads((HERE.parent / "register_map.json").read_text()))
    out["register"] = {k: v for k, v in register_result.items() if k != "rows"}

    plan = Plan(flush, chem, accept, sched, resources, mop, inst)
    placeholders = any(_has_placeholder(x) for x in (flush, chem, accept, sched))
    GLOBAL_FAMILIES = ("H13_discharge_volume_cap", "H14_water_budget", "H15_skid_fleet",
                       "H16_temporary_power", "H20_schedule_feasibility")
    try:
        costs = recompute_cost(plan, inst)
    except Exception as e:  # noqa: BLE001
        # The forward model prices the package; without it there is nothing to score.  This is
        # reported as its own candidate_status so that a 0 here is never read as a hard-gate
        # failure.  Every known way a candidate cell could reach this - an
        # invented skid unit, an unknown product - is handled where it is read.
        out["exec_status"] = "ok"
        out["candidate_status"] = "ERR_FORWARD_MODEL"
        out["error"] = f"forward model failed on the submitted plan: {type(e).__name__}: {e}"
        out["combined_score"] = 0.0
        return out
    try:
        globals_ = global_checks(plan, inst, costs)
    except Exception as e:  # noqa: BLE001
        # a global check that raises fails the global families, not the package
        globals_ = {f: {"ok": False, "margin": 0.0,
                        "note": f"check raised {type(e).__name__}: {e}"}
                    for f in GLOBAL_FAMILIES}
        out["error"] = f"global checks raised: {type(e).__name__}: {e}"
    out["programme_cost_usd"] = round(costs["total_usd"], 2)
    out["globals"] = {k: {"ok": v["ok"], "note": v["note"]} for k, v in globals_.items()}
    scores = []
    for cid in items:
        try:
            r = grade_circuit(cid, plan, inst, bound, costs, globals_, register_result)
            if placeholders and r["P"]:
                # disclosed in instruction.md: a numeric column the grader reads that says TBD, NaN
                # or Inf is not an engineering answer, and the package cannot be graded on it
                r["notes"]["placeholder"] = ("a numeric column the grader reads carries a "
                                             "placeholder (TBD / NaN / Inf) instead of a value")
                r["P"] = 0
                r = {"item": cid, "P": 0, "score": 0.0, "families": r["families"],
                     "notes": r["notes"], "G": 0, "A": 0, "O": 0.0}
        except Exception as e:  # noqa: BLE001
            # grade_circuit already turns an exception into failed families; this is the backstop
            r = {"item": cid, "P": 0, "score": 0.0, "error": f"{type(e).__name__}: {e}"}
        out["items"][cid] = r
        scores.append(float(r.get("score", 0.0)))
    out["combined_score"] = round(sum(scores) / len(scores), 6) if scores else 0.0
    out["valid"] = 1.0 if any(r.get("P") for r in out["items"].values()) else 0.0
    out["hard_pass_rate"] = sum(r.get("G", 0) for r in out["items"].values()) / max(1, len(out["items"]))
    out["mean_O"] = sum(r.get("O", 0.0) for r in out["items"].values()) / max(1, len(out["items"]))
    out["mean_O_prime"] = (sum(r.get("O_prime", 0.0) for r in out["items"].values())
                           / max(1, len(out["items"])))
    return out
