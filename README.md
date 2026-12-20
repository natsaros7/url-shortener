# url-shortener

A system-design lab: a URL shortener that grows in measured stages, from one service toward CQRS and events. Each stage is a
release train with a load-test result next to it, and each stage records what broke first and why.

## What it demonstrates

- A classic interview problem as a hexagonal Spring Boot service, built test first, with ArchUnit, Testcontainers
  (real Postgres, no H2) and an 85% line-coverage floor.
- A monorepo with per-component versions, release-please, immutable images and release trains that pin a whole stack,
  so an old stage can be started again and measured on the same machine.
- Load numbers that are measured, with validity rules: a run that cannot prove its knee is kept in the journal, marked
  INVALID, and is not used.

## Architecture

```mermaid
flowchart LR
    client([client]) -->|":8080"| edge["edge (nginx)"]
    edge -->|"POST /api/links, GET /code"| link["link-service<br/>(Spring Boot)"]
    link --> pg[("Postgres")]
    subgraph obs["profile: observability"]
        prom[Prometheus] --> graf[Grafana]
        pgexp["postgres-exporter"]
        cadv[cAdvisor]
    end
    prom -.->|scrapes| link
    prom -.->|scrapes| pgexp
    pgexp -.-> pg
    prom -.->|"scrapes (container CPU, memory)"| cadv
    k6["k6 (load suite)"] -.->|remote write| prom
```

The edge is present from v1 so public URLs do not change between stages. `/internal/*` is not routed through it.
Compose binds every port to `127.0.0.1`.

## Stages

Each stage is designed against what broke in the one before, then re-runs the same k6 suite for a before/after comparison.

| Stage | Theme | Built | What is measured | Result |
|---|---|---|---|---|
| v1 | Baseline | link-service only: create and redirect, Postgres, sequence IDs, nginx edge | Redirect req/s before p95 passes 50 ms, and the resource that saturates | Stress test on a local build (6 CPU VM): valid up to 8,000 req/s, zero failed requests. Breakpoint on train `2026.12.1` (10 CPU VM): knee about 12.7k req/s from one valid run (p95 1.3 ms just before it), set by link-service's 512 MiB memory limit. Details in [`releases/README.md`](releases/README.md) |
| v2 | Cache | Redis cache-aside on redirect, TTL, negative caching of unknown codes | Hit ratio, p95 against v1, same 512 MiB budget | planned |
| v3 | Read split (CQRS) | redirect-service with its own Redis read model, fed by `LinkCreated` through a transactional outbox and Kafka | p95 with link-service throttled; lag from create to redirectable | planned |
| v4 | Analytics | `LinkClicked` events, batched consumer, exact counts under redelivery | Redirect p95 with analytics on; consumer lag; counts under forced redelivery | planned |
| v5 | ID ranges | link-service leases blocks of IDs, two instances | Create throughput with 1 vs 2 instances; no duplicate codes | planned |

These numbers come from one machine (a Colima VM on a laptop). They are for comparing stages with each other, not a claim
about absolute capacity.

What broke first in v1: memory. At the knee link-service reached its 512 MiB container limit and the kernel OOM-killed it.
Nothing else was at its limit: link-service CPU was 1.71 of 2 cores, Postgres 0.85 of 1, Hikari at most 5 of 10
connections and Tomcat at most 8 of 200 threads. An earlier finding, fixed before the baseline, was in the edge: without upstream `keepalive`, nginx opened a TCP connection
per request, and at 1,000 req/s 29.4% of requests failed.

What v2 will test. A Redis cache-aside on redirect, at the same 512 MiB budget. Postgres at 0.85 of 1 core at the v1
knee is the likely next limit once memory is out of the way. That is an inference: the run ended before Postgres saturated.

## Tech stack

Java 25, Spring Boot 4.2, Maven wrapper, Postgres, Flyway, nginx, Docker Compose, Testcontainers, ArchUnit, JaCoCo,
k6, Prometheus, Grafana, release-please, GitHub Actions.

## Run it

Needs Docker (the project is measured on Colima). One command starts the v1 train, pinned to released images:

```bash
scripts/stack-up.sh releases/2026.12.1
curl -i -H 'Content-Type: application/json' -d '{"url":"https://example.org/docs","alias":"docs-demo"}' http://localhost:8080/api/links
curl -i http://localhost:8080/docs-demo     # 302 with a Location header
scripts/stack-down.sh
```

