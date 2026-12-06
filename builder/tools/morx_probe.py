#!/usr/bin/env python3
"""Find out what the system Monaco's `morx` (AAT) table does by default, by asking
CoreText itself (HarfBuzz's coretext shaper) for every candidate sequence:
  canonical : NFD form of each precomposed character in the cmap
  compat    : compatibility decomposition of each character in the cmap
A candidate counts when CoreText turns the sequence into exactly that one glyph.
Writes config/morx_compositions.json  [{target, seq, kind}]."""
import json, os, subprocess, sys, unicodedata
from fontTools.ttLib import TTFont

SYSTEM = "/System/Library/Fonts/Monaco.ttf"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def shape(text):
    r = subprocess.run(["hb-shape", "--shapers=coretext", "--no-positions", "--no-clusters",
                        "--no-glyph-names", f"--text={text}", SYSTEM], capture_output=True, text=True)
    return [int(x) for x in r.stdout.strip().strip("[]").split("|") if x]


def main():
    f = TTFont(SYSTEM)
    cm = f.getBestCmap()
    order = f.getGlyphOrder()
    gid = {g: i for i, g in enumerate(order)}
    cands = []
    for cp in cm:
        ch = chr(cp)
        nfd = unicodedata.normalize("NFD", ch)
        if nfd != ch and all(ord(c) in cm for c in nfd):
            cands.append((cp, nfd, "canonical"))
        d = unicodedata.decomposition(ch)
        if d.startswith("<"):
            seq = "".join(chr(int(x, 16)) for x in d.split()[1:])
            if len(seq) > 1 and all(ord(c) in cm for c in seq):
                cands.append((cp, seq, "compat"))
    found = []
    for cp, seq, kind in cands:
        if shape(seq) == [gid[cm[cp]]]:
            found.append({"target": f"U+{cp:04X}", "seq": [f"U+{ord(c):04X}" for c in seq], "kind": kind})
    # also: partial canonical forms (precomposed base + one mark), e.g. ü + ̄ -> ǖ
    for cp in cm:
        d = unicodedata.decomposition(chr(cp))
        if d and not d.startswith("<"):
            parts = [int(x, 16) for x in d.split()]
            seq = "".join(map(chr, parts))
            if len(parts) > 1 and all(p in cm for p in parts) and \
                    unicodedata.normalize("NFD", seq) != seq and shape(seq) == [gid[cm[cp]]]:
                found.append({"target": f"U+{cp:04X}", "seq": [f"U+{p:04X}" for p in parts],
                              "kind": "canonical-partial"})
    kinds = {}
    for x in found:
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
    print(f"candidates {len(cands)}; CoreText composes {len(found)}: {kinds}")
    out = os.path.join(ROOT, "config", "morx_compositions.json")
    json.dump(found, open(out, "w"), indent=1)
    print(out)


if __name__ == "__main__":
    main()
