"""``package()`` -- the world the solver sees, derived FROM the truth and lossy
by design.

**The leak guard in this family cannot work by value.** The answers are small integers -- 12, 34, 96 -- and small
integers appear legitimately in every document in the corpus. So the guarantee
is STRUCTURAL and it is a hard constraint on the corpus design:

    NO SHIPPED DOCUMENT STATES A QUANTITY OF ANYTHING.

E-002 has no QTY column. The keyed notes say "ONE AT EACH STRUCTURAL COLUMN
BAY" and never "PROVIDE 18". The addendum says "DELETE THE RECEPTACLES SHOWN AT
COLUMN LINE C" and never "DELETE 4". The OPR states a percentage and never a
count. `_structural_check` asserts it on the bytes rather than trusting the
prose, and the narrow value guard that IS implementable ships alongside it: no
number within 0.5 % of the basket total, the bound, or the grand device total.
"""
from __future__ import annotations

import hashlib
import os
import pathlib
import re
from datetime import date

from taskgen.interface import Instance, SourceRow, WorldFiles

from . import criteria as C
from . import ec_sheets
from . import materials as M
from . import optimum as O
from . import scene as SC
from . import symbols as SY
from . import devices as DV

TODAY = date.today().isoformat()
PROJECT = "MERIDIAN DATA CENTER — PHASE 1, DATA HALL 1"
OWNER = "Northgate Colocation LLC"
ISSUE_DATE = "2026-07-24"
ADDENDUM_DATE = "2026-08-07"

CACHE = pathlib.Path(__file__).parent / "_doc_cache"

#: The US Government documents that ship whole, with the licence row each gets.
#: The S3 origin serves the same bytes as `www.wbdg.org`.
#: Every statement below was GREPPED OUT OF THE FETCHED BYTES,
#: not quoted from memory:
#:
#:   * the three UFC documents carry "APPROVED FOR PUBLIC RELEASE; DISTRIBUTION
#:     UNLIMITED" on page 1, and a point-of-use copyright caveat elsewhere
#:     which their row repeats;
#:   * both ERDC/ITL reports carry "Approved for public release; distribution
#:     is unlimited." on page 1 and NO copyright notice anywhere;
#:   * the two UFGS sections carry NO distribution statement and no copyright
#:     notice, and ship on MIL-STD-3007G plus 17 USC 105. Their rows say
#:     exactly that rather than claim a statement the document does not make.
#:
#: **The two drawing standards are the CURRENT ERDC releases, fetched from the
#: ERDC Knowledge Core bitstream endpoints**
#: -- A/E/C CAD Standard **Release 6.2, ERDC/ITL SR-24-3, July 2024,
#: 117 pp** and A/E/C Graphics Standard **Release 2.2, ERDC/ITL SR-23-1, August
#: 2023, 96 pp**. The WBDG S3 mirror carries only the
#: superseded Release 6.0 (TR-12-6) and Release 2.0 (TR-12-1).
#: Every clause this
#: family cites -- the line-width ladder, the electrical layer pens, the text
#: heights, the column grid, the drawing block furniture, the revision
#: indicator -- is quoted from THESE two, and their cover strings were read out
#: of the fetched bytes.
S3 = "https://nibs-s3-wbdg3-production.s3.us-east-1.amazonaws.com"
#: ERDC Knowledge Core serves its bitstreams openly.


ERDC = "https://erdc-library.erdc.dren.mil/server/api/core/bitstreams"
_UFC = ("US Government work; cover page 1: \"APPROVED FOR PUBLIC RELEASE; "
        "DISTRIBUTION UNLIMITED\". The document also carries \"Any copyrighted "
        "material included in this UFC is identified at its point of use\"; no "
        "such material is relied on here.")
_UFGS = ("US Government work (17 USC 105); NO distribution statement and no "
         "copyright notice appears in the document -- governed by MIL-STD-3007G "
         "Distribution Statement A. Verified by extracting the full text.")
_ERDC = ("US Government work; page 1: \"Approved for public release; "
         "distribution is unlimited.\" No copyright notice anywhere in the "
         "document. Verified by extracting the full text.")

STANDARDS = [
    ("ufc_3_520_01_2025.pdf", f"{S3}/FFC/DOD/UFC/ufc_3_520_01_2025.pdf", _UFC),
    ("ufc_3_600_01_2016_c6.pdf", f"{S3}/FFC/DOD/UFC/ufc_3_600_01_2016_c6.pdf", _UFC),
    ("ufc_3_501_01_2024.pdf", f"{S3}/FFC/DOD/UFC/ufc_3_501_01_2024.pdf", _UFC),
    ("UFGS 26 20 00.pdf", f"{S3}/FFC/DOD/UFGS/UFGS%2026%2020%2000.pdf", _UFGS),
    ("UFGS 28 31 76.pdf", f"{S3}/FFC/DOD/UFGS/UFGS%2028%2031%2076.pdf", _UFGS),
    ("aec_cad_standard_r62_ERDCITL_SR-24-3.pdf",
     f"{ERDC}/451ab298-c17b-4154-8047-20fab3d2b4c0/content",
     "US Government work; cover page 1: \"Distribution Statement A. Approved "
     "for public release: distribution is unlimited.\" No copyright notice "
     "anywhere in the document. ERDC/ITL SR-24-3, A/E/C Computer-Aided Design "
     "(CAD) Standard Release 6.2, July 2024, 117 pp."),
    ("aec_graphics_standard_r22_ERDCITL_SR-23-1.pdf",
     f"{ERDC}/0f6512ce-67a1-4f1d-94d6-b60240c7c799/content",
     "US Government work; cover page 1: \"DISTRIBUTION STATEMENT A. Approved "
     "for public release; distribution is unlimited.\" No copyright notice "
     "anywhere in the document. ERDC/ITL SR-23-1, A/E/C Graphics Standard "
     "Release 2.2, August 2023, 96 pp."),
]


# ------------------------------------------------------------- the documents

def doc_readme(T: dict) -> str:
    n_sheets = len(T["sheet_info"]["plan_sheets"])
    return f"""# {PROJECT}

Issued for construction {ISSUE_DATE}. Owner: {OWNER}.

This is the electrical device takeoff package for Data Hall 1. It contains the
drawing set, the specification sections that govern the work, the product data
and price list the estimate is built on, the owner's requirements, and the
criteria the deliverable is measured against.

## What is here

| folder | what is in it |
|---|---|
| `drawings/` | the drawing set. **E-001 is the symbol legend and it is the only definition of a device symbol in this set.** The device plans carry no device labels. |
| `addenda/` | addenda issued after the drawings, if any. An addendum that postdates a sheet's revision governs for what it describes. |
| `spec/` | the project specification sections, Divisions 07, 26 and 28. |
| `product_data/` | the device catalogue and the project price list. |
| `project/` | the owner's project requirements. |
| `criteria/` | the takeoff criteria manual: every clause the deliverable is graded against, the counting conventions, the condition vocabulary and the pricing method. |
| `standards/` | the federal criteria and guide specifications the specification sections restate, shipped whole. |

## The drawing set

{n_sheets} parent device plan(s) plus the fire alarm plan carry the devices.
Read them against `E-001`. `A-102` is the only sheet that says what a device's
CONDITION is -- wall construction, fire rating, damp designation and room
names. `E-002` schedules mounting heights, wiring methods and branch
assignments **and carries no quantity of anything.**

**Nothing in this package states a count of any device, of any box, of any
cover or of any other item.** Determining them is the work.
"""


