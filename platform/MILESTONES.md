# Milestone checklist

| # | Milestone | Status | Evidence |
|---|---|---|---|
| 1 | Foundation | **done** | V1 101/101 files hash-identical; 59 tests |
| 2 | Backend | **done** | FastAPI, 18 routes, DB, ingestion, quality, AMR, decision, audit; 82 tests |
| 3 | Research modules | **done** | `experiments/RESULTS.md`, 100 tests |
| 4 | Frontend | done | Next.js, 23 pages, `tsc --noEmit` clean, production build verified |
| 5 | Integration | partial | API-level end-to-end covered in `tests/test_api.py`; no UI yet |
| 6 | Security and production engineering | partial | roles, tenancy, audit, Docker, CI done; Alembic, rate limiting, headers outstanding |
| 7 | Paper 1 | superseded | merged into the single integrated manuscript |
| 8 | Paper 2 | superseded | merged into the single integrated manuscript |
| 9 | Documentation | partial | README, RESULTS, MILESTONES; manuals outstanding |
| 10 | Final delivery | partial | software archive produced each turn |

## Known limitations

- Tests run on SQLite; PostgreSQL is the deployment target. Row-level security and
  ENUM types are PostgreSQL-only, so tenancy is additionally enforced in the service
  layer and tested there.
- No Alembic migrations; `Base.metadata.create_all` is used. This must be replaced
  before any data is loaded that has to survive a schema change.
- The token endpoint is a development issuer, not an identity provider.
- No security assessment, penetration test or certification has been performed.
- Two Ha 2023 published figures do not reconcile with the supplement and are recorded
  as open questions.
- All OOD results are synthetic and say nothing about real hatchery performance.

## Blocked on a hatchery partnership

Any infection model; conformal prediction evaluation; multitask learning; OOD
evaluation on real shift; opening gate A; any performance claim.


Status reviewed and corrected 2026-12-26: this file previously
reported the frontend as not started and migrations as absent, both of which were
present. A checklist that is not re-read is a claim, not a record.
