"""Reusable IFC4 read-back. Needs numpy and ifcopenshell in the task runtime.
No knowledge of a building, brand, drawing identity or target counts.
Only orthogonal rectangular solids are suitable for the exact overlap test.
"""

import itertools
import json
import re
import sys
from collections import Counter

import numpy as np


def read_ifc(path, validate=True):
    import ifcopenshell
    from ifcopenshell import geom
    from ifcopenshell.util.unit import calculate_unit_scale

    f = ifcopenshell.open(path)
    log = []
    if validate:
        import ifcopenshell.validate as val

        logger = val.json_logger()
        val.validate(f, logger, express_rules=True)
        log = [str(e.get("message", "schema"))[:350] for e in logger.statements]
    s = geom.settings()
    s.set(s.USE_WORLD_COORDS, True)
    records = []
    for e in f.by_type("IfcElement"):
        if not e.Representation:
            raise ValueError("Missing representation for " + str(e.Name))
        shape = geom.create_shape(s, e)
        world = np.asarray(shape.geometry.verts).reshape(-1, 3) * 1000.0
        if not len(world) or not np.isfinite(world).all():
            raise ValueError("Invalid IFC geometry")
        lo, hi = world.min(axis=0), world.max(axis=0)
        box = set(itertools.product(*zip(lo.round(5), hi.round(5))))
        is_box = len(box) == 8 and box == set(map(tuple, world.round(5)))
        records.append(
            dict(
                id=e.GlobalId,
                name=e.Name or e.GlobalId,
                kind=e.is_a(),
                subtype=getattr(e, "PredefinedType", None),
                object_type=e.ObjectType,
                lo=lo.round(6).tolist(),
                hi=hi.round(6).tolist(),
                box=is_box,
            )
        )
    return dict(
        schema=f.schema,
        mm_per_unit=round(calculate_unit_scale(f) * 1000, 9),
        validation=log,
        items=records,
    )


def overlap(a, b):
    return [
        min(u, v) - max(l, m) for u, v, l, m in zip(a["hi"], b["hi"], a["lo"], b["lo"])
    ]


def distance_xy(a, xy):
    return (
        sum(max(0, l - p, p - h) ** 2 for l, h, p in zip(a["lo"][:2], a["hi"][:2], xy))
        ** 0.5
    )


def components(items, tol=1e-5):
    # Face-to-face contact, excluding point/edge only kisses.
    left = list(range(len(items)))
    result = []
    while left:
        block = [left.pop()]
        for i in block:
            for j in left.copy():
                ov = overlap(items[i], items[j])
                if min(ov) >= -tol and sum(v > 1e-5 for v in ov) >= 2:
                    block.append(j)
                    left.remove(j)
        result.append(sorted(items[i]["name"] for i in block))
    return sorted(result, key=len, reverse=True)


def inspect(data, rules):
    issues = []
    groups = {}
    out = dict(element_count=len(data["items"]), groups=groups, issues=issues)
    if data["validation"]:
        issues.append(["schema", len(data["validation"]), data["validation"][:2]])
    if data["schema"] != rules["schema"] or data["mm_per_unit"] != rules["mm_per_unit"]:
        issues.append(["schema or units", data["schema"], data["mm_per_unit"]])
    if not data["items"]:
        issues.append(["empty model"])
    if not rules.get("groups"):
        raise ValueError("Missing dimensional checks")
    refs = set()
    routes = []

    def add(*args):
        issues.append(list(args))

    for label, g in rules["groups"].items():
        if not g.get("source"):
            raise ValueError("Missing source for " + label)
        where = re.compile(g["pattern"])
        chosen = [a for a in data["items"] if where.search(a["name"])]
        counts = Counter(round(a["hi"][0] - a["lo"][0], 4) for a in chosen)
        diag = groups[label] = dict(
            n=len(chosen), widths={str(k): v for k, v in counts.items()}
        )
        if not chosen:
            add("empty group", label)
        if "count" in g and len(chosen) != g["count"]:
            add("count", label, len(chosen), g["count"])
        if "widths" in g and counts != {float(k): v for k, v in g["widths"].items()}:
            add("width distribution", label, diag["widths"], g["widths"])
        for a in chosen:
            if "kind" in g and a["kind"] != g["kind"]:
                add("IFC type", a["name"], a["kind"], g["kind"])
            if "subtype" in g and a["subtype"] != g["subtype"]:
                add("IFC subtype", a["name"], a["subtype"])
            for axis, an in enumerate("xyz"):
                for field, value in [
                    ("center", (a["hi"][axis] + a["lo"][axis]) / 2),
                    ("size", a["hi"][axis] - a["lo"][axis]),
                    ("lo", a["lo"][axis]),
                    ("hi", a["hi"][axis]),
                ]:
                    k = field + "_" + an
                    if k in g and abs(value - g[k]) > g.get("tolerance", 1e-4):
                        add(k, label, a["name"], round(value, 4), g[k])
        if g.get("network"):
            ids = {a["id"] for a in chosen}
            if ids & refs:
                add("ambiguous membership", label)
            refs.update(ids)
            routes.extend((label, a) for a in chosen)
            cc = components(chosen)
            diag["components"] = list(map(len, cc))
            if len(cc) != 1:
                add("disconnected", label, diag["components"])
            for px, py, reach in g.get("points", []):
                if (
                    not chosen
                    or min(distance_xy(a, (px, py)) for a in chosen) > reach + 1e-5
                ):
                    add("unreached point", label, [px, py], reach)
    if rules.get("require_network") and not routes:
        add("no route checks")
    stack = rules.get("stack_mm")
    by_id = {a["id"]: label for label, a in routes}
    for group, a in routes:
        if not a["box"]:
            add("non-box needs narrow phase", a["name"])
        for b in data["items"]:
            other = by_id.get(b["id"])
            if other and b["id"] <= a["id"]:
                continue
            ov = overlap(a, b)
            if min(ov) > 1e-5:
                add(
                    "overlap"
                    if a["box"] and b["box"]
                    else "check non-box intersection",
                    a["name"],
                    b["name"],
                    round(min(ov), 6),
                )
            if (
                stack
                and other
                and other != group
                and min(ov[:2]) > 1e-5
                and -stack < ov[2] <= 0
            ):
                add("stack access", a["name"], b["name"], round(-ov[2], 4))
    out["issue_count"] = len(issues)
    return out


if __name__ == "__main__":
    result = inspect(read_ifc(sys.argv[1]), json.load(open(sys.argv[2])))
    result["issues"] = result["issues"][:30]
    print(json.dumps(result))
    sys.exit(bool(result["issue_count"]))
