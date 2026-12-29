"""Constraint-register scoring. A row matches a requirement when its document matches an
alias, its clause matches the clause pattern (searched in the clause cell, and in document + clause), and where values are
listed, the value / requirement text contains one of them. Extra rows are neutral; rows citing superseded documents
(IEDS Rev 2, Amendment 0001, Rev C settings, Mod 2 as the governing rate basis) are counted as wrong rows. No floor, no cap.
"""
from __future__ import annotations

import re

UFC550 = r"3[-\s]?550[-\s]?01"
UFC520 = r"3[-\s]?520[-\s]?01"
UFC501 = r"3[-\s]?501[-\s]?01"
UFC740 = r"3[-\s]?740[-\s]?05"
UFS701 = r"3[-\s]?701[-\s]?01"
UFGS_UG = r"33\s?71\s?02"
UFGS_IN = r"26\s?20\s?00"
IEDS = r"IEDS|Installation Electrical Design Standard"
CFR1926 = r"1926|Subpart\s*P|OSHA"
CFR1 = r"29\s*C\.?F\.?R\.?\s*(Part\s*)?1\b|29\s*CFR\s*1\.6|Part\s*1\b"
EP = r"1110[-\s]?1[-\s]?8"
SUB = r"SUB[-\s]?33\s?71\s?02[-\s]?07|[Ss]ubmittal|Cordillera"
SETTINGS = r"[Ss]ettings|[Pp]rotective [Dd]evice"
SUE = r"SUE|[Uu]tility [Ss]urvey"
P405 = r"P-?405|[Ll]abor[- ]?[Uu]nit|PCEC"
RFP = r"01\s?11\s?00|RFP|FA4610|Section 01"
OUT = ["C01", "C02", "C03", "C04", "C06", "C07"]
ALL = OUT + ["C05"]

# id, document regex, clause regex, values (None = no check), hard, items bound, description
REQS = [
    ("R01", UFC550, r"3-11\.2\.1", None, True, OUT, "Concrete encasement of primary conduits between structures / equipment"),
    ("R02", UFC550, r"3-11\.3(\.1)?", None, True, OUT, "Direct-buried wiring not authorized for core distribution"),
    ("R03", UFC550, r"3-11\.4(\.1)?", None, True, OUT, "Directional bore only for listed crossings, not solely on cost"),
    ("R04", UFC550, r"3-11\.1\.1", None, True, OUT, "Underground in congested industrial and crane areas"),
    ("R05", UFC550 + "|" + IEDS, r"3-11\.2\.2|\b4\.8\b", [r"1/3|33|third", 18, 24], True, OUT, "EB-20, spares 1/3, cover 18/24 in"),
    ("R06", UFC550, r"3-11\.6", [400, 600], True, OUT, "Underground structure locations and spacing"),
    ("R07", UFC550, r"3-11\.5\.5", [50, 200], True, OUT, "Air Force manhole distances from paving and fueling points"),
    ("R08", UFC550 + "|" + IEDS, r"B-1(\.1)?|App(endix)?\.?\s*B|\b4\.7\b", [120, 48, 30], True, OUT, "Bore cover and fill"),
    ("R09", UFC550 + "|" + IEDS, r"B-2\.1|\b4\.6\b", [25], True, OUT, "Bores excluded from governing ampacity up to 25 %"),
    ("R10", UFGS_UG, r"3\.7\.8\.1", [5, 12], True, OUT, "Encasement under paving and rail, extensions"),
    ("R11", UFGS_UG + "|" + IEDS, r"3\.7\.4|\b4\.5\b", [50], True, ["C07"], "Jacked RGS / jack-and-sleeve under rail"),
    ("R12", UFGS_UG, r"3\.7\.9", None, True, OUT, "Duct encased in concrete; cover; reinforcement"),
    ("R13", UFGS_UG + "|" + UFC501, r"3\.3|3-2\.11", None, True, ALL, "Pulling tension / sidewall pressure calculations"),
    ("R14", IEDS, r"\b1\.3\b", None, True, ALL, "Order of precedence"),
    ("R15", IEDS, r"\b2\.2\b", None, True, ALL, "Design current = protective device pickup"),
    ("R16", IEDS, r"\b2\.3\b", [100, 75], True, ALL, "Load factor 100 % F1/F2, 75 % others"),
    ("R17", IEDS, r"\b4\.3\b", [50], True, OUT, "No open cut of roads; bore limits; paving extensions"),
    ("R18", IEDS, r"\b4\.4\b", [20], True, ["C01", "C02", "C03", "C06"], "Bus A / bus B separation"),
    ("R19", IEDS, r"\b4\.9\b", None, True, ["C04", "C06"], "Overhead spans, poles, guys"),
    ("R20", IEDS + "|" + UFC550, r"\b4\.10\b|3-11\.5", None, True, OUT, "Underground structures"),
    ("R21", IEDS + "|" + CFR1926, r"\b4\.12\b|652|App(endix)?\.?\s*[AB]", [5], True, OUT, "Protective systems 5 ft; soil type"),
    ("R22", CFR1926, r"App(endix)?\.?\s*B|B-1|652\(b\)", [r"1\s*1/2|1\.5", r"3/4|0\.75"], True, OUT, "Maximum allowable slopes by soil type"),
    ("R23", IEDS, r"\b4\.13\b", [5, 12], True, OUT, "Existing utility separation"),
    ("R24", SUB, r".*", [600], True, ALL, "Approved submittal sidewall bearing pressure 600 lb/ft"),
    ("R25", SETTINGS, r".*", [640], True, ["C01"], "Settings schedule Rev D F1 pickup 640 A"),
    # Bound to every item whose route the W-12 correction
    # governs (evaluate.W12_ITEMS, S14), not only C01 / C02
    ("R26", SUE, r".*", [56], True, ["C01", "C02", "C04", "C07"], "SUE depth of W-12 governs"),
    ("R27", UFC520, r"3-1|Table\s*3-1|328|392", None, True, ["C05"], "MV cable indoors in raceway or enclosed tray"),
    ("R28", UFGS_IN, r"3\.1\.8", [10, 4, 12], True, ["C05"], "Cable tray at fire partitions"),
    ("R29", UFGS_IN, r"3\.1\.6(\.2)?", None, True, ["C05"], "EMT restrictions"),
    ("R30", IEDS, r"\b5\.[123]\b", None, True, ["C05"], "Building distribution: space, penetrations, supports"),
    ("R31", CFR1, r"1\.6", [10], True, ALL, "Wage determination modifications effective 10 days before bid opening"),
    ("R32", EP, r"3\.9|3\.10", [10], True, ALL, "Equipment fuel and FOG adjustment"),
    ("R33", UFC740, r"11-2(\.[12])?", None, True, ALL, "Weighted guidelines profit"),
    ("R34", UFC740 + "|" + UFS701, r"13-4|Table\s*4-2", None, True, ALL, "Escalation to midpoint with SPI factors"),
    ("R35", UFS701, r"4-1(\.1)?", None, True, ALL, "Area cost factor not applied to detailed estimates"),
    ("R36", P405, r".*", [67, 80], True, ALL, "Labor-unit production efficiency conversion"),
    ("R37", RFP, r"3\.6|3\.[2-5]|Part\s*3", [9.5, 4.5, 5.7], True, ALL, "Roll-up percentages"),
    ("R40", IEDS + "|" + SETTINGS, r"\b2\.4\b|[Ss]hort[- ]circuit|[Ff]ault", [16.5, 14.2, 15.8, 0.5], True, ALL, "Cable short-circuit withstand for the backup clearing time"),
    ("R41", IEDS + r"|TS-?24-?0117|[Tt]ree [Ss]urvey", r"\b4\.14\b|[Tt]ree|TPZ", [1, 48], True, OUT, "Tree protection zones: 1 ft per inch DBH; bores beneath at 48 in"),
    ("R38", UFC740, r"13-3\.2", None, False, ALL, "SIOH application"),
    ("R39", RFP, r"3\.7|take-?off", None, False, ALL, "Take-off conventions"),
]
WRONG = [(IEDS, r"Rev(\.|ision)?\s*2\b", "IEDS Rev 2 (superseded)"), (RFP, r"Amend(ment)?\s*0*1\b|Amd\.?\s*0*1\b", "Amendment 0001 (superseded)"),
         (SETTINGS, r"Rev(\.|ision)?\s*C\b", "settings Rev C (superseded)")]


