# How the benchmark works — the operating summary

Written by Prometheus, Dec 28, 2026, from the kit's own documents and code, all of which are in `07-benchmark/kit/` (the public Google Research kit, Apache 2.0, as cloned to our clean room). Where this page and a kit file disagree, the kit file wins.

## What it is

Physical Engineering's Last Exam (PLE): 85 tasks of real engineering work across structural, civil, electrical and mechanical disciplines. Each task runs in an isolated container and asks for a project deliverable — a calculation package, design review, drawing, IFC model, or technical memo — graded 0 to 1 by automated checks, an LLM rubric judge, or both. 29 tasks are public (the dev set, graders included); 56 are hidden (the test set). Paper: arxiv.org/abs/2610.30537. Site: ple-bench.com. Kit: github.com/google-research/ple. Dataset: huggingface.co/datasets/google/physical-engineerings-last-exam (gated; accept terms, use a read token).

## What an entry is

One GitHub commit of a repository holding, at its root:

- `submission.yaml` — `name` (2–39 chars, a-z 0-9 and -), `model_api` (one of the eleven Google-sponsored `google-cloud/<id>` models), optional `install` (runs once at build time as root with internet), required `serve` (starts the WebSocket server on `$PORT`), optional `env` for non-secret settings. No API keys anywhere in the entry: the server reads the model's URL and key from `MODEL_*` / `OPENAI_*` environment variables.
- `serve.py` — the harness. Any language; a WebSocket server that receives the task prompt and drives the task container.
- `artifacts/` — what the harness produced when `eval/run.py` ran it on the 29 dev tasks: per task, `final_message.md` and `files/<container path>` for every deliverable it created or changed, plus `manifest.json` with a digest of the harness that made them. The dev score is the grade of this folder; a task without usable artifacts scores 0.

The harness must call the model it declares. Our development runs use our own keys (legal); the submission must name and use a `google-cloud/*` model.

## How a task runs

Three containers: **your server** (2 CPUs, 4 GB, must accept the WebSocket within 120 s), an **egress proxy** that lets the server reach only its model's endpoint, and the **task container** (no network; 2–4 CPUs, 4–12 GB) that holds the project files. The evaluator opens the WebSocket, sends `{"type": "task", ...}` with the prompt and limits, and the harness works through a small JSON request/reply protocol:

| Request | Returns |
|---|---|
| `exec` — a shell command in the task container, with a timeout | `exit_code`, `output`, `truncated`, `timed_out` |
| `read_file` / `write_file` — base64 content | `ok`, `size`, `truncated` |
| `http` — a request to one of the task's local MCP servers (documents, spreadsheets, email, CAD) on localhost | `status`, `headers`, `body_b64` |

One-way messages: `log`, `usage` (token usage per model call), `done` (finishes; `final_message` goes to the grader), `error`. The harness tracks `limits.agent_timeout_sec` and must finish before it: **6 hours per task**. A crash, protocol violation, timeout, or an invalid model request (e.g. a 400) counts as the task's outcome; deliverables already written are still graded. Provider-hosted tools (web search, code execution, file search) are rejected with 400 — everything runs through function tools inside the task container. Full detail: `07-benchmark/kit/docs/protocol.md` and `kit/kit/README.md` (container contract, build and limits).

## The models

Eleven: Gemini 4 Argon / Carbon / Neon / Hydrogen, Gemini 3.8 Flash, Gemini 3.1 Pro (preview), Claude Opus 5.5, gpt-oss-120b, GLM 5.2, Gemma 4 26B, Llama 4 Maverick — all over OpenAI Chat Completions (plus native APIs for Claude and Gemini). Reasoning effort defaults to the model's maximum unless set explicitly. Streaming and generous timeouts matter: reasoning models can think silently for minutes. Details and per-model quirks: `07-benchmark/kit/docs/models.md`.

## How it is graded

- `checks` (12 dev tasks): programmatic, no network. Tasks graded on constraints and a design objective score each item `s = 0.4·p + 0.6·G·O'` — `p` the fraction of constraints met, `G` 1 only if every hard constraint holds, `O'` the objective against a certified bound and a naive baseline. Task 1 (data-hall-mep-routing) uses its own formula: schema gate → clash gate → connectivity gate, each 0 if failed, then `compliance × min(1, L_opt / L_yours)`.
- `rubric` (14 dev tasks): an LLM judge scores the deliverable against an expert rubric. The leaderboard judge is Claude Opus 5.5; local runs use the judge you configure, so local rubric scores vary by a few points.
- `checks-judge` (3 dev tasks): programmatic checks that also query the judge on parts of the deliverable.
- A run's score is the mean across the set; a missing task is 0.

## Fair play (organizers may disqualify)

No hard-coded answers or task detection. The harness must never read or use the dev-set graders or reference files (they are public only so you can grade locally). The harness must not read its own `artifacts/` at build or run time. No bypassing the egress proxy; no other hosts; no inspecting grading scripts; no tampering with containers. Never publish the prompts or files of the hidden test tasks.

## Running the dev set locally (what we still have to stand up)

Docker (about 10 GB free), `uv`, Harbor 0.20.0 with websockets, an HF read token, a model proxy for the google-cloud models (LiteLLM backed by Vertex AI in your own Google Cloud project, or any OpenAI-compatible proxy serving those names), and a judge for the rubric tasks. Then `uv run python -m kit check <entry>` (build, smoke test, artifact review, ends with `ready to submit`) and `uv run python eval/run.py <entry>` (runs the 29 tasks and exports `artifacts/`). The 12 rubric tasks need world images of about 17 GB each, pre-built once (at least an hour). Sizes: a deliverable file up to 95 MiB, a task folder 256 MiB, the whole `artifacts/` 512 MiB and 10,000 files, the repository with history 1 GiB. Everything in `07-benchmark/kit/docs/artifacts.md` and `kit/eval/README.md`.

## The 29 dev tasks

One line each, with grading type and time limit (360 minutes for all), in `07-benchmark/kit/eval/README.md#the-dev-set`. Every task's own `instruction.md` (the exact prompt the harness receives), its `task.toml`, its Dockerfile and its graders are in `07-benchmark/tasks/<id>/`. Input worlds are included in full for the eight small tasks and listed file by file (`INPUT-MANIFEST.txt`) for the rest; any file is available on request.

## Where we stand against this

| Requirement | Us |
|---|---|
| A harness as a WebSocket server calling a declared `google-cloud/*` model | Not built. We have a local runner (`03-our-harness/runner.py`) that drives the org on our own keys; it is not yet the serve container |
| The reading method as a toolbox in the agent's workspace | Done — `tools/sheetkit`, pure numpy, self-test passes |
| An org with real handoffs and an enforced verifier gate | Designed; the gate is being built. The v2 run had zero handoffs |
| `artifacts/` on the 29 dev tasks | None. 16 old unmeasured deliverables, 12 never delivered, 3 locally graded at 0.0 |
| Docker + Harbor + proxy + judge somewhere | Not yet. No Docker on Atlas; the rig route was refused; WSL2 on the rig is the plan |
| A repository passing `kit check` with a LICENSE | Not yet |
