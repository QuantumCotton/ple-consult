# Competition facts, verified December 29, 2026

Sources: kaggle.com/competitions/physical-engineerings-last-exam/overview/timeline (via search snippet; the page itself is JavaScript-only), ple-bench.com/competition, ple-bench.com/competition/agents, aicontest.info mirror. Where they differ, Kaggle wins.

## Timeline (all 11:59 PM UTC)

- November 9, 2026 — start.
- **January 5, 2027 — final submission deadline.** All Kaggle Writeups and the committed GitHub repository (with dev-set `artifacts/`) must be in by this date. You can un-submit, edit and re-submit until the deadline; un-submitted drafts are not judged.
- January 19, 2027 — Stage 1 writeup judging complete; Top 100 finalists advance to Stage 2.
- January 26, 2027 — Stage 2 (56 hidden tasks) evaluation complete; winners announced.

## Prizes

1st $250K, 2nd $100K, 3rd $50K — for top submissions considering both performance and cost.

## What is submitted

1. One Kaggle Writeup, **at most 2,000 words**, covering the five Stage 1 criteria, with a Media Gallery cover image and **three figures**: an architecture diagram, a score-vs-cost plot, and a failure breakdown on the 29 dev tasks. The GitHub repository URL goes under Project Links and the **40-character commit SHA at the top** of the writeup.
2. The GitHub repository, one commit: harness, `submission.yaml`, `artifacts/` from `eval/run.py` on the 29 dev tasks. Start from the kit's `submission-template` or one of the sample harnesses (`pi-opus`, `hermes-opus`, `agy-gemini`).

Checks before commit: `uv run python -m kit check <entry>`, `uv run python eval/run.py <entry>`, `uv run python -m kit artifacts <entry>`.

## Standing of the field

The organizers state that all frontier models and harness combinations score below 50% on the private test set.
