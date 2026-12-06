"""Derive Bold / Italic / BoldItalic bases from the system Monaco Regular.

Bold  : every outline is dilated uniformly by `d` (FontForge stroke + union), then
        * glyphs taller than `tall` get their own vertical extent mapped back
          (baseline, x-height, cap height and descenders stay where they were);
          short marks (= - ~ . _ ...) keep the dilation, so they grow around
          their own centre and the math axis does not move;
        * glyphs that would leave the cell are squeezed back horizontally to
          `W - 2*min_sb`.
Italic: a pure shear x' = x + tan(angle) * (y - y_pivot), applied after the
        ligatures are built so every ligature leans exactly like the letters.
Box drawing / block elements (U+2500..U+259F) are never altered: they must tile.
"""
from __future__ import annotations

import math

from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates

from . import geometry as G
from .assemble import _ff_glyph, make_glyph

KEEP_RANGES = [(0x2500, 0x259F)]


def _protected(font):
    cmap = font.getBestCmap()
    return {gn for cp, gn in cmap.items() if any(a <= cp <= b for a, b in KEEP_RANGES)}


def flatten(font):
    """Decompose every composite glyph (derived weights only)."""
    glyf = font["glyf"]
    for gn in font.getGlyphOrder():
        g = glyf[gn]
        if g.isComposite():
            coords, ends, flags = g.getCoordinates(glyf)
            cs, s = [], 0
            for e in ends:
                cs.append([(coords[i][0], coords[i][1], bool(flags[i] & 1)) for i in range(s, e + 1)])
                s = e + 1
            glyf.glyphs[gn] = make_glyph(cs, glyf)


def strip_hinting(font):
    for tag in ("fpgm", "prep", "cvt "):
        if tag in font:
            del font[tag]
    glyf = font["glyf"]
    for gn in font.getGlyphOrder():
        g = glyf[gn]
        if g.numberOfContours > 0 and hasattr(g, "program"):
            g.program.fromBytecode(b"")
    if "gasp" in font:
        font["gasp"].gaspRange = {0xFFFF: 0x000F}


def _contours(font, gn):
    glyf = font["glyf"]
    g = glyf[gn]
    if g.numberOfContours <= 0:
        return []
    coords, ends, flags = g.getCoordinates(glyf)
    out, s = [], 0
    for e in ends:
        out.append([(coords[i][0], coords[i][1], bool(flags[i] & 1)) for i in range(s, e + 1)])
        s = e + 1
    return out


def dilate(contours, d):
    """Uniform outward offset by d (quadratic in, quadratic out)."""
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
    lay.is_quadratic = False          # do the geometry in cubic, convert back after
    g.foreground = lay
    g.correctDirection()              # flattened mirrored composites come in reversed
    lay = g.foreground
    orig = lay.dup()
    g.stroke("circular", 2 * d, "butt", "miter")
    stroked = g.foreground
    orig.is_quadratic = stroked.is_quadratic
    stroked += orig
    g.foreground = stroked
    g.removeOverlap()
    g.addExtrema()
    g.simplify(0.5)
    lay = g.foreground
    lay.is_quadratic = True
    g.foreground = lay
    g.correctDirection()
    g.round()
    out = [G.drop_implied([(p.x, p.y, bool(p.on_curve)) for p in c]) for c in g.foreground]
    return _drop_false_holes(out, contours)


def _interior_point(c):
    b = G.bbox([c])
    for step in (31, 17, 9, 5):
        for y in range(int(b[1]) + 1, int(b[3]), step):
            for x in range(int(b[0]) + 1, int(b[2]), step):
                if G.inside([c], x, y):
                    return x, y
    return None


def _drop_false_holes(new, orig):
    """A stroke along a thin curve can fold over itself and leave a counter
    inside what was solid ink.  Keep a hole only if it lies in a hole (or in the
    background) of the original outline."""
    outer_sign = -1  # outer contours are clockwise: negative signed area
    keep = []
    for c in new:
        if G.signed_area(c) * outer_sign < 0:   # a hole
            pt = _interior_point(c)
            if pt and G.inside(orig, *pt):
                continue
        keep.append(c)
    return keep


