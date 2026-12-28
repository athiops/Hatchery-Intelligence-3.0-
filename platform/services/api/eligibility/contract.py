"""The temporal eligibility contract.

Extracted from Version 1 notebook 03 (`prepare`), unchanged in semantics, and
re-expressed over records rather than a pandas DataFrame so it can run against
database rows.

Dependency boundary, stated precisely. This module depends on the standard library
and on `packages.schema`, which uses Pydantic; it is NOT standard-library-only. What
it does avoid, and what tests/test_import_graph.py enforces, is any scientific stack
(numpy, pandas, scipy) and anything from the model engine. That is what lets it run
against database rows and be released independently (audit 16.6).

The contract, in one line (audit 14.2):

    measured <= available <= t < onset <= t + H  ·  confirmed <= review < result ready

Verified against Version 1 by tests/test_migration_seed217.py, which requires
identical eligible-row counts at seed 217.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from typing import Iterable, Optional, Sequence

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from packages.schema import (  # noqa: E402
    DecisionOpportunity, EligibilityResult, Endpoint, Split, Verdict,
    HORIZON_HOURS_PRIMARY,
)


@dataclass(frozen=True)
class SplitConfig:
    """Site-and-time split with a gap band (audit 14.3)."""
    cut: datetime
    held_out_sites: frozenset[str]
    gap_days: int = 7

    def assign(self, op: DecisionOpportunity) -> Split:
        later = op.decision_instant >= self.cut
        reserved = op.hatchery_id in self.held_out_sites
        if later and reserved:
            return Split.HELD_SITE
        if later and not reserved:
            return Split.LATER
        if not reserved and op.decision_instant < self.cut - timedelta(days=self.gap_days):
            return Split.TRAIN
        return Split.GAP


def batch_split_violations(
    opportunities: Iterable[DecisionOpportunity], cfg: SplitConfig
) -> dict[str, set[Split]]:
    """Assertion L11 - no batch may contribute to more than one partition.

    A site-and-time split assigns each *opportunity* independently, so a batch
    whose production cycle straddles the cut contributes windows to TRAIN and to
    LATER at once. Windows from one batch share the batch's history, its tank and
    its operators, so a model can carry information across the cut through the
    batch itself even though every individual window respects the temporal
    contract. The gap band narrows this but does not close it: a batch longer
    than ``gap_days`` still spans the band.

    Returns the batches that land in more than one partition, empty when the
    split is clean.
    """
    seen: dict[str, set[Split]] = {}
    for op in opportunities:
        seen.setdefault(op.batch_id, set()).add(cfg.assign(op))
    return {b: sp for b, sp in seen.items() if len(sp) > 1}


def anchor_split_by_batch(
    opportunities: Iterable[DecisionOpportunity], cfg: SplitConfig
) -> dict[str, Split]:
    """Assign a whole batch to one partition, by its earliest decision instant.

    This is the remedy for an L11 violation: every window of a batch inherits the
    batch's assignment, so no batch spans the cut. It is deliberately a separate
    function rather than a mode of SplitConfig, because switching to it changes
    which records train a model and must be a declared choice, not a default.
    """
    first: dict[str, DecisionOpportunity] = {}
    for op in opportunities:
        cur = first.get(op.batch_id)
        if cur is None or op.decision_instant < cur.decision_instant:
            first[op.batch_id] = op
    return {b: cfg.assign(op) for b, op in first.items()}


class EligibilityEngine:
    def __init__(
        self,
        feature_names: Sequence[str],
        horizon_hours: int = HORIZON_HOURS_PRIMARY,
        split_config: Optional[SplitConfig] = None,
        history_window_hours: Optional[float] = None,
        max_gap_hours: Optional[float] = None,
    ) -> None:
        self.feature_names = tuple(feature_names)
        self.horizon_hours = horizon_hours
        self.split_config = split_config
        # Assertion L3 is evaluated only when both are configured. A deployment
        # that does not declare a required window and a gap tolerance has not
        # stated what coverage means for it, and the engine will not invent one.
        self.history_window_hours = history_window_hours
        self.max_gap_hours = max_gap_hours

    # --- the three primitives the contract is built from -----------------

    def _features_present(self, op: DecisionOpportunity) -> bool:
        for name in self.feature_names:
            v = op.features.get(name)
            if v is None or not isfinite(float(v)):
                return False
        return True

    def _history_valid(self, op: DecisionOpportunity) -> bool:
        """measured <= available <= t."""
        return (
            op.feature_measured_at <= op.feature_available_at
            and op.feature_available_at <= op.decision_instant
        )

    def history_coverage(self, op: DecisionOpportunity) -> Optional[bool]:
        """Assertion L3: is the history window covered, with no gap beyond tolerance?

        Returns None when the assertion is not evaluable: either the deployment
        declared no window and tolerance, or the record carries no observation
        timestamps. None means *unverified*, and callers must not read it as a
        pass. `_history_valid` checks the aggregate ordering of one measured and
        one available timestamp; it says nothing about whether the window behind
        the decision actually contains data, which is what silent interpolation
        across a sensor outage would hide.
        """
        if self.history_window_hours is None or self.max_gap_hours is None:
            return None
        stamps = sorted(t for t in op.history_observed_at
                        if t <= op.decision_instant)
        if not stamps:
            return None
        start = op.decision_instant - timedelta(hours=self.history_window_hours)
        tol = timedelta(hours=self.max_gap_hours)
        # The first observation must fall within tolerance of the window start,
        # or the window opens on an outage.
        if stamps[0] - start > tol:
            return False
        for earlier, later in zip(stamps, stamps[1:]):
            if later - earlier > tol:
                return False
        # And the window must stay covered up to the decision itself.
        return op.decision_instant - stamps[-1] <= tol

    def _prospective(self, op: DecisionOpportunity) -> bool:
        """Onset is absent, or strictly after the decision instant."""
        return op.onset_at is None or op.onset_at > op.decision_instant

    # --- endpoints --------------------------------------------------------

    def evaluate_early(self, op: DecisionOpportunity) -> EligibilityResult:
        horizon_end = op.decision_instant + timedelta(hours=self.horizon_hours)

        if not self._features_present(op):
            return self._ineligible(op, Endpoint.EARLY, Verdict.FEATURE_MISSING)
        if not self._history_valid(op):
            return self._ineligible(
                op, Endpoint.EARLY, Verdict.FEATURE_UNAVAILABLE_AT_DECISION
            )
        if self.history_coverage(op) is False:
            return self._ineligible(op, Endpoint.EARLY, Verdict.HISTORY_WINDOW_GAP)
        if not self._prospective(op):
            return self._ineligible(op, Endpoint.EARLY, Verdict.NOT_PROSPECTIVE)

        confirmed = op.onset_at is not None and (
            op.confirmed_at is not None and op.confirmed_at >= op.onset_at
        )
        in_window = op.onset_at is not None and op.onset_at <= horizon_end
        is_case = confirmed and in_window
        is_control = (
            op.followup_until is not None
            and op.followup_until >= horizon_end
            and op.onset_at is None
            and op.confirmed_at is None
        )

        if is_case:
            label, known = 1.0, op.confirmed_at
        elif is_control:
            label, known = 0.0, op.followup_until
        else:
            return self._ineligible(op, Endpoint.EARLY, Verdict.NO_LABEL)

        if not self._label_knowable_in_train(op, known):
            return self._ineligible(
                op, Endpoint.EARLY, Verdict.LABEL_NOT_KNOWABLE_IN_TRAIN
            )

        return EligibilityResult(
            opportunity_id=op.opportunity_id, endpoint=Endpoint.EARLY,
            eligible=True, verdict=Verdict.ELIGIBLE, label=label,
            label_known_at=known, split=self._split(op),
            horizon_hours=self.horizon_hours,
        )

    def evaluate_mdr(self, op: DecisionOpportunity) -> EligibilityResult:
        if not self._features_present(op):
            return self._ineligible(op, Endpoint.MDR, Verdict.FEATURE_MISSING)
        if not self._history_valid(op):
            return self._ineligible(
                op, Endpoint.MDR, Verdict.FEATURE_UNAVAILABLE_AT_DECISION
            )
        if self.history_coverage(op) is False:
            return self._ineligible(op, Endpoint.MDR, Verdict.HISTORY_WINDOW_GAP)
        if not self._prospective(op):
            return self._ineligible(op, Endpoint.MDR, Verdict.NOT_PROSPECTIVE)

        if op.onset_at is None or op.confirmed_at is None or op.confirmed_at < op.onset_at:
            return self._ineligible(op, Endpoint.MDR, Verdict.CONFIRMATION_BEFORE_ONSET)
        if op.review_at is None or op.review_at < op.confirmed_at:
            return self._ineligible(op, Endpoint.MDR, Verdict.REVIEW_BEFORE_CONFIRMATION)
        # the resistance result must not have been available at review time
        if op.result_available_at is not None and op.result_available_at <= op.review_at:
            return self._ineligible(op, Endpoint.MDR, Verdict.RESULT_NOT_AFTER_REVIEW)
        if op.result_available_at is None or op.mdr_result not in (0, 1):
            return self._ineligible(op, Endpoint.MDR, Verdict.NO_LABEL)

        if not self._label_knowable_in_train(op, op.result_available_at):
            return self._ineligible(
                op, Endpoint.MDR, Verdict.LABEL_NOT_KNOWABLE_IN_TRAIN
            )

        return EligibilityResult(
            opportunity_id=op.opportunity_id, endpoint=Endpoint.MDR,
            eligible=True, verdict=Verdict.ELIGIBLE, label=float(op.mdr_result),
            label_known_at=op.result_available_at, split=self._split(op),
            horizon_hours=self.horizon_hours,
        )

    def explain(self, op: DecisionOpportunity, endpoint: Endpoint) -> dict[str, object]:
        """The verdict, plus the named structural conditions behind it.

        The conditions are read from this object's own primitives and from the
        verdict the engine returned, never re-derived, so an explanation cannot
        drift away from the decision it explains. The engine stops at the first
        failing condition, so a condition reported True was genuinely checked
        and passed; a condition after the failure is reported as None (not
        reached) rather than as a pass.
        """
        result = self.evaluate(op, endpoint)
        features = self._features_present(op)
        history = self._history_valid(op) if features else None
        prospective = self._prospective(op) if (features and history) else None
        label_resolvable: Optional[bool]
        if not (features and history and prospective):
            label_resolvable = None
        else:
            label_resolvable = result.eligible
        return {
            "result": result,
            "checks": {
                "features_present": features,
                "history_valid": history,
                "prospective": prospective,
                "label_resolvable": label_resolvable,
            },
        }

    def evaluate(self, op: DecisionOpportunity, endpoint: Endpoint) -> EligibilityResult:
        return (
            self.evaluate_early(op) if endpoint is Endpoint.EARLY else self.evaluate_mdr(op)
        )

    # --- training admissibility ------------------------------------------

    def admissible_for_training(self, result: EligibilityResult) -> bool:
        """Is this result usable as a training row? (Manuscript assertion L12.)

        One contract, one implementation: the boundary test lives in
        ``_label_is_knowable_by_cut`` and is shared with ``evaluate``. An earlier
        version of this file had the two checks written out separately, one using
        a strict inequality and one not, so a label known at exactly the cut was
        admissible to one and refused by the other.
        """
        if not result.eligible or self.split_config is None:
            return False
        if result.split is not Split.TRAIN:
            return False
        return self._label_is_knowable_by_cut(result.label_known_at)

    # --- helpers ----------------------------------------------------------

    def _split(self, op: DecisionOpportunity) -> Optional[Split]:
        return self.split_config.assign(op) if self.split_config else None

    def _label_knowable_in_train(self, op: DecisionOpportunity,
                                 label_known_at: Optional[datetime]) -> bool:
        """A training record's label must have been knowable by the training cut.

        A record assigned to TRAIN whose label only resolved after the cut carries
        information from after the cut into the training set. The timing of the
        *decision* can be well before the cut while the label resolves long after
        it: an episode confirmed two weeks later, or a control whose follow-up
        ends later. The split is assigned on the decision instant, so without this
        check that record trains the model with a fact nobody had at the cut.

        Records outside TRAIN are unaffected: for them the cut is not the limit of
        what is knowable.
        """
        if self.split_config is None or label_known_at is None:
            return True
        if self._split(op) is not Split.TRAIN:
            return True
        return self._label_is_knowable_by_cut(label_known_at)

    def _label_is_knowable_by_cut(self, label_known_at: Optional[datetime]) -> bool:
        """The boundary itself, written once.

        Strict inequality: the cut is the instant at which training data ends, so
        a label that resolves *at* the cut resolved at the first moment outside
        the training period. Treating it as knowable would admit, by one instant,
        exactly the information the cut exists to exclude. The equality case has
        its own test rather than being left to the reader of the operator.
        """
        if label_known_at is None or self.split_config is None:
            return False
        return label_known_at < self.split_config.cut

    def _ineligible(
        self, op: DecisionOpportunity, endpoint: Endpoint, verdict: Verdict
    ) -> EligibilityResult:
        return EligibilityResult(
            opportunity_id=op.opportunity_id, endpoint=endpoint, eligible=False,
            verdict=verdict, label=None, label_known_at=None,
            split=self._split(op), horizon_hours=self.horizon_hours,
        )


def evaluate_cohort(
    engine: EligibilityEngine,
    opportunities: Iterable[DecisionOpportunity],
    endpoint: Endpoint,
) -> list[EligibilityResult]:
    """Duplicate (batch, instant) pairs are rejected, never merged (assertion L8)."""
    seen: set[tuple[str, datetime]] = set()
    out: list[EligibilityResult] = []
    for op in opportunities:
        key = (op.batch_id, op.decision_instant)
        if key in seen:
            raise ValueError(
                f"duplicate decision opportunity for batch {op.batch_id} "
                f"at {op.decision_instant.isoformat()}"
            )
        seen.add(key)
        out.append(engine.evaluate(op, endpoint))
    return out
