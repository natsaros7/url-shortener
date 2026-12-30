# edge-upstream-re-resolve Re-resolve link-service at the edge after the container is recreated — Requirements

Status: Done 2026-12-28 (natsaros7/url-shortener#83)

Tracker: none (backlog card, source: final v1 review m7). Branch per the factory, `orch/edge-upstream-re-resolve/task-<n>` into `orch/edge-upstream-re-resolve/integration`. Size XS.

## Why

Verified on the spec station's working tree at `699878f31e0c`, 2026-12-27.

- `edge/nginx.conf` (lines 2-3 at `699878f31e0c`, changed by this feature) declares `upstream link_service { server link-service:8080; ... }` with no `resolve` parameter, no `zone` and no `resolver` anywhere in the file (I read the whole 26-line file). Open-source nginx then resolves `link-service` once, when it loads the config, and keeps that IP until it restarts or reloads.
- `releases/compose.template.yml` (line 45 at `699878f31e0c`) runs the edge as `nginx:1.31.11-alpine-slim`. The `resolve` parameter of an upstream `server` is in open-source nginx from 1.27.3, and it needs the upstream in shared memory (`zone`) and a `resolver`, so the pinned image supports the fix.
- `scripts/stack-up.sh` (lines 6-9 at `699878f31e0c`) rebuilds the link-service image and runs `docker compose ... up -d --wait` on the running project. Compose recreates link-service when its image changed, but not the edge, whose config did not change (`releases/compose.template.yml`, lines 44-55 at `699878f31e0c`). The new container gets a new IP on the compose network, and the edge still sends to the old one: 502 until the edge restarts.
- The gap is already documented: `README.md` (line 147 at `699878f31e0c`) "nginx resolves the upstream once at startup", and the local Drift register of `.specs/domains/edge/design.md` (line 43 at `699878f31e0c`).
- The keepalive settings next to the server line (`edge/nginx.conf`, lines 4-8 at `699878f31e0c`) carry a measured finding (REQ-EDGE-04, `releases/README.md`): they must stay.
- No settled decision covers edge DNS (I read `.specs/steering/decisions.md`; D-SETUP-5 only says edge changes need a spec).

## User story

As an operator who runs `scripts/stack-up.sh local` on a stack that is already up, I want the edge to follow link-service to its new container, so that the public URL keeps working without me restarting the edge.

## Requirements

| ID | Requirement | Acceptance |
|---|---|---|
| [REQ-EUR-01] | **The edge re-resolves link-service at runtime.** `edge/nginx.conf` sets `resolver 127.0.0.11 valid=10s;` (Docker's embedded DNS) in the http context of the file, gives `upstream link_service` a shared-memory `zone`, and marks its server `server link-service:8080 resolve;`. When link-service is recreated with a new IP, the edge shall send new requests to the new IP within about 10 s, without a restart or reload of the edge. | Reviewer reads the three directives in the diff of `edge/nginx.conf`. G3 green proves nginx 1.31 accepts the config (the edge starts and proxies every smoke request) |
| [REQ-EUR-02] | **Routing and keepalive are unchanged.** The `keepalive 64` and `keepalive_timeout 50s` lines with their comments, both `location` blocks and every `proxy_*` directive stay byte-for-byte the same. | Reviewer reads the diff of `edge/nginx.conf`: only the resolver, zone and server lines (and comments for them) change. G3 green (create, redirect, 404, closed `/internal` and `/actuator` paths) |
| [REQ-EUR-03] | **The docs stop calling it a gap.** `README.md` no longer lists "nginx resolves the upstream once at startup" as a known gap; the as-built edge spec states the re-resolve (a new bullet in `.specs/domains/edge/design.md` Behaviour and a new row, the next free EDGE id after 05, in `.specs/domains/edge/requirements.md`), and the edge design's local Drift register no longer names the resolve gap (the exporter gap stays). | Reviewer reads the lines in the diff. `python3 .specs/kit/scripts/spec_lint.py` exits 0 (the story PR's spec check) |

## Out of scope

- The card's live test (recreate link-service on a running stack, then smoke passes without restarting the edge). No Gates row recreates a container, and adding one changes `CLAUDE.md` `## Gates`, a guarded file. It is the maintainer's to run by hand before or after merge: `scripts/stack-up.sh local`, then `docker compose -p url-shortener -f releases/compose.template.yml up -d --no-deps --force-recreate --wait link-service`, wait 10 s, `scripts/smoke.sh`. Wiring it into a gate is a follow-up candidate (design.md Trade-offs).
- `releases/2026.12.1/nginx.conf`: a released train's frozen copy. Trains are not rewritten; the next cut copies the fixed `edge/nginx.conf`.
- The edge metrics exporter, the other gap on the same README list.

## Open decisions

None. Where the check lives is settled in design.md (Q1) as a two-way door.
