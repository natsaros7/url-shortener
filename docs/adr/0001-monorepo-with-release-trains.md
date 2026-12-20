# 0001. Monorepo with per-component releases and release trains

- Status: Accepted
- Date: 2026-12-03

## Context

The system grows in stages (v1 to v5), from one service to several that talk through events. Each stage must be
re-runnable later on the same machine, so a stage can be measured again for a fair before/after comparison. The repo is
public, and a visitor should be able to clone it, build it and run it without tokens or accounts.

## Options

| Option | Why it lost or won |
|---|---|
| One repo per service plus a releases repo | Closest to real polyrepo operations, but it costs about five repos and five CI setups per system, and a visitor clicks through all of them. The cost buys polyrepo-ops practice, which is not a goal here. Rejected. |
| One mega-repo for all POCs | One pin, but each system is buried and CI runs everything. Rejected. |
| Spring Modulith monolith, extract later | Good for some systems. Here v1 is a single service anyway, and the split into services happens at v3 and v4. Partly used, not the structure. |
| Monorepo per system, per-component versions, `releases/` trains | Keeps most of a polyrepo versioning model (own version and tag per component, pinned consumers) in one clone. Build rules replace repo boundaries. Chosen. |

## Decision

- One repo per system. Each component has its own version in its own pom, and release-please (manifest mode) derives the
  bump from Conventional Commits that touch that folder. A merge of its release PR creates the tag `<component>-v<semver>`.
- Images are `ghcr.io/natsaros7/url-shortener-<svc>:<semver>`, public. Tags are never moved and images are never overwritten.
- A train is a folder `releases/<YYYY.MM.N>/` with `train.env` (the pinned version of every component), a copy of
  `compose.template.yml` and the nginx config. After a service release, CI writes a candidate train, starts it,
  runs the smoke test, and opens a PR only if the smoke test passes. A train is immutable once merged.
- When a stage is finished, its train is marked `STAGE=vN`. Those milestone trains are listed with their load numbers in
  `releases/README.md`.
- Stages are successive states of `main`. An earlier stage runs from its own train folder, not from a feature switch.
- Services that depend on a shared contracts module use a released version of it, never a SNAPSHOT. The Maven Enforcer
  rule `requireReleaseDeps` ships already. The contracts module itself arrives with the first event (see
  [ADR 0004](0004-contracts-deferred-to-v3.md)).

## Consequences

- A visitor clones once. Any stage can be started with one command and measured again.
- Discipline (no SNAPSHOT dependencies, pinned versions) is enforced by build rules and CI, not by repo walls. A
  careless commit can still touch two components, and the history shows it.
- release-please and the train job add moving parts. Tags made with `GITHUB_TOKEN` trigger no other workflow, so the
  image push and the train job run inside the release-please workflow (see the README design notes).
- Old trains keep pinning old images, so the registry must keep them.
