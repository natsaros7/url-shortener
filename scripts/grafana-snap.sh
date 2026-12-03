#!/usr/bin/env bash
# Usage: grafana-snap.sh <from-ms> <to-ms> <testid> <out-dir>
# Screenshots the overview and k6 dashboards (kiosk, 1920 px wide) for a time range and testid.
set -euo pipefail
FROM=${1:?from-ms} TO=${2:?to-ms} TESTID=${3:?testid} OUT=${4:?out-dir}
GRAFANA=${GRAFANA:-http://localhost:3000}
MIN_BYTES=${MIN_BYTES:-100000}
PLAYWRIGHT=playwright@1.65.0 # Chromium build 1254 is in the local cache
mkdir -p "$OUT"
snap() { # <uid> <height>
  npx -y "$PLAYWRIGHT" screenshot --viewport-size="1920,$2" --wait-for-timeout=12000 \
    "$GRAFANA/d/$1?orgId=1&from=$FROM&to=$TO&var-testid=$TESTID&var-quantile_stat=p95&kiosk" "$OUT/$TESTID-$1.png" >/dev/null
  # a login page or empty panels give a small PNG (real dashboards are 200 KB and more)
  size=$(wc -c < "$OUT/$TESTID-$1.png")
  (( size >= MIN_BYTES )) || { echo "snapshot $OUT/$TESTID-$1.png is only $size bytes (login page or empty panels?)" >&2; rm -f "$OUT/$TESTID-$1.png"; exit 1; }
}
snap url-shortener-overview 2150
snap k6 2100
