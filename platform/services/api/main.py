"""Hatchery Intelligence v2 API.

The eligibility and data-integrity engine is the product; predictive models are an
optional module. With no model registered every scoring request abstains, which is
the system's correct behaviour in its current state (audit 16.1).
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
from functools import lru_cache
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import uuid4

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fastapi import Depends, FastAPI, HTTPException, UploadFile, File, Form, status
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from packages.schema import DecisionOpportunity, Endpoint, Provenance
from services.api import auth, inspection
from services.api.amr import mdr_summary
from services.api.audit import list_events, record_event
from services.api.db import get_session, init_engine
from services.api.db.tables import (
    Batch, ClinicalEpisode, FollowupWindow, Hatchery, IngestJob,
    IsolateSusceptibility, Observation,
)
from services.api.decision import DecisionService, GateAStatus
from services.api.eligibility import (
    EligibilityEngine, SplitConfig, anchor_split_by_batch, batch_split_violations,
)
from services.api.ingestion import (
    OBSERVATION_TEMPLATE, SUSCEPTIBILITY_TEMPLATE,
    ingest_observations_csv, ingest_susceptibility_csv,
)
from services.api.quality import quality_report
from services.api.middleware import install as install_hardening
from services.api.routers import research as research_router

API_VERSION = "v1"
FEATURES = ("temperature_c", "salinity_ppt", "ph", "dissolved_oxygen_mg_l")
# Declared, not inferred: the window L3 requires and the MDR class threshold.
HISTORY_WINDOW_HOURS = 24.0
HISTORY_MAX_GAP_HOURS = 6.0
MDR_CLASS_THRESHOLD = 3

app = FastAPI(
    title="Hatchery Intelligence",
    version="2.0.0-alpha",
    description=(
        "Research decision-support platform for aquaculture hatchery disease and "
        "antimicrobial resistance studies. No validated predictive model exists; "
        "scoring endpoints abstain by design."
    ),
)


def db() -> Session:
    s = get_session()
    try:
        yield s
    finally:
        s.close()


_eligibility = EligibilityEngine(feature_names=FEATURES, horizon_hours=48)
_decision = DecisionService(eligibility=_eligibility, gate_a=GateAStatus())


install_hardening(app)
app.include_router(research_router.router)


@app.on_event("startup")
def _startup() -> None:
    init_engine()


# --- system ---------------------------------------------------------------

@app.get(f"/api/{API_VERSION}/health")
def health() -> dict[str, Any]:
    """Liveness and readiness in one response.

    The database is probed with a trivial statement rather than reported from
    configuration, so a reachable process with an unreachable database reports
    `degraded` instead of `ok`.
    """
    database = "unreachable"
    status_text = "degraded"
    try:
        with get_session() as probe:
            probe.execute(text("SELECT 1"))
        database = "reachable"
        status_text = "ok"
    except Exception:  # noqa: BLE001 - reported, not raised, so the probe stays cheap
        pass
    return {
        "status": status_text,
        "version": app.version,
        "api_version": API_VERSION,
        "database": database,
        "scoring_enabled": _decision.gate_a.open,
    }


@app.get(f"/api/{API_VERSION}/system/status")
def system_status() -> dict[str, Any]:
    """Honest system state. Gate A conditions are shown individually."""
    from dataclasses import asdict
    return {
        "model_engine": "absent",
        "scoring_enabled": _decision.gate_a.open,
        "gate_a_conditions": asdict(_decision.gate_a),
        "first_unmet_condition": _decision.gate_a.first_unmet(),
        "statement": (
            "No model has been trained on real linked episodes. Every scoring "
            "request abstains. This is the designed state, not a fault."
        ),
    }


class TokenRequest(BaseModel):
    username: str
    role: auth.Role
    hatchery_id: str | None = None


@app.post(f"/api/{API_VERSION}/auth/token")
def token(req: TokenRequest) -> dict[str, str]:
    """Development token issuer, refused in production.

    This endpoint mints a token for whatever username and role the caller asks
    for, with no authentication of its own. That is appropriate for development
    and for the test suite, and it is a privilege-escalation hole anywhere else:
    any caller could request an administrator token and read every tenant.

    A comment saying "development only" does not stop it running in production,
    so the guard is executable. With HI_ENV=production the endpoint refuses, and
    the deployment must bind authentication to a real identity provider that
    establishes the username and assigns the role server-side. The role must
    never be taken from the request body, as it is here.
    """
    if auth.is_production():
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "the development token issuer is disabled in production; "
            "authenticate through the configured identity provider",
        )
    return {"access_token": auth.issue_token(req.username, req.role, req.hatchery_id),
            "token_type": "bearer"}


# --- hatcheries and batches ----------------------------------------------

class HatcheryIn(BaseModel):
    hatchery_id: str
    region: str | None = None
    provenance: Provenance = Provenance.REAL


@app.post(f"/api/{API_VERSION}/hatcheries", status_code=201)
def create_hatchery(
    body: HatcheryIn,
    p: auth.Principal = Depends(auth.require_roles(auth.Role.ADMINISTRATOR, auth.Role.DATA_STEWARD)),
    s: Session = Depends(db),
) -> dict[str, Any]:
    if s.get(Hatchery, body.hatchery_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "hatchery already exists")
    s.add(Hatchery(hatchery_id=body.hatchery_id, region=body.region,
                   provenance=body.provenance.value))
    record_event(s, actor=p.username, action="create", entity="hatchery",
                 entity_id=body.hatchery_id, after=body.model_dump(mode="json"))
    s.commit()
    return {"hatchery_id": body.hatchery_id}


class BatchIn(BaseModel):
    batch_id: str
    hatchery_id: str
    tank_id: str
    stock_date: datetime | None = None
    provenance: Provenance = Provenance.REAL


@app.post(f"/api/{API_VERSION}/batches", status_code=201)
def create_batch(
    body: BatchIn,
    p: auth.Principal = Depends(auth.current_principal),
    s: Session = Depends(db),
) -> dict[str, Any]:
    auth.assert_tenant(p, body.hatchery_id)
    if not s.get(Hatchery, body.hatchery_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown hatchery")
    if s.get(Batch, body.batch_id):
        # Without this the unique constraint raises and the client is told the
        # server failed, when in fact the client's request was the problem.
        raise HTTPException(status.HTTP_409_CONFLICT, "batch already exists")
    s.add(Batch(batch_id=body.batch_id, hatchery_id=body.hatchery_id,
                tank_id=body.tank_id, stock_date=body.stock_date,
                provenance=body.provenance.value))
    record_event(s, actor=p.username, action="create", entity="batch",
                 entity_id=body.batch_id, after=body.model_dump(mode="json"))
    s.commit()
    return {"batch_id": body.batch_id}


@app.get(f"/api/{API_VERSION}/batches")
def list_batches(
    hatchery_id: str,
    p: auth.Principal = Depends(auth.current_principal),
    s: Session = Depends(db),
) -> list[dict[str, Any]]:
    auth.assert_tenant(p, hatchery_id)
    rows = s.scalars(select(Batch).where(Batch.hatchery_id == hatchery_id))
    return [{"batch_id": b.batch_id, "tank_id": b.tank_id,
             "provenance": b.provenance} for b in rows]


# --- observations ---------------------------------------------------------

class ObservationIn(BaseModel):
    batch_id: str
    variable: str
    value: float | None = None
    units: str | None = None
    measured_at: datetime
    available_at: datetime
    below_detection: bool = False
    provenance: Provenance = Provenance.REAL


@app.post(f"/api/{API_VERSION}/observations", status_code=201)
def create_observation(
    body: ObservationIn,
    p: auth.Principal = Depends(auth.current_principal),
    s: Session = Depends(db),
) -> dict[str, Any]:
    """Record a single measurement.

    The two timestamp rules and the below-detection rule are enforced here, in the
    database CHECK constraints, and in the Pydantic schema. A value that cannot
    satisfy all three never reaches a table.
    """
    batch = s.get(Batch, body.batch_id)
    if batch is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown batch")
    auth.assert_tenant(p, batch.hatchery_id)
    if body.available_at < body.measured_at:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "available_at must not precede measured_at")
    if body.value is None and not body.below_detection:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "a null value must be explained by below_detection")
    if body.value is not None and body.below_detection:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "a below-detection row carries no value")
    oid = uuid4().hex
    s.add(Observation(observation_id=oid, batch_id=body.batch_id,
                      variable=body.variable, value=body.value, unit=body.units,
                      measured_at=body.measured_at, available_at=body.available_at,
                      below_detection=body.below_detection,
                      provenance=body.provenance.value))
    record_event(s, actor=p.username, action="create", entity="observation",
                 entity_id=oid, after=body.model_dump(mode="json"))
    s.commit()
    return {"observation_id": oid}


@app.get(f"/api/{API_VERSION}/observations")
def list_observations(
    batch_id: str,
    p: auth.Principal = Depends(auth.current_principal),
    s: Session = Depends(db),
) -> list[dict[str, Any]]:
    batch = s.get(Batch, batch_id)
    if batch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown batch")
    auth.assert_tenant(p, batch.hatchery_id)
    rows = s.scalars(
        select(Observation).where(Observation.batch_id == batch_id)
        .order_by(Observation.available_at, Observation.variable))
    return [{"observation_id": o.observation_id, "variable": o.variable,
             "value": o.value, "units": o.unit,
             "measured_at": _as_utc(o.measured_at).isoformat(),
             "available_at": _as_utc(o.available_at).isoformat(),
             "below_detection": o.below_detection,
             "provenance": o.provenance} for o in rows]


# --- the survival candidate ------------------------------------------------
#
# One artefact is the source of truth for every figure the registry and the
# surface endpoint report. Nothing below restates a number: a figure that is
# not in the artefact cannot be served, and a figure that changes there changes
# in both endpoints at once.

_SURVIVAL_PATH = pathlib.Path(__file__).resolve().parent / "data" / "survival_model.json"


@lru_cache(maxsize=1)
def survival_artefact() -> dict[str, Any] | None:
    """The trained candidate's record, or None if it was not shipped."""
    try:
        return json.loads(_SURVIVAL_PATH.read_text())
    except (OSError, ValueError):
        return None


