"""Identification of an H-horizon onset risk when only detection times are recorded.

Setting. A unit (tank, pond, batch) has a latent onset time T* at which a
condition begins. Nobody records T*. What gets recorded is the time of the
inspection that first returned a positive result, T_d. Inspections are not on a
fixed schedule: in aquaculture practice samples are taken on suspicion, so the
inspection intensity is a function of the very latent state to be predicted.

Model (discrete time s = 1..S, one unit):
    Z_s = 1{s >= T*}                      latent, absorbing
    P(A_s = 1 | Z_s = 0) = a              inspect while apparently well
    P(A_s = 1 | Z_s = 1) = b              inspect once unwell (b >= a)
    R_s = A_s * Z_s                       perfect test, for the clean statement
    T_d = min{s : R_s = 1}

Then T_d = T* + G with G ~ Geometric(b) on {0,1,2,...}, so the observable
detection-time law q is the convolution of the onset law f with that geometric
delay. Recovering f from q is a deconvolution, and with b unknown it is the
classical ill-posed inverse problem of backcalculation. This module does not
attempt to resolve it. It does three things that can be done without resolving
it, and reports the third as the usable output:

  1. feasible_delay_set   - the set of delay parameters b that keep the
                            deconvolved onset law a valid pmf, read off q alone.
  2. horizon_risk_bounds  - the resulting sharp interval for the H-horizon onset
                            risk, with no assumption about b beyond that set.
  3. classify             - which identification regime a data source is in,
                            decided from its recording metadata before any model
                            is fitted.

Everything here is elementary probability generating function algebra. The
non-identifiability is not a new result; the computable bound on b, the
interval it induces, and the regime test are what this module contributes.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


# --------------------------------------------------------------------- 1 ---
def feasible_delay_set(q: list[float], eps: float = 1e-12) -> tuple[float, float]:
    """Delay parameters b consistent with an observed detection-time pmf.

    Deconvolving q by a Geometric(b) delay gives
        f_b(k) = [q_k - (1 - b) q_{k-1}] / b
    which sums to one for every b, so the only constraint is non-negativity:
        q_k >= (1 - b) q_{k-1}  for all k.
    Hence b >= 1 - rho with rho = min_k q_k / q_{k-1} over indices where the
    denominator is positive. Returns (b_lo, b_hi) = (max(1 - rho, eps), 1.0).

    b = 1 is always feasible and corresponds to inspecting the instant onset
    occurs, i.e. to assuming the detection time *is* the onset time.
    """
    ratios = [q[k] / q[k - 1] for k in range(1, len(q)) if q[k - 1] > eps]
    rho = min(ratios) if ratios else 0.0
    return max(1.0 - rho, eps), 1.0


def deconvolve(q: list[float], b: float) -> list[float]:
    """The onset pmf implied by detection pmf q under delay parameter b."""
    f = [q[0] / b]
    for k in range(1, len(q)):
        f.append((q[k] - (1.0 - b) * q[k - 1]) / b)
    return f


# --------------------------------------------------------------------- 2 ---
def horizon_risk_bounds(q: list[float], t: int, H: int,
                        b_range: tuple[float, float] | None = None
                        ) -> tuple[float, float, float]:
    """Sharp bounds on P(T* in (t, t+H]) from the detection-time pmf alone.

    Writing B = sum_{k=t}^{t+H-1} q_k, the deconvolution gives
        pi(b) = B + (q_{t+H} - q_t) / b,
    which is monotone in b. The extremes therefore sit at the endpoints of the
    feasible delay set, so the interval below is attained and cannot be
    narrowed without an assumption about b.

    Returns (lower, upper, naive) where naive is the value at b = 1: the figure
    obtained by treating the detection time as the onset time.
    """
    lo_b, hi_b = b_range or feasible_delay_set(q)
    n = len(q)
    get = lambda i: q[i] if 0 <= i < n else 0.0
    B = sum(get(k) for k in range(t, t + H))
    d = get(t + H) - get(t)
    vals = [B + d / b for b in (lo_b, hi_b)]
    naive = sum(get(k) for k in range(t + 1, t + H + 1))
    return min(vals), max(vals), naive


# --------------------------------------------------------------------- 3 ---
@dataclass
class SourceMetadata:
    """What a data source records about its own observation process."""
    name: str
    feature_history: bool = False        # repeated pre-event measurements
    inspection_times: bool = False       # when each inspection happened
    inspection_rule: str = "unknown"     # "scheduled" | "suspicion" | "mixed" | "unknown"
    probe_fraction: float = 0.0          # share of inspections drawn independently of state
    onset_time: bool = False             # an adjudicated onset, not a detection
    detection_time: bool = False         # time of first positive result
    linkage: bool = False                # features and outcome join on the same unit


@dataclass
class Verdict:
    source: str
    regime: str
    reason: str
    remedy: str
    missing: list[str] = field(default_factory=list)


def classify(m: SourceMetadata) -> Verdict:
    """Which identification regime a source is in, from its metadata alone.

    point      - the H-horizon onset risk is point-identified.
    partial    - not point-identified, but sharp bounds are computable.
    none       - not identified at all; no bound can be computed either.

    The test is deliberately decidable from recording practice, so it can be
    applied to a published source before any model is trained and without
    access to the raw rows.
    """
    missing = [n for n, ok in (
        ("feature history", m.feature_history),
        ("unit-level linkage", m.linkage),
        ("inspection times", m.inspection_times),
    ) if not ok]

    if not (m.feature_history and m.linkage):
        return Verdict(m.name, "none",
                       "No feature history linked to an outcome for the same units, so "
                       "there is no conditional risk to identify.",
                       "Record repeated measurements and join them to the outcome on a "
                       "unit key.", missing)

    if m.onset_time:
        return Verdict(m.name, "point",
                       "An adjudicated onset time is recorded, so no delay has to be "
                       "deconvolved.", "None required.", missing)

    if not m.detection_time:
        return Verdict(m.name, "none",
                       "Neither an onset nor a detection time is recorded, so the "
                       "detection-time law is unavailable and no bound can be formed.",
                       "Record the time of the inspection that first returned positive.",
                       missing)

    if m.probe_fraction > 0.0 and m.inspection_rule in ("scheduled", "mixed"):
        return Verdict(m.name, "point",
                       f"A state-independent inspection probe covers "
                       f"{m.probe_fraction:.0%} of inspections, which identifies the "
                       f"onset distribution directly.", "None required.", missing)

    if m.inspection_rule == "scheduled":
        return Verdict(m.name, "point",
                       "Inspections follow a schedule fixed independently of the unit's "
                       "state, so the delay is known by design.", "None required.", missing)

    if not m.inspection_times:
        return Verdict(m.name, "none",
                       "Detection times are recorded but inspection times are not, so the "
                       "delay cannot even be bounded.",
                       "Record every inspection, including the negative ones.", missing)

    return Verdict(m.name, "partial",
                   "Inspection is suspicion-driven, so onset and delay are not separately "
                   "identified; sharp bounds are computable from the detection-time law.",
                   "Add a state-independent probe to a known fraction of inspections.",
                   missing)


# --------------------------------------------------------------------- 4 ---
def min_probe_rate(width: float, n_units: int, p: float = 0.5,
                   z: float = 1.959963985) -> float:
    """Smallest state-independent probe rate giving a target interval width.

    Probe inspections are taken regardless of the unit's state, so the fraction
    of probed units found positive at s estimates P(T* <= s) directly. For a
    Wald interval of total width `width` at confidence 1 - alpha,
        r >= 4 z^2 p (1 - p) / (n_units * width^2).
    Returns a rate in (0, 1], or nan when no rate within one is sufficient.
    """
    r = 4.0 * z * z * p * (1.0 - p) / (n_units * width * width)
    return r if r <= 1.0 else float("nan")
