"""Orthographic drawing registration, observed linework and bidirectional proof.
Coordinates are full-image pixels, origin upper left. Rectangles are half-open.
No physical units exist before an independent scale check.
"""

import base64
import io
import math
import re

import cv2
import numpy as np
from PIL import Image, ImageDraw

cv2.setNumThreads(1)


def crop_box(box, size):
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        raise ValueError("Need [left,top,right,bottom]")
    x, y, r, b = map(int, box)
    if not (0 <= x < r <= size[0] and 0 <= y < b <= size[1]):
        raise ValueError(f"Box outside the sheet {size}")
    return x, y, r, b


def tiles(size, edge=780, pad=48):
    """Every pixel belongs to one core. Overlap only provides context."""
    w, h = size
    nx, ny = math.ceil(w / edge), math.ceil(h / edge)
    for j in range(ny):
        for i in range(nx):
            x, y, r, b = i * w // nx, j * h // ny, (i + 1) * w // nx, (j + 1) * h // ny
            yield (
                (x, y, r, b),
                (max(0, x - pad), max(0, y - pad), min(w, r + pad), min(h, b + pad)),
            )


def uri(im, limit=1800, boost=1):
    k = min(boost, limit / max(im.size))
    if k != 1:
        im = im.resize(
            tuple(max(1, round(x * k)) for x in im.size), Image.Resampling.LANCZOS
        )
    stream = io.BytesIO()
    im.save(stream, format="PNG")
    return "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode()


def rgb(im):
    if im.mode == "RGBA" or "transparency" in im.info:
        bg = Image.new("RGBA", im.size, "white")
        return Image.alpha_composite(bg, im.convert("RGBA")).convert("RGB")
    return im.convert("RGB")


def raw_ink(im, region, threshold=182):
    return np.asarray(rgb(im.crop(region))).min(2) < threshold


