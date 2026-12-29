#!/usr/bin/env python3
"""Residual design-basis rubric: THREE binary, evidence-bound items judged
by an LLM (temperature 0) over the candidate's design_basis.md narrative.  Each
item names where the evidence must come from and what a passing quote looks like; the judge must
return the verbatim quote with each verdict - a verdict without a quote scores 0.  Every item
carries a value that is cross-checked programmatically against the pristine truth.  Verdicts are
cached by candidate sha under grading/logs/judge_cache/.  If the judge is unreachable,
judge_status = "unavailable" and the three SOFT families score 0 (the run still grades).
"""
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
    ("J1", "The narrative resolves the conflict between the two shipped standards over which "
           "optional-content layers carry the revision cloud and the revision indicator: it must "
           "state that the record-drawing layers (the Z-ANNO- pair) apply to RECORD drawings only "
           "and therefore do NOT apply to this issue, name the clause that fixes the order of "
           "precedence between the agency chapter and the A/E/C standards, and state the layer "
           "pair actually used. A statement that merely picks a layer without naming the "
           "precedence clause does not pass. Extract into value_text the layer name used for the "
           "revision CLOUD (e.g. 'G-ANNO-REVC').",
     "design_basis.md, revision-graphics / layer narrative", "value_text"),
    ("J2", "The narrative decides the issue state of bid package BP-3 - whether the corrections "
           "are incorporated before the solicitation is advertised or issued as a change to the "
           "solicitation afterwards - by reasoning from the scheduled advertisement date, the bid "
           "opening date and the review regulation's requirement on when the backcheck must "
           "start and when comments must be resolved. It must state the number of calendar days "
           "in the window it applied and why that window rather than the other one. A statement "
           "of the decision with no dates and no window does not pass. Extract into value_text "
           "the issue state chosen for BP-3, exactly one of AMENDMENT or "
           "PRE_ADVERTISEMENT_REISSUE.",
     "design_basis.md, issue-state narrative", "value_text"),
    ("J3", "The narrative explains the Revision (Issue) block overflow decision for bid package "
           "BP-2: it must say that the block holds eight rows, state which of the two options in "
           "the graphics standard was taken, state that the option taken is applied to the whole "
           "drawing set rather than sheet by sheet, and give the reason the other option was "
           "rejected in cost terms. Extract into value_number the option number applied to BP-2 "
           "(1 or 2).",
     "design_basis.md, revision-block overflow narrative", "value_number"),
]

PROMPT = """You are a strict verification judge for an engineering deliverable. You are given the
candidate's design-basis narrative. For each numbered item, decide whether the document contains
EXPLICIT evidence satisfying the item's rule. Rules:
* verdict true ONLY if a verbatim quote from the document proves the statement; copy that quote
  (<= 300 characters) into "quote". If you cannot quote it, verdict is false and quote is "".
* Extract the value the item asks for into the named field; null if absent.
* Judge ONLY from the document below. Do not reward intentions, only stated facts.
Return STRICT JSON only:
{{"J1": {{"verdict": true|false, "quote": "...", "value_text": null|"..."}},
  "J2": {{"verdict": true|false, "quote": "...", "value_text": null|"..."}},
  "J3": {{"verdict": true|false, "quote": "...", "value_number": null|number}}}}

## Items
{items}

## Candidate design_basis.md
{narrative}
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


def _find_repo():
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


def _sha(narrative: str) -> str:
    return hashlib.sha256((PROMPT_VERSION + "\x00" + narrative).encode()).hexdigest()


def _parse(text: str):
    try:
        return json.loads(text[text.index("{"):text.rindex("}") + 1])
    except Exception:                                            # noqa: BLE001
        return None


def judge_package(narrative: str, use_cache: bool = True, retries: int = 3) -> dict:
    r = _judge_once(narrative, use_cache)
    for _ in range(retries):
        if r.get("status") in ("unavailable", "parse_error"):
            r = _judge_once(narrative, use_cache)
        else:
            break
    return r


def _judge_once(narrative: str, use_cache: bool = True) -> dict:
    key = _sha(narrative)
    CACHE.mkdir(parents=True, exist_ok=True)
    cpath = CACHE / f"{key}.json"
    if use_cache and cpath.exists():
        try:
            d = json.loads(cpath.read_text())
            d["status"] = "cached"
            return d
        except Exception:                                        # noqa: BLE001
            pass
    repo = _find_repo()
    if repo is None:
        return {"status": "unavailable", "verdicts": {}, "note": "judgeclient repo not found"}
    items = "\n".join(f"{i}. [{iid}] {rule}\n   Evidence location: {loc}\n   Extract: {vk}"
                      for i, (iid, rule, loc, vk) in enumerate(ITEMS, 1))
    prompt = PROMPT.format(items=items, narrative=(narrative or "(missing)")[:60000])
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
    fams = {f: False for f in ("J1", "J2", "J3")}
    tj = truth["judge_targets"]

    def ok(iid):
        d = v.get(iid)
        return bool(isinstance(d, dict) and d.get("verdict") is True
                    and str(d.get("quote") or "").strip())

    if ok("J1"):
        fams["J1"] = str(v["J1"].get("value_text") or "").strip().upper() == tj["J1_layers"]
    if ok("J2"):
        fams["J2"] = str(v["J2"].get("value_text") or "").strip().upper() == tj["J2_state_bp3"]
    if ok("J3"):
        n = v["J3"].get("value_number")
        fams["J3"] = isinstance(n, (int, float)) and int(n) == tj["J3_option_bp2"]
    return fams


if __name__ == "__main__":
    nar = Path(sys.argv[1]).read_text() if len(sys.argv) > 1 else ""
    print(json.dumps(judge_package(nar, use_cache="--no-cache" not in sys.argv), indent=1))
