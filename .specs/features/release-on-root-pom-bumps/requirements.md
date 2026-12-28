# release-on-root-pom-bumps Release link-service when root pom bumps land — Requirements

Status: Done 2026-12-28 (natsaros7/url-shortener#91)

Tracker: none (backlog card; source: final v1 review I1, Drift D6). Branch `fix/release-on-root-pom-bumps`. Size S.

## Why

Verified on main 2026-12-28 (`0d5a259464ec`):

- `release-please-config.json` (lines 4-9 at `0d5a259464ec`): the only release-please package is `services/link-service`, with no extra paths, so a commit counts toward link-service only when a file it changes is under `services/link-service/`. A commit that touches only the root `pom.xml` is never counted. release-please has no option to add a path outside the package (the maintainer checked the action pinned at v5.0.2 in `.github/workflows/release-please.yml`, line 20 at `0d5a259464ec`; `additional-paths` is only an open upstream proposal).
- `pom.xml` (lines 6-10 at `0d5a259464ec`): the root pom is the Spring Boot parent (`spring-boot-starter-parent` 4.2.0) and holds the plugin versions, so a Boot security bump lands here, outside `services/link-service`.
- `.github/dependabot.yml` (lines 3-11 at `0d5a259464ec`): the Maven ecosystem runs on `directory: /` with no `commit-message` block, so its commit type is Dependabot's own choice; the card and Drift D6 record it as `build(deps)`. release-please hides `build` commits and does not cut a release for them (`.specs/system/data-flows.md`, row D6). The same holds for a bump to `services/link-service/pom.xml`: it is in the package path, but `build` is not a releasable type.
- `services/link-service/CHANGELOG.md` (lines 1-20 at `0d5a259464ec`): every release so far came from `feat` or `fix` commits; no dependency bump has ever produced one.
- `.github/workflows/release-please.yml` (lines 24-26 and 69-75 at `0d5a259464ec`): the image build and the train run only when release-please reports `link-service-created`, so no release means no image and no train.
- `.github/workflows/ci.yml` (lines 28-29 at `0d5a259464ec`): CI runs `./mvnw -B -ntp clean verify`, the G1 command, so a failing unit test in link-service blocks a PR.

So a root `pom.xml` bump cannot release link-service by configuration. The maintainer decided (spec review, 2026-12-28) that the build shall block such a bump until someone marks link-service for release with a `fix(deps)` commit under `services/link-service/`.

## User story

As the maintainer, I want the build to fail when the root `pom.xml` changes and link-service is not marked for release, with a message that tells me the exact fix, so that a Boot security bump cannot sit on main without a link-service release.

## Requirements

| ID | Requirement | Acceptance |
|---|---|---|
| [REQ-RRB-01] | **Marker file.** `services/link-service/parent-pom.sha256` shall hold the SHA-256 of the root `pom.xml` as 64 lowercase hex characters (a trailing newline allowed), committed with the value that matches the root `pom.xml` at the story tip. It sits outside `src/main`. | Diff adds `services/link-service/parent-pom.sha256` with one 64-hex-character line. G1 green at the story tip (the test of [REQ-RRB-02] passes only when the value matches). |
| [REQ-RRB-02] | **Build blocks a stale marker.** A link-service unit test, run by G1 and by `ci.yml`, shall hash the root `pom.xml` with the JDK only and compare it with the marker. When they differ, the test fails with a message that gives the command that rewrites the marker and says to commit it as `fix(deps): …` (or as `chore: …` when the root pom edit needs no release). | Diff adds `services/link-service/src/test/java/org/poc/urlshortener/link/ParentPomMarkerTest.java`, imports only JDK and the test libraries the module already uses, adds no dependency to any `pom.xml`, and leaves `ArchitectureTest.java` unchanged. The test proves both directions on in-memory input: red on a changed pom, red on a stale marker (each asserting the message holds the command and `fix(deps)`), green when they match; plus one test on the real files. G1 green. |
| [REQ-RRB-03] | **Maven bumps are releasable commits.** Dependabot Maven bumps shall commit as `fix(deps): …`, so the marker commit's type matches the bump and a direct bump of `services/link-service/pom.xml` releases too. | Diff of `.github/dependabot.yml`: the `maven` entry gains `commit-message` with `prefix: "fix"` and `include: "scope"`; the `github-actions`, `docker` and `docker-compose` entries are unchanged. G1 green. |
| [REQ-RRB-04] | **Nothing else changes.** release-please config and manifest, the workflows, every `pom.xml` and `ArchitectureTest.java` stay as they are; no script is added. | Diff touches only the files on the Touches lines of design Tasks 1-3; `release-please-config.json`, `.release-please-manifest.json`, `.github/workflows/`, every `pom.xml` and `ArchitectureTest.java` unchanged. G1 green. |
| [REQ-RRB-05] | **Spec tells the truth.** Drift D6 and the releases domain spec say the release is not automatic: the build blocks a root pom bump until someone adds the marker commit, and the test cannot check that commit's type. | Diff: D6 row in `.specs/system/data-flows.md` kept, marked **MITIGATED** with the guard and the remaining limit; the D6 bullet in `.specs/domains/releases/design.md` replaced; REQ-REL-07 and REQ-REL-11 evidence in `.specs/domains/releases/requirements.md` name the marker test and the Dependabot `commit-message`. `python3 .specs/kit/scripts/spec_lint.py` exits 0. |

## Out of scope

- Proving a real release end to end (a merged bump plus marker commit on main opening a link-service release PR, an image push, a train PR): it needs GitHub Actions on main. The maintainer's to watch on the next Maven bump after merge.
- Checking the marker commit's type: a unit test cannot see commit messages. The maintainer's to watch when merging a root pom change (see design Trade-offs).
- Moving the Boot parent and shared versions into `services/link-service/pom.xml` (automatic releases, but larger and overlaps the v2 Redis branch): a follow-up card to look at again after v2.
- Docker base-image bumps in `services/link-service/Dockerfile` (`.github/dependabot.yml`, lines 23-35 at `0d5a259464ec`): they have the same non-releasable commit type. A follow-up card for the next goal brainstorm.
- Changes to `release-please-config.json`, `.github/workflows/` or the train job, and any new script.
- A release-please package for the root itself or for other services (none exist yet).

## Open decisions

None. Q2 (how a Maven bump becomes a releasable commit) was decided by the maintainer on 2026-12-28: option a.
