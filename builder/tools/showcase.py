#!/usr/bin/env python3
"""Release showcase images (dark + light), rendered from the built fonts with
Pillow + raqm (real OpenType shaping, so `calt` ligatures appear as in an editor).
Lines are laid out on the font's own cell grid -- column = n * advance, line
pitch = ascent - descent -- exactly like a terminal, so box drawing must tile.

    .venv/bin/python tools/showcase.py [--nerd out/nerd] [--out out/release/assets]

  styles-{dark,light}.png     the 4 styles side by side with ligatures
  terminal-{dark,light}.png   Powerline prompt, icons, tree, box table, code
  ligatures-{dark,light}.png  every ligature, plain text vs ligature
  boxdrawing-compare.png      Nerd full set vs Monaco's 13 native box glyphs
"""
from __future__ import annotations

import argparse
import os

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CJK = "/System/Library/Fonts/Hiragino Sans GB.ttc"
STYLES = ["Regular", "Bold", "Italic", "BoldItalic"]

THEMES = {
    "dark": dict(page=(162, 176, 190), bg=(30, 31, 34), fg=(212, 212, 212), dim=(110, 115, 125),
                 blue=(97, 175, 239), green=(152, 195, 121), purple=(198, 120, 221),
                 orange=(229, 192, 123), red=(224, 108, 117), cyan=(86, 182, 194),
                 seg1=(97, 175, 239), seg2=(152, 195, 121), segfg=(30, 31, 34)),
    "light": dict(page=(214, 222, 230), bg=(250, 250, 250), fg=(56, 58, 66), dim=(160, 161, 167),
                  blue=(64, 120, 242), green=(80, 161, 79), purple=(166, 38, 164),
                  orange=(193, 132, 1), red=(228, 86, 73), cyan=(1, 132, 188),
                  seg1=(64, 120, 242), seg2=(80, 161, 79), segfg=(250, 250, 250)),
}


class Grid:
    """A terminal-like text grid for one font family."""

    def __init__(self, paths, size):
        f = TTFont(paths["Regular"], lazy=True)
        upm = f["head"].unitsPerEm
        self.cmap = f.getBestCmap()
        W = f["hmtx"][self.cmap[ord("=")]][0]
        hh = f["hhea"]
        self.size = size
        self.cw = W * size / upm
        self.asc = hh.ascent * size / upm
        self.lh = (hh.ascent - hh.descent + hh.lineGap) * size / upm
        self.fonts = {s: ImageFont.truetype(p, size, layout_engine=ImageFont.Layout.RAQM)
                      for s, p in paths.items()}

    def run(self, d, x0, y0, col, row, text, fill, style="Regular", bg=None):
        x = x0 + col * self.cw
        y = y0 + row * self.lh
        if bg is not None:
            d.rectangle([round(x), round(y), round(x + len(text) * self.cw) - 1, round(y + self.lh) - 1], fill=bg)
        d.text((x, y + self.asc), text, font=self.fonts[style], fill=fill, anchor="ls")
        return col + len(text)

    def line(self, d, x0, y0, row, segs):
        col = 0
        for s in segs:
            text, fill, *rest = s
            style = rest[0] if rest else "Regular"
            bg = rest[1] if len(rest) > 1 else None
            col = self.run(d, x0, y0, col, row, text, fill, style, bg)
        return col


def window(lines_cols, rows, g, theme, title=None, pad=44):
    """macOS-style window; returns (img, draw, x0, y0)."""
    t = THEMES[theme]
    w = int(lines_cols * g.cw + 2 * pad)
    h = int(rows * g.lh + 2 * pad + 56)
    margin = 70
    img = Image.new("RGB", (w + 2 * margin, h + 2 * margin), t["page"])
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([margin + 6, margin + 10, margin + w + 6, margin + h + 10], 14, fill=tuple(int(c * .8) for c in t["page"]))
    d.rounded_rectangle([margin, margin, margin + w, margin + h], 14, fill=t["bg"])
    for i, c in enumerate([(255, 95, 87), (254, 188, 46), (40, 200, 64)]):
        cx, cy = margin + 30 + i * 30, margin + 30
        d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=c)
    if title:
        f = ImageFont.truetype(CJK, 17)
        d.text((margin + w / 2, margin + 30), title, font=f, fill=t["dim"], anchor="mm")
    return img, d, margin + pad, margin + 56 + pad / 2


