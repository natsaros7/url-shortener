# v2-redis-cache Stage v2: Redis cache-aside on redirect — Requirements

Status: In progress

Tracker: #22. Spec merged in #21; the factory's task branches `orch/v2-redis-cache/task-<n>` go into `orch/v2-redis-cache/integration`. Size L.

## Why

Verified on main 2026-12-20 (`47cd089`):

- `services/link-service/src/main/java/org/poc/urlshortener/link/application/LinkService.java` (lines 63-70 at `47cd089`):
  `resolve` is `@Transactional(readOnly = true)`, so every redirect borrows a Hikari connection and runs one Postgres
  transaction. The only valid knee run shows it: 12,839 commits/s at 12,742 req/s
  (`docs/load/README.md#breakpoint-20261203-143417`). A cache lookup put inside this method would still pay for both on
  every hit (final v1 review, 2026-12-20, I3).
- The lookup itself is one `SELECT` by primary key
  (`services/link-service/src/main/java/org/poc/urlshortener/link/adapter/out/persistence/JdbcLinkRepository.java:40-51`),
  and a link is insert-only (REQ-LINK-18,
  `services/link-service/src/main/java/org/poc/urlshortener/link/application/port/out/LinkRepository.java:7-13`): a cache
  entry can only go stale by expiry or by a code that did not exist when a miss was cached.
- No cache exists. `rg -i redis services/ releases/ scripts/ observability/` returns nothing; the compose stack is
  postgres, link-service and edge plus the observability profile (`releases/compose.template.yml` (lines 2-55 at `47cd089`)).
- The v1 knee, about 12.7k req/s, comes from one valid run and was set by link-service's 512 MiB cgroup OOM kill; Postgres
  was at 0.85 of 1 core there, which makes it the likely next limit (an inference: the run ended before Postgres saturated)
  (`releases/README.md#v1-what-broke-first`). Whether a Redis client moves the memory knee is open (same section).
- The memory knee is not attributed: `MaxRAMPercentage=75` leaves about 128 MiB outside the heap and the collector was
  not checked (final v1 review, 2026-12-20, I6). Soak was never run on the milestone train 2026.12.1
  (`releases/README.md#machine-and-budget`; final v1 review, I5).
- `scripts/load.sh` (line 29 at `47cd089`) runs `colima ssh` and (line 146 at `47cd089`) `colima list` without a
  profile, so on the `factory` VM, where POC work now runs, the idle sampler gets no samples and every run is UNVERIFIED
  (final v1 review, I4). The v1 breakpoint ran on a 10 CPU / 14 GiB VM with k6 on 4 CPUs
  (`docs/load/README.md#breakpoint-20261203-143417`); `factory` is 10 CPU / 18 GiB and shared with Specter, and
  `default` is stopped ([project profile](../../steering/project-profile.md), Facts).
- CI runs only G1 (`.github/workflows/ci.yml` (lines 28-29 at `47cd089`)); G3 and G4 never run on a PR, and v2 adds a
  container to compose (Drift D8; final v1 review, I2).
- The design asks for "Redis cache-aside on redirect with TTL; negative caching of unknown codes (cache penetration);
  expiry respected in TTL", measured by hit ratio and p95 against v1
  (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:118`), and leaves the key schema and TTL values to the
  builder (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:210`).
- The measured workload is 1,000 seeded links, 100:1 redirect to create, keys `floor(1000 * r^3)`, and never asks for an
  unknown code (`load/lib.js:53-74`). After warm-up every redirect key is cached, so the run measures "Postgres off the
  hot path", not eviction; negative caching is not exercised by it.

## User story

As the maintainer of a public system-design lab, I want redirects served from a Redis cache-aside with honest
before/after numbers on the same VM, so that the v2 row shows what the cache bought and what broke next.

## Decision — blocks implementation

Nine questions, each with options and a recommendation, are in [`design.md`](design.md) `## Decisions`
(Q1 to Q9). Q2 to Q9 are decided (2026-12-21, option a each); ADR required (Q7, task 1). Q1 a is accepted for now;
task 6 confirms it after the soak and the memory attribution.

