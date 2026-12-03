# URL shortener POC: design

Date: 2026-12-02 · Status: draft for approval · Owner: Nikos Atsaros

## 1. Intent

The first of a series of public system-design POCs on github.com/natsaros7. Each POC takes a classic
interview problem, builds it simply, and grows it in measured stages. It has three jobs, all equal:

- **Showcase:** a visitor sees a growth story backed by numbers, written the way a senior Java architect works.
- **Learn:** feel how the system behaves under load, instead of reciting it.
- **Practice:** every stage answers the interview question "what breaks first, and what do you add?".

It is a separate track from the AWS interview-prep programme, with no deadline.

## 2. Goals, non-goals, anti-goals

**Goals**
- Shorten a URL (optional custom alias, optional expiry); redirect; click counts per link.
- Read-heavy: assume 100:1 reads to writes. The redirect is the hot path: target p95 < 50 ms on a laptop.
- Several services that work together through events, in one monorepo, released independently.
- Each stage is a release train with a k6 result recorded next to it.
- Code the way Nikos codes at work: DDD, hexagonal, TDD, ArchUnit, Testcontainers.

**Non-goals**
- Users, authentication, a UI, link editing.
- Rate limiting (its own POC later).
- Kubernetes/Helm; local runtime is docker compose only.
- Building sharding, multi-region or CDN edge redirects: those are drawn and argued in the README, not built.

**Anti-goals** (failure even if it works)
- A tutorial CRUD app with "microservices" bolted on.
- Numbers in the README that were not measured.
- Any client-specific name, host, package root or ticket from work.
- A stack that makes the Mac crawl: the full compose stays under ~4 GB RAM.

## 3. Constraints

- Public repo `natsaros7/url-shortener`; local path `~/Developer/projects/pocs/url-shortener`.
- Java 25, Spring Boot 4.1.x, Maven wrapper, same baseline as the orderplacement POCs.
- Runs on Colima. GitHub Actions free tier for CI.
- Conventional Commits with scope (scope = component: `contracts`, `link-service`, `redirect-service`, `analytics-service`, `releases`, `build`).

## 4. Approaches considered

| Approach | Trade-off | Verdict |
|---|---|---|
| GitHub org per system, repo per service + releases repo (polyrepo model) | Most realistic; repo boundaries enforce contract discipline. ~5 repos, 5 CIs and a hand-made org per system; visitor clicks through repos | Rejected: the cost buys only polyrepo-ops practice, which is not a goal |
| One mega-repo for all POCs | One pin; each system buried, CI runs everything | Rejected |
| **Monorepo per system with a contracts module, released contracts only, per-service tags, `releases/` trains** | Keeps ~90% of a polyrepo versioning model; one clone; discipline enforced by build rules instead of repo boundaries | **Chosen by Nikos** |
| Modular monolith first (Spring Modulith), extract later | Strong story for some systems | Partly used: v1 is a single service by design; services split out at v3/v4 |

## 5. Architecture

### 5.1 Components (final shape, v5)

```
client ──▶ edge (nginx, :8080) ──POST /api/links──────────▶ link-service ──(outbox)──▶ Kafka: link-events ──▶ redirect-service (read model in Redis)
                               ──GET /{code}──────────────▶ redirect-service ──miss──▶ link-service GET /internal/links/{code}
                               ──GET /api/links/*/stats───▶ analytics-service ◀── Kafka: click-events ◀── redirect-service
```

| Component | Owns | Talks to |
|---|---|---|
| `edge` | nginx config only (no code): path routing, round-robin across link-service instances in v5. Present from v1, so URLs never change between stages. `/internal/*` is not routed. | All services |
| `contracts` | Protobuf messages `LinkCreated` (includes `expiresAt`) and `LinkClicked` (includes `eventId`, UUID); topic-name constants. No `LinkExpired`: expiry is checked at read time and set as the Redis TTL, so no sweep job is needed | Nothing; a plain jar, no transport dependency |
| `link-service` | Links in Postgres `links` DB (write side, source of truth); ID allocation | Publishes `link-events` via transactional outbox |
| `redirect-service` | Redirect read model in Redis | Consumes `link-events`; on miss calls link-service; publishes `click-events` |
| `analytics-service` | Click counts in Postgres `analytics` DB | Consumes `click-events`; serves stats |

### 5.2 Domain (link-service)

