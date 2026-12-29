"""Grade one submission.zip for div26_specs.

Package (instruction.md): `specs/*.docx` — one DOCX per project specification section (identified by the
"SECTION nn nn nn" line inside the document, not by the file name) — and `design_basis.xlsx` with sheets
Sections, ShortCircuit, Register, Findings.

Items = the project's Division 26 sections (grading/data/truth.json "items"); the split (dev / heldout) selects
which items count. Per item:
    P = the section DOCX is present and parseable (section number found, >= 1 PART heading)
    families = the format families (format_checks.py) + every truth family with >= 1 assertion bound to the item
               + SECTION_SET (soft)
    p = passed / N ; G = P * all hard families pass ; A = P * all families pass
    O = over-specification credit (FAR 11.002(a)(1)(ii)) over the item's objective assertions:
        for an "at least" requirement credit = min(1, governing / specified); for "at most" min(1, specified /
        governing); an item with no objective assertion has O = 1; O = 0 when a HARD register requirement that
        binds the item is missing from the Register sheet
    score_item = 0.20 p^2 + 0.50 G O + 0.30 A O ; score = mean over the split's items
    (a perfect section scores exactly 1.0)
"""
from __future__ import annotations

import io
import json
import math
import re
import zipfile
from pathlib import Path

from . import format_checks as fc
from . import sim_checks as sk
from .docx_io import read_docx
from .spec_text import Section, forbid_any, norm, number_check, parse_section, require_all, require_any, scope_text

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
MAX_MEMBER = 25 * 1024 * 1024
MAX_MEMBERS = 400


def _load(name):
    return json.loads((DATA / name).read_text())


# ------------------------------------------------------------------------------------------------ package reading
def read_package(zip_path) -> dict:
    out = {"sections": {}, "duplicates": [], "unparseable": [], "workbook": None, "errors": []}
    try:
        z = zipfile.ZipFile(zip_path)
    except Exception as e:  # noqa: BLE001
        out["errors"].append(f"not a zip: {type(e).__name__}")
        return out
    infos = [i for i in z.infolist() if not i.is_dir()]
    if len(infos) > MAX_MEMBERS:
        out["errors"].append("too many members")
        infos = infos[:MAX_MEMBERS]
    # The package layout of the instruction is enforced. Sections are read only from a
    # specs/ folder and the workbook only as design_basis.xlsx at the archive root or beside that specs/ folder (a
    # single wrapping folder is tolerated).
    spec_roots = set()                  # "" or "wrapper/": the folder that holds specs/
    for i in infos:
        k = ("/" + i.filename.lower()).find("/specs/")
        if k >= 0:
            spec_roots.add(i.filename.lower()[:k])
    for i in infos:
        name = i.filename
        if i.file_size > MAX_MEMBER or name.startswith("__MACOSX"):
            continue
        low = name.lower()
        if low.endswith(".docx") and not re.search(r"(^|/)specs/[^/]+$", low):
            out["unparseable"].append(f"{name}: not in specs/")
            continue
        if low.endswith("design_basis.xlsx") and low.rsplit("/", 1)[-1] == "design_basis.xlsx" and \
                low[:-len("design_basis.xlsx")] not in ({""} | spec_roots):
            out["errors"].append(f"{name}: design_basis.xlsx not at the package root")
            continue
        if low.endswith(".docx"):
            try:
                paras = [p["text"] for p in read_docx(io.BytesIO(z.read(i)))]
                sec = parse_section(paras)
            except Exception as e:  # noqa: BLE001
                out["unparseable"].append(f"{name}: {type(e).__name__}")
                continue
            if not sec.number:
                out["unparseable"].append(f"{name}: no SECTION line")
                continue
            if sec.number in out["sections"]:
                out["duplicates"].append(sec.number)
                continue
            out["sections"][sec.number] = sec
        elif low.rsplit("/", 1)[-1] == "design_basis.xlsx" and out["workbook"] is None:
            try:
                out["workbook"] = read_workbook(io.BytesIO(z.read(i)))
            except Exception as e:  # noqa: BLE001
                out["errors"].append(f"design_basis.xlsx: {type(e).__name__}")
    return out


def read_workbook(fp) -> dict:
    from openpyxl import load_workbook
    wb = load_workbook(fp, read_only=True, data_only=True)
    sheets = {}
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        hdr = [norm(str(h)) if h is not None else "" for h in rows[0]]
        recs = []
        for r in rows[1:5000]:
            if r is None or all(v is None or str(v).strip() == "" for v in r):
                continue
            recs.append({hdr[j]: r[j] for j in range(min(len(hdr), len(r))) if hdr[j]})
        sheets[norm(ws.title)] = recs
    return sheets


