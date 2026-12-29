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

Appended after the pilot: kit check summary, elapsed time, token usage, the read-back report, and the first rejected requirement.