def exposed(ink, length=11):
    """Fixed source evidence. No OCR, trace, or inspector parameters enter here."""
    out = {}
    for key, src in (("H", ink), ("V", ink.T)):
        pad = np.pad(src, ((1, 1), (0, 0)))
        side = src & ~(pad[2:] & pad[:-2])
        run = cv2.morphologyEx(
            side.astype("uint8"),
            cv2.MORPH_OPEN,
            np.ones((1, length), "uint8"),
            borderType=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        out[key] = (run if key == "H" else run.T).astype(bool)
    return out


def strokes(ink, brightness, r, n):
    """Run-length scan in each direction. Never turn a 2D component into a centreline."""
    x, y, _, _ = r
    lines = []
    for direction in (0, 1):
        a = ink if direction == 0 else ink.T
        u = (brightness if direction == 0 else brightness.T).astype("int16")
        side = np.pad(a, ((2, 2), (0, 0)))
        side2 = np.pad(u, ((2, 2), (0, 0)), constant_values=255)
        edge = a & (
            ~(side[:-4] & side[4:] & side[1:-3] & side[3:-1])
            | (u + 65 <= np.maximum(side2[1:-3], side2[3:-1]))
            | ((u + 60 <= side2[4:]) & (u + 60 <= side2[:-4]))
        )
        zone = (
            cv2.morphologyEx(
                edge.astype("uint8"), cv2.MORPH_CLOSE, np.ones((1, 3), np.uint8)
            )
            > 0
        )
        inp = (a & zone).astype("int8")
        changes = np.diff(inp, axis=1, prepend=0, append=0)
        jj, ii = np.nonzero(changes == 1)
        kk = np.nonzero(changes == -1)[1]
        prev = None
        for j, i, k in zip(jj.tolist(), ii.tolist(), kk.tolist()):
            if k - i < n:
                continue
            if (
                prev is not None
                and j == prev[0] + 1
                and abs(i - prev[1]) <= 1
                and abs(k - prev[2]) <= 1
                and j - prev[3] < 3
            ):
                last = lines[-1]
                last[0 if direction else 1] = last[2 if direction else 3] = (
                    x if direction else y
                ) + (prev[3] + j) / 2
                last[4] = 1 + j - prev[3]
                prev = (j, i, k, prev[3])
            else:
                prev = (j, i, k, j)
                lines.append(
                    [x + j, y + i, x + j, y + k - 1, 1]
                    if direction
                    else [x + i, y + j, x + k - 1, y + j, 1]
                )
    return lines


def extract(im, region, label_boxes=(), min_run=6, threshold=182, diag=True):
    x, y, r, b = crop_box(region, im.size)
    if not (3 <= min_run <= 128 and 20 <= threshold <= 248):
        raise ValueError("Check extraction parameters")
    src = np.asarray(rgb(im.crop(region)))
    raw = src.min(2) < threshold
    ink = raw.copy()
    for box in label_boxes:
        a, c, d, e = crop_box(box, im.size)
        if a < r and d > x and c < b and e > y:
            ink[max(0, c - y) : min(b, e) - y, max(0, a - x) : min(d, r) - x] = False
    # Never cut through sustained marks just because a word box straddles them.
    # Preserve independently in both directions at the extraction level.
    if label_boxes:
        for k in [(1, 9), (9, 1)]:
            ink |= cv2.morphologyEx(
                raw.astype("uint8"),
                cv2.MORPH_OPEN,
                np.ones(k, "uint8"),
                borderType=cv2.BORDER_CONSTANT,
                borderValue=0,
            ).astype(bool)
    lines = strokes(ink, src.max(2), region, min_run)
    if diag:
        # Work on residual boundary pixels. Dense fills are not long diagonal strokes.
        interior = cv2.erode(
            ink.astype("uint8"),
            np.ones((3, 3), "uint8"),
            borderType=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        rest = ink & ~interior.astype(bool) & ~render(region, lines)
        ds = cv2.HoughLinesP(
            rest.astype("uint8") * 255,
            1,
            np.pi / 180,
            threshold=max(5, min_run),
            minLineLength=min_run,
            maxLineGap=1,
        )
        if ds is not None:
            for a, c, d, e in ds[:, 0].tolist():
                if abs(a - d) >= 2 and abs(c - e) >= 2:
                    lines.append([x + a, y + c, x + d, y + e, 1])
    return lines, ink, raw & ~ink


def seam_evidence(im, region, lines):
    """Score long-axis evidence before any OCR and measure all wire support separately.
    Reference length is in source pixels, not inferred physical length. An exposed
    edge is only a proposal. It may be an annotation. A semantic review is mandatory.
    """
    raw = raw_ink(im, region)
    source = exposed(raw)
    evidence = {}
    for tag, idx in (("H", 0), ("V", 1)):
        matched = [
            [*v[:4], 1]
            for v in lines
            if v[1 - idx] == v[3 - idx] and abs(v[2 + idx] - v[idx]) >= 5
        ]
        evidence[tag] = metrics(source[tag], render(region, matched))
    support = metrics(raw, render(region, lines))
    return {
        k: dict(
            **{
                tag: {q: evidence[tag][k][q] for q in ("ink_px", "miss_px", "coverage")}
                for tag in source
            },
            **{q: support[k][q] for q in ("wire_px", "extra_px", "precision")},
        )
        for k in support
    }


def seam_errors(data):
    errors = []
    if not data["all"]["wire_px"]:
        errors.append("empty wire")
    if not any(data["all"][axis]["ink_px"] for axis in ("H", "V")):
        errors.append("no long-axis evidence, independent review required")
    for quadrant, measures in data.items():
        if quadrant == "all":
            continue
        for tag in ("H", "V"):
            v = measures[tag]
            if v["ink_px"] and 20 * v["miss_px"] > v["ink_px"]:
                errors.append(quadrant + " missing " + tag + " edge")
        if measures["wire_px"] and 10 * measures["extra_px"] > measures["wire_px"]:
            errors.append(quadrant + " unsupported wire")
    return errors


def render(region, lines):
    x, y, r, b = region
    mask = np.zeros((b - y, r - x), np.uint8)
    for a, c, d, e, w in lines:
        cv2.line(
            mask,
            (round(a - x), round(c - y)),
            (round(d - x), round(e - y)),
            1,
            max(1, round(w)),
        )
    return mask.astype(bool)


def metrics(source, traced, tol=1):
    """Agreement is local to each quadrant. Empty data never earns a perfect pass."""
    if not (0 <= tol <= 8 and source.shape == traced.shape):
        raise ValueError("Mismatched masks or invalid pixel tolerance")
    h, w = source.shape

    def near(m):
        return (
            cv2.dilate(
                m.astype(np.uint8), np.ones((2 * tol + 1, 2 * tol + 1), np.uint8)
            )
            > 0
        )

    result = {}
    for name, ys, xs in [
        ("all", slice(None), slice(None)),
        ("NW", slice(0, h // 2), slice(0, w // 2)),
        ("NE", slice(0, h // 2), slice(w // 2, w)),
        ("SW", slice(h // 2, h), slice(0, w // 2)),
        ("SE", slice(h // 2, h), slice(w // 2, w)),
    ]:
        a, b = source[ys, xs], traced[ys, xs]
        if not a.size:
            raise ValueError("Region must be at least 2 x 2")
        missed, extra = a & ~near(b), b & ~near(a)
        result[name] = {
            "ink_px": int(a.sum()),
            "wire_px": int(b.sum()),
            "miss_px": int(missed.sum()),
            "extra_px": int(extra.sum()),
            "coverage": round(1 - missed.sum() / a.sum(), 6) if a.any() else None,
            "precision": round(1 - extra.sum() / b.sum(), 6) if b.any() else None,
        }
    return result


def boards(im, region, lines, ink, tol=1):
    """Swap sources without reflecting geometry. No second fit, rotation or rescale."""
    raw = np.array(rgb(im.crop(region)))
    h, w = ink.shape
    dst = render(region, lines)
    trace = np.full_like(raw, 255)
    trace[dst] = (14, 63, 105)
    over = raw.copy()
    over[dst] = (230, 64, 31)
    ii, jj = np.ogrid[:h, :w]
    split = np.broadcast_to(jj < w // 2, ink.shape)
    check = (ii < h // 2) == (jj < w // 2)
    proof = {"overlay": Image.fromarray(over)}
    for k, cond in [
        ("split", split),
        ("swap", ~split),
        ("quarters", check),
        ("inverse", ~check),
    ]:
        proof[k] = Image.fromarray(np.where(cond[:, :, None], raw, trace))
    kernel = np.ones((2 * tol + 1, 2 * tol + 1), np.uint8)
    # Match the four reported quadrant denominators at the centre seams.
    miss = np.zeros_like(ink)
    extra = np.zeros_like(ink)
    for yr in (slice(None, h // 2), slice(h // 2, None)):
        for xr in (slice(None, w // 2), slice(w // 2, None)):
            src = ink[yr, xr]
            traced = dst[yr, xr]
            miss[yr, xr] = src & (cv2.dilate(traced.astype(np.uint8), kernel) == 0)
            extra[yr, xr] = traced & (cv2.dilate(src.astype(np.uint8), kernel) == 0)
    diff = np.full_like(raw, 255)
    diff[ink | dst] = [176, 193, 200]
    diff[miss] = [221, 63, 31]
    diff[extra] = [7, 86, 178]
    proof["residual"] = Image.fromarray(diff)
    return proof


def sheetproof(views):
    w, h = next(iter(views.values())).size
    board = Image.new("RGB", (2 * w, 3 * (h + 24)), "#101e2f")
    draw = ImageDraw.Draw(board)
    for n, (k, im) in enumerate(views.items()):
        x, y = (n % 2) * w, (n // 2) * (h + 24)
        draw.text((x + 4, y + 5), k, fill="white")
        board.paste(im, (x, y + 24))
    return board


def calibrate(spec, region, tolerance=0.015):
    """Rectified axis-aligned view. Do not fit a hold-out, or promote pixels to design dimensions."""
    if spec.get("status") != "dimensioned":
        raise ValueError("Use a printed dimension in each axis and a separate check")
    x, y, r, b = region
    origin = spec["origin_px"]
    if (
        len(origin) != 2
        or not x <= origin[0] <= r
        or not y <= origin[1] <= b
        or not spec.get("origin_source")
    ):
        raise ValueError("Supply the drawing datum with a source")
    k = []
    errors = []
    for axis, (lo, hi) in zip(("x", "y"), ((x, r), (y, b))):
        base, test = spec[axis]
        values = []
        for q in (base, test):
            a, c = q["px"]
            mm = q["mm"]
            if not (
                lo <= a < c <= hi and mm > 0 and math.isfinite(mm) and q.get("source")
            ):
                raise ValueError("Invalid calibration evidence")
            values.append(mm / (c - a))
        if (
            base["source"] == test["source"]
            or base["px"] == test["px"]
            or abs(values[0] / values[1] - 1) > tolerance
        ):
            raise ValueError(
                "Calibration needs a distinct, consistent check on " + axis
            )
        errors.append(round(abs(values[0] / values[1] - 1), 6))
        k.append(values[0])
    if abs(k[0] / k[1] - 1) > tolerance:
        raise ValueError("Unexplained axis distortion")
    return dict(
        origin_px=origin,
        mm_per_px=k,
        holdout_relative_error=errors,
        kind="registration only",
        north="up",
    )


def exports(lines, region, scale=None, layer="OBSERVED"):
    x, y, r, b = region
    layer = re.sub("[^A-Za-z0-9_-]", "_", layer)[:80] or "WIRE"
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {r - x} {b - y}">']
    d = [
        "0",
        "SECTION",
        "2",
        "HEADER",
        "9",
        "$ACADVER",
        "1",
        "AC1015",
        "9",
        "$INSUNITS",
        "70",
        "4" if scale else "0",
        "0",
        "ENDSEC",
        "0",
        "SECTION",
        "2",
        "ENTITIES",
    ]
    ox, oy = scale["origin_px"] if scale else (x, b)
    sx, sy = scale["mm_per_px"] if scale else (1, 1)
    for a, c, e, f, w in lines:
        s.append(
            f'<line x1="{a}" y1="{c}" x2="{e}" y2="{f}" stroke="#14395b" stroke-width="{w}"/>'
        )
        d.extend(
            [
                "0",
                "LINE",
                "100",
                "AcDbEntity",
                "8",
                layer,
                "100",
                "AcDbLine",
                "10",
                str(round((a - ox) * sx, 6)),
                "20",
                str(round((oy - c) * sy, 6)),
                "30",
                "0",
                "11",
                str(round((e - ox) * sx, 6)),
                "21",
                str(round((oy - f) * sy, 6)),
                "31",
                "0",
            ]
        )
    d.extend(["0", "ENDSEC", "0", "EOF"])
    return "\n".join(s + ["</svg>"]), "\n".join(d) + "\n"


def build(
    im, region, label_boxes=(), run=7, threshold=182, scale=None, layer="OBSERVED"
):
    region = crop_box(region, im.size)
    lines, ink, removed = extract(im, region, label_boxes, run, threshold)
    raster = render(region, lines)
    info = dict(
        box=region,
        frame="sheet px",
        units="mm" if scale else "unitless",
        scale=scale,
        lines=lines,
        masked_pixels=int(removed.sum()),
        tolerance_px=1,
        metrics=metrics(ink, raster),
        axis_screen=seam_evidence(im, region, lines),
    )
    svg, dxf = exports(lines, region, scale, layer)
    return info, boards(im, region, lines, ink), svg, dxf
