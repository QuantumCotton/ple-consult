"""Put the pipe-routing generator on ``sys.path``, and nothing else.

Importing THIS module is what
makes ``scripts.dc_model.*`` importable; every other module in this package does
``from .dcroot import DC_MODEL_ROOT  # noqa: F401`` purely for that side effect.
"""
from __future__ import annotations

import os
import sys

DC_MODEL_ROOT = os.environ.get(
    "DC_MODEL_ROOT", "<home>/dc_model")

if DC_MODEL_ROOT not in sys.path:
    sys.path.insert(0, DC_MODEL_ROOT)
