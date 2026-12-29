"""The submission: how the gold writes it, and how any candidate is read back.

``parse`` NEVER RAISES. Every failure is a recorded problem and an empty
default, because a grader that raises at 3 am is a grader that scored nothing.
Paths are flattened to basenames and matched case-insensitively, a zip inside
the zip is opened, and a BOM or a CRLF is not an error.

**The one schema decision worth stating up front**, because it is the reason
E-12 and E-18 are both decidable at all. `bom.csv` carries TWO kinds of row and
the `for_type_mark` column says which:

* an **attribution** row -- `for_type_mark` is a real type mark and `condition`
  is a real condition. Its `quantity` is the quantity that pair REQUIRES:
  the pair's device count times the item's multiplicity in the assembly. The
  grader divides by the pair's count to recover the assembly, which is the
  whole of E-12/E-13/E-14, and sums these rows to get the BASKET COST that the
  bid carries and the objective scores.
* a **purchase** row -- `for_type_mark` is `(PURCHASE)` and there is one per
  catalogue item. Its `quantity` is what the job BUYS: the required quantity
  plus the owner's spare stock, rounded up to the whole carton. E-18, E-19 and
  E-20 read these.

Without the split, "the assembly used for this pair" and "the quantity bought
of this item" are the same number and neither is recoverable. The criteria manual
states it so the solver is told.
"""
from __future__ import annotations

import csv
import io
import zipfile
from typing import Any

from . import criteria as C
from . import materials as M
from . import optimum as O

TAKEOFF_COLS = ("type_mark", "description", "quantity")
LOCATION_COLS = ("sheet", "type_mark", "grid_bay", "condition", "count")
BOM_COLS = ("line_item", "description", "for_type_mark", "condition",
            "quantity", "unit", "unit_price", "extended_price")
REGISTER_COLS = ("family", "document", "clause", "value", "how_satisfied")

#: the `for_type_mark` value that marks a purchase row
PURCHASE = "(PURCHASE)"
STOCK = "(STOCK)"


# ------------------------------------------------------------------- the gold

def _csv(rows: list[dict], cols) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(cols), extrasaction="ignore",
                       lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue().encode("utf-8")


def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, b in files.items():
            z.writestr(name, b)
    return buf.getvalue()


def gold_tables(truth: dict) -> dict[str, list[dict]]:
    """The four tables, from the solved truth. Also the reference the grader
    compares a candidate against, so there is exactly one definition of what
    the right answer is."""
    sol = truth["solution"]
    counts = truth["counts"]
    desc = truth["descriptions"]

    takeoff = []
    for m in truth["legend_marks"]:
        takeoff.append({"type_mark": m, "description": desc.get(m, ""),
                        "quantity": int(counts.get(m, 0))})

    locations = [{"sheet": s, "type_mark": m, "grid_bay": b,
                  "condition": c, "count": int(n)}
                 for s, m, b, c, n in truth["by_bay"]]

    cat = {c["id"]: c for c in truth["catalogue"]}
    lines = sol["lines"]
    bom: list[dict] = []
    for p in truth["pairs"]:
        a = p["assemblies"][int(sol["choice"][M.key(p["mark"], p["condition"])])]
        for it in sorted(a):
            q = p["count"] * a[it]
            rate = float(lines[it]["rate"])
            bom.append({"line_item": it, "description": cat[it]["desc"],
                        "for_type_mark": p["mark"], "condition": p["condition"],
                        "quantity": int(q), "unit": "EA",
                        "unit_price": f"{rate:.2f}",
                        "extended_price": f"{q * rate:.2f}"})
    for it in sorted(lines):
        v = lines[it]
        rate = float(v["rate"])
        bom.append({"line_item": it, "description": cat[it]["desc"],
                    "for_type_mark": PURCHASE, "condition": STOCK,
                    "quantity": int(v["purchased"]), "unit": "EA",
                    "unit_price": f"{rate:.2f}",
                    "extended_price": f"{v['purchased'] * rate:.2f}"})
    return {"takeoff": takeoff, "locations": locations, "bom": bom}


