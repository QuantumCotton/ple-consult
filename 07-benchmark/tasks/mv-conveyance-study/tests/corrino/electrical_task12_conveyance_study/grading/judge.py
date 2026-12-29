#!/usr/bin/env python3
"""conveyance_study v1 - grading entrypoint (the format contract: grading/judge.py).

This task is graded entirely by program: every design-basis item reduces to a checkable fact (9 hard and 16 soft
constraint families per circuit, including six program-checked findings families), so there is no residual LLM rubric
and no model call here.

    python grading/judge.py <submission.zip> [dev|heldout|held_out] [--metrics-out metrics.json]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPLITS = {"dev": "dev", "heldout": "heldout", "held_out": "heldout"}
HEADLINE = ("combined_score", "parse_ok", "mean_p", "hard_pass_rate", "full_compliance_rate", "objective_raw",
            "register_recall_hard", "register_missing_hard", "findings_found")


def main() -> int:
    ap = argparse.ArgumentParser(description="conveyance_study grading entrypoint (program-graded, no LLM judge)")
    ap.add_argument("submission")
    ap.add_argument("split", nargs="?", default="heldout", choices=sorted(SPLITS))
    ap.add_argument("--metrics-out", default=None)
    a = ap.parse_args()
    out = Path(a.metrics_out) if a.metrics_out else Path(tempfile.mkdtemp(prefix="conv_")) / "metrics.json"
    env = {**os.environ, "CONV_SPLIT": SPLITS[a.split], "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-B", str(HERE / "verification" / "run_grade.py"), str(Path(a.submission).resolve()),
                        "--metrics-out", str(out.resolve())], env=env, stdout=sys.stderr)
    if not out.is_file():
        print(f"no metrics written (run_grade.py exit {r.returncode})", file=sys.stderr)
        return 1
    metrics = json.loads(out.read_text())
    print(json.dumps({"split": SPLITS[a.split], "metrics_file": str(out), **{k: metrics.get(k) for k in HEADLINE}}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
