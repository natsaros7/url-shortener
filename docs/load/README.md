# Load journal

Append-only record of every load run, newest last. Written by `scripts/load.sh`; screenshots are in `img/`
(Grafana kiosk, 1920 px wide). Each run has a testid `<test>-<UTC timestamp>`, the tag on all its k6 metrics.
Screenshot time axes show the capturing machine's local time (UTC+2 for the 2026-12-03 runs); entry times are UTC.

## How to reproduce

```bash
COMPOSE_PROFILES=observability scripts/stack-up.sh local   # stack + Prometheus + Grafana
scripts/load.sh breakpoint                                 # or load | stress | spike | soak
K6_SCALE=0.1 scripts/load.sh stress                        # shorter run for a harness check
K6_CPUS=4 scripts/load.sh breakpoint                       # more CPUs for k6 (the v1 milestone runs: 4, in a 10 CPU VM)
```

`load.sh` needs the stack up and does not start or stop it. `COLIMA_PROFILE` (default `default`) names the VM the stack runs on; `DOCKER_HOST` must be that VM's socket (`unix://$HOME/.colima/<profile>/docker.sock`), or the script exits 2. Restart the stack between full runs
(`scripts/stack-down.sh` keeps volumes, so Prometheus data survives).
k6 (pinned image, `--cpus ${K6_CPUS:-2} --memory 2g`) shares the Colima VM with the stack; fixed CPU limits are in `releases/compose.template.yml`.

## Validity rules

The knee is the first moment (5 s resolution, 20 s after the start) when the k6 p95 passes 50 ms or 100 requests have failed; a run without a knee is judged over its whole length. A run is marked **INVALID** when, before the knee (one 5 s step earlier, because k6 drops iterations while it waits on a dying service):

- k6 reported `dropped_iterations` (the load generator, not the system, was the limit), or
- the Colima VM idle CPU fell under 15% (`colima ssh -p <profile> -- top -bn2`), or
- k6 was OOM-killed, or
- k6 was CPU-throttled in more than `K6_THROTTLE_MAX` (default 0.05) of its CFS periods (`container_cpu_cfs_throttled_periods_total / container_cpu_cfs_periods_total`).

A run is marked **UNVERIFIED** (not valid) when its evidence is missing: Prometheus was not reachable, no k6 series reached Prometheus, no VM idle sample exists, no k6 CPU throttling series exists, or the stack's train is unknown (not started from `releases/`).
A run with no knee is also INVALID when the k6 summary reports dropped iterations.

Invalid and unverified runs stay in the journal, marked, and are not rows of the results table (`releases/README.md` lists them separately).
The journal is append-only; a wrong number is fixed by a dated "Correction" note under the entry.

The `breakpoint` thresholds (`p(95)<50`, `http_req_failed rate<0.01`, `abortOnFail`) are cumulative over the run, so k6
aborts later than the true knee. The knee in each entry comes from the Prometheus time series instead.

Entries from earlier iterations of the tooling (k6 memory and VU settings, knee detection) were dropped before the first commit; the entries below were produced by the committed scripts, except where a note says otherwise.

## Exploratory runs, 2026-12-03 (no CPU limits, text only)

> Exploratory: run before the CPU limits and the evidence tooling existed. Colima 6 CPU / 10 GiB, k6 `latest`, `ramping-arrival-rate`,
> 100:1 redirect to create, keys `floor(1000 * r^3)`. Prometheus data from these runs was lost, so there are no screenshots, and the
> validity rules were not applied. Numbers below are not comparable with the runs that follow (different limits).

### exploratory-1: ramp, edge without upstream keepalive (finding 0)

- About 470 new connections per second was the ceiling; about 47% of requests were 502 at about 900 req/s sent.
- nginx logged 84,067 times `connect() to link-service:8080 failed (99: Address not available)`. `ip_local_port_range` is 32768-60999 and TIME_WAIT lasts 60 s, so the edge ran out of source ports.
- The backend was idle: link-service 0.14 cores, Postgres 0.05, Hikari pending 0.
- k6 (512 MiB) was OOM-killed at 1,193 VUs.

### exploratory-2: same ramp, edge with `keepalive 64`

- `proxy_http_version 1.1` and an empty `Connection` header: 0% failures through the whole ramp.

### exploratory-3: breakpoint 200 to 20,000 req/s over 7 min, with keepalive

- p95 stayed flat at about 1.4 ms (k6) and 1.0 ms (service) up to about 4.4k req/s.
- From about 5k to 7.7k req/s the k6 p95 rose from 2.9 to 5.8 ms while the service p95 stayed near 1.1 ms. The extra time is outside the service (VM networking): VM 89% busy, 35% sys + 8% softirq, kcompactd 83%, 157 MB free memory.
- Knee at about 7 to 7.7k req/s: k6 dropped iterations went from 14/s to 1,429/s, achieved rate fell to 5,289 req/s, Tomcat busy 200/200, Hikari pending 188 (pool 10), service p95 97 ms, k6 p95 998 ms. Postgres CPU was 0.35 cores (the DB was not busy) and link-service CPU was 2.19 cores.
- The link-service container reached 511/512 MiB working set and restarted twice (heap max seen 249 MiB, non-heap 89 MiB: 200 thread stacks plus `MaxRAMPercentage=75` leave too little non-heap headroom). k6 was killed (exit 137) at 5,474 VUs with 2 GiB.

## spike-20261203-104328

