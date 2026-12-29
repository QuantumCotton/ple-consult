"""Parse a submitted package into the design record, the register and the drawing."""
from __future__ import annotations

import io
import json
import math
import re
import zipfile
from dataclasses import dataclass, field

REQUIRED = ["design_record.json", "constraint_register.xlsx", "seismic_calculations.xlsx",
            "diaphragm_plan.dxf", "design_basis.md"]

REQUIRED_SHEETS = {"WEIGHTS", "BASE_SHEAR", "DIAPHRAGM_FORCES", "WALL_FORCES",
                   "PARAPET_ANCHORAGE", "CHORD_FORCES"}
REQUIRED_LAYERS = {"DIAPHRAGM_SHEAR", "WALL_FORCE", "CHORD", "COLLECTOR", "DECK_ZONE",
                   "GRID", "TITLE"}


@dataclass
class Submission:
    parse_ok: bool = False
    errors: list = field(default_factory=list)
    design: dict = field(default_factory=dict)
    register_rows: list = field(default_factory=list)
    sheets: set = field(default_factory=set)
    sheet_cells: dict = field(default_factory=dict)
    dxf_layers: set = field(default_factory=set)
    dxf_texts: list = field(default_factory=list)
    basis_text: str = ""


def _norm(s):
    return re.sub(r"[^A-Z0-9]+", " ", str(s).upper()).strip()


def _find_member(zf, name):
    lname = name.lower()
    for n in zf.namelist():
        if n.lower().endswith(lname) and not n.startswith("__MACOSX"):
            return n
    return None


def load(zip_path: str) -> Submission:
    sub = Submission()
    try:
        zf = zipfile.ZipFile(zip_path)
    except Exception as exc:                       # noqa: BLE001
        sub.errors.append(f"not a readable zip: {exc}")
        return sub
    with zf:
        members = {}
        for req in REQUIRED:
            m = _find_member(zf, req)
            if m is None:
                sub.errors.append(f"missing {req}")
            members[req] = m
        if sub.errors:
            return sub

        try:
            sub.design = json.loads(zf.read(members["design_record.json"]).decode("utf-8-sig"))
        except Exception as exc:                   # noqa: BLE001
            sub.errors.append(f"design_record.json does not parse: {exc}")
            return sub
        if not isinstance(sub.design, dict):
            sub.errors.append("design_record.json is not an object")
            return sub

        try:
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(zf.read(members["constraint_register.xlsx"])),
                               data_only=True, read_only=True)
            ws = wb[wb.sheetnames[0]]
            rows = list(ws.iter_rows(values_only=True))
            wb.close()
        except Exception as exc:                   # noqa: BLE001
            sub.errors.append(f"constraint_register.xlsx does not parse: {exc}")
            return sub
        hdr = None
        for r in rows[:8]:
            if r and sum(1 for c in r if c is not None and _norm(c) in
                         ("DOCUMENT", "CLAUSE", "VALUE", "ITEMS BOUND", "REQUIREMENT")) >= 2:
                hdr = [_norm(c) for c in r]
                start = rows.index(r) + 1
                break
        if hdr is None:
            hdr = [_norm(c) for c in (rows[0] if rows else [])]
            start = 1
        idx = {}
        for want, keys in (("doc", ("DOCUMENT", "SOURCE", "SOURCE DOCUMENT")),
                           ("clause", ("CLAUSE", "SECTION", "CLAUSE ID", "TABLE")),
                           ("value", ("VALUE", "LIMIT", "REQUIRED VALUE")),
                           ("binds", ("ITEMS BOUND", "BINDS", "ITEMS", "APPLIES TO")),
                           ("what", ("REQUIREMENT", "DESCRIPTION", "WHAT"))):
            for k in keys:
                if k in hdr:
                    idx[want] = hdr.index(k)
                    break
        for r in rows[start:]:
            if not r or all(c is None or str(c).strip() == "" for c in r):
                continue
            row = {k: (r[i] if i < len(r) else None) for k, i in idx.items()}
            sub.register_rows.append(row)

        try:
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(zf.read(members["seismic_calculations.xlsx"])),
                               data_only=True, read_only=True)
            sub.sheets = {_norm(n) for n in wb.sheetnames}
            for n in wb.sheetnames:
                vals = []
                for row in wb[n].iter_rows(values_only=True):
                    vals.append(row)
                    if len(vals) > 400:
                        break
                sub.sheet_cells[_norm(n)] = vals
            wb.close()
        except Exception as exc:                   # noqa: BLE001
            sub.errors.append(f"seismic_calculations.xlsx does not parse: {exc}")

        try:
            import ezdxf
            data = zf.read(members["diaphragm_plan.dxf"]).decode("utf-8", "ignore")
            doc = ezdxf.read(io.StringIO(data))
            sub.dxf_layers = {str(l.dxf.name).upper() for l in doc.layers}
            for e in doc.modelspace():
                if e.dxftype() in ("TEXT", "MTEXT"):
                    t = e.plain_text() if e.dxftype() == "MTEXT" else e.dxf.text
                    sub.dxf_texts.append((str(e.dxf.layer).upper(), str(t)))
        except Exception as exc:                   # noqa: BLE001
            sub.errors.append(f"diaphragm_plan.dxf does not parse: {exc}")

        try:
            sub.basis_text = zf.read(members["design_basis.md"]).decode("utf-8", "ignore")
        except Exception as exc:                   # noqa: BLE001
            sub.errors.append(f"design_basis.md does not read: {exc}")

    sub.parse_ok = not sub.errors
    return sub