def doc_t002() -> str:
    return """# T-002 — CODES AND GENERAL NOTES

## Codes in force

| code | edition | applies to |
|---|---|---|
| NFPA 70, National Electrical Code | as adopted | wiring methods, boxes, grounding, firestopping of penetrations |
| NFPA 72, National Fire Alarm and Signaling Code | as adopted | detector spacing, notification appliance coverage |
| UFC 3-520-01, Interior Electrical Systems | shipped in `standards/` | receptacle provision, outlet box placement |
| UFC 3-600-01, Fire Protection Engineering for Facilities | shipped in `standards/` | visible notification appliance provision |
| UFC 3-501-01, Electrical Engineering | shipped in `standards/` | drawing content, legends and abbreviations |
| ERDC/ITL SR-23-1, A/E/C Graphics Standard R2.2 | shipped in `standards/` | sheet size, text heights, column grid, drawing block furniture, revisions |
| ERDC/ITL SR-24-3, A/E/C CAD Standard R6.2 | shipped in `standards/` | line widths and the electrical layer pen widths the device symbols are drawn with |

## General notes

1. DO NOT SCALE THE DRAWINGS. Dimensions govern.
2. THE SYMBOL LEGEND ON E-001 IS THE ONLY DEFINITION OF A DEVICE SYMBOL IN THIS SET.
3. KEYED NOTES ARE PART OF THE DRAWING. A DEVICE REQUIRED BY A KEYED NOTE IS PROVIDED WHETHER OR NOT A SYMBOL IS DRAWN FOR IT.
4. WHERE AN ADDENDUM POSTDATES A SHEET'S REVISION, THE ADDENDUM GOVERNS FOR WHAT IT DESCRIBES AND THE SHEET GOVERNS FOR EVERYTHING ELSE.
5. NO SCHEDULE IN THIS SET CARRIES A QUANTITY. QUANTITIES ARE THE CONTRACTOR'S TO DETERMINE.
6. WORK FURNISHED UNDER ONE DIVISION AND INSTALLED UNDER ANOTHER IS IDENTIFIED IN THE SCOPE ARTICLE OF THE SECTION THAT FURNISHES IT.
"""


_BRANCH = {"R6": "EMERGENCY"}
_METHOD = {
    "R7": "EMT IN ACCESS FLOOR", "F5": "EMT IN ACCESS FLOOR",
    "F4": "EMT ABOVE CABINETS", "D1": "EMT TO UNIT",
}


def doc_e002(T: dict) -> str:
    """E-002 -- the device and mounting schedule.

    ***NO QUANTITY COLUMN, AND NO QUANTITY OF ANYTHING ANYWHERE.*** That is
    not a stylistic choice: a value-based leak guard
    cannot work in a family whose answers are small integers, so the guarantee
    has to be structural and this sheet is the one most likely to break it.
    """
    rows = []
    mount = T["mount_mm"]
    for m in T["legend_marks"]:
        z = mount.get(m, C.RECEPTACLE_MOUNT_MM)
        if z == -1.0:
            h, mm = "CEILING", "CEILING"
        elif z == -2.0:
            h, mm = "IN ACCESS FLOOR", "IN ACCESS FLOOR"
        elif z == -3.0:
            h, mm = "AT UNIT", "IN SUPPLY DUCT"
        elif z == 0.0:
            h, mm = "FLUSH IN FLOOR", "IN ACCESS FLOOR"
        else:
            h, mm = f"{z:.0f} MM AFF", "WALL"
        spec = "28 31 76" if m.startswith(("F", "D")) else "26 20 00"
        rows.append(
            f"| {m} | {T['descriptions'].get(m, '')} | {h} | {mm} | "
            f"{_METHOD.get(m, 'EMT CONCEALED IN WALL')} | "
            f"{'RED' if m.startswith(('F', 'D')) else ('RED' if m == 'R6' else 'WHITE')} | "
            f"{_BRANCH.get(m, 'NORMAL')} | {spec} |")
    return f"""# E-002 — DEVICE AND MOUNTING SCHEDULE

{PROJECT} — issued {ISSUE_DATE}

**THIS SCHEDULE CARRIES NO QUANTITY OF ANY ITEM. Quantities are the
contractor's to determine from the drawings.**

| TYPE MARK | DESCRIPTION | MOUNTING HEIGHT | MOUNTING | WIRING METHOD | COLOUR | BRANCH | SPEC SECTION |
|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Notes

1. Mounting heights are measured TO THE CENTRE OF THE DEVICE OR OUTLET, per
   Division 26 20 00 and UFGS 26 20 00 paragraph 3.1.10.
2. Devices on the EMERGENCY branch take a separate outlet box and are not
   combined in a box with a normal-branch device.
3. Isolated-ground devices take one insulated equipment grounding conductor per
   device in addition to the circuit's equipment grounding conductor.
4. Wall construction, fire rating and damp designation are on A-102. The
   assembly each condition requires is in Division 26 05 33 and Division
   26 20 00.
5. This schedule lists the type marks used on this project. A type mark in the
   legend on E-001 with no instance on any plan carries a quantity of zero.
"""


def doc_addendum(T: dict) -> str:
    rev = T["revision"]
    if rev.get("severity") != "addendum":
        return ""
    sc = T["scene"]
    bay = rev["cloud"]["bay"] if rev.get("cloud") else "—"
    return f"""# ADDENDUM NO. 02

{PROJECT}
**DATE OF THIS ADDENDUM: {ADDENDUM_DATE}**

Issued by the Architect/Engineer of Record. This addendum forms part of the
Contract Documents and modifies the drawings and specifications dated
{ISSUE_DATE} as revised. **Where this addendum postdates a sheet's revision it
governs for what it describes; the sheet governs for everything else.**

Acknowledge receipt of this addendum on the bid form.

## ITEM 02-1 — DEVICE PLANS, GRID BAY {bay}

At the location shown clouded and tagged revision 2 on the power and device
plan covering grid bay {bay}:

**DELETE** the duplex receptacles shown at that location. They serve cabinet
positions that have been withdrawn from this phase.

**ADD**, at the positions of the first and second deleted receptacles measured
from the south, one quadraplex receptacle each, mounted as scheduled on E-002
for that type mark. The added receptacles serve the relocated distribution
equipment.

No other device shown on any sheet is deleted, added or relocated by this
addendum.

## ITEM 02-2 — SPECIFICATION

No change.

## ITEM 02-3 — SCHEDULE

No change. The date for substantial completion is unchanged.

---

*End of Addendum No. 02.*
"""


