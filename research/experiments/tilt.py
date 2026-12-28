"""Where onset sits inside the bracket when inspection is suspicion-driven.

The published bound takes the onset interval (L, U] as given and allows any onset
inside it, independently per unit. That is assumption-free and therefore valid
whatever generates the interval. This script asks a different question: what does
a two-rate inspection model say about where onset actually sits inside that
interval, and what does that do to lead-window sensitivity?

The two per-unit bound rules below are restatements of the published ones, which
were read from the reference implementation's source and are elementary interval
arithmetic: the upper bound is an intersection test and the lower bound a
containment test. The reference package is NOT imported or executed here.
"""
from __future__ import annotations

import json
import pathlib

import numpy as np

RNG = np.random.default_rng(217)
S = 24                      # hours in the observation window
LEAD_MIN, LEAD_MAX = 2.0, 10.0
SIGNAL_RISE = 2.2      # how far the monitored signal lifts once the state turns
LATENT_LEAD = 6        # how early the signal starts to lift, in hours
THRESHOLD = 1.9


def valid_at(onset: float, alert: float, lead_min: float, lead_max: float) -> int:
    """A valid early warning: the alert precedes onset by between lead_min and lead_max."""
    if not np.isfinite(alert):
        return 0
    return int(alert + lead_min <= onset <= alert + lead_max)


def per_unit_bounds(lower: float, upper: float, alert: float,
                    lead_min: float, lead_max: float) -> tuple[int, int]:
    """Extrema of the valid indicator over every onset in [lower, upper].

    The indicator is one on a window, so it is not monotone in onset and its
    maximum is attained in the interior whenever the window lies strictly inside
    the interval. Both rules below account for that: the maximum is an
    intersection test, the minimum a containment test. Neither evaluates only at
    the interval endpoints.
    """
    if not np.isfinite(alert):
        return 0, 0
    wl, wr = alert + lead_min, alert + lead_max
    lo = int(lower >= wl and upper <= wr)              # window contains interval
    hi = int(max(lower, wl) <= min(upper, wr))         # window meets interval
    return lo, hi


def onset_pmf(kind: str = "peaked") -> np.ndarray:
    k = np.arange(1, S + 1)
    w = {"peaked": np.exp(-0.5 * ((k - 12) / 4.0) ** 2),
         "flat": np.ones_like(k, dtype=float),
         "early": np.exp(-0.18 * k)}[kind]
    return w / w.sum()


def conditional_onset(L: int, U: int, f: np.ndarray, a: float, b: float):
    """P(T* = k | last negative at L, first positive at U) under the two-rate model.

    Given onset k in (L, U], the observed pattern requires an inspection at L that
    was negative (so k > L), no inspection strictly between L and U, and an
    inspection at U that was positive (so k <= U). The probability of no
    inspection in between is (1-a) per slot before onset and (1-b) per slot after,
    so the weight is proportional to f(k) (1-a)^(k-L-1) (1-b)^(U-k). The ratio of
    consecutive weights is f(k+1)/f(k) times (1-a)/(1-b), which exceeds
    f(k+1)/f(k) whenever b > a: suspicion-driven inspection tilts onset later
    within the bracket.
    """
    ks = np.arange(L + 1, U + 1)
    if len(ks) == 0:
        return ks, np.array([])
    w = np.array([f[k - 1] * (1 - a) ** (k - L - 1) * (1 - b) ** (U - k) for k in ks])
    total = w.sum()
    return ks, (w / total if total > 0 else np.full(len(ks), 1.0 / len(ks)))


def simulate(n: int, f: np.ndarray, a: float, b: float):
    """Draw units; return (L, U, alert, true onset) for the ones ever detected."""
    out = []
    for _ in range(n):
        k = int(RNG.choice(np.arange(1, S + 1), p=f))
        inspected = [s for s in range(1, S + 1)
                     if RNG.random() < (b if s >= k else a)]
        positives = [s for s in inspected if s >= k]
        if not positives:
            continue                                   # never detected
        U = positives[0]
        negatives = [s for s in inspected if s < k]
        L = max(negatives) if negatives else 0
        # The alert must not be a function of the inspection schedule, or the
        # alert and the bracket move together and the effect under study is
        # washed out. A monitor watches a noisy signal that rises once the
        # latent state turns, and alerts the first time it crosses a threshold.
        sig = RNG.normal(0.0, 1.0, S) + np.array(
            [SIGNAL_RISE if s >= k - LATENT_LEAD else 0.0 for s in range(1, S + 1)])
        crossings = np.flatnonzero(sig > THRESHOLD)
        alert = float(crossings[0] + 1) if len(crossings) else float("inf")
        out.append((float(L), float(U), alert, k))
    return out


def sensitivities(units, f: np.ndarray, a: float, b: float):
    """Published bound, the truth, the model-implied value and a uniform imputation."""
    lo_sum = hi_sum = truth = tilt = unif = 0.0
    for L, U, alert, k in units:
        lo, hi = per_unit_bounds(L, U, alert, LEAD_MIN, LEAD_MAX)
        lo_sum += lo
        hi_sum += hi
        truth += valid_at(float(k), alert, LEAD_MIN, LEAD_MAX)
        ks, w = conditional_onset(int(L), int(U), f, a, b)
        if len(ks):
            v = np.array([valid_at(float(x), alert, LEAD_MIN, LEAD_MAX) for x in ks])
            tilt += float(w @ v)
            unif += float(v.mean())
    n = max(len(units), 1)
    return lo_sum / n, hi_sum / n, truth / n, tilt / n, unif / n


def main() -> None:
    rows = []
    print(f"{'onset law':<8}{'a':>6}{'b':>6}{'units':>7}  {'published bound':>20}"
          f"{'truth':>8}{'model':>8}{'uniform':>9}{'valid':>7}")
    for kind in ("peaked", "flat", "early"):
        f = onset_pmf(kind)
        for a, b in ((0.25, 0.25), (0.10, 0.60), (0.05, 0.85)):
            units = simulate(6000, f, a, b)
            lo, hi, tr, ti, un = sensitivities(units, f, a, b)
            ok = lo - 1e-9 <= tr <= hi + 1e-9
            print(f"{kind:<8}{a:>6.2f}{b:>6.2f}{len(units):>7}  "
                  f"[{lo:.4f}, {hi:.4f}]{'':>4}{tr:>8.4f}{ti:>8.4f}{un:>9.4f}{str(ok):>7}")
            rows.append({"law": kind, "a": a, "b": b, "n_units": len(units),
                         "published_lower": round(lo, 6), "published_upper": round(hi, 6),
                         "published_width": round(hi - lo, 6),
                         "truth": round(tr, 6), "model_implied": round(ti, 6),
                         "uniform_within_bracket": round(un, 6),
                         "published_bound_valid": bool(ok)})
        print()

    out = pathlib.Path(__file__).resolve().parent.parent / "results" / "tilt.json"
    out.write_text(json.dumps({"S": S, "lead_window": [LEAD_MIN, LEAD_MAX],
                               "rows": rows}, indent=1))
    valid = sum(r["published_bound_valid"] for r in rows)
    print(f"published bound contained the truth in {valid}/{len(rows)} configurations")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
