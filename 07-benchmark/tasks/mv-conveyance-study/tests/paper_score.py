#!/usr/bin/env python3
# The final score for this task (0.4 p + 0.6 [h=1] O', see below), from its grader's own output: tests/test.sh runs this after the grader.


from __future__ import annotations

import json
import math
from pathlib import Path

FILES = ("verifier/metrics.json", "verifier/reward.txt")
NEEDS_SUBMISSION = True

HARD = ("H01_methods_permitted", "H02_route_separation", "H03_depth_encasement_space", "H04_ampacity",
        "H05_pulling_spans", "H06_fill_jam", "H07_structures", "H08_redundancy", "H09_excavation",
        "H10_short_circuit", "H11_tree_protection")
SOFT = ("S01_takeoff", "S02_labor_hours", "S03_labor_rates", "S04_equipment", "S05_material", "S06_rollup",
        "S07_alternatives", "S08_recommendation", "S09_report", "S10_formulas_live", "S11_find_wage_mod",
        "S12_find_swbp", "S13_find_soil_type", "S14_find_water_depth", "S15_find_pickup", "S16_find_acf",
        "S17_find_tree_survey")
FAMILIES = HARD + SOFT
REG_HARD = "register_hard"
W_P, W_G, W_A = 0.20, 0.50, 0.30



# ------------------------------------------------ final scoring rule
# Each item scores  s = 0.4 p + 0.6 [h = 1] O',  O' = clip((O - O_naive) / (1 - O_naive), 0, 1),  and the task the
# mean over its items. p is the item's satisfied-constraint fraction, h its hard-constraint fraction, O its objective
# (lower bound / cost: 1 = the bound, which is the only ceiling), O_naive the O of the task's naive design.
# O_naive: no naive design usable for this task: O_naive = 0.
FINAL_W_P, FINAL_W_GO = 0.4, 0.6
O_NAIVE = 0.0


def _final_item(p: float, h: float, O: float, o_naive: float = O_NAIVE) -> float:
    gate = 1.0 if h >= 1.0 - 1e-9 else 0.0
    o = min(1.0, max(0.0, ((O or 0.0) - o_naive) / (1.0 - o_naive)))
    return FINAL_W_P * p + FINAL_W_GO * gate * o

class NotRecomputable(Exception):
    pass


def applicable(item):
    fams = list(FAMILIES)
    if item not in ("C01", "C02", "C03", "C06"):
        fams.remove("H08_redundancy")
    if item == "C05":
        fams.remove("H09_excavation")
        fams.remove("H11_tree_protection")
    return fams


