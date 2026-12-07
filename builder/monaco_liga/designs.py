"""Parametric Monaco-native ligature designs.

Every design works in *span coordinates*: an n-character ligature occupies
x in [0, n*W].  The finished glyph is shifted by -(n-1)*W and placed on the last
character (Fira-Code style spacer mechanism), so the total advance is exactly n*W.

All numbers come from `Native` (measured on the current weight's base glyphs) or
from config/params.toml -- nothing is hard-coded per weight.
"""
from __future__ import annotations

import math

from . import geometry as G

REGISTRY: dict = {}
FUSE: dict = {}          # seq -> True: parts that touch are unioned into one outline
                         #        False: components must stay separate (min_gap apart)

MIRROR = {"<": ">", ">": "<", "(": ")", ")": "(", "[": "]", "]": "[", "{": "}", "}": "{"}


def design(*seqs, fuse=True):
    def deco(fn):
        for s in seqs:
            REGISTRY[s] = fn
            FUSE[s] = fuse
        return fn
    return deco


def symmetric(seq):
    """`</>` `<*>` `::` ...: the sequence reads the same mirrored."""
    return "".join(MIRROR.get(c, c) for c in reversed(seq)) == seq


class Ctx:
    def __init__(self, native, params):
        self.n = native
        self.p = params
        self.W = native.W

    # ------------------------------------------------------------ helpers
    def comp(self, ch, cell, dx=0, dy=0):
        return G.translate(self.n.c(ch), cell * self.W + dx, dy)

    def pitch(self, seq):
        return self.p["pitch"].get(seq, self.p["pitch"]["default"])

    @property
    def min_gap(self):
        return self.p["geometry"]["min_gap"]

    def pitched(self, seq, k=None, dys=None):
        """Native components with their centres re-pitched by factor k around the
        centre of the group (k = 1 -> untouched native spacing)."""
        k = self.pitch(seq) if k is None else k
        n = len(seq)
        mid = n * self.W / 2
        parts = []
        for i, ch in enumerate(seq):
            c = (i + 0.5) * self.W
            dx = round(mid + k * (c - mid) - c)
            parts.append(self.comp(ch, i, dx, dys[i] if dys else 0))
        return parts

    def space(self, parts, n, gaps=None, sym=False, centre=True, floors=None):
        """Re-place separate components (left to right) by their real ink distance.

        The white between neighbours is what the pitched layout gave, but never less
        than `min_gap` (so a heavier weight is pushed apart instead of colliding) --
        nor more than the plain, unligated text has (`floors`), so a ligature never
        spreads wider than its own cells;
        `gaps` overrides it per pair; `sym` makes all gaps equal (mirror-symmetric
        groups such as `</>`).  Every component also keeps `min_gap` from all the
        earlier ones.  The group is then centred on its ink in the n-cell span."""
        from shapely import affinity
        shapes = [G.shape(p) for p in parts]
        target = []
        for i in range(len(parts) - 1):
            if gaps is not None and gaps[i] is not None:
                target.append(gaps[i])
            else:
                floor = self.min_gap if floors is None else min(self.min_gap, floors[i])
                target.append(max(G.ink_distance(shapes[i], shapes[i + 1]), floor))
        if sym and target:
            target = [max(target)] * len(target)
        out = [parts[0]]
        placed = [shapes[0]]
        for i in range(1, len(parts)):
            sh = shapes[i]

            def ok(dx):
                moved = affinity.translate(sh, dx, 0)
                if G.ink_distance(placed[-1], moved) < target[i - 1]:
                    return False
                return all(G.ink_distance(q, moved) >= min(self.min_gap, target[i - 1])
                           for q in placed[:-1])

            if ok(0):   # can it come closer (a gap override below the current one)?
                lo, hi = -self.W, 0.0
                if ok(lo):
                    hi = lo
            else:
                lo, hi = 0.0, 2.0 * self.W
            for _ in range(24):          # smallest dx that is still ok
                mid = (lo + hi) / 2
                if ok(mid):
                    hi = mid
                else:
                    lo = mid
            dx = round(hi)
            out.append(G.translate(parts[i], dx, 0))
            placed.append(affinity.translate(sh, dx, 0))
        return _centre_parts(self, out, n) if centre else out

    def regroup(self, seq, k=None, dys=None, gaps=None):
        """Pitched native components, then spaced by ink and centred."""
        nat = self.pitched(seq, 1.0, dys)
        floors = [G.ink_distance(nat[i], nat[i + 1]) for i in range(len(nat) - 1)]
        return self.space(self.pitched(seq, k, dys), len(seq), gaps=gaps, sym=symmetric(seq),
                          floors=floors)

    def single_band(self):
        b = self.n.minus
        return (b[1], b[3])

    def end_inside(self, head, band, toward):
        """x where a horizontal band should end so that its end is buried inside
        `head` (middle of the admissible window). toward = +1 (head on the right)."""
        hb = G.bbox(head)
        win = G.overlap_window(head, band[0], band[1], hb[0], hb[2])
        if win is None:
            raise ValueError("band does not cross head")
        return round((win[0] + win[1]) / 2)

    def head(self, ch, cell, dy=0):
        return self.comp(ch, cell, 0, dy)


# ====================================================================== arrows
def _shaft_x(ctx, ch, cell, side):
    """Natural start/end x of a shaft drawn from character `ch` in `cell`."""
    W = ctx.W
    if ch == "-":
        return cell * W + (ctx.n.hyphen[0] if side == "L" else ctx.n.hyphen[2])
    return cell * W + (ctx.n.side if side == "L" else W - ctx.n.side)


