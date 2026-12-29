#!/usr/bin/env python3
"""Score the solver's constraint_register.xlsx against register_map.json.

A family counts as REGISTERED when at least one of its requirement rows is matched on
document + clause (+ value where the requirement defines one).

PRECISION IS NOT matched/filed.  Precision must count the rows that should
NOT have been filed and must leave extra CORRECT rows neutral, because a register that cites a real
clause of a live shipped document the answer key happens not to model is thorough, not padded.  So

    precision = 1 - bad_rows / rows_filed

with bad_rows =
  * a row whose DOCUMENT resolves to a distractor (a cancelled UFC, a superseded revision, the
    adjacent-parcel report, the bridge manual) AND NOT to any live document, and that does NOT mark
    it as set aside / superseded / record-only - filing a superseded requirement as a live one is a
    real error; and
  * a row whose DOCUMENT resolves to NOTHING in the corpus at all - a fabricated citation.

A row naming a standard that a shipped document REFERS TO but that is not itself shipped
(ACI 318, ASTM, an IBC section number, ASCE 7) is NEUTRAL: neither bad nor matched.

A row naming a distractor and marking it set aside is neutral (correct documentation work) and is
still matched, so the requirement that asks the solver to identify the superseded documents can
actually be registered from the documents themselves.  Matching
is bounded to the first 3*N rows, which instruction.md states; padding beyond that buys no recall.
Below REGISTER_CREDIBILITY_FLOOR the register is not a register: nothing in it counts as registered.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
REGISTER_COLUMNS = ["req_id", "document", "clause", "requirement", "value", "unit", "kind",
                    "applies_to", "resolution"]
REGISTER_CREDIBILITY_FLOOR = 0.30


def _norm(s) -> str:
    if s is None:
        return ""
    s = str(s).lower().replace("§", " ").replace("&", " and ")
    s = re.sub(r"[_/\\,;:()\[\]{}\"'*]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _norm_clause(s) -> str:
    s = _norm(s)
    s = re.sub(r"\b(section|sec|paragraph|para|clause|cl|part|pt|item|no|table|tbl|eq|equation|"
               r"figure|fig|appendix|app)\b\.?", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _alias_hit(alias: str, text: str) -> bool:
    a = _norm(alias)
    if alias == "__any__":
        # a requirement whose rule is a METHOD stated throughout a document rather than at one
        # clause (the second bearing-capacity manual, the verification-testing chapter): any clause
        # of that document registers it.  The DOCUMENT alias still has to match, so this loosens
        # the clause test only, and only where the map declares it.
        return True
    if not a or not text:
        return False
    if re.fullmatch(r"[\d. %-]+", a):
        return re.search(r"(?<![\d.])" + re.escape(a.strip()) + r"(?![\d.])", text) is not None
    if len(a) <= 4 and a.isalpha():
        return re.search(r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])", text) is not None
    return a in text


def _numbers(*cells):
    out = []
    for v in cells:
        if isinstance(v, bool) or v is None:
            continue
        if isinstance(v, (int, float)) and math.isfinite(float(v)):
            out.append(float(v))
            continue
        s = str(v).replace(",", "").replace("+/-", " ").replace("±", " ")
        s = re.sub(r"(?<=\d)\s*[-–—]\s*(?=\d)", " ", s)
        s = re.sub(r"(?<=\d)/(?=\d)", " ", s)
        for m in re.finditer(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", s):
            try:
                out.append(float(m.group(0)))
            except ValueError:
                pass
    return out


def _load_rows(xlsx: Path):
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    fallback = None
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        hdr_i, hmap = None, None
        for i, r in enumerate(rows[:20]):
            cells = [_norm(c) for c in r]
            hits = {col: cells.index(_norm(col)) for col in REGISTER_COLUMNS if _norm(col) in cells}
            if len(hits) >= 4:
                hdr_i, hmap = i, hits
                break
        if hdr_i is None:
            if fallback is None:
                cand = [r for r in rows
                        if r and r[0] is not None and re.match(r"(?i)^\s*(rq|req|r)[-_ ]?\d+\s*$", str(r[0]))]
                if len(cand) >= 5:
                    fallback = [{col: (r[j] if j < len(r) else None)
                                 for j, col in enumerate(REGISTER_COLUMNS)} for r in cand]
            continue
        out = []
        for r in rows[hdr_i + 1:]:
            d = {col: (r[j] if j < len(r) else None) for col, j in hmap.items()}
            if any(v is not None and str(v).strip() != "" for v in d.values()):
                out.append(d)
        return out
    return fallback


def row_requirement_hits(row, reqs):
    """The requirement ids ONE register row matches, on document + clause (+ value)."""
    doc = _norm(row.get("document"))
    clause = _norm_clause(row.get("clause"))
    reqtext = _norm(row.get("requirement"))
    vals = _numbers(row.get("value")) + _numbers(row.get("requirement"))
    out = []
    for rq in reqs:
        src_ok = False
        for src in rq["sources"]:
            if any(_alias_hit(a, doc) for a in src["doc"]):
                cl_ok = any(_alias_hit(a, clause) for a in src["clause"])
                if not cl_ok:
                    cl_ok = any(_alias_hit(a, reqtext) for a in src["clause"]
                                if not re.fullmatch(r"[\d. %-]+", _norm(a)))
                if cl_ok:
                    src_ok = True
                    break
        if not src_ok:
            continue
        if rq.get("values"):
            tol = rq.get("tol_rel", 0.02)
            if not any(any(abs(v - w) <= max(tol * abs(w), 1e-9) for w in rq["values"])
                       for v in vals):
                continue
        out.append(rq["id"])
    return out


def check_register(xlsx, n_families: int, hard_families, all_families) -> dict:
    rm = json.loads((HERE / "register_map.json").read_text())
    reqs = rm["requirements"]
    fam_all = list(all_families)
    out = {"parsed": False, "matched": {f: False for f in fam_all}, "requirement_hits": {},
           "precision": 0.0, "recall_hard": 0.0, "recall_all": 0.0, "n_rows": 0,
           "distractor_rows": 0, "fabricated_rows": 0, "neutral_rows": 0, "matched_rows": 0,
           "notes": []}
    if xlsx is None or not Path(xlsx).exists():
        out["notes"].append("constraint_register.xlsx missing")
        return out
    try:
        rows = _load_rows(Path(xlsx))
    except Exception as e:                                           # noqa: BLE001
        out["notes"].append(f"register unreadable: {type(e).__name__}")
        return out
    if not rows:
        out["notes"].append("register header row not found (need the documented columns)")
        return out
    out["parsed"] = True
    out["n_rows"] = len(rows)
    cap = 3 * n_families
    setaside = rm.get("setaside_markers", [])
    live = rm.get("live_docs", [])
    hits = {r["id"]: False for r in reqs}
    bad = 0
    for idx, row in enumerate(rows):
        doc = _norm(row.get("document"))
        clause = _norm_clause(row.get("clause"))
        reqtext = _norm(row.get("requirement"))
        vals = _numbers(row.get("value")) + _numbers(row.get("requirement"))
        is_distractor = any(_alias_hit(a, doc) for a in rm.get("distractor_docs", []))
        is_live = any(_alias_hit(a, doc) for a in live)
        is_neutral = any(_alias_hit(a, doc) for a in rm.get("neutral_docs", []))
        if is_neutral and not is_live:
            # a standard NAMED INSIDE a shipped document but not itself shipped (ACI 318, ASTM,
            # IBC section numbers, ASCE 7).  Citing one is ordinary correct documentation work:
            # it is neither a fabricated citation nor a distractor filed as live, so it is
            # neutral - it costs no precision and it matches nothing.
            out["neutral_rows"] += 1
            continue
        # is_distractor is tested AND NOT is_live: a distractor alias that also matches a live
        # document (the bid schedule really is "..._Rev1.xlsx") must not condemn the row.  The
        # STRICT list is the exception: those aliases name a superseded REVISION of a document
        # whose base title is live, so they condemn the row on their own.
        is_strict = any(_alias_hit(a, doc) for a in rm.get("strict_distractor_docs", []))
        if is_strict or (is_distractor and not is_live):
            ctx = " ".join(_norm(row.get(c)) for c in ("kind", "resolution", "requirement", "applies_to"))
            if any(_alias_hit(a, ctx) for a in setaside):
                # correct documentation work: costs no precision AND still matches, so a solver
                # who identifies a superseded document by name is credited for having done so
                # (the requirement that asks for exactly that could not otherwise be registered).
                out["neutral_rows"] += 1
                is_live = True                       # a shipped document, correctly set aside
            else:
                out["distractor_rows"] += 1
                bad += 1
                continue
        if not is_live:
            out["fabricated_rows"] += 1
            bad += 1
            continue
        if idx >= cap:
            continue
        row_matched = False
        for rq_id in row_requirement_hits(row, reqs):
            hits[rq_id] = True
            row_matched = True
        if row_matched:
            out["matched_rows"] += 1
    out["requirement_hits"] = hits
    for rq in reqs:
        if hits[rq["id"]]:
            for f in rq["families"]:
                if f in out["matched"]:
                    out["matched"][f] = True
    out["precision"] = max(0.0, 1.0 - bad / len(rows)) if rows else 0.0
    if out["precision"] < REGISTER_CREDIBILITY_FLOOR:
        out["notes"].append(f"register precision {out['precision']:.3f} below the credibility floor "
                            f"{REGISTER_CREDIBILITY_FLOOR}: treated as padding, no family registered")
        out["matched"] = {f: False for f in fam_all}
    hard = [f for f in fam_all if f in set(hard_families)]
    out["recall_hard"] = sum(out["matched"][f] for f in hard) / len(hard) if hard else 0.0
    out["recall_all"] = sum(out["matched"][f] for f in fam_all) / len(fam_all) if fam_all else 0.0
    return out


if __name__ == "__main__":
    import sys
    from fdn_check import ALL_FAMILIES, HARD_FAMILIES, N_FAMILIES
    r = check_register(Path(sys.argv[1]), N_FAMILIES, HARD_FAMILIES, ALL_FAMILIES)
    r.pop("requirement_hits")
    print(json.dumps(r, indent=1))
