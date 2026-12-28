"""Decision service: gates A, B and C (audit 14.7, Module 9).

The service owns abstention. A model returns a raw probability and an uncertainty
estimate and never decides whether to show them, so every gate lives in one
auditable place.

In the current state gate A is closed: no model has been trained on real linked
episodes, so every request abstains. That is the correct output, not a gap.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Optional

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from packages.schema import DecisionOpportunity, Endpoint  # noqa: E402
from services.api.eligibility import EligibilityEngine  # noqa: E402


class ModelEngineUnavailable(RuntimeError):
    """Raised by a model client when the optional container is absent."""


@dataclass(frozen=True)
class GateAStatus:
    """System-level conditions. All must hold before any score is issued."""
    a1_model_on_real_linked_episodes: bool = False
    a2_internal_temporal_validation: bool = False
    a3_external_site_validation: bool = False
    a4_external_calibration_in_range: bool = False
    a5_leakage_assertions_pass: bool = False
    a6_beats_best_baseline: bool = False

    @property
    def open(self) -> bool:
        return all(asdict(self).values())

    def first_unmet(self) -> Optional[str]:
        for k, v in asdict(self).items():
            if not v:
                return k
        return None


@dataclass(frozen=True)
class Abstention:
    outcome: str = field(default="abstained", init=False)
    gate: str = "A"
    reason: str = "no_validated_model"
    detail: dict[str, Any] = field(default_factory=dict)
    resolves_if: str = ""
    model_version: Optional[str] = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "outcome": "abstained", "gate": self.gate, "reason": self.reason,
            "detail": self.detail, "resolves_if": self.resolves_if,
            "model_version": self.model_version,
        }


@dataclass(frozen=True)
class Score:
    probability: float
    model_version: str
    uncertainty: Optional[dict[str, Any]] = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "outcome": "scored", "probability": self.probability,
            "model_version": self.model_version, "uncertainty": self.uncertainty,
        }


class DecisionService:
    def __init__(
        self,
        eligibility: EligibilityEngine,
        gate_a: GateAStatus | None = None,
        model_client: Optional[Callable[[DecisionOpportunity, Endpoint], Score]] = None,
        population_suspended: bool = False,
        suspension_reason: str = "",
    ) -> None:
        self.eligibility = eligibility
        self.gate_a = gate_a or GateAStatus()
        self.model_client = model_client
        self.population_suspended = population_suspended
        self.suspension_reason = suspension_reason

    def score(self, op: DecisionOpportunity, endpoint: Endpoint) -> Abstention | Score:
        # Gate A — system level.
        if not self.gate_a.open:
            unmet = self.gate_a.first_unmet()
            return Abstention(
                gate="A", reason="no_validated_model",
                detail={"first_unmet_condition": unmet,
                        "conditions": asdict(self.gate_a)},
                resolves_if=(
                    "a model is trained on real linked episodes and passes internal "
                    "and external validation with all leakage assertions green"),
            )

        # Gate C — population level. Checked before B so a suspended system
        # does not emit per-record reasons that imply it would otherwise score.
        if self.population_suspended:
            return Abstention(
                gate="C", reason="scoring_suspended_for_population",
                detail={"cause": self.suspension_reason},
                resolves_if="the population monitor returns within its validated range",
            )

        # Gate B — per record. Eligibility is the first and strictest check.
        result = self.eligibility.evaluate(op, endpoint)
        if not result.eligible:
            return Abstention(
                gate="B", reason=result.verdict.value,
                detail=self._b_detail(op, result.verdict.value),
                resolves_if=self._b_resolution(result.verdict.value),
            )

        if self.model_client is None:
            return Abstention(
                gate="A", reason="model_engine_unreachable",
                detail={"note": "the optional model container is not running"},
                resolves_if="the model engine is available and a gated-in model is loaded",
            )
        try:
            return self.model_client(op, endpoint)
        except ModelEngineUnavailable as exc:
            # A 503 from the engine never surfaces as a system fault to a user.
            return Abstention(
                gate="A", reason="model_engine_unreachable",
                detail={"error": str(exc)[:200]},
                resolves_if="the model engine is available and a gated-in model is loaded",
            )

    # --- helpers ---------------------------------------------------------

    def _b_detail(self, op: DecisionOpportunity, verdict: str) -> dict[str, Any]:
        d: dict[str, Any] = {"decision_instant": op.decision_instant.isoformat()}
        if verdict == "feature_missing":
            d["missing"] = sorted(
                n for n in self.eligibility.feature_names if op.features.get(n) is None)
        if verdict == "feature_unavailable_at_decision_instant":
            d["feature_available_at"] = op.feature_available_at.isoformat()
        if verdict == "onset_at_or_before_decision_instant" and op.onset_at:
            d["onset_at"] = op.onset_at.isoformat()
        return d

    @staticmethod
    def _b_resolution(verdict: str) -> str:
        return {
            "feature_missing":
                "the missing measurement is recorded before the decision instant",
            "feature_unavailable_at_decision_instant":
                "the measurement is released before the decision instant it is used for",
            "onset_at_or_before_decision_instant":
                "nothing; signs were already present, so this is not a prediction",
            "no_resolvable_label":
                "follow-up is recorded past the horizon, or the episode is adjudicated",
            "confirmation_precedes_onset":
                "the episode's confirmation timestamp is corrected",
            "review_precedes_confirmation":
                "the review timestamp is corrected",
            "result_available_at_or_before_review":
                "nothing; the resistance result was already known at review",
        }.get(verdict, "the underlying data condition is corrected")
