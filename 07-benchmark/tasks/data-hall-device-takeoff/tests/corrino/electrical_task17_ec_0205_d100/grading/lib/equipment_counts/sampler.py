"""``sample()`` -- the truth: every device, where it is, what condition it is
in, which sheet carries it, and what the specification permits for it.

The builder places every device by a rule, so it knows every count exactly.
What the estimator gets is the same facts unassembled: the glyphs on the plans,
the legend that decodes them, the keyed notes that state the rules nobody drew,
the partition plan that gives every device its condition, the catalogue that
says what each item is and the specification that says what each condition
needs. **Nothing is hidden. The privilege is the assembly** -- and in this
family the privileged thing is a CENSUS, which is the one kind of privileged
information whose absence is invisible.

Everything the GRADER needs is serialised into ``instance.truth`` as plain
JSON, so grading never imports ``dc_model``: the grading venv has no
``ifcopenshell``, and a grader that cannot run is a grader that scored nothing.
"""
from __future__ import annotations

import math
from typing import Any

from taskgen.interface import Instance

from . import criteria as C
from . import devices as DV
from . import materials as M
from . import scene as SC
from . import symbols as SY


# ------------------------------------------------------------- the placement

def _place_capped(sc: SC.Scene, dials: dict[str, Any]) -> tuple[list, dict]:
    """Place the devices, NARROWING THE RULES until the population fits the cap.

    The population is capped at `max_devices`. The cap is applied by making each
    rule's pitch coarser -- one receptacle every three bays instead of every two
    -- and never by deleting devices after the fact, because a device that is
    drawn and not counted (or counted and not drawn) is a corpus whose answer
    its own drawings do not determine, and this family's gate is exactness.
    """
    cap = int(dials.get("max_devices", 300))
    d = dict(dials)
    density = float(d.get("device_density", 0.5))
    tries = 0
    while True:
        d["device_density"] = density
        devs = DV.place(sc, d)
        if len(devs) <= cap or density <= 0.02 or tries >= 12:
            return devs, d
        density = max(0.02, density * 0.85)
        tries += 1


# ---------------------------------------------------------- the truth tables

def _bay_rows(sc: SC.Scene, devs) -> list[list]:
    out: dict[tuple, int] = {}
    for dv in DV.counted(devs):
        # C3: a symbol on a plan and not in the legend is NOT A SCHEDULED
        # DEVICE and carries no quantity ANYWHERE -- not in the takeoff, not in
        # the location matrix and not in the bill.
        
        
        
        if dv.mark == SY.UNLISTED_MARK:
            continue
        k = (dv.sheet or "KEYNOTE", dv.mark, sc.grid_bay(dv.x, dv.y), dv.condition)
        out[k] = out.get(k, 0) + 1
    return [[a, b, c, d, n] for (a, b, c, d), n in sorted(out.items())]


def _sheet_rows(devs) -> dict[str, int]:
    out: dict[str, int] = {}
    for dv in DV.counted(devs):
        if dv.mark == SY.UNLISTED_MARK:        # C3, as in `_bay_rows`
            continue
        k = f"{dv.sheet or 'KEYNOTE'}|{dv.mark}"
        out[k] = out.get(k, 0) + 1
    return out


def _miss_censuses(sc: SC.Scene, devs, info: dict, rev: dict) -> dict[str, dict[str, int]]:
    """For each planted difficulty, THE COUNT YOU GET IF YOU MISS IT.

    The grader reports whether a submitted value equals the miss value, which
    NAMES the mistake rather than only saying the number is wrong.
    """
    kept = DV.counted(devs)

    def census(rows) -> dict[str, int]:
        out: dict[str, int] = {}
        for dv in rows:
            out[dv.mark] = out.get(dv.mark, 0) + 1
        return out

    miss: dict[str, dict[str, int]] = {}
    # E-05: count both sheets in full, so every device in the overlap band twice
    dbl = list(kept) + [dv for dv in kept if dv.also_on]
    miss["double_overlap"] = census(dbl)
    # E-06: count only what is drawn -- no keyed-note device
    miss["no_keynotes"] = census([dv for dv in kept if dv.source != DV.KEYNOTE])
    # E-08: never open the enlarged plans
    miss["no_enlarged"] = census([dv for dv in kept if dv.source != DV.ENLARGED])
    # E-07: take the sheets AS ISSUED -- the addendum's deletions still in and
    #       its additions still out
    stale = [dv for dv in devs if dv.source != DV.ADDED]
    miss["stale_issue"] = census(stale)
    # the whole of the drawn-only mistake, which is three of them at once
    miss["drawn_only"] = census([dv for dv in kept
                                 if dv.source in (DV.DRAWN, DV.ADDED)])
    return miss