def _stack(cs):
    """Contours sorted bottom -> top if they are separate pieces stacked with
    clear white between them (= ≡ ≈ ÷ ...), else None."""
    if len(cs) < 2 or any(G.signed_area(c) > 0 for c in cs):
        return None
    cs = sorted(cs, key=lambda c: G.bbox([c])[1])
    bbs = [G.bbox([c]) for c in cs]
    if any(bbs[i][3] >= bbs[i + 1][1] for i in range(len(bbs) - 1)):
        return None
    return cs


def restack(orig, new, keep):
    """Dilation eats the white between stacked bars (`=`: 194 -> 124).  Move the
    pieces apart around the glyph's centre so every gap is at least `keep` x its
    Regular height; the bars keep their Bold thickness."""
    so, sn = _stack(orig), _stack(new)
    if not so or not sn or len(so) != len(sn):
        return new
    bo = [G.bbox([c]) for c in so]
    bn = [G.bbox([c]) for c in sn]
    extra = [max(0.0, keep * (bo[i + 1][1] - bo[i][3]) - (bn[i + 1][1] - bn[i][3]))
             for i in range(len(bo) - 1)]
    total = sum(extra)
    out, acc = [], 0.0
    for i, c in enumerate(sn):
        if i:
            acc += extra[i - 1]
        dy = acc - total / 2
        out.append([(x, y + dy, on) for x, y, on in c])
    return out


def make_bold(font, d, tall, min_sb, W, gap_keep=0.0):
    flatten(font)
    protected = _protected(font)
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    for gn in font.getGlyphOrder():
        if gn in protected:
            continue
        cs = _contours(font, gn)
        if not cs:
            continue
        ob = G.bbox(cs)
        nc = dilate(cs, d)
        if gap_keep and ob[3] - ob[1] <= tall:
            nc = restack(cs, nc, gap_keep)
        nb = G.bbox(nc)
        # vertical: tall glyphs keep their own extremes
        if ob[3] - ob[1] > tall:
            sy = (ob[3] - ob[1]) / (nb[3] - nb[1])
            nc = [[(x, ob[1] + (y - nb[1]) * sy, on) for x, y, on in c] for c in nc]
        # horizontal: stay inside the cell.  Allowed box = the wider of the
        # original's own extent and [min_sb, adv - min_sb]; a glyph that grew past
        # it (wide letters, K/R/k legs that already touch the cell edge) is fitted
        # back into it by a horizontal scale, never shifted into a neighbour.
        adv = hmtx[gn][0]
        if adv > 0:
            lo = min(ob[0], min_sb)
            hi = max(ob[2], adv - min_sb)
            if nb[0] < lo or nb[2] > hi:
                a0, a1 = max(nb[0], lo), min(nb[2], hi)
                if nb[2] - nb[0] > hi - lo:          # too wide: centre on the original
                    cx = (ob[0] + ob[2]) / 2
                    half = (hi - lo) / 2
                    a0, a1 = max(lo, cx - half), min(hi, cx + half)
                sx = (a1 - a0) / (nb[2] - nb[0])
                nc = [[(a0 + (x - nb[0]) * sx, y, on) for x, y, on in c] for c in nc]
        nc = G.round_contours(nc)
        glyf.glyphs[gn] = make_glyph(nc, glyf)
        hmtx.metrics[gn] = (adv, G.bbox(nc)[0])
    strip_hinting(font)


def shear_font(font, angle_deg, pivot_y):
    """Italic: shear every outline (ligatures included) except box drawing."""
    flatten(font)
    t = math.tan(math.radians(angle_deg))
    protected = _protected(font)
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    for gn in font.getGlyphOrder():
        if gn in protected:
            continue
        g = glyf[gn]
        if g.numberOfContours <= 0:
            continue
        g.coordinates = GlyphCoordinates([(round(x + t * (y - pivot_y)), y) for x, y in g.coordinates])
        g.recalcBounds(glyf)
        hmtx.metrics[gn] = (hmtx[gn][0], g.xMin)
    strip_hinting(font)
    font["post"].italicAngle = -angle_deg
    font["hhea"].caretSlopeRise = 2048
    font["hhea"].caretSlopeRun = round(2048 * t)
    font["hhea"].caretOffset = round(-t * pivot_y) if pivot_y else 0
