#!/usr/bin/env python3
"""Automated checks against the system Monaco.

  1. every Unicode code point of /System/Library/Fonts/Monaco.ttf still mapped
  2. every original glyph outline (Regular) byte-identical, ASCII reported apart
  3. every ligature in the list triggers (hb-shape) and resolves to a *.liga glyph
  4. advance widths: every ligature / spacer exactly one cell
  5. metrics: every code point keeps the system advance; hhea / OS/2 vertical
     metrics untouched; style flags (OS/2 weight + fsSelection, head.macStyle,
     post.italicAngle, isFixedPitch) consistent with the style name
  6. containment: every ligature's ink stays inside its own n cells, allowing
     only the overhang the font's own ASCII glyphs already have (italic slant)
  7. separation: in every non-fused ligature (designs.FUSE) the components --
     found by matching each contour to the native glyph outline -- keep at least
     `min_gap` of white between them (upright styles; italic: must not touch);
     with --regular, no ligature may have fewer contours than in Regular
  8. pin-holes: no ligature counter smaller than 8000 units² that is not a native
     counter
  9. double-line white: the gaps between stacked bars of = ≡ == === != !== =>
     keep >= 85 % of the system Regular's white
 10. centring: mirror-symmetric ligatures (`</>` `<=>` `::` ...) have equal side
     margins (upright styles); any other ligature more than 300 units off-centre
     is reported as a warning
 11. platform: Unicode cmaps for Windows (3,1) [+ (3,10)] and Unicode (0,x);
     names (family / subfamily / full / PostScript) consistent; OTS sanitizer
 12. monospace: every glyph advances 0 or exactly one cell

With --nerd BUILD (the un-patched build of the same style):
  * every glyph of BUILD (originals, ligatures, spacer) has the identical outline
    and advance in the patched font, GSUB is byte-identical -- only the box
    drawing / block glyphs U+2500..U+259F may differ ([nerd] box = "nerd");
  * the 1,624 system code points are all still mapped, the icons are added;
  * vertical metrics: line height (ascent - descent + lineGap) equal to the
    system font in hhea and typo, lineGap 0, USE_TYPO_METRICS set, win = typo;
  * box drawing: all of U+2500..U+259F present, vertical strokes reach the
    full line (descent..ascent), horizontal strokes the full cell.
"""
import argparse, json, os, subprocess, sys, tomllib
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from monaco_liga import designs, geometry as G  # noqa: E402
from monaco_liga.features import lig_glyph_name  # noqa: E402

SYSTEM = "/System/Library/Fonts/Monaco.ttf"
BOX = (0x2500, 0x259F)
HOLE_MIN = 8000
GAP_KEEP = 0.85


def contours(font, gn):
    g = font["glyf"][gn]
    if g.numberOfContours == 0:
        return []
    c, e, f = g.getCoordinates(font["glyf"])
    out, s0 = [], 0
    for end in e:
        out.append([(c[i][0], c[i][1], bool(f[i] & 1)) for i in range(s0, end + 1)])
        s0 = end + 1
    return out


def _sig(c):
    x0, y0 = c[0][0], c[0][1]
    return [(x - x0, y - y0, on) for x, y, on in c]


def _same(a, b, tol=1):
    return len(a) == len(b) and all(p[2] == q[2] and abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol
                                    for p, q in zip(a, b))


def components(lig, natives):
    """Group the ligature's contours into component instances: a contour that is a
    translated native contour of char k joins the instance (k, offset); any other
    contour is a component of its own (with the counters inside it)."""
    groups = {}
    for idx, c in enumerate(lig):
        key = None
        for k, nat in enumerate(natives):
            for nc in nat:
                if _same(_sig(c), _sig(nc)):
                    key = (k, round(c[0][0] - nc[0][0]), round(c[0][1] - nc[0][1]))
                    break
            if key:
                break
        if key is None:
            key = ("own", idx)
        groups.setdefault(key, []).append(c)
    # unmatched counters belong to the unmatched outer contour that contains them
    own = {k: v for k, v in groups.items() if k[0] == "own"}
    holes = [k for k, v in own.items() if G.signed_area(v[0]) > 0]
    for hk in holes:
        h = groups.pop(hk)[0]
        for k, v in groups.items():
            if G.signed_area(v[0]) < 0 and G.inside(v, h[0][0], h[0][1]):
                v.append(h)
                break
    return list(groups.values())