- **Date (UTC):** 2026-12-03 10:43:28 to 10:47:00; train: local @ 1bd7ab0; test: `spike`
- **Verdict:** valid
- **Limits:** url-shortener-postgres-1 1 cpu / 512 MiB; url-shortener-link-service-1 2 cpu / 512 MiB; url-shortener-edge-1 1 cpu / 64 MiB; k6 2 cpu / 2 GiB; Colima 6 CPU, 10GiB RAM, aarch64; images: edge=nginx:1.29.8-alpine link-service=ghcr.io/natsaros7/url-shortener-link-service:local postgres=postgres:18.7 
- **k6 summary:** achieved 459.91 req/s (whole run), p50 0.41 ms, p95 1.41 ms, p99 2.95 ms, errors 0.00%, dropped iterations 0, k6 exit code 0
- **Min Colima VM idle before the knee:** 52.7%; **dropped before the knee:** 0.00
- **Evidence at peak rate (no knee: p95 stayed under 50 ms) (t = 10:45:03 UTC, 30 s rates):**
  - achieved `sum(rate(k6_http_reqs_total{testid=...}[30s]))`: 2008.27 req/s; target `max(k6_target_rps)`: 2000.00
  - k6 p95 `max(k6_http_req_duration_p95)`: 2.8 ms; link-service p95 `histogram_quantile(0.95, ... http_server_requests_seconds_bucket)`: 1.0 ms
  - CPU cores `rate(container_cpu_usage_seconds_total[30s])`: url-shortener-link-service-1=0.33, url-shortener-postgres-1=0.17, url-shortener-edge-1=0.12
  - `hikaricp_connections_pending`: 0.00 (active 1.00 / 10); `tomcat_threads_busy_threads`: 1.00 / 200
  - **peaks from start to peak-rate moment** (`max_over_time(...[95s:5s])`): link-service CPU 0.35, postgres CPU 0.17, edge CPU 0.13, link-service memory 365 MiB, Hikari pending 0.00, Hikari active 2.00 / 10, Tomcat busy 2.00 / 200
  - **first reached** (`first time each series reaches the level, 5 s resolution`):
    - link-service CPU >= 1.8 of 2 cores: not reached
    - postgres CPU >= 0.9 of 1 core: not reached
    - edge CPU >= 0.9 of 1 core: not reached
    - Hikari pending >= 5: not reached
    - Tomcat busy threads >= 180 of 200: not reached
    - link-service memory >= 480 MiB of 512: not reached
    - k6 dropped iterations > 0: not reached
  - Postgres TPS `rate(pg_stat_database_xact_commit{datname="links"}[30s])`: 2021.13; link-service memory `container_memory_working_set_bytes`: 365 MiB
  - k6 `dropped_iterations` total at the knee/end: 0.00 / n/a; link-service container restarts during the run (distinct memory series of the container in the run, minus 1): 0
- **Screenshots:** [overview](img/spike-20261203-104328-url-shortener-overview.png), [k6](img/spike-20261203-104328-k6.png)
- **Grafana:** `http://localhost:3000/d/url-shortener-overview?orgId=1&from=1796294578000&to=1796294850000` (k6 dashboard: `/d/k6` with `var-testid=spike-20261203-104328`)
- **Correction (2026-12-03, fix round 1).** The link-service memory values above came from one arbitrary series of the container (a restarted or earlier container stays visible for 5 minutes). Re-queried with `max(last_over_time(container_memory_working_set_bytes{name="url-shortener-link-service-1"}[15s]))`: peak start to evidence time 293 MiB (printed 365), at the evidence time 293 MiB (printed 365), peak over the whole run 294 MiB; first at or above 480 MiB: not reached.
  - Restarts of the container in the run, from distinct `container_label_restartcount` series: 0. `container_oom_events_total` increase: 0.00 (cAdvisor did not report the kills; `docker inspect` OOMKilled was not recorded in this run, so an OOM kill is inferred, not proven).

## load-20261203-104850

- **Date (UTC):** 2026-12-03 10:48:51 to 10:50:59; train: local @ 1bd7ab0; test: `load` (K6_SCALE=0.6667)
- **Verdict:** valid
- **Limits:** url-shortener-postgres-1 1 cpu / 512 MiB; url-shortener-link-service-1 2 cpu / 512 MiB; url-shortener-edge-1 1 cpu / 64 MiB; k6 2 cpu / 2 GiB; Colima 6 CPU, 10GiB RAM, aarch64; images: edge=nginx:1.29.8-alpine link-service=ghcr.io/natsaros7/url-shortener-link-service:local postgres=postgres:18.7 
- **k6 summary:** achieved 637.78 req/s (whole run), p50 1.07 ms, p95 7316.71 ms, p99 13912.98 ms, errors 29.42%, dropped iterations 39783, k6 exit code 0
- **Min Colima VM idle before the knee:** 59.5%; **dropped before the knee:** 0.00
- **Note:** edge WITHOUT upstream keepalive (nginx.conf from before this task), 1,000 req/s for 2 min: finding 0 'before'
- **Evidence at the knee (first k6 p95 > 50 ms) (t = 10:49:26 UTC, 30 s rates):**
  - achieved `sum(rate(k6_http_reqs_total{testid=...}[30s]))`: 894.37 req/s; target `max(k6_target_rps)`: 1000.00
  - k6 p95 `max(k6_http_req_duration_p95)`: 187.1 ms; link-service p95 `histogram_quantile(0.95, ... http_server_requests_seconds_bucket)`: 1.0 ms
  - CPU cores `rate(container_cpu_usage_seconds_total[30s])`: url-shortener-link-service-1=0.23, url-shortener-postgres-1=0.08, url-shortener-edge-1=0.52
  - `hikaricp_connections_pending`: 0.00 (active 0.00 / 10); `tomcat_threads_busy_threads`: 1.00 / 200
  - **peaks from start to knee** (`max_over_time(...[35s:5s])`): link-service CPU 0.52, postgres CPU 0.09, edge CPU 0.41, link-service memory 294 MiB, Hikari pending 0.00, Hikari active 1.00 / 10, Tomcat busy 3.00 / 200
  - **first reached** (`first time each series reaches the level, 5 s resolution`):
    - link-service CPU >= 1.8 of 2 cores: not reached
    - postgres CPU >= 0.9 of 1 core: not reached
    - edge CPU >= 0.9 of 1 core: 10:49:41 UTC at about 642.81 req/s
    - Hikari pending >= 5: not reached
    - Tomcat busy threads >= 180 of 200: not reached
    - link-service memory >= 480 MiB of 512: not reached
    - k6 dropped iterations > 0: 10:49:31 UTC at about 888.08 req/s
  - Postgres TPS `rate(pg_stat_database_xact_commit{datname="links"}[30s])`: 983.89; link-service memory `container_memory_working_set_bytes`: 294 MiB
  - k6 `dropped_iterations` total at the knee/end: 0.00 / 39783.00; link-service container restarts during the run (distinct memory series of the container in the run, minus 1): 0
