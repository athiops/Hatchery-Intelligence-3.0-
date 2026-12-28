# API reference

Base: `/api/v1`. All endpoints except `health`, `system/status`, `auth/token`,
`ingest/templates/{kind}`, `models` and the `research/*` family require a bearer
token. Tenancy is enforced in addition to role: a valid token for one hatchery
cannot read another.

## Roles

`administrator`, `data_steward`, `laboratory`, `hatchery_operator`, `researcher`.

## Endpoints

| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/health` | — | probes the database; `ok` or `degraded` |
| GET | `/system/status` | — | Gate A conditions, individually |
| POST | `/auth/token` | — | development issuer; bind to an IdP in deployment |
| POST | `/hatcheries` | admin, steward | 409 on duplicate |
| POST | `/batches` | tenancy | 422 on unknown hatchery, 409 on duplicate |
| GET | `/batches?hatchery_id=` | tenancy | |
| POST | `/observations` | tenancy | enforces both timestamp rules |
| GET | `/observations?batch_id=` | tenancy | ordered by availability, UTC |
| GET | `/ingest/templates/{kind}` | — | `observation` or `susceptibility` |
| POST | `/ingest/upload` | tenancy | multipart; per-row rejections |
| GET | `/ingest/jobs/{job_id}` | tenancy | same field names as the upload |
| GET | `/quality/report?hatchery_id=` | tenancy | |
| POST | `/eligibility/evaluate` | tenancy | takes a full opportunity |
| POST | `/eligibility/evaluate-batch` | tenancy | assembles it from stored rows |
| POST | `/eligibility/check-partition` | tenancy | assertion L11: refuses a split in which a batch spans two partitions |
| POST | `/decision/score` | tenancy | takes a full opportunity |
| POST | `/decision/score-batch` | tenancy | assembles it from stored rows |
| GET | `/amr/mdr-summary?hatchery_id=` | tenancy | both conventions, always |
| GET | `/models` | — | the gates, and any trained candidate whether or not it passed |
| GET | `/models/survival/surface` | — | the candidate's prediction grid, never without its error record |
| GET | `/audit/events` | admin, steward | includes `before` and `after` |
| GET | `/research/{ha2023,ood,benchmark,seed-sweep,experiments}` | — | 404 with an explanation if not run |

## The abstention contract

A scoring request never returns an error when it cannot score. It returns 200
with:

```json
{
  "outcome": "abstained",
  "gate": "A",
  "reason": "no_validated_model",
  "detail": { "first_unmet_condition": "a1_model_on_real_linked_episodes",
              "conditions": { "a1_...": false, "a2_...": false }},
  "resolves_if": "a model is trained on real linked episodes and passes internal and external validation with all leakage assertions green",
  "model_version": null
}
```

`model_version` is null because no model was consulted. No probability field
appears anywhere in the response — a regression test asserts this.

## Eligibility verdicts

`evaluate-batch` returns the engine's verdict, the features it actually used,
and the named checks:

```json
{ "eligible": false,
  "verdict": "no_resolvable_label",
  "checks": { "features_present": true, "history_valid": true,
              "prospective": true, "label_resolvable": false },
  "features_used": { "temperature_c": 29.4, "ph": null } }
```

The engine stops at the first failing condition, so a later check reports
`null` — **not reached** — rather than `true`. A check reported `true` was
genuinely evaluated and passed.

## Ingestion rejections

```json
{ "row": 4, "reason": "invalid_value", "detail": "available_at precedes measured_at" }
```

`reason` is a stable code, never an exception class name. `detail` never
contains SQL or its parameters; a database constraint is reported by its meaning
("references a row that does not exist"), not by echoing the statement.

## Errors

| Status | Meaning |
|---|---|
| 401 | no token |
| 403 | role or tenancy refuses |
| 404 | unknown entity |
| 409 | duplicate |
| 422 | the request violates a contract; the detail says which |
| 429 | rate limited; `retry-after` is set |


## POST /eligibility/check-partition

Checks a proposed site-and-time split for batch-level leakage (assertion L11).

A site-and-time split assigns each decision window independently, so a batch
whose production cycle crosses the cut contributes windows to the training
partition and the evaluation partition at the same time. Those windows share the
batch's history, its tank and its operators, so information crosses the cut
through the batch even though every window satisfies the temporal contract on its
own. The gap band narrows this and does not close it: a batch longer than
`gap_days` still spans the band.

Request:

```json
{
  "cut": "2026-01-20T00:00:00Z",
  "gap_days": 7,
  "held_out_sites": [],
  "windows": [
    {"batch_id": "B-long",  "hatchery_id": "H1", "decision_instant": "2026-01-02T00:00:00Z"},
    {"batch_id": "B-long",  "hatchery_id": "H1", "decision_instant": "2026-01-25T00:00:00Z"},
    {"batch_id": "B-early", "hatchery_id": "H1", "decision_instant": "2026-01-03T00:00:00Z"}
  ]
}
```

Response:

```json
{
  "assertion": "L11",
  "clean": false,
  "windows": 3,
  "batches": 2,
  "violations": [{"batch_id": "B-long", "splits": ["later", "train"]}],
  "remedy": "anchor each batch whole on its earliest decision window; the anchored assignment is given below and must be adopted explicitly",
  "anchored_assignment": {"B-early": "train", "B-long": "train"}
}
```

The anchored assignment is reported, never applied. Which records train a model
changes what the model learns, so it is a declared choice rather than a silent
correction.

A malformed window returns 422 rather than being skipped. Every call is written
to the audit log as `check_partition`, with the window count, the batch count and
the offending batch ids.

## GET /models and GET /models/survival/surface

The registry lists a candidate whether or not it passed, because a trained
model that failed validation is information and an empty list is not. Every
figure in both responses is read from one artefact shipped with the service
(`services/api/data/survival_model.json`); neither endpoint restates a number
written by hand, and a test asserts the two cannot drift.

`/models` returns, per candidate: `target`, `is_vibriosis_model`,
`may_be_used_for_vibriosis`, `status`, what it was `trained_on`, and a
`validation` block carrying the within-study figure, the leave-one-study-out
figure, the mean baseline, the residual interval and every estimator tried.
The within-study figure is never returned alone.

`/models/survival/surface` returns the prediction grid for an interface to
draw, together with `interval_pp`, the full `validation` block and a `caveat`.
A prediction is never served without the record of how wrong it is.

The grid holds only combinations of day, stage and treatment that occur in the
training data — 32 of the 110 the axes could express. The other 78 are
withheld rather than extrapolated, so an interface asking for one receives
nothing and can say so.

Both endpoints report `scoring_enabled: false`. Listing a candidate opens no
gate: the candidate forecasts a survival percentage, the vibriosis gate is
unaffected, and tests assert that reading either endpoint cannot change it.
