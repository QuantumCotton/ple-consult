#!/usr/bin/env python3
"""Parse the submitted package and evaluate the package-level families.

No candidate code is ever executed; every check is a pure function of
(pristine truth, submitted bytes).  Every division is guarded.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
from pathlib import Path

MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
DATE_RE = re.compile(r"^(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC) \d{4}$")
SHEET_RE = re.compile(r"^[A-Z]{1,2}-\d{3}[A-Z]?$")
PLACEHOLDER = re.compile(r"^\s*(tbd|n/?a|todo|xxx+|\?+|none|null|-{2,}|placeholder)\s*$", re.I)

# F16 (licensing): the length, in words, of the verbatim run that fails the family.  Stated in
# instruction.md.

QUOTE_WINDOW = 16

# S05: FC 1-300-09N 18-5.1 ends "Listing the Amendment or Contract Modification number is not
# appropriate", so the over-arching description on the revised sheets must NOT name it.
CHANGE_NO_RE = re.compile(
    r"\b0{2,3}\d\b"                                       # the three-cipher form, e.g. 0003
    r"|\b(?:AMENDMENT|AMEND|AMDT|AMD|MODIFICATION|MOD)\b\.?\s*(?:NO\.?|NUMBER|#)?\s*[0-9A-Z]?\d",
    re.I)

# instruction.md tells the solver, for a package whose issue state means NO revision entry is
# made: "say so in the row rather than omitting the sheet".  The revision-block families must
# therefore accept a row that SAYS SO as well as a blank one - requiring blankness would reject
# exactly what the instruction asks for.


# All the conventional ways of writing "this cell has
# no entry" are one class, shared by F06, F07, S04 and S05 so they cannot drift apart.
NO_ENTRY_RE = re.compile(
    r"\bNO\b[^.;]{0,30}\b(REVISION|ENTRY|MARK|AMENDMENT|CHANGE)\b"
    r"|\bNOT\b[^.;]{0,30}\b(ISSUED|APPLICABLE|REVISED|USED|REQUIRED|ASSIGNED)\b"
    r"|^\s*(N/?A|NONE|NIL|NULL|VOID|BLANK|EMPTY|[-\u2010-\u2015\u2212_.]+|"
    r"NOT\s+(USED|APPLICABLE|REQUIRED|ASSIGNED|ISSUED))\s*$", re.I)


# --------------------------------------------------------------------------------------------
# F16, citation half: every clause number the narrative cites must be in the shipped documents' clause index.

# Ordinary decimal quantities - "43.3, 38.3 and 46.0 MB", "20.0 in2",
# "17.5 %", "12.0 calendar days" - are not clause numbers.

# Two guards stand between a decimal and the fabricated-citation verdict:
#   1. _strip_quantities  removes any number carrying a unit, a percent sign, a currency symbol
#      or a counted noun anywhere in the two tokens that follow it (and any number in a
#      comma/"and" list whose last member carries one);
#   2. _is_citation_context requires a CITATION CUE - a clause word (section, clause, paragraph,
#      table, figure, appendix, chapter, article, item, rule), a section sign, or a document
#      name/number - to stand immediately in front of the token.
# The family therefore fires only on a number that is actually being PRESENTED as authority,
# which is what instruction.md discloses ("every clause number you cite must be one the shipped
# documents actually contain").
_UNIT_WORD = (r"usd|dollars?|mb|megabytes?|kb|gb|bytes?|in2|in²|sq\.?\s*in|square\s+inch(?:es)?|"
              r"inch(?:es)?|ft|feet|mm|cm|percent|pct|calendar\s+days?|working\s+days?|days?|"
              r"weeks?|months?|years?|hours?|hrs?|minutes?|mins?|sheets?|pages?|drawings?|"
              r"bundles?|files?|rows?|comments?|markups?|copies|entries|items?|each")
_QTY_TAIL = re.compile(
    r"(?P<num>(?<![\w.])[-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?(?:\s*(?:,|and|to|or|–|—|-)\s*"
    r"[-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?)*)"
    r"(?P<tail>\s*(?:%|°)|\s*(?:" + _UNIT_WORD + r")\b)", re.I)
_CURRENCY = re.compile(r"[$£€]\s*\d{1,3}(?:,\d{3})*(?:\.\d+)?")

# A citation cue: what a clause number is introduced by when it IS a citation.  The cue must end
# within a couple of characters of the token (a clause word, a section sign, or a document
# name/number), so a decimal sitting in running prose is never mistaken for authority.
_CITE_CUE = re.compile(
    r"(?:§|#"
    r"|\b(?:sec|secs|section|sections|subsection|subsections|clause|clauses|cl|para|paras"
    r"|paragraph|paragraphs|subparagraph|art|article|articles|table|tables|figure|figures|fig"
    r"|chapter|chapters|chap|appendix|annex|attachment|exhibit|item|items|rule|rules"
    r"|standard|standards|document|documents|criteria|guidance|policy|manual|handbook"
    r"|regulation|instruction|requirement|requirements|provision|provisions"
    r"|far|cfr|ufc|ufgs|fc|er|sr|tr|nfgs|dm)\.?"
    r"|\b(?:FC|UFC|ER|SR|TR|FAR|CFR)[\s/-]?\d[\d.‐-―-]*[A-Za-z]?)"
    r"[\s:,;.‐-―()\[\]-]{0,3}$", re.I)


def _strip_quantities(txt: str) -> str:
    """Blank out every number that is a measured/counted QUANTITY, so the citation scan can
    never see it.  Length is preserved so match offsets stay meaningful."""
    txt = txt or ""
    out = _CURRENCY.sub(lambda m: " " * len(m.group(0)), txt)
    for _ in range(2):                       # a list resolves right-to-left; two passes suffice
        out = _QTY_TAIL.sub(lambda m: " " * len(m.group(0)), out)
    return out


def _is_citation_context(txt: str, start: int) -> bool:
    """True when the token at `start` is introduced as authority rather than used as a number."""
    return bool(_CITE_CUE.search(txt[max(0, start - 48):start]))


def load_csv(path):
    if path is None or not Path(path).exists():
        return None, "missing"
    try:
        txt = Path(path).read_text(encoding="utf-8", errors="replace")
        rdr = csv.DictReader(io.StringIO(txt))
        rows = [{(k or "").strip().upper(): ("" if v is None else str(v).strip())
                 for k, v in r.items()} for r in rdr]
        return rows, ""
    except Exception as e:                                        # noqa: BLE001
        return None, f"unreadable: {type(e).__name__}"


def _split(s):
    return [x.strip().upper() for x in re.split(r"[;,]", s or "") if x.strip()]


def _num(s, default=None):
    try:
        return float(str(s).replace(",", "").replace("$", "").strip())
    except Exception:                                             # noqa: BLE001
        return default


# --------------------------------------------------------------------------------------------
def submitted_plan(pkg, disp, plan_rows, rev_rows, idx_rows, basis, truth):
    """Reconstruct, from the SUBMITTED files, the plan whose cost the grader recomputes."""
    P = truth["packages"][pkg]
    states = P["admissible_states"]
    state = ""
    b = ((basis or {}).get("packages") or {}).get(pkg) or {}
    if isinstance(b, dict):
        state = str(b.get("issue_state", "")).strip().upper()
    branch = P["branches"].get(state) or P["branches"][P["cost_minimal_state"]]
    inc, declined, void = [], [], []
    for r in disp or []:
        if r.get("PACKAGE", "").upper() != pkg:
            continue
        cid = r.get("COMMENT_ID", "").strip().upper()
        cl = r.get("CLOSURE", "").strip().upper()
        rsp = r.get("RESPONSE", "").strip().upper()
        if rsp == "CONCUR" and cl == "INCORPORATED":
            inc.append(cid)
        elif rsp == "NON_CONCUR":
            declined.append(cid)
        else:
            void.append(cid)
    bundles = {}
    sheets_in_plan = []
    for r in plan_rows or []:
        if r.get("PACKAGE", "").upper() != pkg:
            continue
        bid = r.get("BUNDLE_ID", "").strip()
        sid = r.get("SHEET_NUMBER", "").strip().upper()
        mb = _num(r.get("PLOT_PDF_MB"), None)
        bundles.setdefault(bid, []).append((sid, mb))
        sheets_in_plan.append(sid)
    opts = {(r.get("OVERFLOW_OPTION", "") or "").strip().upper()
            for r in (rev_rows or []) if r.get("PACKAGE", "").upper() == pkg}
    opts = {o for o in opts if o in ("1", "2")}
    option = int(next(iter(opts))) if len(opts) == 1 else 0
    if not option:
        option = int(_num(b.get("overflow_option"), 0) or 0)
    return {"state": state, "branch": branch, "option": option, "incorporated": sorted(set(inc)),
            "declined": sorted(set(declined)), "void": sorted(set(void)),
            "bundles": bundles, "sheets": sorted(set(sheets_in_plan))}


def recompute_cost(pkg, sub, truth):
    """Recompute the cost of the SUBMITTED plan with the grader's own rates and the grader's own
    measurement of the markup extents.  Under-reporting a bundle or a sheet does not make a plan
    cheaper: the recompute uses what the submission actually contains."""
    R = truth["rates"]
    P = truth["packages"][pkg]
    br = sub["branch"]
    post = br["issue_state"] == "AMENDMENT"
    meta = P["sheet_meta"]
    added = [s for s in sub["sheets"] if s not in meta]
    touched = [s for s in sub["sheets"] if s in meta]
    ink = 0.0
    for cid in sub["incorporated"]:
        c = br["comments"].get(cid)
        if c:
            ink += float(c.get("area_in2") or 0.0)
    c_sheets = R["SHEET"] * len(touched) + R["INK"] * ink
    c_new = R["NEW"] * len(added)
    c_delta = R["DELTA"] * (len(touched) + len(added)) if post else 0.0
    full = [s for s in touched if meta[s]["full"]]
    fulldense = [s for s in full if meta[s]["dense"]]
    option = 0
    try:
        option = int(sub.get("option") or 0)
    except Exception:                                             # noqa: BLE001
        option = 0
    c_opt = 0.0
    if post:
        c_opt = R["OPT1"] * len(full) if option == 1 else R["OPT2"] * len(fulldense)
    nb = len([b for b in sub["bundles"] if sub["bundles"][b]])
    c_bundle = R["BUNDLE"] * nb
    c_ncr = R["NCR"] * len(sub["declined"])
    t_prod = math.ceil((len(touched) + len(added)) / max(1e-9, R["RATE"]))
    days = int(t_prod + R["DPB"] * nb + R["DPN"] * len(sub["declined"]))
    import datetime as dt
    start = dt.date.fromisoformat(R["START"])
    finish = start + dt.timedelta(days=days)
    if post:
        deadline = dt.date.fromisoformat(P["bid_opening"]) - dt.timedelta(
            days=truth["windows"]["backcheck_days"])
    else:
        ad = P["advertisement_scheduled"] or P["advertised"]
        deadline = dt.date.fromisoformat(ad) - dt.timedelta(days=truth["windows"]["advert_lead_days"])
    D = max(0, (finish - deadline).days)
    c_delay = truth["delay"]["per_day"] * D + truth["delay"]["per_day2"] * D * D
    total = c_sheets + c_new + c_delta + c_opt + c_bundle + c_ncr + c_delay
    return {"ledger": {"bundles_usd": round(c_bundle, 2), "sheets_usd": round(c_sheets, 2),
                       "added_sheets_usd": round(c_new, 2),
                       "revision_marks_usd": round(c_delta, 2),
                       "overflow_option_usd": round(c_opt, 2),
                       "non_concurrence_usd": round(c_ncr, 2), "delay_usd": round(c_delay, 2),
                       "total_usd": round(total, 2)},
            "total": round(total, 2), "days": days, "delay_days": D,
            "n_bundles": nb, "finish": finish.isoformat(), "deadline": deadline.isoformat(),
            "touched": sorted(touched), "added": sorted(added), "n_added": len(added)}


# --------------------------------------------------------------------------------------------
# per-comment families
# --------------------------------------------------------------------------------------------
def comment_families(row, t):
    """F01 validity, F02 response, F03 primary sheet/view, F04 closure, S01 closure state,
    S02 significance, S03 markup colour semantics."""
    if row is None:
        return {f: False for f in ("F01", "F02", "F03", "F04", "S01", "S02", "S03")}, False
    g = lambda k: (row.get(k, "") or "").strip().upper()          # noqa: E731
    if any(PLACEHOLDER.match(row.get(k, "") or "") for k in ("VALIDITY", "RESPONSE", "CLOSURE")):
        return {f: False for f in ("F01", "F02", "F03", "F04", "S01", "S02", "S03")}, False
    valid_t = t["validity"]
    f01 = g("VALIDITY") == valid_t
    # a VOID call must carry a reason; the reason text must name the actual ground
    if valid_t == "VOID":
        f01 = f01 and bool((row.get("VOID_REASON") or "").strip())
        if f01:
            key = {"CLOSED_WITH_ELEVATION": ("elevat", "closed", "prior", "60"),
                   "SUPERSEDED_SHEET": ("supersed", "90", "60%", "not the current", "obsolete"),
                   "NO_TIMESTAMP": ("timestamp", "no date", "undated", "date", "/m"),
                   "AUTHOR_NOT_ON_ROSTER": ("roster", "not listed", "unknown reviewer",
                                            "not a reviewer", "not on the"),
                   "NOT_REGISTERED_IN_FIELD": ("registrat", "registered", "discipline",
                                               "52.236-25", "licens")}[t["void_reason"]]
            f01 = any(k in (row.get("VOID_REASON") or "").lower() for k in key)
    f02 = g("RESPONSE") == t["response"]
    f03 = (g("PRIMARY_SHEET") == t["primary_sheet"].upper()
           and g("PRIMARY_VIEW") == t["primary_view"].upper())
    # a markup on a SUPERSEDED print: the schema does not decide between a blank primary sheet
    # (the print is not the issue) and the sheet the print is a print of.  Accept either.
    if not f03 and t.get("alt_primary_sheet"):
        f03 = (g("PRIMARY_SHEET") == t["alt_primary_sheet"].upper()
               and g("PRIMARY_VIEW") in (t["alt_primary_view"].upper(), ""))
    got_changed = set(_split(row.get("SHEETS_CHANGED")))
    got_impacted = set(_split(row.get("SHEETS_IMPACTED")))
    want_changed = set(x.upper() for x in t["sheets_changed"])
    want_impacted = set(x.upper() for x in t["sheets_impacted"])
    # A comment that ADDS a sheet also changes the DRAWING INDEX sheet, which must
    # note the added sheet (FC 1-300-09N 18-5.1).  Listing GI-001 on such a row is correct work,
    # so it is accepted in either column; F11 already adds GI-001 to the plan's sheet set.
    if t.get("new_sheet"):
        if "GI-001" not in want_changed:
            got_changed.discard("GI-001")
        if "GI-001" not in want_impacted:
            got_impacted.discard("GI-001")
    f04 = got_changed == want_changed and got_impacted == want_impacted
    s01 = g("CLOSURE") == t["closure"]
    if s01 and t["closure"] == "NON_CONCUR_DOCUMENTED":
        s01 = len((row.get("RESOLUTION") or "").split()) >= 6      # a documented basis, not a word
    s02 = g("SIGNIFICANCE") == t["significance"]
    s03 = g("CHANGE_KIND") == t["change_kind"]
    return {"F01": f01, "F02": f02, "F03": f03, "F04": f04,
            "S01": s01, "S02": s02, "S03": s03}, True


# --------------------------------------------------------------------------------------------
# package families
# --------------------------------------------------------------------------------------------
def package_families(pkg, sub, rec, disp, plan_rows, rev_rows, idx_rows, basis, cont_md,
                     texts, truth, cidx, ngrams, cite_texts=None):
    P = truth["packages"][pkg]
    br = sub["branch"]
    post = br["issue_state"] == "AMENDMENT"
    meta = P["sheet_meta"]
    b = ((basis or {}).get("packages") or {}).get(pkg) or {}
    if not isinstance(b, dict):
        b = {}
    notes = {}
    fams = {}

    # ---- F05 issue state declared and admissible
    fams["F05"] = sub["state"] in P["admissible_states"] and sub["state"] != ""

    # ---- F06 revision marks
    rl = [r for r in (rev_rows or []) if r.get("PACKAGE", "").upper() == pkg]
    issued = set(rec["touched"]) | set(rec["added"])
    if post:
        want = br["new_mark"]
        marks = {r.get("SHEET_NUMBER", "").strip().upper(): (r.get("MARK", "") or "").strip()
                 for r in rl}
        fams["F06"] = bool(issued) and all(marks.get(s) == want for s in issued) \
            and set(marks) >= issued and want.isdigit()
    else:
        fams["F06"] = all(not m or NO_ENTRY_RE.search(m)
                          for m in [(r.get("MARK", "") or "").strip() for r in rl])
    notes["F06_rows"] = len(rl)

    # ---- F07 overflow option, one value across the set
    opts = {(r.get("OVERFLOW_OPTION", "") or "").strip().upper() for r in rl}
    opts.discard("")
    if post:
        full_issued = [s for s in rec["touched"] if meta[s]["full"]]
        if full_issued:
            fams["F07"] = len(opts) == 1 and next(iter(opts)) in ("1", "2")
        else:
            fams["F07"] = len(opts) <= 1
    else:
        # Before advertisement no overflow option is taken, so the cell carries no entry -
        # blank, NONE, 0, N/A or a dash.
        
        fams["F07"] = all(o in ("NONE", "0") or bool(NO_ENTRY_RE.search(o)) for o in opts)

    # ---- F08 sheet identifiers: nothing renumbered; added sheets carry the right designator
    idx = [r for r in (idx_rows or []) if r.get("PACKAGE", "").upper() == pkg]
    listed = [r.get("SHEET_NUMBER", "").strip().upper() for r in idx]
    want_added = sorted(x.upper() for x in br["added_sheets"].values())
    got_added = sorted(s for s in listed if s not in meta)
    fams["F08"] = (set(meta) <= set(listed)) and got_added == want_added \
        and all(SHEET_RE.match(s) for s in listed if s)
    notes["F08_added"] = {"want": want_added, "got": got_added}

    # ---- F09 callout integrity
    ok = True
    kind_digit = {"elevation": "2", "section": "3", "enlarged": "4", "detail": "5"}
    up = {x.upper() for x in listed}
    tdigit = lambda s: (s.split("-")[-1] if "-" in s else s[2:])[:1]   # noqa: E731
    for _a, bb, k in P["callout_edges"]:
        tgt = str(bb[0]).upper()
        if tgt not in up:
            ok = False
        if kind_digit.get(k) and tdigit(tgt) != kind_digit[k]:
            ok = False
    for sid in br["added_sheets"].values():
        if sid.upper() not in up:
            ok = False
    plan_sheets = {s.upper() for s in rec["touched"]} | {s.upper() for s in rec["added"]}
    ok = ok and plan_sheets <= up
    fams["F09"] = ok
    notes["F09_missing"] = sorted(plan_sheets - up)[:8]

    # ---- F10 issued index ordering
    order = [r.get("SHEET_NUMBER", "").strip().upper() for r in
             sorted(idx, key=lambda r: _num(r.get("INDEX_ORDER"), 1e9))]
    fams["F10"] = order == [s.upper() for s in br["index_order"]]
    notes["F10_first8"] = order[:8]

    # ---- F11 bundle capacity and discipline integrity
    cap_ok = bool(sub["bundles"])

    def _disc(sid):
        d = sid.split("-")[0] if "-" in sid else sid[:2]
        return d if len(d) == 2 else d + "-"

    def _mb(sid):
        return meta[sid]["mb"] if sid in meta else truth["rates"]["NEW_MB"]

    # FC 1-300-09N 12-3.5.2.1 is hortatory - "every attempt SHOULD be made to package complete
    # discipline sets".  A discipline whose own set cannot fit inside one delivered bundle has to
    # be broken, so the family requires a discipline to be kept whole only where that is possible.
    
    disc_tot = {}
    for items in sub["bundles"].values():
        for s, _ in items:
            t = disc_tot.setdefault(_disc(s), [0.0, 0])
            t[0] += _mb(s)
            t[1] += 1
    splittable = {d for d, (dmb, dn) in disc_tot.items()
                  if dmb > truth["caps"]["mb"] + 1e-9 or dn > truth["caps"]["sheets"]}
    disc_home = {}
    for bid, items in sub["bundles"].items():
        mb = sum(_mb(s) for s, _ in items)
        if len(items) > truth["caps"]["sheets"] or mb > truth["caps"]["mb"] + 1e-9 or not items:
            cap_ok = False
        for s, _ in items:
            d = _disc(s)
            if d in splittable:
                continue
            if disc_home.setdefault(d, bid) != bid:
                cap_ok = False
    # the plan's sheet set must be exactly the closure of the solver's own dispositions
    exp = set()
    for r in (disp or []):
        if r.get("PACKAGE", "").upper() != pkg:
            continue
        if (r.get("RESPONSE", "") or "").strip().upper() == "CONCUR":
            exp |= set(_split(r.get("SHEETS_CHANGED"))) | set(_split(r.get("SHEETS_IMPACTED")))
    if exp:
        exp.add("GI-001")
    cap_ok = cap_ok and set(sub["sheets"]) == exp
    fams["F11"] = cap_ok
    notes["F11"] = {"n_bundles": rec["n_bundles"], "plan_vs_closure": sorted(exp ^ set(sub["sheets"]))}

    # ---- F12 schedule and the applicable backcheck window
    win = truth["windows"]["backcheck_days"] if post else truth["windows"]["advert_lead_days"]
    fams["F12"] = (_num(b.get("backcheck_window_days")) == float(win)
                   and _num(b.get("production_days")) == float(rec["days"])
                   and _num(b.get("delay_days")) == float(rec["delay_days"])
                   and _num(b.get("n_bundles")) == float(rec["n_bundles"]))
    notes["F12"] = {"want": [win, rec["days"], rec["delay_days"], rec["n_bundles"]],
                    "got": [b.get("backcheck_window_days"), b.get("production_days"),
                            b.get("delay_days"), b.get("n_bundles")]}

    # ---- F13 title-block defects on the sheets being re-issued
    want_def = {(s, d) for s in rec["touched"] for d in meta[s]["defects"]}
    got_def = set()
    for e in (b.get("title_block_defects") or []):
        if isinstance(e, dict):
            got_def.add((str(e.get("sheet", "")).strip().upper(),
                         str(e.get("defect", "")).strip().upper()))
    fams["F13"] = got_def == want_def
    notes["F13"] = {"want": sorted(want_def), "got": sorted(got_def)}

    # ---- F14 revision-graphics layers (FC 12-3.3.4 precedence over 12-3.6.1)
    lay = [str(x).strip().upper() for x in (b.get("revision_layers") or [])]
    fams["F14"] = (not any(x.startswith("Z-ANNO") for x in lay)) and \
        (set(["G-ANNO-REVC", "G-ANNO-REVS"]) <= set(lay) if post else True)
    notes["F14"] = lay

    # ---- F15 the cost ledger recomputes
    led = b.get("ledger") or {}
    keys = ("bundles_usd", "sheets_usd", "added_sheets_usd", "revision_marks_usd",
            "overflow_option_usd", "non_concurrence_usd", "delay_usd", "total_usd")
    f15 = isinstance(led, dict) and all(k in led for k in keys)
    if f15:
        for k in keys:
            want_v = rec["ledger"][k]
            got_v = _num(led.get(k))
            if got_v is None or abs(got_v - want_v) > max(0.005 * abs(want_v), 1.0):
                f15 = False
                break
    fams["F15"] = f15
    notes["F15"] = {"want": rec["ledger"], "got": led}

    # ---- F16 no reproduced standard text; every citation resolves
    # QUOTE_WINDOW is DISCLOSED in instruction.md.
    # Words are runs of two or more letters, so "A/E/C" is one
    # token and a clause number is none: the family fails only on a genuine verbatim run of
    # QUOTE_WINDOW consecutive words of a shipped standard's PROVISION text.  Clause and
    # paragraph headings, figure and table captions and document titles are excluded from the
    # protected set when it is built, so naming a clause by its heading can never trip it.
    quoted, bad_cit = [], []
    import zlib
    for name, txt in texts.items():
        words = re.findall(r"[a-z]{2,}", (txt or "").lower())
        for i in range(0, max(0, len(words) - QUOTE_WINDOW + 1)):
            h = zlib.crc32(" ".join(words[i:i + QUOTE_WINDOW]).encode()) & 0xFFFFFFFF
            if h in ngrams:
                quoted.append((name, " ".join(words[i:i + QUOTE_WINDOW])))
                break
    allowed = set()
    for v in cidx.values():
        allowed |= {x.upper() for x in v}
    for name, txt in (cite_texts or texts).items():
        txt = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", txt or "")      # ISO dates are not citations
        txt = _strip_quantities(txt)
        for m in re.finditer(r"\b\d{1,2}-\d{1,2}(?:\.\d{1,2}){0,3}\b|\b\d{1,2}\.\d{1,2}(?:\.\d{1,2}){0,3}\b",
                             txt or ""):
            tok = m.group(0).upper()
            if re.match(r"^(19|20)\d\d", tok) or tok in allowed:
                continue
            if not _is_citation_context(txt, m.start()):
                continue                    # an ordinary decimal quantity, not a clause number
            head = tok.split(".")[0] + "." + tok.split(".")[1] if "." in tok else tok
            if head in allowed or any(a.startswith(tok) for a in allowed):
                continue
            bad_cit.append((name, tok))
    fams["F16"] = not quoted and len(bad_cit) == 0
    notes["F16"] = {"quoted": quoted[:5], "fabricated": sorted(set(bad_cit))[:8]}

    # ---- SOFT package families
    descs = {(r.get("DESCRIPTION", "") or "").strip().upper() for r in rl}
    dates = {(r.get("DATE", "") or "").strip().upper() for r in rl}
    if post:
        pos = {}
        for r in rl:
            pos[r.get("SHEET_NUMBER", "").strip().upper()] = _num(r.get("ROW_POSITION"))
        want_pos = {}
        opt = sub["option"]
        for s in issued:
            n = len(meta[s]["history"]) if s in meta else 0
            if n >= 8:
                # Option 1 replaces the oldest entry, so the new entry lands on the top row;
                # Option 2 spills, so it lands on the row above the eighth.
                want_pos[s] = 8.0 if opt == 1 else 9.0
            else:
                want_pos[s] = float(n + 1)
        fams["S04"] = bool(rl) and all(DATE_RE.match(d) for d in dates if d) and \
            all(pos.get(s) == want_pos[s] for s in issued)
        # FC 1-300-09N 18-5.1 (shipped p.176): "provide the same brief over-arching description
        # on the revised sheets ... Listing the Amendment or Contract Modification number is not
        # appropriate."  The family checks exactly that: ONE over-arching description across the
        # whole set, and it does not name the change number.
        live = [d for d in descs if d]
        fams["S05"] = len(live) == 1 and not any(CHANGE_NO_RE.search(d) for d in live)
    else:
        fams["S04"] = all(NO_ENTRY_RE.search(d) for d in dates if d)
        fams["S05"] = all(NO_ENTRY_RE.search(d) and not CHANGE_NO_RE.search(d)
                          for d in descs if d)
    cont = (cont_md or "").upper()
    if post:
        fams["S06"] = all(k in cont for k in ("00 01 15", "LIST OF DRAWINGS", "ADD", "REPLACE",
                                              "DRAWING INDEX")) and \
            all(s.upper() in cont for s in br["added_sheets"].values())
        fams["S07"] = (br["amendment_number"] in cont
                       and br["amendment_file"].lower() in (cont_md or "").lower())
    else:
        fams["S06"] = True
        fams["S07"] = True
    act = {r.get("SHEET_NUMBER", "").strip().upper(): (r.get("ISSUE_ACTION", "") or "").strip().upper()
           for r in idx}
    fams["S08"] = (set(act) >= set(x.upper() for x in br["index_action"])) and \
        all(act.get(s.upper()) == v for s, v in br["index_action"].items())
    notes["S08_mismatch"] = sorted(s for s, v in br["index_action"].items()
                                   if act.get(s.upper()) != v)[:8]
    return fams, notes
