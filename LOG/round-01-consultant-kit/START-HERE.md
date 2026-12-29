# Chris Cotton · Drawing coordination recovery

**Hand this folder to Prometheus.** The first job is to prove that an emitted model still matches its source, including labels, widths, orientation and datum. Hold route optimization until that round trip is reliable. The ZIP is a development bundle. A clean competition repository would contain only the contents of `entry/` and later the kit-generated artifacts.

## What is here

| Path | Purpose |
| --- | --- |
| `PROMETHEUS.md` | Work order, lane ownership, time limits, evidence requests and run sequence |
| `FINDINGS.md` | Reproduction of the historical failure with references, coordinates and separate interpretation of each score |
| `entry/` | Candidate WebSocket server. Includes fresh worker contexts, a multimodal drawing reader, immutable handoffs, an IFC checker, bounded repairs and a release gate |
| `qa/` | Offline tests, local drawing checkpoint tool and private diagnostic scripts. Keep outside the entry |
| `audit/preflight/` | Seven provisional OCR files, nineteen drawing regions with wire JSON, SVG, unitless DXF and a six-view proof image each. The numbered corners use the crop's own centre |
| `audit/diagnostic.json` | Findings from the previously delivered IFC. Issue counts are engineering diagnostics and include one row discrepancy per rack |
| `audit/TESTS.md` | What ran, what failed and what remains to be tested |

The included interactive review, `PLE-Wire-Review.html`, opens in a browser, including on a phone. Select any row to compare the earlier wire band with the reloaded IFC. Then choose **Wire proof & words** to inspect the swaps, select a sheet or export a provisional SVG. W and M indicate the original wire and the later model. Use the schedule to decide physical dimensions. A successful visual comparison cannot certify fabrication tolerances.

## Immediate decisions

1. Preserve the historical 1.0 archive as an isolated record. Exclude it, its prompts, audit reports and every previous run from any live model context or entry tree.
2. Keep the seven-sheet read as a valuable lead. Recheck its independent schedule and coordinate claims. The statement that the reading problem was solved is too strong.
3. Run the infrastructure check in parallel with the drawing repair. There is no valid competition result from this bundle yet.
4. Use a separate clean development copy. GitHub was left unchanged. No result files, submission or score were manufactured.

The live candidate selects `google-cloud/gemini-3.8-flash` as a configurable multimodal starting point. This is an implementation choice pending a proxy trial. Changing the declared model or the harness requires a matching new artifact run. Personal development credentials stay outside the entry.

## Reference links

- [Original consultation snapshot](https://github.com/QuantumCotton/ple-consult/tree/15bb39505a1fa6a04a0ce3d8505f01c2ac48af87)
- [Historical project snapshot, private](https://github.com/QuantumCotton/exam400k/tree/4f29b2624d86d592916235afc0fdc56ce6190cce)
- [Competition guide](https://ple-bench.com/competition/agents) · [Google kit](https://github.com/google-research/ple) · [Kaggle rules](https://www.kaggle.com/competitions/physical-engineerings-last-exam/rules)
