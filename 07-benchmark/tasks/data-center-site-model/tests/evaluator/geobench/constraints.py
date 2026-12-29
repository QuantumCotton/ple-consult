"""Constraint template library.

Each template is a five-part record:
  provenance : real provision(s) it is modeled on (realism reference ONLY)
  params     : name -> (lo, hi) sampling range
  nl_forms   : surface-form templates; one is sampled per instance
  applies    : predicate on (instance) - whether template can be active
  check      : (layout, instance, params) -> list of violation dicts
               empty list == PASS

Ground truth is the checker, never the prose. Checkers may only read
the output schema + instance. Tolerances explicit.
"""

from __future__ import annotations
import math
from . import geometry as G
from .schemas import (Layout, Instance, OCCUPIED_TYPES, HAZARD_TYPES,
                      ACCESS_REQUIRED_TYPES, NOISE_SOURCE_TYPES,
                      NON_IMPERVIOUS_TYPES)

TOL = 1e-6  # feasibility tolerance on metric comparisons, meters/dB/ratio

REGISTRY: dict[str, dict] = {}


def template(name):
    def deco(cls):
        REGISTRY[name] = {
            "provenance": cls.provenance,
            "params": cls.params,
            "nl_forms": cls.nl_forms,
            "check": cls.check,
        }
        return cls
    return deco


# ---------------------------------------------------------------- legal