def styles_card(g, theme):
    t = THEMES[theme]
    rows = [
        ("Regular", "Regular:    -> => <= >= != == === !== <=> ~> |> :: ... // && www", t["fg"]),
        ("Bold", "Bold:       -> => <= >= != == === !== <=> ~> |> :: ... // && www", t["blue"]),
        ("Italic", "Italic:     -> => <= >= != == === !== <=> ~> |> :: ... // && www", t["fg"]),
        ("BoldItalic", "BoldItalic: -> => <= >= != == === !== <=> ~> |> :: ... // && www", t["blue"]),
    ]
    width = max(len(r[1]) for r in rows) + 4
    img, d, x0, y0 = window(width, 2 * len(rows) - 1, g, theme)
    for i, (st, text, col) in enumerate(rows):
        g.run(d, x0, y0, 0, 2 * i, f"{2 * i + 1}", t["dim"], "Regular")
        g.run(d, x0, y0, 3, 2 * i, text, col, st)
        if i < len(rows) - 1:
            g.run(d, x0, y0, 0, 2 * i + 1, f"{2 * i + 2}", t["dim"], "Regular")
    return img


def terminal_card(g, theme):
    t = THEMES[theme]
    has = lambda cp: cp in g.cmap
    ic = lambda cp, alt=" ": chr(cp) if has(cp) else alt
    PL, BR, FOLD, RUST, TOML, MD, GIT, CHECK, APPLE = (
        ic(0xE0B0, ">"), ic(0xE0A0), ic(0xF07B), ic(0xE7A8), ic(0xE615), ic(0xE73E), ic(0xF1D3),
        ic(0xF00C), ic(0xF179))
    S, B, I = "Regular", "Bold", "Italic"
    L = [
        [(f" {APPLE} ", t["segfg"], B, t["fg"]), (PL, t["fg"], S, t["seg1"]),
         (f" {FOLD} ~/code/liga-monaco ", t["segfg"], B, t["seg1"]), (PL, t["seg1"], S, t["seg2"]),
         (f" {BR} main {CHECK} ", t["segfg"], B, t["seg2"]), (PL, t["seg2"], S),
         (" eza --tree --icons src", t["fg"])],
        [(f"{FOLD} src", t["blue"], B)],
        [("├── ", t["dim"]), (f"{RUST} main.rs", t["orange"])],
        [("├── ", t["dim"]), (f"{FOLD} parser", t["blue"], B)],
        [("│   ├── ", t["dim"]), (f"{RUST} lexer.rs", t["orange"])],
        [("│   └── ", t["dim"]), (f"{RUST} ast.rs", t["orange"])],
        [("├── ", t["dim"]), (f"{TOML} Cargo.toml", t["fg"])],
        [("└── ", t["dim"]), (f"{MD} README.md", t["fg"])],
        [],
        [("╭──────────┬──────────────╮", t["dim"])],
        [("│ ", t["dim"]), ("weight   ", t["fg"]), ("│ ", t["dim"]), ("░▒▓█ 100%    ", t["green"]), ("│", t["dim"])],
        [("├──────────┼──────────────┤", t["dim"])],
        [("│ ", t["dim"]), ("ligature ", t["fg"]), ("│ ", t["dim"]), ("=> != ===    ", t["purple"]), ("│", t["dim"])],
        [("╰──────────┴──────────────╯", t["dim"])],
        [],
        [("// ", t["dim"], I), ("parse tokens until the closing brace", t["dim"], I)],
        [("fn ", t["purple"], B), ("next", t["blue"]), ("(&mut self) -> Option<Token> {", t["fg"])],
        [("    match ", t["purple"], B), ("self.peek() {", t["fg"])],
        [("        Some(c) if c >= '0' && c <= '9' => self.number(),", t["fg"])],
        [("        Some('=') if self.at(\"==\") => Token::Eq,", t["fg"])],
        [("        Some(c) if c != ' ' || self.raw => self.ident(),", t["fg"])],
        [("        _ => None,", t["fg"])],
        [("    }", t["fg"])],
        [("}", t["fg"])],
        [],
        [(" ", t["fg"]), ("❯", t["green"], B), (" www.example.com |> fetch <$> parse ~> render", t["fg"])],
    ]
    width = max(sum(len(s[0]) for s in row) for row in L) + 2
    img, d, x0, y0 = window(width, len(L), g, theme, "LigaMonaco Nerd Font — 终端")
    for r, segs in enumerate(L):
        g.line(d, x0, y0, r, segs)
    return img


