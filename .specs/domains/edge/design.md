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
  (`edge/nginx.conf:14`). A first segment made only of `;` parameters (`/;x/actuator`) passes it, and link-service
  answers 404 (REQ-EDGE-05).
- `location /` proxies everything else to upstream `link_service` with HTTP/1.1, an empty `Connection` header,
  `Host`, `X-Forwarded-For`, `X-Forwarded-Proto`, `X-Forwarded-Host`, and `proxy_redirect off` (`edge/nginx.conf:16-25`).
- Upstream keepalive 64 connections, idle 50 s, below Tomcat's 60 s
  (`edge/nginx.conf:2-9`). Without keepalive the edge ran out of source ports at about 470 new connections per second
  (finding 0, `releases/README.md:45-48`).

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

- The header comment says only `/api/` and short-code paths are routed; the config routes all but two prefixes: system D1.
- nginx resolves the upstream once at startup (`README.md:148`); no edge metrics exporter (`README.md:147`).