`stack-down.sh` keeps the volumes, so a second run answers 409 for the `docs-demo` alias: pick another alias, or start
empty with `docker compose -p url-shortener down -v`. Every train and `local` share that Postgres volume.

`POST /api/links` takes `{url, alias?, expiresAt?}` and answers 201 `{code, shortUrl, expiresAt}`, 400 for invalid input
or 409 for an alias that is taken. `GET /{code}` answers 302, 404 for an unknown code or 410 for an expired link.

## Observability and the load suite

```bash
COMPOSE_PROFILES=observability scripts/stack-up.sh local   # stack + Prometheus, Grafana, postgres-exporter, cAdvisor
open http://localhost:3000/d/url-shortener-overview        # Grafana, anonymous viewer
scripts/load.sh load|stress|breakpoint|spike|soak          # K6_SCALE=0.1 for a quick harness check, K6_CPUS=n for more k6 CPUs
```

`local` builds link-service from the working tree. Each run appends an entry to the journal
[`docs/load/README.md`](docs/load/README.md) with its evidence, screenshots and a verdict. The journal's validity rules
decide which runs reach the results table: a run is INVALID if k6 dropped iterations before the knee, the VM was starved
of CPU, or k6 was OOM-killed. The v1 breakpoint runs on train 2026.12.1 used `K6_CPUS=4` in a 10 CPU VM, because with k6 on 2 CPUs every attempt
dropped iterations before the knee.

## Build and test

Java 25 comes from [`.sdkmanrc`](.sdkmanrc) (`sdk env install`). Docker must be running for the Testcontainers tests.

```bash
TZ=UTC ./mvnw -B -ntp clean verify    # unit + integration tests, ArchUnit, coverage floor
```

## Project structure

```
services/link-service/       the v1 service (hexagonal: domain, application, adapter, config), Dockerfile
edge/                        nginx config
releases/                    compose.template.yml, one folder per train, results in README.md
observability/               Prometheus and Grafana provisioning (compose profile)
load/                        k6 scripts
scripts/                     stack-up/down, smoke, load, train cutting
docs/adr/                    architecture decisions
docs/load/                   load journal (append-only)
docs/superpowers/            design spec and plans
```

## Design notes and trade-offs

- 302, not 301. A 301 is cached by browsers, which hides clicks from analytics and keeps serving a changed or expired
  link. 302 costs a request per click. See [ADR 0002](docs/adr/0002-302-redirect.md).
- Generated codes are guessable. Codes are base62 of a sequential ID, so they can be enumerated. That is a known
  trade-off. An optional step is a Feistel permutation over the ID, which scrambles the codes and stays reversible and
  collision-free. It is not built.
- One namespace for aliases and generated codes. One unique `short_code` column. If a generated code is already
  taken by an alias, generation takes the next ID and retries, up to 5 attempts, then answers 503.
- `JdbcClient` and `INSERT ... ON CONFLICT`, not JPA. A failed insert aborts a Postgres transaction, which breaks the
  retry above. See [ADR 0003](docs/adr/0003-jdbc-insert-on-conflict.md).
- Release train layout. See [ADR 0001](docs/adr/0001-monorepo-with-release-trains.md). The contracts module waits for
  the first event, see [ADR 0004](docs/adr/0004-contracts-deferred-to-v3.md).
- The image push and the train job run inside the release-please workflow. Tags and releases created with
  `GITHUB_TOKEN` trigger no other workflow, so a separate tag-triggered workflow would never start.
- No tracing dependencies in v1. There is no cross-service hop to trace. v1 keeps the `traceId` and `spanId` log
  pattern, and v3 adds Micrometer and OpenTelemetry.

## How it is built

v1 was built from a written spec and plan with an agent workflow (the documents are in `docs/superpowers/`). From v2 on,
each stage is specified and built with [Specter](https://github.com/natsaros7/specter).

## Known gaps and next steps

- The soak test was not run at full length and has no result.
- Load numbers come from one laptop VM.
- `scripts/load.sh` works on macOS with Colima only.
- Prometheus data is local to the machine that ran the test.
- The edge has no metrics exporter, so edge errors show up only in k6.
- nginx resolves the upstream once at startup.
- PRs opened by the release-please and train bots show a CI run with 0 jobs until someone approves it. The push CI on `main`
  is the real check.
- Next: v2, the Redis cache, measured against the v1 numbers above.

## License

[MIT](LICENSE)