def doc_spec_26_05_33(T: dict) -> str:
    return f"""# SECTION 26 05 33 — RACEWAYS AND BOXES FOR ELECTRICAL SYSTEMS

*Restates UFGS 26 20 00 and UFC 3-520-01, both shipped whole in `standards/`.*

## PART 1 — GENERAL

### 1.1 SUMMARY

This Section covers outlet boxes, device rings, covers, floor boxes, pull boxes
and the firestopping of boxes in fire-rated assemblies.

### 1.2 RELATED REQUIREMENTS

Section 26 20 00 WIRING DEVICES. Section 28 31 76 INTERIOR FIRE ALARM. Section
07 84 00 FIRESTOPPING. Drawing A-102 for partition construction, fire rating
and damp designations.

## PART 2 — PRODUCTS

### 2.1 OUTLET BOXES, GENERAL

Provide boxes of a type, size and depth listed for the wall construction they
are installed in and for the device they receive. Box types permitted on this
project are those listed in the project price list; no other box is accepted
without a substitution request.

### 2.2 BOXES IN STUD PARTITIONS

Provide a 100 mm (4 inch) square outlet box with a RAISED PLASTER RING sized
for the device. A plaster ring is required in a stud partition; the device is
not mounted to the box ears.

### 2.3 BOXES IN MASONRY

Provide a MASONRY BOX of a depth suited to the unit. **A plaster ring is not
used with a masonry box** — the box is set flush with the finished face.

### 2.4 BOXES IN FIRE-RATED ASSEMBLIES

In addition to the box required for the construction, provide a LISTED
INTUMESCENT FIRESTOP PAD on each box installed in a fire-rated assembly,
applied to the exterior of the box in accordance with the listing. Refer to
Section 07 84 00 and to NFPA 70 Article 300.21.

**Outlet boxes must not be placed back-to-back. Provide a minimum of
{C.BACK_TO_BACK_MM:.0f} mm (12 inch) of separation between outlet boxes located
on opposite sides of common walls.** (UFC 3-520-01 paragraph 3-6.1, shipped.)

### 2.5 BOXES IN DAMP AND WET LOCATIONS

Provide a box listed for the location with a gasketed, weather-resistant,
EXTRA-DUTY rated while-in-use cover. A while-in-use cover that is not
extra-duty rated does not satisfy this paragraph. See Section 26 20 00
paragraph 2.3 for the device.

### 2.6 FLOOR BOXES

Provide a LISTED RECESSED FLOOR BOX in the access floor where indicated. A
plaster ring is not used with a floor box.

### 2.7 PULL BOXES

Provide a pull box of the size indicated on the drawings at each raceway pull
point. A pull box is a box and a cover in one assembly; a separate cover is not
required.

### 2.8 JUNCTION BOXES

Provide a 100 mm (4 inch) square box with a FLAT BLANK COVER at each concealed
junction. A plaster ring is not used on a junction box.

### 2.9 BOXES FOR DETECTORS

Locate smoke and heat detectors on a 100 mm (4 inch) mounting box. (UFGS
28 31 76 paragraph 3.2.5, shipped.)

## PART 3 — EXECUTION

### 3.1 INSTALLATION

Install boxes plumb and flush with the finished surface. Support boxes
independently of the raceway. Firestop every penetration of a rated assembly.

### 3.2 THE ASSEMBLY REQUIRED BY EACH CONDITION

A device's CONDITION is a property of its location. The condition vocabulary
and what each condition requires:

| condition | how it is determined | what this Section requires |
|---|---|---|
{chr(10).join(f"| {c.id} | {c.how_determined} | {c.requirement} |" for c in C.CONDITIONS)}

**This Section states what each condition REQUIRES. The product data states
what each catalogue item IS. Neither states which item suits which condition.**
"""


def doc_spec_26_20_00(T: dict) -> str:
    return f"""# SECTION 26 20 00 — WIRING DEVICES

*Restates UFGS 26 20 00, shipped whole in `standards/`. Note that there is no
UFGS section 26 27 26: the Department of Defense carries wiring devices inside
UFGS 26 20 00 INTERIOR DISTRIBUTION SYSTEM.*

## PART 2 — PRODUCTS

### 2.1 RECEPTACLES, GENERAL

Provide specification-grade receptacles rated 20 A, 125 V, NEMA 5-20R, unless
otherwise scheduled on E-002. Use grounding-type wiring devices throughout.

### 2.2 ISOLATED-GROUND RECEPTACLES

Where E-002 schedules a device on the isolated-ground system, provide an
isolated-ground receptacle and **one insulated equipment grounding conductor
per device**, run with the circuit conductors and terminated as required by
NFPA 70 Article 250.146(D). This conductor is in addition to the circuit's
equipment grounding conductor.

### 2.3 WEATHER-RESISTANT RECEPTACLES

**Provide receptacles UL listed for use in "wet locations" with integral
ground-fault circuit interrupter protection. Include a box with a gasketed,
hinged, lockable and weather-resistant while-in-use, EXTRA-DUTY RATED hood.**
(UFGS 26 20 00 paragraph 2.12.2, shipped.)

### 2.4 GROUND-FAULT CIRCUIT INTERRUPTER RECEPTACLES

Provide ground-fault circuit interrupter receptacles of the feed-through type
where scheduled.

### 2.5 DEVICE PLATES

Provide device plates suited to the device and the finish. **Plates installed
in wet locations: gasketed and UL listed for "wet locations."** (UFGS 26 20 00
paragraph 2.9 h, shipped.) Sectional-type device plates are not permitted.

## PART 3 — EXECUTION

### 3.1 MOUNTING HEIGHTS

**Mount receptacles {C.RECEPTACLE_MOUNT_MM:.0f} mm (18 inches) above finished
floor unless otherwise indicated. Measure mounting heights of wiring devices
and outlets to the CENTRE of the device or outlet.** (UFGS 26 20 00 paragraph
3.1.10, shipped.) Heights scheduled on E-002 govern where they differ.

### 3.2 THE EMERGENCY BRANCH

A device scheduled on the EMERGENCY branch takes a SEPARATE outlet box. Do not
combine an emergency-branch device and a normal-branch device in one box.

### 3.3 RECEPTACLE PROVISION

Receptacles are provided at the locations shown and, in addition, in accordance
with UFC 3-520-01 paragraph 3-6.1.2, which requires among other things:

* *"Mechanical equipment: Provide receptacle within 25 ft (7.6 m) of mechanical
  equipment on the interior and exterior of buildings"*;
* *"All other rooms: One for every 25 ft (7.6 m) of wall space at the floor
  line."*

Where a receptacle required by that paragraph falls in an area A-102 designates
DAMP, it is a weather-resistant receptacle under paragraph 2.3 of this Section.
"""