- **Screenshots:** [overview](img/load-20261203-104850-url-shortener-overview.png), [k6](img/load-20261203-104850-k6.png)
- **Grafana:** `http://localhost:3000/d/url-shortener-overview?orgId=1&from=1796294901000&to=1796295089000` (k6 dashboard: `/d/k6` with `var-testid=load-20261203-104850`)
- **Correction (2026-12-03, fix round 1).** The link-service memory values above came from one arbitrary series of the container (a restarted or earlier container stays visible for 5 minutes). Re-queried with `max(last_over_time(container_memory_working_set_bytes{name="url-shortener-link-service-1"}[15s]))`: peak start to evidence time 276 MiB (printed 294), at the evidence time 276 MiB (printed 294), peak over the whole run 361 MiB; first at or above 480 MiB: not reached.
  - Restarts of the container in the run, from distinct `container_label_restartcount` series: 0. `container_oom_events_total` increase: 0.00 (cAdvisor did not report the kills; `docker inspect` OOMKilled was not recorded in this run, so an OOM kill is inferred, not proven).

## load-20261203-105259

- **Date (UTC):** 2026-12-03 10:53:00 to 10:55:02; train: local @ 1bd7ab0; test: `load` (K6_SCALE=0.6667)
- **Verdict:** valid
- **Limits:** url-shortener-postgres-1 1 cpu / 512 MiB; url-shortener-link-service-1 2 cpu / 512 MiB; url-shortener-edge-1 1 cpu / 64 MiB; k6 2 cpu / 2 GiB; Colima 6 CPU, 10GiB RAM, aarch64; images: edge=nginx:1.29.8-alpine link-service=ghcr.io/natsaros7/url-shortener-link-service:local postgres=postgres:18.7 
- **k6 summary:** achieved 1000.21 req/s (whole run), p50 0.39 ms, p95 0.79 ms, p99 1.80 ms, errors 0.00%, dropped iterations 0, k6 exit code 0
- **Min Colima VM idle before the knee:** 74.7%; **dropped before the knee:** 0.00
- **Note:** edge WITH upstream keepalive 64, 1,000 req/s for 2 min: finding 0 'after'
- **Evidence at peak rate (no knee: p95 stayed under 50 ms) (t = 10:54:45 UTC, 30 s rates):**
  - achieved `sum(rate(k6_http_reqs_total{testid=...}[30s]))`: 1004.27 req/s; target `max(k6_target_rps)`: 1000.00
  - k6 p95 `max(k6_http_req_duration_p95)`: 2.2 ms; link-service p95 `histogram_quantile(0.95, ... http_server_requests_seconds_bucket)`: 1.0 ms
  - CPU cores `rate(container_cpu_usage_seconds_total[30s])`: url-shortener-link-service-1=0.2, url-shortener-postgres-1=0.1, url-shortener-edge-1=0.08
  - `hikaricp_connections_pending`: 0.00 (active 0.00 / 10); `tomcat_threads_busy_threads`: 3.00 / 200
  - **peaks from start to peak-rate moment** (`max_over_time(...[105s:5s])`): link-service CPU 0.44, postgres CPU 0.12, edge CPU 0.09, link-service memory 341 MiB, Hikari pending 0.00, Hikari active 1.00 / 10, Tomcat busy 4.00 / 200
  - **first reached** (`first time each series reaches the level, 5 s resolution`):
    - link-service CPU >= 1.8 of 2 cores: not reached
    - postgres CPU >= 0.9 of 1 core: not reached
    - edge CPU >= 0.9 of 1 core: not reached
    - Hikari pending >= 5: not reached
    - Tomcat busy threads >= 180 of 200: not reached
    - link-service memory >= 480 MiB of 512: not reached
    - k6 dropped iterations > 0: not reached
  - Postgres TPS `rate(pg_stat_database_xact_commit{datname="links"}[30s])`: 1023.74; link-service memory `container_memory_working_set_bytes`: 341 MiB
  - k6 `dropped_iterations` total at the knee/end: 0.00 / n/a; link-service container restarts during the run (distinct memory series of the container in the run, minus 1): 0
- **Screenshots:** [overview](img/load-20261203-105259-url-shortener-overview.png), [k6](img/load-20261203-105259-k6.png)
- **Grafana:** `http://localhost:3000/d/url-shortener-overview?orgId=1&from=1796295150000&to=1796295332000` (k6 dashboard: `/d/k6` with `var-testid=load-20261203-105259`)
- **Correction (2026-12-03, fix round 1).** The link-service memory values above came from one arbitrary series of the container (a restarted or earlier container stays visible for 5 minutes). Re-queried with `max(last_over_time(container_memory_working_set_bytes{name="url-shortener-link-service-1"}[15s]))`: peak start to evidence time 302 MiB (printed 341), at the evidence time 302 MiB (printed 341), peak over the whole run 302 MiB; first at or above 480 MiB: not reached.
  - Restarts of the container in the run, from distinct `container_label_restartcount` series: 0. `container_oom_events_total` increase: 0.00 (cAdvisor did not report the kills; `docker inspect` OOMKilled was not recorded in this run, so an OOM kill is inferred, not proven).

## stress-20261203-111145

- **Date (UTC):** 2026-12-03 11:11:45 to 11:17:47; train: local @ 1bd7ab0; test: `stress`
- **Verdict:** valid
- **Limits:** url-shortener-postgres-1 1 cpu / 512 MiB; url-shortener-link-service-1 2 cpu / 512 MiB; url-shortener-edge-1 1 cpu / 64 MiB; k6 2 cpu / 2 GiB; Colima 6 CPU, 10GiB RAM, aarch64; images: edge=nginx:1.29.8-alpine link-service=ghcr.io/natsaros7/url-shortener-link-service:local postgres=postgres:18.7 
- **k6 summary:** achieved 2601.87 req/s (whole run), p50 0.36 ms, p95 3.27 ms, p99 10.86 ms, errors 0.00%, dropped iterations 0, k6 exit code 0
- **Min Colima VM idle before the knee:** 28.0%; **dropped before the knee:** 0.00
- **Evidence at peak rate (no knee: p95 stayed under 50 ms) (t = 11:17:30 UTC, 30 s rates):**
  - achieved `sum(rate(k6_http_reqs_total{testid=...}[30s]))`: 8036.87 req/s; target `max(k6_target_rps)`: 8000.00
  - k6 p95 `max(k6_http_req_duration_p95)`: 8.1 ms; link-service p95 `histogram_quantile(0.95, ... http_server_requests_seconds_bucket)`: 1.0 ms
  - CPU cores `rate(container_cpu_usage_seconds_total[30s])`: url-shortener-link-service-1=0.93, url-shortener-postgres-1=0.45, url-shortener-edge-1=0.39
  - `hikaricp_connections_pending`: 0.00 (active 4.00 / 10); `tomcat_threads_busy_threads`: 5.00 / 200
  - **peaks from start to peak-rate moment** (`max_over_time(...[345s:5s])`): link-service CPU 0.95, postgres CPU 0.46, edge CPU 0.39, link-service memory 437 MiB, Hikari pending 0.00, Hikari active 5.00 / 10, Tomcat busy 8.00 / 200
  - **first reached** (`first time each series reaches the level, 5 s resolution`):
    - link-service CPU >= 1.8 of 2 cores: not reached
    - postgres CPU >= 0.9 of 1 core: not reached
    - edge CPU >= 0.9 of 1 core: not reached
    - Hikari pending >= 5: not reached
    - Tomcat busy threads >= 180 of 200: not reached
    - link-service memory >= 480 MiB of 512: not reached
    - k6 dropped iterations > 0: not reached
  - Postgres TPS `rate(pg_stat_database_xact_commit{datname="links"}[30s])`: 8046.55; link-service memory `container_memory_working_set_bytes`: 389 MiB
  - k6 `dropped_iterations` total at the knee/end: 0.00 / n/a; link-service container restarts during the run (distinct memory series of the container in the run, minus 1): 0
