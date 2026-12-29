#!/usr/bin/env python3
# The final score for this task (0.4 p + 0.6 [h=1] O', see below), from its grader's own output: tests/test.sh runs this after the grader.


from __future__ import annotations

import json
import math
import os
from pathlib import Path

FILES = ("verifier/grade.json", "verifier/reward.json", "verifier/reward.txt")
NEEDS_SUBMISSION = False

HARD_FAMILIES = tuple(f"F{i:02d}" for i in range(1, 23))
SOFT_FAMILIES = ("F23", "F24", "F25", "D1", "D2", "D3", "J1", "J2", "J3", "J4")
ALL_FAMILIES = HARD_FAMILIES + SOFT_FAMILIES
N = len(ALL_FAMILIES)
PRECISION_FLOOR = 0.6
CANDIDATE_STATUSES = ("ERR_NO_SUBMISSION",)
W_P2, W_OBJ, W_FULL = 0.40, 0.40, 0.20
EQ1_P, EQ1_HO = 0.4, 0.6
O_BASE, O_MAX = 0.4737011692349668, 0.945972920587066
C_BOUND = 366970.7937412304
TOL = 1e-9
assert (N, len(HARD_FAMILIES)) == (32, 22)



# ------------------------------------------------ final scoring rule
# Each item scores  s = 0.4 p + 0.6 [h = 1] O',  O' = clip((O - O_naive) / (1 - O_naive), 0, 1),  and the task the
# mean over its items. p is the item's satisfied-constraint fraction, h its hard-constraint fraction, O its objective
# (lower bound / cost: 1 = the bound, which is the only ceiling), O_naive the O of the task's naive design.
# O_naive: grading/data/o_calibration.json O_base.
FINAL_W_P, FINAL_W_GO = 0.4, 0.6
O_NAIVE = 0.4737011692349668


def _final_item(p: float, h: float, O: float, o_naive: float = O_NAIVE) -> float:
    gate = 1.0 if h >= 1.0 - 1e-9 else 0.0
    o = min(1.0, max(0.0, ((O or 0.0) - o_naive) / (1.0 - o_naive)))
    return FINAL_W_P * p + FINAL_W_GO * gate * o

class NotRecomputable(Exception):
    pass


def grader_dir() -> Path:
    env = os.environ.get("EQ1_GRADER_DIR")
    cands = [Path(env)] if env else []
    for c in cands:
        if (c / "grading").is_dir():
            return c
    raise NotRecomputable(f"grader dir not found (tried {', '.join(map(str, cands)) or 'no EQ1_GRADER_DIR'})")