def _pairs(sc: SC.Scene, devs) -> list[dict]:
    """The (type mark, condition) pairs -- the unit of work throughout."""
    cnt = DV.by_pair(devs)
    out = []
    for (mark, cond), n in sorted(cnt.items()):
        if mark == SY.UNLISTED_MARK:
            continue                      # C3: carries no quantity anywhere
        alts = M.legal(mark, cond)
        if not alts:
            raise RuntimeError(
                f"no legal assembly for ({mark}, {cond}) -- the specification "
                f"does not recognise a pair the placement rules produced")
        out.append({"mark": mark, "condition": cond, "count": int(n),
                    "assemblies": alts})
    return out


def _scene_dict(sc: SC.Scene, dials: dict) -> dict:
    """Everything the corpus, the deriver and the grader need, as plain JSON."""
    return {
        "seed": sc.seed,
        # THE DIAL'S difficulty, not `program.knobs["difficulty"]`. `dcgen`
        # does not always echo the knob back, so `sc.difficulty` can come out 0.0
        # and `corpus` and `deriver` would then re-load a
        # DIFFERENT HALL from the one the devices were placed in.
        
        
        
        "difficulty": float(dials.get("hall_difficulty", sc.difficulty)),
        "program_difficulty": sc.difficulty,
        "min_x": sc.min_x, "min_y": sc.min_y, "max_x": sc.max_x, "max_y": sc.max_y,
        "width_mm": sc.width, "depth_mm": sc.depth,
        "tile_mm": sc.tile_mm, "raised_floor_mm": sc.raised_floor_mm,
        "clear_height_mm": sc.clear_height_mm,
        "column_grid_mm": sc.column_grid_mm, "column_size_mm": sc.column_size_mm,
        "cross_aisle_mm": list(sc.cross_aisle_y) if sc.cross_aisle_y else None,
        "n_racks": len(sc.racks), "n_crahs": len(sc.crahs),
        "n_pdus": len(sc.pdus), "n_columns": len(sc.columns),
        "n_rows": len(sc.rows),
        "walls": [{"tag": w.tag, "p0": list(w.p0), "p1": list(w.p1),
                   "construction": w.construction, "rated": bool(w.rated),
                   "length_mm": w.length} for w in sc.walls],
        "doors": [{"tag": d.tag, "x": d.x, "y": d.y, "width_mm": d.width,
                   "wall": d.wall, "egress": bool(d.egress)} for d in sc.doors],
        "rooms": [{"tag": r.tag, "name": r.name, "x0": r.x0, "y0": r.y0,
                   "x1": r.x1, "y1": r.y1, "damp": bool(r.damp)}
                  for r in sc.rooms],
        "damp_zones": [list(z) for z in sc.damp_zones],
        "crahs": [{"name": c["name"], "x": c["x"], "y": c["y"], "w": c["w"],
                   "d": c["d"], "placement": c.get("placement")} for c in sc.crahs],
        "pdus": [{"name": p["name"], "x": p["x"], "y": p["y"], "w": p["w"],
                  "d": p["d"]} for p in sc.pdus],
        "columns": [{"name": c["name"], "x": c["x"], "y": c["y"], "w": c["w"],
                     "d": c["d"]} for c in sc.columns],
    }


# ----------------------------------------------------------- back-to-back

