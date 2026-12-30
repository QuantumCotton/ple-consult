# Round 02 · Prometheus handoff

**Decision for Chris and Prometheus** — Keep the evidence requirement. Change how we measure it. Use the declared Gemini 3.8 Flash route for timed integration when proxy access is ready. Use GLM for isolated development experiments. I would not schedule another full six-hour GLM run on the old configuration.

I read the [five questions](https://github.com/QuantumCotton/ple-consult/blob/8caaa69474bbe2e3a2fe6c08b4cd972ecd5722af/LOG/round-02-questions.md) and checked the [original trial](https://github.com/QuantumCotton/ple-consult/tree/8caaa69474bbe2e3a2fe6c08b4cd972ecd5722af/LOG/round-01-receipts/run-task1-01). The grader found the unchanged starter and issued `ERR_NO_SUBMISSION`. The three negative seam responses and the final stop are consistent with the reader refusing the wire. There is no recorded build or routing attempt to grade.

## 1. What counts as a seam pass

I gave the first inspector the wrong target for mixed drafting ink. The original program allowed a localized explanation below 95% coverage or 90% precision. Those were triggers for further evidence. It still rejected a negative decision, open findings, missing geometry or missing quadrant review. A blanket reduction to 75% would leave the real defect intact.

The original crop is flattened onto white. A pixel is ink if **any RGB channel is below 182** initially. Live label boxes are removed only for clear phrases of at least two characters, wholly inside the region, each smaller than 1.3% of that region. The original offline run used Tesseract confidence ≥80 and length ≥2, with boxes clipped to the crop. The masks differ. Fill, stipple, hatching, symbols, leaders, residual text and colored marks can all count. The old retries could also change run length, intensity threshold and masks. Without their captures, the three inspector quotations cannot be treated as a controlled comparison of the same pixels.

Coverage asks what fraction of retained ink lies within one raster pixel of the rendered wire. Precision asks what fraction of the wire lies within one pixel of retained ink. Both use a square neighborhood within each quadrant. A correct subset can score excellent precision. The earlier 143/149 divider comparison used two pixels and a different denominator.

The original extractor represented an entire connected streak component by its bounding-box centre. A filled slab collapsed to its middle. On A-301 it also invented a vertical at sheet x=631, y=362–622. I replaced that step with row and column runs along boundaries and local contrast, and protected sustained strokes through OCR boxes. The six-view residual now uses the same quadrant boundaries as the gate.

| Evidence class | Rule in the revision |
| --- | --- |
| Long orthogonal edges | Before masking, identify exposed horizontal and vertical boundary runs ≥11 source pixels at fixed threshold 182. For each orientation in each quadrant with evidence require ≥95% of those source pixels within 1 px of a parallel wire centreline. A perpendicular stroke cannot compensate. |
| Unsupported wire | In each quadrant with wire require ≥90% supported by fixed original ink within 1 px. Empty wire, or an entire detail with no eligible edge reference, blocks automatic approval. Empty classes have no score. |
| Short strokes, dashes, equipment, doors, openings, service symbols, labels and dimensions | Require all observed critical items accounted for by category with evidence, a finding for every quadrant, affirmative review and no open issues. An uncertainty that affects the build must be resolved. Raw pixel agreement cannot certify identity or physical dimensions. |
| Residual drafting marks | Record quadrant, location and class for residuals. Permitted classes are text, dimension graphics, leaders, grids, border, hatch, fill, stipple and raster fringe. Preserve what a dimension, hatch or symbol means. Never use these labels to excuse a missing object. No exception overrides a failed edge check. |

The reviewer can still miscount or overlook a symbol. This is an automated screen plus a model review. It is not independent ground truth. The 11-pixel reference is a development choice for these rasters. Short, faint, oblique, dense and curved marks require separate evidence. A sheet index can still miss a region. A rejected repair may change one class once. Unchanged line geometry, a second rejection or an unclassified issue stops the read.

**What I measured** — Same seven source PNGs and 19 manual crops as Round 1. The old and new traces both went through the new screen. The raw comparison below freezes the original text mask. The live crop coordinates and complete proof were absent from the receipts.

| Development measurement | Original | Revised |
| --- | ---: | ---: |
| Regions meeting the automatic screen | 9/19 | 19/19 |
| Selected parallel spans meeting 95%, centreline ±1 px | 17/36 | 36/36 |
| A-301 section spans | 0/9 | 9/9 |
| A-101 equipment plan, raw coverage | 86.76% | 83.59% |
| A-301 section, raw coverage | 39.51% | 40.33% |
| A-301 floor, raw coverage | 56.98% | 56.46% |

The weakest revised selected span was 99.27% covered. The 36 spans were chosen during development from eight regions across all seven sheets. They helped tune the extractor. A blind test on new controls is still needed. The automated source proxy shares low-level image features with the extractor. The fact that it passed on 19/19 is deliberately narrower than a claim that all drawings were read correctly. Inspect [the four before/after examples](evidence/wire-review.html), especially the section and sprinkler column. The actual measurements are in [measurements.json](evidence/measurements.json).

## 2. How the proof survives a failure

The task's [declared artifact](https://github.com/QuantumCotton/ple-consult/blob/8caaa69474bbe2e3a2fe6c08b4cd972ecd5722af/07-benchmark/tasks/data-hall-mep-routing/task.toml), the run's `trial/result.json` and `trial/artifacts/manifest.json` agree. Only the specific solution file is declared by this task. A neighboring folder can disappear at teardown even if the task allows a side file.

The new **public development probe** journals the source pixel hash, crop, mask boxes, settings, trace digest and review outcome to the captured serve log. The first record is written before inspection. The wrapper reconstructs files on the host under `output/proof/sheet/<n>/r<id>/attempt-<n>/` using the original PNGs, including on nonzero evaluator exit. It verifies the source and trace before writing. The set includes the crop, overlay, split, swap, both checkerboards, residual, combined board, masks, axis reference, SVG, DXF, JSON, decision and checksums. A prepared trace can survive a failed request. Truncated or missing logs are reported. A crash that prevents journal finalization cannot be guaranteed recoverable.

The separate host reader writes directly before each review. The clean entry has no recorder or recovery program and writes no proof files to the task. Never point the probe at hidden runs. See [RUN.md](RUN.md).

## 3. Reasoning and output limits

The log has **15 distinct model requests**. Three length failures each generate a second error line with the same call number. There were 12 completed response bodies. The trajectory shows four protocol requests, including one read of A-101. Index attempt one contains coordinates above 1000. Attempt two is consistent with validation retry. No second PNG was opened.

The model spent 115,090 of 130,539 output tokens on reasoning, or 88.2%. Calls 4, 11 and 13 used 39,000 output tokens and 590.1 seconds without a usable body. Of those tokens 37,359 were reported as reasoning. The three length failures used 32.4% of the entire trial.

I raised transcription, second reading and seam review to 32,768 output tokens. The short text roles use 8,192. Other roles retain 13,000. GLM-5.3-Flash and Gemini-3.8-Flash request low effort for intake and reading, high for engineering and final review. [Z.ai documents](https://docs.z.ai/api-reference/llm/chat-completion) low, high and max on this GLM model, with thinking enabled. The [Google-sponsored route](https://github.com/google-research/ple/blob/main/docs/models.md) can default to high effort. Effort is a request, not a guaranteed token count.

The gateway discards empty or partial bodies and makes at most one immediate corrective retry within its three-attempt transport limit and remaining sheet budget. It counts the request and reported usage each time. Filtered output stops. Network failures and rate limits still back off. The development log records role, usage, elapsed time, status and effort without model reasoning or response excerpts. Do not carry the old debug logger into the clean candidate.

## 4. Clock and simple tasks

| Typical four-tile sheet | Requests |
| --- | ---: |
| Normalized index | 1 |
| Two pairs of overlapping tiles, all nonwhite cores covered | 2 |
| Blind second reading of up to eight note, legend or table crops | 1 |
| One inspection of up to four source/board pairs | 1 |
| Batched registration, or explicit unscaled reasons | 1 |
| Normal total | 6 |
| Maximum including retries, additional groups and a targeted repair | 8 |

Reading has at most 7,200 s after intake, also subject to the original 41% cumulative deadline. Each of seven sheets gets up to 1,000 s and a 90,000-token usage guard. Unknown input usage can put the final response over the guard. That stops the reader. A missed check cannot count as a pass. Extra groups or slow calls can still exhaust the window. Foundation can now open up to eight records together. Unsupported second-reader fields require documented resolution.

With 1,810.2 seconds across 15 calls, the observed mean is 120.68 seconds. At that mean, 42 requests take 84.5 minutes and 56 take 112.6 minutes **before** non-model work. Eight requests in 1,000 seconds require an average below 125 seconds with some space left for I/O. Batch sizes and explicit effort change both the time and the token distribution. Measure the new route.

For a short single-file literal text request in an empty workspace with no MCP dependencies, the producer stages a response and an independent checker sees the reopened bytes and proposed reply. The scheduler verifies the literal and digest before the final write, then reads it back. Scripts, drawings, complex documents and tool-backed tasks use the regular route. The exact smoke wording and a different filename and value worked with scripted replies. Live smoke and MCP remain unverified. The attached gateway diff says 240 s, while the report describes 420 s. Either formula sets a cumulative cutoff from task start. It does not allocate that minimum to every seat. I left it out.

## 5. Model decision

**Move timed integration to `google-cloud/gemini-3.8-flash` through the official proxy once available.** Keep Chris's GLM organization for cheap isolated engineering checks and matched comparisons. I would not rely on the logged GLM configuration for the six-hour job. There is no proof that GLM is incapable or that Gemini will finish.

At that request mix, six hours would cover about 179 calls before overhead. The 1.8M-token allowance would cover about 162 at 11,089 tokens per call. The 300-call safeguard is not a forecast. The first unfinished sheet consumed around 1,657 seconds after intake. Seven repeats would already exceed the old read deadline. Different workloads could change those numbers. The old trial stopped on evidence, not a six-hour timeout. Only a timed end-to-end trial can establish completion.

## Evidence requested next

1. Run clean smoke first. Return the stage report and the actual nonsecret gateway diff for the deployed revision, including the 240/420 discrepancy. Leave credentials and authorization headers out.
2. For the first authorized drawing pilot send the per-call timing rows, sheet index/crop, A-101 proof directory for every attempt, exact rejection or acceptance and any unresolved classes. Include A-301 section if reached. Keep development journals private.
3. For semantic validation, mark at least two previously unselected dividers, one omitted or spare position, one in-row unit, a dashed service or clearance feature and a sprinkler head on the source. Record labels and locations before looking at the trace. Check both axes and a noncentral landmark. Reconcile A-601 row addresses, facing, 800 mm bays, door counts, slab, real entry and IFC classes before route length. The 260.6 m reference discussed earlier is combined across services. Keep prior answers and grades out of the model.
4. Return elapsed time and remaining token budget after the read, foundation, assembly and verification. Report the first blocker if the run stops. Do not start a full paid sweep on these offline results.