def _bar_x(ctx, cell):
    b = ctx.n.bar
    return cell * ctx.W + b[0], cell * ctx.W + b[2]


def _chevron_run(ctx, run, first_cell, side):
    """Place a run of chevrons at one end of an arrow.  The outermost one keeps its
    native cell; the others close up toward it, `_chev_gap` tip to tip.
    Returns [(contours, inward?)] ordered outermost -> innermost."""
    W, gap = ctx.W, _chev_gap(ctx)
    k = len(run)
    out = []
    for j in range(k):  # j = 0 is the outermost
        i = j if side == "L" else k - 1 - j
        cell = first_cell + i
        move = round((W - gap) * j) * (-1 if side == "L" else 1)
        ch = run[i]
        inward = (ch == ">") if side == "L" else (ch == "<")
        out.append((ctx.comp(ch, cell, move), inward))
    return out


def _arrow_end(ctx, run, first_cell, side, bands, natural_ch, arrow_has_head):
    """Returns (parts, {band: x}) for one end of an arrow."""
    W = ctx.W
    parts, ends = [], {}
    if not run:
        # no head on this side: the shaft ends where the last shaft character's own
        # stroke ends (for side R, first_cell == n is one past the last cell)
        x = _shaft_x(ctx, natural_ch, first_cell if side == "L" else first_cell - 1, side)
        return parts, {b: x for b in bands}
    if set(run) == {"|"}:
        # bar stop(s): head-high bars in arrows, full native bars in turnstiles
        hb = G.bbox(ctx.n.c(">"))
        y0, y1 = (hb[1], hb[3]) if arrow_has_head else (ctx.n.bar[1], ctx.n.bar[3])
        k = len(run)
        pitch = ctx.pitch("||") * W
        xs = []
        for j in range(k):  # j = 0 innermost
            cell_x = (first_cell + (k - 1 if side == "L" else 0)) * W
            off = -j * pitch if side == "L" else j * pitch
            x0 = cell_x + ctx.n.bar[0] + off
            parts.append([G.rect(x0, y0, x0 + ctx.n.bar[2] - ctx.n.bar[0], y1)])
            xs.append(x0)
        inner = xs[0] + (ctx.n.bar[2] - ctx.n.bar[0]) / 2
        return parts, {b: round(inner) for b in bands}
    chevs = _chevron_run(ctx, run, first_cell, side)
    inner, inner_in = chevs[-1]
    parts = [c for c, _ in chevs[:-1]]
    if inner_in and len(bands) > 1:
        cut, x = _fold(ctx, inner, bands, side)
        parts.append(cut)
        return parts, {b: x for b in bands}
    # the shaft only reaches the innermost chevron; outer ones stand free in front
    parts.append(inner)
    for b in bands:
        ends[b] = ctx.end_inside(inner, b, 1 if side == "R" else -1)
    return parts, ends


ARROW_RE = None


def parse_arrow(seq):
    import re
    m = re.match(r"^([<>|]*)([-=]+)([<>|]*)$", seq)
    return m.groups() if m else None


@design("->", "-->", "<-", "<--", "<->", "=>", "<=>", "==>", "<==", "<==>", "<<->>",
        "->>", "<<-", ">>-", "-<<", ">->", "<-<", "-<", ">-", "|->", "<-|", "|=>", "<=|",
        "=>>", "<<=", ">>=", "=<<", "<=<", ">=>",
        "|-", "-|", "||-", "|=", "||=")
def arrows(ctx, seq):
    """Arrow grammar: [heads|bars] shaft [heads|bars].
    shaft  '-' -> native minus bar on the < > + axis ; '=' -> the two native = bars
    heads  native < / > outlines; runs nest `_chev_gap` apart and the shaft only
           reaches the innermost one; an outward head takes the shaft through its
           notch; an inward one (feather / bind) takes a single shaft into its tip
           and folds a double shaft out of its arms (`_fold`); bars '|' stop the
           shaft (head-high in arrows, full height in turnstiles ⊢ ⊨ ⊣).
    Figures with a bar end are centred on their ink in the span."""
    L, S, R = parse_arrow(seq)
    n = len(seq)
    bands = [ctx.single_band()] if "=" not in S else list(ctx.n.eq_bars)
    has_head = any(c in "<>" for c in L + R)
    lp, lx = _arrow_end(ctx, L, 0, "L", bands, S[0], has_head)
    rp, rx = _arrow_end(ctx, R, n - len(R), "R", bands, S[-1], has_head)
    parts = lp + rp
    for b in bands:
        parts.append([G.rect(lx[b], b[0], rx[b], b[1])])
    if not has_head or "|" in L + R:
        parts = _centre_parts(ctx, parts, n)
    return parts


# ===================================================================== equals
def _bars(ctx, bands, x0, x1):
    return [[G.rect(x0, b[0], x1, b[1]) for b in bands]]


@design("==")
def eq2(ctx, seq):
    n, W, s = len(seq), ctx.W, ctx.n.side
    return _bars(ctx, ctx.n.eq_bars, s, n * W - s)


@design("===")
def eq3(ctx, seq):
    n, W, s = len(seq), ctx.W, ctx.n.side
    bands = ctx.n.equiv_bars if ctx.p["variant"].get("===") == "triple" else ctx.n.eq_bars
    return _bars(ctx, bands, s, n * W - s)


