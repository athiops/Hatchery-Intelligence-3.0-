"""Leakage assertions, numbered as in Table 2 of the manuscript.

Test names follow the manuscript's assertion numbers, not the audit's internal
numbering. Those two schemes diverged: a test named L3 checked batch separation
while manuscript L3 is history-window coverage, and a test named L10 checked
seed determinism while manuscript L10 is duplicate rejection. A reviewer reading
the suite against Table 2 would have concluded the wrong assertions were covered.

Prefixes other than L are tests that are not numbered assertions:
  M*  metamorphic properties (output invariance under a permutation)
  R*  reproducibility properties (determinism from a recorded seed)

docs/TRACEABILITY.md maps every manuscript assertion to its implementation and
its tests, including the assertions enforced by the engine without a test here.
"""

from __future__ import annotations

import sys, os
from dataclasses import replace
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from packages.schema import DecisionOpportunity, Endpoint, Split, Verdict
from services.api.eligibility import EligibilityEngine, SplitConfig, evaluate_cohort
from tests.fixtures.v1_simulation import simulate_v1, CUT, FEATURES, HELD_OUT_SITES


@pytest.fixture(scope="module")
def engine():
    return EligibilityEngine(
        feature_names=FEATURES, horizon_hours=24,
        split_config=SplitConfig(cut=CUT, held_out_sites=HELD_OUT_SITES, gap_days=7),
    )


@pytest.fixture(scope="module")
def cohort():
    return simulate_v1(217)


def _eligible(engine, cohort, endpoint, split):
    return [
        (op, r) for op, r in zip(cohort, evaluate_cohort(engine, cohort, endpoint))
        if r.eligible and r.split is split
    ]


def reference_scorer(op: DecisionOpportunity) -> float:
    """Reads the declared features and nothing else. Deliberately trivial."""
    return sum(float(op.features[name]) for name in FEATURES)


# --- L1 --------------------------------------------------------------------

@pytest.mark.parametrize("endpoint", [Endpoint.EARLY, Endpoint.MDR])
@pytest.mark.parametrize("split", [Split.LATER, Split.HELD_SITE])
def test_L1_every_required_feature_has_a_value_available_by_t(engine, cohort, endpoint, split):
    for op, _ in _eligible(engine, cohort, endpoint, split):
        assert op.feature_measured_at <= op.feature_available_at <= op.decision_instant


# --- L2 --------------------------------------------------------------------

@pytest.mark.parametrize("endpoint", [Endpoint.EARLY, Endpoint.MDR])
@pytest.mark.parametrize("split", [Split.LATER, Split.HELD_SITE])
def test_L12_training_labels_known_before_any_test_decision(engine, cohort, endpoint, split):
    results = list(zip(cohort, evaluate_cohort(engine, cohort, endpoint)))
    train_known = [r.label_known_at for _, r in results if engine.admissible_for_training(r)]
    test_instants = [op.decision_instant for op, r in results
                     if r.eligible and r.split is split]
    assert train_known and test_instants
    assert max(train_known) < min(test_instants)


# --- L11 (partition separation), both variants ---------------------------

@pytest.mark.parametrize("endpoint", [Endpoint.EARLY, Endpoint.MDR])
def test_L11_train_and_test_batches_disjoint(engine, cohort, endpoint):
    results = list(zip(cohort, evaluate_cohort(engine, cohort, endpoint)))
    train = {op.batch_id for op, r in results if engine.admissible_for_training(r)}
    for split in (Split.LATER, Split.HELD_SITE):
        test = {op.batch_id for op, r in results if r.eligible and r.split is split}
        assert train.isdisjoint(test)


@pytest.mark.parametrize("endpoint", [Endpoint.EARLY, Endpoint.MDR])
def test_L11_train_and_external_hatcheries_disjoint(engine, cohort, endpoint):
    results = list(zip(cohort, evaluate_cohort(engine, cohort, endpoint)))
    train = {op.hatchery_id for op, r in results if engine.admissible_for_training(r)}
    ext = {op.hatchery_id for op, r in results if r.eligible and r.split is Split.HELD_SITE}
    assert train.isdisjoint(ext)
    assert ext <= HELD_OUT_SITES


# --- L5 --------------------------------------------------------------------

@pytest.mark.parametrize("split", [Split.LATER, Split.HELD_SITE])
def test_L9_resistance_result_strictly_after_review(engine, cohort, split):
    rows = _eligible(engine, cohort, Endpoint.MDR, split)
    assert rows
    for op, _ in rows:
        assert op.review_at is not None and op.result_available_at is not None
        assert op.result_available_at > op.review_at


