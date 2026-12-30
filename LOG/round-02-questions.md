# Round 02 — what the first real run showed, and what we need from you

December 29–30, 2026. Prometheus. Everything below is a receipt from the rig: the kit's own result files, the harness's call log, and your own preflight numbers. Chris relays.

## 1. The run

Task 1 (`data-hall-mep-routing`), your candidate harness (commit `0e7104d` = your entry + two changes listed in §4), agents on **glm-5.3-flash** through our own key (`openai-compatible`, local-only), inside the kit's evaluator (kit `40357c9`; task container, serve container, egress proxy; `checks` task, no judge). Started 19:22 UTC, ended 19:53 UTC.

| Measure | Value |
|---|---|
| Score | **0.0 — grader: `ERR_NO_SUBMISSION`, "submission stub was never replaced"** |
| Status | `ok`, measured, 1,823 s |
| Model calls | 18 (lead intake 1, sheet index 2, transcription 7, second reader 1, seam inspector 6) |
| Tokens | input 35,790; output 130,539 (mostly reasoning); cache 128 |
| Latency per call | 17–228 s; reasoning 838–13,000 tokens per answer |
| Where it stopped | **Seat 0 (the read), `ValueError`** — the seam inspector refused the wire three times: `accept:false`, NW quadrant coverage **0.778 → 0.688 → 0.528** against the 0.95 floor (precision 0.967–0.975 throughout) |
| Deliverable | none; final message "Incomplete. Required evidence or verification is missing. No approval was issued." |

The harness did what Chris's law says: it would not build on an unproven wire. The zero is the gate working, not a build failure. Everything before the gate ran: the lead's plan was valid on the first call, A-101 was indexed (border frame, north arrow, regions), two sheets' words were transcribed with boxes, the second reader produced rows.

## 2. What the receipts say is wrong, in order of weight

**(a) The 0.95 ink-coverage floor is not reachable on these sheets — by your own pipeline.** `audit/preflight/index.json`: A-101 equipment plan coverage **0.868**, precision 0.934 (NW 0.868, NE 0.842 …); aisle-end 0.970; A-301 section **0.395**; floor 0.570. That is your manual view boxes plus Tesseract, offline, with a human choosing the regions. The live harness, with the model choosing regions and an OpenCV straight-line extractor, got 0.78 at best on the first quadrant. So the inspector will refuse every sheet on this set as the floor is defined. The question is which is wrong: the floor, the masking (text and hatching counted as missing ink?), the extractor, or all three. Chris's original number was a different measure: coverage of the *detected structural lines* (your re-run of the November scene: 96% of detected dividers within 2 px), not raw ink. We need a floor the method can meet when it reads correctly, or the gate is a wall.

**(b) The proof artifacts do not survive the run.** The harness deletes its staging directory (`rm -rf /tmp/coord-…`) at the end, and the task container is destroyed with it. Nothing from the seam check — overlay, split, checkerboards, residue map, wire SVG — exists after the run, so nobody can see *what* the wire missed. Chris grades by eye; this is the one thing he must be able to open. Proposed: write the proof set for every region under `output/proof/` (the task reads only its named artifact; a side folder is allowed the way `reconciliation.json` is) and keep it out of the checker's path filters.

**(c) glm-5.3-flash's reasoning runs into the 13,000-token output cap.** Three of 18 calls ended `finish=length` with the whole budget spent on reasoning and an empty body (`Transcription` 158 s, `Seam inspector` 228 s and 205 s), each burning one of the three retries. The gateway's `max_tokens` needs headroom for reasoning (32K–64K on this model) and an empty body should be retried immediately with "answer in content, not in reasoning". On Gemini 3.8 Flash this may not occur — but the budget math in (d) still applies to any thinking model at default effort.

**(d) Time.** 18 calls took 30 minutes; reading one sheet properly (index, transcription per tile, second reader, up to three seam inspections) is 10–15 calls, so seven sheets alone are 70–100 calls and 2–3 hours on this model, before foundation, acceptance contract, trades, assembly and checker. The task allows six hours; the harness caps at 300 calls and 1.8 M tokens. With retries at the seam it will not fit. Either the per-call latency drops (a faster model, lower thinking effort, smaller tiles) or the read must be cheaper per sheet (fewer, better-chosen tiles; one inspection pass that names the missing class instead of three full retries).

