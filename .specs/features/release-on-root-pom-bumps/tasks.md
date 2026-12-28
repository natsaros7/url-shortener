# release-on-root-pom-bumps Release link-service when root pom bumps land — Tasks

Deploy impact: CI (G1 / `ci.yml`): any PR that changes the root `pom.xml` fails until `services/link-service/parent-pom.sha256` is updated; Dependabot (GitHub, main): Maven bumps commit as `fix(deps)`, so each merged Maven group with its marker commit opens a link-service release PR, then an image build and a train PR. The people who run CI/CD must hear before the merge.

- [x] 1 **Marker file and its guard test.** Add `services/link-service/parent-pom.sha256` and `ParentPomMarkerTest` per design Task 1 — [REQ-RRB-01] [REQ-RRB-02] [REQ-RRB-04]
- [x] 2 **Maven bumps commit as fix(deps).** Add the `commit-message` block to the maven entry of `.github/dependabot.yml` per design Task 2 — [REQ-RRB-03] [REQ-RRB-04]
- [ ] 3 **Spec sync: D6 and releases domain.** Mark D6 mitigated and update the releases domain spec per design Task 3 · after: 1, 2 — [REQ-RRB-05]
- [ ] 4 **Story PR.** Open the story PR with the `### Behaviour`, `### Where to look`, `### Gates` and `### Review` blocks and the `Deploy impact:` line above · after: 1, 2, 3 — [REQ-RRB-01] [REQ-RRB-02] [REQ-RRB-03] [REQ-RRB-04] [REQ-RRB-05]
