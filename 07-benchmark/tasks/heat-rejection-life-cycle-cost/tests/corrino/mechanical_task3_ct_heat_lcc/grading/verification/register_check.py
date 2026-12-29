"""Constraint-register scoring.

The solver's constraint_register.csv (columns: id, document, clause, requirement, value, items_bound — any order,
case-insensitive headers) is matched against grading/register_map.json.  A requirement is matched when one register
row cites any of its accepted (document alias, clause pattern) pairs; the value cell is compared to the requirement's
expected numbers (all expected numbers must appear, tolerance 2 %) for the agreement metric.  Extra correct rows are
neutral; rows whose DOCUMENT cell cites a superseded or non-adopted document as the authority count as wrong rows
— see `_wrong_rows` for the two classes and their escapes.
"""
from __future__ import annotations

import csv
import io
import re


def _norm(s: str) -> str:
    """Lower-case; §, &, punctuation to spaces; a '.' or '-' between digits becomes a space so that '5.2', '603.3',
    'Table 5.3', '3-1', 'B.4' all normalise to the map's space-separated patterns; 'table5.3' -> 'table 5 3'."""
    s = str(s or "").lower().replace("§", " ").replace("&", " and ")
    s = re.sub(r"(?<=\d)[.\-](?=\d)", " ", s)
    s = re.sub(r"(?<=[a-z])[.](?=\d)", " ", s)
    s = re.sub(r"(?<=[a-z])(?=\d)", " ", s)
    s = re.sub(r"[_/\\,;:()\[\]{}\"'*]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _numbers(s: str) -> list[float]:
    return [abs(float(x)) for x in re.findall(r"\d+(?:\.\d+)?", str(s or "").replace(",", ""))]


def parse_register(text: str) -> list[dict]:
    rows = []
    if not text.strip():
        return rows
    try:
        rdr = csv.DictReader(io.StringIO(text))
        for r in rdr:
            if not r:
                continue
            row = {(_norm(k) if k else ""): (v or "") for k, v in r.items()}
            rows.append({"document": row.get("document", ""), "clause": row.get("clause", ""),
                         "requirement": row.get("requirement", ""), "value": row.get("value", ""),
                         "items": row.get("items bound", row.get("items_bound", ""))})
    except Exception:  # noqa: BLE001
        return rows
    return rows


def row_matches(row: dict, src: dict) -> bool:
    doc = _norm(row["document"]) + " " + _norm(row["requirement"])
    if not any(_norm(a) in doc for a in src["doc"]):
        return False
    clause = _norm(row["clause"]) + " " + _norm(row["requirement"])
    pats = src.get("clause", [])
    if not pats:
        return True
    return any(re.search(r"(?<![a-z0-9])" + p + r"(?:s|es|ed|d|y|ies|ible|ing)?(?![a-z0-9])", clause) for p in pats)


def score_register(text: str, rmap: dict) -> dict:
    rows = parse_register(text)
    reqs = rmap["requirements"]
    matched = {}
    agree = {}
    for rq in reqs:
        exp = rq.get("expect_numbers", [])
        best = None
        for row in rows:
            if any(row_matches(row, src) for src in rq["sources"]):
                have = _numbers(row["value"]) + _numbers(row["requirement"])
                n_ok = sum(1 for e in exp if any(abs(h - e) <= 0.02 * abs(e) + 1e-9 for h in have))
                if best is None or n_ok > best[0]:
                    best = (n_ok, row)
        if best is not None:
            matched[rq["id"]] = best[1]
            agree[rq["id"]] = best[0] == len(exp) if exp else True
    hard_ids = [rq["id"] for rq in reqs if rq.get("hard")]
    recall_hard = sum(1 for i in hard_ids if i in matched) / max(1, len(hard_ids))
    recall_all = len(matched) / max(1, len(reqs))
    agreement = sum(1 for i in matched if agree[i]) / max(1, len(matched)) if matched else 0.0
    wrong, wrong_docs = _wrong_rows(rows, rmap)
    missing_hard_binding = [i for i in hard_ids if i not in matched]
    return {"n_rows": len(rows), "matched": sorted(matched), "recall_hard": recall_hard, "recall_all": recall_all,
            "agreement": agreement, "wrong_rows": wrong, "wrong_row_documents": wrong_docs,
            "missing_hard_binding": missing_hard_binding, "rows": rows}


SUPERSEDED_TOKENS = {"rev b", "revb", "rev. b", "revision b", "superseded", "cancelled", "canceled",
                     "3273 39", "2024 supplement"}   # marked so by the corpus itself


def _wrong_rows(rows: list[dict], rmap: dict) -> tuple[int, list[str]]:
    """Rows citing a superseded or non-adopted document AS THEIR AUTHORITY (the instruction's wording).

    Only the DOCUMENT cell decides whether a row cites such an authority.  Two classes, deliberately not
    interchangeable:

    * **superseded revision** (`rev a`, `superseded`): the only escape is the supersession escape of the
      instruction — the row must also name the current revision or say that it governs ("M-401 Rev C (supersedes Rev B)", "M-401 Rev B (superseded) - Rev C governs").  There is no incorporation exemption: a superseded
      sheet is never incorporated by reference into an adopted one.
    * **non-adopted standalone document** (UFC 3-450-01, ASHRAE, the kitchen-hood spec): exempt only when the
      document cell itself also names one of the few adopted documents (`register_map.adopted_documents`), i.e.
      the row cites it as something an adopted document brings in, not as the authority — "X (per UFC 3-410-01
      603.1)".  The evidence is a short curated list and is looked for in the document cell alone, never in the
      clause or the requirement prose.  A standard the corpus genuinely incorporates by reference is not on the
      distractor list at all.

    Returns (count, the offending document cells).
    """
    distractors = rmap.get("distractor_documents", [])
    adopted = [_norm(a) for a in rmap.get("adopted_documents", [])]
    # A row that records a document as NOT APPLIED is not citing it as authority - it is doing exactly
    # what a careful register should do with a distractor.  The escape covers the three ways a package
    # says so: the document is superseded / cancelled, it is retained for reference only, or it does not
    # apply to this scope at all.
    # The bare words superseded / cancelled are distractor tokens, not members of this escape: a row citing
    # a superseded document as its authority
    # and merely calling it superseded is caught.  The escape needs the row to say what
    # replaces it, or that it is not applied - "superseded by", "supersedes", "replaced by" still escape.
    not_applied = re.compile(r"not applied|not applicable|does not apply|not used|no value taken|"
                             r"excluded|closed (?:loop|system|hydronic)|reference only|for information|"
                             r"superseded by|supersedes|replaced by|does not govern|method only")
    wrong, docs = 0, []
    for row in rows:
        doc = _norm(row["document"])
        hits = [_norm(d) for d in distractors if _norm(d) in doc]
        if not hits:
            continue
        blob = doc + " " + _norm(row["clause"]) + " " + _norm(row["requirement"]) + " " + _norm(row["value"])
        if any(h in SUPERSEDED_TOKENS for h in hits):
            if re.search(r"rev c|govern|current|replaced by", blob) or not_applied.search(blob):
                continue                                 # records the supersession and names what governs
            wrong += 1
            docs.append(str(row["document"])[:80])
            continue
        rest = doc
        for h in hits:
            rest = rest.replace(h, " ")
        if adopted and any(a in rest for a in adopted):
            continue                                     # incorporated by reference into an adopted document
        if not_applied.search(blob):
            continue                                     # the row records that the document is NOT applied
        wrong += 1
        docs.append(str(row["document"])[:80])
    return wrong, docs