_DOC = {
    "E-01": "criteria/takeoff_criteria_manual.md",
    "E-02": "drawings/E-001_symbol_legend_and_general_notes.png",
    "E-03": "drawings/E-001_symbol_legend_and_general_notes.png",
    "E-04": "drawings/E-001_symbol_legend_and_general_notes.png",
    "E-04b": "drawings/E-001_symbol_legend_and_general_notes.png",
    "E-05": "drawings/E-201_power_and_device_plan_1.png",
    "E-06": "standards/ufc_3_520_01_2025.pdf",
    "E-07": "addenda/ADD-02_addendum_two.md",
    "E-08": "drawings/E-231_enlarged_electrical_plans.png",
    "E-09": "criteria/takeoff_criteria_manual.md",
    "E-10": "criteria/takeoff_criteria_manual.md",
    "E-11": "drawings/A-102_partition_and_finish_plan.png",
    "E-12": "spec/26_05_33_raceways_and_boxes.md",
    "E-13": "spec/26_20_00_wiring_devices.md",
    "E-14": "standards/ufc_3_520_01_2025.pdf",
    "E-15": "drawings/E-002_device_and_mounting_schedule.md",
    "E-16": "spec/26_20_00_wiring_devices.md",
    "E-17": "spec/26_20_00_wiring_devices.md",
    "E-18": "project/OPR.md",
    "E-19": "product_data/price_list_2026Q2.md",
    "E-20": "product_data/price_list_2026Q2.md",
    "E-21": "criteria/takeoff_criteria_manual.md",
    "E-22": "criteria/takeoff_criteria_manual.md",
}


def register_rows(truth: dict, families) -> list[dict]:
    sol = truth["solution"]
    n_key = sum(1 for d in truth["devices"] if d["source"] == "keynote")
    n_enl = sum(1 for d in truth["devices"] if d["source"] == "enlarged")
    band = sol["lines"]
    vals = {
        "E-01": f"{len(truth['counts'])} marks counted exactly",
        "E-02": f"{len([m for m in truth['counts'] if truth['counts'][m]])} "
                f"marks with instances, all in the takeoff",
        "E-03": f"unused legend marks {truth['unused_marks']} carried at 0",
        "E-04": f"{len(truth['unresolved'])} unresolved symbol(s), no quantity",
        "E-04b": "unresolved symbols named in basis.md with sheet and bay",
        "E-05": f"{truth['sheet_info'].get('in_band', 0)} devices in the "
                f"overlap band, counted once",
        "E-06": f"keyed notes {truth['keynotes_fired']} provide {n_key} devices",
        "E-07": f"governing issue: {truth['revision']['severity']}",
        "E-08": f"{n_enl} devices counted from E-231",
        "E-09": f"{len(truth['by_sheet'])} (sheet, mark) totals",
        "E-10": "locations.csv and bom.csv condition censuses agree",
        "E-11": f"{len(truth['pairs'])} (mark, condition) pairs from A-102 + E-002",
        "E-12": "every assembly drawn from the permitted set",
        "E-13": "damp devices: wet-listed GFCI device and extra-duty "
                "while-in-use cover",
        "E-14": f"firestop pad on every rated-assembly box; "
                f"{C.BACK_TO_BACK_MM:.0f} mm back-to-back separation held",
        "E-15": f"{C.RECEPTACLE_MOUNT_MM:.0f} mm AFF to centre of device",
        "E-16": "one insulated equipment grounding conductor per IG device",
        "E-17": "emergency-branch devices take a separate box",
        "E-18": f"purchase >= required + {truth['spare_fraction'] * 100:.0f} % spare",
        "E-19": "every purchase a whole number of cartons",
        "E-20": f"band rate applied on {len(band)} items",
        "E-21": f"basket ${sol['gold_cost']:,.2f}",
        "E-22": "counting conventions C1-C9 stated with their clause",
    }
    how = {
        "E-06": "censused the column grid on A-101 and the units on M-101",
        "E-07": "compared ADD-02's date against each sheet's revision block",
        "E-11": "intersected A-102's hatching with E-002's mounting column",
        "E-12": "intersected the catalogue's listing with the specification",
    }
    return [{"family": f.id, "document": _DOC.get(f.id, "criteria/takeoff_criteria_manual.md"),
             "clause": f.id, "value": vals.get(f.id, "complied"),
             "how_satisfied": how.get(f.id, "see basis.md")}
            for f in families]