def normalise_design(sub: Submission, truth: dict):
    """Fill in what the grader needs, rejecting structurally broken records."""
    d = sub.design
    errs = []
    for key in ("sfrs", "deck_zones", "collector_lines", "wall_lines", "as_built_piers"):
        if key not in d:
            errs.append(f"design_record.json has no {key!r}")
    if errs:
        return errs
    if not isinstance(d["deck_zones"], dict) or not isinstance(d["wall_lines"], dict):
        return ["deck_zones and wall_lines must be objects"]
    d.setdefault("collector_lines", {})
    d["collector_lines"] = {k: v for k, v in d["collector_lines"].items()
                            if k in truth["collector_lines"]}
    for lid in truth["collector_lines"]:
        d["collector_lines"].setdefault(lid, "C0")
    # unknown catalogue keys are treated as the null member / pattern rather than crashing
    for lid, v in list(d["collector_lines"].items()):
        if v not in truth["collectors"]:
            d["collector_lines"][lid] = "C0"
    for line in truth["wall_lines"]:
        wd = d["wall_lines"].get(line)
        if not isinstance(wd, dict):
            return [f"wall_lines.{line} is missing or not an object"]
        if wd.get("joint_connector") not in truth["joint_connectors"]:
            wd["joint_connector"] = "JC0"
            wd["connectors_per_joint"] = 0
        try:
            wd["connectors_per_joint"] = int(float(wd.get("connectors_per_joint", 0) or 0))
        except (TypeError, ValueError):
            wd["connectors_per_joint"] = 0
        wd["connectors_per_joint"] = max(0, min(4, wd["connectors_per_joint"]))
        if truth["joint_connectors"][wd["joint_connector"]]["Vn_kip"] <= 0:
            wd["connectors_per_joint"] = 0
        if wd.get("base_anchor") not in truth["base_anchors"]:
            wd["base_anchor"] = None
        if wd.get("wall_anchor") not in truth["wall_anchors"]:
            wd["wall_anchor"] = None
    piers = d["as_built_piers"]
    if not isinstance(piers, dict):
        return ["as_built_piers must be an object keyed by wall line"]
    clean = {}
    for line in truth["wall_lines"]:
        plist = piers.get(line)
        if not isinstance(plist, list) or not plist:
            clean[line] = []
            continue
        out = []
        for p in plist:
            if not isinstance(p, dict):
                continue
            try:
                st = float(p.get("start"))
                ln = float(p.get("length"))
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(st) and math.isfinite(ln)) or ln <= 0:
                continue
            axis, coord, (c0, c1) = truth["wall_lines"][line]
            if st < c0 - 1e-6 or st + ln > c1 + 1e-6:
                continue
            out.append({"id": str(p.get("id", f"{line}P{len(out) + 1:02d}")),
                        "start": st, "length": ln,
                        "kind": "spandrel" if str(p.get("kind", "")).lower().startswith("spand")
                        else "pier"})
        clean[line] = sorted(out, key=lambda q: q["start"])
    # a line with no usable piers cannot be analysed: fall back to one full-length pier so the
    # model still runs and the geometry family records the failure
    for line, plist in clean.items():
        if not plist:
            axis, coord, (c0, c1) = truth["wall_lines"][line]
            clean[line] = [{"id": f"{line}P01", "start": c0, "length": c1 - c0, "kind": "pier"}]
    d["as_built_piers"] = clean
    if d.get("sfrs") not in truth["sfrs_catalogue"]:
        d["sfrs"] = "intermediate_precast"
        d["_sfrs_invalid"] = True
    bad = [z for z in truth["deck_zones"] if d["deck_zones"].get(z) not in truth["deck_patterns"]]
    d["_invalid_zones"] = bad
    for z in bad:
        # the analysis still has to run: an unassigned zone is modelled with the weakest pattern
        # in the catalogue, and G5 records that the zone was not assigned
        d["deck_zones"][z] = min(truth["deck_patterns"],
                                 key=lambda k: truth["deck_patterns"][k]["Sn_plf"])
    return []
