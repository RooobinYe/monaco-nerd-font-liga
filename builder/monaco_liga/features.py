"""`calt` generation: Fira-Code-style spacer mechanism.

For a ligature c1..cn every character keeps its own 1229-unit cell: c1..c(n-1)
become the empty spacer `LIG` and cn becomes the ligature glyph, whose outline
reaches back over the previous n-1 cells.  Total advance == n * W, so the cursor
never drifts.  Ignore rules reproduce the old font's trigger behaviour exactly:
no ligature when preceded by c1 or followed by cn (e.g. `==` inside `====`).
"""
from __future__ import annotations

SPACER = "LIG"


def lig_glyph_name(seq, names):
    return "_".join(names[ch] for ch in seq) + ".liga"


def lookup_name(seq, names):
    return "calt_" + "_".join(names[ch] for ch in seq)


def ignore_rules(seq):
    """Default contexts -- identical to what Ligaturizer generated."""
    first, last = seq[0], seq[-1]
    return [
        {"backtrack": [first], "input": first, "lookahead": list(seq[1:])},
        {"backtrack": [], "input": first, "lookahead": list(seq[1:]) + [last]},
    ]


def ccmp_fea(compositions, names):
    """`morx` replacement.  The system font's AAT table composes base + combining
    marks into the precomposed glyph (Unicode canonical composition); the list
    comes from asking CoreText itself (tools/morx_probe.py).  HarfBuzz and
    CoreText also compose by normalisation, this keeps renderers that do not."""
    rules = []
    for c in compositions:
        tgt = chr(int(c["target"][2:], 16))
        seq = [chr(int(x[2:], 16)) for x in c["seq"]]
        if tgt in names and all(ch in names for ch in seq):
            rules.append(f"  sub {' '.join(names[ch] for ch in seq)} by {names[tgt]};")
    if not rules:
        return []
    return ["lookup ccmp_compose {", *rules, "} ccmp_compose;", "",
            "feature ccmp {", "  lookup ccmp_compose;", "} ccmp;", ""]


def build_fea(entries, names, alternates=(), compositions=()):
    """entries: ordered list of dicts {seq, ignore_contexts?}; longest first."""
    out = ["languagesystem DFLT dflt;", "languagesystem latn dflt;", ""]
    out += ccmp_fea(compositions, names)
    calls = []
    for e in entries:
        seq = e["seq"]
        g = [names[ch] for ch in seq]
        n = len(seq)
        ln = lookup_name(seq, names)
        lig = lig_glyph_name(seq, names)
        out.append(f"lookup {ln} {{")
        for ig in e.get("ignore_contexts") or ignore_rules(seq):
            toks = [names[c] for c in ig["backtrack"]] + [names[ig["input"]] + "'"] + [names[c] for c in ig["lookahead"]]
            out.append("  ignore sub " + " ".join(toks) + ";")
        # last glyph -> ligature, preceded by n-1 spacers
        out.append(f"  sub {' '.join([SPACER] * (n - 1))} {g[-1]}' by {lig};")
        # middle glyphs -> spacer
        for i in range(n - 2, 0, -1):
            out.append(f"  sub {' '.join([SPACER] * i)} {g[i]}' {' '.join(g[i + 1:])} by {SPACER};")
        out.append(f"  sub {g[0]}' {' '.join(g[1:])} by {SPACER};")
        out.append(f"}} {ln};")
        calls.append(ln)
    # contextual alternates (e.g. l -> l.salt_low after F/T/I), after ligatures
    for alt in alternates:
        ln = "calt_" + alt["glyph"].replace(".", "_")
        ctx_glyphs = [names[c] for c in alt["after"]] + ([alt["glyph"]] if alt["chain"] else [])
        out.append(f"lookup {ln} {{")
        out.append(f"  sub [{' '.join(ctx_glyphs)}] {names[alt['base']]}' by {alt['glyph']};")
        out.append(f"}} {ln};")
        calls.append(ln)
    out.append("")
    out.append("feature calt {")
    out += [f"  lookup {c};" for c in calls]
    out.append("} calt;")
    return "\n".join(out) + "\n"
