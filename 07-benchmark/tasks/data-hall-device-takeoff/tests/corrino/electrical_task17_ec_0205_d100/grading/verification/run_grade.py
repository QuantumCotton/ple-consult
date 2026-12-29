#!/usr/bin/env python3
"""Frozen grader entry point. Invoked as
    run_grade.py <candidate> --metrics-out metrics.json --artifacts-out artifacts.json
and runnable on its own, from the task folder, on any machine:
    python grading/verification/run_grade.py <submission.zip> \
        --metrics-out metrics.json --artifacts-out artifacts.json
Reads the hidden instance from grading/data/instance.json; never from the world.
"""
import argparse, json, os, pathlib, sys, zipfile
sys.dont_write_bytecode = True     # never drop __pycache__ into the package
HERE = pathlib.Path(__file__).resolve().parent
LIB = HERE.parent / "lib"          # grading/lib -- the vendored grader

def _grader_roots():
    """Where the grader's own code lives, most trusted first.

    ``grading/lib`` ships with the package and is tried FIRST, so the
    package grades with no checkout and no environment variable. The rest is
    fallback: an explicit TASKGEN_ROOT; the repo root the harness exports
    (JUDGE_CLIENT_REPO / JUDGE_CLIENT_REPO_ROOT); then the walk-up.
    None of them is required."""
    if (LIB / "taskgen" / "interface.py").is_file():
        return [str(LIB)]
    roots = []
    env = os.environ.get("TASKGEN_ROOT")
    if env:
        roots.append(env)
    for k in ("JUDGE_CLIENT_REPO", "JUDGE_CLIENT_REPO_ROOT"):
        r = os.environ.get(k)
        if r and (pathlib.Path(r) / "scripts" / "task_gen_scripts" / "taskgen" / "interface.py").is_file():
            roots.append(str(pathlib.Path(r) / "scripts" / "task_gen_scripts"))
    for p in [HERE, *HERE.parents]:
        cand = p / "scripts" / "task_gen_scripts"
        if (cand / "taskgen" / "interface.py").is_file():
            roots.append(str(cand))
            break
    if not roots:
        raise SystemExit("grading/lib is missing and no checkout was found; "
                         "re-package the task, or set TASKGEN_ROOT")
    return roots

for _r in reversed(_grader_roots()):
    sys.path.insert(0, _r)
from taskgen.interface import Deliverable, Instance
import equipment_counts as gen

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("candidate")
    ap.add_argument("--metrics-out", required=True)
    ap.add_argument("--artifacts-out", required=True)
    a = ap.parse_args()
    inst = Instance(**json.loads((HERE.parent / "data" / "instance.json").read_text()))
    files = {}
    c = pathlib.Path(a.candidate)
    try:
        if c.is_file() and zipfile.is_zipfile(c):
            with zipfile.ZipFile(c) as z:
                files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        elif c.is_dir():
            files = {str(p.relative_to(c)): p.read_bytes() for p in c.rglob("*") if p.is_file()}
        elif c.is_file():
            files = {c.name: c.read_bytes()}
        rep = gen.grade(Deliverable(files), inst)
        metrics = {"combined_score": float(rep.combined_score),
                   "valid": 1.0 if rep.valid else 0.0, "exec_status": rep.exec_status}
        artifacts = {"satisfied": rep.satisfied, "cited": rep.cited,
                     "objective": rep.objective, "notes": rep.notes}
    except Exception as exc:                       # never raise: score it zero, say why
        metrics = {"combined_score": 0.0, "valid": 0.0, "exec_status": "GRADER_ERROR"}
        artifacts = {"error": repr(exc)}
    pathlib.Path(a.metrics_out).write_text(json.dumps(metrics, indent=1))
    pathlib.Path(a.artifacts_out).write_text(json.dumps(artifacts, indent=1))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