- **Screenshots:** [overview](img/stress-20261203-111145-url-shortener-overview.png), [k6](img/stress-20261203-111145-k6.png)
- **Grafana:** `http://localhost:3000/d/url-shortener-overview?orgId=1&from=1796296275000&to=1796296697000` (k6 dashboard: `/d/k6` with `var-testid=stress-20261203-111145`)
- **Correction (2026-12-03, fix round 1).** The link-service memory values above came from one arbitrary series of the container (a restarted or earlier container stays visible for 5 minutes). Re-queried with `max(last_over_time(container_memory_working_set_bytes{name="url-shortener-link-service-1"}[15s]))`: peak start to evidence time 389 MiB (printed 437), at the evidence time 389 MiB (printed 389), peak over the whole run 400 MiB; first at or above 480 MiB: not reached.
  - Restarts of the container in the run, from distinct `container_label_restartcount` series: 0. `container_oom_events_total` increase: 0.00 (cAdvisor did not report the kills; `docker inspect` OOMKilled was not recorded in this run, so an OOM kill is inferred, not proven).
  - Per-step redirect latency (302 series, max of the 5 s k6 flushes in the step; k6 durations are seconds in Prometheus):
    - step 200 req/s: p50 0.78 ms, p95 2.20 ms, p99 3.25 ms, failed requests 0
    - step 500 req/s: p50 0.38 ms, p95 1.61 ms, p99 2.35 ms, failed requests 0
    - step 1000 req/s: p50 0.38 ms, p95 0.78 ms, p99 2.67 ms, failed requests 0
    - step 2000 req/s: p50 0.35 ms, p95 0.70 ms, p99 3.98 ms, failed requests 0
    - step 4000 req/s: p50 0.31 ms, p95 1.05 ms, p99 5.55 ms, failed requests 0
    - step 8000 req/s: p50 0.44 ms, p95 6.23 ms, p99 19.47 ms, failed requests 0

## breakpoint-20261203-111958

- **Date (UTC):** 2026-12-03 11:19:59 to 11:24:50; train: local @ 1bd7ab0; test: `breakpoint`
- **Verdict:** INVALID: k6 dropped 1738.00 iterations before the knee
- **Limits:** url-shortener-postgres-1 1 cpu / 512 MiB; url-shortener-link-service-1 2 cpu / 512 MiB; url-shortener-edge-1 1 cpu / 64 MiB; k6 2 cpu / 2 GiB; Colima 6 CPU, 10GiB RAM, aarch64; images: edge=nginx:1.29.8-alpine link-service=ghcr.io/natsaros7/url-shortener-link-service:local postgres=postgres:18.7 
- **k6 summary:** achieved 4836.61 req/s (whole run), p50 0.46 ms, p95 10.83 ms, p99 33.72 ms, errors 1.64%, dropped iterations 1738, k6 exit code 99
- **Min Colima VM idle before the knee:** 18.9%; **dropped before the knee:** 1738.00
- **Note:** second attempt with 1,000 pre-allocated VUs
- **Evidence at the knee (first k6 p95 > 50 ms) (t = 11:24:54 UTC, 30 s rates):**
  - achieved `sum(rate(k6_http_reqs_total{testid=...}[30s]))`: 7723.47 req/s; target `max(k6_target_rps)`: 9651.40
  - k6 p95 `max(k6_http_req_duration_p95)`: 97.7 ms; link-service p95 `histogram_quantile(0.95, ... http_server_requests_seconds_bucket)`: 1.6 ms
  - CPU cores `rate(container_cpu_usage_seconds_total[30s])`: url-shortener-link-service-1=0.85, url-shortener-postgres-1=0.42, url-shortener-edge-1=0.38
  - `hikaricp_connections_pending`: 0.00 (active 0.00 / 10); `tomcat_threads_busy_threads`: 1.00 / 200
  - **peaks from start to knee** (`max_over_time(...[295s:5s])`): link-service CPU 1.04, postgres CPU 0.52, edge CPU 0.42, link-service memory 381 MiB, Hikari pending 9.00, Hikari active 10.00 / 10, Tomcat busy 14.00 / 200
  - **first reached** (`first time each series reaches the level, 5 s resolution`):
    - link-service CPU >= 1.8 of 2 cores: not reached
    - postgres CPU >= 0.9 of 1 core: not reached
    - edge CPU >= 0.9 of 1 core: not reached
    - Hikari pending >= 5: 11:24:14 UTC at about 7915.53 req/s
    - Tomcat busy threads >= 180 of 200: not reached
    - link-service memory >= 480 MiB of 512: not reached
    - k6 dropped iterations > 0: 11:24:49 UTC at about 9116.37 req/s
  - Postgres TPS `rate(pg_stat_database_xact_commit{datname="links"}[30s])`: 8548.52; link-service memory `container_memory_working_set_bytes`: 509 MiB
  - k6 `dropped_iterations` total at the knee/end: 1738.00 / 1738.00; link-service container restarts during the run (distinct memory series of the container in the run, minus 1): 1
