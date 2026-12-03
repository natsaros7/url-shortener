#!/usr/bin/env bash
# Checks the observability profile: Prometheus targets, Grafana health, provisioned dashboards.
set -euo pipefail
PROM=${PROM:-http://localhost:9090}
GRAFANA=${GRAFANA:-http://localhost:3000}

fail() { echo "FAIL: $*" >&2; exit 1; }

# the first scrape can land a few seconds after the containers report healthy
down=unknown
for _ in $(seq 1 12); do
  down=$(curl -sf --max-time 5 "$PROM/api/v1/targets?state=active" \
    | jq -r '[.data.activeTargets[] | select(.health != "up") | .scrapePool] | if length == 0 then "none" else join(",") end') || down=unreachable
  [[ $down == none ]] && break
  sleep 5
done
[[ $down == none ]] || fail "Prometheus targets not up: $down"

[[ $(curl -sf --max-time 5 "$GRAFANA/api/health" | jq -r .database) == ok ]] || fail "Grafana /api/health not ok"

uids=$(curl -sf --max-time 5 "$GRAFANA/api/search?type=dash-db" | jq -r '[.[].uid] | sort | join(",")')
[[ $uids == jvm,k6,postgres,url-shortener-overview ]] || fail "unexpected dashboards: $uids"
echo "obs-check OK"
