You are working in `/filesystem/dc_structural__eor_revision__blind`. Read the task materials there first. Write the final deliverable to `/filesystem/dc_structural__eor_revision__blind/output/submission.zip`.

Create a complete submission early, then improve it in place. The last file on disk is graded.

You are working in `/filesystem/dc_structural__eor_revision__blind`. The project documents are under `/filesystem/dc_structural__eor_revision__blind/` (read `task.md` there first); write your deliverable to `/filesystem/dc_structural__eor_revision__blind/output/submission.zip`.

Write a first COMPLETE version of `output/submission.zip` within your first ~100 steps, then iterate on it in place: the last version on disk when the run ends is what gets graded, and a run that exhausts its step or token budget with no file scores 0. An imperfect early submission earns partial credit.

# Issue the EOR review corrections: Fleet Data Center Increment 2, work order 74213

## Situation

You are the Designer of Record's document controller for work order 74213 at Naval Support
Activity Ventura Bay. Two bid packages are in the pre-award phase and an Engineer-of-Record design
review has just closed on both:

* **BP-2: Central Utility Plant and Site Utilities**, already advertised;
* **BP-3: Data Hall 210 Shell and Interiors**, certified and scheduled to advertise.

The reviewers marked up the drawing sheets and entered their comments in the review record. Your
job is to turn those markups into an issued revision of the drawing package: decide what each
comment does, work out everything each accepted change drags in, regenerate the sheet index,
write the revision-block content, package the re-issued sheets for delivery, and hand the
Contracting Officer the change documentation, at the lowest cost to the Government that the
governing criteria permit.

The project documents are under `project/`: the drawing sheets (`drawings/`: the current issue of
each package, plus earlier submittal prints and record prints from an earlier contract), the review
record (`review/`: the exported markup logs, the review checklists and the reviewer roster), the
governing standards and regulations (`standards/`), the contract documents (`contract/`), the
sheet-index database exports (`index/`), correspondence and rate schedules (`correspondence/`) and
the deliverable schemas (`templates/`). Several documents are reference material only or belong to
another scope; deciding which of them govern is part of the job. Parameters are found in the
documents and are never restated here.

The markups are real annotation objects on the sheets, carrying their author, timestamp, colour and
note. The callout bubbles are drawn on the sheets; nothing in the corpus tabulates them. The review
record carries the submitted parts of each comment only; the evaluation, the response and the
closure are yours to produce.

## Concerns the package must address

**Which markups can drive a change.** Not every markup can. Work out, from the corpus, on what
grounds a markup is unable to direct a design change, and apply those grounds; nothing is tagged.
A markup that cannot direct a change still has to be closed and recorded, with the ground stated.

**What each surviving comment does.** Comments that are directive under the review policy must be
incorporated. Comments that are not directive may be answered with a documented non-concurrence;
that is an engineering and cost judgement, not a formality, and non-concurrence is not free.

**What an accepted change drags in.** A change to a view forces the re-issue of every sheet that
references it, and that sweep is transitive and crosses disciplines. The reference graph is not
given: it is on the sheets.

**The issue state.** For each package decide whether the corrections are incorporated in the design
before the solicitation is advertised or issued as a change to the solicitation afterwards. One
package has only one lawful answer; the other genuinely has two, and they carry different graphics,
different numbering, different documentation and different schedule consequences. Read the dates out
of the contract documents and the applicable window out of the review regulation. The regulation
gives more than one duration; which one binds follows from the issue state you choose. Say which
window you applied and why. Where the BP-3 scheduled advertisement date conflicts between the earlier
schedule export and the later dated Contracting Officer memorandum, the memorandum controls.

**Identification and graphics.** Revision marks, the Revision (Issue) block, sheet identification,
added-sheet designators, the callout-to-sheet-type coupling, the index ordering and the layers that
carry the revision graphics all follow the shipped standards. Two shipped documents appear to
disagree about the revision-graphics layers; the same corpus fixes the order of precedence that
settles it. Do not assume generic drafting practice: where a shipped standard departs from it, the
shipped standard governs, and where two releases of the same standard are in the folder, only one
of them is current.

