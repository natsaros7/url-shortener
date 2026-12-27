# Pass-list: Task 1, Re-resolve link-service in the edge

1. [REQ-EUR-01] The diff of `edge/nginx.conf` adds `resolver 127.0.0.11 valid=10s;` at the top level of the file (http context via `conf.d/default.conf`), outside any `upstream`, `server` or `location` block.
2. [REQ-EUR-01] The diff adds a `zone` directive (design: `zone link_service 64k;`) inside `upstream link_service { ... }`.
3. [REQ-EUR-01] The diff changes the upstream's server line to `server link-service:8080 resolve;`. The host and port stay `link-service:8080`, and `resolve` is the only added parameter.
4. [REQ-EUR-02] `keepalive 64;`, `keepalive_timeout 50s;` and their comments appear in the diff as unchanged context lines. None is added, removed or edited.
5. [REQ-EUR-02] Both `location` blocks and every `proxy_*` directive appear only as unchanged context. The diff has no added or removed line inside them.
6. [REQ-EUR-02] The only added or removed lines in `edge/nginx.conf` are the `resolver` line, the `zone` line, the changed `server` line, and comments that explain them. There is no other directive change.
7. Scope: the diff touches `edge/nginx.conf` only. It does not touch `releases/2026.12.1/nginx.conf`, `README.md`, `.specs/domains/**`, `scripts/**`, `CLAUDE.md` or any gate definition. Those belong to Task 2, Task 3 or are out of scope.
8. [REQ-EUR-01] [REQ-EUR-02] The Gates line for G3 at the head shows rc 0, run by the orchestrator (`specter-run`). It proves nginx 1.31 accepts the config, the edge starts, and smoke passes through it (create, redirect, 404, closed `/internal` and `/actuator`). Cite the line; do not re-run it.
9. [REQ-EUR-01] The G4 gates line at the head shows rc 0 for the edge under the observability profile. This is the same edge config.