def slash_span(ctx, bands):
    """Vertical extent of the ≠ / ≢ slash.

    native : overhang of Monaco's own ≠ (186 units beyond the bars)
    opbox  : the math-operator box of `+ < >` (0..1086), but never less than the
             native overhang -- `!=` then stands exactly as tall as `<`, `>`, `+`
    long   : the proportion the old Fira-Code `!=` had (slash ≈ 3.1 × bar block)

    In every mode the overhang (same above and below) is capped so the slash
    never reaches lower than `ne_desc_margin` above the descender of `p`: a taller
    bar block (Bold `≡` in `!==`) gets a shorter overhang instead of running into
    the line's descent.
    """
    g = ctx.p["geometry"]
    mode = ctx.p["variant"].get("!=", "opbox")
    lo, hi = bands[0][0], bands[-1][1]
    nat = g["ne_overhang_native"]
    floor = G.bbox(ctx.n.c("p"))[1] + g["ne_desc_margin"]
    cap = lo - floor
    if mode == "native":
        o = min(nat, cap)
        return lo - o, hi + o
    if mode == "long":
        o = min(g["ne_overhang_long"], cap)
        return lo - o, hi + o
    box = G.bbox(ctx.n.c("+"))
    return max(floor, min(box[1], lo - nat)), max(box[3], hi + min(nat, cap))


def _slashed(ctx, seq, bands):
    n, W, s = len(seq), ctx.W, ctx.n.side
    parts = _bars(ctx, bands, s, n * W - s)
    y0, y1 = slash_span(ctx, bands)
    cy = (bands[0][0] + bands[-1][1]) / 2
    parts.append([G.slash_band(n * W / 2, cy, y0, y1, ctx.n.slash_slope, ctx.n.slash_width)])
    return parts


@design("!=")
def ne2(ctx, seq):
    return _slashed(ctx, seq, ctx.n.eq_bars)


@design("!==")
def ne3(ctx, seq):
    bands = ctx.n.equiv_bars if ctx.p["variant"].get("===") == "triple" else ctx.n.eq_bars
    return _slashed(ctx, seq, bands)


# ================================================================ <=  >=
@design("<=", ">=")
def le_ge(ctx, seq):
    """variant "<="    : "native" (Monaco's own ≤ / ≥ layout, one cell wide, centred)
                         | "wide" (Fira-proportioned layout, wider & vertically
                           balanced near the math axis, Monaco native strokes)
       variant "<=bar" : "flat" (horizontal bar, Fira ss02 style)
                         | "slanted" (⩽: bar parallel to lower arm, Fira default)."""
    import math
    W = ctx.W
    g = ctx.p["geometry"]
    var = ctx.p["variant"].get("<=", "native")
    bar = ctx.p["variant"].get("<=bar", "flat")
    if var == "native" and bar == "flat":
        glyph = "≤" if seq[0] == "<" else "≥"
        return [G.translate(ctx.n.c(glyph), W / 2, 0)]   # pure reuse

    eq_h = ctx.n.eq_bars[0][1] - ctx.n.eq_bars[0][0]
    eq_gap = ctx.n.eq_bars[1][0] - ctx.n.eq_bars[0][1]
    if var == "wide":
        width = g["le_wide_width"]
        half_h = g["le_wide_half_h"]
        y_center = g["le_wide_cy"]
        stroke = ctx.n.chev_stroke
        theta = math.atan2(half_h, width)
        v = stroke / math.cos(theta)
        tip_x = round(W - width / 2)
        if bar == "flat":
            gap = round(eq_gap * g["le_flat_gap_ratio"])
            total_h = 2 * half_h + gap + eq_h
            y0 = round(y_center - total_h / 2)
            cy = y0 + eq_h + gap + half_h
            chev = G.chevron(tip_x, cy, width, half_h, stroke, "<")
            parts = [[chev], [G.rect(tip_x, y0, tip_x + width, y0 + eq_h)]]
        else:
            perp_gap = eq_gap * g["le_slant_gap_ratio"]
            gap_v = perp_gap / math.cos(theta)
            shift_y = v + gap_v
            total_h = 2 * half_h + shift_y
            y_bot = round(y_center - total_h / 2)
            cy = y_bot + shift_y + half_h
            chev = G.chevron(tip_x, cy, width, half_h, stroke, "<")
            slope = half_h / width
            x0 = tip_x + g["le_slant_inset"]
            x1 = tip_x + width

            def bar_top(x):
                return cy - slope * (x - tip_x) - gap_v

            parts = [[chev], [G.polygon([
                (x0, bar_top(x0) - v), (x0, bar_top(x0)),
                (x1, bar_top(x1)), (x1, bar_top(x1) - v),
            ])]]
    else:
        chev = G.translate(ctx.n.c("<"), W / 2, ctx.n.le_chev_dy)[0]
        cb = G.bbox([chev])
        right = sorted(p[1] for p in chev if abs(p[0] - cb[2]) < 0.5)
        v = right[-1] - right[-2]                       # arm thickness (vertical)
        slope = (cb[3] - cb[1]) / 2 / (cb[2] - cb[0])
        x0 = cb[0] + g["le_slant_inset"]
        x1 = cb[2]

        def top(x):  # top edge of the bar, ends at y = v on the right
            return v + slope * (x1 - x)
        parts = [[chev], [G.polygon([(x0, top(x0) - v), (x0, top(x0)), (x1, top(x1)), (x1, 0)])]]
    if seq[0] == ">":
        parts = [G.mirror_x(p, W) for p in parts]
    return parts


# ============================================================ punctuation groups
@design("::", ":::", "..", "...", "!!", "??", "?.", "//", "///", "/*", "*/",
        "#:", "#!", "||", "**", "##", "###", "####", fuse=False)
def regroup(ctx, seq):
    return ctx.regroup(seq)


