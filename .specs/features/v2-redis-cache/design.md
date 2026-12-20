# v2-redis-cache Stage v2: Redis cache-aside on redirect — Design

Risk: medium. It changes the transaction boundary of the hottest path and adds a stateful container, so review it at the
critical tier (`services/*/src/main/java/*/config/*`, `services/*/pom.xml`, `releases/compose.template.yml`, `scripts/*`,
`.github/*`, `docs/adr/*` are critical in [autonomy](../../steering/autonomy.md)). **ADR required** (Q7) before code.

- **Touches:** `services/link-service/src/main/java/org/poc/urlshortener/link/application/LinkService.java`
  `services/link-service/src/main/java/org/poc/urlshortener/link/config/LinkServiceConfig.java`
  `services/link-service/src/main/resources/application.yml` `services/link-service/pom.xml`
  `services/link-service/src/test/java/org/poc/urlshortener/link/ArchitectureTest.java`
  `services/link-service/src/test/java/org/poc/urlshortener/link/TestcontainersConfiguration.java`
  `services/link-service/src/test/java/org/poc/urlshortener/link/LinkApiIT.java`
  `services/link-service/src/test/java/org/poc/urlshortener/link/MetricsIT.java`
  `services/link-service/src/test/java/org/poc/urlshortener/link/application/LinkServiceTest.java`
  `releases/compose.template.yml` `scripts/load.sh`
  `observability/grafana/dashboards/url-shortener-overview.json` `releases/README.md` `README.md`

## Approach

### Redirect path ([REQ-CACHE-01] [REQ-CACHE-02] [REQ-CACHE-03] [REQ-CACHE-04] [REQ-CACHE-05] [REQ-CACHE-06] [REQ-CACHE-07] [REQ-CACHE-15])

