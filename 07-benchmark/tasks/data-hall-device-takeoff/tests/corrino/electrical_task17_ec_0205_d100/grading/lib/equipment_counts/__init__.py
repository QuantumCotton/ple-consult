"""Equipment counts -- electrical task #17, "Counting devices from a drawing set".

The six members of ``taskgen.interface.Generator``, plus the optional
``audit``. Every implementation is a lazily imported submodule, and NO
submodule is named after an interface member: ``check_generator`` refuses that
layout outright, because a module named ``sample.py`` replaces ``sample`` on
first import and every call after the first raises ``'module' object is not
callable``. Hence ``sampler``, ``optimum``, ``corpus``, ``deliverable``,
``grader`` -- and ``deriver``, never ``audit``, because ``audit`` is an
OPTIONAL member and ``check_generator`` refuses that name too.

The solution is solved once and memoised on the truth, so ``bound()``,
``gold()`` and ``grade()`` cannot disagree about what the answer is.

**What this family measures, said plainly**: reading a drawing
against its legend, and applying an installation specification to a location.
The reading half is the gate; the specification half is the objective. Neither
half is layout design.
"""
from __future__ import annotations

from typing import Any

from taskgen.interface import Deliverable, Family, Instance, Report, WorldFiles

from . import criteria

_HARD = set(criteria.HARD)

FAMILIES: list[Family] = [
    Family(id=c.id, title=c.title, hard=c.hard,
           source=(c.source if c.provenance != "ours" else f"OURS -- {c.source}"),
           statement=c.text)
    for c in criteria.CLAUSES
]


def _solved(instance: Instance) -> dict:
    if "solution" not in instance.truth:
        from .optimum import solve
        instance.truth["solution"] = solve(instance.truth)
    return instance.truth["solution"]


def sample(seed: int, dials: dict[str, Any]) -> Instance:
    from .sampler import sample as _sample
    return _sample(seed, dials)


def bound(instance: Instance) -> float:
    return float(_solved(instance)["bound"])


def package(instance: Instance) -> WorldFiles:
    _solved(instance)
    from .corpus import package as _package
    return _package(instance)


def gold(instance: Instance) -> Deliverable:
    _solved(instance)
    from .deliverable import write_gold
    return write_gold(instance, FAMILIES)


def audit(instance: Instance, world: WorldFiles) -> dict:
    """The determinacy check, run at build
    time rather than claimed.

    An independent reader re-derives every count, every location-matrix cell,
    every unresolved mark and every unused mark FROM THE SHIPPED BYTES ALONE --
    exactly, not within tolerance -- and the build fails rather than shipping a
    corpus that has stopped determining its own answer.

    NOTE the module is ``deriver``, not ``audit``: a submodule named after an
    interface member replaces the member on first import, which is the failure
    ``check_generator`` refuses for the six required members and for this
    one too.
    """
    _solved(instance)
    from .deriver import report
    return report(instance, world)


def grade(candidate: Deliverable, instance: Instance) -> Report:
    from .grader import grade as _grade
    return _grade(candidate, instance, FAMILIES)