def _resolve_back_to_back(sc: SC.Scene, devs) -> int:
    """Move a box off its opposite number before the sheets are drawn.

    UFC 3-520-01 3-6.1 (shipped) forbids outlet boxes back-to-back and requires
    300 mm of separation between boxes on opposite faces of a common wall. The
    placement rules do not know about each other, so they can put boxes within
    that distance across the rated partition -- a set that violates the code it is drawn to, which is not a
    set an estimator can price and not a corpus that can ask E-14 honestly.

    The device is slid ALONG the wall, never across it, so its condition (which
    is a property of which side of which wall it is on) does not change; and it
    is slid onto a point the placement rules would have accepted. If no such
    point exists within reach the device stays and `_back_to_back` records it,
    so the failure is visible in the audit report rather than silent.
    """
    moved = 0
    for _pass in range(6):
        bad = _back_to_back(sc, devs)
        if not bad:
            break
        by_pos = {(round(d.x, 1), round(d.y, 1)): d for d in devs}
        for mk, ax, ay, _mk2, _bx, _by in bad:
            d = by_pos.get((round(ax, 1), round(ay, 1)))
            if d is None:
                continue
            for step in (450.0, -450.0, 900.0, -900.0, 1350.0, -1350.0,
                              1800.0, -1800.0, 2400.0, -2400.0):
                ny = d.y + step
                if DV._ok(sc, d.x, ny, d.mark) and not any(
                        k is not d and abs(k.x - d.x) < 120.0
                        and abs(k.y - ny) < 120.0 and k.mark == d.mark
                        for k in devs):
                    d.y = ny
                    moved += 1
                    break
    return moved


def _back_to_back(sc: SC.Scene, devs) -> list[list]:
    """Pairs of boxes on opposite faces of a common wall closer than the
    published separation (E-14 / UFC 3-520-01 3-6.1).

    The builder checks it and the answer is always the empty list -- a device
    set that violates the code it is drawn to is not a set an estimator can
    price. It is recorded rather than asserted silently, so the audit report
    can show the number the check produced instead of the check's existence.
    """
    rated = [w for w in sc.walls if w.rated]
    if not rated:
        return []
    w = rated[0]
    near = [d for d in DV.counted(devs)
            if abs(d.x - w.p0[0]) < 1500.0 and w.p0[1] <= d.y <= w.p1[1]]
    bad = []
    for i, a in enumerate(near):
        for b in near[i + 1:]:
            opposite = (a.x - w.p0[0]) * (b.x - w.p0[0]) < 0
            if opposite and abs(a.y - b.y) < C.BACK_TO_BACK_MM:
                bad.append([a.mark, a.x, a.y, b.mark, b.x, b.y])
    return bad


# ------------------------------------------------------------------ sample