# ------------------------------------------------------------------------------------------------ assertions
def eval_assertion(a: dict, sec: Section, pkg: dict, ctx: dict | None = None) -> tuple[bool, dict]:
    t = a["type"]
    scope = a.get("scope", {})
    # An assertion may apply only when the section itself states a condition (for example the
    # UFGS note that deletes the CATV outlet paragraphs when Section 27 05 13.43 is used)
    if a.get("only_if") and not require_any(norm(" \n".join(sec.paragraphs)), a["only_if"]):
        return True, {"not_applicable": "condition absent from the section"}
    if t in ("require", "require_all", "forbid", "number"):
        text = scope_text(sec, scope)
    if t == "require":
        return require_any(text, a["phrases"]), {}
    if t == "require_all":
        return require_all(text, a["phrases"]), {}
    if t == "forbid":
        if not scope.get("article"):
            # a forbidden choice is a requirement in the text, not a publication title in REFERENCES
            keep = [x for x in sec.articles if norm(x.title) != "references" and (not scope.get("part") or x.part == scope["part"])]
            text = norm(" \n".join(x.title + " \n" + x.text for x in keep))
        return forbid_any(text, a["phrases"]), {}
    if t == "number":
        ok, found = number_check(text, a["near"], a["dim"], a["cmp"], a["value"], a.get("tol", 0.0),
                                 a.get("window", 160), a.get("mode", "any"), a.get("before", 60))
        return ok, {"found": found[:6]}
    if t == "article_absent":
        arts = sec.find_articles(a["article"], scope.get("part"))
        return not arts, {}
    if t == "article_present":
        arts = sec.find_articles(a["article"], scope.get("part"))
        return bool(arts), {}
    if t == "sheet_number":
        return sheet_number(pkg.get("workbook"), a), {}
    if t == "findings_row":
        return findings_row(pkg.get("workbook"), a)
    if t == "sccr_forbid_below":
        fc = (ctx or {}).get("fc", {})
        gov = sk.governing_rating_a(fc, a["buses"])
        if gov is None:
            return False, {"error": "no study"}
        volts = max((fc[b]["volts"] for b in a["buses"] if b in fc), default=480)
        series = [r for r in sk.bm.STD_SCCR[480 if volts > 240 else 208] if r * 1000 < gov - 1e-9]
        if not series:
            return True, {"governing_a": gov, "below": []}
        ka = "|".join(str(r) for r in series)
        amps = "|".join(f"{r},?000" for r in series)
        pat = (rf"\b({ka})\s*(ka|kaic|kilo-?amperes?)\b|\b({amps})\s*"
               r"(amperes?|amps?|a\b|rms|symmetrical|sym\b)")
        arts = sec.find_articles(scope.get("article", []), scope.get("part")) if scope.get("article") else []
        text = scope_text(sec, scope) if arts or not scope.get("article") else scope_text(sec, {"part": scope.get("part")})
        return forbid_any(text, ["re:" + pat]), {"governing_a": gov, "below": series}
    if t == "sccr_number":
        gov = sk.governing_rating_a((ctx or {}).get("fc", {}), a["buses"])
        if gov is None:
            return False, {"error": "no study"}
        text = scope_text(sec, scope)
        ok, found = number_check(text, a["near"], a.get("dim", "current"), a.get("cmp", "ge"), gov,
                                 a.get("tol", 0.0), a.get("window", 160), a.get("mode", "any"))
        return ok, {"found": found[:6], "governing_a": gov}
    return False, {"error": f"unknown assertion type {t}"}


def _num(v):
    try:
        if isinstance(v, str):
            v = re.sub(r"[^\d.\-eE]", "", v)
        f = float(v)
        return f if math.isfinite(f) else None
    except Exception:  # noqa: BLE001
        return None


def sheet_number(wb, a) -> bool:
    if not wb:
        return False
    rows = wb.get(norm(a["sheet"]), [])
    key_col, key = norm(a["key_col"]), norm(str(a["key"]))
    for r in rows:
        if norm(str(r.get(key_col, ""))) == key:
            v = _num(r.get(norm(a["col"])))
            if v is None:
                return False
            if a["cmp"] == "eq":
                return abs(v - a["value"]) <= a.get("tol", 0.0) * max(1.0, abs(a["value"]))
            if a["cmp"] == "ge":
                return v >= a["value"]
            if a["cmp"] == "le":
                return v <= a["value"]
    return False


