"""Format / issuability families for one submitted specification section (UFS 1-300-02 as incorporated by SOW).

Each check returns (passed: bool, detail: str). Families:
  FMT_STRUCTURE  soft  section number + master title, three PART headings in order, sequential article numbers,
                       end-of-section marker
  FMT_ISSUABLE   hard  no unresolved bracketed options, blanks, notes to specifier, asterisk rules, SpecsIntact tags
  FMT_TAILORING  soft  no Navy- or Air Force-only tailored text in an Army design-bid-build section
  FMT_NO_UFC     soft  no UFC citations in the section text (UFS 1-300-02 2-3.9, design-bid-build)
  FMT_REFERENCES soft  REFERENCES lists exactly the publications cited in the text
  FMT_SUBMITTALS soft  SD headings from the eleven classifications; every "G" carries an Army approver code
  FMT_XREF       soft  every cross-referenced section is in the project manual and carries its exact title
"""
from __future__ import annotations

import re

from .spec_text import Section, norm

BRACKET_RE = re.compile(r"\[[^\]]{0,400}\]|_{3,}")
NOTE_RE = re.compile(r"^\s*note:\s", re.I)
AST_RE = re.compile(r"^\s*\*{8,}\s*$")
TAG_RE = re.compile(r"</?(TAI|SRF|RID|SUB|OLG|OLI|SPT|TTL|TXT|NTE|NPR|DTE|MET|ENG|SCN|STL|PRT|BRK|AST|ITM|LST|REF|ORG|RTL)\b[^>]*>")
UFC_RE = re.compile(r"\bUFC\s*\d-\d{3}-\d{2}[A-Z]?\b", re.I)
SD_NAMES = {1: "preconstruction submittals", 2: "shop drawings", 3: "product data", 4: "samples", 5: "design data",
            6: "test reports", 7: "certificates", 8: "manufacturer's instructions", 9: "manufacturer's field reports",
            10: "operation and maintenance data", 11: "closeout submittals"}
PART_TITLES = {1: "general", 2: "products", 3: "execution"}
# The section date line the instruction requires, in any common form: the UFGS
# revision date ("08/23", "05/25, CHG 2: 02/26"), a numeric or ISO date, or a month and year ("October 2026")
DATE_LINE_RE = re.compile(r"\b(0?[1-9]|1[0-2])/(\d{2}|\d{4})\b|\b\d{4}-\d{2}(-\d{2})?\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b|"
                          r"\b(january|february|march|april|may|june|july|august|september|october|november|december)"
                          r"\s+(\d{1,2},\s*)?\d{4}\b", re.I)
XREF_RE = re.compile(r"\bsection\s+(\d{2} \d{2} \d{2}(?:\.\d{2}(?: \d{2})?)?)(?![\d.])\s*([A-Z0-9][A-Z0-9 ,&/()'\-]{3,90})?", re.I)


def fmt_structure(sec: Section, master: dict | None, expected_number: str):
    probs = []
    if sec.number != expected_number:
        probs.append(f"section number {sec.number!r} != {expected_number!r}")
    if master and norm(sec.title).strip(" .") != norm(master["title"]):
        probs.append(f"title {sec.title!r} != master title {master['title']!r}")
    first_part = next((i for i, t in enumerate(sec.paragraphs) if re.match(r"^\s*part\s*1\b", t, re.I)), len(sec.paragraphs))
    if not any(DATE_LINE_RE.search(t) for t in sec.paragraphs[:first_part]):
        probs.append("no section date line before PART 1")
    heads = [t for t in sec.paragraphs if re.match(r"^\s*part\s*[123]\b", t, re.I) and len(t) < 40]
    got = [(int(re.search(r"[123]", h).group(0)), norm(re.sub(r"^\s*part\s*[123]", "", h, flags=re.I)).strip(" -:.")) for h in heads]
    if [g[0] for g in got] != [1, 2, 3] or any(PART_TITLES[n] != t for n, t in got):
        probs.append(f"PART headings {got}")
    for part in (1, 2, 3):
        nums = [int(a.number.split(".")[1]) for a in sec.articles if a.part == part]
        if nums and nums != list(range(1, len(nums) + 1)):
            probs.append(f"PART {part} article numbers not sequential: {nums[:12]}")
    if not sec.end_marker:
        probs.append("no end-of-section marker")
    return not probs, "; ".join(probs)


