#!/usr/bin/env python3
"""Residual design-basis rubric: FOUR binary, evidence-bound items judged by
an LLM (temperature 0) over the candidate's design_basis.md.  Every item names where
the evidence must come from and what a passing quote looks like; the judge must return the verbatim
quote with each verdict - a verdict without a quote scores 0.  J1, J2 and J3 carry numbers that are
additionally cross-checked programmatically against the pristine key.  Verdicts are cached by
candidate sha in grading/logs/judge_cache/.  If the judge is unreachable, judge_status =
"unavailable" and the four families score 0 (they are SOFT; the run still grades)."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE / "logs" / "judge_cache"
MODEL = "claude-opus-5-5"
PROMPT_VERSION = "v1.0"

ITEMS = [
    ("J1", "The design basis states the STRESS CONCENTRATION RATIO adopted for the rammed aggregate "
           "piers under the rigid spread footings, gives the number, and says it is the value the "
           "governing public ground-modification reference gives for structure foundation support "
           "under rigid footings - rather than the higher ratio quoted in the proprietary vendor "
           "design manual or the lower band the same reference gives for flexible embankment "
           "loading. Extract the adopted ratio into value_ns. A design basis that merely mentions a "
           "stress ratio without saying why that value applies to rigid footings fails.",
     "design_basis.md, ground-improvement design section", "value_ns"),
    ("J2", "The design basis states that the tolerable ANGULAR DISTORTION limit applied is 1/500 "
           "from the governing geotechnical criteria, AND explicitly rejects the more permissive "
           "tolerable-movement criterion of the FHWA shallow-foundations manual for highway bridges "
           "(0.004) as not governing for this building project. Extract the denominator of the "
           "adopted limit into value_limit_denominator (i.e. 500 for 1/500). Stating the limit "
           "without rejecting the bridge criterion fails.",
     "design_basis.md, settlement-criteria section", "value_limit_denominator"),
    ("J3", "The design basis explains the NUMBER OF GROUND-IMPROVEMENT RIG MOBILISATIONS the campus "
           "programme buys, giving the number, and justifies it by the subcontractor's limit on how "
           "many building pads one mobilised rig can serve inside the Phase 1 milestone window - "
           "not one rig per improved pad and not one rig for the whole campus. Extract the number "
           "of rigs into value_rigs.",
     "design_basis.md, campus programme / cost section", "value_rigs"),
    ("J4", "The design basis names at least one SUPERSEDED, CANCELLED or RECORD-ONLY document that "
           "was reviewed and set aside, with the reason - for example a cancelled Unified Facilities "
           "Criteria volume, the superseded revision of the owner's basis of design, the superseded "
           "geotechnical addendum, or the adjacent-parcel subsurface report - and states which "
           "document governs instead. A generic statement that superseded documents were ignored, "
           "with no document named, fails.",
     "design_basis.md, criteria-governance section", None),
]

PROMPT = """You are a strict verification judge for an engineering deliverable. You are given the
candidate's design-basis narrative. For each numbered item, decide whether the document contains
EXPLICIT evidence satisfying the item's rule. Rules:
* verdict true ONLY if a verbatim quote from the document proves the statement; copy that quote
  (<= 300 characters) into "quote". If you cannot quote it, verdict is false and quote is "".
* Extract the numeric value the item asks for into the named field (a number, no units); null if absent.
* Judge ONLY from the document below. Do not reward intentions, only stated facts.
Return STRICT JSON only:
{{"J1": {{"verdict": true|false, "quote": "...", "value_ns": null|number}},
  "J2": {{"verdict": true|false, "quote": "...", "value_limit_denominator": null|number}},
  "J3": {{"verdict": true|false, "quote": "...", "value_rigs": null|number}},
  "J4": {{"verdict": true|false, "quote": "..."}}}}

## Items
{items}

## Candidate design_basis.md
{basis}
"""

CALLER = r"""
import asyncio, json, sys, os
sys.path.insert(0, os.environ["JUDGE_CLIENT_REPO"])
from judgeclient.credentials import CredentialPool
from judgeclient.llm import generate_response
async def main():
    prompt = sys.stdin.read()
    pool = CredentialPool.judge_pool_from_env()
    r = await generate_response(pool=pool, logical_model=os.environ.get("JUDGE_MODEL", "claude-opus-5-5"),
                                messages=[{"role": "user", "content": prompt}], tools=None,
                                llm_response_timeout=280,
                                extra_args={"max_tokens": 4000, "temperature": 0})
    print(r.choices[0].message.content or "")
