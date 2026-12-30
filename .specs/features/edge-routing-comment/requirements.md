# edge-routing-comment Make the edge config's header comment match its routing — Requirements

Status: Done 2026-12-28 (natsaros7/url-shortener#78)

Tracker: none (backlog card, source: Drift D1). Branch per the factory, `orch/edge-routing-comment/task-<n>` into `orch/edge-routing-comment/integration`. Size XS.

## Why

Verified on the spec station's working tree at `501ce48a8a94`, 2026-12-27.

- `edge/nginx.conf` (line 1 at `501ce48a8a94`, changed by this feature) reads `# Public edge: only /api/ and short-code paths reach link-service.`
- `edge/nginx.conf` (line 14 at `501ce48a8a94`) returns 404 for a first path segment `internal` or `actuator` (any case, also with `;` parameters); `edge/nginx.conf` (lines 16-25 at `501ce48a8a94`) proxies every other path to `link_service`. So the comment is false: any path other than those two prefixes reaches link-service, which answers unknown paths with 404.
- The as-built edge spec already states the real routing as a requirement: `.specs/domains/edge/requirements.md` REQ-EDGE-03 "Every other path is proxied to link-service" (line 9 at `501ce48a8a94`), and REQ-EDGE-02 for the two closed prefixes (line 8 at `501ce48a8a94`). The routing is the ground truth; the comment is the stale part.
- The drift is logged as D1 in `.specs/system/data-flows.md` (line 125 at `501ce48a8a94`) and noted in `.specs/domains/edge/design.md` (line 43 at `501ce48a8a94`).
- I searched the tree for the phrase `short-code paths`: besides the files above, it appears in `releases/2026.12.1/nginx.conf` (line 1 at `501ce48a8a94`), the frozen copy carried by train 2026.12.1, and in `.specs/steering/project-profile.md` (line 92 at `501ce48a8a94`), the setup interview's record.

## User story

As an operator reading `edge/nginx.conf`, I want its header comment to say which paths really reach link-service, so that I don't assume the edge filters paths it does not filter.

## Requirements

| ID | Requirement | Acceptance |
|---|---|---|
| [REQ-ERC-01] | **The header comment states the real routing.** The first comment of `edge/nginx.conf` says that paths whose first segment is `internal` or `actuator` (any case, also with `;` parameters) answer 404 at the edge, and every other path is proxied to link-service. It no longer claims that only `/api/` and short-code paths reach link-service. | Reviewer reads the diff of `edge/nginx.conf`: only comment lines change, and the new text matches the `location` blocks below it |
| [REQ-ERC-02] | **Routing is unchanged.** No directive in `edge/nginx.conf` changes: the two `location` blocks, the upstream and its keepalive settings stay byte-for-byte the same. The edge still proxies the create, redirect and 404 paths and still closes `/internal` and `/actuator`. | The diff of `edge/nginx.conf` touches only lines starting with `#`. G3 (stack smoke) is green, which also proves nginx still loads the config |
| [REQ-ERC-03] | **The drift is closed in the specs.** Drift row D1 in `.specs/system/data-flows.md` is marked **RESOLVED 2026-12-27** (the row stays, per the register's rule), and the D1 note in `.specs/domains/edge/design.md` is removed or reworded to say the comment now matches the routing. | Reviewer reads both lines in the diff. `python3 .specs/kit/scripts/spec_lint.py` exits 0 (part of the story PR's spec check) |

## Out of scope

- Narrowing the routing to `/api/` and short-code paths, the card's other option. Rejected in design.md Trade-offs: it would change edge behaviour that REQ-EDGE-03 documents and smoke relies on, for no user-facing gain.
- `releases/2026.12.1/nginx.conf`: a released train's frozen copy. Trains are not rewritten; the next cut copies the fixed `edge/nginx.conf` (`scripts/cut-train.sh`, line 13 at `501ce48a8a94`).
- `.specs/steering/project-profile.md` line 92: a guarded steering file recording the setup interview as it happened; the maintainer may annotate it by hand if wanted.

## Open decisions

None. The card's either/or is settled in design.md (Q1) as a two-way door in favour of fixing the comment.
