"""Migration test: the extracted engine must match Version 1 exactly.

Version 1 reported these eligible-row counts at seed 217 (analysis/decision_review/
simulation_metrics.csv, independently reproduced in audit section 4). Any divergence
means the extraction from notebook 03 changed behaviour.
"""
from __future__ import annotations

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from packages.schema import Endpoint, Split, Provenance
from services.api.eligibility import EligibilityEngine, SplitConfig, evaluate_cohort
from tests.fixtures.v1_simulation import simulate_v1, CUT, FEATURES, HELD_OUT_SITES

V1_ELIGIBLE_COUNTS = {
    (Endpoint.EARLY, Split.LATER): 756,
    (Endpoint.EARLY, Split.HELD_SITE): 796,
    (Endpoint.MDR, Split.LATER): 246,
    (Endpoint.MDR, Split.HELD_SITE): 305,
}
V1_TRAINING_ROWS = {Endpoint.EARLY: 1593, Endpoint.MDR: 499}
V1_HELD_SITE_OPPORTUNITIES = 880


@pytest.fixture(scope="module")
def engine():
    return EligibilityEngine(
        feature_names=FEATURES,
        horizon_hours=24,  # Version 1 used a 24-hour horizon
        split_config=SplitConfig(cut=CUT, held_out_sites=HELD_OUT_SITES, gap_days=7),
    )


@pytest.fixture(scope="module")
def cohort():
    return simulate_v1(217)


def test_cohort_shape(cohort):
    assert len(cohort) == 3520
    assert len({o.hatchery_id for o in cohort}) == 8
    assert all(o.provenance is Provenance.SYNTHETIC for o in cohort)


def test_held_site_opportunity_count(engine, cohort):
    held = [o for o in cohort if engine.split_config.assign(o) is Split.HELD_SITE]
    assert len(held) == V1_HELD_SITE_OPPORTUNITIES


@pytest.mark.parametrize("endpoint,split", list(V1_ELIGIBLE_COUNTS))
def test_eligible_counts_match_version_1(engine, cohort, endpoint, split):
    results = evaluate_cohort(engine, cohort, endpoint)
    n = sum(1 for r in results if r.eligible and r.split is split)
    assert n == V1_ELIGIBLE_COUNTS[(endpoint, split)]


@pytest.mark.parametrize("endpoint", [Endpoint.EARLY, Endpoint.MDR])
def test_training_row_counts_match_version_1(engine, cohort, endpoint):
    results = evaluate_cohort(engine, cohort, endpoint)
    n = sum(1 for r in results if engine.admissible_for_training(r))
    assert n == V1_TRAINING_ROWS[endpoint]


def test_labels_are_binary_in_every_eligible_split(engine, cohort):
    for endpoint in (Endpoint.EARLY, Endpoint.MDR):
        results = evaluate_cohort(engine, cohort, endpoint)
        labels = {r.label for r in results if r.eligible}
        assert labels == {0.0, 1.0}
