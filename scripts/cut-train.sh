#!/usr/bin/env bash
# Usage: cut-train.sh  -> creates releases/<YYYY.MM.N>/ and prints its path. Runs from any cwd.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
month=$(date -u +%Y.%m)
version=$(jq -er '."services/link-service"' "$ROOT/.release-please-manifest.json")
n=$(( $(find "$ROOT/releases" -maxdepth 1 -type d -name "$month.*" | wc -l) + 1 ))
dir="$ROOT/releases/$month.$n"
mkdir "$dir"
cp "$ROOT/releases/compose.template.yml" "$dir/compose.yml"
cp "$ROOT/edge/nginx.conf" "$dir/nginx.conf"
printf 'LINK_SERVICE=%s\nSTAGE=\nCOMPOSE_PROFILES=\nEDGE_CONF=./nginx.conf\n' "$version" > "$dir/train.env"
echo "$dir"
