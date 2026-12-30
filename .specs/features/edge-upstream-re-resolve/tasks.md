# edge-upstream-re-resolve Re-resolve link-service at the edge after the container is recreated — Tasks

Deploy impact: train job: the next cut copies `edge/nginx.conf`; the edge then re-resolves link-service through Docker DNS every 10 s.

- [x] 1 **Re-resolve link-service in the edge.** Add `resolver`, `zone` and `server ... resolve` to `edge/nginx.conf` per design Task 1; change no other directive. Gate: G3 — [REQ-EUR-01] [REQ-EUR-02]
- [x] 2 **Spec and doc sync: gap closed.** Update `README.md` and the edge domain spec per design Task 2 · after: 1 — [REQ-EUR-03]
- [x] 3 **Story PR.** Open the story PR with the `### Behaviour`, `### Where to look`, `### Gates` and `### Review` blocks and the `Deploy impact:` line above · after: 1, 2 — [REQ-EUR-01] [REQ-EUR-02] [REQ-EUR-03]
