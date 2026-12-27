# edge — Requirements (as-built)

What the edge does today, with evidence. Source: design spec §5.1 (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:65`).

| ID | Capability | Evidence |
|---|---|---|
| [REQ-EDGE-01] | The edge is the only published entry point to the services, bound to 127.0.0.1:8080 (the observability profile publishes only the Prometheus and Grafana UIs) | `edge/nginx.conf:16-17`, `releases/compose.template.yml:44-47` |
| [REQ-EDGE-02] | A path whose first segment is `internal` or `actuator` (any case, also with `;` parameters) answers 404 and is never proxied | `edge/nginx.conf:19`, `scripts/smoke.sh:29-31` |
| [REQ-EDGE-03] | Every other path is proxied to link-service with `Host` and `X-Forwarded-For/Proto/Host`, without rewriting `Location` | `edge/nginx.conf:21-30`, `scripts/smoke.sh:18-20` |
| [REQ-EDGE-04] | Upstream connections are reused: keepalive 64, idle timeout 50 s (below Tomcat's 60 s) | `edge/nginx.conf:5-14`, `releases/README.md:45-47` |
| [REQ-EDGE-05] | A path whose first segment is only `;` parameters (`/;x/actuator/prometheus`, `/;x/internal/x`) passes the edge's rule, and link-service answers 404 for it: Spring does not route it to the actuator. A framework upgrade that changed this would open the actuator through the edge, so the smoke check asserts it | `scripts/smoke.sh:28-30`; live probe of 17 path variants through the edge, all 404 (2026-12-20) |
| [REQ-EDGE-06] | The edge re-resolves `link-service` through Docker's DNS (`127.0.0.11`) every 10 s (`valid=10s`), so a recreated link-service is followed without an edge restart | `edge/nginx.conf` (resolver, upstream `zone`, `server ... resolve`) |
