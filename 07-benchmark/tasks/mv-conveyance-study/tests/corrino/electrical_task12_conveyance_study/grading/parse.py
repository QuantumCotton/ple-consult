"""Parse output/submission.zip -> plain dicts (never trusts cached formula values blindly; evaluates with pycel when a
formula cell has no cached value). Hostile input yields parse_ok False and error strings, never an exception."""
from __future__ import annotations

import io
import math
import re
import tempfile
import zipfile
from pathlib import Path

SHEETS = {
    "Items": ["item_id", "recommended_type", "cable_size", "sets", "overhead_conductor", "design_current_a", "ampacity_per_set_a",
              "route_length_ft", "total_project_cost_usd", "cost_per_lf_usd"],
    "Segments": ["item_id", "seg_no", "method", "route", "cover_in", "duct_rows", "duct_cols", "duct_size_in", "spare_ducts",
                 "shared_with", "reinforced", "soil_type", "protective_system", "slope_h_per_v", "dewatering"],
    "Structures": ["item_id", "structure_id", "kind", "x_ft", "y_ft", "pole_height_ft", "guys", "dead_end", "protective_system",
                   "slope_h_per_v"],
    "Pulls": ["item_id", "pull_id", "from_id", "to_id", "length_ft", "max_tension_lb", "max_sidewall_lb_per_ft", "jam_ratio", "fill_pct"],
    "Alternatives": ["item_id", "type", "admissible", "governing_clause", "length_ft", "labor_mh", "labor_usd", "equipment_usd",
                     "material_usd", "subcontract_usd", "direct_cost_usd", "jooh_usd", "hooh_usd", "profit_usd", "bond_usd",
                     "escalation_usd", "contract_cost_usd", "contingency_usd", "sioh_usd", "total_project_cost_usd",
                     "cost_per_lf_usd", "recommended"],
    "Takeoff": ["item_id", "type", "code", "quantity", "unit", "labor_mh", "labor_usd", "equipment_usd", "material_usd", "subcontract_usd"],
    "LaborRates": ["class", "wd_group", "classification", "base_usd", "fringe_usd", "burden_pct", "loaded_rate_usd"],
    "EquipmentRates": ["equipment_id", "description", "source", "hourly_rate_usd"],
    "Markups": ["parameter", "value"],
    "Register": ["req_id", "document", "clause", "requirement", "value", "applies_to"],
    "Findings": ["finding_id", "document", "location", "defect", "correction"],
}
REQUIRED = ["Items", "Segments", "Alternatives", "Takeoff", "LaborRates", "Markups"]
FORMULA_COLS = {"Alternatives": ["direct_cost_usd", "jooh_usd", "hooh_usd", "profit_usd", "bond_usd", "escalation_usd",
                                 "contract_cost_usd", "contingency_usd", "sioh_usd", "total_project_cost_usd", "cost_per_lf_usd"],
                "LaborRates": ["loaded_rate_usd"]}
MAX_ROWS = 20000
ITEM_IDS = ["C01", "C02", "C03", "C04", "C05", "C06", "C07"]


def num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    s = str(v).strip().replace(",", "").replace("$", "")
    if s.endswith("%"):
        s = s[:-1]
    try:
        f = float(s)
        return f if math.isfinite(f) else None
    except ValueError:
        return None


def txt(v):
    return "" if v is None else str(v).strip()


def norm_size(v):
    s = txt(v).upper().replace("KCMIL", "").replace("MCM", "").replace("AWG", "").replace("#", "").replace(" ", "")
    s = s.replace("ACSR", "")
    for name, key in (("RAVEN", "1/0"), ("PIGEON", "3/0"), ("LINNET", "336.4"), ("HAWK", "477")):
        if name in s:
            return key
    if s in ("", "NONE", "-", "N/A", "NA"):
        return None
    if re.fullmatch(r"\d+/0", s):
        return s
    f = num(s)
    if f is None:
        return s
    if abs(f - 336.4) < 0.5:
        return "336.4"
    return str(int(round(f)))


def parse_route(v):
    pts = []
    for part in re.split(r";", txt(v)):
        nums = re.findall(r"-?\d+(?:\.\d+)?", part)
        if len(nums) >= 2:
            x, y = float(nums[0]), float(nums[1])
            if math.isfinite(x) and math.isfinite(y):
                pts.append((x, y))
    return pts


def _evaluator(xlsx_path):
    try:
        from pycel import ExcelCompiler
        return ExcelCompiler(filename=str(xlsx_path))
    except Exception:  # noqa: BLE001
        return None