def _read_json(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def _stored_reward(v: Path):
    d = _read_json(v / "reward.json")
    if isinstance(d, dict) and d.get("reward") is not None:
        return float(d["reward"])
    try:
        return float((v / "reward.txt").read_text().strip())
    except (OSError, ValueError):
        return None


def load(trial_dir, extracted: dict | None = None) -> dict:
    v = Path(trial_dir) / "verifier"
    return {"grade": _read_json(v / "grade.json"), "stored": _stored_reward(v), "extracted": extracted}


def _ungraded(stored, why: str, n: int = 0) -> dict:
    if stored not in (None, 0, 0.0):
        raise NotRecomputable(f"{why}, but a positive stored reward {stored!r} cannot be rebuilt")
    return {"stored": 0.0, "current": 0.0, "eq1": 0.0, "items": n, "note": f"ungraded ({why})"}


def _o_prime(O: float) -> float:
    return min(1.0, max(0.0, (O - O_BASE) / (O_MAX - O_BASE))) ** 2


def rescore(bundle: dict) -> dict:
    if "grade" not in bundle or "stored" not in bundle:
        bundle = {"grade": bundle, "stored": None, "extracted": None}
    grade, stored = bundle["grade"], bundle["stored"]
    if not isinstance(grade, dict):
        return _ungraded(stored, "no verifier grade.json")
    if stored is None:
        stored = float(grade.get("score", 0.0) or 0.0)
    status = grade.get("exec_status")
    m = grade.get("metrics") or {}
    if status in CANDIDATE_STATUSES or not m:
        return _ungraded(stored, f"exec_status={status}")
    if status != "ok":
        raise NotRecomputable(f"exec_status={status!r}")
    if float(grade.get("valid", m.get("valid", 0.0)) or 0.0) <= 0.0:
        return _ungraded(stored, "valid=0")
    art = grade.get("artifacts") or {}
    per = art.get("per_pad")
    if not isinstance(per, list) or not per:
        raise NotRecomputable("artifacts.per_pad missing")
    reg = art.get("register") or {}
    matched = art.get("register_matched") or {}
    prec_scale = min(1.0, float(reg.get("precision", 0.0)) / PRECISION_FLOOR) if reg.get("parsed") else 0.0
    cost = m.get("candidate_cost_usd")
    bound = float(m.get("certified_lower_bound_usd", C_BOUND))
    if not isinstance(cost, (int, float)):
        raise NotRecomputable("metrics.candidate_cost_usd missing")
    O_campus = min(1.0, bound / cost) if (math.isfinite(cost) and cost > 0) else 0.0
    cur_items, eq1_items, eq1p_items, hs = [], [], [], []
    for it in per:
        fam = it.get("families")
        if not isinstance(fam, dict) or set(fam) != set(ALL_FAMILIES):
            raise NotRecomputable(f"{it.get('pad')}: family map missing/incomplete")
        P = float(it.get("P", 0.0))
        eng = {f: bool(fam[f]) and bool(matched.get(f, False)) for f in ALL_FAMILIES}
        if isinstance(it.get("engineered"), dict) and any(bool(it["engineered"].get(f)) != eng[f] for f in ALL_FAMILIES):
            raise NotRecomputable(f"{it.get('pad')}: engineered map disagrees with families AND register")
        n_eng = sum(eng.values())
        n_h = sum(eng[f] for f in HARD_FAMILIES)
        p = prec_scale * n_eng / N
        H = 1.0 if (P and all(fam[f] for f in HARD_FAMILIES)) else 0.0
        r_h = prec_scale * n_h / len(HARD_FAMILIES)
        O = O_campus if H else 0.0
        for k, v in (("p", p), ("H", H), ("hard_coverage", r_h), ("O", O)):
            if abs(float(it.get(k, v)) - v) > TOL:
                raise NotRecomputable(f"{it.get('pad')}: recomputed {k}={v} != stored {it.get(k)}")
        cur_items.append(W_P2 * p * p + W_OBJ * H * r_h * O + W_FULL * H * p * O)
        if not P:
            eq1_items.append(0.0)
            eq1p_items.append(0.0)
            continue
        h = n_h / len(HARD_FAMILIES)
        hs.append(h)
        eq1_items.append(_final_item(p, h, O_campus))
        eq1p_items.append(EQ1_P * p * p + EQ1_HO * h ** 4 * _o_prime(O_campus))
    n = len(per)
    note = (f"{n} pads; prec_scale={prec_scale:.4f}; O_campus={O_campus:.6f} (cost {cost:.0f}); "
            f"h per parseable pad={[round(x, 4) for x in hs]}")
    return {"stored": stored, "current": min(1.0, max(0.0, sum(cur_items) / n)),
            "eq1": min(1.0, max(0.0, sum(eq1_items) / n)), "items": n, "note": note,
            "eq1_O_prime_variant": sum(eq1p_items) / n}


# ------------------------------------------------ in the verifier: the grader's output -> the paper's score
# The re-score above reads a trial folder (verifier/ with the grader's outputs, verifier/submission/submission.zip);
# this builds one from the verifier's own files and applies the result. tests/test.sh runs it twice, once per role:
#
#   paper_score.py score --verifier /logs/verifier --submission <the collected submission.zip> --grader-dir <dir>
#       as the grader's user where the grader runs as one: re-scores and prints one JSON object; exits non-zero,
#       printing nothing, when the grade cannot be re-scored (the trial is then not measured, never scored by the
#       grader's own rule)
#   paper_score.py apply --result <that JSON> --grade /logs/verifier/grade.json
#       as root: grade.json's reward becomes the paper's score, its own reward kept as grader_reward
#   paper_score.py apply-native --result <that JSON> --verifier /logs/verifier
#       as root, for a grader that writes reward.txt: it becomes the paper's score, the grader's own kept as
#       reward.delivered.txt, the record written to paper_score.json (metrics.json stays as the grader wrote it)
import argparse
import json
import math
import os
import sys
import tempfile
from pathlib import Path

PAPER_SCORING = "final scoring rule: 0.4 p + 0.6 [h=1] O'"
# rescore() also rebuilds the grader's own rule from the stored components ("current"): a rebuild that differs from
# the grader's reward means the grade was not read the way the re-score expects, so no reward is written
CHECK_TOL = 1e-5


class PaperScoreError(Exception):
    """The grade could not be re-scored: no reward is written."""


def _number(x) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def _grader_folder(grader_dir: Path, into: Path) -> Path:
    """The folder EQ1_GRADER_DIR names: for a verifier image that installs the grading folder itself (its
    verification/ at the top, no grading/ inside), a folder whose grading/ links to it; else grader_dir itself (the
    folder holding the grader, as the re-score looks for it)."""
    if not grader_dir.is_dir():
        raise PaperScoreError(f"no grader folder at {grader_dir}")
    if (grader_dir / "verification").is_dir() and not (grader_dir / "grading").exists():
        root = into / "grader"
        root.mkdir()
        (root / "grading").symlink_to(grader_dir.resolve(), target_is_directory=True)
        return root
    return grader_dir


def build_trial(verifier: Path, submission: Path | None, into: Path) -> Path:
    """A trial folder in `into`: verifier/ links each regular file at the top of `verifier`, adds reward.json from
    grade.json's reward when the grader wrote no reward file, and links submission/submission.zip to `submission`
    when that is a regular file."""
    trial = into / "trial"
    v = trial / "verifier"
    v.mkdir(parents=True)
    for p in sorted(verifier.iterdir()):
        if p.name != "submission" and p.is_file() and not p.is_symlink():
            (v / p.name).symlink_to(p.resolve())
    if not (v / "reward.json").exists() and not (v / "reward.txt").exists() and (v / "grade.json").is_file():
        try:
            reward = json.loads((v / "grade.json").read_text(encoding="utf-8")).get("reward")
        except (OSError, ValueError, AttributeError):
            reward = None
        if _number(reward) is None:
            raise PaperScoreError("grade.json holds no numeric reward")
        (v / "reward.json").write_text(json.dumps({"reward": reward}), encoding="utf-8")
    if submission is not None and submission.is_file() and not submission.is_symlink():
        (v / "submission").mkdir()
        (v / "submission" / "submission.zip").symlink_to(submission.resolve())
    return trial


def paper_score(verifier: Path, submission: Path | None, grader_dir: Path) -> dict:
    """The paper's score of the grade in `verifier` (the record apply writes); PaperScoreError when there is none."""
    with tempfile.TemporaryDirectory(prefix="paper_score_") as tmp:
        tmp = Path(tmp)
        os.environ["EQ1_GRADER_DIR"] = str(_grader_folder(grader_dir, tmp))
        trial = build_trial(verifier, submission, tmp)
        try:
            extracted = extract(trial) if NEEDS_SUBMISSION else None
            r = rescore(load(trial, extracted))
        except NotRecomputable as e:
            raise PaperScoreError(f"not recomputable: {e}") from None
    eq1, stored, current = _number(r.get("eq1")), _number(r.get("stored")), _number(r.get("current"))
    if eq1 is None or not 0.0 <= eq1 <= 1.0:
        raise PaperScoreError(f"the re-score gives {r.get('eq1')!r}, not a number from 0 to 1")
    if stored is None or current is None:
        raise PaperScoreError(f"the re-score read no grader reward ({r.get('stored')!r}) or rebuilt none "
                              f"({r.get('current')!r})")
    if abs(current - stored) > CHECK_TOL:
        raise PaperScoreError(f"the re-score rebuilds the grader's rule as {current!r}, the grader gave {stored!r}")
    return {"scoring": PAPER_SCORING, "reward": eq1, "grader_reward": stored, "grader_rule_rebuilt": current,
            "items": r.get("items"), "note": r.get("note")}


def read_result(path: Path) -> dict:
    """The record `score` printed, checked again by the process that writes the reward."""
    try:
        res = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PaperScoreError(f"no paper score record: {e}") from None
    if not isinstance(res, dict) or res.get("scoring") != PAPER_SCORING:
        raise PaperScoreError("the paper score record is not one")
    reward, grader = _number(res.get("reward")), _number(res.get("grader_reward"))
    if reward is None or not 0.0 <= reward <= 1.0 or grader is None:
        raise PaperScoreError(f"the paper score record holds reward {res.get('reward')!r}, grader reward "
                              f"{res.get('grader_reward')!r}")
    return res


def _write(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.paper")
    tmp.write_text(text, encoding="utf-8")
    tmp.chmod(0o644)
    os.replace(tmp, path)


def apply_grade(result: Path, grade: Path) -> float:
    """grade.json with the paper's score as its reward and the grader's own as grader_reward."""
    res = read_result(result)
    g = json.loads(grade.read_text(encoding="utf-8"))
    if not isinstance(g, dict) or "grader_reward" in g:
        raise PaperScoreError("grade.json is not a grader's grade, or was re-scored already")
    own = _number(g.get("reward"))
    if own is None or abs(own - res["grader_reward"]) > CHECK_TOL:
        raise PaperScoreError(f"grade.json's reward {g.get('reward')!r} is not the one re-scored "
                              f"({res['grader_reward']!r})")
    out = {**g, "reward": res["reward"], "grader_reward": g["reward"], "scoring": PAPER_SCORING,
           "paper_score": {k: res.get(k) for k in ("grader_rule_rebuilt", "items", "note")}}
    _write(grade, json.dumps(out, indent=2, ensure_ascii=False, default=str) + "\n")
    return res["reward"]


def apply_native(result: Path, verifier: Path) -> float:
    """reward.txt as the paper's score; the grader's reward kept as reward.delivered.txt, the record as
    paper_score.json."""
    res = read_result(result)
    delivered = (verifier / "reward.txt").read_text(encoding="utf-8")
    own = _number(float(delivered.strip()))
    if own is None or abs(own - res["grader_reward"]) > CHECK_TOL:
        raise PaperScoreError(f"reward.txt holds {delivered.strip()!r}, not the reward re-scored "
                              f"({res['grader_reward']!r})")
    _write(verifier / "reward.delivered.txt", delivered)
    _write(verifier / "paper_score.json", json.dumps(res, indent=2, ensure_ascii=False, default=str) + "\n")
    (verifier / "reward.json").unlink(missing_ok=True)
    _write(verifier / "reward.txt", f"{res['reward']:.17g}\n")
    return res["reward"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="the paper's score of this task's grade")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score")
    s.add_argument("--verifier", type=Path, required=True)
    s.add_argument("--submission", type=Path)
    s.add_argument("--grader-dir", type=Path, required=True)
    a_ = sub.add_parser("apply")
    a_.add_argument("--result", type=Path, required=True)
    a_.add_argument("--grade", type=Path, required=True)
    n = sub.add_parser("apply-native")
    n.add_argument("--result", type=Path, required=True)
    n.add_argument("--verifier", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "score":
            # the grader's code the re-score runs may print, itself or in a child process: everything but the record
            # goes to stderr
            out = os.fdopen(os.dup(1), "w")
            sys.stdout.flush()
            os.dup2(2, 1)
            out.write(json.dumps(paper_score(a.verifier, a.submission, a.grader_dir)) + "\n")
            out.close()
        elif a.cmd == "apply":
            print(f"paper score {apply_grade(a.result, a.grade)!r} -> {a.grade}", file=sys.stderr)
        else:
            print(f"paper score {apply_native(a.result, a.verifier)!r} -> {a.verifier / 'reward.txt'}",
                  file=sys.stderr)
    except PaperScoreError as e:
        print(f"PAPER SCORE FAILED: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001 -- any failure leaves the trial unmeasured, never scored another way
        print(f"PAPER SCORE FAILED: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
