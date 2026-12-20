# Steering — Decisions

The record of what was settled, and why. Read it before you open a question it already answers.

- **A decision changes only by a new dated row that supersedes the old one.** Never edit or delete a settled row: add
  the new row under today's heading, put the old id in its "Supersedes" cell, and keep the old row as history.
- Ids are `D-<id>`, where `<id>` is uppercase letters and digits in hyphen-joined groups with at least one digit (a
  number, or a topic and a number). `D-DAY` in prose is not an id, and neither is one inside another id, such as `REQ-D-01`. Cite them as `Decision: D-<id>` in requirements, designs and PR descriptions.
- "Where it lands" names the `[REQ-…]` ids (and anything else, in words) the decision governs. Each REQ named there
  cites the decision back in its definition.
- "Checked by" is optional. It names the row(s) of the Gates table in `steering/spec-rules.md` (its `#`, its Gate name,
  or both; comma-separated) that fail if the decision is broken. Empty means no gate checks it. A name that is no gate row fails the lint.
- Only decisions that are settled go here. An open question stays in the feature's "Open decisions" until its owner
  answers it.

`spec_lint.py` checks this file once it holds a decision row: every cited `D-<id>` has a row, and every REQ in "Where it lands" is
defined. With `"decisions": {"backlinks": true}` in `.specs/spec-kit.json` (or `"warn"`), it also checks the back-links. `"decisions": {"enabled": false}` turns the checks off.

## 2026-12-20: Specter setup interview

| ID | Decision | Why | Where it lands | Checked by | Supersedes |
|---|---|---|---|---|---|
| D-SETUP-1 | The domains are link-service (LINK), edge (EDGE) and releases (REL); redirect-service, contracts and analytics-service become domains when their stage lands (v3, v4) | Maintainer, 2026-12-20; one domain per deployable, plus the URL surface and the delivery tooling | `domains/`, `system/architecture.md` | | |
| D-SETUP-2 | Requirements: the design spec `docs/superpowers/specs/2026-12-02-url-shortener-design.md` is the v1 source and stays as history; stage specs from v2 on live in `.specs/features/`; no tracker and no external ID scheme | Maintainer, 2026-12-20 | `domains/*/requirements.md`; no `system/traceability.md` | | |
| D-SETUP-3 | ADRs in `docs/adr/` are the architecture authority and win over the design spec; a change to a stage's architecture needs a new ADR (0005 and up) | Maintainer, 2026-12-20 | `steering/spec-rules.md` §4 | | |
| D-SETUP-4 | Gates run on the `factory` Colima profile with JAVA_HOME (25.0.4-tem), DOCKER_HOST and the Testcontainers socket set in the row, and G3/G4 keep their own exit status | Maintainer, 2026-12-20; G1 green on factory 4 times that day; `CLAUDE.md:11-12` masks failures (Drift D7) | `steering/spec-rules.md` §7 | S1, G1, G3, G4 | |
| D-SETUP-5 | A spec comes first when a change spans several files, is over 15 LOC, or touches the API, schema, compose or edge | Maintainer, 2026-12-20 | `steering/spec-rules.md` §1, `spec-kit.json` | | |
| D-SETUP-6 | The spec-sync pre-commit hook blocks code commits without a spec update | Maintainer, 2026-12-20; agents commit in the factory and main has no branch protection | `spec-kit.json` `spec_sync`, `code_globs` | | |
| D-SETUP-7 | Gates rows are not wrapped in `docker run` for endpoint security; the factory runs gates in containers anyway | Maintainer, 2026-12-20 | `steering/spec-rules.md` §7 | | |
| D-SETUP-8 | The repo has a SECURITY.md; reports go through GitHub private vulnerability reporting | Maintainer, 2026-12-20; public repo | `SECURITY.md` | | |
| D-SETUP-9 | The JDK for a factory build comes from the app's `.sdkmanrc` (specter#728); this is not a gate change | Maintainer, 2026-12-20 | `steering/project-profile.md` Facts | | |

## 2026-12-21: v2-redis-cache decisions

| ID | Decision | Why | Where it lands | Checked by | Supersedes |
|---|---|---|---|---|---|
| D-V2-1 | The v2 load suite runs on the `factory` Colima profile, and train 2026.12.1 is re-measured there first | Maintainer, 2026-12-21; before and after share one VM, no factory build during a load run | REQ-CACHE-10, REQ-CACHE-12, REQ-CACHE-14 | | |
| D-V2-2 | Cache TTL is min(1 h, `expiresAt` − now) and the absent-marker TTL is 5 s: a code created after a cached miss redirects within 5 s | Maintainer, 2026-12-21; links are insert-only, so no write-path coupling is needed | REQ-CACHE-02, REQ-CACHE-04, REQ-CACHE-05 | | |
| D-V2-3 | Redis gets 1 CPU / 128 MiB (maxmemory 64 MB, allkeys-lru, no persistence) and no exporter; stack sum 1,216 MiB | Maintainer, 2026-12-21; hit ratio from link-service, Redis CPU and memory from cAdvisor | REQ-CACHE-09 | | |
| D-V2-4 | The load workload is unchanged for v2; negative caching is proven by tests and the README states the near-1 hit ratio as a limit | Maintainer, 2026-12-21; like-for-like before and after | REQ-CACHE-14 | | |
| D-V2-5 | The maintainer's session runs the load runs on the Mac; every file change goes through the factory | Maintainer, 2026-12-21; the factory has no k6 and no `colima ssh` | REQ-CACHE-12, REQ-CACHE-13, REQ-CACHE-14 | | |

## 2026-12-21: Factory first run

| ID | Decision | Why | Where it lands | Checked by | Supersedes |
|---|---|---|---|---|---|
| D-FACTORY-1 | Gate rows source `scripts/gate-env.sh`, which on macOS pins the JDK named in `.sdkmanrc` and the `factory` Colima socket (failing the row when either is missing) and elsewhere pins nothing, and sets the Testcontainers socket only when unset; the same rows run on the Mac and in the factory's gate container, and G3 keeps its own exit status | Specter's gate container has no Mac paths (specter#728). `${VAR:-default}` was rejected: the host shell has JAVA_HOME on Java 17 and an interactive DOCKER_HOST on the stopped `default` profile (measured 2026-12-20). Maintainer's approval is the merge of the first-run prep PR | `steering/spec-rules.md` §7 | S1, G1, G3 | D-SETUP-4 |
| D-FACTORY-2 | G4 is listed under "Disabled gates" in spec-rules §7, so `gates.py` and the factory skip it; it goes back into the table when specter#735 lets the gate container run the observability profile, and gate-review still runs it on the Mac from `CLAUDE.md` `## Gates`, which is unpinned (use the command in the §7 Disabled gates list, which sources `scripts/gate-env.sh`) | The factory's gate container can't run the observability profile yet (specter#735). Maintainer's approval is the merge of the first-run prep PR | `steering/spec-rules.md` §7 | | |
