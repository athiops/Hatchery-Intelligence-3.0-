# Milestone 3 — research module results

All results below are **completed experiments on existing assets**. None of them is
evidence about vibriosis prediction in a hatchery, and none depends on a partnership.
Result files are in `experiments/results/`.

## 1. Ha 2023 susceptibility extraction — real isolate-level data

`research/extraction/ha2023.py` · result: `experiments/results/ha2023_extraction.json`

Extracted from the supplementary tables of [Ha et al. 2023](https://doi.org/10.1111/jwas.12945):
**34 isolates × 12 agents = 408 isolate-agent rows, zero unparsed cells.** Each row
carries a zone diameter in mm and a published interpretation (R/I/S).

This matters because audit section 11 showed the project's Ecuador table stores
resistance *counts*, from which MDR cannot be assigned. These rows have agent
identities, so MDR is assignable — the first real susceptibility data in the project
that supports the Module 7 pipeline.

### Validation against the published abstract: 7 of 9 figures reproduce exactly

| Claim | Published | Extracted | |
|---|---:|---:|---|
| isolates | 34 | 34 | match |
| ceftazidime %R | 100 | 100.00 | match |
| amoxicillin %R | 97.06 | 97.06 | match |
| colistin %R | 74 | 73.53 | match |
| erythromycin %R | 65 | 64.71 | match |
| doxycycline %S | 94 | 94.12 | match |
| florfenicol %S | 74 | 73.53 | match |
| **flumequine %S** | **71** | **91.18** | **unresolved** |
| **distinct resistance phenotypes** | **27** | **25** | **unresolved** |

**Two discrepancies are recorded, not adjusted away.** Flumequine sensitivity
extracts at 31/34 = 91.2% against a published 71%; no other agent in the table is
near 71% (florfenicol, at 73.5%, already accounts for the published 74%). The
distinct-phenotype count reaches 25 under five reasonable definitions — resistant
set, non-susceptible set, resistant-vs-rest pattern, non-susceptible pattern — and 31
under the full R/I/S pattern. None gives 27. Both require the published main text to
resolve and are flagged as open questions, not errors in either direction.

### MDR on real data

All 34 isolates are MDR under both conventions (≥1 agent in ≥3 classes, Magnusson
2012). The conventions differ in severity, not in classification:

| Rule | MDR | Class-count distribution |
|---|---:|---|
| resistant only | 34/34 | 3:9, 4:7, 5:12, 6:3, 7:3 |
| resistant or intermediate | 34/34 | 4:5, 5:4, 6:7, 7:10, 8:6, 9:2 |

Worth noting against audit section 11: in the Ecuador data the resistant-only versus
resistant-plus-intermediate choice **doubled** the count meeting a three-agent
threshold, from 5 of 20 to 10 of 20. Here it changes no classification at all,
because every isolate already resists three or more classes. The sensitivity analysis
is load-bearing in one dataset and inert in the other, which is precisely why it has
to be reported rather than chosen.

**Limits.** Grow-out ponds, not a hatchery. Already-symptomatic shrimp, so no
pre-onset interval. No infection endpoint. The supplement does not state its
breakpoint standard or version, so interpretations are carried as published.
Provenance is `imported_published` on every row.

## 2. Out-of-distribution detection under controlled synthetic shift

`research/ood/` · result: `experiments/results/ood_experiment.json`
30 seeds × 4 detectors × 7 shift types × 3 strengths. Threshold at the 95th
percentile of reference scores, so the expected benign flag rate is 0.05.

Median AUROC at shift strength 1.0:

| Shift | Mahalanobis | kNN distance | Isolation Forest | Univariate range |
|---|---:|---:|---:|---:|
| covariate variance | **0.938** | 0.929 | 0.924 | 0.780 |
| covariate mean | **0.888** | 0.868 | 0.833 | 0.570 |
| measurement noise | **0.836** | 0.817 | 0.790 | 0.596 |
| correlation break | 0.615 | 0.603 | 0.546 | 0.501 |
| single feature | 0.585 | 0.570 | 0.575 | 0.510 |
| quantisation | 0.543 | 0.533 | 0.538 | 0.507 |
| *seasonal (benign)* | *0.715* | *0.691* | *0.682* | *0.541* |

**Two negative results, both of which bear on whether gate B3 is worth having.**

Subtle shifts are nearly invisible. A single drifting variable (0.585), a broken
correlation structure with marginals preserved (0.615) and a coarsened sensor (0.543)
are all close to chance for every detector. The univariate range check sits at 0.501
on correlation break by construction — but the multivariate detectors barely beat it.

The best detector is also the worst false alarmer. Mahalanobis flags **30%** of benign
seasonal variation against an expected 5%, six times the nominal rate. Audit section
15.3 set the rejection criterion for H3 as "a false-alarm rate so high under ordinary
seasonal variation that gate C would fire continuously", and on this synthetic model
of seasonality that is what happens. The honest reading is that a season of reference
data must be inside the training distribution before any threshold is set, and that
per-site recalibration may be the better response to hatchery drift than detection.

**Limits.** Entirely synthetic. The reference is multivariate normal with a random
covariance; real hatchery variables are skewed and bounded. Shift strengths are in
units of the reference standard deviation and have no physical meaning. Nothing here
demonstrates performance on real hatchery data.

## 3. Corrected Version 1 survival benchmark

`research/benchmark/survival.py` · result: `experiments/results/corrected_benchmark.json`

Version 1 is reproduced exactly first — 45 eligible windows, 39 paired, 6
baseline-only, 3 excluded, persistence 8.905 pp and ridge 9.936 pp macro MAE — so the
correction is visibly a correction.

| Model | Macro MAE (pp) | Bias (pp) | MAE with antibiotic | MAE without |
|---|---:|---:|---:|---:|
| **drift (last observed step)** | **5.012** | +0.52 | 4.18 | 5.83 |
| ridge + regime covariate | 8.276 | −0.76 | 8.23 | 8.64 |
| persistence (V1 baseline) | 8.905 | +9.01 | 3.82 | 13.94 |
| ridge, fixed α (V1 model) | 9.936 | −2.10 | 11.02 | 9.20 |

| Comparison | Diff (pp) | 95% CI | Tanks | Exact sign p |
|---|---:|---|---:|---:|
| ridge − persistence | +1.031 | [−3.77, +5.82] | 3/6 | 1.000 |
| drift − ridge | −4.924 | [−6.97, −2.85] | 6/6 | 0.031 |
| ridge+regime − ridge | −1.660 | [−2.48, −0.86] | 6/6 | 0.031 |

**Why drift wins, which the brief asked to investigate.** The six tanks are two
regimes. Three given antibiotic lose about 3 pp a day; three without lose their entire
population by day 9, about 11 pp a day. Persistence predicts no change, so it is
near-perfect on the slow tanks (3.82 pp) and badly wrong on the fast ones (13.94 pp) —
a 10.1 pp gap, and a +9.01 pp bias, because survival only falls and "tomorrow equals
today" cannot fall. Ridge, fitted across a pool of both regimes, splits the difference
and is worse than either. Drift carries the last observed change forward, which is the
dominant signal in both regimes, and its regime gap is 1.65 pp.

The comparison Version 1 reported as a finding — persistence beats ridge — **cannot be
made**: its interval spans zero and it wins in exactly 3 of 6 tanks. Intervals here
are a cluster bootstrap over 6 tanks, which audit 14.5 showed is indicative only below
8 clusters, so the exact sign test is the stronger statement.

## 4. Thousand-seed simulation

`research/simulation/seed_sweep.py` · results: `seed_sweep_1000.json`, `_raw.json`

| Metric | V1 (seed 217) | Mean over 1,000 | SD | 95% range | V1 percentile |
|---|---:|---:|---:|---|---:|
| early / later AUC | 0.7319 | 0.7070 | 0.019 | [0.671, 0.743] | 90.5 |
| early / held-site AUC | 0.6796 | 0.7070 | 0.019 | [0.668, 0.742] | 6.9 |
| mdr / later AUC | 0.7383 | 0.7166 | 0.035 | [0.646, 0.786] | 73.1 |
| mdr / held-site AUC | 0.6598 | 0.7164 | 0.030 | [0.656, 0.775] | 3.7 |

Apparent site-transfer gap (later − held-site):

| Endpoint | V1 gap | Mean | 95% range | V1 percentile | P(gap ≤ 0) |
|---|---:|---:|---|---:|---:|
| early | **+0.0523** | **+0.0000** | [−0.054, +0.052] | 97.6 | 0.511 |
| mdr | **+0.0786** | **+0.0002** | [−0.092, +0.099] | 95.0 | 0.493 |

The generator applies site only as a prevalence shift — `0.08*(site−4)` on event
probability — leaving the feature-to-outcome relationship identical everywhere, so the
expected gap is exactly zero. Over 1,000 seeds it is +0.0000 and +0.0002, and roughly
half of all seeds show the held-out sites scoring *better*. Version 1's apparent gap
sits at the 97.6th and 95.0th percentiles. It is noise, and reading it as domain shift
would be an error.

## 5. Experiment registry

`research/registry.py`. Every run writes a manifest carrying input SHA-256 hashes, the
seed, the Python and package versions, the platform and the git commit, persisted to
`experiment_run`. A missing input is recorded as `null` rather than omitted, so an
incomplete manifest is visible rather than silent.
