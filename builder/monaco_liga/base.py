"""Load the system Monaco base, strip Apple-only tables, measure native geometry."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from fontTools.ttLib import TTFont

from . import geometry as G

logging.getLogger("fontTools").setLevel(logging.ERROR)

# AAT / bitmap / device tables that must not survive:
#  * morx/feat/prop/bsln : AAT shaping -- CoreText prefers morx over GSUB, so a
#    surviving morx would silently disable every OpenType ligature on macOS.
#  * bdat/bloc           : Apple embedded bitmaps (would show un-ligated, un-bold
#    bitmaps at small sizes).
#  * hdmx/Zapf/fdsc/fond/meta : stale device metrics / Mac-only metadata.
STRIP_TABLES = ["morx", "feat", "prop", "bsln", "bdat", "bloc", "hdmx", "Zapf", "fdsc", "fond", "meta"]


def load_base(path: str) -> TTFont:
    font = TTFont(path)
    for tag in STRIP_TABLES:
        if tag in font:
            del font[tag]
    # decompile everything now -- the glyph order is going to change later
    for tag in font.keys():
        font[tag]
    return font


def glyph_contours(font: TTFont, glyph_name: str):
    glyf = font["glyf"]
    g = glyf[glyph_name]
    if g.numberOfContours == 0:
        return []
    coords, ends, flags = g.getCoordinates(glyf)
    out, start = [], 0
    for e in ends:
        out.append([(coords[i][0], coords[i][1], bool(flags[i] & 1)) for i in range(start, e + 1)])
        start = e + 1
    return out


@dataclass
class Native:
    """Geometry measured from the base font (so Bold re-measures automatically)."""
    W: int
    names: dict                      # char -> glyph name
    contours: dict = field(default_factory=dict)  # char -> contours
    eq_bars: list = field(default_factory=list)   # [(y0, y1), ...] bottom->top
    equiv_bars: list = field(default_factory=list)
    hyphen: tuple = ()               # (x0, y0, x1, y1)
    minus: tuple = ()                # math bar (U+2212): (x0, y0, x1, y1)
    side: int = 0                    # side bearing of `=` / `<` / `>`
    axis: float = 0                  # tip height of `<` / `>`
    slash_slope: float = 0           # dx per dy of `/`
    slash_width: float = 0           # horizontal width of `/`
    bar: tuple = ()                  # `|` bbox
    ne_slash_y: tuple = ()           # vertical extent of the native `≠` slash
    le_bar: tuple = ()               # bottom bar of native `≤`
    le_chev_dy: int = 0              # vertical offset of chevron inside native `≤`
    chev_stroke: float = 0           # perpendicular arm thickness of `<`

    def c(self, ch):
        return self.contours[ch]


def measure(font: TTFont) -> Native:
    cmap = font.getBestCmap()
    hmtx = font["hmtx"]
    W = hmtx[cmap[ord("=")]][0]
    names = {chr(cp): gn for cp, gn in cmap.items()}
    n = Native(W=W, names=names)
    for cp, gn in cmap.items():
        if cp < 0x80 or cp in (0x2260, 0x2261, 0x2264, 0x2265, 0x2212, 0x2192):
            n.contours[chr(cp)] = glyph_contours(font, gn)

    def bars(ch):
        return sorted(((G.bbox([c])[1], G.bbox([c])[3]) for c in n.c(ch)))

    n.eq_bars = bars("=")
    n.equiv_bars = bars("≡")
    n.hyphen = G.bbox(n.c("-"))
    n.minus = G.bbox(n.c("−"))
    n.side = G.bbox(n.c("="))[0]
    gt = n.c(">")[0]
    tip = max(gt, key=lambda p: p[0])
    n.axis = tip[1]
    sl = n.c("/")[0]
    ys = sorted(set(p[1] for p in sl))
    lo = sorted(p[0] for p in sl if p[1] == ys[0])
    hi = sorted(p[0] for p in sl if p[1] == ys[-1])
    n.slash_slope = ((hi[0] + hi[1]) / 2 - (lo[0] + lo[1]) / 2) / (ys[-1] - ys[0])
    n.slash_width = ((lo[1] - lo[0]) + (hi[1] - hi[0])) / 2
    n.bar = G.bbox(n.c("|"))
    ne = G.bbox(n.c("≠"))
    n.ne_slash_y = (ne[1], ne[3])
    le = n.c("≤")
    le_bars = [G.bbox([c]) for c in le]
    le_bars.sort(key=lambda b: b[1])
    n.le_bar = le_bars[0]
    import math
    lt = n.c("<")[0]
    lb = G.bbox([lt])
    right = sorted(p[1] for p in lt if p[0] == lb[2])
    theta = math.atan2((lb[3] - lb[1]) / 2, lb[2] - lb[0])
    n.chev_stroke = (right[-1] - right[-2]) * math.cos(theta)
    n.le_chev_dy = int(le_bars[1][1] - G.bbox(n.c("<"))[1])
    return n
