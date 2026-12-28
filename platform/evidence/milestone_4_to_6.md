# Verification evidence — Milestones 4 to 6

Every figure below was produced by running the thing described, in this workspace,
on the dates shown by the commands themselves. Nothing here is copied from an
earlier progress message.

## Milestone 4 — frontend

- 22 pages + a not-found route build. `npm run build` reports 24 prerendered
  routes: `/`, `/login`, `/system`, `/decision`, `/eligibility`, `/vibriosis`,
  `/models`, `/amr`, `/ood`, `/benchmark`, `/simulation`, `/experiments`,
  `/hatcheries`, `/batches`, `/observations`, `/upload`, `/ingestion`,
  `/quality`, `/audit`, `/reports`, `/users`, `/settings`, plus `/_not-found`.
- `npx tsc --noEmit` is clean.
- Every research page reads live API output. `/api/v1/research/ha2023/isolates`
  returns `count: 34`; the AMR page renders those 34 isolates with
  `imported_published` provenance and keeps both unresolved extraction
  discrepancies visible.

## Milestone 5 — end-to-end integration

`/home/claude/e2e/journey.py`, run against a live uvicorn process: **72/72 checks
pass**. It exercises health, system status, token issuance for all five roles,
tenancy refusals, hatchery and batch creation, 17 observations, CSV ingestion
with three distinct rejections, the quality report, eligibility from stored
observations, a scoring request, the AMR summary, all five research endpoints,
the model registry and the audit log.

### Defects the journey exposed, each now fixed and covered by a regression test

1. **A rejected CSV row discarded the rows accepted before it.** `session.rollback()`
   on a rejection rolled back the whole transaction. The job reported
   `accepted: 2` while **zero** rows were stored. Fixed with a per-row
   `begin_nested()` savepoint. Test:
   `test_the_accepted_count_equals_the_rows_actually_stored`.
2. **Rejection reasons were exception class names and the detail echoed SQL,**
   including the INSERT statement and its parameters. Fixed with stable reason
   codes and a sanitised detail. Tests:
   `test_rejection_reasons_are_stable_codes_not_exception_class_names`,
   `test_a_database_rejection_does_not_echo_the_statement_or_its_parameters`.
3. **Evaluating a stored batch raised a 500** — SQLite returns naive timestamps
   and the engine compared one with an aware decision instant. Fixed with a
   single normalisation point. Test:
   `test_evaluating_a_stored_batch_does_not_raise_on_timestamp_comparison`.
4. **The audit list omitted the recorded state**, so an abstention was visible as
   an event but its gate and reason were not readable. Fixed. Tests:
   `test_the_audit_list_returns_the_recorded_state`,
   `test_an_abstention_is_logged_with_its_gate`.
5. **Two names for one setting.** `init_engine` read `HATCHERY_DB_URL` while the
   migrations and run scripts used `HI_DB_URL`, so the API silently fell back to
   an in-memory database. `HI_DB_URL` is now canonical, the legacy name is still
   read, and production refuses to start on an in-memory database. Tests in
   `tests/test_hardening.py`.
6. **The upload response and the job lookup described one object in two
   vocabularies** (`accepted` vs `rows_accepted`). Unified. Test:
   `test_the_two_job_views_use_the_same_field_names`.
7. **The frontend invented role names** (`clinician`, `operator`) that the API
   does not have. Corrected to the five real roles.

## Milestone 6 — production engineering

### Migrations
- Alembic chain of two revisions: `04ce206fd6bd` initial schema,
  `4c717459f9fd` performance indexes.
- `alembic check` reports **no new upgrade operations** on both SQLite and
  PostgreSQL: the models and the migrations have not diverged.
- Downgrade to base and upgrade again both succeed on PostgreSQL.
- No credential appears in any migration file or in `alembic.ini`; migrations
  refuse to run without an explicit `HI_DB_URL`.

### PostgreSQL
Tested on **PostgreSQL 16.16**, not only SQLite. `tests/test_postgres.py`: 9
tests pass. They confirm the engine itself enforces `obs_timestamps_ordered`,
`obs_null_value_explained` and `obs_provenance`; that timestamps round-trip as
UTC; that eligibility and abstention behave identically to SQLite; that
`UPDATE` and `DELETE` on `audit_event` are refused to a non-owner role with
"permission denied"; and that the planner **chooses**
`ix_observation_batch_variable_available` for the hot read at realistic
cardinality (40 batches × 4 variables × 30 readings = 4,800 rows), with no
sequential scan.

A further defect was found here: PostgreSQL rendered timestamps in the server
session's timezone, so the same instant left the API as `+05:30` rather than
UTC. Normalisation now converts as well as attaches.

### Hardening
`tests/test_hardening.py`: 12 tests. Security headers on every response, HSTS
only in production, request ids honoured and returned, JSON access logs with
`authorization` redacted and the **route template** rather than the populated
path, a fixed-window rate limiter that reports `retry-after` and per-caller
allowances, and `/api/v1/health` exempt so a probe cannot be locked out.

The rate limiter counts per process; with N replicas it allows N times the
limit. That is stated in its docstring, and the real limit belongs at the
gateway.

### Backup and restore
`ops/backup.sh` dumps, records a SHA-256 against the bare filename, writes a row
count manifest, then **restores into a scratch database and compares**, exiting
non-zero if the counts differ. Observed on a 250-row database:

```
backup: verified — 250 observation rows restored, matching the source   (exit 0)
```

`ops/restore.sh` observed behaviour:

| case | exit | result |
|---|---|---|
| clean dump moved to another directory | 0 | restored, 250 observation rows |
| dump altered by one byte | 1 | `FAILED` / `computed checksum did NOT match` |
| target database already exists, no `--force` | 2 | refused |

## Test totals

| suite | result |
|---|---|
| full suite, SQLite only | 131 passed, 9 skipped |
| full suite with `HI_TEST_PG_URL` set | **140 passed** |
| frontend typecheck | clean |
| frontend production build | 24 routes |
| end-to-end journey | 72/72 |

## Not done, and not claimed
- No security assessment, penetration test or certification has been carried
  out. The hardening above is a set of controls, not an assurance.
- No load or soak test has been run.
- Version 1 remains frozen: 101/101 files byte-identical to the uploaded
  archive.
