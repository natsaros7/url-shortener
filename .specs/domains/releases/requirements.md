# releases — Requirements (as-built)

What the delivery and measurement tooling does today, with evidence. Source: design spec §6, §8 and §10
(`docs/superpowers/specs/2026-12-02-url-shortener-design.md:111-166`, `docs/superpowers/specs/2026-12-02-url-shortener-design.md:185-193`) and ADR 0001.

## Stack control and checks

| ID | Capability | Evidence |
|---|---|---|
| [REQ-REL-01] | `stack-up.sh local` builds link-service from the working tree and starts the template stack, waiting for health | `scripts/stack-up.sh:6-9` |
| [REQ-REL-02] | `stack-up.sh <train-dir>` starts a train from its own compose copy and `train.env`, so an old stage runs again with its pinned images | `scripts/stack-up.sh:10-12`, `README.md:67-74` |
| [REQ-REL-03] | `stack-down.sh` stops the stack under the fixed project name and keeps volumes | `scripts/stack-down.sh:2-4` |
| [REQ-REL-04] | postgres, link-service and edge have fixed CPU and memory limits, the observability containers memory limits only (a train keeps the template as it was when cut); ports bind to 127.0.0.1; services wait on healthchecks | `releases/compose.template.yml:13-14`, `releases/compose.template.yml:30-35`, `releases/compose.template.yml:46-55`, `releases/compose.template.yml:70`, `releases/compose.template.yml:92`, `releases/compose.template.yml:111`, `releases/compose.template.yml:132`, `scripts/cut-train.sh:12` |
| [REQ-REL-05] | `smoke.sh` checks through the edge: create 201, redirect 302 with the right `Location`, unknown 404, alias 201 then 409, and 404 on `/internal` and `/actuator` paths | `scripts/smoke.sh:13-32` |
| [REQ-REL-06] | The observability profile runs Prometheus (scrapes link-service, postgres-exporter, cAdvisor; accepts k6 remote write) and Grafana (anonymous viewer, four provisioned dashboards); `obs-check.sh` fails if a target is down, Grafana is unhealthy or the dashboard set differs | `releases/compose.template.yml:57-102`, `observability/prometheus.yml:4-13`, `scripts/obs-check.sh:10-23` |

## Release and trains

| ID | Capability | Evidence |
|---|---|---|
| [REQ-REL-07] | Each component has its own version and changelog from Conventional Commits; a merged release PR tags `<component>-v<semver>` | `release-please-config.json:1-11`, `.github/workflows/release-please.yml:8-22`, `services/link-service/src/test/java/org/poc/urlshortener/link/ParentPomMarkerTest.java`, `services/link-service/parent-pom.sha256` |
| [REQ-REL-08] | A link-service release builds and pushes a multi-arch image (amd64, arm64) to GHCR and never overwrites an existing tag | `.github/workflows/release-please.yml:24-67` |
| [REQ-REL-09] | After an image push, a train `releases/<YYYY.MM.N>/` is cut with the released versions, a compose copy and an edge copy, smoke-tested in CI, and proposed as a PR | `scripts/cut-train.sh:5-15`, `.github/workflows/train.yml:25-56`, `.github/workflows/release-please.yml:69-75` |
| [REQ-REL-10] | CI builds and verifies (G1) every PR and every push to main, and keeps test reports when it fails | `.github/workflows/ci.yml:3-38` |
| [REQ-REL-11] | Dependabot proposes weekly grouped minor/patch bumps for Maven, Actions, the link-service base image (no Java majors) and the compose template | `.github/dependabot.yml:1-48`; the Maven entry's `commit-message` (`fix(deps)`) at `.github/dependabot.yml:7-9` |

## Measurement

| ID | Capability | Evidence |
|---|---|---|
| [REQ-REL-12] | The load suite offers load, stress, breakpoint, spike and soak as ramping arrival-rate tests; breakpoint aborts at p95 > 50 ms or > 1% failed requests; `K6_SCALE` shortens a run | `load/lib.js:7`, `load/lib.js:20-51` |
| [REQ-REL-13] | The workload is 100:1 redirect to create over 1,000 seeded links with popularity `floor(1000 * r^3)` | `load/lib.js:53-74`, `releases/README.md:12` |
| [REQ-REL-14] | Each load run appends one journal entry with a verdict: INVALID when k6 dropped iterations before the knee, the VM idle fell under 15%, k6 was OOM-killed or k6 exited with a code other than 0, 99 or 137; UNVERIFIED when evidence is missing; else valid | `scripts/load.sh:95-108`, `scripts/load.sh:103-105`, `scripts/load.sh:178`, `docs/load/README.md:19-25` |
| [REQ-REL-15] | k6 runs in a container with its own CPU (`K6_CPUS`, above 0) and 2 GiB memory, outside the stack budget | `scripts/load.sh:10-11`, `scripts/load.sh:45`, `releases/README.md:16-18` |