def findings_row(wb, a) -> tuple[bool, dict]:
    """True when the Findings sheet carries a row that reports this defect: every pattern in `all_of` must match
    somewhere in the row, and `correction` (when given) must match the row's correction or requirement text."""
    if not wb:
        return False, {}
    rows = wb.get("findings", [])
    pats = [re.compile(x, re.I) for x in a["all_of"]]
    corr = re.compile(a["correction"], re.I) if a.get("correction") else None
    for r in rows:
        blob = " ".join(str(v) for v in r.values() if v is not None)
        if not all(p.search(blob) for p in pats):
            continue
        if corr:
            # the correction is read only from the sheet's `correction` column
            if not corr.search(str(r.get("correction", "") or "")):
                continue
        return True, {"matched_row": str(r.get("finding_id", ""))[:40]}
    return False, {"findings_rows": len(rows)}


def objective_credit(a: dict, sec: Section, ctx: dict | None = None) -> float | None:
    ob = a.get("objective")
    if not ob:
        return None
    if a["type"] == "sccr_number":
        gov = sk.governing_rating_a((ctx or {}).get("fc", {}), a["buses"])
        if gov is None:
            return 0.0
        ob = {"kind": ob.get("kind", "min"), "governing": gov}
    text = scope_text(sec, a.get("scope", {}))
    _, found = number_check(text, a["near"], a["dim"], "ge", 0.0, 0.0, a.get("window", 160), before=a.get("before", 60))
    vals = [v for v in found if v > 0]
    if not vals:
        return 0.0
    gov = float(ob["governing"])
    # For a single performance value the most restrictive compliant value stated near the
    # requirement is taken as the specified value, so quoting the governing value beside a stricter one does not hide
    # the over-specification. Short-circuit ratings keep the closest compliant value, because a section legitimately
    # lists the ratings of several buses side by side.
    strict = a["type"] != "sccr_number"
    if ob["kind"] == "min":        # at least `gov` required; specifying more is restrictive
        elig = [v for v in vals if v >= gov * (1 - 1e-6)]
        spec = (max(elig) if strict else min(elig)) if elig else max(vals)
        return max(0.0, min(1.0, gov / spec))
    elig = [v for v in vals if v <= gov * (1 + 1e-6)]
    spec = (min(elig) if strict else max(elig)) if elig else min(vals)
    return max(0.0, min(1.0, spec / gov))


# ------------------------------------------------------------------------------------------------ register
def _loose(p: str) -> str:
    """Let a literal hyphen or a \\s* in a document/clause pattern also match a space, a hyphen or nothing, so
    'IES 26', 'IES26' and 'UFS 1 300 02' match patterns written as 'IES-?26' / 'UFS\\s*1-300-02'."""
    p = p.replace(r"\s*", "\x00")
    out, depth, i = [], 0, 0
    while i < len(p):
        ch = p[i]
        if ch == "\\" and i + 1 < len(p):
            out.append(p[i:i + 2]); i += 2; continue
        if ch == "[":
            depth += 1
        elif ch == "]" and depth:
            depth -= 1
        if ch == "-" and depth == 0:
            if i + 1 < len(p) and p[i + 1] == "?":
                i += 1
            out.append("[\\s\\-]?")
        else:
            out.append(ch)
        i += 1
    return "".join(out).replace("\x00", "[\\s\\-]*")


def _compile_all(pats):
    res = []
    for p in pats:
        for q in {p, _loose(p)}:
            try:
                res.append(re.compile(q, re.I))
            except re.error:
                pass
    return res


SECTION_NO_RE = re.compile(r"(?<!\d)(\d{2})[\s\-.]?(\d{2})[\s\-.]?(\d{2})(?!\d)")


def applies_to_binds(value, binds) -> bool:
    """True when a Register row's applies_to names at least one section the requirement binds, or reads 'all'.
    The Register sheet defines applies_to, so a row with no section applicability does
    not register a requirement for any section; any bound section is accepted, not only the one being graded."""
    text = str(value or "")
    if re.search(r"\ball\b", text, re.I):
        return True
    named = {f"{a} {b} {c}" for a, b, c in SECTION_NO_RE.findall(text)}
    return bool(named & set(binds))


