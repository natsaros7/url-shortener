# edge-routing-comment Make the edge config's header comment match its routing — Design

Low risk: a comment-only change to the edge config plus two spec lines. No directive changes.

## Approach ([REQ-ERC-01] [REQ-ERC-02] [REQ-ERC-03])

| Where | What |
|---|---|
| `edge/nginx.conf` line 1 | Replace the header comment with one that matches the `location` blocks ([REQ-ERC-01]); no directive changes ([REQ-ERC-02]) |
| `.specs/system/data-flows.md` Drift Register row D1 | Mark **RESOLVED 2026-12-27** in the Drift cell, keep the row ([REQ-ERC-03]) |
| `.specs/domains/edge/design.md` the D1 bullet (line 43 at `501ce48a8a94`) | Remove the D1 bullet in the local Drift register section ([REQ-ERC-03]) |

Suggested comment text (the Builder may wrap it, but must keep its meaning):

```nginx
# Public edge: paths whose first segment is internal or actuator (any case, also with ;
# parameters) answer 404 here; every other path is proxied to link-service.
```

## Tasks

### Task 1

Fix the edge header comment.

- **Touches:** `edge/nginx.conf`
- Acceptance: only lines starting with `#` change; the new comment matches the `location` blocks ([REQ-ERC-01], [REQ-ERC-02]). Gate: G3.

### Task 2

Spec sync: close drift D1.

- **Touches:** `.specs/system/data-flows.md`, `.specs/domains/edge/design.md`
- Acceptance: D1 row marked **RESOLVED 2026-12-27** and kept; the edge design's D1 bullet removed; `python3 .specs/kit/scripts/spec_lint.py` exits 0 ([REQ-ERC-03]).

## Trade-offs

**Considered:**

| Option | Gains | Costs | Ops impact (monitoring, debugging, rollback) | Why not |
|---|---|---|---|---|
| **Fix the comment to match the routing** | The config tells the truth; matches REQ-EDGE-02/03 as built; zero behaviour change | None beyond a two-line edit | None at runtime; nginx reloads the same directives. Rollback is reverting one commit | — |
| Do nothing | No work | An operator reading the file believes the edge filters paths it does not; D1 stays open | None | The card asks to close D1, and a wrong comment in the edge config misleads security reasoning |
| Narrow the routing to `/api/` and short-code paths | Smaller public surface at the edge | Must encode the short-code shape (`[A-Za-z0-9_-]{4,32}`, `ShortCode.java`) in an nginx regex, duplicating a domain rule; changes REQ-EDGE-03 and every future stage that adds a public path (v4 `stats`) must edit the edge too; link-service already answers 404 for other paths | Behaviour change at the edge: new 404s come from nginx instead of link-service, so logs and metrics move; rollback needs a config redeploy | Real cost and coupling for no user-visible gain; the closed prefixes that matter are already blocked and smoke-checked |

**Fit:** closes a doc-staleness drift row in the edge config · verdict: nice

**Reversibility and future look:** two-way door. A comment only; narrowing the routing stays possible later as its own feature. G3 guards that the edge still loads and routes as before.

## Decisions

### Q1 Fix the comment, or narrow the routing to what the comment says?
The card offers both. The as-built spec (REQ-EDGE-03) and smoke already treat "every other path is proxied" as the intended behaviour, so the Planner settles this as a two-way door (roles README: the Planner decides two-way doors alone). Recorded so the choice is visible.
- a: fix the comment — no behaviour change, matches the as-built requirements
- b: narrow the routing — smaller edge surface, but duplicates the short-code rule in nginx and changes edge behaviour
- recommended: a
- decided: a 2026-12-27 Planner (spec station, two-way door)

## Tests

- No new test: a comment has no behaviour. G3 (`scripts/smoke.sh` through the edge) proves the config still loads and still routes create, redirect, unknown-code 404 and the closed `/internal` and `/actuator` paths (`scripts/smoke.sh`, lines 14-31 at `501ce48a8a94`).
- G1 is unaffected (no Java change) and runs as usual.

## Rollout / rollback

No flag. Deploy impact: train job: the next cut copies `edge/nginx.conf`, so the fixed comment ships with it (or with the next stack-up). Rollback: revert the commit.

## Spec and doc impact

- `.specs/domains/edge/design.md`: the D1 bullet in its local Drift register section goes.
- `.specs/system/data-flows.md`: D1 marked RESOLVED.
- External docs (owner, not this change): `.specs/steering/project-profile.md` line 92 still quotes the old comment as a setup finding; it is history and guarded, so it stays.
