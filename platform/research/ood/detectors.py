"""Out-of-distribution detectors (audit 15.3, Module 8).

Chosen for small-sample robustness rather than sophistication. At the sample sizes
audit 14.5 targets, a shrunk-covariance Mahalanobis distance is better conditioned
than anything that needs to learn a representation.

None of these is novel; the literature is mature (audit 15.3). What is reported here
is how they behave on controlled synthetic shifts, which tests the detector, not any
claim about vibriosis.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class MahalanobisDetector:
    """Distance to the training mean under a shrunk covariance.

    Shrinkage is applied because at n of a few hundred with 4-10 features the full
    covariance is poorly conditioned and its inverse is unstable.
    """
    shrinkage: float = 0.1
    name: str = "mahalanobis"

    def fit(self, X: np.ndarray) -> "MahalanobisDetector":
        X = np.asarray(X, float)
        self.mu_ = X.mean(0)
        cov = np.cov(X, rowvar=False)
        cov = np.atleast_2d(cov)
        d = cov.shape[0]
        self.cov_ = (1 - self.shrinkage) * cov + self.shrinkage * np.eye(d) * np.trace(cov) / d
        self.inv_ = np.linalg.pinv(self.cov_)
        return self

    def score(self, X: np.ndarray) -> np.ndarray:
        """Higher means more out-of-distribution."""
        Z = np.asarray(X, float) - self.mu_
        return np.sqrt(np.einsum("ij,jk,ik->i", Z, self.inv_, Z))


@dataclass
class KNNDistanceDetector:
    """Mean distance to the k nearest training points. Non-parametric baseline."""
    k: int = 5
    name: str = "knn_distance"

    def fit(self, X: np.ndarray) -> "KNNDistanceDetector":
        self.X_ = np.asarray(X, float)
        return self

    def score(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, float)
        d = np.sqrt(((X[:, None, :] - self.X_[None, :, :]) ** 2).sum(-1))
        k = min(self.k, d.shape[1])
        return np.sort(d, axis=1)[:, :k].mean(1)


@dataclass
class IsolationForestDetector:
    """The obvious off-the-shelf alternative, included so the comparison is fair."""
    n_estimators: int = 200
    seed: int = 0
    name: str = "isolation_forest"

    def fit(self, X: np.ndarray) -> "IsolationForestDetector":
        from sklearn.ensemble import IsolationForest
        self.m_ = IsolationForest(
            n_estimators=self.n_estimators, random_state=self.seed).fit(np.asarray(X, float))
        return self

    def score(self, X: np.ndarray) -> np.ndarray:
        return -self.m_.score_samples(np.asarray(X, float))


@dataclass
class RangeCheckDetector:
    """Univariate min-max check: the alternative a reviewer will ask about.

    It cannot see a shift that keeps every variable inside its marginal range, which
    is the case the multivariate detectors exist for.
    """
    name: str = "univariate_range"

    def fit(self, X: np.ndarray) -> "RangeCheckDetector":
        X = np.asarray(X, float)
        self.lo_, self.hi_ = X.min(0), X.max(0)
        return self

    def score(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, float)
        below = np.clip(self.lo_ - X, 0, None)
        above = np.clip(X - self.hi_, 0, None)
        return (below + above).sum(1)
