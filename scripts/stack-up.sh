#!/usr/bin/env bash
# Usage: stack-up.sh <train-dir|local>
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
case ${1:?usage: stack-up.sh <train-dir|local>} in
  local)
    docker build -f "$ROOT/services/link-service/Dockerfile" \
      -t ghcr.io/natsaros7/url-shortener-link-service:local "$ROOT"
    LINK_SERVICE=local docker compose -p url-shortener -f "$ROOT/releases/compose.template.yml" up -d --wait ;;
  *)
    dir=$(cd "$1" && pwd)
    docker compose -p url-shortener --env-file "$dir/train.env" -f "$dir/compose.yml" up -d --wait ;;
esac
