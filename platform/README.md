# Hatchery Intelligence 3.0

A decision support platform for aquaculture hatcheries that **does not currently
produce vibriosis predictions**, and says so at every point where one would
normally appear.

That is the design, not a gap in it. No model has been trained, because no
eligible pre-onset dataset exists. Every scoring request therefore returns an
abstention naming the gate that shut it and the condition that would reopen it.
An abstention is not a probability of zero.

## What this build does deliver

| Capability | Status |
|---|---|
| Temporal eligibility verdicts, auditable per record | working |
| Data quality reporting (completeness, unit conflicts, duplicates, availability lag) | working |
| CSV ingestion with per-row rejection reasons | working |
| Resistance phenotype analysis under both MDR conventions | working, on 34 published isolates |
| Corrected six-tank survival benchmark | working |
| 1,000-seed simulation sweep | working |
| Out-of-distribution detector evaluation | working, synthetic only |
| Append-only audit log | working |
| Vibriosis probability | **refused — no model exists** |
| Treatment recommendation | **refused — out of scope** |
| Hatchery-wide MDR prevalence | **refused — not estimable from available data** |

## Repository layout

```
packages/schema/      Pydantic models and the PostgreSQL DDL they mirror
services/api/         FastAPI service
  eligibility/        the temporal contract; no scientific stack, no model engine
  decision/           gates A, B, C and the abstention contract
  ingestion/          CSV ingestion with per-row rejections
  quality/  amr/      reporting
  audit/              append-only; no update or delete function exists
  middleware/         security headers, request ids, JSON logs, rate limiting
research/             extraction, OOD, benchmark, simulation, run registry
migrations/           Alembic chain
web/                  Next.js frontend, 22 pages
ops/                  verified backup and restore
tests/                176 tests
evidence/             verification records
```

## Running it

```bash
export HI_DB_URL="postgresql+psycopg://user@host/hatchery"   # required
python -m alembic upgrade head
python -m uvicorn services.api.main:app --port 8000

cd web && npm install && npm run dev        # expects the API at :8000
```

For development, omit `HI_DB_URL` and an in-memory SQLite database is used. With
`HI_ENV=production` and no `HI_DB_URL`, the service **refuses to start** rather
than accepting writes it would silently lose.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `HI_DB_URL` | in-memory SQLite (development only) | database URL; required in production |
| `HATCHERY_DB_URL` | — | legacy alias, still read; `HI_DB_URL` wins |
| `HI_ENV` | `development` | `production` enables HSTS and the database guard |
| `HI_JWT_SECRET` | development value | must be set, ≥32 bytes, in production; the service refuses to start otherwise |
| `HI_RATE_LIMIT` | 120 | requests per window, **per process** |
| `HI_RATE_WINDOW_SECONDS` | 60 | window length |
| `HI_LOG_LEVEL` | INFO | JSON access log level |

## Testing

```bash
python -m pytest tests -q                       # 136 pass, 9 skip
HI_TEST_PG_URL="postgresql+psycopg://hi@host:5432/db" python -m pytest -q   # 176 pass
python -m pytest -q                            # 160 pass, 10 skip without PostgreSQL
cd web && npx tsc --noEmit && npm run build
python -I e2e_journey.py                       # 83 end-to-end checks
```

## What is not claimed

No security assessment, penetration test, certification or production-readiness
assessment has been carried out. No hatchery partnership exists. The rate
limiter counts per process, so N replicas allow N times the limit; the real
limit belongs at the gateway.

Version 1 is frozen and untouched: its 101 files are verified byte-identical to
the archive as received.


## Verification status of this release

| Check | Result |
|---|---|
| Automated tests, with PostgreSQL 16 and an unprivileged role | 176 / 176 |
| Automated tests, without PostgreSQL | 160 pass, 10 skip |
| End-to-end journey against a running server | 83 / 83 |
| Frontend `tsc --noEmit` | clean |
| Frontend production build | 23 pages |
| API surface | 22 endpoints over 20 paths |
| Leakage assertions L1–L12 | see `docs/TRACEABILITY.md` |

`docs/TRACEABILITY.md` maps every manuscript assertion to its implementation and
its tests, including the assertions that are enforced without a dedicated test
and the one (L3) that is evaluated only when a deployment configures it.

## Known limitations

- **Tenant isolation is enforced in the application, not the database.** An
  earlier version of the DDL enabled row-level security on `batch` and
  `observation` with no policies defined, under a comment claiming database-level
  isolation. That configuration does not isolate tenants and was removed. Proper
  RLS needs a per-connection tenant setting and policies that read it; it is not
  done.
- **`POST /auth/token` is a development issuer** and is refused when
  `HI_ENV=production`. A deployment must bind authentication to a real identity
  provider that assigns the role server-side.
- **No validated vibriosis model exists.** Gate A is shut; every scoring request
  abstains and records why.
