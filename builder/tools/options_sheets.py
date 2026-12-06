#!/usr/bin/env python3
"""Design-option sheets: ≠ slash length, ≤ bar, restored ligatures."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from render_sheet import detail_sheet, context_sheet

OUT = os.path.join(ROOT, "out", "proto"); ORIG = "/System/Library/Fonts/Monaco.ttf"
OLD = os.path.expanduser("~/Library/Fonts/LigaMonacoNerdFont-Regular.ttf")
py = os.path.join(ROOT, ".venv", "bin", "python")

def build(tag, *variants):
    out = os.path.join(OUT, f"opt-{tag}.ttf")
    cmd = [py, os.path.join(ROOT, "build.py"), "--out", out, "--family", f"LM Opt {tag}"]
    for k, v in variants:
        cmd += ["--variant", k, v]
    subprocess.run(cmd, check=True, capture_output=True)
    return out

D = build("default")
NE_NAT = build("ne-native", ("!=", "native")); NE_BOX = build("ne-opbox", ("!=", "opbox")); NE_LONG = D
SLANT = build("le-slant", ("<=bar", "slanted")); JOIN = build("fl-join", ("Fl", "join"))

detail_sheet([(s, s) for s in ["!=", "!=="]],
             [("S1 原生 ≠ 比例（伸出 186）", NE_NAT, ""), ("S2 运算符框 0..1086", NE_BOX, ""),
              ("S3 长（伸出 528，推荐）", NE_LONG, ""), ("旧版 Fira", OLD, "")],
             96, os.path.join(OUT, "opt_ne_slash_96px.png"), "≠ 斜杠长度方案 96px", maxlen=3)
detail_sheet([(s, s) for s in ["<=", ">="]],
             [("原版单字符", ORIG, ""), ("平横线（原生 ≤，推荐）", D, ""), ("斜横线（平行下臂）", SLANT, ""),
              ("旧版 Fira", OLD, "")], 96, os.path.join(OUT, "opt_le_bar_96px.png"), "<= / >= 横线方案 96px", maxlen=2)
detail_sheet([(s, s) for s in ["&&", "www", "Fl", "Tl", "~@", "~="]],
             [("原版单字符", ORIG, ""), ("新版（默认）", D, ""), ("Fl/Tl 连顶备选", JOIN, ""), ("旧版 Fira", OLD, "")],
             96, os.path.join(OUT, "opt_restored_96px.png"), "补回的 6 个连字 96px", maxlen=3)
code = ["if (a != b && c !== d) { x <= y; y >= z; }",
        "let ok = a <= b && b <= c && c != d;",
        "if x ~= nil then Flags.Tlist(www) end",
        "(defmacro m [& xs] `(do ~@xs))",
        "Float Flow Tlist Tl Fl  && www  ~= ~@"]
cols = [("原版", D, "-calt"), ("S1 ≠ 原生", NE_NAT, ""), ("S2 运算符框", NE_BOX, ""), ("S3 长（推荐）", NE_LONG, "")]
context_sheet(code, cols, 28, os.path.join(OUT, "opt_context_28px.png"), "28px 真实字号 · ≠ 斜杠三档对比")
context_sheet(code, [("原版", D, "-calt"), ("新版默认（平横线 / Fl 拉开 / ≠ S3）", D, ""),
                     ("备选（斜横线 / Fl 连顶）", build("alt2", ("<=bar", "slanted"), ("Fl", "join")), "")],
              28, os.path.join(OUT, "opt_context2_28px.png"), "28px · ≤ 横线与 Fl/Tl 方案")
print("ok")