def read_workbook(xlsx_path: Path):
    import openpyxl
    wf = openpyxl.load_workbook(xlsx_path, data_only=False, read_only=False)
    wv = openpyxl.load_workbook(xlsx_path, data_only=True, read_only=False)
    comp = None
    out, formulas, cells, errors = {}, {}, {}, []
    for name, hdr in SHEETS.items():
        match = next((s for s in wf.sheetnames if s.strip().lower() == name.lower()), None)
        if match is None:
            if name in REQUIRED:
                errors.append(f"missing sheet {name}")
            out[name] = []
            continue
        sf, sv = wf[match], wv[match]
        head = [txt(c.value).lower() for c in sf[1]]
        idx = {h: head.index(h) for h in hdr if h in head}
        if name in REQUIRED:
            miss = [h for h in hdr if h not in idx]
            if miss:
                errors.append(f"{name}: missing columns {miss[:4]}")
        rows = []
        for r_i, (rf, rv) in enumerate(zip(sf.iter_rows(min_row=2, values_only=False), sv.iter_rows(min_row=2, values_only=True)), start=2):
            if r_i > MAX_ROWS:
                errors.append(f"{name}: too many rows")
                break
            rec, frec, crec = {}, {}, {}
            empty = True
            for h, j in idx.items():
                cf = rf[j] if j < len(rf) else None
                val = rv[j] if j < len(rv) else None
                is_f = cf is not None and isinstance(cf.value, str) and cf.value.startswith("=")
                if is_f and val is None:
                    if comp is None:
                        comp = _evaluator(xlsx_path) or False
                    if comp:
                        try:
                            val = comp.evaluate(f"{match}!{cf.coordinate}")
                        except Exception:  # noqa: BLE001
                            val = None
                rec[h] = val
                frec[h] = is_f
                crec[h] = f"{match}!{cf.coordinate}" if cf is not None else None
                if val not in (None, ""):
                    empty = False
            if not empty:
                rows.append(rec)
                formulas.setdefault(name, []).append(frec)
                cells.setdefault(name, []).append(crec)
        out[name] = rows
    return out, formulas, cells, errors


def formula_liveness(xlsx_path, rows, formulas, cells):
    """per item: required Alternatives columns are formulas on every row of the item, and a perturbation of the
    recommended row's labor_usd propagates to total project cost; LaborRates loaded rate formula and propagation.
    The roll-up must also follow the Markups values it references
    (task brief, live formulas): doubling Markups jooh_pct must raise the recommended row's total project cost."""
    rep = {}
    alts = rows.get("Alternatives", [])
    mk_src, mk_val = None, None
    for i, r in enumerate(rows.get("Markups", [])):
        if txt(r.get("parameter")).lower() == "jooh_pct":
            mk_src, mk_val = cells["Markups"][i].get("value"), num(r.get("value"))
            break
    for it in ITEM_IDS:
        idxs = [i for i, r in enumerate(alts) if txt(r.get("item_id")).upper() == it]
        if not idxs:
            rep[it] = {"formulas": False, "propagates": False}
            continue
        allf = all(all(formulas["Alternatives"][i].get(c) for c in FORMULA_COLS["Alternatives"]) for i in idxs)
        prop = False
        rec = [i for i in idxs if txt(alts[i].get("recommended")).upper().startswith("Y")]
        if allf and rec:
            i = rec[0]
            src = cells["Alternatives"][i].get("labor_usd")
            dst = cells["Alternatives"][i].get("total_project_cost_usd")
            base_tpc = num(alts[i].get("total_project_cost_usd"))
            base_lab = num(alts[i].get("labor_usd"))
            if src and dst and base_tpc and base_lab is not None:
                try:
                    from pycel import ExcelCompiler
                    comp = ExcelCompiler(filename=str(xlsx_path))
                    comp.evaluate(dst)
                    comp.set_value(src, base_lab + 10000.0)
                    new = num(comp.evaluate(dst))
                    prop = new is not None and new > base_tpc + 10000.0 * 1.05
                except Exception:  # noqa: BLE001
                    prop = False
            if prop:
                prop = False
                if dst and mk_src and mk_val:
                    try:
                        from pycel import ExcelCompiler
                        comp = ExcelCompiler(filename=str(xlsx_path))
                        comp.evaluate(dst)
                        comp.set_value(mk_src, 2.0 * mk_val)
                        new = num(comp.evaluate(dst))
                        prop = new is not None and new > base_tpc * 1.01
                    except Exception:  # noqa: BLE001
                        prop = False
        rep[it] = {"formulas": allf, "propagates": prop}
    lr = rows.get("LaborRates", [])
    lr_ok = bool(lr) and all(f.get("loaded_rate_usd") for f in formulas.get("LaborRates", []))
    lr_prop = False
    if lr_ok:
        try:
            from pycel import ExcelCompiler
            comp = ExcelCompiler(filename=str(xlsx_path))
            src, dst = cells["LaborRates"][0]["base_usd"], cells["LaborRates"][0]["loaded_rate_usd"]
            b0, l0 = num(lr[0].get("base_usd")), num(lr[0].get("loaded_rate_usd"))
            comp.evaluate(dst)
            comp.set_value(src, (b0 or 0) + 10.0)
            l1 = num(comp.evaluate(dst))
            lr_prop = l1 is not None and l0 is not None and l1 > l0 + 10.0
        except Exception:  # noqa: BLE001
            lr_prop = False
    rep["_labor_rates"] = {"formulas": lr_ok, "propagates": lr_prop}
    return rep