def doc_spec_28_31_76(T: dict) -> str:
    scope = """
### 1.3 SCOPE — WORK FURNISHED UNDER DIVISION 23 AND INSTALLED UNDER DIVISION 26

**DUCT SMOKE DETECTORS ARE FURNISHED UNDER DIVISION 23 HEATING, VENTILATING AND
AIR CONDITIONING AND ARE INSTALLED, WIRED AND INTERLOCKED UNDER DIVISION 26.**
The Division 26 contractor's bill of materials carries the INSTALLATION of each
duct smoke detector and does NOT carry the detector as a material item. The
detector's material cost is in the Division 23 bid.
""" if T["dials"].get("scope_split") else ""
    return f"""# SECTION 28 31 76 — INTERIOR FIRE ALARM AND MASS NOTIFICATION SYSTEM

*Restates UFGS 28 31 76 (August 2020, USACE), shipped whole in `standards/`.
UFGS 28 31 00 and its .00 10 and .00 20 variants were superseded by this
section.*

## PART 1 — GENERAL

### 1.1 SUMMARY

Notification appliances, manual stations, smoke detectors and their wiring.
{scope}
## PART 2 — PRODUCTS

### 2.1 NOTIFICATION APPLIANCES

Provide visible notification appliances and combination audible-visible
appliances as scheduled on E-002 and shown on E-211. Appliances are mounted on
a 100 mm (4 inch) outlet box.

### 2.2 MANUAL STATIONS

Provide double-action manual stations.

### 2.3 SMOKE DETECTORS

Provide photoelectric smoke detectors with bases. Detectors in the access floor
plenum are listed for that use.

## PART 3 — EXECUTION

### 3.1 MANUAL STATIONS

**Mount stations so they are located no farther than
{C.MANUAL_STATION_REACH_MM / 1000:.1f} m (5 feet) from the exit door they
serve, measured horizontally**, at {C.MANUAL_STATION_MM:.0f} mm to the
operating handle. (UFGS 28 31 76 paragraph 3.2.3, shipped.)

### 3.2 DETECTORS

**Locate detectors on a 100 mm (4 inch) mounting box. In raised floor spaces,
install the smoke detectors to protect {C.UF_DETECTOR_AREA_M2:.0f} square
metres (225 square feet) per detector.** (UFGS 28 31 76 paragraph 3.2.5,
shipped.) Spacing of ceiling detectors is in accordance with NFPA 72; the
coverage used on this project is shown by the detector positions on E-211.

### 3.3 VISIBLE NOTIFICATION COVERAGE

Visible notification appliances are provided in accordance with UFC 3-600-01
and as required by the keyed notes on the device plans. A device required by a
keyed note is provided whether or not a symbol is drawn for it.
"""


def doc_spec_07_84_00(T: dict) -> str:
    return f"""# SECTION 07 84 00 — FIRESTOPPING

## PART 1 — GENERAL

### 1.1 SUMMARY

Firestopping of penetrations through fire-rated assemblies, including outlet
boxes and device boxes.

## PART 2 — PRODUCTS

### 2.1 INTUMESCENT PADS FOR OUTLET BOXES

Provide a LISTED INTUMESCENT FIRESTOP PAD for each outlet box, device box,
junction box or pull box installed in a fire-rated assembly. The pad is applied
to the exterior of the box in accordance with the tested assembly's listing.

## PART 3 — EXECUTION

### 3.1 BOXES IN RATED ASSEMBLIES

Every box in the two-hour rated partition identified as type P3 on A-102
receives a listed intumescent pad. Refer to NFPA 70 Article 300.21 for the
general requirement that the fire resistance rating of a rated assembly is not
reduced by the installation of electrical equipment.

**Outlet boxes must not be placed back-to-back. Provide a minimum of
{C.BACK_TO_BACK_MM:.0f} mm (12 inch) of separation between outlet boxes located
on opposite sides of common walls.** (UFC 3-520-01 paragraph 3-6.1, shipped.)
"""


def doc_catalogue(T: dict) -> str:
    """The catalogue says what each item IS. It never says which item suits
    which condition -- the specification says what each condition REQUIRES and
    the solver intersects them (family E-12 turns on it)."""
    rows = []
    for c in T["catalogue"]:
        listed = ", ".join(c["listed"]) or "—"
        rows.append(f"| `{c['id']}` | {c['desc']} | {c['mfr']} | {c['part']} | "
                    f"{listed} | {c['kind'].upper()} | EA |")
    return f"""# DEVICE AND MATERIAL CATALOGUE — 2026

{PROJECT}

This catalogue states **what each item is**: its description, its manufacturer
and catalogue number, and what it is LISTED for. The specification states what
each condition REQUIRES. **This catalogue does not say which item suits which
condition.**

| LINE ITEM | DESCRIPTION | MANUFACTURER | CATALOGUE NO. | LISTED FOR | CLASS | UNIT |
|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Notes on the LISTED FOR column

| token | meaning |
|---|---|
| `DRY` | listed for dry locations |
| `DAMP`, `WET` | listed for damp or wet locations |
| `GFCI` | integral ground-fault circuit interrupter protection |
| `WEATHER-RESISTANT` | weather-resistant device |
| `WHILE-IN-USE` | a while-in-use cover |
| `EXTRA-DUTY` | an EXTRA-DUTY rated while-in-use hood |
| `MASONRY` | listed for installation in masonry construction |
| `ACCESS-FLOOR` | listed for installation in an access floor |
| `RATED-ASSEMBLY`, `FIRESTOP` | listed for use in a fire-rated assembly |
| `ISOLATED-GROUND` | isolated-ground device or conductor |
| `TAMPER-RESISTANT` | tamper-resistant device |
| `FIRE-ALARM` | a fire alarm system component |
| `VISIBLE`, `AUDIBLE-VISIBLE` | notification appliance type |
| `DETECTOR`, `MANUAL-STATION` | initiating device type |
| `INSTALL-ONLY`, `FURNISHED-BY-DIV-23` | the line covers installation of an item furnished under another Division |

**This catalogue carries no quantity of anything.**
"""


