"""Tiny outline toolkit for TrueType (quadratic) contours.

A contour is a list of ``(x, y, on_curve)`` tuples, closed implicitly, in TrueType
orientation (outer contours clockwise, counters counter-clockwise) exactly like the
glyphs of /System/Library/Fonts/Monaco.ttf.
"""
from __future__ import annotations

import math

Contour = list  # list[tuple[float, float, bool]]


# ---------------------------------------------------------------- primitives
def rect(x0, y0, x1, y1) -> Contour:
    """Axis-aligned rectangle, clockwise (same point order as Monaco's `-`)."""
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    return [(x0, y0, True), (x0, y1, True), (x1, y1, True), (x1, y0, True)]


def polygon(points) -> Contour:
    c = [(x, y, True) for x, y in points]
    return c if signed_area(c) < 0 else list(reversed(c))  # force clockwise


def translate(contours, dx=0, dy=0):
    return [[(x + dx, y + dy, on) for x, y, on in c] for c in contours]


def transform(contours, m):
    """Affine (a, b, c, d, e, f): x' = a x + c y + e ; y' = b x + d y + f."""
    a, b, c_, d, e, f = m
    out = []
    for c in contours:
        nc = [(a * x + c_ * y + e, b * x + d * y + f, on) for x, y, on in c]
        if a * d - b * c_ < 0:  # mirrored -> restore orientation
            nc = list(reversed(nc))
        out.append(nc)
    return out


def mirror_x(contours, axis_x):
    return transform(contours, (-1, 0, 0, 1, 2 * axis_x, 0))


# ---------------------------------------------------------------- measuring
def signed_area(c) -> float:
    a = 0.0
    n = len(c)
    for i in range(n):
        x0, y0, _ = c[i]
        x1, y1, _ = c[(i + 1) % n]
        a += x0 * y1 - x1 * y0
    return a / 2.0


def bbox(contours):
    xs = [p[0] for c in contours for p in c]
    ys = [p[1] for c in contours for p in c]
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def winding(contours, x, y) -> int:
    """Non-zero winding number (control polygon approximation)."""
    w = 0
    for c in contours:
        n = len(c)
        for i in range(n):
            x0, y0, _ = c[i]
            x1, y1, _ = c[(i + 1) % n]
            if y0 <= y < y1 or y1 <= y < y0:
                xi = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
                if xi > x:
                    w += 1 if y1 > y0 else -1
    return w


def inside(contours, x, y) -> bool:
    return winding(contours, x, y) != 0


def overlap_window(contours, y_lo, y_hi, x_from, x_to, step=1):
    """Return (xmin, xmax) of x in [x_from, x_to] for which BOTH points (x, y_lo)
    and (x, y_hi) lie inside `contours` -- i.e. where a horizontal bar band can end
    while being fully buried in the shape."""
    lo = hi = None
    sgn = 1 if x_to >= x_from else -1
    x = x_from
    while (x - x_to) * sgn <= 0:
        if inside(contours, x, y_lo + 0.5) and inside(contours, x, y_hi - 0.5):
            lo = x if lo is None else min(lo, x)
            hi = x if hi is None else max(hi, x)
        x += step * sgn
    return (lo, hi) if lo is not None else None


# ---------------------------------------------------------------- shapes
def slash_band(cx, cy, y0, y1, slope, width) -> Contour:
    """Parallelogram with Monaco `/` slope (dx per dy) and horizontal width,
    centred on (cx, cy), cut horizontally at y0 / y1."""
    def xl(y):
        return cx - width / 2 + (y - cy) * slope
    return polygon([(xl(y0), y0), (xl(y1), y1), (xl(y1) + width, y1), (xl(y0) + width, y0)])


def chevron(tip_x, cy, length, half_h, stroke, direction="<", cut="vertical") -> Contour:
    """Monaco-style chevron: two straight arms of perpendicular thickness `stroke`
    meeting in a sharp outer tip, arm ends cut vertically (like native `<`/`>`)."""
    theta = math.atan2(half_h, length)
    v = stroke / math.cos(theta)          # vertical thickness at the arm end
    d = v * length / half_h               # horizontal tip -> inner vertex
    s = 1 if direction == "<" else -1
    pts = [
        (tip_x, cy),
        (tip_x + s * length, cy + half_h),
        (tip_x + s * length, cy + half_h - v),
        (tip_x + s * d, cy),
        (tip_x + s * length, cy - half_h + v),
        (tip_x + s * length, cy - half_h),
    ]
    return polygon(pts)


def drop_implied(c: Contour) -> Contour:
    """Remove on-curve points that sit exactly between two off-curve points
    (TrueType stores those implicitly)."""
    n = len(c)
    out = []
    for i, (x, y, on) in enumerate(c):
        if on:
            px, py, pon = c[i - 1]
            nx, ny, non = c[(i + 1) % n]
            if not pon and not non and abs((px + nx) / 2 - x) < 0.51 and abs((py + ny) / 2 - y) < 0.51:
                continue
        out.append((x, y, on))
    return out


def round_contours(contours):
    return [[(int(round(x)), int(round(y)), on) for x, y, on in c] for c in contours]


# ---------------------------------------------------------------- ink geometry
def flatten(c: Contour, steps: int = 8):
    """Quadratic TrueType contour -> polyline [(x, y)] (implied points expanded)."""
    n = len(c)
    if all(p[2] for p in c):
        return [(x, y) for x, y, _ in c]
    exp = []
    for i in range(n):
        x, y, on = c[i]
        exp.append((x, y, on))
        nx, ny, non = c[(i + 1) % n]
        if not on and not non:
            exp.append(((x + nx) / 2, (y + ny) / 2, True))
    k = next(i for i, p in enumerate(exp) if p[2])
    exp = exp[k:] + exp[:k]
    m = len(exp)
    out, i = [], 0
    while i < m:
        x, y, _ = exp[i]
        out.append((x, y))
        cx, cy, con = exp[(i + 1) % m]
        if not con:
            ex, ey, _ = exp[(i + 2) % m]
            for s in range(1, steps):
                t = s / steps
                out.append(((1 - t) ** 2 * x + 2 * (1 - t) * t * cx + t * t * ex,
                            (1 - t) ** 2 * y + 2 * (1 - t) * t * cy + t * t * ey))
            i += 2
        else:
            i += 1
    return out


def shape(contours):
    """Ink of an outline as a shapely geometry (outer contours minus counters)."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    outs, holes = [], []
    for c in contours:
        pts = flatten(c)
        if len(pts) < 3:
            continue
        p = Polygon(pts).buffer(0)
        (outs if signed_area(c) < 0 else holes).append(p)
    s = unary_union(outs) if outs else Polygon()
    if holes:
        s = s.difference(unary_union(holes))
    return s


def ink_distance(a, b) -> float:
    """Shortest white distance between two outlines (0 if they touch/overlap).
    a, b: contour lists or shapely geometries."""
    sa = a if hasattr(a, "distance") else shape(a)
    sb = b if hasattr(b, "distance") else shape(b)
    return 0.0 if sa.intersects(sb) else sa.distance(sb)