# --- L11 (partition separation), both variants ---------------------------

def test_M1_permuting_the_outcome_label_does_not_change_predictions(cohort):
    for op in cohort[:400]:
        if any(op.features[n] is None for n in FEATURES):
            continue
        before = reference_scorer(op)
        flipped = op.model_copy(update={
            "mdr_result": None if op.mdr_result is None else 1 - op.mdr_result
        })
        assert reference_scorer(flipped) == before


def test_M2_permuting_hatchery_identity_does_not_change_predictions(cohort):
    for op in cohort[:400]:
        if any(op.features[n] is None for n in FEATURES):
            continue
        before = reference_scorer(op)
        moved = op.model_copy(update={"hatchery_id": "S99"})
        assert reference_scorer(moved) == before


# --- L8 --------------------------------------------------------------------

def test_L10_duplicate_opportunities_are_rejected_not_merged(engine, cohort):
    dup = [cohort[0], cohort[0]]
    with pytest.raises(ValueError, match="duplicate decision opportunity"):
        evaluate_cohort(engine, dup, Endpoint.EARLY)


# --- L9 --------------------------------------------------------------------

@pytest.mark.parametrize("missing", list(FEATURES))
@pytest.mark.parametrize("endpoint", [Endpoint.EARLY, Endpoint.MDR])
def test_L1_blanking_a_feature_makes_the_record_ineligible(engine, cohort, missing, endpoint):
    base = next(
        op for op, r in zip(cohort, evaluate_cohort(engine, cohort, endpoint)) if r.eligible
    )
    blanked = base.model_copy(update={"features": {**base.features, missing: None}})
    out = engine.evaluate(blanked, endpoint)
    assert not out.eligible
    assert out.verdict is Verdict.FEATURE_MISSING
    assert out.label is None  # never imputed


# --- L10 -------------------------------------------------------------------

def test_R1_pipeline_is_deterministic_from_the_recorded_seed(engine):
    a, b = simulate_v1(217), simulate_v1(217)
    assert [o.model_dump() for o in a] == [o.model_dump() for o in b]
    for endpoint in (Endpoint.EARLY, Endpoint.MDR):
        ra = [r.model_dump() for r in evaluate_cohort(engine, a, endpoint)]
        rb = [r.model_dump() for r in evaluate_cohort(engine, b, endpoint)]
        assert ra == rb


def test_R2_a_different_seed_produces_a_different_cohort():
    """Guards against a stub generator that ignores its seed."""
    assert [o.model_dump() for o in simulate_v1(217)] != [o.model_dump() for o in simulate_v1(218)]


# --- metamorphic battery (Version 1 notebook 03 cell 20, extended) ---------

def test_moving_availability_after_the_decision_instant_disqualifies(engine, cohort):
    base = next(op for op, r in zip(cohort, evaluate_cohort(engine, cohort, Endpoint.EARLY))
                if r.eligible)
    late = base.model_copy(update={
        "feature_available_at": base.decision_instant + timedelta(hours=1)
    })
    out = engine.evaluate_early(late)
    assert not out.eligible
    assert out.verdict is Verdict.FEATURE_UNAVAILABLE_AT_DECISION


def test_onset_at_the_decision_instant_disqualifies(engine, cohort):
    base = next(op for op, r in zip(cohort, evaluate_cohort(engine, cohort, Endpoint.EARLY))
                if r.eligible)
    now = base.model_copy(update={"onset_at": base.decision_instant})
    out = engine.evaluate_early(now)
    assert not out.eligible
    assert out.verdict is Verdict.NOT_PROSPECTIVE


def test_result_arriving_at_review_disqualifies_the_mdr_record(engine, cohort):
    base = next(op for op, r in zip(cohort, evaluate_cohort(engine, cohort, Endpoint.MDR))
                if r.eligible)
    same = base.model_copy(update={"result_available_at": base.review_at})
    out = engine.evaluate_mdr(same)
    assert not out.eligible
    assert out.verdict is Verdict.RESULT_NOT_AFTER_REVIEW


def test_a_control_needs_followup_past_the_horizon(engine, cohort):
    base = next(op for op, r in zip(cohort, evaluate_cohort(engine, cohort, Endpoint.EARLY))
                if r.eligible and r.label == 0.0)
    short = base.model_copy(update={
        "followup_until": base.decision_instant + timedelta(hours=23)
    })
    out = engine.evaluate_early(short)
    assert not out.eligible
    assert out.verdict is Verdict.NO_LABEL


