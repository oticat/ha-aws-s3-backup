#!/usr/bin/env bash
# Regenerate custom_components/aws_s3 from home-assistant/core plus patches/.
#
#   scripts/sync.sh                                   core dev in a temporary sparse clone
#   scripts/sync.sh --core ~/git/home-assistant-core   an existing checkout that has the patch
#   scripts/sync.sh --check                            verify the checked-in tree is up to date
#   scripts/sync.sh --version 1.2.0                    pin the manifest version
#
# Never edit custom_components/aws_s3 by hand: this script is what writes it.
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
core=""
args=()

while [ $# -gt 0 ]; do
  case "$1" in
    --core)
      core="$2"
      shift 2
      ;;
    --core=*)
      core="${1#*=}"
      shift
      ;;
    *)
      args+=("$1")
      shift
      ;;
  esac
done

python=${PYTHON:-python3}

if [ -z "$core" ]; then
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  echo "cloning home-assistant/core (sparse)..."
  git clone --depth=1 --filter=blob:none --sparse \
    https://github.com/home-assistant/core.git "$tmp/core" >/dev/null 2>&1
  git -C "$tmp/core" sparse-checkout set --no-cone \
    /homeassistant/components/aws_s3 /homeassistant/strings.json
  for patch in "$root"/patches/*.patch; do
    echo "applying $(basename "$patch")"
    git -C "$tmp/core" apply --3way "$patch"
  done
  core="$tmp/core"
fi

# Guard: regenerating from a checkout without the patch would silently drop the
# one feature this repository exists for.
if ! grep -q CONF_USE_DEFAULT_CREDENTIALS \
  "$core/homeassistant/components/aws_s3/const.py" 2>/dev/null; then
  echo "error: $core does not have patches/ applied" >&2
  echo "       (const.py has no CONF_USE_DEFAULT_CREDENTIALS)" >&2
  exit 1
fi

"$python" "$root/scripts/sync.py" --core "$core" ${args[@]+"${args[@]}"}
