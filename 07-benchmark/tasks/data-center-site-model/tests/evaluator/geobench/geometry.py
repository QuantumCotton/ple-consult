"""Geometric core for the layout benchmark.

Pure Python, no dependencies. All predicates operate on:
  Point   = (x, y) tuple of floats, meters
  Polygon = list[Point], implicitly closed, any winding
  Polyline = list[Point]

Tolerances are explicit everywhere (EPS for degeneracy, caller-supplied
buffers for design rules), per the benchmark reliability policy.
"""

from __future__ import annotations
import math

EPS = 1e-9


# ---------- basic vector ops ----------

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---------- segments ----------

def seg_point_dist(p, a, b):
    """Distance from point p to segment ab."""
    ab = _sub(b, a)
    ap = _sub(p, a)
    denom = _dot(ab, ab)
    if denom < EPS:
        return dist(p, a)
    t = max(0.0, min(1.0, _dot(ap, ab) / denom))
    proj = (a[0] + t * ab[0], a[1] + t * ab[1])
    return dist(p, proj)


def segs_intersect(a, b, c, d, *, closed=True):
    """True if segment ab intersects segment cd (proper or touching if closed)."""
    d1 = _cross(c, d, a)
    d2 = _cross(c, d, b)
    d3 = _cross(a, b, c)
    d4 = _cross(a, b, d)
    if ((d1 > EPS and d2 < -EPS) or (d1 < -EPS and d2 > EPS)) and \
       ((d3 > EPS and d4 < -EPS) or (d3 < -EPS and d4 > EPS)):
        return True
    if not closed:
        return False
    # collinear / endpoint-touching cases
    def on_seg(p, a, b):
        return (abs(_cross(a, b, p)) <= EPS
                and min(a[0], b[0]) - EPS <= p[0] <= max(a[0], b[0]) + EPS
                and min(a[1], b[1]) - EPS <= p[1] <= max(a[1], b[1]) + EPS)
    return (on_seg(a, c, d) or on_seg(b, c, d)
            or on_seg(c, a, b) or on_seg(d, a, b))


def seg_seg_dist(a, b, c, d):
    if segs_intersect(a, b, c, d):
        return 0.0
    return min(seg_point_dist(a, c, d), seg_point_dist(b, c, d),
               seg_point_dist(c, a, b), seg_point_dist(d, a, b))


# ---------- polygons ----------

def poly_edges(poly):
    n = len(poly)
    for i in range(n):
        yield poly[i], poly[(i + 1) % n]


def poly_area(poly):
    """Signed shoelace area; abs() for magnitude."""
    s = 0.0
    for a, b in poly_edges(poly):
        s += a[0] * b[1] - b[0] * a[1]
    return s / 2.0


def is_simple(poly):
    """No self-intersections; non-adjacent edges must not touch."""
    if len(poly) < 3:
        return False
    if abs(poly_area(poly)) < EPS:
        return False
    edges = list(poly_edges(poly))
    n = len(edges)
    for i in range(n):
        for j in range(i + 1, n):
            if j == i or (j == (i + 1) % n) or (i == (j + 1) % n):
                continue
            if segs_intersect(edges[i][0], edges[i][1], edges[j][0], edges[j][1]):
                return False
    return True


def point_in_poly(p, poly):
    """Ray casting; boundary counts as inside (tolerance EPS via seg dist)."""
    for a, b in poly_edges(poly):
        if seg_point_dist(p, a, b) <= 1e-7:
            return True
    inside = False
    x, y = p
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            x_int = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_int:
                inside = not inside
        j = i
    return inside


def poly_contains_poly(outer, inner):
    """All inner vertices inside outer and no edge crossings."""
    if not all(point_in_poly(v, outer) for v in inner):
        return False
    for a, b in poly_edges(inner):
        for c, d in poly_edges(outer):
            if segs_intersect(a, b, c, d, closed=False):
                return False
    return True


def polys_overlap(p1, p2):
    """Interiors intersect (shared boundary point alone is not overlap)."""
    for a, b in poly_edges(p1):
        for c, d in poly_edges(p2):
            if segs_intersect(a, b, c, d, closed=False):
                return True
    c1 = interior_point(p1)
    c2 = interior_point(p2)
    if point_in_poly(c1, p2) or point_in_poly(c2, p1):
        return True
    # p1 fully inside p2 (or vice versa) with centroid oddities: vertex test
    if all(point_in_poly(v, p2) for v in p1):
        return True
    if all(point_in_poly(v, p1) for v in p2):
        return True
    return False


def poly_poly_dist(p1, p2):
    """Min distance between polygon boundaries; 0 if overlapping/touching."""
    if polys_overlap(p1, p2):
        return 0.0
    best = math.inf
    for a, b in poly_edges(p1):
        for c, d in poly_edges(p2):
            best = min(best, seg_seg_dist(a, b, c, d))
    return best


def poly_boundary_dist(p, poly):
    """Distance from point to polygon boundary (not signed)."""
    return min(seg_point_dist(p, a, b) for a, b in poly_edges(poly))


def poly_to_boundary_min_dist(inner, outer):
    """Min distance from inner polygon to outer polygon's boundary ring.

    Used for setbacks: requires inner already inside outer.
    """
    best = math.inf
    for a, b in poly_edges(inner):
        for c, d in poly_edges(outer):
            best = min(best, seg_seg_dist(a, b, c, d))
    return best


