# Project profile

status: active
phase: done
grounded: f16df91 on docs/specter-setup (worktree of main f16df91), 2026-12-20
agent: Claude Code, claude-opus-5-5 (planner subagent), Specter kit 0.14.0

Phase log: 0 (orient) 2026-12-20 → 1 (scan) 2026-12-20 → 2 (domain map) 2026-12-20 → 3 (rounds 1 and 2 answered) 2026-12-20 → 4 approved ("go on") → 5 generated → 6 verified (spec_lint 0 FAIL, --cites 0 FAIL, 5 Mermaid blocks render, tiers --check ok), 2026-12-20.

## Facts

| Fact | Evidence | Confidence | Open question |
|---|---|---|---|
| Layout: single repo, Maven monorepo, one module today (`services/link-service`) | `pom.xml:20-22` | high | |
| Stack: Java 25, Spring Boot 4.2.0 parent, Maven wrapper, Flyway, Postgres JDBC | `pom.xml:9`, `pom.xml:25`, `services/link-service/pom.xml:18-53` | high | |
| JDK: `.sdkmanrc` pins java=25.0.4-tem; Enforcer requires Java [25,); CI uses Temurin 25 | `.sdkmanrc:2`, `pom.xml:187-189`, `.github/workflows/ci.yml:22-25` | high | |
| This Mac's shell default JDK is 17.0.14; 25.0.4-tem is installed in SDKMAN | cmd `java -version`, `ls ~/.sdkman/candidates/java` (2026-12-20) | high | |
| Deployable: link-service, multi-arch image ghcr.io/natsaros7/url-shortener-link-service, multi-stage, JRE runtime, non-root | `services/link-service/Dockerfile:3-25`, `.github/workflows/release-please.yml:58-64` | high | |
| link-service version 1.0.1 (release-please manifest, maven release type, tag `link-service-v<semver>`) | `.release-please-manifest.json:1`, `release-please-config.json:1-11` | high | |
| Public HTTP: `POST /api/links` (201/400/409), `GET /{code}` (302/404/410); errors as ProblemDetail | `services/link-service/src/main/java/org/poc/urlshortener/link/adapter/in/web/LinkController.java:24-30`, `services/link-service/src/main/java/org/poc/urlshortener/link/adapter/in/web/RedirectController.java:19-22`, `services/link-service/src/main/java/org/poc/urlshortener/link/adapter/in/web/ApiExceptionHandler.java:26-49` | high | |
| Internal HTTP: actuator health (liveness/readiness with db) and prometheus only | `services/link-service/src/main/resources/application.yml:14-32` | high | |
| No OpenAPI, proto, AsyncAPI or GraphQL file; contracts module deferred to v3 | `git ls-files` (2026-12-20), `docs/adr/0004-contracts-deferred-to-v3.md:1-12` | high | |
| Data: Postgres DB `links`, table `links` (short_code PK), sequence `link_id_seq` from 62^3; Flyway V1 | `services/link-service/src/main/resources/db/migration/V1__create_links.sql:1-8`, `releases/compose.template.yml:8` | high | |
| Config: `app.public-base-url` from env PUBLIC_BASE_URL (validated at startup); datasource from SPRING_DATASOURCE_* env | `services/link-service/src/main/resources/application.yml:5-6`, `services/link-service/src/main/java/org/poc/urlshortener/link/config/LinkProperties.java:9-17`, `releases/compose.template.yml:24-29` | high | |
| No external config source (no config server, no wiki the code depends on) | `git ls-files` (2026-12-20) | high | |
| Edge: nginx config only, no image or version of its own; 404 for `/internal` and `/actuator`; every other path proxied to link-service with keepalive | `edge/nginx.conf:2-25` | high | |
| A train is a folder `releases/<YYYY.MM.N>/` with `train.env`, a compose copy and an edge copy; cut by script; one train so far (2026.12.1, milestone v1) | `scripts/cut-train.sh:8-15`, `releases/2026.12.1/train.env:1-5` | high | |
| Compose stack: postgres, link-service, edge; observability profile adds prometheus, grafana, postgres-exporter, cadvisor; ports on 127.0.0.1; fixed CPU and memory limits | `releases/compose.template.yml:2-138` | high | |
| Load suite: k6 scripts in `load/`, run by `scripts/load.sh` (macOS + Colima only), each run appends to the journal `docs/load/README.md` | `load/redirect.js:1`, `scripts/load.sh:2-4`, `README.md:145` | high | |
| Architecture rules: ArchUnit per service (domain framework-free, application without adapters, adapters isolated, no field injection, no System.out, no cycles, failOnEmptyShould) | `services/link-service/src/test/java/org/poc/urlshortener/link/ArchitectureTest.java:20-53`, `services/link-service/src/test/resources/archunit.properties:1` | high | |
| Coverage floor: JaCoCo line 85% per module (unit + IT in one exec) | `pom.xml:153-172` | high | |
| Architecture decisions: ADRs in `docs/adr/` (0001-0004, all Accepted 2026-12-03) | `docs/adr/0001-monorepo-with-release-trains.md:1-4` | high | Q3 confirms authority |
| Requirements: no IDs anywhere (no REQ-, FR-, tracker key); the design spec is the requirements source | `git ls-files` + grep (2026-12-20); maintainer answer 2026-12-20 (Q1) | high | |
| Quality gate (project): G1 build+tests+ArchUnit+coverage, G2 n/a until v3, G3 stack smoke, G4 observability check | `CLAUDE.md:9-12` | high | |
| G3 and G4 exited with `scripts/stack-down.sh`'s status (`a && b; c`), so a failed smoke or obs-check exited 0 when stack-down succeeded. RESOLVED 2026-12-20 (D7): the rows now end `rc=$?; ...; exit $rc` | `CLAUDE.md:11-12` | high | Q (round 2) |
| CI: `ci.yml` runs `TZ=UTC ./mvnw -B -ntp clean verify` on every PR and on push to main | `.github/workflows/ci.yml:3-29` | high | |
| CI runs only G1; G3 and G4 never run in CI (the train job's smoke runs only after a release) | `.github/workflows/ci.yml:28-29`, `.github/workflows/train.yml:31-36`; v1 final review (2026-12-20) | high | |
| Release-please watches `services/link-service` only; root `pom.xml` changes (Boot parent, plugin versions) and `build(deps)` commits produce no link-service release or image | `release-please-config.json:4-9`, `pom.xml:6-10`; v1 final review (2026-12-20) | high | Drift candidate (hazard) |
| CI/CD consumes: pinned images. Push to main runs release-please (release PR); merging a release PR tags `link-service-v<semver>`, builds and pushes the image (refuses to overwrite a tag), then `train.yml` cuts `releases/<calver>/`, smoke-tests it in CI and opens a train PR. No environment is deployed | `.github/workflows/release-please.yml:3-75`, `.github/workflows/train.yml:25-56` | high | Q9 confirms |
| A merge that touches `edge/nginx.conf`, `releases/compose.template.yml` or `scripts/cut-train.sh`/`stack-up.sh`/`smoke.sh` reaches the next train job without a release of its own (the train copies them from main) | `scripts/cut-train.sh:12-13`, `.github/workflows/train.yml:25-36` | high | Q9 |
| Dependabot weekly: maven, github-actions, docker (link-service, no Java majors), docker-compose (`/releases`, touched only the template so far) | `.github/dependabot.yml:1-45`, cmd `gh pr view 16` (2026-12-20) | high | |
| main has no branch protection and no rulesets: the gates are enforced by CI status and convention only | cmd `gh api repos/natsaros7/url-shortener/branches/main/protection` (404) and `.../rulesets` (empty), 2026-12-20 | high | |
| Repository is public; SECURITY.md added at setup; GitHub private vulnerability reporting is disabled and is to be enabled at merge (by the maintainer) | cmd `gh repo view` (PUBLIC, securityPolicyUrl empty before SECURITY.md), `gh api .../private-vulnerability-reporting` (enabled: false), 2026-12-20 | high | Q12 |
| GHCR image ghcr.io/natsaros7/url-shortener-link-service is public: 1.0.1 pulls anonymously | anonymous pull, HTTP 200, 2026-12-20 (Task 12 gate review; also verified 2026-12-03) | high | |
| G1 is green on the `factory` Colima profile (4 runs, 13 ITs) with DOCKER_HOST set to the factory socket and TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE=/var/run/docker.sock. The override came from the user's shell profile, so a gate row must set both | controller's G1 runs, 2026-12-20 | high | |
| Conventions: Conventional Commits with scope (`docs(releases)`, `build(deps)`, `chore(main)`); branches `<type>/<topic>`, bot branches `train/<calver>`, `dependabot/...`; agent rules in CLAUDE.md and AGENTS.md | cmd `git log --format=%s -15`, `git branch -r` (2026-12-20), `.github/workflows/train.yml:50` | high | |
| Docker on this Mac: Colima profiles `factory` (running, 10 CPU/18 GiB) and `default` (stopped, 6 CPU/10 GiB); the shell's DOCKER_HOST points to `default` | cmd `colima list`, `echo $DOCKER_HOST` (2026-12-20) | high | Q (round 2) |
| v1 load numbers were measured on Colima 6 CPU/10 GiB and, for the breakpoint, 10 CPU/14 GiB | `releases/README.md:10-14` | high | |
| Factory direction: built by Specter's container runtime in platform mode; JDK per app from `.sdkmanrc`; blocked by specter#728 (OPEN: build container has Java 21, no Docker). Not a gate change | maintainer answer 2026-12-20; cmd `gh issue view 728 -R natsaros7/specter` (OPEN) | high | |
| Planned components (not in the repo yet): redirect-service and contracts (v3), analytics-service (v4), ID-range leasing (v5) | `docs/superpowers/specs/2026-12-02-url-shortener-design.md:55-69`, `docs/superpowers/specs/2026-12-02-url-shortener-design.md:111-122` | high | |

## Domain map (draft)

| Domain | Path | Kind | Contracts | Depends on | REQ prefix | Confidence |
|---|---|---|---|---|---|---|
| link-service | `services/link-service/` | deployable (Spring Boot, image + release-please package) | HTTP `POST /api/links`, `GET /{code}`; actuator health/prometheus (internal); Postgres table `links` + sequence | Postgres | LINK | high |
| edge | `edge/` (copied to `releases/<train>/nginx.conf` per train) | config only (nginx), no version | the public URL surface: what is routed and what is closed (`/internal`, `/actuator`) | link-service | EDGE | high (as a domain: medium, see hard calls) |
| releases | `releases/`, `scripts/`, `load/`, `observability/`, `docs/load/`, `.github/workflows/`, release-please files | delivery and measurement (trains, compose, observability, load suite, scripts, CI) | `train.env` keys (LINK_SERVICE, STAGE, COMPOSE_PROFILES, EDGE_CONF, OBS_DIR); compose project `url-shortener`; image tag scheme; Grafana dashboard uids checked by obs-check | link-service image, edge config | REL | high |

Planned, not domains yet: `redirect-service` (v3, prefix REDIR), `contracts` (v3, CONTR; ADR 0004), `analytics-service` (v4, ANLYT).
Repo-wide build files (`pom.xml`, `.mvn/`, `mvnw`, `.sdkmanrc`) belong to no domain; system/architecture.md will cite them.

Hard calls:

- **edge vs releases.** edge is thin (one 26-line file, no version, copied into each train by `scripts/cut-train.sh:13`). Kept as a domain because it owns the public URL surface and a security boundary (`edge/nginx.conf:14`, checked by `scripts/smoke.sh:29-31`), and it changes in v3 (`GET /{code}` moves to redirect-service) and v5 (round-robin over two link-service instances). Merging it into releases would put that boundary in an ops domain.
- **Redirect moves at v3.** The design deletes link-service's redirect endpoint at v3 (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:164`). Keep LINK's redirect requirements in one block so v3 can retire them as a set.
- **Twins.** None in v1. v5 runs two link-service instances from one codebase: still one domain.

## Interview log

| Date | Q | Question | Answer | Effect |
|---|---|---|---|---|
| 2026-12-20 | domains | Which domains? | `link-service`, `edge`, `releases` (releases = trains, compose, observability, load suite, scripts). redirect-service, analytics-service and contracts arrive with v3/v4: planned, not domains yet. Source: maintainer's standing instruction, 2026-12-20 | Domain map above |
| 2026-12-20 | Q1 | Where do requirements live? | The design spec `docs/superpowers/specs/2026-12-02-url-shortener-design.md`; it stays as history. Stage specs from v2 on live in `.specs/features/`. No tracker, no external ID scheme. Source: maintainer's standing instruction, 2026-12-20 | No `system/traceability.md`; `upstream_req_pattern` stays null |
| 2026-12-20 | Q4 | What is the gate? | One command per row, as the project runs them (CLAUDE.md `## Gates`): G1 `JAVA_HOME="$HOME/.sdkman/candidates/java/25.0.4-tem" DOCKER_HOST="unix://$HOME/.colima/factory/docker.sock" TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE=/var/run/docker.sock TZ=UTC ./mvnw -B -ntp clean verify` (socket override added 2026-12-20: the green factory runs had it from the shell profile); G3 `scripts/stack-up.sh local && scripts/smoke.sh; scripts/stack-down.sh`; G4 `COMPOSE_PROFILES=observability scripts/stack-up.sh local && scripts/obs-check.sh; scripts/stack-down.sh`; spec lint `python3 .specs/kit/scripts/spec_lint.py --cites`. G2 (buf lint/breaking) arrives with v3. Source: maintainer's standing instruction, 2026-12-20 | spec-rules §7 Gates rows; Definition of Done (superseded by D-FACTORY-1, 2026-12-21) |
| 2026-12-20 | factory | How will the repo be built? | By Specter's container runtime in platform mode; the JDK comes from `.sdkmanrc` per app (specter#728, open). A Facts row, not a gate change. Source: maintainer's standing instruction, 2026-12-20 | Facts row |
| 2026-12-20 | Q3 | Who decides architecture? | Nikos. ADRs in `docs/adr/` are the authority; the design spec is history and an ADR wins where they differ (e.g. ADR 0004). A decision that changes a stage's architecture gets a new ADR (0005+); small settled calls go to `.specs/steering/decisions.md`. Maintainer: "ok" to the default | spec-rules decision authority; decisions.md |
| 2026-12-20 | Q9 | How does CI/CD consume the repo? | Pinned images, as in the Facts row "CI/CD consumes". `Deploy impact` is `none` unless a change touches `edge/nginx.conf`, `releases/compose.template.yml`, `scripts/cut-train.sh`, `scripts/stack-up.sh`, `scripts/smoke.sh` or `.github/workflows/`: those reach the next train job without a release. Maintainer: "ok" to the default | spec-rules §7 Deploy impact |
| 2026-12-20 | Q7 | Hook warn or block? Code paths? | `spec_sync: block`. `code_globs`: `services/*`, `edge/*`, `releases/compose.template.yml`, `scripts/*`, `load/*`, `observability/*`, `pom.xml`, `.github/workflows/*`; `*.md` stays ignored. Maintainer: "ok" to the default | spec-kit.json `spec_sync`, `code_globs` |
| 2026-12-20 | Q10 | Autonomy profile now? | Yes. Knowledge: `docs/adr/`, the design spec (history), `services/link-service/src/test/java/org/poc/urlshortener/link/ArchitectureTest.java`, `releases/README.md`, `docs/load/README.md`. Tiers: routine `docs/*` `README.md` `releases/README.md`; domain `services/*` `load/*` `observability/*`; critical `services/*/src/main/resources/*` `services/*/src/main/java/*/adapter/in/*` `services/*/src/main/java/*/domain/TargetUrl.java` `services/*/src/main/java/*/domain/ShortCode.java` `services/*/src/main/java/*/config/*` `services/*/src/test/java/*/ArchitectureTest.java` `services/*/src/test/resources/archunit.properties` `services/*/Dockerfile` `services/*/pom.xml` `pom.xml` `edge/*` `observability/prometheus.yml` `releases/compose.template.yml` `releases/2*` `scripts/*` `.github/*` `release-please-config.json` `.release-please-manifest.json` `.sdkmanrc` `.mvn/*` `mvnw*` `docs/adr/*` `CODEOWNERS`. Chores: none until the factory scheduler exists (specter#728). Maintainer: "ok" to the default | steering/autonomy.md + lessons.md in Phase 5. Note (gate review, 2026-12-20): critical widened to trust-boundary code (resources, inbound adapters, `TargetUrl`, `ShortCode`, `config`) and `observability/prometheus.yml`; routine `services/*/src/test/*` removed because it never matched (domain `services/*` is tried first), so tests stay in domain. Note (Phase 5, 2026-12-20): `releases/README.md` left the routine row because it is a Knowledge target, which the kit guards in the critical tier (`tiers.py --check`) |
| 2026-12-20 | Q8 | Known drift? | Record the candidates listed under "Drift Register candidates" below. Maintainer: "ok" to the default; candidate "images are public" dropped after the controller verified an anonymous pull (HTTP 200, 2026-12-20) | Seeds the Drift Register in Phase 5 |
| 2026-12-20 | G3/G4 | Gate rows keep the gate's exit status? | Yes. The G3/G4 commands live only in `steering/spec-rules.md` §7 (single source): a busy port 8080 exits 1 before anything starts or stops, `EDGE_CONF`/`OBS_DIR` are cleared, and `rc=$?; ...; exit $rc` keeps the smoke/obs status. The first draft (`! nc -z ... && ...`) was rejected: a busy port still ran stack-down.sh | spec-rules §7 rows; Drift candidate 7 |
| 2026-12-20 | Docker | Which Docker for the gates? | All three gate rows set DOCKER_HOST=unix://$HOME/.colima/factory/docker.sock; G1 also sets TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE=/var/run/docker.sock and JAVA_HOME for 25.0.4-tem (Q4 row). The load-suite VM is decided in the v2 spec. Maintainer: "ok" to the default | spec-rules §7 rows (superseded by D-FACTORY-1, 2026-12-21) |
| 2026-12-20 | Q6 | Which changes need a spec first? | A change that spans several files, is over 15 LOC, or touches the API, schema, compose or edge. Maintainer: "ok" to the default | `spec_threshold_loc` 15; spec-rules §1 |
| 2026-12-20 | Q11 | Endpoint security on this Mac? | No: no `docker run` wrapping of Gates rows. Maintainer: "ok" to the default | §7 rows unwrapped |
| 2026-12-20 | Q12 | SECURITY.md? | Yes, from the template. Supported: the latest train on main only. Channel: GitHub private vulnerability reporting (the controller enables it). Counts: a path through the edge to `/internal` or `/actuator`, a redirect to a non-http(s) target, secrets in images or compose. Not counted: local default Postgres credentials (ports on 127.0.0.1), cadvisor root-equivalence (documented local-only shortcut, `releases/compose.template.yml:122`). Maintainer: "ok" to the default | `SECURITY.md` at the repo root in Phase 5 |
| 2026-12-20 | Phase 4 | Approve the domain map (link-service LINK, edge EDGE, releases REL; v3/v4 domains planned only) and the planned file list? | "go on". Maintainer, 2026-12-20 | Phase 5 generates the approved files |
| 2026-12-20 | Phase 6 | Generate `.specs/ONBOARDING.md`? | assumed: no (solo project; the coordinator's instruction) | No onboarding page or router row |

## Drift Register candidates (for Phase 5)

1. `edge/nginx.conf:1` says only `/api/` and short-code paths reach link-service; `edge/nginx.conf:16` proxies every path except `/internal` and `/actuator`.
2. Design spec says `smoke.sh` reads STAGE and COMPOSE_PROFILES and checks only present components (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:161`); `scripts/smoke.sh:5` only prints STAGE (`scripts/smoke.sh:32`) and `.github/workflows/train.yml:35-36` does not pass the train's env to it. Breaks the v4 stats check.
3. Design spec G3 and `deploy/compose.dev.yml` (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:143`, `docs/superpowers/specs/2026-12-02-url-shortener-design.md:183`) vs `CLAUDE.md:11` (`stack-up.sh local`). CLAUDE.md wins.
4. Trains are said to pin immutable images (`docs/adr/0001-monorepo-with-release-trains.md:28`); third-party images in `releases/2026.12.1/compose.yml:6,45,59,79,105` are mutable tags (only cadvisor by digest, `releases/2026.12.1/compose.yml:124`).
5. Design spec lists `GET /internal/links/{code}` on link-service (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:89`); absent in v1, no stage given (presumably v3). Low.
6. Hazard: dependency bumps in the root `pom.xml` (`pom.xml:6-10`) never produce a new link-service image: release-please watches `services/link-service` only (`release-please-config.json:4-9`) and `build(deps)` commits don't trigger a release.
7. Hazard, RESOLVED 2026-12-20 (D7): G3/G4 returned `scripts/stack-down.sh`'s status, masking a failed smoke or obs-check; the rows now keep the gate's status (`CLAUDE.md:11-12`).

## UNKNOWN

- None open. Resolved 2026-12-20: GHCR visibility (public, anonymous pull HTTP 200); G1 on `factory` (green, with both DOCKER_HOST and TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE).

## Phase 3

Round 1 (Q3, Q9, Q7, Q10, Q8): answered "ok" 2026-12-20, recorded above.
Round 2 (G3/G4 exit status, Docker for the gates, Q6, Q11, Q12): answered "ok" 2026-12-20, recorded above.
Phase 4: approved 2026-12-20. Phases 5 and 6: done 2026-12-20.
Skipped: Q2 (no external source found), Q5 (not multi-repo).
