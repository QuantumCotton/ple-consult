# Design a phased data-center campus on a wetland-divided greenfield parcel as a 3D BIM model (`p6_002`)

## Situation

You are the site engineer for a two-hall data-center campus on a rectangular greenfield parcel. Two delineated wetlands divide the southern and northern developable areas, leaving one narrow upland corridor between them. The campus is delivered in two phases; each phase must stand alone as a working facility with complete power, access, and services. The authority having jurisdiction has issued a Development Standards and Conditions of Approval document. Every binding design requirement appears in that prose.

## Inputs

- `agent_view.json`: site geometry, two-phase building program, objective weights, network output schema, and the full `brief_document`. Coordinates use metres in a local CRS. Treat these instance data as authoritative.
- `docs/ifc_contract.md`: required IFC conventions.
- `docs/example.ifc`: a complete toy-site example demonstrating those conventions.
- `submission/model.ifc`: a valid IFC header and empty site to build upon.
- `oracle_client.py`: present in the workspace but unusable in this blind evaluation (see Verification).

## Goal

Place both data halls, the substation, generator yard, cooling plant, landscape berm, and stormwater retention area. Route the road and medium-voltage networks so that all 17 binding requirements are satisfied. A passing design is FEASIBLE. Among feasible designs, minimize `1.0 × MV-cable length + 0.3 × road length`; feasibility takes priority over optimization.

## Constraints

- The binding setbacks, separations, noise limits, stormwater sizing rules, phase requirements, and design-to-cost caps appear only in the prose brief. Some clauses refer to schedules elsewhere in the document, and some do not bind this site.
- Provide one continuous road network from one approved entrance on the designated frontage. Disconnected frontage stubs are not separate entrances and do not satisfy access.
- Buildings and roads must respect the wetland exclusions and buffers. Linear medium-voltage utilities may cross a wetland; roads and structures may not.
- The noise calculation treats each equipment footprint centroid as a point source at the greater of the building height and 2 m, uses a receiver height of 1.5 m, applies spherical spreading of `Lw − 20 log10(d) − 11 dB`, and energetically sums all sources. An intervening structure or berm that blocks the three-dimensional line of sight provides 10 dB insertion loss.
- Deliver an IFC4 BIM model as raw STEP text. The workspace contains no BIM library. Model each program building as an `IfcBuilding` with an extruded-solid footprint and the required identity property set. Embed the road, medium-voltage, and graph payload in the `DCD_Networks` property set on the `IfcSite`.

## Verification (blind evaluation)
This is a blind evaluation: no oracle is served in this run. `python3 oracle_client.py submission/model.ifc` cannot connect, and the verification protocol described in `Task.md` does not apply. The verifier and its libraries are not available in the workspace, and no score, verdict, or other feedback is returned before you submit. Plan the design and IFC serialization to correctness before submitting.
Scoring of the final `submission/model.ifc`: `1.0` for a FEASIBLE design; otherwise one half of the fraction of the 17 binding requirements satisfied; `0.0` when the model fails an IFC parse, extraction, semantic, schema, or geometry gate.

## Expected output

Submit `submission/model.ifc`. The final grade uses the final file only. Feasible models score `1.0`; infeasible extracted models receive the partial-credit score described above; hard-gate failures score `0.0`.