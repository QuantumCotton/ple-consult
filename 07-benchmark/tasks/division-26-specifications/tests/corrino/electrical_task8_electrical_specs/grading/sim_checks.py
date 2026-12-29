"""Re-simulate the design the submission declares, and score it.

The three workbook sheets describe a *design* — conductors in
raceways, luminaires in rooms, loads in transfer steps — and the grader re-runs the forward models of
`sim_core` against it.  Many designs pass; the check is feasibility against the criteria, not agreement with
the builder's own answer.  Three things are therefore measured separately:

  * did the solver recover the geometry (route lengths, space quantities) from the coordination model,
  * is the design it declared actually feasible when re-simulated,
  * do the numbers it reported agree with a re-run of its own design (a solver that reports a voltage drop it
    did not compute is caught here, not by matching a hidden truth).

Key matching is deliberately tolerant: "MSB", "msb", "MSB (main switchboard)" and "Bus MSB" are the same bus.
"""
from __future__ import annotations

import math
import re

from . import sim_core as sc

bm = sc.bm

# ------------------------------------------------------------------------------------------------- key matching
_TOKEN = re.compile(r"[A-Z0-9]+(?:[-/][A-Z0-9]+)*")


def key_tokens(value) -> list[str]:
    if value is None:
        return []
    s = str(value).upper().replace("_", "-")
    return _TOKEN.findall(s)


def key_matches(cell, key: str) -> bool:
    """True when a spreadsheet cell identifies `key`.  Accepts the bare key, the key with a trailing or leading
    description, and hyphen/space variants ("ATS-L", "ATS L", "ATSL", "Transfer switch ATS-L")."""
    k = key.upper().replace("_", "-")
    toks = key_tokens(cell)
    if k in toks:
        return True
    flat = re.sub(r"[^A-Z0-9]", "", str(cell or "").upper())
    kf = re.sub(r"[^A-Z0-9]", "", k)
    if not kf:
        return False
    return flat == kf or any(re.sub(r"[^A-Z0-9]", "", t) == kf for t in toks)


