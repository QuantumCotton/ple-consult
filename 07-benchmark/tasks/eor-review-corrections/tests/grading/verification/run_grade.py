#!/usr/bin/env python3
"""dc_structural / eor_revision - grading entrypoint.

Usage: {python} verification/run_grade.py <submission.zip> --metrics-out metrics.json
                                          [--artifacts-out artifacts.json] [--no-judge]
Env:   DC_STRUCTURAL_SPLIT = all (default, both bid packages) | heldout (BP-3) | dev (BP-2)

The default split is `all`.  The deliverable must cover both packages,
so both are graded: each package is scored in its own declared issue state, with its own plan
recompute and relaxation bound, and the task score is the mean over all 34 comments.

Pure function of (pristine truth, submitted bytes) - candidate code is never executed; bounded
scans, no wall-clock scoring; degenerate inputs score, never crash; the held-out package is never
fed back; metrics with combined_score + exec_status on every exit path and exit 0; tiered families
and gated objective; register scored with wrong-row precision; D1-D3 program checks plus a 3-item
quote-bound judge.
"""
from __future__ import annotations

import argparse
import json
import os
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
SPLIT_PKG = {"dev": ("BP-2",), "heldout": ("BP-3",), "all": ("BP-2", "BP-3")}
PKG_SPLIT = {"BP-2": "dev", "BP-3": "heldout"}
DELIVERABLES = {"continuation": "continuation_sheet.md", "index": "sheet_index.csv",
                "revlog": "revision_log.csv", "plan": "issue_plan.csv",
                "disposition": "disposition_register.csv",
                "register": "constraint_register.xlsx", "basis": "design_basis.md"}


def extract(candidate: Path, work: Path) -> dict:
    out = {k: None for k in DELIVERABLES}
    out["note"] = ""
    dest = work / "sub"
    try:
        if candidate.stat().st_size > ZIP_MAX_BYTES:
            out["note"] = "zip too large"
            return out
        with zipfile.ZipFile(candidate) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            if len(infos) > ZIP_MAX_FILES or sum(i.file_size for i in infos) > 4 * ZIP_MAX_BYTES:
                out["note"] = "zip too many files / too large uncompressed"
                return out
            dest.mkdir(parents=True, exist_ok=True)
            for i in infos:
                name = i.filename.replace("\\", "/")
                if name.startswith("/") or ".." in name.split("/"):
                    continue
                target = dest / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(i) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
    except Exception as e:                                       # noqa: BLE001
        out["note"] = f"not a valid zip: {type(e).__name__}"
        return out
    for key, fname in DELIVERABLES.items():
        hits = sorted(dest.rglob(fname), key=lambda p: len(p.parts))
        if hits:
            out[key] = hits[0]
    return out


