# 0004. The contracts module waits for v3

- Status: Accepted
- Date: 2026-12-03

## Context

The design spec lists a `contracts` module in the layout: Protobuf messages (`LinkCreated`, `LinkClicked`) with
generated Java, a script that builds a released contracts jar from its git tag, a workflow that opens bump PRs in every
consumer, and a Buf lint and breaking-change gate (G2). v1 is one service. It publishes and consumes no event.

## Options

| Option | Why it lost or won |
|---|---|
| Build the module in v1 as the spec lists it | It would ship a published jar, a tag-based install script, a bump workflow and a gate with no consumer. Nothing could fail those checks, so they would prove nothing. Rejected. |
| Build only the Protobuf files in v1 | Messages written before their first producer and consumer are guesses, and a contract is hard to change after the first release. Rejected. |
| Defer the whole module to the v3 plan | Contracts, `install-contracts.sh`, `contracts-bump.yml` and G2 arrive together with the first consumer (redirect-service reads `LinkCreated`). They get tested against real use. Chosen. |

## Decision

v1 has no `contracts` module, no install script, no bump workflow and no G2. Gate G2 is marked "added in the v3 plan" in
`CLAUDE.md`. The Enforcer rule `requireReleaseDeps` is already active, so the first dependency on contracts has to be a
released version.

## Consequences

- v1 is smaller and every check in it can fail.
- The first contracts release carries the full work of the v3 plan, including Buf and the expand, migrate, contract
  rule for changes.
- `GET /internal/links/{code}` moves to v3 for the same reason: its only caller is redirect-service.
- Tracing dependencies follow the same logic: v1 has no cross-service hop to trace, so Micrometer and OpenTelemetry
  arrive in v3.
