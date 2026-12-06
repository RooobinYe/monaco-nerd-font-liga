#!/usr/bin/env python3
"""Build Liga Monaco from the macOS system Monaco.

    .venv/bin/python build.py --stage proto            # phase 1 prototype (Regular)
    .venv/bin/python build.py --stage proto --variant "<=" wide --out out/x.ttf
    .venv/bin/python build.py --stage full --all       # 4 styles -> out/full/
    .venv/bin/python build.py --stage full --style Bold --out out/x.ttf

Bold: base outlines dilated (derive.make_bold), then measured and the ligatures
built from the Bold glyphs.  Italic / BoldItalic: the upright font is built
completely and then sheared, so ligatures lean exactly like the letters.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from monaco_liga import base, derive, designs, nerd  # noqa: E402
from monaco_liga.assemble import install_ligatures, merge_parts, place_parts  # noqa: E402

SYSTEM_MONACO = "/System/Library/Fonts/Monaco.ttf"

PROTO_SET = ["->", "=>", "<-", "<=>", "==", "===", "!=", "!==", "<=", ">=",
             "::", ":::", "..", "...", "!!", "??", "?.", ":=", "||", "&&",
             "++", "--", "//", "/*", "*/", "#:", "#!", "<!--", "www",
             "Fl", "Tl", "~@", "~="]


# not in the old font; restored on request, drawn to the Fira Code 6.2 rules
RESTORED = ["&&", "www", "~@", "~=", "Fl", "Tl"]


def load_entries():
    old = json.load(open(os.path.join(HERE, "config", "ligatures_old.json"), encoding="utf-8"))
    return [{"seq": e["seq"], "ignore_contexts": e["ignore_contexts"]} for e in old]


def ordered_entries(seqs):
    entries = load_entries()
    known = {e["seq"] for e in entries}
    extra = [{"seq": s} for s in seqs if s not in known]
    allx = entries + extra
    allx.sort(key=lambda e: -len(e["seq"]))  # stable: keeps old order within a length
    return [e for e in allx if e["seq"] in seqs]


STYLES = {  # style -> (bold, italic)
    "Regular": (False, False), "Bold": (True, False),
    "Italic": (False, True), "BoldItalic": (True, True),
}
VERSION = "1.0"
# family -> PostScript family; kept identical to the old release so existing
# terminal / editor settings (iTerm2 and others store the PostScript name) keep working
PS_FAMILY = {"Liga Monaco": "LigaMonaco", "LigaMonaco Nerd Font": "LigaMonacoNF"}


def set_names(font, family, style="Regular", version=VERSION, note=""):
    """RIBBI naming + the flags terminals and editors read for style linking.
    Regular's PostScript name has no suffix (`LigaMonaco`, `LigaMonacoNF`), as before."""
    bold, italic = STYLES[style]
    name = font["name"]
    src = {r.nameID: r.toUnicode() for r in name.names if r.platformID == 1 and r.nameID == 0}
    name.names = []
    sub = {"BoldItalic": "Bold Italic"}.get(style, style)
    psf = PS_FAMILY.get(family, family.replace(" ", ""))
    ps = psf if style == "Regular" else f"{psf}-{style}"
    full = family if style == "Regular" else f"{family} {sub}"
    ver = f"{float(version):.3f}"   # name ID 5 form "Version 1.000", equal to head.fontRevision
    vals = {1: family, 2: sub, 3: f"{ver};{ps}", 4: full,
            5: f"Version {ver}; derived from macOS Monaco" + (f"; {note}" if note else ""), 6: ps}
    if 0 in src:
        vals[0] = src[0]
    for nid, val in sorted(vals.items()):
        name.setName(val, nid, 3, 1, 0x409)
        name.setName(val, nid, 1, 0, 0)
    font["head"].fontRevision = float(version)
    os2 = font["OS/2"]
    os2.achVendID = "NONE"   # not the original vendor's code ("pyrs"): this is a derivative
    os2.usWeightClass = 700 if bold else 400
    os2.fsSelection &= ~((1 << 0) | (1 << 5) | (1 << 6))
    os2.fsSelection |= (1 << 0 if italic else 0) | (1 << 5 if bold else 0)
    if not (bold or italic):
        os2.fsSelection |= 1 << 6
    font["head"].macStyle = (1 if bold else 0) | (2 if italic else 0)
    # monospace flags (the system font leaves them unset)
    font["post"].isFixedPitch = 1
    os2.panose.bFamilyType = 2      # Latin text
    os2.panose.bProportion = 9      # monospaced
    os2.panose.bWeight = 8 if bold else 5
    os2.panose.bLetterForm = 9 if italic else 2


