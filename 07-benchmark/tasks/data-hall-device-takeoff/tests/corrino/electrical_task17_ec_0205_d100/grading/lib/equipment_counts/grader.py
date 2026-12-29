"""The frozen grader. Host-side, no network, never raises on hostile input.

    score = 0.40 p^2 + 0.40 G O + 0.20 A O

**Counts have no tolerance and the money has one.** An integer is right or it
is not, and there is no legitimate disagreement about an integer the corpus
determines; this is the one family in the range where precision-over-recall is
free. The priced total is checked within $1.00 or 0.1 %, which is cent-rounding
on the bill's lines and nothing else -- the ambiguity is removed from the
documents rather than paid for in the band.

**O has no tolerance at all, because the grader prices the basket itself** from
the submitted quantities against the SHIPPED price list. That is what stops
"submit the gold's counts with a cheaper stated price".

Nothing is re-derived from the corpus at grading time. Everything comes from
``grading/data/instance.json``, which is why the grading venv needs no
``dc_model`` and no ``ifcopenshell``.

The named-mistake diagnostics are a sharper test than a tolerance: for each planted
difficulty the builder holds THE COUNT YOU GET IF YOU MISS IT, so a failure
says WHICH step failed rather than only that the number is wrong.

The register
needs one complete row per clause (manual 3.4); E-04b reads each unresolved
symbol's sheet and bay from one line of the basis; E-09 requires a structural
grid bay on every row (manual 3.2; the bay distribution stays unscored); E-20
also prices the PURCHASE rows; E-21 reconciles the basket total the basis
states; E-22 checks the contents manual 3.5 lists.

E-01 fails a
type mark split over several takeoff rows; an unpriced bill line fails E-20
and E-21; a purchase row takes only the required-quantity band rate, as
clause E-20 states; E-15 needs every E-002 height among the counted marks.

E-10 compares
the per-pair device counts of the two files, not only the pairs they list.

The enlarged plans E-231..E-233 are
read as one series; the answer key follows the condition rules the brief
states, near-tie devices take either
condition (`truth["flex"]`), and E-13 accepts the hood stated in the basis
when the shipped catalogue carries none.
"""
from __future__ import annotations

import re
from typing import Any

from taskgen.interface import Deliverable, Instance, Report

from . import criteria as C
from . import materials as M
from . import optimum as O
from .deliverable import PURCHASE, STOCK, mark, num, parse

W_P, W_G, W_A = 0.40, 0.40, 0.20


def _cited(register: list[dict], fam_ids) -> dict[str, bool]:
    """A family is cited when a register row names it -- in the family column,
    or in the clause column -- together with a document, the value used
    and how it was satisfied. The id is what is checked; its column is not
    engineering.

    Manual 3.4 asks for ONE ROW PER CLAUSE. A row whose identifying
    columns name more than one clause id cites none of them, so a single
    catch-all row listing E-01..E-22 does not satisfy every citation, and the
    value column is not searched for ids (a value may mention another
    clause in passing)."""
    have: dict[str, bool] = {}
    for r in register:
        ids = {x.upper() for k in ("family", "id", "clause", "requirement")
               for x in re.findall(r"(?i)\bE-\d\d[a-z]?\b", str(r.get(k) or ""))}
        doc = str(r.get("document") or "").strip()
        val = str(r.get("value") or "").strip()
        how = str(r.get("how_satisfied") or r.get("how") or "").strip()
        if len(ids) == 1 and doc and val and how:
            have[ids.pop()] = True
    return {k: bool(have.get(k.upper())) for k in fam_ids}


def _tok(s: str) -> str:
    """A sheet, bay, mark or item id as a whole token: `A4` is not `BA4` or
    `A41`, and `E-231` is not `E-2310`."""
    return r"(?<![A-Z0-9])" + re.escape(s) + r"(?![A-Z0-9])"


#: The ENLARGED PLANS are one series, E-231, that the renderer
#: (`ec_sheets.enlarged_plans`) packs onto as many sheets as it needs and
#: numbers E-231, E-232, E-233. The answer key records every enlarged device
#: against E-231, while the solver sees the device on whichever sheet of the
#: series drew it. A count read off E-232 or E-233 is a count off the E-231
#: series, so the grader reads it as one.
ENLARGED_SERIES = ("E-231", "E-232", "E-233")


