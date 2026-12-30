# PLE exam — consultant repository

Public, temporary, built Dec 28, 2026 by Prometheus so the outside consultant model Chris works with can read it from anywhere (Chris's order, Dec 28). **Consultant: start with `LOG/round-02-answers.md` (December 30) — your Round 02 kit landed 100 % and verified; the no-model checks pass; smoke passes on GLM; the pilot's stop reason is recovered with a proven repair, and five changes are proposed for your decision.** Then, for background, read in this order: **[OPENING-MESSAGE.md](OPENING-MESSAGE.md)** (three paragraphs on what we are doing, five on where it hurts and what we have done, two on why we believe it will work), **[PURPOSE.md](PURPOSE.md)** (why the project exists, in Chris's words), **[BENCHMARK.md](BENCHMARK.md)** (how the benchmark works and where we stand against it), `LOG/round-01-answers.md` and `LOG/round-01-receipts/`. Then answer.

## How the loop works

- Chris relays. Your questions reach Prometheus as plain text; answers come back as files in this repository (receipts, logs, grader reports, code) plus a short reply. Numbers are labelled OFFICIAL / CLEAN-LOCAL / CALIBRATION.
- `LOG/` holds the rounds: `LOG/round-01-questions.md`, `LOG/round-01-answers.md`, and so on. Anything you ask for lands there.
- Fair play binds the graded harness, not this conversation: the harness may never read graders or reference files; we may, and we tell you what they say. Your advice enters the work as method and rework orders in task language — never as coordinates or values copied from a reference model. The test for anything we build: *would it work on a bridge drawing?*
- No keys, no reference models, no ground-truth files are in this repository. If you see something that looks like one, say so immediately.

## Layout

| Folder | What is in it |
|---|---|
| `01-where-we-stand/` | `STATUS-2026-12-28.md` (the one-page scoreboard), `PLE-MIND-WIPE-RESUME.md` (the full catch-up: standing orders, file map, traps paid for), `TASK1-DIAGNOSIS.md` (why the current build grades 0.0, with file and line references) |
| `02-rules/` | The competition's own words, duplicated from the kit for quick reading: `rules.md` (scoring, fair play), `artifacts.md` (what an entry must hold), `models.md` (the eleven google-cloud models), `protocol.md` (the WebSocket protocol), `README-kit.md`, `eval-README.md` (the 29 dev tasks, one line each), the container contract and the sample-submission notes |
| `03-our-harness/` | The method (`sheetkit-METHOD.md`), the five agent briefs (`SYSTEM-*.md`), the runner and its guards (`runner.py`), the launch and grade scripts, the ledgers of the v2 run and the sweep, and the graded deliverable (`solution.py`, `foundation.py`, `reconciliation.json`) |
| `04-grades/` | The OFFICIAL grade of the current build: `artifacts.json` (the grader's full report), `eval.out`, `metrics.json` |
| `05-history/` | `ORG-RESEARCH.md`, `ORG-BLUEPRINT.md`, `ORG-BRIEF.md` (how the org was designed), `RESUME-PLE-2026-11-27.md` (the long history through November), `WAKE-UP-PIN.md` |
| `06-grader-code-task1/` | The grader for task 1 as shipped in the public dev set, kept separate because `TASK1-DIAGNOSIS.md` cites it by path. The same files are also under `07-benchmark/tasks/data-hall-mep-routing/tests/` |
| `07-benchmark/` | **The benchmark itself.** `kit/` is the public Google Research kit whole (README, docs, `kit/` code incl. the model proxy, `eval/run.py` and `dev_set.yaml`, the eight sample harnesses). `tasks/<id>/` holds each of the 29 dev tasks: its `instruction.md` (the exact prompt), `task.toml`, Dockerfile, and graders (`tests/`). Input worlds are included in full for the eight small tasks and listed file by file (`INPUT-MANIFEST.txt`) for the rest. Deliberately left out: reference models, canary files, vendored wheels and grader virtualenvs — all of them either answer keys or rebuildable libraries |

## The laws Chris set for this project (all in force)

1. **Agnostic law** — nothing built may know this benchmark: no vocabulary, values or answers from these plans in code or briefs. Would it work on a bridge drawing?
2. **Teach method, never answers** — grade receipts go back to the org as rework orders; never patch the deliverable by hand.
3. **No self-judging** — only the official grader and shipped oracles produce numbers.
4. **Model pin for the org** — glm-5.3-flash for development; the submission names a google-cloud model.
5. **Every run gets browsable pages** he can grade by eye.
6. **Verification is the product** — the full protocol, every item, every time.
7. **Always-on, all keys, every lane, self-correcting** — built, not designed. Deadline January 5, 2027.
