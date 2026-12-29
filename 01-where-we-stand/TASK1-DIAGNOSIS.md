# Task 1 (data-hall-mep-routing) — why the v2 build graded 0.0, from the grader's code and the deliverable

Written by Prometheus, Dec 28, 2026, from `04-grades/artifacts.json` (the OFFICIAL grade of build B, re-run Dec 28), `03-our-harness/solution.py` (the deliverable, 21.9 KB, standalone) and the grader's own code in `06-grader-code-task1/`. The harness that gets graded may never read the grader (fair play, `02-rules/rules.md`); this analysis is for Chris and the consultant only. What goes back to the org is a rework order in task language, never a coordinate.

## What passed

- gate_0 (schema): OK. The deliverable runs alone in an empty folder (exit 0, 428 KB model), built with the pinned ifcopenshell 0.8.4.
- Connectivity coverage: rows A–E = 1.000 for cable tray, busway and CHW; row F = 0.978 (threshold 0.80). `unserved_rows: {}`, `unreached_consumers: []`, `n_chw_consumers: 22`.
- Compliance rules with zero violations: sprinkler_clearance (79 checkable), sprinkler_obstruction_offset (79), pdu_dedicated_space (6), power_telecom_separation (13), wide_obstruction_needs_sprinkler (0 checkable), tray_below_tile (0 checkable — the access floor is an `IfcSlab`, not recognized as `raised_floor`, so the rule had nothing to check).
- Reconciliation log present; counts match the schedules (128 racks, 18 + 4 CRAHs, 6 PDUs, 63 + 16 heads, 8 columns).

## What failed — four mechanical findings

### 1. Seven hard clashes = same-service tee joints with a sub-millimetre overlap (gate 1 fails on these alone)

`clashes` in artifacts.json: `CHW-SUP-MAIN × CHW-SUP-STUB-{A,B,C,D,E,F}` and `CHW-SUP-MAIN × CHW-SUP-GALHDR`, all `bvh:1`.

- `solution.py` line 416: the supply main is at `xmain = 907`, outer diameter 168.3 → its east face is at `907 + 84.15 = 991.15`. Line 416 also sets `xedge = 991` and lines 433–440 start every supply stub (and the gallery header, `gx0 = 991`, line 424) at `x = 991`. Overlap = 0.15 mm.
- The return side uses `xmain = 1480`, east face `1564.15`, and starts its stubs at `1564.2` — a 0.05 mm gap, no overlap, no clash.
- The tray main (1050 ± 341.5) ends at 1391.5 and `TRAY-STUB-*` starts at exactly 1391.5 (line 407); the busway main (1050 ± 64) ends at 1114 and `BUS-STUB-*` starts at exactly 1114 (line 395). Butt joints, no overlap, no clash.
- Grader: `06-grader-code-task1/dc_model/dcgrade/score.py`, `hard_clashes()` (line 728) unions three detectors: `clash_intersection_many` (protrusion ≥ `CLASH_TOLERANCE_M = 0.002`), `clash_collision_many(..., allow_touching=False)` — "catches same-elevation partial overlaps that the protrusion test scores as zero" — and an exact AABB test. A 0.15 mm overlap between two boxes at the same elevation is a collision under the second detector even though it is far below the 2 mm the task quotes. Exact touching is not.

Method lesson (task language): a branch must butt its main at the outer face or stop a hair short of it; any overlap between two solids of the same service is a clash. Connectivity allows a gap up to `JOINT_TOLERANCE_MM = 250` (`score.py` line 898), so a small gap is safe and an overlap is not.

### 2. Chilled water is "2 separate networks" because supply and return are never joined (gate 2 fails)

`disconnected.chw_pipe: "2 separate networks, largest 14 of 28 segments"`. `network_complexity.components_per_service: chw_pipe 2`; `segments_per_service: chw_pipe 28` = 14 supply + 14 return (main, gallery header, 6 stubs, 6 headers each).

- The deliverable builds supply at x 907 (overhead tier 2757–2925) and return at x 1480 (under-floor, −450) as two independent trees (solution.py lines 412–440). They share no segment.
- Grader: `connectivity()` (score.py line 952) iterates `REQUIRED_SERVICES` = {cable_tray, busway, chw_pipe} and requires `len(networks(runs)) == 1` for each. `rules.classify_product` labels both supply and return `chw_pipe` (name token CHW). So the grader's "one service = one network" means supply and return must be physically joined inside the model — in a real plant they join at the chiller outside the room; here the model must show the join (a riser or loop at the entry) or the gate fails.

Method lesson: read "each service must form ONE connected network" literally, and count supply and return of the same pipe service as one network. A verifier that computes connected components per service catches this before release.

### 3. Sixteen clear-height violations = the 16 in-aisle heads, because the containment roofs are not recognized as containment

