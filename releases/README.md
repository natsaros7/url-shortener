# Releases and load results

A train is a folder here that pins image versions and holds a copy of `compose.template.yml`.
Load runs use the stack built from the working tree (`local`). The journal with every run, its evidence and its
Grafana screenshots is [`docs/load/README.md`](../docs/load/README.md). Entry names below are anchors into it.

## Results

Machine: Apple M4 Pro, Colima 6 CPU / 10 GiB (aarch64, docker runtime). CPU limits: postgres 1.0, link-service 2.0,
edge 1.0, k6 2.0 (memory: postgres 512 MiB, link-service 512 MiB, edge 64 MiB, k6 2 GiB). Hikari pool 10 and Tomcat 200 threads are Boot defaults.
Workload: 100:1 redirect to create, 1,000 links, key popularity `floor(1000 * r^3)` (the hottest 10% of keys take about 46% of the traffic).

| Train | Stage | link-service | Test | Step/knee (req/s) | p50 | p95 | p99 | errors | notes |
|---|---|---|---|---|---|---|---|---|---|
| local | v1 baseline | `local` @ 1bd7ab0 | load, edge without keepalive | 1,000 target, 894 achieved | 1.07 ms | 7,317 ms | 13,913 ms | 29.4% | finding 0: edge out of source ports. [load-20261203-104850](../docs/load/README.md#load-20261203-104850) |
| local | v1 baseline | `local` @ 1bd7ab0 | load, edge with keepalive | 1,000 | 0.39 ms | 0.79 ms | 1.80 ms | 0% | same run, after the fix. [load-20261203-105259](../docs/load/README.md#load-20261203-105259) |
| local | v1 baseline | `local` @ 1bd7ab0 | spike 200 / 2,000 / 200 | 2,000 for 30 s | 0.41 ms | 1.41 ms | 2.95 ms | 0% | no dropped iterations. [spike-20261203-104328](../docs/load/README.md#spike-20261203-104328) |
| local | v1 baseline | `local` @ 1bd7ab0 | stress 200 to 8,000 | all six steps held, 8,000 is the last | 0.44 ms (8,000 step) | 6.2 ms (8,000 step) | 19.5 ms (8,000 step) | 0% | valid; per-step redirect latency from `k6_http_req_duration_*{step}`. [stress-20261203-111145](../docs/load/README.md#stress-20261203-111145) |
| local | v1 baseline | `local` @ 1bd7ab0 | breakpoint 100 to 20,000 | about 9,000 to 10,200 (link-service killed) | 0.38 ms | 8.2 ms | 28.8 ms | 1.9% | **INVALID** by the journal rules (k6 dropped iterations before the knee), same shape in three attempts. [breakpoint-20261203-113741](../docs/load/README.md#breakpoint-20261203-113741) |
| local | v1 baseline, variant | link-service 1 GiB, heap 50% | breakpoint 100 to 20,000 | about 13,500 | 0.82 ms | 50.2 ms | 416 ms | 0.07% | **INVALID** (Colima VM idle 7.7%), not the repo config. [breakpoint-20261203-112637](../docs/load/README.md#breakpoint-20261203-112637) |

The `breakpoint` percentiles are whole-run values (they include the ramp and the failed tail); use the journal entries for the values at the knee.
Soak was not run: harness-checked only (`K6_SCALE=0.1`, 3 min, valid).

## v1: what broke first and why

Evidence is from [breakpoint-20261203-113741](../docs/load/README.md#breakpoint-20261203-113741) and
[stress-20261203-111145](../docs/load/README.md#stress-20261203-111145). All numbers are Prometheus values from the run.

**Finding 0, the edge (fixed before the baseline).** Without `keepalive` on the upstream, nginx opens one TCP connection per
request. At 1,000 req/s the edge ran out of source ports (`connect() ... failed (99: Address not available)`; port range
32768-60999, TIME_WAIT 60 s), so 29.4% of requests failed and the p95 was 7.3 s while link-service used 0.52 cores and Postgres 0.09.
With `keepalive 64` the same load gives 0% errors and p95 0.79 ms. The exploratory ramp (no CPU limits) showed the same ceiling at about 470 new connections per second.

**Up to 8,000 req/s the service is fine.** In the stress run the 8,000 step has link-service at 0.93 cores of 2, Postgres 0.45 of 1,
edge 0.39 of 1, Hikari active at most 5 of 10, Tomcat busy at most 8 of 200, service p95 1.0 ms, redirect p95 6.2 ms (k6).

**Past about 9,000 req/s the connection pool saturates, then the container dies.** In the breakpoint run:

| Signal (PromQL) | Value |
|---|---|
| `hikaricp_connections_active{application="link-service"}` | 10 of 10 |
| `max_over_time(hikaricp_connections_pending[...])` | 67 waiting threads |
| `max_over_time(tomcat_threads_busy_threads[...])` | 105 of 200 |
| `rate(container_cpu_usage_seconds_total{name="url-shortener-link-service-1"}[30s])` peak | 1.06 of 2.0 cores |
| same for `url-shortener-postgres-1` | 0.54 of 1.0 core |
| same for `url-shortener-edge-1` | 0.45 of 1.0 core |
| `rate(pg_stat_database_xact_commit{datname="links"}[30s])` | 8,047 per second at 8,037 req/s in the stress 8,000 step: one commit per request |
| `container_memory_working_set_bytes{name="url-shortener-link-service-1"}` | 497 to 509 MiB of 512 MiB at the end |
| link-service container restarts in the run | 1 (OOM kill, shows as 502 from the edge) |

First resource to saturate: the Hikari pool (10 connections). It filled and a queue formed while link-service had 0.9 cores of CPU unused and Postgres 0.46 cores unused.
The cause is the redirect path. `@Transactional(readOnly = true)` makes each redirect three round trips to Postgres
(begin, select, commit) on one pooled connection, so a connection is held for three network hops and throughput is bounded by
`pool size / hold time`, not by CPU. The hard failure came right after: with `MaxRAMPercentage=75` on a 512 MiB container the heap can grow to 384 MiB, and
with non-heap memory the working set reaches the limit, so the kernel kills the JVM (every breakpoint attempt on the repo config ended that way, between about 8,500 and 10,200 req/s).
With the memory limit raised to 1 GiB and the heap at 50% (variant run, compose override outside the repo) the service survived to about 13,500 req/s and
the pool queue grew to 185 waiting with 200 of 200 Tomcat threads busy before the run collapsed. That run is invalid: the Colima VM idle fell to 7.7%.

**What v2 targets.** Every redirect costs one pooled Postgres connection for three round trips, and Postgres does work only to return a row that never changes.
A Redis cache-aside on redirect (plus negative caching of unknown codes) removes the database hop for hot keys; with this key skew about 46% of requests hit the hottest 10% of codes.
Re-run the same suite (`stress`, `breakpoint`) against v2 and compare: the pool and `pg_stat_database_xact_commit` should stop tracking the request rate, and the knee should move up.
The memory sizing (512 MiB with `MaxRAMPercentage=75`) is a separate defect to fix before comparing knees: it, not the pool, ends the v1 breakpoint run.

## Validity notes and limits

- The breakpoint runs are marked **INVALID** by the journal rules: k6 reported dropped iterations before the knee (3,606 in the last attempt, starting at about 8,900 req/s,
  about 40 s before the first 502). Those drops coincide with the pool queue (k6 waited on slow responses), but this run cannot prove it was not k6 itself;
  Colima VM idle stayed at 19% or more before the knee. Treat the 9,000 to 10,200 figure as an upper bound with evidence, not a clean knee.
- The knee is found from the Prometheus series, not from the `breakpoint` thresholds: they are cumulative over the run and fire late.
- The k6 dashboard panels that average over `step` (stress) blend steps; use the per-step PromQL in the journal for exact values.
- Exploratory runs (no CPU limits, metrics lost) are in the journal as text only; their numbers are not comparable.