_WORD_NUM = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
             "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
_VULGAR = {"½": ".5", "¼": ".25", "¾": ".75"}


def _normalise_numbers(text):
    """Word numerals and vulgar fractions as digits ("ten days" -> "10 days", "1½:1" -> "1.5:1", "¾:1" -> "0.75:1")."""
    t = str(text)
    for ch, dec in _VULGAR.items():
        t = re.sub(r"(\d)\s*" + ch, lambda mm, dec=dec: mm.group(1) + dec, t)
        t = t.replace(ch, "0" + dec)
    return re.sub(r"\b(" + "|".join(_WORD_NUM) + r")\b", lambda mm: str(_WORD_NUM[mm.group(1).lower()]), t, flags=re.I)


def _num_hit(text, v):
    # a value written in words or with a vulgar fraction counts; the digit reading is always tried first
    return _num_hit_digits(text, v) or _num_hit_digits(_normalise_numbers(text), v)


def _num_hit_digits(text, v):
    if isinstance(v, str):
        return re.search(v, text, re.I) is not None
    for m in re.findall(r"-?\d+(?:\.\d+)?", text.replace(",", "")):
        try:
            f = float(m)
        except ValueError:
            continue
        if abs(f - v) <= max(0.01 * abs(v), 1e-9):
            return True
    return False


def score(rows):
    rows = rows or []
    matched = {r[0]: False for r in REQS}
    wrong = []
    for row in rows:
        doc = str(row.get("document") or "")
        clause = str(row.get("clause") or "")
        body = f"{row.get('requirement') or ''} {row.get('value') or ''}"
        hay_clause = f"{clause} || {doc} {clause}"
        for rid, dre, cre, vals, hard, items, _ in REQS:
            if matched[rid]:
                continue
            if not re.search(dre, doc + " " + clause, re.I):
                continue
            if not re.search(cre, hay_clause, re.I):
                continue
            if vals and not any(_num_hit(body + " " + clause, v) for v in vals):
                continue
            matched[rid] = True
        for dre, cre, kind in WRONG:
            if re.search(dre, doc, re.I) and re.search(cre, doc + " " + clause, re.I):
                wrong.append(kind)
    hard = [r for r in REQS if r[4]]
    missing_by_item = {}
    for rid, _, _, _, h, items, _ in REQS:
        if h and not matched[rid]:
            for it in items:
                missing_by_item.setdefault(it, []).append(rid)
    return {"matched": matched, "recall_hard": sum(matched[r[0]] for r in hard) / len(hard),
            "missing_by_item": missing_by_item, "missing_hard": [r[0] for r in hard if not matched[r[0]]],
            "wrong_rows": len(wrong), "wrong_row_kinds": sorted(set(wrong)), "rows_filed": len(rows)}
