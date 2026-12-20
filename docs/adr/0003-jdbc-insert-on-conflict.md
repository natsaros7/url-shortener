# 0003. link-service persists with JdbcClient and INSERT ... ON CONFLICT

- Status: Accepted
- Date: 2026-12-03

## Context

Aliases and generated codes share one namespace: one unique `short_code` column. A generated code can already be taken by
a custom alias. In that case generation moves on to the next ID and retries, at most 5 attempts in total, then answers
503. A custom alias that is taken must answer 409. A link row is written once and never updated, and its key is
assigned by the service (an alias or a generated code), not by the database.

In Postgres a failed statement aborts the whole transaction. A unique-violation exception inside the create use case
would stop all further statements, so without a savepoint per attempt the retry could not continue in the same transaction.

## Options

| Option | Why it lost or won |
|---|---|
| Spring Data JPA, `save()` and catch the constraint violation | The violation aborts the transaction, so the retry needs a new transaction per attempt and the use-case boundary gets awkward. With an assigned key, `save()` also merges, which overwrites an existing row instead of failing. Rejected. |
| JPA with an existence check before insert | A race between the check and the insert remains, so the constraint is still needed. It adds a read per create and does not remove the problem. Rejected. |
| `JdbcClient` with `INSERT ... ON CONFLICT (short_code) DO NOTHING` | The insert reports the collision as "0 rows inserted", with no exception and no aborted transaction. One statement, race-free. Chosen. |

## Decision

link-service uses `JdbcClient` in its persistence adapter, with `INSERT ... ON CONFLICT (short_code) DO NOTHING`. Zero
rows inserted means the code is taken: for a custom alias the use case answers 409, for a generated code it tries the next ID.
Flyway owns the schema. No entity layer exists, so `open-in-view` is not a concern.

The choice covers link-service only: one immutable row with a service-assigned key. Each later service picks JPA or `JdbcClient`
for itself, by the shape of its data.

## Consequences

- The collision path is a normal return value and is covered by an explicit test.
- Mapping between rows and domain objects is written by hand. For one small aggregate that is less code than an entity
  layer.
- Postgres-specific SQL ties the adapter to Postgres, which the project already uses in every test through Testcontainers.
