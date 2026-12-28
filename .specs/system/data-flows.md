# url-shortener — Data Flows and Drift Register

Grounded on `f16df91`, 2026-12-20.

## 1. Create a link

`POST /api/links` through the edge. A custom alias and a generated code share one namespace (ADR 0003).
Evidence: `services/link-service/src/main/java/org/poc/urlshortener/link/application/LinkService.java:35-61`,
`services/link-service/src/main/java/org/poc/urlshortener/link/adapter/out/persistence/JdbcLinkRepository.java:25-38`.

```mermaid
sequenceDiagram
  participant C as client
  participant E as edge (nginx)
  participant L as link-service
  participant P as Postgres
  C->>E: POST /api/links {url, alias?, expiresAt?}
  E->>L: proxy (keepalive)
  L->>L: validate expiresAt, TargetUrl, alias
  alt alias given
    L->>P: INSERT ... ON CONFLICT (short_code) DO NOTHING
    P-->>L: 1 row, or 0 rows (taken)
    L-->>E: 201 {code, shortUrl, expiresAt}, or 409
  else generated code (at most 5 attempts)
    L->>P: SELECT nextval('link_id_seq')
    L->>L: base62(id)
    L->>P: INSERT ... ON CONFLICT DO NOTHING
    P-->>L: 1 row, or 0 rows (retry with the next id)
    L-->>E: 201, or 503 after 5 conflicts
  end
  E-->>C: response
```

## 2. Redirect

`GET /{code}`. Served by link-service in v1 and v2; v3 moves it to redirect-service and deletes it here
(`docs/superpowers/specs/2026-12-02-url-shortener-design.md:164`).
Evidence: `services/link-service/src/main/java/org/poc/urlshortener/link/adapter/in/web/RedirectController.java:19-22`,
`services/link-service/src/main/java/org/poc/urlshortener/link/application/LinkService.java:63-70`.

```mermaid
sequenceDiagram
  participant C as client
  participant E as edge (nginx)
  participant L as link-service
  participant P as Postgres
  C->>E: GET /{code}
  alt first path segment is internal or actuator
    E-->>C: 404 (not proxied)
  else any other path
    E->>L: proxy
    L->>P: SELECT * FROM links WHERE short_code = ?
    P-->>L: row or none
    alt found and not expired
      L-->>E: 302 Location: target
    else unknown or unparseable code
      L-->>E: 404 "Link not found"
    else expired
      L-->>E: 410 "Link expired"
    end
    E-->>C: response
  end
```

## 3. Release: merge → tag → image → train PR

Evidence: `.github/workflows/release-please.yml:3-75`, `.github/workflows/train.yml:25-56`, `scripts/cut-train.sh:4-15`.

```mermaid
sequenceDiagram
  participant N as maintainer
  participant GH as GitHub (main)
  participant RP as release-please job
  participant IMG as image job
  participant TR as train job
  participant R as GHCR
  N->>GH: merge a PR (Conventional Commits)
  GH->>RP: push to main
  RP->>GH: open or update the release PR (services/link-service only)
  N->>GH: merge the release PR
  GH->>RP: push to main
  RP->>GH: tag link-service-v<semver>, GitHub release
  RP->>IMG: release created
  IMG->>R: refuse if the tag exists, else build and push amd64 + arm64
  IMG->>TR: workflow_call
  TR->>TR: cut-train.sh: releases/<YYYY.MM.N>/ (train.env, compose copy, edge copy)
  TR->>R: pull pinned image
  TR->>TR: stack-up.sh <train> and smoke.sh
  TR->>GH: push train/<calver>, open the train PR
  N->>GH: set STAGE=vN for a milestone, merge
```

## 4. Load run → journal

Manual and local; needs the observability profile up. Evidence: `scripts/load.sh:2-15`, `scripts/load.sh:95-112`,
`docs/load/README.md:19-25`.

```mermaid
sequenceDiagram
  participant N as maintainer
  participant S as scripts/load.sh
  participant K as k6 (container)
  participant E as edge
  participant P as Prometheus
  participant G as Grafana
  participant J as docs/load/README.md
  N->>S: load.sh load|stress|breakpoint|spike|soak
  S->>K: docker run (K6_CPUS, 2 GiB, testid)
  K->>E: redirects and creates (100:1, skewed keys)
  K->>P: remote write k6 metrics
  K-->>S: summary and exit code
  S->>P: query knee, drops, VM idle, container metrics
  S->>S: verdict valid, INVALID or UNVERIFIED
  S->>G: grafana-snap.sh screenshots
  S->>J: append one entry
```

