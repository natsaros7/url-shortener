# 0005. link-service caches redirects in Redis, outside the transaction, failing open

- Status: Accepted
- Date: 2026-12-21

## Context

`GET /{code}` is the hot path that the load suite measures. In v1 `LinkService#resolve` is `@Transactional(readOnly = true)`
(`services/link-service/src/main/java/org/poc/urlshortener/link/application/LinkService.java:64`), so every redirect borrows
a Hikari connection and runs one Postgres transaction. The v1 breakpoint shows it: 12,839 commits/s at 12,742 req/s
(`docs/load/README.md#breakpoint-20261203-143417`). A cache lookup placed inside that transaction still pays for the
connection and for `BEGIN`/`COMMIT` on every hit (final v1 review, I3).

The stage v2 adds Redis as a cache-aside on the redirect (the design spec's stage table, `docs/superpowers/specs/2026-12-02-url-shortener-design.md:118`).
The feature is `.specs/features/v2-redis-cache/` (requirements REQ-CACHE-06 and REQ-CACHE-07; design `## Decisions` Q3, Q4 and Q7).

Two rules of the design spec must change for this to work:

- "The use-case method is the transaction boundary (`readOnly` for queries)"
  (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:108`).
- "Readiness = DB, Redis, Kafka" (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:189`).

Per D-SETUP-3 (`.specs/steering/decisions.md`), ADRs in `docs/adr/` are the architecture authority and win over the design
spec, and a change to a stage's architecture needs a new ADR. So the deviations are recorded here, not only in a steering row.

## Options

### Where the cache check sits, and its shape (Q4)

| Option | Why it lost or won |
|---|---|
| `@Cacheable` on `resolve` with `RedisCacheManager` (Spring Cache) | Ordering against the transaction proxy must be set by hand, or every hit still borrows a connection (I3). 404 and 410 are exceptions, so negative caching needs `resolve` to return `Optional`. A per-entry TTL needs a `TtlFunction`. The cache is hidden in a proxy, which hides the very thing the stage demonstrates. Rejected. |
| Out-port `LinkCache` in `application/port/out`, implemented by `adapter/out/cache/RedisLinkCache` on `StringRedisTemplate` (Lettuce, the Boot default client) | The check runs before any transaction, and negative caching, the TTL and the error path are explicit code. The cache is visible to ArchUnit and testable with a fake. Chosen. |
| Out-port with Jedis or Redisson | Boot already ships Lettuce, so no gain. It adds a second client to patch. Rejected. |

### How a Redis failure behaves (Q3)

| Option | Why it lost or won |
|---|---|
| Fail closed: a Redis error answers 503 and Redis is in readiness | A cache outage becomes a full outage of redirects, and the v1 system had no such dependency. Readiness would flap with Redis. Worse availability than v1 for a cache. Rejected. |
| Fail open with a circuit breaker | Avoids the wait during an outage, but adds code or a dependency and one more state to monitor. Too much for a POC; the breaker is kept as README trade-off text only. Rejected for v2. |
| Fail open to Postgres, as in v1 | A failed or timed-out Redis command falls back to the v1 read. The failure is counted, so the outage is visible. Chosen. |

### Transaction boundary and readiness (Q7)

| Option | Why it lost or won |
|---|---|
| Rows in `.specs/steering/decisions.md` only | The deviation from the design spec would have no ADR. An ADR wins over the spec and a row does not (D-SETUP-3). Rejected. |
| ADR 0005 | Records the decision with its options, and the deviations from the design spec. Chosen. |

## Decision

- **The cache is an out-port.** `application/port/out/LinkCache` is implemented in `adapter/out/cache`, by `RedisLinkCache`
  on `StringRedisTemplate` (Lettuce). Domain and application depend on no `org.springframework.data.redis..` or
  `io.lettuce..` type. ArchUnit enforces this (REQ-CACHE-07).
- **Redis failures fall back to Postgres.** A Redis command that fails or exceeds its timeout (50 ms, `spring.data.redis.timeout`)
  makes the redirect read Postgres, as in v1. Each failure is counted as `link_cache_requests_total{result="error"}`
  (REQ-CACHE-06, REQ-CACHE-08). Each call can wait up to the 50 ms command timeout while Redis hangs. That wait is the accepted cost.
- **`create` never calls Redis.** It keeps its v1 transaction and is unchanged (REQ-CACHE-15).
- **Deviation from the design spec, transaction boundary (line 108).** `LinkService#resolve` drops `@Transactional(readOnly = true)`.
  A cache hit opens no transaction and borrows no connection. A miss runs one autocommit `SELECT`. `create` stays transactional
  (`LinkService.java:36`). The design spec's rule stands for `create`.
- **Deviation from the design spec, readiness (line 189).** Redis stays out of readiness and out of health. The readiness group
  stays `readinessState,db` (`services/link-service/src/main/resources/application.yml:31-32`). `management.health.redis.enabled`
  is set to `false` (task 7), so a Redis outage never turns `/actuator/health` or readiness DOWN.

This ADR overrides `docs/superpowers/specs/2026-12-02-url-shortener-design.md` lines 108 and 189 for v2. Other parts of that
spec still apply.

## Consequences

- A warm redirect costs no database connection and no `BEGIN`/`COMMIT`. The v2 measurement can show Postgres off the hot path.
- A Redis outage degrades to the v1 path, with a higher latency during the outage (up to 50 ms per call). It does not
  fail redirects. The failure is visible in the `result="error"` series, not in health.
- Negative caching of unknown codes follows the TTL decisions in the feature spec (D-V2-2): a code created after a cached miss redirects
  within the negative TTL.
- Rollback is a revert of the task PR, or starting the v1 train.
- At v3 the redirect endpoint and this cache are removed from link-service, and redirect-service gets its own Redis read model.
  The port and the adapter shape carry over, and the ArchUnit rule is the fitness function.
