#!/usr/bin/env python3
"""All-ligature grid: for each sequence, plain Monaco (calt off) vs new (calt on)."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render_sheet import hb, ui_font, guide_cell
from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("--fonts", nargs="+", required=True, help="label=path")
ap.add_argument("--seqs-file", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--size", type=int, default=56)
ap.add_argument("--cols", type=int, default=4)
ap.add_argument("--per-page", type=int, default=48)
ap.add_argument("--title", default="")
a = ap.parse_args()
fonts = [f.split("=", 1) for f in a.fonts]
seqs = [l.rstrip("\n") for l in open(a.seqs_file, encoding="utf-8") if l.strip()]
S = a.size
cellw = int(5 * 1229 * S / 2048) + 16
cw = 60 + cellw * (len(fonts) + 1)
ch = int(2560 * S / 2048) + 18
pages = []
for p in range(0, len(seqs), a.per_page):
    part = seqs[p:p + a.per_page]
    rows = (len(part) + a.cols - 1) // a.cols
    W, H = a.cols * cw + 20, 70 + rows * ch + 10
    im = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    d = ImageDraw.Draw(im)
    d.text((14, 12), f"{a.title}  ({p + 1}-{p + len(part)} / {len(seqs)})   列: 原版单字符 | " +
           " | ".join(l for l, _ in fonts), font=ui_font(22), fill=(20, 20, 24))
    for i, s in enumerate(part):
        x = 10 + (i % a.cols) * cw
        y = 60 + (i // a.cols) * ch
        d.text((x, y + ch // 2 - 14), s, font=ui_font(18), fill=(170, 60, 60))
        x += 60
        g = guide_cell(len(s), S); g.alpha_composite(hb(fonts[0][1], s, S, "-calt"))
        im.alpha_composite(g, (x, y))
        for j, (_, f) in enumerate(fonts):
            g = guide_cell(len(s), S); g.alpha_composite(hb(f, s, S, ""))
            im.alpha_composite(g, (x + (j + 1) * cellw, y))
    out = a.out.replace(".png", f"_{p // a.per_page + 1}.png")
    im.convert("RGB").save(out)
    pages.append(out)
print("\n".join(pages))
