# Milestone checklist

| # | Milestone | Status | Evidence |
|---|---|---|---|
| 1 | Foundation — schema, DDL, eligibility engine | complete | `packages/schema/`, `services/api/eligibility/`, 31 + 16 tests |
| 2 | Backend — API, auth, ingestion, decision, audit | complete | 24 routes, 16 API tests |
| 3 | Research modules — extraction, OOD, benchmark, sweep, registry | complete | 18 tests; 29 independent checks re-run this session |
| 4 | Frontend — 22 pages on the live API | complete | 24 routes build; `tsc` clean |
| 5 | Full-stack integration | complete | 72/72 end-to-end checks (`ops/journey.py`); 7 defects found and fixed at the time, more since |
| 6 | Production engineering | complete | Alembic chain, PostgreSQL 16.16, hardening, verified backup/restore |
| 7 | Paper 1 | complete | `Paper1_Temporal_Eligibility_Audit.docx` / `.pdf`, 9 pages |
| 8 | Paper 2 | complete | `Paper2_Resistance_And_Detection.docx` / `.pdf`, 7 pages |
| 9 | Documentation and partnership package | complete | `README.md`, `docs/`, `Hatchery_Partnership_Package.docx` / `.pdf` |
| 10 | Final delivery | complete | archive, deck, test report, this checklist, dependency list |

## Quality gate

| Check | Result |
|---|---|
| Version 1 unmodified | 101/101 files byte-identical |
| Python tests pass | 176/176 with PostgreSQL; 166 pass and 10 skip without |
| Frontend production build | 24 routes |
| End-to-end journey | 72/72, repeatable against one database |
| Migrations apply and do not drift | `alembic check` clean on both engines |
| Backup restores and verifies | exit 0; tamper → 1; overwrite guard → 2 |
| No fabricated result, citation, dataset or partnership | every figure traced to a recomputation |
| No claim of vibriosis prediction performance | none appears in any deliverable |
| No hatchery-wide or aquaculture-wide MDR prevalence claimed | scoped to 34 published isolates |
| No treatment recommendation | refused by design |
| Unresolved discrepancies kept visible | flumequine and phenotype count, in paper and UI |
| OOD negative results reported as findings | Section 3 of Paper 2, and the OOD page |
| No claim of regulatory approval, certification or production readiness | stated absent in README, Paper 1 §9, deck |
| No secret in the archive | checked; `alembic.ini` carries no URL |
| Documents validate | all passed |


Figures updated 2026-12-26. Earlier revisions of this file reported 145 tests and
72 end-to-end checks, which were correct when written and stale by the time they
were read. `docs/TEST_REPORT.md` keeps the per-run history.