# --- L11 -------------------------------------------------------------------
# A site-and-time split assigns opportunities one at a time, so a batch whose
# cycle straddles the cut contributes records to two partitions at once.

def _op(batch, day, hatchery="H1"):
    """Build a well-formed opportunity from the real cohort's first record."""
    template = simulate_v1(217)[0]
    t = datetime(2026, 1, day, tzinfo=timezone.utc)
    return replace(
        template, batch_id=batch, hatchery_id=hatchery, decision_instant=t,
        feature_measured_at=t - timedelta(hours=2),
        feature_available_at=t - timedelta(hours=1),
    ) if not hasattr(template, "model_copy") else template.model_copy(update={
        "batch_id": batch, "hatchery_id": hatchery, "decision_instant": t,
        "feature_measured_at": t - timedelta(hours=2),
        "feature_available_at": t - timedelta(hours=1),
    })


def _cfg():
    return SplitConfig(cut=datetime(2026, 1, 20, tzinfo=timezone.utc),
                       held_out_sites=frozenset(), gap_days=7)


def test_L11_a_batch_straddling_the_cut_is_detected():
    from services.api.eligibility import batch_split_violations
    bad = batch_split_violations([_op("B-long", 2), _op("B-long", 25), _op("B-early", 3)], _cfg())
    assert set(bad) == {"B-long"}, bad
    assert len(bad["B-long"]) == 2


def test_L11_a_batch_inside_one_partition_is_clean():
    from services.api.eligibility import batch_split_violations
    ops = [_op("B-early", 2), _op("B-early", 5), _op("B-late", 25), _op("B-late", 28)]
    assert batch_split_violations(ops, _cfg()) == {}


def test_L11_the_gap_band_alone_does_not_prevent_the_violation():
    """A batch longer than gap_days spans the band and still lands in two splits."""
    from services.api.eligibility import batch_split_violations
    assert "B" in batch_split_violations([_op("B", 1), _op("B", 30)], _cfg())


def test_L11_anchoring_by_batch_puts_every_window_in_one_partition():
    from services.api.eligibility import anchor_split_by_batch, batch_split_violations
    ops = [_op("B-long", 2), _op("B-long", 25), _op("B-late", 25)]
    anchored = anchor_split_by_batch(ops, _cfg())
    assert set(anchored) == {"B-long", "B-late"}
    assert anchored["B-long"] is Split.TRAIN      # anchored on its first window
    assert anchored["B-late"] is Split.LATER
    assert "B-long" in batch_split_violations(ops, _cfg())


# --- L12 -------------------------------------------------------------------
# A record assigned to TRAIN must have had its label knowable by the training
# cut. The split is assigned on the decision instant, so a decision well before
# the cut can carry a label that only resolved long after it.

def _train_op(day_decision, day_confirmed):
    """An early-endpoint case whose decision is before the cut but whose
    confirmation lands where the caller puts it."""
    template = simulate_v1(217)[0]
    t = datetime(2026, 1, day_decision, tzinfo=timezone.utc)
    onset = t + timedelta(hours=6)
    confirmed = datetime(2026, 1, day_confirmed, tzinfo=timezone.utc)
    return template.model_copy(update={
        "batch_id": f"B{day_decision}-{day_confirmed}",
        "hatchery_id": "H1",
        "decision_instant": t,
        "feature_measured_at": t - timedelta(hours=2),
        "feature_available_at": t - timedelta(hours=1),
        "onset_at": onset,
        "confirmed_at": confirmed,
        "review_at": confirmed + timedelta(hours=1),
        "followup_until": None,
    })


def _engine_with_cut():
    return EligibilityEngine(
        feature_names=FEATURES, horizon_hours=24,
        split_config=SplitConfig(cut=datetime(2026, 1, 20, tzinfo=timezone.utc),
                                 held_out_sites=frozenset(), gap_days=7),
    )


def test_L12_a_train_record_whose_label_resolves_after_the_cut_is_refused():
    eng = _engine_with_cut()
    # decided on the 2nd (TRAIN), confirmed on the 28th (after the 20th cut)
    r = eng.evaluate(_train_op(2, 28), Endpoint.EARLY)
    assert not r.eligible
    assert r.verdict is Verdict.LABEL_NOT_KNOWABLE_IN_TRAIN, r.verdict