@design("***", fuse=False)
def triple_star(ctx, seq):
    """Asterism-style arch (Fira proportion, adapted to Monaco's high `*`):
    outer asterisks drop slightly and the middle rises so the arch reads clearly
    without clipping above the line."""
    g = ctx.p["geometry"]
    od, md = g["star3_outer_dy"], g["star3_mid_dy"]
    return ctx.regroup(seq, dys=[od, md, od])


@design(":=", fuse=False)
def colon_eq(ctx, seq):
    # colon re-centred on the `=` axis, pulled toward it
    c = G.bbox(ctx.n.c(":"))
    eqc = (ctx.n.eq_bars[0][0] + ctx.n.eq_bars[-1][1]) / 2
    dy = round(eqc - (c[1] + c[3]) / 2)
    return ctx.regroup(seq, dys=[dy, 0])


@design("--", "---")
def dashes(ctx, seq):
    n, W, h = len(seq), ctx.W, ctx.n.hyphen
    return [[G.rect(h[0], h[1], (n - 1) * W + h[2], h[3])]]


@design("++", "+++")
def pluses(ctx, seq):
    """Joined double/triple plus (⧺): one continuous native bar, stems re-pitched
    to Fira proportion (~0.83W), keeping full native outer arms."""
    n, W = len(seq), ctx.W
    plus = ctx.n.c("+")[0]
    pb = G.bbox([plus])
    ys = _ink_runs([plus], pb[0] + 10, pb[1], pb[3])[0]          # bar band
    xs = []
    for x in range(int(pb[0]), int(pb[2]) + 1, 2):   # stem = ink above the bar
        if G.inside([plus], x, ys[1] + 40):
            xs.append(x)
    stem = (min(xs), max(xs) + 2)
    arm = stem[0] - pb[0]
    k = ctx.pitch(seq)
    mid = n * W / 2
    stems = []
    for i in range(n):
        c = (i + 0.5) * W
        dx = round(mid + k * (c - mid) - c) + i * W
        stems.append((stem[0] + dx, stem[1] + dx))
    parts = [[G.rect(stems[0][0] - arm, ys[0], stems[-1][1] + arm, ys[1])]]
    parts += [[G.rect(x0, pb[1], x1, pb[3])] for x0, x1 in stems]
    return parts


@design("<!--", fuse=False)
def html_comment(ctx, seq):
    """`<` `!` and one long dash: `!` pulled to `min_gap` from `<`, the dash starts
    `min_gap` after the `!` and sits at the native hyphen height, like `--` `---`
    (so `<!---` does not jump)."""
    W = ctx.W
    h = ctx.n.hyphen
    lt = ctx.comp("<", 0)
    ex = ctx.comp("!", 1)
    lt, ex = ctx.space([lt, ex], 2, gaps=[ctx.min_gap], centre=False)
    x0 = G.bbox(ex)[2] + ctx.min_gap
    return [lt, ex, [G.rect(x0, h[1], 3 * W + h[2], h[3])]]


# ================================================= ligatures restored on request
# Reference: Fira Code 6.2 (the source the other 133 were grafted from).  Only the
# *layout rules* are taken from it; every outline is Monaco's own.



@design("&&", fuse=False)
def amp_amp(ctx, seq):
    """Fira `ampersand_ampersand.liga` pulls the two ampersands together; here they
    interlock but never fuse: in every weight the second `&` slides toward the
    first until `amp_gap` of white is left between them."""
    gap = ctx.p["geometry"]["amp_gap"]
    return ctx.space([ctx.comp("&", 0), ctx.comp("&", 1)], 2, gaps=[gap])


@design("www", fuse=False)
def www(ctx, seq):
    """Fira `w_w_w.liga` made lighter: the run is `www_span_ratio` of three loose
    w's, each w condensed only as far as that needs (stems kept), and the
    neighbouring top terminals stay `www_gap` apart instead of being welded."""
    from .assemble import ff_condense_to
    W = ctx.W
    g = ctx.p["geometry"]
    wb = G.bbox(ctx.n.c("w"))
    natural = 2 * W + wb[2] - wb[0]
    span = natural * g["www_span_ratio"]
    gap = g["www_gap"]
    w = ff_condense_to(ctx.n.c("w"), W, (span - 2 * gap) / 3)
    parts = [G.translate(w, i * W, 0) for i in range(3)]
    return ctx.space(parts, 3, gaps=[gap, gap])


@design("~@")
def tilde_at(ctx, seq):
    """Fira `asciitilde_at.liga`: the tilde keeps its own height and the `@` stays
    put; the tilde's rising right tail runs into the left side of the @ ring.
    Monaco's tail stops 58 units short of the ring, so the tilde slides right
    until the tail is buried in the ring stroke.  Centred on its ink."""
    at = ctx.comp("@", 1)
    tl = ctx.n.c("~")
    tb = G.bbox(tl)
    ring_x = G.bbox(at)[0]
    dx = round(ring_x - tb[2] + ctx.p["geometry"]["tilde_at_bury"])
    return _centre_parts(ctx, [G.translate(tl, dx, 0), at], 2)


@design("~=", fuse=False)
def tilde_eq(ctx, seq):
    """No standard: Fira Code removed `~=` in 3.0 (#381 -- it drew ≃, but `~=`
    means "not equal" in Lua/MATLAB).  Neutral treatment only: both glyphs stay
    intact and legible; the tilde is centred on the `=` axis and the pair is
    optically tightened.  No fusion, no ≃ / ≠ semantics."""
    lo, hi = ctx.n.eq_bars
    eqc = (lo[0] + hi[1]) / 2
    tb = G.bbox(ctx.n.c("~"))
    dy = round(eqc - (tb[1] + tb[3]) / 2)
    return ctx.regroup(seq, dys=[dy, 0])