- Aggregate `Link`: `ShortCode`, `TargetUrl`, `createdAt`, optional `expiresAt`, `CodeOrigin` (GENERATED | CUSTOM).
- Value objects validate at construction (trust boundary):
  - `TargetUrl`: http/https only, max 2,048 chars, no link back to the shortener's own host.
  - `ShortCode`: base62, 4–16 chars; custom aliases are `[A-Za-z0-9_-]`, 4–32 chars, and a reserved-word list (`api`, `internal`, `actuator`, `stats`).
- Rules: a custom alias is unique (DB unique constraint, mapped to 409); an expired link redirects to 410.
- Generated codes: base62 of a numeric ID. v1–v4 use a Postgres sequence; v5 uses leased ID ranges (§6).
- Aliases and generated codes share one namespace (one unique `short_code` column). If a generated code was already taken by a custom alias, generation moves on to the next ID and retries, up to 5 times, then fails with 503. The test suite covers this case explicitly.
- The public base URL (`app.public-base-url`, default `http://localhost:8080`) is the edge's address. link-service builds `shortUrl` from it, and the "no link back to own host" check uses its host.
- Known trade-off, documented: sequential codes are guessable and enumerable. The README discusses scrambling (e.g. a Feistel permutation over the ID) as an optional step.

### 5.3 API

| Method | Path | Service | Result |
|---|---|---|---|
| POST | `/api/links` `{url, alias?, expiresAt?}` | link-service | 201 `{code, shortUrl, expiresAt}`; 400 invalid; 409 alias taken |
| GET | `/{code}` | link-service (v1–v2), redirect-service (v3+) | 302 `Location`; 404 unknown; 410 expired |
| GET | `/internal/links/{code}` | link-service | 200 link view; 404 (used by redirect-service on miss) |
| GET | `/api/links/{code}/stats` | analytics-service (v4+) | 200 `{code, total, byDay[]}` |

302, not 301: a 301 is cached by browsers, which hides clicks from analytics. The README explains the trade-off.

### 5.4 Inside each service

```
services/<svc>/src/main/java/org/poc/urlshortener/<svc>/
  domain/                 aggregates, value objects, domain events; no Spring, JPA or Kafka imports
  application/            use cases; port/in (use-case interfaces), port/out (repository, publisher, cache)
  adapter/in/web/         controllers, request/response records, error mapping (ProblemDetail)
  adapter/out/persistence repositories mapped to domain; Flyway owns the schema. Each service picks
                          its own persistence tool by data shape (link-service: JdbcClient, see ADR)
  adapter/out/messaging   Kafka producer/consumer, protobuf mapping
  adapter/out/cache       Redis
  config/                 @ConfigurationProperties records (fail fast), wiring
```

- The use-case method is the transaction boundary (`readOnly` for queries). Adapters own no `@Transactional`; no JPA type leaves the persistence adapter; `open-in-view=false`.
- Constructor injection only; records for DTOs and value objects; `final` locals.

## 6. Stages (release trains)

Each stage ends with a train in `releases/` and a k6 run whose numbers go into the README table.

| Train | Stage | Built | Measured | Interview point |
|---|---|---|---|---|
| v1 | Baseline | link-service only: create + redirect, Postgres, sequence IDs | Max redirect req/s before p95 > 50 ms; DB CPU | Where a single DB tops out |
| v2 | Cache | Redis cache-aside on redirect with TTL; negative caching of unknown codes (cache penetration); expiry respected in TTL | Hit ratio, p95 vs v1 | Cache-aside vs read-through, eviction, stampede |
| v3 | Read split (CQRS) | redirect-service with its own Redis read model, fed by `LinkCreated` from link-service's transactional outbox over Kafka; on miss, a 200 ms-timeout call to link-service, then cache | p95 under load with link-service throttled; lag from create to redirectable | Scale reads on their own; eventual consistency right after create |
| v4 | Analytics | redirect-service emits `LinkClicked` fire-and-forget (a lost click is acceptable; documented). analytics-service consumes in batches: in one DB transaction per batch it inserts the event IDs into `processed_event` (`ON CONFLICT DO NOTHING`) and adds only the newly inserted ones to the daily counts. It commits offsets after the DB commit, and purges `processed_event` rows older than 7 days | Redirect p95 unchanged with analytics on; consumer lag; counts exact under a forced redelivery test | Keep writes off the hot path; at-least-once delivery made exactly-once in effect |
| v5 | ID ranges | link-service leases blocks of 1,000 IDs from an `id_block` table (atomic `UPDATE … RETURNING`); two link-service instances in compose | Create throughput with 1 vs 2 instances; no duplicate codes | Many writers without one central counter |
| Paper | Beyond one machine | README section + diagram: sharding by code hash, multi-region active-active reads, CDN edge redirects, 301 for non-tracked links | n/a | The "and at 100x?" follow-up |

