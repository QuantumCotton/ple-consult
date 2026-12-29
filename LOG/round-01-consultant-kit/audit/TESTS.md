# Verification record · 29 December 2026

## Performed here

| Check | Result |
| --- | --- |
| Read the user's handoff and both relevant repositories | Consultation snapshot 15bb395 and historical project 4f29b26. The original A-101 raster in both sources has the same Git blob. |
| Re-run November proof computation on its saved scene | 96.0% of detected dividers covered within 2 px. The restored scene and DXF have incompatible Y calibration. The DXF has 839 LINE entities. |
| Rebuild the December standalone script | Succeeded locally under both 0.8.4 and the task environment's 0.8.4.post1. This is a developer replay, not a new competition evaluation. |
| Independent IFC reopening | 314 elements. EXPRESS returned zero messages. Among other issues, all 128 cabinets have the same width, six labeled row positions disagree and seven overlaps are 0.15 mm. |
| Fresh drawing preflight | Seven PNGs reviewed visually. Nineteen manual view boxes. Four overlapping tile cores per sheet, 2,535 raw OCR candidates, 686 below 80 on the OCR confidence scale. A token can be a fragment or noise. No assertion of exhaustive text recovery. |
| Trace and export | 2,556 provisional line segments. All nineteen DXF exports reopened. Every endpoint matched its pixel data after the local origin and Y conversion. The corresponding SVG counts and proof image sizes also matched. |
| Interactive review | Headless Chromium at 390 × 860. All six row selections, all seven sheets, swap controls, checkerboards, word mode and one SVG download worked. No JavaScript errors. |
| Candidate environment | Fresh Python 3.12 environment using entry/requirements.txt. The offline regression suite passed 15 tests. The scripted protocol test made 27 model requests through the local HTTP fixture, exercised two independent jobs and refused a premature finish and a wrong draft. Only the corrected bytes were published through the test transport. |
| Local checkpoint | First synthetic read made four calls, identical retry made zero new calls, one changed pixel required four new calls. |
| Historical rejection test | The Desk read-back path ran the unmodified prior script in an isolated directory. With the operator's development contract it rejected the cabinet mix, water connectivity and pipe overlaps. |
| Clean candidate preparation | Whitelisted entry files copied into a separate local directory. Git whitespace checks passed. The consultation kit accepted the manifest via kit validate. |
| Full competition preflight | kit check passed the YAML stage and stopped at model configuration. MODEL_PROXY_URL and MODEL_PROXY_KEY were unset. No Docker CLI or daemon socket was available in this workspace. No live sponsored session, official artifacts or new benchmark score. |

The HTTP fixture supplies model answers deterministically. It tests the transport and control flow. It cannot predict how a real model interprets a sheet. The 14 pairwise stack flags in diagnostic.json are broad geometric candidates, including repeated encounters. The supplied grade grouped them into two reported violations. The strict geometric contact test intentionally distinguishes a gap from a connection. Neither the diagnostic nor the provisional wire scores are a contest evaluator.

## Running the local tools

Start at the bundle root with the test environment active. The offline suite requires the candidate dependencies only. The optional OCR preflight also needs a Tesseract executable. The optional IFC replay needs a separate task interpreter with its pinned requirements. The private replay script contains dev-specific facts. Keep QA outside the clean entry at all times.

```bash
bash qa/run.sh
export PYTHONPATH="$PWD/entry"
export OMP_THREAD_LIMIT=1
python3 qa/read_local.py "$PUBLIC_SHEETS" "$NEW_OCR_FOLDER" qa/regions.json
mkdir -p "$NEW_AUDIT_FOLDER"
"$IFC_PYTHON" qa/replay.py "$PREVIOUS_IFC" "$NEW_AUDIT_FOLDER"
```

The development-only multimodal option below sends only the specified authorized sheet to the locally configured model route. This may incur cost. Use it only in an approved environment with MODEL_NAME, MODEL_BASE_URL and MODEL_API_KEY set privately. Its records and all six comparisons per drawing remain in the local development cache. A different input, model, endpoint or reader version creates a new cache record. It has never been wired into a hidden task or competition entry.

```bash
PYTHONPATH="$PWD/entry" python3 qa/save_read.py "$PRIVATE_DEV_CACHE" "$PUBLIC_DRAWING"
```

The browser review is already generated. The optional source generator assumes the original November scene under a separate sibling scratch-ple/exam400k/avsc/output checkout and a local readback.json. Run the optional browser test from the extracted root with `python3 qa/ui.py` after installing Playwright and setting CHROMIUM to the Chromium binary. To check the included vector sets, use `python3 qa/check_exports.py audit/preflight` with ezdxf and Pillow installed. Those tools are unnecessary to open the review or run the entry.

## Boundaries of this candidate

- The operator preflight uses human-reviewed region boxes and Tesseract. The candidate invokes its declared model for indexing, region text, checks and trade work. That live route is untested. It has an initial OpenCV straight-line extractor. Curves, obscured lines, complex symbols, rotated photographs and crowded text need additional work. A failed proof must not be treated as approved.
- Coverage and precision compare against retained ink after masking. They are diagnostic. The vision reviewer can classify residual drafting marks, and can misclassify them. The physical transform is restricted to rectified views and requires distinct checks on both axes. The example DXFs are unitless.
- The scheduler checks packet shape, known record IDs, declared counts, dependencies and review binding. A reference ID alone cannot establish that a model interpreted the source correctly. The lead still defines scope. Missing a requirement upstream can leave a hole. Source relevance, exact text agreement and applicability of engineering requirements still depend partly on model judgment.
- The IFC reader checks orthogonal box geometry, quantities, class fields, dimensional anchors, connectivity, entry proximity and optional vertical stack separation from a source-derived contract. It does not solve system design, directional flow, arbitrary solids, all obstruction rules, full code compliance or every property set. It is not a substitute for professional review. The candidate does not include a precomputed routing answer.
- Document tools support basic PDF pages, text, spreadsheets, XML, office packages and ZIP inventories. They do not recalculate spreadsheet formulas, verify every rendered page, or support every possible MCP tool. Test real application servers and judge-visible files.
- Fresh model contexts isolate conversations. The same model can repeat a common mistake. Only the assembly role is offered Python execution and explicit staged writes. The external task container remains the isolation boundary. Python in it has its own file permissions. The staging policy and tool filters are not an operating-system sandbox. Multi-file publication is verified file by file, not transactional.
- Development checkpointing is scoped to the drawing reader. Live runs use task-local state, bounded requests and transient retries. A dead server process loses its in-memory session. There is no unattended cross-host supervisor, browser sign-in or paid run scheduled here.