## Drift Register

Where docs, code and the people you asked disagree. Severity: 🔴 material (fix or decide) · 🟡 doc staleness · 🟢 informational.
Resolved rows stay, marked **RESOLVED YYYY-MM-DD**.

| # | Sev | Drift | Ground truth | Source to fix | Logged |
|---|---|---|---|---|---|
| D1 | 🟡 | **RESOLVED 2026-12-27.** The header comment now matches the routing. `edge/nginx.conf:1` said only `/api/` and short-code paths reach link-service | `edge/nginx.conf:21` proxies every path except `/internal` and `/actuator` (`edge/nginx.conf:19`); link-service answers other paths with 404 | The comment in `edge/nginx.conf:1` (or narrow the routing) | 2026-12-20 |
| D2 | 🔴 | The design says `smoke.sh` reads STAGE and COMPOSE_PROFILES and checks only the components present (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:161`) | `scripts/smoke.sh:5` only prints STAGE (`scripts/smoke.sh:32`); `.github/workflows/train.yml:35-36` runs it without the train's `train.env`, so a train's STAGE never reaches it. The v4 stats check would never run | `scripts/smoke.sh` and `.github/workflows/train.yml`, before v4 | 2026-12-20 |
| D3 | 🟢 | The design's layout and G3 use `deploy/compose.dev.yml` and smoke the newest train (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:143`, `docs/superpowers/specs/2026-12-02-url-shortener-design.md:183`) | No compose.dev.yml exists; G3 builds the working tree with `scripts/stack-up.sh local` (`CLAUDE.md:11`, `scripts/stack-up.sh:6-9`) | None: the design spec is history; CLAUDE.md wins | 2026-12-20 |
| D4 | 🔴 | Trains pin immutable images (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:164`), so an old stage can be re-measured | Link-service (never overwritten) is immutable; postgres and nginx are mutable tags (`releases/compose.template.yml:6,45`); prometheus, grafana, postgres-exporter and cadvisor are documented as tooling, not pinned by trains (`releases/compose.template.yml:57`) | `releases/compose.template.yml` (pin by digest for future trains), or amend ADR 0001 | 2026-12-20 |
| D5 | 🟢 | The design lists `GET /internal/links/{code}` on link-service (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:89`) | Not in v1 (`services/link-service/src/main/java/org/poc/urlshortener/link/adapter/in/web/RedirectController.java:19`, `services/link-service/src/main/java/org/poc/urlshortener/link/adapter/in/web/LinkController.java:24`); the design gives no stage, presumably v3 | The v3 stage spec | 2026-12-20 |
| D6 | 🟡 | **MITIGATED 2026-12-28.** A root `pom.xml` change fails G1 and CI (`ParentPomMarkerTest`) until `services/link-service/parent-pom.sha256` is updated; that marker commit, committed as `fix(deps)`, releases link-service. The release is not automatic; the test cannot check the marker commit's type (a `chore` marker skips the release). Hazard it guards: dependency bumps in the root `pom.xml` (Boot parent `pom.xml:6-10`, plugin versions) never produce a new link-service image | release-please watches `services/link-service` only (`release-please-config.json:4-9`) and has no option for a path outside it; Maven bumps commit as `fix(deps)` (`.github/dependabot.yml:7-9`) | For automatic releases: move the shared versions into `services/link-service/pom.xml`, to look at again after v2 | 2026-12-20 |
| D7 | 🔴 | **RESOLVED 2026-12-20** (`CLAUDE.md:11-12` now ends `rc=$?; scripts/stack-down.sh; exit $rc`). Hazard: G3 and G4 in `CLAUDE.md:11-12` (`a && b; c`) exit with `scripts/stack-down.sh`'s status, so a failed smoke or obs-check exits 0 | spec-rules §7 rows keep the gate's status (`rc=$?; ...; exit $rc`) | `CLAUDE.md:11-12`, in a separate small PR right after setup (agreed 2026-12-20) | 2026-12-20 |
| D8 | 🟡 | Hazard: CI runs only G1; G3 and G4 never run in CI | `.github/workflows/ci.yml:28-29`; the train job smokes a stack only after a release (`.github/workflows/train.yml:31-36`), so edge, compose and script changes merge without a stack check in CI | `.github/workflows/ci.yml` (add a stack-smoke job), or record the choice in `steering/decisions.md` | 2026-12-20 |