# ============================================ contextual alternates (not ligatures)
# Fira Code 3.0+ default: `l` after F / T / I (and after an already lowered l)
# becomes `l.salt_low`, an `l` whose top is cut down to cap height so its flag
# lines up with the arm of F / bar of T / serif of I.  (Fira's full Fl/Tl
# ligatures were dropped to the optional ss10 after #902.)
ALTERNATES = {}


def alternate(name, base, after, chain=True):
    def deco(fn):
        ALTERNATES[name] = {"base": base, "after": after, "chain": chain, "fn": fn}
        return fn
    return deco


@alternate("l.salt_low", "l", ["F", "T", "I"])
def l_low(ctx):
    """Native `l` with every point of its top flag moved down by
    (top of l - cap height); the stem shortens, nothing else changes.
    Monaco: flag 1458..1614 -> 1396..1552, exactly the band of F's arm."""
    l = ctx.n.c("l")
    top = G.bbox(l)[3]
    cap = G.bbox(ctx.n.c("F"))[3]
    d = top - cap
    flag_bottom = sorted(set(p[1] for c in l for p in c))[-2]  # lower edge of the flag
    return [[(x, y - d if y >= flag_bottom else y, on) for x, y, on in c] for c in l]


# =========================================================== phase 2 families
def _axis(ctx):
    return ctx.n.axis


def _eq_mid(ctx):
    lo, hi = ctx.n.eq_bars
    return (lo[0] + hi[1]) / 2


def _vcenter(ctx, ch):
    b = G.bbox(ctx.n.c(ch))
    return (b[1] + b[3]) / 2


def _centre_parts(ctx, parts, n):
    bb = G.bbox([c for p in parts for c in p])
    dx = round(n * ctx.W / 2 - (bb[0] + bb[2]) / 2)
    return [G.translate(p, dx, 0) for p in parts]


# ------------------------------------------------- re-spaced punctuation groups
# (seq) -> per-character vertical alignment rule; pitch factors in params.toml
REGROUP_DY = {
    "<*": {1: "axis"}, "*>": {0: "axis"}, "<*>": {1: "axis"},
    ".=": {0: "eq"}, ".-": {0: "hyphen"},
}


@design("..<", "..=", ".?", "!!.", ";;", "%%", "*>", "<*", "<*>",
        "<$", "$>", "<$>", "<+", "+>", "<+>", "<:", ":<", ":>", ">:", "</", "/>", "</>",
        "?=", "^=", "=!=", "=:=", "::=", ".=", ".-",
        "#?", "#=", "#(", "#[", "#{", "#_", "]#", "<|>", fuse=False)
def regroup_aligned(ctx, seq):
    rules = REGROUP_DY.get(seq, {})
    dys = []
    for i, ch in enumerate(seq):
        r = rules.get(i)
        if r == "axis":
            dys.append(round(_axis(ctx) - _vcenter(ctx, ch)))
        elif r == "eq":
            dys.append(round(_eq_mid(ctx) - _vcenter(ctx, ch)))
        elif r == "hyphen":
            h = ctx.n.hyphen
            dys.append(round((h[1] + h[3]) / 2 - _vcenter(ctx, ch)))
        else:
            dys.append(0)
    return ctx.regroup(seq, dys=dys)


# ------------------------------------------------------------- slashed equals
@design("=/=")
def eq_slash_eq(ctx, seq):
    return _slashed(ctx, seq, ctx.n.eq_bars)


@design("/=", "/==", fuse=False)
def slash_eq(ctx, seq):
    """`/=` is divide-assign in C/Rust/JS/Python/Go, so by default it is NOT drawn
    as ≠: `/` and the `=` (or the joined `==`) stay apart, optically tightened.
    variant "/=" = "ne" gives the Haskell ≠ (slash across the bars)."""
    n, W, s = len(seq), ctx.W, ctx.n.side
    bands = ctx.n.eq_bars
    if ctx.p["variant"].get("/=", "spaced") == "ne":
        parts = _bars(ctx, bands, s, n * W - s)
        y0, y1 = slash_span(ctx, bands)
        cy = (bands[0][0] + bands[-1][1]) / 2
        cx = W / 2 + ctx.p["geometry"]["slash_eq_shift"]
        parts.append([G.slash_band(cx, cy, y0, y1, ctx.n.slash_slope, ctx.n.slash_width)])
        return parts
    pair = ctx.pitched("/=")
    gap = G.ink_distance(pair[0], pair[1])
    gap = max(gap, ctx.min_gap)
    bars = [G.rect(W + s, b[0], n * W - s, b[1]) for b in bands]
    return ctx.space([ctx.comp("/", 0), bars], n, gaps=[gap])


# ------------------------------------------------------------------ underscores
@design("__")
def underscores(ctx, seq):
    n, W = len(seq), ctx.W
    u = G.bbox(ctx.n.c("_"))
    return [[G.rect(u[0], u[1], (n - 1) * W + u[2], u[3])]]


@design("_|_")
def up_tack(ctx, seq):
    """⊥: native bar standing on one continuous native underscore."""
    W = ctx.W
    u = G.bbox(ctx.n.c("_"))
    return [[G.rect(u[0], u[1], 2 * W + u[2], u[3])], ctx.comp("|", 1)]


def _ink_runs(cs, x, y0, y1, step=2):
    """[(y_lo, y_hi)] of ink along the vertical line at x."""
    runs, cur = [], None
    for y in range(int(y0) - 2, int(y1) + 3, step):
        if G.inside(cs, x, y):
            cur = [y, y] if cur is None else [cur[0], y]
        elif cur:
            runs.append(tuple(cur))
            cur = None
    if cur:
        runs.append(tuple(cur))
    return runs


