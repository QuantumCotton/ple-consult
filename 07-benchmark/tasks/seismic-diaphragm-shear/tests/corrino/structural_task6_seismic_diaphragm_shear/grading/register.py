"""Score the solver's constraint register against the builder's map.

Matching is on document + clause, through the alias lists in the map (so the solver may cite the
document by its number, by its title, or - for a requirement the project documents take from the
standard - by the ASCE/SEI clause itself), with value agreement inside the requirement's tolerance.

The precision term counts rows that SHOULD NOT have been filed: rows whose source is a superseded
document, another building, or another load case.  Extra correct rows are neutral, so a solver is
never penalised for documenting more genuine requirements than the map happens to index.
"""
from __future__ import annotations

import math
import re


def _norm(s):
    return re.sub(r"[^A-Z0-9]+", " ", str(s or "").upper()).strip()


def _clause_match(want, got):
    """A clause matches if its significant tokens all appear in the cited clause (or vice versa)."""
    w, g = _norm(want), _norm(got)
    if not w or not g:
        return False
    if w in g or g in w:
        return True
    wt = [t for t in w.split() if t not in ("SECTION", "CLAUSE", "TABLE", "STEP", "NOTE")]
    gt = [t for t in g.split() if t not in ("SECTION", "CLAUSE", "TABLE", "STEP", "NOTE")]
    if not wt:
        return False
    return all(t in gt for t in wt)


_NUM = re.compile(r"[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def _value_match(want, got, tol):
    """Does the cited value carry the required one?

    Engineers write register values the way they write them on a drawing: "Ie = 1.25",
    "R = 4, Omega_0 = 2.5, Cd = 4", "40 ft limit; hn = 28 ft", "$395,000". Taking the first
    whitespace token and calling float() on it fails on every one of those and scores the
    grader's parser instead of the solver's work, so every number in the cell is considered and
    the row matches if ANY of them is the required value.
    """
    if isinstance(want, str):
        w, g = _norm(want), _norm(got)
        return bool(w) and bool(g) and (w in g or g in w)
    try:
        target = float(want)
    except (TypeError, ValueError):
        return False
    text = str(got if got is not None else "")
    vals = []
    for m in _NUM.finditer(text):
        try:
            vals.append(float(m.group(0).replace(",", "")))
        except ValueError:
            continue
    if not vals:
        return False
    lim = max(tol * abs(target), tol)
    return any(abs(v - target) <= lim for v in vals)


def _doc_match(rmap, doc_key, cited, standard_clause):
    entry = rmap["docs"].get(doc_key)
    c = _norm(cited)
    if not c:
        return False
    if entry:
        for a in entry["aliases"]:
            if _norm(a) in c:
                return True
    # the governing standard itself, where the project document only carries it by reference
    if standard_clause:
        for a in rmap["standard_aliases"]:
            if _norm(a) in c:
                return True
    return False


def score(rmap, rows):
    """Returns (registered requirement ids, metrics)."""
    matched, detail = set(), {}
    for r in rmap["requirements"]:
        hit = None
        sources = [(r["doc"], r["clause"])] + [tuple(a) for a in r["alt_sources"]]
        for row in rows:
            cited_doc = row.get("doc")
            cited_clause = row.get("clause")
            ok_doc = any(_doc_match(rmap, d, cited_doc, r.get("standard_clause"))
                         for d, _ in sources)
            if not ok_doc:
                continue
            ok_clause = any(_clause_match(c, cited_clause) for _, c in sources)
            if not ok_clause and r.get("standard_clause"):
                ok_clause = _clause_match(r["standard_clause"], cited_clause)
            if not ok_clause:
                continue
            if _value_match(r["value"], row.get("value"), r.get("tol", 0.02)):
                hit = row
                break
        if hit is not None:
            matched.add(r["id"])
        detail[r["id"]] = hit is not None

    wrong = []
    for row in rows:
        c = _norm(row.get("doc"))
        if not c:
            continue
        for bad, aliases in rmap["bad_docs"].items():
            if any(_norm(a) in c for a in aliases):
                wrong.append(f"{bad}: {str(row.get('doc'))[:60]}")
                break

    total = len(rmap["requirements"])
    hard = [r for r in rmap["requirements"] if r["hard"]]
    metrics = {
        "rows": len(rows),
        "recall": len(matched) / total if total else 0.0,
        "hard_recall": (sum(1 for r in hard if r["id"] in matched) / len(hard)) if hard else 0.0,
        "wrong_rows": len(wrong),
        "wrong_examples": wrong[:5],
        "matched": sorted(matched),
        "missing": sorted(r["id"] for r in rmap["requirements"] if r["id"] not in matched),
    }
    return matched, metrics


def unregistered_families(rmap, matched):
    """Families whose supporting HARD requirements are not all in the register.

    A family is only 'engineered' on an item when it is satisfied AND the requirements that govern
    it were found and cited; this is what makes navigating the corpus a measured property rather
    than an input property.
    """
    bad = {}
    for r in rmap["requirements"]:
        if not r["hard"]:
            continue
        if r["id"] not in matched:
            bad.setdefault(r["family"], []).append(r["id"])
    return bad
