#!/usr/bin/env bash
# macOS only (BSD date, colima). Usage: [COLIMA_PROFILE=default] [K6_SCALE=0.1] [K6_CPUS=2] [TARGET_RPS=n] [NOTE=text]
#   scripts/load.sh load|stress|breakpoint|spike|soak
# Runs k6 against the stack that is already up (does not start or stop it), takes Grafana screenshots
# and appends one entry to docs/load/README.md. Needs COMPOSE_PROFILES=observability up for evidence.
# COLIMA_PROFILE names the VM the stack runs on: the idle sampler and the Colima line read that VM, so DOCKER_HOST must be its socket.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
TEST=${1:?usage: load.sh load|stress|breakpoint|spike|soak}
case $TEST in load|stress|breakpoint|spike|soak) ;; *) echo "unknown test $TEST" >&2; exit 2 ;; esac
K6_IMAGE=${K6_IMAGE:-grafana/k6:2.4.0}
K6_CPUS=${K6_CPUS:-2}
# --cpus 0 would mean no limit, so a k6 limit must be above zero.
[[ $K6_CPUS =~ ^([1-9][0-9]*(\.[0-9]+)?|0\.[0-9]*[1-9][0-9]*)$ ]] || { echo "K6_CPUS must be a number above 0, got: $K6_CPUS" >&2; exit 2; }
COLIMA_PROFILE=${COLIMA_PROFILE:-default}
[[ $COLIMA_PROFILE =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || { echo "COLIMA_PROFILE is not a profile name: $COLIMA_PROFILE" >&2; exit 2; }
# The docker calls follow DOCKER_HOST, the sampler follows the profile: they must name one VM, or the verdict reads the wrong one.
SOCK="unix://$HOME/.colima/$COLIMA_PROFILE/docker.sock"
[[ ${DOCKER_HOST:-} == "$SOCK" ]] || {
  echo "DOCKER_HOST (${DOCKER_HOST:-unset}) is not the $COLIMA_PROFILE VM's socket: export DOCKER_HOST=$SOCK, or set COLIMA_PROFILE" >&2; exit 2; }
K6_THROTTLE_MAX=${K6_THROTTLE_MAX:-0.05}  # share of k6's CFS periods throttled before the knee above which the run is INVALID
[[ $K6_THROTTLE_MAX =~ ^(0(\.[0-9]+)?|1(\.0+)?)$ ]] || { echo "K6_THROTTLE_MAX must be a share from 0 to 1, got: $K6_THROTTLE_MAX" >&2; exit 2; }
PROM=${PROM:-http://localhost:9090}
GRAFANA=${GRAFANA:-http://localhost:3000}
JOURNAL=${JOURNAL:-$ROOT/docs/load/README.md}
RESULTS=$ROOT/load/results
STAMP=$(date -u +%Y%m%d-%H%M%S)
TESTID=$TEST-$STAMP
NOTE=${NOTE:-}
mkdir -p "$RESULTS" "$ROOT/docs/load/img"

docker compose -p url-shortener ps -q edge | grep -q . || { echo "stack is not up: run scripts/stack-up.sh local first" >&2; exit 1; }
# The train the running stack came from (m6): stack-up.sh starts releases/<train>/compose.yml, or the template for `local`.
FILES=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.config_files"}}' url-shortener-edge-1 2>/dev/null || true)
if [[ $FILES =~ (^|[/,])releases/([^/,]+)/compose\.yml ]]; then TRAIN=${BASH_REMATCH[2]}
elif [[ $FILES =~ (^|[/,])releases/compose\.template\.yml ]]; then TRAIN=local
else TRAIN=UNKNOWN; fi
OBS=0; curl -sf --max-time 3 "$PROM/-/ready" >/dev/null && OBS=1
[[ $OBS == 1 ]] || echo "WARN: Prometheus not reachable, run has no metrics or screenshots" >&2

# --- VM idle sampler (validity rule: idle must stay >= 15%) ---
IDLE=$(mktemp)
( while :; do
    i=$(colima ssh -p "$COLIMA_PROFILE" -- top -bn2 -d1 2>/dev/null | grep '^%Cpu' | tail -1 | sed -E 's/.* ([0-9.]+) id.*/\1/') || true
    [[ -n ${i:-} ]] && echo "$(date +%s) $i" >> "$IDLE"
    sleep 3
  done ) & SAMPLER=$!
trap 'kill $SAMPLER 2>/dev/null || true; rm -f "$IDLE"' EXIT

PROM_ARGS=(); PROM_ENV=()
if [[ $OBS == 1 ]]; then
  PROM_ARGS=(-o experimental-prometheus-rw)
  PROM_ENV=(-e K6_PROMETHEUS_RW_SERVER_URL=http://prometheus:9090/api/v1/write -e K6_PROMETHEUS_RW_TREND_STATS='p(50),p(95),p(99)')
fi

RC0=$(docker inspect -f '{{.RestartCount}}' url-shortener-link-service-1 2>/dev/null || echo n/a)
START=$(date +%s)
echo "== $TESTID (k6 $K6_IMAGE, $K6_CPUS cpu, 2 GiB)"
K6_RC=0
docker run --rm --name "k6-$TESTID" --cpus "$K6_CPUS" --memory 2g -e GOMEMLIMIT=1500MiB --network url-shortener_default \
  -v "$ROOT/load:/load:ro" -v "$RESULTS:/results" \
  -e BASE_URL=http://edge:80 -e TEST="$TEST" -e K6_SCALE="${K6_SCALE:-1}" -e TARGET_RPS="${TARGET_RPS:-500}" \
  "${PROM_ENV[@]}" "$K6_IMAGE" run --quiet "${PROM_ARGS[@]}" --tag "testid=$TESTID" \
  --summary-export "/results/$TESTID.json" /load/redirect.js || K6_RC=$?
# 125 is docker run itself failing (bad flag, more CPUs than the VM): k6 never ran, so no journal entry.
(( K6_RC == 125 )) && { echo "docker run failed before k6 started (exit 125); nothing journaled" >&2; exit 1; }
END=$(date +%s)
RC1=$(docker inspect -f '{{.RestartCount}}' url-shortener-link-service-1 2>/dev/null || echo n/a)
OOM=$(docker inspect -f '{{.State.OOMKilled}}' url-shortener-link-service-1 2>/dev/null || echo n/a)
RESTARTS=n/a; [[ $RC0 =~ ^[0-9]+$ && $RC1 =~ ^[0-9]+$ ]] && RESTARTS=$((RC1-RC0))
sleep 20 # last scrapes and remote-write batch land in Prometheus
kill $SAMPLER 2>/dev/null || true

# --- helpers ---
q() { # instant query at time $2 (default END); prints first value or n/a
  curl -sG "$PROM/api/v1/query" --data-urlencode "query=$1" --data-urlencode "time=${2:-$END}" \
    | jq -r '.data.result[0].value[1] // "n/a"'; }
qs() { # instant query, "label=value" per series
  curl -sG "$PROM/api/v1/query" --data-urlencode "query=$1" --data-urlencode "time=$T" \
    | jq -r --arg l "$2" '[.data.result[] | "\(.metric[$l])=\(.value[1] | tonumber * 100 | round / 100)"] | join(", ")'; }
qr() { # range series as "ts value" lines
  curl -sG "$PROM/api/v1/query_range" --data-urlencode "query=$1" --data-urlencode "start=$START" \
    --data-urlencode "end=$((END+20))" --data-urlencode step=5 | jq -r '.data.result[0].values[]? | "\(.[0]|floor) \(.[1])"'; }
num() { awk -v x="${1:-n/a}" 'BEGIN{ if (x ~ /^-?[0-9.eE+-]+$/) printf "%.2f", x; else print "n/a" }'; }

# memory: last_over_time, not a bare selector: a container's series stays visible for 5 min after its restart or removal
KNEE=none; T=$END; KNEE_NOTE='first time each series reaches the level, 5 s resolution'
if [[ $OBS == 1 ]]; then
  # knee = first moment (20 s after start) where the k6 p95 passes 50 ms or 100 requests have failed (a container
  # killed under load shows as 502s before the cumulative p95 moves); else the moment of the highest achieved rate
  KNEE=$({ qr "max(k6_http_req_duration_p95{testid=\"$TESTID\"})" | awk '$2>0.05 {print $1}'
           qr "sum(k6_http_reqs_total{testid=\"$TESTID\",expected_response=\"false\"})" | awk '$2>=100 {print $1}'
         } | awk -v s=$((START+20)) '$1>=s' | sort -n | head -1)
  KNEE=${KNEE:-none}
  if [[ $KNEE != none ]]; then T=$KNEE; [[ $RESTARTS =~ ^[1-9] ]] && T=$((KNEE-10)) # after a container restart the knee instant shows the new, idle container
  else T=$(qr "sum(rate(k6_http_reqs_total{testid=\"$TESTID\"}[30s]))" | sort -k2 -g | tail -1 | cut -d' ' -f1); T=${T:-$END}; fi
fi

# drops in the sample step of the knee itself are a symptom (k6 waits on a dying service), so validity looks one step earlier
[[ $KNEE == none ]] && VAL_END=$END || VAL_END=$((KNEE-5))

# --- validity ---
DROPPED_PRE=n/a; [[ $OBS == 1 ]] && DROPPED_PRE=$(q "max(k6_dropped_iterations_total{testid=\"$TESTID\"})" "$VAL_END")
MIN_IDLE=$(awk -v s="$START" -v e="$VAL_END" '$1>=s && $1<=e {if (m==""||$2<m) m=$2} END{print (m==""?"n/a":m)}' "$IDLE")
REASONS=(); UNVERIFIED=()
[[ $OBS == 1 ]] || UNVERIFIED+=("Prometheus was not reachable")
if [[ $DROPPED_PRE == n/a ]]; then
  # k6 only writes the series once something was dropped: absent is 0 when the run's other k6 series are there, else remote-write failed
  [[ $OBS == 1 && $(q "count(k6_http_reqs_total{testid=\"$TESTID\"})" "$VAL_END") == n/a ]] && UNVERIFIED+=("no k6 series for this testid in Prometheus (remote-write failed?)")
  DROPPED_PRE=0
fi
[[ $MIN_IDLE == n/a ]] && UNVERIFIED+=("no Colima VM idle samples (colima ssh -p $COLIMA_PROFILE top failed)")
# k6 starved of CPU under-drives the target (T9 #10): the share of its CFS periods throttled up to the knee, from the
# cumulative counters at VAL_END. A failed query must not end the run before its entry is written: it reads as n/a.
THR=n/a; THR_WHY="no cAdvisor CFS series for k6-$TESTID"
if [[ $OBS == 1 ]]; then
  thr=$(q "max(container_cpu_cfs_throttled_periods_total{name=\"k6-$TESTID\"})" "$VAL_END") || thr=n/a
  per=$(q "max(container_cpu_cfs_periods_total{name=\"k6-$TESTID\"})" "$VAL_END") || per=n/a
  THR=$(awk -v t="$thr" -v p="$per" 'BEGIN{ if (t ~ /^[0-9.eE+-]+$/ && p ~ /^[0-9.eE+-]+$/ && p > 0) printf "%.4f", t/p; else print "n/a" }')
else THR_WHY="Prometheus was not reachable"; fi
[[ $OBS == 1 && $THR == n/a ]] && UNVERIFIED+=("no k6 CPU throttling series in Prometheus")
[[ $TRAIN == UNKNOWN ]] && UNVERIFIED+=("the stack's train is unknown (not started from releases/)")
[[ $THR != n/a ]] && awk -v s="$THR" -v m="$K6_THROTTLE_MAX" 'BEGIN{exit !(s>m)}' \
  && REASONS+=("k6 was CPU-throttled in $(awk -v s="$THR" 'BEGIN{printf "%.2f", s*100}')% of its periods before the knee (> $K6_THROTTLE_MAX)")
awk -v d="$DROPPED_PRE" 'BEGIN{exit !(d>0)}' && REASONS+=("k6 dropped $(num "$DROPPED_PRE") iterations before the knee")
[[ $MIN_IDLE != n/a ]] && awk -v i="$MIN_IDLE" 'BEGIN{exit !(i<15)}' && REASONS+=("Colima VM idle fell to ${MIN_IDLE}% (< 15%) before the knee")
S=$RESULTS/$TESTID.json
sj() { jq -r "$1" "$S" 2>/dev/null || echo n/a; }
DROP=$(sj '.metrics.dropped_iterations.count // 0')
[[ $KNEE == none && $DROP =~ ^[1-9] ]] && REASONS+=("k6 summary reports $DROP dropped iterations and no knee was found")
[[ $K6_RC == 137 ]] && REASONS+=("k6 was OOM-killed")
[[ $K6_RC != 0 && $K6_RC != 99 && $K6_RC != 137 ]] && REASONS+=("k6 exit code $K6_RC")
if (( ${#REASONS[@]} )); then VERDICT="INVALID: $(IFS=';'; echo "${REASONS[*]}")"
elif (( ${#UNVERIFIED[@]} )); then VERDICT="UNVERIFIED: $(IFS=';'; echo "${UNVERIFIED[*]}")"
else VERDICT="valid"; fi

# --- screenshots (a failure must not lose the journal entry) ---
SNAP_NOTE=""
if [[ $OBS == 1 ]]; then
  "$ROOT/scripts/grafana-snap.sh" $(( (START-30)*1000 )) $(( (END+30)*1000 )) "$TESTID" "$ROOT/docs/load/img" \
    || { SNAP_NOTE="screenshots failed"; echo "WARN: $SNAP_NOTE" >&2; }
fi

# --- journal entry ---
first() { # <label> <expr> <threshold>: when the series first reaches the threshold, and the achieved rate then
  local t; t=$(qr "$2" | awk -v s=$((START+20)) -v th="$3" '$1>=s && $2>=th {print $1; exit}')
  if [[ -z $t ]]; then echo "$1: not reached"; else
    echo "$1: $(date -u -r "$t" '+%H:%M:%S') UTC at about $(num "$(q "sum(rate(k6_http_reqs_total{testid=\"$TESTID\"}[30s]))" "$t")") req/s"; fi; }
step_lines() { # stress only: redirect latency per step, max of the 5 s k6 flushes inside the step (k6_http_req_duration_*{step})
  [[ $TEST == stress ]] || return 0
  local st m v line
  for st in 200 500 1000 2000 4000 8000; do
    line="    - step $st req/s, redirect (302):"
    for m in p50 p95 p99; do
      v=$(q "max(max_over_time(k6_http_req_duration_$m{testid=\"$TESTID\",step=\"$st\",name=\"redirect\",expected_response=\"true\"}[$((END-START+30))s]))" "$((END+20))")
      line+=" $m $(awk -v x="$v" 'BEGIN{ if (x ~ /^[0-9.eE+-]+$/) printf "%.2f ms", x*1000; else print "n/a" }'),"
    done
    v=$(q "sum(max_over_time(k6_http_reqs_total{testid=\"$TESTID\",step=\"$st\",expected_response=\"false\"}[$((END-START+30))s]))" "$((END+20))")
    [[ $v == n/a ]] && v=0 # the failed series only exists once a request failed
    echo "$line failed requests $(num "$v")"
  done; }
peak() { q "max_over_time(($1)[$((T-START))s:5s])" "$T"; }
peaks() {
  local c; c=$(for n in link-service postgres edge; do printf '%s CPU %s, ' "$n" "$(num "$(peak "sum(rate(container_cpu_usage_seconds_total{name=\"url-shortener-$n-1\"}[30s]))")")"; done)
  printf '%s' "${c}link-service memory $(awk -v x="$(peak 'max(last_over_time(container_memory_working_set_bytes{name="url-shortener-link-service-1"}[15s]))')" 'BEGIN{ if (x ~ /^[0-9.eE+-]+$/) printf "%.0f MiB", x/1048576; else print "n/a" }'), Hikari pending $(num "$(peak 'hikaricp_connections_pending{application="link-service"}')"), Hikari active $(num "$(peak 'hikaricp_connections_active{application="link-service"}')") / 10, Tomcat busy $(num "$(peak 'tomcat_threads_busy_threads{application="link-service"}')") / 200"
}
ACH=$(sj '.metrics.http_reqs.rate'); P50=$(sj '.metrics.http_req_duration.med'); P95=$(sj '.metrics.http_req_duration["p(95)"]')
P99=$(sj '.metrics.http_req_duration["p(99)"]'); ERR=$(sj '.metrics.http_req_failed.value // .metrics.http_req_failed.rate')
LIMITS=$(for c in postgres link-service edge; do
  docker inspect "url-shortener-$c-1" --format '{{.Name}} cpus={{.HostConfig.NanoCpus}} mem={{.HostConfig.Memory}}' 2>/dev/null \
    | awk '{split($2,a,"=");split($3,b,"="); printf "%s %s cpu / %d MiB; ", substr($1,2), a[2]/1e9, b[2]/1048576}'; done)
IMAGES=$(docker compose -p url-shortener ps --format '{{.Service}}={{.Image}}' | grep -E '^(postgres|link-service|edge)=' | tr '\n' ' ')
COLIMA=$(colima list 2>/dev/null | awk -v p="$COLIMA_PROFILE" '$1==p {print p": "$4" CPU, "$5" RAM, "$3}' || true)
COLIMA=${COLIMA:-"$COLIMA_PROFILE: n/a (not in colima list)"}
{
cat <<EOF

## $TESTID

- **Date (UTC):** $(date -u -r "$START" '+%Y-%m-%d %H:%M:%S') to $(date -u -r "$END" '+%H:%M:%S'); train: $TRAIN @ $(git -C "$ROOT" rev-parse --short HEAD)$([[ -n $(git -C "$ROOT" status --porcelain -- . ':!docs/load') ]] && echo -dirty)${EDGE_CONF:+ (EDGE_CONF=${EDGE_CONF#"$ROOT"/})}; test: \`$TEST\`${K6_SCALE:+ (K6_SCALE=$K6_SCALE)}
- **Verdict:** $VERDICT
- **Limits:** ${LIMITS}k6 $K6_CPUS cpu / 2 GiB; Colima $COLIMA; images: $IMAGES
- **k6 summary:** achieved $(num "$ACH") req/s (whole run), p50 $(num "$P50") ms, p95 $(num "$P95") ms, p99 $(num "$P99") ms, errors $(awk -v e="$ERR" 'BEGIN{printf "%.2f", e*100}')%, dropped iterations $DROP, k6 exit code $K6_RC
- **Min Colima VM idle before the knee:** ${MIN_IDLE}%; **dropped before the knee:** $(num "$DROPPED_PRE")
- **k6 CPU throttling before the knee** (\`container_cpu_cfs_throttled_periods_total / container_cpu_cfs_periods_total\`, INVALID above $K6_THROTTLE_MAX): $([[ $THR == n/a ]] && echo "n/a ($THR_WHY)" || awk -v s="$THR" 'BEGIN{printf "%.2f%%", s*100}')
EOF
[[ -n $NOTE ]] && echo "- **Note:** $NOTE"
[[ -n $SNAP_NOTE ]] && echo "- **Note:** $SNAP_NOTE (check the Grafana link, the run data is in Prometheus)"
if [[ $OBS == 1 ]]; then
cat <<EOF
- **Evidence at $([[ $KNEE == none ]] && echo "peak rate (no knee: p95 stayed under 50 ms)" || echo "the knee (first k6 p95 > 50 ms or 100 failed requests; evaluated 10 s earlier if the container restarted)") (t = $(date -u -r "$T" '+%H:%M:%S') UTC, 30 s rates):**
  - achieved \`sum(rate(k6_http_reqs_total{testid=...}[30s]))\`: $(num "$(q "sum(rate(k6_http_reqs_total{testid=\"$TESTID\"}[30s]))" "$T")") req/s; target \`max(k6_target_rps)\`: $(num "$(q "max(k6_target_rps{testid=\"$TESTID\"})" "$T")")
  - k6 p95 \`max(k6_http_req_duration_p95)\`: $(awk -v x="$(q "max(k6_http_req_duration_p95{testid=\"$TESTID\"})" "$T")" 'BEGIN{ if (x ~ /^[0-9.eE+-]+$/) printf "%.1f", x*1000; else print "n/a" }') ms; link-service p95 \`histogram_quantile(0.95, ... http_server_requests_seconds_bucket)\`: $(awk -v x="$(q 'histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{application="link-service",uri!~"/actuator.*"}[30s])))' "$T")" 'BEGIN{ if (x ~ /^[0-9.eE+-]+$/) printf "%.1f", x*1000; else print "n/a" }') ms
  - CPU cores \`rate(container_cpu_usage_seconds_total[30s])\`: $(qs 'sum by (name) (rate(container_cpu_usage_seconds_total{name=~"url-shortener-(postgres|link-service|edge)-1"}[30s]))' name)
  - \`hikaricp_connections_pending\`: $(num "$(q 'hikaricp_connections_pending{application="link-service"}' "$T")") (active $(num "$(q 'hikaricp_connections_active{application="link-service"}' "$T")") / 10); \`tomcat_threads_busy_threads\`: $(num "$(q 'tomcat_threads_busy_threads{application="link-service"}' "$T")") / 200
  - **peaks from start to $([[ $KNEE == none ]] && echo peak-rate moment || echo knee)** (\`max_over_time(...[$((T-START))s:5s])\`): $(peaks)
  - **first reached** (\`$KNEE_NOTE\`):
$(for spec in 'link-service CPU >= 1.8 of 2 cores|sum(rate(container_cpu_usage_seconds_total{name="url-shortener-link-service-1"}[30s]))|1.8' 'postgres CPU >= 0.9 of 1 core|sum(rate(container_cpu_usage_seconds_total{name="url-shortener-postgres-1"}[30s]))|0.9' 'edge CPU >= 0.9 of 1 core|sum(rate(container_cpu_usage_seconds_total{name="url-shortener-edge-1"}[30s]))|0.9' 'Hikari pending >= 5|hikaricp_connections_pending{application="link-service"}|5' 'Tomcat busy threads >= 180 of 200|tomcat_threads_busy_threads{application="link-service"}|180' 'link-service memory >= 480 MiB of 512|max(last_over_time(container_memory_working_set_bytes{name="url-shortener-link-service-1"}[15s]))|503316480' 'k6 dropped iterations > 0|max(k6_dropped_iterations_total{testid="'"$TESTID"'"})|1'; do IFS='|' read -r l e th <<<"$spec"; echo "    - $(first "$l" "$e" "$th")"; done)
  - Postgres TPS \`rate(pg_stat_database_xact_commit{datname="links"}[30s])\`: $(num "$(q 'sum(rate(pg_stat_database_xact_commit{datname="links"}[30s]))' "$T")"); link-service memory \`container_memory_working_set_bytes\`: $(awk -v x="$(q 'max(last_over_time(container_memory_working_set_bytes{name="url-shortener-link-service-1"}[15s]))' "$T")" 'BEGIN{ if (x ~ /^[0-9.eE+-]+$/) printf "%.0f MiB", x/1048576; else print "n/a" }')
  - k6 \`dropped_iterations\` total at the knee/end: $(num "$DROPPED_PRE") / $(num "$(q "max(k6_dropped_iterations_total{testid=\"$TESTID\"})" "$END")"); link-service container (\`docker inspect\`): RestartCount +$RESTARTS during the run, OOMKilled=$OOM (state of the last start)
$([[ $TEST == stress ]] && echo "  - **per step** (max of the 5 s k6 flushes in the step; p95/p99 trend gauges):" && step_lines)
  - edge log lines \`Address not available\` (source-port exhaustion): $(docker logs url-shortener-edge-1 --since "$START" 2>&1 | grep -c 'Address not available' || true)
$([[ -z $SNAP_NOTE ]] && echo "- **Screenshots:** [overview](img/$TESTID-url-shortener-overview.png), [k6](img/$TESTID-k6.png)")
- **Grafana:** \`$GRAFANA/d/url-shortener-overview?orgId=1&from=$(( (START-30)*1000 ))&to=$(( (END+30)*1000 ))\` (k6 dashboard: \`/d/k6\` with \`var-testid=$TESTID\`)
EOF
fi
} >> "$JOURNAL"
echo "journal entry appended: $TESTID ($VERDICT)"
echo "Grafana: $GRAFANA/d/url-shortener-overview?orgId=1&from=$(( (START-30)*1000 ))&to=$(( (END+30)*1000 ))"
