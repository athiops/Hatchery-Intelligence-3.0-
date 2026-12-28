# Architecture

## The one idea

Everything here follows from a single question asked per record: **was this
knowable at the moment the decision would have been taken?** The eligibility
engine answers it, and nothing downstream is permitted to bypass that answer.

## Layers

```
          Next.js frontend (22 pages)
                    │ HTTPS, JWT bearer
          ┌─────────▼──────────┐
          │  middleware        │  request id · JSON logs · headers · rate limit
          ├────────────────────┤
          │  FastAPI routes    │  role + tenancy enforced per route
          ├────────────────────┤
          │  decision service  │  gate A → gate C → gate B → model client
          ├────────────────────┤
          │  eligibility       │  the temporal contract (stdlib + schema only)
          ├────────────────────┤
          │  SQLAlchemy        │  constraints mirrored in the DDL
          └─────────┬──────────┘
                    │
              PostgreSQL 16
```

## The dependency boundary, stated precisely

The eligibility engine depends on the standard library and on `packages.schema`,
which uses Pydantic. It is **not** standard-library-only, and the README of an
earlier draft said otherwise; that was wrong and is corrected here.

What it does avoid, and what `tests/test_import_graph.py` enforces, is any
scientific stack (numpy, pandas, scipy) and anything from the model engine. A
further test pins the actual third-party surface to a small set
(`pydantic`, `pydantic_core`, `annotated_types`, `typing_extensions`,
`typing_inspection`). The point of the boundary is that an eligibility verdict
cannot quietly come to depend on a model.

## Gates

| Gate | Question | Failure |
|---|---|---|
| A | Does a validated model exist at all? | abstain, system-level |
| C | Does the current population resemble the training one? | abstain, population-level |
| B | Is this particular record admissible? | abstain, record-level |

They are evaluated A → C → B, cheapest and most general first. Gate A is
currently shut on all six of its conditions, so no request reaches a model
client.

## Constraints, declared three times

The ordering `measured_at ≤ available_at` and the rule that a null value must be
explained by `below_detection` are enforced in the Pydantic model, in the
SQLAlchemy table, and in the PostgreSQL CHECK constraints.
`tests/test_schema_parity.py` checks the three agree, and
`tests/test_postgres.py` confirms the database itself refuses violations rather
than relying on the application to.

## Timestamps

Every timestamp leaving the database passes through one normalisation point.
SQLite returns naive values; PostgreSQL returns aware values rendered in the
server session's timezone. Both are converted to UTC there, so the same instant
always leaves the API written the same way.

## Audit

The audit service exposes no update or delete function — not a guarded one, none
at all — and the DDL revokes `UPDATE` and `DELETE` on `audit_event` from
`PUBLIC`. Both are tested. An abstention is recorded as an action in its own
right, with its gate and resolving condition, because a log that records that an
event happened without recording what happened is not an audit trail.
