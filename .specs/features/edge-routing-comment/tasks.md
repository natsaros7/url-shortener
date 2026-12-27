# edge-routing-comment Make the edge config's header comment match its routing — Tasks

Deploy impact: none (a comment in `edge/nginx.conf` and two spec lines; no directive, compose, script or workflow changes).

- [x] 1 **Fix the edge header comment.** Replace the first comment of `edge/nginx.conf` per design Task 1; change no directive. Gate: G3 — [REQ-ERC-01] [REQ-ERC-02]
- [ ] 2 **Spec sync: close drift D1.** Mark D1 RESOLVED in `.specs/system/data-flows.md` and drop the D1 bullet in `.specs/domains/edge/design.md` per design Task 2 · after: 1 — [REQ-ERC-03]
- [ ] 3 **Story PR.** Open the story PR with the `### Behaviour`, `### Where to look`, `### Gates` and `### Review` blocks and the `Deploy impact: none` line · after: 1, 2 — [REQ-ERC-01] [REQ-ERC-02] [REQ-ERC-03]
