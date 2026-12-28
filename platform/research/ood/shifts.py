"""Controlled distribution shifts for evaluating OOD detectors.

Each shift is a named, seeded transformation of a reference sample. They are
synthetic by construction: the point is to test the detector, and no result here
says anything about a real hatchery.
"""
from __future__ import annotations

from typing import Callable

import numpy as np


def _covariate_mean(X, rng, strength):
    """Every feature moves: a new site with systematically different conditions."""
    return X + strength * X.std(0)


def _covariate_variance(X, rng, strength):
    """Same centre, wider spread: a less controlled production run."""
    return X.mean(0) + (X - X.mean(0)) * (1 + strength)


def _single_feature(X, rng, strength):
    """One variable drifts; the rest are unchanged. Hard for a global detector."""
    Y = X.copy()
    j = rng.integers(X.shape[1])
    Y[:, j] = Y[:, j] + strength * X[:, j].std()
    return Y


def _correlation_break(X, rng, strength):
    """Marginals preserved, joint structure destroyed by shuffling each column.

    The case univariate range checks cannot see by construction.
    """
    Y = X.copy()
    for j in range(Y.shape[1]):
        if rng.random() < strength:
            Y[:, j] = rng.permutation(Y[:, j])
    return Y


def _measurement_noise(X, rng, strength):
    """Degraded instrument: unbiased but noisier."""
    return X + rng.normal(0, strength * X.std(0), X.shape)


def _quantisation(X, rng, strength):
    """A sensor reporting to fewer decimal places, or manual rounding."""
    step = np.maximum(strength * X.std(0), 1e-9)
    return np.round(X / step) * step


def _seasonal(X, rng, strength):
    """A smooth cyclical excursion: the benign drift a hatchery sees every year.

    A detector that flags this at the same rate as a real shift is unusable, so
    this is scored as a false-alarm case, not a detection case.
    """
    phase = rng.uniform(0, 2 * np.pi)
    amp = strength * X.std(0)
    t = np.linspace(0, 2 * np.pi, len(X))
    return X + amp * np.sin(t + phase)[:, None]


SHIFTS: dict[str, Callable] = {
    "covariate_mean": _covariate_mean,
    "covariate_variance": _covariate_variance,
    "single_feature": _single_feature,
    "correlation_break": _correlation_break,
    "measurement_noise": _measurement_noise,
    "quantisation": _quantisation,
    "seasonal_benign": _seasonal,
}

# Shifts that should NOT be flagged: ordinary variation a hatchery produces.
BENIGN = {"seasonal_benign"}


def apply_shift(name: str, X: np.ndarray, rng: np.random.Generator,
                strength: float) -> np.ndarray:
    return SHIFTS[name](np.asarray(X, float), rng, strength)
