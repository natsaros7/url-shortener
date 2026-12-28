# release-on-root-pom-bumps Release link-service when root pom bumps land — Design

Low risk at runtime (a test-only Java class, a marker file, one Dependabot block; nothing in `src/main`), but it changes how root pom edits merge and how often link-service releases: critical-tier paths (`.github/*`, `.specs/steering/autonomy.md` line 22), so a deep review and a human approval.

## Approach ([REQ-RRB-01] [REQ-RRB-02] [REQ-RRB-03] [REQ-RRB-04] [REQ-RRB-05])

release-please counts a commit toward `services/link-service` only when a changed file is under that folder (`release-please-config.json`, lines 4-9 at `0d5a259464ec`), and it has no option to add a path outside it. So instead of teaching release-please about the root pom, the build refuses a root pom change until a file under `services/link-service/` changes with it. That second change, committed as `fix(deps)`, is what release-please releases on.

| Where | What |
|---|---|
| `services/link-service/parent-pom.sha256` (new) | One line: the SHA-256 of the root `pom.xml`, 64 lowercase hex characters, then a newline ([REQ-RRB-01]). Outside `src/main`, so it is not packaged. The Builder computes it from the root `pom.xml` at the story's base (`sha256sum pom.xml`); the story does not edit `pom.xml`. `.gitattributes` (line 1 at `0d5a259464ec`, `* text=auto eol=lf`) makes the checked-out bytes the same on every OS, so the raw-byte hash is stable. |
| `services/link-service/src/test/java/org/poc/urlshortener/link/ParentPomMarkerTest.java` (new) | A JUnit 5 + AssertJ unit test (the name ends in `Test`, so surefire runs it under G1: root `pom.xml`, lines 88-95 at `0d5a259464ec`; `ci.yml` runs the same command, lines 28-29 at `0d5a259464ec`) ([REQ-RRB-02]). Details below. |
| `.github/dependabot.yml`, the `maven` entry only (Q2, option a) | Add `commit-message: { prefix: "fix", include: "scope" }`, so the bump commits as `fix(deps): bump …` ([REQ-RRB-03]). For a root pom bump the bump commit alone still does not release (its file is outside the package); the marker commit does. For a bump of `services/link-service/pom.xml` the bump commit itself now releases. Other entries unchanged ([REQ-RRB-04]). |
| `.specs/system/data-flows.md` row D6; `.specs/domains/releases/design.md` the D6 bullet (line 72 at `0d5a259464ec`); `.specs/domains/releases/requirements.md` REQ-REL-07 (line 21), REQ-REL-11 (line 25) | Spec sync ([REQ-RRB-05]). |

**The test, in detail.**

