"""Render an instance + layout to SVG for human audit.

Usage: python3 -m geobench.render layout.json instance.json out.svg
"""

from __future__ import annotations
import json
import sys

COLORS = {
    "data_hall": "#5DCAA5", "substation": "#AFA9EC",
    "generator_yard": "#F0997B", "admin_office": "#85B7EB",
    "stormwater_retention": "#9FE1CB", "cooling_plant": "#ED93B1",
    "fuel_storage": "#E24B4A", "berm": "#B4B2A9",
}
NET_COLORS = {"road": "#5F5E5A", "mv_power": "#BA7517",
              "chilled_water": "#185FA5", "fence": "#888780"}


def _bounds(inst, layout):
    xs, ys = [], []
    for p in inst["site"]["parcel"]:
        xs.append(p[0]); ys.append(p[1])
    for r in inst["site"].get("receptors", []):
        xs.append(r["point"][0]); ys.append(r["point"][1])
    for u in inst["site"].get("utility_entries", []):
        xs.append(u["point"][0]); ys.append(u["point"][1])
    return min(xs) - 20, min(ys) - 20, max(xs) + 20, max(ys) + 20


def render(layout: dict, inst: dict, out_path: str, width=900):
    x0, y0, x1, y1 = _bounds(inst, layout)
    w, h = x1 - x0, y1 - y0
    scale = width / w
    H = h * scale

    def X(x): return (x - x0) * scale
    def Y(y): return H - (y - y0) * scale  # flip so +y is north/up

    def pts(poly):
        return " ".join(f"{X(p[0]):.1f},{Y(p[1]):.1f}" for p in poly)

    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
         f'height="{H:.0f}" viewBox="0 0 {width} {H:.0f}" '
         f'font-family="sans-serif">',
         f'<rect width="{width}" height="{H:.0f}" fill="#fafaf7"/>']

    s.append(f'<polygon points="{pts(inst["site"]["parcel"])}" '
             f'fill="#F1EFE8" stroke="#444441" stroke-width="2"/>')
    fe = inst["site"]["frontage_edge"][0]
    par = inst["site"]["parcel"]
    a, b = par[fe], par[(fe + 1) % len(par)]
    s.append(f'<line x1="{X(a[0])}" y1="{Y(a[1])}" x2="{X(b[0])}" '
             f'y2="{Y(b[1])}" stroke="#639922" stroke-width="5" '
             f'stroke-dasharray="10 6"/>')

    for n in layout.get("networks", []):
        col = NET_COLORS.get(n["type"], "#888")
        wd = max(2, n.get("width_m", 0) * scale * 0.5)
        dash = ' stroke-dasharray="6 4"' if n["type"] == "mv_power" else ""
        path = " ".join(f'{"M" if i == 0 else "L"} {X(p[0]):.1f} {Y(p[1]):.1f}'
                        for i, p in enumerate(n["geom"]))
        s.append(f'<path d="{path}" fill="none" stroke="{col}" '
                 f'stroke-width="{wd:.1f}"{dash} stroke-linecap="round"/>')

    for bld in layout.get("buildings", []):
        col = COLORS.get(bld["type"], "#ccc")
        s.append(f'<polygon points="{pts(bld["footprint"])}" fill="{col}" '
                 f'fill-opacity="0.85" stroke="#2C2C2A" stroke-width="1.2"/>')
        cx = sum(p[0] for p in bld["footprint"]) / len(bld["footprint"])
        cy = sum(p[1] for p in bld["footprint"]) / len(bld["footprint"])
        s.append(f'<text x="{X(cx):.1f}" y="{Y(cy):.1f}" font-size="12" '
                 f'text-anchor="middle" fill="#2C2C2A">{bld["id"]}</text>')

    for r in inst["site"].get("receptors", []):
        px, py = r["point"]
        s.append(f'<circle cx="{X(px)}" cy="{Y(py)}" r="7" fill="#E24B4A"/>')
        s.append(f'<text x="{X(px)}" y="{Y(py) - 12}" font-size="12" '
                 f'text-anchor="middle" fill="#791F1F">{r["id"]}</text>')
    for u in inst["site"].get("utility_entries", []):
        px, py = u["point"]
        s.append(f'<rect x="{X(px) - 6}" y="{Y(py) - 6}" width="12" '
                 f'height="12" fill="#BA7517"/>')
        s.append(f'<text x="{X(px)}" y="{Y(py) - 12}" font-size="12" '
                 f'text-anchor="middle" fill="#633806">{u["kind"]}</text>')

    s.append("</svg>")
    with open(out_path, "w") as f:
        f.write("\n".join(s))
    return out_path


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        layout = json.load(f)
    with open(sys.argv[2]) as f:
        inst = json.load(f)
    print(render(layout, inst, sys.argv[3]))
