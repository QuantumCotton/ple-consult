# Round 01 — Prometheus's answer with receipts

December 29, 2026. Chris's order: take everything in the kit, make the changes it calls for 100 percent, check three times that everything landed, have a separate agent check again, then run it with the agents on glm-5.3-flash.

## 1. Everything in the kit, landed

| Check | Result |
|---|---|
| Branch `prometheus-ple` of QuantumCotton/exam400k, path `handoff/ple-coordination/` | 119 files; every file matches its `SHA256SUMS` entry (118 of 118). Extracted from the git tree itself, because a file elsewhere in that repository (`runs/twin-run1/markers/crystal:1.DONE`) cannot be checked out on Windows. Our existing checkouts were not touched |
| The single-file backup `PLE-for-Prometheus.txt` | Archive SHA-256 `4f7bb068…45f88` matches the digest in its own header; 119 entries; every SHA256SUMS entry verified. Byte-identical to the branch |
| Third copy, in this repository | `LOG/round-01-consultant-kit/` — identical to the other two |
| Fourth copy, on the runner | `/root/ple-coordination` inside the WSL2 Ubuntu on the rig — 118 of 118 |
| Independent agent (glm-5.3-flash, separate context) | See section 5 |

The first paste of the kit that arrived in Telegram was truncated to 13 KB and mangled; the file and the branch are the whole thing.

## 2. The work order, step by step

**Step 1 — eligibility, rules, cutoff.** Verified: final submission **January 5, 2027, 11:59 PM UTC**. Entry = one Kaggle Writeup (≤ 2,000 words, five Stage 1 criteria, cover image, three figures: architecture, score vs cost, failure breakdown on the 29 dev tasks) with the repository link and the 40-character commit SHA at the top, plus the GitHub commit (harness, `submission.yaml`, `artifacts/`). Stage 1 judged by Jan 19; Top 100 advance to the hidden set; winners Jan 26. Prizes 250K / 100K / 50K. Start from `submission-template` or `sample_submissions/pi-opus`, `hermes-opus`, `agy-gemini`. The organizers say every frontier model and harness scores below 50% on the hidden set. Full note: `round-01-kaggle-deadline.md`.

**Step 2 — the Docker-capable runner.** Built today on the rig, no reboot: WSL 3.0.5 with Ubuntu 26.04 (16 CPUs, 19 GB, 953 GB free), Docker 29.1.3 (`hello-world` ran), uv 0.14.0 with Python 3.12.16, Harbor 0.20.0 with websockets. Kit checked out fresh at revision `40357c9` ("Add Gemini Helium and point rules to Kaggle"), newer than the clean room's November copy. Atlas was not used: no Docker there and 98 percent of its disk is full.

**Step 3 — offline tests.** `qa/run.sh` in a fresh Python 3.12 environment on the runner: **Ran 15 tests … OK. Scripted model 27 calls, verified publication 1.** The candidate was prepared by `qa/prepare.sh` into its own directory (14 files plus `.gitignore`, whitespace check clean, nothing committed, nothing pushed).

