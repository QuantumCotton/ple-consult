#!/usr/bin/env python3
"""Design-basis program checks D1-D3 (program first, judge last).

design_basis.md must embed one fenced ```json block:
{"packages": {"<pkg>": {"issue_state", "change_number", "overflow_option", "revision_layers",
                        "n_bundles", "production_days", "delay_days", "backcheck_window_days",
                        "ledger": {...}, "title_block_defects": [{"sheet","defect"}]}},
 "governing_standards": [...], "rejected_standards": [...],
 "rate_parameters": {"production_start", "sheets_per_day", "days_per_bundle"},
 "void_markups": [{"comment_id", "reason"}]}
The narrative around it carries the judged items J1-J3.
"""
from __future__ import annotations

import json
import re

# ------------------------------------------------------------------------------------------
# D1 names the governing and rejected documents.  A document is identified by WHAT IT IS, not by
# one spelling of its name.



# Each entry is (label, name patterns - ALL must appear somewhere in the list, release tokens -
# at least one must appear).  Matching is on the punctuation-normalised text of the whole list.

_CAD_NAME = r"\b(?:cad|computer[\s-]?aided[\s-]?design)\b"
GOVERNING = [
    ("A/E/C CAD Standard R6.2", (_CAD_NAME, r"\bstandard"), ("6.2",)),
    ("A/E/C Graphics Standard R2.2", (r"\bgraphics\b", r"\bstandard"), ("2.2",)),
    ("FC 1-300-09N (2024)", (r"\bfc\b", r"1[\s-]?300[\s-]?09n"), ("2024",)),
]
REJECTED = [
    ("A/E/C CAD Standard R6.0", (_CAD_NAME, r"\bstandard"), ("6.0", "tr-12-6", "tr 12 6")),
    ("UFC 1-300-09N (2005)", (r"\bufc\b", r"1[\s-]?300[\s-]?09n"), ("2005",)),
    ("GSA PBS CAD Standards", (r"\b(?:gsa|pbs)\b",), ()),
]


def _norm_names(items) -> str:
    """Punctuation-normalised text of a name list, the same normalisation register_check uses so
    the two modules agree on what counts as naming a document."""
    t = " | ".join(str(x) for x in (items or [])).lower().replace("\u00a7", " ")
    t = re.sub(r"[_/\\,;:()\[\]{}\"\'*]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def extract_block(md: str):
    for m in re.finditer(r"```json\s*(.*?)```", md or "", re.S):
        try:
            return json.loads(m.group(1)), ""
        except Exception:                                        # noqa: BLE001
            continue
    return None, "no parseable ```json basis block found"


def _has(items, needles):
    txt = " | ".join(str(x).upper() for x in (items or []))
    return all(n.upper() in txt for n in needles)


def _named(items, entry) -> bool:
    """True when the list names the document `entry` describes, at the release it describes."""
    _label, names, releases = entry
    txt = _norm_names(items)
    if not all(re.search(n, txt) for n in names):
        return False
    return (not releases) or any(re.search(re.escape(r.lower()).replace(r"\ ", r"\s+"), txt)
                                 for r in releases)


def check_d1(basis) -> bool:
    """The governing standards are named at the right release, and the superseded release, the
    cancelled criteria document and the owner legacy standard are named as NOT governing."""
    if not isinstance(basis, dict):
        return False
    g = basis.get("governing_standards")
    r = basis.get("rejected_standards")
    if not isinstance(g, list) or not isinstance(r, list):
        return False
    return all(_named(g, n) for n in GOVERNING) and all(_named(r, n) for n in REJECTED) \
        and not any(_has([x], ("6.0",)) for x in g) and not any(_has([x], ("2005",)) for x in g)


def check_d2(basis, truth) -> bool:
    """The production parameters the basis says it used are the ones the shipped rate schedule
    publishes."""
    if not isinstance(basis, dict):
        return False
    rp = basis.get("rate_parameters")
    if not isinstance(rp, dict):
        return False
    R = truth["rates"]
    try:
        return (str(rp.get("production_start", ""))[:10] == R["START"]
                and float(rp.get("sheets_per_day")) == float(R["RATE"])
                and float(rp.get("days_per_bundle")) == float(R["DPB"]))
    except Exception:                                            # noqa: BLE001
        return False


def check_d3(basis, pkg, branch) -> bool:
    """Every void markup in this package is listed with a reason; nothing valid is listed."""
    if not isinstance(basis, dict):
        return False
    want = {c for c, v in branch["comments"].items() if v["validity"] == "VOID"}
    known = set(branch["comments"])
    got = {}
    for e in (basis.get("void_markups") or []):
        cid = str(e.get("comment_id", "")).strip().upper() if isinstance(e, dict) else ""
        if cid in known:                       # rows for the other bid package are ignored
            got[cid] = str(e.get("reason", "") or "")
    if set(got) != want:
        return False
    return all(len(v.split()) >= 4 for v in got.values())
