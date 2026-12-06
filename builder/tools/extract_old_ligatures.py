#!/usr/bin/env python3
"""Extract the complete ligature trigger list from the OLD Ligaturizer-built font.

The old font is used ONLY as a checklist of which sequences must ligate; no outlines
are reused. Output: config/ligatures_old.json
"""
import json, os, sys
from fontTools.ttLib import TTFont

src = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/Library/Fonts/LigaMonacoNerdFont-Regular.ttf')
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), '..', 'config', 'ligatures_old.json')
f = TTFont(src)
rev = {}
for cp, gn in f.getBestCmap().items():
    rev.setdefault(gn, chr(cp))
g = f['GSUB'].table
L = g.LookupList.Lookup
calt = [fr for fr in g.FeatureList.FeatureRecord if fr.FeatureTag == 'calt'][0].Feature.LookupListIndex
res = []
for idx in calt:
    seq = None; ignores = []; lig = None
    for st in L[idx].SubTable:
        cov = st.Coverage.glyphs
        for gi, rs in enumerate(st.ChainSubRuleSet or []):
            if rs is None: continue
            for r in rs.ChainSubRule:
                subs = [L[s.LookupListIndex].SubTable[0].mapping for s in r.SubstLookupRecord]
                if not subs:
                    ignores.append({'backtrack': [rev[x] for x in r.Backtrack][::-1],
                                    'input': rev[cov[gi]], 'lookahead': [rev[x] for x in r.LookAhead]})
                    continue
                tgt = list(subs[0].values())[0]
                if tgt.startswith('lig.'): lig = tgt
                if not r.Backtrack and (tgt.endswith('.0') or tgt.startswith('lig.')):
                    seq = [cov[gi]] + list(r.LookAhead)
    s = ''.join(rev[x] for x in seq)
    res.append({'seq': s, 'old_glyph': lig, 'ignore_contexts': ignores})
print(len(res), 'ligatures')
print(' '.join(r['seq'] for r in res))
json.dump(res, open(out, 'w'), indent=1, ensure_ascii=False)