def register_matches(wb, req: dict) -> bool:
    if not wb:
        return False
    rows = wb.get("register", [])
    doc_pats = _compile_all(req["documents"])
    cl_pats = _compile_all(req["clauses"])
    for r in rows:
        doc = str(r.get("document", "") or "")
        cl = str(r.get("clause", "") or "")
        both = f"{doc} {cl}"
        if not any(p.search(both) for p in doc_pats):
            continue
        if not any(p.search(cl) or p.search(both) for p in cl_pats):
            continue
        if req.get("value_phrases"):
            val = norm(f"{r.get('value', '')} {r.get('requirement', '')}")
            if not require_any(val, req["value_phrases"]):
                continue
        if not applies_to_binds(r.get("applies_to"), req.get("binds", [])):
            continue
        return True
    return False


# ------------------------------------------------------------------------------------------------ fidelity
FIDELITY_MIN = 0.35         # share of the guide-specification boilerplate fingerprint the section must retain
LENGTH_RATIO_MAX = 2.5      # section words / gold words


MARKER_RE = re.compile(r"(?:(?<=\s)|^)(?:\(?[a-z0-9]{1,3}[.)]|\d+(?:\.\d+)+)(?=\s)")


def joined_sentences(paragraphs) -> list[str]:
    """Sentences of the whole section text, independent of how the text is broken into paragraphs or lines
    (a solver copying PDF lines yields one paragraph per printed line): join, drop list markers and paragraph
    numbers, split on sentence punctuation, keep sentences of >= 8 words."""
    text = norm(" ".join(paragraphs))
    text = MARKER_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text)
    out = []
    for x in re.split(r"(?<=[.:;])\s+", text):
        x = x.strip(" .;:")
        if len(x.split()) >= 8:
            out.append(x)
    return out


def _sentence_hashes(paragraphs) -> set[str]:
    import hashlib
    return {hashlib.sha1(x.encode()).hexdigest()[:16] for x in joined_sentences(paragraphs)}


def fidelity(sec: Section, fp: dict | None) -> tuple[float, float]:
    if not fp or not fp.get("hashes"):
        return 1.0, 1.0
    got = _sentence_hashes(sec.paragraphs)
    cov = len(got & set(fp["hashes"])) / len(fp["hashes"])
    words = sum(len(t.split()) for t in sec.paragraphs)
    return cov, words / max(1, fp.get("gold_words", 1))


# ------------------------------------------------------------------------------------------------ section set
EXTRA_OWNER = [  # (number prefix of an out-of-scope Division 26 section, project section whose scope it belongs to)
    ("26 23", "26 24 13"), ("26 28", "26 24 13"), ("26 22", "26 24 13"), ("26 13", "26 24 13"), ("26 11", "26 24 13"),
    ("26 55", "26 56 00"), ("26 56", "26 56 00"), ("26 52", "26 51 00"), ("26 33", "26 36 23"), ("26 32", "26 32 15"),
    ("26 35", "26 32 15"), ("26 41", "26 41 00"), ("26 42", "26 41 00"), ("26 05", "26 05 73"), ("26 08", "26 08 00"),
]


def extra_owner(number: str, items: dict) -> str:
    """An out-of-scope section is charged to ONE project section — the one whose scope it duplicates or displaces
    (default 26 20 00, the interior distribution section that carries metering, wiring and distribution) — so a single
    wrong section choice costs one family in one section, not a family in every section."""
    for pre, owner in EXTRA_OWNER:
        if number.startswith(pre) and owner in items:
            return owner
    return "26 20 00" if "26 20 00" in items else next(iter(items))


def sections_sheet_lists(wb, item: str) -> bool:
    """True when the Sections sheet has a row for `item` (section number in any common spacing) with a non-empty
    title and basis."""
    for r in (wb or {}).get("sections", []):
        nums = {f"{a} {b} {c}" for a, b, c in SECTION_NO_RE.findall(str(r.get("number", "") or ""))}
        if item in nums and str(r.get("title", "") or "").strip() and str(r.get("basis", "") or "").strip():
            return True
    return False


# ------------------------------------------------------------------------------------------------ main
def sheet_rows(wb, name):
    return wb.get(norm(name), []) if wb else []