- **Screenshots:** [overview](img/breakpoint-20261203-111958-url-shortener-overview.png), [k6](img/breakpoint-20261203-111958-k6.png)
- **Grafana:** `http://localhost:3000/d/url-shortener-overview?orgId=1&from=1796296769000&to=1796297120000` (k6 dashboard: `/d/k6` with `var-testid=breakpoint-20261203-111958`)
- **Correction (2026-12-03, fix round 1).** The link-service memory values above came from one arbitrary series of the container (a restarted or earlier container stays visible for 5 minutes). Re-queried with `max(last_over_time(container_memory_working_set_bytes{name="url-shortener-link-service-1"}[15s]))`: peak start to evidence time 509 MiB (printed 381), at the evidence time 509 MiB (printed 509), peak over the whole run 509 MiB; first at or above 480 MiB: 11:24:34.
  - Restarts of the container in the run, from distinct `container_label_restartcount` series: 1. `container_oom_events_total` increase: 0.00 (cAdvisor did not report the kills; `docker inspect` OOMKilled was not recorded in this run, so an OOM kill is inferred, not proven).
  - The evidence block above was taken after the restart. 10 s earlier (t = 11:24:44 UTC): achieved 8910 req/s, link-service CPU 1.04 cores, Hikari pending 0, Tomcat busy 5 of 200, memory 509 MiB.

## breakpoint-20261203-112637

- **Date (UTC):** 2026-12-03 11:26:37 to 11:35:20; train: local @ 1bd7ab0; test: `breakpoint`
- **Verdict:** INVALID: k6 dropped 300633.00 iterations before the knee;Colima VM idle fell to 7.7% (< 15%) before the knee
- **Limits:** url-shortener-postgres-1 1 cpu / 512 MiB; url-shortener-link-service-1 2 cpu / 1024 MiB; url-shortener-edge-1 1 cpu / 64 MiB; k6 2 cpu / 2 GiB; Colima 6 CPU, 10GiB RAM, aarch64; images: edge=nginx:1.29.8-alpine link-service=ghcr.io/natsaros7/url-shortener-link-service:local postgres=postgres:18.7 
- **k6 summary:** achieved 7751.00 req/s (whole run), p50 0.82 ms, p95 50.17 ms, p99 416.23 ms, errors 0.07%, dropped iterations 456958, k6 exit code 99
- **Min Colima VM idle before the knee:** 7.7%; **dropped before the knee:** 300633.00
- **Note:** VARIANT, not the repo config: link-service mem_limit 1g and MaxRAMPercentage=50 (compose override kept outside the repo) to see the limit behind the 512 MiB OOM kill
- **Evidence at the knee (first k6 p95 > 50 ms) (t = 11:34:47 UTC, 30 s rates):**
  - achieved `sum(rate(k6_http_reqs_total{testid=...}[30s]))`: 8418.72 req/s; target `max(k6_target_rps)`: 16129.55
  - k6 p95 `max(k6_http_req_duration_p95)`: 1688.9 ms; link-service p95 `histogram_quantile(0.95, ... http_server_requests_seconds_bucket)`: 15.6 ms
  - CPU cores `rate(container_cpu_usage_seconds_total[30s])`: url-shortener-link-service-1=0.73, url-shortener-postgres-1=0.3, url-shortener-edge-1=0.82
  - `hikaricp_connections_pending`: 0.00 (active 0.00 / 10); `tomcat_threads_busy_threads`: 1.00 / 200
  - **peaks from start to knee** (`max_over_time(...[490s:5s])`): link-service CPU 1.35, postgres CPU 0.72, edge CPU 0.82, link-service memory 509 MiB, Hikari pending 185.00, Hikari active 10.00 / 10, Tomcat busy 200.00 / 200
  - **first reached** (`first time each series reaches the level, 5 s resolution`):
    - link-service CPU >= 1.8 of 2 cores: not reached
    - postgres CPU >= 0.9 of 1 core: not reached
    - edge CPU >= 0.9 of 1 core: 11:34:57 UTC at about 4970.45 req/s
    - Hikari pending >= 5: 11:33:22 UTC at about 12798.49 req/s
    - Tomcat busy threads >= 180 of 200: 11:33:52 UTC at about 13822.96 req/s
    - link-service memory >= 480 MiB of 512: not reached
    - k6 dropped iterations > 0: 11:30:37 UTC at about 7428.55 req/s
  - Postgres TPS `rate(pg_stat_database_xact_commit{datname="links"}[30s])`: 8371.44; link-service memory `container_memory_working_set_bytes`: 795 MiB
  - k6 `dropped_iterations` total at the knee/end: 300633.00 / 456958.00; link-service container restarts during the run (distinct memory series of the container in the run, minus 1): 0
- **Screenshots:** [overview](img/breakpoint-20261203-112637-url-shortener-overview.png), [k6](img/breakpoint-20261203-112637-k6.png)
- **Grafana:** `http://localhost:3000/d/url-shortener-overview?orgId=1&from=1796297167000&to=1796297750000` (k6 dashboard: `/d/k6` with `var-testid=breakpoint-20261203-112637`)
- **Correction (2026-12-03, fix round 1).** The link-service memory values above came from one arbitrary series of the container (a restarted or earlier container stays visible for 5 minutes). Re-queried with `max(last_over_time(container_memory_working_set_bytes{name="url-shortener-link-service-1"}[15s]))`: peak start to evidence time 798 MiB (printed 509), at the evidence time 795 MiB (printed 795), peak over the whole run 798 MiB; first at or above 480 MiB: 11:31:37.
  - Restarts of the container in the run, from distinct `container_label_restartcount` series: 0. `container_oom_events_total` increase: 0.00 (cAdvisor did not report the kills; `docker inspect` OOMKilled was not recorded in this run, so an OOM kill is inferred, not proven).

## breakpoint-20261203-113741

