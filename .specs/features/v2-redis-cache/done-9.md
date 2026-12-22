# Pass list: v2-redis-cache task 9, Resolve through the cache (carry I3)

Base read: `services/link-service/src/main/java/org/poc/urlshortener/link/application/LinkService.java:63-70`
(`resolve` is `@Transactional(readOnly = true)`, repository only), the task 7 port and adapter
(`application/port/out/LinkCache.java`, `CachedLink.java`, `adapter/out/cache/RedisLinkCache.java`),
`application.yml:25-35` (`management.health.redis.enabled: false`, readiness `readinessState,db`), `domain/Link.java:12-17`
(410 when `!now.isBefore(expiresAt)`), `TestcontainersConfiguration.java:22-26` (singleton Redis with `@ServiceConnection`) and
`application/LinkServiceTest.java`. The spec agrees with the shipped code. No decision is needed.

## Checks

### Transaction boundary and wiring

1. `LinkService#resolve` no longer has `@Transactional(readOnly = true)` and no other transactional annotation. `create`
   keeps its `@Transactional` unchanged (`LinkService.java:35-37` at base). Nothing else in `resolve`'s call path opens a
   transaction: the class has no class-level `@Transactional`, and the cache-aside code does not use `TransactionTemplate`.
   [REQ-CACHE-01] [REQ-CACHE-02]
2. `LinkService` takes a `LinkCache` (the application out-port) and the TTL and negative TTL, as `Duration` values or a
   holder of them. `LinkService` does not import `config.CacheProperties` or any Spring Data Redis or Lettuce type: application
   must not depend on config or Redis, and `ArchitectureTest` stays green under G1. `LinkServiceConfig#linkService` passes
   the `LinkCache` bean and the values from `CacheProperties`. [REQ-CACHE-02] [REQ-CACHE-04]
3. There is a new `config/CacheProperties` record with `@ConfigurationProperties("app.cache")` and fields `ttl` and `negativeTtl`.
   The defaults are 1 h and 5 s (Q5 a), set in the record or in `application.yml` under `app.cache.ttl` and
   `app.cache.negative-ttl`. Both values are validated as positive at startup, in the same style as `LinkProperties`
   (`@Validated` plus a constraint). A test such as `CachePropertiesTest`, in the style of `LinkPropertiesTest`, shows that
   a zero or negative value fails binding. [REQ-CACHE-02] [REQ-CACHE-04] [REQ-CACHE-05]
4. `application.yml` sets `spring.data.redis.host: ${REDIS_HOST:localhost}`, `spring.data.redis.timeout: 50ms` and
   `spring.data.redis.connect-timeout: 200ms`. `management.health.redis.enabled: false` and the readiness group
   `include: readinessState,db` are unchanged. [REQ-CACHE-06]

### Resolve order (design: Redirect path)

5. `ShortCode.parse` runs first. An unparseable code throws `LinkNotFoundException` without calling the cache or the
   repository. Test: `LinkServiceTest#should_notTouchCache_when_codeUnparseable`, which verifies no interactions with the cache and the repository.
   [REQ-CACHE-04]
6. Hit: when `cache.get` returns `Found`, `resolve` returns the cached target and never calls `repository.findByCode`.
   Test: `LinkServiceTest#should_notReadRepository_when_cacheHit`. [REQ-CACHE-01]
7. Expired hit: a `Found` whose `expiresAt` is now or earlier on the injected `Clock` throws `LinkExpiredException`. It is
   checked through `Link#resolve` semantics or the same `!now.isBefore(expiresAt)` rule. The repository is not called.
   Test: `LinkServiceTest#should_throwExpired_when_cachedLinkExpired` on `Clock.fixed`, with a case where `expiresAt == NOW`
   (the boundary) or with `expiresAt` before `NOW`. A `Found` with a null `expiresAt` never expires. [REQ-CACHE-03]
8. Absent: when `cache.get` returns `Absent`, `resolve` throws `LinkNotFoundException` and never calls the repository.
   Test: `LinkServiceTest#should_notReadRepository_when_absentCached`. [REQ-CACHE-04]
9. Miss with a row: `cache.get` is empty, so `resolve` calls `repository.findByCode` exactly once, then calls `cache.put` with
   the code, the target, the link's `expiresAt` and TTL = min(`ttl`, `expiresAt` − now). Test:
   `LinkServiceTest#should_cacheWithTtlBoundedByExpiry_when_miss`, with exact `Duration` assertions for three cases: far
   expiry (TTL = max), near expiry (TTL = `expiresAt` − now) and null expiry (TTL = max, `expiresAt` passed as null).
   [REQ-CACHE-02]