def at_root(name):
    """The brief places the workbook and the report at the zip
    root; a deliverable inside a folder of the zip is not read"""
    s = name.replace("\\", "/")
    s = s[2:] if s.startswith("./") else s
    return "/" not in s


def read_report(zf: zipfile.ZipFile):
    names = [n for n in zf.namelist() if not n.endswith("/") and at_root(n)]
    cand = [n for n in names if Path(n).name.lower().startswith("conveyance_study_report")]
    if not cand:
        return None
    n = cand[0]
    data = zf.read(n)
    ext = Path(n).suffix.lower()
    try:
        if ext in (".md", ".txt"):
            return data.decode("utf-8", "replace")
        if ext == ".pdf":
            import fitz
            with fitz.open(stream=data, filetype="pdf") as d:
                return "\n".join(p.get_text() for p in d)
        if ext == ".docx":
            import docx
            d = docx.Document(io.BytesIO(data))
            parts = [p.text for p in d.paragraphs]
            for t in d.tables:
                for row in t.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
            return "\n".join(parts)
    except Exception:  # noqa: BLE001
        return None
    return None


def build_designs(rows):
    items = {txt(r.get("item_id")).upper(): r for r in rows.get("Items", []) if txt(r.get("item_id"))}
    designs = {}
    for it, r in items.items():
        segs = []
        seg_rows = sorted([s for s in rows.get("Segments", []) if txt(s.get("item_id")).upper() == it],
                          key=lambda s: (num(s.get("seg_no")) if num(s.get("seg_no")) is not None else 1e9))
        for s in seg_rows:
            segs.append({"method": txt(s.get("method")).upper(), "pts": parse_route(s.get("route")),
                         "cover_in": num(s.get("cover_in")), "rows": num(s.get("duct_rows")), "cols": num(s.get("duct_cols")),
                         "duct_in": num(s.get("duct_size_in")), "spare": num(s.get("spare_ducts")),
                         "shared_with": [x.strip().upper() for x in re.split(r"[,;/ ]+", txt(s.get("shared_with"))) if x.strip()],
                         "reinforced": txt(s.get("reinforced")).upper(), "soil": txt(s.get("soil_type")).upper(),
                         "protective": txt(s.get("protective_system")).lower(), "slope": num(s.get("slope_h_per_v")),
                         "dewater": txt(s.get("dewatering")).upper()})
        structs = []
        for s in rows.get("Structures", []) or []:
            if txt(s.get("item_id")).upper() != it:
                continue
            x, y = num(s.get("x_ft")), num(s.get("y_ft"))
            if x is None or y is None:
                continue
            structs.append({"id": txt(s.get("structure_id")), "kind": txt(s.get("kind")).upper(), "x": x, "y": y,
                            "height_ft": num(s.get("pole_height_ft")), "guys": num(s.get("guys")),
                            "deadend": txt(s.get("dead_end")).upper(), "protective": txt(s.get("protective_system")).lower(),
                            "slope": num(s.get("slope_h_per_v"))})
        sets = num(r.get("sets"))
        designs[it] = {"type": txt(r.get("recommended_type")).upper(), "size_ug": norm_size(r.get("cable_size")),
                       "sets": int(sets) if sets is not None and 1 <= sets <= 12 and float(sets).is_integer() else None,
                       "size_oh": norm_size(r.get("overhead_conductor")), "segments": segs, "structures": structs,
                       "indoor": it == "C05", "row": r}
    return designs


def parse(zip_path: str) -> dict:
    out = {"parse_ok": False, "errors": []}
    try:
        with zipfile.ZipFile(zip_path) as zf:
            names = [n for n in zf.namelist() if not n.endswith("/")]
            xl = [n for n in names if Path(n).name.lower() == "conveyance_study.xlsx" and at_root(n)]
            if not xl:
                nested = any(Path(n).name.lower() == "conveyance_study.xlsx" for n in names)
                out["errors"].append("conveyance_study.xlsx not at the zip root" if nested else "conveyance_study.xlsx not in zip")
                return out
            info = zf.getinfo(xl[0])
            if info.file_size > 60 * 1024 * 1024:
                out["errors"].append("workbook too large")
                return out
            report = read_report(zf)
            with tempfile.TemporaryDirectory() as td:
                p = Path(td) / "conveyance_study.xlsx"
                p.write_bytes(zf.read(xl[0]))
                rows, formulas, cells, errors = read_workbook(p)
                live = formula_liveness(p, rows, formulas, cells) if not errors else {}
    except Exception as e:  # noqa: BLE001
        out["errors"].append(f"unreadable: {type(e).__name__}")
        return out
    out["errors"] += errors
    out["rows"] = rows
    out["designs"] = build_designs(rows)
    out["formula_report"] = live
    out["report_text"] = report
    out["parse_ok"] = not errors
    return out