def _series(sheet: str) -> str:
    return "E-231" if sheet in ENLARGED_SERIES else sheet


def _series_sheets(sheet: str) -> tuple[str, ...]:
    return ENLARGED_SERIES if sheet == "E-231" else (sheet,)


def _on_one_line(text: str, *tokens: str) -> bool:
    return any(all(re.search(_tok(t), ln, re.I) for t in tokens)
               for ln in text.splitlines())


def _sub_counts(rows: list[dict]) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        m = mark(r.get("type_mark") or r.get("mark") or r.get("type"))
        q = num(r.get("quantity") or r.get("count") or r.get("qty"))
        if not m:
            continue
        out[m] = (out.get(m) or 0.0) + (q or 0.0)
    return out


def _names_mistake(sub: dict[str, float], miss: dict[str, int],
                   truth: dict[str, int], marks) -> bool:
    """Does the submission read as THIS mistake -- right on every mark the
    difficulty does not touch, and equal to the miss value on one it does?"""
    touched = [m for m in marks if miss.get(m, 0) != truth.get(m, 0)]
    if not touched:
        return False
    return all(abs((sub.get(m) or 0.0) - miss.get(m, 0)) < 0.5 for m in touched)


def grade(candidate: Deliverable, instance: Instance, families) -> Report:
    T = instance.truth
    fam_ids = [f.id for f in families]
    hard = [f.id for f in families if f.hard]
    sat = {k: False for k in fam_ids}
    notes: list[str] = []
    art: dict[str, Any] = {}

    sub = parse(candidate)
    notes.extend(sub["problems"])
    cited = _cited(sub["register"], fam_ids)
    sol = T["solution"]
    bound = float(sol["bound"])

    truth_counts = {mark(k): int(v) for k, v in T["counts"].items()}
    legend = [mark(m) for m in T["legend_marks"]]
    unlisted = mark(T["unlisted_mark"])

    if not sub["takeoff"]:
        notes.append("no takeoff.csv could be read")
        return Report(combined_score=0.0, valid=False, satisfied=sat, cited=cited,
                      objective={"cost": None, "bound": bound, "O": 0.0},
                      exec_status="NO_TAKEOFF", notes=notes)

    # ------------------------------------------------- E-01, E-02, E-03, E-04
    got = _sub_counts(sub["takeoff"])
    present = {m for m in truth_counts if truth_counts[m] > 0}
    exact = [m for m in present if abs((got.get(m) or 0.0) - truth_counts[m]) < 0.5]
    # The brief
    # asks for ONE ROW PER DEVICE TYPE. A mark split over several rows sums to
    # the right number but is not the takeoff asked for, so E-01 fails on it.
    seen: dict[str, int] = {}
    for r in sub["takeoff"]:
        m = mark(r.get("type_mark") or r.get("mark") or r.get("type"))
        if m:
            seen[m] = seen.get(m, 0) + 1
    dup_marks = sorted(m for m, n in seen.items() if n > 1)
    sat["E-01"] = len(exact) == len(present) and bool(present) and not dup_marks
    if dup_marks:
        notes.append(f"takeoff.csv carries more than one row for {dup_marks[:6]}")
    art["marks_exact"] = f"{len(exact)}/{len(present)}"
    art["marks_exact_frac"] = round(len(exact) / max(1, len(present)), 4)
    notes.append(f"per-mark: {len(exact)}/{len(present)} type marks exactly right")
    if not sat["E-01"]:
        wrong = sorted(m for m in present if m not in exact)[:6]
        notes.append("marks wrong: " + ", ".join(
            f"{m} {got.get(m, 0):g} vs {truth_counts[m]}" for m in wrong))

    sat["E-02"] = all(m in got for m in present)
    # nothing invented: a legend entry with no instance is 0 or absent, and a
    # mark that is not in the legend at all carries nothing
    invented = [m for m, q in got.items()
                if q and (m not in truth_counts or truth_counts[m] == 0)]
    sat["E-03"] = not invented
    if invented:
        notes.append(f"invented quantities on {sorted(invented)[:6]}")

    # E-04: the unresolved symbol carries no quantity ANYWHERE
    def _carries(m: str) -> bool:
        if (got.get(m) or 0.0) > 0:
            return True
        for r in sub["locations"]:
            if mark(r.get("type_mark")) == m and (num(r.get("count")) or 0) > 0:
                return True
        for r in sub["bom"]:
            if mark(r.get("for_type_mark")) == m and (num(r.get("quantity")) or 0) > 0:
                return True
        return False
    sat["E-04"] = not _carries(unlisted)

    basis = sub["basis"]
    if T["unresolved"]:
        said = bool(re.search(r"unresolv|not in (the )?legend|undefined", basis, re.I))
        # EVERY unresolved symbol is named with ITS sheet and ITS
        # bay on one line (a list item or a table row), so a basis listing
        # the symbol on the wrong sheet does not pass on a sheet named elsewhere.
        
        located = all(any(_on_one_line(basis, s, u["bay"])
                          for s in _series_sheets(u["sheet"]))
                      for u in T["unresolved"])
        sat["E-04b"] = said and located
    else:
        sat["E-04b"] = True

    # ------------------------------------- E-05, E-06, E-07, E-08 (+ the names)
    miss = T["miss"]
    marks_all = sorted(set(truth_counts) | set(got))

    def _difficulty(fam: str, key: str, touched_by) -> None:
        t = {mark(k): v for k, v in miss.get(key, {}).items()}
        touched = [m for m in truth_counts
                   if abs(t.get(m, 0) - truth_counts[m]) > 0.5]
        if not touched:
            sat[fam] = True                        # the difficulty is not in play
            art[f"{fam}_in_play"] = False
            return
        art[f"{fam}_in_play"] = True
        sat[fam] = all(abs((got.get(m) or 0.0) - truth_counts[m]) < 0.5
                       for m in touched)
        if not sat[fam] and _names_mistake(got, t, truth_counts, touched):
            notes.append(f"{fam}: the submission is exactly the count you get "
                         f"from {touched_by} -- {sorted(touched)[:5]}")

    _difficulty("E-05", "double_overlap", "counting both sheets of the match "
                                          "line in full")
    _difficulty("E-06", "no_keynotes", "counting only what is drawn and "
                                       "ignoring the keyed notes")
    _difficulty("E-07", "stale_issue", "taking the set as issued and ignoring "
                                       "the addendum")
    _difficulty("E-08", "no_enlarged", "never opening the enlarged plans")

    # -------------------------------------------------- E-09, E-10 (locations)
    loc_sheet: dict[str, float] = {}
    loc_pair: dict[str, float] = {}
    loc_bay: dict[tuple, float] = {}
    bad_loc_rows = 0
    for r in sub["locations"]:
        m = mark(r.get("type_mark"))
        s = _series(str(r.get("sheet") or "").strip().upper())
        cd = str(r.get("condition") or "").strip().upper()
        b = str(r.get("grid_bay") or "").strip().upper()
        n = num(r.get("count")) or 0.0
        if not m:
            continue
        # A count is a
        # census of devices, a whole number and never below zero. A negative
        # row could cancel a fabricated one and leave every net total intact,
        # so such a row is refused, counted, and fails E-09.
        if n < 0 or abs(n - round(n)) > 1e-9:
            bad_loc_rows += 1
            continue
        loc_sheet[f"{s}|{m}"] = loc_sheet.get(f"{s}|{m}", 0.0) + n
        loc_pair[f"{m}|{cd}"] = loc_pair.get(f"{m}|{cd}", 0.0) + n
        loc_bay[(s, m, b, cd)] = loc_bay.get((s, m, b, cd), 0.0) + n

    want_sheet = {k.upper(): int(v) for k, v in T["by_sheet"].items()}
    # A device required by a keyed note is drawn on no sheet. The
    # answer key files it under the pseudo-sheet KEYNOTE, a label no document
    # gives the solver; the notes themselves are printed on the device plans.
    # So keyed-note devices are accepted under KEYNOTE or on any device plan
    # carrying the notes, provided the plan's drawn total is exact and the
    # surplus over it is exactly the keyed-note census.
    plans = [s.upper() for s in (T.get("sheet_info") or {}).get("plan_sheets", [])] + ["E-211"]
    for k_kn in [k for k in want_sheet if k.startswith("KEYNOTE|")]:
        m = k_kn.split("|", 1)[1]
        surplus = {s: (loc_sheet.get(f"{s}|{m}") or 0.0) - want_sheet.get(f"{s}|{m}", 0)
                   for s in plans}
        moved = sum(v for v in surplus.values() if v > 0.5)
        if moved and all(v > -0.5 for v in surplus.values()) and \
                abs(moved + (loc_sheet.get(k_kn) or 0.0) - want_sheet[k_kn]) < 0.5:
            for s, v in surplus.items():
                if v > 0.5:
                    loc_sheet[f"{s}|{m}"] = float(want_sheet.get(f"{s}|{m}", 0))
            loc_sheet[k_kn] = float(want_sheet[k_kn])
    ok_sheet = sum(1 for k, v in want_sheet.items()
                   if abs((loc_sheet.get(k) or 0.0) - v) < 0.5)
    want_bay = {(s.upper(), mark(m), b.upper(), c.upper()): int(n)
                for s, m, b, c, n in T["by_bay"]}
    # Manual 3.2 aggregates the matrix BY STRUCTURAL GRID BAY, so a
    # row with a count names a real bay of this hall (letters x numbers of the
    # grid). WHICH bay a device is in stays unscored, as the manual says; a
    # file of per-sheet totals with a blank or made-up bay does not pass.
    bay_ids = {k[2] for k in want_bay}
    grid = {f"{l}{n}" for l in {b[:1] for b in bay_ids}
            for n in {b[1:] for b in bay_ids}}
    off_grid = [k for k, v in loc_bay.items() if v and k[2] not in grid]
    sat["E-09"] = bool(want_sheet) and ok_sheet == len(want_sheet) and \
        not [k for k, v in loc_sheet.items() if v and k not in want_sheet] and \
        not off_grid and not bad_loc_rows
    art["sheet_totals_exact"] = f"{ok_sheet}/{len(want_sheet)}"
    art["rows_off_grid"] = len(off_grid)
    art["rows_negative_or_fractional"] = bad_loc_rows
    if bad_loc_rows:
        notes.append(f"locations.csv rows with a negative or fractional count: "
                     f"{bad_loc_rows}")
    if off_grid:
        notes.append(f"locations.csv rows without a structural grid bay: "
                     f"{len(off_grid)}")

    ok_bay = sum(1 for k, v in want_bay.items()
                 if abs((loc_bay.get(k) or 0.0) - v) < 0.5)
    art["bay_cells_exact"] = f"{ok_bay}/{len(want_bay)}"       # DIAGNOSTIC ONLY
    art["bay_cells_frac"] = round(ok_bay / max(1, len(want_bay)), 4)

    # -------------------------------------------------- the bill, split in two
    attrib: list[dict] = []
    purch: dict[str, float] = {}
    purch_rate: dict[str, float] = {}
    purch_rows: list[tuple[str, float | None]] = []
    bad_arith = 0
    total_stated = 0.0
    for r in sub["bom"]:
        it = str(r.get("line_item") or "").strip().upper()
        fm = mark(r.get("for_type_mark"))
        cd = str(r.get("condition") or "").strip().upper()
        q = num(r.get("quantity")) or 0.0
        up = num(r.get("unit_price"))
        ext = num(r.get("extended_price"))
        # A bill line with an item and no unit or extended price is
        # an unpriced line, not a line the arithmetic check may skip.
        
        if it and (up is None or ext is None):
            bad_arith += 1
        elif up is not None and ext is not None and abs(ext - q * up) > max(0.02, 0.005 * abs(ext)):
            bad_arith += 1
        total_stated += (ext or 0.0)
        if not it:
            continue
        if fm in (PURCHASE.upper(), "PURCHASE", "(PURCHASE)") or cd in (STOCK.upper(), "STOCK"):
            purch[it] = purch.get(it, 0.0) + q
            purch_rows.append((it, up))
            if up is not None:
                purch_rate[it] = up
        else:
            attrib.append({"item": it, "mark": fm, "cond": cd, "qty": q,
                           "unit_price": up, "ext": ext})

    # E-10: the condition census in locations.csv and in bom.csv agree
    bom_pair: dict[str, set] = {}
    for a in attrib:
        bom_pair.setdefault(f"{a['mark']}|{a['cond']}", set())
    # The clause
    # is about the COUNTS agreeing, not only the pairs. Every permitted
    # assembly holds at least one item once per device, so the device count a
    # pair carries in bom.csv is its smallest per-item attribution quantity.
    bom_item_qty: dict[str, dict[str, float]] = {}
    for a in attrib:
        d = bom_item_qty.setdefault(f"{a['mark']}|{a['cond']}", {})
        d[a["item"]] = d.get(a["item"], 0.0) + a["qty"]
    bom_cnt = {k: min(v.values()) for k, v in bom_item_qty.items() if v}
    cnt_off = [k for k, n in bom_cnt.items() if abs(n - loc_pair.get(k, 0.0)) >= 0.5]
    sat["E-10"] = bool(bom_pair) and set(bom_pair) == {
        k for k, v in loc_pair.items() if v > 0} and not cnt_off
    if cnt_off:
        notes.append(f"E-10: bom.csv and locations.csv carry different counts "
                     f"for {sorted(cnt_off)[:5]}")
    if not sat["E-10"]:
        notes.append(f"condition censuses disagree: {len(bom_pair)} pairs in "
                     f"bom.csv, {len([k for k, v in loc_pair.items() if v])} in "
                     f"locations.csv")

    # E-11: the per-condition counts are exact
    src_pair = loc_pair if loc_pair else {
        k: max((a["qty"] for a in attrib if f"{a['mark']}|{a['cond']}" == k), default=0.0)
        for k in bom_pair}
    # A handful of devices stand within 300 mm of being
    # equidistant from two walls of different construction (`truth["flex"]`,
    # 86-200 mm on this instance). Read off a 1:20-1:75 raster either wall is a
    # defensible nearest wall, so each may carry either condition: the answer
    # key is the default split or any re-assignment of those devices, and the
    # grader takes the one the submission's census matches.
    base = {f"{mark(p['mark'])}|{p['condition'].upper()}": int(p["count"])
            for p in T["pairs"]}
    flex = T.get("flex") or []
    candidates = []
    for bits in range(1 << len(flex)):
        w = dict(base)
        for j, f in enumerate(flex):
            if bits >> j & 1:
                a, b = (f"{mark(f['mark'])}|{f['default'].upper()}",
                        f"{mark(f['mark'])}|{f['alt'].upper()}")
                w[a] = w.get(a, 0) - 1
                w[b] = w.get(b, 0) + 1
        candidates.append({k: v for k, v in w.items() if v})

    def _exact(w: dict) -> int:
        return sum(1 for k, v in w.items() if abs((src_pair.get(k) or 0.0) - v) < 0.5)
    want_pair = max(candidates, key=lambda w: (
        _exact(w) == len(w) and not [k for k, v in src_pair.items() if v and k not in w],
        _exact(w), w == candidates[0]))
    art["flex_assignment_default"] = want_pair == candidates[0]
    ok_pair = sum(1 for k, v in want_pair.items()
                  if abs((src_pair.get(k) or 0.0) - v) < 0.5)
    sat["E-11"] = bool(want_pair) and ok_pair == len(want_pair) and \
        not [k for k, v in src_pair.items() if v and k not in want_pair]
    art["pairs_exact"] = f"{ok_pair}/{len(want_pair)}"

    # ----------------------------------------- E-12, E-13, E-14, E-16, E-17
    legal = {f"{mark(p['mark'])}|{p['condition'].upper()}":
             [{k.upper(): v for k, v in a.items()} for a in p["assemblies"]]
             for p in T["pairs"]}
    # a pair that exists only under a flex re-assignment takes the same rule
    # the answer key's own pairs were built with: `materials.legal`, limited
    # to the items the shipped catalogue carries
    shipped = {c["id"].upper() for c in T["catalogue"]}
    for k in want_pair:
        if k not in legal:
            mk, cd = k.split("|", 1)
            legal[k] = [{i.upper(): n for i, n in a.items()} for a in M.legal(mk, cd)
                        if all(i.upper() in shipped for i in a)]
    used: dict[str, dict[str, float]] = {}
    for a in attrib:
        k = f"{a['mark']}|{a['cond']}"
        cnt = want_pair.get(k)
        if not cnt:
            continue
        used.setdefault(k, {})
        used[k][a["item"]] = used[k].get(a["item"], 0.0) + a["qty"] / cnt

    def _is_legal(k: str) -> bool:
        u = {i: round(v, 6) for i, v in used.get(k, {}).items() if v > 1e-9}
        if not u:
            return False
        for alt in legal.get(k, []):
            # `alt.get(i, 0)`, NOT a bare `n`, which would pick up the last
            # loop variable of an earlier block.
            
            
            
            if set(u) == set(alt) and all(
                    abs(u.get(i, 0.0) - alt.get(i, 0)) < 1e-6
                    for i in set(u) | set(alt)):
                return True
        return False

    bad12 = [k for k in want_pair if not _is_legal(k)]
    sat["E-12"] = bool(want_pair) and not bad12
    if bad12:
        notes.append(f"assembly not permitted for {sorted(bad12)[:5]}")
    art["assemblies_legal"] = f"{len(want_pair) - len(bad12)}/{len(want_pair)}"

    def _all_items(k: str) -> set:
        return {i for i, v in used.get(k, {}).items() if v > 1e-9}

    # E-13 is UFGS 26 20 00 2.12.2, which is about RECEPTACLES: "Provide
    # receptacles, UL listed for use in 'wet locations' with integral GFCI
    # protection." A junction box or a detector that happens to sit in a damp
    # area is not a wiring device and the clause does not reach it, so the
    # check is scoped to the marks the clause is about.
    damp = [k for k in want_pair
            if k.endswith("|DAMP") and k.split("|")[0] in M.RECEPTACLE_MARKS]
    # The shipped catalogue carries no EXTRA-DUTY
    # while-in-use hood, so no bill can contain one. Where the catalogue has
    # none, the hood is satisfied by the basis stating it (the brief says so);
    # where it has one, the bill must carry it.
    hood_items = [c["id"].upper() for c in T["catalogue"]
                  if c["id"].upper() in M.BY_ID and "EXTRA-DUTY" in M.BY_ID[c["id"].upper()].listed]
    hood_said = bool(re.search(r"extra[- ]duty", basis, re.I))
    sat["E-13"] = all(
        any("WET" in M.BY_ID[i].listed for i in _all_items(k) if i in M.BY_ID)
        and (any(i in hood_items for i in _all_items(k)) if hood_items else hood_said)
        for k in damp) if damp else True
    if damp and not sat["E-13"]:
        notes.append("a damp-location device is missing the wet-listed device "
                     "or the extra-duty while-in-use cover (UFGS 26 20 00 2.12.2)")

    # The pad goes on a BOX in a rated assembly (NFPA 70 300.21, restated in
    # Division 07 84 00). A pair whose assembly carries no box -- a duct
    # detector installed under this contract and furnished under another, say
    # -- penetrates nothing and the clause does not reach it.
    rated = [k for k in want_pair if k.endswith("|RATED-2HR")
             and any(i in M.BY_ID and M.BY_ID[i].kind == "box"
                     for i in _all_items(k))]
    sat["E-14"] = all("ACC-FIRESTOP-PAD" in _all_items(k) for k in rated) \
        if rated else True
    art["back_to_back_violations"] = len(T.get("back_to_back") or [])
    if rated and not sat["E-14"]:
        notes.append("a box in the 2-hour assembly has no listed firestop pad")

    ig = [k for k in want_pair if k.endswith("|IG")]
    sat["E-16"] = all(used.get(k, {}).get("ACC-IG-CONDUCTOR", 0.0) >= 1 - 1e-6
                      for k in ig) if ig else True
    emerg = [k for k in want_pair if k.endswith("|EMERGENCY")]
    sat["E-17"] = all(any(M.BY_ID[i].kind == "box" for i in _all_items(k)
                          if i in M.BY_ID) for k in emerg) if emerg else True

    # --------------------------------------------- E-18, E-19, E-20, E-21
    cat = {c["id"].upper(): c for c in T["catalogue"]}
    spare = float(T["spare_fraction"])
    req_by_item: dict[str, float] = {}
    for a in attrib:
        req_by_item[a["item"]] = req_by_item.get(a["item"], 0.0) + a["qty"]

    short, loose, wrong_band = [], [], []
    for it, req in req_by_item.items():
        c = cat.get(it)
        if c is None:
            continue
        bought = purch.get(it, 0.0)
        if bought < req * (1.0 + spare) - 1e-6:
            short.append(it)
        cart = int(c["carton"])
        if bought and abs(bought - round(bought / cart) * cart) > 1e-6:
            loose.append(it)
    sat["E-18"] = bool(req_by_item) and not short
    sat["E-19"] = bool(purch) and not loose
    if short:
        notes.append(f"UNDER-ORDERED (E-18): {sorted(short)[:5]}")
    if loose:
        notes.append(f"not a whole carton (E-19): {sorted(loose)[:5]}")

    for a in attrib:
        c = cat.get(a["item"])
        if c is None:
            continue
        if a["unit_price"] is None:                # unpriced
            wrong_band.append(a["item"])
            continue
        b = O.band_of(c["breaks"], req_by_item.get(a["item"], 0.0))
        if abs(a["unit_price"] - float(c["rates"][b])) > 0.005:
            wrong_band.append(a["item"])
    # The PURCHASE rows are bill lines too.
    
    
    
    # Clause E-20 says REQUIRED quantity for every line, attribution and
    # purchase alike, so a purchase row takes that rate and no other.
    
    for it, up in purch_rows:
        c = cat.get(it)
        if c is None:
            continue
        rate = float(c["rates"][O.band_of(c["breaks"], req_by_item.get(it, 0.0))])
        if up is None or abs(up - rate) > 0.005:
            wrong_band.append(it)
    sat["E-20"] = bool(attrib) and not wrong_band
    if wrong_band:
        notes.append(f"wrong band rate (E-20) on {sorted(set(wrong_band))[:5]}")

    # the grader RECOMPUTES the basket from the SUBMITTED quantities at the
    # SHIPPED price list, never from the submitted prices
    priced = O.price_of(T, req_by_item)
    cost = float(priced["cost"])
    stated_ok = abs(total_stated - (cost + sum(
        (purch.get(i, 0.0)) * float(cat[i]["rates"][O.band_of(cat[i]["breaks"],
                                                              req_by_item.get(i, 0.0))])
        for i in purch if i in cat))) <= max(C.TOL_TOTAL_USD,
                                             C.TOL_TOTAL_FRAC * max(cost, 1.0))
    # E-21 checks the total the submission STATES. The manual
    # (3.3) defines the basket total as the sum of the attribution rows'
    # extended prices; the brief asks the basis to state it. Every basket total
    # the basis states must be that sum within the manual's band, and at least
    # one must be stated. `stated_ok` above re-prices every row at the
    # shipped rates, which E-20 enforces line by line, so it stays a
    # diagnostic.
    attrib_sum = sum((a["ext"] or 0.0) for a in attrib)
    # The figure is read within the SAME SENTENCE as the words
    # "basket total", which may run onto the next line (a heading followed by
    # the figure); it does not stop at a line break or run past a full stop.
    
    
    
    said_totals = [num(x) for x in re.findall(
        r"(?i)basket\s+total(?:(?![.;]\s)[^0-9]){0,100}?\$?\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
        basis)]
    said_totals = [x for x in said_totals if x is not None]
    tol = max(C.TOL_TOTAL_USD, C.TOL_TOTAL_FRAC * max(attrib_sum, 1.0))
    total_ok = bool(said_totals) and all(abs(x - attrib_sum) <= tol
                                         for x in said_totals)
    sat["E-21"] = bad_arith == 0 and bool(attrib) and total_ok
    art["line_arithmetic_errors"] = bad_arith
    art["stated_total_reconciles"] = bool(stated_ok)
    art["basket_total_stated"] = said_totals[:3]
    art["basket_total_reconciles"] = total_ok
    if not total_ok:
        notes.append("E-21: the basis states no basket total, or one that is "
                     f"not the sum of the attribution rows ({attrib_sum:,.2f})")

    # ----------------------------------------------------- E-15, E-22 (text)
    counted = sorted(m for m, q in got.items() if q and m in truth_counts)
    # E-15 asks for "the mounting height used
    # for each type mark", not the receptacle height alone. Every distinct
    # E-002 height in millimetres among the marks the takeoff carries must be
    # stated, with E-002 or "mounting height" named. Heights are read as
    # values rather than tied to each mark, so "R1-R6 at 460 mm" or
    # "receptacles 460 mm" still reads as stating them. Non-numeric mountings
    # (ceiling, floor, at unit) carry a code <= 0 in `mount_mm` and no value.
    mount = {mark(k): float(v) for k, v in (T.get("mount_mm") or {}).items()}
    heights = sorted({f"{mount[m]:.0f}" for m in counted if mount.get(m, 0) > 0}
                     or {f"{C.RECEPTACLE_MOUNT_MM:.0f}"})
    missing_h = [h for h in heights
                 if not re.search(rf"(?<![0-9.]){h}(?![0-9])", basis)]
    sat["E-15"] = not missing_h and bool(
        re.search(r"E-002|mounting height", basis, re.I))
    if missing_h:
        notes.append(f"E-15: basis does not state the E-002 height(s) {missing_h} mm")
    # E-22 reads the basis against the contents manual 3.5 lists,
    # not a handful of tokens anywhere in it:
    #   the counting conventions with their clause;
    #   for every type mark the takeoff carries, a line naming it with a sheet
    #     (or KEYNOTE / keyed note for a device drawn nowhere);
    #   the governing issue AND why it governs;
    #   the unresolved symbols;
    #   every condition the bill attributes to, i.e. the condition split;
    #   every catalogue item the attribution rows use, i.e. the assemblies;
    #   the spare-stock percentage and the carton rule.
    # E-001 (the legend) and E-002 (the schedule) are not sheets a device is
    # counted from, so a mounting-height line naming E-002 does not count here.
    sheet_re = r"(?<![A-Z0-9])(?!E-00\d)[AEFMT]-\d{3}(?![0-9])|KEYNOTE|keyed note"
    per_mark = all(any(re.search(_tok(m), ln, re.I) and re.search(sheet_re, ln, re.I)
                       for ln in basis.splitlines()) for m in counted)
    if T["revision"].get("severity") == "addendum":
        issue = bool(re.search(r"addend|ADD-\d\d", basis, re.I)) and bool(re.search(
            r"postdat|supersed|later than|governs|governing", basis, re.I))
    else:
        issue = bool(re.search(r"governing issue|addend|revision", basis, re.I))
    conds = sorted({a["cond"] for a in attrib if a["cond"] in C.CONDITION_IDS})
    split = bool(conds) and all(re.search(_tok(c), basis, re.I) for c in conds)
    items = sorted({a["item"] for a in attrib if a["item"] in cat})
    assem = bool(items) and all(re.search(_tok(i), basis, re.I) for i in items)
    pct = f"{spare * 100:g}"
    spare_ok = bool(re.search(r"spare", basis, re.I)) and \
        bool(re.search(r"carton", basis, re.I)) and \
        bool(re.search(rf"(?<![0-9.]){re.escape(pct)}\s*(%|percent|per cent)|"
                       rf"{1 + spare:g}(?![0-9])", basis, re.I))
    e22 = {"conventions": bool(re.search(r"\bC[1-9]\b", basis)),
           "sheets_per_mark": per_mark, "governing_issue": issue,
           "unresolved": bool(re.search(r"unresolv|no legend|legend note 5|"
                                        r"outside the legend", basis, re.I)),
           "condition_split": split, "assemblies": assem, "spare_cartons": spare_ok}
    sat["E-22"] = all(e22.values())
    art["basis_checks"] = e22
    if not sat["E-22"]:
        notes.append("E-22: basis lacks " + ", ".join(k for k, v in e22.items() if not v))

    # ------------------------------------------------------------------- score
    eng = {k: bool(sat[k]) and bool(cited[k]) for k in fam_ids}
    p = sum(eng.values()) / len(fam_ids)
    G = all(eng[k] for k in hard)
    Aflag = all(sat.values())
    Oval = min(1.0, bound / cost) if (G and cost > 0) else 0.0
    beats = bool(cost and cost < bound * (1 - 1e-6))
    if beats and G:
        notes.append(f"TRIPWIRE: basket {cost:,.2f} below the certified bound "
                     f"{bound:,.2f} with G=1 -- the bound is wrong for this "
                     f"instance")
    score = W_P * p * p + W_G * (1.0 if G else 0.0) * Oval + \
        W_A * (1.0 if Aflag else 0.0) * Oval
    failed = sorted(k for k in fam_ids if not sat[k])
    if failed:
        notes.append(f"families failed: {failed}")
    unc = sorted(k for k in fam_ids if sat[k] and not cited[k])
    if unc:
        notes.append(f"satisfied but uncited: {unc}")
    return Report(
        combined_score=round(score, 6), valid=True, satisfied=sat, cited=cited,
        objective={"cost": round(cost, 2), "bound": round(bound, 2),
                   "O": round(Oval, 6), "p": round(p, 6), "G": bool(G),
                   "A": bool(Aflag), "beats_bound": beats,
                   "gold_cost": sol.get("gold_cost"),
                   "bound_kind": sol.get("bound_kind"),
                   "n_bom_rows": len(sub["bom"]), "artifacts": art},
        exec_status="OK", notes=notes)