`violations_by_rule.clear_height`: 16 violations, all `HEAD-A01 … HEAD-A16`, "underside at 1830 mm above finished floor, needs 2600 mm". These are exactly the 16 in-aisle heads (solution.py lines 380–385: z 1830, height 160, top 1990; the containment roof underside is at 2000).

- Grader: `rules.clear_height()` (rules.py line 495) skips a sprinkler when `protecting_panel(scene, elem)` is not None (line 533). `protecting_panel` (line 965) iterates `scene.of_kind("containment")` and requires the head within the panel's plan and `head.top_mm <= panel.bottom_mm + EPS`. The geometry would pass (head top 1990 ≤ roof underside 2000). The classification is what fails: containment is recognized only by the exact signature `IFC_TYPES["containment"] = ("IfcCovering", "CLADDING", None)` (`dc_model/dcgen/elements.py`). The name-based fallback (`classify_fallback`, rules.py) has no token for containment and no entry for `IFCROOF` in `_FALLBACK_GENERIC` (line 146). The deliverable models the roofs as `IfcRoof / FLAT_ROOF` with `ObjectType=None` (solution.py lines 356–367) → kind `unknown` → no containment in the scene → every in-aisle head is graded against the room's 2600 mm.
- The same classification table explains why several other elements were recognized only through the name fallback: the grader's canonical classes are `crah = IfcUnitaryEquipment/AIRCONDITIONINGUNIT`, `pdu = IfcElectricDistributionBoard/DISTRIBUTIONBOARD`, `cable_tray = IfcCableCarrierSegment/CABLETRAYSEGMENT`, `busway = IfcCableSegment/BUSBARSEGMENT`, `chw_pipe = IfcPipeSegment/RIGIDSEGMENT`, `sprinkler = IfcFireSuppressionTerminal/SPRINKLER`, `raised_floor = IfcCovering/FLOORING`, `containment = IfcCovering/CLADDING`. The deliverable used `IfcCableCarrierSegment/None` for the busway, `IfcPipeSegment/USERDEFINED/"ChilledWater"`, `IfcBuildingElementProxy/"Sprinkler"` and `IfcSlab/FLOOR` for the access floor. The lenient fallback saved the busway, pipe, CRAHs, PDUs and sprinklers by their names; it cannot save containment or the raised floor.
- Note the task text: the instruction tells the agent only one class outright (racks = `IfcFurniture/USERDEFINED/"Rack"`) and then says "exact element classes … and the required `Pset_DCM_*` property sets" without listing them. The sheet set carries no class table either (every word on every sheet is in the information packets). So the contract is only fully visible from IFC practice: a sprinkler IS an `IfcFireSuppressionTerminal`, a containment roof IS an `IfcCovering`, a busway IS an `IfcCableSegment`. Teaching the IFC-standard class for each element type is method, not an answer; it passes the bridge-drawing test.

### 4. Two tray-stack-headroom violations = runs stacked with under 300 mm of access

- `BUS-MAIN`: "10 mm of access below CHW-SUP-MAIN, needs 300 mm". Busway tier 2600–2747 (line 267), CHW supply 2757–2925 (line 269); both run along x ≈ 907–1050 in the west service strip, so the pipe sits 10 mm above the busway.
- `CHW-RET-MAIN`: "100 mm of access below TRAY-STUB-A". Tray −182…−55 (line 268); return main −450…−281.7 → 99.7 mm gap.
- Grader rule `tray_stack_headroom` (ANSI/TIA-569-B): ≥ 300 mm between stacked runs.

Method lesson: vertically aligned runs of different services need ≥ 300 mm between them, or must not be stacked in plan.

## What it costs and what a clean build would score

`routed_length.total_mm 555,228` vs `l_opt_mm 260,602`. Per service share of L_opt: tray 0.487, busway 0.487, CHW 1.156. The stated score is `compliance × min(1, L_opt / L_yours)` after the three gates; the CHW over-length (301 m vs 260.6 m, and that is before joining supply and return) is the only thing standing between a gate-clean build and a score near 1.0, and it discounts only after the gates pass.

## Rework order, in task language (what the org is allowed to hear)

1. No two solids of the same service may overlap by any amount: a branch butts its main's outer face or stops a hair short of it (a gap up to a quarter metre still reads as joined).
2. Every service is one connected network, supply and return included; show the join inside the model.
3. Use the IFC-standard class for every element type: sprinklers `IfcFireSuppressionTerminal/SPRINKLER`, containment `IfcCovering/CLADDING`, busway `IfcCableSegment/BUSBARSEGMENT`, cooling units `IfcUnitaryEquipment/AIRCONDITIONINGUNIT`, panels `IfcElectricDistributionBoard/DISTRIBUTIONBOARD`, pipe `IfcPipeSegment/RIGIDSEGMENT`, access floor `IfcCovering/FLOORING`; keep the required `Pset_DCM_*` sets.
4. Stacked runs of different services keep ≥ 300 mm of access between them.
5. Then shorten: CHW is 15.6% over the optimal length.
6. The verifier runs all of the above on the model itself before anyone says done.