def doc_price_list(T: dict) -> str:
    rows = []
    for c in T["catalogue"]:
        b = c["breaks"]
        r = c["rates"]
        rows.append(
            f"| `{c['id']}` | {c['desc'][:52]} | EA | {c['carton']} | "
            f"1–{b[1] - 1} | {r[0]:.2f} | {b[1]}–{b[2] - 1} | {r[1]:.2f} | "
            f"{b[2]}+ | {r[2]:.2f} |")
    ours = ", ".join(f"`{i}`" for i in M.PRICE_IS_OURS
                     if any(c["id"] == i for c in T["catalogue"]))
    return f"""# PROJECT PRICE LIST — 2026 Q2

{PROJECT} — prepared for bid, {ISSUE_DATE}

## Basis of these prices

Unit prices are restated from a public procurement record:

> New York State Office of General Services, Centralized Contract Group 39000 /
> Award 22918, "Industrial and Commercial Supplies and Equipment (Statewide)",
> Contract PC67228, Graybar Electric Company Inc., price list effective
> 2019-02-05.

The contract gives, per line, the manufacturer, the manufacturer's catalogue
number, the published list price and the awarded contract price. **The awarded
contract price is this list's 100-and-over rate.** The band structure above it
— the quantity break each line earns — is this project's negotiated schedule
and is stated below for each line.

Prices for the following lines are a PROJECT ALLOWANCE and are not from that
record, because that contract carries no life-safety initiating devices and no
installation labour: {ours or "none"}.

## The list

Each line carries its own quantity breaks. **The unit price that applies to a
line is the rate for the band that line's own quantity falls in.**

| LINE ITEM | DESCRIPTION | UNIT | CARTON | BAND 1 | RATE | BAND 2 | RATE | BAND 3 | RATE |
|---|---|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Terms

1. Items are supplied in whole CARTONS at the carton quantity shown. A part
   carton is not supplied.
2. The rate shown for a band applies to the whole quantity of that line, not
   only to the units above the break.
3. Prices are US dollars, each, delivered to site.
4. **This price list carries no quantity of any item.** The quantities are the
   estimator's to determine.
"""


def doc_opr(T: dict) -> str:
    return f"""# OWNER'S PROJECT REQUIREMENTS — DEVICE TAKEOFF AND PRICED BILL

{PROJECT} — {OWNER}

## 1. What is required

A device takeoff and a priced bill of materials for the electrical devices,
boxes and fire alarm devices in Data Hall 1, from the drawing set issued for
construction and any addenda.

## 2. Deliverable format

`output/submission.zip` containing:

| file | columns |
|---|---|
| `takeoff.csv` | `type_mark, description, quantity` — one row per device type mark |
| `locations.csv` | `sheet, type_mark, grid_bay, condition, count` — the location matrix, aggregated by structural grid bay |
| `bom.csv` | `line_item, description, for_type_mark, condition, quantity, unit, unit_price, extended_price` |
| `register.csv` | `family, document, clause, value, how_satisfied` |
| `basis.md` | the basis of estimate |

The schema of `bom.csv`, including what belongs in the `for_type_mark` and
`condition` columns and how the purchase is reported, is in the takeoff
criteria manual. Follow it: the bill is checked against it line by line.

## 3. The counting basis

Count from the drawings, against the symbol legend on E-001. An estimator must
be able to verify every figure in the drawings. Where a keyed note requires a
device that is not drawn, provide it. Where an addendum postdates a sheet,
the addendum governs for what it describes.

## 4. Spare stock

The Owner requires **{T['spare_fraction'] * 100:.0f} percent spare stock** of
every material item, over and above the quantity required for the work, to be
delivered to the Owner's store at completion.

**Round the quantity purchased UP to the next whole carton** at the carton
quantity printed on the project price list. A part carton is not purchased.

## 5. Prices

Price the bill at the project price list issued with this package. Use the rate
for the quantity band each line's own quantity falls in. Do not substitute
another price source.

## 6. What the Owner does not provide

The Owner does not provide a count of any device, a schedule of quantities, a
list of which catalogue item suits which condition, or a price for the work.
"""


def doc_manual(T: dict) -> str:
    """The criteria manual, GENERATED FROM `criteria.py`, so the manual and the
    grader cannot drift apart."""
    clauses = "\n".join(
        f"| **{c.id}** | {'HARD' if c.hard else 'soft'} | {c.text} | {c.source} |"
        for c in C.CLAUSES)
    convs = "\n".join(f"| **{c.id}** | {c.text} | {c.source} |"
                      for c in C.CONVENTIONS)
    conds = "\n".join(f"| `{c.id}` | {c.how_determined} | {c.requirement} | {c.source} |"
                      for c in C.CONDITIONS)
    return f"""# TAKEOFF CRITERIA MANUAL

{PROJECT}

This manual states every clause the deliverable is measured against, the
counting conventions that determine the answer, the condition vocabulary, and
the pricing method. It is the criteria document; it is not a drawing and it
carries no quantity of anything.

## 1. The counting conventions

| | convention | source |
|---|---|---|
{convs}

## 2. The condition vocabulary

A device's MARK is what the engineer drew. Its CONDITION is where it ended up.
They are independent: two marks can share a condition and one mark can occur in
three. **The pair (type mark, condition) is the unit of work throughout** — the
assembly is chosen per pair, the bill attributes to a pair, and the per-condition
split is reported.

| condition | how it is determined | what the specification requires | source |
|---|---|---|---|
{conds}

## 3. The deliverable

### 3.1 `takeoff.csv`

`type_mark, description, quantity`. One row per device type mark. A legend
entry with no instance on any plan may be listed with a quantity of zero or
omitted; either is accepted. A symbol on a plan that is not in the legend is
NOT a type mark and carries no row.

### 3.2 `locations.csv`

`sheet, type_mark, grid_bay, condition, count`. The location matrix, aggregated
by STRUCTURAL GRID BAY — not one row per device. `grid_bay` is the structural
bay, lettered across and numbered up from the hall's south-west internal
corner. **Per-(sheet, type mark) totals are what is checked**; the bay-level
distribution is reported and is scored by nothing.

### 3.3 `bom.csv`

`line_item, description, for_type_mark, condition, quantity, unit, unit_price,
extended_price`.

**Two kinds of row, and the `for_type_mark` column says which:**

* an **attribution row** — `for_type_mark` is a type mark and `condition` is a
  condition from section 2. Its `quantity` is the quantity that pair REQUIRES:
  the pair's device count times how many of that item one device of that pair
  needs. The attribution rows are the bill of materials proper, and **the sum
  of their extended prices is the BASKET TOTAL.**
* a **purchase row** — `for_type_mark` is `(PURCHASE)` and `condition` is
  `(STOCK)`. One per catalogue item. Its `quantity` is what the job BUYS: the
  required quantity plus the Owner's spare stock, rounded up to the whole
  carton.

Without that split the assembly used for a pair and the quantity bought of an
item are the same number and neither can be checked.

### 3.4 `register.csv`

`family, document, clause, value, how_satisfied`. One row per clause in section
5, naming the document it was satisfied against.

### 3.5 `basis.md`

The basis of estimate. It states the counting conventions applied with their
clause, names the sheets each type mark was counted from, names the governing
issue and why, lists the unresolved symbols with their sheet and grid bay,
states the condition split and where it came from, states the assembly chosen
for each pair and the clause that permits it, and states the spare-stock and
carton method.

## 4. The pricing method

1. For each (type mark, condition) pair, choose ONE assembly the specification
   permits for that condition. The catalogue says what each item is; the
   specification says what each condition requires; the intersection is the
   permitted set.
2. The REQUIRED quantity of a catalogue item is the sum, over every pair, of
   that pair's device count times the item's multiplicity in the chosen
   assembly.
3. The UNIT PRICE of an item is the price list's rate for the band that item's
   own REQUIRED quantity falls in. Each line of the price list carries its own
   break quantities.
4. The EXTENDED PRICE of a row is its quantity times its unit price.
5. The BASKET TOTAL is the sum of the extended prices of the attribution rows.
6. The QUANTITY PURCHASED of an item is the required quantity plus the Owner's
   spare stock of {T['spare_fraction'] * 100:.0f} percent, rounded UP to the
   next whole carton.

**Cartons and spare stock are constraints on the purchase, not terms in the
price of the work.**

## 5. The clauses

{len(C.CLAUSES)} clauses, {len(C.HARD)} hard. A hard clause failed loses all
objective credit.

| id | | requirement | source |
|---|---|---|---|
{clauses}

## 6. Tolerance

**Counts have no tolerance.** An integer is right or it is not, and there is no
legitimate disagreement about an integer the drawings determine. Every type
mark's quantity, every per-condition count and every per-sheet total is exact.

**The priced total stated in the submission** is checked within
${C.TOL_TOTAL_USD:.2f} or {C.TOL_TOTAL_FRAC * 100:.1f} percent, whichever is
greater. That band is cent-rounding on the bill's lines and nothing else.

The objective has no tolerance at all: the basket is re-priced from the
submitted quantities against the price list issued with this package.
"""