def fmt_issuable(sec: Section):
    bad = []
    joined = " ".join(sec.paragraphs)                 # a bracket pair split across printed lines is still one choice
    for m in BRACKET_RE.finditer(joined):
        bad.append(("bracket/blank", joined[max(0, m.start() - 40):m.end() + 40][:120]))
    for t in sec.paragraphs:
        if NOTE_RE.match(t):
            bad.append(("note", t[:90]))
        elif AST_RE.match(t) and "brand name" not in t.lower():
            bad.append(("asterisks", t[:40]))
        elif TAG_RE.search(t):
            bad.append(("tag", t[:90]))
    return not bad, f"{len(bad)} unresolved: {bad[:3]}" if bad else ""


def fmt_tailoring(sec: Section, master: dict | None):
    if not master:
        return True, "no master"
    text = sec.full_text()
    hits = [s for s in master.get("non_army_tailoring", []) if s in text]
    return not hits, f"{len(hits)} non-Army tailored sentences, e.g. {hits[:2]}" if hits else ""


def fmt_no_ufc(sec: Section):
    hits = [m.group(0) for t in sec.paragraphs for m in UFC_RE.finditer(t)]
    return not hits, f"UFC citations: {sorted(set(hits))[:6]}" if hits else ""


def _ref_entries(sec: Section, master: dict | None):
    arts = sec.find_articles(["REFERENCES"], 1)
    if not arts:
        return None
    lines = [t for _, t in arts[0].paras]
    known = set(master.get("ref_designations", [])) if master else set()
    ents = set()
    for ln in lines:
        m = re.match(r"^\s*(.{2,40}?)\s+\((\d{4}|[A-Za-z]{3,9}\s+\d{4})[^)]*\)", ln)
        if m:
            ents.add(m.group(1).strip())
            continue
        for d in known:                              # undated entries (CFR) or reflowed lines
            if norm(ln).startswith(norm(d) + " ") or norm(ln) == norm(d):
                ents.add(d)
    return ents, arts[0]


def fmt_references(sec: Section, master: dict | None):
    got = _ref_entries(sec, master)
    if got is None:
        return False, "no REFERENCES article"
    ents, art = got
    body = norm(" \n".join(t for a in sec.articles if a is not art for t in [a.title] + [p for _, p in a.paras]))
    def cited(d):
        return re.search(r"(?<![a-z0-9])" + re.escape(norm(d)).replace(r"\ ", r"\s*") + r"(?![a-z0-9]|[.\-][a-z0-9])", body) is not None
    orphans = sorted(d for d in ents if not cited(d))
    universe = set(master.get("ref_designations", [])) if master else set()
    missing = sorted(d for d in universe if d not in ents and cited(d) and len(d) > 4)
    ok = not orphans and not missing
    return ok, (f"listed but not cited: {orphans[:5]}; cited but not listed: {missing[:5]}" if not ok else "")


def fmt_submittals(sec: Section, approver_codes=("AE", "DO", "AO", "RO", "PO")):
    arts = sec.find_articles(["SUBMITTALS"], 1)
    if not arts:
        return False, "no SUBMITTALS article"
    probs = []
    last = 0
    joined = " ".join(t for _, t in arts[0].paras)
    for g in re.finditer(r";\s*G\b(?:\s*,\s*([A-Z]{1,3})\b)?", joined):
        if not g.group(1) or g.group(1) not in approver_codes:
            probs.append(f"G without Army approver code: {joined[max(0, g.start() - 50):g.end() + 5]!r}")
    for _, t in arts[0].paras:
        m = re.match(r"^\s*sd-(\d{1,2})\s+(.+?)\s*$", t, re.I)
        if m:
            n = int(m.group(1))
            if SD_NAMES.get(n) != norm(m.group(2)).replace("’", "'"):
                probs.append(f"SD-{n:02d} heading {m.group(2)!r}")
            if n <= last:
                probs.append(f"SD order {n} after {last}")
            last = n
            continue
    return not probs, "; ".join(probs[:4])


def fmt_xref(sec: Section, project_sections: dict):
    """project_sections: {number: title} for every section in the project manual (Division 26 set + SOW table)."""
    probs = []
    for t in [" ".join(sec.paragraphs)]:              # titles broken across printed lines
        for m in XREF_RE.finditer(t):
            num = m.group(1)
            if num == sec.number:
                continue
            if num not in project_sections:
                probs.append(f"Section {num} not in project manual")
                continue
            title = norm(project_sections[num])
            if not norm(t[m.end(1):m.end(1) + len(title) + 4]).strip(" ,.;:").startswith(title):
                probs.append(f"Section {num} without exact title")
    return not probs, "; ".join(sorted(set(probs))[:5])
