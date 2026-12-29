#!/usr/bin/env python3
"""dc_structural / foundation_strategy - grading entrypoint.

Usage: {python} verification/run_grade.py <candidate submission.zip> --metrics-out metrics.json
                                          [--artifacts-out artifacts.json] [--no-judge]
Env:   DC_STRUCTURAL_SPLIT = heldout (default) | dev

  * the candidate is pure DATA (a zip of documents); nothing from it is executed or imported.
  * parsing is bounded by rlimits (CPU + address space) and by the zip caps below.
  * a bad zip / missing files / garbage never crash: every exit path leaves metrics with a score.
  * score = mean over the split's pads of a bounded per-pad score (scoring.py).
  * final grading on the held-out pads.
  * tiered families gated by the scored register; design basis program-checked (D1-D3);
    4-item residual judge (judge.py, quote-bound, number-cross-checked, cached).
  * metrics.json with combined_score + exec_status on every exit path; exit 0.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import resource
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GRADING = HERE.parent
sys.path.insert(0, str(GRADING))

ZIP_MAX_BYTES = 25 * 1024 * 1024
ZIP_MAX_FILES = 200
FILES = {"geometry": "foundation_geometry.json", "plan": "ground_improvement_plan.json",
         "schedule": "foundation_schedule.xlsx", "matrix": "foundation_feasibility_matrix.md",
         "register": "constraint_register.xlsx", "basis": "design_basis.md"}


def _limits():
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (300, 330))
        resource.setrlimit(resource.RLIMIT_AS, (4 * 1024 ** 3, 4 * 1024 ** 3))
    except Exception:                                                # noqa: BLE001
        pass


def extract(candidate: Path, work: Path) -> dict:
    out = {k: None for k in FILES}
    out["note"] = ""
    try:
        if candidate.stat().st_size > ZIP_MAX_BYTES:
            out["note"] = "zip too large"
            return out
        with zipfile.ZipFile(candidate) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            if len(infos) > ZIP_MAX_FILES or sum(i.file_size for i in infos) > 4 * ZIP_MAX_BYTES:
                out["note"] = "zip too many files / too large uncompressed"
                return out
            dest = work / "sub"
            dest.mkdir()
            for i in infos:
                name = i.filename.replace("\\", "/")
                if name.startswith("/") or ".." in name.split("/"):
                    continue
                target = dest / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(i) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
    except Exception as e:                                           # noqa: BLE001
        out["note"] = f"not a valid zip: {type(e).__name__}"
        return out
    for key, fname in FILES.items():
        hits = sorted(dest.rglob(fname), key=lambda p: len(p.parts))
        if hits:
            out[key] = hits[0]
    return out


def _read_json(p):
    if p is None:
        return None, "missing"
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8", errors="replace"))
        return (d, "") if isinstance(d, dict) else (None, "not an object")
    except Exception as e:                                           # noqa: BLE001
        return None, f"unreadable: {type(e).__name__}"


def read_schedule(p):
    if p is None:
        return [], "missing"
    try:
        import openpyxl
        wb = openpyxl.load_workbook(p, data_only=True)
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            for i, r in enumerate(rows[:20]):
                cells = [str(c).strip().lower() if c is not None else "" for c in r]
                if "pad" in cells and "foundation_tag" in cells:
                    hdr = {c: j for j, c in enumerate(cells) if c}
                    out = []
                    for rr in rows[i + 1:]:
                        d = {k: (rr[j] if j < len(rr) else None) for k, j in hdr.items()}
                        if d.get("pad"):
                            out.append(d)
                    return out, ""
        return [], "no schedule header row found"
    except Exception as e:                                           # noqa: BLE001
        return [], f"unreadable: {type(e).__name__}"


def main() -> int:
    _limits()
    ap = argparse.ArgumentParser()
    ap.add_argument("candidate")
    ap.add_argument("--metrics-out", default="metrics.json")
    ap.add_argument("--artifacts-out", default=None)
    ap.add_argument("--no-judge", action="store_true")
    a = ap.parse_args()
    split = os.environ.get("DC_STRUCTURAL_SPLIT", "heldout")
    if split not in ("heldout", "dev"):
        split = "heldout"
    metrics = {"combined_score": 0.0, "valid": 0.0, "split": split, "exec_status": "ERR_GRADE"}
    artifacts = {}
    work = Path(tempfile.mkdtemp(prefix="fdn_grade_"))
    try:
        import fdn_check as C
        from basis_check import extract_basis
        from judge import judge_families, judge_package
        from register_check import check_register
        from scoring import pad_score

        truth = C.load_truth()
        opt = json.loads((GRADING / "data" / "optimum.json").read_text())
        ocp = GRADING / "data" / "o_calibration.json"
        o_cal = json.loads(ocp.read_text()) if ocp.exists() else None
        f = extract(Path(a.candidate), work)
        geo, geo_note = _read_json(f["geometry"])
        plan, plan_note = _read_json(f["plan"])
        sched, sched_note = read_schedule(f["schedule"])
        basis_text = Path(f["basis"]).read_text(encoding="utf-8", errors="replace") if f["basis"] else ""
        matrix_text = Path(f["matrix"]).read_text(encoding="utf-8", errors="replace") if f["matrix"] else ""
        basis_json, basis_note = extract_basis(basis_text)

        register = check_register(f["register"], C.N_FAMILIES, C.HARD_FAMILIES, C.ALL_FAMILIES)
        judge_res = {"status": "skipped", "verdicts": {}}
        if not a.no_judge and basis_text.strip():
            judge_res = judge_package(basis_text)
        jf = judge_families(judge_res, truth)

        campus_fams, improved, need_rigs = C.check_campus(truth, geo, plan, basis_json)
        cand_cost, cost_detail = C.recompute_campus_cost(truth, geo, improved, need_rigs)
        C_bound = float(opt["lower_bound_usd"])
        O_campus = min(1.0, C_bound / cand_cost) if (math.isfinite(cand_cost) and cand_cost > 0) else 0.0

        pads = truth["campus"]["dev_pads"] if split == "dev" else truth["campus"]["heldout_pads"]
        per = []
        for pid in pads:
            try:
                fam, notes = C.check_pad(truth, pid, geo, plan, sched, basis_json, campus_fams)
                parseable = any(fam.values()) or bool(
                    ((geo or {}).get("pads") or {}).get(pid, {}).get("foundations"))
                pb = ((geo or {}).get("pads") or {}).get(pid) or {}
                fdsb = pb.get("foundations") or {}
                parseable = isinstance(fdsb, dict) and all(
                    isinstance(fdsb.get(t), dict) and all(
                        isinstance(fdsb[t].get(k), (int, float)) and not isinstance(fdsb[t].get(k), bool)
                        for k in ("B_in", "L_in", "thickness_in")) for t in C.TAGS)
                parseable = parseable and isinstance(pb.get("bearing_depth_in"), (int, float))
            except Exception as e:                                   # noqa: BLE001
                fam, notes, parseable = {f: False for f in C.ALL_FAMILIES}, [f"pad check failed: {type(e).__name__}"], False
            fam.update(jf)
            if not parseable:
                fam = {k: False for k in C.ALL_FAMILIES}
            # the feasibility & optimisation matrix must actually discuss the pad (SOFT F23 partner)
            if pid not in matrix_text:
                fam["D3"] = False
                notes.append("pad not mentioned in foundation_feasibility_matrix.md")
            res = pad_score(fam, register, O_campus, parseable, o_cal)
            res.update({"pad": pid, "notes": notes})
            per.append(res)
        n = len(per)
        mean = lambda k: float(sum(p[k] for p in per) / n)           # noqa: E731
        fam_rate = {}
        for p in per:
            for k, ok in p["families"].items():
                fam_rate[k] = fam_rate.get(k, 0.0) + (1.0 if ok else 0.0) / n
        metrics = {"combined_score": mean("score"), "valid": 1.0, "split": split, "n_pads": float(n),
                   "mean_p": mean("p"),
                   "mean_p_squared": float(sum(p["p"] ** 2 for p in per) / n),
                   "parseable_rate": mean("P"), "hard_pass_rate": mean("G"),
                   "physical_hard_pass_rate": mean("H"),
                   "mean_hard_documented_fraction": mean("hard_coverage"),
                   "full_compliance_rate": mean("A"),
                   "mean_objective": mean("O"), "mean_objective_prime": mean("O_prime"),
                   "mean_gated_objective": float(sum(p["H"] * p["hard_coverage"] * p["O"] for p in per) / n),
                   "mean_full_compliance_objective": float(sum(p["H"] * p["p"] * p["O"] for p in per) / n),
                   "candidate_cost_usd": float(cand_cost) if math.isfinite(cand_cost) else -1.0,
                   "certified_lower_bound_usd": C_bound,
                   "candidate_rigs_required": float(need_rigs),
                   "candidate_pads_improved": float(len(improved)),
                   "register_recall_hard": float(register.get("recall_hard", 0.0)),
                   "register_recall_all": float(register.get("recall_all", 0.0)),
                   "register_precision": float(register.get("precision", 0.0)),
                   "register_rows": float(register.get("n_rows", 0)),
                   "judge_status": judge_res.get("status", "skipped"),
                   "exec_status": "ok"}
        artifacts = {"per_pad": per, "family_pass_rate": fam_rate, "campus_families": campus_fams,
                     "improved_pads": improved, "rigs_required": need_rigs,
                     "cost_detail": cost_detail,
                     "register": {k: v for k, v in register.items() if k != "matched"},
                     "register_matched": register.get("matched"),
                     "judge": judge_res, "judge_families": jf,
                     "notes": {"extract": f["note"], "geometry": geo_note, "plan": plan_note,
                               "schedule": sched_note, "basis": basis_note}}
    except Exception as e:                                           # noqa: BLE001
        import traceback
        metrics["reason"] = f"{type(e).__name__}: {str(e)[:200]}"
        artifacts = {"error": metrics["reason"], "tb": traceback.format_exc()[-2000:]}
    finally:
        shutil.rmtree(work, ignore_errors=True)
    Path(a.metrics_out).write_text(json.dumps(metrics, indent=2) + "\n")
    if a.artifacts_out:
        Path(a.artifacts_out).write_text(json.dumps(artifacts, indent=2, default=str) + "\n")
    print(json.dumps(metrics))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
