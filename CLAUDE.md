# url-shortener

A URL-shortener POC: a Maven monorepo (parent pom `url-shortener-parent`, one module per service under `services/`) with hexagonal Spring Boot services behind an nginx edge. The design is in `docs/superpowers/specs/2026-12-02-url-shortener-design.md` and the v1 plan is in `docs/superpowers/plans/`.

## Gates

| # | Gate | Command | Status |
|---|---|---|---|
| G1 | Build + unit + IT + ArchUnit + coverage | `TZ=UTC ./mvnw -B -ntp clean verify` | |
| G2 | Contracts (`buf lint` + `buf breaking`) | added in the v3 plan | n/a |
| G3 | Stack smoke | `scripts/stack-up.sh local && scripts/smoke.sh; scripts/stack-down.sh` | active |
| G4 | Observability profile | `COMPOSE_PROFILES=observability scripts/stack-up.sh local && scripts/obs-check.sh; scripts/stack-down.sh` | active |

## Load (not a gate)

Needs the observability stack up. Each run appends an entry to `docs/load/README.md` and writes screenshots to `docs/load/img/`.

```bash
COMPOSE_PROFILES=observability scripts/stack-up.sh local
scripts/load.sh load|stress|breakpoint|spike|soak    # K6_SCALE=0.1 for a quick harness check, K6_CPUS=n for more k6 CPUs
```
