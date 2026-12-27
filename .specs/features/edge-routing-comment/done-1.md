# Pass-list: Task 1 — Fix the edge header comment

1. [REQ-ERC-02] Every changed line in the diff of `edge/nginx.conf` starts with `#`. No line that does not start with `#` is added, removed or modified, so the `upstream` block with its keepalive settings and both `location` blocks stay byte-for-byte the same.

2. [REQ-ERC-02] The diff touches no file other than `edge/nginx.conf`. Task 1 lists only that file under Touches. In particular, `releases/2026.12.1/nginx.conf`, `.specs/steering/project-profile.md`, `.specs/system/data-flows.md` and `.specs/domains/edge/design.md` are unchanged.

3. [REQ-ERC-01] The old claim `Public edge: only /api/ and short-code paths reach link-service.` is gone from the first comment of `edge/nginx.conf`. The new comment does not say or imply that only `/api/` and short-code paths reach link-service.

4. [REQ-ERC-01] The new first comment says that paths whose first segment is `internal` or `actuator` answer 404 at the edge. It says this matching is case-insensitive and also applies to paths with `;` parameters.

5. [REQ-ERC-01] The new first comment says that every other path is proxied to link-service.

6. [REQ-ERC-01] The new comment matches the `location` blocks below it, which the diff leaves unchanged. The two prefixes it names are exactly those matched by the 404 `location`, and no extra prefix is named. It does not claim that nginx itself 404s unknown paths: link-service does that.

7. [REQ-ERC-01] The replacement is a comment at the top of the file, written as `#` lines. It may be wrapped over several lines, and any added lines also start with `#`.

8. [REQ-ERC-02] G3 (stack smoke through the edge) is green at the head. This shows nginx still loads the config and still proxies create, redirect and unknown-code 404, and still returns 404 for `/internal` and `/actuator`. The reviewer cites the gates line and does not re-run it.