def runs(cs, x, y0, y1):
    out, cur = [], None
    for y in range(int(y0) - 2, int(y1) + 3, 2):
        if G.inside(cs, x, y):
            cur = [y, y] if cur is None else [cur[0], y]
        elif cur:
            out.append(tuple(cur))
            cur = None
    if cur:
        out.append(tuple(cur))
    return out


def bar_gaps(cs, x):
    b = G.bbox(cs)
    r = [q for q in runs(cs, x, b[1], b[3])]
    return [r[i + 1][0] - r[i][1] for i in range(len(r) - 1)]


def outline(font, gn):
    g = font["glyf"][gn]
    if g.numberOfContours == 0:
        return ()
    c, e, f = g.getCoordinates(font["glyf"])
    return (tuple(map(tuple, c)), tuple(e), tuple(x & 1 for x in f))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("font")
    ap.add_argument("--seqs-file", help="one ligature per line")
    ap.add_argument("--outline-identity", action="store_true", help="Regular only")
    ap.add_argument("--regular", help="Regular build of the same family (contour-count check)")
    ap.add_argument("--nerd", metavar="BUILD", help="font is the Nerd patch of BUILD")
    a = ap.parse_args()
    ref, new = TTFont(SYSTEM), TTFont(a.font)
    ok = True
    rc, nc = ref.getBestCmap(), new.getBestCmap()
    lost = sorted(set(rc) - set(nc))
    print(f"[cmap] system {len(rc)} code points, new {len(nc)}, lost {len(lost)}")
    ok &= not lost
    if a.outline_identity:
        diff = [cp for cp in rc if outline(ref, rc[cp]) != outline(new, nc[cp])]
        if a.nerd:   # the replaced box-drawing glyphs are checked in nerd_checks
            box = [cp for cp in diff if BOX[0] <= cp <= BOX[1]]
            diff = [cp for cp in diff if not BOX[0] <= cp <= BOX[1]]
            print(f"[outline] box drawing / blocks replaced by the Nerd set: {''.join(map(chr, box)) or 'none'}")
        ascii_diff = [chr(cp) for cp in diff if 0x20 < cp < 0x7f]
        print(f"[outline] {len(rc)} mapped glyphs compared, {len(diff)} differ; ASCII printable differing: {ascii_diff}")
        ok &= not diff
    W = ref["hmtx"][rc[ord('=')]][0]
    adv = [cp for cp in rc if ref["hmtx"][rc[cp]][0] != new["hmtx"][nc[cp]][0]]
    # the system maps two 1024-wide glyphs (▒, U+F87F); they become one cell
    fixed = [cp for cp in adv if ref["hmtx"][rc[cp]][0] not in (0, W) and new["hmtx"][nc[cp]][0] == W]
    adv = [cp for cp in adv if cp not in fixed]
    if fixed:
        print(f"[metrics] off-cell system advances set to one cell: {' '.join(f'U+{c:04X}' for c in fixed)}")
    vm = [(t, k) for t, ks in {"hhea": ["ascent", "descent", "lineGap"],
                               "OS/2": ["sTypoAscender", "sTypoDescender", "sTypoLineGap",
                                        "usWinAscent", "usWinDescent"]}.items()
          for k in ks if getattr(ref[t], k) != getattr(new[t], k)]
    if a.nerd:
        vm = []   # changed on purpose; see nerd_checks
    print(f"[metrics] advances changed: {len(adv)}; vertical metrics changed: {vm}")
    ok &= not adv and not vm
    ok &= platform_checks(a, new, W)
    if a.nerd:
        ok &= nerd_checks(a, ref, new, W)
    sub = {r.nameID: r.toUnicode() for r in new["name"].names if r.platformID == 3}.get(2, "")
    bold, italic = "Bold" in sub, "Italic" in sub
    o2, fs = new["OS/2"], new["OS/2"].fsSelection
    flags = {
        "usWeightClass": o2.usWeightClass == (700 if bold else 400),
        "fsSelection.BOLD": bool(fs & 32) == bold,
        "fsSelection.ITALIC": bool(fs & 1) == italic,
        "fsSelection.REGULAR": bool(fs & 64) == (not bold and not italic),
        "macStyle": new["head"].macStyle == (bold | italic << 1),
        "italicAngle": (new["post"].italicAngle < 0) == italic,
        "isFixedPitch": new["post"].isFixedPitch == 1,
    }
    badf = [k for k, v in flags.items() if not v]
    print(f"[style] '{sub}': {'flags ok' if not badf else 'BAD ' + str(badf)}")
    ok &= not badf
    a.seqs = [l.rstrip("\n") for l in open(a.seqs_file, encoding="utf-8") if l.strip()] if a.seqs_file else []
    if a.seqs:
        bad = []
        for s in a.seqs:
            r = subprocess.run(["hb-shape", "--no-clusters", "--no-positions", f"--text={s}", a.font],
                               capture_output=True, text=True).stdout.strip()
            gl = r.strip("[]").split("|")
            is_liga = gl[-1].endswith(".liga") and all(x == "LIG" for x in gl[:-1])
            # contextual alternate (Fira-style, e.g. Fl -> F + l.salt_low): leading
            # glyphs untouched, last one swapped for a .salt* alternate
            is_alt = ".salt" in gl[-1] and all(x == nc[ord(ch)] for x, ch in zip(gl[:-1], s))
            if not ((is_liga or is_alt) and len(gl) == len(s)):
                bad.append((s, r))
            for x in gl:
                if new["hmtx"][x][0] != W:
                    bad.append((s, f"advance {x}={new['hmtx'][x][0]}"))
        print(f"[calt] {len(a.seqs)} ligatures checked, {len(bad)} problems {bad[:5]}")
        ok &= not bad
        glyf = new["glyf"]
        tol = 0
        for cp in range(0x21, 0x7f):
            g = glyf[nc[cp]]
            if g.numberOfContours:
                tol = max(tol, -g.xMin, g.xMax - W)
        spill = []
        for gn in new.getGlyphOrder():
            if not gn.endswith(".liga"):
                continue
            n = gn[:-5].count("_") + 1
            g = glyf[gn]
            lo, hi = -(n - 1) * W - tol, W + tol
            if g.numberOfContours and (g.xMin < lo or g.xMax > hi):
                spill.append((gn, g.xMin, g.xMax))
        print(f"[contain] ligatures inside their n cells (tolerance {tol}): {len(spill)} spill {spill[:6]}")
        ok &= not spill
        ok &= deep_checks(a, new, nc, W)
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


