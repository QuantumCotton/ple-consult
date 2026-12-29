# The wire was right about some things the model lost

The useful test is to read the exported file without its author's explanations. On the seven original sheets, the counts and the row identities tell two different stories. The following findings are for the operators only. Do not put these facts or files into a production prompt.

## 1 · Separate the four different measurements

| Evidence | What it establishes | What it cannot establish |
| --- | --- | --- |
| November A-101 proof, independently replayed | 143 of 149 detected dividers were within two pixels of a generated divider, rounded to 96.0%. A and B had zero mean error and full detected coverage. D had zero mean error in the forward direction but only 29 of 31 detected dividers matched in reverse. C and E had forward means of 5.05 and 5.98 pixels. | Identity, missing detections, Y placement or millimetre precision. Some dividers were snapped to the same detections later used for checking. |
| Two complementary checkerboards | Every pixel in each source can be shown once across the two views. The archived phase note gives 97.7 / 99.9 / 98.5 / 99.0 for one later plan comparison. | A guarantee that every line is present. The stage 17 routine measured wire pixels near retained ink after a 5 × 5 dilation. A tiny correct subset can get 100% in that direction. |
| November 19 archived evaluator output | The stored report really says 1.0, zero clashes and zero violations. Its README records a local, untimed run. | Independent performance. The later recovery notes explicitly disqualify both historical perfect results because prior reference information reached the process. Preserve them separately. |
| December build B grade receipt | 0.0, ERR_CLASH. Schema passed. Fifteen service-row checks were 1.000 and three were 0.978. All 22 cooling units in that model were reached. | Whether the model placed the right objects at the right coordinates. An internally consistent mirrored background can pass many relative checks. |

The old proof uses the detected divider list as its denominator. The two-pixel band at about 76 mm per pixel is roughly 152 mm. It is a correspondence tolerance, never a dimensional acceptance limit. The correction is to hold out a separately printed dimension and named objects that were never used to fit the transformation.

## 2 · Where the coordinates separated

The November scene records inside walls at x = 463 to 818 and y = 194 to 469. That is 355 × 275 px. The room dimensions give about 76.056 and 76.364 mm per pixel. The earlier line table used the sheet crop at y = 74 to 514, or 440 px. The DXF writer consumes its old factor of 47.727 mm per pixel and flips around the full page. That factor applied to the **actual wall span** yields 13,124.9 mm. The DXF's own WALL rectangle still measures about 21,000 mm because its walls are also at the outdated bounds. Its first ROW edge pair is 477.3 mm apart. The saved scene has a 16 px row band. Those exports are different revisions. A long chain of correct notes cannot reconcile them.

The saved December script has a separate reversal. A-101 note 3 establishes the southwest tile origin and northward numbering. A-601 identifies the tile containing each first cabinet's southwest corner. For this grid check, use 600 mm tiles and a 1,200 mm cabinet depth. Centre Y is (tile row − 1) × 600 + 600 mm. The row front can face either way. It does not change the address of the footprint's southwest corner.

| Label | First tile | Scheduled racks | Expected centre Y, mm | Reloaded IFC Y, mm |
| --- | --- | ---: | ---: | ---: |
| A | D05 | 22 | 3,000 | 16,800 |
| B | D10 | 23 | 6,000 | 13,800 |
| C | D14 | 18 | 8,400 | 11,400 |
| D | D19 | 23 | 11,400 | 8,400 |
| E | D23 | 22 | 13,800 | 6,000 |
| F | D28 | 20 | 16,800 | 3,000 |

Every pair sums to 19,800 mm. That pattern is consistent with reversing the labeled row sequence. It does not identify which particular model call caused it. The original A-101 wire placed A at the bottom, as drawn. The later IFC puts A at the top. Do not mirror the whole project. The column grid, perimeter equipment and other sheets have distinct evidence.

## 3 · Findings the zero did not explain

| Check | Evidence in the package | Consequence |
| --- | --- | --- |
| Cabinet mix | A-601 calls for 119 C1 at 600 mm and nine N1 at 800 mm. The run's reconciliation acknowledged the 800 mm type but assigned it a 600 mm bay. The IFC has 128 × 600 mm. | A cumulative 1,800 mm of installed width is missing across six rows. Describing that as one continuous offset would be misleading. Rebuild interval chains including spares, omissions, cooling and cross-aisle gaps. Validate both ends. |
| Doors | A-602 lists four per contained aisle, 60 × 2,055.5 mm. The IFC contains four total, each 2,555.5 mm high. | Recheck count per system and distinguish door height from unrelated elevations. |
| Slab | A-602 specifies the top at −900 mm. The model starts a 200 mm slab there, so its top is −700 mm. | Use an explicit top, bottom or centre tag on every elevation. |
| Entries | M-101 and E-101 depict entries on the west boundary with a 9,900 mm northing from the south wall. The run's note mentions a different entry and the emitted runs start inside. | Register each entry separately. A proximity test on the rows cannot establish connection at the wall. The local zero-distance entry screen is deliberately conservative. |
| Pipe tee joints | Reloaded main face = 991.15 mm. Seven branches start at 991.00 mm. Return branches have a 0.05 mm gap instead. | Derive both faces from a shared interface parameter at full precision. Make the connection explicit. Do not introduce an arbitrary gap. |
| Water network | The grade records two groups of 14 segments. Our strict face check found nine components. A 0.1 mm diagnostic contact allowance merges the return-side gaps and produces 14 + 14. | Check entry and endpoints by system and distinguish numerical tolerances from physical connectivity. The task calls for a connected service while M-101 explicitly calls for supply and return. Resolve the abstract representation with actual system equipment and documented endpoints. Do not short-circuit supply to return merely to join a graph. |
| Clear height | The report lists 16 in-aisle heads. The export uses building proxies for heads and roofs for interior panels. A-301 and A-602 show why the panels and lower heads belong together. | Verify IFC semantics, bounding area, actual elevation and protection relationships after serialization. Check whether a rule had any eligible objects. Zero checks performed is unknown. |
| Access | The receipt groups two stack problems. Our all-pairs box screen finds 14 candidate pairs at 10.0 or 99.7 mm. | These are different counting conventions. Reallocate lanes before placing branches. The 300 mm stack screen is a private diagnostic from the supplied report. Do not assume it is a universal clearance. |

