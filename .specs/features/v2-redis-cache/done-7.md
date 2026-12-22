# Pass list: v2-redis-cache task 7 (cache port and Redis adapter)

Source: `.specs/features/v2-redis-cache/{requirements,design,tasks}.md` at the base, as given in the brief. I could not
open the repository from this seat, so these checks come from the spec alone. I found no contradiction between the spec
and shipped code that I could cite with `path:line`, so this report has no `## Decision needed` section.

Paths below are under `services/link-service/src/{main,test}/java/org/poc/urlshortener/link/` unless stated.

## Acceptance checks

### Port and lookup result ([REQ-CACHE-07], [REQ-CACHE-02], [REQ-CACHE-04])

1. `application/port/out/LinkCache.java` exists as an interface with exactly these methods:
   `Optional<CachedLink> get(ShortCode)`, `void put(ShortCode, TargetUrl, Instant expiresAt, Duration ttl)` and
   `void putAbsent(ShortCode, Duration ttl)`. Its contract (Javadoc) says that empty means a miss **or** a Redis error.
   [REQ-CACHE-07]
2. `application/port/out/CachedLink.java` is a `sealed` type that permits exactly two records:
   `Found(TargetUrl target, Instant expiresAt)` (a null `expiresAt` means no expiry) and `Absent()`. It sits in
   `application`, not in `domain`. [REQ-CACHE-07] [REQ-CACHE-04]
3. No new or changed file under `..domain..` or `..application..` imports `org.springframework.data.redis..`,
   `io.lettuce..` or anything under `..adapter..`. [REQ-CACHE-07]

### Redis adapter ([REQ-CACHE-07], [REQ-CACHE-02], [REQ-CACHE-04], [REQ-CACHE-08])

4. `adapter/out/cache/RedisLinkCache.java` implements `LinkCache` on `StringRedisTemplate`. It imports nothing from
   `adapter.out.persistence` or any other `adapter.out.*` slice, and nothing from `adapter.in`. [REQ-CACHE-07]
5. Every key is `"link:" + <code value>`, with no other prefix or suffix. [REQ-CACHE-02] [REQ-CACHE-04]
6. `put` writes the value `<expiresAt epoch millis, or 0 when expiresAt is null>|<target URL>`. `get` splits on the
   **first** `|` only, so a URL that contains `|` comes back intact. `0` decodes to a `Found` with a null `expiresAt`.
   [REQ-CACHE-02]
7. `putAbsent` writes the literal value `-`, and `get` maps `-` to `CachedLink.Absent`. [REQ-CACHE-04]
8. `put` and `putAbsent` set the value and its expiry in one command (`SET key value PX <ttl ms>`, for example
   `opsForValue().set(key, value, ttl)`). A separate `SET` followed by `EXPIRE`/`PEXPIRE` fails this check, and so does
   a write with no expiry. [REQ-CACHE-02] [REQ-CACHE-04]
9. All three methods catch `DataAccessException`: `get` returns `Optional.empty()`, `put` and `putAbsent` return
   normally, and no such exception reaches the caller. [REQ-CACHE-08] (error outcome; the design row cites
   [REQ-CACHE-06])
10. Failure logging follows the design row: the first failure logs at WARN, then at most one WARN per 10 s, carrying the
    count of failures since the last line. There is no WARN per failed call. (Design, `RedisLinkCache` row; [REQ-CACHE-08])

### Counter ([REQ-CACHE-08])

11. The adapter registers a Micrometer counter that the Prometheus registry exports as `link_cache_requests_total`
    (meter name `link.cache.requests`, or another name that renders to exactly that series), with a single tag `result`.
12. On `get`, a `Found` increments `result=hit`, an `Absent` increments `result=negative_hit`, and a missing key
    increments `result=miss`. Each failed Redis call (`get`, `put` or `putAbsent`) increments `result=error` exactly once.
    A successful `put` or `putAbsent` increments nothing. No `result` value outside these four exists.

