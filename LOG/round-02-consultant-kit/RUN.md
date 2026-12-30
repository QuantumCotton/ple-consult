# Run the Round 02 handoff

Keep this development bundle separate from the working harness. All commands assume Linux or WSL2, Bash, Python 3.12 and uv. Operate only on public development inputs. Read README.md first.

## Fetch the private branch without switching your current checkout

From an existing authorized exam400k checkout, run the following. If using the single-file backup, follow its header instead, then enter the extracted directory.

```bash
set -euo pipefail
git fetch origin refs/heads/prometheus-ple
handoff=$(mktemp -d)
git archive FETCH_HEAD:handoff/ple-round-02 | tar -x -C "$handoff"
cd "$handoff"
sha256sum --quiet -c SHA256SUMS
```

## Check without any model calls

Run in the handoff root. The installation needs an available Python package source. The tests run locally and do not need keys. Set KIT to the evaluation kit checkout. Set SHEETS to the original public input directory with all seven PNGs.

```bash
set -euo pipefail
export R2="$PWD"
export WORK="$(mktemp -d)"
export PYTHONDONTWRITEBYTECODE=1
uv venv --python 3.12 "$WORK/venv"
source "$WORK/venv/bin/activate"
uv pip install -r entry/requirements.txt
bash qa/run.sh
bash qa/prepare.sh "$WORK/clean"
bash qa/prepare_probe.sh "$WORK/probe"
(cd "$KIT" && uv run python -m kit validate "$WORK/clean")
(cd "$KIT" && uv run python -m kit validate "$WORK/probe")
PYTHONPATH="$R2/entry" python3 qa/proof.py evidence/offline-journal.txt "$WORK/offline" "$SHEETS"/*.png
```

Open `evidence/wire-review.html` locally for the phone-friendly before/after view. Open `$WORK/offline/output/proof/index.json` for all 19 regenerated proof sets. These use the original manual crop boxes and OCR. No model evaluated them. The journal uses source pixel hashes, not any secret path or access key.

To check DXFs as well, install ezdxf in the development test environment only. The optional comparison requires the complete original Round 1 baseline from the private kit or extracted text attachment. The public expanded snapshot at 8caaa69 omits the two key-plan sets. Set BASELINE to the complete `audit/preflight` directory.

```bash
uv pip install ezdxf
python3 qa/check_exports.py "$WORK/offline/output/proof"
PYTHONPATH="$R2/entry" python3 qa/compare.py "$SHEETS" "$BASELINE" "$WORK/recheck"
```

## Smoke and one public pilot

These commands make live requests and can incur charges. Use them only on an authorized runner with a working Docker daemon, approved budget, loaded public tasks and an external LOCAL_ENV. The clean candidate uses the official sponsored route. Check the stage results individually. A clean candidate prepared without exported runs cannot yet pass the artifact review.

```bash
(cd "$KIT" && uv run python -m kit check "$WORK/clean" --env-file "$LOCAL_ENV")
```

Before the drawing pilot, verify model, build, listen, smoke and MCP results. If the checks do not pass, report failures before proceeding. The pilot uses the extra development wrapper in a **separate** checkout. Set TASKS_DIR to your public tasks directory. If using the kit's dataset retrieval instead, omit the tasks-dir option. Input PNGs for recovery must match the drawing pixels in the trial. Start with one attempt.

```bash
cd "$R2"
PYTHONPATH="$R2/entry" python3 qa/pilot.py \
  --kit "$KIT" --probe "$WORK/probe" --env-file "$LOCAL_ENV" \
  --task data-hall-mep-routing --tasks-dir "$TASKS_DIR" \
  --sheets "$SHEETS" --out "$WORK/pilot"
```

The wrapper passes `--no-export`, preserves the evaluator's return code, and attempts recovery even on a nonzero return. Look in `$WORK/pilot/output/proof/`, `$WORK/pilot/calls.json` and `$WORK/pilot/trial/`. A partial-task run may exit nonzero. Inspect trial status separately. A marked proof log must exist. Missing or truncated data cannot be recovered from the original Round 1 log.

For manual recovery from a new probe log, set SERVE_LOG to that trial's serve.log. For an optional GLM comparison prepare a fresh development copy with the key-free dev YAML as the second argument to `prepare_probe.sh`. Only model and endpoint settings are transferred. Keep runtime keys in a separate external file and never include the former response-head logger. Neither probe is for submission.

```bash
PYTHONPATH="$R2/entry" python3 qa/proof.py "$SERVE_LOG" "$WORK/recovered" "$SHEETS"/*.png
bash qa/prepare_probe.sh "$WORK/glm-probe" "$DEV_YAML"
```

An optional standalone public PNG read runs without the evaluator and uses the model settings already provided privately to the process. It writes each proof before inspection under a cached revision folder ending in `output/proof/`. It can incur charges. Its cache is for development only.

```bash
PYTHONPATH="$R2/entry" python3 qa/save_read.py "$WORK/local-read" "$SHEETS/A-101.png"
```

## Scope and checks

- Use only the 15 files from `qa/prepare.sh` for the clean candidate. Keep QA, historical data, evidence, model logs, probes and private configuration out. Run the clean entry afresh when generating official artifacts.
- The local 29-test suite includes the original regressions adapted to the new reviewer contract plus timeout, budget, retry, mask, critical-feature, receipt and smoke checks. The public pilot wrapper was tested against a simulated evaluator returning a failure code. No live model, Docker trial, MCP check or new benchmark result was generated here.
- The only changed candidate modules from the Round 1 entry are `gateway.py`, `reader.py`, `serve.py` and `wire.py`. The manifest remains on Gemini. Use the included clean copy. Do not overlay an unknown local gateway or overwrite an existing checkout.