**Title blocks.** Read the title blocks of the sheets you are re-issuing against the criteria for
signing and sealing and report every sheet that does not comply, with the nature of the defect.

**Packaging and schedule.** The delivered PDFs are capped, discipline sets may not be broken up,
production has a published throughput and each delivered file and each non-concurrence costs
calendar days. Extending the solicitation period costs money and the cost escalates.

## Objective

Minimise the total cost to the Government of issuing the corrections, per the rates published in
the project correspondence: the per-file setup, the per-sheet re-issue charge and the charge on the
extent of markup actually incorporated on each sheet, the added-sheet charge, the revision-mark and
overflow charges where they apply, the non-concurrence charge, and the solicitation-period
extension. Your plan is scored against a certified relaxation bound on the same problem, so the
bound is not attainable; a competent plan scores close to it.

If production moves the controlling advertisement or bid-opening deadline by `D` calendar days,
the extension charge is exactly `2,600 × D + 140 × D²` USD, with `D = max(0, finish − deadline)`.

**Licensing rule (hard):** do not reproduce the text of any shipped standard or regulation in your
narrative deliverables. Cite the document, the clause and the value, and say what the clause
requires in your own words. The check fails on a verbatim run of **16 or more consecutive words**
taken from a shipped standard's provision text; a word is a run of two or more letters, so numbers,
single letters and punctuation are not counted. Clause and paragraph headings, figure and table
captions and document titles are **not** provision text and are never counted (you may name a
clause by its heading), and neither are the few sentences the design basis is expressly required to
state. **Citation rule (hard):** every clause number you cite must be one the shipped documents
actually contain. The check looks only at numbers presented as **authority**: a number introduced
by a section sign, by a clause word (section, clause, paragraph, table, figure, appendix, chapter,
article, item) or by a document's name. Ordinary numbers in your prose (sizes, areas, costs,
percentages, day counts, sheet counts) are never read as clause numbers.

## Deliverable

A single file `output/submission.zip` (at most 25 MB and 200 files) containing exactly these seven
files, at the top level, covering **both** packages:

1. `disposition_register.csv`: one row per EOR review comment, columns per
   `templates/disposition_register.schema.json`.
2. `sheet_index.csv`: the regenerated index of each package in the order the governing standard
   sets, columns per `templates/sheet_index.schema.json`.
3. `revision_log.csv`: the Revision (Issue) block content for every sheet in the issue, columns
   per `templates/revision_log.schema.json`. Where a package's issue state means no revision entry
   is made, say so in the row rather than omitting the sheet.
4. `issue_plan.csv`: the delivered bundling, columns per `templates/issue_plan.schema.json`.
5. `continuation_sheet.md`: the change documentation for the Contracting Officer, in the format
   the criteria document's sample lays down, including the drawing-list document it names. A
   package whose corrections are not issued as a change to a solicitation gets a short statement
   saying so instead.
6. `constraint_register.xlsx`: the register of every requirement you applied
   (`templates/constraint_register_template.xlsx` columns): the real document, the clause, the
   value and the items it binds. **The register is scored**: a family whose governing clause you
   did not register earns no credit even if your answer is right. Rows that should not have been
   filed (a superseded release, a cancelled document, another agency's or another discipline's
   document, or a clause the cited document does not contain) reduce the register's precision;
   extra *correct* rows are neutral. **The first 400 rows are scanned, and the precision floor is
   0.60**: below that floor the constraint term is scaled down proportionally.
