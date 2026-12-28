# releases — Design (as-built)

> Paths `releases/`, `scripts/`, `load/`, `observability/`, `docs/load/`, `.github/`, `release-please-config.json`,
> `.release-please-manifest.json`. No version of its own; trains are named `<YYYY.MM.N>`. Grounded on `f16df91` 2026-12-20.
> Decisions: [ADR 0001 monorepo with per-component releases and trains](../../../docs/adr/0001-monorepo-with-release-trains.md),
> [ADR 0004 contracts wait for v3](../../../docs/adr/0004-contracts-deferred-to-v3.md).

## Stack

Docker Compose (project name fixed to `url-shortener`), bash scripts, k6 2.4, Prometheus 3, Grafana 13,
postgres-exporter, cAdvisor, GitHub Actions, release-please, Dependabot.

## Behaviour

Flows 3 (release) and 4 (load run) in [`system/data-flows.md`](../../system/data-flows.md).

- **Stack control.** `scripts/stack-up.sh local` builds the link-service image from the working tree (tag `local`) and
  starts `releases/compose.template.yml`; `scripts/stack-up.sh <train-dir>` starts that train's own compose copy with its
  `train.env` (`scripts/stack-up.sh:5-13`). `scripts/stack-down.sh` stops the project and keeps volumes
  (`scripts/stack-down.sh:2-4`).
- **Compose budget.** Fixed CPU and memory per container so stages compare: postgres 1 CPU / 512 MiB, link-service
  2 / 512 MiB, edge 1 / 64 MiB; ports on 127.0.0.1; healthchecks gate `depends_on`
  (`releases/compose.template.yml:13-14`, `releases/compose.template.yml:30-31`, `releases/compose.template.yml:50-51`).
  The observability profile adds Prometheus, Grafana, postgres-exporter and cAdvisor
  (`releases/compose.template.yml:57-138`).
- **Smoke.** `scripts/smoke.sh` checks create, redirect, 404, alias 409 and the closed paths through the edge
  (`scripts/smoke.sh:13-32`). `scripts/obs-check.sh` checks Prometheus targets, Grafana health and the four dashboard
  uids (`scripts/obs-check.sh:10-23`).
- **Release.** On push to main, release-please keeps a release PR per component (only `services/link-service` today).
  Its merge tags `link-service-v<semver>`; the image job refuses an existing tag, then builds and pushes amd64 + arm64 to
  GHCR; the train job follows (`.github/workflows/release-please.yml:8-75`, `release-please-config.json:1-11`).
- **Train.** `scripts/cut-train.sh` creates `releases/<YYYY.MM.N>/` with `train.env` (released versions), a compose copy
  and an edge copy (`scripts/cut-train.sh:5-15`). `train.yml` smoke-tests it in CI and opens the train PR
  (`.github/workflows/train.yml:25-56`). Setting `STAGE=vN` in a train PR marks a milestone
  (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:163`); 2026.12.1 is the v1 milestone
  (`releases/2026.12.1/train.env:1-2`).
- **Load suite.** `load/lib.js` defines five open-model tests (ramping arrival rate): load, stress, breakpoint (aborts at
  p95 > 50 ms or > 1% failures), spike and soak (`load/lib.js:20-51`); 100:1 redirect to create, key popularity
  `floor(1000 * r^3)` (`load/lib.js:63-74`). `scripts/load.sh` runs k6 in a container on the compose network, queries
  Prometheus for the knee and validity, takes Grafana screenshots and appends one journal entry
  (`scripts/load.sh:45-56`, `scripts/load.sh:95-112`, `scripts/load.sh:178`).
- **CI.** `ci.yml` runs G1 on PRs and push to main, uploads test reports on failure (`.github/workflows/ci.yml:3-38`).
  Dependabot bumps maven, actions, the link-service base image (no Java majors) and the compose template weekly
  (`.github/dependabot.yml:1-45`).

## Public interface

- **train.env keys**: `LINK_SERVICE`, `STAGE`, `COMPOSE_PROFILES`, `EDGE_CONF`, `OBS_DIR` (`releases/2026.12.1/train.env:1-5`);
  later stages add one key per component.
- **Image names**: `ghcr.io/natsaros7/url-shortener-<svc>:<semver>`, public, never overwritten
  (`.github/workflows/release-please.yml:50-64`).
- **Script CLIs**: `stack-up.sh <train-dir|local>`, `stack-down.sh`, `smoke.sh [base-url]`, `obs-check.sh`,
  `load.sh load|stress|breakpoint|spike|soak` with `K6_SCALE`, `K6_CPUS`, `TARGET_RPS`, `NOTE` (`scripts/load.sh:2`).
- **Grafana dashboards**: uids `jvm`, `k6`, `postgres`, `url-shortener-overview` (`scripts/obs-check.sh:21-22`).

## Data

- Volumes `pgdata` and `promdata`, kept by `stack-down.sh` (`releases/compose.template.yml:140-142`).
- Load journal `docs/load/README.md` (append-only) and screenshots in `docs/load/img/`; results table and VM budget in
  `releases/README.md`.

## Config / ports

Ports are in the component registry of [`system/architecture.md`](../../system/architecture.md). Credentials are
`${PG_USER:-links}` / `${PG_PASSWORD:-links}` local defaults (`releases/compose.template.yml:9-10`). `load.sh` is macOS +
Colima only (`scripts/load.sh:2`). The measured VM sizes are in `releases/README.md:10-14`.

## Drift register (local)

- smoke.sh ignores STAGE and the train job passes no `train.env`: system D2.
- Third-party images in trains are mutable tags: system D4.
- Root `pom.xml` bumps: a guard test fails until a `fix(deps)` marker commit lands (not automatic; commit type unchecked): system D6.
- CI runs only G1: system D8.
- cAdvisor is root-equivalent on the Docker host; local observability profile only, a recorded shortcut
  (`releases/compose.template.yml:122`).
- A second train cut in one month before the first merges collides on N, a recorded shortcut (`scripts/cut-train.sh:7`).
