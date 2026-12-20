# url-shortener

A URL-shortener POC: a Maven monorepo (parent pom `url-shortener-parent`, one module per service under `services/`) with hexagonal Spring Boot services behind an nginx edge. The design is in `docs/superpowers/specs/2026-12-02-url-shortener-design.md` and the v1 plan is in `docs/superpowers/plans/`.

## Gates

| # | Gate | Command | Status |
|---|---|---|---|
| G1 | Build + unit + IT + ArchUnit + coverage | `TZ=UTC ./mvnw -B -ntp clean verify` | |
| G2 | Contracts (`buf lint` + `buf breaking`) | added in the v3 plan | n/a |
| G3 | Stack smoke | `scripts/stack-up.sh local && scripts/smoke.sh; rc=$?; scripts/stack-down.sh; exit $rc` | active |
| G4 | Observability profile | `COMPOSE_PROFILES=observability scripts/stack-up.sh local && scripts/obs-check.sh; rc=$?; scripts/stack-down.sh; exit $rc` | active |

## Load (not a gate)

Needs the observability stack up. Each run appends an entry to `docs/load/README.md` and writes screenshots to `docs/load/img/`.

```bash
COMPOSE_PROFILES=observability scripts/stack-up.sh local
scripts/load.sh load|stress|breakpoint|spike|soak    # K6_SCALE=0.1 for a quick harness check, K6_CPUS=n for more k6 CPUs
```

<!-- specter:begin -->
## Spec-first workflow (specter)

This project keeps its specs in `.specs/`. Read `.specs/README.md` first. It is the router: open only the one file it points to.
If `.specs/steering/autonomy.md` has a Knowledge table, also read its `start` rows, and open the others on their trigger. When the user corrects you, add one dated line to the Memory row's file before the session ends. No autonomy.md: nothing changes.

**Before you change code**
- If `.specs/steering/project-profile.md` is missing or still lists `status: setup-incomplete`, the spec system is not set up yet. Offer to run `.specs/kit/playbooks/setup.md`, and do nothing else spec-related until the user answers.
- Adopted systems (`adopted:` in the profile): the project's `.specs/steering/spec-rules.md` wins where it differs from the kit.
- Use the size threshold in `.specs/steering/spec-rules.md` §1. A non-trivial change (multi-file, any contract/schema/boundary change, or over the LOC threshold) needs a feature spec **before** code: follow `.specs/kit/playbooks/new-feature.md`.
- Never assume an API, config key or feature exists. Verify it in code and cite `path:line`.
- If `.specs/steering/decisions.md` exists, don't reopen a settled decision. To change one, propose a new dated row that supersedes it.

**While you change code**
- Work one task from `tasks.md` at a time (`.specs/kit/playbooks/next-task.md`). Tick a task only when its code and tests are in and the project's gate is green.
- Do not make design decisions the spec left open. Stop and ask, or record an open question.

**Before you call it done**
- The spec ships in the same commit as the code: follow `.specs/kit/playbooks/sync.md`.
- If a spec statement becomes false and you can't fix it now, add a dated row to the Drift Register (`.specs/system/data-flows.md`). Don't leave the spec silently wrong.
- When the last task lands, close the feature out (`Status: Done <date> (<branch, commit or PR>)`, per `sync.md`) before reporting it finished.
- Run `python3 .specs/kit/scripts/spec_lint.py`. It must exit 0.
- State the change's deploy impact (`Deploy impact: none` or `<job or env>: <what changes>`). If it is not `none`, say the people who run CI/CD must hear before the merge.

**Asking the user**
Ask in chat and wait for the answer. Ask at most 5 questions per round. For each question, say what the answer changes and give your best guess as the default. Record each answer in `.specs/steering/project-profile.md` so nobody asks it again.
<!-- specter:end -->
