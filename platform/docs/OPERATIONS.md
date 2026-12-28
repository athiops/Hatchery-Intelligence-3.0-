# Operations

## Deploying

1. Provision PostgreSQL 16 or later. Create a database and an application role
   with `SELECT`, `INSERT` on all tables and `UPDATE`, `DELETE` only where the
   application needs them — **never** on `audit_event`.
2. Set `HI_DB_URL`, `HI_JWT_SECRET` (≥32 bytes, from a secret manager) and
   `HI_ENV=production`.
3. `python -m alembic upgrade head`.
4. Run behind a TLS-terminating reverse proxy. Set the real rate limit there:
   the application limiter counts per process and will not hold across replicas.
5. Point a readiness probe at `GET /api/v1/health`. It probes the database with
   a trivial statement and reports `degraded` when the database is unreachable,
   so a process that is up but cannot serve is not reported as healthy. The
   endpoint is exempt from rate limiting so a probe cannot be locked out.

## Migrations

The chain is two revisions. `HI_DB_URL` must be set explicitly — migrations
refuse to run without it rather than guessing a database.

```bash
python -m alembic upgrade head      # apply
python -m alembic check             # must report no new operations
python -m alembic downgrade -1      # step back one
```

`alembic check` is the drift guard: if it reports operations, the models and the
migrations have diverged and the tests are no longer testing production's
schema. It runs in CI.

## Backup

```bash
HI_DB_URL="postgresql://user@host/hatchery" ops/backup.sh /backups
```

The script dumps, records a SHA-256 against the bare filename, writes a row
count manifest, then **restores into a scratch database and compares** before
exiting 0. A backup that has not been restored is a hope, not a backup. Pass
`--skip-verify` only when another process verifies.

Schedule it daily, keep the dump and its `.sha256` together, and store them
somewhere the application role cannot reach.

## Restore

```bash
HI_DB_URL="postgresql://user@host/hatchery" ops/restore.sh /backups/x.dump hatchery_restored
```

| Situation | Exit | Behaviour |
|---|---|---|
| clean dump | 0 | restored, row counts printed |
| dump altered | 1 | digest check fails, nothing restored |
| target exists, no `--force` | 2 | refused |

All three are observed behaviour, not intentions.

## Logs

JSON, one object per line, on stdout. Each carries a request id, which is echoed
in the `x-request-id` response header so a user reporting a failure can name the
exact request. `authorization` and similar keys are redacted. The **route
template** is logged, not the populated path, so a hatchery identifier in a URL
does not end up in the logs.

## Incidents

- **Every request abstains.** Expected. Check `GET /api/v1/system/status`: if
  `model_engine` is `absent`, this is the designed state.
- **`degraded` from health.** The database is unreachable. The API will not
  serve writes; check connectivity and credentials.
- **429s.** Per-process limiter. Raise `HI_RATE_LIMIT` or, better, set the real
  limit at the gateway.
- **Rows accepted but missing.** Should be impossible: ingestion uses per-row
  savepoints and a regression test asserts the reported count equals the stored
  count. If seen, capture the job id and the audit events for it.

## Security posture — what is and is not enforced

**Authentication is not implemented.** `POST /api/v1/auth/token` is a
development issuer: it mints a token for whatever username and role the caller
asks for. It is refused when `HI_ENV=production`, which removes the
privilege-escalation hole but does not supply a replacement. Before any
deployment, bind authentication to an identity provider that establishes the
username and assigns the role **server-side**. The role must never be read from
the request body, as it is in development.

**Tenant isolation is enforced in the application, not the database.**
`auth.assert_tenant` is called on every route that touches tenant data, and the
test suite covers it. An earlier version of the DDL enabled row-level security
on `batch` and `observation` under a comment claiming database-level isolation.
Enabling RLS without defining a policy does not isolate tenants — PostgreSQL
then denies the table to every non-owner role — so the claim was false and the
configuration a latent hazard. It was removed.

Doing RLS properly needs a per-connection tenant setting, policies that read it,
and the application setting it inside each request's transaction. That is
deliberate work and it is **not done**.

**The audit log is append-only by privilege, not by trigger.** The application
role is not the table owner and holds only SELECT and INSERT on `audit_event`.
Run the application as a role that is not the owner, or this protection does not
exist. The REVOKE in the DDL and in migration `7a1c3e9d5b22` is defensive: on a
freshly created table PostgreSQL grants nothing to PUBLIC anyway.

**Run the database as an unprivileged role.** The PostgreSQL test suite only
means what it says when the test role is neither a superuser nor the table
owner; one test now asserts that the two roles differ rather than silently
passing as the owner.

## Running the end-to-end journey

The journey exercises the paths an operator and a reviewer take against a
running server, and asserts the refusals as hard as the successes.

```bash
HI_ENV=dev HI_DB_URL="sqlite:////tmp/journey.db" \
  python3 -m uvicorn services.api.main:app --port 8099 &
python3 ops/journey.py --base http://127.0.0.1:8099
```

72 checks; exit status is 0 only if every one passes. Run it twice against the
same database — the second run is a different test from the first, and it is
what found a duplicate create being reported as a server fault rather than a
client error.