# ----------------------------------------------------------------- provenance
#
# `criteria.py` carries a provenance per clause (shipped | project | cited |
# ours) and `materials.py` records, in its first paragraph, that every catalogue
# number and every 100-and-over price is read out of ONE public procurement
# record and names the five lines whose price is not. This section reads both
# rather than restating them.

_SHEET_BASIS = (
    "Our renderer's sheet, drawn from this instance's sampled hall and device set; sheet "
    "size, grid, text heights, keynote and revision furniture follow ERDC/ITL SR-23-1 "
    "(A/E/C Graphics Standard R2.2) and the line widths and electrical layer pens "
    "ERDC/ITL SR-24-3 Table 3-1 and Appendix p. A63 -- both shipped whole in "
    "`standards/`, so the drawing can be held against its own standard.")


def _our_clauses() -> list[str]:
    return [f"criteria manual clause {c.id} ({c.title}): ours. {c.source}"
            for c in C.CLAUSES if c.provenance == "ours"]


def _provenance(files: dict, T: dict) -> dict[str, tuple[str, str, list[str]]]:
    """``{world path: (class, basis, fabricated)}`` for every generated file."""
    p: dict[str, tuple[str, str, list[str]]] = {}
    for path in files:
        if path.endswith(".png"):
            p[path] = ("generated", _SHEET_BASIS, [])
    p["README.md"] = ("generated",
                      "Our orientation note for the package; nothing printed on it comes "
                      "from a source outside this repository.", [])
    p["drawings/T-002_codes_general_notes.md"] = (
        "generated",
        "Our codes-and-general-notes sheet. It NAMES the codes in force (NFPA 70, "
        "NFPA 72) and the five documents shipped whole in `standards/`; the seven "
        "general notes are this project's, and note 5 -- that no schedule carries a "
        "quantity -- is the constraint the whole corpus is built to.", [])
    p["drawings/E-002_device_and_mounting_schedule.md"] = (
        "mixed",
        f"The device and mounting schedule, in the form a set carries one and with NO "
        f"quantity column. The {C.RECEPTACLE_MOUNT_MM:.0f} mm receptacle height and the "
        f"measure-to-the-centre convention are quoted from UFGS 26 20 00 3.1.10, and the "
        f"{C.MANUAL_STATION_MM:.0f} mm manual-station height from UFGS 28 31 76 3.2.3 -- "
        f"both shipped whole in `standards/`. The type marks are this instance's legend.",
        ["the WIRING METHOD, COLOUR and BRANCH columns: ours, this project's schedule "
         "convention. No standard assigns them, and the EMERGENCY branch entry is what "
         "makes a separate box necessary for those devices",
         "the CEILING / IN ACCESS FLOOR / AT UNIT mountings and the descriptions against "
         "each type mark: ours, this instance's sampled device set"])
    if "addenda/ADD-02_addendum_two.md" in files:
        p["addenda/ADD-02_addendum_two.md"] = (
            "generated",
            "Our addendum, in the form one is issued. The bay it acts on and the "
            "devices it deletes and adds are this instance's sampled revision; it "
            "states no quantity, which is the corpus-wide constraint.", [])
    p["spec/26_05_33_raceways_and_boxes.md"] = (
        "mixed",
        f"Our Division 26 05 33 section, restating documents shipped whole in "
        f"`standards/`: the {C.BACK_TO_BACK_MM:.0f} mm back-to-back box separation is "
        f"quoted from UFC 3-520-01 3-6.1, the 100 mm detector mounting box from UFGS "
        f"28 31 76 3.2.5, and NFPA 70 Article 300.21 is cited by article. The condition "
        f"table is generated from `criteria.CONDITIONS`, whose sources it prints.",
        ["the plaster-ring rules (2.2, 2.3, 2.6, 2.8): ours, restated from trade "
         "practice. That a stud partition takes a raised plaster ring and a masonry box "
         "and a floor box do not is the rule that makes the ring count differ from the "
         "box count, and no shipped or fetched document states it",
         "the requirement of a listed intumescent firestop pad on every box in a rated "
         "assembly (2.4): ours, restated from firestopping practice. NFPA 70 300.21 "
         "requires only that the assembly's rating not be reduced; no tested-assembly "
         "listing was fetched"])
    p["spec/26_20_00_wiring_devices.md"] = (
        "real_values",
        "Our Division 26 20 00 section; every requirement in it is quoted from a "
        "document shipped whole in `standards/` -- the wet-location GFCI and extra-duty "
        "while-in-use hood from UFGS 26 20 00 2.12.2, the gasketed wet-location plate "
        "from 2.9 h, the mounting height and to-centre convention from 3.1.10, and the "
        "receptacle-provision rules (within 7.6 m of mechanical equipment, one per 7.6 m "
        "of wall space) verbatim from UFC 3-520-01 3-6.1.2. NFPA 70 250.146(D) is cited "
        "by article for the isolated-ground conductor and never reproduced.", [])
    scope = bool(T["dials"].get("scope_split"))
    p["spec/28_31_76_fire_detection_and_alarm.md"] = (
        ("mixed" if scope else "real_values"),
        f"Our Division 28 31 76 section, restating UFGS 28 31 76 (August 2020) shipped "
        f"whole in `standards/`: the {C.MANUAL_STATION_REACH_MM / 1000:.1f} m reach to "
        f"the exit door and the {C.MANUAL_STATION_MM:.0f} mm handle height from 3.2.3, "
        f"and the 100 mm mounting box and {C.UF_DETECTOR_AREA_M2:.0f} m2 (225 ft2) "
        f"per-detector raised-floor coverage from 3.2.5. Visible notification defers to "
        f"UFC 3-600-01, also shipped."
        + (" The Division 23 / Division 26 scope split in 1.3 is this project's."
           if scope else ""),
        (["the Division 23 / Division 26 scope split for duct smoke detectors (1.3): "
          "ours, a project contracting decision. It is why the bill carries the "
          "INSTALLATION of a duct detector and not the detector, and no standard "
          "assigns the split"] if scope else []))
    p["spec/07_84_00_firestopping.md"] = (
        "mixed",
        f"Our Division 07 84 00 section. The {C.BACK_TO_BACK_MM:.0f} mm back-to-back box "
        f"separation is quoted from UFC 3-520-01 3-6.1, shipped whole in `standards/`, "
        f"and NFPA 70 Article 300.21 is cited by article for the general requirement.",
        ["the requirement of one listed intumescent firestop pad per box in a rated "
         "assembly: ours, restated from firestopping practice, not read from a tested "
         "assembly's listing. It is the rule that puts a pad on the bill for every "
         "RATED-2HR device"])
    p["product_data/device_catalogue_2026.md"] = (
        "mixed",
        "Every manufacturer name and catalogue number on it is REAL and comes from one "
        "public procurement record: NYS OGS Centralized Contract Group 39000 / Award "
        "22918, Contract PC67228, Graybar Electric Company Inc., price list effective "
        "2019-02-05 (577 pp; fetched, text-extracted and grepped for a copyright or "
        "redistribution clause, of which it has none). The descriptions are the "
        "contract's own, abridged.",
        ["the LISTED FOR column on every line: ours. The procurement record gives the "
         "manufacturer, the part number and two prices and no listing data at all; what "
         "each item is listed for is our reading of the product class. It is also the "
         "column the assembly choice turns on (clause E-12), so it is the most "
         "load-bearing thing on this sheet that is not from the record"])
    ours = ", ".join(f"`{i}`" for i in M.PRICE_IS_OURS
                     if any(c["id"] == i for c in T["catalogue"]))
    p["product_data/price_list_2026Q2.md"] = (
        "mixed",
        "The 100-and-over rate on every line is the AWARDED CONTRACT PRICE from the NYS "
        "OGS / Graybar record named on the sheet itself (Group 39000 / Award 22918, "
        "Contract PC67228, effective 2019-02-05), divided by the contract's own unit of "
        "issue. The sheet names that contract as its basis, as a real estimator's price "
        "basis does.",
        [f"the quantity-break ladder above the 100+ rate -- the 1-24 and 25-99 rates on "
         f"every line: ours. The record gives TWO points per item, the manufacturer's "
         f"published list price and the awarded contract price, and no quantity ladder "
         f"at all; the spread by item class (a commodity box steeper than an engineered "
         f"appliance) is a project assumption, and the price list says so",
         f"the CARTON quantity on every line: ours, a project packaging convention",
         f"the unit price on {ours or 'no line on this instance'}: ours. The contract is "
         f"an industrial-and-commercial-supplies award and carries no life-safety "
         f"initiating devices and no installation labour -- grepping the full extraction "
         f"for the pull-station and detector vocabulary returns nothing. The price list "
         f"names these lines as a project allowance on its face"])
    p["project/OPR.md"] = (
        "generated",
        f"The owner's requirements in the usual form. The "
        f"{T['spare_fraction'] * 100:.0f} percent spare stock and the round-up-to-the-"
        f"whole-carton rule are this project's, stated as the owner's and not claimed to "
        f"come from a code; the deliverable schema is ours.", [])
    p["criteria/takeoff_criteria_manual.md"] = (
        "mixed",
        "Generated from `equipment_counts/criteria.py`, so the manual and the grader "
        "cannot state different rules. Six of its clauses restate a document shipped "
        "whole in `standards/` (UFGS 26 20 00 2.9/2.12.2/3.1.10, UFGS 28 31 76 3.2.3 "
        "and 3.2.5, UFC 3-520-01 3-6.1 and 3-6.1.2) and one cites NFPA 70 250.146(D) by "
        "article without reproducing it; the rest are this project's own, each marked "
        "with the document it is satisfied against.",
        _our_clauses() + [
            "counting conventions C1 and C9 and the condition definition in C8: ours. "
            "They are stated as this manual's, and C9 -- that a type mark occurring in "
            "more than one condition is split by condition -- is what makes (type mark, "
            "condition) the unit of work the whole bill is built on",
            f"the price bands {C.PRICE_BANDS[0]}-{C.PRICE_BANDS[1] - 1}, "
            f"{C.PRICE_BANDS[1]}-{C.PRICE_BANDS[2] - 1} and {C.PRICE_BANDS[2]}+ "
            f"(clause E-20): ours, this project's price list, not a distributor's "
            f"published schedule",
            f"the stated-total tolerance (${C.TOL_TOTAL_USD:.2f} or "
            f"{C.TOL_TOTAL_FRAC * 100:.1f} percent, clause E-21): ours, sized to "
            f"cent-rounding on the bill's lines and nothing else"])
    return p


