"""SQLAlchemy tables mirroring packages/schema/ddl.sql.

Relationships are declared alongside the foreign keys deliberately. SQLAlchemy's
unit of work orders inserts by mapper-level dependencies, which come from
relationships rather than from bare ForeignKey columns; without them a child row
can be inserted before its parent in the same flush and the foreign key fails.
tests/test_db_constraints.py covers that ordering.

The constraints that carry the protocol are declared here as well as in the DDL,
so they hold on SQLite in tests and on PostgreSQL in deployment. tests/test_db_constraints.py
proves the database rejects violations rather than the application catching them.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, JSON,
    String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

_PROVENANCE = ("real", "synthetic", "imported_published")


def _prov_col() -> Mapped[str]:
    return mapped_column(
        String(24), nullable=False,
        # row-level, never dataset-level (design principle P4)
    )


class Hatchery(Base):
    __tablename__ = "hatchery"
    hatchery_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    region: Mapped[str | None] = mapped_column(String(128))
    provenance: Mapped[str] = _prov_col()
    __table_args__ = (
        CheckConstraint(f"provenance IN {_PROVENANCE}", name="hatchery_provenance"),
    )


class Batch(Base):
    __tablename__ = "batch"
    batch_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hatchery_id: Mapped[str] = mapped_column(ForeignKey("hatchery.hatchery_id"), nullable=False)
    tank_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stock_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stock_source: Mapped[str | None] = mapped_column(String(128))
    pl_source_spf: Mapped[bool | None] = mapped_column(Boolean)
    harvest_survival_pct: Mapped[float | None] = mapped_column(Float)
    provenance: Mapped[str] = _prov_col()
    hatchery: Mapped["Hatchery"] = relationship()
    __table_args__ = (
        UniqueConstraint("hatchery_id", "tank_id", "stock_date", name="batch_identity"),
        CheckConstraint(
            "harvest_survival_pct IS NULL OR (harvest_survival_pct >= 0 AND harvest_survival_pct <= 100)",
            name="batch_survival_range"),
        CheckConstraint(f"provenance IN {_PROVENANCE}", name="batch_provenance"),
        Index("ix_batch_hatchery", "hatchery_id"),
    )


class Observation(Base):
    """The two timestamps. Collapsing them makes assertion L1 unverifiable."""
    __tablename__ = "observation"
    observation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("batch.batch_id"), nullable=False)
    variable: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(String(32))
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    below_detection: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    method: Mapped[str | None] = mapped_column(String(64))
    source_file: Mapped[str | None] = mapped_column(Text)
    provenance: Mapped[str] = _prov_col()
    batch: Mapped["Batch"] = relationship()
    __table_args__ = (
        CheckConstraint("measured_at <= available_at", name="obs_timestamps_ordered"),
        CheckConstraint("value IS NOT NULL OR below_detection", name="obs_null_value_explained"),
        CheckConstraint(f"provenance IN {_PROVENANCE}", name="obs_provenance"),
        # The hot read is "the latest value of this variable for this batch that was
        # available by instant t", which this index serves in full: equality on the
        # first two columns, a range on the third, and the ordering already in place.
        Index("ix_observation_batch_variable_available",
              "batch_id", "variable", "available_at"),
        Index("ix_observation_available_at", "available_at"),
    )


class ClinicalEpisode(Base):
    __tablename__ = "clinical_episode"
    episode_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("batch.batch_id"), nullable=False)
    first_sign_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    diagnosis: Mapped[str | None] = mapped_column(String(128))
    diagnostic_method: Mapped[str | None] = mapped_column(String(128))
    adjudicator_blinded: Mapped[bool] = mapped_column(Boolean, nullable=False)
    provenance: Mapped[str] = _prov_col()
    batch: Mapped["Batch"] = relationship()
    __table_args__ = (
        CheckConstraint("confirmed_at IS NULL OR confirmed_at >= first_sign_at",
                        name="ep_confirm_after_onset"),
        CheckConstraint("review_at IS NULL OR confirmed_at IS NULL OR review_at >= confirmed_at",
                        name="ep_review_after_confirm"),
        CheckConstraint(f"provenance IN {_PROVENANCE}", name="ep_provenance"),
    )


class AntimicrobialClassMap(Base):
    __tablename__ = "antimicrobial_class_map"
    agent: Mapped[str] = mapped_column(String(64), primary_key=True)
    mapping_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    antimicrobial_class: Mapped[str] = mapped_column(String(64), nullable=False)


class IsolateSusceptibility(Base):
    """One row per isolate-agent pair. Counts make MDR unassignable (audit 11)."""
    __tablename__ = "isolate_susceptibility"
    isolate_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    agent: Mapped[str] = mapped_column(String(64), primary_key=True)
    episode_id: Mapped[str | None] = mapped_column(ForeignKey("clinical_episode.episode_id"))
    antimicrobial_class: Mapped[str] = mapped_column(String(64), nullable=False)
    interpretation: Mapped[str] = mapped_column(String(1), nullable=False)
    mic_value: Mapped[float | None] = mapped_column(Float)
    zone_mm: Mapped[float | None] = mapped_column(Float)
    method: Mapped[str | None] = mapped_column(String(64))
    breakpoint_standard: Mapped[str] = mapped_column(String(64), nullable=False)
    breakpoint_version: Mapped[str] = mapped_column(String(32), nullable=False)
    qc_strain_pass: Mapped[bool | None] = mapped_column(Boolean)
    result_available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    provenance: Mapped[str] = _prov_col()
    episode: Mapped["ClinicalEpisode | None"] = relationship()
    __table_args__ = (
        CheckConstraint("interpretation IN ('R','I','S')", name="iso_interpretation"),
        CheckConstraint("mic_value IS NOT NULL OR zone_mm IS NOT NULL",
                        name="iso_raw_measurement"),
        CheckConstraint(f"provenance IN {_PROVENANCE}", name="iso_provenance"),
    )


class FollowupWindow(Base):
    __tablename__ = "followup_window"
    batch_id: Mapped[str] = mapped_column(ForeignKey("batch.batch_id"), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    signs_observed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    provenance: Mapped[str] = _prov_col()
    batch: Mapped["Batch"] = relationship()
    __table_args__ = (
        CheckConstraint("window_end >= window_start", name="fu_ordered"),
    )


class DecisionOpportunityRow(Base):
    __tablename__ = "decision_opportunity"
    opportunity_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hatchery_id: Mapped[str] = mapped_column(ForeignKey("hatchery.hatchery_id"), nullable=False)
    batch_id: Mapped[str] = mapped_column(ForeignKey("batch.batch_id"), nullable=False)
    decision_instant: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    horizon_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=48)
    provenance: Mapped[str] = _prov_col()
    hatchery: Mapped["Hatchery"] = relationship()
    batch: Mapped["Batch"] = relationship()
    __table_args__ = (
        UniqueConstraint("batch_id", "decision_instant", "horizon_hours",
                         name="opportunity_identity"),
    )


class EligibilityResultRow(Base):
    """Materialised, versioned by evaluation_id: a verdict that moves is not an audit trail."""
    __tablename__ = "eligibility_result"
    opportunity_id: Mapped[str] = mapped_column(
        ForeignKey("decision_opportunity.opportunity_id"), primary_key=True)
    endpoint: Mapped[str] = mapped_column(String(16), primary_key=True)
    evaluation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    eligible: Mapped[bool] = mapped_column(Boolean, nullable=False)
    verdict: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[float | None] = mapped_column(Float)
    label_known_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    split: Mapped[str | None] = mapped_column(String(16))
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ExperimentRun(Base):
    __tablename__ = "experiment_run"
    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    config_id: Mapped[str] = mapped_column(String(64), nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    input_hashes: Mapped[dict] = mapped_column(JSON, nullable=False)
    environment: Mapped[dict] = mapped_column(JSON, nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(64))
    metrics: Mapped[dict | None] = mapped_column(JSON)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditEvent(Base):
    """Append-only. The service layer offers no update or delete path."""
    __tablename__ = "audit_event"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    entity: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(64))
    before: Mapped[dict | None] = mapped_column(JSON)
    after: Mapped[dict | None] = mapped_column(JSON)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (
        Index("ix_audit_entity_event", "entity", "event_id"),
        Index("ix_audit_actor_event", "actor", "event_id"),
        Index("ix_audit_occurred_at", "occurred_at"),
    )


class IngestJob(Base):
    __tablename__ = "ingest_job"
    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hatchery_id: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    declared_provenance: Mapped[str] = _prov_col()
    rows_accepted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_rejected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejections: Mapped[list | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
