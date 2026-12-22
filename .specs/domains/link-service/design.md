# link-service — Design (as-built)

> Path `services/link-service/`, version `1.0.1` (`.release-please-manifest.json:1`), grounded on `f16df91` 2026-12-20.
> Decisions: [ADR 0002 302 redirect](../../../docs/adr/0002-302-redirect.md),
> [ADR 0003 JdbcClient and INSERT ... ON CONFLICT](../../../docs/adr/0003-jdbc-insert-on-conflict.md).

## Stack

Java 25, Spring Boot 4.2.0 (webmvc, validation, actuator, jdbc, flyway), Micrometer Prometheus registry, Postgres
driver (`services/link-service/pom.xml:18-53`). Tests: JUnit 5 examples, Testcontainers Postgres, ArchUnit, and jqwik
properties for the base62 round trip and the alias and URL-length rules of `ShortCode` and `TargetUrl`
(`services/link-service/pom.xml:55-89`). Image: multi-stage, layered jar, Temurin 25 JRE, non-root
(`services/link-service/Dockerfile:3-25`).

## Behaviour

Hexagonal: `domain/` (no framework), `application/` (use cases, ports), `adapter/in/web`, `adapter/out/persistence`,
`config/`, enforced by `services/link-service/src/test/java/org/poc/urlshortener/link/ArchitectureTest.java:20-44`.
The create and redirect sequences are flows 1 and 2 in [`system/data-flows.md`](../../system/data-flows.md).

- `LinkService.create` (`services/link-service/src/main/java/org/poc/urlshortener/link/application/LinkService.java:35-61`):
  the transaction boundary. Checks expiry, builds `TargetUrl`, then inserts an alias once (conflict → 409) or a
  generated code up to `MAX_CODE_ATTEMPTS` = 5 times (all conflict → 503).
- `LinkService.resolve` (`services/link-service/src/main/java/org/poc/urlshortener/link/application/LinkService.java:63-70`):
  read-only transaction; lenient `ShortCode.parse`, lookup, then `Link.resolve(now)` throws on expiry.
- `TargetUrl.of` (`services/link-service/src/main/java/org/poc/urlshortener/link/domain/TargetUrl.java:11-45`): the
  trust boundary for target URLs.
- `ShortCode.generated` / `alias` / `parse` (`services/link-service/src/main/java/org/poc/urlshortener/link/domain/ShortCode.java:19-41`).
- `Base62.encode` / `decode` (`services/link-service/src/main/java/org/poc/urlshortener/link/domain/Base62.java:10-34`).
- `JdbcLinkRepository.insert` uses `ON CONFLICT DO NOTHING` so a conflict leaves the transaction usable
  (`services/link-service/src/main/java/org/poc/urlshortener/link/adapter/out/persistence/JdbcLinkRepository.java:25-38`).
- `SequenceIdGenerator.nextId` reads `nextval('link_id_seq')`
  (`services/link-service/src/main/java/org/poc/urlshortener/link/adapter/out/persistence/SequenceIdGenerator.java:16-19`).
- `ApiExceptionHandler` maps domain failures to ProblemDetail 400/409/404/410/503
  (`services/link-service/src/main/java/org/poc/urlshortener/link/adapter/in/web/ApiExceptionHandler.java:26-56`).

## Public interface

- **REST**: `POST /api/links` `{url, alias?, expiresAt?}` → 201 `{code, shortUrl, expiresAt}` + `Location`
  (`services/link-service/src/main/java/org/poc/urlshortener/link/adapter/in/web/LinkController.java:24-30`);
  `GET /{code}` with code `[A-Za-z0-9_-]{4,32}` → 302 `Location`
  (`services/link-service/src/main/java/org/poc/urlshortener/link/adapter/in/web/RedirectController.java:19-22`).
  No OpenAPI file; the contract is the design spec table (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:83-92`)
  and the requirements here.
- **Internal**: actuator `health` (liveness, readiness = readinessState + db) and `prometheus`
  (`services/link-service/src/main/resources/application.yml:14-32`). Closed at the edge.
- **gRPC / messaging**: none in v1 (contracts wait for v3, ADR 0004).

## Data

Postgres DB `links`, owned by this service; Flyway migrations in `services/link-service/src/main/resources/db/migration/`.
`V1__create_links.sql`: table `links` (short_code PK varchar(32), target_url varchar(2048), origin, created_at,
expires_at) and sequence `link_id_seq` from 238328 = 62^3, so the first generated code has 4 characters
(`services/link-service/src/main/resources/db/migration/V1__create_links.sql:1-8`). Rows are written once, never updated.

## Config / ports

- `app.public-base-url` (env `PUBLIC_BASE_URL`, default `http://localhost:8080`): must be absolute with a host, checked
  at startup; builds `shortUrl` and the own-host check
  (`services/link-service/src/main/java/org/poc/urlshortener/link/config/LinkProperties.java:9-26`).
- Datasource from `SPRING_DATASOURCE_*` env, set by compose (`releases/compose.template.yml:24-29`).
- Graceful shutdown; Tomcat MBean registry on for thread gauges; log pattern carries traceId/spanId (empty in v1: no
  tracing dependency, `README.md:133-134`) (`services/link-service/src/main/resources/application.yml:8-36`).
- Container budget: 512 MiB, 2 CPUs, `MaxRAMPercentage=75` (`releases/compose.template.yml:29-31`). The v1 knee
  (about 12.7k req/s) was the 512 MiB limit (`releases/README.md:53-56`).

## Drift register (local)

- Generated codes skip the reserved-word check (first clash at id about 8.1e8): a recorded shortcut
  (`services/link-service/src/main/java/org/poc/urlshortener/link/domain/ShortCode.java:20`).
- Own-host check is a string compare (IP literals and other names pass): a recorded shortcut
  (`services/link-service/src/main/java/org/poc/urlshortener/link/domain/TargetUrl.java:40`).
- `GET /internal/links/{code}` from the design is not built: system D5.
