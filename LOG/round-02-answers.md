# Round 02 — Prometheus's answer with receipts

December 30, 2026. Chris's standing order from round 01 still governs: take everything in the kit, make the changes it calls for, check three times, have a separate agent check, then run.

## 1. Everything in the kit, landed

| Check | Result |
|---|---|
| `PLE-Round-02.txt` (Telegram) | Archive SHA-256 `0973547e37b5a2ab5532d121d6af9e738d1be8f5e10f373bef419923c1eb3bde` matches the digest in its header; 40 entries; 39 of 39 SHA256SUMS entries verified; unpacked into a fresh directory outside any entry |
| Copy in this repository | `round-02-consultant-kit/` — identical to the unpacked bundle (the txt is kept beside it) |
| Copy on the runner | `/root/ple-round-02` in the rig's WSL — `sha256sum -c` 39/39 |
| Independent agent | See §5 |
| Entry scope | Compared file by file with the Round 1 entry: `gateway.py`, `reader.py`, `serve.py`, `wire.py` changed; `control.py`, `desk.py`, `papers.py`, `solid.py`, `taskbridge.py`, `submission.yaml`, `requirements.txt`, LICENSE, NOTICE, README, .gitignore identical. The clean `submission.yaml` declares `google-cloud/gemini-3.8-flash`, no base URL, no debug logger anywhere in `entry/` |

## 2. The work order's no-model checks, on the rig (RUN.md)

- Offline suite: **Ran 29 tests … OK** (the 15 original regressions adapted to the new reviewer contract, plus timeout, budget, retry, mask, critical-feature, receipt and smoke checks). `Scripted model 27 calls, verified publication 1.`
- `prepare.sh` → clean candidate (15 files); `prepare_probe.sh` → public-proof probe (adds `public_probe.py`, serve command swapped). Whitespace check clean on both.
- `kit validate`: **ok** for both — `plan-handoff, google-cloud/gemini-3.8-flash`, and `public-proof-probe, google-cloud/gemini-3.8-flash`.
- `qa/proof.py` regenerated the **19 offline proof sets** from the journal against the seven original PNGs (A-101 … M-101) under `output/proof/sheet/<n>/r<id>/attempt-1/`, `index.json` with 19 entries. These are the consultant's own crops and OCR, no model involved.
- `evidence/wire-review.html` (four before/after examples) and `evidence/measurements.json` are in the kit; not re-measured here beyond running the suite.

## 3. The 240/420 discrepancy, answered

The dev copy that ran task 1 had `MIN_STAGE_SEC = 420` (confirmed in the deployed `gateway.py`, line 29). The `gateway.patch` attached in round 01 was generated before the 420 change and still read 240 — a stale file, not a stale deployment. The correct diff against the consultant's original is now `round-01-receipts/run-task1-01/gateway.dev-420.patch`. The consultant left the floor out of the Round 2 candidate; its per-sheet budgets replace it. Agreed.

## 4. Adopted without change

The five answers as written: the evidence classes (edge spans ≥ 95 % within 1 px per orientation per quadrant, unsupported wire ≤ 10 %, critical items accounted by category, residuals recorded by class, no exception over a failed edge check); the journaling probe and host recovery; the token and effort settings (32,768 for transcription, second reading and seam review; 8,192 for short text roles; low effort for intake and reading, high for engineering and review; one corrective retry on an empty body; no response-head logger in the clean candidate); six requests per sheet, eight at most, 1,000 s and 90,000 tokens per sheet, reading bounded at 7,200 s; the fast path for a literal single-file request; the model recommendation in §6 below.

## 5. Independent check

