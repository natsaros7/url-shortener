# release-on-root-pom-bumps Release link-service when root pom bumps land — Design

Low risk at runtime (config only, no code), but it changes release cadence: critical-tier paths (`release-please-config.json`, `.github/*`, `.specs/steering/autonomy.md` line 22), so a deep review and a human approval.

## Approach ([REQ-RRB-01] [REQ-RRB-02] [REQ-RRB-03] [REQ-RRB-04])

| Where | What |
|---|---|
| `release-please-config.json`, package `services/link-service` | Add `"additional-paths": ["pom.xml"]` ([REQ-RRB-01]). release-please's manifest config schema defines `additional-paths` per package ("paths of commits to be additionally included in this package's release"); the action pinned in `.github/workflows/release-please.yml` (line 20 at `0d5a259464ec`, v5.0.2) runs a release-please version that has it. The Builder checks the key's spelling against the release-please `schemas/config.json` of that version and says so in its report. |
| `.github/dependabot.yml`, the `maven` entry only (option a of Q2) | Add `commit-message: { prefix: "fix", include: "scope" }`, so the commit reads `fix(deps): bump …` and release-please cuts a patch release ([REQ-RRB-02]). Other entries unchanged ([REQ-RRB-03]). |
| `.specs/system/data-flows.md` row D6; `.specs/domains/releases/design.md` the D6 bullet (line 72 at `0d5a259464ec`); `.specs/domains/releases/requirements.md` REQ-REL-07, REQ-REL-11 | Spec sync ([REQ-RRB-04]). |

```mermaid
flowchart LR
  A[Dependabot Maven bump] -->|today: build(deps), root pom.xml| X[no release]
  A -->|after: fix(deps), pom.xml in additional-paths| B[link-service release PR]
  B -->|merged| C[image push] --> D[train PR]
```

## Tasks

### Task 1

DECISION: how a Maven bump becomes a releasable commit (Q2). No files; the maintainer's pick is recorded in this file's Q2 by the spec owner.

### Task 2

Count the root pom for link-service.

- **Touches:** `release-please-config.json`
- Acceptance: the `services/link-service` package gains `"additional-paths": ["pom.xml"]`; no other key changes; the file stays valid JSON ([REQ-RRB-01], [REQ-RRB-03]). Gate: G1.

### Task 3

Make Maven bumps releasable, per the Q2 decision.

- **Touches:** `.github/dependabot.yml`
- Acceptance (option a): the `maven` entry gains `commit-message` with `prefix: "fix"` and `include: "scope"`; the `github-actions`, `docker` and `docker-compose` entries are unchanged ([REQ-RRB-02], [REQ-RRB-03]). Gate: G1. If the maintainer picks b, this task is re-cut by the Planner to touch `release-please-config.json` instead, before dispatch.

### Task 4

Spec sync: close drift D6.

- **Touches:** `.specs/system/data-flows.md`, `.specs/domains/releases/design.md`, `.specs/domains/releases/requirements.md`
- Acceptance: D6 row marked **RESOLVED <merge date>** with one line on the fix, row kept; the releases design's D6 bullet replaced by one line saying root `pom.xml` Maven bumps release link-service; REQ-REL-07 evidence adds `release-please-config.json` `additional-paths`, REQ-REL-11 says Maven bumps commit as `fix(deps)`; `python3 .specs/kit/scripts/spec_lint.py` exits 0 ([REQ-RRB-04]).

## Trade-offs

**Considered:**

| Option | Gains | Costs | Ops impact (monitoring, debugging, rollback) | Why not |
|---|---|---|---|---|
| **`additional-paths: ["pom.xml"]` plus `fix(deps)` for Maven bumps** | Every Maven bump (root or link-service pom) gives a patch release, image and train with no human step; two small config edits | A release (image build, train PR) per merged weekly Maven group; any `fix`/`feat` commit to the root pom also releases link-service | More release PRs and train PRs to merge; each is visible in Actions. Rollback: revert the two edits; tags already made stay | — |
| Do nothing | No work, no extra releases | A Boot security bump sits on main and never reaches an image (D6 stays 🔴) | None | Leaves a security hazard the v1 review flagged |
| Path only (`additional-paths`, no commit-type change) | One edit | `build(deps)` commits stay non-releasable, so D6 is not closed | None | Does not fix the hazard on its own |
| `exclude-paths` / a root `.` package | Would watch the whole repo | Releases link-service on doc, spec and script edits too | Noisy releases | Far wider than needed |

**Fit:** closes a 🔴 release-pipeline hazard so security bumps ship · verdict: prio

**Reversibility and future look:** two-way door. Both edits are config read on the next push to main; reverting them restores today's behaviour. When v3 adds more services, each package that inherits the root pom needs the same `additional-paths` line.

## Decisions

### Q1 How does the root pom count toward link-service?
The card names this option. The only per-package path option that adds one file is `additional-paths`; a root package would release on every edit. Planner's call (two-way door inside the card's scope).
- a: `additional-paths: ["pom.xml"]` on the link-service package — exactly the root pom, nothing else
- b: a release-please package for `.` — catches the root pom but also docs, specs and scripts
- recommended: a
- decided: a 2026-12-28 Planner (spec station, two-way door)

### Q2 How does a Maven bump become a releasable commit?
Path coverage alone does not help: release-please hides `build` commits. The choice sets how often link-service releases, which is the maintainer's.
- a: Dependabot `commit-message: prefix fix, include scope` on the maven entry — `fix(deps)` patch release per bump group, automatic; one release per weekly group
- b: release-please `changelog-sections` making `build` visible — no Dependabot change, but every `build` commit (wrapper, plugin tweaks by hand) in the watched paths releases too
- c: a by-hand convention (the maintainer adds a `Release-As:` footer or a `fix(deps)` commit after a security bump) — no config, no extra releases, but relies on memory, which is how D6 arose
- recommended: a

## Tests

- No code changes, so no new unit test. G1 must stay green (the build does not read these files). The reviewer checks the diffs against the Acceptance lines above: valid JSON, only the named keys added, other Dependabot entries untouched.
- The real behaviour (a bump opening a release PR) shows only on main; see Out of scope in requirements.md.

## Rollout / rollback

Live on the next push to main after merge: release-please reads its config and Dependabot its file then. The next weekly Maven group arrives as `fix(deps)` and, once merged, opens a link-service release PR. Rollback: revert the commit; nothing else to undo.

## Spec and doc impact

- `.specs/system/data-flows.md`: Drift Register row D6.
- `.specs/domains/releases/design.md`: the D6 bullet in its drift list.
- `.specs/domains/releases/requirements.md`: evidence of REQ-REL-07 and REQ-REL-11.
- External docs: none.
