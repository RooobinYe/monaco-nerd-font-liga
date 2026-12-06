#!/usr/bin/env python3
"""Review sheets for a round of ligature fixes.

  out/review/compare_*.png      large: old Fira graft | before | after (Regular, Bold)
  out/review/context_22px.png   running code at 22px: old | before | after, 4 styles
  out/review/le_options*.png    `<=` `>=`: native / wide x flat / slanted

Inputs: out/before/ (snapshot of the previous build), out/full/ (current build),
out/options/LE-*.ttf (built with --variant "<=" / "<=bar"), ../fonts-liga/LigaMonaco.ttf
(the old Fira-grafted font, used only as a visual reference)."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from render_sheet import context_sheet, detail_sheet

OUT = os.path.join(ROOT, "out", "review")
os.makedirs(OUT, exist_ok=True)
OLD = os.path.join(ROOT, "..", "fonts-liga", "LigaMonaco.ttf")
B = lambda s: os.path.join(ROOT, "out", "before", f"LigaMonaco-{s}.ttf")
A = lambda s: os.path.join(ROOT, "out", "full", f"LigaMonaco-{s}.ttf")

CHANGED = [
    # P0 arrows: fold into tails, shaft stops at the inner chevron
    ">>=", "=<<", "<=<", ">=>", "<<=", "=>>", "<<-", "->>", "<<->>", "<<", ">>>",
    # P0 brackets, </ , bold collisions, = white
    "{|", "|}", "[|", "|]", "</", "</>", "/>", "^=", "%%", "<$>", "<$", "~=", "#(", "#=",
    "**", "***", "<*>", "==", "===", "!=", "!==", "=>", "<=>",
    # P1
    "/=", "/==", "<|>", "|>", "<|", "||>", "<||", "|||>", "<|||", "&&", "www", "<!--",
    "~>", "<~", "<~>", "~-", "-~", "++", "+++", "##", "###", "####", "#_(",
    # P2 centring
    "|->", "<-|", "|=>", "<=|", ":=", "::=", "..=", "..<", "#:", "#!", "<:", ">:", "~@",
]
seqs = os.path.join(OUT, "changed.txt")
open(seqs, "w").write("\n".join(CHANGED) + "\n")
subprocess.run([sys.executable, os.path.join(HERE, "grid_sheet.py"), "--fonts",
                f"旧版Fira={OLD}", f"修复前R={B('Regular')}", f"修复后R={A('Regular')}",
                f"修复前B={B('Bold')}", f"修复后B={A('Bold')}",
                "--seqs-file", seqs, "--out", os.path.join(OUT, "compare.png"),
                "--title", "修复前后 + 旧版 Fira 对照", "--cols", "2", "--per-page", "24",
                "--size", "64"], check=True)

code = [
    "if (a >= b && c <= d || e != f) { x /= 2; }",
    "let ys = xs.iter().map(|x| x ** 2).collect();",
    "f = g >>= h =<< i <=< j >=> k;  y <<= 2; x >>= 1",
    "p |> q <| r <|> s;  a ||> b <|| c",
    "<!-- note --> </div> <br/> {| x |} [| y |]",
    "### Title  #[cfg]  #(a) #_(b) #= #:  %% ^= ~= ~@",
    "x -> y ~> z <~ w <~> v ~- u -~ t;  www.example.com",
    "a === b; c !== d; e == f; g => h; i <=> j; ++i; k+++",
    "x := 1; y ::= 2; 0..=9; 0..<9; |-> <-| |=> <=|",
]
cols = [("旧版 Fira 嫁接", OLD, ""), ("修复前 Regular", B("Regular"), ""),
        ("修复后 Regular", A("Regular"), "")]
context_sheet(code, cols, 22, os.path.join(OUT, "context_22px_regular.png"),
              "22px 真实代码 · 旧版 / 修复前 / 修复后（Regular）")
cols = [(s, A(s), "") for s in ("Regular", "Bold", "Italic", "BoldItalic")]
context_sheet(code, cols, 22, os.path.join(OUT, "context_22px_4styles.png"),
              "22px 真实代码 · 修复后四字重")
cols = [("修复前 Bold", B("Bold"), ""), ("修复后 Bold", A("Bold"), "")]
context_sheet(code, cols, 22, os.path.join(OUT, "context_22px_bold.png"),
              "22px 真实代码 · Bold 修复前 / 修复后")

LE = lambda v, b: os.path.join(ROOT, "out", "options", f"LE-{v}-{b}.ttf")
le_cols = [("A native+flat（当前）", LE("native", "flat"), ""), ("B native+slanted", LE("native", "slanted"), ""),
           ("C wide+flat", LE("wide", "flat"), ""), ("D wide+slanted", LE("wide", "slanted"), "")]
le_code = [
    "if a <= b && c >= d {",
    "  x == y; p != q; s -> t",
    "  while i <= n { i += 1 }",
    "  assert!(lo >= 0 && hi <= MAX)",
    "}",
]
context_sheet(le_code, le_cols, 22, os.path.join(OUT, "le_options_22px.png"),
              "<= / >= 四种方案 · 22px 真实代码（与 == != -> 并排）")
detail_sheet([(s, s) for s in ["<=", ">=", "==", "!=", "->"]], le_cols, 96,
             os.path.join(OUT, "le_options_96px.png"), "<= / >= 四种方案 · 96px", maxlen=2)
print(OUT)
