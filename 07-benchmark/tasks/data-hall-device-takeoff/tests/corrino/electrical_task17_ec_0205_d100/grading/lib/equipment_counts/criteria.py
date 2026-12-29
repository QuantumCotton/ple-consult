"""The clauses, the counting conventions, the condition vocabulary and the
assembly rules -- with provenance, in ONE module.

The criteria manual in the corpus is GENERATED from this list and the grader
checks against the same list, so the family cannot ask for one thing and grade
another.

Provenance is one of four and `__main__` prints the census:

``shipped``   restated from a document that ships whole under
              ``world_files/standards/``.
``project``   a fact on a generated project document: a drawing, the OPR, the
              price list. Real in the sense a real job's schedule is real.
``cited``     the number is ours; the source is copyrighted and is named by
              article and never reproduced. Two clauses only.
``ours``      ours, and a statement about our own method rather than a claim
              about the world.

**No clause in this family asserts a physical or regulatory rule with no
source**.
"""
from __future__ import annotations

from dataclasses import dataclass

# ---------------------------------------------------------------- the numbers

#: UFC 3-520-01 (shipped) 3-6.1, verbatim: "Outlet boxes must not be placed
#: back-to-back.  Provide a minimum of 12 inch (300 mm) of separation between
#: outlet boxes located on opposite sides on common walls."
BACK_TO_BACK_MM = 300.0

#: UFGS 26 20 00 (shipped) 3.1.10: "Mount receptacles[ and telecommunications
#: outlets] 460 mm 18 inches above finished floor", and "Measure mounting
#: heights of wiring devices and outlets ... to center of device or outlet."
RECEPTACLE_MOUNT_MM = 460.0

#: UFGS 28 31 76 (shipped) 3.2.3: manual stations "no farther than [1.5] m
#: [5] feet from the exit door they serve, measured horizontally", mounted at
#: "[1067][1117] mm" to the operating handle.
MANUAL_STATION_MM = 1067.0
MANUAL_STATION_REACH_MM = 1500.0

#: UFGS 28 31 76 (shipped) 3.2.5: "[In raised floor spaces, install the smoke
#: detectors to protect[ 21 square meters 225 square feet per detector]]".
UF_DETECTOR_AREA_M2 = 21.0

#: UFGS 28 31 76 (shipped) 3.2.5: detectors are located "on a 100 mm 4-inch
#: mounting box". This is why a detector assembly is not just a detector.
DETECTOR_BOX_MM = 100.0

#: UFC 3-520-01 (shipped) 3-6.1.2 a and m: "Mechanical equipment: Provide
#: receptacle within 25 ft (7.6 m) of mechanical equipment"; "All other rooms:
#: One for every 25 ft (7.6 m) of wall space at the floor line."
WALL_PITCH_MM = 7600.0

#: The owner's spare stock, as a fraction of the required quantity, and the
#: rounding rule. PROJECT: `project/OPR.md`. Not a code figure and not claimed
#: to be one.
SPARE_FRACTION = 0.05

#: The price list's quantity bands, as the LOWER BOUND of each band in units.
#: PROJECT: `product_data/price_list_2026Q2.md`.
PRICE_BANDS = (1, 25, 100)

#: The money the submission STATES is checked within the greater of these two.
#: This is cent-rounding on 40-150 BOM lines and nothing else.
TOL_TOTAL_USD = 1.00
TOL_TOTAL_FRAC = 0.001

#: Counts have NO tolerance. Named so the manual can say so in one place and
#: the grader can assert it in another.
TOL_COUNT = 0


# ------------------------------------------------- the counting conventions

@dataclass(frozen=True)
class Convention:
    id: str
    text: str
    source: str


