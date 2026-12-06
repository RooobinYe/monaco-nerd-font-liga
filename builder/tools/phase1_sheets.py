#!/usr/bin/env python3
"""Phase-1 review sheets: 96px detail (with guides) + 28px code context."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.path.insert(0, ROOT)
from render_sheet import detail_sheet, context_sheet
from build import PROTO_SET

OUT = os.path.join(ROOT, "out", "proto")
NEW = os.path.join(OUT, "LigaMonacoProto-Regular.ttf")
ALT = os.path.join(OUT, "LigaMonacoProto-Alt-Regular.ttf")
OLD = os.path.expanduser("~/Library/Fonts/LigaMonacoNerdFont-Regular.ttf")
ORIG = "/System/Library/Fonts/Monaco.ttf"

py = os.path.join(ROOT, ".venv", "bin", "python")
subprocess.run([py, os.path.join(ROOT, "build.py"), "--out", NEW], check=True)
subprocess.run([py, os.path.join(ROOT, "build.py"), "--out", ALT, "--family", "Liga Monaco Proto Alt",
                "--variant", "<=", "wide", "--variant", "===", "double"], check=True)

cols = [("Monaco 原版 · 单字符", ORIG, ""), ("新版 · Monaco 风格连字", NEW, ""),
        ("旧版 · Fira Code 嫁接", OLD, "")]
half = (len(PROTO_SET) + 1) // 2
detail_sheet([(s, s) for s in PROTO_SET[:half]], cols, 96, os.path.join(OUT, "phase1_detail_96px_1.png"),
             "阶段 1 · 连字细节 96px（1/2）", maxlen=4)
detail_sheet([(s, s) for s in PROTO_SET[half:]], cols, 96, os.path.join(OUT, "phase1_detail_96px_2.png"),
             "阶段 1 · 连字细节 96px（2/2）", maxlen=4)
alt_rows = [(s, s) for s in ["<=", ">=", "===", "!=="]]
detail_sheet(alt_rows, [("Monaco 原版 · 单字符", ORIG, ""), ("方案 A（默认）", NEW, ""),
                        ("方案 B（备选）", ALT, "")], 96,
             os.path.join(OUT, "phase1_variants_96px.png"), "可选方案对比 96px", maxlen=3)

code = [
    "fn parse(s: &str) -> Result<i32, Error> {",
    "    let v = s.len() as i32;",
    "    match v { 0 => Err(e), _ => Ok(v) }",
    "}",
    "if (a == b && c != d || e <= f) { x >= y; }",
    "if (a === b && c !== d) return a <=> b;",
    "const f = (x) => x?.y ?? z; x++; y--;",
    "std::vector<int> v; a ::: b; xs !! 0",
    "for i in 0..10 { } let r = 1...5;",
    "x := 42  /* comment */  // line comment",
    "#!/usr/bin/env bash     #: note",
    "<!-- html comment -->  www.example.com",
    "ch <- value; a - b -> c; a = b == c",
    "--- yaml --- ; a -- b ; (::) (..) (!!)",
]
ctx_cols = [("Monaco 原版", NEW, "-calt"), ("新版 Monaco 风格连字", NEW, ""), ("旧版 Fira 嫁接", OLD, "")]
context_sheet(code, ctx_cols, 28, os.path.join(OUT, "phase1_context_28px.png"), "阶段 1 · 28px 真实编程字号")
print("sheets written to", OUT)