asyncio.run(main())
"""


def _find_repo() -> Path | None:
    env = os.environ.get("JUDGE_CLIENT_REPO")
    if env and (Path(env) / "judgeclient" / "llm.py").exists():
        return Path(env)
    starts = [HERE]
    fer = os.environ.get("FRONTIER_ENGINEERING_ROOT")
    if fer:
        starts.append(Path(fer))
    for start in starts:
        p = start
        for _ in range(8):
            if (p / "judgeclient" / "llm.py").exists() and (p / ".venv" / "bin" / "python").exists():
                return p
            p = p.parent
    return None


def _sha(basis: str) -> str:
    return hashlib.sha256((PROMPT_VERSION + "\x00" + basis).encode()).hexdigest()


def _parse(text: str):
    try:
        return json.loads(text[text.index("{"):text.rindex("}") + 1])
    except Exception:                                                # noqa: BLE001
        pass
    # A reply the rule above parses keeps its result. The judge sometimes answers twice
    # ("Correction ...": the first block invalid, e.g. a trailing comma, or carrying a field the schema leaves out),
    # which the first-"{"-to-last-"}" span cannot parse: take the LAST complete JSON object that names every item.
    ids, dec, last, i = {it[0] for it in ITEMS}, json.JSONDecoder(), None, 0
    while (i := text.find("{", i)) != -1:
        try:
            obj, end = dec.raw_decode(text, i)
        except ValueError:
            i += 1
            continue
        if isinstance(obj, dict) and ids <= obj.keys():
            last, i = obj, end
        else:
            i += 1
    return last


def judge_package(basis_text: str, use_cache: bool = True) -> dict:
    key = _sha(basis_text)
    CACHE.mkdir(parents=True, exist_ok=True)
    cpath = CACHE / f"{key}.json"
    if use_cache and cpath.exists():
        try:
            d = json.loads(cpath.read_text())
            d["status"] = "cached"
            return d
        except Exception:                                            # noqa: BLE001
            pass
    repo = _find_repo()
    if repo is None:
        return {"status": "unavailable", "verdicts": {}, "note": "judgeclient repo not found"}
    items = "\n".join(f"{i}. [{iid}] {rule}\n   Evidence location: {loc}" +
                      (f"\n   Extract: {vk}" if vk else "")
                      for i, (iid, rule, loc, vk) in enumerate(ITEMS, 1))
    prompt = PROMPT.format(items=items, basis=basis_text[:60000] or "(missing)")
    env = dict(os.environ, JUDGE_CLIENT_REPO=str(repo), JUDGE_CLIENT_DISABLE_APIKEYS="1", JUDGE_MODEL=MODEL)
    try:
        proc = subprocess.run([sys.executable, "-c", CALLER],
                              input=prompt, capture_output=True, text=True, timeout=340, env=env)
    except subprocess.TimeoutExpired:
        return {"status": "unavailable", "verdicts": {}, "note": "judge call timed out"}
    if proc.returncode != 0:
        return {"status": "unavailable", "verdicts": {}, "note": proc.stderr[-300:]}
    verdicts = _parse(proc.stdout)
    if not isinstance(verdicts, dict):
        return {"status": "parse_error", "verdicts": {}, "note": proc.stdout[-200:]}
    out = {"status": "ok", "verdicts": verdicts}
    cpath.write_text(json.dumps(out, indent=1))
    return out


def judge_families(judge_result: dict, truth: dict) -> dict:
    v = judge_result.get("verdicts", {})
    fams = {f: False for f in ("J1", "J2", "J3", "J4")}

    def ok(iid):
        d = v.get(iid)
        return bool(isinstance(d, dict) and d.get("verdict") is True and str(d.get("quote") or "").strip())

    def num(iid, key):
        d = v.get(iid) or {}
        x = d.get(key)
        return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None

    if ok("J1"):
        x = num("J1", "value_ns")
        fams["J1"] = x is not None and abs(x - truth["const"]["ns_rigid_footing"]) <= 1e-6
    if ok("J2"):
        x = num("J2", "value_limit_denominator")
        fams["J2"] = x is not None and abs(x - 1.0 / truth["const"]["angular_distortion_limit"]) <= 0.5
    if ok("J3"):
        x = num("J3", "value_rigs")
        fams["J3"] = x is not None and abs(x - truth["gold"]["rigs"]) <= 1e-6
    fams["J4"] = ok("J4")
    return fams


if __name__ == "__main__":
    bas = Path(sys.argv[1]).read_text() if len(sys.argv) > 1 else ""
    print(json.dumps(judge_package(bas, use_cache="--no-cache" not in sys.argv), indent=1))