CONVENTIONS: list[Convention] = [
    Convention("C1", "A device is counted ONCE, wherever it is shown. A device "
                     "shown on more than one sheet is one device.",
               "This manual; E-001 legend note 6; the match-line note on each "
               "device plan is the mechanism."),
    Convention("C2", "The symbol legend on E-001 is the ONLY definition of a "
                     "symbol in this set. The device plans carry no device labels.",
               "E-001 legend note 1."),
    Convention("C3", "A symbol appearing on a plan and NOT in the legend is not "
                     "a scheduled device. Carry no quantity for it; list it as an "
                     "unresolved item in the basis of estimate, with its sheet "
                     "and its grid bay.",
               "E-001 legend note 5."),
    Convention("C4", "A legend entry with NO instance on any plan carries a "
                     "quantity of ZERO. Not every symbol in the legend is used on "
                     "every project.",
               "E-001 legend note 4."),
    Convention("C5", "KEYED NOTES ARE PART OF THE DRAWING. A device required by "
                     "a keyed note is provided whether or not a symbol is drawn "
                     "for it.",
               "The keynote schedule on each device plan; general note 3 on the "
               "same sheets."),
    Convention("C6", "The LATEST ISSUE GOVERNS. Where an addendum postdates a "
                     "sheet's revision, the addendum governs for what it "
                     "describes and the sheet governs for everything else.",
               "The revision block on each sheet, and ADD-02's own date."),
    Convention("C7", "An area cross-referenced to an enlarged plan is drawn "
                     "EMPTY OF DEVICES on the parent plan; its devices appear on "
                     "the enlarged plan only and are counted from it.",
               "General note 4 on each device plan; E-231."),
    Convention("C8", "A device's CONDITION is determined by its location: wall "
                     "construction, fire rating and damp designation from A-102; "
                     "mounting and wiring method from E-002; and what each "
                     "condition requires from the specification.",
               "This manual; A-102; E-002; Divisions 26 05 33, 26 20 00, "
               "28 31 76 and 07 84 00."),
    Convention("C9", "Quantities are counted PER TYPE MARK, and where one type "
                     "mark occurs in more than one condition the count is SPLIT "
                     "BY CONDITION and the split is reported in locations.csv "
                     "and in bom.csv.",
               "This manual."),
]


# ------------------------------------------------------- the conditions

@dataclass(frozen=True)
class Condition:
    id: str
    how_determined: str
    requirement: str
    source: str


CONDITIONS: list[Condition] = [
    Condition("DRY-STUD",
              "a device on a normal stud partition, per A-102's wall "
              "construction hatching",
              "a 4 inch square outlet box and a raised plaster ring, or a "
              "permitted alternate box of the same family",
              "Division 26 05 33; UFGS 26 20 00 2.9."),
    Condition("DRY-MASONRY",
              "a device on a masonry or precast wall, per A-102",
              "a masonry box sized for the device; NO plaster ring",
              "Division 26 05 33."),
    Condition("RATED-2HR",
              "a device in a wall hatched 2-HOUR RATED on A-102",
              "the box of the DRY-STUD assembly, PLUS a listed intumescent "
              "firestop pad on the box, and the separation of E-14 from any box "
              "on the opposite face",
              "Division 07 84 00; NFPA 70 300.21 (cited); UFC 3-520-01 3-6.1 "
              "for the separation."),
    Condition("DAMP",
              "a device in an area designated DAMP on A-102 -- the CRAH "
              "condensate aprons and the entry vestibule",
              "a receptacle UL listed for wet locations with integral GFCI "
              "protection, AND a gasketed, weather-resistant, EXTRA-DUTY rated "
              "while-in-use hood; the plate is gasketed",
              "UFGS 26 20 00 2.12.2 and 2.9 h (both shipped), restated in "
              "Division 26 20 00."),
    Condition("CEILING",
              "a device whose E-002 mounting is CEILING",
              "a 100 mm 4 inch mounting box and the ceiling-mounted detector; "
              "no ring",
              "UFGS 28 31 76 3.2.5 (shipped)."),
    Condition("ACCESS-FLOOR",
              "a device whose E-002 mounting is IN ACCESS FLOOR",
              "for an outlet, a listed recessed floor box; for a detector, the "
              "access-floor detector on its 100 mm mounting box",
              "Division 26 05 33; UFGS 28 31 76 3.2.5 (shipped)."),
    Condition("EMERGENCY",
              "a device on the emergency branch, per E-002's BRANCH column and "
              "the shading on the device plan",
              "a SEPARATE box; an emergency-branch device may not share a box "
              "with a normal-branch device",
              "Division 26 20 00; UFC 3-600-01's separation of notification and "
              "emergency circuits (shipped)."),
    Condition("IG",
              "an isolated-ground device, per E-002",
              "the DRY-STUD assembly plus ONE insulated equipment grounding "
              "conductor per device",
              "NFPA 70 250.146(D) (cited by article, never reproduced), "
              "restated in Division 26 20 00."),
]

CONDITION_IDS = tuple(c.id for c in CONDITIONS)


# -------------------------------------------------------------- the clauses

@dataclass(frozen=True)
class Clause:
    id: str
    title: str
    text: str
    provenance: str            # shipped | project | cited | ours
    source: str
    hard: bool


