## Agent prompt
Implement v2-redis-cache: Redis cache-aside on link-service's redirect, measured against v1 re-run on the same VM.
Work autonomously, one task of `tasks.md` at a time; stop and ask the maintainer only at the items marked DECISION.

### Context
- Repo `url-shortener` (public), base `main`. Story branch `orch/v2-redis-cache/integration`; one PR per task from
  `orch/v2-redis-cache/task-<n>`.
- Problem (verified 2026-12-20, `47cd089`): `LinkService#resolve` is `@Transactional(readOnly = true)`, so each redirect
  borrows a Hikari connection and runs one Postgres transaction (12,839 commits/s at the 12,742 req/s v1 knee,
  `docs/load/README.md#breakpoint-20261203-143417`). No cache exists. `scripts/load.sh` cannot sample a non-default
  Colima profile. CI runs only G1.
- Why it matters: v2's row in the stage table must show what the cache buys, from valid runs on the same VM as v1.
- Read first: `.specs/README.md`, then this folder's `requirements.md`, `design.md`, `tasks.md`; `docs/adr/`;
  `releases/README.md`; the validity rules in `docs/load/README.md`.

### Requirements
- [REQ-CACHE-01] to [REQ-CACHE-15] in `requirements.md`; each task names the ones it serves.

### Steps
1. ADR 0005 exists (task 1 done, `docs/adr/0005-link-service-redis-cache-outside-transaction.md`); Q2 to Q9 are decided in `design.md`.
2. Tasks 2 and 3 (`stack.yml` CI workflow, `load.sh` profile knob).
3. Tasks 4 and 5 are load runs: per Q9 a the maintainer's session runs them, you never run load. For task 5 you write
   only `load/nmt.compose.yml`; for task 4 you write nothing.
4. DECISION: task 6, Q1 (memory budget), after the soak and NMT findings. Only tasks 8 and 15 wait for it.
5. Tasks 7 (`after: 1`) and 9 (`after: 7`) may run in parallel with tasks 2 to 6. Then 8, 10, 11 in order: compose (after Q1), expiry tests, evidence.
   Copy the patterns in place: `JdbcLinkRepository` for an out-adapter, `LinkProperties` for a validated
   `@ConfigurationProperties` record, `TestcontainersConfiguration` for a `@ServiceConnection` bean.
6. Tasks 12 to 14 (task 15 is the maintainer's measurement): gates, spec sync (`.specs/kit/playbooks/sync.md`), story PR, milestone measurement.

### Constraints
- Java 25, constructor injection, records for value types, `final` locals, tests named `should_doX_when_Y`;
  `*Test` unit, `*IT` failsafe; no test-level `@Transactional`; no H2.
- Hexagonal rules in `ArchitectureTest` hold; the cache check runs before any transaction.
- Conventional Commits with scope (`feat(link-service): ...`, `ci: ...`, `docs(releases): ...`).
- Load numbers come only from **valid** journal entries; the journal is append-only (fix a number with a dated
  "Correction" note). Never quote 11.6k req/s as a bound: that run is INVALID.
- No factory build or other heavy job runs on the load VM during a load run.
- Out of scope: see `requirements.md` "Out of scope".

### Verification (everything must pass before the PR)
- `python3 .specs/kit/scripts/gates.py` (S1, G1, G3, G4 from `.specs/steering/spec-rules.md` §7).
- Task 10 also: G1 once with `TZ=Europe/Athens`.
- Measurement tasks (maintainer's session): the journal verdict is `valid`, at most 3 attempts per test, then an open question for the maintainer.

### Deliverables
- One PR per task into the integration branch, then the story PR with `### Behaviour`, `### Where to look`,
  `### Gates`, `### Review` and `Deploy impact:` (`.github/workflows/stack.yml`, `releases/compose.template.yml`).
- `docs/adr/0005-*.md`; `releases/README.md` rows and "v2: what broke first"; the README stage table v2 row;
  `Status: Done <date> (<PR>)` in `requirements.md` after task 15.

### Open decisions / dependencies
- DECISION: Q1 in `design.md` `## Decisions` (maintainer, task 6).
- Dependency: the factory build is blocked on specter#728; until then a human or a local agent runs the gates.
