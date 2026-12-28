# Traceability: manuscript assertions → implementation → tests

Every assertion in Table 2 of the manuscript, where it is enforced, and what
tests cover it. Built by reading the code, not the documentation.

This document exists because the two numbering schemes had diverged. The audit's
internal numbering and the manuscript's Table 2 used the same letter and
different meanings: a test named `L3` checked batch separation while manuscript
L3 is history-window coverage; a test named `L10` checked seed determinism while
manuscript L10 is duplicate rejection. Anyone auditing the suite against Table 2
would have drawn the wrong conclusion about what was covered. Test names now
follow the manuscript.

## Enforcement status

| Assertion (Table 2) | Enforced in | Verdict on failure | Tests |
|---|---|---|---|
| **L1** Every required feature has a value available at or before t | `EligibilityEngine._features_present` | `feature_missing` | `test_L1_every_required_feature_has_a_value_available_by_t`, `test_L1_blanking_a_feature_makes_the_record_ineligible` |
| **L2** No value used became available only after t | `EligibilityEngine._history_valid` | `feature_unavailable_at_decision_instant` | `test_L1_every_required_feature_has_a_value_available_by_t` (asserts the full ordering) |
| **L3** The history window is covered with no gap beyond tolerance | `EligibilityEngine.history_coverage` | `history_window_not_covered` | `test_L3_*` (six cases) |
| **L4** Onset is absent, or strictly after t | `EligibilityEngine._prospective` | `onset_at_or_before_decision_instant` | covered by cohort assertions |
| **L5** The outcome resolves within H, or censoring is recorded | `evaluate_early` label resolution | `no_resolvable_label` | covered by cohort assertions |
| **L6** Onset is known or explicitly censored, never assumed absent | `evaluate_early` control branch (requires `followup_until`) | `no_resolvable_label` | covered by cohort assertions |
| **L7** Confirmation does not precede onset | `evaluate_mdr` | `confirmation_precedes_onset` | covered by cohort assertions |
| **L8** Review does not precede confirmation | `evaluate_mdr` | `review_precedes_confirmation` | covered by cohort assertions |
| **L9** The resistance result became readable only after review | `evaluate_mdr` | `result_available_at_or_before_review` | `test_L9_resistance_result_strictly_after_review` |
| **L10** One decision opportunity per batch per instant | `evaluate_cohort` | raises `ValueError` | `test_L10_duplicate_opportunities_are_rejected_not_merged` |
| **L11** No batch contributes to more than one partition | `batch_split_violations`, `anchor_split_by_batch`, `POST /eligibility/check-partition` | reported, never silently corrected | `test_L11_*` (six cases), 3 API tests, 6 end-to-end checks |
| **L12** A training record's label was knowable by the training cut | `EligibilityEngine._label_is_knowable_by_cut`, used by both `evaluate` and `admissible_for_training` | `label_known_after_training_cut` | `test_L12_*` (six cases) |

## Caveats a reader should not have to find for themselves

**L3 is evaluated only when configured.** `history_coverage` returns `None` —
meaning *unverified*, never *passed* — when the deployment has declared no window
and gap tolerance, or when the record carries no observation timestamps. The
engine will not invent a coverage policy. `POST /eligibility/evaluate-batch`
populates the timestamps from stored observations; a caller supplying a bare
`DecisionOpportunity` to `POST /eligibility/evaluate` may not.

**L2 is enforced as part of the ordering check.** `_history_valid` tests
`measured ≤ available ≤ t` in one place, which is L1's availability requirement
and L2's together. There is no separate L2 code path.

**L4–L8 have no dedicated unit test.** They are enforced in the engine and are
exercised through the cohort-level assertions over the simulated cohort, which
reaches every verdict. A dedicated boundary test for each would be better and is
recorded here as a gap rather than implied by the count.

**The three-gate order is A → C → B,** not A → B → C. The conjunction is
identical; the order is deliberate, so a suspended system does not emit
per-record reasons implying it would otherwise have scored.

## Tests that are not numbered assertions

| Test | What it establishes |
|---|---|
| `test_M1_permuting_the_outcome_label_does_not_change_predictions` | Metamorphic: the scorer does not read the label |
| `test_M2_permuting_hatchery_identity_does_not_change_predictions` | Metamorphic: the scorer does not read site identity |
| `test_R1_pipeline_is_deterministic_from_the_recorded_seed` | Reproducibility |
| `test_R2_a_different_seed_produces_a_different_cohort` | The seed is actually used |

## Section 11: the survival candidate

Section 11 reports a model that was trained and failed external validation.
Its figures are produced by `modelling/` in the manuscript project and checked
by `verify/verify_all.py`; the platform serves the same artefact, so the paper
and the product cannot disagree about what the model does.

| Assertion (Section 11) | Produced by | Checked by | Enforced in the platform |
|---|---|---|---|
| 231 rows pooled from 4 sources, 172 fitted over 118 units | `modelling/build_dataset.py` | `survival_pooled_rows`, `survival_fitted_rows`, `survival_units`, `survival_four_sources_two_fitted` | `trained_on` in `GET /models` |
| Within-study R² 0.710, MAE 9.88 pp | `modelling/train_survival.py` | `survival_within_gb` | `validation.within_study` |
| Leave-one-study-out R² 0.012, MAE 19.09 pp | `modelling/train_survival.py` | `survival_across_gb` | `validation.leave_one_study_out` |
| Lowest held-out MAE is the random forest, 18.79 pp | `modelling/train_survival.py` | `survival_lowest_across_mae_is_random_forest` | `validation.leave_one_study_out.estimator` |
| Highest held-out R² is ridge, 0.286 — the metrics disagree | `modelling/train_survival.py` | `survival_highest_across_r2_is_ridge` | `validation.all_estimators` |
| No estimator beats the baseline by more than 2.42 pp | `modelling/train_survival.py` | `survival_max_gain_on_baseline_is_2_42pp` | `mean_baseline_leave_one_study_out` |
| Overstatement is 1.9× on MAE and 59× on R² | `modelling/train_survival.py` | `survival_overstatement_ratios` | both figures returned together |
| Residual interval −13.0 to +47.1 pp | `modelling/export_for_ui.py` | `survival_residual_interval` | `interval_pp`, drawn by the interface |
| The derived label is predictable at 0.946 accuracy and is circular | `modelling/train_survival.py` | `derived_label_accuracy_is_circular` | `validation.task2_label_leakage`, disclosed not hidden |
| Only observed combinations are served | `modelling/export_for_ui.py` | `survival_grid_serves_only_observed_combinations` | `test_the_surface_offers_no_combination_the_training_data_lacks` |
| The candidate is not a vibriosis model | — | `no_survival_model_is_a_vibriosis_model` | `test_the_registered_candidate_is_never_readable_as_a_vibriosis_model` |

### What listing a candidate does not change

Gate A is shut on all six conditions and `scoring_enabled` is `false`. Two
tests assert that this holds with a candidate registered:
`test_the_registered_candidate_is_never_readable_as_a_vibriosis_model` and
`test_the_candidates_reported_accuracy_is_the_external_one_not_the_flattering_one`.
The end-to-end journey asserts the same against a live server.
