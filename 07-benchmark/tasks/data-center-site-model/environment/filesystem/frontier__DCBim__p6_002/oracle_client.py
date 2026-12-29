#!/usr/bin/env python3
"""DCBim v1.0 verifier oracle client.

The verifier for this task runs on a metered oracle server, NOT in this
workspace. You may call it at most 20 times for this task. Each call
uploads your IFC model and returns diagnostic level L1:

  - IFC gate failures: verdict IFC_INVALID or EXTRACTION_FAILED plus
    failing-item tokens only (e.g. "units:not_metre", "DH1:no_body",
    "DH1:multi_polygon", "file:no_buildings", "scale:scale_implausible")
    -- no line numbers, no exception text.
  - Design verdicts (model extracted OK): FEASIBLE | INFEASIBLE |
    SCHEMA_INVALID | GEOMETRY_INVALID with the failing layer and failing
    constraint ids only (composites expand, e.g. "c12[c1,c8]") -- no
    margins, no distances.

Usage:
    python3 oracle_client.py submission/model.ifc

When the budget is exhausted the server answers HTTP 429. Your session is
graded on the BEST design among all oracle-checked models plus your final
submission/model.ifc (ordered by layer reached, then constraint fraction,
then lower objective) -- so every model you check counts.
"""
import base64
import json
import sys
import urllib.request
import urllib.error
from pathlib import Path

ORACLE_URL = "http://172.17.0.1:18200/check"


def main() -> None:
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    ifc_bytes = Path(sys.argv[1]).read_bytes()
    instance_id = json.loads(
        (Path(__file__).resolve().parent / "agent_view.json")
        .read_text(encoding="utf-8"))["id"]
    req = urllib.request.Request(
        ORACLE_URL,
        data=json.dumps({
            "instance": instance_id,
            "ifc_b64": base64.b64encode(ifc_bytes).decode("ascii"),
        }).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            print(resp.read().decode())
    except urllib.error.HTTPError as e:
        print(e.read().decode())
        sys.exit(1)


if __name__ == "__main__":
    main()