def platform_checks(a, new, W):
    ok = True
    subs = {(t.platformID, t.platEncID): t for t in new["cmap"].tables}
    nc = new.getBestCmap()
    need = [(3, 1), (0, 3)] + ([(3, 10), (0, 4)] if max(nc) > 0xFFFF else [])
    miss = [k for k in need if k not in subs]
    print(f"[cmap] Unicode subtables {sorted(k for k in subs if k[0] != 1)}; missing {miss}")
    ok &= not miss
    nm = {(r.platformID, r.nameID): r.toUnicode() for r in new["name"].names}
    fam, sub, full, ps = (nm.get((3, i)) for i in (1, 2, 4, 6))
    exp_full = fam if sub == "Regular" else f"{fam} {sub}"
    bad = []
    if full != exp_full:
        bad.append(f"full {full!r} != {exp_full!r}")
    if not ps or " " in ps or len(ps) > 63 or (sub != "Regular" and not ps.endswith("-" + sub.replace(" ", ""))):
        bad.append(f"PostScript {ps!r}")
    if any(nm.get((1, i)) != nm.get((3, i)) for i in (1, 2, 4, 6)):
        bad.append("Mac / Windows names differ")
    import re
    ver = nm.get((3, 5), "")
    m = re.match(r"Version (\d+\.\d{3})(;|$)", ver)
    if not m or abs(float(m.group(1)) - new["head"].fontRevision) > 1e-3:
        bad.append(f"version {ver!r} vs head.fontRevision {new['head'].fontRevision}")
    if ps not in (nm.get((3, 3)) or ""):
        bad.append("unique ID lacks the PostScript name")
    if len(fam or "") > 31 or sub not in ("Regular", "Bold", "Italic", "Bold Italic"):
        bad.append("not a RIBBI family / family name > 31 chars")
    if new["OS/2"].achVendID == TTFont(SYSTEM)["OS/2"].achVendID:
        bad.append(f"achVendID {new['OS/2'].achVendID!r} is the original vendor's")
    print(f"[names] {fam!r} / {sub!r} / {full!r} / {ps!r}: {'ok' if not bad else 'BAD ' + str(bad)}")
    ok &= not bad
    # reachable glyphs: mapped ones + what GSUB can produce.  Unmapped leftovers
    # of the system font (morx-only variants) are unreachable and ignored.
    reach = {nc[c]: c for c in nc}
    reach.update({g: None for g in new.getGlyphOrder()
                  if g == "LIG" or g.endswith(".liga") or ".salt" in g})
    advs, odd = {}, []
    for gn, cp in reach.items():
        w = new["hmtx"][gn][0]
        advs[w] = advs.get(w, 0) + 1
        if w not in (0, W):
            odd.append((gn, w))
    # what Linux terminals see: fontconfig's own spacing classification
    fc = subprocess.run(["fc-scan", "--format", "%{spacing}", a.font], capture_output=True, text=True)
    spacing = fc.stdout.strip() if fc.returncode == 0 else "n/a"
    print(f"[mono] reachable advances {dict(sorted(advs.items()))}; fontconfig spacing={spacing or 'proportional'}: "
          f"{'ok' if not odd and spacing in ('100', 'n/a') else 'BAD ' + str(odd[:6])}")
    ok &= not odd and spacing in ("100", "n/a")
    r = subprocess.run([sys.executable, "-m", "ots", a.font, os.devnull], capture_output=True, text=True)
    msg = (r.stdout + r.stderr).strip().splitlines()
    print(f"[ots] {'ok' if r.returncode == 0 else 'FAIL ' + ' | '.join(msg[-4:])}")
    ok &= r.returncode == 0
    return ok