Load profile (k6, `load/`, open arrival-rate model): 100:1 redirect-to-create and a Zipf-like key popularity so the cache matters. One suite per train: `load` (steady at target), `stress` (steps past it), `breakpoint` (ramp until p95 > 50 ms or errors > 1%, then abort), `spike` (10x for 30 s) and `soak` (30 min, milestones only). Fixed CPU limits per container, the same in every stage, so numbers compare. Results table: req/s, p50, p95, p99, error rate, machine note. Each stage also records **what broke first and why**, naming the saturated resource with its metric. The next stage is designed against that finding and re-runs the same suite as a before/after.

## 7. Repository layout

```
url-shortener/
  README.md                  what it demonstrates, diagram, trains table with numbers, run it, trade-offs
  CLAUDE.md                  ## Gates table
  pom.xml                    parent: plugin management, Enforcer, JaCoCo, ArchUnit, Testcontainers BOMs
  contracts/                 protobuf + generated Java; buf.yaml
  services/link-service/     each service: own version in its pom, Dockerfile
  services/redirect-service/
  services/analytics-service/
  releases/
    compose.template.yml     the current stack; images ghcr.io/natsaros7/url-shortener-<svc>:${…}
    <calver>/                one train, immutable once merged:
      train.env                CONTRACTS=…, LINK_SERVICE=…, …, STAGE=v1|…|v5 or empty, COMPOSE_PROFILES=…
      compose.yml              copy of the template at the time the train was cut
    README.md                milestone trains → stage → what changed → numbers
  deploy/compose.dev.yml     infra only (Postgres, Redis, Kafka) for local development
  load/                      k6 scripts
  scripts/                   install-contracts.sh, smoke.sh
  docs/adr/                  one ADR per decision; docs/superpowers/{specs,plans}/
  .github/workflows/         ci.yml, release-please.yml, contracts-bump.yml, train.yml
```

Base package `org.poc.urlshortener`, the same style as the orderplacement POCs.

## 8. Versioning and release automation

Nikos does not type versions or edit trains by hand; he merges PRs.

