# fonts-origin

`Monaco.ttf` is an unmodified copy of the macOS system font that release 1.0 is
built from. It is the build's only input font.

| | |
|---|---|
| Source | `/System/Library/Fonts/Monaco.ttf` |
| Taken from | macOS 27.0 (build 26A428) |
| Font version | 22.0d2e1 |
| Code points / glyphs | 1,624 / 1,678 |
| sha256 | `c6e990f6429fae28eb85321375dd335252f1122aa64c19fec553619a140724ef` |

The build (`builder/tools/release.sh`) reads the font from `/System/Library/Fonts/`
and warns when that file differs from this copy, because another macOS release may
ship a different Monaco.

Bold, Italic and Bold Italic have no source files: the build derives them from this
Regular font (see `builder/README.md`).

Earlier versions of this folder held a stripped-down Monaco 2.000 (222 code points,
four styles) inherited from the original fork. It was never used by the 1.0 build
and has been replaced.