| Where | What |
|---|---|
| `application/port/out/LinkCache.java` (new) | `Optional<CachedLink> get(ShortCode)`, `void put(ShortCode, TargetUrl, Instant expiresAt, Duration ttl)`, `void putAbsent(ShortCode, Duration ttl)`. Empty means miss **or** Redis error: the use case never sees Redis failures (Q3 a). [REQ-CACHE-07] |
| `application/port/out/CachedLink.java` (new) | `sealed` with two records: `Found(TargetUrl target, Instant expiresAt)` (null = no expiry) and `Absent()`. In `application`, not `domain`: it is a lookup result, not a domain concept |
| `application/LinkService#resolve` | Drop `@Transactional(readOnly = true)`. Order: `ShortCode.parse` (unparseable → 404, no I/O); `cache.get`; `Found` → `new Link(...).resolve(now)` semantics on the service clock (410 when due) [REQ-CACHE-03]; `Absent` → 404 [REQ-CACHE-04]; empty → `repository.findByCode` (one autocommit `SELECT`, no transaction) [REQ-CACHE-01] [REQ-CACHE-02]; found → `put` with TTL = min(`app.cache.ttl`, `expiresAt` − now), skipped when ≤ 0; none → `putAbsent(negativeTtl)`. `create` is unchanged and never calls the cache [REQ-CACHE-06] [REQ-CACHE-15] |
| `adapter/out/cache/RedisLinkCache.java` (new) | `StringRedisTemplate` (Spring Data Redis, Lettuce: the Boot default client). Key `link:<code>`. Value: `<expiresAt epoch ms, or 0>|<target URL>` for a hit (split on the first `|`; the URL may contain more), `-` for absent. `SET key value PX ttl`. Catches `DataAccessException` on every call: counts `result=error` for every failure, returns empty or does nothing. Logging: the first failure at WARN, then at most one WARN per 10 s with the count since the last line. Counts `hit`, `negative_hit`, `miss` on `get` [REQ-CACHE-06] [REQ-CACHE-08] |
| `config/CacheProperties.java` (new record, `@ConfigurationProperties("app.cache")`) | `ttl` (default per Q5), `negativeTtl` (default per Q5); both positive, checked at startup like `LinkProperties` |
| `config/LinkServiceConfig#LinkServiceConfig` | Pass `LinkCache` and `CacheProperties` to `LinkService` |
| `application.yml` | `spring.data.redis.host: ${REDIS_HOST:localhost}`, `timeout: 50ms`, `connect-timeout: 200ms` (Lettuce's default command timeout is 60 s, which would hang Tomcat threads while Redis hangs). Readiness group stays `readinessState,db`, and `management.health.redis.enabled: false` keeps Boot's Redis indicator out of `/actuator/health`: a Redis outage never turns health DOWN (Q3 a; `LinkApiIT.java:74-77` keeps asserting 200) |
| `services/link-service/pom.xml` | `spring-boot-starter-data-redis` (Lettuce). Tests: Redis through a Testcontainers `GenericContainer` with `@ServiceConnection(name = "redis")` in `TestcontainersConfiguration`, as the design asks (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:171`); no new test dependency beyond what Boot manages (verify in task 7) |
| `ArchitectureTest#ArchitectureTest` | Two rules. (1) `..domain..` and `..application..` do not depend on `org.springframework.data.redis..` or `io.lettuce..`. (2) `slices().matching("..adapter.out.(*)..").should().notDependOnEachOther()`: the existing rule `slices().matching("..adapter.(*)..")` (`ArchitectureTest.java:32-33`) forms only the slices `in` and `out`, so `out.cache` and `out.persistence` could import each other unseen [REQ-CACHE-07] |

The use case is no longer a transaction boundary for reads. That departs from the design spec's rule "The use-case method
is the transaction boundary (`readOnly` for queries)" (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:108`)
and from "Readiness = DB, Redis, Kafka" (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:189`). Both are
architecture, so they go into ADR 0005 (Q7), not into this spec alone.

Target redirect sequence (flow 2 in [`system/data-flows.md`](../../system/data-flows.md) after the spec sync):

```mermaid
sequenceDiagram
  participant E as edge
  participant L as link-service (resolve, no transaction)
  participant R as Redis
  participant P as Postgres
  E->>L: GET /{code}
  L->>L: ShortCode.parse (bad → 404, no I/O)
  L->>R: GET link:<code> (timeout 50 ms)
  alt Found
    R-->>L: expiresAt|target
    L->>L: expired on the service clock? 410 : 302
  else Absent marker
    R-->>L: "-"
    L-->>E: 404 Link not found
  else miss, or Redis error (counted, fail open)
    L->>P: SELECT ... WHERE short_code = ? (autocommit)
    alt row
      L->>R: SET link:<code> PX min(ttl, expiresAt - now)
      L-->>E: 302 or 410
    else none
      L->>R: SET link:<code> "-" PX negativeTtl
      L-->>E: 404
    end
  end
```

### Stack and measurement ([REQ-CACHE-08] [REQ-CACHE-09] [REQ-CACHE-10] [REQ-CACHE-11] [REQ-CACHE-12] [REQ-CACHE-13] [REQ-CACHE-14])

| Where | What |
|---|---|
| `releases/compose.template.yml` | Service `redis`: a pinned 8.x image (tag plus digest, as cadvisor; the exact tag is chosen in task 8, UNKNOWN today), `command: redis-server --maxmemory 64mb --maxmemory-policy allkeys-lru --save "" --appendonly no`, `cpus` and `mem_limit` per Q6, healthcheck `redis-cli ping`, no `ports:`. link-service gets `REDIS_HOST: redis` and `depends_on: redis: service_healthy` (startup order only; at run time it fails open). Stack sums in `releases/README.md` move from 1,088 to 1,216 MiB (2,176 to 2,304 with observability) under Q6 a [REQ-CACHE-09] |
| `observability/grafana/dashboards/url-shortener-overview.json` | One panel: hit ratio `sum(rate(link_cache_requests_total{result=~"hit\|negative_hit"}[30s])) / sum(rate(link_cache_requests_total[30s]))`; the CPU and memory panels add the redis container. `obs-check.sh` checks dashboard uids only, so it needs no change [REQ-CACHE-08] |
| `scripts/load.sh` | `COLIMA_PROFILE` (default `default`) passed as `colima ssh -p` and used to pick the row of `colima list`; it fails fast when `DOCKER_HOST` is not `unix://$HOME/.colima/<profile>/docker.sock` (the shell default points at `default`, `project-profile.md:47`; the `docker` calls in the script follow `DOCKER_HOST`, the sampler follows the profile); the entry names the train read from the edge container's `com.docker.compose.project.config_files` label (m6); k6 `container_cpu_cfs_throttled_periods_total` before the knee in the evidence, INVALID when k6 was throttled (T9 #10); redis CPU and memory and the cache hit ratio in the evidence lines; `LIMITS`, `IMAGES` and the peaks lists (`scripts/load.sh:142-145`) gain redis (task 11) [REQ-CACHE-10] [REQ-CACHE-14] |
| `.github/workflows/stack.yml` (new) | Own workflow, job `stack`: the G3 then G4 command lines (without the factory `DOCKER_HOST`). `on.pull_request.paths`: `services/**`, `releases/**`, `edge/**`, `observability/**`, `scripts/**`, `load/**`, `pom.xml`, `.mvn/**` and `.github/workflows/stack.yml` itself, so a PR that only edits the workflow runs it. GitHub has no job-level `paths:`, so `ci.yml` (G1) stays unfiltered and still runs on every PR [REQ-CACHE-11] |
| `load/nmt.compose.yml` (new) | A compose override for the diagnostic run only. The runtime image `eclipse-temurin:25-jre` has no `jcmd`, so a sidecar service `nmt` (image `eclipse-temurin:25-jdk`, pinned by digest when task 5 builds it) sets `pid: "service:link-service"` and `user:` to link-service's uid (`useradd --system` in `services/link-service/Dockerfile:17`, `USER app` at line 23), read from the image before `up` and passed as `NMT_UID` (`user: "${NMT_UID}"`), and loops `jcmd 1 VM.native_memory summary` every 30 s into a file. link-service gets `JAVA_TOOL_OPTIONS: -XX:MaxRAMPercentage=75 -XX:NativeMemoryTracking=summary` from the override. `scripts/stack-up.sh:11-12` takes no extra `-f`, so the stack starts by hand, with the observability profile (`train.env` leaves `COMPOSE_PROFILES` empty, and the journal needs Prometheus): `NMT_UID=$(docker run --rm --entrypoint id <link-service image from train.env> -u app) COMPOSE_PROFILES=observability docker compose -p url-shortener --env-file releases/2026.12.1/train.env -f releases/2026.12.1/compose.yml -f load/nmt.compose.yml up -d --wait` (the line `stack-up.sh:12` runs, plus the override). Step 1 of the task proves the attach on the running stack (`jcmd 1 VM.native_memory summary` prints areas); if it fails, stop and record a DECISION, with no invented fallback. NMT costs memory and CPU, so the run is a finding, never a results row [REQ-CACHE-13] |
| `releases/README.md`, `docs/load/README.md`, `README.md` | Journal entries from `load.sh`; rows "v1 re-measured on `<VM>`" and v2 rows; "v2: what broke first", which names the image and version deltas between train 2026.12.1 and the v2 train (Boot and JDK patch bumps from root bumps, the nginx tag; Drift D4) next to the cache; the README stage table row v2. Each measurement (soak, stress, breakpoint, per train) gets at most 3 attempts [REQ-CACHE-12] [REQ-CACHE-14] |

## Trade-offs

**Considered:**

| Option | Gains | Costs | Ops impact (monitoring, debugging, rollback) | Why not |
|---|---|---|---|---|
| **Out-port + Redis adapter, check before any transaction, fail open (recommended Q3 a, Q4 a)** | Hits cost no DB connection or `BEGIN`/`COMMIT`; the cache is visible to ArchUnit and testable with a fake; Redis outage degrades to v1 | About 150 lines plus tests; a departure from the design spec's transaction rule (ADR 0005) | Hit ratio and errors in one counter; Redis down shows as `result=error` and rising Postgres TPS, not as failures; rollback = run the v1 train | — |
| Do nothing | No new container | v2 has no result; Postgres stays on every redirect | none | The stage exists to measure this |
| `@Cacheable` on `resolve` (Q4 b) | Fewest lines | Ordering against the transaction proxy must be set by hand or every hit still borrows a connection (I3); 404/410 are exceptions, so negative caching needs `resolve` to return `Optional`; per-entry TTL needs a `TtlFunction` | Cache hidden in a proxy; Boot cache metrics need statistics switched on | Hides the very thing the stage demonstrates |
| Cache inside the read-only transaction | Smallest diff | Every hit still borrows a connection and sends `BEGIN`/`COMMIT` | Postgres TPS stays at the redirect rate | Cancels most of the gain (final v1 review, I3) |
| Fail closed (Q3 b) | Redis health is visible in readiness | A Redis outage takes redirects down; adds a dependency the v1 system did not have | Readiness flaps with Redis | Worse availability than v1 for a cache |
| Fail open with a circuit breaker (Q3 c) | No 50 ms wait per call during an outage | More code or a new dependency | One more state to monitor | Too much for a POC; README trade-off text only |
| Out-port with Jedis or Redisson (Q4 c) | None over Boot's client | One more dependency | Two clients to patch | No gain |
| Rows in `steering/decisions.md` only (Q7 b) | Less ceremony | The deviation from the design spec has no ADR; an ADR wins over the spec, a row does not | Decision is harder to find | D-SETUP-3 asks for an ADR |
| `factory` VM, compare with old v1 numbers (Q2 c) | No v1 re-run | VM, images and k6 conditions differ, so the delta is not attributable | Numbers cannot be reproduced | The stage's claim is a before/after |
| `default` VM resized to 10 CPU / 14 GiB (Q2 b) | Same VM as the old numbers | Resize, stop `factory` each session; v1 re-measured anyway | Fights the Specter factory for the VM | The old VM is not special once v1 is re-run |
| Negative TTL 60 s plus delete after create (Q5 b) | Bound near 0 while Redis is up | Create depends on Redis and needs an after-commit hook | A new failure path on the write side | Breaks "create never calls Redis" (REQ-CACHE-06) |
| No negative caching (Q5 c) | No staleness | Drops the stated cache-penetration goal | none | Missing v2 goal |
| `redis_exporter` (Q6 b) | Redis-side evictions and ops visible | One more container (64 MiB) and an `obs-check` target | One more target to keep green | cAdvisor and the link-service counter are enough for the stage |
| Redis 0.5 CPU / 64 MiB (Q6 c) | Smaller footprint | Redis could become the limit and blur what broke next | Redis shows up in every knee | The lab wants to see Postgres and link-service break first |
| Opt-in `UNKNOWN_SHARE` knob (Q8 b) | Shows penetration under load | One more knob and run | More journal entries | Tests prove negative caching; README states the limit |
| New default workload (Q8 c) | More realistic hit ratio | Every v1 number must be re-run | Breaks like-for-like | The stage compares before and after |
| Load runs wait for the factory (Q9 b) | One way of working | Blocks tasks 4 to 6 and so Q1 for an unknown time | none | Factory cannot run k6 or `colima ssh` |

**Fit:** the v2 stage of the design (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:118`); verdict: must.

**Reversibility and future look:** two-way door. Stages are successive states of main; v1 stays runnable from its train
folder (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:164`). At v3 the redirect endpoint and this cache are
deleted from link-service and redirect-service gets its own Redis read model, so the port and adapter shape carries over;
the ArchUnit rule is the fitness function. Couples link-service to one more container; no deploy boundary moves.
On partial failure (Redis down, `SET` lost) the next request is a miss and reads Postgres; no data is lost because
Postgres stays the only store.

## Decisions

### Q1 Keep link-service at 512 MiB for the v2 comparison?
The current ruling keeps 512 MiB (`releases/README.md#v1-what-broke-first`), but the final v1 review (2026-12-20, I5, I6)
asks for the soak and a memory attribution first. Lettuce adds Netty event loops and direct buffers inside the same
128 MiB non-heap headroom. Confirmed in task 6, after tasks 4 and 5; a different answer then becomes a new entry.
- a: Keep 512 MiB and `MaxRAMPercentage=75` on both sides — the only variable is the cache; the NMT finding explains the knee
- b: Keep 512 MiB, tune JVM flags on v1 re-measure and v2 alike — fairer to the JVM, but a second variable and a re-run of v1
- c: Reopen the budget (1 GiB) — moves the memory knee out of the way, breaks the "same budget" claim of the stage table
- recommended: a
- discussion: maintainer accepts a for now, to be confirmed in task 6 after the soak and NMT findings (2026-12-21, chat)

### Q2 Which Colima VM runs the v2 load suite?
The v1 breakpoint ran on a 10 CPU / 14 GiB VM with k6 on 4 CPUs (`docs/load/README.md#breakpoint-20261203-143417`; the
journal does not name the profile). POC work now runs on `factory` (10 CPU / 18 GiB, shared with Specter); `default` is
stopped, and a 24 GiB Mac cannot run both.
- a: `factory`, and re-measure train 2026.12.1 there first — before and after share one VM; no factory build may run during a load run
- b: `default` resized back to 10 CPU / 14 GiB, v1 re-measured there too — matches the old numbers' VM; stop `factory` each session
- c: `factory`, compared with the old v1 numbers — no re-run, but VM, images and k6 conditions differ, so the delta is not attributable
- recommended: a
- decided: a 2026-12-21 maintainer (chat)

### Q3 What does a redirect do when Redis fails?
- a: Fail open to Postgres — v1 behaviour during an outage; each call can still wait up to the 50 ms timeout while Redis hangs
- b: Fail the redirect (503) and put Redis in readiness — follows design §10, but a cache outage becomes a full outage
- c: Fail open with a circuit breaker — no timeout wait during an outage; more code or a new dependency for a POC
- recommended: a
- decided: a 2026-12-21 maintainer (chat)

### Q4 What shape does the cache take?
- a: Out-port `LinkCache` + `adapter/out/cache/RedisLinkCache` on `StringRedisTemplate` (Lettuce) — explicit, ArchUnit-checked, about 150 lines
- b: Spring Cache `@Cacheable` with `RedisCacheManager` — fewest lines; advisor order, negative caching and per-entry TTL need workarounds
- c: Out-port with another client (Jedis, Redisson) — no gain over Boot's default client, one more dependency
- recommended: a
- decided: a 2026-12-21 maintainer (chat)

### Q5 What TTLs, and how fast does a new code become redirectable after a cached miss?
Links are insert-only (REQ-LINK-18), so a positive entry needs no invalidation besides expiry; the only staleness is an
absent marker for a code that is created later (an alias asked for before it exists, or an enumerated upcoming code).
- a: TTL min(1 h, expiresAt − now); absent TTL 5 s; bound: 5 s — no write-path coupling; repeated floods of one code reach Postgres every 5 s
- b: Same TTL; absent TTL 60 s plus delete the marker after the create commits — bound near 0 while Redis is up; create depends on Redis and needs an after-commit hook
- c: No negative caching — no staleness; drops a stated v2 goal (cache penetration)
- recommended: a
- decided: a 2026-12-21 maintainer (chat)

### Q6 What budget does Redis get, and does observability add an exporter?
The stack limits sum to 1,088 MiB, 2,176 MiB with the observability profile (`releases/README.md#machine-and-budget`).
- a: Redis 1 CPU / 128 MiB (maxmemory 64 MB, allkeys-lru, no persistence), no exporter — hit ratio from link-service, Redis CPU and memory from cAdvisor; stack 1,216 MiB
- b: Same plus redis_exporter (64 MiB) in the observability profile and a Prometheus target — Redis-side evictions and ops visible; one more container and obs-check target
- c: Redis 0.5 CPU / 64 MiB — smaller footprint; Redis could become the limit and blur what broke next
- recommended: a
- decided: a 2026-12-21 maintainer (chat)

### Q7 Does v2 need ADR 0005?
D-SETUP-3 in [decisions](../../steering/decisions.md) says a change to a stage's architecture needs a new ADR. This one
drops the read-only transaction from a use case and keeps Redis out of readiness, both against the design spec.
- a: ADR 0005 "link-service caches redirects in Redis, outside the transaction, failing open" — the decisions sit with the other ADRs and win over the design spec
- b: Rows in `steering/decisions.md` only — less ceremony; the deviation from the design spec has no ADR
- recommended: a
- decided: a 2026-12-21 maintainer (chat)

### Q8 Does the load workload change for v2?
The workload uses 1,000 links and never asks for an unknown code (`load/lib.js:53-74`), so after warm-up the hit ratio is
near 1 and negative caching is not exercised.
- a: Unchanged — like-for-like before/after; negative caching proven by tests; the README states the near-1 hit ratio as a limit
- b: Opt-in `UNKNOWN_SHARE` knob (default 0) and one extra run with unknown codes — shows penetration; one more knob and run
- c: New default workload (more keys, unknown codes) — more realistic hit ratio; every v1 number must be re-run on it
- recommended: a
- decided: a 2026-12-21 maintainer (chat)

### Q9 Who runs the load measurements while code goes through the factory?
The Specter factory builds code and opens PRs; it does not run the load suite (no k6, no `colima ssh`). Tasks 4, 5 and 15
are load runs against a live train; tasks 4 and 5 also feed the Q1 confirmation.
- a: The maintainer's session runs the load runs on the Mac against the Q2 VM and commits the journal entries; every file change (code, compose, scripts) goes through the factory — measurement stays possible before the factory can run load
- b: Load runs wait until the factory can run them — one way of working; blocks tasks 4 to 6 and so Q1 for an unknown time
- recommended: a
- decided: a 2026-12-21 maintainer (chat)

## Tests

- **Unit (`LinkServiceTest`, fake `LinkCache`):** hit → no repository call; absent → 404, no repository call; miss → one
  read, `put` with TTL = min(ttl, expiresAt − now) for a far, a near and a null expiry; expiry already due → no `put`;
  cached link past expiry → 410 on a fixed clock; unparseable → neither cache nor repository; cache empty from an error →
  repository result unchanged.
- **Adapter IT (`RedisLinkCacheIT`, Testcontainers Redis):** round trip of a target containing `|`, `?` and `#`; `PTTL`
  within bounds; absent marker; Redis stopped → empty, no exception, `result=error` counted.
- **App IT (`RedirectCacheIT`, Postgres + Redis containers):** warm hit leaves `hikaricp.connections.acquire` count
  unchanged; negative entry then create then redirect within the shortened TTL (Awaitility).
- **Redis-down IT (its own class, own Redis container and Spring context, `@DirtiesContext`):** stop that container →
  302 from Postgres, `result=error` counted, `/actuator/health` and readiness UP. The singleton Redis in
  `TestcontainersConfiguration` is never stopped, so every other IT keeps it. `LinkApiIT`'s health assertion stays as is.
- **End to end (m5):** `LinkApiIT` creates a link expiring in 2 s, redirects (302, cache warm), waits, redirects (410).
- **Time zones (T3):** G1 once with `TZ=Europe/Athens` instead of `TZ=UTC`; TTLs and expiry use `Instant` only.
- **Architecture:** the two new ArchUnit rules plus the existing probe that an empty rule fails.
- **Stack:** G3 smoke unchanged (its unknown-code 404 now also passes through the absent marker); G4 with the new panel.

## Rollout / rollback

No flag: stages are successive states of main, and v1 is re-run from `releases/2026.12.1/` (design §12.1). Rollback of a
bad v2 build is a revert of the task PR, or starting the v1 train. With Redis stopped or removed, link-service keeps
serving from Postgres (Q3 a). Deploy impact: `releases/compose.template.yml` and `.github/workflows/stack.yml` reach the
next train job without a release (spec-rules §7).

## Spec and doc impact

- `.specs/domains/link-service/design.md`: Stack (data-redis), Behaviour (`resolve` without a transaction, cache),
  Config (`app.cache.*`, `spring.data.redis.*`, `REDIS_HOST`); `requirements.md`: new redirect-block rows for the cache,
  retired with the block at v3.
- `.specs/domains/releases/design.md` and `requirements.md`: compose budget with Redis, `COLIMA_PROFILE`, `stack.yml` CI workflow
  (resolves Drift D8).
- `.specs/system/data-flows.md`: flow 2 replaced by the sequence above; D8 marked RESOLVED.
- `.specs/system/architecture.md`: master diagram and component registry gain `redis`.
- `.specs/steering/decisions.md`: rows D-V2-1 to D-V2-5 for Q2, Q5, Q6, Q8 and Q9 (written with this spec); a row for Q1 in task 6; Q3, Q4 and Q7 live in ADR 0005.
- `docs/adr/0005-*.md` (new); `releases/README.md`, `README.md` (results and stage table).