def one_cell(font):
    """The system font maps two glyphs with a 1024 advance (▒ and the empty Apple
    tag U+F87F); fontconfig then classifies the whole font as proportional and
    Linux terminals (kitty, Alacritty ...) refuse it.  Give them one cell; the
    outlines are not touched."""
    hmtx = font["hmtx"]
    W = hmtx[font.getBestCmap()[ord("=")]][0]
    for cp, gn in font.getBestCmap().items():
        adv, lsb = hmtx[gn]
        if adv not in (0, W):
            hmtx.metrics[gn] = (W, lsb)


def build_style(a, params, style):
    bold, italic = STYLES[style]
    dp = params["derive"]
    font = base.load_base(a.base)
    if bold:
        derive.make_bold(font, dp["bold_offset"], dp["bold_tall"], dp["bold_min_sb"],
                         font["hmtx"][font.getBestCmap()[ord("=")]][0], dp["bold_gap_keep"])
    native = base.measure(font)
    ctx = designs.Ctx(native, params)

    seqs = PROTO_SET if a.stage == "proto" else [e["seq"] for e in load_entries()] + RESTORED
    alt_seqs = {s for s in seqs if any(s[-1] == x["base"] and s[0] in x["after"]
                                       for x in designs.ALTERNATES.values())}
    lig_seqs = [s for s in seqs if s not in alt_seqs]
    missing = [s for s in lig_seqs if s not in designs.REGISTRY]
    if missing:
        sys.exit(f"no design for: {missing}")
    built = {}
    for s in lig_seqs:
        parts = designs.REGISTRY[s](ctx, s)
        try:
            built[s] = merge_parts(parts) if designs.FUSE[s] else place_parts(parts)
        except ValueError as e:
            sys.exit(f"[{style}] {s!r}: {e}")
    alts = [dict(glyph=name, base=x["base"], after=x["after"], chain=x["chain"],
                 contours=x["fn"](ctx)) for name, x in designs.ALTERNATES.items()]
    comps = json.load(open(os.path.join(HERE, "config", "morx_compositions.json"), encoding="utf-8"))
    fea = install_ligatures(font, native, built, ordered_entries(lig_seqs), alts, comps)
    if italic:
        derive.shear_font(font, dp["italic_angle"], dp["italic_pivot"])
    set_names(font, a.family, style)
    one_cell(font)
    nerd.set_unicode_cmaps(font, font.getBestCmap())   # adds the Windows (3,1) cmap
    return font, fea, len(built), len(alts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="proto", choices=["proto", "full"])
    ap.add_argument("--base", default=SYSTEM_MONACO)
    ap.add_argument("--style", default="Regular", choices=list(STYLES))
    ap.add_argument("--all", action="store_true", help="build all 4 styles into --outdir")
    ap.add_argument("--out", default=os.path.join(HERE, "out", "proto", "LigaMonacoProto-Regular.ttf"))
    ap.add_argument("--outdir", default=os.path.join(HERE, "out", "full"))
    ap.add_argument("--family", default="Liga Monaco Proto")
    ap.add_argument("--variant", nargs=2, action="append", default=[], metavar=("SEQ", "NAME"))
    ap.add_argument("--fea-out")
    a = ap.parse_args()

    params = tomllib.load(open(os.path.join(HERE, "config", "params.toml"), "rb"))
    for seq, v in a.variant:
        params["variant"][seq] = v

    if a.all:   # the list every check and sheet reads
        os.makedirs(a.outdir, exist_ok=True)
        seqs = [e["seq"] for e in load_entries()] + RESTORED
        open(os.path.join(a.outdir, "seqs.txt"), "w", encoding="utf-8").write("\n".join(seqs) + "\n")
    jobs = [(st, os.path.join(a.outdir, a.family.replace(" ", "") + f"-{st}.ttf"))
            for st in STYLES] if a.all else [(a.style, a.out)]
    for style, out in jobs:
        font, fea, nlig, nalt = build_style(a, params, style)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        font.save(out)
        if a.fea_out:
            open(a.fea_out, "w").write(fea)
        print(f"[{style}] built {nlig} ligatures + {nalt} contextual alternate(s) -> {out}")


if __name__ == "__main__":
    main()
