#!/usr/bin/env python3
"""div26_specs - grading entrypoint (the format contract: grading/judge.py).

Graded entirely by program: every design-basis item reduces to a checkable fact (constraint families over the
submitted specification sections and the design-basis workbook), so there is no residual LLM rubric and no model
call here.

    python grading/judge.py <submission.zip> [dev|heldout|held_out] [--metrics-out metrics.json]

Runs grading/verification/run_grade.py (resource-limited child process) on the requested split (default held-out),
prints the combined score and headline metrics, and writes the full metrics JSON. Exit 0 when a metrics file was
written, non-zero otherwise.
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
            "register_recall_hard", "register_missing_hard", "extra_sections")


def main() -> int:
    ap = argparse.ArgumentParser(description="div26_specs grading entrypoint (program-graded, no LLM judge)")
    ap.add_argument("submission")
    ap.add_argument("split", nargs="?", default="heldout", choices=sorted(SPLITS))
    ap.add_argument("--metrics-out", default=None)
    a = ap.parse_args()
    out = Path(a.metrics_out) if a.metrics_out else Path(tempfile.mkdtemp(prefix="div26_")) / "metrics.json"
    env = {**os.environ, "DIV26_SPLIT": SPLITS[a.split], "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-B", str(HERE / "verification" / "run_grade.py"),
                        str(Path(a.submission).resolve()), "--metrics-out", str(out.resolve())], env=env, stdout=sys.stderr)
    if not out.is_file():
        print(f"no metrics written (run_grade.py exit {r.returncode})", file=sys.stderr)
        return 1
    m = json.loads(out.read_text())
    print(json.dumps({"split": SPLITS[a.split], "metrics_file": str(out), **{k: m.get(k) for k in HEADLINE}}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