def find_row(rows, key_col: str, key: str):
    hits = [r for r in rows if key_matches(r.get(key_col), key)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        return None
    exact = [r for r in hits if str(r.get(key_col, "")).strip().upper() == key.upper()]
    return exact[0] if exact else hits[0]


def duplicated(rows, key_col: str, key: str) -> bool:
    """True when the sheet carries more than one row for exactly this tag: the instruction asks for
    one row per feeder and per bus, and two rows for one tag do not declare a single design."""
    return sum(1 for r in rows if str(r.get(key_col, "") or "").strip().upper() == key.upper()) > 1


def num(v):
    """Read a number out of a cell, tolerating units and thousands separators ('219 ft', '1,250 A', '1.74 %')."""
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v) if math.isfinite(float(v)) else None
    s = str(v).strip().replace(",", "")
    m = re.search(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", s)
    if not m:
        return None
    try:
        f = float(m.group(0))
    except ValueError:
        return None
    return f if math.isfinite(f) else None


def size_norm(v) -> str | None:
    """Normalise a conductor size cell to a catalogue key: '#4/0 AWG' -> '4/0', '250 kcmil' -> '250',
    '2 AWG' -> '2', '#12' -> '12'."""
    if v is None:
        return None
    s = str(v).upper().replace("#", " ").replace("AWG", " ").replace("KCMIL", " ").replace("MCM", " ")
    s = s.replace("CU", " ").replace("COPPER", " ")
    m = re.search(r"\b(\d/0|0{1,4}|\d{1,3})\b", s)
    if not m:
        return None
    t = m.group(1)
    if re.fullmatch(r"0{2,4}", t):                      # 00 = 2/0, 000 = 3/0, 0000 = 4/0
        t = f"{len(t)}/0"
    elif t == "0":
        t = "1/0"
    return t if t in sc.CONDUCTOR else None


def tol_ok(got, want, rel=0.10, abs_=0.0) -> bool:
    if got is None:
        return False
    return abs(got - want) <= max(abs_, rel * abs(want))


# ============================================================================================ feeder design
FEEDER_KEYS = list(bm.FEEDER_RUN)


def check_feeders(rows) -> dict:
    """Score the `Feeders` sheet: geometry recovered, design feasible, reported numbers self-consistent."""
    route, sizing, raceway, reported, detail = [], [], [], [], {}
    total_cu = 0.0
    for f in FEEDER_KEYS:
        r = find_row(rows, "feeder", f)
        d = {"present": r is not None}
        truth_len = bm.route_length_ft(f)
        if r is None or duplicated(rows, "feeder", f):
            route.append(False); sizing.append(False); raceway.append(False); reported.append(False)
            detail[f] = {"error": "no row" if r is None else "more than one row for this feeder"}
            continue
        L = num(r.get("route_length_ft"))
        d["route_length_ft"] = L
        d["route_length_truth"] = round(truth_len, 2)
        route.append(tol_ok(L, truth_len, rel=0.02, abs_=1.0))

        sets = num(r.get("sets"))
        size = size_norm(r.get("size"))
        rw = num(r.get("raceway_in"))
        sets = int(sets) if sets and sets >= 1 else None
        d.update({"sets": sets, "size": size, "raceway_in": rw})
        if not sets or not size:
            sizing.append(False); raceway.append(False); reported.append(False)
            d["error"] = "sets or size unreadable"
            detail[f] = d
            continue

        modelled_in, n_rw = bm.CONDUIT[f]
        adequate = sc.modelled_raceway_adequate(f)
        need_in = sc.required_raceway_in(f)
        declared_rw = rw is not None
        if rw is None:
            # raceway_in is a required column; a blank fails FEEDER_RACEWAY for the feeder, and the
            # modelled raceway is used only so that the sizing re-run still has a basis
            rw = modelled_in
            d["raceway_in"] = f"(not declared; modelled {modelled_in} used for sizing)"
        # the modelled raceway governs unless no conductor can be made to work in it
        raceway.append(declared_rw and (abs(rw - modelled_in) < 1e-6 if adequate else rw >= need_in - 1e-6))
        ok, info = sc.feeder_feasible(f, sets, size, rw)
        sizing.append(ok)
        d.update(info)
        total_cu += sets * sc.CONDUCTOR[size]["area"] * truth_len
        rep_vd, rep_fill = num(r.get("vd_pct")), num(r.get("fill_pct"))
        reported.append(tol_ok(rep_vd, info["vd_pct"], rel=0.10, abs_=0.05)
                        and tol_ok(rep_fill, info["fill_pct"], rel=0.10, abs_=0.5))
        d.update({"reported_vd_pct": rep_vd, "reported_fill_pct": rep_fill})
        detail[f] = d
    return {"FEEDER_ROUTE": all(route), "FEEDER_SIZING": all(sizing), "FEEDER_RACEWAY": all(raceway),
            "FEEDER_REPORTED": all(reported), "detail": detail, "total_copper": total_cu,
            "n_rows": len(rows)}


def copper_bound() -> float:
    tot = 0.0
    for f in FEEDER_KEYS:
        sets, size, _ = sc.min_feasible(f)
        tot += sets * sc.CONDUCTOR[size]["area"] * bm.route_length_ft(f)
    return tot


# ============================================================================================= photometrics
def check_photometric(rows) -> dict:
    design, reported, types, detail = [], [], [], {}
    declared: dict[str, tuple[str, int]] = {}
    for sp in bm.SPACES:
        r = find_row(rows, "space", sp.number)
        d = {}
        if r is None:
            design.append(False); reported.append(False); types.append(False)
            detail[sp.number] = {"error": "no row"}
            continue
        lt = str(r.get("luminaire_type", "") or "").strip().upper()
        lt = next((t for t in sc.LUMINAIRE if t == lt or lt.startswith(t)), lt)
        q = num(r.get("quantity"))
        q = int(round(q)) if q and q >= 1 else None
        types.append(lt == sp.lum_type)
        if q is None or lt not in sc.LUMINAIRE:
            design.append(False); reported.append(False)
            detail[sp.number] = {"error": f"quantity/type unreadable ({lt!r}, {r.get('quantity')!r})"}
            continue
        declared[sp.number] = (lt, q)
        ok, res = sc.space_feasible(sp, lt, q)
        design.append(ok)
        rep_avg = num(r.get("avg_maintained_fc"))
        rep_u = num(r.get("uniformity"))
        reported.append(tol_ok(rep_avg, res["avg_fc"], rel=0.10, abs_=0.5)
                        and tol_ok(rep_u, res["uniformity"], rel=0.15, abs_=0.1))
        d.update({"type": lt, "qty": q, "avg_fc": round(res["avg_fc"], 2), "target_fc": res["target_fc"],
                  "uniformity": round(res["uniformity"], 2), "uniformity_max": res["uniformity_max"],
                  "reported_avg_fc": rep_avg, "reported_uniformity": rep_u, "ok": ok})
        detail[sp.number] = d
    lpd = sc.building_lpd(declared) if len(declared) == len(bm.SPACES) else None
    return {"PHOTO_DESIGN": all(design), "PHOTO_REPORTED": all(reported), "PHOTO_TYPE": all(types),
            "LPD_BUDGET": bool(lpd and lpd["lpd"] <= lpd["cap"] + 1e-9),
            "lpd": lpd, "detail": detail, "declared_watts": (lpd["watts"] if lpd else None)}


def lighting_power_bound() -> float:
    """Least connected interior lighting power that meets every space's target with the scheduled luminaire
    types — exhaustive over quantity, the certified bound for the lighting-power objective."""
    tot = 0.0
    for sp in bm.SPACES:
        for q in range(1, 500):
            ok, _ = sc.space_feasible(sp, sp.lum_type, q)
            if ok:
                tot += q * sc.LUMINAIRE[sp.lum_type]["watts"]
                break
        else:
            raise RuntimeError(f"no feasible quantity for space {sp.number}")
    return tot


# ============================================================================================== step loading
def parse_loads(cell) -> list[str]:
    """Split a step's load cell into load tags, matching them to GEN_LOADS tolerantly."""
    if cell is None:
        return []
    parts = [p for p in re.split(r"[,;/]| and ", str(cell)) if p.strip()]
    out = []
    for p in parts:
        hit = next((t for t in sc.GEN_LOADS if key_matches(p, t)), None)
        out.append(hit if hit else p.strip().upper())
    return out


STEP_NO_RE = re.compile(r"^\s*(?:step\s*)?(\d{1,2})\s*$", re.I)


def check_steps(rows) -> dict:
    # Only rows whose `step` cell is a step number are load steps. Summary, check or method rows
    # ("TOTAL", "CHECK", "Method: GSB-01 ...") are ignored, as note rows are on the Feeders and ShortCircuit sheets.
    
    rows = [r for r in rows if STEP_NO_RE.match(str(r.get("step", "") if r.get("step") is not None else ""))]
    ordered = sorted(rows, key=lambda r: int(STEP_NO_RE.match(str(r.get("step"))).group(1)))
    seq = [parse_loads(r.get("loads")) for r in ordered]
    sim = sc.simulate_steps(seq) if seq else {"steps": [], "errors": ["no rows"], "feasible": False,
                                              "max_dip_pct": 0.0, "total_kw": 0.0}
    reported = []
    for r, s in zip(ordered, sim["steps"]):
        reported.append(tol_ok(num(r.get("voltage_dip_pct")), s["voltage_dip_pct"], rel=0.10, abs_=0.3)
                        and tol_ok(num(r.get("recovery_s")), s["recovery_s"], rel=0.15, abs_=0.1))
    return {"STEP_SEQUENCE": bool(sim["feasible"]), "STEP_REPORTED": bool(reported) and all(reported),
            "n_steps": len(seq), "sim": sim}


def step_bound() -> int:
    """The certified minimum number of load steps, enumerated (not the builder's greedy packing)."""
    return sc.min_step_count()


# ================================================================================================= objectives
def objective_conductor(res: dict) -> float:
    cu = res.get("total_copper") or 0.0
    return 0.0 if cu <= 0 else max(0.0, min(1.0, copper_bound() / cu))


def objective_lighting(res: dict, bound: float) -> float:
    w = res.get("declared_watts")
    return 0.0 if not w else max(0.0, min(1.0, bound / w))


def objective_steps(res: dict) -> float:
    n = res.get("n_steps") or 0
    return 0.0 if n <= 0 else max(0.0, min(1.0, step_bound() / n))


# =========================================================================================== short-circuit study
def declared_design(feeder_rows) -> dict[str, tuple[int, str]]:
    """The feeder design the submission declares, falling back per feeder to the minimum feasible conductor so
    that the study always has a defined basis (a submission with no readable Feeders sheet is still graded, and
    its ShortCircuit sheet is judged against the smallest compliant design rather than against nothing)."""
    out = {}
    for f in FEEDER_KEYS:
        r = find_row(feeder_rows, "feeder", f)
        sets = num(r.get("sets")) if r else None
        size = size_norm(r.get("size")) if r else None
        if r and sets and sets >= 1 and size:
            out[f] = (int(sets), size)
        else:
            s, z, _ = sc.min_feasible(f)
            out[f] = (s, z)
    return out


def check_shortcircuit(rows, design) -> dict:
    """Re-run the short-circuit study over the declared feeder design and compare the ShortCircuit sheet to it.

    The available fault current at a bus depends on the impedance of the conductors the design puts in the
    raceway, so a submission that oversizes its feeders raises its own fault duty — and may raise the rating it
    must then specify.  The study and the feeder schedule have to be consistent with each other."""
    try:
        fc = sc.fault_currents(design)
    except Exception as e:                                        # noqa: BLE001
        return {"SCCR_STUDY": False, "SCCR_SHEET": False, "error": f"{type(e).__name__}: {e}", "fc": {}}
    avail, rating, detail = [], [], {}
    for bus, v in fc.items():
        r = find_row(rows, "bus", bus)
        want_a = v["total_ka"]
        want_r = sc.min_rating_ka(want_a, v["volts"])
        if r is not None and duplicated(rows, "bus", bus):
            r = None                                              # two rows for one bus declare no single study
        got_a = num(r.get("available_fault_ka")) if r else None
        got_r = num(r.get("specified_rating_ka")) if r else None
        ok_a = tol_ok(got_a, want_a, rel=0.03, abs_=0.15)
        # the specified rating must be a standard rating at or above the available fault current; specifying a
        # higher standard rating is permitted (and costs objective credit), specifying a lower one is not.
        # The standard series of SCB-01 para 3 is enforced, not only the lower limit.
        series = bm.STD_SCCR[480 if v["volts"] > 240 else 208]
        ok_r = got_r is not None and got_r >= want_r - 1e-9 and any(abs(got_r - s) < 1e-6 for s in series)
        avail.append(ok_a); rating.append(ok_r)
        detail[bus] = {"available_ka": round(want_a, 3), "min_rating_ka": want_r,
                       "declared_available_ka": got_a, "declared_rating_ka": got_r,
                       "ok_available": ok_a, "ok_rating": ok_r}
    return {"SCCR_STUDY": all(avail), "SCCR_SHEET": all(rating), "detail": detail,
            "fc": {k: {"total_ka": round(v["total_ka"], 4), "volts": v["volts"]} for k, v in fc.items()}}


def governing_rating_a(fc: dict, buses: list[str]) -> float | None:
    """The short-circuit rating a specification must call for, in amperes, over a set of buses: the highest
    standard rating any of them needs under the study just re-run."""
    vals = [sc.min_rating_ka(fc[b]["total_ka"], fc[b]["volts"]) for b in buses if b in fc]
    return max(vals) * 1000.0 if vals else None
