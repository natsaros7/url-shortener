# release-on-root-pom-bumps Release link-service when root pom bumps land — Tasks

Deploy impact: release-please and Dependabot (GitHub, main): on the next push to main release-please counts root `pom.xml` commits for link-service, and Dependabot Maven bumps commit as `fix(deps)`, so each merged Maven bump opens a link-service release PR, then an image build and a train PR. The people who run CI/CD must hear before the merge.

- [ ] 1 **DECISION: make Maven bumps releasable.** DECISION Q2 in design.md: (a) Dependabot `commit-message` prefix `fix` with scope on the maven entry — automatic patch release per weekly group, more release and train PRs; (b) release-please `changelog-sections` making `build` visible — no Dependabot change, but hand-made `build` commits release too; (c) a by-hand `Release-As:`/`fix(deps)` convention — no config, relies on memory. Recommended: a — [REQ-RRB-02]
- [ ] 2 **Count the root pom for link-service.** Add `"additional-paths": ["pom.xml"]` to the `services/link-service` package in `release-please-config.json` per design Task 2 — [REQ-RRB-01] [REQ-RRB-03]
- [ ] 3 **Make Maven bumps releasable.** Add the `commit-message` block to the maven entry of `.github/dependabot.yml` per design Task 3 and the Q2 decision · after: 1 — [REQ-RRB-02] [REQ-RRB-03]
- [ ] 4 **Spec sync: close drift D6.** Mark D6 resolved and update the releases domain spec per design Task 4 · after: 2, 3 — [REQ-RRB-04]
- [ ] 5 **Story PR.** Open the story PR with the `### Behaviour`, `### Where to look`, `### Gates` and `### Review` blocks and the `Deploy impact:` line above · after: 1, 2, 3, 4 — [REQ-RRB-01] [REQ-RRB-02] [REQ-RRB-03] [REQ-RRB-04]