# --------------------------------------------------------------------- hashes


# --------------------------------------------------------------------- wedges
@design("/\\", "\\/")
def wedges(ctx, seq):
    """∧ / ∨: the two native slashes pulled together until their tips coincide
    (flat apex, same as Monaco's own ∧ ∨)."""
    W = ctx.W
    a = G.bbox(ctx.n.c(seq[0]))
    b = G.bbox(ctx.n.c(seq[1]))
    top = seq == "/\\"
    ca = ctx.n.c(seq[0])[0]
    cb = ctx.n.c(seq[1])[0]
    ya = a[3] if top else a[1]
    xa = [p[0] for p in ca if p[1] == ya]
    xb = [p[0] + W for p in cb if p[1] == ya]
    s = round((min(xb) - min(xa)) / 2)
    return [ctx.comp(seq[0], 0, s), ctx.comp(seq[1], 1, -s)]


# ------------------------------------------------------------------ diamond <>
@design("<>")
def diamond(ctx, seq):
    """◇: the native chevrons slide together until their arm ends overlap."""
    W = ctx.W
    lt = G.bbox(ctx.n.c("<"))
    gt = G.bbox(ctx.n.c(">"))
    gap = (W + gt[0]) - lt[2]
    s = round((gap + ctx.p["geometry"]["diamond_overlap"]) / 2)
    return [ctx.comp("<", 0, s), ctx.comp(">", 1, -s)]


# ------------------------------------------------------------------ triangles


@design("|>", "<|", "||>", "<||", "|||>", "<|||")
def triangles(ctx, seq):
    """▷ ◁ (Fira): `tri_scale` x native chevron closed by a bar of its own height;
    extra `|` have that same height and centre and the `||` spacing.  Centred on
    the ink.  (`<|>` is not a triangle: see regroup_aligned.)"""
    n, W = len(seq), ctx.W
    bw = ctx.n.bar[2] - ctx.n.bar[0]
    ch = "<" if seq[0] == "<" else ">"
    nbars = seq.count("|")
    scale = ctx.p["geometry"]["tri_scale"]
    chev, bar, (y0, y1) = _tri_parts(ctx, ch, 0, scale)
    parts = [chev, bar]
    pitch = ctx.pitch("||") * W
    for j in range(1, nbars):
        x = -j * pitch if ch == ">" else j * pitch
        parts.append([G.rect(x - bw / 2, y0, x + bw / 2, y1)])
    return _centre_parts(ctx, parts, n)


# ------------------------------------------------------------------ tilde waves
class Wave:
    """Monaco's own `~` cut at its peak / trough into
         L (left end -> peak)  D (peak -> trough)  R (trough -> right end)
    plus A = D mirrored (trough -> peak).  Consecutive pieces meet on identical
    vertical cross-sections, so any run of them is one smooth native-looking wave.
    Where a wave must continue as a straight bar (into an arrow head or a dash) it
    ends with an *ease*: from the last peak / trough down to the centre line along
    a smoothstep, the stroke offset along the normal -- it leaves the extremum and
    arrives at the bar with a horizontal tangent, so there is no corner."""

    def __init__(self, ctx):
        from .assemble import ff_clip
        t = ctx.n.c("~")
        tb = G.bbox(t)
        top = t[0]
        xs_peak = [p[0] for p in top if p[1] == tb[3]]
        xs_trough = [p[0] for p in top if p[1] == tb[1]]
        self.P = round(sum(xs_peak) / len(xs_peak) - 7)
        self.T = round(sum(xs_trough) / len(xs_trough) + 11)
        self.cy = (tb[1] + tb[3]) / 2
        self.x0, self.x1 = tb[0], tb[2]
        big = 5000
        self.L = ff_clip(t, -big, self.P + 1)
        self.D = ff_clip(t, self.P - 1, self.T + 1)
        self.R = ff_clip(t, self.T - 1, big)
        self.H = self.T - self.P
        pk = _ink_runs(t, self.P, tb[1], tb[3])
        tr = _ink_runs(t, self.T, tb[1], tb[3])
        self.y_peak = (pk[-1][0] + pk[-1][1]) / 2
        self.y_trough = (tr[0][0] + tr[0][1]) / 2
        self.stroke = ((pk[-1][1] - pk[-1][0]) + (tr[0][1] - tr[0][0])) / 2
        self.ease_k = ctx.p["geometry"]["wave_ease"]

    def piece(self, name):
        """(contours, start_x, length) in the tilde's own coordinates."""
        P, T = self.P, self.T
        if name == "L":
            return self.L, self.x0, P - self.x0
        if name == "R":
            return self.R, T, self.x1 - T
        if name == "D":
            return self.D, P, T - P
        if name == "A":   # trough -> peak
            return G.mirror_x(self.D, T), T, T - P
        raise KeyError(name)

    def ease(self, x0, x1, y0, y1, steps=40):
        """Stroke along a smoothstep centre line (x0, y0) -> (x1, y1)."""
        up, lo = [], []
        h = self.stroke / 2
        for i in range(steps + 1):
            u = i / steps
            x = x0 + (x1 - x0) * u
            y = y0 + (y1 - y0) * (3 * u * u - 2 * u ** 3)
            dx = x1 - x0
            dy = (y1 - y0) * 6 * u * (1 - u)
            ln = math.hypot(dx, dy)
            nx, ny = -dy / ln, dx / ln
            if dx < 0:
                nx, ny = -nx, -ny
            up.append((x + nx * h, y + ny * h))
            lo.append((x - nx * h, y - ny * h))
        return G.polygon(up + lo[::-1])

    def build(self, xa, xb, left, right, dy=0):
        """Wave from xa to xb.  left/right: 'free' (native tilde end) or 'bar'
        (eases onto the centre line, to continue as a straight bar)."""
        best = None
        for halves in range(1, 12):
            seq = ["L"] if left == "free" else ["Ein"]
            state = "peak"
            for _ in range(halves):
                seq.append("D" if state == "peak" else "A")
                state = "trough" if state == "peak" else "peak"
            if right == "free":
                if state != "trough":
                    continue
                seq.append("R")
            else:
                seq.append("Eout_" + state)
            fixed = sum(self.piece(s)[2] for s in seq if s in ("L", "R"))
            flex = sum(self.H if s in ("D", "A") else self.H * self.ease_k
                       for s in seq if s not in ("L", "R"))
            scale = (xb - xa - fixed) / flex
            if scale <= 0:
                continue
            if best is None or abs(scale - 1) < abs(best[1] - 1):
                best = (seq, scale)
        seq, scale = best
        parts, x = [], xa
        cy = self.cy + dy
        for s in seq:
            if s == "Ein":
                ln = self.H * self.ease_k * scale
                parts.append([self.ease(x, x + ln + 2, cy, self.y_peak + dy)])
                x += ln
                continue
            if s.startswith("Eout"):
                ln = self.H * self.ease_k * scale
                ye = self.y_peak if s.endswith("peak") else self.y_trough
                parts.append([self.ease(x - 2, x + ln, ye + dy, cy)])
                x += ln
                continue
            cs, sx, ln = self.piece(s)
            k = 1 if s in ("L", "R") else scale
            parts.append(G.transform(cs, (k, 0, 0, 1, x - sx * k, dy)))
            x += ln * k
        return parts