| Decision | Options | Code effect of the recommendation |
|---|---|---|
| Q1 memory budget | a. keep 512 MiB and the JVM flags · b. keep 512 MiB, tune JVM flags on both sides · c. reopen (1 GiB) | none: compose link-service limits stay |
| Q2 load VM | a. `factory`, v1 re-measured there · b. `default` resized to 10/14 · c. `factory`, compare with old v1 numbers | `COLIMA_PROFILE=factory` on every run; v1 rows re-measured |
| Q3 Redis failure | a. fail open to Postgres · b. fail the redirect · c. fail open with a circuit breaker | try/catch in the adapter; Redis not in readiness |
| Q4 cache shape | a. out-port + `adapter/out/cache` on Lettuce · b. Spring Cache `@Cacheable` · c. port + another client | new port, adapter, ArchUnit rule |
| Q5 TTLs | a. min(1 h, expiresAt − now), negative 5 s · b. same, negative 60 s + evict on create · c. no negative cache | two config keys, TTL computed in the use case |
| Q6 Redis budget | a. 1 CPU / 128 MiB, no exporter · b. same + redis_exporter · c. 0.5 CPU / 64 MiB | one compose service |
| Q7 ADR | a. ADR 0005 · b. decisions.md rows only | `docs/adr/0005-*.md` |
| Q8 workload | a. unchanged · b. opt-in unknown-code share · c. new default workload | none in `load/` |
| Q9 load runs | a. on the Mac against the Q2 VM, file changes via the factory · b. wait for the factory | none |

## Requirements

| ID | Requirement | Acceptance |
|---|---|---|
| [REQ-CACHE-01] | **A cache hit touches no database connection and no transaction.** When the code is cached, `GET /{code}` answers from Redis without borrowing a Hikari connection or opening a transaction | `LinkServiceTest#should_notReadRepository_when_cacheHit`; `RedirectCacheIT#should_notAcquireConnection_when_cacheHit`: `hikaricp.connections.acquire` count unchanged across a warm redirect |
| [REQ-CACHE-02] | **A miss reads Postgres once, outside a transaction, then fills the cache.** When the code is not cached, the service runs one autocommit `SELECT` and stores the target and `expiresAt` with TTL = min(max TTL, `expiresAt` − now); no entry when that is zero or less. Decision: D-V2-2 | `LinkServiceTest#should_cacheWithTtlBoundedByExpiry_when_miss`; `RedisLinkCacheIT#should_setTtl_when_put` (`PTTL` within bounds) |
| [REQ-CACHE-03] | **Expiry is never served late.** A cached link whose `expiresAt` is now or earlier answers 410 "Link expired", checked on the service clock on every hit (REQ-LINK-12) | `LinkServiceTest#should_throwExpired_when_cachedLinkExpired`; `LinkApiIT#should_answer410_when_linkExpiresAfterFirstRedirect` (302, wait past `expiresAt`, 410) |
| [REQ-CACHE-04] | **Unknown codes are cached as absent.** When Postgres has no row for a parseable code, the service caches an absent marker for the negative TTL and answers 404 "Link not found" from it until it expires (REQ-LINK-11); unparseable codes reach neither Redis nor Postgres. Decision: D-V2-2 | `LinkServiceTest#should_cacheAbsent_when_codeUnknown`, `#should_notReadRepository_when_absentCached`, `#should_notTouchCache_when_codeUnparseable` |
| [REQ-CACHE-05] | **A code created after a cached miss redirects within the negative TTL.** A link created for a code with an absent marker answers 302 no later than the negative TTL (default per Q5) after the marker was written. Decision: D-V2-2 | `RedirectCacheIT#should_redirect_when_negativeTtlPassesAfterCreate` (Awaitility, TTL shortened in the test) |
| [REQ-CACHE-06] | **Redis failure falls back to Postgres.** If a Redis command fails or exceeds its timeout, the redirect is answered from Postgres as in v1, the failure is counted, and readiness stays UP; create never calls Redis (per Q3) | `RedisDownIT#should_redirectFromPostgres_when_redisDown` (own Redis container and Spring context; container stopped: 302, `result=error` counted, `/actuator/health` and `/actuator/health/readiness` UP, because `management.health.redis.enabled` is false) |
| [REQ-CACHE-07] | **The cache sits behind an out-port.** `application/port/out/LinkCache` is implemented in `adapter/out/cache`; domain and application depend on no Redis or Lettuce type (per Q4, REQ-LINK-16) | `ArchitectureTest`: new rule over `org.springframework.data.redis..` and `io.lettuce..`, and new rule `slices().matching("..adapter.out.(*)..").should().notDependOnEachOther()` (the existing rule, `ArchitectureTest.java:32-33`, slices only `in` and `out`) |
| [REQ-CACHE-08] | **Every cache lookup is counted by outcome.** link-service exports `link_cache_requests_total{result="hit\|negative_hit\|miss\|error"}`; the overview dashboard shows the hit ratio | `MetricsIT` asserts the series; G4 (`obs-check.sh`, dashboard uids only) green; the panel is checked by eye and the journal entry is the proof |
| [REQ-CACHE-09] | **Redis runs in compose inside a fixed, documented budget.** Pinned image, CPU and memory limits, `maxmemory` with LRU eviction, no persistence, no published port, a healthcheck (per Q6). Decision: D-V2-3 | G3 smoke green; `docker inspect` shows the limits; `releases/README.md` budget sums updated |
| [REQ-CACHE-10] | **Load runs record the VM they ran on.** `scripts/load.sh` takes `COLIMA_PROFILE` for `colima ssh` and `colima list`, and names the train of the running stack in the entry. Decision: D-V2-1 | A `factory` run's entry shows the `factory` CPU/RAM, a train name, and VM idle samples (not UNVERIFIED for missing samples); `load.sh` exits early when `COLIMA_PROFILE` and `DOCKER_HOST` name different VMs; `bash -n scripts/load.sh` |
| [REQ-CACHE-11] | **Stack gates run in CI on every PR that touches code, build, compose or scripts.** Workflow `.github/workflows/stack.yml` runs the G3 and G4 commands on those PRs; `ci.yml` (G1) stays unfiltered | The first v2 PR (task 2) shows the `stack` job green, since the workflow file is in its own `paths:`; a red smoke fails the PR check |
| [REQ-CACHE-12] | **v1 is re-measured on the v2 load VM first.** Soak, stress and breakpoint of train 2026.12.1 run on the Q2 VM, journaled, before any v2 number is compared. Decision: D-V2-1, D-V2-5 | Valid journal entries; `releases/README.md` rows marked "v1 re-measured". At most 3 attempts per test: after a third INVALID run the task stops, journals all three and records "no valid re-measure for `<test>`" as an open DECISION |
| [REQ-CACHE-13] | **The v1 memory knee is attributed before the budget is confirmed.** One diagnostic breakpoint on train 2026.12.1 with JVM Native Memory Tracking names the largest non-heap areas near the knee and the collector in use. Decision: D-V2-5 | A journal entry plus a dated finding in `releases/README.md`; Q1 recorded in `design.md` after it (task 6) |
| [REQ-CACHE-14] | **v2 is measured against the re-measured v1 on the same VM and budget.** Stress, breakpoint and soak of the v2 milestone train report hit ratio, p95 against v1, Postgres TPS and what broke first, from valid runs only, at most 3 attempts per test and train (then stop and record "no valid re-measure for `<test>`" as a DECISION). Decision: D-V2-1, D-V2-4, D-V2-5 | `releases/README.md` v2 rows and a "v2: what broke first" section citing valid entries; a one-run knee says so; the section names the image and version deltas between train 2026.12.1 and the v2 train (Boot and JDK patch bumps from root bumps, nginx tag; Drift D4), so the cache is not claimed as the only variable |
| [REQ-CACHE-15] | **Nothing else changes.** Create, the 302/404/410 contract and texts, the edge and the API stay as in v1 | Existing test assertions pass unchanged (only `LinkService` constructor wiring in tests changes); `scripts/smoke.sh` unchanged and green |

