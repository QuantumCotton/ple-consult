# Work order for Prometheus

**Chris wants the process to survive a fresh context.** Own the execution and bring him the evidence. Give each employee the current assignment, the immutable foundation, its named dependencies, the original sheets it needs, and a short list of tests. Never send a long transcript to the next employee.

This package has two separate purposes. Keep operator history, old models, diagnoses, grade receipts, QA and drawing demos in this private work area. Start a new candidate directory with the contents of `entry/` only. Production sees only the current task. The tested protocol helper and a candidate server are already included.

## First shift

1. Check eligibility, rules and the exact cutoff on Kaggle. The January 5 date is the team's stated target. The timeline text did not load in this review. The archived benchmark guide predates parts of the current rules.
2. On the Docker-capable Linux or WSL2 runner, verify the daemon, available disk, current kit revision, uv, permitted data access, the configured model route and judge. Avoid printing tokens or endpoint credentials. Validate before starting an expensive batch.
3. Run the offline tests below. Keep the test fixture server confined to localhost. Confirm the assembly seat was denied early completion, the first candidate was rejected and exactly one corrected write was made.
4. On a development workstation, reproduce the original failure with the private QA scripts. Quarantine the receipts. Teach the general checks from the project evidence. Never patch competition outputs by hand or show a model an old answer, grade target, hidden input, transcript or previous artifacts.
5. From a clean checkout, test one small calculation, one drawing job and one document job. Verify actual message format, image acceptance, code execution, judge availability and artifact capture. Treat these as infrastructure pilots. Measure elapsed time and usage before launching the rest.

### Operator commands

Use a dedicated Linux working directory. Set BUNDLE to the extracted folder and KIT to a current Google kit checkout. The existing checkout stays untouched. The commands stop at model validation when a proxy is missing. The tests use a local scripted model and require no model key.

```bash
set -euo pipefail
cd "$BUNDLE"
uv venv --python 3.12 "$BUNDLE/../plan-test-env"
. "$BUNDLE/../plan-test-env/bin/activate"
uv pip install -r entry/requirements.txt
bash qa/run.sh
candidate="$(realpath ..)/plan-entry"
bash qa/prepare.sh "$candidate"
cd "$KIT"
uv run python -m kit validate "$candidate"
docker version
uv run python -m kit check "$candidate" --env-file "$LOCAL_ENV"
```

Use a new target name for a second clean preparation. LOCAL_ENV points to a file outside the candidate. The required sponsored proxy settings are MODEL_PROXY_URL and MODEL_PROXY_KEY. The dataset and judge also need a working approved configuration. The first check may report missing artifacts before an evaluation. Resolve all infrastructure and smoke failures before paid runs. Never create a dummy artifacts folder.

Run only in an authorized development environment with a model budget in place. Use the kit's current command help to verify options. After the transport and smoke tests pass, the evaluation and review sequence is the following.

```bash
cd "$KIT"
uv run python eval/run.py "$candidate" --env-file "$LOCAL_ENV" --tasks "$PILOT_IDS"
uv run python eval/run.py "$candidate" --env-file "$LOCAL_ENV"
uv run python -m kit artifacts "$candidate"
git -C "$candidate" status --short
```

PILOT_IDS is a comma-separated subset from the dev manifest. Review for unintended files. Use the kit's artifact export, commit the matching harness and outputs locally once ready, and repeat the kit check at that commit. No push or competition submission has been authorized or performed here. Never use the audit folder to fill missing artifacts.

## Handoff contract

| Responsible seat | Inputs and work | Reject or return when |
| --- | --- | --- |
| Intake lead | Read the exact deliverables, paths, source list, revision priorities and rules. Break them into identifiers and scoped jobs. | A requirement, format, drawing page or responsible party is missing. |
| Drawing indexer | Use a whole-sheet vision pass to separate each view, detail, schedule, notes, legend, title and differently scaled inset. | A title block, page frame or dimension string is being used as a wall. |
| Word reader | Read overlapping image crops. Keep the word, bounding box, sheet identity, tile, confidence and source pixels. Read tables and notes again in a fresh context. | An uncertain digit, minus sign, unit, column or revision affects a decision. Zoom, record the conflict and resolve from evidence. |
| Wire operator | Extract only drawing regions. Keep the full raster, masked words, observed lines and explanatory features separate. Export per-region vector layers on demand. | A missing thin stroke, false border, lost symbol or unexplained residue changes an object. Reprocess that class of error. |
| Seam checker | Look at overlay, both half swaps, both checkerboards and residuals in identical crop coordinates. Check source coverage and wire precision separately per quadrant. | A detected feature is missing, the swap mirrors the picture, a quadrant is blank unexpectedly, or the wrong region is compared. |
| Foundation | Establish units, origin, north, floor datum, view transforms, dimensions, object IDs, sizes, facings, counts, clearances and allowed assumptions. Freeze a revision. | Two named controls, a noncentral point, schedule totals by subtype or an independently dimensioned span disagree. |
| Trade workers | Work separately from that revision. Read required sheets directly. Each owns its objects, methods, connection faces, exclusion zones and a check of its work. | A decision has no source, relies on another worker's private notes or moves another worker's objects. |
| Coordinator | Combine approved work. Resolve conflicts through a named owner. Generate standalone files, with no dependencies on a reader or a private workspace. | An interface changed, an expected file is missing, a starter is unchanged, a test exits unsuccessfully or the output cannot be reopened. |
| Independent checker | Open the staged deliverable, inspect the written geometry or documents, recompute critical results and answer each requirement. | Any failed, stale, missing or untested acceptance condition remains. Return the affected requirement, observation, source and owner. |
| Release controller | Bind the accepted packet revisions, file digests and final message to the review. Publish the inspected bytes and re-read them. | Any digest has changed. A completion phrase has no authority. |

