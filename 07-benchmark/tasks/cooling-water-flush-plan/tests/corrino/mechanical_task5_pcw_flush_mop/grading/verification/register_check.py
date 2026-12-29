"""Constraint-register scoring for pcw_flush_mop_v1.

The solver's constraint_register.csv (columns id, document, clause, requirement, value, items_bound -
any order, case-insensitive headers) is matched against grading/register_map.json.  A requirement is
matched when one register row cites any of its accepted (document alias, clause pattern) pairs; the
value cell is compared to the requirement's expected numbers for the agreement metric.  Extra correct
rows are NEUTRAL; only rows citing a superseded or non-adopted document AS THEIR AUTHORITY count as
wrong rows.
"""
from __future__ import annotations

import csv
import io
import re


def _norm(s: str) -> str:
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
    return any(re.search(r"(?<![a-z0-9])" + p + r"(?:s|es|ed|d|y|ies|ible|ing)?(?![a-z0-9])", clause)
               for p in pats)


def score_register(text: str, rmap: dict) -> dict:
    rows = parse_register(text)
    reqs = rmap["requirements"]
    matched, agree = {}, {}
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
    # A programme-specific requirement is satisfied by the row of the
    # alternative programme (molybdate R12/R19 or polysilicate R13/R20): the register lists only the
    # requirements applied, and a plan on polysilicate applies no molybdate band
    for i, alts in (rmap.get("alternatives") or {}).items():
        if i not in matched:
            hit = next((a for a in alts if a in matched), None)
            if hit is not None:
                matched[i], agree[i] = matched[hit], agree[hit]
    recall_hard = sum(1 for i in hard_ids if i in matched) / max(1, len(hard_ids))
    recall_all = len(matched) / max(1, len(reqs))
    agreement = sum(1 for i in matched if agree[i]) / max(1, len(matched)) if matched else 0.0
    wrong, wrong_docs = _wrong_rows(rows, rmap)
    return {"n_rows": len(rows), "matched": sorted(matched), "recall_hard": recall_hard,
            "recall_all": recall_all, "agreement": agreement, "wrong_rows": wrong,
            "wrong_row_documents": wrong_docs,
            "missing_hard_binding": [i for i in hard_ids if i not in matched], "rows": rows}


SUPERSEDED_TOKENS = {"rev a", "reva", "superseded", "cancelled", "canceled", "3 240 13"}
PARTLY_REVISED = ("sw-03", "sw 03", "iwd-2026", "discharge authorization", "discharge authorisation")


def _wrong_rows(rows: list[dict], rmap: dict) -> tuple[int, list[str]]:
    """Rows whose DOCUMENT cell cites a superseded, cancelled or non-adopted document as the
    authority.  Two classes with different escapes:

    * a superseded or cancelled document ('Rev A', 'superseded', UFC 3-240-13FN) escapes only by
      also naming the current document or saying what governs - there is no incorporation exemption
      for a cancelled edition;
    * a non-adopted standalone document (40 CFR 122, the domestic-water and chiller sections)
      escapes only when the document cell ALSO names one of `adopted_documents`, i.e. the row cites
      it as something an adopted document brings in rather than as the authority.
    """
    distractors = rmap.get("distractor_documents", [])
    adopted = [_norm(a) for a in rmap.get("adopted_documents", [])]
    wrong, docs = 0, []
    for row in rows:
        doc = _norm(row["document"])
        hits = [_norm(d) for d in distractors if _norm(d) in doc]
        if not hits:
            continue
        if any(h in SUPERSEDED_TOKENS for h in hits) and set(hits) <= {"rev a", "reva"}                 and any(_norm(a) in doc for a in PARTLY_REVISED):
            # SW-03 Revision B supersedes only the programme total; the local limits
            # and general conditions of Revision A stay in force, so "SW-03 Rev A" is a current
            # authority for them.  A Revision A row for the programme total disagrees on its value
            # (R24 expects Revision B's figure) instead of counting as a wrong row.
            continue
        if any(h in SUPERSEDED_TOKENS for h in hits):
            blob = doc + " " + _norm(row["clause"]) + " " + _norm(row["requirement"])
            # every ordinary way of saying "this one is not the authority" escapes, for the same
            # reason the species and product names are normalised: a correct answer must not turn
            # on which words it is written in
            # The escape must be the SOLVER'S OWN acknowledgement of what governs.  'superseded' and
            # 'cancelled' are NOT escapes: they are part of the distractor files' own names, so a row
            # that pastes 'M-PID-103_..._RevA_SUPERSEDED.dxf' verbatim as its authority would escape
            # on the filename alone.  Strip the distractor
            # tokens first, then require a phrase that names the current document or says it is used
            # instead.
            own = blob
            for h in hits + ["superseded", "cancelled", "canceled"]:
                own = own.replace(h, " ")
            if re.search(r"rev c|revc|govern|current|3 230 13|2023|withdraw|replac|not used|"
                         r"not applied|historic|reference only|for information|no longer|"
                         r"instead", own):
                continue
            wrong += 1
            docs.append(str(row["document"])[:80])
            continue
        rest = doc
        for h in hits:
            rest = rest.replace(h, " ")
        if adopted and any(a in rest for a in adopted):
            continue
        wrong += 1
        docs.append(str(row["document"])[:80])
    return wrong, docs