def _json(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def _float(x):
    if isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _reward_file(v: Path):
    try:
        return _float(v.joinpath("reward.txt").read_text().strip())
    except OSError:
        pass
    d = _json(v / "reward.json")
    return _float(d.get("reward")) if isinstance(d, dict) else _float(d)


def load(trial_dir, extracted=None) -> dict:
    t = Path(trial_dir)
    v = t / "verifier"
    res = _json(t / "result.json") or {}
    rr = ((res.get("verifier_result") or {}).get("rewards") or {}).get("reward") if isinstance(res, dict) else None
    art = _json(v / "artifacts.json") if "verifier/artifacts.json" in FILES else None
    return {"trial": str(t), "metrics": _json(v / "metrics.json"), "artifacts": art,
            "reward": _reward_file(v), "result_reward": _float(rr), "extracted": extracted}


def _bundle(x: dict) -> dict:
    if "metrics" in x or "trial" in x:
        return x
    art = x.get("artifacts") if isinstance(x.get("artifacts"), dict) else (x if "satisfied" in x else None)
    return {"metrics": x, "artifacts": art, "reward": None, "result_reward": None, "extracted": None}


def _stored(b: dict):
    for k in ("reward", "result_reward"):
        if b.get(k) is not None:
            return b[k]
    return _float((b.get("metrics") or {}).get("harbor_reward"))


def _gate(m: dict):
    status = str(m.get("exec_status", m.get("status")) or "").strip()
    valid = _float(m.get("valid"))
    if valid is None:
        valid = 1.0 if status.lower() == "ok" and m.get("parse_ok") is True else 0.0
    return status.lower() == "ok" and valid > 0 and _float(m.get("combined_score")) is not None, status


def _not_graded(stored, why: str, items: int = 0) -> dict:
    if stored is not None and stored > 0:
        raise NotRecomputable(f"{why} but the stored reward is {stored}")
    return {"stored": 0.0 if stored is None else stored, "current": 0.0, "eq1": 0.0, "items": items, "note": why}
import contextlib
import importlib
import importlib.util
import logging
import os
import sys
import tempfile
import threading
import zipfile

_REG = sys.modules.setdefault("_eq1_rescore_registry", type(sys)("_eq1_rescore_registry")).__dict__
_IMPORT_LOCK = _REG.setdefault("lock", threading.RLock())
_PKG = _REG.setdefault("packages", {})


def _grader_root(trial: Path) -> Path:
    cands = []
    env = os.environ.get("EQ1_GRADER_DIR")
    if env:
        e = Path(env)
        cands += [e, e / "tests"]
    for c in cands:
        hits = sorted(c.glob("*/*/grading/grade.py"))
        if len(hits) == 1:
            return hits[0].parent.resolve()
    raise NotRecomputable(f"no single */*/grading/grade.py under EQ1_GRADER_DIR; tried {[str(c) for c in cands]}")


def _grading(root: Path):
    gdir = root
    with _IMPORT_LOCK:
        if str(gdir) not in _PKG:
            name = f"_eq1_{len(_PKG)}_grading"
            spec = importlib.util.spec_from_file_location(name, gdir / "__init__.py",
                                                          submodule_search_locations=[str(gdir)])
            pkg = importlib.util.module_from_spec(spec)
            sys.modules[name] = pkg
            spec.loader.exec_module(pkg)
            _PKG[str(gdir)] = name
        return _PKG[str(gdir)]


def _import_grade(root: Path):
    with _IMPORT_LOCK:
        keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            return importlib.import_module(_grading(root) + ".grade")
        finally:
            sys.dont_write_bytecode = keep


def _submission(trial: Path):
    sd = trial / "verifier" / "submission"
    if sd.is_file() and zipfile.is_zipfile(sd):
        return sd, None
    if sd.is_dir():
        zips = sorted(sd.glob("*.zip"))
        if zips:
            return zips[0], None
        files = [f for f in sorted(sd.rglob("*")) if f.is_file()]
        if files:
            fd, tmp = tempfile.mkstemp(suffix=".zip")
            os.close(fd)
            with zipfile.ZipFile(tmp, "w") as zf:
                for f in files:
                    zf.write(f, f.relative_to(sd).as_posix())
            return Path(tmp), Path(tmp)
    arts = sorted(trial.glob("artifacts/filesystem/*/output/submission.zip"))
    if arts:
        return arts[0], None
    return None, None


@contextlib.contextmanager
def _quiet():
    logging.disable(logging.CRITICAL)
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        yield
    finally:
        sys.dont_write_bytecode = keep
        logging.disable(logging.NOTSET)


def _terms(it, r):
    app = applicable(it)
    hard = [f for f in app if f in HARD]
    failed = set(r.get("failed") or []) - {REG_HARD}
    if failed - set(app):
        raise NotRecomputable(f"{it}: failed families outside the applicable set {sorted(failed - set(app))}")
    reg_ok = not (r.get("register_missing") or [])
    n_pass = len(app) - len(failed)
    n_hard = len(hard) - len(failed & set(hard))
    return {"p_old": n_pass / len(app), "p": (n_pass + reg_ok) / (len(app) + 1),
            "h": (n_hard + reg_ok) / (len(hard) + 1), "G": int(n_hard == len(hard)), "A": int(not failed)}


def _needs_cost(m: dict) -> list:
    per = m.get("per_item") or {}
    out = []
    for it in m.get("items") or []:
        r = per.get(it) or {}
        if r.get("P") and not r.get("G") and _terms(it, r)["h"] > 0:
            out.append(it)
    return out


def _price_all(gr, zip_path: str, split: str) -> dict:
    ev, mm, ps, rg = gr.ev, gr.m, gr.ps, gr.rg
    p = mm.P()
    items = p["DEV_ITEMS"] if split == "dev" else p["HELDOUT_ITEMS"]
    parsed = ps.parse(zip_path)
    if not parsed.get("designs") and not parsed.get("rows"):
        return {"items": {}, "split": split}
    designs = parsed.get("designs") or {}
    ev.annotate_shares(designs)
    rows = parsed.get("rows") or {}
    reg = rg.score(rows.get("Register"))
    lbs = gr._json("lower_bounds.json") or {}

    def run_all():
        res = {}
        for it in p["ITEMS"]:
            try:
                res[it] = ev.evaluate_item(it, parsed, designs)
            except Exception as e:
                res[it] = {"P": 0, "families": {f: False for f in ev.applicable(it)},
                           "notes": {"error": type(e).__name__}, "priced": None}
        return res
    results = run_all()
    valid = {it for it, r in results.items()
             if r.get("P") and all(r["families"].get(f) for f in ev.applicable(it) if f in ev.HARD)}
    shared = any((s.get("_k") or 1) > 1 for d in designs.values()
                 for s in (d.get("segments") or []) + (d.get("structures") or []))
    if shared:
        ev.annotate_shares(designs, valid)
        results = run_all()
    subtotal = sum(r["priced"]["direct"] * mm.premarkup_factor() for r in results.values() if r.get("priced"))
    bond = mm.bond_rate_for(subtotal)
    out = {}
    for it in items:
        r = results[it]
        cost = None
        if r.get("P") and r.get("priced"):
            d = designs[it]
            cost = mm.rollup(r["priced"]["direct"], bond, mm.pl_length(mm.route_points(d["segments"])))["tpc"]
        out[it] = {"P": int(bool(r.get("P"))), "cost": cost, "lb": (lbs.get(it) or {}).get("tpc"),
                   "failed": [f for f in ev.applicable(it) if not r["families"].get(f)],
                   "register_missing": reg["missing_by_item"].get(it, [])}
    return {"items": out, "split": split}


def extract(trial_dir) -> dict | None:
    t = Path(trial_dir)
    m = _json(t / "verifier" / "metrics.json")
    if not isinstance(m, dict) or not _gate(m)[0] or not m.get("per_item") or not _needs_cost(m):
        return None
    zp, tmp = _submission(t)
    if zp is None:
        raise NotRecomputable("cost of a G = 0 circuit needed but no submission found")
    try:
        root = _grader_root(t)
        with _IMPORT_LOCK, _quiet():
            gr = _import_grade(root)
            out = _price_all(gr, str(zp), m.get("split") or "heldout")
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    out["grader"] = str(root)
    return out


def rescore(bundle: dict) -> dict:
    b = _bundle(bundle)
    stored = _stored(b)
    m = b.get("metrics")
    if not isinstance(m, dict):
        return _not_graded(stored, "ungraded")
    ok, status = _gate(m)
    items = list(m.get("items") or [])
    if not ok:
        return _not_graded(stored, f"not graded ({status or 'no status'}, valid={m.get('valid')}, "
                                   f"parse_ok={m.get('parse_ok')}): s = 0", len(items))
    per = m.get("per_item") or {}
    if not items or not per:
        return _not_graded(stored, "no designs or rows parsed: s = 0", len(items))
    ext = (b.get("extracted") or {}).get("items")
    cur, eq, hs, used, n_forf = [], [], [], 0, 0
    for it in items:
        r = per.get(it)
        if r is None:
            raise NotRecomputable(f"item {it} missing from per_item")
        if not r.get("P"):
            cur.append(0.0), eq.append(0.0), hs.append(0.0)
            continue
        t = _terms(it, r)
        if abs(round(t["p_old"], 4) - float(r.get("p", -1))) > 1e-9:
            raise NotRecomputable(f"{it}: p {t['p_old']} != stored {r.get('p')}")
        if t["G"] != int(r.get("G") or 0) or t["A"] != int(r.get("A") or 0):
            raise NotRecomputable(f"{it}: stored G/A disagree with failed")
        G, A, lb, cost_st = t["G"], t["A"], _float(r.get("lower_bound_usd")), _float(r.get("cost_usd"))
        O_raw = min(1.0, lb / cost_st) if (G and cost_st and lb) else 0.0
        if abs(round(O_raw, 4) - float(r.get("O_raw", 0.0))) > 1e-9:
            raise NotRecomputable(f"{it}: O_raw {O_raw} != stored {r.get('O_raw')}")
        forfeit = bool(r.get("register_missing"))
        n_forf += forfeit
        O_old = 0.0 if forfeit else O_raw
        cur.append(W_P * t["p_old"] ** 2 + W_G * G * O_old + W_A * A * O_old)
        if ext is not None and it in ext:
            e = ext[it]
            if (e["P"] != 1 or sorted(set(e["failed"]) - {REG_HARD}) != sorted(set(r.get("failed") or []) - {REG_HARD})
                    or sorted(e["register_missing"]) != sorted(r.get("register_missing") or [])):
                raise NotRecomputable(f"{it}: the re-graded submission disagrees with the stored grade")
            if G and (e["cost"] is None or abs(e["cost"] - cost_st) > 0.006):
                raise NotRecomputable(f"{it}: re-priced cost {e['cost']} != stored {cost_st}")
            cost = e["cost"]
            used += 1
        elif G:
            cost = cost_st
        elif t["h"] == 0:
            cost = None
        else:
            raise NotRecomputable(f"{it}: G = 0 and h > 0, its cost was never priced (run extract())")
        O_prime = min(1.0, lb / cost) if (cost and lb) else 0.0
        eq.append(_final_item(t["p"], t["h"], O_prime))
        hs.append(t["h"])
    n = len(items)
    return {"stored": stored, "current": sum(cur) / n, "eq1": sum(eq) / n, "items": n,
            "note": f"mean h={sum(hs) / n:.3f} (incl. register_hard); register forfeit on {n_forf}/{n} circuits; "
                    f"{used} costs re-priced from the submission",
            "per_item_eq1": dict(zip(items, eq)), "per_item_h": dict(zip(items, hs))}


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
