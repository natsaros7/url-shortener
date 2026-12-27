# Pass-list: Task 2, Spec and doc sync: gap closed ([REQ-EUR-03])

Scope: `README.md`, `.specs/domains/edge/design.md`, `.specs/domains/edge/requirements.md`. Nothing else may change.

1. `README.md`: the known-gap bullet "nginx resolves the upstream once at startup" is removed from the diff. No line in `README.md` still describes the edge as resolving the upstream only once at startup. [REQ-EUR-03]
2. `README.md`: the exporter gap bullet on the same list is still there and unchanged, and no other bullet of that list is removed or reworded. [REQ-EUR-03]
3. `.specs/domains/edge/design.md`, Behaviour: the diff adds one new bullet. It states that the edge re-resolves `link-service` through Docker DNS (`127.0.0.11`, `valid=10s`) with a shared-memory `zone` and `server ... resolve`, so a recreated link-service is followed within about 10 s without an edge restart or reload. Existing Behaviour bullets are not changed. [REQ-EUR-03]
4. `.specs/domains/edge/design.md`, local Drift register: the diff removes the resolve-once gap, and the register no longer names it. The exporter gap is still there. [REQ-EUR-03]
5. `.specs/domains/edge/requirements.md`: the diff adds exactly one new row. Its id is `REQ-EDGE-06`, or whatever the next free EDGE id after 05 is in the file's own numbering, and it does not reuse or renumber an existing id. The row states that the edge re-resolves `link-service` through Docker DNS every 10 s. Its evidence column names `edge/nginx.conf`. Existing rows are unchanged. [REQ-EUR-03]
6. The new row follows the column layout and status conventions of the existing rows in that table, so it reads as an as-built requirement like the others. [REQ-EUR-03]
7. The new requirement row, the new Behaviour bullet and the Drift edit agree with each other and with the REQ-EUR-01 directives: resolver `127.0.0.11`, `valid=10s`, a `zone`, and `resolve` on the server line. They state no other interval or address. [REQ-EUR-01, REQ-EUR-03]
8. The Behaviour bullet and the new row do not claim that keepalive or routing changed. They do not contradict REQ-EDGE-04 (keepalive stays). [REQ-EUR-02, REQ-EUR-03]
9. `python3 .specs/kit/scripts/spec_lint.py` exits 0 with the diff applied. The new id is unique, and any REQ reference or link the diff adds resolves. [REQ-EUR-03]
10. The diff touches only the three listed files. In particular it leaves `edge/nginx.conf`, `releases/2026.12.1/nginx.conf`, `scripts/*`, `CLAUDE.md`, and the feature's own spec files unchanged. [REQ-EUR-03, task scope]
