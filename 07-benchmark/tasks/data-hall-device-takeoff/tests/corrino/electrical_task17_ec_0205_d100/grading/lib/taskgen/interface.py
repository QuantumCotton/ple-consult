"""What every task generator must provide. THE contract between a family and taskgen.

A family is a Python package that exposes
the six members of :class:`Generator`. The builder calls them in a fixed
order for every instance a recipe names and never sees a hillside, a data hall or
a drawing -- it sees an :class:`Instance`, some bytes, and a :class:`Report`. A
generator, in turn, never sees a folder path: the writer owns the layout.

A Protocol makes a missing or mis-typed member fail at import.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class Family:
    """One constraint family: the hard/soft split and the source clause live here and nowhere
    else."""
    id: str                  # e.g. "F02_pad_freeboard", "L-02"
    title: str
    hard: bool
    source: str              # the document and clause it traces to, or "ours (provisional)"
    statement: str = ""      # one line, in plain words


@dataclass
class Instance:
    """The hidden truth AND the world, for one seed. Everything downstream is a
    function of this object, so it is the only thing a regenerate shim needs."""
    id: str
    seed: int
    dials: dict[str, Any]
    truth: dict[str, Any]              # answer key inputs; never reaches world_files
    world_spec: dict[str, Any]         # what package() needs to derive the corpus
    notes: list[str] = field(default_factory=list)


#: The four provenance classes, and what each one CLAIMS. The words are the
#: contract the corpus code is held against.
#:
#:
#:   ``real``        a real document shipped verbatim, with its URL and sha256.
#:                   The bytes are a third party's.
#:   ``real_values`` a document WE generated, in a real document format, in
#:                   which every value printed comes from a cited real source.
#:   ``generated``   a document whose content is our model's -- geometry or
#:                   schedules derived from the sampled instance -- with the
#:                   FORMAT following a real standard.
#:   ``mixed``       real values with some fabricated ones. Every fabricated
#:                   field must be named in ``fabricated``.
PROVENANCE_CLASSES = ("real", "real_values", "generated", "mixed")

#: How each class reads, one sentence each, so the legend and the table say
#: the
#: same thing and neither is typed twice.
PROVENANCE_LEGEND = {
    "real": "A real document, shipped verbatim. Its URL and sha256 are in the sources table.",
    "real_values": "We generated the document, in a real document format; every value "
                   "printed on it comes from a cited real source.",
    "generated": "The content is ours -- geometry or schedules derived from the sampled "
                 "instance -- drawn or written to a real document standard.",
    "mixed": "Real values with some fabricated ones. Every fabricated value is named.",
}


@dataclass
class SourceRow:
    """One row of a sources licensing table, in the columns: file, URL/origin, licence, access date, sha256
    -- plus the three PROVENANCE columns, which say what is real and what we
    made up.

    The licensing columns answer "may we ship this"; the provenance columns
    answer "is any of it true". They are different questions and a file can pass
    one and fail the other: a luminaire cut sheet we generated is ours to ship
    and carries a manufacturer's measured lumens, and that is worth saying.
    """
    file: str
    url: str                 # a URL, or "generated"
    licence: str
    accessed: str            # ISO date
    sha256: str = ""         # filled by the writer for generated files
    #: one of PROVENANCE_CLASSES. Left empty, a row with a real URL defaults to
    #: "real"; a row whose url is "generated" FAILS the write, which is what
    #: forces every family to classify every file it makes.
    provenance: str = ""
    #: one sentence: where the real values, or the format, come from -- citing
    #: the source document BY NAME.
    basis: str = ""
    #: one entry per fabricated field or value, naming it and why it is ours.
    #: Required non-empty for "mixed"; must be empty for every other class.
    fabricated: list[str] = field(default_factory=list)


def check_sources(rows: list[SourceRow]) -> list[str]:
    """Default what can be defaulted, then return every problem by row.

    Called by the writer before a single file is emitted. The rule that matters
    is the last one: a ``generated`` row with no provenance set is an error, not
    a default, because a silent default is exactly how a corpus of invented
    numbers comes to be described as a corpus of real ones.
    """
    problems = []
    for s in rows:
        if not s.provenance:
            if s.url and s.url != "generated":
                # a row that names a URL and a hash is a document we did not
                # write; "real" is the only thing it can be
                s.provenance = "real"
            else:
                problems.append(
                    f"{s.file}: url is 'generated' and no provenance is set. Classify it "
                    f"as one of {', '.join(PROVENANCE_CLASSES)} in the family's package().")
                continue
        if s.provenance not in PROVENANCE_CLASSES:
            problems.append(f"{s.file}: provenance {s.provenance!r} is not one of "
                            f"{', '.join(PROVENANCE_CLASSES)}")
            continue
        if not s.basis:
            problems.append(f"{s.file}: provenance {s.provenance!r} with no basis. One "
                            f"sentence, naming the source document.")
        if s.provenance == "mixed" and not s.fabricated:
            problems.append(f"{s.file}: provenance 'mixed' with an empty fabricated list. "
                            f"Name every fabricated value, or the row is not mixed.")
        if s.provenance != "mixed" and s.fabricated:
            problems.append(f"{s.file}: provenance {s.provenance!r} carries a fabricated "
                            f"list ({len(s.fabricated)} entries). Only 'mixed' may.")
    return problems


def provenance_counts(rows: list[SourceRow]) -> dict[str, int]:
    """``{class: n}`` over every class, zeros included, in declaration order --
    so a count line reads the same on every task whatever a family happens to
    have."""
    return {k: sum(1 for s in rows if s.provenance == k) for k in PROVENANCE_CLASSES}


@dataclass
class WorldFiles:
    """The corpus the solver sees -- exactly these bytes and only these."""
    files: dict[str, bytes]            # relative path -> content
    sources: list[SourceRow]


@dataclass
class Deliverable:
    """A submission: the gold's, or a candidate's. Path is relative to the
    workspace, e.g. ``output/submission.zip``."""
    files: dict[str, bytes]


@dataclass
class Report:
    """What the frozen grader says about one deliverable. ``combined_score`` and
    ``valid`` are what the harness reads; the rest is the record."""
    combined_score: float
    valid: bool
    satisfied: dict[str, bool]         # family id -> engineering check passed
    cited: dict[str, bool]             # family id -> register cited it
    objective: dict[str, Any] = field(default_factory=dict)   # cost, bound, O ...
    exec_status: str = "OK"
    notes: list[str] = field(default_factory=list)


@runtime_checkable
class Generator(Protocol):
    """The six members. ``FAMILIES`` is data; the rest are pure functions of an
    Instance, which is what lets ``build.py`` treat every family identically."""

    FAMILIES: list[Family]

    def sample(self, seed: int, dials: dict[str, Any]) -> Instance: ...

    def bound(self, instance: Instance) -> float:
        """The certified optimum. Prefer a relaxation to an enumeration -- an
        enumerable discrete optimum is reachable, and reachable optima saturate."""
        ...

    def package(self, instance: Instance) -> WorldFiles:
        """Derive the corpus FROM the truth. Lossy by design."""
        ...

    def gold(self, instance: Instance) -> Deliverable:
        """The answer key's own submission, produced by the same forward model
        the grader uses."""
        ...

    def grade(self, candidate: Deliverable, instance: Instance) -> Report:
        """The frozen grader. Host-side, no network, never raises on hostile
        input -- a grader that raises at 3am is a grader that scored nothing."""
        ...


REQUIRED_MEMBERS = ("FAMILIES", "sample", "bound", "package", "gold", "grade")
#: Members a family MAY expose. They are not required, but a submodule named
#: after one shadows it exactly as it shadows a required member.


#:
#:   ``audit(instance, world) -> {name: bytes}``   the deriver report
#:   ``sweep() -> SweepRecord``                    the document pass, recorded
#:   ``dispersal(instance, world) -> [DispersalRow]``  where each graded value
#:                                                 is printed, and on whose
#:                                                 authority it is printed there
#:
#: A family missing ``sweep`` or ``dispersal`` builds with a WARNING naming the
#: missing piece; a family that HAS one and gets
#: it wrong fails the build.
OPTIONAL_MEMBERS = ("audit", "sweep", "dispersal")


def check_generator(mod) -> list[str]:
    """Every member missing from a would-be generator, by name. Called at import
    so a family that forgot ``bound`` fails before a single folder is written."""
    missing = [m for m in REQUIRED_MEMBERS if not hasattr(mod, m)]
    # A submodule named like a member REPLACES it on first import, so the first
    
    # call works and every later one raises "'module' object is not
    # callable". Refuse the layout outright.
    import pathlib as _pl
    pkg_dir = _pl.Path(getattr(mod, "__file__", "") or "").parent
    if pkg_dir.is_dir():
        clash = [m for m in REQUIRED_MEMBERS + OPTIONAL_MEMBERS if (pkg_dir / f"{m}.py").exists()]
        if clash:
            missing.append(f"submodule(s) {clash} would shadow the member(s) of the same "
                           f"name -- rename the file(s)")
    if not missing:
        fams = getattr(mod, "FAMILIES")
        if not isinstance(fams, list) or not all(isinstance(f, Family) for f in fams):
            missing.append("FAMILIES (must be a list[Family])")
        elif len(fams) < 10:
            # Floor 10, target 20: a hard stop here,
            # because a family under the floor
            # is a design problem to fix before generating, not after.
            missing.append(f"FAMILIES has {len(fams)}; the floor is 10")
    return missing


# ---------------------------------------------------------------------------
# THE SOURCE SWEEP
#
# The rule this implements: real documents and real values wherever they exist,
# and invent only after an exhaustive sweep has RECORDED what was tried. The
# record is the artefact. A family that invents a value without a sweep row
# saying which source classes were swept, by which retrieval route, and what
# each returned, is asserting "nothing exists" from memory.


# ---------------------------------------------------------------------------

#: The source classes a document pass MUST sweep,
#: and the retrieval route each is swept by. A family whose sweep has no row
#: for one of these has not swept it -- silence is not a negative result.

SOURCE_CLASSES = {
    "governing_regulation":
        "the federal regulations that govern, through the eCFR API "
        "(ecfr.gov/api/versioner/v1) rather than a PDF of a printed title",
    "state_administrative_rule":
        "the state's administrative rules and statutes, at the state's own "
        "rule gateway, and through the Internet Archive where it is WAF-gated",
    "agency_pdf_library":
        "the responsible agency's OWN PDF library -- the _docs/ tree behind "
        "the agency's site, which is not the same thing as its rules",
    "ahj_pages":
        "the authority having jurisdiction's own pages, in EVERY dated "
        "capture, because a superseded capture is a real document and a "
        "current one is a determination",
    "standards_agency":
        "state and federal standards agencies, through their DSpace REST and "
        "bitstream endpoints or their open APIs, not their JS-gated item pages",
    "internet_archive":
        "the Internet Archive route for hosts that refuse this network "
        "(archive.org/wayback/available, then web.archive.org/web/<ts>/<url>)",
    "plan_room":
        "agency plan rooms and public bid sets, for exemplar issued sheets -- "
        "how a real package draws and disperses the thing we are generating",
    "manufacturer_library":
        "manufacturers' own literature libraries, for published equipment "
        "dimensions, weights and performance",
    "free_standard_edition":
        "free and lawful editions of paid standards -- law.resource.org "
        "publishes standards incorporated by reference into US law",
}

#: What a swept source is FOR, once found. The first two are the only verdicts
#: that put bytes or a citation behind a graded value; the last two are the
#: record of a gap.
SWEEP_VERDICTS = ("ship_whole", "cite", "access_needed", "invented_after_sweep",
                  "not_found")

SWEEP_VERDICT_LABEL = {
    "ship_whole": "SHIP WHOLE — the bytes are in world_files/",
    "cite": "CITE — it governs and may not be shipped; named by clause",
    "access_needed": "ACCESS NEEDED — it exists, it is blocked, and here is the block",
    "invented_after_sweep": "INVENTED AFTER SWEEP — ours, because these rows came back empty",
    "not_found": "NOT FOUND — swept by this route and it is not there",
}

#: Verdicts whose row a second agent must re-fetch and re-read before the
#: family may be packaged. A `cite` row is verified by re-reading the quoted
#: clause at the stated page; a `ship_whole` row by re-fetching the bytes.
VERIFIED_VERDICTS = ("ship_whole", "cite")


@dataclass
class SweepRow:
    """One (source class x retrieval route) attempt, and what it returned."""
    source_class: str            # a key of SOURCE_CLASSES (others allowed, noted)
    route: str                   # the exact route: "eCFR API", "Wayback CDX", ...
    target: str                  # what was sought, in words
    tried: str                   # ISO date of the attempt
    found: bool
    verdict: str                 # one of SWEEP_VERDICTS
    url: str = ""                # the URL that worked, or the one that did not
    sha256: str = ""             # of the bytes, where there are bytes
    not_fetched: str = ""        # why there are no bytes; required when sha256 is empty
    values: list[str] = field(default_factory=list)   # what was taken FROM it
    world_file: str = ""         # where it lands under world_files/, if it ships
    note: str = ""
    #: the second agent's marks, per row. Left empty at build; the verifier
    #: fills them and re-signs the record.
    verified_on: str = ""
    discrepancy: str = ""


@dataclass
class SweepRecord:
    """A family's whole document pass, as a machine record.

    Never copied into ``world_files/``:
    telling the solver which documents we swept and what each one gave us is
    the answer key in prose.
    """
    family: str
    prepared_by: str             # the agent or person who ran the pass
    prepared_on: str             # ISO date
    rows: list[SweepRow] = field(default_factory=list)
    #: the SECOND agent's signature. A build refuses a sweep whose ship_whole
    #: and cite rows carry no signature, because an unverified "I fetched it"
    #: is the claim the verifier exists to test.
    verified_by: str = ""
    verified_on: str = ""
    discrepancies: list[str] = field(default_factory=list)
    note: str = ""

    @property
    def verified(self) -> bool:
        return bool(self.verified_by and self.verified_on)


def check_sweep(rec: SweepRecord) -> list[str]:
    """Every problem with the sweep RECORD, by row. Signature not considered."""
    problems: list[str] = []
    if not rec.family:
        problems.append("sweep: no family named")
    if not rec.prepared_by or not rec.prepared_on:
        problems.append("sweep: prepared_by and prepared_on are both required — "
                        "a sweep nobody ran on no date is not a record")
    if not rec.rows:
        problems.append("sweep: no rows. The sweep runs the checklist of "
                        "source classes; an empty sweep asserts "
                        "'nothing exists' from memory")
        return problems
    swept = {r.source_class for r in rec.rows}
    for cls, what in SOURCE_CLASSES.items():
        if cls not in swept:
            problems.append(f"sweep: source class {cls!r} has no row — {what}. "
                            f"Silence is not a negative result; sweep it and "
                            f"record what came back, even if that is nothing.")
    for i, r in enumerate(rec.rows):
        where = f"sweep row {i} ({r.source_class}/{r.route})"
        if r.verdict not in SWEEP_VERDICTS:
            problems.append(f"{where}: verdict {r.verdict!r} is not one of "
                            f"{', '.join(SWEEP_VERDICTS)}")
            continue
        if not r.target:
            problems.append(f"{where}: no target — say what was sought")
        if not r.tried:
            problems.append(f"{where}: no tried date")
        if r.verdict in VERIFIED_VERDICTS:
            if not r.found:
                problems.append(f"{where}: verdict {r.verdict} with found=False")
            if not r.url:
                problems.append(f"{where}: verdict {r.verdict} with no URL")
            if not r.values:
                problems.append(f"{where}: verdict {r.verdict} and nothing was "
                                f"taken from it — then why is it in the sweep?")
        if r.verdict == "ship_whole":
            if not r.sha256:
                problems.append(f"{where}: ship_whole with no sha256")
            if not r.world_file:
                problems.append(f"{where}: ship_whole names no world_file")
        if not r.sha256 and not r.not_fetched:
            problems.append(f"{where}: no sha256 and no reason it was not "
                            f"fetched — one or the other, always")
        if r.verdict == "invented_after_sweep":
            if not r.values:
                problems.append(f"{where}: invented_after_sweep names no value")
            if not r.note:
                problems.append(f"{where}: invented_after_sweep with no note — "
                                f"name the rows that came back empty")
        if r.verdict == "access_needed" and not r.note:
            problems.append(f"{where}: access_needed with no note — record the "
                            f"block (status code, paywall, WAF) so it can be "
                            f"re-tried or bought")
    return problems


def unverified_sweep_rows(rec: SweepRecord,
                          verdicts: tuple[str, ...] = ("ship_whole",)
                          ) -> list[SweepRow]:
    """The rows a second agent has not signed, PER ROW.

    A row is verified when it carries its own ``verified_on``. The record-level
    signature is NOT enough on its own, and that is deliberate: a verifier's
    scope is almost never the whole sweep, and a record signature that silently
    covered every row would let a family claim a check nobody ran. So the
    signature says who looked, and each row says whether it was looked at.

    The default ``verdicts`` is the build gate's: ``ship_whole`` rows are the
    bytes that actually ship, and a package must not be built on bytes nobody
    re-fetched. Pass ``VERIFIED_VERDICTS`` to include the ``cite`` rows, which
    the writer reports as a warning rather than a refusal.
    """
    return [r for r in rec.rows
            if r.verdict in verdicts and not r.verified_on]


def sweep_counts(rec: SweepRecord) -> dict[str, int]:
    """``{verdict: n}`` over every verdict, zeros included, in declared order."""
    return {v: sum(1 for r in rec.rows if r.verdict == v) for v in SWEEP_VERDICTS}


# ---------------------------------------------------------------------------
# THE DISPERSAL LEDGER
#
# The rule this implements: the way values are dispersed across documents must
# be the way a real engineer's package disperses them. A generated corpus that
# is internally consistent can still be a corpus no engineer would recognise --
# every number on one sheet, or a parapet height on the roof plan where a real
# set dimensions it on the building section. The ledger names, per graded
# value, the REAL package that carries that value in that kind of document.
#
# It is a grading-only artefact, kept out
# of every world, because a ledger of where we put each value is a map to
# the answer.
# ---------------------------------------------------------------------------

#: How a value came to be where it is.
#:
#:   ``real document``   the value is printed in a real document we ship whole.
#:                       The placement is not a choice we made.
#:   ``as the exemplar`` the document is ours; the PLACEMENT is copied from a
#:                       named real one, which must be a row of the sweep.
#:   ``ours``            no exemplar was found for this placement and we chose
#:                       it. Stated, with the reason.
PLACEMENTS = ("real document", "as the exemplar", "ours")

PLACEMENT_LEGEND = {
    "real document": "The value is printed in a real document shipped whole; "
                     "nobody placed it, the publisher did.",
    "as the exemplar": "We generated the document; the placement is copied "
                       "from a real package's own sheet or schedule, named.",
    "ours": "No exemplar was found for this placement. It is ours, and the "
            "reason is stated.",
}


@dataclass
class DispersalRow:
    """One graded value or token, and where in the world it is printed."""
    family: str                  # the requirement id that grades it, or "all"
    value: str                   # the value or token, as it is PRINTED
    world_file: str              # path under world_files/
    location: str                # sheet, table, clause, cell -- where on/in it
    placement: str               # one of PLACEMENTS
    exemplar: str = ""           # a path or URL into the sweep record
    note: str = ""

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.family, self.world_file, self.value)


def check_dispersal(rows: list[DispersalRow]) -> list[str]:
    problems = []
    for d in rows:
        where = f"dispersal row {d.family}/{d.world_file}"
        if d.placement not in PLACEMENTS:
            problems.append(f"{where}: placement {d.placement!r} is not one of "
                            f"{', '.join(PLACEMENTS)}")
            continue
        if not d.value:
            problems.append(f"{where}: no value")
        if not d.world_file:
            problems.append(f"{where}: no world file named")
        if not d.location:
            problems.append(f"{where}: no location — name the sheet, table, "
                            f"clause or cell, not just the file")
        if d.placement in ("real document", "as the exemplar") and not d.exemplar:
            problems.append(f"{where}: placement {d.placement!r} with no "
                            f"exemplar. Name the real package and the sheet, "
                            f"as a path or URL into the sweep record.")
        if d.placement == "ours" and not d.note:
            problems.append(f"{where}: placement 'ours' with no note. Say what "
                            f"was looked for and not found.")
    return problems


def dispersal_counts(rows: list[DispersalRow]) -> dict[str, int]:
    return {p: sum(1 for d in rows if d.placement == p) for p in PLACEMENTS}