- Paths: surefire runs with the module folder as working directory (its default; the root pom sets no `workingDirectory`, lines 88-100 at `0d5a259464ec`). The root pom is `Path.of(System.getProperty("user.dir")).resolve("../../pom.xml").normalize()`, the marker is `Path.of(System.getProperty("user.dir")).resolve("parent-pom.sha256")`. A missing file fails the test with a message naming the path it looked for.
- Hash: `java.security.MessageDigest.getInstance("SHA-256")` over the file's raw bytes, `java.util.HexFormat.of().formatHex(...)` for lowercase hex. The marker is read with `Files.readString` and `strip()`ped. JDK only; no new dependency.
- Shape: one package-private static method, `static Optional<String> mismatch(byte[] pom, String marker)`, returns empty when the hash of `pom` equals the stripped marker, otherwise the failure message. The tests call it with in-memory input, and one test calls it with the two real files.
- Message (exact content, wording may vary): the expected and found hashes; that the root `pom.xml` changed and link-service is not marked for release; the command, run from the repo root: `sha256sum pom.xml | cut -d' ' -f1 > services/link-service/parent-pom.sha256` (macOS: `shasum -a 256` in place of `sha256sum`); and to commit that file as `fix(deps): release link-service for root pom change`, or as `chore: …` when the root pom edit needs no release.
- Test methods (names follow the module's `should_<x>_when_<y>` style, e.g. `services/link-service/src/test/java/org/poc/urlshortener/link/domain/Base62Test.java`, lines 13-26 at `0d5a259464ec`):
  - `should_pass_when_markerMatchesPom`: marker = hash of the bytes → empty.
  - `should_fail_when_pomChanged`: marker = hash of bytes A, pom = bytes B → present, and the message contains `sha256sum pom.xml`, `services/link-service/parent-pom.sha256` and `fix(deps)`.
  - `should_fail_when_markerStale`: pom = bytes A, marker = a different valid 64-hex value → present, same message checks.
  - `should_matchRootPom_when_readingRepoFiles`: the real files → empty; on failure the assertion shows the message (`assertThat(result).as(result.orElse("")).isEmpty()` or equivalent).
- `ArchitectureTest.java` is not touched; it imports production classes only (`DoNotIncludeTests`, line 17 at `0d5a259464ec`), so a new test class does not affect its rules.

**Commit type, the rule the test cannot enforce.** This repo uses merge commits, so release-please reads each commit with its own files: the commit that changes `parent-pom.sha256` must itself be `fix(deps): …`. A bump squashed together with its marker also works when the PR title is `fix(deps): …`. A root pom edit that needs no release updates the marker in a `chore: …` commit. On a Dependabot root pom PR, CI fails until someone pushes the marker commit to that branch.

```mermaid
flowchart LR
  A[root pom.xml changes] --> T{ParentPomMarkerTest: hash = marker?}
  T -->|no| R[G1 / ci.yml red: message gives the command]
  R --> M["commit parent-pom.sha256 as fix(deps)"]
  M --> T
  T -->|yes| G[merge]
  G -->|"fix(deps) commit under services/link-service"| B[link-service release PR]
  B -->|merged| C[image push] --> D[train PR]
```

## Tasks

### Task 1

Marker file and the test that guards it.

- **Touches:** `services/link-service/parent-pom.sha256`, `services/link-service/src/test/java/org/poc/urlshortener/link/ParentPomMarkerTest.java`
- Acceptance: the marker holds the root pom's SHA-256 (one 64-hex line); the test class follows "The test, in detail" above, with the four methods named there; imports only `java.*`, JUnit 5 and AssertJ; no `pom.xml` and no `ArchitectureTest.java` change ([REQ-RRB-01], [REQ-RRB-02], [REQ-RRB-04]). Gate: G1.

### Task 2

Maven bumps commit as `fix(deps)`.

- **Touches:** `.github/dependabot.yml`
- Acceptance: the `maven` entry gains `commit-message` with `prefix: "fix"` and `include: "scope"`; the `github-actions`, `docker` and `docker-compose` entries are unchanged ([REQ-RRB-03], [REQ-RRB-04]). Gate: G1.

### Task 3

Spec sync: D6 and the releases domain.

- **Touches:** `.specs/system/data-flows.md`, `.specs/domains/releases/design.md`, `.specs/domains/releases/requirements.md`
- Acceptance ([REQ-RRB-05]):
  - D6 row kept, severity 🟡, its Spec column opens with **MITIGATED <merge date>.** and says: a root `pom.xml` change fails G1 and CI (`ParentPomMarkerTest`) until `services/link-service/parent-pom.sha256` is updated; that commit, as `fix(deps)`, releases link-service; the release is not automatic; the test cannot check the marker commit's type.
  - The D6 bullet in the releases design (line 72 at `0d5a259464ec`) replaced by one line saying the same in short, still pointing to system D6.
  - REQ-REL-07 evidence adds `services/link-service/src/test/java/org/poc/urlshortener/link/ParentPomMarkerTest.java` and `services/link-service/parent-pom.sha256`; REQ-REL-11 evidence notes the Maven entry's `commit-message` (`fix(deps)`), with the line range of `.github/dependabot.yml` updated.
  - `python3 .specs/kit/scripts/spec_lint.py` exits 0.

## Trade-offs

**Considered:**

| Option | Gains | Costs | Ops impact (monitoring, debugging, rollback) | Why not |
|---|---|---|---|---|
| **Marker file + unit test + `fix(deps)` Dependabot prefix** (chosen by the maintainer) | A root pom bump can no longer merge silently; the failing test says exactly what to do; small, JDK only, no workflow change | One extra commit on every root pom change, including Dependabot PRs (pushing to a Dependabot branch stops Dependabot rebasing it); the test cannot check the marker commit's type, so a `chore` marker on a security bump still skips the release | A red G1/CI on root pom PRs until the marker lands, with the fix in the message. One release, image and train per merged Maven group. Rollback: revert the commit; tags already made stay | — |
| Do nothing | No work, no extra releases | A Boot security bump sits on main and never reaches an image (D6 stays 🔴) | None | Leaves a security hazard the v1 review flagged |
| `additional-paths: ["pom.xml"]` in `release-please-config.json` | Would be automatic, one line | The option does not exist in the action pinned at v5.0.2 (only an open upstream proposal, googleapis/release-please#2534); the key would be ignored while every gate passed | A silent no-op: D6 would look closed and stay open | Does not exist |
| Move the Boot parent and shared versions into `services/link-service/pom.xml` | Automatic: every bump is a file under the package | A larger restructuring of the poms; overlaps the v2 Redis branch | Bigger diff to review and revert | Too large now; look again after v2 (follow-up card) |
| A written rule only ("after a root pom bump, add a `fix(deps)` commit") | No code | Relies on memory, which is how D6 arose | None until it is forgotten | Nothing enforces it |
| A release-please package for `.` | Would watch the root pom | Releases on doc, spec and script edits too | Noisy releases | Far wider than needed |

**Fit:** turns a silent 🔴 release-pipeline hazard into a loud, guided build failure · verdict: prio

**Reversibility and future look:** two-way door. Deleting the test and the marker and reverting the Dependabot block restores today's behaviour. When v3 adds more services that inherit the root pom, each needs its own marker and test, or the follow-up that moves shared versions into the service poms.

## Decisions

### Q1 How does a root pom change reach link-service's release?
release-please only counts files under the package (`release-please-config.json`, lines 4-9 at `0d5a259464ec`), and has no path option for outside files.
- a: a marker file under `services/link-service/` guarded by a unit test, committed as `fix(deps)` — small and enforced, but one extra commit per root pom change and the commit type is unchecked
- b: move the Boot parent and shared versions into link-service's pom — automatic, but larger and overlaps the v2 Redis branch
- c: a written rule only — no code, but relies on memory
- recommended: a
- decided: a 2026-12-28 maintainer (spec review)

### Q2 How does a Maven bump become a releasable commit?
- a: Dependabot `commit-message: prefix fix, include scope` on the maven entry — `fix(deps)` per bump group; also makes direct bumps of `services/link-service/pom.xml` release
- b: release-please `changelog-sections` making `build` visible — every hand-made `build` commit releases too
- c: a by-hand convention only — relies on memory
- recommended: a
- decided: a 2026-12-28 maintainer (spec review)

## Tests

- New: `ParentPomMarkerTest` (Task 1), run by G1 and `ci.yml`. It proves both directions on in-memory input (red on a changed pom, red on a stale marker, green on a match) and checks the real files. The reviewer reads the four methods in the diff; G1 green at the story tip shows the committed marker matches.
- `.github/dependabot.yml` and the spec files are not read by the build; the reviewer checks their diffs against the Acceptance lines above.
- The real behaviour (a bump plus marker commit opening a release PR) shows only on main; see Out of scope in requirements.md.

## Rollout / rollback

The test is live in CI on the next PR after merge: any PR that changes the root `pom.xml` without the marker fails G1. Dependabot reads its file on the next push to main; the next weekly Maven group arrives as `fix(deps)`, fails CI if it touches the root pom, and passes once the marker commit is pushed to its branch. Merging it opens a link-service release PR. Rollback: revert the commit; nothing else to undo.

## Spec and doc impact

- `.specs/system/data-flows.md`: Drift Register row D6.
- `.specs/domains/releases/design.md`: the D6 bullet in its drift list.
- `.specs/domains/releases/requirements.md`: evidence of REQ-REL-07 and REQ-REL-11.
- External docs: none.
