#!/usr/bin/env bash
# Tag the version currently in custom_components/aws_s3/manifest.json.
#
# HACS offers a version picker when a repository has releases and falls back to
# the default branch when it has none. Releases are the better experience: the
# installed version is visible and an update is an explicit step instead of a
# silent file swap.
#
#   scripts/release.sh [--dry-run]
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"

dry_run=false
[ "${1:-}" = "--dry-run" ] && dry_run=true

if [ -n "$(git status --porcelain)" ]; then
  echo "error: working tree is not clean, commit first" >&2
  exit 1
fi

version=$(python3 -c '
import glob, json, sys
paths = glob.glob("custom_components/*/manifest.json")
if len(paths) != 1:
    sys.exit(f"expected one integration, found {paths}")
print(json.load(open(paths[0]))["version"])
')
tag="v$version"

if git rev-parse "$tag" >/dev/null 2>&1; then
  echo "error: tag $tag already exists" >&2
  exit 1
fi

echo "tagging $tag"
if [ "$dry_run" = true ]; then
  exit 0
fi

git tag -a "$tag" -m "aws_s3 $version"
git push origin main
git push origin "$tag"
gh release create "$tag" --title "$version" --generate-notes
