# Releases and load results

A train is a folder here that pins image versions and holds a copy of `compose.template.yml`.
Load runs use the stack built from the working tree (`local`). The journal with every run, its evidence and its
Grafana screenshots is [`docs/load/README.md`](../docs/load/README.md). Entry names below are anchors into it.
Entries carry "Correction" notes where a number printed by an earlier version of `scripts/load.sh` was wrong; read those with the entry.

## Machine and budget

Apple M4 Pro, Colima 6 CPU / 10 GiB (aarch64, docker runtime). CPU limits: postgres 1.0, link-service 2.0, edge 1.0, k6 2.0.
Memory limits: postgres 512 MiB, link-service 512 MiB, edge 64 MiB. Hikari pool 10 and Tomcat 200 threads are Boot defaults.
Workload: 100:1 redirect to create, 1,000 links, key popularity `floor(1000 * r^3)` (the hottest 10% of keys take about 46% of the traffic).
The v1 breakpoint runs on train 2026.12.1 used Colima 10 CPU / 14 GiB and gave k6 4 CPUs (`K6_CPUS=4`); the stack limits stayed as above.
With k6 on 2 CPUs in the 6 CPU VM, every breakpoint attempt dropped iterations before the knee.

- **k6 is outside the 4 GB stack budget.** The stack limits above sum to 1,088 MiB (2,176 MiB with the observability profile). k6 gets 2 GiB and `GOMEMLIMIT=1500MiB`,
  so the load generator plus the stack is over 4 GB, inside the VM. 256 MiB was OOM-killed at about 1.2k VUs, 512 MiB likewise, and 1 GiB at about 11k req/s in the first breakpoint attempt:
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
| 2026.12.1 | v1 baseline (milestone) | 1.0.1 | breakpoint 100 to 20,000 over 10 min | knee 12,742 achieved (target 13,156) | 0.32 ms | 0.63 ms (1.3 ms at the knee) | 1.78 ms | 1.07% | p50/p95/p99 and errors are k6 whole-run figures; the knee rule allows fewer than 100 failed requests before it. 0 drops before the knee, VM idle at least 45%. [breakpoint-20261203-143417](../docs/load/README.md#breakpoint-20261203-143417) |

### Attempted, invalid

These runs are in the journal but prove no knee, so they are not table rows.

| Run | Why invalid | What it still shows |
|---|---|---|
| [breakpoint-20261203-111958](../docs/load/README.md#breakpoint-20261203-111958) | k6 dropped 1,738 iterations before the knee | link-service container restarted once at about 8.9k req/s |
| [breakpoint-20261203-113741](../docs/load/README.md#breakpoint-20261203-113741) | k6 dropped 3,606 iterations before the knee | container restarted once at about 9.9k req/s (achieved) |
| [breakpoint-20261203-112637](../docs/load/README.md#breakpoint-20261203-112637) (variant: link-service 1 GiB, heap 50%, compose override outside the repo) | Colima VM idle fell to 7.7%; 300,633 dropped before the knee | no restart; reached about 13.5k req/s; not the repo config |
| [breakpoint-20261203-152037](../docs/load/README.md#breakpoint-20261203-152037) (repeat of the valid run, train 2026.12.1) | k6 dropped 449 iterations before the knee, the first at about 6.3k req/s | the same kernel OOM kill of link-service at about 11.6k req/s |

## v1: what broke first

**Finding 0, the edge (fixed before the baseline).** Without `keepalive` on the upstream, nginx opens one TCP connection per request.
At 1,000 req/s through that edge, 29.4% of requests failed and the p95 was 7.3 s while link-service peaked at 0.52 cores and Postgres at 0.09.
With `keepalive 64` the same load gives 0% errors and p95 0.79 ms. The exploratory ramp (no CPU limits) logged 84,067 `connect() ... failed (99: Address not available)` lines (port range 32768-60999, TIME_WAIT 60 s) and capped at about 470 new connections per second.
The "before" run in the journal does not count those log lines (and its edge CPU also reached 0.9 of its 1.0 limit), so the exhaustion is shown by the exploratory run and by the before/after difference; `load.sh` now counts them in every entry.

**Valid claim: v1 holds up to 8,000 req/s on this VM.** In the stress 8,000 step: link-service 0.93 cores of 2, Postgres 0.45 of 1, edge 0.39 of 1, Hikari active at most 5 of 10, Tomcat busy at most 8 of 200,
service p95 1.0 ms, redirect p95 6.2 ms and p99 19.5 ms (k6), zero failed requests. (Link-service memory in that run was 389 to 400 MiB of 512 MiB, see the entry's Correction.)

**The v1 knee: about 12.7k req/s, set by link-service memory (one valid run).** The valid run on train 2026.12.1 reached 12,742 req/s with k6 p95 at 1.3 ms.
Then link-service reached its 512 MiB cgroup limit and the kernel OOM-killed it (anon-rss 501 MiB plus page cache and kernel memory; `anon-rss:512660kB` in the Colima VM kernel log); its working set had passed 480 MiB at about 10.1k req/s.
`MaxRAMPercentage=75` leaves 128 MiB of that limit for everything outside the heap.
Nothing else was at its limit: link-service CPU 1.71 of 2, Postgres 0.85 of 1, edge 0.72 of 1, Hikari active at most 5 of 10 with none pending, Tomcat busy at most 8 of 200.
The repeat run is INVALID (449 drops before the knee), so its rate is not used; it ended the same way, with the same kernel OOM kill of link-service.

What this changes in the earlier attempts (6 CPU VM, k6 on 2 CPUs):

- Their restarts at about 8.9k and 9.9k req/s had the same signature (working set 485 to 509 MiB just before), so they were most likely the same OOM kill. The kernel log was not checked for those runs.
- Their Hikari queue (pending 5 from about 3.8k req/s, peak 67) did not come back with 10 CPUs and k6 on 4: pending stayed 0 up to 12.7k req/s.
  Those runs had a VM idle of about 19% (18.9% and 19.0%), and the VM size, k6's CPUs and the images (nginx, Postgres, link-service) all changed since, so the cause is not isolated.
- The 1 GiB variant (no restart, about 13.5k req/s) saturated the VM, so it says nothing clean about the service.

**What v2 will test.** v2 is measured at the same budget, link-service at 512 MiB. A Redis cache-aside on redirect removes the Postgres hop for hot keys.
Postgres was at 0.85 of 1 core (12.8k commits/s) at the v1 knee, so it is the likely next limit once memory is out of the way; that is an inference, since the run ended before Postgres saturated.
Whether the cache moves the memory knee is open: it removes the JDBC work per redirect but adds a Redis client. The v2 spec decides whether 512 MiB stays or the budget is reopened.

## Validity notes and limits

- The knee is taken from the Prometheus series, not from the `breakpoint` thresholds (they are cumulative over the run and fire late). Drops that start before the first failed request cannot be assigned to k6 or to the service from this data.
- The stress row's p50, p95 and p99 for the 8,000 step are the maximum of k6's 5 s Prometheus flush gauges in that step, not whole-step percentiles. They are upper bounds for the step.
- The k6 dashboard panels that average over `step` (stress) blend steps, and `avg` over `name` blends redirect and create series in all runs.
- Exploratory runs (no CPU limits, metrics lost) are in the journal as text only; their numbers are not comparable.
