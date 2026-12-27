#!/usr/bin/env bash
# Install a pinned Blender release into $HOME/blender-<version>, reusing a cached tarball.
set -euo pipefail

VERSION="${1:?blender version, e.g. 4.2.3}"
SERIES="${VERSION%.*}"
TARBALL="$HOME/blender-${VERSION}-linux-x64.tar.xz"
DIR="$HOME/blender-${VERSION}-linux-x64"
URL="https://download.blender.org/release/Blender${SERIES}/blender-${VERSION}-linux-x64.tar.xz"

if [ ! -x "$DIR/blender" ]; then
  [ -f "$TARBALL" ] || curl -fsSL --retry 3 "$URL" -o "$TARBALL"
  tar -xJf "$TARBALL" -C "$HOME"
fi

echo "$DIR" >> "$GITHUB_PATH"
"$DIR/blender" --version | head -3