- **Date (UTC):** 2026-12-03 11:37:42 to 11:43:05; train: local @ 1bd7ab0; test: `breakpoint`
- **Verdict:** INVALID: k6 dropped 3606.00 iterations before the knee
- **Limits:** url-shortener-postgres-1 1 cpu / 512 MiB; url-shortener-link-service-1 2 cpu / 512 MiB; url-shortener-edge-1 1 cpu / 64 MiB; k6 2 cpu / 2 GiB; Colima 6 CPU, 10GiB RAM, aarch64; images: edge=nginx:1.29.8-alpine link-service=ghcr.io/natsaros7/url-shortener-link-service:local postgres=postgres:18.7 
- **k6 summary:** achieved 5364.84 req/s (whole run), p50 0.38 ms, p95 8.24 ms, p99 28.79 ms, errors 1.89%, dropped iterations 4803, k6 exit code 99
- **Min Colima VM idle before the knee:** 19.0%; **dropped before the knee:** 3606.00
- **Note:** third attempt: validity now looks one step before the knee, and a knee is also 100 failed requests (the container kill at its 512 MiB limit shows as 502s)
- **Evidence at the knee (first k6 p95 > 50 ms or 100 failed requests) (t = 11:43:07 UTC, 30 s rates):**
  - achieved `sum(rate(k6_http_reqs_total{testid=...}[30s]))`: 10240.37 req/s; target `max(k6_target_rps)`: 10721.66
  - k6 p95 `max(k6_http_req_duration_p95)`: 81.0 ms; link-service p95 `histogram_quantile(0.95, ... http_server_requests_seconds_bucket)`: 1.0 ms
  - CPU cores `rate(container_cpu_usage_seconds_total[30s])`: url-shortener-link-service-1=0.71, url-shortener-postgres-1=0.52, url-shortener-edge-1=0.41
  - `hikaricp_connections_pending`: 0.00 (active 0.00 / 10); `tomcat_threads_busy_threads`: 1.00 / 200
  - **peaks from start to knee** (`max_over_time(...[325s:5s])`): link-service CPU 1.06, postgres CPU 0.54, edge CPU 0.45, link-service memory 778 MiB, Hikari pending 67.00, Hikari active 10.00 / 10, Tomcat busy 105.00 / 200
  - **first reached** (`first time each series reaches the level, 5 s resolution`):
    - link-service CPU >= 1.8 of 2 cores: not reached
    - postgres CPU >= 0.9 of 1 core: not reached
    - edge CPU >= 0.9 of 1 core: not reached
    - Hikari pending >= 5: 11:39:52 UTC at about 3776.96 req/s
    - Tomcat busy threads >= 180 of 200: not reached
    - link-service memory >= 480 MiB of 512: not reached
    - k6 dropped iterations > 0: 11:42:27 UTC at about 8918.72 req/s
  - Postgres TPS `rate(pg_stat_database_xact_commit{datname="links"}[30s])`: 8407.08; link-service memory `container_memory_working_set_bytes`: 497 MiB
  - k6 `dropped_iterations` total at the knee/end: 3606.00 / 4803.00; link-service container restarts during the run (distinct memory series of the container in the run, minus 1): 1
- **Screenshots:** [overview](img/breakpoint-20261203-113741-url-shortener-overview.png), [k6](img/breakpoint-20261203-113741-k6.png)
- **Grafana:** `http://localhost:3000/d/url-shortener-overview?orgId=1&from=1796297832000&to=1796298215000` (k6 dashboard: `/d/k6` with `var-testid=breakpoint-20261203-113741`)
- **Correction (2026-12-03, fix round 1).** The link-service memory values above came from one arbitrary series of the container (a restarted or earlier container stays visible for 5 minutes). Re-queried with `max(last_over_time(container_memory_working_set_bytes{name="url-shortener-link-service-1"}[15s]))`: peak start to evidence time 497 MiB (printed 778), at the evidence time 497 MiB (printed 497), peak over the whole run 497 MiB; first at or above 480 MiB: 11:42:57.
  - Restarts of the container in the run, from distinct `container_label_restartcount` series: 1. `container_oom_events_total` increase: 0.00 (cAdvisor did not report the kills; `docker inspect` OOMKilled was not recorded in this run, so an OOM kill is inferred, not proven).
  - The evidence block above was taken after the restart. 10 s earlier (t = 11:42:57 UTC): achieved 9913 req/s, link-service CPU 1.05 cores, Hikari pending 0, Tomcat busy 2 of 200, memory 485 MiB.


## breakpoint-20261203-143417

- **Date (UTC):** 2026-12-03 14:34:17 to 14:41:06; train: local @ 5438d45; test: `breakpoint`
- **Verdict:** valid
- **Limits:** url-shortener-postgres-1 1 cpu / 512 MiB; url-shortener-link-service-1 2 cpu / 512 MiB; url-shortener-edge-1 1 cpu / 64 MiB; k6 4 cpu / 2 GiB; Colima 10 CPU, 14GiB RAM, aarch64; images: edge=nginx:1.31.10-alpine-slim link-service=ghcr.io/natsaros7/url-shortener-link-service:1.0.1 postgres=postgres:19.0 
- **k6 summary:** achieved 6785.54 req/s (whole run), p50 0.32 ms, p95 0.63 ms, p99 1.78 ms, errors 1.07%, dropped iterations 8872, k6 exit code 99
- **Min Colima VM idle before the knee:** 45.2%; **dropped before the knee:** 0.00
- **Note:** Task 11: train 2026.12.1 (link-service 1.0.1), Colima 10 CPU / 14 GiB for this run, k6 4 cpus; app budget unchanged
- **Evidence at the knee (first k6 p95 > 50 ms or 100 failed requests; evaluated 10 s earlier if the container restarted) (t = 14:40:57 UTC, 30 s rates):**
  - achieved `sum(rate(k6_http_reqs_total{testid=...}[30s]))`: 12742.14 req/s; target `max(k6_target_rps)`: 13155.99
  - k6 p95 `max(k6_http_req_duration_p95)`: 1.3 ms; link-service p95 `histogram_quantile(0.95, ... http_server_requests_seconds_bucket)`: 1.0 ms
  - CPU cores `rate(container_cpu_usage_seconds_total[30s])`: url-shortener-postgres-1=0.85, url-shortener-link-service-1=1.71, url-shortener-edge-1=0.72
  - `hikaricp_connections_pending`: 0.00 (active 3.00 / 10); `tomcat_threads_busy_threads`: 8.00 / 200
  - **peaks from start to knee** (`max_over_time(...[400s:5s])`): link-service CPU 1.71, postgres CPU 0.85, edge CPU 0.72, link-service memory 509 MiB, Hikari pending 0.00, Hikari active 5.00 / 10, Tomcat busy 8.00 / 200
  - **first reached** (`first time each series reaches the level, 5 s resolution`):
    - link-service CPU >= 1.8 of 2 cores: not reached
    - postgres CPU >= 0.9 of 1 core: not reached
    - edge CPU >= 0.9 of 1 core: not reached
    - Hikari pending >= 5: not reached
    - Tomcat busy threads >= 180 of 200: not reached
    - link-service memory >= 480 MiB of 512: 14:39:37 UTC at about 10087.74 req/s
    - k6 dropped iterations > 0: 14:41:07 UTC at about 12939.98 req/s
  - Postgres TPS `rate(pg_stat_database_xact_commit{datname="links"}[30s])`: 12839.24; link-service memory `container_memory_working_set_bytes`: 503 MiB
  - k6 `dropped_iterations` total at the knee/end: 0.00 / 8872.00; link-service container (`docker inspect`): RestartCount +1 during the run, OOMKilled=false (state of the last start)

  - edge log lines `Address not available` (source-port exhaustion): 0