def basis_md(truth: dict, families) -> str:
    sol = truth["solution"]
    sc = truth["scene"]
    rev = truth["revision"]
    n_key = sum(1 for d in truth["devices"] if d["source"] == "keynote")
    n_enl = sum(1 for d in truth["devices"] if d["source"] == "enlarged")
    sheets = sorted({d["sheet"] for d in truth["devices"] if d["sheet"]})

    L = [
        "# Basis of estimate — device takeoff and priced bill of materials", "",
        "## 1. Counting conventions applied", "",
        "| clause | convention | source |", "|---|---|---|",
    ]
    for cv in C.CONVENTIONS:
        L.append(f"| {cv.id} | {cv.text} | {cv.source} |")
    L += [
        "", "Every device is counted ONCE wherever it is shown (C1). The symbol "
        "legend on E-001 is the only definition of a symbol (C2); the device "
        "plans carry no labels and no quantities are scheduled anywhere in the "
        "set.", "",
        "## 2. Which sheets each type mark was counted from", "",
        "| type mark | description | quantity | counted from |",
        "|---|---|---|---|",
    ]
    per_sheet: dict[str, set] = {}
    for k in truth["by_sheet"]:
        s, m = k.split("|", 1)
        per_sheet.setdefault(m, set()).add(s)
    for m in truth["legend_marks"]:
        n = truth["counts"].get(m, 0)
        src = ", ".join(sorted(per_sheet.get(m, set()))) or "no instance in the set"
        L.append(f"| {m} | {truth['descriptions'].get(m, '')} | {n} | {src} |")
    L += [
        "", f"`KEYNOTE` in the column above means the devices exist only as a "
        f"KEYED NOTE and are drawn nowhere: {n_key} devices on this project are "
        f"required by notes {truth['keynotes_fired']} and their census is a "
        f"geometric count off another sheet — the structural column grid "
        f"dimensioned on A-101 ({sc['n_columns']} columns), the cooling units "
        f"on M-101 ({sc['n_crahs']} units) and the power units on E-101 "
        f"({sc['n_pdus']} units)"
        + (f", and for keyed note 4 on E-211 the exit doors in A-102's door "
           f"schedule (EGRESS = YES: "
           f"{sum(1 for d in truth['devices'] if d['source'] == 'keynote' and d.get('note') == 4)} "
           f"doors; a door marked NO is not an exit)"
           if any(d.get('note') == 4 for d in truth['devices']) else "")
        + ". Convention C5: keyed notes are part of the drawing.", "",
        f"{n_enl} devices appear only on the enlarged plans of E-231; their "
        f"areas are cross-referenced and drawn without devices on the parent "
        f"plans (C7).", "",
        f"{truth['sheet_info'].get('in_band', 0)} devices lie in the overlap "
        f"band either side of the match line and are drawn on two sheets. Each "
        f"is counted once, on the sheet that schedules it; the adjacent sheet "
        f"shows it for reference only (C1).", "",
        "## 3. The governing issue", "",
    ]
    if rev.get("severity") == "addendum":
        L.append(
            f"ADDENDUM 02 postdates the revision block on every device plan, so "
            f"it governs for what it describes and the sheets govern for "
            f"everything else (C6). It DELETES {len(rev['deleted'])} receptacles "
            f"and ADDS {len(rev['added'])}; both are reflected in the counts "
            f"above. Taking the set as issued would be wrong in two directions "
            f"at once.")
    elif rev.get("severity") == "cloud":
        L.append(
            f"The device plans carry a revision cloud at revision 2 around grid "
            f"bay {rev['cloud']['bay'] if rev.get('cloud') else '-'}. The cloud "
            f"is AT THE SHEET'S OWN ISSUE: the work inside it is already correct "
            f"as drawn and it changes no quantity. No addendum has been issued.")
    else:
        L.append("The set is at its original issue. No addendum has been issued "
                 "and no revision cloud appears on any sheet.")

    L += ["", "## 4. Unresolved symbols", ""]
    if truth["unresolved"]:
        L += ["The following symbol appears on a plan and is IN NO LEGEND ENTRY. "
              "Per E-001 legend note 5 (convention C3) it is not a scheduled "
              "device: NO QUANTITY IS CARRIED FOR IT and it is listed here as "
              "an unresolved item for the engineer's direction.", "",
              "| symbol | sheet | grid bay | tile |", "|---|---|---|---|"]
        for u in truth["unresolved"]:
            L.append(f"| a square with an inscribed diamond (mark "
                     f"{u['mark']}, not in the legend) | {u['sheet']} | "
                     f"{u['bay']} | {u['tile']} |")
        L += ["", "It resembles the floor box symbol R7 but is not it. Folding "
              "it into R7 would invent a quantity the drawings do not carry."]
    else:
        L.append("No symbol on any plan is outside the legend on E-001.")

    L += ["", "## 5. Legend entries with no instance", ""]
    if truth["unused_marks"]:
        L.append("The following legend entries have no instance on any plan and "
                 "carry a quantity of ZERO (E-001 legend note 4, convention C4): "
                 + ", ".join(truth["unused_marks"]) + ".")
    else:
        L.append("Every legend entry has at least one instance.")

    L += [
        "", "## 6. Condition split and where it came from", "",
        "A device's CONDITION is a property of its LOCATION, not of its mark "
        "(C8). Wall construction, fire rating and damp designation are read off "
        "A-102; the mounting and wiring method off E-002; and what each "
        "condition requires off the specification. One mark in two conditions "
        "is two different jobs and two different assemblies.", "",
        "| type mark | condition | count | how the condition was determined |",
        "|---|---|---|---|",
    ]
    how = {c.id: c.how_determined for c in C.CONDITIONS}
    for p in truth["pairs"]:
        L.append(f"| {p['mark']} | {p['condition']} | {p['count']} | "
                 f"{how.get(p['condition'], '')} |")

    L += [
        "", "## 7. The assembly chosen for each pair, and the clause that "
        "permits it", "",
        "| type mark | condition | assembly | permitted by |",
        "|---|---|---|---|",
    ]
    req = {c.id: c.requirement for c in C.CONDITIONS}
    src = {c.id: c.source for c in C.CONDITIONS}
    for p in truth["pairs"]:
        a = p["assemblies"][int(sol["choice"][M.key(p["mark"], p["condition"])])]
        items = " + ".join(f"{n} x {i}" if n > 1 else i for i, n in sorted(a.items()))
        L.append(f"| {p['mark']} | {p['condition']} | {items} | "
                 f"{src.get(p['condition'], 'Division 26 05 33')} |")
    L += [
        "", "Damp locations (E-13): a receptacle UL listed for wet locations "
        "with integral GFCI protection AND a gasketed, weather-resistant, "
        "EXTRA-DUTY rated while-in-use hood, per UFGS 26 20 00 2.12.2 as "
        "restated in Division 26 20 00. A while-in-use cover that is not "
        "extra-duty rated does not satisfy it.", "",
        f"Rated assemblies (E-14): every box in the 2-hour partition carries a "
        f"listed intumescent firestop pad, and no two outlet boxes are placed "
        f"back-to-back — boxes on opposite faces of the common wall hold "
        f"{C.BACK_TO_BACK_MM:.0f} mm (12 in) of separation, per UFC 3-520-01 "
        f"3-6.1.", "",
        f"Mounting heights (E-15) are E-002's: receptacles at "
        f"{C.RECEPTACLE_MOUNT_MM:.0f} mm above finished floor measured to the "
        f"CENTRE of the device, per UFGS 26 20 00 3.1.10. Every type mark "
        f"carried in the takeoff:", "",
        "| type mark | mounting height (E-002) |", "|---|---|",
    ]
    # E-15 is "the mounting height used for each type mark", so
    # the gold states each one rather than the receptacle height alone.
    _mnt = {0.0: "flush in the access floor", -1.0: "ceiling",
            -2.0: "in the access floor", -3.0: "at the unit, in the supply duct"}
    for m in truth["legend_marks"]:
        if not truth["counts"].get(m, 0):
            continue
        h = float((truth.get("mount_mm") or {}).get(m, 0.0))
        L.append(f"| {m} | {f'{h:.0f} mm AFF to centre' if h > 0 else _mnt.get(h, 'per E-002')} |")
    L += [
        "",
        "## 8. Spare stock, cartons and the price band", "",
        f"The owner requires {truth['spare_fraction'] * 100:.0f} % spare stock "
        f"and requires it rounded UP to the next whole carton (OPR). The "
        f"PURCHASE rows of `bom.csv` carry the quantity bought for each "
        f"catalogue item: the required quantity plus spare, rounded up to the "
        f"carton quantity printed on the price list. The rows attributed to a "
        f"type mark carry the quantity that pair REQUIRES, which is what the "
        f"basket is priced on.", "",
        f"The unit price on every line is the price list's rate for the band "
        f"that item's own quantity lands in (E-20). The band structure is per "
        f"line: the price list prints each item's own break quantities.", "",
        f"**Basket total: ${sol['gold_cost']:,.2f}**, the sum of the extended "
        f"prices of the rows attributed to a type mark.", "",
        "## 9. Units and conversions", "",
        "The drawings are in millimetres. Quantities in this submission are "
        "EACH — a count of devices and of catalogue items — and no length is "
        "reported. Prices are US dollars.", "",
    ]
    return "\n".join(L) + "\n"


