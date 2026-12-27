# edge — Design (as-built)

> Path `edge/`, no version of its own: each train carries a copy (`scripts/cut-train.sh:13`), grounded on `f16df91` 2026-12-20.
> Decisions: the edge exists from v1 so public URLs never change between stages
> (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:202`).

## Stack

nginx 1.31 alpine-slim, one server block in `edge/nginx.conf`, mounted read-only as the default site
(`releases/compose.template.yml:44-55`). 64 MiB, 1 CPU.

## Behaviour

Flow 2 in [`system/data-flows.md`](../../system/data-flows.md) shows the routing.

- `location ~* "^/(internal|actuator)(/|;|$)"` returns 404: case-insensitive, and covers `;` path parameters
  (`edge/nginx.conf:19`). A first segment made only of `;` parameters (`/;x/actuator`) passes it, and link-service
  answers 404 (REQ-EDGE-05).
- `location /` proxies everything else to upstream `link_service` with HTTP/1.1, an empty `Connection` header,
  `Host`, `X-Forwarded-For`, `X-Forwarded-Proto`, `X-Forwarded-Host`, and `proxy_redirect off` (`edge/nginx.conf:21-30`).
- Upstream keepalive 64 connections, idle 50 s, below Tomcat's 60 s
  (`edge/nginx.conf:5-14`). Without keepalive the edge ran out of source ports at about 470 new connections per second
  (finding 0, `releases/README.md:45-48`).
- The edge re-resolves `link-service` through Docker's DNS (`127.0.0.11`, `valid=10s`): the upstream has a shared-memory
  `zone` and its server line is `resolve` (`edge/nginx.conf:3-8`). A recreated link-service is followed within about 10 s,
  with no edge restart or reload.

## Public interface

- **HTTP**: the public entry point of the system. In v1 every non-closed path reaches link-service. v3 sends `GET /{code}`
  to redirect-service; v5 round-robins over two link-service instances
  (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:65`).
- **gRPC / messaging**: none.

## Data

None.

## Config / ports

Listens on 80; compose publishes 127.0.0.1:8080 (`releases/compose.template.yml:46-47`). The local stack mounts
`edge/nginx.conf`; a train mounts its own copy via `EDGE_CONF=./nginx.conf` (`releases/2026.12.1/train.env:4`).

## Drift register (local)

- No edge metrics exporter (`README.md:147`).
