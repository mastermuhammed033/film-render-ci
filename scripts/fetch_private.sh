#!/usr/bin/env bash
# Pull private inputs at run time. The token stays in the environment and is never echoed.
#   fetch_private.sh file <url> <out>
#   fetch_private.sh repo <owner/repo> <dir>
set -euo pipefail

TOKEN="${PRIVATE_REPO_TOKEN:-}"
[ -n "$TOKEN" ] || { echo "PRIVATE_REPO_TOKEN is not set" >&2; exit 1; }

mode="${1:?mode: file|repo}"

case "$mode" in
  file)
    url="${2:?url}"; out="${3:?output path}"
    curl -fsSL --retry 3 -H "Authorization: Bearer $TOKEN" "$url" -o "$out"
    echo "fetched $(stat -c%s "$out") bytes"
    ;;
  repo)
    slug="${2:?owner/repo}"; dir="${3:?target directory}"
    git clone --depth 1 "https://x-access-token:${TOKEN}@github.com/${slug}.git" "$dir" >/dev/null 2>&1
    echo "cloned $slug ($(git -C "$dir" rev-list --count HEAD) commits)"
    ;;
  *)
    echo "unknown mode: $mode" >&2; exit 2 ;;
esac