7. `design_basis.md`: the design basis. It must embed exactly one fenced ```json block:

```
{"packages": {"BP-2": {"issue_state": "AMENDMENT" | "PRE_ADVERTISEMENT_REISSUE",
                       "change_number": "<as the criteria document forms it, or \"\">",
                       "overflow_option": 1 | 2 | "NONE",
                       "revision_layers": ["<layer>", ...],
                       "n_bundles": N, "production_days": N, "delay_days": N,
                       "backcheck_window_days": N,
                       "ledger": {"bundles_usd": N, "sheets_usd": N, "added_sheets_usd": N,
                                  "revision_marks_usd": N, "overflow_option_usd": N,
                                  "non_concurrence_usd": N, "delay_usd": N, "total_usd": N},
                       "title_block_defects": [{"sheet": "<id>", "defect": "CHK_EQUALS_DES" |
                                                "CHK_EQUALS_DRW" | "SEAL_DISCIPLINE_MISMATCH"}]},
              "BP-3": { ... same shape ... }},
 "governing_standards": ["<title and release/edition>", ...],
 "rejected_standards": ["<title and release/edition> - <why it does not govern>", ...],
 "rate_parameters": {"production_start": "YYYY-MM-DD", "sheets_per_day": N, "days_per_bundle": N},
 "void_markups": [{"comment_id": "<id>", "reason": "<the ground, in your own words>"}]}
```

followed by a narrative that (a) resolves the revision-graphics layer conflict between the two
shipped standards, naming the clause that fixes the order of precedence and the layers actually
used; (b) decides BP-3's issue state from the advertisement and bid-opening dates and the review
regulation's window, stating the number of calendar days in the window applied and why that window
rather than the other; and (c) explains the Revision (Issue) block overflow decision for BP-2:
the row capacity, which option was taken, that the option is applied set-wide rather than sheet by
sheet, and the cost reason the other option was rejected. These three statements are judged against
quoted evidence: a claim with nothing quotable behind it scores nothing.

## Grading

Graded items are the EOR review comments of both bid packages. Each package is assessed in the
issue state you declare for it, against its own recomputed plan cost. Requirement families are
tagged HARD or SOFT. The HARD families cover the principal decisions on each comment, the
package-level requirements of the governing documents, the licensing and citation rules, and the
design basis's listing of every markup that cannot direct a change, with its ground. The SOFT
families cover the remaining documentation and presentation requirements, two further design-basis
program items and the three judged narrative items. A family earns credit only if it is both
satisfied and registered in your constraint register. There are 30 families, 17 of them HARD.
Per comment the score is 0.4 × p + 0.6 × [h = 1] × O′, where p is the fraction of the 30 families
satisfied-and-registered (scaled down below the precision floor as stated above), h the fraction
of the 17 HARD families satisfied-and-registered ([h = 1] is 1 when all 17 are, else 0), O the
objective credit (certified relaxation bound / your plan's recomputed cost, at most 1), and
O′ = clip((O − O_naive) / (1 − O_naive), 0, 1), where O_naive is the credit of a naive baseline plan
for the comment's package. A HARD miss removes the objective credit from the row. A missing or
unparseable row scores 0. The task score is
the mean over the graded comments.

Your plan's cost is recomputed by the grader from what your submission actually contains, at the
published rates; understating a line in the ledger does not make a plan cheaper, it fails the
ledger family.

**Every threshold the grader applies, in full; nothing else is hidden.** The register precision
floor is 0.60 and only the first 400 register rows are scanned. `output/submission.zip` is at most
25 MB, 200 files and 100 MB uncompressed. The licensing check's verbatim run is 16 words, as above.
A documented non-concurrence needs a written resolution of at least six words, and a void markup a
stated ground of at least four. Each line of the cost ledger must recompute to within the greater
of 0.5 % and $1. Everything else the grader checks is a value or a rule that lives in the shipped
documents.


## Verifier access (blind variant)

No verifier, oracle, or evaluation data of any kind is available in this workspace; the
only checks you can run are the ones you build yourself. Work from the brief and the
documents alone and submit your best final deliverable; it will be graded offline by the
frozen verifier.
