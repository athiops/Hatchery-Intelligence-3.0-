"""Pydantic models for Hatchery Intelligence v2.

Mirrors packages/schema/ddl.sql. Section 16.2 of the audit requires that a
column added in one place and not the other fails the build; tests/test_schema_parity.py
enforces that.

The constraints that matter are declared here AND in the DDL, deliberately:
  - observation carries two timestamps, measured_at <= available_at, both required
  - isolate_susceptibility carries result_available_at, required
  - every data-bearing row carries provenance
Without these the temporal eligibility contract cannot be evaluated at all.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

HORIZON_HOURS_PRIMARY = 48  # section 14.1; 24 and 72 are secondary


class Provenance(str, Enum):
    """Row-level, never dataset-level (design principle P4)."""
    REAL = "real"
    SYNTHETIC = "synthetic"
    IMPORTED_PUBLISHED = "imported_published"


class Interpretation(str, Enum):
    RESISTANT = "R"
    INTERMEDIATE = "I"
    SUSCEPTIBLE = "S"


class Endpoint(str, Enum):
    EARLY = "early"
    MDR = "mdr"


class Split(str, Enum):
    TRAIN = "train"
    GAP = "gap"
    LATER = "later"
    HELD_SITE = "held_site"


class Verdict(str, Enum):
    """Why a decision opportunity is or is not usable. Stored, never recomputed on read."""
    ELIGIBLE = "eligible"
    FEATURE_MISSING = "feature_missing"
    FEATURE_UNAVAILABLE_AT_DECISION = "feature_unavailable_at_decision_instant"
    NOT_PROSPECTIVE = "onset_at_or_before_decision_instant"
    NO_LABEL = "no_resolvable_label"
    CONFIRMATION_BEFORE_ONSET = "confirmation_precedes_onset"
    REVIEW_BEFORE_CONFIRMATION = "review_precedes_confirmation"
    RESULT_NOT_AFTER_REVIEW = "result_available_at_or_before_review"
    LABEL_NOT_KNOWABLE_IN_TRAIN = "label_known_after_training_cut"
    HISTORY_WINDOW_GAP = "history_window_not_covered"


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Hatchery(_Base):
    hatchery_id: str
    provenance: Provenance
    region: Optional[str] = None


class Batch(_Base):
    batch_id: str
    hatchery_id: str
    tank_id: str
    provenance: Provenance
    stock_date: Optional[datetime] = None
    stock_source: Optional[str] = None
    pl_source_spf: Optional[bool] = None
    harvest_survival_pct: Optional[float] = Field(default=None, ge=0, le=100)


class Observation(_Base):
    """The two timestamps are the whole protocol. See audit 16.2."""
    observation_id: str
    batch_id: str
    variable: str
    value: Optional[float] = None
    unit: Optional[str] = None
    measured_at: datetime
    available_at: datetime
    provenance: Provenance
    below_detection: bool = False
    method: Optional[str] = None
    source_file: Optional[str] = None

    @model_validator(mode="after")
    def _timestamps_ordered(self):
        if self.available_at < self.measured_at:
            raise ValueError("available_at must not precede measured_at")
        if self.value is None and not self.below_detection:
            raise ValueError("a null value must be explained by below_detection")
        return self


class ClinicalEpisode(_Base):
    episode_id: str
    batch_id: str
    first_sign_at: datetime
    confirmed_at: Optional[datetime] = None
    review_at: Optional[datetime] = None
    diagnosis: Optional[str] = None
    adjudicator_blinded: bool
    provenance: Provenance

    @model_validator(mode="after")
    def _ordering(self):
        if self.confirmed_at is not None and self.confirmed_at < self.first_sign_at:
            raise ValueError("confirmed_at must not precede first_sign_at")
        if self.review_at is not None and self.confirmed_at is not None:
            if self.review_at < self.confirmed_at:
                raise ValueError("review_at must not precede confirmed_at")
        return self


class IsolateSusceptibility(_Base):
    """One row per isolate-agent pair. Counts are not recoverable to class (audit 11)."""
    isolate_id: str
    episode_id: str
    agent: str
    antimicrobial_class: str
    interpretation: Interpretation
    mic_value: Optional[float] = None
    zone_mm: Optional[float] = None
    method: Optional[str] = None
    breakpoint_standard: str
    breakpoint_version: str
    qc_strain_pass: Optional[bool] = None
    result_available_at: datetime
    provenance: Provenance

    @model_validator(mode="after")
    def _raw_measurement_present(self):
        if self.mic_value is None and self.zone_mm is None:
            raise ValueError(
                "a raw measurement (mic_value or zone_mm) is required so the result "
                "can be re-interpreted when breakpoints are revised"
            )
        return self


class FollowupWindow(_Base):
    """Table 5 of audit 14.8: what distinguishes a control from an unobserved batch."""
    batch_id: str
    window_start: datetime
    window_end: datetime
    signs_observed: bool
    provenance: Provenance

    @model_validator(mode="after")
    def _ordered(self):
        if self.window_end < self.window_start:
            raise ValueError("window_end must not precede window_start")
        return self


class DecisionOpportunity(_Base):
    """A materialised row, generated on a fixed schedule (audit 14.2).

    Feature timestamps are carried per record rather than joined at read time so a
    stored verdict can be audited months later against the inputs that produced it.
    """
    opportunity_id: str
    hatchery_id: str
    batch_id: str
    decision_instant: datetime
    features: dict[str, Optional[float]]
    feature_measured_at: datetime
    feature_available_at: datetime
    # Availability timestamps of the observations backing this record, used by
    # assertion L3 to establish that the history window is actually covered.
    # Empty means "not supplied", which L3 treats as unverifiable, never as clean.
    history_observed_at: list[datetime] = Field(default_factory=list)
    onset_at: Optional[datetime] = None
    confirmed_at: Optional[datetime] = None
    review_at: Optional[datetime] = None
    followup_until: Optional[datetime] = None
    mdr_result: Optional[int] = None
    result_available_at: Optional[datetime] = None
    provenance: Provenance = Provenance.REAL

    def horizon_end(self, hours: int = HORIZON_HOURS_PRIMARY) -> datetime:
        return self.decision_instant + timedelta(hours=hours)


class EligibilityResult(_Base):
    opportunity_id: str
    endpoint: Endpoint
    eligible: bool
    verdict: Verdict
    label: Optional[float] = None
    label_known_at: Optional[datetime] = None
    split: Optional[Split] = None
    horizon_hours: int = HORIZON_HOURS_PRIMARY
