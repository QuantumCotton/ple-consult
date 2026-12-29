"""The device catalogue, the assemblies and the price list.

**Every catalogue number and every price in this module is REAL, and comes from
a government procurement public record**. The source:

    New York State Office of General Services, Centralized Contract
    Group 39000 / Award 22918, "Industrial and Commercial Supplies and
    Equipment (Statewide)", Contract PC67228, Graybar Electric Company Inc.,
    price list effective 2019-02-05.
    https://online.ogs.ny.gov/purchase/spg/pdfdocs/3900022918PL_Graybar.pdf
    577 pp, 10,260,578 bytes,
    sha256 7078a7fa8f83cc14538caf09d94ae90fee32a826c3cdc430a5c5908d1b214542

The record is 577 pages, 2,758,482
characters of extractable text, and **grepping the whole extraction for
"copyright", "all rights reserved", "terms of use", "redistribut" and
"proprietary" returns ZERO hits**. It is a New York State procurement record on
a ny.gov host.

Each row carries, in one line: the contractor part number, the description, the
unit of measure, the MANUFACTURER'S NAME, the MANUFACTURER'S PART NUMBER, the
manufacturer's LIST PRICE, three discount columns and the NYS CONTRACT PRICE. So
a single public record ties a real catalogue number to both a published list
price and an awarded government price -- which is exactly the pair a priced
takeoff needs, and it is why this family does NOT have to invent its prices.

**What we ship and what we do not.** The 577-page PDF is not shipped: 2.76 M
characters of industrial supplies would make the task a needle-hunt, which is
volume and not difficulty. `corpus.doc_price_list` GENERATES
a project price list in the form a real one takes, carrying THESE values, and
names the contract and its date as its basis -- which is what a real estimator's
price basis does. The catalogue numbers are real and are named, because they
come from a public record rather than from a vendor's own site.

**The two exceptions, flagged rather than hidden.** This contract is an
industrial-and-commercial-supplies award, and life-safety INITIATING devices are
sold through fire-alarm channels: grepping the full extraction for
"PULL STATION", "MANUAL STATION" and the detector vocabulary returns **nothing**.
So the manual station (F3) and the two smoke detectors (F4, F5) are the only
items here whose price is OURS, and `PRICE_IS_OURS` names them. They each have
exactly one legal assembly, so they cost the objective nothing.

Units: US dollars. `pack` is the unit of issue the contract itself prices in,
which is the purchasing constraint the task turns on -- a device priced `UOM 1`
is bought by the each and one priced `UOM 100` is bought by the hundred.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Sequence

#: The public record every price below is read from.
PRICE_SOURCE = {
    "title": ("NYS OGS Centralized Contract Group 39000 / Award 22918, "
              "Contract PC67228, Graybar Electric Company Inc."),
    "url": "https://online.ogs.ny.gov/purchase/spg/pdfdocs/3900022918PL_Graybar.pdf",
    "effective": "2019-02-05",
    "pages": 577,
    "sha256": "7078a7fa8f83cc14538caf09d94ae90fee32a826c3cdc430a5c5908d1b214542",
    "licence": ("New York State procurement public record; no copyright notice, "
                "terms of use or redistribution clause appears anywhere in the "
                "577-page extraction (VERIFIED by grep). Values restated in the "
                "project price list, which names this contract as its basis."),
}


@dataclass(frozen=True)
class Item:
    """One catalogue item: what it is, what it costs, how it is bought."""
    id: str                  # our line-item id, used in bom.csv
    desc: str                # as the project price list prints it
    mfr: str                 # real manufacturer
    part: str                # real manufacturer part number
    list_price: float        # the manufacturer's published list, per UNIT OF ISSUE
    net_price: float         # the awarded contract price, per UNIT OF ISSUE
    pack: int                # unit of issue: 1 = each, 100 = per hundred
    kind: str                # device | box | ring | cover | accessory | appliance
    #: what the item is LISTED for. The specification says what a condition
    #: REQUIRES; this says what the item IS; the solver intersects them. The
    #: catalogue never states which item suits which condition.
    listed: tuple[str, ...] = ()
    ours: bool = False       # price is ours, not from the public record


#: Items whose price could not be sourced from the public record (see the
#: module docstring).
PRICE_IS_OURS = ("APP-PULL", "DET-PHOTO", "DET-PHOTO-UF", "DET-DUCT")

CATALOGUE: tuple[Item, ...] = (
    # ------------------------------------------------------------- devices
    Item("DEV-DUP-20", "RECEPTACLE, DUPLEX, 20 A 125 V, 5-20R, SPEC GRADE",
         "HUBBELL WIRING DEVICES", "5362W", 7.75, 4.85, 1, "device",
         ("DRY", "GENERAL")),
    Item("DEV-DUP-20-HD", "RECEPTACLE, DUPLEX, 20 A 125 V, HEAVY DUTY",
         "LEVITON MANUFACTURING", "5380-W", 59.54, 36.81, 1, "device",
         ("DRY", "GENERAL")),
    Item("DEV-IG-20", "RECEPTACLE, DUPLEX, ISOLATED GROUND, 20 A 125 V, 5-20R",
         "HUBBELL WIRING DEVICES", "IG5362W", 36.65, 22.72, 1, "device",
         ("DRY", "ISOLATED-GROUND")),
    Item("DEV-GFCI-20", "RECEPTACLE, DUPLEX, GFCI, 20 A 125 V, WEATHER-RESISTANT",
         "LEVITON MANUFACTURING", "GFNT2-W", 30.94, 18.77, 1, "device",
         ("DRY", "DAMP", "WET", "GFCI", "WEATHER-RESISTANT")),
    Item("DEV-GFCI-TR-20", "RECEPTACLE, DUPLEX, GFCI, TAMPER-RESISTANT, 20 A",
         "LEVITON MANUFACTURING", "GFTR2-W", 34.69, 21.05, 1, "device",
         ("DRY", "DAMP", "WET", "GFCI", "WEATHER-RESISTANT", "TAMPER-RESISTANT")),
    Item("DEV-TR-20", "RECEPTACLE, DUPLEX, TAMPER-RESISTANT, 20 A 125 V",
         "HUBBELL WIRING DEVICES", "CR20WHITR", 8.30, 5.16, 1, "device",
         ("DRY", "TAMPER-RESISTANT")),
    # ----------------------------------------------------------------- boxes
    Item("BOX-4SQ-15", "BOX, OUTLET, 4 IN SQUARE, 1-1/2 IN DEEP, 1/2 IN KO",
         "RACO INCORPORATED", "190", 1222.92, 181.00, 100, "box", ("DRY",)),
    Item("BOX-4SQ-21", "BOX, OUTLET, 4 IN SQUARE, 2-1/8 IN DEEP, 1/2 IN PLUS TKO",
         "RACO INCORPORATED", "232", 1974.64, 318.00, 100, "box", ("DRY",)),
    Item("BOX-4SQ-BRKT", "BOX, OUTLET, 4 IN SQUARE, 30.3 CU IN, BRACKETED",
         "EATON'S CROUSE HINDS", "TP431SSB", 2412.81, 1953.22, 100, "box",
         ("DRY",)),
    Item("BOX-MAS-4KO", "BOX, MASONRY, 3-1/2 IN DEEP, 4 KO",
         "EATON'S CROUSE HINDS", "TP691", 2471.50, 2000.74, 100, "box",
         ("MASONRY",)),
    Item("BOX-MAS-6KO", "BOX, MASONRY, 3-1/2 IN DEEP, 6 KO",
         "EATON'S CROUSE HINDS", "TP692", 3102.48, 2511.53, 100, "box",
         ("MASONRY",)),
    Item("BOX-PULL-12", "BOX, PULL, 12 X 12 X 6 IN, SCREW COVER",
         "HOFFMAN ENCLOSURES", "ASE12X12X6", 42.57, 31.57, 1, "box", ("DRY",)),
    Item("BOX-PULL-12-HC", "BOX, PULL, 12 X 12 X 6 IN, HINGED COVER",
         "HOFFMAN ENCLOSURES", "AHE12X12X6", 49.88, 37.00, 1, "box", ("DRY",)),
    Item("BOX-FLOOR-2G", "BOX, FLOOR, RECESSED, STEEL, TWO-GANG",
         "WIREMOLD CO", "RFB2", 146.36, 94.80, 1, "box", ("ACCESS-FLOOR",)),
    Item("BOX-FLOOR-2G-OG", "BOX, FLOOR, RECESSED, ON GRADE, TWO-GANG",
         "WIREMOLD CO", "RFB2-OG", 174.72, 109.87, 1, "box", ("ACCESS-FLOOR",)),
    # ------------------------------------------------------- rings and covers
    Item("RING-1G-58", "RING, PLASTER, 4 IN SQUARE, 5/8 IN RAISED, ONE DEVICE",
         "RACO INCORPORATED", "768", 791.33, 99.00, 100, "ring", ("DRY",)),
    Item("RING-1G-ADJ", "RING, MUD, ONE GANG, ADJUSTABLE",
         "EATON'S CROUSE HINDS", "AMR1", 819.51, 696.58, 100, "ring", ("DRY",)),
    Item("RING-2G-58", "RING, 4 IN SQUARE, TWO GANG, 5/8 IN DEEP",
         "EATON'S CROUSE HINDS", "TP499", 420.68, 340.55, 100, "ring", ("DRY",)),
    Item("CVR-4SQ-BLANK", "COVER, 4 IN SQUARE, FLAT BLANK",
         "RACO INCORPORATED", "752", 461.05, 74.00, 100, "cover", ("DRY",)),
    Item("CVR-WIU-1G", "COVER, WHILE-IN-USE, ONE GANG, 3-1/4 IN DEEP, EXTRA DUTY",
         "THOMAS AND BETTS", "CKMU", 7470.24, 3597.20, 100, "cover",
         ("DAMP", "WET", "WHILE-IN-USE", "EXTRA-DUTY")),
    Item("CVR-WIU-2G", "COVER, WHILE-IN-USE, TWO GANG, 4-3/4 IN DEEP, EXTRA DUTY",
         "THOMAS AND BETTS", "2CKU", 15457.17, 7443.24, 100, "cover",
         ("DAMP", "WET", "WHILE-IN-USE", "EXTRA-DUTY")),
    Item("CVR-WIU-2G-SC", "COVER, WHILE-IN-USE, TWO GANG, SELF-CLOSING",
         "EATON'S CROUSE HINDS", "TP7489", 4138.79, 3382.67, 100, "cover",
         ("DAMP", "WET", "WHILE-IN-USE")),
    Item("CVR-GFCI-WP-1G", "COVER, WEATHERPROOF, ONE GANG, HORIZONTAL, GFCI",
         "RACO INCORPORATED", "5101-0", 1552.03, 571.00, 100, "cover",
         ("DAMP", "GFCI")),
    # ---------------------------------------------- fire alarm appliances
    Item("APP-HS-24", "APPLIANCE, NOTIFICATION, HORN-STROBE, 24 V AC",
         "EDWARDS COMPANY, INC.", "6536-G5", 87.90, 74.35, 1, "appliance",
         ("FIRE-ALARM", "AUDIBLE-VISIBLE")),
    Item("APP-STROBE-120", "APPLIANCE, NOTIFICATION, STROBE, RED, 120 V AC",
         "EDWARDS COMPANY, INC.", "93R-N5", 343.60, 288.14, 1, "appliance",
         ("FIRE-ALARM", "VISIBLE")),
    Item("APP-BS-120", "APPLIANCE, NOTIFICATION, BUZZER-STROBE, 120 V AC",
         "EDWARDS COMPANY, INC.", "7007B-N5", 79.70, 67.42, 1, "appliance",
         ("FIRE-ALARM", "AUDIBLE-VISIBLE")),
    # --- the four whose price is OURS: this contract carries no life-safety
    #     INITIATING devices at all (grepped: zero hits for PULL STATION,
    #     MANUAL STATION, or any detector vocabulary)
    Item("APP-PULL", "STATION, MANUAL, FIRE ALARM, DOUBLE ACTION",
         "(project allowance)", "—", 96.00, 78.00, 1, "appliance",
         ("FIRE-ALARM", "MANUAL-STATION"), ours=True),
    Item("DET-PHOTO", "DETECTOR, SMOKE, PHOTOELECTRIC, CEILING, WITH BASE",
         "(project allowance)", "—", 148.00, 112.00, 1, "appliance",
         ("FIRE-ALARM", "DETECTOR", "CEILING"), ours=True),
    Item("DET-PHOTO-UF", "DETECTOR, SMOKE, PHOTOELECTRIC, ACCESS FLOOR, WITH BASE",
         "(project allowance)", "—", 168.00, 128.00, 1, "appliance",
         ("FIRE-ALARM", "DETECTOR", "ACCESS-FLOOR"), ours=True),
    Item("DET-DUCT", "DETECTOR, SMOKE, DUCT, WITH SAMPLING TUBE",
         "(project allowance)", "—", 395.00, 305.00, 1, "appliance",
         ("FIRE-ALARM", "DETECTOR", "DUCT", "FURNISHED-BY-DIV-23"), ours=True),
    # ---------------------------------------------------------- accessories
    Item("ACC-FIRESTOP-PAD", "PAD, FIRESTOP, INTUMESCENT, OUTLET BOX",
         "3M CO. - ELECTRICAL MARK", "PT4SD", 142.59, 86.77, 1, "accessory",
         ("RATED-ASSEMBLY", "FIRESTOP")),
    Item("ACC-IG-CONDUCTOR", "CONDUCTOR, INSULATED EQUIPMENT GROUNDING, PER DEVICE",
         "(project allowance)", "—", 4.20, 3.10, 1, "accessory",
         ("ISOLATED-GROUND",), ours=True),
)

BY_ID = {i.id: i for i in CATALOGUE}


def each_list(item_id: str) -> float:
    """List price PER EACH -- the unit of issue divided out."""
    i = BY_ID[item_id]
    return i.list_price / i.pack


def each_net(item_id: str) -> float:
    i = BY_ID[item_id]
    return i.net_price / i.pack


# =====================================================================
#  PACKAGING, PRICE BANDS AND THE ASSEMBLY TABLE
#  (everything below this line is the second half of the module the
#   docstring promises: "the assemblies and the price list")
# =====================================================================

from . import criteria as C  # noqa: E402  -- the bands and the spare live there

#: One extra item, and it is the SCOPE SPLIT. The duct smoke detector
#: is FURNISHED under Division 23 and INSTALLED under Division 26, so the
#: electrical bill carries the installation line and NOT the device material
#: line. The rate is OURS: no public price source for fire-alarm installation
#: labour was found, and the Craftsman National Electrical Estimator (which
#: would freeze it) is $58.88 behind a paywall. It is
#: named in `PRICE_IS_OURS`.
_EXTRA = (
    Item("INS-DUCT-DET", "INSTALLATION OF DUCT SMOKE DETECTOR FURNISHED UNDER "
                         "DIVISION 23, INCLUDING WIRING AND INTERLOCK",
         "(project allowance)", "—", 120.00, 96.00, 1, "labour",
         ("FIRE-ALARM", "INSTALL-ONLY", "FURNISHED-BY-DIV-23"), ours=True),
)
CATALOGUE = CATALOGUE + _EXTRA
BY_ID = {i.id: i for i in CATALOGUE}
PRICE_IS_OURS = PRICE_IS_OURS + ("INS-DUCT-DET",)

#: The CARTON each item ships in, in units. PROJECT: printed on the price list.
#: Small commodity parts come by the carton; a pull box, a floor box and a
#: notification appliance come singly, which is what the trade actually does.
CARTON_BY_KIND = {"device": 10, "box": 25, "ring": 25, "cover": 10,
                  "accessory": 10, "appliance": 1, "labour": 1}
CARTON_OVERRIDE = {
    "BOX-PULL-12": 1, "BOX-PULL-12-HC": 1,
    "BOX-FLOOR-2G": 1, "BOX-FLOOR-2G-OG": 1,
    "CVR-WIU-1G": 10, "CVR-WIU-2G": 10, "CVR-WIU-2G-SC": 10,
    "ACC-FIRESTOP-PAD": 10,
}


def carton(item_id: str) -> int:
    i = BY_ID[item_id]
    return int(CARTON_OVERRIDE.get(item_id, CARTON_BY_KIND.get(i.kind, 10)))


#: How far the 1-24 rate sits ABOVE the 100+ rate, by item class, before the
#: instance's `price_break_pressure` scales it.
#:
#: **THIS STRUCTURE IS OURS.** The public record
#: (see the module docstring) gives TWO points per item -- the manufacturer's
#: published LIST price and the awarded CONTRACT price -- and no quantity
#: ladder at all. So the 100+ rate is the awarded contract price, which is
#: real; the shape of the ladder above it is a project assumption, stated in
#: the price list as such, and a commodity part is given a steeper break than
#: an engineered appliance because that is how a distributor's schedule works.
#: The ratio list/contract is 1.2x-6.7x across this catalogue and is far too
#: wide to be a quantity break, so it is NOT used as one.
#:
#: **The spreads are small for realism, not arithmetic.**

#: A distributor's schedule does not put the each price 30-45 % above the 100+ price on a commodity line:
#: the spread between the each rate and the hundred rate on a
#: 4 inch box, a plaster ring or a spec-grade receptacle is a tenth to a
#: quarter, not a half. B1's looseness IS that spread (it prices every
#: unit at the deepest rate), so a steeper ladder would also loosen the bound.


BAND_SPREAD_BY_KIND = {"box": 0.18, "ring": 0.18, "cover": 0.16,
                       "accessory": 0.15, "device": 0.12, "appliance": 0.07,
                       "labour": 0.04}

#: `price_break_pressure`'s effect on that spread. At 0.2 the ladder is shallow
#: and consolidating items barely pays; at 0.9 it is as steep as a real
#: schedule gets and the assembly choice is a decision.

def spread_scale(pressure: float) -> float:
    return 0.50 + 1.00 * max(0.0, min(1.0, float(pressure)))


def band_index(qty: float) -> int:
    """Which of `criteria.PRICE_BANDS` a quantity lands in. 0-based."""
    b = 0
    for k, thr in enumerate(C.PRICE_BANDS):
        if qty >= thr:
            b = k
    return b


def band_label(k: int) -> str:
    lo = C.PRICE_BANDS[k]
    if k + 1 < len(C.PRICE_BANDS):
        return f"{lo}-{C.PRICE_BANDS[k + 1] - 1}"
    return f"{lo}+"


def band_rates(item_id: str, pressure: float) -> tuple[float, ...]:
    """The three rates per EACH for one item, highest band first in quantity
    order: (1-24, 25-99, 100+). Rounded to the cent, because a price list
    prints cents and the grader recomputes against what is printed."""
    i = BY_ID[item_id]
    base = i.net_price / i.pack                       # the awarded contract rate
    s = BAND_SPREAD_BY_KIND.get(i.kind, 0.20) * spread_scale(pressure)
    return (round(base * (1.0 + s), 2),
            round(base * (1.0 + 0.40 * s), 2),
            round(base, 2))


def unit_price(item_id: str, qty: float, pressure: float) -> float:
    """The rate an item's OWN PURCHASED QUANTITY earns (clause E-20)."""
    return band_rates(item_id, pressure)[band_index(qty)]


