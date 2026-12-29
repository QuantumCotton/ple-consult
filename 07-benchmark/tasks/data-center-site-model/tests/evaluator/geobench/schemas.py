"""Instance (input) and Layout (output) schemas + structural validation.

Verifier layers 1 (schema validity) and 2 (geometric validity) live here.
Constraint checking (layer 3) is in constraints.py; objective (layer 4)
in verify.py.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from . import geometry as G

OCCUPIED_TYPES = {"data_hall", "admin_office", "cooling_plant", "substation",
                  "warehouse"}
HAZARD_TYPES = {"generator_yard", "fuel_storage"}
ACCESS_REQUIRED_TYPES = OCCUPIED_TYPES | HAZARD_TYPES  # basins/berms exempt
NOISE_SOURCE_TYPES = {"generator_yard", "cooling_plant"}
NON_IMPERVIOUS_TYPES = {"stormwater_retention", "berm"}
SETBACK_EXEMPT_TYPES = {"stormwater_retention", "berm"}
SCREEN_TYPES_EXCLUDED = {"stormwater_retention"}  # basins are grade-level
MIN_SEGMENT_M = 0.5  # anti-degeneracy: no zero/near-zero network segments


# ---------------- instance (input) ----------------

@dataclass
class Receptor:
    id: str
    point: tuple
    kind: str  # residential_receptor | school | property_line_point


@dataclass
class UtilityEntry:
    kind: str  # power | water | fiber
    point: tuple


@dataclass
class ProgramItem:
    id: str
    type: str
    min_area_m2: float
    min_gfa_m2: float | None = None  # GFA = footprint x storeys
    count: int = 1
    aspect_max: float | None = None
    sound_power_db: float | None = None  # for noise sources
    phase: int = 1


@dataclass
class ExclusionZone:
    id: str
    kind: str  # wetland | easement
    polygon: list
    buffer_m: float
    blocks_roads: bool


@dataclass
class Instance:
    id: str
    tier: int
    brief: str
    parcel: list
    frontage_edge: tuple  # (index of parcel edge usable as gate frontage)
    receptors: list[Receptor]
    utility_entries: list[UtilityEntry]
    exclusions: list
    existing_buildings: list  # [{id,type,footprint}] fixed, must be preserved
    program: list[ProgramItem]
    constraints: list[dict]  # [{"template": name, "params": {...}, "nl": str}]
    objective: dict

    @staticmethod
    def from_dict(d: dict) -> "Instance":
        return Instance(
            id=d["id"], tier=d["tier"], brief=d["brief"],
            parcel=[tuple(p) for p in d["site"]["parcel"]],
            frontage_edge=tuple(d["site"]["frontage_edge"]),
            receptors=[Receptor(r["id"], tuple(r["point"]), r["kind"])
                       for r in d["site"].get("receptors", [])],
            utility_entries=[UtilityEntry(u["kind"], tuple(u["point"]))
                             for u in d["site"].get("utility_entries", [])],
            exclusions=[ExclusionZone(z["id"], z["kind"],
                                      [tuple(p) for p in z["polygon"]],
                                      z.get("buffer_m", 0.0),
                                      z.get("blocks_roads", False))
                        for z in d["site"].get("exclusions", [])],
            existing_buildings=[
                {"id": e["id"], "type": e["type"],
                 "footprint": [tuple(p) for p in e["footprint"]]}
                for e in d["site"].get("existing_buildings", [])],
            program=[ProgramItem(
                id=p["id"], type=p["type"], min_area_m2=p["min_area_m2"],
                count=p.get("count", 1), aspect_max=p.get("aspect_max"),
                sound_power_db=p.get("sound_power_db"),
                min_gfa_m2=p.get("min_gfa_m2"),
                phase=p.get("phase", 1))
                for p in d["program"]],
            constraints=d["constraints"],
            objective=d.get("objective", {}),
        )


# ---------------- layout (output) ----------------

@dataclass
class Building:
    id: str
    type: str
    footprint: list
    height_m: float = 0.0
    phase: int = 1
    storeys: int = 1


@dataclass
class Network:
    id: str
    type: str  # road | mv_power | chilled_water | fence
    geom: list  # polyline
    width_m: float = 0.0
    phase: int = 1


@dataclass
class Layout:
    buildings: list[Building]
    networks: list[Network]
    graph: dict  # {"nodes": [...], "edges": [{"u","v","type","via"}]}

    @staticmethod
    def from_dict(d: dict) -> "Layout":
        return Layout(
            buildings=[Building(b["id"], b["type"],
                                [tuple(p) for p in b["footprint"]],
                                b.get("height_m", 0.0),
                                b.get("phase", 1),
                                int(b.get("storeys", 1)))
                       for b in d.get("buildings", [])],
            networks=[Network(n["id"], n["type"],
                              [tuple(p) for p in n["geom"]],
                              n.get("width_m", 0.0),
                              n.get("phase", 1))
                      for n in d.get("networks", [])],
            graph=d.get("graph", {"nodes": [], "edges": []}),
        )

    def building(self, bid: str) -> Building | None:
        for b in self.buildings:
            if b.id == bid:
                return b
        return None

    def by_type(self, *types: str) -> list[Building]:
        return [b for b in self.buildings if b.type in types]

    def network(self, nid: str) -> Network | None:
        for n in self.networks:
            if n.id == nid:
                return n
        return None


# ---------------- layer 1: schema validity ----------------

def check_schema(layout: Layout, inst: Instance) -> list[dict]:
    errs = []
    seen = set()
    for b in layout.buildings:
        if b.id in seen:
            errs.append({"check": "unique_ids", "detail": f"duplicate id {b.id}"})
        seen.add(b.id)
        if len(b.footprint) < 3:
            errs.append({"check": "polygon_arity",
                         "detail": f"{b.id} has <3 vertices"})
    for n in layout.networks:
        if n.id in seen:
            errs.append({"check": "unique_ids", "detail": f"duplicate id {n.id}"})
        seen.add(n.id)
        if len(n.geom) < 2:
            errs.append({"check": "polyline_arity",
                         "detail": f"{n.id} has <2 vertices"})
    node_set = set(layout.graph.get("nodes", []))
    for e in layout.graph.get("edges", []):
        for endpoint in (e.get("u"), e.get("v")):
            if endpoint not in node_set:
                errs.append({"check": "graph_refs",
                             "detail": f"edge endpoint {endpoint} not in nodes"})
        via = e.get("via")
        if via is not None and layout.network(via) is None:
            errs.append({"check": "graph_refs",
                         "detail": f"edge via {via} not a network id"})
    # every program item covered
    have = {}
    for b in layout.buildings:
        have[b.type] = have.get(b.type, 0) + 1
    for p in inst.program:
        if have.get(p.type, 0) < p.count:
            errs.append({"check": "program_coverage",
                         "detail": f"need {p.count} x {p.type}, "
                                   f"got {have.get(p.type, 0)}"})
    return errs


# ---------------- layer 2: geometric validity ----------------

def check_geometry(layout: Layout, inst: Instance) -> list[dict]:
    errs = []
    for b in layout.buildings:
        if not G.is_simple(b.footprint):
            errs.append({"check": "simple_polygon",
                         "detail": f"{b.id} self-intersects or degenerate"})
            continue
        if not G.poly_contains_poly(inst.parcel, b.footprint):
            errs.append({"check": "parcel_containment",
                         "detail": f"{b.id} not inside parcel"})
    bs = layout.buildings
    for i in range(len(bs)):
        for j in range(i + 1, len(bs)):
            if G.is_simple(bs[i].footprint) and G.is_simple(bs[j].footprint):
                if G.polys_overlap(bs[i].footprint, bs[j].footprint):
                    errs.append({"check": "no_overlap",
                                 "detail": f"{bs[i].id} overlaps {bs[j].id}"})
    for n in layout.networks:
        for p in n.geom:
            if not G.point_in_poly(p, inst.parcel):
                # gate stubs may touch the boundary; outside is an error
                if G.poly_boundary_dist(p, inst.parcel) > 1e-6:
                    errs.append({"check": "network_in_parcel",
                                 "detail": f"{n.id} vertex outside parcel"})
                    break
    # roads must not cross building interiors
    for n in layout.networks:
        if n.type != "road":
            continue
        for b in layout.buildings:
            if G.is_simple(b.footprint) and \
               G.polyline_poly_dist(n.geom, b.footprint) == 0.0:
                errs.append({"check": "road_clear_of_buildings",
                             "detail": f"road {n.id} crosses {b.id}"})
    # anti-degeneracy: no near-zero network segments, positive total length
    for n in layout.networks:
        for i in range(len(n.geom) - 1):
            if G.dist(n.geom[i], n.geom[i + 1]) < MIN_SEGMENT_M:
                errs.append({"check": "min_segment",
                             "detail": f"{n.id} segment {i} shorter than "
                                       f"{MIN_SEGMENT_M} m"})
                break
    # min program areas / aspect
    prog_by_type = {}
    for p in inst.program:
        prog_by_type.setdefault(p.type, p)
    for b in layout.buildings:
        p = prog_by_type.get(b.type)
        if p is None or not G.is_simple(b.footprint):
            continue
        area = abs(G.poly_area(b.footprint))
        if area + 1e-6 < p.min_area_m2:
            errs.append({"check": "min_area",
                         "detail": f"{b.id} area {area:.0f} < {p.min_area_m2}"})
        if p.aspect_max:
            xs = [v[0] for v in b.footprint]
            ys = [v[1] for v in b.footprint]
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            if w > 1e-9 and h > 1e-9:
                aspect = max(w / h, h / w)
                if aspect > p.aspect_max + 1e-6:
                    errs.append({"check": "aspect",
                                 "detail": f"{b.id} bbox aspect {aspect:.2f} "
                                           f"> {p.aspect_max}"})
    return errs