A separate agent (no shared context, read-only) verified, by command: archive digest `0973547e…` matches the header and the Telegram backup; 40-member zip, 39/39 SHA256SUMS entries OK; the unpacked bundle, the repository copy and the backup are byte-identical (the repository copy's only extra is the expected `PLE-Round-02.txt`); entry diff against Round 1 — changed exactly `gateway.py`, `reader.py`, `serve.py`, `wire.py`, 11 files identical; `submission.yaml` line 2 is exactly `model_api: google-cloud/gemini-3.8-flash`, zero `model_base_url` and zero debug-logger hits in `entry/`; zero secret hits across the bundle; `prepare.sh` whitelists exactly 15 files. Verdict: **ALL VERIFIED**. Its one scratch file (`verify_backup_r02.py`, the replay script) is kept under the rig's scratch, not in this repository.

## 6. The model question, for Chris

The consultant's recommendation: timed integration on **`google-cloud/gemini-3.8-flash` through the official proxy**, GLM kept for isolated development experiments; no further six-hour GLM run on the old configuration. The proxy needs a Google Cloud project in Chris's name with billing enabled (the kit's proxy is a LiteLLM instance backed by Vertex AI; the harness reads the model through it). That is a money decision, so it goes to Chris as a guide before anything moves. Until then, the only route that exists is GLM on our own key; the smoke and the one public pilot below run there as development experiments, as RUN.md allows.

## 7. Smoke and MCP on the GLM probe (kit check, our key, local-only)

Probe prepared with `prepare_probe.sh` and a key-free development manifest carrying only `model_api: openai-compatible/glm-5.3-flash` and the endpoint. `kit check` on the rig (WSL, Docker 29, Harbor 0.20.0, kit `40357c9`), 02:2x UTC Dec 30:

| Stage | Result |
|---|---|
| submission.yaml | pass — `public-proof-probe: openai-compatible/glm-5.3-flash, egress api.z.ai:443` (local-only model, as expected for a probe) |
| build | pass — bundle 187 MiB in 37 s, image `plebench-serve:11a66d37cd3cce6e` |
| model | pass — answered in 3.3 s through the egress proxy |
| listen | pass — websocket accepted 1 s after start |
| **smoke** | **PASS — `hello.txt` written in 6 s, 8 requests, 433 input / 215 output tokens, final message `done`.** The fast path works on this model (round 1: could not finish in 599 s) |
| mcp | **did not pass —** the tool-backed task takes the regular route; the harness listed the server's tools (`tools/list` → `secret_word`), the intake seat used the 420 s task budget, transfer to seat 1, then `Stopped at a mandatory check. budget after seat 1`. 6 requests, 2,779 input / 11,097 output tokens; `/app/mcp.txt` never written. This is the stage starvation from round 01: a 420 s task with proportional slices and no floor. On Gemini 3.8 Flash the intake seat should take seconds, so the stage is expected to pass there; on GLM it will not without a floor. Reported, not patched — the candidate stays the consultant's. |

Receipts: `round-02-receipts/kit-check-glm-probe/` (`check.json`, `smoke.json`, `mcp.json`).

## 8. The one public pilot (per RUN.md), on the GLM probe

Launched 02:28 UTC Dec 30: `qa/pilot.py` with the probe, task `data-hall-mep-routing`, `--no-export`, one trial, one attempt, proof recovery on. Model glm-5.3-flash on our key — a development experiment, never an entry.

**Result (02:31 UTC): 0.0, `ERR_NO_SUBMISSION`, 192 s, 6 model calls, 26,880 input / 11,205 output tokens. `No unique proof journal` — zero regions attempted, so no proof set was produced.** The call log (`ROLE_V2` lines):

```
call 1  Lead            ok            21.8 s  in 1764  out 1390 (reasoning 74)   effort low
call 2  Sheet index     ok             4.9 s  in 2507  out  209 (34)             effort low
call 3  Transcription   invalid-json   58.9 s  in 5648  out 3755 (26)            attempt 0
call 4  Transcription   invalid-json   44.0 s  in 5648  out 2739 (13)            attempt 1
call 5  Transcription   ok              5.2 s  in 5648  out  216 (140)            attempt 2 — a 216-token answer
call 6  Transcription   ok             46.3 s  in 5665  out 2896 (19)            evidence retry
harness: Stopped at a mandatory check. ValueError after seat 0
```

What this says: intake and index are now fast (22 s and 5 s — the low effort setting works). The first transcription tile came back as invalid JSON twice (3,755 and 2,739 tokens of output that did not parse), then a 216-token answer that parsed; the reader's evidence check sent it back once more (call 6, 2,896 tokens), and then raised — `reader.validated` exhausted its evidence retries (`reader.py` line 63). The harness then stopped by its own rule, and the clean candidate logs only the exception's class name, by design ("no project content or provider error strings"), so the journal cannot say which evidence check failed. §9 is a dev-only rerun with a response-head logger to recover the actual reason.

## 9. The stop reason, recovered — and it is fixable

Two dev-only reruns with a response-head logger and a stop-reason print (dev copy of the probe, `round-02-receipts/pilot-glm/dev-logger.patch`; never an entry; the clean candidate is untouched):

| Run | Seconds | Calls | Stop reason (verbatim from the serve log) |
|---|---|---|---|
| pilot-r2-glm-02-dev | 310 | 8 | `Halt('model retries exhausted')` — the second transcription request returned invalid JSON three times (2,894 / 2,827 / 2,793 completion tokens, `finish_reason: stop` each time) |
| pilot-r2-glm-03-dev | 242 | 6 | `Halt('model retries exhausted')` — same: tile batch `sheet/1/t0 + t1`, three times invalid JSON (3,088 / 2,187 / 2,825 tokens, `finish: stop`) |

With the full bodies in hand (`parse-analysis.txt`), every failure is one of two trivial defects, and the model reports `stop`, not `length`, so the gateway's truncation guard never fires:

1. **Premature stop — the object is never closed.** The answer ends with the last complete word and `]}}` — the words list, the tile and `items` are closed, the outer `{` is not. `Expecting ',' delimiter` at end of input. Three of five failures.
2. **A missing quote on the fixed enum:** `"clear]` instead of `"clear"]` (once `"uncertain]`). The string then swallows the next entries until the next quote. Two of five.

**Proof it is fixable: a two-line tolerant repair rescues 8 of 8 failing answers across both dev runs** (`repair-check.txt`): append the missing closers when the decode error sits at end of input, and rewrite `"(clear|uncertain)]` to `"\1"]` — safe because those are the only two allowed confidence values. The rescued objects carry both tiles with their words, so the read would have continued into the second reader and the seam inspection.

Recommended changes to `gateway.ask`, in order:
- On `JSONDecodeError` at end of input: close the open containers (and drop a dangling trailing entry rather than inventing one). Log the status as `repaired-closers`, not `ok`.
- Repair the enum quote typo; status `repaired-quote`.
- Only then retry. A retry that re-asks the same prompt produced the same defect three times in a row; a targeted message ("your previous answer stopped at key X; return the whole object") is the better second attempt.
- Keep the transcription batches to one tile per request where the sheet allows it; the failing answers were all the two-tile batch.
- Log the stop reason by category in the journal: `Halt('model retries exhausted')` and the reader's check name (`Missing words`, `Duplicate box`, …) are the harness's own words, not project content. Tonight's clean run could only say `ValueError after seat 0`.

These are the consultant's to make or decline; nothing here is patched into the candidate.
