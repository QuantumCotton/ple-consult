"""Compute the certified bounds for the three simulation-anchored objectives.

Run at build time (the results are written into truth.json "bounds") so a grading call does not repeat
an exhaustive search.  The grader falls back to computing them live if the key is absent, so the two can never
disagree silently.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grading import sim_checks as sk  # noqa: E402


def compute() -> dict:
    return {"copper": round(sk.copper_bound(), 6),
            "lighting": round(sk.lighting_power_bound(), 6),
            "steps": sk.step_bound()}


if __name__ == "__main__":
    print(compute())
