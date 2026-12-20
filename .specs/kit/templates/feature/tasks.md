# <ID> <Title> — Tasks

<For long work, add a "## ▶ Resume here" block: goal, branch/PR, the pinned plan issue (if the project has a tracker), done, open decisions, gate commands.>

Deploy impact: none | <job or env>: <what changes: new outbound calls, runtime, exit codes, output, a dependency>

<!-- Open each task with a bold lead: a one-line summary, 48 characters at most. -->

- [ ] 1 **<Decision gate.>** <Gate: decision recorded on the ticket; the losing option moved to design.md Trade-offs, the Decision section deleted> — [REQ-<FEAT>-01]
- [ ] 2 **<One-line summary.>** <atomic implementation task> — [REQ-<FEAT>-01]
- [ ] 3 **<Tests.>** <tests for …> — [REQ-<FEAT>-01] [REQ-<FEAT>-02]
- [ ] 4 **Gate green.** Run <commands from spec-rules Definition of Done> — [REQ-<FEAT>-02]
- [ ] 5 **Spec sync.** `.specs/domains/<domain>/` sync — [REQ-<FEAT>-01]
<!-- Platform root (spec-kit.json "layer": "platform"): each task is one repo, `platform:` for work in no repo, member REQ ids unbracketed in requirements.md:
2 orders: <what> → orders/.specs/features/<f>/ · after: 1 — [REQ-<FEAT>-01]
3 billing: <what> → billing#13 · after: 2 — [REQ-<FEAT>-01] -->
- [ ] 6 **PR.** The `### Behaviour`, `### Where to look`, `### Gates` and `### Review` blocks (and `### Verification` when there are artifacts) and the `Deploy impact:` line in its description — [REQ-<FEAT>-02]