## Out of scope

- I1, root-pom bumps never cut a link-service release (Drift D6): not a cache change, and v2's own release (a `feat`
  commit under `services/link-service`) carries every root bump merged before it. It gets its own small spec.
- Caching expired links as "gone": the workload has none. `shortcut:` comment in the use case; upgrade when a load run
  or an abuse case requests expired codes.
- Request coalescing on concurrent misses (stampede) and a circuit breaker for a hanging Redis: README trade-off text only.
- Bloom filter for random unknown codes: negative caching only shields repeats of the same code.
- Minor carries from the final v1 review not folded into a task: m7 (edge DNS re-resolve; workaround: restart the edge),
  m8 (per-train `pgdata`; v2 adds no migration, stays v3), m9 (jqwik validators), m10, T7 bot token and branch
  protection, T9 #11 verdict fixture test.
- M4 (orphan overview PNG when the k6 snapshot fails): not needed for v2; small follow-up.
- m4 (`cancel-in-progress` only for pull requests): not needed for v2; small follow-up.
- Folded in, not separate: m6 (train label) and T9 #10 (k6 CPU throttling in the verdict) into task 3; m5 (410 end to
  end) and T3 (a non-UTC G1 run) into task 10.

## Open decisions

- DECISION: Q1 in `design.md` `## Decisions` — maintainer, in task 6, after tasks 4 and 5 (a accepted for now).
- DECISION (only if it happens): "no valid re-measure for `<test>`" after 3 INVALID attempts (tasks 4, 15) — maintainer.