def _wave(ctx):
    if not hasattr(ctx, "_wave"):
        ctx._wave = Wave(ctx)
    return ctx._wave


def _notch_x(head, y):
    """Inner vertex of a chevron: the end of its ink run on the axis that is
    not the tip (`>`: leftmost ink, `<`: rightmost ink)."""
    b = G.bbox(head)
    xs = [x for x in range(int(b[0]), int(b[2]) + 1, 2) if G.inside(head, x, y)]
    return xs


@design("~~", "~>", "<~", "<~>", "~~>", "<~~", "~-", "-~")
def tilde_family(ctx, seq):
    """Waves made of Monaco's own tilde.  Into a head the wave eases onto its
    centre line and a straight native minus bar carries it `wave_stub` further
    into the head's notch (buried `wave_notch_bury` past it), so the wave never
    crosses an arm; `~-` `-~` ease onto the bar the same way."""
    n, W = len(seq), ctx.W
    wv = _wave(ctx)
    g = ctx.p["geometry"]
    parts = []
    dy = 0
    lt, rt = "free", "free"
    xa, xb = wv.x0, (n - 1) * W + wv.x1
    mb = ctx.n.minus
    half = (mb[3] - mb[1]) / 2
    stub, bury = g["wave_stub"], g["wave_notch_bury"]
    if seq[0] == "<" or seq[-1] == ">":
        dy = round(_axis(ctx) - wv.cy)
    cyw = wv.cy + dy
    if seq[0] == "<":
        h = ctx.comp("<", 0)
        parts.append(h)
        notch = max(_notch_x(h, _axis(ctx)))
        xa = notch + stub
        lt = "bar"
        parts.append([G.rect(notch - bury, cyw - half, xa + 2, cyw + half)])
    if seq[-1] == ">":
        h = ctx.comp(">", n - 1)
        parts.append(h)
        notch = min(_notch_x(h, _axis(ctx)))
        xb = notch - stub
        rt = "bar"
        parts.append([G.rect(xb - 2, cyw - half, notch + bury, cyw + half)])
    if seq == "~-":
        xj = W + g["wave_bar_join"]
        parts += wv.build(xa, xj, "free", "bar")
        parts.append([G.rect(xj - 2, wv.cy - half, W + ctx.n.hyphen[2], wv.cy + half)])
        return parts
    if seq == "-~":
        xj = W - g["wave_bar_join"]
        parts += wv.build(xj, xb, "bar", "free")
        parts.append([G.rect(ctx.n.hyphen[0], wv.cy - half, xj + 2, wv.cy + half)])
        return parts
    parts += wv.build(xa, xb, lt, rt, dy)
    return parts


# ------------------------------------------------------------ bracket + bar
def _extend_edge(cs, side, ext):
    """Extend the flat vertical caps on the open edge of `[` `]` `{` `}` horizontally
    by `ext` units without distorting any curves."""
    b = G.bbox(cs)
    edge = b[2] if side == "R" else b[0]
    dx = ext if side == "R" else -ext
    return [[(x + dx if abs(x - edge) <= 4 else x, y, on) for x, y, on in c] for c in cs]


@design("[|", "|]", fuse=False)
def bracket_bar(ctx, seq):
    """Fira-style `[|` / `|]`: the bracket's top and bottom arms extend by
    `bracket_bar_ext` and a full-height bar stands `bracket_bar_gap` past them,
    matching `{|` / `|}`."""
    left = seq[0] == "["
    br = seq[0] if left else seq[1]
    g = ctx.p["geometry"]
    bc = _extend_edge(ctx.n.c(br), "R" if left else "L", g["bracket_bar_ext"])
    bb = G.bbox(bc)
    nb = ctx.n.bar
    bw = nb[2] - nb[0]
    bar = [G.rect(0, bb[1], bw, bb[3])]
    parts = [bc, G.translate(bar, ctx.W, 0)] if left else [bar, G.translate(bc, ctx.W, 0)]
    return ctx.space(parts, 2, gaps=[g["bracket_bar_gap"]])


