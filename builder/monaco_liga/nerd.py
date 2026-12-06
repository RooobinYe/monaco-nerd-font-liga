"""Nerd Fonts patch by transplant.

The official font-patcher (pinned in tools/get_patcher.sh) runs on a scratch copy
of our built font.  From its output we take only
  * the glyphs at code points our font does not have (icons, Powerline,
    box drawing / block elements Monaco lacks, Braille ...), and
  * the line metrics it computes for a gap-free cell (box drawing tiles), and
  * optionally ([nerd] box = "nerd") its outlines for the 13 box-drawing /
    block glyphs Monaco has but draws short (-197..1547 instead of the full line),
    so the whole U+2500..U+259F set is one consistent, full-height design.
Everything else -- every original outline and its hinting, GSUB, names -- stays
exactly as our build wrote it, so FontForge never round-trips the base font.
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import tempfile

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import cmap_format_4, cmap_format_12

BOX_RANGE = (0x2500, 0x259F)


def run_patcher(patcher, src, flags=("--complete",)):
    """Return the patched TTFont (scratch dir is removed)."""
    tmp = tempfile.mkdtemp(prefix="nerd-")
    try:
        cmd = ["fontforge", "-quiet", "-script", patcher, *flags, "--no-progressbars",
               "-out", tmp, src]
        r = subprocess.run(cmd, capture_output=True, text=True)
        out = glob.glob(os.path.join(tmp, "*.ttf"))
        if r.returncode or not out:
            raise RuntimeError(f"font-patcher failed on {src}:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
        f = TTFont(out[0])
        for tag in ("glyf", "hmtx", "cmap", "hhea", "OS/2"):
            f[tag]
        return f
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def set_unicode_cmaps(font, mapping):
    """Unicode cmaps for every platform: (0,3)+(3,1) format 4 for the BMP,
    (0,4)+(3,10) format 12 when anything lies beyond it.  Mac (1,x) tables are
    kept as they are.  The system Monaco ships no Windows (3,1) table at all."""
    cmap = font["cmap"]
    keep = [t for t in cmap.tables if t.platformID == 1]
    bmp = {c: g for c, g in mapping.items() if c <= 0xFFFF}
    new = []
    for pid, eid in ((0, 3), (3, 1)):
        t = cmap_format_4(4)
        t.platformID, t.platEncID, t.language, t.cmap = pid, eid, 0, dict(bmp)
        new.append(t)
    if len(bmp) != len(mapping):
        for pid, eid in ((0, 4), (3, 10)):
            t = cmap_format_12(12)
            t.platformID, t.platEncID, t.language, t.cmap = pid, eid, 0, dict(mapping)
            t.reserved, t.length, t.nGroups = 0, 0, 0
            new.append(t)
    cmap.tables = sorted(new + keep, key=lambda t: (t.platformID, t.platEncID, getattr(t, "language", 0)))


def transplant(font, patched, box="nerd"):
    """Copy the patcher's additions into `font` (in place).  Returns a report."""
    cm = font.getBestCmap()
    pcm = patched.getBestCmap()
    glyf, hmtx = font["glyf"], font["hmtx"]
    pglyf, phmtx = patched["glyf"], patched["hmtx"]
    order = font.getGlyphOrder()
    names = set(order)

    def take(pname, want):
        g = pglyf[pname]
        if g.isComposite():
            raise ValueError(f"composite patch glyph {pname}")
        if hasattr(g, "program"):
            g.program.fromBytecode(b"")
        glyf.glyphs[want] = g
        hmtx.metrics[want] = phmtx[pname]

    added = {}
    for cp in sorted(pcm):
        if cp in cm:
            continue
        pname = pcm[cp]
        name = pname if pname not in names else f"{pname}.nf"
        if name not in names:
            take(pname, name)
            order.append(name)
            names.add(name)
        added[cp] = name
    replaced = []
    if box == "nerd":
        for cp in sorted(cm):
            if BOX_RANGE[0] <= cp <= BOX_RANGE[1] and cp in pcm:
                take(pcm[cp], cm[cp])
                replaced.append(cp)
    elif box != "native":
        raise ValueError(f"[nerd] box must be 'nerd' or 'native', not {box!r}")
    font.setGlyphOrder(order)
    glyf.glyphOrder = order
    mapping = dict(cm)
    mapping.update(added)
    set_unicode_cmaps(font, mapping)

    # line metrics: the patcher's gap-free cell (same line height as the system
    # font, lineGap folded into ascent/descent so box drawing reaches both edges)
    hh, os2 = font["hhea"], font["OS/2"]
    ph, po = patched["hhea"], patched["OS/2"]
    hh.ascent, hh.descent, hh.lineGap = ph.ascent, ph.descent, ph.lineGap
    os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap = \
        po.sTypoAscender, po.sTypoDescender, po.sTypoLineGap
    os2.usWinAscent, os2.usWinDescent = po.usWinAscent, po.usWinDescent
    os2.fsSelection |= 1 << 7          # USE_TYPO_METRICS
    if os2.version < 4:
        os2.version = 4
    os2.recalcUnicodeRanges(font)
    os2.usFirstCharIndex = min(mapping)
    os2.usLastCharIndex = min(max(mapping), 0xFFFF)
    return {"added": len(added), "replaced": replaced}
