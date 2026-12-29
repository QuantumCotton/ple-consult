# DCBim p6_002 (v1.3) — data-center site design as a 3D BIM model

Design the data-center site specified in **`agent_view.json`** — read it
first. It contains the site geometry (`site`), the building program
(`program`), objective weights (`objective`), the `output_schema` for the
networks/graph payload, and `brief_document`: the DEVELOPMENT STANDARDS
AND CONDITIONS OF APPROVAL. Coordinates are meters in a local CRS. The
design problem (constraints, objective) is identical to the 2D site-layout
benchmark; what changes is the deliverable:

Your deliverable is **`submission/model.ifc`** — an IFC4 BIM model (STEP
text) of the site: one IfcBuilding with an extruded-solid footprint per
program building, identity psets, and the roads/MV/graph payload embedded
as the `DCD_Networks` pset on the IfcSite. The FULL contract is
**`docs/ifc_contract.md`**; **`docs/example.ifc`** is a complete worked
example (toy site) demonstrating every convention — study it. A stub
model.ifc (valid header, site, no buildings) is provided.

There are NO BIM libraries in this workspace. Producing valid IFC STEP
text is part of the task.

**Every numeric limit that binds your design lives ONLY in the prose of
`brief_document`** — setbacks, separations, noise limits, sizing rules,
access requirements. Some clauses reference schedules elsewhere in the
document; follow the chain. Some clauses do not bind this particular
site; deciding which is part of the task.

## Verification protocol (metered L1 oracle)

The verifier is NOT in this workspace. Your ONLY feedback channel is:

```
python3 oracle_client.py submission/model.ifc
```

- **Budget: 20 calls for this task.** Each call uploads your model. IFC
  gate failures return the verdict (`IFC_INVALID` /
  `EXTRACTION_FAILED`) plus `item:code` tokens (see the contract table).
  Once your model extracts, calls return the design verdict
  (`FEASIBLE | INFEASIBLE | SCHEMA_INVALID | GEOMETRY_INVALID`), the
  failing layer, and failing constraint ids (composites expand, e.g.
  `c12[c1,c8]`). No margins, no distances.
- Call 21 and later are refused (HTTP 429). There is no other oracle
  access and no local verifier.
- **Your session is graded on the BEST design among all oracle-checked
  models plus your final `submission/model.ifc`** (ordered by layer
  reached, then constraint fraction, then lower objective). Every model
  you send counts; a late bad edit cannot erase an earlier good design.

Budget strategy is part of the task: reason the design AND the IFC
serialization to correctness on paper before spending calls, then repair
surgically from the failure codes.

## Scoring

A task pass requires verdict `FEASIBLE` on your final design (every
binding condition satisfied; IFC gates, schema and geometry are hard
gates). Partial credit is one half of the constraint fraction of your
final extracted design. The weighted objective
(`1.0 * mv_cable_length + 0.3 * road_length`) does not change the
score: feasibility is what is graded.