A correction to a foundation invalidates every dependent trade. A correction to one trade invalidates its descendants while preserving independent siblings. Reset is automatic in the scheduler. The same declared model plays separate roles in fresh calls. The workers may still share reasoning biases, so deterministic checks must carry dimensional and arithmetic facts.

## Task 1 rework sequence for the development lead

Keep this section and the measurements in FINDINGS outside the submitted system.

1. Prove origin and orientation with named objects at opposite ends plus an off-axis landmark. A symmetric outline can match after mirroring. Use schedule addresses, panel tags and equipment IDs. Establish the floor datum once. Project the **reopened model** back onto each original view.
2. Generate the background from the current evidence. Resolve quantity by type, sequence, omitted bay, variable widths, physical facings, end controls, doors, column positions and slab top. Confirm each object by ID. Do not let one count overrule a printed dimension.
3. Hand off the same frozen background to the fire, mechanical, power and communications workers. Reserve exclusion envelopes before proposing routes. Include physical entry points, supplied height band, access space and terminals. A scheduler must be able to reject a segment whose space is already allocated.
4. Build a graph from real junctions and equipment ports. Use full-precision shared faces, explicit fittings and a documented service abstraction. Demonstrate entry reachability and consumer reach separately. Reconcile the connected-network instruction with the two-pipe schematic. Escalate an unsupported physical interpretation instead of bridging unlike ports.
5. After writing IFC, check schema, units, placement, properties and class semantics, then actual overlaps, access, exclusion zones, panel coverage, clear heights and reach. Count opportunities checked. Distinguish zero violations from a rule with zero applicable objects. Add explicit semantic checks where the generic box screen cannot decide.
6. Only then compare feasible alternatives on combined length. Keep an independently measured cost and reject a cheaper option if it violates any hard requirement. Run the official development evaluation externally on the clean candidate.

## Time and cost

The official wall clock is six hours per task. The software uses the smaller of that and the session limit. These are cumulative guardrails, not targets. Unused time is available to the next stage.

| By minute | Work due |
| ---: | --- |
| 36 | Source index, acceptance contract and responsibilities |
| 148 | Images, word packets, proof and registration status |
| 227 | Foundation and trade handoffs |
| 281 | Staged candidate plus mechanical read-back |
| 306 | First independent review |
| 337 | Second candidate and review |
| 346 | Last permitted build |
| Before 359 | Final review and publication reserve |

The starting cap is 300 gateway attempts and 1.8 million reported input plus output tokens per task. This is an adjustable development policy, not an organizer limit. A request can cross the token threshold before the next check. Each call gets one role, the current task, a compact contract, record IDs, a private memo of up to 2,000 characters and one recent observation. Use named records for long calculations. On sustained provider errors or missed evidence gates, record an incomplete result. Do not advance by relaxing a hard requirement. Track the slowest stage and per-call usage before adjusting limits.

## All task families

The consultation snapshot lists 12 checks, 14 rubric and three mixed jobs. The operator may choose dev runs by name outside the agent. The agent chooses a method from the requested deliverables and evidence.

- **Calculations and programmatic constraints** — extract schemas, required names, unit systems, formula definitions, bounds and all cases. Separate inputs from the calculation graph. Write deterministic outputs, then re-open, parse and check completeness, signs, dimensions, active bounds and a second calculation for critical cases. Test non-obvious cases such as ties, blanks and exact boundaries.
- **Memos** — build a claim register. Each recommendation needs its source, exact location, revision, calculation or evidence and limitations. Check the requested audience, decision, controlling requirements, uncertainty, action owner and unresolved blockers. Reopen any rendered files. Keep the final message consistent with what was delivered.
- **Mixed deliverables** — do both. Derive narrative numbers from the same version of the calculation output. Validate the package and filenames and compare the headline figures against re-opened artifacts. Reviewers may reject work but must never silently rewrite production.

## Compressed calendar

Use the team's January 5 target until confirmed on Kaggle. With 29 tasks at a possible six hours each, one serial worst-case run consumes 174 hours. Seven full days are 168 hours even before builds or retries. Start the evaluator first and use measured concurrency within quota and machine capacity.

| Pacific date | Deliverable |
| --- | --- |
| Dec 29 | Docker, proxy, current rules, kit smoke, local tests and a first real artifact. Start large image builds. |
| Dec 30 | One numerical job and one memo through the evaluator. In parallel prove the drawing baseline by names and dimensions. |
| Dec 31 | Clean drawing run, offset generalization and one mixed package. Start remaining checks in batches. |
| Jan 1–2 | Cover remaining task families. Prioritize missing outputs, runtime failures and repeated generic defects. |
| Jan 3 | Freeze the candidate and model. Finish consistent exports. Confirm revised code and all retained artifacts are compatible. |
| Jan 4 | Review manifest, license, tracked files, model choice, disclosure, receipt and writeup. Leave time for a complete recheck. |
| Jan 5 | Reserved contingency only, subject to the verified closing time. |

Cut broad prompt expansion, extra personas, cosmetic viewers, speculative optimizers and endless reruns of one drawing. A single task can contribute at most 1/29 to the public mean. Prioritize a working evaluation path and valid coverage of more tasks.

## Receipts for the next consultation

Return the kit revision and redacted check summary, a public-dev job manifest with per-stage elapsed time and token counts, the independent read-back report and the first rejected requirement. For historical attribution, provide the seven saved text packets, their proof manifest and the last accepted foundation before the December export. Leave keys, model credentials, hidden tasks and reference answers out. No long chat replay is necessary.