def run_sim_checks(wb, truth) -> tuple[dict, dict, dict]:
    """Re-simulate the declared design once per submission.  Returns
    {family: ok}, {objective name: credit}, {family: detail} — the families are bound to sections by
    truth["sim_families"], the objectives to sections by truth["sim_objectives"]."""
    fam, det = {}, {}
    fe = sk.check_feeders(sheet_rows(wb, "Feeders"))
    ph = sk.check_photometric(sheet_rows(wb, "Photometric"))
    stp = sk.check_steps(sheet_rows(wb, "StepLoad"))
    for src in (fe, ph, stp):
        for k, v in src.items():
            if k.isupper():
                fam[k] = bool(v)
    det["feeders"] = fe.get("detail", {})
    det["photometric"] = {"spaces": ph.get("detail", {}), "lpd": ph.get("lpd")}
    det["steps"] = stp.get("sim", {})
    bounds = truth.get("bounds", {})
    obj = {
        "conductor": sk.objective_conductor(fe) if bounds.get("copper") is None else
                     (0.0 if not fe.get("total_copper") else max(0.0, min(1.0, bounds["copper"] / fe["total_copper"]))),
        "lighting": sk.objective_lighting(ph, bounds["lighting"]) if bounds.get("lighting") is not None
                    else sk.objective_lighting(ph, sk.lighting_power_bound()),
        "steps": (0.0 if not stp.get("n_steps") else
                  max(0.0, min(1.0, (bounds.get("steps") or sk.step_bound()) / stp["n_steps"]))),
    }
    return fam, obj, det