1. **Released contracts only.** Services depend on `contracts` by a fixed released version (a `contracts.version` property), never `${project.version}`. Maven Enforcer `requireReleaseDeps` fails any service build that depends on a SNAPSHOT.
2. **How a released contracts jar is found.** GitHub Packages needs a token even to read public Maven packages, which would break "clone and build" for visitors. Instead `scripts/install-contracts.sh` reads the pinned `contracts.version`, builds `contracts` from the git tag `contracts-v<version>` in a temporary worktree, and installs it into the local Maven repo. CI runs the same script, with `~/.m2` cached. *(Builder's call how the script is wired: Maven profile or a step before `verify`.)*
3. **Per-component versions and tags: release-please** (manifest mode, one package per component). It derives the bump from Conventional Commits touching that folder, opens a release PR with the version and changelog, and on merge creates the tag `<component>-v<semver>`. A service tag triggers a build and push of `ghcr.io/natsaros7/url-shortener-<svc>:<semver>`; images are public.
4. **Consumers follow contracts: `contracts-bump.yml`.** On a `contracts-v*` tag, it opens one PR that sets `contracts.version` in every service pom. CI on that PR proves which consumers still build. This replaces Dependabot for contracts, which cannot see versions that are not in a registry; Dependabot stays for third-party deps and actions.
5. **Trains: `train.yml`.** After any service release, it writes a candidate `releases/<YYYY.MM.N>/` containing `train.env` (the latest released version of every component that exists) and a copy of `compose.template.yml`. It starts that compose in CI and runs `scripts/smoke.sh`. If the smoke test passes, the workflow opens a PR adding the train; if it fails, nothing is pinned.
   - **Smoke checks by stage.** `smoke.sh` reads `STAGE` and `COMPOSE_PROFILES` and checks only the components present: create → redirect always, stats from v4 on.
   - **Compose profiles.** Services that don't exist yet are not started: `redirect` is on from v3, `analytics` from v4.
   - **Milestone trains.** Many trains are cut during a stage. When a stage is finished, Nikos sets `STAGE=vN` in that train's PR, which marks it as the stage's milestone. The milestone trains are the ones listed in `releases/README.md`, and their load-test numbers go into that README in the same PR. Load tests stay manual and local.
   - **Stages are successive states of `main`.** At v3, link-service's redirect endpoint and its cache are deleted, not hidden behind a switch. An earlier stage stays runnable from its own train folder, because that folder pins immutable images and its own compose copy: `docker compose --env-file releases/<v1 train>/train.env -f releases/<v1 train>/compose.yml up`. So v1 can be re-measured on the same machine for a fair comparison.
6. **Contract changes are expand → migrate → contract.** `buf lint` and `buf breaking --against '.git#tag=<last contracts tag>'` run in CI. New fields are optional; a breaking change means a new package version (`…v2`) and at most two live.
7. **Immutable releases.** Tags are never moved; images are never overwritten.

## 9. Quality gates and enforcement

- **TDD:** a failing test comes first for every behaviour. Test names follow `should_doX_when_Y`. `*Test` runs in surefire, `*IT` in failsafe.
- **Integration tests** use real Postgres, Redis and Kafka through Testcontainers (`@ServiceConnection` beans in a shared `@TestConfiguration`). No H2.
- **Test style:** property tests (jqwik) for the base62 codec (round trip) and the value-object validators. Awaitility for async assertions. No test-level `@Transactional`.
- **ArchUnit per service:** domain imports no Spring/JPA/Kafka; adapters don't call each other; no field injection; no `System.out`; no package cycles. `archRule.failOnEmptyShould=true`, plus one probe test proving an empty rule fails.
- **Coverage:** JaCoCo, unit and IT merged, line floor 85% per module.
- **No check that cannot fail:** no `continue-on-error`, no impossible thresholds.

Gates (CLAUDE.md `## Gates`, added before the first code change):

| # | Gate | Command |
|---|---|---|
| G1 | Build + unit + IT + ArchUnit + coverage | `TZ=UTC ./mvnw -B -ntp clean verify` |
| G2 | Contracts | `buf lint contracts && buf breaking contracts --against '.git#tag=<last contracts tag>'` (skipped until the first contracts tag) |
| G3 | Stack smoke | `scripts/smoke.sh` against the newest train folder in `releases/` (before the first train: against `deploy/compose.dev.yml` + locally built images) |

## 10. Ops conventions

- Logs go to stdout, with `traceId`/`spanId` in the pattern.
- Tracing uses Micrometer + OpenTelemetry across HTTP and Kafka.
- Lifecycle: graceful shutdown. Liveness = ping. Readiness = DB, Redis, Kafka. `show-details: never`.
- Compose: ports bound to `127.0.0.1`, healthchecks with `depends_on: service_healthy`, memory limits per container, `${VAR:-default}` credentials. One Postgres container with a database and role per service, created by an init script; Flyway in each service owns its schema.
- Kafka in KRaft mode, single broker.
- Observability profile (`COMPOSE_PROFILES=observability`, added 2026-12-03 at Nikos's request): Prometheus, Grafana (provisioned dashboards, anonymous viewer, `127.0.0.1:3000`), postgres-exporter and cAdvisor. Services expose Micrometer Prometheus metrics on the internal network only (the edge keeps `/actuator` closed), and k6 remote-writes its own metrics, so load, latency and the saturating resource share one timeline. Tracing backends join in v3.
- Dockerfile: multi-stage, layered jar, JRE runtime image, non-root user.

## 11. Profile integration

When v1's train is published, the profile README (`natsaros7/natsaros7`) gets a "System design lab" row in the projects table, and the repo is pinned.

## 12. Calls made after the builder check (Nikos to confirm)

1. Old stages are re-run from their train folders (immutable images + compose copy), not through feature toggles; `main` only moves forward.
2. An nginx `edge` from v1 onward gives one stable entry point and does the v5 load balancing (~10 MB RAM).
3. Click counts are exact: `eventId` in `LinkClicked` + a `processed_event` dedup table, instead of accepting duplicates.
4. `LinkExpired` is dropped before the first contracts tag; expiry is enforced at read time and through the Redis TTL.
5. Aliases and generated codes share one namespace; generation skips taken codes and retries.

## 13. Left to the builder

- The exact k6 VU counts and ramp.
- Redis key schema and TTL values.
- The outbox relay: polling interval, and how batch sizes are tuned.
- Kafka partition count. Default 3; `LinkClicked` is keyed by code.
- How `install-contracts.sh` hooks into the build (§8.2).