The geometry read-back examined 314 IFC elements. The pinned run used IfcOpenShell 0.8.4.post1, NumPy 1.26.4 and pytest 9.1.1. The author's executable also ran under 0.8.4. EXPRESS validation produced zero messages in the pinned run. Read-back of a valid IFC is essential because type validity alone misses all three schedule and orientation errors above.

## 4 · The optimization arithmetic

The team's analysis compared 301.314 m of chilled water against 260.602 m, which is the logged reference for **all services together**. The candidate total is 555.228 m. At fixed geometry the length multiplier under the printed formula would be approximately 0.46936 before compliance. That ratio is an arithmetic diagnostic, not a competition score. Even deleting every water run would leave 253.914 m in the other two systems, only 6.688 m short of the logged all-service reference. All three topologies need attention.

Optimize only after the background, system representation and access checks are correct. Generate alternative connected trunks and branches from source-derived entries and corridors. Merge collinear runs, remove cycles only when the service permits it, and evaluate combined length after rechecking feasibility. The solver must never be given a reference objective, hidden tolerance or reference-specific type signature.

## 5 · The control failure

The December local runner stores the entire message array, appends the next role into it, and checks a completion phrase and the existence of any nonempty output before handling handoff. Another prompt explicitly discourages further checking. Even a starter file can satisfy that existence check. A text import guard cannot verify a built model. The older private WebSocket server also carries the conversation forward when switching prompts.

The status note reports 480 calls, zero handoffs and no independent verifier. The saved run ledger confirms restarts and a completion declaration, followed by the missing-module failure. The full 708-message checkpoint and all 143 proof images are absent from these repositories. The exact call count, token estimate and first divergent message remain unverified. The evidence establishes a reproducible control weakness and a mismatch between outputs. It does not establish that exceeding a specific context length caused the errors.

## Evidence map

- [Phase-one history](https://github.com/QuantumCotton/exam400k/blob/4f29b2624d86d592916235afc0fdc56ce6190cce/handoff/PHASE-1-IMAGE-TO-PLAN.md) · [Original wire exporter](https://github.com/QuantumCotton/exam400k/blob/4f29b2624d86d592916235afc0fdc56ce6190cce/avsc/v2_stage11_fullwire.py) · [Proof code](https://github.com/QuantumCotton/exam400k/blob/4f29b2624d86d592916235afc0fdc56ce6190cce/avsc/v2_stage12_proof.py) · [Quadrant calculation](https://github.com/QuantumCotton/exam400k/blob/4f29b2624d86d592916235afc0fdc56ce6190cce/avsc/v2_stage17_sixstep01.py)
- [Archived result](https://github.com/QuantumCotton/exam400k/blob/4f29b2624d86d592916235afc0fdc56ce6190cce/GOLD-RUN-1.0/official-score.json) · [Later provenance warning](https://github.com/QuantumCotton/ple-consult/blob/15bb39505a1fa6a04a0ce3d8505f01c2ac48af87/01-where-we-stand/PLE-MIND-WIPE-RESUME.md#L44-L46)
- [Issued drawing set and prompt](https://github.com/QuantumCotton/ple-consult/tree/15bb39505a1fa6a04a0ce3d8505f01c2ac48af87/07-benchmark/tasks/data-hall-mep-routing) · [Delivered script](https://github.com/QuantumCotton/ple-consult/blob/15bb39505a1fa6a04a0ce3d8505f01c2ac48af87/03-our-harness/deliverable-solution.py) · [Reconciliation](https://github.com/QuantumCotton/ple-consult/blob/15bb39505a1fa6a04a0ce3d8505f01c2ac48af87/03-our-harness/deliverable-reconciliation.json)
- [Grade receipt](https://github.com/QuantumCotton/ple-consult/blob/15bb39505a1fa6a04a0ce3d8505f01c2ac48af87/04-grades/v2-buildB-artifacts.json) · [Local runner](https://github.com/QuantumCotton/ple-consult/blob/15bb39505a1fa6a04a0ce3d8505f01c2ac48af87/03-our-harness/runner.py) · [Status](https://github.com/QuantumCotton/ple-consult/blob/15bb39505a1fa6a04a0ce3d8505f01c2ac48af87/01-where-we-stand/STATUS-2026-12-28.md)
