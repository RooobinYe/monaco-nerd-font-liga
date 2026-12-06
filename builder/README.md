# Liga Monaco builder

Reproducible build of Liga Monaco from the **macOS system Monaco**
(`/System/Library/Fonts/Monaco.ttf`, 1,624 code points), with every programming
ligature re-drawn parametrically in Monaco's own geometry, no Fira Code outlines,
and a Nerd Fonts patch that adds icons without touching a single original outline.

**One command, from scratch:** `tools/release.sh` (about 2 minutes) builds, patches,
runs every check and writes `out/release/` laid out like the repository
(`fonts-liga/`, `fonts-liga-nerd/`, `assets/`, `SHA256SUMS`). With the same system
Monaco and tool versions the output is byte-identical (`SOURCE_DATE_EPOCH` is pinned
to the last commit).

## Setup

```bash
cd builder
uv venv --python /opt/homebrew/bin/python3 --system-site-packages .venv   # sees Homebrew fontforge
uv pip install --python .venv/bin/python fonttools pillow numpy shapely opentype-sanitizer
brew install fontforge harfbuzz fontconfig      # fontforge (patcher), hb-shape / hb-view, fc-scan
tools/get_patcher.sh                            # Nerd Fonts font-patcher v3.5.1, sha256-checked
```