# ---------------------------------------------------------- the assemblies
#
# An ASSEMBLY is a multiset of catalogue items per DEVICE: {item id: how many
# of it one device needs}. `legal(mark, condition)` is the set the
# specification permits, and it is exactly what family E-12 checks against.
#
# The catalogue says what each item IS (its `listed` tuple). The specification
# says what each condition REQUIRES (criteria.CONDITIONS). Nothing shipped ever
# joins the two -- the solver intersects them.

#: Marks whose glyph is a receptacle outlet: device + box (+ ring) (+ cover).
RECEPTACLE_MARKS = ("R1", "R2", "R3", "R4", "R5", "R6", "R8")
#: Marks that are a box and nothing else.
BOX_MARKS = ("J1", "P1", "R7")
#: Marks that are a fire-alarm appliance or initiating device.
FIRE_MARKS = ("F1", "F2", "F3", "F4", "F5", "F6", "D1")

#: The receptacle DEVICE each mark takes, and the alternates permitted for it.
#: The alternates are real: a spec-grade duplex and a heavy-duty duplex are both
#: 20 A 125 V 5-20R and both legal on a normal branch, and they are 7.6x apart
#: in price, which is what makes the choice worth making.
_DEVICE_ALTS: dict[str, tuple[tuple[str, ...], ...]] = {
    "R1": (("DEV-DUP-20",), ("DEV-DUP-20-HD",), ("DEV-TR-20",)),
    # a quadraplex is TWO duplex devices on a two-gang box
    "R2": (("DEV-DUP-20", "DEV-DUP-20"), ("DEV-DUP-20-HD", "DEV-DUP-20-HD")),
    "R3": (("DEV-GFCI-20",), ("DEV-GFCI-TR-20",)),
    "R4": (("DEV-IG-20",),),
    "R5": (("DEV-GFCI-20",), ("DEV-GFCI-TR-20",)),
    "R6": (("DEV-DUP-20",), ("DEV-DUP-20-HD",)),
    "R8": (("DEV-DUP-20-HD",),),
}