def nerd_checks(a, ref, new, W):
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    ok = True
    base = TTFont(a.nerd)
    gb, gn_ = base.getGlyphSet(), new.getGlyphSet()

    def rec(gs, n):
        p = DecomposingRecordingPen(gs)
        gs[n].draw(p)
        return p.value
    bcm, nc = base.getBestCmap(), new.getBestCmap()
    boxnames = {bcm[c] for c in bcm if BOX[0] <= c <= BOX[1]}
    missing = [g for g in base.getGlyphOrder() if g not in gn_]
    changed = [g for g in base.getGlyphOrder() if g not in missing and g not in boxnames
               and (rec(gb, g) != rec(gn_, g) or base["hmtx"][g][0] != new["hmtx"][g][0])]
    remap = [c for c in bcm if nc.get(c) != bcm[c]]
    gsub = base["GSUB"].compile(base) == new["GSUB"].compile(new)
    print(f"[nerd] vs {os.path.basename(a.nerd)}: {len(base.getGlyphOrder())} glyphs, missing {len(missing)}, "
          f"outline/advance changed {len(changed)} {changed[:5]}, remapped {len(remap)}, GSUB identical {gsub}")
    ok &= not missing and not changed and not remap and gsub
    added = [c for c in nc if c not in bcm]
    pua = sum(1 for c in added if 0xE000 <= c <= 0xF8FF or c >= 0xF0000)
    print(f"[nerd] +{len(added)} code points ({pua} private use), total {len(nc)}")
    ok &= len(added) > 5000
    rh, nh, no = ref["hhea"], new["hhea"], new["OS/2"]
    line = rh.ascent - rh.descent + rh.lineGap
    vm = {
        "hhea line height": nh.ascent - nh.descent + nh.lineGap == line,
        "typo line height": no.sTypoAscender - no.sTypoDescender + no.sTypoLineGap == line,
        "lineGap 0": nh.lineGap == 0 and no.sTypoLineGap == 0,
        "hhea == typo": (nh.ascent, nh.descent) == (no.sTypoAscender, no.sTypoDescender),
        "win == typo": (no.usWinAscent, -no.usWinDescent) == (no.sTypoAscender, no.sTypoDescender),
        "USE_TYPO_METRICS": bool(no.fsSelection & 128),
    }
    bad = [k for k, v in vm.items() if not v]
    print(f"[nerd] metrics asc {nh.ascent} desc {nh.descent} gap {nh.lineGap} (line {line} = system): "
          f"{'ok' if not bad else 'BAD ' + str(bad)}")
    ok &= not bad
    glyf = new["glyf"]
    asc, desc = nh.ascent, nh.descent
    absent = [c for c in range(BOX[0], BOX[1] + 1) if c not in nc]

    def bb(c):
        g = glyf[nc[c]]
        g.recalcBounds(glyf)
        return g.xMin, g.yMin, g.xMax, g.yMax
    vert = [0x2502, 0x2503, 0x2551, 0x251C, 0x2524, 0x253C, 0x254B, 0x256C, 0x2588, 0x258C, 0x2590]
    horiz = [0x2500, 0x2501, 0x2550, 0x253C, 0x2588, 0x2580, 0x2584]
    short = [chr(c) for c in vert if c in nc and not (bb(c)[1] <= desc and bb(c)[3] >= asc)]
    narrow = [chr(c) for c in horiz if c in nc and not (bb(c)[0] <= 0 and bb(c)[2] >= W)]
    print(f"[box] U+2500..259F: {160 - len(absent)}/160 present; not full line height: {short}; "
          f"not full cell width: {narrow}")
    ok &= not absent and not short and not narrow
    return ok


