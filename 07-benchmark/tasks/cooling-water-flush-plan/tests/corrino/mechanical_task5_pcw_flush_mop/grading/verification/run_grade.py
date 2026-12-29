#!/usr/bin/env python3
"""Entry point: run_grade.py <candidate.zip> --metrics-out metrics.json --artifacts-out artifacts.json

Always leaves a numeric combined_score and an exec_status behind and exits 0.
Split: MECH_PCW_FLUSH_SPLIT=dev grades the dev circuits; unset/anything else grades the held-out ones.
CPU time is capped with an rlimit; wall clock only as a generous backstop by the harness.
"""
from __future__ import annotations

import argparse
import json
import os
import resource
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("candidate")
    ap.add_argument("--metrics-out", default="metrics.json")
    ap.add_argument("--artifacts-out", default="artifacts.json")
    a = ap.parse_args()
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (600, 660))
    except (ValueError, OSError):
        pass
    metrics = {"combined_score": 0.0, "valid": 0.0, "exec_status": "ERR_EXEC"}
    artifacts = {}
    try:
        import grader
        split = os.environ.get("MECH_PCW_FLUSH_SPLIT")
        out = grader.grade(Path(a.candidate), "dev" if split == "dev" else None)
        metrics = {"combined_score": float(out.get("combined_score", 0.0)),
                   "valid": float(out.get("valid", 0.0)),
                   "exec_status": out.get("exec_status", "ok"), "split": out.get("split"),
                   "hard_pass_rate": out.get("hard_pass_rate", 0.0),
                   "mean_O": out.get("mean_O", 0.0),
                   "mean_O_prime": out.get("mean_O_prime", 0.0),
                   "programme_cost_usd": out.get("programme_cost_usd")}
        if "error" in out:
            metrics["error"] = out["error"]
        artifacts = out
    except Exception as e:  # noqa: BLE001
        metrics["error"] = f"{type(e).__name__}: {e}"
        artifacts = {"traceback": traceback.format_exc()[-4000:]}
    try:
        Path(a.metrics_out).write_text(json.dumps(metrics, indent=1))
        Path(a.artifacts_out).write_text(json.dumps(artifacts, indent=1, default=str))
    except Exception:  # noqa: BLE001
        pass
    print(json.dumps(metrics))
    return 0


if __name__ == "__main__":
    sys.exit(main())