def grade(zip_path, split: str = "heldout") -> dict:
    truth = _load("truth.json")
    masters = _load("master_index.json")
    split_items = [s for s, v in truth["items"].items() if v["split"] == split]
    pkg = read_package(zip_path)
    wb = pkg.get("workbook")
    fams = truth["families"]
    project_sections = truth["project_sections"]
    reg_missing = [r["req_id"] for r in truth["register"] if r.get("hard") and not register_matches(wb, r)]
    reg_found = [r["req_id"] for r in truth["register"] if register_matches(wb, r)]
    # sections of the project manual that another task order delivers are neither graded nor charged as extra
    other = set(truth.get("other_task_order", []))
    extra_div26 = sorted(n for n in pkg["sections"] if n.startswith("26") and n not in truth["items"] and n not in other)

    fid = _load("fidelity.json") if (DATA / "fidelity.json").exists() else {}
    sim_fams, sim_obj, sim_det = run_sim_checks(wb, truth)
    design = sk.declared_design(sheet_rows(wb, "Feeders"))
    study = sk.check_shortcircuit(sheet_rows(wb, "ShortCircuit"), design)
    for k, v in study.items():
        if k.isupper():
            sim_fams[k] = bool(v)
    sim_det["shortcircuit"] = study.get("detail", {})
    ctx = {"fc": study.get("fc", {}), "design": design}
    sim_map = truth.get("sim_families", {})
    sim_obj_map = truth.get("sim_objectives", {})
    per_item = {}
    fam_sat = {}
    total = 0.0
    for item in split_items:
        sec = pkg["sections"].get(item)
        rec = {"present": sec is not None}
        cov, ratio = fidelity(sec, fid.get(item)) if sec is not None else (0.0, 0.0)
        rec.update({"fidelity_coverage": round(cov, 3), "length_ratio": round(ratio, 2)})
        if sec is None or not sec.parts_found or cov < FIDELITY_MIN or ratio > LENGTH_RATIO_MAX:
            rec.update({"P": 0, "p": 0.0, "G": 0, "A": 0, "O": 0.0, "score": 0.0,
                        "not_scored_reason": "missing" if sec is None else ("no PART headings" if not sec.parts_found else
                                             "not an edited guide specification (fidelity/length)")})
            per_item[item] = rec
            continue
        master = masters.get(item)
        results = {}
        results["FMT_STRUCTURE"] = fc.fmt_structure(sec, master, item)
        results["FMT_ISSUABLE"] = fc.fmt_issuable(sec)
        results["FMT_TAILORING"] = fc.fmt_tailoring(sec, master)
        results["FMT_NO_UFC"] = fc.fmt_no_ufc(sec)
        results["FMT_REFERENCES"] = fc.fmt_references(sec, master)
        results["FMT_SUBMITTALS"] = fc.fmt_submittals(sec)
        results["FMT_XREF"] = fc.fmt_xref(sec, project_sections)
        mine = [x for x in extra_div26 if extra_owner(x, truth["items"]) == item]
        dup = item in pkg["duplicates"]
        # the section must also be listed on the Sections sheet with a title and a basis
        listed = sections_sheet_lists(wb, item)
        results["SECTION_SET"] = (not mine and not dup and listed,
                                  f"out-of-scope Division 26 sections charged to this section: {mine}; duplicate: {dup}; "
                                  f"listed on Sections sheet with title and basis: {listed}")
        by_family: dict[str, list] = {}
        credits = []
        for a in truth["assertions"]:
            if a["section"] != item:
                continue
            ok, info = eval_assertion(a, sec, pkg, ctx)
            by_family.setdefault(a["family"], []).append((a["id"], ok, info))
            c = objective_credit(a, sec, ctx) if ok else None
            if a.get("objective"):
                credits.append(c if c is not None else 0.0)
        for f, lst in by_family.items():
            bad = [(i, inf) for i, ok, inf in lst if not ok]
            results[f] = (not bad, f"failed {bad[:4]}" if bad else "")
        for f, spec in sim_map.items():
            # A simulated family may bind several sections ("sections"), so the generator step
            # sequence is scored in 26 32 15 (held-out) as well as in 26 36 23
            if spec.get("section") == item or item in spec.get("sections", []):
                results[f] = (sim_fams.get(f, False), f"re-simulated design: {f}")
        def _w(f):
            return float(fams.get(f, {}).get("weight", 1.0))
        n = len(results)
        wsum = sum(_w(f) for f in results) or 1.0
        passed = sum(1 for ok, _ in results.values() if ok)
        hard_ok = all(ok for f, (ok, _) in results.items() if fams.get(f, {}).get("tag") == "hard")
        all_ok = passed == n
        oname = sim_obj_map.get(item)
        if oname:
            credits.append(sim_obj[oname])
        O = (sum(credits) / len(credits)) if credits else 1.0
        binds_missing = [r for r in truth["register"] if r.get("hard") and item in r.get("binds", []) and r["req_id"] in reg_missing]
        if binds_missing:
            O = 0.0
        p = sum(_w(f) for f, (ok, _) in results.items() if ok) / wsum
        G, A = int(hard_ok), int(all_ok)
        # A section that violates a governing requirement
        # (G = 0) is not issuable as the project specification, so the share of credit it keeps from the constraint
        # count is 0.20 p^2; a fully compliant section scores exactly 1.0
        s = 0.20 * p * p + 0.50 * G * O + 0.30 * A * O
        rec.update({"P": 1, "p": round(p, 4), "G": G, "A": A, "O": round(O, 4), "score": round(s, 4),
                    "objective": oname, "n_families": n,
                    "families": {f: {"ok": ok, "tag": fams.get(f, {}).get("tag", "soft"),
                                     "weight": _w(f), "detail": d[:300]} for f, (ok, d) in results.items()},
                    "register_missing_binding": [r["req_id"] for r in binds_missing]})
        for f, (ok, _) in results.items():
            fam_sat.setdefault(f, []).append(ok)
        per_item[item] = rec
        total += s
    score = total / len(split_items) if split_items else 0.0
    ps = [per_item[i]["p"] for i in split_items]
    hard_total = sum(1 for r in truth["register"] if r.get("hard"))
    return {
        "combined_score": round(score, 6), "split": split, "parse_ok": bool(pkg["sections"]),
        "mean_p": round(sum(ps) / len(ps), 4) if ps else 0.0,
        "hard_pass_rate": round(sum(per_item[i]["G"] for i in split_items) / len(split_items), 4) if split_items else 0.0,
        "full_compliance_rate": round(sum(per_item[i]["A"] for i in split_items) / len(split_items), 4) if split_items else 0.0,
        "objective_raw": round(sum(per_item[i]["O"] for i in split_items) / len(split_items), 4) if split_items else 0.0,
        "register_recall_hard": round(1 - len(reg_missing) / hard_total, 4) if hard_total else 1.0,
        "register_missing_hard": reg_missing, "register_found": len(reg_found),
        "families_satisfied": {f: all(v) for f, v in fam_sat.items()},
        "family_pass_fraction": {f: round(sum(v) / len(v), 3) for f, v in fam_sat.items()},
        "per_item": per_item, "extra_sections": extra_div26, "unparseable": pkg["unparseable"][:10],
        "package_errors": pkg["errors"][:5],
        "sim_families": sim_fams, "sim_objectives": {k: round(v, 4) for k, v in sim_obj.items()},
        "sim_detail": sim_det,
    }