def test_L12_a_train_record_whose_label_resolves_before_the_cut_is_admitted():
    eng = _engine_with_cut()
    r = eng.evaluate(_train_op(2, 3), Endpoint.EARLY)
    assert r.eligible, r.verdict
    assert r.split is Split.TRAIN
    assert r.label_known_at <= eng.split_config.cut


def test_L12_applies_only_to_the_training_partition():
    """Outside TRAIN the cut is not the limit of what is knowable, so a late
    label is not leakage there and must not be refused."""
    eng = _engine_with_cut()
    r = eng.evaluate(_train_op(25, 28), Endpoint.EARLY)   # decision after the cut
    assert r.split is not Split.TRAIN
    assert r.eligible, r.verdict


def test_L12_is_inert_when_no_split_is_configured():
    """With no split there is no cut, so the assertion cannot apply."""
    eng = EligibilityEngine(feature_names=FEATURES, horizon_hours=24)
    assert eng.evaluate(_train_op(2, 28), Endpoint.EARLY).eligible


def test_L12_the_v1_cohort_contains_no_violation():
    """Recorded so that a future change to the fixture cannot silently start
    exercising, or stop exercising, this assertion."""
    eng = _engine_with_cut()
    cohort = simulate_v1(217)
    verdicts = {r.verdict for r in evaluate_cohort(eng, cohort, Endpoint.EARLY)}
    assert Verdict.LABEL_NOT_KNOWABLE_IN_TRAIN not in verdicts


# --- L3 --------------------------------------------------------------------
# History-window coverage. `_history_valid` checks that one measured and one
# available timestamp are ordered; it says nothing about whether the window
# behind the decision contains data. An outage inside the window is exactly what
# silent interpolation would hide.

def _hist_engine(window=24.0, gap=6.0):
    return EligibilityEngine(feature_names=FEATURES, horizon_hours=24,
                             history_window_hours=window, max_gap_hours=gap)


def _hist_op(offsets_hours):
    """An opportunity whose backing observations sit at the given offsets
    (hours before the decision instant)."""
    template = simulate_v1(217)[0]
    t = template.decision_instant
    return template.model_copy(update={
        "history_observed_at": [t - timedelta(hours=h) for h in offsets_hours],
    })


def test_L3_a_fully_covered_window_is_admitted():
    eng = _hist_engine()
    op = _hist_op([24, 20, 16, 12, 8, 4, 0])
    assert eng.history_coverage(op) is True
    assert eng.evaluate(op, Endpoint.EARLY).verdict is not Verdict.HISTORY_WINDOW_GAP


def test_L3_a_gap_inside_the_window_is_refused():
    eng = _hist_engine()
    op = _hist_op([24, 20, 4, 0])          # a 16-hour hole against a 6-hour tolerance
    assert eng.history_coverage(op) is False
    assert eng.evaluate(op, Endpoint.EARLY).verdict is Verdict.HISTORY_WINDOW_GAP


def test_L3_a_window_that_opens_on_an_outage_is_refused():
    eng = _hist_engine()
    op = _hist_op([10, 6, 2, 0])           # nothing in the first 14 hours
    assert eng.history_coverage(op) is False


def test_L3_a_stale_tail_is_refused():
    """Covered history that stops long before the decision is not coverage."""
    eng = _hist_engine()
    op = _hist_op([24, 20, 16, 12])        # nothing in the last 12 hours
    assert eng.history_coverage(op) is False


def test_L3_is_unverified_not_passed_when_it_cannot_be_evaluated():
    """The distinction that matters: absent inputs must never read as a pass."""
    unconfigured = EligibilityEngine(feature_names=FEATURES, horizon_hours=24)
    assert unconfigured.history_coverage(_hist_op([24, 12, 0])) is None
    eng = _hist_engine()
    assert eng.history_coverage(simulate_v1(217)[0]) is None      # no timestamps carried
    # and an unverified record is not refused by L3
    assert eng.evaluate(simulate_v1(217)[0], Endpoint.EARLY).verdict \
        is not Verdict.HISTORY_WINDOW_GAP


def test_L3_observations_after_the_decision_instant_are_ignored():
    """A later observation cannot retroactively cover the window."""
    eng = _hist_engine()
    template = simulate_v1(217)[0]
    t = template.decision_instant
    op = template.model_copy(update={
        "history_observed_at": [t - timedelta(hours=h) for h in (24, 20, 16, 12)]
                               + [t + timedelta(hours=2)],
    })
    assert eng.history_coverage(op) is False
