# Releases and load results

A train is a folder here that pins image versions and holds a copy of `compose.template.yml`.
Load runs use the stack built from the working tree (`local`). The journal with every run, its evidence and its
Grafana screenshots is [`docs/load/README.md`](../docs/load/README.md). Entry names below are anchors into it.
Entries carry "Correction" notes where a number printed by an earlier version of `scripts/load.sh` was wrong; read those with the entry.

## Machine and budget

Apple M4 Pro, Colima 6 CPU / 10 GiB (aarch64, docker runtime). CPU limits: postgres 1.0, link-service 2.0, edge 1.0, k6 2.0.
Memory limits: postgres 512 MiB, link-service 512 MiB, edge 64 MiB. Hikari pool 10 and Tomcat 200 threads are Boot defaults.
Workload: 100:1 redirect to create, 1,000 links, key popularity `floor(1000 * r^3)` (the hottest 10% of keys take about 46% of the traffic).

- **k6 is outside the 4 GB stack budget.** The stack limits above sum to 1,920 MiB (about 2.7 GiB with the observability profile). k6 gets 2 GiB and `GOMEMLIMIT=1500MiB`,
  so the load generator plus the stack is over 4 GB, inside the 10 GiB VM. 256 MiB was OOM-killed at about 1.2k VUs, 512 MiB likewise, and 1 GiB at about 11k req/s in the first breakpoint attempt:
  k6 keeps its metric samples in memory for the whole run. k6 is the measuring instrument, not part of the system under test, so it is not counted in the stack budget.
- **`load` is a ramp-then-hold arrival rate** (`ramping-arrival-rate`: 1 s ramp to the target, then hold), not `constant-arrival-rate`. Same load, one scenario shape for every test.
- The `K6_SCALE=0.1` harness checks of all five tests were run during development but are **not journaled**. Soak was not run at full length and has no result.

## Results (valid runs only)

| Train | Stage | link-service | Test | Step/knee (req/s) | p50 | p95 | p99 | errors | notes |
|---|---|---|---|---|---|---|---|---|---|
| local | v1 baseline | `local` @ 1bd7ab0 + uncommitted Task 9 changes | load, edge without keepalive | 1,000 target, 894 achieved | 1.07 ms | 7,317 ms | 13,913 ms | 29.4% | finding 0. 39,783 dropped iterations; edge CPU reached 0.9 of its limit. [load-20261203-104850](../docs/load/README.md#load-20261203-104850) |
| local | v1 baseline | same, edge with keepalive | load, edge with keepalive | 1,000 | 0.39 ms | 0.79 ms | 1.80 ms | 0% | finding 0 "after"; a separate run 4 minutes later, not the same run. [load-20261203-105259](../docs/load/README.md#load-20261203-105259) |
| local | v1 baseline | same | spike 200 / 2,000 / 200 | 2,000 for 30 s | 0.41 ms | 1.41 ms | 2.95 ms | 0% | no dropped iterations. [spike-20261203-104328](../docs/load/README.md#spike-20261203-104328) |
| local | v1 baseline | same | stress 200 to 8,000 | six steps, 8,000 is the last and held | 0.44 ms (8,000 step) | 6.2 ms (8,000 step) | 19.5 ms (8,000 step) | 0% | per-step numbers are in the entry's Correction note (queried from `k6_http_req_duration_*{step}`). [stress-20261203-111145](../docs/load/README.md#stress-20261203-111145) |

### Attempted, invalid

These runs are in the journal but prove no knee, so they are not table rows.

| Run | Why invalid | What it still shows |
|---|---|---|
| [breakpoint-20261203-111958](../docs/load/README.md#breakpoint-20261203-111958) | k6 dropped 1,738 iterations before the knee | link-service container restarted once at about 8.9k req/s |
| [breakpoint-20261203-113741](../docs/load/README.md#breakpoint-20261203-113741) | k6 dropped 3,606 iterations before the knee | container restarted once at about 9.9k req/s (achieved) |
| [breakpoint-20261203-112637](../docs/load/README.md#breakpoint-20261203-112637) (variant: link-service 1 GiB, heap 50%, compose override outside the repo) | Colima VM idle fell to 7.7%; 300,633 dropped before the knee | no restart; reached about 13.5k req/s; not the repo config |

## v1: what broke first

**Finding 0, the edge (fixed before the baseline).** Without `keepalive` on the upstream, nginx opens one TCP connection per request.
At 1,000 req/s through that edge, 29.4% of requests failed and the p95 was 7.3 s while link-service peaked at 0.52 cores and Postgres at 0.09.
With `keepalive 64` the same load gives 0% errors and p95 0.79 ms. The exploratory ramp (no CPU limits) logged 84,067 `connect() ... failed (99: Address not available)` lines (port range 32768-60999, TIME_WAIT 60 s) and capped at about 470 new connections per second.
The "before" run in the journal does not count those log lines (and its edge CPU also reached 0.9 of its 1.0 limit), so the exhaustion is shown by the exploratory run and by the before/after difference; `load.sh` now counts them in every entry.

**Valid claim: v1 holds up to 8,000 req/s on this VM.** In the stress 8,000 step: link-service 0.93 cores of 2, Postgres 0.45 of 1, edge 0.39 of 1, Hikari active at most 5 of 10, Tomcat busy at most 8 of 200,
service p95 1.0 ms, redirect p95 6.2 ms and p99 19.5 ms (k6), zero failed requests. (Link-service memory in that run was 389 to 400 MiB of 512 MiB, see the entry's Correction.)

**The breakpoint was not validly measured on this VM.** All three attempts are invalid (table above). What the attempts show, and what they do not:

- The link-service container restarted once in the two repo-config attempts, at about 8.9k and 9.9k req/s (k6 achieved rate at the last good sample). Its working set was 485 to 509 MiB of the 512 MiB limit just before.
  That is consistent with an OOM kill (`MaxRAMPercentage=75` leaves 128 MiB for non-heap), but `OOMKilled` was not recorded for those runs and cAdvisor reported no OOM events, so it is inferred, not proven.
- Hikari pending first reached 5 at about 3.8k req/s in the last attempt (entry first-reached line), peaked at 67 later with Tomcat busy at 105 of 200, yet at the last sample before the restart pending was 0 and Tomcat busy 2.
  The queue is not isolated to one cause: pool hold time, GC or memory pressure (`rate(jvm_gc_pause_seconds_sum[30s])` peaked at about 30 ms per second before the restart), or a k6 or VM stall are all open.
- CPU was not the limit: peak link-service 1.05 of 2 cores, Postgres 0.54 of 1, edge 0.45 of 1 at the last good sample.
- The 1 GiB variant did not restart and reached about 13.5k req/s with Hikari pending up to 185 and Tomcat 200 of 200 busy, but the VM was saturated (idle 7.7%), so it says nothing clean about the service.

**What v2 will test.** The hypothesis is that a Redis cache-aside on redirect removes the Postgres hop for hot keys, so the pool and the database stop tracking the request rate and the knee moves up.
It is a hypothesis: v1 has no valid breakpoint to compare against yet. Task 11 re-measures on the published train; fix the link-service memory sizing first, or the restart will end the run before any pool limit shows.

## Validity notes and limits

- The knee is taken from the Prometheus series, not from the `breakpoint` thresholds (they are cumulative over the run and fire late). Drops that start before the first failed request cannot be assigned to k6 or to the service from this data.
- The k6 dashboard panels that average over `step` (stress) blend steps, and `avg` over `name` blends redirect and create series in all runs.
- Exploratory runs (no CPU limits, metrics lost) are in the journal as text only; their numbers are not comparable.
