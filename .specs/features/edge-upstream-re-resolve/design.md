# edge-upstream-re-resolve Re-resolve link-service at the edge after the container is recreated — Design

Low risk: three directives in one nginx file, plus doc and spec lines. Routing and keepalive do not change.

## Approach ([REQ-EUR-01] [REQ-EUR-02] [REQ-EUR-03])

| Where | What |
|---|---|
| `edge/nginx.conf`, above `upstream link_service` | Add `resolver 127.0.0.11 valid=10s;` at the top level of the file. The file is mounted as `conf.d/default.conf` (`releases/compose.template.yml`, line 49 at `699878f31e0c`), which the image includes in the http context, so this is the http-level resolver ([REQ-EUR-01]) |
| `edge/nginx.conf`, inside `upstream link_service` (lines 2-3 at `699878f31e0c`) | Add `zone link_service 64k;` and change the server line to `server link-service:8080 resolve;` ([REQ-EUR-01]) |
| `edge/nginx.conf`, everything else | Unchanged: keepalive lines and comments, both `location` blocks ([REQ-EUR-02]) |
| `README.md` (line 147 at `699878f31e0c`) | Remove the "nginx resolves the upstream once at startup" known-gap bullet ([REQ-EUR-03]) |
| `.specs/domains/edge/design.md` Behaviour, and its local Drift register (line 43 at `699878f31e0c`) | Add a Behaviour bullet for the re-resolve; drop the resolve half of the Drift bullet, keep the exporter half ([REQ-EUR-03]) |
| `.specs/domains/edge/requirements.md` | Add the next EDGE requirement row (after 05): the edge re-resolves `link-service` through Docker DNS every 10 s, evidence `edge/nginx.conf` ([REQ-EUR-03]) |

Target upstream (the Builder may word the comments, but must keep the directives as written):

```nginx
# Docker's embedded DNS; re-check link-service every 10 s so a recreated container is followed without an edge restart
resolver 127.0.0.11 valid=10s;

upstream link_service {
    # resolve needs the upstream in shared memory
    zone link_service 64k;
    server link-service:8080 resolve;
    # (the keepalive lines and their comments, unchanged)
}
```

Why it works: 127.0.0.11 is the DNS server Docker gives every container on a user-defined network, and compose puts the stack on one. With `resolve`, nginx re-queries the name when the cached answer expires (`valid=10s`) and swaps the server's address in the shared zone. A side effect: if `link-service` does not resolve when nginx starts, nginx still starts and the server stays unusable until it resolves, instead of nginx refusing to start. Compose already orders the edge after a healthy link-service (`releases/compose.template.yml`, lines 52-54 at `699878f31e0c`), so normal start-up is unchanged.

## Tasks

### Task 1

Re-resolve link-service in the edge config.

- **Touches:** `edge/nginx.conf`
- Acceptance: the diff adds the `resolver`, `zone` and `resolve` directives above and changes no other directive ([REQ-EUR-01], [REQ-EUR-02]). Gate: G3 (and G4, which starts the same edge).

### Task 2

Spec and doc sync: the resolve gap is closed.

- **Touches:** `README.md`, `.specs/domains/edge/design.md`, `.specs/domains/edge/requirements.md`
- Acceptance: README gap bullet gone; edge design has the Behaviour bullet and keeps only the exporter gap in its Drift register; new EDGE requirement row added; `python3 .specs/kit/scripts/spec_lint.py` exits 0 ([REQ-EUR-03]).

## Trade-offs

**Considered:**

| Option | Gains | Costs | Ops impact (monitoring, debugging, rollback) | Why not |
|---|---|---|---|---|
| **`resolver` + `zone` + `server ... resolve` (the card's fix)** | Edge follows a recreated link-service within ~10 s; no restart; also ready for v5's two instances behind one name | One DNS query to Docker's resolver every 10 s; 64 KiB shared memory | A recreate shows at most ~10 s of 502s instead of 502s until a restart. Rollback: revert one commit and recreate the edge | — |
| Do nothing | No work | Every `stack-up.sh local` that rebuilds link-service leaves the edge answering 502 until someone restarts it | Operators must remember to restart the edge | The card and the README name this as a known defect |
| `set $upstream link-service; proxy_pass http://$upstream:8080;` with a resolver | Works on any nginx version | Drops the `upstream` block, so loses keepalive (REQ-EDGE-04; the edge ran out of source ports at ~470 new connections/s without it) | Load regression at the edge | Breaks a measured requirement |
| Make `stack-up.sh` also recreate or reload the edge | No nginx change | Fixes only this script's path; any other recreate (manual, restart policy, compose) still breaks; touches a script the train job copies | Extra edge restart on every stack-up | Treats the symptom, not the cause |

**Where the card's test lives (Q1):** adding a recreate step to `scripts/smoke.sh` was rejected: smoke is a black-box check against a base URL (`scripts/smoke.sh`, lines 2-4 at `699878f31e0c`) that the train job also runs on a train's compose file (`.github/workflows/train.yml`, line 36 at `699878f31e0c`), so it cannot know which compose file to recreate. A new gate row needs a `CLAUDE.md` change, which is guarded. Follow-up candidate for the next brainstorm: a G3 recreate step, added by hand.

**Fit:** closes a documented known gap in the edge · verdict: nice

**Reversibility and future look:** two-way door. Reverting restores resolve-once. v5's round-robin over two link-service instances can reuse the same resolver and zone.

## Decisions

### Q1 How is the "recreate, then smoke passes" check carried?
The card asks for a live test. No Gates row recreates a container, smoke.sh is black-box and shared with the train job, and gates are guarded. The Planner settles this as a two-way door: the factory changes the config, G3 proves nginx accepts it and still routes, and the live recreate check is the maintainer's by hand (requirements Out of scope).
- a: config fix only; live recreate check by hand — no gate change, small diff, the runtime behaviour is reviewed rather than gated
- b: add a recreate step to smoke.sh — gated, but couples a black-box script to one compose file and breaks the train job's use of it
- c: new script plus a new Gates row — gated, but changes a guarded file outside the factory
- recommended: a
- decided: a 2026-12-27 Planner (spec station, two-way door)

## Tests

- G3: the stack starts with the new config and smoke passes through the edge (create, redirect, unknown 404, alias 409, closed paths). An invalid directive or a missing `zone` makes nginx exit at start, and G3 fails.
- G4 starts the same edge under the observability profile.
- G1 is unaffected (no Java change).
- The recreate behaviour itself is not gated (Q1); see Out of scope for the by-hand check.

## Rollout / rollback

No flag. Deploy impact: train job: the next cut copies `edge/nginx.conf`, so trains from then on run an edge that queries Docker DNS every 10 s. Rollback: revert the commit, then recreate the edge.

## Spec and doc impact

- `.specs/domains/edge/design.md`: new Behaviour bullet; Drift register keeps only the exporter gap.
- `.specs/domains/edge/requirements.md`: a new EDGE requirement row (the next id after 05).
- `README.md`: one known-gap bullet removed.
- No ADR: the edge's role and stack do not change.
