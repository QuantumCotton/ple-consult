"""ifc_extract.py — model.ifc (+ networks sidecar) -> v0.x geobench layout JSON.

This is the grading front-end (verifier layers L0 + L0.5).
It never trusts declared attributes for geometry: footprints and heights come
from tessellating each IfcBuilding's Body representation in world coordinates,
projecting to the XY plane, and unioning the triangles. Identity fields
(id/type/phase) come from the DCD_Layout pset, falling back to Name.

L0 gate (hard-fails, verdict IFC_INVALID):
  - file parses, schema is IFC4
  - exactly one IfcProject
  - declared length unit resolves to exactly 1.0 m (the mm trap)
  - scene XY bbox within [1/SCALE_SANITY, SCALE_SANITY] x parcel bbox extent

Parser crashes: the file is first opened in a child process, because
ifcopenshell 0.8.5 dies (segfault) inside open() on some malformed files.
A file the child opens, or fails to parse with an error, takes the path
above unchanged; when the child dies, the verdict is IFC_INVALID
(parse_error, "parser crashed").

L0.5 gate (per-building, verdict EXTRACTION_FAILED):
  - building has a tessellatable Body representation with volume > 0
  - projected footprint is a single simple polygon (no disjoint solids)

Height convention: height := max z of the
solid ("above grade"); ground works extruded below grade report height 0.

Usage:
  python ifc_extract.py MODEL.ifc INSTANCE.json \
      [NETWORKS.json] [OUT_LAYOUT.json]
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element
import ifcopenshell.util.unit
from shapely.geometry import Polygon
from shapely.ops import unary_union

UNIT_TOL = 1e-9        # declared length unit must be exactly METRE
AREA_EPS = 1e-10       # triangles below this projected area are walls/degenerate
COLLINEAR_EPS = 1e-9   # cross-product threshold for outline vertex pruning
SCALE_SANITY = 5.0     # scene extent may not deviate from parcel extent more than this
MIN_VOLUME = 1e-6      # m^3; rejects empty/planar "buildings"


def extract(ifc_path: str, inst: dict, networks: dict | None = None) -> dict:
    """Returns {"ok": bool, "errors": [...], "layout": {...}|None, "gate": {...}}."""
    errors: list[dict] = []

    crash = _probe_crash(ifc_path)
    if crash is not None:
        return _fail("IFC_INVALID", [{"item": "file", "code": "parse_error",
                                      "detail": f"parse error: parser crashed (signal {crash})"}])
    try:
        f = ifcopenshell.open(ifc_path)
    except Exception as e:  # noqa: BLE001 — any parse failure is the same verdict
        return _fail("IFC_INVALID", [{"item": "file", "code": "parse_error",
                                      "detail": f"parse error: {e}"}])

    if not f.schema.startswith("IFC4"):
        errors.append({"item": "file", "code": "schema",
                       "detail": f"schema {f.schema}, need IFC4"})
    if len(f.by_type("IfcProject")) != 1:
        errors.append({"item": "file", "code": "project_count",
                       "detail": f"{len(f.by_type('IfcProject'))} IfcProject entities, need 1"})
    try:
        scale = ifcopenshell.util.unit.calculate_unit_scale(f)
    except Exception as e:  # noqa: BLE001
        scale, _ = None, errors.append({"item": "units", "code": "no_length_unit",
                                        "detail": f"unit resolution failed: {e}"})
    if scale is not None and abs(scale - 1.0) > UNIT_TOL:
        errors.append({"item": "units", "code": "not_metre",
                       "detail": f"length unit is {scale} m, must be METRE (=1.0)"})
    if errors:
        return _fail("IFC_INVALID", errors)

    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)

    buildings, all_xy = [], []
    for b in f.by_type("IfcBuilding"):
        name = b.Name or b.GlobalId
        try:
            shape = ifcopenshell.geom.create_shape(settings, b)
        except Exception as e:  # noqa: BLE001 — no/invalid Body representation
            errors.append({"item": name, "code": "no_body",
                           "detail": f"no tessellatable Body: {e}"})
            continue
        verts = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
        faces = np.array(shape.geometry.faces, dtype=int).reshape(-1, 3)
        if _volume(verts, faces) < MIN_VOLUME:
            errors.append({"item": name, "code": "zero_volume",
                           "detail": "solid volume ~ 0"})
            continue

        tris = []
        for i, j, k in faces:
            t = verts[[i, j, k]][:, :2]
            a = _cross(t[0], t[1], t[2]) / 2.0
            if abs(a) > AREA_EPS:  # skip vertical faces (project to a line)
                tris.append(Polygon(t).buffer(0))
        merged = unary_union(tris)
        if merged.geom_type != "Polygon" or merged.is_empty:
            errors.append({"item": name, "code": "multi_polygon",
                           "detail": f"footprint is {merged.geom_type}, need one simple polygon"})
            continue
        if merged.interiors:
            errors.append({"item": name, "code": "holes",
                           "detail": "footprint has holes"})
            continue

        footprint = _prune_collinear(list(merged.exterior.coords[:-1]))
        psets = ifcopenshell.util.element.get_psets(b).get("DCD_Layout", {})
        storey_ents = [e for rel in (b.IsDecomposedBy or [])
                       for e in rel.RelatedObjects
                       if e.is_a("IfcBuildingStorey")]
        buildings.append({
            "id": str(psets.get("LayoutId", name)),
            "type": str(psets.get("LayoutType", "unknown")),
            "footprint": [[_snap(x), _snap(y)] for x, y in footprint],
            "height_m": _snap(max(0.0, float(verts[:, 2].max()))),
            "phase": int(psets.get("Phase", 1)),
            "storeys": max(1, len(storey_ents)),
            "_sem": {
                "pset": psets,
                "storey_elevs": sorted(float(e.Elevation or 0.0)
                                       for e in storey_ents),
                "n_storeys": len(storey_ents),
                "zmin": float(verts[:, 2].min()),
                "zmax": float(verts[:, 2].max()),
                "area": None,  # filled below from merged polygon
                "bbox_rep": any(
                    r.RepresentationType == "BoundingBox"
                    for r in (b.Representation.Representations
                              if b.Representation else [])),
            },
        })
        buildings[-1]["_sem"]["area"] = merged.area
        all_xy.append(verts[:, :2])

    if errors:
        return _fail("EXTRACTION_FAILED", errors)
    if not buildings:
        return _fail("EXTRACTION_FAILED", [{"item": "file", "code": "no_buildings",
                                            "detail": "no IfcBuilding entities"}])

    xy = np.vstack(all_xy)
    scene_ext = float(max(np.ptp(xy[:, 0]), np.ptp(xy[:, 1])))
    px, py = zip(*inst["site"]["parcel"])
    parcel_ext = float(max(max(px) - min(px), max(py) - min(py)))
    if not (parcel_ext / SCALE_SANITY <= scene_ext <= parcel_ext * SCALE_SANITY):
        return _fail("IFC_INVALID", [{
            "item": "scale", "code": "scale_implausible",
            "detail": f"scene extent {scene_ext:.3g} m vs parcel {parcel_ext:.3g} m "
                      f"(unit/scale error?)"}])

    if networks is None:  # single-file mode: DCD_Networks pset on the site
        networks = {"networks": [], "graph": {"nodes": [], "edges": []}}
        for site in f.by_type("IfcSite"):
            raw = ifcopenshell.util.element.get_psets(site) \
                .get("DCD_Networks", {}).get("json")
            if raw:
                try:
                    networks = json.loads(raw)
                except (TypeError, ValueError) as e:
                    return _fail("EXTRACTION_FAILED", [{
                        "item": "site", "code": "networks_json_invalid",
                        "detail": f"DCD_Networks.json unparseable: {e}"}])
                break
    sem_errors = _check_semantics(buildings, inst)
    for b in buildings:
        b.pop("_sem", None)
    if sem_errors:
        return {"ok": False, "verdict": "SEMANTICS_INVALID",
                "errors": sem_errors, "layout": None}

    layout = {"buildings": buildings,
              "networks": networks.get("networks", []),
              "graph": networks.get("graph", {"nodes": [], "edges": []})}
    return {"ok": True, "errors": [], "layout": layout,
            "gate": {"unit_scale_m": scale, "scene_extent_m": scene_ext,
                     "n_buildings": len(buildings)}}


GFA_TOL = 0.01           # declared GrossFloorAreaM2 within 1% of measured
STOREY_Z_TOL = 0.5       # storey elevations within solid z-range +/- tol


def _check_semantics(buildings: list, inst: dict) -> list:
    """IDS-equivalent semantic layer. Verdict SEMANTICS_INVALID."""
    storeyed = {q["type"] for q in inst.get("program", [])
                if q.get("min_gfa_m2") is not None}
    errs = []
    for b in buildings:
        m = b["_sem"]
        bid = b["id"]
        if m["bbox_rep"]:
            errs.append({"item": bid, "code": "bbox_representation",
                         "detail": "BoundingBox representations not allowed"})
        for key in ("LayoutId", "LayoutType", "Phase"):
            if key not in m["pset"]:
                errs.append({"item": bid, "code": "pset_missing",
                             "detail": f"DCD_Layout.{key} missing"})
        if b["type"] in storeyed:
            if m["n_storeys"] < 1:
                errs.append({"item": bid, "code": "no_storeys",
                             "detail": "storeyed use has no "
                                       "IfcBuildingStorey"})
            else:
                el = m["storey_elevs"]
                if len(set(round(e, 3) for e in el)) != len(el):
                    errs.append({"item": bid, "code": "storey_elevs",
                                 "detail": "duplicate storey elevations"})
                if el and (el[0] < m["zmin"] - STOREY_Z_TOL
                           or el[-1] > m["zmax"] + STOREY_Z_TOL):
                    errs.append({"item": bid, "code": "storey_elevs",
                                 "detail": "storey elevations outside "
                                           "the solid"})
            declared = m["pset"].get("GrossFloorAreaM2")
            measured = m["area"] * max(1, m["n_storeys"])
            if declared is None:
                errs.append({"item": bid, "code": "gfa_missing",
                             "detail": "DCD_Layout.GrossFloorAreaM2 "
                                       "missing"})
            elif measured > 0 and \
                    abs(float(declared) - measured) > GFA_TOL * measured:
                errs.append({"item": bid, "code": "gfa_mismatch",
                             "detail": f"declared {float(declared):.0f} vs "
                                       f"measured {measured:.0f} m2"})
    return errs


def _fail(verdict: str, errors: list) -> dict:
    return {"ok": False, "verdict": verdict, "errors": errors, "layout": None}


# The child runs on this interpreter with the parent's sys.path, so it opens
# the file with the same ifcopenshell; only its exit status is read.
_PROBE = ("import json, sys\nsys.path[:] = json.loads(sys.argv[1])\n"
          "import ifcopenshell\nifcopenshell.open(sys.argv[2])\n")
PROBE_TIMEOUT_S = 900  # a child still parsing then is stopped and the file opened as before


def _probe_crash(path: str) -> int | None:
    """The signal that killed a child process opening `path`, or None: it
    opened the file, raised, or did not run to the end."""
    try:
        r = subprocess.run([sys.executable, "-I", "-c", _PROBE, json.dumps(sys.path), path],
                           capture_output=True, timeout=PROBE_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError):
        return None
    return -r.returncode if r.returncode < 0 else None


def _cross(o, a, b) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _prune_collinear(pts: list) -> list:
    out = []
    n = len(pts)
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        if abs(_cross(p0, p1, p2)) > COLLINEAR_EPS:
            out.append(p1)
    return out


def _snap(v: float, decimals: int = 9) -> float:
    r = round(float(v), decimals)
    return r + 0.0  # normalize -0.0


def _volume(verts: np.ndarray, faces: np.ndarray) -> float:
    a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    return abs(float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6.0)


def main(argv: list[str]) -> None:
    ifc_path, inst_path = argv[0], argv[1]
    networks = json.loads(Path(argv[2]).read_text()) if len(argv) > 2 else None
    inst = json.loads(Path(inst_path).read_text())
    res = extract(ifc_path, inst, networks)
    if res["ok"] and len(argv) > 3:
        Path(argv[3]).write_text(json.dumps(res["layout"], indent=1))
        print(f"wrote {argv[3]}")
    print(json.dumps({k: v for k, v in res.items() if k != "layout"}, indent=1))
    if not res["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
