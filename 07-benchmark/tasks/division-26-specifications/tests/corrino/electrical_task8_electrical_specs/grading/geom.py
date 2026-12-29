"""Replay the frozen coordination-model geometry (grading/data/geometry.json) under the API `sim_core` expects.

This is the grading tree's stand-in for the builder's `bim_model`: same names, same units, no dependency on the
builder's directory.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

_G = json.loads((Path(__file__).resolve().parent / "data" / "geometry.json").read_text())

STOREYS = {k: tuple(v) for k, v in _G["storeys"].items()}
BUILDING_X = _G["building"]["x"]
BUILDING_Y = _G["building"]["y"]
CONDUIT = {k: tuple(v) for k, v in _G["conduit"].items()}
FEEDER_RUN = {k: tuple(v) for k, v in _G["feeder_run"].items()}
_LEN = _G["route_length_ft"]
UTILITY = _G["utility"]
BUSES = _G["buses"]
STD_SCCR = {int(k): v for k, v in _G["std_sccr"].items()}


@dataclass
class Space:
    number: str
    name: str
    storey: str
    x: float
    y: float
    w: float
    d: float
    ceiling: float
    kind: str
    lum_type: str = ""
    rows: int = 0
    cols: int = 0
    mounting: str = "recessed"
    drop_ft: float = 0.0

    @property
    def area(self) -> float:
        return self.w * self.d

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.d / 2

    @property
    def elev(self) -> float:
        return STOREYS[self.storey][0]

    @property
    def lum_z(self) -> float:
        return self.ceiling - self.drop_ft

    def luminaire_xy(self) -> list[tuple[float, float]]:
        pts = []
        for r in range(self.rows):
            for c in range(self.cols):
                pts.append((round(self.x + self.w * (c + 0.5) / self.cols, 3),
                            round(self.y + self.d * (r + 0.5) / self.rows, 3)))
        return pts

    @property
    def qty(self) -> int:
        return self.rows * self.cols


SPACES = [Space(**s) for s in _G["spaces"]]
SPACEMAP = {s.number: s for s in SPACES}


def route_length_ft(feeder: str) -> float:
    return _LEN[feeder]
