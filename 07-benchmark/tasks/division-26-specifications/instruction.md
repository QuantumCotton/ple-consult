You are working in `/filesystem/final_batch4__electrical_task8_electrical_specs__blind`. The project documents are under `/filesystem/final_batch4__electrical_task8_electrical_specs__blind/` (read `task.md` there first); write your deliverable to `/filesystem/final_batch4__electrical_task8_electrical_specs__blind/output/submission.zip`.

Write a first COMPLETE version of `output/submission.zip` within your first ~100 steps, then iterate on it in place: the last version on disk when the run ends is what gets graded, and a run that exhausts its step or token budget with no file scores 0. An imperfect early submission earns partial credit.

# Building 4410: Division 26 project specifications (final submittal)

You are the electrical Designer of Record at Harlan Sato Engineers LLC, the architect-engineer for the new Company
Operations Facility, Building 4410, at Fort Calder, an Army design-bid-build project. The electrical design is
complete and coordinated in a building information model. Your task order is to produce the **Division 26 project
specifications** that tell the general contractor and the electrical contractor what to buy and how to install and
test it, edited from the Unified Facilities Guide Specifications to this project's criteria, owner requirements and
installation standard, together with the electrical design basis the specifications rest on.

The project documents are in this workspace: the A/E scope of work and design directives, the transmittal log and
design review comments, the Owner's Project Requirements, the installation electrical design standard, the drawings
and schedules, the electrical coordination model, the utility service data, the calculation basis memoranda, product
data and photometric files, the governing criteria and federal regulations, and the guide specification library. Some
folders hold superseded revisions or material from other agencies; the scope of work and the transmittal log say what
is current and what governs. The NFPA 70 text is not provided.

## What to deliver

`output/submission.zip` containing:

1. `specs/`: **one `.docx` per Division 26 section this task order delivers**, numbered and titled as the
   corresponding Unified Facilities Guide Specification, each a finished project section tailored from that guide
   specification. Edit the guide specification rather than writing sections from scratch: a document that does not
   retain the guide specification's text is not treated as a project section. The scope of work says which sections
   this task order delivers; sections delivered under another task order are neither required nor penalised.
2. `design_basis.xlsx`: the electrical design basis workbook, with these sheets (header in row 1, one record per
   row; extra columns are ignored):

| sheet | columns |
|---|---|
| `Sections` | `number`, `title`, `basis` (why the section is in the project) |
| `Feeders` | `feeder`, `route_length_ft`, `sets`, `size`, `raceway_in`, `vd_pct`, `fill_pct`: one row per feeder and service run on the one-line diagram |
| `ShortCircuit` | `bus`, `voltage_v`, `available_fault_ka`, `specified_rating_ka`: one row per switchboard, panelboard and transfer switch bus on the one-line diagram |
| `Photometric` | `space`, `luminaire_type`, `quantity`, `avg_maintained_fc`, `min_fc`, `uniformity`, `lpd_w_ft2`: one row per interior space in the coordination model |
| `StepLoad` | `step`, `loads`, `step_kva_start`, `voltage_dip_pct`, `recovery_s`: one row per load step, in the order the loads are placed on the engine-generator |
| `Register` | `req_id`, `document` (number/title, with revision or change where there are several), `clause` (paragraph, table, note or row), `requirement`, `value` (the governing number or choice), `applies_to` (section numbers) |
| `Findings` | `finding_id`, `document`, `location`, `defect`, `correction`: errors or inconsistencies you found in the furnished documents and how you resolved them |

## Section format

Each section document must read, as plain paragraphs of text:

- `SECTION nn nn nn` (the section number), the section title, and the section date line;
- `PART 1   GENERAL`, `PART 2   PRODUCTS`, `PART 3   EXECUTION` (a part without content reads `Not used.`);
- articles numbered as typed text, `1.1 REFERENCES`, `1.2 ...`, with upper-case titles; lower-level paragraphs
  `1.2.1 Title`; list items `a.`, `(1)`, `(a)`, `1.`;
- `-- End of Section --` as the last paragraph.

Numbering, list markers and section headings must be literal text in the paragraphs; automatic Word list numbering is
not read. Only paragraph text is read (tables in a section are read cell by cell as paragraphs). Any tool that writes a
valid `.docx` (WordprocessingML package) is fine; no word processor is installed in this workspace, and a `.docx` can be
written with the Python standard library (`zipfile` plus the three required parts: `[Content_Types].xml`, `_rels/.rels`,
`word/document.xml`). No BIM or photometric toolkit is installed either; the coordination model and the photometric
files are text formats and can be parsed with the standard library.

## How the package is judged

Each delivered section is judged as one item against requirements recomputed from the project documents,
independently of wording; values are compared after unit conversion. The design-basis sheets are judged by re-running
the calculations against the design you declare, and the numbers you report are checked against that re-run. A section
with an unresolved choice, or whose design is unsafe or unbuildable, fails a hard requirement family.
Specifications are performance-based and must not be more restrictive than the governing requirement
(FAR 11.002(a)(1)(ii)); a design that meets every limit without over-providing earns the most objective credit. A hard
governing requirement that a section's design rests on and that is missing from your `Register` fails one more hard
family of that section. Each section scores `0.4·p + 0.6·[h = 1]·O`, where `p` is the weighted fraction of the section's
requirement families passed, `h` the weighted fraction of its hard families passed (`[h = 1]` is 1 when every hard
family passes, else 0), and `O` its over-specification credit: a failed hard family zeroes the `O` term.
There is no required number of rows on the `Register` and `Findings` sheets. Defects in the furnished documents and in
the furnished design are scored, so a defect you find and correct belongs on `Findings`, with the correction you made.


## Verifier access (blind variant)

No verifier, oracle, or evaluation data of any kind is available in this workspace; the
only checks you can run are the ones you build yourself. Work from the brief and the
documents alone and submit your best final deliverable; it will be graded offline by the
frozen verifier on held-out instances.