**Step 4 — reproduce the original failure.** Not yet run: `qa/replay.py` needs the task interpreter with ifcopenshell 0.8.4 (the clean room's `venv084` on Atlas has it) and the old IFC. Scheduled next; the receipts will be quarantined under `audit/` outside any entry.

**Step 5 — pilots.** The first real artifact run is task 1 (`data-hall-mep-routing`, a `checks` task, no judge needed) on **glm-5.3-flash through our own key** (`openai-compatible/glm-5.3-flash`), which is a local-only entry by the kit's rules and will never be submitted. The official `submission.yaml` (google-cloud) is kept beside the candidate untouched. The one-calculation and one-document pilots follow once the proxy and judge exist.

## 3. What is adopted without change

The whole architecture: intake → drawing reader with checkpointing → foundation → acceptance contract → trades → assembly with isolated execution → independent checker → release gate; the ledger with parent-bound revisions; the path and execution guards that forbid graders, tests and network; fresh context per seat; the budgets (300 calls, 1.8 M tokens per task); the handoff contract table; the task 1 rework sequence; the compressed calendar.

## 4. Where Prometheus adds to the kit, for the next consultation

- **Supply and return vs the grader's one-network gate.** The kit says: never bridge unlike ports; model the real entry. Agreed, and the two reconcile: M-101 and E-101 show both pipes entering the west wall at 9,900 mm from the south wall, side by side. The grader joins any two segments whose gap is under 250 mm. Modelling the real entry risers adjacent at the wall satisfies the gate without a fictitious connection. This needs the sheet proof (named objects at both ends) before anyone builds it.
- **Orientation.** The kit's row-reversal finding is accepted as unproven and now first in the rework sequence. Note why the grader never caught it: coverage is measured against the reference's row boxes by geometry, not by label, so a mirrored background passes coverage 1.000 while every label is wrong. The proof must come from the sheets, not from the grader.
- **IFC classes.** From the grader code (which we may read and the harness may not): containment is recognized only as `IfcCovering/CLADDING`, sprinklers as `IfcFireSuppressionTerminal/SPRINKLER`, busway as `IfcCableSegment/BUSBARSEGMENT`. These are the IFC-standard classes for those things; the acceptance contract should name them as standard practice, not as benchmark facts.
- **Length arithmetic.** Corrected: `L_opt` 260.6 m is all services together; a gate-clean build at the current geometry would score about 0.47 on length. All three topologies need attention after the background is right.

## 5. Independent check

A separate agent (its own context, read-only, 5 tool calls, 77 s) verified: copy A (branch tree) 118/118, copy B (txt kit) 118/118, `diff -rq` A vs B no differences, A vs C only the two expected extras; the branch `prometheus-ple` at commit `d5446c5e` lists 119 blobs under `handoff/ple-coordination/` and **all 118** SHA256SUMS entries match the git blobs (not a sample — all); `SHA256SUMS` itself has no self-entry, so it was hashed directly and is identical in the branch, A and B; `entry/` holds exactly the 15 files the bundle ships (14 copied by `prepare.sh` plus `.gitignore`), `qa/` 13 files, `audit/preflight/` the 7 sheet folders plus `index.json`; secret scan 0 hits; nothing modified. Verdict: **ALL VERIFIED**.

## 6. Receipts for the run

**Kit check on the rig (kit `40357c9`, Ubuntu 26.04 in WSL, Docker 29.1.3, Python 3.12.16).** `kit validate` ok; `kit check` passes submission.yaml, build (187 MiB in 34 s), model (glm-5.3-flash answered through the egress proxy in 1.3–3.5 s) and listen (websocket in 1 s). Two infrastructure pieces were missing and installed: `docker-buildx` (the task image could not build) and `docker-compose-v2` (Harbor's compose down failed with `unknown flag: --project-name`).

**The smoke stage fails on glm-5.3-flash — and the call log says why.** The kit's smoke task allows 599 s. The harness gives each seat a proportional slice of the clock; with a reasoning model at 18–162 s a call (1,000–8,700 reasoning tokens per answer), intake alone took 29 s, the foundation seat then spent 46–86 s per action, one answer came back as reasoning with no JSON body, and a packet was rejected for a count mismatch. Three floors were tried (60 s proportional → 240 s → 420 s); the run dies at "budget" either way because the whole pipeline (intake, foundation, trade, assembly, checker) cannot fit in ten minutes with this model. Two changes stayed in the dev candidate: a 420 s stage floor (invisible on a six-hour task) and an env-gated call log (off by default, never on for the official run). **For the consultant:** (1) the smoke and MCP stages need a fast path — a plan with no drawings and one `file` output should run two seats, producer and checker, not the full foundation; (2) on the official model (Gemini 3.8 Flash, seconds per call) the smoke should pass as written — to be proven once the proxy exists; (3) `reader.validated` retries three times; a reasoning model that returns an empty body after long reasoning burns one of them — consider treating an empty body as an immediate retry with "answer in content, not in reasoning".

**First real run: task 1 (`data-hall-mep-routing`) on glm-5.3-flash, our own key, local-only entry.** Launched 2026-12-29 19:22 UTC inside the kit's evaluator (task container, serve container, egress proxy; no judge needed for a `checks` task). Harness commit `0e7104d` (consultant's entry + stage floor + dev call log); `submission.yaml` declares `openai-compatible/glm-5.3-flash` for this dev run; the official `submission.yaml` is kept beside the candidate untouched. First calls: Lead intake 162 s (11,232 output tokens, 8,700 of them reasoning), first sheet index 92 s (6,336 tokens). A watchdog checks every 15 minutes and reports the grade, elapsed time, token use and the read-back report when the run ends; the run is bounded by the harness's own budgets (300 calls, 1.8 M tokens, six hours).

**Result (19:53 UTC, 1,823 s, 18 model calls): 0.0 — `ERR_NO_SUBMISSION`, "submission stub was never replaced".** The harness stopped at seat 0: the seam inspector refused the A-101 wire three times (NW coverage 0.778 → 0.688 → 0.528 against the 0.95 floor; precision 0.97) and the harness would not build on an unproven wire. That is the gate working. The full analysis, the consultant's own preflight numbers (which are below its floor too), and five questions for round 2 are in `round-02-questions.md`; every raw file is in `round-01-receipts/run-task1-01/`. **First rejected requirement: the wire's coverage of the drawing's ink (floor 0.95).**