def sample(seed: int, dials: dict[str, Any]) -> Instance:
    hall_seed = int(dials.get("hall_seed", seed))
    diff = float(dials.get("hall_difficulty", 0.0))
    sc = SC.load(hall_seed, diff)

    devs, used = _place_capped(sc, dials)
    n_moved = _resolve_back_to_back(sc, devs)
    # A device's CONDITION is a property of its position, so a device that was
    # moved has a condition that was computed for where it used to be.
    # A manual station slid 450 mm
    # off its opposite number can leave a rated partition for a
    # masonry wall. Recompute after every move, not before.
    for d in devs:
        d.condition = DV._cond(sc, d.x, d.y, d.mark)
    info = DV.assign_sheets(sc, devs, used)
    rev = DV.apply_revision(sc, devs, used)
    fired = list(getattr(DV.place, "last_keynotes_fired", ()) or ())

    n_pairs = int(used.get("lookalike_pairs", 3))
    in_play = list(SY.marks_in_play(n_pairs))
    legend_marks = in_play + [m for m in SY.LEGEND_ONLY if m not in in_play]
    if bool(used.get("scope_split", False)) and "D1" not in legend_marks:
        legend_marks.append("D1")
    legend_marks = [m for m in SY.GLYPHS if m in set(legend_marks)]

    census = DV.census(devs)
    unused = [m for m in legend_marks if census.get(m, 0) == 0]
    unresolved = [{"mark": d.mark, "sheet": d.sheet,
                   "bay": sc.grid_bay(d.x, d.y),
                   "tile": sc.tile_label(d.x, d.y)}
                  for d in DV.counted(devs) if d.mark == SY.UNLISTED_MARK]

    # every mark that carries a quantity: the census minus the unresolved glyph
    truth_counts = {m: n for m, n in census.items() if m != SY.UNLISTED_MARK}
    pairs = _pairs(sc, devs)

    pressure = float(used.get("price_break_pressure", 0.5))
    items = sorted({i for p in pairs for a in p["assemblies"] for i in a})
    breaks = _price_breaks(items, pairs, pressure)
    catalogue = [{"id": i, "desc": M.BY_ID[i].desc, "mfr": M.BY_ID[i].mfr,
                  "part": M.BY_ID[i].part, "kind": M.BY_ID[i].kind,
                  "listed": list(M.BY_ID[i].listed),
                  "pack": M.BY_ID[i].pack,
                  "carton": M.carton(i),
                  "breaks": list(breaks[i]),
                  "rates": list(M.band_rates(i, pressure)),
                  "ours": bool(M.BY_ID[i].ours)}
                 for i in items]

    truth: dict[str, Any] = {
        "id": f"ec_{hall_seed:04d}",
        "seed": hall_seed,
        "dials": used,
        "scene": _scene_dict(sc, used),
        "sheet_info": {k: (list(v) if isinstance(v, tuple) else v)
                       for k, v in info.items()},
        "revision": rev,
        "keynotes_fired": fired,
        "keynote_marks": {str(n): m for n, m in DV.KEYNOTE_MARKS},
        "legend_marks": legend_marks,
        "unused_marks": unused,
        "unresolved": unresolved,
        "unlisted_mark": SY.UNLISTED_MARK,
        "devices": [{"mark": d.mark, "x": round(d.x, 1), "y": round(d.y, 1),
                     "z": d.z, "condition": d.condition, "source": d.source,
                     "sheet": d.sheet, "also_on": d.also_on, "room": d.room,
                     "note": d.note, "bay": sc.grid_bay(d.x, d.y),
                     "tile": sc.tile_label(d.x, d.y)} for d in devs],
        "counts": truth_counts,
        "pairs": pairs,
        "by_sheet": _sheet_rows(devs),
        "by_bay": _bay_rows(sc, devs),
        "miss": _miss_censuses(sc, devs, info, rev),
        "descriptions": {m: SY.GLYPHS[m].description for m in SY.GLYPHS},
        "mount_mm": {m: DV.MOUNT_MM.get(m, C.RECEPTACLE_MOUNT_MM)
                     for m in legend_marks},
        "catalogue": catalogue,
        "price_bands": list(C.PRICE_BANDS),
        "price_pressure": pressure,
        "spare_fraction": float(used.get("spare_stock_pct", 5.0)) / 100.0,
        "back_to_back": _back_to_back(sc, devs),
        "n_devices": len(DV.counted(devs)),
    }

    notes = [
        f"{len(DV.counted(devs))} devices, {len(truth_counts)} marks, "
        f"{len(pairs)} (mark, condition) pairs",
        f"keyed notes fired: {fired or 'none'}; "
        f"{sum(1 for d in devs if d.source == DV.KEYNOTE)} devices exist only as a note",
        f"{info['in_band']} devices in the overlap band; "
        f"{sum(1 for d in devs if d.source == DV.ENLARGED)} on enlarged plans",
        f"unused legend marks: {unused}; unresolved glyphs: {len(unresolved)}",
    ]
    if used["device_density"] != dials.get("device_density", 0.5):
        notes.append(f"device_density narrowed "
                     f"{dials.get('device_density')} -> "
                     f"{used['device_density']:.3f} to hold max_devices="
                     f"{dials.get('max_devices')}")
    return Instance(id=truth["id"], seed=hall_seed, dials=used, truth=truth,
                    world_spec={"hall_seed": hall_seed, "hall_difficulty": diff},
                    notes=notes)


# ------------------------------------------------------- the price breaks

def _corner_choice(pairs) -> list[dict[str, int]]:
    """Each pair's own cheapest legal assembly at the 1-band rate, ignoring
    everybody else -- the corner optimum the coupling exists to beat."""
    out = []
    for p in pairs:
        best, bv = None, None
        for a in p["assemblies"]:
            v = sum(M.band_rates(i, 0.5)[0] * n for i, n in a.items())
            if bv is None or v < bv:
                best, bv = a, v
        out.append(best or {})
    return out


def _reachable(base: float, increments, cap: int = 4000) -> list[int]:
    """Every quantity of one item an INTEGRAL answer can reach, as a sorted
    list: the corner quantity, plus every subset sum of the increments one
    pair-switch at a time can add. Small by construction -- 14 to 30 pairs and
    most increments repeat -- and the DP is bounded so a pathological instance
    cannot hang the build."""
    reach = {int(round(base))}
    for d in sorted(int(x) for x in increments if x > 0):
        nxt = {v + d for v in reach if v + d <= cap}
        reach |= nxt
        if len(reach) > cap:
            break
    return sorted(reach)


