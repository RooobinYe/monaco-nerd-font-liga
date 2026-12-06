#!/bin/zsh
# Reproducible release: system Monaco -> 4 ligature styles -> Nerd patch -> all
# gates -> showcase images -> out/release/ laid out like the repository
#   fonts-liga/LigaMonaco{,-Bold,-Italic,-BoldItalic}.ttf
#   fonts-liga-nerd/LigaMonacoNerdFont-{Regular,Bold,Italic,BoldItalic}.ttf
#   assets/*.png, SHA256SUMS
# Requires: macOS (reads /System/Library/Fonts/Monaco.ttf), fontforge, harfbuzz
# (hb-shape), fontconfig (fc-scan), the .venv from README.
set -e
cd "${0:A:h:h}"
py=.venv/bin/python
# fixed head.modified -> byte-identical rebuilds (fontTools honours SOURCE_DATE_EPOCH)
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$(git log -1 --format=%ct 2>/dev/null || echo 0)}
tools/get_patcher.sh >/dev/null
# the base is read from this Mac; say so if it is not the copy in fonts-origin/
ref=../fonts-origin/Monaco.ttf
if [[ -f $ref ]] && ! cmp -s /System/Library/Fonts/Monaco.ttf $ref; then
  print -u2 "warning: /System/Library/Fonts/Monaco.ttf differs from fonts-origin/Monaco.ttf (other macOS release?); outputs will not match SHA256SUMS"
fi
$py build.py --stage full --all --family "Liga Monaco" --outdir out/full --fea-out out/full/calt.fea
$py patch_nerd.py --indir out/full --outdir out/nerd
$py patch_nerd.py --indir out/full --outdir out/nerd-nativebox --box native --style Regular   # comparison sheet only
tools/verify_all.sh out/full out/nerd
rel=out/release
rm -rf $rel/fonts-liga $rel/fonts-liga-nerd
mkdir -p $rel/fonts-liga $rel/fonts-liga-nerd $rel/assets
cp out/full/LigaMonaco-Regular.ttf $rel/fonts-liga/LigaMonaco.ttf
for st in Bold Italic BoldItalic; do cp out/full/LigaMonaco-$st.ttf $rel/fonts-liga/; done
cp out/nerd/LigaMonacoNerdFont-*.ttf $rel/fonts-liga-nerd/
$py tools/showcase.py --nerd out/nerd --nativebox out/nerd-nativebox --out $rel/assets >/dev/null
(cd $rel && shasum -a 256 fonts-liga/*.ttf fonts-liga-nerd/*.ttf > SHA256SUMS)
cat $rel/SHA256SUMS