def _survival_entry() -> list[dict[str, Any]]:
    a = survival_artefact()
    if a is None:
        return []
    v = a["validation"]
    across = {k: m for k, m in v["task1_leave_one_study_out"].items() if k != "mean baseline"}
    best_mae = min(across, key=lambda k: across[k]["mae"])
    within = {k: m for k, m in v["task1_within_study"].items() if k != "mean baseline"}
    best_within = min(within, key=lambda k: within[k]["mae"])
    base = v["task1_leave_one_study_out"]["mean baseline"]
    return [{
        "id": "survival-gbr-2026.12",
        "target": "survival_percentage",
        "is_vibriosis_model": False,
        "may_be_used_for_vibriosis": False,
        "status": "candidate_failed_external_validation",
        "trained_on": {
            "rows": a["rows_used"], "pooled_rows": a["rows_pooled"],
            "studies_fitted": a["studies_with_day"], "studies_pooled": a["studies_pooled"],
            "units": a["units"],
            "source": "published secondary data, no hatchery partner data"},
        "validation": {
            "within_study": {"estimator": best_within, **within[best_within],
                             "design": "grouped by tank or sample, 5-fold"},
            "leave_one_study_out": {"estimator": best_mae, **across[best_mae],
                                    "folds": a["studies_with_day"],
                                    "design": "leave-one-study-out, study indicator dropped"},
            "mean_baseline_leave_one_study_out": base,
            "residual_interval_pp": a["interval_pp"],
            "all_estimators": v},
        "verdict": ("On a study contributing no training rows the candidate is not "
                    "distinguishable from predicting the overall mean. It is retained "
                    "as a documented negative result, not served."),
    }]