- **Screenshots:** [overview](img/breakpoint-20261203-143417-url-shortener-overview.png), [k6](img/breakpoint-20261203-143417-k6.png)
- **Grafana:** `http://localhost:3000/d/url-shortener-overview?orgId=1&from=1796308427000&to=1796308896000` (k6 dashboard: `/d/k6` with `var-testid=breakpoint-20261203-143417`)
- **Correction (2026-12-03, kernel evidence):** `OOMKilled=false` above is the state of the restarted container. The Colima VM kernel log shows the kill: `Memory cgroup out of memory: Killed process 2364 (java) total-vm:7530040kB, anon-rss:512660kB` (constraint CONSTRAINT_MEMCG). The knee is the link-service container hitting its 512 MiB limit; CPU, pool and Tomcat were below their limits.

## breakpoint-20261203-152037

- **Date (UTC):** 2026-12-03 15:20:38 to 15:26:46; train: local @ 8ac0aec; test: `breakpoint`
- **Verdict:** INVALID: k6 dropped 449.00 iterations before the knee
- **Limits:** url-shortener-postgres-1 1 cpu / 512 MiB; url-shortener-link-service-1 2 cpu / 512 MiB; url-shortener-edge-1 1 cpu / 64 MiB; k6 4 cpu / 2 GiB; Colima 10 CPU, 14GiB RAM, aarch64; images: edge=nginx:1.31.10-alpine-slim link-service=ghcr.io/natsaros7/url-shortener-link-service:1.0.1 postgres=postgres:19.0 
- **k6 summary:** achieved 6121.13 req/s (whole run), p50 0.32 ms, p95 0.65 ms, p99 2.36 ms, errors 1.22%, dropped iterations 8762, k6 exit code 99
- **Min Colima VM idle before the knee:** 48.4%; **dropped before the knee:** 449.00
- **Note:** Task 11 repeat: same setup as breakpoint-20261203-143417 (stack restarted before the run)
- **Evidence at the knee (first k6 p95 > 50 ms or 100 failed requests; evaluated 10 s earlier if the container restarted) (t = 15:26:38 UTC, 30 s rates):**
  - achieved `sum(rate(k6_http_reqs_total{testid=...}[30s]))`: 11616.82 req/s; target `max(k6_target_rps)`: 11943.02
  - k6 p95 `max(k6_http_req_duration_p95)`: 1.4 ms; link-service p95 `histogram_quantile(0.95, ... http_server_requests_seconds_bucket)`: 1.0 ms
  - CPU cores `rate(container_cpu_usage_seconds_total[30s])`: url-shortener-link-service-1=1.6, url-shortener-postgres-1=0.79, url-shortener-edge-1=0.65
  - `hikaricp_connections_pending`: 0.00 (active 1.00 / 10); `tomcat_threads_busy_threads`: 3.00 / 200
  - **peaks from start to knee** (`max_over_time(...[360s:5s])`): link-service CPU 1.60, postgres CPU 0.79, edge CPU 0.65, link-service memory 504 MiB, Hikari pending 0.00, Hikari active 6.00 / 10, Tomcat busy 10.00 / 200
  - **first reached** (`first time each series reaches the level, 5 s resolution`):
    - link-service CPU >= 1.8 of 2 cores: not reached
    - postgres CPU >= 0.9 of 1 core: not reached
    - edge CPU >= 0.9 of 1 core: not reached
    - Hikari pending >= 5: not reached
    - Tomcat busy threads >= 180 of 200: not reached
    - link-service memory >= 480 MiB of 512: 15:26:08 UTC at about 10616.94 req/s
    - k6 dropped iterations > 0: 15:23:58 UTC at about 6269.55 req/s
  - Postgres TPS `rate(pg_stat_database_xact_commit{datname="links"}[30s])`: 11554.13; link-service memory `container_memory_working_set_bytes`: 504 MiB
  - k6 `dropped_iterations` total at the knee/end: 449.00 / 8762.00; link-service container (`docker inspect`): RestartCount +1 during the run, OOMKilled=false (state of the last start)

  - edge log lines `Address not available` (source-port exhaustion): 0
- **Screenshots:** [overview](img/breakpoint-20261203-152037-url-shortener-overview.png), [k6](img/breakpoint-20261203-152037-k6.png)
- **Grafana:** `http://localhost:3000/d/url-shortener-overview?orgId=1&from=1796311208000&to=1796311636000` (k6 dashboard: `/d/k6` with `var-testid=breakpoint-20261203-152037`)
- **Correction (2026-12-03, kernel evidence):** the Colima VM kernel log shows the same kill as breakpoint-20261203-143417: `Memory cgroup out of memory: Killed process 41361 (java) total-vm:7530768kB, anon-rss:513244kB`. The 449 drops before the knee (first at about 6.3k req/s) make this run INVALID by the rules; the failure mechanism repeats.

## load-20261227-215803