def _text(p):
    try:
        return Path(p).read_text(encoding="utf-8", errors="replace") if p else ""
    except Exception:                                            # noqa: BLE001
        return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("candidate")
    ap.add_argument("--metrics-out", default="metrics.json")
    ap.add_argument("--artifacts-out", default=None)
    ap.add_argument("--no-judge", action="store_true")
    a = ap.parse_args()
    split = os.environ.get("DC_STRUCTURAL_SPLIT", "all")
    if split not in SPLIT_PKG:
        split = "all"
    pkgs = SPLIT_PKG[split]
    metrics = {"combined_score": 0.0, "valid": 0.0, "split": split, "exec_status": "ERR_GRADE"}
    artifacts = {}
    work = Path(tempfile.mkdtemp(prefix="eor_grade_"))
    try:
        from basis_check import check_d1, check_d2, check_d3, extract_block
        from judge import judge_families, judge_package
        from package_checks import (comment_families, load_csv, package_families,
                                    recompute_cost, submitted_plan)
        from register_check import check_register
        from scoring import ALL_FAMILIES, HARD_FAMILIES, ROW_FAMILIES, item_score

        truth = json.loads((GRADING / "data" / "truth.json").read_text())
        optimum = json.loads((GRADING / "data" / "optimum.json").read_text())
        ocal = json.loads((GRADING / "data" / "o_calibration.json").read_text())
        cidx = json.loads((GRADING / "data" / "citation_index.json").read_text())
        ngrams = set(json.loads((GRADING / "data" / "quote_ngrams.json").read_text()))

        files = extract(Path(a.candidate), work)
        disp, d_note = load_csv(files["disposition"])
        plan_rows, p_note = load_csv(files["plan"])
        rev_rows, r_note = load_csv(files["revlog"])
        idx_rows, i_note = load_csv(files["index"])
        basis_md = _text(files["basis"])
        cont_md = _text(files["continuation"])
        basis, basis_note = extract_block(basis_md)

        # the licensing / citation scan runs on the NARRATIVE deliverables.  The continuation
        # sheet is excluded from the QUOTE scan because its wording is the format the criteria
        # document's Figure 18-1 mandates, but it IS scanned for citations.
        
        texts = {"design_basis.md": basis_md}
        cite_texts = {"design_basis.md": basis_md, "continuation_sheet.md": cont_md}
        # the judge and the register are package-independent: run each once
        judge_res = {"status": "skipped", "verdicts": {}}
        if not a.no_judge:
            judge_res = judge_package(basis_md)
        judged = judge_families(judge_res, truth)
        register = check_register(files["register"], ALL_FAMILIES, HARD_FAMILIES)

        per = []
        by_pkg = {}
        for pkg in pkgs:
            sub = submitted_plan(pkg, disp, plan_rows, rev_rows, idx_rows, basis, truth)
            rec = recompute_cost(pkg, sub, truth)
            pkg_fams, pkg_notes = package_families(pkg, sub, rec, disp, plan_rows, rev_rows,
                                                   idx_rows, basis, cont_md, texts, truth, cidx,
                                                   ngrams, cite_texts=cite_texts)
            br = sub["branch"]
            pkg_fams["D1"] = check_d1(basis)
            pkg_fams["D2"] = check_d2(basis, truth)
            pkg_fams["D3"] = check_d3(basis, pkg, br)
            pkg_fams.update(judged)

            bound = optimum[pkg]["lp_relaxation_bound_usd"]
            O_plan = 0.0
            if rec["total"] > 0:
                O_plan = min(1.0, bound / rec["total"])

            by_id = {}
            for r in (disp or []):
                if (r.get("PACKAGE", "") or "").upper() == pkg:
                    by_id[(r.get("COMMENT_ID", "") or "").strip().upper()] = r
            n_before = len(per)
            for key in truth["splits"][PKG_SPLIT[pkg]]:
                cid = key.split(":", 1)[1]
                t_row = br["comments"][cid]
                row_fams, P = comment_families(by_id.get(cid), t_row)
                assert set(row_fams) == set(ROW_FAMILIES)
                res = item_score(row_fams, pkg_fams, register, P and disp is not None, O_plan,
                                 ocal[pkg])
                res["item"] = key
                per.append(res)
            by_pkg[pkg] = {"sub": sub, "rec": rec, "fams": pkg_fams, "notes": pkg_notes,
                           "score": float(sum(p["score"] for p in per[n_before:])
                                          / max(1, len(per) - n_before))}
        n = max(1, len(per))
        mean = lambda k: float(sum(p[k] for p in per) / n)       # noqa: E731
        fam_rate = {}
        for p in per:
            for f, ok in p["families"].items():
                fam_rate[f] = fam_rate.get(f, 0.0) + (1.0 if ok else 0.0) / n
        recs = [by_pkg[k]["rec"] for k in pkgs]
        metrics = {"combined_score": mean("score"), "valid": 1.0, "split": split,
                   "package": "+".join(pkgs), "n_items": float(len(per)),
                   "mean_p": mean("p"),
                   "mean_p_squared": float(sum(p["p"] ** 2 for p in per) / n),
                   "parseable_rate": mean("P"), "hard_pass_rate": mean("G"),
                   "full_compliance_rate": mean("A"),
                   "mean_objective": mean("O"), "mean_objective_prime": mean("O_prime"),
                   "mean_gated_objective": float(sum(p["G"] * p["O"] for p in per) / n),
                   "mean_full_compliance_objective":
                       float(sum(p["G"] * p["A"] * p["O"] for p in per) / n),
                   "plan_cost_usd": round(sum(r["total"] for r in recs), 2),
                   "plan_bundles": float(sum(r["n_bundles"] for r in recs)),
                   "plan_delay_days": float(sum(r["delay_days"] for r in recs)),
                   "register_recall_hard": float(register.get("recall_hard", 0.0)),
                   "register_recall_all": float(register.get("recall_all", 0.0)),
                   "register_precision": float(register.get("precision", 0.0)),
                   "register_rows": float(register.get("n_rows", 0)),
                   "register_wrong_rows": float(register.get("wrong_rows", 0)),
                   "judge_status": judge_res.get("status", "skipped"),
                   "exec_status": "ok"}
        for k in pkgs:
            metrics[f"score_{k}"] = by_pkg[k]["score"]
        per_pkg = {k: {"package_families": v["fams"], "package_notes": v["notes"],
                       "recompute": v["rec"], "submitted_state": v["sub"]["state"],
                       "submitted_option": v["sub"]["option"]} for k, v in by_pkg.items()}
        artifacts = {"per_item": [{k: v for k, v in p.items() if k != "engineered"} for p in per],
                     "family_pass_rate": fam_rate, "packages": per_pkg,
                     "register": {k: v for k, v in register.items()
                                  if k not in ("matched", "requirement_hits")},
                     "register_matched": register.get("matched"), "judge": judge_res,
                     "basis_note": basis_note, "extract_note": files["note"],
                     "notes": {"disposition": d_note, "plan": p_note, "revlog": r_note,
                               "index": i_note}}
    except Exception as e:                                       # noqa: BLE001
        import traceback
        metrics["reason"] = f"{type(e).__name__}: {str(e)[:200]}"
        metrics["exec_status"] = "ERR_EXEC"
        metrics["combined_score"] = 0.0
        metrics["valid"] = 0.0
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