# --- model registry -------------------------------------------------------


# --- inspection-process identification -------------------------------------
#
# Early-warning evaluation is only meaningful if the onset risk it is scored
# against is recoverable from the recording practice in use. This endpoint
# reports which identification regime a recording practice puts a source in,
# and what would move it. It computes nothing about any particular tank and
# serves no prediction.

class RecordingPractice(BaseModel):
    """How a data source records its own observation process."""
    name: str = Field(min_length=1, max_length=120)
    feature_history: bool = False
    inspection_times: bool = False
    inspection_rule: Literal["scheduled", "suspicion", "mixed", "unknown"] = "unknown"
    probe_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    onset_time: bool = False
    detection_time: bool = False
    linkage: bool = False


class IdentificationQuery(BaseModel):
    practice: RecordingPractice
    detection_pmf: list[float] | None = Field(
        default=None, max_length=512,
        description="Optional detection-time pmf, used to bound the horizon risk.")
    t: int = Field(default=0, ge=0, le=512)
    horizon: int = Field(default=1, ge=1, le=512)


@app.post(f"/api/{API_VERSION}/inspection/identification")
def inspection_identification(body: IdentificationQuery,
                              p: auth.Principal = Depends(auth.require_roles(
                                  auth.Role.RESEARCHER, auth.Role.DATA_STEWARD,
                                  auth.Role.ADMINISTRATOR))) -> dict[str, Any]:
    """Which identification regime a recording practice permits, and the remedy.

    The regimes are point, partial and none. A verdict of none means no bound
    can be formed at all, which is a stronger statement than a wide bound and
    is reported as such.
    """
    m = inspection.SourceMetadata(
        name=body.practice.name,
        feature_history=body.practice.feature_history,
        inspection_times=body.practice.inspection_times,
        inspection_rule=body.practice.inspection_rule,
        probe_fraction=body.practice.probe_fraction,
        onset_time=body.practice.onset_time,
        detection_time=body.practice.detection_time,
        linkage=body.practice.linkage)
    v = inspection.classify(m)
    out: dict[str, Any] = {
        "source": v.source, "regime": v.regime, "reason": v.reason,
        "remedy": v.remedy, "missing": v.missing,
        "serves_prediction": False,
    }

    if body.detection_pmf:
        total = sum(body.detection_pmf)
        if total <= 0:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "detection_pmf must sum to a positive value")
        q = [x / total for x in body.detection_pmf]
        if any(x < 0 for x in q):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "detection_pmf must be non-negative")
        lo, hi = inspection.feasible_delay_set(q)
        a, b, naive = inspection.horizon_risk_bounds(q, body.t, body.horizon)
        out["horizon_risk"] = {
            "window": [body.t, body.t + body.horizon],
            "lower": round(a, 6), "upper": round(b, 6),
            "naive_detection_as_onset": round(naive, 6),
            "feasible_delay_rate": [round(lo, 6), round(hi, 6)],
            "caveat": ("The plug-in bound is degenerate on an empirical pmf: one empty "
                       "tail cell forces the naive value. Treat these figures as "
                       "illustrative of the algebra, not as an estimate. See "
                       "deliverables/INVENTION_ATTEMPT.md."),
        }
    return out

