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


def extract(im, region, label_boxes=(), min_run=6, threshold=182, diag=True):
    """A conservative seed, not a semantic trace. Return the removed mask too."""
    x, y, r, b = crop_box(region, im.size)
    if not (3 <= min_run <= 128 and 20 <= threshold <= 248):
        raise ValueError("Check extraction parameters")
    src = np.asarray(rgb(im.crop((x, y, r, b))))
    raw = (np.min(src, axis=2) < threshold).astype("uint8")
    ink = raw.copy()
    for box in label_boxes:
        a, c, d, e = crop_box(box, im.size)
        if a < r and d > x and c < b and e > y:
            ink[max(0, c - y) : min(b, e) - y, max(0, a - x) : min(d, r) - x] = 0
    lines = []
    rest = ink.copy()
    for horiz in (True, False):
        kernel = np.ones((1, min_run) if horiz else (min_run, 1), np.uint8)
        streak = cv2.morphologyEx(
            ink,
            cv2.MORPH_OPEN,
            kernel,
            anchor=(min_run // 2 if horiz else 0, 0 if horiz else min_run // 2),
            borderType=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        # Even kernels have a half pixel phase. Undo the one-pixel shift.
        if min_run % 2 == 0:
            streak = np.roll(streak, -1, axis=1 if horiz else 0)
            if horiz:
                streak[:, -1] = 0
            else:
                streak[-1, :] = 0
        rest[streak > 0] = 0
        _, _, stats, _ = cv2.connectedComponentsWithStats(streak, 8)
        for left, top, w, h, count in stats[1:].tolist():
            if (w if horiz else h) < min_run - 1:
                continue
            a, c = left + x, top + y
            if horiz:
                cy = c + (h - 1) / 2
                lines.append([a, cy, a + w - 1, cy, min(h, 5)])
            else:
                cx = a + (w - 1) / 2
                lines.append([cx, c, cx, c + h - 1, min(w, 5)])
    if diag:
        ds = cv2.HoughLinesP(
            rest * 255,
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
    return lines, ink.astype(bool), (raw > ink)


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
    miss = ink & (cv2.dilate(dst.astype(np.uint8), kernel) == 0)
    extra = dst & (cv2.dilate(ink.astype(np.uint8), kernel) == 0)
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
    )
    svg, dxf = exports(lines, region, scale, layer)
    return info, boards(im, region, lines, ink), svg, dxf