def write_gold(instance, families):
    from taskgen.interface import Deliverable
    truth = instance.truth
    tabs = gold_tables(truth)
    files = {
        "takeoff.csv": _csv(tabs["takeoff"], TAKEOFF_COLS),
        "locations.csv": _csv(tabs["locations"], LOCATION_COLS),
        "bom.csv": _csv(tabs["bom"], BOM_COLS),
        "register.csv": _csv(register_rows(truth, families), REGISTER_COLS),
        "basis.md": basis_md(truth, families).encode("utf-8"),
    }
    # The writer places gold files at gold_response/<key>, and readers of the gold
    # look for gold_response/<basename of the deliverable>, so the key is the basename.
    
    
    
    return Deliverable({"submission.zip": _zip(files)})


# ------------------------------------------------------------------ the parser

def _read_csv(b: bytes) -> list[dict]:
    try:
        text = b.decode("utf-8-sig", errors="replace")
    except Exception:
        return []
    try:
        rows = list(csv.DictReader(io.StringIO(text)))
    except Exception:
        return []
    out = []
    for r in rows:
        d = {}
        for k, v in r.items():
            if k is None:
                continue
            d[str(k).strip().lower().replace(" ", "_")] = (
                v.strip() if isinstance(v, str) else v)
        out.append(d)
    return out


