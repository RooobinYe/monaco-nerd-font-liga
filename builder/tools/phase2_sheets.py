#!/usr/bin/env python3
"""Phase-2 review sheets: the full ligature grid for all 4 styles, and running
code in all 4 styles at a real reading size.  Run after `build.py --stage full --all`."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from render_sheet import context_sheet

OUT = os.path.join(ROOT, "out", "full")
STYLES = ["Regular", "Bold", "Italic", "BoldItalic"]
FONT = {s: os.path.join(OUT, f"LigaMonaco-{s}.ttf") for s in STYLES}

subprocess.run([sys.executable, os.path.join(HERE, "grid_sheet.py"), "--fonts",
                *[f"{s}={FONT[s]}" for s in STYLES], "--seqs-file", os.path.join(OUT, "seqs.txt"),
                "--out", os.path.join(OUT, "grid_4styles.png"), "--title", "四字重全量连字",
                "--cols", "2", "--per-page", "36", "--size", "52"], check=True)

code = [
    "fn main() -> Result<(), Error> {",
    "    let xs = (0..=10).map(|x| x * 2);",
    "    if a != b && c >= d || e <= f {",
    "        return x |> g >>= h <$> i;",
    "    }",
    "    // match on ==, ===, !==, =>",
    "    match v { Some(y) => y, _ => 0 }",
    "}",
    "const ok = a === b ? x ?? y : z?.w;",
    "<!-- html --> </a> <br/> www.example",
    "x := y :: z; a <=> b; p -> q <- r",
    "/* block */ ### #[derive] #{} ~@ ~=",
    "Flow Tlist 0O 1lI |- -| <> <|> ++ --",
    "┌──┬──┐  ▒█▒█ The quick brown fox",
    "└──┴──┘  jumps over the lazy dog.",
]
cols = [("原版 Monaco（无连字）", "/System/Library/Fonts/Monaco.ttf", "-calt")] + \
       [(s, FONT[s], "") for s in STYLES]
context_sheet(code, cols, 22, os.path.join(OUT, "context_4styles_22px.png"),
              "阶段 2 · 四字重 · 22px 真实编程字号")
print(os.path.join(OUT, "context_4styles_22px.png"))