def deep_checks(a, new, nc, W):
    params = tomllib.load(open(os.path.join(ROOT, "config", "params.toml"), "rb"))
    min_gap = params["geometry"]["min_gap"]
    override = {"www": params["geometry"]["www_gap"], "&&": params["geometry"]["amp_gap"]}
    italic = new["post"].italicAngle != 0
    names = {chr(cp): gn for cp, gn in nc.items()}
    ok = True
    ligs = {s: lig_glyph_name(s, names) for s in a.seqs if lig_glyph_name(s, names) in new["glyf"]}

    # 7. separation of non-fused components
    close, touching = [], []
    for s, gn in ligs.items():
        if designs.FUSE.get(s, True):
            continue
        natives = [contours(new, names[ch]) for ch in s]
        comps = components(contours(new, gn), natives)
        shapes = [G.shape(c) for c in comps]
        # never required wider than the plain text itself is in this weight
        natural = min(G.ink_distance(natives[i], [[(x + W, y, on) for x, y, on in c]
                                                  for c in natives[i + 1]])
                      for i in range(len(s) - 1))
        need = (override[s] if s in override else min(min_gap, natural)) - 2  # 2: rounding
        for i in range(len(shapes)):
            for j in range(i + 1, len(shapes)):
                d = G.ink_distance(shapes[i], shapes[j])
                if d <= 0:
                    touching.append(s)
                elif not italic and d < need:
                    close.append((s, round(d)))
    print(f"[separate] non-fused ligatures: {len(touching)} touching {touching[:6]}, "
          f"{len(close)} closer than min_gap {close[:6]}")
    ok &= not touching and not close
    if a.regular:
        reg = TTFont(a.regular)
        rnames = {chr(cp): gn for cp, gn in reg.getBestCmap().items()}
        fewer = []
        for s, gn in ligs.items():
            if gn not in reg["glyf"]:
                continue
            # allow exactly the difference the single glyphs already have
            # (e.g. Bold `%`: rings touch the slash, 5 -> 3 contours)
            delta = sum(len(contours(new, names[ch])) - len(contours(reg, rnames[ch])) for ch in s)
            got, want = new["glyf"][gn].numberOfContours, reg["glyf"][gn].numberOfContours + delta
            if got < want:
                fewer.append((s, want, got))
        print(f"[contours] fewer contours than Regular (unexpected fusion): {len(fewer)} {fewer[:6]}")
        ok &= not fewer

    # 8. pin-holes
    pins = []
    for s, gn in ligs.items():
        nat = [c for ch in set(s) for c in contours(new, names[ch])]
        for c in contours(new, gn):
            ar = G.signed_area(c)
            if 0 < ar < HOLE_MIN and not any(_same(_sig(c), _sig(q)) for q in nat):
                pins.append((s, round(ar)))
    print(f"[holes] counters < {HOLE_MIN} units² not from a native glyph: {len(pins)} {pins[:6]}")
    ok &= not pins

    # 9. double-line white
    sysf = TTFont(SYSTEM)
    snc = sysf.getBestCmap()
    ref_eq = bar_gaps(contours(sysf, snc[ord("=")]), W / 2)[0]
    ref_equiv = bar_gaps(contours(sysf, snc[0x2261]), W / 2)[0]
    checks = {"=": (names["="], ref_eq), "≡": (new.getBestCmap()[0x2261], ref_equiv)}
    for s in ("==", "===", "!=", "!==", "=>", "<=>", "==>", ">>=", "=<<"):
        if s in ligs:
            ref = ref_equiv if s in ("===", "!==") and params["variant"].get("===") == "triple" else ref_eq
            checks[s] = (ligs[s], ref)
    thin = []
    for s, (gn, ref) in checks.items():
        cs = contours(new, gn)
        b = G.bbox(cs)
        n = len(s)
        if s in ("=", "≡"):
            x = W / 2
        elif s in ("!=", "!=="):          # the slash is in the middle: probe cell 0
            x = -(n - 1) * W + W * 0.5
        else:                             # a cell that holds only the shaft
            x = -(n - 1) * W + (s.index("=") + 0.5) * W
        gaps = bar_gaps(cs, x)
        if not gaps or min(gaps) < GAP_KEEP * ref:
            thin.append((s, gaps, ref))
    print(f"[white] stacked-bar gaps >= {GAP_KEEP:.0%} of Regular: {len(thin)} too thin {thin[:6]}")
    ok &= not thin

    # 10. centring
    off, warn = [], []
    for s, gn in ligs.items():
        g = new["glyf"][gn]
        if not g.numberOfContours:
            continue
        n = len(s)
        left = g.xMin + (n - 1) * W
        right = W - g.xMax
        d = left - right
        if designs.symmetric(s) and not italic:
            if abs(d) > 30:
                off.append((s, d))
        elif abs(d) > 300:
            warn.append((s, d))
    print(f"[centre] symmetric ligatures off-centre: {len(off)} {off[:6]}; "
          f"warnings (> 300 units, not failing): {len(warn)} {warn[:10]}")
    ok &= not off
    return ok


if __name__ == "__main__":
    main()
