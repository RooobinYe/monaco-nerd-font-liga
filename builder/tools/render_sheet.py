#!/usr/bin/env python3
"""Comparison sheets rendered with hb-view (HarfBuzz shaping + cairo raster),
composited with Pillow.

detail  : one row per ligature, 96px, with metric guides
          | label | Monaco (calt off) | NEW (calt on) | OLD Fira-graft (calt on) | [alt...]
context : real code lines at 28px, original vs new vs old
"""
from __future__ import annotations

import argparse
import os
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont

UPM, ASC, DESC, CELL = 2048, 2048, 512, 1229
CJK = "/System/Library/Fonts/Hiragino Sans GB.ttc"
BG, FG = (255, 255, 255), (20, 20, 24)
GUIDES = [  # (font units, colour, label)
    (0, (170, 170, 170), "baseline"),
    (543, (230, 80, 80), "543 < > + axis"),
    (539, (230, 150, 60), None),
    (628, (70, 120, 230), "628 hyphen"),
    (1117, (180, 180, 180), "x-height"),
    (1598, (200, 200, 200), "top of | /"),
]


def hb(font, text, size, features="", fg="141418"):
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    # force identical vertical extents for every font so baselines line up
    ext = f"--font-extents={ASC * size / UPM:g},{DESC * size / UPM:g},0"
    cmd = ["hb-view", "--margin=0", ext, f"--font-size={size}", "--background=00000000",
           f"--foreground={fg}", "-o", path]
    if features:
        cmd.append(f"--features={features}")
    cmd += [f"--text={text}", font]
    subprocess.run(cmd, check=True, capture_output=True)
    im = Image.open(path).convert("RGBA")
    os.unlink(path)
    return im


def ui_font(px):
    return ImageFont.truetype(CJK, px)


def guide_cell(text_len, size, guides=True):
    s = size / UPM
    w = int(round(text_len * CELL * s))
    h = int(round((ASC + DESC) * s))
    im = Image.new("RGBA", (w, h), BG + (255,))
    if guides:
        d = ImageDraw.Draw(im)
        for i in range(1, text_len):  # cell boundaries
            x = int(round(i * CELL * s))
            for y in range(0, h, 6):
                d.line([(x, y), (x, y + 2)], fill=(215, 215, 225))
        for fu, col, _ in GUIDES:
            y = int(round((ASC - fu) * s))
            d.line([(0, y), (w, y)], fill=col + (255,), width=1)
    return im


def render_cell(font, text, size, features, guides=True):
    base = guide_cell(len(text), size, guides)
    g = hb(font, text, size, features)
    base.alpha_composite(g, (0, 0))
    return base


def detail_sheet(rows, cols, size, out, title, maxlen=None):
    """rows: list[(label, text)], cols: list[(header, font, features)]"""
    maxlen = maxlen or max(len(t) for _, t in rows)
    cw = int(round(maxlen * CELL * size / UPM)) + 40
    cw = max(cw, max(int(ui_font(20).getlength(h)) + 30 for h, _, _ in cols))
    ch = int(round((ASC + DESC) * size / UPM)) + 14
    lw, top = 150, 110
    W = lw + cw * len(cols) + 20
    H = top + ch * len(rows) + 60
    sheet = Image.new("RGBA", (W, H), BG + (255,))
    d = ImageDraw.Draw(sheet)
    d.text((20, 18), title, font=ui_font(30), fill=FG)
    for j, (hdr, _, _) in enumerate(cols):
        d.text((lw + j * cw, 68), hdr, font=ui_font(20), fill=(90, 90, 100))
    for i, (label, text) in enumerate(rows):
        y = top + i * ch
        d.text((20, y + ch // 2 - 14), label, font=ui_font(24), fill=(60, 60, 70))
        for j, (_, font, feat) in enumerate(cols):
            if font is None:
                continue
            cell = render_cell(font, text, size, feat)
            sheet.alpha_composite(cell, (lw + j * cw, y))
    legend = "   ".join(f"{lab}" for _, _, lab in GUIDES if lab)
    d.text((20, H - 40), "guides: " + legend, font=ui_font(16), fill=(120, 120, 130))
    sheet.convert("RGB").save(out)
    return out


def context_sheet(lines, cols, size, out, title):
    maxlen = max(len(t) for t in lines)
    cw = int(round(maxlen * CELL * size / UPM)) + 50
    lh = int(round((ASC + DESC) * size / UPM)) + 4
    top = 100
    W = 30 + cw * len(cols)
    H = top + lh * len(lines) + 30
    sheet = Image.new("RGBA", (W, H), BG + (255,))
    d = ImageDraw.Draw(sheet)
    d.text((20, 18), title, font=ui_font(28), fill=FG)
    for j, (hdr, font, feat) in enumerate(cols):
        x = 30 + j * cw
        d.text((x, 62), hdr, font=ui_font(18), fill=(90, 90, 100))
        for i, t in enumerate(lines):
            if t:
                sheet.alpha_composite(hb(font, t, size, feat), (x, top + i * lh))
        if j:
            d.line([(x - 25, top), (x - 25, H - 20)], fill=(225, 225, 230))
    sheet.convert("RGB").save(out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", required=True)
    ap.add_argument("--old", required=True)
    ap.add_argument("--orig", required=True)
    ap.add_argument("--seqs", required=True, help="file, one sequence per line")
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args()
    seqs = [l.rstrip("\n") for l in open(a.seqs, encoding="utf-8") if l.strip()]
    cols = [("Monaco 原版（单字符）", a.orig, ""), ("新版 Monaco 风格连字", a.new, ""),
            ("旧版（Fira Code 嫁接）", a.old, "")]
    detail_sheet([(s, s) for s in seqs], cols, 96, os.path.join(a.outdir, "detail_96.png"), "连字对比 96px")