def num(s) -> float | None:
    try:
        return float(str(s).replace(",", "").replace("$", "").strip())
    except (TypeError, ValueError, AttributeError):
        return None


def mark(s) -> str:
    """Type marks are compared case-insensitively with whitespace stripped, so
    `r1`, `R1` and ` R1 ` are one mark. A different case on a type
    mark is a legitimate variant and must not fail E-01."""
    return str(s or "").strip().upper()


def parse(candidate) -> dict[str, Any]:
    files = dict(candidate.files)
    for name, b in list(files.items()):
        if name.lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(b)) as z:
                    for n in z.namelist():
                        if not n.endswith("/"):
                            files[n] = z.read(n)
            except (zipfile.BadZipFile, RuntimeError, OSError):
                pass
    by_base = {}
    for k, v in files.items():
        by_base[k.split("/")[-1].lower()] = v

    problems: list[str] = []

    def table(name: str) -> list[dict]:
        b = by_base.get(name)
        if b is None:
            problems.append(f"{name} missing from the submission")
            return []
        rows = _read_csv(b)
        if not rows:
            problems.append(f"{name} has no readable rows")
        return rows

    basis = by_base.get("basis.md", b"")
    try:
        basis_text = basis.decode("utf-8", errors="replace")
    except Exception:
        basis_text = ""
    if not basis_text.strip():
        problems.append("basis.md missing or empty")
    return {"takeoff": table("takeoff.csv"), "locations": table("locations.csv"),
            "bom": table("bom.csv"), "register": table("register.csv"),
            "basis": basis_text, "problems": problems}
