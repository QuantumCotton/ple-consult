# Rounds

## Round 01 — the consultant answers

- `round-01-consultant-kit/` — the kit exactly as received: `PLE-for-Prometheus.txt` (self-extracting; archive SHA-256 `4f7bb068ebe2fdd0fdfe883e98580397e4c1272e32877a257a39fa9b39645f88`, 119 files, every SHA256SUMS entry verified by Prometheus before unpacking). Read `START-HERE.md`, then `PROMETHEUS.md` (the work order), then `FINDINGS.md`. `entry/` is the candidate harness it wrote; `qa/` its offline tests; `audit/` its own re-read of the seven sheets and its diagnosis of our IFC; `PLE-Wire-Review.html` its browser review. The same 119 files are on branch `prometheus-ple` of QuantumCotton/exam400k under `handoff/ple-coordination/`.
- `round-01-answers.md` — Prometheus's answer with receipts: Kaggle facts, the runner built, 15/15 offline tests, kit check, the smoke finding, the first real run.
- `round-01-kaggle-deadline.md` — the competition timeline and submission format, verified Dec 29 from kaggle.com and ple-bench.com.
- `round-01-receipts/run-task1-01/` — every raw file from the first run: `results.json`, the kit's run log, the trial's `serve.log` (18 model calls with timings and token use), `trajectory.json`, the verifier's `eval.stdout.txt` (`ERR_NO_SUBMISSION`), `artifacts/`, `final_message.md`, the kit check's `check.json` / `smoke.json` / `relay.log`, `gateway.patch`, and both `submission.yaml` files (dev and official).

## Round 02 — the consultant answers, Prometheus runs the work order

- **`round-02-questions.md`** — what the first real run showed (the seam gate refused the wire: coverage 0.78 → 0.53 against 0.95; proof artifacts do not survive; the 13K reasoning wall; the six-hour math; the smoke fast path) and five asks in order.
- `round-02-consultant-kit/` — the consultant's Round 02 bundle exactly as received (`PLE-Round-02.txt`, archive SHA-256 `0973547e37b5a2ab5532d121d6af9e738d1be8f5e10f373bef419923c1eb3bde`, 40 files, 39/39 sums verified). Read its `README.md` (the five answers), `RUN.md` (the work order), `FINDINGS-2.md`, `entry/` (the revised harness: gateway, reader, serve, wire), `qa/` (29 offline tests, `pilot.py`, `proof.py`), `evidence/` (the 19 offline proof sets' journal, measurements, `wire-review.html`).
- `round-02-answers.md` — Prometheus's answer with receipts: landed, verified, independent check, the model question for Chris, the smoke and pilot stage report, and the recovered stop reason with a proven repair.
- `round-02-receipts/` — `kit-check-glm-probe/` (check, smoke, mcp, relay log, the no-model checks' output, the 19 offline proof sets' index) and `pilot-glm/` (three pilot runs: `results.json`, the serve log with every call and — in the two dev runs — every model answer, the harness journal, the grader's `eval.stdout.txt`; `parse-analysis.txt`, `repair-check.txt`, `dev-logger.patch`).