@app.get(f"/api/{API_VERSION}/models")
def list_models() -> dict[str, Any]:
    """The served model versions, and the gates a version must clear to be served.

    One candidate is registered. It forecasts a survival percentage, not vibriosis,
    and it does not clear external validation, so it is listed as a candidate and
    scoring stays off. The gates are reported so that the refusal is legible as a
    consequence of unmet requirements rather than as a missing feature.
    """
    return {
        "models": _survival_entry(),
        "scoring_enabled": False,
        "reason": ("No validated vibriosis model is registered. The one registered candidate "
                   "forecasts a survival percentage, not disease onset, and it fails "
                   "leave-one-study-out validation, so it is not served. No eligible "
                   "pre-onset vibriosis dataset exists, so no disease model has been "
                   "trained and no score can be returned."),
        "lifecycle": [
            {"stage": "Eligible training set",
             "requirement": "Records admissible under the temporal contract, with onset times "
                            "and availability times recorded.",
             "satisfied": False},
            {"stage": "Outcome definition",
             "requirement": "Clinically confirmed onset instants, with censoring recorded "
                            "where onset is unknown.",
             "satisfied": False},
            {"stage": "Internal validation",
             "requirement": "Leave-one-tank-out and rolling-origin results, with a seven-day "
                            "gap between train and test.",
             "satisfied": False},
            {"stage": "Calibration assessment",
             "requirement": "Calibration reported alongside discrimination.",
             "satisfied": False},
            {"stage": "External validation",
             "requirement": "Performance at an independent hatchery that contributed no "
                            "training data.",
             "satisfied": False},
            {"stage": "Abstention policy",
             "requirement": "Gates A, B and C configured, with thresholds set on reference "
                            "data rather than on the test set.",
             "satisfied": False},
        ],
    }


@app.get(f"/api/{API_VERSION}/models/survival/surface")
def survival_surface() -> dict[str, Any]:
    """The candidate's prediction grid, so an interface can show what it does.

    Served with the validation record attached and never without it: an
    interface that can draw a prediction can also state how wrong that
    prediction is on a source the candidate never saw.
    """
    a = survival_artefact()
    if a is None:
        raise HTTPException(status_code=404,
                            detail="The survival candidate was not shipped with this build.")
    return {
        "model_id": "survival-gbr-2026.12",
        "target": "survival_percentage",
        "is_vibriosis_model": False,
        "scoring_enabled": False,
        "stages": a["stages"], "treatments": a["treatments"], "days": a["days"],
        "predictions": a["predictions"],
        "interval_pp": a["interval_pp"],
        "observed": a["observed"],
        "sources": a["sources"],
        "validation": a["validation"],
        "caveat": ("This forecasts a survival percentage, not vibriosis. On a study "
                   "contributing no training rows it does not separate from a mean "
                   "baseline. No operational decision should rest on a point prediction."),
    }


# --- ingestion ------------------------------------------------------------

@app.get(f"/api/{API_VERSION}/ingest/templates/{{kind}}")
def ingest_template(kind: str) -> dict[str, Any]:
    cols = {"observation": OBSERVATION_TEMPLATE,
            "susceptibility": SUSCEPTIBILITY_TEMPLATE}.get(kind)
    if cols is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown template")
    return {"kind": kind, "columns": cols, "csv_header": ",".join(cols)}


