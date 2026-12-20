# url-shortener — Architecture

> Grounded on `f16df91` 2026-12-20. Authority: ADRs in [`docs/adr/`](../../docs/adr/). The design spec
> [`docs/superpowers/specs/2026-12-02-url-shortener-design.md`](../../docs/superpowers/specs/2026-12-02-url-shortener-design.md)
> is history. Where this summarises, the source wins.

## Overview

A public system-design lab: a URL shortener grown in measured stages (v1 baseline, v2 cache, v3 CQRS read split,
v4 analytics events, v5 ID ranges), each stage a release train with a load-test result
(`docs/superpowers/specs/2026-12-02-url-shortener-design.md:111-122`). v1 is built: one hexagonal Spring Boot service
(link-service) on Postgres, behind an nginx edge, run with Docker Compose. Trains pin released images so an old stage
can be started again and measured on the same machine (`docs/adr/0001-monorepo-with-release-trains.md:1-4`).

## Domain map

| Domain | Kind | Responsibility | Spec |
|---|---|---|---|
| link-service | deployable | Creates short links and redirects them; owns the `links` table | [`domains/link-service/`](../domains/link-service/design.md) |
| edge | config only (nginx) | The public URL surface: what is routed and what is closed | [`domains/edge/`](../domains/edge/design.md) |
| releases | delivery and measurement | Trains, compose stack, observability, load suite, scripts, CI and release automation | [`domains/releases/`](../domains/releases/design.md) |

Planned, not domains yet: redirect-service and contracts (v3, ADR 0004), analytics-service (v4)
(`docs/superpowers/specs/2026-12-02-url-shortener-design.md:55-69`).
Repo-wide build files belong to no domain: parent `pom.xml` (Boot parent, Enforcer, JaCoCo, plugin management),
`.mvn/` + `mvnw` (wrapper), `.sdkmanrc` (JDK 25.0.4-tem).

## Master diagram (protocols, no ports)

```mermaid
flowchart LR
  client([client]) -- HTTP --> edge["edge (nginx)"]
  edge -- "HTTP/1.1 keepalive" --> link["link-service"]
  link -- "SQL (JDBC)" --> pg[("Postgres: links")]
  subgraph obs["compose profile: observability"]
    prom[Prometheus] --> graf[Grafana]
    pgexp[postgres-exporter]
    cadv[cAdvisor]
  end
  prom -. "HTTP scrape" .-> link
  prom -. "HTTP scrape" .-> pgexp
  prom -. "HTTP scrape" .-> cadv
  pgexp -. SQL .-> pg
  k6["k6 (load suite)"] -- HTTP --> edge
  k6 -. "Prometheus remote write" .-> prom
  gha["GitHub Actions"] -- "OCI push" --> ghcr[("GHCR images")]
  ghcr -- "OCI pull (pinned tag)" --> link
```

## Component registry (ports and endpoints live here only)

| Component | Path / repo | Stack | Key deps | Ports / endpoints |
|---|---|---|---|---|
| link-service 1.0.1 | `services/link-service/` | Java 25, Spring Boot 4.2 (webmvc, jdbc, flyway, actuator), Micrometer Prometheus | Postgres | 8080 in the compose network (not published); `POST /api/links`, `GET /{code}`, `/actuator/health` (liveness, readiness), `/actuator/prometheus` |
| edge | `edge/nginx.conf`, copied per train | nginx 1.31 alpine-slim | link-service | listens 80; published 127.0.0.1:8080; first path segment `internal` or `actuator` → 404; everything else → link-service |
| postgres | `releases/compose.template.yml` | Postgres 19.0 | volume `pgdata` | 5432 in the compose network; DB `links` |
| prometheus | `observability/prometheus.yml` | Prometheus 3 | link-service, postgres-exporter, cadvisor | 127.0.0.1:9090; remote-write receiver `/api/v1/write` |
| grafana | `observability/grafana/` | Grafana 13, anonymous viewer | prometheus | 127.0.0.1:3000; dashboards `url-shortener-overview`, `jvm`, `k6`, `postgres` |
| postgres-exporter | `releases/compose.template.yml` | postgres-exporter 0.21 | postgres | 9187 in the compose network |
| cadvisor | `releases/compose.template.yml` | cAdvisor 0.61 (digest-pinned) | Docker host | 8080 in the compose network |
| k6 | `load/`, run by `scripts/load.sh` | k6 2.4 in Docker | edge, prometheus | joins network `url-shortener_default`, targets `http://edge:80` |
| Images | GHCR `natsaros7/url-shortener-link-service` | multi-arch (amd64, arm64), public | release-please | tag `<semver>`, never overwritten |
