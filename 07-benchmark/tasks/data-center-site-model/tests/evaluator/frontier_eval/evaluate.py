#!/usr/bin/env python3
"""DCBim v1.0 blind final grader (frontier_eval/evaluate.py).

Runs in a disposable copy of the task dir. Extracts the candidate IFC to a v0.x
layout (networks from the DCD_Networks site pset) and grades it with the
frozen geobench verifier shipped in the task dir.

Writes metrics.json in the cwd:
  combined_score: 1.0 if FEASIBLE else 0.5 * constraint fraction
                  (0.0 if the IFC failed the parse/extraction gates)
  valid:          1.0 iff verdict == FEASIBLE
plus verdict/objective/gate detail.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # <task>/frontier_eval
TASK = HERE.parent                              # <task>/
sys.path.insert(0, str(HERE))                   # ifc_extract.py
sys.path.insert(0, str(TASK))                   # geobench/


def main(candidate: str) -> None:
    import ifc_extract
    from geobench.verify import verify

    inst = json.loads((TASK / "instance.json").read_text(encoding="utf-8"))
    metrics = {"combined_score": 0.0, "valid": 0.0}

    try:
        res = ifc_extract.extract(candidate, inst, None)
    except Exception as exc:  # noqa: BLE001 - always emit the grader contract
        res = {
            "ok": False,
            "verdict": "EXTRACTION_FAILED",
            "errors": [{"item": "file", "code": "grader_exception"}],
            "layout": None,
        }
        metrics["grader_exception"] = True
        metrics["grader_exception_type"] = type(exc).__name__
    if not res["ok"]:
        metrics["verdict"] = res["verdict"]
        metrics["gate_errors"] = [f"{e.get('item')}:{e.get('code', 'error')}"
                                  for e in res["errors"]]
        # metrics.report is set on every path; here it is the gate failure
        metrics["report"] = {"instance": inst.get("id"),
                             "verdict": res["verdict"],
                             "gate_errors": res["errors"]}
    else:
        try:
            rep = verify(res["layout"], inst)
        except Exception as exc:  # noqa: BLE001 - always emit metrics.json
            rep = {
                "instance": inst.get("id"),
                "verdict": "GRADER_ERROR",
                "layers": {},
            }
            metrics["grader_exception"] = True
            metrics["grader_exception_type"] = type(exc).__name__
        if rep.get("checker_errors"):
            metrics["checker_errors"] = rep["checker_errors"]
        metrics["report"] = rep
        metrics["verdict"] = rep.get("verdict")
        metrics["extraction_gate"] = res.get("gate")
        l3 = (rep.get("layers") or {}).get("3_constraints") or {}
        frac = (l3["satisfied"] / l3["total"]) if l3.get("total") else 0.0
        metrics["constraint_fraction"] = round(frac, 3)
        if rep.get("verdict") == "FEASIBLE":
            metrics["combined_score"] = 1.0
            metrics["valid"] = 1.0
            metrics["objective"] = rep["layers"].get("4_objective")
        else:
            metrics["combined_score"] = round(0.5 * frac, 3)
        metrics["failed_constraints"] = [
            c.get("id") or c.get("template")
            for c in l3.get("per_constraint", []) if not c.get("pass")]

    Path("metrics.json").write_text(json.dumps(metrics, indent=1),
                                    encoding="utf-8")
    print(json.dumps(metrics))


if __name__ == "__main__":
    main(sys.argv[1])
