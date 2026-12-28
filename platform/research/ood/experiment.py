"""OOD detection experiment: detectors x shift types x strengths, seeded.

Reports AUROC for separating shifted from reference samples, plus the false-alarm
rate on benign seasonal variation. A detector that scores well on real shifts and
also fires on benign drift is not deployable, so both are reported together.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from research.ood.detectors import (  # noqa: E402
    IsolationForestDetector, KNNDistanceDetector, MahalanobisDetector,
    RangeCheckDetector,
)
from research.ood.shifts import BENIGN, SHIFTS, apply_shift  # noqa: E402

FEATURES = ["temperature_c", "salinity_ppt", "ph", "dissolved_oxygen_mg_l",
            "total_vibrio_cfu_log10", "ammonia_mg_l"]


def _auroc(neg: np.ndarray, pos: np.ndarray) -> float:
    """Mann-Whitney AUROC: P(score(shifted) > score(reference))."""
    from scipy.stats import rankdata
    s = np.concatenate([neg, pos])
    r = rankdata(s)
    n1 = len(pos)
    return float((r[len(neg):].sum() - n1 * (n1 + 1) / 2) / (len(neg) * n1))


def _reference(rng: np.random.Generator, n: int) -> np.ndarray:
    """A correlated reference sample. Correlation matters: the correlation-break
    shift is invisible to any detector that treats features independently."""
    d = len(FEATURES)
    A = rng.normal(0, 1, (d, d))
    cov = A @ A.T / d + np.eye(d) * 0.5
    return rng.multivariate_normal(np.zeros(d), cov, size=n)


def run(seeds: int = 30, n_train: int = 400, n_eval: int = 200,
        strengths=(0.5, 1.0, 2.0), outdir: str = "experiments/results") -> dict:
    detectors = [MahalanobisDetector(), KNNDistanceDetector(),
                 IsolationForestDetector(), RangeCheckDetector()]
    records = []
    for seed in range(seeds):
        rng = np.random.default_rng(1000 + seed)
        X = _reference(rng, n_train + 2 * n_eval)
        train, ref, pool = X[:n_train], X[n_train:n_train + n_eval], X[n_train + n_eval:]
        fitted = [type(d)(**{k: v for k, v in vars(d).items() if k != "name"}).fit(train)
                  if not isinstance(d, (MahalanobisDetector, RangeCheckDetector))
                  else d.__class__().fit(train) for d in detectors]
        for det in fitted:
            s_ref = det.score(ref)
            for shift in SHIFTS:
                for strength in strengths:
                    shifted = apply_shift(shift, pool, np.random.default_rng(seed * 97 + 7), strength)
                    s_shift = det.score(shifted)
                    records.append({
                        "seed": seed, "detector": det.name, "shift": shift,
                        "strength": strength, "benign": shift in BENIGN,
                        "auroc": _auroc(s_ref, s_shift),
                        # operating point: threshold at the 95th percentile of reference
                        "flag_rate": float((s_shift > np.quantile(s_ref, 0.95)).mean()),
                    })
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    summary = _summarise(records, seeds, n_train, n_eval, strengths)
    (out / "ood_experiment.json").write_text(json.dumps(summary, indent=1))
    return summary


def _summarise(records, seeds, n_train, n_eval, strengths) -> dict:
    import statistics as st
    by: dict[tuple, list] = {}
    for r in records:
        by.setdefault((r["detector"], r["shift"], r["strength"]), []).append(r)
    table = []
    for (det, shift, strength), rs in sorted(by.items()):
        aurocs = [r["auroc"] for r in rs]
        flags = [r["flag_rate"] for r in rs]
        table.append({
            "detector": det, "shift": shift, "strength": strength,
            "benign": rs[0]["benign"],
            "auroc_median": round(st.median(aurocs), 3),
            "auroc_iqr": [round(st.quantiles(aurocs, n=4)[0], 3),
                          round(st.quantiles(aurocs, n=4)[2], 3)],
            "flag_rate_median": round(st.median(flags), 3),
        })
    return {
        "design": {"seeds": seeds, "n_train": n_train, "n_eval": n_eval,
                   "strengths": list(strengths), "features": len(FEATURES),
                   "operating_point": "threshold at the 95th percentile of reference scores",
                   "expected_false_alarm_at_threshold": 0.05},
        "results": table,
        "limitations": [
            "All data here is synthetic. Nothing in this experiment demonstrates "
            "performance on real hatchery data.",
            "The reference distribution is multivariate normal with a random "
            "covariance; real hatchery variables are skewed and bounded.",
            "Shift strengths are arbitrary units of the reference standard deviation.",
            "A detector's benign false-alarm rate is measured on one synthetic model "
            "of seasonality and will not transfer unexamined.",
        ],
        "scope": "SYNTHETIC SOFTWARE EVALUATION",
    }


if __name__ == "__main__":
    s = run()
    rows = s["results"]
    print(f"{'detector':20s} {'shift':20s} {'str':>4} {'AUROC':>7} {'flag':>6}")
    for r in rows:
        if r["strength"] == 1.0:
            tag = " (benign)" if r["benign"] else ""
            print(f"{r['detector']:20s} {r['shift']:20s} {r['strength']:>4} "
                  f"{r['auroc_median']:>7.3f} {r['flag_rate_median']:>6.3f}{tag}")
