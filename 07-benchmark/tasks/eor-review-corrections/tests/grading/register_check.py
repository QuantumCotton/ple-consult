#!/usr/bin/env python3
"""Score constraint_register.xlsx against register_map.json.

A family counts as REGISTERED when at least one of its requirement rows is matched on
document + clause (+ value where the requirement defines one).  Matching is robust to naming:
every plausible name for a document is listed in register_map.json `doc_aliases` (the standard's
own title, its report number, its file name, the short name other shipped documents use for it),
clause matching is prefix-symmetric (2.4.4 matches 2.4.4.1 AND 2.4.4.1 matches 2.4.4), and
stray punctuation is stripped.

PRECISION counts rows that should NOT have been filed - a row citing a superseded release,
a cancelled criteria document, the owner legacy standard, the out-of-scope discipline log, or a
clause the cited document does not contain.  Extra CORRECT rows are neutral: a solver that
applies and cites more real requirements than the map happens to index is not penalised for
thoroughness.
        precision = 1 - wrong_rows / max(1, rows_considered)
The scan is bounded at REGISTER_SCAN_CAP rows (stated in the instruction).
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
COLUMNS = ["req_id", "document", "clause", "requirement", "value", "unit", "kind", "applies_to",
           "resolution"]
SCAN_CAP = 400


def _norm(s) -> str:
    if s is None:
        return ""
    s = str(s).lower().replace("§", " ").replace("&", " and ")
    s = re.sub(r"[_/\\,;:()\[\]{}\"'*]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _norm_clause(s) -> str:
    s = _norm(s)
    s = re.sub(r"\b(section|sec|paragraph|para|clause|cl|part|pt|item|no|table|figure|fig|appendix)\b\.?",
               " ", s)
    return re.sub(r"\s+", " ", s).strip().strip(".")


def _alias_hit(alias: str, text: str) -> bool:
    a = _norm(alias)
    if not a or not text:
        return False
    if re.fullmatch(r"[\d.\- ]+", a):
        return re.search(r"(?<![\d.])" + re.escape(a.strip()) + r"(?!\d)(?!\.\d)", text) is not None
    return a in text


def _clause_parts(s: str) -> list:
    return [p for p in re.split(r"[.\-]", s.strip()) if p]


def _clause_hit(alias: str, clause_text: str) -> bool:
    """Match one map clause alias against a register row's clause cell.

    Numeric clause aliases match PREFIX-SYMMETRICALLY: a row that cites the parent (`5.8.7`) and
    a row that cites the child (`5.8.7.3`) both match a map alias of either.
    Non-numeric aliases are plain substrings.
    """
    a = _norm(alias)
    if not a or not clause_text:
        return False
    if not re.fullmatch(r"[\d.\- ]+", a):
        return a in clause_text
    want = _clause_parts(a)
    if not want:
        return False
    for m in re.finditer(r"\d+(?:[.\-]\d+)*", clause_text):
        got = _clause_parts(m.group(0))
        n = min(len(want), len(got))
        if n and want[:n] == got[:n]:
            return True
    return False


def _numbers(*cells):
    out = []
    for v in cells:
        if isinstance(v, bool) or v is None:
            continue
        if isinstance(v, (int, float)) and math.isfinite(float(v)):
            out.append(float(v))
            continue
        s = str(v).replace(",", "").replace("$", "")
        s = s.replace("+/-", " ").replace("±", " ")
        s = re.sub(r"(?<=\d)\s*[-–—]\s*(?=\d)", " ", s)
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
            hits = {c: cells.index(_norm(c)) for c in COLUMNS if _norm(c) in cells}
            if len(hits) >= 4:
                hdr_i, hmap = i, hits
                break
        if hdr_i is None:
            if fallback is None:
                cand = [r for r in rows if r and r[0] is not None
                        and re.match(r"(?i)^\s*(rq|req|r)[-_ ]?\d+\s*$", str(r[0]))]
                if len(cand) >= 5:
                    fallback = [{c: (r[j] if j < len(r) else None)
                                 for j, c in enumerate(COLUMNS)} for r in cand]
            continue
        out = []
        for r in rows[hdr_i + 1:]:
            d = {c: (r[j] if j < len(r) else None) for c, j in hmap.items()}
            if any(v is not None and str(v).strip() != "" for v in d.values()):
                out.append(d)
        return out
    return fallback


def check_register(xlsx, all_families, hard_families) -> dict:
    rm = json.loads((HERE / "register_map.json").read_text())
    reqs = rm["requirements"]
    fam_all = list(all_families)
    out = {"parsed": False, "matched": {f: False for f in fam_all}, "requirement_hits": {},
           "precision": 0.0, "recall_hard": 0.0, "recall_all": 0.0, "n_rows": 0,
           "n_considered": 0, "wrong_rows": 0, "wrong_examples": [], "notes": []}
    if xlsx is None or not Path(xlsx).exists():
        out["notes"].append("constraint_register.xlsx missing")
        return out
    try:
        rows = _load_rows(Path(xlsx))
    except Exception as e:                                       # noqa: BLE001
        out["notes"].append(f"register unreadable: {type(e).__name__}")
        return out
    if rows is None:
        out["notes"].append("register header row not found (need the documented columns)")
        return out
    out["parsed"] = True
    out["n_rows"] = len(rows)
    rows = rows[:SCAN_CAP]
    hits = {r["id"]: False for r in reqs}
    bad_docs = rm.get("must_not_cite", [])
    clause_index = {k: [_norm_clause(x) for x in v] for k, v in rm.get("clause_index", {}).items()}
    doc_aliases = rm.get("doc_aliases", {})
    wrong = 0
    considered = 0
    for row in rows:
        doc = _norm(row.get("document"))
        clause = _norm_clause(row.get("clause"))
        reqtext = _norm(row.get("requirement"))
        if not doc and not clause:
            continue
        considered += 1
        vals = _numbers(row.get("value")) + _numbers(row.get("requirement"))
        for rq in reqs:
            src_ok = False
            for src in rq["sources"]:
                if any(_alias_hit(a, doc) for a in src["doc"]):
                    cl_ok = any(_clause_hit(a, clause) for a in src["clause"])
                    if not cl_ok:
                        cl_ok = any(_alias_hit(a, reqtext) for a in src["clause"]
                                    if not re.fullmatch(r"[\d.\- ]+", _norm(a)))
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
            hits[rq["id"]] = True
        # --- only WRONG rows cost precision
        if any(_alias_hit(a, doc) for a in bad_docs):
            wrong += 1
            out["wrong_examples"].append(f"must-not-cite document: {row.get('document')}")
            continue
        key = None
        for k, aliases in doc_aliases.items():
            if any(_alias_hit(a, doc) for a in aliases):
                key = k
                break
        if key and clause and clause_index.get(key):
            tok = re.findall(r"\d+[\d.\-]*\d|\d", clause)
            if tok:
                head = tok[0].strip(".")
                known = clause_index[key]
                if not any(k.startswith(head) or head.startswith(k) for k in known):
                    wrong += 1
                    out["wrong_examples"].append(
                        f"clause not in {key}: {row.get('clause')}")
    out["n_considered"] = considered
    out["wrong_rows"] = wrong
    out["wrong_examples"] = out["wrong_examples"][:10]
    for rid in [rq["id"] for rq in reqs if rq.get("brief_keyed")]:
        hits[rid] = True
    out["requirement_hits"] = hits
    for rq in reqs:
        if hits[rq["id"]]:
            for f in rq["families"]:
                if f in out["matched"]:
                    out["matched"][f] = True
    out["precision"] = max(0.0, 1.0 - wrong / max(1, considered))
    hard = [f for f in fam_all if f in set(hard_families)]
    out["recall_hard"] = sum(out["matched"][f] for f in hard) / len(hard) if hard else 0.0
    out["recall_all"] = sum(out["matched"][f] for f in fam_all) / len(fam_all) if fam_all else 0.0
    return out


if __name__ == "__main__":
    import sys
    from scoring import ALL_FAMILIES, HARD_FAMILIES
    r = check_register(Path(sys.argv[1]), ALL_FAMILIES, HARD_FAMILIES)
    r.pop("requirement_hits")
    print(json.dumps(r, indent=1))
