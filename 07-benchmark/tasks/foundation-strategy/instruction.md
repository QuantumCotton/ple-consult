You are working in `/filesystem/dc_structural__foundation_strategy__blind`. Read the task materials there first. Write the final deliverable to `/filesystem/dc_structural__foundation_strategy__blind/output/submission.zip`.

Create a complete submission early, then improve it in place. The last file on disk is graded.

You are working in `/filesystem/dc_structural__foundation_strategy__blind`. The project documents are under `/filesystem/dc_structural__foundation_strategy__blind/` (read `task.md` there first); write your deliverable to `/filesystem/dc_structural__foundation_strategy__blind/output/submission.zip`.

Write a first COMPLETE version of `output/submission.zip` within your first ~100 steps, then iterate on it in place: the last version on disk when the run ends is what gets graded, and a run that exhausts its step or token budget with no file scores 0. An imperfect early submission earns partial credit.

# Cattail Run Data Campus — Phase 1 foundation strategy: spread footings versus aggregate piers

## Situation

Ardent Vale Infrastructure LLC is building six single-storey building pads (`CR-P1` … `CR-P6`) on
the Cattail Run Data Campus in Loudoun County, Virginia. You are the structural engineer of record
for the Phase 1 foundation package. The data room is under `project/`:

* `criteria/` — the governing geotechnical, structural and concrete criteria and guide
  specifications, together with cancelled predecessor volumes you must recognise and set aside;
* `references/` — the analysis manuals the criteria point to for bearing capacity, settlement,
  lateral earth pressure and sliding, reinforced-concrete footing design, and ground modification,
  plus one manual written for a different class of structure;
* `geotech/` — the geotechnical data report, two boring logs per pad, the laboratory summary, a
  superseded addendum, an adjacent-parcel report, and, in `geotech/regional/`, real regional soil
  and climate data products;
* `structural/` — the base-reaction force vectors exported from the analytical model, the column
  grid, and the load-combination memorandum;
* `civil/` — the grading and groundwater record;
* `cost/` — the contractor bid schedule and the ground-improvement subcontractor's budget proposal;
* `owner/` — the basis of design (and its superseded revision), the authority-having-jurisdiction
  amendment letter, the RFI log, the BIM parameter standard and the schedule and register templates.

Every parameter is found in those documents. **None of them is restated here.**

Each pad carries one instrumented column line of six foundation units: five isolated column
footings and one continuous shear-wall footing. For every one of the thirty-six foundations you must
size the footing, set the reinforcement, assign the concrete, and decide whether it is carried on a
shallow spread footing alone or on a spread footing over rammed aggregate piers. All foundations on
a pad share one bearing elevation. Ground improvement is bought by the rig, not by the pad, and the
subcontractor's mobilisation and scheduling terms constrain how many pads one mobilised rig can
serve. The campus programme must be compliant at every foundation and **should cost as little as
possible** at the project unit prices.

The unit prices issued with the basis of design are project budget prices prepared for this
procurement. They are fictional for any other purpose; optimise against them as issued.

## Deliverable

A single file **`output/submission.zip`** containing exactly these six files at the archive root:

1. **`foundation_geometry.json`** — the Revit foundation geometry parameter file, in the shape and
   with the rules the owner's BIM parameter standard sets out. It is what the grader parses: every
   number in it is yours, derived from the documents.

2. **`ground_improvement_plan.json`** — the ground-improvement programme, in the shape the same BIM
   parameter standard sets out: the stress concentration ratio and pier diameter adopted, the rigs
   mobilised with the pads each one serves, the mobilisation cost, the verification-testing count
   per improved pad, and per improved pad the stiffness modulus used, the treatment depth and the
   total pier linear feet.

3. **`foundation_schedule.xlsx`** — the foundation schedule, on the owner's template, one row per
   foundation for all thirty-six, with the columns the template defines. It must agree with the
   parameter file.

4. **`foundation_feasibility_matrix.md`** — the foundation-type feasibility and optimisation matrix.
   For every pad (headed by its pad ID) and every foundation on it: the demand, the bearing check,
   the predicted settlement, the stability checks on the shear-wall footing, the constraint that
   governs, and the shallow-versus-improved decision with the cost of **both** alternatives that
   decided it.

5. **`constraint_register.xlsx`** — the register of every requirement you applied, on the owner's
   template, with the columns `req_id`, `document`, `clause`, `requirement`, `value`, `unit`,
   `kind`, `applies_to`, `resolution`. The register is scored. Register what you actually used, with
   the real document and the real clause, table or equation number. A requirement family whose
   governing clause you did not register earns no credit even if your numbers are right. Only the
   first **96 rows** are read for matching, so putting the substance first matters. Rows that cite a
   document which is not in the data room at all, and rows that cite a cancelled or superseded
   document as if it were live, reduce the register's credit; a row that cites a cancelled or
   superseded document and says in its `resolution` column that it was set aside is neutral, and so
   is any additional correct row. A register whose credit falls below 0.30 is treated as padding and
   registers nothing at all; below a credit of 0.60 the register score is scaled down in proportion.

