"""Turn design parts into TrueType glyphs and inject them (plus calt) into the base.

Original glyphs are never touched: the TTFont keeps their glyf records verbatim,
new glyphs are appended at the end of the glyph order.
"""
from __future__ import annotations

from array import array

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib.tables import ttProgram
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphCoordinates

from . import geometry as G
from .features import SPACER, build_fea, lig_glyph_name

_FF = {}


def _ff_glyph():
    import fontforge
    if "font" not in _FF:
        f = fontforge.font()
        f.em = 2048
        f.is_quadratic = True
        _FF["font"] = f
        _FF["i"] = 0
    _FF["i"] += 1
    return _FF["font"].createChar(-1, f"tmp{_FF['i']}")


def _ff_load(contours, width=None):
    import fontforge
    g = _ff_glyph()
    lay = fontforge.layer()
    lay.is_quadratic = True
    for c in contours:
        fc = fontforge.contour()
        fc.is_quadratic = True
        for x, y, on in c:
            fc += fontforge.point(x, y, bool(on))
        fc.closed = True
        lay += fc
    g.foreground = lay
    if width is not None:
        g.width = int(width)
    return g


def _ff_read(g):
    out = []
    for c in g.foreground:
        pts = [(p.x, p.y, bool(p.on_curve)) for p in c]
        out.append(G.drop_implied(pts))
    return out


def ff_union(contours):
    """Boolean union via FontForge (removeOverlap) -> clockwise TrueType contours."""
    g = _ff_load(contours)
    g.removeOverlap()
    g.correctDirection()
    g.round()
    return _ff_read(g)


def ff_clip(contours, x0, x1):
    """Keep only the part of the outline with x0 <= x <= x1 (FontForge intersect)."""
    g = _ff_load([*contours, G.rect(x0, -5000, x1, 5000)])
    g.intersect()
    g.correctDirection()
    g.round()
    return _ff_read(g)


def ff_condense_to(contours, advance, target_width, tol=1.0):
    """Horizontally condense an outline to `target_width` (bbox width) with
    FontForge condenseExtend: counters and side bearings shrink, stem widths are
    preserved (unlike a plain horizontal scale, which would thin the strokes)."""
    cur = G.bbox(contours)
    if cur[2] - cur[0] <= target_width + tol:
        return contours
    lo, hi = 0.3, 1.0
    best = contours
    for _ in range(40):
        f = (lo + hi) / 2
        g = _ff_load(contours, advance)
        g.condenseExtend(f, 0)
        b = g.boundingBox()
        w = b[2] - b[0]
        if abs(w - target_width) <= tol:
            g.round()
            return _ff_read(g)
        if w > target_width:
            hi = f
        else:
            lo = f
        g.round()
        best = _ff_read(g)
    return best


def merge_parts(parts, hole_min=8000):
    """Fused designs: parts whose *ink* touches are unioned; parts that stand free
    keep their exact native points.  A union can leave a pin-hole where two
    outlines cross at a shallow angle (the `&&` junction): any new counter smaller
    than `hole_min` units² that none of the inputs had is filled."""
    parts = [p for p in parts if p]
    shapes = [G.shape(p) for p in parts]
    groups = [[i] for i in range(len(parts))]

    def touch(a, b):
        return any(shapes[i].intersects(shapes[j]) for i in a for j in b)

    changed = True
    while changed:
        changed = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if touch(groups[i], groups[j]):
                    groups[i] += groups.pop(j)
                    changed = True
                    break
            if changed:
                break
    out = []
    for grp in groups:
        cs = [c for i in grp for c in parts[i]]
        if len(grp) == 1:
            out += cs
            continue
        old_holes = [abs(G.signed_area(c)) for c in cs if G.signed_area(c) > 0]
        for c in ff_union(cs):
            a = G.signed_area(c)
            if 0 < a < hole_min and not any(abs(a - h) < 0.02 * h for h in old_holes):
                continue          # pin-hole created by the union
            out.append(c)
    return G.round_contours(out)


def place_parts(parts):
    """Non-fused designs: components must not touch; returned unchanged."""
    parts = [p for p in parts if p]
    shapes = [G.shape(p) for p in parts]
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            if shapes[i].intersects(shapes[j]):
                raise ValueError(f"non-fused components {i} and {j} touch")
    return G.round_contours([c for p in parts for c in p])


def make_glyph(contours, glyf):
    g = Glyph()
    if not contours:
        g.numberOfContours = 0
        return g
    pts, flags, ends = [], [], []
    for c in contours:
        for x, y, on in c:
            pts.append((int(x), int(y)))
            flags.append(1 if on else 0)
        ends.append(len(pts) - 1)
    g.numberOfContours = len(contours)
    g.coordinates = GlyphCoordinates(pts)
    g.flags = array("B", flags)
    g.endPtsOfContours = ends
    g.program = ttProgram.Program()
    g.program.fromBytecode(b"")
    g.recalcBounds(glyf)
    return g


def add_glyph(font, name, contours, advance):
    glyf = font["glyf"]
    order = font.getGlyphOrder()
    if name not in order:
        font.setGlyphOrder(order + [name])
        glyf.glyphOrder = font.getGlyphOrder()
    g = make_glyph(contours, glyf)
    glyf.glyphs[name] = g
    lsb = g.xMin if g.numberOfContours else 0
    font["hmtx"].metrics[name] = (advance, lsb)
    return g


def install_ligatures(font, native, built, entries, alternates=(), compositions=()):
    """built: {seq: contours in span coords}; entries: ordered calt list;
    alternates: [{glyph, base, after, chain, contours}]."""
    W = native.W
    names = native.names
    add_glyph(font, SPACER, [], W)
    for seq, contours in built.items():
        n = len(seq)
        shifted = G.translate(contours, -(n - 1) * W, 0)
        add_glyph(font, lig_glyph_name(seq, names), G.round_contours(shifted), W)
    for alt in alternates:
        add_glyph(font, alt["glyph"], G.round_contours(alt["contours"]), W)
    fea = build_fea([e for e in entries if e["seq"] in built], names, alternates, compositions)
    if "GSUB" in font:
        del font["GSUB"]
    addOpenTypeFeaturesFromString(font, fea)
    return fea
