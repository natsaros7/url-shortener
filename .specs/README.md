# .specs — url-shortener spec system

A **link layer** over the existing sources of truth. Where it summarises, the linked source wins.
Grounded on `f16df91`, 2026-12-20. Workflow: [`steering/spec-rules.md`](steering/spec-rules.md). Kit: `kit/` (playbooks, templates, scripts).

## Router: read THIS, then open the ONE file you need

| If you need… | Open only |
|---|---|
| What the system does, topology, component registry | [`system/architecture.md`](system/architecture.md) |
| How one domain works | [`domains/link-service/design.md`](domains/link-service/design.md) · [`domains/edge/design.md`](domains/edge/design.md) · [`domains/releases/design.md`](domains/releases/design.md) |
| What a domain must do (REQ ids) | [`domains/link-service/requirements.md`](domains/link-service/requirements.md) · [`domains/edge/requirements.md`](domains/edge/requirements.md) · [`domains/releases/requirements.md`](domains/releases/requirements.md) |
| End-to-end flows, known drift | [`system/data-flows.md`](system/data-flows.md) |
| To make a non-trivial change (a new stage, v2 on) | [`steering/spec-rules.md`](steering/spec-rules.md), then `kit/playbooks/new-feature.md`; stage specs go in `features/` |
| Settled decisions | [`steering/decisions.md`](steering/decisions.md) |
| Standards and gates | [`steering/code-standards.md`](steering/code-standards.md) |
| What agents may do alone | [`steering/autonomy.md`](steering/autonomy.md) |
| What setup learned, and the open UNKNOWNs | [`steering/project-profile.md`](steering/project-profile.md) |

## Sources of truth outside `.specs/`

| Source | Where | Rule |
|---|---|---|
| Architecture decisions | [`docs/adr/`](../docs/adr/) | Link only. An ADR wins over everything here and over the design spec |
| Design spec (v1 requirements, history) | [`docs/superpowers/specs/2026-12-02-url-shortener-design.md`](../docs/superpowers/specs/2026-12-02-url-shortener-design.md) | Link only. History: stage specs from v2 on live in `features/` |
| Project gates | [`CLAUDE.md`](../CLAUDE.md) `## Gates` | spec-rules §7 runs them with the factory environment set explicitly |
| Measured results and VM budget | [`releases/README.md`](../releases/README.md) | Link only |
| Load journal | [`docs/load/README.md`](../docs/load/README.md) | Append-only, written by `scripts/load.sh` |
