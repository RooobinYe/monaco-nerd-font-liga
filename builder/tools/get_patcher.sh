#!/bin/sh
# Fetch the Nerd Fonts font-patcher (pinned release) into vendor/font-patcher/.
# Usage: tools/get_patcher.sh [version]   (default: the pinned one below)
set -eu
VERSION="${1:-v3.5.1}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$HERE/vendor/font-patcher-$VERSION"
URL="https://github.com/ryanoasis/nerd-fonts/releases/download/$VERSION/FontPatcher.zip"
# sha256 of the official release asset, checked before unpacking
case "$VERSION" in
  v3.5.1) SHA=42bcb32145499a35732274c7fc48deb434ad0d2e0e118f98527c1479c6fa251a ;;
  *) SHA="" ;;
esac
if [ -f "$DEST/font-patcher" ]; then echo "$DEST"; exit 0; fi
mkdir -p "$DEST"
curl -fsSL -o "$DEST/FontPatcher.zip" "$URL"
GOT=$(shasum -a 256 "$DEST/FontPatcher.zip" | cut -d' ' -f1)
echo "$GOT  FontPatcher.zip" > "$DEST/FontPatcher.zip.sha256"
if [ -n "$SHA" ] && [ "$GOT" != "$SHA" ]; then
  echo "sha256 mismatch for $URL: $GOT (expected $SHA)" >&2; rm -rf "$DEST"; exit 1
fi
unzip -q "$DEST/FontPatcher.zip" -d "$DEST"
echo "$DEST"