6. **`design_basis.md`** — the design basis. It must **open with a fenced ` ```json ` block** of
   this shape, followed by the narrative:

   ```json
   {"frost": {"afi_100yr_F_days": 0, "afi_product_period": "...", "frost_depth_in": 0,
              "superseded_product_period": "...", "superseded_afi_100yr_F_days": 0},
    "pads": {"<PAD-ID>": {"governing_constraint": "...",
                          "foundation_decision": "SPREAD|IMPROVED_SPREAD",
                          "spread_only_cost_usd": 0, "improved_cost_usd": 0}},
    "campus": {"rigs_mobilised": 0, "mobilisation_cost_usd": 0, "total_cost_usd": 0,
               "pads_improved": ["..."]},
    "rejected_criteria": ["..."]}
   ```

   The narrative must state: the criteria that govern and the documents that were reviewed and set
   aside, with the reason; the bearing-capacity and settlement methods actually applied and the
   basis of the factor of safety used at each pad; the tolerable-movement criteria adopted and any
   competing criterion rejected; the ground-improvement design parameters with the authority for
   each; how every conflict between documents was resolved, with the governing value; and the
   reasoning behind the campus programme — which pads are improved, how many rigs are mobilised and
   why that number.

Keep the archive under 25 MB and 200 files.

## Grading

Pads are graded individually against the grader's own derivation from the same documents; a subset
of the pads is used for scoring. Requirement families are tagged HARD (bearing capacity and the
factor of safety, the groundwater correction, the bearing stratum, total and differential
settlement, minimum widths, frost protection, sliding, overturning and uplift of the shear-wall
footing, footing shear and reinforcement, the sulfate exposure condition and the concrete durability
limits, the aggregate-pier replacement ratio, stress ratio, stiffness modulus and treatment depth,
the mobilisation programme, and the prohibition on presumptive bearing values) or SOFT (schedule
completeness, parameter-file conformance, the verification-testing programme, and the design-basis
statements — four of which are judged by an LLM against verbatim quotes from `design_basis.md`).

### How your reported analysis values are reviewed

The grader re-derives the physics from **your own geometry** and checks that your design is safe.
Where it also compares a number you *reported*, the comparison is **one-sided and tolerant of
conservatism** — being more cautious than the grader's recomputation never costs you a family:

* a **capacity** you report may not be more permissive than the grader's recomputation by more than
  **6 %** (net allowable bearing pressure; sliding and uplift factors of safety, 20 %). Any bearing
  method at least as conservative as the general bearing-capacity equation of the governing
  foundations manual is accepted — including the least of three methods. There is **no lower bound**
  on a reported capacity;
* a **demand** you report may not fall below the grader's recomputation by more than **15 %**
  (applied net bearing pressure), **20 %** (settlement, eccentricity), **10 %** (top-of-pier
  stress). There is **no upper bound**;
* the recomputed **angular distortion between adjacent units** is graded against the criteria's own
  limit **exactly**. Both sides of that comparison are computed by the grader from your geometry
  with the settlement procedure the data room states, so no reporting band applies to it;
* required **flexural steel** is a lower bound with a **10 %** tolerance; the code minimum
  reinforcement ratios are exact;
* the recomputed **shear thickness** requirement is a lower bound evaluated with the most permissive
  strength-reduction factor in general use, so a footing designed by the shipped manual's own worked
  examples is thicker than required;
* the one-sided bands have a **sanity floor**: a reported net allowable bearing pressure may not
  fall below **half** the grader's recomputation (the least of three widely accepted methods is
  about 0.82 × of it, so the floor is more than three times clear of the most conservative method
  the criteria invite), and a reported settlement may not exceed the total-settlement limit you are
  designing to. Neither test costs a conservative solver anything;
* the **hard limits themselves are exact**: the total-settlement limit, the minimum footing widths,
  the minimum factors of safety, the exposure classes and the concrete limits, the
  replacement-ratio, top-of-pier-stress and treatment-depth bounds, and the owner's dimensioning
  grid and minimum footing thickness.

The governing constraint you name for a pad is accepted if it is a constraint that **selects** that
pad's design: either taking one 3-in step of plan width off any one foundation on the pad (with that
footing's shear thickness re-derived at the smaller width) would violate it, or your **own reported**
bearing, settlement or differential-settlement numbers put it at **80 %** or more of its limit
somewhere on the pad. Footing thickness and bearing elevation are dependent variables of this
problem - the thickness follows from shear and the elevation from frost - so `PUNCHING_SHEAR` is not
a pad-level governing constraint, and `FROST` is accepted only where the pad is founded at the frost
minimum and nothing else on it is near binding. All nine values remain legal per foundation in the
parameter file.

Per pad: a family earns credit only if it is **both** satisfied **and** registered. Let `p` be
the fraction of all 32 families satisfied-and-registered, multiplied by the register precision factor
described above, and `h` the fraction of the 22 HARD families satisfied-and-registered (not multiplied
by that factor). Let `O` be the programme credit = (a certified lower
bound on the cost of any compliant campus programme) / (the grader's repricing of **your** design
at the project unit prices), capped at 1.

The pad score is `0.4 p + 0.6 [h = 1] O'`, where `O' = clip((O - O_naive) / (1 - O_naive), 0, 1)` and
`O_naive` is the programme credit of a naive baseline programme. Thus a parseable pad earns programme
credit (none when the design cannot be repriced) only when all of its HARD families are
satisfied-and-registered (`h = 1`): an omitted citation or a physical
HARD violation forfeits the programme credit. A missing or
unparseable pad scores 0. The task score is the mean over the graded pads.

The lower bound comes from a relaxation of the campus problem, so the programme credit is strictly
below 1 for every attainable design; a cheaper compliant programme never scores worse than a more
expensive one, and the grader reprices your own decisions, so a programme that under-buys
mobilisations or misstates a quantity is repriced at what it actually costs. Reinforcement is priced
at the greater of the ratio you report and the ratio your design actually requires, so the tolerance
on the flexural steel cannot be spent on cost.


## Verifier access (blind variant)

No verifier, oracle, or evaluation data of any kind is available in this workspace — the
only checks you can run are the ones you build yourself. Work from the brief and the
documents alone and submit your best final deliverable; it will be graded offline by the
frozen verifier on held-out instances.
