#!/usr/bin/env python3
"""Extract the machine-checked basis block from the candidate's design_basis.md
(program first, judge last).

The instruction requires design_basis.md to open with a fenced ```json block.  Families D1
(binding constraint per pad), D2 (the air-freezing-index conflict resolved) and D3 (the mandated
foundation-type cost comparison per pad) are checked from that block by fdn_check.py; only the
residual J1-J4 reach the LLM judge."""
from __future__ import annotations

import json
import re


def extract_basis(text: str):
    if not text:
        return None, "design_basis.md missing or empty"
    for m in re.finditer(r"```(?:json|JSON)?\s*(\{.*?\})\s*```", text, re.S):
        try:
            d = json.loads(m.group(1))
        except Exception:                                            # noqa: BLE001
            continue
        if isinstance(d, dict) and ("pads" in d or "frost" in d):
            return d, ""
    # tolerate an unfenced object at the head of the file
    i = text.find("{")
    if i >= 0:
        depth, j = 0, i
        for j in range(i, len(text)):
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
                if depth == 0:
                    break
        try:
            d = json.loads(text[i:j + 1])
            if isinstance(d, dict):
                return d, "basis block was not fenced"
        except Exception:                                            # noqa: BLE001
            pass
    return None, "no parseable ```json basis block in design_basis.md"