@app.post(f"/api/{API_VERSION}/ingest/upload", status_code=201)
async def ingest_upload(
    hatchery_id: str = Form(...),
    kind: str = Form(...),
    declared_provenance: Provenance = Form(...),
    file: UploadFile = File(...),
    p: auth.Principal = Depends(auth.current_principal),
    s: Session = Depends(db),
) -> dict[str, Any]:
    auth.assert_tenant(p, hatchery_id)
    content = await file.read()
    fn = {"observation": ingest_observations_csv,
          "susceptibility": ingest_susceptibility_csv}.get(kind)
    if fn is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown kind")
    try:
        result = fn(s, hatchery_id=hatchery_id, filename=file.filename or "upload.csv",
                    content=content, provenance=declared_provenance.value)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    record_event(s, actor=p.username, action="ingest", entity=kind,
                 entity_id=result.job_id, after={"accepted": result.accepted,
                                                 "rejected": result.rejected})
    s.commit()
    return result.as_dict()


@app.get(f"/api/{API_VERSION}/ingest/jobs/{{job_id}}")
def ingest_job(job_id: str, p: auth.Principal = Depends(auth.current_principal),
               s: Session = Depends(db)) -> dict[str, Any]:
    job = s.get(IngestJob, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown job")
    auth.assert_tenant(p, job.hatchery_id)
    return {"job_id": job.job_id, "kind": job.kind, "filename": job.filename,
            "file_sha256": job.file_sha256,
            "declared_provenance": job.declared_provenance,
            # One object, one vocabulary: the upload response and this one use the
            # same field names, so a caller does not have to translate between them.
            "accepted": job.rows_accepted, "rejected": job.rows_rejected,
            "rejections": job.rejections or []}


# --- quality, eligibility, decision, amr, audit ---------------------------

@app.get(f"/api/{API_VERSION}/quality/report")
def quality(hatchery_id: str, p: auth.Principal = Depends(auth.current_principal),
            s: Session = Depends(db)) -> dict[str, Any]:
    auth.assert_tenant(p, hatchery_id)
    return quality_report(s, hatchery_id)


class ScoreRequest(BaseModel):
    opportunity: DecisionOpportunity
    endpoint: Endpoint = Endpoint.EARLY


@app.post(f"/api/{API_VERSION}/decision/score")
def decision_score(
    req: ScoreRequest,
    p: auth.Principal = Depends(auth.current_principal),
    s: Session = Depends(db),
) -> dict[str, Any]:
    auth.assert_tenant(p, req.opportunity.hatchery_id)
    out = _decision.score(req.opportunity, req.endpoint)
    record_event(s, actor=p.username, action="abstain" if out.as_dict().get("outcome") == "abstained" else "score_request", entity="decision",
                 entity_id=req.opportunity.opportunity_id, after=out.as_dict())
    s.commit()
    return out.as_dict()


def _as_utc(dt: datetime | None) -> datetime | None:
    """Normalise a timestamp read from storage to UTC.

    Two problems are handled in one place. SQLite returns naive values, and
    comparing one with the request's aware decision instant raises; PostgreSQL
    returns aware values rendered in the *server session's* timezone, so the same
    instant leaves the API as a different string depending on where the server
    happens to be configured. Both are resolved here: naive values are read as
    UTC, aware values are converted to it, and every timestamp the API emits is
    therefore the same instant written the same way.
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _assemble_opportunity(
    s: Session, batch: Batch, batch_id: str, t: datetime
) -> tuple[DecisionOpportunity, dict[str, float | None]]:
    """Build a decision opportunity from what was available at or before `t`.

    One implementation serves both the eligibility and the decision endpoints, so
    the two cannot disagree about which features a decision-maker could have seen.
    """
    features: dict[str, float | None] = {}
    measured_at: datetime | None = None
    available_at: datetime | None = None
    for name in FEATURES:
        row = s.scalars(
            select(Observation)
            .where(Observation.batch_id == batch_id,
                   Observation.variable == name,
                   Observation.available_at <= t)
            .order_by(Observation.available_at.desc())
            .limit(1)).first()
        features[name] = None if row is None else row.value
        if row is not None:
            m, a = _as_utc(row.measured_at), _as_utc(row.available_at)
            measured_at = m if measured_at is None else max(measured_at, m)
            available_at = a if available_at is None else max(available_at, a)
    # Assertion L3 needs the availability timestamps of the observations behind
    # the window, not only the latest one per variable.
    window_start = t - timedelta(hours=HISTORY_WINDOW_HOURS)
    history = list(s.scalars(
        select(Observation.available_at)
        .where(Observation.batch_id == batch_id,
               Observation.variable.in_(FEATURES),
               Observation.available_at <= t,
               Observation.available_at >= window_start)))
    history_observed_at = sorted({_as_utc(h) for h in history if h is not None})

    # Outcome timing. Without these the record can never resolve a label, so a
    # stored-batch request would fail Gate B for a reason that is an artefact of
    # the assembly rather than of the data. Each comes from its own table and is
    # left None when genuinely absent.
    episode = s.scalars(
        select(ClinicalEpisode)
        .where(ClinicalEpisode.batch_id == batch_id)
        .order_by(ClinicalEpisode.first_sign_at.asc())
        .limit(1)).first()
    onset_at = _as_utc(episode.first_sign_at) if episode else None
    confirmed_at = _as_utc(episode.confirmed_at) if episode else None
    review_at = _as_utc(episode.review_at) if episode else None

    followup = s.scalars(
        select(FollowupWindow)
        .where(FollowupWindow.batch_id == batch_id)
        .order_by(FollowupWindow.window_end.desc())
        .limit(1)).first()
    followup_until = _as_utc(followup.window_end) if followup else None

    mdr_result: int | None = None
    result_available_at: datetime | None = None
    if episode is not None:
        rows = list(s.scalars(
            select(IsolateSusceptibility)
            .where(IsolateSusceptibility.episode_id == episode.episode_id)))
        if rows:
            # MDR by the manuscript's definition: non-susceptibility in at least
            # three antimicrobial classes. The taxonomy is whatever the rows
            # declare; the platform does not substitute one of its own.
            classes = {r.antimicrobial_class for r in rows
                       if (r.interpretation or "").upper() in {"R", "I"}}
            mdr_result = 1 if len(classes) >= MDR_CLASS_THRESHOLD else 0
            result_available_at = max(_as_utc(r.result_available_at) for r in rows)

    op = DecisionOpportunity(
        opportunity_id=f"{batch_id}@{t.isoformat()}",
        hatchery_id=batch.hatchery_id, batch_id=batch_id,
        decision_instant=t, features=features,
        feature_measured_at=measured_at or t,
        feature_available_at=available_at or t,
        history_observed_at=history_observed_at,
        onset_at=onset_at, confirmed_at=confirmed_at, review_at=review_at,
        followup_until=followup_until,
        mdr_result=mdr_result, result_available_at=result_available_at,
        provenance=Provenance(batch.provenance),
    )
    return op, features


class BatchEligibilityIn(BaseModel):
    endpoint: Endpoint = Endpoint.EARLY
    batch_id: str
    decision_instant: datetime
    horizon_hours: int = 48


@app.post(f"/api/{API_VERSION}/decision/score-batch")
def decision_score_batch(
    body: BatchEligibilityIn,
    p: auth.Principal = Depends(auth.current_principal),
    s: Session = Depends(db),
) -> dict[str, Any]:
    """Ask for a score for a stored batch at an instant.

    The request is genuine; so is the refusal. Gate A is shut because no model
    version is registered, so this returns an abstention with the gate that shut
    it and the condition that would reopen it — not a probability, and not an
    error.
    """
    batch = s.get(Batch, body.batch_id)
    if batch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown batch")
    auth.assert_tenant(p, batch.hatchery_id)
    op, _features = _assemble_opportunity(s, batch, body.batch_id, body.decision_instant)
    out = _decision.score(op, body.endpoint)
    payload = out.as_dict()
    record_event(s, actor=p.username,
                 action="abstain" if payload.get("outcome") == "abstained" else "score_request",
                 entity="decision", entity_id=op.opportunity_id, after=payload)
    s.commit()
    return payload


@app.post(f"/api/{API_VERSION}/eligibility/evaluate")
def eligibility_evaluate(
    opportunity: DecisionOpportunity,
    endpoint: Endpoint = Endpoint.EARLY,
    p: auth.Principal = Depends(auth.current_principal),
) -> dict[str, Any]:
    auth.assert_tenant(p, opportunity.hatchery_id)
    r = _eligibility.evaluate(opportunity, endpoint)
    return r.model_dump(mode="json")


@app.post(f"/api/{API_VERSION}/eligibility/evaluate-batch")
def eligibility_evaluate_batch(
    body: BatchEligibilityIn,
    p: auth.Principal = Depends(auth.current_principal),
    s: Session = Depends(db),
) -> dict[str, Any]:
    """Assemble a decision opportunity from stored observations, then evaluate it.

    The features are the most recent value of each required variable that was
    *available* at or before the decision instant. A variable whose only values
    became available afterwards is absent here, which is the point: that is what
    the decision-maker could have known.
    """
    batch = s.get(Batch, body.batch_id)
    if batch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown batch")
    auth.assert_tenant(p, batch.hatchery_id)

    t = body.decision_instant
    op, features = _assemble_opportunity(s, batch, body.batch_id, t)

    engine = EligibilityEngine(feature_names=FEATURES, horizon_hours=body.horizon_hours)
    explained = engine.explain(op, body.endpoint)
    result = explained["result"]
    record_event(s, actor=p.username, action="evaluate_eligibility", entity="decision_opportunity",
                 entity_id=op.opportunity_id,
                 after={"endpoint": body.endpoint.value, "eligible": result.eligible,
                        "verdict": result.verdict.value})
    s.commit()
    return {
        **result.model_dump(mode="json"),
        "checks": explained["checks"],
        "features_used": features,
        "decision_instant": t.isoformat(),
    }


class PartitionCheckIn(BaseModel):
    """A proposed site-and-time split, to be checked for batch-level leakage."""
    cut: datetime
    held_out_sites: list[str] = []
    gap_days: int = 7
    windows: list[dict[str, Any]]      # {batch_id, hatchery_id, decision_instant}


@app.post(f"/api/{API_VERSION}/eligibility/check-partition")
def eligibility_check_partition(
    body: PartitionCheckIn,
    p: auth.Principal = Depends(auth.current_principal),
    s: Session = Depends(db),
) -> dict[str, Any]:
    """Assertion L11 - refuse a split in which any batch spans two partitions.

    A site-and-time split assigns each decision window independently, so a batch
    whose production cycle crosses the cut contributes windows to the training
    partition and to the evaluation partition at the same time. Those windows
    share the batch's history, its tank and its operators, so information crosses
    the cut through the batch even though every individual window satisfies the
    temporal contract. The gap band narrows this and does not close it: a batch
    longer than gap_days still spans the band.

    The response reports the offending batches and the partition each batch would
    receive if it were anchored whole on its earliest window. It does not silently
    re-partition: which records train a model is a declared choice, not a default.
    """
    try:
        ops = [
            SimpleNamespace(
                batch_id=str(w["batch_id"]),
                hatchery_id=str(w["hatchery_id"]),
                decision_instant=_as_utc(
                    w["decision_instant"] if isinstance(w["decision_instant"], datetime)
                    else datetime.fromisoformat(str(w["decision_instant"]))
                ),
            )
            for w in body.windows
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"malformed window: {exc}") from exc
    for op in ops:
        auth.assert_tenant(p, op.hatchery_id)

    cfg = SplitConfig(cut=_as_utc(body.cut), gap_days=body.gap_days,
                      held_out_sites=frozenset(body.held_out_sites))
    violations = batch_split_violations(ops, cfg)
    anchored = anchor_split_by_batch(ops, cfg)
    clean = not violations

    record_event(s, actor=p.username, action="check_partition", entity="split",
                 entity_id=cfg.cut.isoformat(),
                 after={"windows": len(ops), "batches": len(anchored),
                        "violating_batches": sorted(violations), "clean": clean})
    s.commit()
    return {
        "assertion": "L11",
        "clean": clean,
        "windows": len(ops),
        "batches": len(anchored),
        "violations": [
            {"batch_id": b, "splits": sorted(sp.value for sp in splits)}
            for b, splits in sorted(violations.items())
            for sp in [splits]
        ],
        "remedy": None if clean else (
            "anchor each batch whole on its earliest decision window; the "
            "anchored assignment is given below and must be adopted explicitly"
        ),
        "anchored_assignment": {b: sp.value for b, sp in sorted(anchored.items())},
    }


class EpisodeIn(BaseModel):
    """A clinical episode. The three timestamps are separate on purpose.

    Onset is the first recorded clinical sign, confirmation the laboratory
    result, review the clinician's adjudication. Collapsing them into one date
    is what makes a retrospective description look like a prediction.
    """
    episode_id: str
    batch_id: str
    first_sign_at: datetime
    confirmed_at: datetime | None = None
    review_at: datetime | None = None
    # Named for what they are: a laboratory identification and the method that
    # produced it. The API deliberately exposes no field called "diagnosis",
    # because the platform does not diagnose and its surface should not suggest
    # otherwise. A test asserts this of the OpenAPI document.
    identified_organism: str | None = None
    identification_method: str | None = None
    adjudicator_blinded: bool = False
    provenance: Provenance = Provenance.REAL


@app.post(f"/api/{API_VERSION}/episodes", status_code=201)
def create_episode(
    body: EpisodeIn,
    p: auth.Principal = Depends(auth.require_roles(
        auth.Role.ADMINISTRATOR, auth.Role.DATA_STEWARD, auth.Role.LABORATORY)),
    s: Session = Depends(db),
) -> dict[str, Any]:
    batch = s.get(Batch, body.batch_id)
    if batch is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown batch")
    auth.assert_tenant(p, batch.hatchery_id)
    if s.get(ClinicalEpisode, body.episode_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "episode already exists")
    # The orderings the eligibility contract depends on are refused at the door
    # rather than later, as an ineligible verdict on every downstream record.
    if body.confirmed_at is not None and body.confirmed_at < body.first_sign_at:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "confirmed_at precedes first_sign_at")
    if body.review_at is not None and body.confirmed_at is not None \
            and body.review_at < body.confirmed_at:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "review_at precedes confirmed_at")
    s.add(ClinicalEpisode(
        episode_id=body.episode_id, batch_id=body.batch_id,
        first_sign_at=body.first_sign_at, confirmed_at=body.confirmed_at,
        review_at=body.review_at, diagnosis=body.identified_organism,
        diagnostic_method=body.identification_method,
        adjudicator_blinded=body.adjudicator_blinded,
        provenance=body.provenance.value))
    record_event(s, actor=p.username, action="create", entity="clinical_episode",
                 entity_id=body.episode_id, after=body.model_dump(mode="json"))
    s.commit()
    return {"episode_id": body.episode_id}


class FollowupIn(BaseModel):
    """A period over which a batch was actually watched.

    A control is a batch that was followed and stayed well, not a batch with no
    episode recorded. Without this record, absence of an episode is absence of
    evidence, and assertion L6 refuses to call it a control.
    """
    batch_id: str
    window_start: datetime
    window_end: datetime
    signs_observed: bool = False
    provenance: Provenance = Provenance.REAL


@app.post(f"/api/{API_VERSION}/followup-windows", status_code=201)
def create_followup(
    body: FollowupIn,
    p: auth.Principal = Depends(auth.require_roles(
        auth.Role.ADMINISTRATOR, auth.Role.DATA_STEWARD, auth.Role.LABORATORY)),
    s: Session = Depends(db),
) -> dict[str, Any]:
    batch = s.get(Batch, body.batch_id)
    if batch is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown batch")
    auth.assert_tenant(p, batch.hatchery_id)
    if body.window_end <= body.window_start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "window_end does not follow window_start")
    s.merge(FollowupWindow(
        batch_id=body.batch_id, window_start=body.window_start,
        window_end=body.window_end, signs_observed=body.signs_observed,
        provenance=body.provenance.value))
    record_event(s, actor=p.username, action="create", entity="followup_window",
                 entity_id=f"{body.batch_id}@{body.window_start.isoformat()}",
                 after=body.model_dump(mode="json"))
    s.commit()
    return {"batch_id": body.batch_id, "window_end": body.window_end.isoformat()}


@app.get(f"/api/{API_VERSION}/amr/mdr-summary")
def amr_mdr_summary(
    p: auth.Principal = Depends(auth.require_roles(
        auth.Role.RESEARCHER, auth.Role.LABORATORY, auth.Role.DATA_STEWARD,
        auth.Role.ADMINISTRATOR)),
    s: Session = Depends(db),
) -> dict[str, Any]:
    return mdr_summary(s)


@app.get(f"/api/{API_VERSION}/audit/events")
def audit_events(
    entity: str | None = None, actor: str | None = None, limit: int = 100,
    p: auth.Principal = Depends(auth.require_roles(auth.Role.ADMINISTRATOR,
                                                  auth.Role.DATA_STEWARD)),
    s: Session = Depends(db),
) -> list[dict[str, Any]]:
    """The audit trail, with the recorded state included.

    `before` and `after` are returned, not only the action name: an abstention
    whose gate and reason are not readable is a record that an event happened,
    which is not the same as a record of what happened.
    """
    rows = list_events(s, entity=entity, limit=limit)
    if actor:
        rows = [e for e in rows if e.actor == actor]
    return [{"event_id": e.event_id, "actor": e.actor, "action": e.action,
             "entity": e.entity, "entity_id": e.entity_id,
             "before": e.before, "after": e.after,
             "occurred_at": _as_utc(e.occurred_at).isoformat()}
            for e in rows]
