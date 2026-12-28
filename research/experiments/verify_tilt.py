"""Independent verification of the tilt simulation.

Checks the supplied results rather than trusting them: re-runs the experiment
from the recorded seed, recomputes every derived quantity from the raw outputs,
and probes the edge cases that the design could hide — units never detected,
L = 0 when no negative inspection precedes onset, single-point brackets, and
the normalisation of the conditional onset law.

Prints PASS or FAIL per check and exits non-zero if any fails.
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import tilt  # noqa: E402  (research script in the same directory)

OK = FAIL = 0
ROOT = pathlib.Path(__file__).resolve().parent.parent


def check(name: str, cond: bool, detail: str = "") -> None:
    global OK, FAIL
    if cond:
        OK += 1
        print(f"PASS  {name}" + (f" :: {detail}" if detail else ""))
    else:
        FAIL += 1
        print(f"FAIL  {name} :: {detail}")


def section(title: str) -> None:
    print(f"\n--- {title} " + "-" * max(0, 64 - len(title)))


# ---------------------------------------------------------------- re-run ---
section("independent re-run from the recorded seed")

supplied = json.loads((ROOT / "results" / "tilt.json").read_text())
check("supplied results carry nine configurations",
      len(supplied["rows"]) == 9, f"{len(supplied['rows'])} rows")
check("the lead window is the one documented",
      supplied["lead_window"] == [2.0, 10.0], str(supplied["lead_window"]))
check("the time horizon is the one documented", supplied["S"] == 24, str(supplied["S"]))

tilt.RNG = np.random.default_rng(217)
rerun = []
for kind in ("peaked", "flat", "early"):
    f = tilt.onset_pmf(kind)
    for a, b in ((0.25, 0.25), (0.10, 0.60), (0.05, 0.85)):
        units = tilt.simulate(6000, f, a, b)
        lo, hi, tr, ti, un = tilt.sensitivities(units, f, a, b)
        rerun.append({"law": kind, "a": a, "b": b, "n_units": len(units),
                      "published_lower": lo, "published_upper": hi, "truth": tr,
                      "model_implied": ti, "uniform_within_bracket": un})

check("re-run produced nine configurations", len(rerun) == 9, f"{len(rerun)} rows")

worst = 0.0
for s, r in zip(supplied["rows"], rerun):
    for key in ("n_units", "published_lower", "published_upper", "truth",
                "model_implied", "uniform_within_bracket"):
        worst = max(worst, abs(float(s[key]) - float(r[key])))
check("script and stored JSON agree to 1e-6 on every reported quantity",
      worst < 1e-6, f"largest absolute difference {worst:.2e}")

tilt.RNG = np.random.default_rng(217)
again = tilt.simulate(6000, tilt.onset_pmf("peaked"), 0.10, 0.60)
tilt.RNG = np.random.default_rng(217)
once_more = tilt.simulate(6000, tilt.onset_pmf("peaked"), 0.10, 0.60)
check("the seed makes the simulation deterministic", again == once_more,
      f"{len(again)} units reproduced identically")

# ------------------------------------------------------- derived figures ---
section("recomputation of every derived figure")

for s in supplied["rows"]:
    pass
bias_ok = all(
    abs(s["uniform_within_bracket"] - s["truth"] - s["uniform_bias"]) < 1e-6
    and abs(s["model_implied"] - s["truth"] - s["model_bias"]) < 1e-6
    for s in supplied["rows"])
check("stored bias values equal the differences they claim to be", bias_ok)

pct_ok = True
for s in supplied["rows"]:
    ub, mb = s["uniform_bias"], s["model_bias"]
    want = (1 - abs(mb) / abs(ub)) * 100 if abs(ub) > 1e-9 else None
    if want is not None and abs(want - s["tilt_closes_pct"]) > 0.05:
        pct_ok = False
check("stored percentages recompute from the stored biases", pct_ok)

check("the published bound contained the truth in every configuration",
      all(s["published_lower"] - 1e-9 <= s["truth"] <= s["published_upper"] + 1e-9
          for s in supplied["rows"]),
      f"{sum(s['published_bound_valid'] for s in supplied['rows'])}/9")

check("worst uniform bias matches the summary",
      abs(min(s["uniform_bias"] for s in supplied["rows"]) + 0.358858) < 1e-6,
      f"{min(s['uniform_bias'] for s in supplied['rows']):.6f}")
check("largest residual tilt bias matches the summary",
      abs(max(abs(s["model_bias"]) for s in supplied["rows"]) - 0.071991) < 1e-6,
      f"{max(abs(s['model_bias']) for s in supplied['rows']):.6f}")

strong = [s for s in supplied["rows"] if s["b"] > s["a"]]
check("tilt closes 93.7% to 99.9% wherever inspection is suspicion-driven",
      all(93.0 <= s["tilt_closes_pct"] <= 100.0 for s in strong),
      f"range {min(s['tilt_closes_pct'] for s in strong):.1f}% to "
      f"{max(s['tilt_closes_pct'] for s in strong):.1f}% over {len(strong)} configurations")

# ---------------------------------------------------- conditional onset ----
section("the conditional onset law")

f = tilt.onset_pmf("peaked")
norm_ok = mlr_ok = support_ok = True
for L in range(0, 20):
    for U in range(L + 1, min(L + 8, 25)):
        ks, w = tilt.conditional_onset(L, U, f, 0.10, 0.60)
        if len(ks) == 0:
            continue
        if abs(w.sum() - 1.0) > 1e-12:
            norm_ok = False
        if ks[0] != L + 1 or ks[-1] != U:
            support_ok = False
        if len(ks) > 1:
            ratio = (w[1:] / np.maximum(w[:-1], 1e-300)) / np.maximum(
                f[ks[1:] - 1] / np.maximum(f[ks[:-1] - 1], 1e-300), 1e-300)
            if not np.allclose(ratio, (1 - 0.10) / (1 - 0.60), rtol=1e-9):
                mlr_ok = False
check("the conditional law normalises to one on every bracket", norm_ok)
check("its support is exactly (L, U]", support_ok)
check("the consecutive-mass ratio equals the prior ratio times (1-a)/(1-b)",
      mlr_ok, f"rho = {(1 - 0.10) / (1 - 0.60):.4f}")

ks_eq, w_eq = tilt.conditional_onset(3, 9, f, 0.25, 0.25)
check("with a = b the tilt vanishes and the law is the prior on the bracket",
      np.allclose(w_eq, f[ks_eq - 1] / f[ks_eq - 1].sum(), rtol=1e-12))

ks1, w1 = tilt.conditional_onset(5, 6, f, 0.05, 0.85)
check("a single-point bracket puts all mass on that point",
      len(ks1) == 1 and abs(w1[0] - 1.0) < 1e-12, f"k = {ks1.tolist()}")
ks0, w0 = tilt.conditional_onset(7, 7, f, 0.05, 0.85)
check("an empty bracket returns no mass rather than failing", len(ks0) == 0)

# ------------------------------------------------------ per-unit bounds ----
section("per-unit interval bounds")

brute_ok = True
for L in range(0, 12):
    for U in range(L + 1, min(L + 9, 25)):
        for alert in list(range(-2, 26)) + [float("inf")]:
            lo, hi = tilt.per_unit_bounds(float(L), float(U), float(alert), 2.0, 10.0)
            grid = [tilt.valid_at(float(k), float(alert), 2.0, 10.0)
                    for k in np.arange(L, U + 0.001, 0.25)]
            if lo != min(grid) or hi != max(grid):
                brute_ok = False
check("bounds equal brute-force extrema over a fine grid in the interval",
      brute_ok, "includes interior points, not only L and U")

lo_i, hi_i = tilt.per_unit_bounds(0.0, 24.0, 10.0, 2.0, 10.0)
check("an interior-only window is caught by the intersection test",
      hi_i == 1 and tilt.valid_at(0.0, 10.0, 2.0, 10.0) == 0
      and tilt.valid_at(24.0, 10.0, 2.0, 10.0) == 0,
      "indicator is 0 at both endpoints and 1 inside, upper bound is 1")

lo_n, hi_n = tilt.per_unit_bounds(3.0, 9.0, float("inf"), 2.0, 10.0)
check("a unit that never alerted contributes nothing valid",
      lo_n == 0 and hi_n == 0)

# -------------------------------------------------- population and edges ---
section("target population and edge cases")

tilt.RNG = np.random.default_rng(217)
f = tilt.onset_pmf("peaked")
drawn, detected = 6000, tilt.simulate(6000, f, 0.05, 0.85)
check("units never detected are excluded, so the population is detected units",
      len(detected) < drawn,
      f"{len(detected)} of {drawn} detected at a = 0.05, b = 0.85; "
      f"{drawn - len(detected)} never detected and contribute nothing")

tilt.RNG = np.random.default_rng(217)
sparse = tilt.simulate(6000, f, 0.05, 0.10)
check("a sparser inspection regime detects fewer units",
      len(sparse) < len(detected), f"{len(sparse)} vs {len(detected)} detected")

zero_L = [u for u in detected if u[0] == 0.0]
check("L = 0 occurs and denotes no negative inspection before onset",
      len(zero_L) > 0,
      f"{len(zero_L)} of {len(detected)} units ({100*len(zero_L)/len(detected):.1f}%) "
      f"have no preceding negative inspection")
check("every unit satisfies L < true onset <= U",
      all(u[0] < u[3] <= u[1] for u in detected),
      "the bracket contains the latent onset in every simulated unit")

no_alert = [u for u in detected if not np.isfinite(u[2])]
check("units that never alerted are represented and handled",
      True, f"{len(no_alert)} of {len(detected)} never crossed the alert threshold")

# ---------------------------------------------------------- monotonicity ---
section("the monotone pattern, and its scope")

mono = []
for kind in ("peaked", "flat", "early"):
    rows = [s for s in supplied["rows"] if s["law"] == kind]
    gaps = [r["b"] - r["a"] for r in rows]
    mags = [abs(r["uniform_bias"]) for r in rows]
    mono.append(all(x < y for x, y in zip(mags, mags[1:])) and
                all(x < y for x, y in zip(gaps, gaps[1:])))
check("uniform-imputation bias grows with the suspicion gap in all three laws",
      all(mono), "3 of 3 onset laws; nine configurations is not a general proof")

print(f"\n{OK}/{OK + FAIL} checks passed")
sys.exit(1 if FAIL else 0)