10. Miss with an expired row: when `expiresAt` − now ≤ 0, `put` is not called and the result is still 410
    (`LinkExpiredException`). A test asserts both, for example the existing `should_throwExpired_when_linkExpired` plus
    a `never().put(...)` check, or a new case. [REQ-CACHE-02] [REQ-CACHE-03]
11. Miss with no row: `resolve` calls `cache.putAbsent(code, negativeTtl)` with the configured negative TTL and throws
    `LinkNotFoundException`. Test: `LinkServiceTest#should_cacheAbsent_when_codeUnknown`. [REQ-CACHE-04]
12. Cache empty because of an error: when `get` returns empty, the result is the repository's, unchanged. A unit case
    covers this, per the design's Tests list. `resolve` does not catch or handle Redis exceptions itself, because the port
    contract says it never throws. [REQ-CACHE-06]
13. `create` makes no call on `LinkCache`. A `LinkServiceTest` create case verifies no interactions with the cache mock or
    fake. [REQ-CACHE-06] [REQ-CACHE-15]

### Integration tests

14. `RedirectCacheIT#should_notAcquireConnection_when_cacheHit` uses Postgres and Redis containers through
    `TestcontainersConfiguration`. It creates a link and warms it with one `GET /{code}`. It then reads the
    `hikaricp.connections.acquire` timer count, sends a second `GET /{code}` (302) and asserts the count is unchanged. The
    count comes from the meter registry or `/actuator/prometheus`, not from a sleep or a log line. [REQ-CACHE-01]
15. `RedirectCacheIT#should_redirect_when_negativeTtlPassesAfterCreate` shortens `app.cache.negative-ttl` for the test, for
    example with `@TestPropertySource` or a property in its own context. It then: (a) sends `GET /{code}` for an unused,
    parseable alias and gets 404; (b) creates the link with that alias; (c) uses Awaitility, with `atMost` bounded by the
    shortened TTL plus a small margin, until `GET /{code}` answers 302 with the target in `Location`. Step (b) or an
    assertion between (b) and (c) shows that the marker actually served a 404 after the create, so the test proves the
    bound and does not pass vacuously. [REQ-CACHE-05] [REQ-CACHE-04]
16. `RedisDownIT#should_redirectFromPostgres_when_redisDown` has its own Redis container, separate from the singleton
    `redisContainer` bean in `TestcontainersConfiguration`, which no test stops. It has its own Spring context (its own
    configuration or `@ServiceConnection` to that container) and `@DirtiesContext`. The test creates a link, stops that
    container, and asserts: `GET /{code}` → 302 with the right `Location`; `link_cache_requests_total{result="error"}`
    (or `link.cache.requests` with tag `result=error` in the registry) went up; `/actuator/health` → 200 UP;
    `/actuator/health/readiness` → 200 UP. [REQ-CACHE-06]
17. The Redis-down redirect finishes within a time bound consistent with the 50 ms command timeout. The test or the
    configuration under test does not raise `spring.data.redis.timeout` above the `application.yml` value. A raised
    timeout would hide the hang that REQ-CACHE-06's "exceeds its timeout" covers. [REQ-CACHE-06]

### Nothing else changes

18. Existing test assertions are not changed. In `LinkServiceTest`, `LinkApiIT`, `LinkControllerTest`,
    `RedirectControllerTest`, `MetricsIT`, `LinkServiceApplicationIT` and `JdbcLinkRepositoryIT`, the only allowed edits
    are `LinkService` constructor wiring (for example `service()` in `LinkServiceTest.java:43-45`) and the stubbing or
    setup that wiring needs. No `assert…`, expected status, response text or `verify` line is removed or weakened. The
    `LinkApiIT.java:74-83` health and readiness assertions stay as they are. [REQ-CACHE-15]
19. The diff does not touch the redirect and create controllers, the 302/404/410 mapping and texts ("Link not found",
    "Link expired"), `domain/*`, `edge/`, `scripts/smoke.sh`, `releases/compose.template.yml` (task 8),
    `RedisLinkCache` or `LinkCache` semantics (task 7), the dashboard or `MetricsIT` (task 11), or the `LinkApiIT` expiry
    case (task 10). Any change to one of these is out of scope for task 9. [REQ-CACHE-15]
20. The diff touches no guarded path the task did not plan. `ArchitectureTest.java` is unchanged. Changes to
    `services/link-service/pom.xml` and `config/*` are limited to what checks 2 to 4 need. A new test dependency, if
    one is added, is Boot-managed, for example `awaitility` for check 15, and has no explicit version. [REQ-CACHE-15]

### Gates

21. The orchestrator's S1, G1 and G3 are green at the head. G3 runs `scripts/smoke.sh` unchanged; Redis is not in compose
    until task 8, so this exercises the fail-open path. [REQ-CACHE-06] [REQ-CACHE-15]