- **Date (UTC):** 2026-12-27 21:58:04 to 21:58:35; train: local @ 315b036; test: `load` (K6_SCALE=0.1)
- **Verdict:** INVALID: k6 dropped 289.00 iterations before the knee;Colima VM idle fell to 2.4% (< 15%) before the knee
- **Limits:** url-shortener-postgres-1 1 cpu / 512 MiB; url-shortener-link-service-1 2 cpu / 512 MiB; url-shortener-edge-1 1 cpu / 64 MiB; k6 2 cpu / 2 GiB; Colima factory: 10 CPU, 18GiB RAM, aarch64; images: edge=nginx:1.31.11-alpine-slim link-service=ghcr.io/natsaros7/url-shortener-link-service:local postgres=postgres:19.0 
- **k6 summary:** achieved 327.55 req/s (whole run), p50 3454.80 ms, p95 4830.43 ms, p99 5102.03 ms, errors 0.00%, dropped iterations 1172, k6 exit code 0
- **Min Colima VM idle before the knee:** 2.4%; **dropped before the knee:** 289.00
- **k6 CPU throttling before the knee** (`container_cpu_cfs_throttled_periods_total / container_cpu_cfs_periods_total`, INVALID above 0.05): 0.00%
- **Note:** harness check (task 3: COLIMA_PROFILE, train label, k6 throttling)
- **Evidence at the knee (first k6 p95 > 50 ms or 100 failed requests; evaluated 10 s earlier if the container restarted) (t = 21:58:24 UTC, 30 s rates):**
  - achieved `sum(rate(k6_http_reqs_total{testid=...}[30s]))`: 101.67 req/s; target `max(k6_target_rps)`: 500.00
  - k6 p95 `max(k6_http_req_duration_p95)`: 4975.8 ms; link-service p95 `histogram_quantile(0.95, ... http_server_requests_seconds_bucket)`: 998.6 ms
  - CPU cores `rate(container_cpu_usage_seconds_total[30s])`: url-shortener-postgres-1=0.05, url-shortener-link-service-1=0.7, url-shortener-edge-1=0.04
  - `hikaricp_connections_pending`: 0.00 (active 1.00 / 10); `tomcat_threads_busy_threads`: 200.00 / 200
  - **peaks from start to knee** (`max_over_time(...[20s:5s])`): link-service CPU 0.43, postgres CPU 0.04, edge CPU 0.03, link-service memory 411 MiB, Hikari pending 0.00, Hikari active 1.00 / 10, Tomcat busy 200.00 / 200
  - **first reached** (`first time each series reaches the level, 5 s resolution`):
    - link-service CPU >= 1.8 of 2 cores: not reached
    - postgres CPU >= 0.9 of 1 core: not reached
    - edge CPU >= 0.9 of 1 core: not reached
    - Hikari pending >= 5: not reached
    - Tomcat busy threads >= 180 of 200: 21:58:24 UTC at about 101.67 req/s
    - link-service memory >= 480 MiB of 512: not reached
    - k6 dropped iterations > 0: 21:58:24 UTC at about 101.67 req/s
  - Postgres TPS `rate(pg_stat_database_xact_commit{datname="links"}[30s])`: 146.12; link-service memory `container_memory_working_set_bytes`: 445 MiB
  - k6 `dropped_iterations` total at the knee/end: 289.00 / 1172.00; link-service container (`docker inspect`): RestartCount +0 during the run, OOMKilled=false (state of the last start)

  - edge log lines `Address not available` (source-port exhaustion): 0
- **Screenshots:** [overview](img/load-20261227-215803-url-shortener-overview.png), [k6](img/load-20261227-215803-k6.png)
- **Grafana:** `http://localhost:3000/d/url-shortener-overview?orgId=1&from=1798408654000&to=1798408745000` (k6 dashboard: `/d/k6` with `var-testid=load-20261227-215803`)

## load-20261227-220146

- **Date (UTC):** 2026-12-27 22:01:47 to 22:02:10; train: local @ 315b036; test: `load` (K6_SCALE=0.1)
- **Verdict:** valid
- **Limits:** url-shortener-postgres-1 1 cpu / 512 MiB; url-shortener-link-service-1 2 cpu / 512 MiB; url-shortener-edge-1 1 cpu / 64 MiB; k6 2 cpu / 2 GiB; Colima factory: 10 CPU, 18GiB RAM, aarch64; images: edge=nginx:1.31.11-alpine-slim link-service=ghcr.io/natsaros7/url-shortener-link-service:local postgres=postgres:19.0 
- **k6 summary:** achieved 455.32 req/s (whole run), p50 2.23 ms, p95 1023.84 ms, p99 1186.33 ms, errors 0.00%, dropped iterations 0, k6 exit code 0
- **Min Colima VM idle before the knee:** 78.5%; **dropped before the knee:** 0.00
- **k6 CPU throttling before the knee** (`container_cpu_cfs_throttled_periods_total / container_cpu_cfs_periods_total`, INVALID above 0.05): 0.00%
- **Note:** harness check (task 3), rerun on a quiet VM
- **Evidence at the knee (first k6 p95 > 50 ms or 100 failed requests; evaluated 10 s earlier if the container restarted) (t = 22:02:07 UTC, 30 s rates):**
  - achieved `sum(rate(k6_http_reqs_total{testid=...}[30s]))`: 253.16 req/s; target `max(k6_target_rps)`: 500.00
  - k6 p95 `max(k6_http_req_duration_p95)`: 1136.7 ms; link-service p95 `histogram_quantile(0.95, ... http_server_requests_seconds_bucket)`: 441.8 ms
  - CPU cores `rate(container_cpu_usage_seconds_total[30s])`: url-shortener-postgres-1=0.07, url-shortener-link-service-1=0.95, url-shortener-edge-1=0.06
  - `hikaricp_connections_pending`: 0.00 (active 0.00 / 10); `tomcat_threads_busy_threads`: 1.00 / 200
  - **peaks from start to knee** (`max_over_time(...[20s:5s])`): link-service CPU 0.87, postgres CPU 0.07, edge CPU 0.05, link-service memory 453 MiB, Hikari pending 0.00, Hikari active 0.00 / 10, Tomcat busy 200.00 / 200
  - **first reached** (`first time each series reaches the level, 5 s resolution`):
    - link-service CPU >= 1.8 of 2 cores: not reached
    - postgres CPU >= 0.9 of 1 core: not reached
    - edge CPU >= 0.9 of 1 core: not reached
    - Hikari pending >= 5: not reached
    - Tomcat busy threads >= 180 of 200: not reached
    - link-service memory >= 480 MiB of 512: not reached
    - k6 dropped iterations > 0: not reached
  - Postgres TPS `rate(pg_stat_database_xact_commit{datname="links"}[30s])`: 251.20; link-service memory `container_memory_working_set_bytes`: 457 MiB
  - k6 `dropped_iterations` total at the knee/end: 0.00 / n/a; link-service container (`docker inspect`): RestartCount +0 during the run, OOMKilled=false (state of the last start)

  - edge log lines `Address not available` (source-port exhaustion): 0
- **Screenshots:** [overview](img/load-20261227-220146-url-shortener-overview.png), [k6](img/load-20261227-220146-k6.png)
- **Grafana:** `http://localhost:3000/d/url-shortener-overview?orgId=1&from=1798408877000&to=1798408960000` (k6 dashboard: `/d/k6` with `var-testid=load-20261227-220146`)