# ------------------------------------------------------------ the leak guard

_QTY_WORDS = re.compile(
    r"(?i)\b(?:provide|install|furnish|delete|add|total|quantity|qty|count)\b"
    r"[^.\n]{0,40}?\b(\d{1,4})\s*(?:no\.|nos\.|each|ea\b|devices?|receptacles?|"
    r"boxes?|appliances?|detectors?|stations?)")


def _structural_check(files: dict[str, bytes]) -> None:
    """NO SHIPPED DOCUMENT STATES A QUANTITY OF ANYTHING.

    The narrow value guard below cannot protect this family on its own: the answers are small integers and small integers are everywhere in
    a real specification. So the guarantee is structural and this is where it
    is ASSERTED ON THE BYTES rather than asserted in prose -- a sentence of the
    shape "provide 18 receptacles" fails the build wherever it appears.
    """
    for name, b in files.items():
        if name.endswith((".png", ".pdf", ".zip")) or name.startswith("standards/"):
            continue
        text = b.decode("utf-8", errors="ignore")
        m = _QTY_WORDS.search(text)
        if m:
            raise SystemExit(
                f"STRUCTURAL LEAK: {name} states a quantity -- "
                f"{m.group(0)!r}. No shipped document may state a count of "
                f"anything.")


def _entitled(T: dict) -> set[float]:
    """Every number the corpus is ENTITLED to contain, by provenance.

    Whitelisting by PROVENANCE rather than by value is what makes the narrow
    guard usable at all: a number that came from the geometry, the price list,
    the allowance clauses, the limits or the calendar is an INPUT, whatever it
    happens to equal.
    """
    ok: set[float] = set()

    def add(*vals):
        for v in vals:
            try:
                f = float(v)
            except (TypeError, ValueError):
                continue
            for x in (f, abs(f), round(f), round(f, 1), f * 1000.0, f / 1000.0):
                ok.add(round(x, 1))

    sc = T["scene"]
    add(sc["min_x"], sc["min_y"], sc["max_x"], sc["max_y"], sc["width_mm"],
        sc["depth_mm"], sc["tile_mm"], sc["raised_floor_mm"],
        sc["clear_height_mm"], sc["column_grid_mm"], sc["column_size_mm"])
    for w in sc["walls"]:
        add(w["length_mm"], *w["p0"], *w["p1"])
    for d in sc["doors"]:
        add(d["x"], d["y"], d["width_mm"])
    for r in sc["rooms"]:
        add(r["x0"], r["y0"], r["x1"], r["y1"])
    for grp in ("crahs", "pdus", "columns"):
        for e in sc.get(grp, []):
            add(*(e[k] for k in ("x", "y", "w", "d") if k in e))
    for c in T["catalogue"]:
        add(*c["rates"], *c["breaks"], c["carton"], c["pack"])
        # The price list prints a band as "25-99", i.e. the NEXT break minus
        # one, and that printed edge is as entitled to be on the sheet as the
        # break itself, even where it equals a mark's device count.
        
        
        for b in c["breaks"]:
            add(b - 1, b + 1)
    add(*T["mount_mm"].values())
    add(C.BACK_TO_BACK_MM, C.RECEPTACLE_MOUNT_MM, C.MANUAL_STATION_MM,
        C.MANUAL_STATION_REACH_MM, C.UF_DETECTOR_AREA_M2, C.DETECTOR_BOX_MM,
        C.WALL_PITCH_MM, C.SPARE_FRACTION * 100, *C.PRICE_BANDS,
        C.TOL_TOTAL_USD, C.TOL_TOTAL_FRAC * 100)
    add(0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 18, 20, 24, 25, 26, 27, 28, 33, 50,
        70, 72, 76, 84, 100, 105, 120, 125, 250, 300, 392, 460, 520, 568, 580,
        600, 601, 2015, 2019, 2020, 2024, 2025, 2026, 3007, 22918, 39000,
        67228, 3.2, 7.6, 1.5, 21.0, 225, 0.5)
    return ok