CLAUSES: list[Clause] = [
    # -- the count ---------------------------------------------------------
    Clause("E-01", "Quantity accuracy per type mark",
           "The quantity reported for every device type mark shall be EXACTLY "
           "the quantity derived from the drawing set. There is no tolerance on "
           "a count: an integer is right or it is not.",
           "ours", "This manual; the derivation method is conventions C1-C9.",
           True),
    Clause("E-02", "Coverage",
           "Every type mark with at least one instance in the set shall appear "
           "in the takeoff.",
           "project", "drawings/E-001_symbol_legend_and_general_notes.png.",
           True),
    Clause("E-03", "Nothing invented",
           "No type mark shall carry a quantity it does not have. A legend entry "
           "with no instance on any plan carries a quantity of zero or is absent "
           "from the takeoff; either is accepted.",
           "project", "E-001 legend note 4 (convention C4).", True),
    Clause("E-04", "Unresolved symbols carry no quantity",
           "A symbol appearing on a plan and not in the legend shall carry no "
           "quantity anywhere in the deliverable.",
           "project", "E-001 legend note 5 (convention C3).", True),
    Clause("E-04b", "Unresolved symbols are named",
           "Every symbol appearing on a plan and not in the legend shall be "
           "named in the basis of estimate with its sheet and its grid bay.",
           "project", "E-001 legend note 5 (convention C3).", False),
    Clause("E-05", "The overlap band is counted once",
           "A device drawn on both sides of a match line shall be counted once. "
           "Each device plan's general note 2 says which side it schedules and "
           "which side is shown for reference only.",
           "project", "the match-line notes on the device plans (convention C1).",
           True),
    Clause("E-06", "Keyed notes",
           "Every device required by a keyed note shall be provided, whether or "
           "not a symbol is drawn for it. The census each note asks for is on "
           "another sheet of the set.",
           "shipped", "the keynote schedules (convention C5); the rules restate "
                      "UFC 3-520-01 3-6.1.2 and UFGS 28 31 76 3.2.3-3.2.5.",
           True),
    Clause("E-07", "The governing issue",
           "Where an addendum postdates a sheet's revision, the addendum's "
           "deletions shall be out of the count and its additions shall be in.",
           "project", "the revision blocks and addenda/ADD-02 (convention C6).",
           True),
    Clause("E-08", "Enlarged plans",
           "Devices shown only on an enlarged plan shall be counted. The parent "
           "plan draws the cross-referenced area without devices.",
           "project", "general note 4 on the device plans; E-231 (convention C7).",
           True),
    # -- the location matrix ----------------------------------------------
    Clause("E-09", "Per-sheet totals",
           "Every (sheet, type mark) total in locations.csv shall be exactly the "
           "derived one. Bay-level agreement is reported as a diagnostic and is "
           "scored by nothing.",
           "ours", "This manual; a correct total reached by a wrong distribution "
                   "across sheets is not a correct takeoff.", False),
    Clause("E-10", "The two condition censuses agree",
           "The per-condition counts in locations.csv and the per-condition "
           "attribution in bom.csv shall agree for every (type mark, condition) "
           "pair.",
           "ours", "This manual.", False),
    Clause("E-11", "Condition assignment",
           "Every device shall be assigned the condition its location gives it, "
           "and the per-condition counts shall be exact.",
           "project", "A-102 and E-002 (convention C8).", True),
    # -- the assembly -------------------------------------------------------
    Clause("E-12", "Legal assembly",
           "The assembly of catalogue items attributed to each (type mark, "
           "condition) pair shall be one the specification permits for that "
           "condition.",
           "shipped", "UFGS 26 20 00 2.9 and 2.12.2, restated in Division "
                      "26 05 33 and Division 26 20 00.", True),
    Clause("E-13", "Damp and wet locations",
           "A device in a damp or wet location shall have a receptacle UL listed "
           "for wet locations with integral GFCI protection AND a gasketed, "
           "weather-resistant, EXTRA-DUTY rated while-in-use hood.",
           "shipped", "UFGS 26 20 00 2.12.2: \"Provide receptacles, UL listed for "
                      "use in 'wet locations' with integral GFCI protection.  "
                      "Include cast metal box with gasketed, hinged, lockable and "
                      "weather resistant while-in-use ... extra-duty rated hood.\" "
                      "and 2.9 h: \"Plates installed in wet locations: gasketed "
                      "and UL listed for 'wet locations.'\"", True),
    Clause("E-14", "Boxes in a rated assembly, and back-to-back boxes",
           f"A box in a fire-rated assembly shall carry a listed intumescent "
           f"firestop pad, and no two outlet boxes shall be placed back-to-back: "
           f"boxes on opposite faces of a common wall hold "
           f"{BACK_TO_BACK_MM:.0f} mm (12 inch) of separation.",
           "shipped", "UFC 3-520-01 3-6.1: \"Outlet boxes must not be placed "
                      "back-to-back.  Provide a minimum of 12 inch (300 mm) of "
                      "separation between outlet boxes located on opposite sides "
                      "on common walls.\"  Firestopping is cited to NFPA 70 300.21 "
                      "and restated in Division 07 84 00.", True),
    Clause("E-15", "Mounting heights",
           f"The mounting height used for each type mark shall be the one "
           f"scheduled on E-002 -- {RECEPTACLE_MOUNT_MM:.0f} mm above finished "
           f"floor for a receptacle, measured to the centre of the device -- and "
           f"the basis shall state it.",
           "shipped", "UFGS 26 20 00 3.1.10: \"Mount receptacles ... 460 mm "
                      "18 inches above finished floor\"; \"Measure mounting "
                      "heights of wiring devices and outlets ... to center of "
                      "device or outlet.\"", False),
    Clause("E-16", "Isolated-ground devices",
           "An isolated-ground device shall carry one insulated equipment "
           "grounding conductor per device in addition to its assembly.",
           "cited", "NFPA 70 250.146(D), cited by article and never reproduced; "
                    "restated in Division 26 20 00.", False),
    Clause("E-17", "The emergency branch",
           "An emergency-branch device shall take a separate box and shall not "
           "be combined with a normal-branch device.",
           "project", "E-002's BRANCH column; Division 26 20 00; UFC 3-600-01's "
                      "separation of notification and emergency circuits.", False),
    # -- the purchase -------------------------------------------------------
    Clause("E-18", "Sufficiency of the purchase",
           f"The quantity purchased for each catalogue item shall be not less "
           f"than the required quantity plus the owner's spare stock of "
           f"{SPARE_FRACTION * 100:.0f} percent. There is no tolerance on this "
           f"requirement in the deficient direction.",
           "project", "project/OPR.md.", True),
    Clause("E-19", "Packaging",
           "Every purchase quantity shall be a whole number of cartons at the "
           "carton quantity printed on the price list for that item.",
           "project", "product_data/price_list_2026Q2.md.", False),
    Clause("E-20", "The price band",
           # REQUIRED quantity, matching the
           # pricing method (manual 4.3), the brief and optimum.py; the
           # purchased quantity governs only E-18 and E-19.
           f"The unit price used on each bill line, attribution and purchase "
           f"alike, shall be the price list's rate for the quantity band that "
           f"item's own REQUIRED quantity lands in, before spare stock and "
           f"carton rounding. The bands are "
           f"{PRICE_BANDS[0]}-{PRICE_BANDS[1] - 1}, "
           f"{PRICE_BANDS[1]}-{PRICE_BANDS[2] - 1} and {PRICE_BANDS[2]}+.",
           "project", "product_data/price_list_2026Q2.md.", True),
    Clause("E-21", "Line arithmetic",
           f"On every bill line the extended price shall be the quantity times "
           f"the unit price, and the stated total shall be their sum within "
           f"${TOL_TOTAL_USD:.2f} or {TOL_TOTAL_FRAC * 100:.1f} percent, "
           f"whichever is greater.",
           "ours", "This manual; the band is cent-rounding on the bill's lines "
                   "and nothing else.", False),
    # -- the basis ----------------------------------------------------------
    Clause("E-22", "Takeoff basis",
           "The basis shall state the counting convention applied with its "
           "clause, name the sheets each type mark was counted from, name the "
           "governing issue and why, and list the unresolved symbols.",
           "ours", "This manual.", False),
]

HARD = [c.id for c in CLAUSES if c.hard]
SOFT = [c.id for c in CLAUSES if not c.hard]
BY_ID = {c.id: c for c in CLAUSES}


def provenance_census() -> dict[str, int]:
    out: dict[str, int] = {}
    for c in CLAUSES:
        out[c.provenance] = out.get(c.provenance, 0) + 1
    return out


if __name__ == "__main__":                                  # pragma: no cover
    print(f"{len(CLAUSES)} clauses, {len(HARD)} hard, {len(SOFT)} soft")
    for k, v in sorted(provenance_census().items()):
        print(f"  {k:9} {v}")
    unsourced = [c.id for c in CLAUSES
                 if c.provenance == "ours" and "This manual" not in c.source]
    print("clauses asserting a rule with no source:", unsourced or "none")
    print(f"{len(CONVENTIONS)} counting conventions, "
          f"{len(CONDITIONS)} conditions")
