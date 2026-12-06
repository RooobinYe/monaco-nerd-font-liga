# Monaco-nerd-font-liga
Monaco with redrawn programming ligatures, real Bold / Italic styles and Nerd Fonts icons. Originally a fork of the [Monaco Nerd Font](https://github.com/thep0y/monaco-nerd-font).

## Description
Version 1.0 is a ground-up rebuild. The base is the **macOS system Monaco** (`/System/Library/Fonts/Monaco.ttf`, all 1,624 characters). Every programming ligature is redrawn in Monaco's own geometry: stroke weight, bar heights, arrowheads and slash slope are measured from Monaco's own glyphs, with no outlines borrowed from Fira Code. The Nerd Fonts icons come from the latest patcher. Everything is built by a reproducible script in [`builder/`](builder/README.md).

## Changes in 1.0
- Rebuilt from the full system Monaco (1,624 characters, the original hinting kept). Regular single-character outlines are byte-identical to the system font.
- 139 ligatures, all redrawn: the 133 from earlier releases plus `&&` `~@` `www` (now drawn to fit) and `~=` `Fl` `Tl` (Fira Code 6.2 rules).
- Real Bold, Italic and Bold Italic, with ligatures drawn for each weight and slanted with the letters.
- Nerd Fonts v3.5.1 (`--complete`): 11,027 icons added. No original glyph changes except Monaco's 13 short box-drawing glyphs (`─│┌┐└┘├┤┬┴┼█▒`), which are replaced so box drawing is one consistent full-height set that tiles without gaps ([comparison](assets/boxdrawing-compare.png)).
- Correct monospace metadata: terminals on Linux (fontconfig) and Windows (cmap) now recognise the font as monospaced.
- Font names are unchanged, so existing terminal and editor settings keep working.

## Usage
```shell
# Option 1: Clone the repository
git clone https://github.com/RooobinYe/Monaco-Nerd-Font-Liga.git
```

```shell
# Option 2: For Arch Linux users
yay -Syu
yay -S ligamonaco-nerd-font-git
```

> [!NOTE]
> The AUR package `ligamonaco-nerd-font-git` has not been updated for 1.0 yet. It will be updated later; until then, Arch Linux users who want 1.0 can install the fonts from this repository directly (Option 1).

Download the appropriate font file and install it on your system. You can use it in any terminal or code editor that supports custom fonts.

The name of the font in the font selection menu is `Liga Monaco` and `LigaMonaco Nerd Font`.

## Screenshots

### In a terminal (LigaMonaco Nerd Font):
<div align="center">
  <figure>
    <img src="assets/terminal-dark.png#gh-dark-mode-only" alt="Terminal Dark Mode">
    <img src="assets/terminal-light.png#gh-light-mode-only" alt="Terminal Light Mode">
    <figcaption>Powerline, icons, box drawing and ligatures</figcaption>
  </figure>
</div>

### Font Styles (Bold & Italic):
<div align="center">
  <figure>
    <img src="assets/styles-dark.png#gh-dark-mode-only" alt="Font Styles Dark Mode">
    <img src="assets/styles-light.png#gh-light-mode-only" alt="Font Styles Light Mode">
    <figcaption>Font Style Examples</figcaption>
  </figure>
</div>

### All Available Ligatures:
<div align="center">
  <figure>
    <img src="assets/ligatures-dark.png#gh-dark-mode-only" alt="All Ligatures Dark Mode">
    <img src="assets/ligatures-light.png#gh-light-mode-only" alt="All Ligatures Light Mode">
    <figcaption>All Ligatures</figcaption>
  </figure>
</div>

The complete list of ligatures supported by this font can be found in the [test.md](assets/test.md) file.

## Building from source
On macOS, with Homebrew `fontforge`, `harfbuzz` and `fontconfig` installed, run `builder/tools/release.sh`. It builds every font from the system Monaco, applies the Nerd Fonts patch, runs all the checks and writes the result to `builder/out/release/`. Checksums of the shipped files are in [`SHA256SUMS`](SHA256SUMS). The base font, an unmodified copy of the system `Monaco.ttf` (version 22.0d2e1, macOS 27.0), is kept in [`fonts-origin/`](fonts-origin/README.md). See [`builder/README.md`](builder/README.md) for details.

## Related Projects and Acknowledgements
- [monaco-nerd-font ](https://github.com/thep0y/monaco-nerd-font)
- [Nerd Fonts](https://github.com/ryanoasis/nerd-fonts)
- [Ligaturizer](https://github.com/ToxicFrog/Ligaturizer) (used by earlier releases)
- [Fira Code](https://github.com/tonsky/FiraCode) (ligature trigger rules)