def interior_point(poly):
    """A point inside poly: its centroid if that lies in poly, else the
    midpoint of the widest span of a horizontal line through poly.

    A non-convex polygon's centroid can fall outside it (in the notch of an
    L or U shape), where polys_overlap would take it for an overlap with
    whatever sits in the notch.
    """
    c = centroid(poly)
    if point_in_poly(c, poly):
        return c
    best = None
    ys = sorted({p[1] for p in poly})
    for y0, y1 in zip(ys, ys[1:]):
        y = (y0 + y1) / 2.0  # between two vertex heights: meets no vertex
        xs = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                    for a, b in poly_edges(poly) if (a[1] > y) != (b[1] > y))
        for i in range(0, len(xs) - 1, 2):
            if best is None or xs[i + 1] - xs[i] > best[0]:
                best = (xs[i + 1] - xs[i], ((xs[i] + xs[i + 1]) / 2.0, y))
    return best[1] if best else c


def centroid(poly):
    a = poly_area(poly)
    if abs(a) < EPS:
        xs = sum(p[0] for p in poly) / len(poly)
        ys = sum(p[1] for p in poly) / len(poly)
        return (xs, ys)
    cx = cy = 0.0
    for p, q in poly_edges(poly):
        w = p[0] * q[1] - q[0] * p[1]
        cx += (p[0] + q[0]) * w
        cy += (p[1] + q[1]) * w
    return (cx / (6 * a), cy / (6 * a))


# ---------- polylines ----------

def polyline_length(line):
    return sum(dist(line[i], line[i + 1]) for i in range(len(line) - 1))


def polyline_poly_dist(line, poly):
    best = math.inf
    for i in range(len(line) - 1):
        a, b = line[i], line[i + 1]
        if point_in_poly(a, poly) or point_in_poly(b, poly):
            return 0.0
        for c, d in poly_edges(poly):
            best = min(best, seg_seg_dist(a, b, c, d))
    return best


def polyline_point_dist(line, p):
    return min(seg_point_dist(p, line[i], line[i + 1])
               for i in range(len(line) - 1))


def sightline_blocked(src, dst, obstacles, exclude=()):
    """True if segment src->dst crosses any obstacle polygon's interior.

    Touching an obstacle boundary does not count as blocking.
    """
    for idx, poly in enumerate(obstacles):
        if idx in exclude:
            continue
        crossings = 0
        for c, d in poly_edges(poly):
            if segs_intersect(src, dst, c, d, closed=False):
                crossings += 1
        if crossings >= 1:
            mid = ((src[0] + dst[0]) / 2, (src[1] + dst[1]) / 2)
            if crossings >= 2 or point_in_poly(mid, poly):
                return True
    return False


# ---------- rigid transforms (for metamorphic tests) ----------

def transform_point(p, *, dx=0.0, dy=0.0, theta=0.0, origin=(0.0, 0.0)):
    ox, oy = origin
    x, y = p[0] - ox, p[1] - oy
    c, s = math.cos(theta), math.sin(theta)
    return (x * c - y * s + ox + dx, x * s + y * c + oy + dy)


def transform_poly(poly, **kw):
    return [transform_point(p, **kw) for p in poly]


def transform_polyline(line, **kw):
    return [transform_point(p, **kw) for p in line]


# ---------- network connectivity ----------

def polylines_touch(l1, l2, tol):
    """True if any segment of l1 is within tol of any segment of l2."""
    for i in range(len(l1) - 1):
        for j in range(len(l2) - 1):
            if seg_seg_dist(l1[i], l1[i + 1], l2[j], l2[j + 1]) <= tol:
                return True
    return False


def connected_components(items, touch):
    """Union-find over items with a pairwise touch predicate."""
    parent = list(range(len(items)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if touch(items[i], items[j]):
                ra, rb = find(i), find(j)
                if ra != rb:
                    parent[ra] = rb
    comps = {}
    for i in range(len(items)):
        comps.setdefault(find(i), []).append(i)
    return list(comps.values())


def polyline_crosses_interior(line, poly):
    """True if the polyline passes THROUGH the polygon's interior.

    Touching the boundary (e.g. an attachment endpoint) does not count.
    """
    for i in range(len(line) - 1):
        a, b = line[i], line[i + 1]
        for c, d in poly_edges(poly):
            if segs_intersect(a, b, c, d, closed=False):
                return True
    for v in line:
        if point_in_poly(v, poly) and poly_boundary_dist(v, poly) > 1e-7:
            return True
    return False


# ---------------- 3D sightline (height-aware) ----------------

def seg_poly_cross_intervals(a, b, poly):
    """t-intervals of segment a->b whose interior lies inside simple poly."""
    ax, ay = a
    rx, ry = b[0] - ax, b[1] - ay
    ts = {0.0, 1.0}
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        sx, sy = q[0] - p[0], q[1] - p[1]
        den = rx * sy - ry * sx
        if abs(den) < 1e-12:
            continue
        t = ((p[0] - ax) * sy - (p[1] - ay) * sx) / den
        u = ((p[0] - ax) * ry - (p[1] - ay) * rx) / den
        if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
            ts.add(min(1.0, max(0.0, t)))
    out = []
    ts = sorted(ts)
    for t0, t1 in zip(ts, ts[1:]):
        if t1 - t0 < 1e-12:
            continue
        tm = (t0 + t1) / 2.0
        if point_in_poly((ax + rx * tm, ay + ry * tm), poly):
            out.append((t0, t1))
    return out


def sightline_blocked_3d(src, src_z, dst, dst_z, obstacles, heights,
                         exclude=()):
    """True iff the 3D ray src@src_z -> dst@dst_z is intercepted by the
    vertical extrusion [0, heights[i]] of any obstacle footprint."""
    for i, poly in enumerate(obstacles):
        if i in exclude:
            continue
        for t0, t1 in seg_poly_cross_intervals(src, dst, poly):
            z0 = src_z + (dst_z - src_z) * t0
            z1 = src_z + (dst_z - src_z) * t1
            if min(z0, z1) <= heights[i] + 1e-9:
                return True
    return False