def ligature_card(g, seqs, theme, cols=6):
    t = THEMES[theme]
    cell = 9                                       # characters per column
    rows = (len(seqs) + cols - 1) // cols
    img, d, x0, y0 = window(cols * cell * 2 - 2, rows, g, theme, f"全部 {len(seqs)} 个连字（左：原文 / 右：连字）")
    plain = {s: ImageFont.truetype(p, g.size, layout_engine=ImageFont.Layout.RAQM) for s, p in g.paths.items()} \
        if hasattr(g, "paths") else None
    for i, s in enumerate(seqs):
        r, c = i % rows, i // rows
        col = c * cell * 2
        x = x0 + col * g.cw
        y = y0 + r * g.lh + g.asc
        d.text((x, y), s, font=g.fonts["Regular"], fill=t["dim"], anchor="ls", features=["-calt"])
        d.text((x + (len(s) + 1) * g.cw, y), s, font=g.fonts["Regular"], fill=t["fg"], anchor="ls")
    return img


def box_compare(nerd_path, native_path, system_path, size, out):
    """Same text, three fonts, each at its own line pitch with no extra leading."""
    text = ["┌──┬──┐ │█│ ╭─╮", "│▒▒│██│ │█│ │ │", "├──┼──┤ │█│ ╰─╯", "│▒▒│██│ │█│ ┃┃┃", "└──┴──┘ │█│ ┗━┛"]
    cols = [("Nerd 全套（当前默认）", nerd_path), ("保留 Monaco 原生 13 个（混搭）", native_path),
            ("系统 Monaco（参考）", system_path)]
    lab = ImageFont.truetype(CJK, 22)
    panels = []
    for title, p in cols:
        g = Grid({"Regular": p}, size)
        w = int(16 * g.cw) + 40
        h = int(len(text) * g.lh) + 80
        im = Image.new("RGB", (w, h), (255, 255, 255))
        d = ImageDraw.Draw(im)
        d.text((20, 18), title, font=lab, fill=(40, 40, 40))
        for r, line in enumerate(text):
            g.run(d, 20, 60, 0, r, line, (20, 20, 24))
        panels.append(im)
    W = sum(p.width for p in panels) + 20 * (len(panels) + 1)
    H = max(p.height for p in panels) + 40
    img = Image.new("RGB", (W, H), (225, 228, 232))
    x = 20
    for p in panels:
        img.paste(p, (x, 20))
        x += p.width + 20
    img.save(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nerd", default=os.path.join(ROOT, "out", "nerd"))
    ap.add_argument("--nativebox", default=os.path.join(ROOT, "out", "nerd-nativebox"))
    ap.add_argument("--seqs", default=os.path.join(ROOT, "out", "full", "seqs.txt"))
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "release", "assets"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    paths = {s: os.path.join(a.nerd, f"LigaMonacoNerdFont-{s}.ttf") for s in STYLES}
    seqs = [l.rstrip("\n") for l in open(a.seqs, encoding="utf-8") if l.strip()]
    for theme in THEMES:
        styles_card(Grid(paths, 30), theme).save(os.path.join(a.out, f"styles-{theme}.png"))
        terminal_card(Grid(paths, 24), theme).save(os.path.join(a.out, f"terminal-{theme}.png"))
        ligature_card(Grid(paths, 26), seqs, theme).save(os.path.join(a.out, f"ligatures-{theme}.png"))
    native = os.path.join(a.nativebox, "LigaMonacoNerdFont-Regular.ttf")
    if os.path.exists(native):
        box_compare(paths["Regular"], native, "/System/Library/Fonts/Monaco.ttf", 44,
                    os.path.join(a.out, "boxdrawing-compare.png"))
    for f in sorted(os.listdir(a.out)):
        print(os.path.join(a.out, f))


if __name__ == "__main__":
    main()