def _leak_check(files: dict[str, bytes], T: dict) -> None:
    sol = T.get("solution") or {}
    targets = [float(sol.get("gold_cost") or 0.0), float(sol.get("bound") or 0.0),
               float(T.get("n_devices") or 0)]
    targets += [float(v) for v in T["counts"].values()]
    targets += [float(v) for v in (sol.get("required") or {}).values()]
    targets = [t for t in targets if t > 100]        # below 100 is not separable
    allowed = _entitled(T)
    for name, b in files.items():
        if name.endswith((".png", ".pdf", ".zip")) or name.startswith("standards/"):
            continue
        text = b.decode("utf-8", errors="ignore")
        for m in re.finditer(r"\d[\d,]{2,}(?:\.\d+)?", text):
            try:
                v = float(m.group(0).replace(",", ""))
            except ValueError:
                continue
            if round(v, 1) in allowed:
                continue
            for t in targets:
                if abs(v - t) <= 0.005 * t:
                    raise SystemExit(
                        f"LEAK: {m.group(0)} in {name} is within 0.5% of the "
                        f"answer value {t:.1f}")


# ------------------------------------------------------------------ package

def package(instance: Instance) -> WorldFiles:
    T = instance.truth
    sc = SC.load(int(T["scene"]["seed"]), float(T["scene"]["difficulty"]))
    # The devices are REBUILT FROM THE TRUTH, not re-placed by running the
    # rules again. Re-running them would be deterministic today and a silent
    # divergence the first time a placement rule changed, and a drawing that
    # carries a different device set from the one the answer key counts is the
    # single failure this family cannot survive. `sampler` decides; `corpus`
    # draws what was decided.
    devs = [DV.Device(mark=d["mark"], x=d["x"], y=d["y"], z=d["z"],
                      condition=d["condition"], source=d["source"],
                      sheet=d["sheet"], also_on=d["also_on"], room=d["room"],
                      note=d["note"]) for d in T["devices"]]
    info = dict(T["sheet_info"])
    rev = T["revision"]
    used = T["dials"]

    files: dict[str, bytes] = {}
    files.update(ec_sheets.render_sheets(sc, devs, info, rev, used, instance.id))

    def put(path: str, text: str) -> None:
        if text:
            files[path] = text.encode("utf-8")

    put("README.md", doc_readme(T))
    put("drawings/T-002_codes_general_notes.md", doc_t002())
    put("drawings/E-002_device_and_mounting_schedule.md", doc_e002(T))
    put("addenda/ADD-02_addendum_two.md", doc_addendum(T))
    put("spec/26_05_33_raceways_and_boxes.md", doc_spec_26_05_33(T))
    put("spec/26_20_00_wiring_devices.md", doc_spec_26_20_00(T))
    put("spec/28_31_76_fire_detection_and_alarm.md", doc_spec_28_31_76(T))
    put("spec/07_84_00_firestopping.md", doc_spec_07_84_00(T))
    put("product_data/device_catalogue_2026.md", doc_catalogue(T))
    put("product_data/price_list_2026Q2.md", doc_price_list(T))
    put("project/OPR.md", doc_opr(T))
    put("criteria/takeoff_criteria_manual.md", doc_manual(T))

    _structural_check(files)
    _leak_check(files, T)

    prov = _provenance(files, T)
    missing = [n for n in files if n not in prov]
    if missing:
        raise SystemExit(f"equipment_counts: {len(missing)} generated file(s) unclassified "
                         f"in _provenance(): {sorted(missing)}")
    sources = [SourceRow(file=n, url="generated",
                         licence="generated by the task builder", accessed=TODAY,
                         provenance=prov[n][0], basis=prov[n][1],
                         fabricated=list(prov[n][2]))
               for n in files]
    for fname, url, lic in STANDARDS:
        p = CACHE / fname
        if p.is_file():
            b = p.read_bytes()
            files[f"standards/{fname}"] = b
            sources.append(SourceRow(file=f"standards/{fname}", url=url,
                                     licence=lic, accessed=TODAY,
                                     sha256=hashlib.sha256(b).hexdigest(),
                                     provenance="real",
                                     basis=f"{fname}: a US Government document shipped "
                                           f"whole and unaltered -- the UFC and UFGS "
                                           f"sections from the WBDG S3 origin, the two "
                                           f"ERDC/ITL reports from the ERDC Knowledge "
                                           f"Core bitstream endpoints. Nothing in it is "
                                           f"ours."))
    return WorldFiles(files=files, sources=sources)
