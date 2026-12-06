#!/usr/bin/env python3
"""Phase 3: Nerd Fonts patch of the four built styles (see monaco_liga/nerd.py).

    tools/get_patcher.sh                      # once: official font-patcher, pinned + sha256
    .venv/bin/python patch_nerd.py            # out/full/LigaMonaco-*.ttf -> out/nerd/LigaMonacoNerdFont-*.ttf
    .venv/bin/python patch_nerd.py --box native --outdir out/nerd-nativebox
"""
from __future__ import annotations

import argparse
import os
import sys
import tomllib
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from fontTools.ttLib import TTFont  # noqa: E402

from build import STYLES, set_names  # noqa: E402
from monaco_liga import nerd  # noqa: E402


def patch_one(job):
    style, src, dst, cfg, box = job
    patcher = os.path.join(HERE, cfg["patcher"])
    patched = nerd.run_patcher(patcher, src, cfg["flags"])
    font = TTFont(src)
    rep = nerd.transplant(font, patched, box)
    ver = os.path.basename(os.path.dirname(patcher)).replace("font-patcher-", "")
    set_names(font, cfg["family"], style, note=f"Nerd Fonts patcher {ver}")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    font.save(dst)
    return style, dst, rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--indir", default=os.path.join(HERE, "out", "full"))
    ap.add_argument("--outdir", default=os.path.join(HERE, "out", "nerd"))
    ap.add_argument("--in-family", default="LigaMonaco")
    ap.add_argument("--box", choices=["nerd", "native"])
    ap.add_argument("--style", choices=list(STYLES), action="append")
    a = ap.parse_args()
    cfg = tomllib.load(open(os.path.join(HERE, "config", "params.toml"), "rb"))["nerd"]
    if not os.path.exists(os.path.join(HERE, cfg["patcher"])):
        sys.exit("font-patcher missing: run tools/get_patcher.sh")
    box = a.box or cfg["box"]
    out_stem = cfg["family"].replace(" ", "")
    jobs = [(st, os.path.join(a.indir, f"{a.in_family}-{st}.ttf"),
             os.path.join(a.outdir, f"{out_stem}-{st}.ttf"), cfg, box)
            for st in (a.style or STYLES)]
    with ProcessPoolExecutor(max_workers=4) as ex:
        for style, dst, rep in ex.map(patch_one, jobs):
            rp = " ".join(chr(c) for c in rep["replaced"]) or "none"
            print(f"[{style}] +{rep['added']} glyphs, box replaced: {rp} -> {dst}")


if __name__ == "__main__":
    main()