### Build and test wiring ([REQ-CACHE-07], [REQ-CACHE-02], [REQ-CACHE-06])

13. `services/link-service/pom.xml` adds `spring-boot-starter-data-redis` with no explicit version (Boot-managed) and
    adds no Jedis or Redisson. It adds no test dependency beyond what Boot already manages (design: "verify in task 7").
    [REQ-CACHE-07] (Q4 a)
14. `TestcontainersConfiguration` gains a Redis `GenericContainer` bean with a pinned image tag, exposing 6379,
    annotated `@ServiceConnection(name = "redis")`. The existing Postgres container bean is unchanged.
15. `application.yml` sets `management.health.redis.enabled: false`. The readiness group stays `readinessState,db`
    (unchanged lines). [REQ-CACHE-06] (named in the task)

### `RedisLinkCacheIT` (Testcontainers Redis) ([REQ-CACHE-02], [REQ-CACHE-04], [REQ-CACHE-08])

16. A round-trip test: `put` a target containing `|`, `?` and `#` with a non-null `expiresAt` (millisecond precision),
    then `get`. It asserts a `Found` with an equal target and an equal `expiresAt`. A second case does the same with a
    null `expiresAt`.
17. `should_setTtl_when_put` reads `PTTL link:<code>` after `put` and asserts it is greater than 0 and at most the
    requested ttl. [REQ-CACHE-02], as named in its Acceptance.
18. An absent-marker test: after `putAbsent`, `get` returns `Absent` and `PTTL` is greater than 0 and at most the
    negative ttl. The raw value at `link:<code>` is asserted to be `-`. [REQ-CACHE-04]
19. At least one test reads the raw stored string through the template and asserts the key `link:<code>` and the value
    format of check 6.
20. A test for a key that was never written asserts `Optional.empty()` and a `result=miss` increment.
21. Tests assert the increments of `result=hit` and `result=negative_hit` through the `MeterRegistry`.
22. An unavailable-Redis test: `get` returns empty, `put` and `putAbsent` throw nothing, and `result=error` grows by
    one per call. The test must **not** stop the singleton Redis from `TestcontainersConfiguration` (design, Tests:
    "never stopped"). It uses its own container, or a template aimed at an unreachable endpoint. It sets its own short
    command timeout rather than waiting on Lettuce's 60 s default.

### Scope and guarded files ([REQ-CACHE-07], [REQ-CACHE-15])

23. `ArchitectureTest.java` does not appear in the diff. The two REQ-CACHE-07 rules it already holds pass in G1 with
    the new `adapter/out/cache` package present.
24. The cache is not wired in. The diff does not touch `application/LinkService.java`, `config/LinkServiceConfig.java`,
    `LinkServiceTest`, `LinkApiIT` or `MetricsIT`. `resolve` keeps `@Transactional(readOnly = true)`. No
    `CacheProperties`, no `app.cache.*` keys and no `spring.data.redis.timeout`/`connect-timeout`/`host` in
    `application.yml` (all task 9). The only allowed exception is a test-scoped property inside `RedisLinkCacheIT`.
    [REQ-CACHE-15]
25. The diff does not touch `releases/compose.template.yml`, `scripts/*`, `.github/*`, the Grafana dashboard,
    `docs/adr/*` or `.specs/domains|system/*` (tasks 2, 3, 8, 11 and 13).
26. Gates S1 and G1 are green at the reviewed head, as recorded on the orchestrator's gates line.

## Notes for the reviewer (not checks)

- A `PX` of 0 or less is a Redis error. The design makes the use case skip `put` when the TTL is ≤ 0 (task 9). The
  adapter need not guard it, but a guard is not a scope violation.
- The spec does not say how `get` treats a malformed stored value (for example, no `|`). Whatever the builder does, the
  exception must not escape the adapter. Treat any other choice as an advisory, not a blocker.
