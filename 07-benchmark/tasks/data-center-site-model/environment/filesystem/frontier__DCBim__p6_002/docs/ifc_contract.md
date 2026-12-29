# DCBim IFC deliverable contract (v1.0)

Your deliverable is **`submission/model.ifc`** — an ISO-10303-21 (STEP
Physical File) text file, schema **IFC4**, expressing your site design as
a BIM model. It is machine-graded: the grader tessellates your solids
(ifcopenshell 0.8.5), projects them to the ground plane, and runs the
same site-layout verifier as the 2D benchmark on the result. Geometry is
NEVER read from attributes or psets — only from the solids. A complete
worked example demonstrating every rule below is `docs/example.ifc`.

## File-level gates (verdict IFC_INVALID)

| rule | failure code |
|---|---|
| parses as STEP / IFC4 (`FILE_SCHEMA(('IFC4'))`) | `file:parse_error`, `file:schema` |
| exactly one `IfcProject` | `file:project_count` |
| project length unit is SI **METRE** (`IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)`) | `units:not_metre`, `units:no_length_unit` |
| scene extent within 5x of the parcel extent (catches mm/unit errors) | `scale:scale_implausible` |

## Model structure

- One `IfcSite` aggregated under the project (`IfcRelAggregates`);
  every building aggregated under the site.
- One `IfcBuilding` per required program building (e.g. DH1, SUB1 ...).
- Each building needs a Body `IfcShapeRepresentation`
  (`'Body','SweptSolid'`) containing an `IfcExtrudedAreaSolid`:
  footprint polygon as an `IfcArbitraryClosedProfileDef` over an
  `IfcPolyline` (coordinates in metres, world/site coordinates —
  placements are honored, identity placement is simplest), extruded
  along +Z. The grader accepts any representation it can tessellate,
  but the projected footprint must be ONE simple polygon.

## Per-building gates (verdict EXTRACTION_FAILED)

| rule | failure code |
|---|---|
| tessellatable Body representation | `<name>:no_body` |
| solid volume > 0 | `<name>:zero_volume` |
| projected footprint is one simple polygon | `<name>:multi_polygon` |
| footprint has no holes | `<name>:holes` |
| at least one IfcBuilding in the file | `file:no_buildings` |

## Height convention (above-grade rule)

Extracted building height = **max Z of the solid**. Normal buildings:
extrude from z=0 up (top = your intended height). Ground works with
required height 0 (e.g. stormwater retention): extrude BELOW grade
(e.g. z in [-0.3, 0]) so max Z = 0.

## Identity pset (per building): `DCD_Layout`

Attach via `IfcRelDefinesByProperties` -> `IfcPropertySet` named
`DCD_Layout` with `IfcPropertySingleValue`s:
  - `LayoutId`   (IfcText)    e.g. "DH1"  — the id used by the graph
  - `LayoutType` (IfcText)    e.g. "data_hall" — a program type
  - `Phase`      (IfcInteger) phase number (1 if unphased)
The building's `Name` attribute should equal LayoutId (fallback source).

## Networks pset (on the IfcSite): `DCD_Networks`

Roads / MV routing / graph are NOT modeled as IFC entities in v1.0.
Serialize them as ONE property `json` (IfcText) on a pset named
`DCD_Networks` on the IfcSite: a JSON string of the form
`{"networks": [...], "graph": {...}}` following exactly the
`output_schema.networks` / `output_schema.graph` contract in
agent_view.json (same schema as the 2D benchmark; JSON quotes must be
escaped per STEP string rules — apostrophes doubled).

## v1.1 additions: storeys, GFA, semantic gate

- **Storeys are real entities.** Every building of a use with a required
  GROSS floor area (see the program and brief Addendum A) must contain one
  `IfcBuildingStorey` per storey, aggregated under the building
  (`IfcRelAggregates`), with `Elevation` values inside the solid's z-range
  (ground storey at 0). Storey count is read from these entities — never
  from attributes. GFA = measured footprint area x storey count.
- **`DCD_Layout` gains `GrossFloorAreaM2` (IfcReal)** for storeyed uses;
  it must match measured footprint x storeys within 1%.
- **Semantic gate (verdict SEMANTICS_INVALID):** missing storeys on a
  storeyed use, storey elevations outside the solid, duplicate elevations,
  missing pset keys, GrossFloorAreaM2 missing/mismatched, or any
  BoundingBox representation. The oracle reports only `semantics:failed`
  — diagnosing which rule you broke is part of the task.
- **Coarse gate codes:** file/extraction failures report the failing item
  only (e.g. `DH1:invalid`, `units:invalid`) — not the failure category.

## Grading after extraction

Identical to the 2D benchmark: schema -> geometry -> constraint bundle
-> objective (`1.0*mv_cable_length + 0.3*road_length`, computed from
your DCD_Networks polylines; building-derived checks from your solids).