def _price_breaks(items, pairs, pressure: float) -> dict[str, tuple[int, int, int]]:
    """Each item's own quantity breaks, in units.

    **A real distributor's schedule breaks per LINE, not on one ladder shared
    by a 4 inch box and a horn-strobe** -- "1-24 / 25-99 / 100 and over" on one
    line and "1-9 / 10-49 / 50 and over" on the next is what the sheet says.
    So the breaks are per item, and WHERE the deep break sits is the mechanism
    `price_break_pressure` acts through.

    **Two placements fail, and each produces a perfectly plausible price list
    that makes the objective measure nothing.**

    *First:* a break placed just above the corner quantity of the item the
    corner optimum already buys. The gap is zero, because
    the quantities an integral answer can reach are a DISCRETE SET -- switching
    one pair moves an item by `count[p]` units at a time -- and a break the set
    never lands on is simply never earned by anybody.

    *Second:* the same break placed inside a gap of that set, still on the item
    the corner already buys. The gap is again zero, for a sharper reason: **no
    pair-switch can ADD to an item every corner assembly already contains.**
    Those items' increments are all negative. A break can only be a decision on
    an item some pair could switch TO.

    So the deep break goes on the item a switch can REACH, at the first value
    strictly above a reachable quantity and strictly below the next one. An
    integral answer must then either stay under the break and pay the shallow
    rate, or buy a whole pair's worth of the alternate to clear it; a
    fractional one buys the sliver that lands exactly on it. That difference is
    B2's gap, and it is the only gap this family has.
    """
    corner = _corner_choice(pairs)
    nat: dict[str, float] = {i: 0.0 for i in items}
    for p, a in zip(pairs, corner):
        for it, mult in a.items():
            nat[it] = nat.get(it, 0.0) + p["count"] * mult

    #: every increase in an item's quantity that ONE pair-switch can produce
    inc: dict[str, list[int]] = {i: [] for i in items}
    for it in items:
        for p, a in zip(pairs, corner):
            cur = a.get(it, 0)
            best = 0
            for alt in p["assemblies"]:
                d = (alt.get(it, 0) - cur) * p["count"]
                if d > best:
                    best = d
            if best:
                inc[it].append(int(best))

    # Rank the candidates by how much money a consolidation onto them could
    # move: the units a switch could add, times the item's own rate. An item
    # nobody can switch to, or one worth pennies, is not a decision.
    def weight(i: str) -> float:
        return sum(inc[i]) * M.band_rates(i, pressure)[2]

    cands = sorted((i for i in items if sum(inc[i]) >= 2),
                   key=lambda i: -weight(i))
    k = max(1, int(round(max(0.0, min(1.0, pressure)) * len(cands)))) if cands else 0
    tuned = set(cands[:k])

    out: dict[str, tuple[int, int, int]] = {}
    for i in items:
        c = max(1, int(M.carton(i)))
        q = float(nat.get(i, 0.0))
        if i in tuned:
            reach = _reachable(q, inc[i])
            t2 = _gap_break(reach)
            t1 = _ladder(0.5 * max(t2 / 3.0, 2.0)) if t2 > 6 else 2
            if t1 >= t2:
                t1 = max(2, t2 - 1)
        elif q < 2:
            t1, t2 = _ladder(5 * c), _ladder(20 * c)
        else:
            t1 = _ladder(0.5 * q)
            t2 = _ladder(4.0 * q, strict=t1)
        t1 = max(2, int(t1))
        t2 = max(t1 + 1, int(t2))
        out[i] = (1, t1, t2)
    return out


def _gap_break(reach: list[int]) -> int:
    """A quantity strictly between two consecutive REACHABLE quantities, taken
    at the first gap wide enough to hold one and as far up the ladder as the
    reachable set allows -- the deeper the break, the more units earn the rate
    and the more the decision is worth making at all."""
    gaps = [(a, b) for a, b in zip(reach, reach[1:]) if b - a >= 2]
    if not gaps:
        return max(2, (reach[-1] if reach else 2) + 1)
    a, b = gaps[len(gaps) // 2]
    return int(a + 1)


#: The quantities a real price list actually breaks at, used for the lines that
#: carry no decision so they look like a price list rather than arithmetic.
BREAK_LADDER = (2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 24, 25, 30, 36, 40, 48, 50,
                60, 72, 75, 100, 120, 125, 144, 150, 200, 250, 300, 400, 500,
                750, 1000)


def _ladder(v: float, strict: float | None = None) -> int:
    lo = max(2.0, float(v))
    for x in BREAK_LADDER:
        if x >= lo - 1e-9 and (strict is None or x > strict + 1e-9):
            return x
    return int(BREAK_LADDER[-1])
