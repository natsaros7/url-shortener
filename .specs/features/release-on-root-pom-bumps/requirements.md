# release-on-root-pom-bumps Release link-service when root pom bumps land — Requirements

Status: In progress

Tracker: none (backlog card; source: final v1 review I1, Drift D6). Branch `fix/release-on-root-pom-bumps`. Size S.

## Why

Verified on main 2026-12-28 (`0d5a259464ec`):

- `release-please-config.json` (lines 4-9 at `0d5a259464ec`): the only release-please package is `services/link-service`, with no extra paths, so a commit that touches only the root `pom.xml` is never counted for link-service. Checked by reading the whole file (11 lines, one package).
- `pom.xml` (lines 6-10 at `0d5a259464ec`): the root pom is the Spring Boot parent (`spring-boot-starter-parent` 4.2.0) and holds the plugin versions, so a Boot security bump lands here, outside `services/link-service`.
- `.github/dependabot.yml` (lines 3-11 at `0d5a259464ec`): the Maven ecosystem runs on `directory: /` with no `commit-message` block, so its commit type is Dependabot's own choice; the card and Drift D6 record it as `build(deps)`. release-please hides `build` commits and does not cut a release for them (D6, `.specs/system/data-flows.md`, row D6). The same holds for a bump to `services/link-service/pom.xml`: it is in the watched path, but `build` is not a releasable type.
- `services/link-service/CHANGELOG.md` (lines 1-20 at `0d5a259464ec`): every release so far came from `feat` or `fix` commits; no dependency bump has ever produced one.
- `.github/workflows/release-please.yml` (lines 24-26 and 69-75 at `0d5a259464ec`): the image build and the train run only when release-please reports `link-service-created`, so no release means no image and no train.

So two things block a release today: the root `pom.xml` is outside the package's paths, and the bump's commit type is not releasable. Fixing only one of them does not close D6.

## User story

As the maintainer, I want a merged dependency bump in the root `pom.xml` to produce a link-service release PR, so that a Boot security fix reaches a new image and a train without a hand-made commit.

## Requirements

| ID | Requirement | Acceptance |
|---|---|---|
| [REQ-RRB-01] | **Root pom counts for link-service.** release-please shall count a commit that changes the root `pom.xml` toward the `services/link-service` package. | Diff of `release-please-config.json`: the `services/link-service` package lists `pom.xml` in `additional-paths`, and nothing else in the file changes. G1 green. |
| [REQ-RRB-02] | **Maven bumps are releasable commits.** When Dependabot opens a Maven bump, its commit type shall be one release-please releases on, per the option decided in design Q2. | Diff of the file the decision names (recommended: `.github/dependabot.yml`, a `commit-message` block on the `maven` entry only, giving `fix(deps): …`). G1 green. |
| [REQ-RRB-03] | **Nothing else changes.** Other ecosystems, the release workflow, the manifest and the build stay as they are. | Diff touches only the files in design Tasks 2-4; `.github/workflows/`, `.release-please-manifest.json` and every `pom.xml` unchanged. G1 green. |
| [REQ-RRB-04] | **Spec tells the truth.** Drift D6 is marked resolved and the releases domain spec describes the new rule. | Diff: D6 row in `.specs/system/data-flows.md` marked **RESOLVED** and kept; the D6 bullet in `.specs/domains/releases/design.md` replaced; REQ-REL-07 and REQ-REL-11 evidence in `.specs/domains/releases/requirements.md` name the new config. `python3 .specs/kit/scripts/spec_lint.py` exits 0. |

## Out of scope

- Proving a real release end to end (a merged bump on main opening a link-service release PR, an image push, a train PR): it needs GitHub Actions on main. The maintainer's to watch on the next Maven bump after merge.
- Docker base-image bumps in `services/link-service/Dockerfile` (`.github/dependabot.yml`, lines 23-35 at `0d5a259464ec`): they have the same non-releasable commit type. A follow-up card for the next goal brainstorm.
- Changes to `.github/workflows/release-please.yml` or the train job.
- A release-please package for the root itself or for other services (none exist yet).

## Open decisions

- DECISION: how a Maven bump becomes a releasable commit (design Q2, tasks.md task 1) — maintainer.