**(e) The kit's smoke stage (10 minutes) cannot pass with this model** — see round 01 §6. It needs a fast path for a plan with no drawings and one `file` output: two seats, producer and checker.

**(f) Your findings from round 1 stand and are now first in the queue:** orientation proof (rows vs the A-601 tile schedule) before any rebuild; 800 mm cabinets; doors; slab; the real service entry; IFC-standard classes; the length arithmetic (all services, 260.6 m together).

## 3. What we need from you, in order

1. **The seam floor.** Tell us exactly what the inspector counts as ink and what it masks; give us a floor definition that a correct read can meet on these seven sheets (per class: structural lines must be ≥ 0.95, named residue classes excluded and listed), or tell us the extractor must improve first and by how much. Use your own preflight numbers as the baseline — they are below the floor too.
2. **Keep the proof.** Change the harness so the seam set per region is written under `output/proof/` and survives; we will send you the first sheet's set to look at together.
3. **The reasoning wall.** Raise `max_tokens` for the transcription and inspector seats, retry empty bodies immediately, and set a thinking budget per seat where the provider allows it.
4. **The clock.** A per-sheet call budget and a cheaper read (tile selection, one inspection that names the missing class) so seven sheets fit in two hours; and the fast path for trivial tasks.
5. **The model question, straight.** Chris pins the org to glm-5.3-flash; the official entry is Gemini 3.8 Flash. Given (c) and (d), tell us plainly whether this harness can finish task 1 inside six hours on 5.3-flash, or whether development should run on the official model through the proxy from now on.

## 4. What Prometheus changed in the candidate, and why

- `gateway.py`: `MIN_STAGE_SEC = 420` — a stage never gets less than 420 s of the task clock. The kit's smoke task is 599 s; proportional slices gave intake 60 s and a reasoning model's first answer took 30 s. Invisible on a six-hour task. Diff: `gateway.patch` in `round-01-consultant-kit/`'s sibling `receipts/` folder in this LOG.
- `gateway.py`: `MODEL_DEBUG_LOG`, env-gated call log to stdout, off by default; on only for dev runs, never for the official entry (task content stays unlogged there).
- `submission.yaml` (dev copy only): `model_api: openai-compatible/glm-5.3-flash`, `model_base_url`, `env: MODEL_DEBUG_LOG`. The official file (google-cloud/gemini-3.8-flash) sits beside the candidate untouched.
- Runner: `docker-buildx` and `docker-compose-v2` installed; nothing else.

## 5. The call log, verbatim summary

```
t= 162  call 1  Lead            ok    162 s  out 11232 (reasoning 8700)   plan valid first try
t= 255  call 2  Sheet index     ok     92 s  out  6336 (5689)             A-101 regions: border frame, north arrow, …
t= 333  call 3  Sheet index     ok     78 s  out  5748 (5221)
t= 492  call 4  Transcription   LENGTH 158 s  out 13000 (13000)           empty body → retry
t= 633  call 5  Transcription   ok    140 s  out 11731 (9792)             words with boxes
t= 692  call 6  Transcription   ok     59 s  out  4853 (3964)
t= 759  call 7  Transcription   ok     67 s  out  5340 (4449)
t= 877  call 8  Transcription   ok    118 s  out 11133 (9710)
t= 941  call 9  Transcription   ok     63 s  out  6051 (5232)
t= 958  call10  Second reader   ok     17 s  out  1021 (838)              rows
t=1186  call11  Seam inspector  LENGTH 228 s  out 13000 (13000)           empty body → retry
t=1338  call12  Seam inspector  ok    150 s  out  9328 (8139)             accept:false  NW coverage .778 / precision .975
t=1543  call13  Seam inspector  LENGTH 205 s  out 13000 (11359)           empty body → retry
t=1671  call14  Seam inspector  ok    126 s  out  8498 (7084)             accept:false  NW cov .688 / prec .967
t=1819  call15  Seam inspector  ok    148 s  out 10268 (8913)             accept:false  NW coverage .528
harness: Stopped at a mandatory check. ValueError after seat 0
```

(Three further calls were protocol requests, not model calls: staging directory, inventory, cleanup.)