Pillow needs raqm (Homebrew's Pillow has it) for the showcase images.

## Commands

| Step | Command |
|---|---|
| Ligature checklist from the old font (only used as a list) | `.venv/bin/python tools/extract_old_ligatures.py` → `config/ligatures_old.json` |
| Phase 1 prototype (Regular, 29 ligatures) | `.venv/bin/python build.py --stage proto` |
| Phase 1 review sheets | `.venv/bin/python tools/phase1_sheets.py` → `out/proto/*.png` |
| Phase 2: all ligatures, 4 styles | `.venv/bin/python build.py --stage full --all --family "Liga Monaco" --fea-out out/full/calt.fea` → `out/full/LigaMonaco-{Regular,Bold,Italic,BoldItalic}.ttf` |
| One style | `.venv/bin/python build.py --stage full --style Bold --family "Liga Monaco" --out out/x.ttf` |
| Phase 2 review sheets | `.venv/bin/python tools/phase2_sheets.py` → `out/full/grid_4styles_*.png`, `context_4styles_22px.png` |
| Fix-round review sheets | `.venv/bin/python tools/review_sheets.py` → `out/review/` (old Fira / before / after, 22px code, `<=` options) |
| Checks | `.venv/bin/python tools/verify.py <font> [--outline-identity] --seqs-file out/full/seqs.txt` (`--outline-identity` for Regular only) |
| Phase 3: Nerd patch | `.venv/bin/python patch_nerd.py` → `out/nerd/LigaMonacoNerdFont-*.ttf` (`--box native` keeps Monaco's 13 box glyphs) |
| All checks, all 8 fonts | `tools/verify_all.sh` |
| Showcase images | `.venv/bin/python tools/showcase.py` → `out/release/assets/` |
| `morx` probe (once) | `.venv/bin/python tools/morx_probe.py` → `config/morx_compositions.json` |
| Release | `tools/release.sh` → `out/release/` |

`verify.py --regular out/full/LigaMonaco-Regular.ttf` (derived styles) also compares
contour counts with Regular. Checks: all 1,624 system code points still mapped; (Regular) every original
outline byte-identical; every advance equal to the system font's; hhea / OS/2 vertical
metrics untouched; style flags (weight class, fsSelection, macStyle, italicAngle,
isFixedPitch) match the style name; every ligature triggers in HarfBuzz and resolves to
`LIG… *.liga` (or the `l.salt_low` alternate); every ligature's ink stays inside its own
n cells (tolerance = the overhang the font's own ASCII glyphs already have); every
non-fused ligature keeps its components `min_gap` apart (components found by matching
contours to the native glyphs); no new pin-hole counter < 8000 units²; stacked-bar white
of `= ≡ == === != !== =>` ≥ 85 % of Regular; mirror-symmetric ligatures have equal side
margins (other large offsets are warnings). Platform: Windows `(3,1)` / `(3,10)` and
Unicode cmaps, consistent names, OTS sanitizer, every reachable advance 0 or one cell
and fontconfig `spacing=100` (what Linux terminals filter on).

`verify.py <nerd font> --nerd out/full/LigaMonaco-<style>.ttf` adds: every glyph of
the un-patched build (originals, ligatures) has the same outline and advance and GSUB
is byte-identical, only U+2500..U+259F may differ; ≥ 5,000 code points added; line
height equal to the system font's with lineGap 0, hhea = typo = win, USE_TYPO_METRICS;
all 160 box / block glyphs present, vertical strokes reaching ascent..descent and
horizontal ones the full cell.

## Layout

```
build.py                    entry point
config/params.toml          design decisions (variants, spacing factors, overhangs)
config/ligatures_old.json   the 133 trigger sequences + ignore contexts of the old font
monaco_liga/base.py         load the system font, strip AAT/bitmap tables, measure native geometry
monaco_liga/geometry.py     contour primitives (rect, chevron, slash band, winding tests)
monaco_liga/designs.py      one function per ligature family, in span coordinates
monaco_liga/assemble.py     FontForge union, glyf injection, calt compilation
monaco_liga/features.py     Fira-Code-style LIG-spacer calt generator
monaco_liga/derive.py       Bold (uniform dilation) and Italic (shear) derivation
monaco_liga/nerd.py         run the Nerd font-patcher, transplant its additions
patch_nerd.py               phase 3 entry point
tools/                      extraction, rendering (hb-view + Pillow), verification
```

## Design rules

* **No numbers are set per weight.** Stroke, bar heights, chevron angle, slash slope, and
  the `≤` layout are measured from the current weight's own glyphs. A Bold build
  therefore gets Bold strokes and Bold components automatically.
* **Native glyphs are left alone.** New glyphs are appended. The original `glyf`
  records (and their hinting) are copied unchanged. `verify.py` checks this.
* **Arrows** sit on the `< > +` math axis (tip of `>` at y=543): the shaft uses
  the native `−` bar, the heads are the native `<`/`>` outlines, and the shaft
  ends where it is fully buried in the head (computed with a winding test).
* **Dash runs** (`--`, `---`) stay on the native hyphen (y=551..706), so they never
  jump away from a lone `-`.
* **Equality family** reuses the native `=` / `≡` bars. Slashes use the native `/` slope
  and width.
* **Fused vs separate.** Every design declares `fuse`. Fused designs (arrows, `==`,
  `[|` …) union only parts whose ink actually touches; a union never leaves a
  pin-hole. Separate designs (`::`, `</>`, `^=`, `%%`, `##`, `{|`, `&&`, `www`, `<!--` …)
  must not touch at all — the build stops if they do.
* **Spacing by ink, per weight.** Separate components start from the `[pitch]`
  layout, then are re-placed by their real ink distance: never closer than
  `min_gap` (100), never wider than the plain text in that weight, equal on both
  sides for mirror-symmetric groups (`</>`, `<*>`). The group is centred on its ink.
  Bold therefore opens up by itself instead of colliding.
* **Arrow runs.** Nested chevrons are `(arm + chev_run_white) / sin θ` apart (Bold
  gets more room). The shaft only reaches the innermost chevron. A tail chevron
  pointing into a double shaft (`>=>` `>>=` `=<<`) has its tip cut where the white
  between the bars begins, and the bars grow out of its arms (Fira's fold).
  Arrows with a bar end (`|->`) are centred like the turnstiles.
* **`/=` is divide-assign**, so `/=` `/==` stay `/` + `=` by default (`"/=" = "ne"` for ≠).
* **Waves** end with an ease (smoothstep) onto the centre line before any straight
  bar, so `~>` `~-` have no corner.
* **calt**: c1..c(n-1) → `LIG` (empty, 1229 wide), cn → `*.liga` (1229 wide, drawn
  over the previous cells). Total advance is always n × 1229. Ignore rules match the
  old font exactly.

## Styles

| Style | How |
|---|---|
| Regular | system Monaco, untouched (hinting kept); ligatures appended |
| Bold | stacked bars (`= ≡ ≈ ÷`) are moved apart so each white gap keeps ≥ `bold_gap_keep` (90 %) of Regular; every outline dilated by `bold_offset` (35 → stem 155 → 225) with FontForge stroke + union. Glyphs taller than `bold_tall` (letters, digits) keep their own top and bottom; shorter marks (`= ≡ < > + * ~ -`) grow around their own centre, so the math axis (543) does not move. A glyph that would grow past its own extent or `bold_min_sb` from the cell edge is fitted back horizontally. Then the ligatures are **built from the Bold glyphs** (Bold strokes, Bold components). |
| Italic / BoldItalic | the finished upright font (ligatures included) sheared by `italic_angle` about `italic_pivot`, so ligatures lean exactly like the letters |

Box drawing and block elements (U+2500..U+259F) are never altered in any style, so they still tile.
Derived styles are decomposed and unhinted (`gasp` = smooth at all sizes).
Bold dilation drops any counter the stroke folds into solid ink (the thin `˜`), and
fixes contour direction first (mirrored composites).

## Restored sequences and their reference

The old font left out `&&` `~@` `www` (removed in this fork), `~=` (dropped by Fira
Code 3.0, so Ligaturizer had nothing to graft), and `Fl` `Tl` (commented out in
Ligaturizer). Their layout follows **Fira Code 6.2**, but every outline is Monaco's own:

| Sequence | Fira 6.2 rule | Here |
|---|---|---|
| `&&` | each `&` pulled in 100/1200 of a cell, fused into one outline | pulled together until they interlock, but never fused: `amp_gap` (45) of white in every weight |
| `www` | run ≈ 0.908 × three loose w's, top terminals joined into one outline | lighter: run 0.95 × loose, `w` condensed (stems kept) only as needed, top terminals `www_gap` (60) apart, not welded |
| `~@` | tilde at its own height, tail runs into the `@` ring | tilde slid right until its tail is buried in the ring |
| `~=` | none (removed in 3.0: drew ≃, but `~=` means ≠ in Lua/MATLAB, #381) | neutral: tilde centred on the `=` axis, pair tightened, no fusion |
| `Fl` `Tl` `Il` | not a ligature: `calt` swaps `l` → `l.salt_low` (top cut to cap height) after F/T/I and after another lowered `l` | same contextual alternate; Monaco's flag drops 62 units onto F's arm band (1396..1552) |

## Tables removed from the system font

`morx feat prop bsln` (AAT: CoreText prefers `morx` over `GSUB`, which would
switch off every ligature), `bdat bloc` (embedded bitmaps), and `hdmx Zapf fdsc fond meta`.

## `morx` → `ccmp`

The system font's `morx` does one default-on thing: canonical composition
(`e` + U+0301 → `é`, 670 sequences; found by asking CoreText itself,
`tools/morx_probe.py`). Its compatibility-composition and common-ligature
subtables compose nothing / are off by default. The same 670 sequences are compiled
into a GSUB `ccmp` lookup, so renderers that don't normalise get the same result.

## Nerd Fonts patch (phase 3)

The official `font-patcher` (v3.5.1, the latest release, pinned and sha256-checked by
`tools/get_patcher.sh`) runs `--complete` (the default "Nerd Font" variant, like the
old release) on a scratch copy of each built style. From its output
`monaco_liga/nerd.py` **transplants** only:

* glyphs at code points our font lacks: 11,027 icons, Powerline, Braille, the
  147 box / block glyphs Monaco doesn't have, every one one cell wide;
* the line metrics it computes for a gap-free cell: hhea = typo = win = 2133 / −598,
  lineGap 0, USE_TYPO_METRICS. The line height (2731) is the system font's; the 171
  units of lineGap are folded into ascent / descent so box drawing reaches both edges;
* (`[nerd] box = "nerd"`, default) its full-line versions of the 13 box / block glyphs
  Monaco does have, `─│┌┐└┘├┤┬┴┼█▒`. Monaco draws them short (−197..1547) and `▒`
  1024 wide, so mixing them with the patcher's 147 breaks every vertical line
  (`out/release/assets/boxdrawing-compare.png`). `--box native` keeps them.

Everything else (all original outlines and their hinting, the ligatures, GSUB, names)
comes from our own build, byte for byte. FontForge never re-generates the base font,
which also sidesteps the patcher's warning about FontForge 20251009 (the current
Homebrew version) producing broken fonts.

Names are kept identical to the previous release, so existing terminal / editor
settings (iTerm2 stores the PostScript name) keep working:

| | family | PostScript | files |
|---|---|---|---|
| plain | `Liga Monaco` | `LigaMonaco`, `LigaMonaco-Bold` … | `fonts-liga/LigaMonaco{,-Bold,-Italic,-BoldItalic}.ttf` |
| Nerd | `LigaMonaco Nerd Font` | `LigaMonacoNF`, `LigaMonacoNF-Bold` … | `fonts-liga-nerd/LigaMonacoNerdFont-*.ttf` |

Both families: `isFixedPitch` 1, PANOSE monospaced, RIBBI style linking, Windows
cmap (the system font has none). The system font maps two 1024-wide glyphs (`▒`,
the empty Apple tag U+F87F); fontconfig therefore calls it proportional and kitty /
Alacritty hide it. Both get a one-cell advance, outlines untouched, so fontconfig
reports `spacing=100`. The plain family keeps the system's vertical metrics.
