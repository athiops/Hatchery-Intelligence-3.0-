"""Tests for the Milestone 3 research modules."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from research.extraction.ha2023 import (
    AGENT_CODES, extract, validate_against_publication,
)
from research.ood.detectors import MahalanobisDetector, RangeCheckDetector
from research.ood.shifts import SHIFTS, apply_shift
from research.benchmark.survival import build_cases, evaluate, analyse, load, V1_REPORTED
from research.registry import manifest

def _v1_root() -> Path:
    """Locate the audited Version 1 tree.

    These paths used to be absolute to one machine, so for anyone else the seven
    tests below skipped with "Version 1 data not mounted" and the suite looked
    complete at a smaller total. HI_V1_ROOT now names the tree, and two
    conventional locations are tried before giving up.
    """
    import os
    env = os.environ.get("HI_V1_ROOT")
    here = Path(__file__).resolve().parent.parent
    for c in ([Path(env)] if env else []) + [
        here.parent / "v1_upload" / "extracted",
        here.parent / "proj_b",
        Path("/home/claude/proj_b"),
    ]:
        if (c / "data" / "catalog.json").exists() or (c / "data" / "processed").is_dir():
            return c
    return Path("/nonexistent-v1-root")


V1 = _v1_root()
HA_DOCX = str(V1 / "data/raw/vietnam_2023/jwas12945-sup-0001-tables.docx")
SURVIVAL = str(V1 / "data/processed/peerj_daily_survival.jsonl")
_has_ha = Path(HA_DOCX).exists()
_has_surv = Path(SURVIVAL).exists()


# --- Ha 2023 extraction ----------------------------------------------------

@pytest.mark.skipif(not _has_ha, reason="Version 1 source file not mounted")
def test_extraction_yields_isolate_level_rows_not_counts():
    rows, rep = extract(HA_DOCX)
    assert rep["isolates"] == 34                      # matches the published count
    assert rep["isolate_agent_rows"] == 34 * 12
    assert not rep["unparsed_cells"]                  # every cell parsed
    assert all(r.zone_mm >= 0 for r in rows)
    assert {r.interpretation for r in rows} <= {"R", "I", "S"}


@pytest.mark.skipif(not _has_ha, reason="Version 1 source file not mounted")
def test_every_agent_maps_to_a_declared_class():
    rows, _ = extract(HA_DOCX)
    for r in rows:
        assert AGENT_CODES[r.agent_code][1] == r.antimicrobial_class


@pytest.mark.skipif(not _has_ha, reason="Version 1 source file not mounted")
def test_extraction_reproduces_the_published_percentages_it_can():
    """Seven of nine published figures reproduce exactly.

    Two do not and are recorded as unresolved, not adjusted away: flumequine
    sensitivity (91.2% extracted against 71% published) and the distinct-phenotype
    count (25 against 27 under five reasonable definitions).
    """
    rows, _ = extract(HA_DOCX)
    v = validate_against_publication(rows)
    assert v["passed"] == 7
    failed = {c["claim"] for c in v["checks"] if not c["match"]}
    assert failed == {"flumequine %S", "distinct resistance phenotypes"}


@pytest.mark.skipif(not _has_ha, reason="Version 1 source file not mounted")
def test_provenance_is_published_not_real():
    rows, _ = extract(HA_DOCX)
    assert all(r.as_dict()["provenance"] == "imported_published" for r in rows)


# --- OOD -------------------------------------------------------------------

def test_mahalanobis_separates_a_shifted_sample():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(300, 5))
    det = MahalanobisDetector().fit(X)
    assert det.score(X + 3.0).mean() > det.score(X).mean()


def test_a_univariate_range_check_cannot_see_a_correlation_break():
    """The designed blind spot, asserted so it stays visible in the paper."""
    rng = np.random.default_rng(1)
    A = rng.normal(size=(5, 5))
    X = rng.multivariate_normal(np.zeros(5), A @ A.T, size=600)
    broken = apply_shift("correlation_break", X, np.random.default_rng(2), 1.0)
    det = RangeCheckDetector().fit(X[:300])
    # marginals are preserved, so almost nothing falls outside the observed range
    assert det.score(broken).mean() < 0.5 * det.score(X[:300] + 3.0).mean()


@pytest.mark.parametrize("shift", sorted(SHIFTS))
def test_every_shift_is_deterministic_under_its_seed(shift):
    rng = np.random.default_rng(3)
    X = rng.normal(size=(100, 4))
    a = apply_shift(shift, X, np.random.default_rng(9), 1.0)
    b = apply_shift(shift, X, np.random.default_rng(9), 1.0)
    assert np.array_equal(a, b)


# --- corrected benchmark ---------------------------------------------------

@pytest.mark.skipif(not _has_surv, reason="Version 1 data not mounted")
def test_corrected_benchmark_reproduces_version_1_before_correcting_it():
    cases, exc = build_cases(load(SURVIVAL))
    preds, no_train = evaluate(cases)
    r = analyse(preds)
    assert len(cases) == V1_REPORTED["eligible"]
    assert no_train == V1_REPORTED["baseline_only"]
    assert sum(exc.values()) == V1_REPORTED["excluded"]
    assert abs(r["summary"]["persistence"]["macro_mae_pp"] - 8.905) < 0.01
    assert abs(r["summary"]["ridge_fixed"]["macro_mae_pp"] - 9.936) < 0.01


@pytest.mark.skipif(not _has_surv, reason="Version 1 data not mounted")
def test_drift_beats_ridge_in_every_tank_and_ridge_vs_persistence_is_undecidable():
    cases, _ = build_cases(load(SURVIVAL))
    preds, _ = evaluate(cases)
    c = analyse(preds)["comparisons"]
    assert c["drift_last_step - ridge_fixed"]["tanks_favouring_first"] == "6/6"
    assert c["drift_last_step - ridge_fixed"]["ci95"][1] < 0
    # the comparison Version 1 reported as a finding cannot be made
    lo, hi = c["ridge_fixed - persistence"]["ci95"]
    assert lo < 0 < hi


@pytest.mark.skipif(not _has_surv, reason="Version 1 data not mounted")
def test_the_regime_split_is_what_drives_the_error():
    cases, _ = build_cases(load(SURVIVAL))
    preds, _ = evaluate(cases)
    s = analyse(preds)["summary"]
    gap = (s["persistence"]["mae_by_regime"]["without_antibiotic"]
           - s["persistence"]["mae_by_regime"]["with_antibiotic"])
    assert gap > 9     # persistence fails badly in one regime only
    drift_gap = (s["drift_last_step"]["mae_by_regime"]["without_antibiotic"]
                 - s["drift_last_step"]["mae_by_regime"]["with_antibiotic"])
    assert drift_gap < 2


# --- registry --------------------------------------------------------------

def test_manifest_records_hashes_seed_and_environment(tmp_path):
    f = tmp_path / "input.csv"
    f.write_text("a,b\n1,2\n")
    m = manifest(config_id="demo", seed=42, inputs=[f], metrics={"auc": 0.7})
    assert m["seed"] == 42
    assert len(m["input_hashes"][str(f)]) == 64
    assert m["environment"]["python"]
    assert m["scope"] == "SYNTHETIC SOFTWARE EVALUATION"


def test_manifest_records_a_missing_input_as_null_rather_than_omitting_it(tmp_path):
    m = manifest(config_id="demo", seed=1, inputs=[tmp_path / "absent.csv"])
    assert list(m["input_hashes"].values()) == [None]
