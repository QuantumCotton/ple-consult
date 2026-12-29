"""Offline, past-run diagnostic. NEVER place this in a candidate entry or agent context."""

import collections
import json
import sys
from pathlib import Path
from statistics import mean

from ifcopenshell import version
from solid import components, inspect, read_ifc

root = Path(sys.argv[2])
data = read_ifc(sys.argv[1])
g = {
    "racks": dict(
        pattern="^RACK-",
        source="A-601 cabinet types",
        count=128,
        widths={"600": 119, "800": 9},
    ),
    "doors": dict(
        pattern="-DOOR-", source="A-602 end door schedule", count=8, size_z=2055.5
    ),
    "slab": dict(
        pattern="STRUCTURAL-SLAB", source="A-602 construction data", hi_z=-900
    ),
    "water": dict(
        pattern="^CHW-", source="M-101 plan", network=True, points=[[0, 9900, 0]]
    ),
    "power": dict(
        pattern="^BUS-", source="E-101 plan", network=True, points=[[0, 9900, 0]]
    ),
    "tray": dict(
        pattern="^TRAY-", source="E-101 plan", network=True, points=[[0, 9900, 0]]
    ),
}
for letter, start, count in zip(
    "ABCDEF", [5, 10, 14, 19, 23, 28], [22, 23, 18, 23, 22, 20]
):
    g[letter] = dict(
        pattern="^RACK-" + letter,
        source="A-601 SW tile and A-101 grid",
        center_y=(start - 1) * 600 + 600,
        count=count,
    )
audit = inspect(data, dict(schema="IFC4", mm_per_unit=1, groups=g, stack_mm=300))
water = [x for x in data["items"] if x["kind"] == "IfcPipeSegment"]
audit["water_components_with_0.1mm_contact_allowance"] = list(
    map(len, components(water, 0.1))
)
audit["validation_messages"] = len(data["validation"])
audit["ifcopenshell"] = version
audit["row_centres_mm"] = {
    k: [
        g[k]["center_y"],
        mean(
            [
                (x["lo"][1] + x["hi"][1]) / 2
                for x in data["items"]
                if x["name"].startswith("RACK-" + k)
            ]
        ),
    ]
    for k in "ABCDEF"
}
print(
    audit["row_centres_mm"],
    audit["groups"]["water"]["components"],
    audit["water_components_with_0.1mm_contact_allowance"],
)
print(collections.Counter(x[0] for x in audit["issues"]))
print([x for x in audit["issues"] if x[0] in ("overlap", "stack access")][:16])
(root / "diagnostic.json").write_text(json.dumps(audit, indent=2))
(root / "../readback.json").write_text(json.dumps(data))
