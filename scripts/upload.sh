#!/usr/bin/env bash
# Push rendered frames to a private rclone destination. Never falls back to a public artifact.
set -euo pipefail

SRC="${1:?source directory}"
DEST="${2:?destination, e.g. drive:renders/shot01}"
CONF_B64="${RCLONE_CONF_B64:-}"

[ -n "$CONF_B64" ] || { echo "RCLONE_CONF_B64 is not set; refusing to publish frames as a public artifact." >&2; exit 1; }

mkdir -p "$HOME/.config/rclone"
printf '%s' "$CONF_B64" | base64 -d > "$HOME/.config/rclone/rclone.conf"
chmod 600 "$HOME/.config/rclone/rclone.conf"

if ! command -v rclone >/dev/null 2>&1; then
  curl -fsSL https://downloads.rclone.org/rclone-current-linux-amd64.zip -o /tmp/rclone.zip
  unzip -q /tmp/rclone.zip -d /tmp/rclone
  install -m 0755 /tmp/rclone/rclone-*-linux-amd64/rclone /usr/local/bin/rclone
fi

rclone copy "$SRC" "$DEST" --transfers 8 --checkers 8 --retries 3 --stats-one-line --stats 15s >/dev/null
echo "uploaded $(rclone lsf "$DEST" | wc -l) files to destination"
