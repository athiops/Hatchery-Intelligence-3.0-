"""Version 1's synthetic generator, reproduced verbatim from notebook 03 cell 6.

Used only to prove the extracted engine behaves identically. These rows are
SYNTHETIC and are tagged as such; they can never become hatchery observations.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from packages.schema import DecisionOpportunity, Provenance  # noqa: E402

SEED = 217
CUT = datetime(2025, 1, 1, tzinfo=timezone.utc)
FEATURES = ("history_a", "history_b", "history_c", "history_d")
HELD_OUT_SITES = frozenset({"S07", "S08"})


def _sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -40, 40)))


def simulate_v1(seed: int = SEED) -> list[DecisionOpportunity]:
    rng = np.random.default_rng(seed)
    rows: list[DecisionOpportunity] = []
    for site in range(1, 9):
        for j in range(440):
            idx = len(rows) + 1
            at = CUT + timedelta(days=(j - 300 if site <= 6 else j + 1))
            a, b, c, d = rng.normal(size=4)
            event = rng.random() < _sigmoid(-.8 + .65 * a - .45 * b + .25 * c + .08 * (site - 4))
            reviewed = bool(event) and rng.random() > .1
            mdr = int(rng.random() < _sigmoid(-.65 + .3 * a + .7 * c - .5 * d)) if reviewed else None
            onset = at + timedelta(hours=int(rng.integers(1, 25))) if event else None
            confirmation = onset + timedelta(hours=8) if onset is not None else None
            review = confirmation + timedelta(hours=1) if confirmation is not None else None
            follow = at + timedelta(hours=30) if (event or rng.random() > .06) else None
            available = at + timedelta(hours=(1 if rng.random() < .03 else -1))
            d_val = d if rng.random() > .03 else None
            rows.append(
                DecisionOpportunity(
                    opportunity_id=f"SIM-{idx:04d}",
                    hatchery_id=f"S{site:02d}",
                    batch_id=f"B{idx:04d}",
                    decision_instant=at,
                    features={"history_a": a, "history_b": b, "history_c": c, "history_d": d_val},
                    feature_measured_at=at - timedelta(hours=2),
                    feature_available_at=available,
                    onset_at=onset,
                    confirmed_at=confirmation,
                    review_at=review,
                    followup_until=follow,
                    mdr_result=mdr,
                    result_available_at=(review + timedelta(days=2)) if reviewed else None,
                    provenance=Provenance.SYNTHETIC,
                )
            )
    return rows
