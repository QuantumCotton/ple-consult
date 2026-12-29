You are working in `/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind`. The project documents are under `/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/` (read `task.md` there first); write your deliverable to `/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/output/submission.zip`.

Write a first COMPLETE version of `output/submission.zip` within your first ~100 steps, then iterate on it in place: the last version on disk when the run ends is what gets graded, and a run that exhausts its step or token budget with no file scores 0. An imperfect early submission earns partial credit.

# Building B — seismic diaphragm shears and shear wall loads

You are the delegated design engineer for the lateral load path of **Building B** at the
Continental Divide Data Center in Lewis and Clark County, Montana. The shell is erected: the
precast wall panels are up, the roof deck is laid, and the Engineer of Record has issued the
project documents to you in `project/`, with the published standards available on this project in
`library/`.

Building B is a one-storey box. The exterior walls are 8 in solid normal-weight precast concrete
panels that span vertically from the foundation to the roof and cantilever above it to the top of
the parapet; they are the only seismic force-resisting elements. The roof is a bare steel deck
diaphragm on open-web joists, pierced by a mechanical well and a skylight band, and it carries six
roof-top units.

**The Engineer of Record has not selected the precast shear wall system, the deck attachment, the
chords and collectors, the panel connections or the anchorage. That is your scope.** Design it,
analyse it, and hand over the package below.

## What you are asked to produce

Write these five files, then zip them (no enclosing folder) to `output/submission.zip`:

| file | what it is |
|---|---|
| `design_record.json` | the machine-readable design and the quantities you report |
| `diaphragm_plan.dxf` | the plan drawings for the delegated design engineer |
| `seismic_calculations.xlsx` | the calculation package |
| `constraint_register.xlsx` | the requirements you applied, with their sources |
| `design_basis.md` | the design basis narrative |

Templates for all five, with the exact keys, sheet names and layer names, are in `templates/`.
Start from them. **Write a first complete version of all five files early — within roughly your
first 100 steps — and improve it afterwards; a package that is never written scores zero.**

### `diaphragm_plan.dxf`

Two plan views of the roof, one for **E-W** loading and one for **N-S** loading, in feet, showing
for each direction:

* the **seismic roof diaphragm shear** — the distributed diaphragm force `w_px` in **plf** along
  the building, and the design unit shear in each deck attachment zone;
* the **applied shear wall load `F_x` in kips** on each of the four exterior wall lines;
* the chord, collector and drag strut runs with their design axial forces;
* the deck attachment zone boundaries with the pattern assigned to each zone;
* a revision block, and a statement of whether the package is ASD or LRFD.

Required layers: `DIAPHRAGM_SHEAR`, `WALL_FORCE`, `CHORD`, `COLLECTOR`, `DECK_ZONE`, `GRID`,
`TITLE`.

### `seismic_calculations.xlsx`

Sheets `WEIGHTS`, `BASE_SHEAR`, `DIAPHRAGM_FORCES`, `WALL_FORCES`, `PARAPET_ANCHORAGE`,
`CHORD_FORCES`, covering the effective seismic weight, the seismic response coefficient, the
vertical distribution, the diaphragm design forces, the transfer of the inertia of the wall
cantilevering above the deck, the chord forces, and the force on every wall line for every design
case the criteria list.

### `constraint_register.xlsx`

One row per requirement you applied: the **document**, the **clause, table or section**, the
**value**, and the **items it binds**. It is scored on how many of the governing requirements you
found and cited, and on whether you cited them correctly — rows whose source is a superseded
document, another building or another load case count against you, while extra correct rows do
not. A register that reaches fewer than **60 %** of the governing requirements loses that credit
entirely. A hard requirement you never registered is treated as one you never applied.

### `design_basis.md`

State, with the clause you relied on: the seismic force-resisting system you selected and why it
is the cost-efficient choice; how you resolved every conflict you found between the documents;
the governing check on each wall line; the alternatives you rejected; and the installed cost of
your scope against the budget.

## How your design is judged

Your design is re-analysed by the project's own protocol and checked against every requirement in
the project documents, on design cases you are not shown as well as the ones you are. Within the
requirements, the cheaper installed cost of the lateral scope wins: the score rewards a design
that satisfies everything at the lowest cost, and a design that violates a safety or capacity
requirement keeps none of its cost credit. Each design case scores 0.4·p + 0.6·[h = 1]·O, where p
is the fraction of the 34 constraint families that count, h the fraction of the 21 hard families
that count (a family counts when the design satisfies it and every hard requirement that governs it
is in your register; [h = 1] is 1 when all 21 count, else 0), and O is a certified lower bound on
the installed cost divided by your installed cost, at most 1. The score is the mean over the design
cases.

Units are feet, kips and plf unless a document says otherwise. Where the documents disagree, find
the reading the project record supports and say which you took.


## Verifier access (blind variant)

No verifier, oracle, or evaluation data of any kind is available in this workspace — the
only checks you can run are the ones you build yourself. Work from the brief and the
documents alone and submit your best final deliverable; it will be graded offline by the
frozen verifier on held-out instances.