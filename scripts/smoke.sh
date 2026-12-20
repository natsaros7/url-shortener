#!/usr/bin/env bash
# Black-box checks through the edge. STAGE is reserved for later stages (v2+ add checks).
set -euo pipefail
BASE=${1:-http://localhost:8080}
STAGE=${STAGE:-v1}
TARGET=https://example.org/smoke
ALIAS="smoke-$(date +%s)-$RANDOM" # volume persists between runs, so the alias must be unique

fail() { echo "FAIL: $*" >&2; exit 1; }
status() { curl -s --max-time 10 -o /dev/null -w '%{http_code}' "$@"; }
post() { curl -s --max-time 10 -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -d "$1" "$BASE/api/links"; }

body=$(curl -sS --max-time 10 -w '\n%{http_code}' -H 'Content-Type: application/json' -d "{\"url\":\"$TARGET\"}" "$BASE/api/links")
[[ $(tail -n1 <<<"$body") == 201 ]] || fail "POST /api/links expected 201: $body"
code=$(grep -o '"code":"[^"]*"' <<<"$body" | cut -d'"' -f4 || true)
[[ -n $code ]] || fail "no code in response: $body"

headers=$(curl -sS --max-time 10 -i "$BASE/$code")
head -n1 <<<"$headers" | grep -q ' 302' || fail "GET /$code expected 302: $headers"
tr -d '\r' <<<"$headers" | grep -qix "location: $TARGET" || fail "wrong Location: $headers"

[[ $(status "$BASE/zzzzzzzz") == 404 ]] || fail "unknown code expected 404"

alias_body="{\"url\":\"$TARGET\",\"alias\":\"$ALIAS\"}"
[[ $(post "$alias_body") == 201 ]] || fail "first alias POST expected 201"
[[ $(post "$alias_body") == 409 ]] || fail "duplicate alias expected 409"

# "/;x/..." passes the edge's regex; only Spring's path handling keeps it off the actuator, so a Boot bump must not change that.
for path in /internal/x /actuator /actuator/health "/actuator;a=b/health" /actuator/prometheus "/;x/actuator/prometheus" "/;x/internal/x"; do
  [[ $(status "$BASE$path") == 404 ]] || fail "$path must not be routed (404)"
done
echo "smoke $STAGE OK"