def _chev_theta(ctx):
    lb = G.bbox(ctx.n.c("<"))
    return math.atan2((lb[3] - lb[1]) / 2, lb[2] - lb[0])


def _chev_gap(ctx):
    """Tip-to-tip distance of nested chevrons: the arm thickness plus a white gap
    of `chev_run_white`, both perpendicular to the arms (so a Bold run, with its
    thicker arms, opens up instead of clogging)."""
    return (ctx.n.chev_stroke + ctx.p["geometry"]["chev_run_white"]) / math.sin(_chev_theta(ctx))


def _fold(ctx, chev, bands, side):
    """A tail chevron pointing into a double shaft (`>=>`, `>>=`, `=<<`):
    its tip is cut off at the last x where the white between the two bars is still
    free of ink, so the bars grow straight out of the two arms (Fira's fold) and
    nothing pokes into the gap.  Returns (cut chevron, x where the bars start)."""
    from .assemble import ff_clip
    lo, hi = bands[0][1], bands[1][0]          # the white between the bars
    tol = 6
    ys = list(range(int(lo) + tol, int(hi) - tol + 1, 4))
    b = G.bbox(chev)

    def clear(x):
        return not any(G.inside(chev, x, y) for y in ys)

    if side == "L":                            # `>` with its tip on the right
        x = b[0]
        while x + 2 < b[2] and clear(x + 2):
            x += 2
        return ff_clip(chev, -5000, x), x - 2
    x = b[2]                                   # `<` with its tip on the left
    while x - 2 > b[0] and clear(x - 2):
        x -= 2
    return ff_clip(chev, x, 5000), x + 2


@design("<<", ">>", "<<<", ">>>", fuse=False)
def chevron_runs(ctx, seq):
    """≪ ⋘: native chevrons spaced by their configured pitch (never tighter than
    `_chev_gap` so Bold keeps its white), centred on their ink."""
    W = ctx.W
    gap = max(ctx.pitch(seq) * W, _chev_gap(ctx))
    parts = [ctx.comp(ch, i, round(-(W - gap) * i)) for i, ch in enumerate(seq)]
    return _centre_parts(ctx, parts, len(seq))


@design("#_(")
def hash_under_paren(ctx, seq):
    """`#` and `(` re-pitched; the underscore stays at its native height (typing
    `#_` then `(` does not make it jump) and is stretched from under the middle of
    `#` to `min_gap` short of the `(` -- it carries `#` like the plain `#_`, and
    never welds into the side of the parenthesis."""
    from shapely import affinity
    parts = ctx.pitched("#_(")
    u = G.bbox(ctx.n.c("_"))
    hs, ps = parts[0], parts[2]
    hs, ps = ctx.space([hs, ps], 3, centre=False)
    hb, pb = G.bbox(hs), G.bbox(ps)
    x0 = (hb[0] + hb[2]) / 2
    paren = G.shape(ps)
    lo, hi = x0, pb[2]                 # largest x1 that keeps min_gap to `(`
    for _ in range(24):
        mid = (lo + hi) / 2
        if G.ink_distance(G.shape([G.rect(x0, u[1], mid, u[3])]), paren) >= ctx.min_gap:
            lo = mid
        else:
            hi = mid
    return _centre_parts(ctx, [hs, [G.rect(x0, u[1], round(lo), u[3])], ps], 3)


@design("{|", "|}", fuse=False)
def brace_bar(ctx, seq):
    """Fira-style `{|` / `|}`: the native brace's top and bottom flat tips extend
    by `brace_bar_ext` without altering its curves, and a full-height bar stands
    `brace_bar_gap` past them."""
    left = seq[0] == "{"
    br = seq[0] if left else seq[1]
    g = ctx.p["geometry"]
    bc = _extend_edge(ctx.n.c(br), "R" if left else "L", g["brace_bar_ext"])
    bb = G.bbox(bc)
    nb = ctx.n.bar
    bw = nb[2] - nb[0]
    bar = [G.rect(0, bb[1], bw, bb[3])]
    parts = [bc, G.translate(bar, ctx.W, 0)] if left else [bar, G.translate(bc, ctx.W, 0)]
    return ctx.space(parts, 2, gaps=[g["brace_bar_gap"]])


def _tri_parts(ctx, ch, bar_x, scale):
    """▷ / ◁: a chevron with the native stroke and slope, `scale` x the native
    size, closed on its open side by a bar of exactly its height (centred on the
    math axis).  bar_x = centre of the closing bar.  Returns (chevron, bar)."""
    lb = G.bbox(ctx.n.c("<"))
    half_h = (lb[3] - lb[1]) / 2 * scale
    length = (lb[2] - lb[0]) * scale
    cy = _axis(ctx)
    bw = ctx.n.bar[2] - ctx.n.bar[0]
    ov = ctx.p["geometry"]["triangle_overlap"]
    bar = [G.rect(bar_x - bw / 2, cy - half_h, bar_x + bw / 2, cy + half_h)]
    if ch == ">":   # bar on the left, tip on the right
        tip = bar_x + bw / 2 - ov + length
        chev = G.chevron(tip, cy, length, half_h, ctx.n.chev_stroke, ">")
    else:
        tip = bar_x - bw / 2 + ov - length
        chev = G.chevron(tip, cy, length, half_h, ctx.n.chev_stroke, "<")
    return [chev], bar, (cy - half_h, cy + half_h)

