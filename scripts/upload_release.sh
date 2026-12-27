#!/usr/bin/env bash
# Package rendered frames and publish them as a release asset in the private output repo.
# The release title ends with READY so the reader knows the batch is complete and can be pulled and deleted.
set -euo pipefail

SRC="${1:?frames directory}"
TAG="${2:?release tag, e.g. batch-<run>-job-1}"
LABEL="${3:?short label}"

: "${OUT_REPO_TOKEN:?OUT_REPO_TOKEN is not set}"
: "${OUT_REPO:?OUT_REPO is not set}"

export GH_TOKEN="$OUT_REPO_TOKEN"

TARBALL="/tmp/${TAG}.tar.gz"
tar -czf "$TARBALL" -C "$(dirname "$SRC")" "$(basename "$SRC")"
echo "package bytes: $(stat -c%s "$TARBALL")"

gh release delete "$TAG" --repo "$OUT_REPO" --yes --cleanup-tag >/dev/null 2>&1 || true
gh release create "$TAG" "$TARBALL" \
  --repo "$OUT_REPO" \
  --title "$LABEL READY" \
  --notes "ready $(date -u +%FT%TZ)" \
  --latest=false >/dev/null
echo "published $TAG to $OUT_REPO"
