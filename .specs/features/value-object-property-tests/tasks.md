# value-object-property-tests Property tests for the ShortCode and TargetUrl validators — Tasks

Deploy impact: none (test code and a spec doc only; nothing under `edge/`, `releases/`, `scripts/` or `.github/` changes).

- [ ] 1 **ShortCode alias and parse properties.** Add the oracle helpers and the three `@Property` methods to `ShortCodeTest` per design Task 1; Evidence: the failing run with the oracle bound 32→31, reverted. Gate: S1, G1 — [REQ-PROP-01] [REQ-PROP-02] [REQ-PROP-03] [REQ-PROP-06] [REQ-PROP-07]
- [ ] 2 **TargetUrl length-boundary properties.** Add `LIMIT`, `PREFIX` and the two exhaustive `@Property` methods to `TargetUrlTest` per design Task 2; Evidence: the failing run with `LIMIT` 2048→2047, reverted. Gate: S1, G1 — [REQ-PROP-04] [REQ-PROP-05] [REQ-PROP-06] [REQ-PROP-07]
- [ ] 3 **Spec sync.** Update the `Tests:` sentence in `.specs/domains/link-service/design.md` per design Task 3. Gate: S1 · after: 1, 2 — [REQ-PROP-07]
- [ ] 4 **Story PR.** Open the story PR with the `### Behaviour`, `### Where to look`, `### Gates` and `### Review` blocks and the `Deploy impact: none` line · after: 1, 2, 3 — [REQ-PROP-07]
