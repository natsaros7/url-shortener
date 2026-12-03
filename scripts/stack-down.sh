#!/usr/bin/env bash
# Stops whichever stack runs under the fixed project name. Volumes are kept.
set -euo pipefail
docker compose -p url-shortener down --remove-orphans