@template("setback_uniform")
class SetbackUniform:
    """All buildings >= theta from every parcel lot line."""
    provenance = ("Modeled on municipal zoning yard requirements, e.g. "
                  "San Jose Muni. Code 20.50 (industrial districts); "
                  "parameterized, not a reproduction.")
    params = {"theta_m": (5.0, 25.0)}
    nl_forms = [
        "All structures shall be set back at least {theta_m:.0f} m from every property line.",
        "Maintain a minimum {theta_m:.0f} m yard between any building and the parcel boundary.",
        "No building may be located within {theta_m:.0f} m of the site's lot lines.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        theta = p["theta_m"]
        out = []
        from .schemas import SETBACK_EXEMPT_TYPES as _EX
        for b in layout.buildings:
            if not G.is_simple(b.footprint) or b.type in _EX:
                continue
            d = G.poly_to_boundary_min_dist(b.footprint, inst.parcel)
            if d + TOL < theta:
                out.append({"item": b.id,
                            "detail": f"setback {d:.2f} m < {theta:.2f} m"})
        return out


@template("coverage_max")
class CoverageMax:
    """Sum of building footprint areas / parcel area <= rho."""
    provenance = ("Modeled on lot-coverage caps in zoning ordinances "
                  "(typ. 35-60% for industrial parcels).")
    params = {"rho": (0.30, 0.60), "paved_road_width_m": (0.0, 12.0)}
    nl_forms = [
        "Total building coverage shall not exceed {rho_pct:.0f}% of the lot area.",
        "The combined footprint of all structures is limited to {rho_pct:.0f}% of the parcel.",
        "Total site coverage shall not exceed {rho_pct:.1f}% of the lot "
        "area, counting building footprints PLUS paved road corridors; "
        "corridor area is computed as road centerline length multiplied "
        "by a {paved_road_width_m:.1f} m paved width. This clause "
        "supersedes any building-only coverage limit stated elsewhere.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        rho = p["rho"]
        parcel_a = abs(G.poly_area(inst.parcel))
        built = sum(abs(G.poly_area(b.footprint)) for b in layout.buildings
                    if b.type not in NON_IMPERVIOUS_TYPES
                    and G.is_simple(b.footprint))
        w = p.get("paved_road_width_m")
        if w:
            built += w * sum(G.polyline_length(n.geom)
                             for n in layout.networks if n.type == "road")
        frac = built / parcel_a if parcel_a > 0 else 1.0
        if frac > rho + TOL:
            return [{"item": "site",
                     "detail": f"coverage {frac:.3f} > {rho:.3f}"}]
        return []


@template("fire_separation")
class FireSeparation:
    """Hazard-classified uses >= theta from occupied structures (pairwise)."""
    provenance = ("Modeled on IBC Table 602 separation logic and NFPA 30/110 "
                  "clearances for fuel storage and emergency generators; "
                  "collapsed to a single decidable pairwise distance.")
    params = {"theta_m": (15.0, 30.0)}
    nl_forms = [
        "Diesel generation and fuel storage areas shall be located no closer than {theta_m:.0f} m to any occupied structure.",
        "Keep at least {theta_m:.0f} m between hazardous-use yards (generators, fuel) and buildings intended for occupancy.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        theta = p["theta_m"]
        out = []
        haz = [b for b in layout.buildings if b.type in HAZARD_TYPES]
        occ = [b for b in layout.buildings if b.type in OCCUPIED_TYPES]
        for h in haz:
            for o in occ:
                if not (G.is_simple(h.footprint) and G.is_simple(o.footprint)):
                    continue
                d = G.poly_poly_dist(h.footprint, o.footprint)
                if d + TOL < theta:
                    out.append({"item": f"{h.id}~{o.id}",
                                "detail": f"separation {d:.2f} m < {theta:.2f} m"})
        return out


@template("retention_sizing")
class RetentionSizing:
    """Retention basin area >= kappa * impervious area (buildings + roads)."""
    provenance = ("Modeled on MS4 / post-construction stormwater sizing rules "
                  "(retain runoff proportional to impervious surface).")
    params = {"kappa": (0.10, 0.20)}
    nl_forms = [
        "Provide stormwater retention with surface area of at least {kappa_pct:.0f}% of total impervious area (building roofs plus paved roads).",
        "On-site retention basins must total no less than {kappa_pct:.0f}% of the impervious footprint created by buildings and roadways.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        kappa = p["kappa"]
        imperv = sum(abs(G.poly_area(b.footprint)) for b in layout.buildings
                     if b.type not in NON_IMPERVIOUS_TYPES
                     and G.is_simple(b.footprint))
        imperv += sum(G.polyline_length(n.geom) * n.width_m
                      for n in layout.networks if n.type == "road")
        ret = sum(abs(G.poly_area(b.footprint)) for b in layout.buildings
                  if b.type == "stormwater_retention"
                  and G.is_simple(b.footprint))
        need = kappa * imperv
        if ret + TOL < need:
            return [{"item": "site",
                     "detail": f"retention {ret:.0f} m2 < required "
                               f"{need:.0f} m2 ({kappa:.2f} x {imperv:.0f})"}]
        return []


# ---------------------------------------------------------------- physical

@template("fire_apparatus_access")
class FireApparatusAccess:
    """Every access-required building within theta of a road centerline."""
    provenance = ("Modeled on IFC Section 503 fire apparatus access road "
                  "proximity requirements; simplified to centerline distance.")
    params = {"theta_m": (15.0, 30.0)}
    nl_forms = [
        "Every occupied or hazardous-use structure must lie within {theta_m:.0f} m of an on-site access road.",
        "Site roads shall be arranged so no building face is farther than {theta_m:.0f} m from a drivable route.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        theta = p["theta_m"]
        roads = [n for n in layout.networks if n.type == "road"]
        out = []
        for b in layout.buildings:
            if b.type not in ACCESS_REQUIRED_TYPES:
                continue
            if not G.is_simple(b.footprint):
                continue
            if not roads:
                out.append({"item": b.id, "detail": "no road network"})
                continue
            d = min(G.polyline_poly_dist(r.geom, b.footprint) for r in roads)
            if d > theta + TOL:
                out.append({"item": b.id,
                            "detail": f"nearest road {d:.2f} m > {theta:.2f} m"})
        return out


@template("gate_on_frontage")
class GateOnFrontage:
    """Road network touches the designated frontage edge of the parcel."""
    provenance = ("Modeled on driveway/access-permit rules limiting curb cuts "
                  "to designated street frontage.")
    params = {"tol_m": (1.0, 3.0)}
    nl_forms = [
        "Vehicular access shall be taken only from the designated street frontage.",
        "The site entrance must connect to the frontage road segment identified in the site plan.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        tol = p["tol_m"]
        i = inst.frontage_edge[0]
        a = inst.parcel[i]
        b = inst.parcel[(i + 1) % len(inst.parcel)]
        roads = [n for n in layout.networks if n.type == "road"]
        for r in roads:
            for v in r.geom:
                if G.seg_point_dist(v, a, b) <= tol + TOL:
                    return []
        return [{"item": "roads",
                 "detail": "no road vertex within tolerance of frontage edge"}]


@template("power_routing")
class PowerRouting:
    """Graph edge substation->each data hall, realized by an mv_power
    polyline whose endpoints land on/near both structures; plus a feed
    from the utility power entry to the substation."""
    provenance = ("Physical completeness rule (not a code); mirrors utility "
                  "interconnection single-line expectations.")
    params = {"tol_m": (3.0, 8.0)}
    nl_forms = [
        "Provide a medium-voltage feed from the utility point of interconnection to the substation, and from the substation to each data hall; show these as routed lines and as graph edges.",
        "Each data hall must be electrically connected to the on-site substation, which in turn connects to the utility power entry; both the routed geometry and the connectivity graph must reflect this.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        tol = p["tol_m"]
        out = []
        subs = layout.by_type("substation")
        halls = layout.by_type("data_hall")
        if not subs:
            return [{"item": "substation", "detail": "missing"}]
        sub = subs[0]
        edges = layout.graph.get("edges", [])

        def realized(u_poly, v_poly, edge):
            via = edge.get("via")
            n = layout.network(via) if via else None
            if n is None or n.type != "mv_power":
                return False
            e0, e1 = n.geom[0], n.geom[-1]
            d_head = min(G.poly_boundary_dist(e0, u_poly),
                         G.poly_boundary_dist(e0, v_poly))
            d_tail = min(G.poly_boundary_dist(e1, u_poly),
                         G.poly_boundary_dist(e1, v_poly))
            ok_u = (G.poly_boundary_dist(e0, u_poly) <= tol + TOL
                    or G.poly_boundary_dist(e1, u_poly) <= tol + TOL)
            ok_v = (G.poly_boundary_dist(e0, v_poly) <= tol + TOL
                    or G.poly_boundary_dist(e1, v_poly) <= tol + TOL)
            return ok_u and ok_v and max(d_head, d_tail) < math.inf

        for hall in halls:
            found = False
            for e in edges:
                if e.get("type") != "power_feed":
                    continue
                pair = {e.get("u"), e.get("v")}
                if pair == {sub.id, hall.id} and \
                   realized(sub.footprint, hall.footprint, e):
                    found = True
                    break
            if not found:
                out.append({"item": hall.id,
                            "detail": "no realized power_feed edge from "
                                      "substation"})
        # utility entry -> substation
        entries = [u for u in inst.utility_entries if u.kind == "power"]
        if entries:
            entry = entries[0]
            ok = False
            for e in edges:
                if e.get("type") != "utility_feed":
                    continue
                n = layout.network(e.get("via", ""))
                if n is None or n.type != "mv_power":
                    continue
                d_entry = min(G.dist(n.geom[0], entry.point),
                              G.dist(n.geom[-1], entry.point))
                d_sub = min(G.poly_boundary_dist(n.geom[0], sub.footprint),
                            G.poly_boundary_dist(n.geom[-1], sub.footprint))
                if d_entry <= tol + TOL and d_sub <= tol + TOL:
                    ok = True
                    break
            if not ok:
                out.append({"item": sub.id,
                            "detail": "no realized utility_feed from power "
                                      "entry to substation"})
        return out


# ---------------------------------------------------------------- societal

def received_level_db(src_pt, lw_db, receptor_pt, obstacles, src_idx):
    """Simplified ISO 9613-2-style propagation.

    Lp = Lw - 20*log10(d) - 11, minus barrier_db if line of sight is
    interrupted by any building other than the source itself.
    Deterministic (barrier = 10 dB).
    """
    d = max(G.dist(src_pt, receptor_pt), 1.0)
    lp = lw_db - 20.0 * math.log10(d) - 11.0
    if G.sightline_blocked(src_pt, receptor_pt, obstacles, exclude={src_idx}):
        lp -= 10.0
    return lp


def received_level_db_3d(src_pt, src_z, lw_db, receptor_pt, obstacles,
                         heights, src_idx):
    """Barrier credit only if a blocker's HEIGHT intercepts the ray
    from the source top (e.g. rooftop units) to the receptor ear (1.5 m)."""
    d = max(G.dist(src_pt, receptor_pt), 1.0)
    lp = lw_db - 20.0 * math.log10(d) - 11.0
    if G.sightline_blocked_3d(src_pt, src_z, receptor_pt, 1.5,
                              obstacles, heights, exclude={src_idx}):
        lp -= 10.0
    return lp


@template("noise_at_receptor")
class NoiseAtReceptor:
    """Energetic sum over noise sources <= limit at every receptor."""
    provenance = ("Propagation modeled on ISO 9613-2 geometric divergence + "
                  "single barrier term; limits modeled on municipal noise "
                  "ordinances at residential receiving land uses.")
    params = {"limit_db": (50.0, 60.0)}
    nl_forms = [
        "Cumulative equipment noise at each identified residential receptor shall not exceed {limit_db:.0f} dB(A); intervening structures may be credited as barriers.",
        "Design the layout so that generator and cooling noise received at the marked receptor points stays at or below {limit_db:.0f} dB(A), accounting for shielding by buildings.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        limit = p["limit_db"]
        srcs = []
        prog_lw = {q.type: q.sound_power_db for q in inst.program
                   if q.sound_power_db is not None}
        for b in layout.buildings:
            if b.type in prog_lw and G.is_simple(b.footprint):
                srcs.append((b, prog_lw[b.type]))
        if not srcs:
            return []
        simple = [b for b in layout.buildings if G.is_simple(b.footprint)]
        obstacles = [b.footprint for b in simple]
        heights = [b.height_m for b in simple]
        idx_of = {id(b.footprint): i for i, b in enumerate(simple)}
        out = []
        for r in inst.receptors:
            total_lin = 0.0
            for b, lw in srcs:
                src_pt = G.centroid(b.footprint)
                src_z = max(b.height_m, 2.0)  # equipment top; grade min 2 m
                lp = received_level_db_3d(src_pt, src_z, lw, r.point,
                                          obstacles, heights,
                                          idx_of[id(b.footprint)])
                total_lin += 10.0 ** (lp / 10.0)
            total = 10.0 * math.log10(total_lin) if total_lin > 0 else -math.inf
            if total > limit + 1e-6:
                out.append({"item": r.id,
                            "detail": f"received {total:.1f} dB > "
                                      f"{limit:.1f} dB"})
        return out


@template("visual_screening")
class VisualScreening:
    """Sightline from each viewpoint to each hazard yard must be blocked
    by a building or berm."""
    provenance = ("Modeled on zoning screening requirements for mechanical "
                  "equipment and outdoor storage visible from public ways.")
    params = {}
    nl_forms = [
        "Generator yards and fuel storage shall be screened from view from the marked public viewpoints by intervening buildings or berms.",
        "Outdoor equipment areas may not be directly visible from the identified viewpoint locations.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        out = []
        from .schemas import SCREEN_TYPES_EXCLUDED as _NS
        screens = [b.footprint for b in layout.buildings
                   if G.is_simple(b.footprint) and b.type not in _NS]
        screen_owner = [b for b in layout.buildings
                        if G.is_simple(b.footprint) and b.type not in _NS]
        for r in inst.receptors:
            if r.kind not in ("residential_receptor", "viewpoint"):
                continue
            for b in layout.buildings:
                if b.type not in HAZARD_TYPES or not G.is_simple(b.footprint):
                    continue
                target = G.centroid(b.footprint)
                excl = {i for i, sb in enumerate(screen_owner)
                        if sb.id == b.id}
                if not G.sightline_blocked(r.point, target, screens,
                                           exclude=excl):
                    out.append({"item": f"{r.id}->{b.id}",
                                "detail": "unscreened sightline"})
        return out


# ---------------------------------------------------------------- api

def run_constraint(name: str, layout: Layout, inst: Instance,
                   params: dict) -> list:
    return REGISTRY[name]["check"](layout, inst, params)


def render_nl(name: str, params: dict, form_idx: int = 0) -> str:
    fmt = dict(params)
    for k, v in list(params.items()):
        if k in ("rho", "kappa"):
            fmt[k + "_pct"] = 100.0 * v
    return REGISTRY[name]["nl_forms"][form_idx].format(**fmt)


# ------------------------------------------------------- hardened

from .schemas import SETBACK_EXEMPT_TYPES, SCREEN_TYPES_EXCLUDED


@template("exclusion_zone")
class ExclusionZoneTpl:
    """No building within buffer of any exclusion polygon; roads must not
    cross zones flagged blocks_roads (e.g. wetlands)."""
    provenance = ("Modeled on wetland/riparian buffers (CWA Sec. 404 setbacks) "
                  "and recorded utility easement no-build conditions.")
    params = {}
    nl_forms = [
        "No structure may be placed within the mapped exclusion areas or their stated buffers; roads may not cross the wetland.",
        "Keep all buildings clear of the wetland and easement areas shown on the site plan, including required buffers; the wetland may not be crossed by roadways.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        out = []
        for z in inst.exclusions:
            for b in layout.buildings:
                if not G.is_simple(b.footprint):
                    continue
                d = G.poly_poly_dist(b.footprint, z.polygon)
                if d + TOL < z.buffer_m or G.polys_overlap(b.footprint,
                                                          z.polygon):
                    out.append({"item": f"{b.id}~{z.id}",
                                "detail": f"within {d:.2f} m of {z.kind} "
                                          f"(buffer {z.buffer_m:.0f} m)"})
            if z.blocks_roads:
                for n in layout.networks:
                    if n.type == "road" and \
                       G.polyline_poly_dist(n.geom, z.polygon) == 0.0:
                        out.append({"item": f"{n.id}~{z.id}",
                                    "detail": f"road crosses {z.kind}"})
        return out


@template("road_access_connected")
class RoadAccessConnected:
    """Fire access: served buildings must be within theta of a road
    that is *network-connected* to a gate on the frontage edge.

    A disconnected road stub serves nothing: proximity alone does not count.
    """
    provenance = ("IFC Sec. 503 access + the practical requirement that "
                  "apparatus can actually drive from the public way.")
    params = {"theta_m": (15.0, 30.0), "join_tol_m": (1.0, 3.0)}
    nl_forms = [
        "Every occupied or hazardous-use structure must lie within {theta_m:.0f} m of an access road that connects, without interruption, to the site entrance on the designated frontage.",
        "Provide a continuous drivable route from the frontage gate to within {theta_m:.0f} m of each occupied or hazardous-use building.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        theta = p["theta_m"]
        jt = p.get("join_tol_m", 2.0)
        roads = [n for n in layout.networks if n.type == "road"]
        if not roads:
            return [{"item": "roads", "detail": "no road network"}]
        comps = G.connected_components(
            roads, lambda a, b: G.polylines_touch(a.geom, b.geom, jt))
        i = inst.frontage_edge[0]
        fa = inst.parcel[i]
        fb = inst.parcel[(i + 1) % len(inst.parcel)]

        def touches_gate(r):
            return any(G.seg_point_dist(v, fa, fb) <= jt + TOL
                       for v in r.geom)
        gate_comps = [c for c in comps if any(touches_gate(roads[k])
                                              for k in c)]
        out = []
        if len(gate_comps) != 1:
            return [{"item": "roads",
                     "detail": "road network must have exactly one "
                               "frontage-connected component"}]
        if len(gate_comps[0]) != len(roads):
            return [{"item": "roads",
                     "detail": "every road must belong to the "
                               "frontage-connected component"}]
        for b in layout.buildings:
            if b.type not in ACCESS_REQUIRED_TYPES or \
               not G.is_simple(b.footprint):
                continue
            ok = False
            for c in gate_comps:
                d = min(G.polyline_poly_dist(roads[k].geom, b.footprint)
                        for k in c)
                if d <= theta + TOL:
                    ok = True
                    break
            if not ok:
                out.append({"item": b.id,
                            "detail": f"no gate-connected road within "
                                      f"{theta:.0f} m"})
        return out


@template("power_routing_v2")
class PowerRoutingV2:
    """Hardened routing: continuity + attachment + length lower bound.

    a) every mv segment >= MIN_SEGMENT (layer 2 also enforces globally)
    b) entry point, substation, and every hall each attach (<= tol) to
       some mv polyline
    c) those polylines lie in ONE connected component; mv nets also count
       as connected when both attach to the same substation (busbar rule)
    d) component total length >= max(dist(entry, sub),
                                     max_h dist(sub, hall)) -- kills the
       zero-length / stub exploit and lower-bounds the objective
    e) the declared graph edges (utility_feed, power_feed per hall) must
       exist with `via` networks inside that component
    """
    provenance = ("Interconnection single-line completeness; length bound is "
                  "the euclidean lower bound on any physical route.")
    params = {"tol_m": (3.0, 8.0), "join_tol_m": (1.0, 3.0)}
    nl_forms = [
        "Provide a continuously routed medium-voltage system from the utility point of interconnection through the substation to each data hall; routed lengths must be physically plausible and shown as both geometry and graph edges.",
        "The MV feed must form one connected routed system linking the power entry, the substation, and every data hall, reflected in both the drawn lines and the connectivity graph.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        tol = p["tol_m"]
        jt = p.get("join_tol_m", 2.0)
        out = []
        subs = layout.by_type("substation")
        halls = layout.by_type("data_hall")
        if not subs:
            return [{"item": "substation", "detail": "missing"}]
        existing_sub_ids = {
            building["id"] for building in inst.existing_buildings
            if building.get("type") == "substation"
        }
        sub = next((candidate for candidate in subs
                    if candidate.id in existing_sub_ids), subs[0])
        mv = [n for n in layout.networks if n.type == "mv_power"]
        if not mv:
            return [{"item": "mv", "detail": "no mv_power networks"}]
        entries = [u for u in inst.utility_entries if u.kind == "power"]
        entry = entries[0] if entries else None

        def attaches_poly(n, poly):
            return G.polyline_poly_dist(n.geom, poly) <= tol + TOL

        def attaches_pt(n, pt):
            return G.polyline_point_dist(n.geom, pt) <= tol + TOL

        def touch(a, b):
            if G.polylines_touch(a.geom, b.geom, jt):
                return True
            # busbar rule: joined through the substation
            return attaches_poly(a, sub.footprint) and \
                attaches_poly(b, sub.footprint)

        comps = G.connected_components(mv, touch)

        def comp_of(pred):
            for c in comps:
                if any(pred(mv[k]) for k in c):
                    return c
            return None

        c_sub = comp_of(lambda n: attaches_poly(n, sub.footprint))
        if c_sub is None:
            return [{"item": sub.id, "detail": "no mv line attaches to "
                                               "substation"}]
        need_len = 0.0
        if entry is not None:
            if not any(attaches_pt(mv[k], entry.point) for k in c_sub):
                out.append({"item": sub.id,
                            "detail": "power entry not connected to the "
                                      "substation's mv component"})
            else:
                need_len = max(need_len,
                               G.poly_boundary_dist(entry.point,
                                                    sub.footprint))
        for hall in halls:
            if not any(attaches_poly(mv[k], hall.footprint) for k in c_sub):
                out.append({"item": hall.id,
                            "detail": "hall not connected to the "
                                      "substation's mv component"})
            else:
                need_len = max(need_len,
                               G.poly_poly_dist(sub.footprint,
                                                hall.footprint))
        total = sum(G.polyline_length(mv[k].geom) for k in c_sub)
        if total + TOL < need_len:
            out.append({"item": "mv",
                        "detail": f"component length {total:.1f} m < "
                                  f"euclidean lower bound {need_len:.1f} m"})
        # graph edges
        edges = layout.graph.get("edges", [])
        comp_ids = {mv[k].id for k in c_sub}
        for hall in halls:
            ok = any(e.get("type") == "power_feed"
                     and {e.get("u"), e.get("v")} == {sub.id, hall.id}
                     and e.get("via") in comp_ids for e in edges)
            if not ok:
                out.append({"item": hall.id,
                            "detail": "missing power_feed graph edge with "
                                      "via in routed component"})
        if entry is not None:
            ok = any(e.get("type") == "utility_feed"
                     and e.get("via") in comp_ids for e in edges)
            if not ok:
                out.append({"item": sub.id,
                            "detail": "missing utility_feed graph edge"})
        return out


# ------------------------------------------------------- tier 3

@template("preserve_existing")
class PreserveExisting:
    """Existing structures given in the instance must appear in the output
    with identical footprints (any cyclic vertex order / orientation)."""
    provenance = ("Brownfield redevelopment condition: structures to remain "
                  "per demolition plan; as-built survey governs.")
    params = {"tol_m": (0.05, 0.5)}
    nl_forms = [
        "The existing structures identified in the site survey shall remain in place unaltered and must be integrated into the proposed layout.",
        "Retain all existing buildings shown on the survey at their exact recorded footprints.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        tol = p.get("tol_m", 0.1)
        out = []

        def same_poly(a, b):
            if len(a) != len(b):
                return False
            n = len(a)
            for rev in (False, True):
                bb = list(reversed(b)) if rev else list(b)
                for s in range(n):
                    if all(G.dist(a[i], bb[(i + s) % n]) <= tol
                           for i in range(n)):
                        return True
            return False

        for ex in inst.existing_buildings:
            b = layout.building(ex["id"])
            if b is None:
                out.append({"item": ex["id"], "detail": "existing structure "
                            "missing from layout"})
                continue
            if b.type != ex["type"]:
                out.append({"item": ex["id"],
                            "detail": f"type changed to {b.type}"})
            if not same_poly(ex["footprint"], b.footprint):
                out.append({"item": ex["id"],
                            "detail": "footprint altered or moved"})
        return out


@template("phase_standalone")
class PhaseStandalone:
    """The phase-1 subset of the layout must independently satisfy the
    entire bundle: geometry, per-phase program coverage, and every other
    constraint evaluated on the phase-1 world (phase-2 buildings removed).

    This is the anti-iteration constraint: a layout tuned so that phase-2
    structures provide noise barriers, screening, or retention for phase-1
    equipment fails here, and the fix is a structurally different design,
    not a local nudge.
    """
    provenance = ("Phased-development approval condition: each phase must "
                  "independently satisfy code at its certificate of "
                  "occupancy.")
    params = {}
    nl_forms = [
        "The Phase 1 scope, taken alone, must fully comply with every requirement of this brief; compliance may not depend on Phase 2 construction.",
        "Each development phase shall be independently code-compliant at completion; tag every building and utility line with its phase.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        import dataclasses
        from .schemas import check_schema, check_geometry
        p1_b = [b for b in layout.buildings if b.phase <= 1]
        p1_ids = {b.id for b in p1_b}
        p1_n = [n for n in layout.networks if n.phase <= 1]
        p1_nids = {n.id for n in p1_n}
        non_bldg_nodes = [x for x in layout.graph.get("nodes", [])
                          if layout.building(x) is None]
        p1_edges = [e for e in layout.graph.get("edges", [])
                    if (e.get("u") in p1_ids or e.get("u") in non_bldg_nodes)
                    and (e.get("v") in p1_ids or e.get("v") in non_bldg_nodes)
                    and (e.get("via") is None or e.get("via") in p1_nids)]
        sub_layout = Layout(buildings=p1_b, networks=p1_n,
                            graph={"nodes": sorted(p1_ids) + non_bldg_nodes,
                                   "edges": p1_edges})
        sub_inst = dataclasses.replace(
            inst, program=[q for q in inst.program if q.phase <= 1])
        out = []
        # no-early-build: for building types that appear in any phase-2
        # program item, the phase-1 world may contain no more than the
        # phase-1 required count (phased approvals limit early scope)
        p2_types = {q.type for q in inst.program if q.phase >= 2}
        for t in sorted(p2_types):
            allowed = sum(q.count for q in inst.program
                          if q.type == t and q.phase <= 1)
            built = sum(1 for b in p1_b if b.type == t)
            if built > allowed:
                out.append({"item": "phase1",
                            "detail": f"early build: {built} x {t} in "
                                      f"phase 1, only {allowed} permitted"})
        for e in check_schema(sub_layout, sub_inst):
            out.append({"item": "phase1", "detail": f"schema: {e['detail']}"})
        for e in check_geometry(sub_layout, sub_inst):
            out.append({"item": "phase1",
                        "detail": f"geometry: {e['detail']}"})
        for c in inst.constraints:
            if c["template"] == "phase_standalone":
                continue
            for v in REGISTRY[c["template"]]["check"](sub_layout, sub_inst,
                                                      c["params"]):
                out.append({"item": f"phase1:{c.get('id', c['template'])}"
                                    f":{v['item']}",
                            "detail": v["detail"]})
        return out


@template("objective_cap")
class ObjectiveCap:
    """Weighted objective must not exceed a cap: turns efficiency into a
    feasibility constraint, eliminating sprawl-and-satisfy strategies."""
    provenance = ("Owner's budget / value-engineering cap on utility "
                  "quantities; standard design-to-cost condition.")
    params = {"cap": (50.0, 2000.0)}
    nl_forms = [
        "Total utility quantities are capped: the weighted sum of MV cable length (x1.0) and road length (x0.3) shall not exceed {cap:.0f}.",
        "Design to cost: combined routed MV length plus 0.3 times road length may not exceed {cap:.0f} m-equivalent.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        cap = p["cap"]
        mv = sum(G.polyline_length(n.geom) for n in layout.networks
                 if n.type == "mv_power")
        rd = sum(G.polyline_length(n.geom) for n in layout.networks
                 if n.type == "road")
        w = inst.objective.get("weights", {})
        total = w.get("mv_cable_length", 1.0) * mv + \
            w.get("road_length", 0.3) * rd
        if total > cap + TOL:
            return [{"item": "site",
                     "detail": f"objective {total:.1f} > cap {cap:.1f}"}]
        return []


# ------------------------------------------------------- temporal

@template("no_stranded_assets")
class NoStrandedAssets:
    """Phase-coherent utilities: no MV line may pass through the interior
    of a building footprint belonging to a DIFFERENT phase.

    - line phase < building phase: trench dug where a later building will
      stand -> demolished/rebuilt at build-out (stranded asset).
    - line phase > building phase: trenching beneath an already-standing
      structure (infeasible construction).
    Same-phase crossings are designed-in duct banks and remain permitted.
    Attachment endpoints touching a boundary do not count as crossings.
    """
    provenance = ("Phased-development condition: Phase 1 facilities remain "
                  "in service unaltered at build-out; utility routing shall "
                  "not encumber later-phase building pads.")
    params = {}
    nl_forms = [
        "Facilities constructed in an earlier phase shall remain in service, unaltered, at full build-out; accordingly, no utility line shall be routed beneath the footprint of a building of a different phase.",
        "Utility lines shall not be routed beneath building pads of any other phase: earlier-phase lines shall not encumber later-phase pads, and later-phase lines shall not be trenched beneath standing structures.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        out = []
        for n in layout.networks:
            if n.type != "mv_power":
                continue
            for b in layout.buildings:
                if b.phase == n.phase or not G.is_simple(b.footprint):
                    continue
                if G.polyline_crosses_interior(n.geom, b.footprint):
                    out.append({"item": f"{n.id}~{b.id}",
                                "detail": f"phase-{n.phase} line crosses "
                                          f"phase-{b.phase} building pad"})
        return out


@template("phase_objective_cap")
class PhaseObjectiveCap:
    """Design-to-cost evaluated on the phase-1 subworld: the weighted
    utility quantity of phase<=1 networks alone must respect its own cap.
    Couples with no_stranded_assets: the cheap myopic phase-1 route is
    banned from persisting; the survivable route must still be affordable.
    """
    provenance = ("Phased capital budgeting: each phase carries its own "
                  "approved utility budget.")
    params = {"cap": (50.0, 2000.0), "phase": (1, 1)}
    nl_forms = [
        "Phase 1 utility quantities are separately capped: the weighted sum of Phase 1 medium-voltage length (x1.0) and Phase 1 roadway length (x0.3) shall not exceed {cap:.0f}.",
        "The Phase 1 scope shall be independently design-to-cost: routed Phase 1 MV length plus three tenths of Phase 1 road length may not exceed {cap:.0f} m-equivalent.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        cap = p["cap"]
        ph = int(p.get("phase", 1))
        mv = sum(G.polyline_length(n.geom) for n in layout.networks
                 if n.type == "mv_power" and n.phase <= ph)
        rd = sum(G.polyline_length(n.geom) for n in layout.networks
                 if n.type == "road" and n.phase <= ph)
        w = inst.objective.get("weights", {})
        total = w.get("mv_cable_length", 1.0) * mv + \
            w.get("road_length", 0.3) * rd
        if total > cap + TOL:
            return [{"item": f"phase{ph}",
                     "detail": f"phase-{ph} objective {total:.1f} > "
                               f"cap {cap:.1f}"}]
        return []


# ------------------------------------------------------- 3D BIM

@template("gfa_min")
class GfaMin:
    """Gross floor area (footprint x storeys) per program building."""
    provenance = ("Program-brief GFA requirements; standard architectural "
                  "program compliance (BOMA gross area basis).")
    params = {}
    nl_forms = [
        "Each building shall provide the gross floor area required by the "
        "program for its use (GFA = footprint area x storey count).",
        "Required floor areas are gross floor areas across all storeys; "
        "footprint alone need not meet them.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        req = {q.type: q.min_gfa_m2 for q in inst.program
               if q.min_gfa_m2 is not None}
        out = []
        for b in layout.buildings:
            need = req.get(b.type)
            if need is None or not G.is_simple(b.footprint):
                continue
            gfa = abs(G.poly_area(b.footprint)) * max(1, b.storeys)
            if gfa < need - 1e-6:
                out.append({"item": b.id,
                            "detail": f"GFA {gfa:.0f} < {need:.0f} m2"})
        return out


@template("height_max")
class HeightMax:
    """Zoning height cap; earthworks exempt."""
    provenance = ("Municipal zoning height districts for industrial uses.")
    params = {"h_max_m": (10.0, 40.0)}
    nl_forms = [
        "No structure shall exceed {h_max_m:.1f} m in height above grade; "
        "berms and at-grade basins are exempt.",
        "Maximum building height is {h_max_m:.1f} m; earthworks are not "
        "considered structures for this limit.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        out = []
        for b in layout.buildings:
            if b.type in SETBACK_EXEMPT_TYPES:
                continue
            if b.height_m > p["h_max_m"] + 1e-6:
                out.append({"item": b.id,
                            "detail": f"height {b.height_m:.1f} > "
                                      f"{p['h_max_m']:.1f} m"})
        return out


@template("storey_consistency")
class StoreyConsistency:
    """Declared storeys must be constructible within the massing."""
    provenance = ("BIM QA convention: storey count x floor-to-floor must "
                  "match the modeled height.")
    params = {"f2f_min_m": (3.2, 3.2), "f2f_max_m": (5.5, 5.5)}
    nl_forms = [
        "For multi-storey uses, floor-to-floor height (building height "
        "divided by storey count) shall be between {f2f_min_m:.1f} m and "
        "{f2f_max_m:.1f} m.",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        storeyed = {q.type for q in inst.program if q.min_gfa_m2 is not None}
        out = []
        for b in layout.buildings:
            if b.type not in storeyed:
                continue
            n = max(1, b.storeys)
            f2f = b.height_m / n
            if not (p["f2f_min_m"] - 1e-6 <= f2f <= p["f2f_max_m"] + 1e-6):
                out.append({"item": b.id,
                            "detail": f"f2f {f2f:.2f} m outside "
                                      f"[{p['f2f_min_m']:.1f}, "
                                      f"{p['f2f_max_m']:.1f}]"})
        return out


@template("screening_3d")
class Screening3D:
    """Hazard yards screened in 3D: a screen counts only if its height
    intercepts the sightline from the viewpoint eye to the hazard top."""
    provenance = ("Zoning screening requirements, height-effective per "
                  "line-of-sight geometry.")
    params = {"eye_m": (1.7, 1.7)}
    nl_forms = [
        "Generator yards and fuel storage shall be screened from direct "
        "view from the marked viewpoints; screening is effective only "
        "where the intervening structure or berm is tall enough to "
        "intercept the line of sight (viewer eye height {eye_m:.1f} m).",
    ]

    @staticmethod
    def check(layout: Layout, inst: Instance, p: dict) -> list:
        from .schemas import SCREEN_TYPES_EXCLUDED as _NS
        screens = [b for b in layout.buildings
                   if G.is_simple(b.footprint) and b.type not in _NS]
        out = []
        for r in inst.receptors:
            if r.kind not in ("residential_receptor", "viewpoint"):
                continue
            for b in layout.buildings:
                if b.type not in HAZARD_TYPES or not G.is_simple(b.footprint):
                    continue
                target = G.centroid(b.footprint)
                tgt_z = max(b.height_m, 2.0)
                obs = [sb.footprint for sb in screens if sb.id != b.id]
                hts = [sb.height_m for sb in screens if sb.id != b.id]
                if not G.sightline_blocked_3d(r.point, p["eye_m"], target,
                                              tgt_z, obs, hts):
                    out.append({"item": f"{r.id}->{b.id}",
                                "detail": "line of sight not intercepted "
                                          "at height"})
        return out