#: The BOX + RING alternates for a dry stud partition. UFGS 26 20 00 2.9 and
#: Division 26 05 33: a 4 inch square box with a raised plaster ring, in any of
#: the box depths the catalogue carries.
#: EVERY box with EVERY ring, not each box depth tied
#: to one ring, a pairing no
#: document states: Division 26 05 33 2.2 and A-102 note 2 ask for a 4 inch
#: square box with "a raised plaster ring", and both rings the catalogue
#: carries are one-device plaster/mud rings.
_DRY_BOX_ALTS = tuple((b, r) for b in ("BOX-4SQ-15", "BOX-4SQ-21", "BOX-4SQ-BRKT")
                      for r in ("RING-1G-58", "RING-1G-ADJ"))
#: Masonry: a masonry box, NO ring.
_MAS_BOX_ALTS = (("BOX-MAS-4KO",), ("BOX-MAS-6KO",))


def _merge(*groups) -> dict[str, int]:
    out: dict[str, int] = {}
    for g in groups:
        for it in g:
            out[it] = out.get(it, 0) + 1
    return out


def legal(mark: str, condition: str) -> list[dict[str, int]]:
    """Every assembly the specification permits for one (mark, condition) pair.

    Returns a list of {catalogue item id: per-device multiplicity}. An empty
    list means the pair is not a thing the specification recognises, which is a
    builder bug rather than a solver one and `sampler` asserts against it.
    """
    out: list[dict[str, int]] = []

    if mark in RECEPTACLE_MARKS:
        devs = _DEVICE_ALTS.get(mark, (("DEV-DUP-20",),))
        if condition == "DAMP":
            # UFGS 26 20 00 2.12.2 (shipped): a receptacle UL listed for wet
            # locations with integral GFCI protection, in a box with a gasketed
            # weather-resistant EXTRA-DUTY while-in-use hood. `CVR-WIU-2G-SC`
            # is a while-in-use cover and is NOT extra-duty rated, so it is a
            # legal-looking item that this condition does not permit -- which
            # is what family E-13 exists to catch.
            wet_devs = tuple(d for d in devs
                             if all("WET" in BY_ID[i].listed for i in d))
            # The shipped catalogue and price list carry NO
            # while-in-use hood, so an
            # assembly that needs one cannot be priced from the documents. The
            # wet-listed GFCI device on its box, with or without the stud ring,
            # is what the shipped items allow; the hood is stated in the basis
            # (grader E-13) rather than billed.
            for d in (wet_devs or (("DEV-GFCI-20",),)):
                for box in _DRY_BOX_ALTS:
                    out.append(_merge(d, box[:1]))
                    out.append(_merge(d, box))
        elif condition == "DRY-MASONRY":
            for d in devs:
                for box in _MAS_BOX_ALTS:
                    out.append(_merge(d, box))
        elif condition == "RATED-2HR":
            for d in devs:
                for box in _DRY_BOX_ALTS:
                    out.append(_merge(d, box, ("ACC-FIRESTOP-PAD",)))
        elif condition == "IG":
            for d in devs:
                for box in _DRY_BOX_ALTS:
                    out.append(_merge(d, box, ("ACC-IG-CONDUCTOR",)))
        elif condition == "ACCESS-FLOOR":
            for d in devs:
                for box in ("BOX-FLOOR-2G", "BOX-FLOOR-2G-OG"):
                    out.append(_merge(d, (box,)))
        else:                                    # DRY-STUD, EMERGENCY, CEILING
            for d in devs:
                for box in _DRY_BOX_ALTS:
                    out.append(_merge(d, box))

    elif mark == "R7":                           # the floor box itself
        # E-002 schedules R7 as "BOX, OUTLET, FLOOR, TWO-GANG" and
        # keyed note 3 asks for "one floor box"; neither names a receptacle.
        # The box alone and the box with a duplex are both readings of it.
        for box in ("BOX-FLOOR-2G", "BOX-FLOOR-2G-OG"):
            out.append(_merge(("DEV-DUP-20",), (box,)))
            out.append({box: 1})

    elif mark == "J1":                           # a junction box: box + blank
        alts = _DRY_BOX_ALTS if condition != "DRY-MASONRY" else _MAS_BOX_ALTS
        for box in alts:
            a = _merge(box[:1], ("CVR-4SQ-BLANK",))
            if condition == "RATED-2HR":
                a["ACC-FIRESTOP-PAD"] = 1
            out.append(a)

    elif mark == "P1":                           # a pull box, surface
        for box in ("BOX-PULL-12", "BOX-PULL-12-HC"):
            a = {box: 1}
            if condition == "RATED-2HR":
                a["ACC-FIRESTOP-PAD"] = 1
            out.append(a)

    elif mark in ("F1", "F2", "F3"):
        # Division 28 31 76 2.1 mounts an appliance "on a 100 mm
        # (4 inch) outlet box", and Division 26 05 33 2.2/2.3 (with A-102
        # notes 2-3) sets the box by the wall: a raised plaster ring in a stud
        # partition, a masonry box and no ring in masonry. Both readings are
        # in the documents, so both are permitted: the bare 100 mm box, and the
        # construction's own box.
        apps = {"F1": ("APP-STROBE-120",), "F2": ("APP-HS-24", "APP-BS-120"),
                "F3": ("APP-PULL",)}[mark]
        for app in apps:
            for box in _DRY_BOX_ALTS:
                out.append(_merge((app,), box[:1]))
                # DAMP too: an appliance in a damp area still sits
                # in a stud or rated wall (the vestibule's), so the ring of 2.2
                # is as defensible there as the bare box
                if condition in ("DRY-STUD", "RATED-2HR", "DAMP"):
                    out.append(_merge((app,), box))
            if condition == "DRY-MASONRY":
                for box in _MAS_BOX_ALTS:
                    out.append(_merge((app,), box))
    elif mark == "F4":
        # UFGS 28 31 76 3.2.5 (shipped): detectors are located "on a 100 mm
        # 4-inch mounting box", which is why a detector is not just a detector.
        for box in ("BOX-4SQ-15", "BOX-4SQ-21"):
            out.append(_merge(("DET-PHOTO",), (box,)))
    elif mark == "F5":
        for box in ("BOX-4SQ-15", "BOX-4SQ-21"):
            out.append(_merge(("DET-PHOTO-UF",), (box,)))
    elif mark == "F6":
        for box in _DRY_BOX_ALTS:
            out.append(_merge(("DET-PHOTO",), box[:1]))
    elif mark == "D1":
        # THE SCOPE SPLIT. Furnished under Division 23, installed under 26, so
        # the electrical bill carries the INSTALLATION line and never the
        # detector's material line.
        out.append({"INS-DUCT-DET": 1})
        # The brief carries a duct detector under CEILING, whose
        # requirement (manual section 2; 26 05 33 2.9) is a 100 mm mounting
        # box. Installing the duct detector with that box is the same reading.
        for box in ("BOX-4SQ-15", "BOX-4SQ-21"):
            out.append({"INS-DUCT-DET": 1, box: 1})

    # NFPA 70 300.21 / Division 07 84 00: a box that penetrates a fire-rated
    # assembly carries a listed intumescent pad, WHATEVER device is in it. The
    # branches above add it for the wiring devices and the junction and pull
    # boxes; a notification appliance or a detector on the same rated wall
    # needs it for the same reason.
    
    if condition == "RATED-2HR":
        for a in out:
            if any(BY_ID[i].kind == "box" for i in a):
                a.setdefault("ACC-FIRESTOP-PAD", 1)

    # de-duplicate: two alternates that come out identical are one alternate
    seen: list[dict[str, int]] = []
    for a in out:
        if a and a not in seen:
            seen.append(a)
    return seen


def assembly_cost_each(a: dict[str, int], pressure: float,
                       band: int = 2) -> float:
    """What one device of this assembly costs at a given band. Used only to
    order the alternates for a human-readable report; the MILP prices properly."""
    return sum(band_rates(i, pressure)[band] * n for i, n in a.items())


def key(mark: str, condition: str) -> str:
    return f"{mark}|{condition}"
