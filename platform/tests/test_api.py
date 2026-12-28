"""API integration tests over real HTTP via the ASGI transport.

These exercise the endpoints as a client does, including auth, tenancy, ingestion
rejections and the abstention contract.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from services.api.db import init_engine
from services.api.main import app

API = "/api/v1"
T0 = datetime(2027, 3, 14, 8, tzinfo=timezone.utc)


@pytest.fixture()
def client():
    init_engine("sqlite+pysqlite:///:memory:")
    with TestClient(app) as c:
        yield c


def _token(c, username, role, hatchery_id=None):
    r = c.post(f"{API}/auth/token",
               json={"username": username, "role": role, "hatchery_id": hatchery_id})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def admin(client):
    return _token(client, "admin", "administrator")


@pytest.fixture()
def operator(client, admin):
    client.post(f"{API}/hatcheries", json={"hatchery_id": "H1"}, headers=admin)
    client.post(f"{API}/hatcheries", json={"hatchery_id": "H2"}, headers=admin)
    return _token(client, "op1", "hatchery_operator", "H1")


# --- auth and tenancy ------------------------------------------------------

def test_health_needs_no_auth(client):
    assert client.get(f"{API}/health").json()["status"] == "ok"


def test_protected_endpoint_rejects_missing_token(client):
    assert client.get(f"{API}/batches", params={"hatchery_id": "H1"}).status_code == 401


def test_operator_cannot_create_a_hatchery(client, operator):
    r = client.post(f"{API}/hatcheries", json={"hatchery_id": "H9"}, headers=operator)
    assert r.status_code == 403


def test_operator_cannot_read_another_hatcherys_batches(client, operator):
    r = client.get(f"{API}/batches", params={"hatchery_id": "H2"}, headers=operator)
    assert r.status_code == 403


def test_operator_can_read_its_own(client, operator):
    r = client.get(f"{API}/batches", params={"hatchery_id": "H1"}, headers=operator)
    assert r.status_code == 200


# --- ingestion -------------------------------------------------------------

def _upload(client, headers, csv_text, kind="observation", prov="real"):
    return client.post(
        f"{API}/ingest/upload",
        data={"hatchery_id": "H1", "kind": kind, "declared_provenance": prov},
        files={"file": ("data.csv", csv_text.encode(), "text/csv")},
        headers=headers)


def test_ingestion_accepts_valid_rows_and_rejects_bad_ones_with_reasons(client, operator):
    client.post(f"{API}/batches",
                json={"batch_id": "B1", "hatchery_id": "H1", "tank_id": "T1"},
                headers=operator)
    csv_text = (
        "batch_id,variable,value,unit,measured_at,available_at,below_detection,method\n"
        f"B1,ph,7.9,pH,{(T0-timedelta(hours=2)).isoformat()},{(T0-timedelta(hours=1)).isoformat()},false,probe\n"
        # reversed timestamps
        f"B1,ph,7.8,pH,{T0.isoformat()},{(T0-timedelta(hours=1)).isoformat()},false,probe\n"
        # null value with no explanation
        f"B1,ph,,pH,{(T0-timedelta(hours=2)).isoformat()},{(T0-timedelta(hours=1)).isoformat()},false,probe\n"
        # naive timestamp, no offset
        "B1,ph,7.7,pH,2027-03-14T06:00:00,2027-03-14T07:00:00,false,probe\n"
    )
    r = _upload(client, operator, csv_text)
    assert r.status_code == 201
    body = r.json()
    assert body["accepted"] == 1
    assert body["rejected"] == 3
    reasons = " ".join(x["detail"] for x in body["rejections"])
    assert "available_at precedes measured_at" in reasons
    assert "below_detection" in reasons
    assert "timezone offset" in reasons
    # every rejection names its row
    assert [x["row"] for x in body["rejections"]] == [3, 4, 5]


def test_a_file_missing_required_columns_is_refused_whole(client, operator):
    r = _upload(client, operator, "batch_id,variable\nB1,ph\n")
    assert r.status_code == 422
    assert "missing required columns" in r.json()["detail"]


def test_declared_provenance_is_recorded_on_the_job(client, operator):
    client.post(f"{API}/batches",
                json={"batch_id": "B2", "hatchery_id": "H1", "tank_id": "T2"},
                headers=operator)
    csv_text = (
        "batch_id,variable,value,unit,measured_at,available_at,below_detection,method\n"
        f"B2,ph,7.9,pH,{(T0-timedelta(hours=2)).isoformat()},{(T0-timedelta(hours=1)).isoformat()},false,probe\n"
    )
    job_id = _upload(client, operator, csv_text, prov="synthetic").json()["job_id"]
    job = client.get(f"{API}/ingest/jobs/{job_id}", headers=operator).json()
    assert job["declared_provenance"] == "synthetic"
    assert len(job["file_sha256"]) == 64


def test_ingest_template_is_downloadable(client):
    r = client.get(f"{API}/ingest/templates/observation")
    assert "measured_at" in r.json()["columns"]
    assert "available_at" in r.json()["columns"]


# --- the abstention contract ----------------------------------------------

def _opportunity(**kw):
    base = dict(
        opportunity_id="OPP-1", hatchery_id="H1", batch_id="B1",
        decision_instant=T0.isoformat(),
        features={"temperature_c": 29.1, "salinity_ppt": 32.0,
                  "ph": 7.9, "dissolved_oxygen_mg_l": 5.4},
        feature_measured_at=(T0 - timedelta(hours=3)).isoformat(),
        feature_available_at=(T0 - timedelta(hours=1)).isoformat(),
        followup_until=(T0 + timedelta(hours=72)).isoformat(),
        provenance="real")
    base.update(kw)
    return base


def test_system_status_states_plainly_that_scoring_is_off(client):
    body = client.get(f"{API}/system/status").json()
    assert body["scoring_enabled"] is False
    assert body["first_unmet_condition"] == "a1_model_on_real_linked_episodes"
    assert "abstains" in body["statement"]


def test_scoring_abstains_at_gate_a_and_never_returns_a_probability(client, operator):
    r = client.post(f"{API}/decision/score",
                    json={"opportunity": _opportunity(), "endpoint": "early"},
                    headers=operator)
    assert r.status_code == 200
    body = r.json()
    assert body["outcome"] == "abstained"
    assert body["gate"] == "A"
    assert body["reason"] == "no_validated_model"
    assert body["resolves_if"]
    assert "probability" not in body       # an abstention is not zero risk
    assert body["model_version"] is None


def test_an_eligible_record_still_abstains_because_no_model_exists(client, operator):
    r = client.post(f"{API}/eligibility/evaluate",
                    json=_opportunity(), params={"endpoint": "early"}, headers=operator)
    assert r.json()["eligible"] is True          # the record itself is fine
    s = client.post(f"{API}/decision/score",
                    json={"opportunity": _opportunity(), "endpoint": "early"},
                    headers=operator).json()
    assert s["outcome"] == "abstained"           # the system still says nothing


def test_eligibility_reports_an_actionable_reason_for_a_late_feature(client, operator):
    op = _opportunity(feature_available_at=(T0 + timedelta(hours=1)).isoformat())
    r = client.post(f"{API}/eligibility/evaluate", json=op,
                    params={"endpoint": "early"}, headers=operator)
    body = r.json()
    assert body["eligible"] is False
    assert body["verdict"] == "feature_unavailable_at_decision_instant"


def test_no_endpoint_mentions_diagnosis_treatment_or_dose(client):
    spec = client.get("/openapi.json").json()
    text = str(spec).lower()
    for forbidden in ("diagnosis", "prescribe", "dosage", "treatment_recommendation"):
        assert forbidden not in text, f"API surface exposes '{forbidden}'"


# --- audit -----------------------------------------------------------------

def test_every_mutation_is_audited(client, admin, operator):
    client.post(f"{API}/batches",
                json={"batch_id": "B7", "hatchery_id": "H1", "tank_id": "T7"},
                headers=operator)
    events = client.get(f"{API}/audit/events", headers=admin).json()
    actions = {(e["entity"], e["action"]) for e in events}
    assert ("hatchery", "create") in actions
    assert ("batch", "create") in actions


def test_the_api_exposes_no_way_to_delete_an_audit_event(client):
    spec = client.get("/openapi.json").json()
    audit_paths = [p for p in spec["paths"] if "audit" in p]
    for p in audit_paths:
        assert set(spec["paths"][p]) <= {"get"}, f"{p} offers a mutating method"


# --- L11 exposed over the API ----------------------------------------------

def _windows():
    return [
        {"batch_id": "B-long", "hatchery_id": "H1", "decision_instant": "2026-01-02T00:00:00+00:00"},
        {"batch_id": "B-long", "hatchery_id": "H1", "decision_instant": "2026-01-25T00:00:00+00:00"},
        {"batch_id": "B-early", "hatchery_id": "H1", "decision_instant": "2026-01-03T00:00:00+00:00"},
    ]


def test_check_partition_refuses_a_batch_that_spans_the_cut(client, admin):
    r = client.post(f"{API}/eligibility/check-partition", headers=admin,
                    json={"cut": "2026-01-20T00:00:00+00:00", "gap_days": 7,
                          "windows": _windows()})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["assertion"] == "L11"
    assert body["clean"] is False
    assert [v["batch_id"] for v in body["violations"]] == ["B-long"]
    assert body["remedy"]
    assert body["anchored_assignment"]["B-long"] == "train"


def test_check_partition_accepts_a_clean_split(client, admin):
    w = [x for x in _windows() if x["batch_id"] == "B-early"]
    r = client.post(f"{API}/eligibility/check-partition", headers=admin,
                    json={"cut": "2026-01-20T00:00:00+00:00", "windows": w})
    assert r.status_code == 200, r.text
    assert r.json()["clean"] is True
    assert r.json()["violations"] == []


def test_check_partition_rejects_a_malformed_window(client, admin):
    r = client.post(f"{API}/eligibility/check-partition", headers=admin,
                    json={"cut": "2026-01-20T00:00:00+00:00",
                          "windows": [{"batch_id": "B"}]})
    assert r.status_code == 422


# --- stored-batch outcome assembly -----------------------------------------
# Previously the assembled opportunity carried features only, so a stored-batch
# request could never resolve a label: it failed for a reason that was an
# artefact of the assembly rather than of the data.

def _seed_batch(client, tok, t0):
    client.post(f"{API}/batches",
                json={"batch_id": "BX", "hatchery_id": "H1", "tank_id": "T9"}, headers=tok)
    for h in (24, 18, 12, 6, 0):
        at = (t0 - timedelta(hours=h)).isoformat()
        for name, val in (("temperature_c", 29.0), ("salinity_ppt", 30.0),
                          ("ph", 8.0), ("dissolved_oxygen_mg_l", 6.0)):
            client.post(f"{API}/observations", headers=tok, json={
                "batch_id": "BX", "variable": name, "value": val,
                "unit": "x", "measured_at": at, "available_at": at})


def test_stored_batch_assembly_resolves_a_label_from_an_episode(client, operator, admin):
    t0 = T0
    _seed_batch(client, operator, t0)
    r = client.post(f"{API}/episodes", headers=admin, json={
        "episode_id": "E1", "batch_id": "BX",
        "first_sign_at": (t0 + timedelta(hours=10)).isoformat(),
        "confirmed_at": (t0 + timedelta(hours=20)).isoformat(),
        "review_at": (t0 + timedelta(hours=30)).isoformat(),
    })
    assert r.status_code == 201, r.text
    r = client.post(f"{API}/eligibility/evaluate-batch", headers=operator, json={
        "endpoint": "early", "batch_id": "BX",
        "decision_instant": t0.isoformat(), "horizon_hours": 48})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["eligible"] is True, body
    assert body["label"] == 1.0, body


def test_stored_batch_assembly_resolves_a_control_from_a_followup_window(client, operator, admin):
    t0 = T0
    _seed_batch(client, operator, t0)
    r = client.post(f"{API}/followup-windows", headers=admin, json={
        "batch_id": "BX", "window_start": (t0 - timedelta(hours=24)).isoformat(),
        "window_end": (t0 + timedelta(hours=72)).isoformat(), "signs_observed": False})
    assert r.status_code == 201, r.text
    r = client.post(f"{API}/eligibility/evaluate-batch", headers=operator, json={
        "endpoint": "early", "batch_id": "BX",
        "decision_instant": t0.isoformat(), "horizon_hours": 48})
    assert r.status_code == 200, r.text
    assert r.json()["eligible"] is True, r.json()
    assert r.json()["label"] == 0.0, r.json()


def test_a_batch_with_no_outcome_record_is_not_silently_a_control(client, operator):
    """Absence of an episode is absence of evidence, not a negative label."""
    _seed_batch(client, operator, T0)
    r = client.post(f"{API}/eligibility/evaluate-batch", headers=operator, json={
        "endpoint": "early", "batch_id": "BX",
        "decision_instant": T0.isoformat(), "horizon_hours": 48})
    assert r.status_code == 200, r.text
    assert r.json()["eligible"] is False
    assert r.json()["verdict"] == "no_resolvable_label"


def test_an_episode_confirmed_before_onset_is_refused_at_the_door(client, operator, admin):
    _seed_batch(client, operator, T0)
    r = client.post(f"{API}/episodes", headers=admin, json={
        "episode_id": "E2", "batch_id": "BX",
        "first_sign_at": (T0 + timedelta(hours=20)).isoformat(),
        "confirmed_at": (T0 + timedelta(hours=10)).isoformat()})
    assert r.status_code == 422, r.text


def test_the_registered_candidate_is_never_readable_as_a_vibriosis_model(client):
    """A trained candidate must not quietly become a disease model.

    The survival candidate exists and is listed. This asserts that listing it
    opens nothing: scoring stays off, every lifecycle stage stays unmet, and the
    entry marks itself as neither a vibriosis model nor usable as one.
    """
    body = client.get(f"{API}/models").json()
    assert body["scoring_enabled"] is False
    assert "No validated vibriosis model" in body["reason"]
    assert all(not s["satisfied"] for s in body["lifecycle"])
    assert body["models"], "the trained candidate should be disclosed, not hidden"
    for m in body["models"]:
        assert m["is_vibriosis_model"] is False
        assert m["may_be_used_for_vibriosis"] is False
        assert m["target"] != "vibriosis"
        assert m["status"].startswith("candidate")


def test_the_candidates_reported_accuracy_is_the_external_one_not_the_flattering_one(client):
    """The entry must not report only the within-study figure.

    The within-study MAE is roughly half the across-study MAE. Reporting the
    former alone would overstate the model by a factor of two, so both are
    required to be present and the external one must be the worse of the two.
    """
    m = client.get(f"{API}/models").json()["models"][0]
    v = m["validation"]
    assert "within_study" in v and "leave_one_study_out" in v
    assert v["leave_one_study_out"]["mae"] > v["within_study"]["mae"]
    assert v["leave_one_study_out"]["r2"] < 0.1
    assert "mean_baseline_leave_one_study_out" in v
    assert v["residual_interval_pp"][1] - v["residual_interval_pp"][0] > 50


def test_the_registry_restates_no_figure_the_artefact_does_not_hold(client):
    """Every served figure must come from the trained artefact, not from the code.

    The registry and the surface endpoint are built from one file. This asserts
    that the headline figures the registry reports are exactly the ones in that
    file, so the two cannot drift and no number can be hand-written into either.
    """
    from services.api.main import survival_artefact
    a = survival_artefact()
    assert a is not None, "the candidate artefact should ship with the service"
    v = client.get(f"{API}/models").json()["models"][0]["validation"]
    truth = a["validation"]
    assert v["within_study"]["mae"] == truth["task1_within_study"][v["within_study"]["estimator"]]["mae"]
    assert (v["leave_one_study_out"]["mae"]
            == truth["task1_leave_one_study_out"][v["leave_one_study_out"]["estimator"]]["mae"])
    assert v["residual_interval_pp"] == a["interval_pp"]
    assert v["all_estimators"] == truth


def test_the_surface_endpoint_never_serves_a_prediction_without_its_error(client):
    """A grid of predictions must arrive with the record of how wrong it is."""
    s = client.get(f"{API}/models/survival/surface").json()
    assert s["predictions"] and s["validation"] and s["interval_pp"]
    assert s["is_vibriosis_model"] is False
    assert s["scoring_enabled"] is False
    assert "not vibriosis" in s["caveat"]
    assert s["target"] == "survival_percentage"


def test_the_surface_offers_no_combination_the_training_data_lacks(client):
    """A served grid point must correspond to real observations.

    The cross product of day, stage and treatment is far larger than the set
    of combinations the sources actually contain. Serving the difference would
    be extrapolation presented as prediction, so the surface must withhold it.
    """
    from services.api.main import survival_artefact
    a = survival_artefact()
    s = client.get(f"{API}/models/survival/surface").json()
    full = len(a["days"]) * len(a["stages"]) * len(a["treatments"])
    assert a["grid_is_observed_only"] is True
    assert len(s["predictions"]) == a["combinations_served"] < full
    for key in s["predictions"]:
        day, stage, treat = key.split("|")
        assert stage in a["stages"] and treat in a["treatments"]
        assert int(day) in a["days"]


def test_a_duplicate_batch_is_a_client_error_not_a_server_error(client, admin):
    """A repeated create must not surface as a 500.

    The hatchery endpoint already answered 409 for this; the batch endpoint let
    the unique constraint raise, so a client mistake was reported as a server
    fault. Found by the end-to-end journey on its second run against one
    database, which is the only way this shows up.
    """
    client.post(f"{API}/hatcheries",
                json={"hatchery_id": "HDUP", "region": "r", "provenance": "real"},
                headers=admin)
    body = {"batch_id": "BDUP", "hatchery_id": "HDUP", "tank_id": "T1", "provenance": "real"}
    first = client.post(f"{API}/batches", json=body, headers=admin)
    assert first.status_code in (200, 201), first.text
    second = client.post(f"{API}/batches", json=body, headers=admin)
    assert second.status_code == 409, second.text
    assert "already exists" in second.json()["detail"]


def _practice(**kw):
    base = {"name": "src", "feature_history": False, "inspection_times": False,
            "inspection_rule": "unknown", "probe_fraction": 0.0,
            "onset_time": False, "detection_time": False, "linkage": False}
    base.update(kw)
    return base


def test_identification_reports_the_regime_a_recording_practice_permits(client, admin):
    """Suspicion-driven inspection with a bracket gives the partial regime."""
    r = client.post(f"{API}/inspection/identification", headers=admin, json={
        "practice": _practice(feature_history=True, linkage=True, inspection_times=True,
                              inspection_rule="suspicion", detection_time=True)})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["regime"] == "partial"
    assert "suspicion" in b["reason"]
    assert "probe" in b["remedy"]
    assert b["serves_prediction"] is False


def test_identification_separates_no_bound_from_a_wide_bound(client, admin):
    """Recording only positives must be reported as none, not as a wide interval.

    A wide bound still says something; no bound says nothing. Collapsing the two
    would let an absent interval read as a cautious one.
    """
    r = client.post(f"{API}/inspection/identification", headers=admin, json={
        "practice": _practice(feature_history=True, linkage=True,
                              inspection_rule="suspicion", detection_time=True)})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["regime"] == "none"
    assert "cannot even be bounded" in b["reason"]


def test_identification_recognises_a_state_independent_probe(client, admin):
    r = client.post(f"{API}/inspection/identification", headers=admin, json={
        "practice": _practice(feature_history=True, linkage=True, inspection_times=True,
                              inspection_rule="mixed", probe_fraction=0.2,
                              detection_time=True)})
    assert r.json()["regime"] == "point"


def test_identification_attaches_the_degeneracy_caveat_to_any_bound(client, admin):
    """A served bound must carry the finding that its plug-in form is degenerate."""
    r = client.post(f"{API}/inspection/identification", headers=admin, json={
        "practice": _practice(feature_history=True, linkage=True, inspection_times=True,
                              inspection_rule="suspicion", detection_time=True),
        "detection_pmf": [0.0, 0.1, 0.3, 0.3, 0.2, 0.1], "t": 1, "horizon": 2})
    hr = r.json()["horizon_risk"]
    assert hr["lower"] <= hr["upper"]
    assert "degenerate" in hr["caveat"]
    assert "naive_detection_as_onset" in hr


def test_identification_rejects_a_malformed_detection_pmf(client, admin):
    for bad in ([0.0, 0.0, 0.0], [0.5, -0.2, 0.7]):
        r = client.post(f"{API}/inspection/identification", headers=admin, json={
            "practice": _practice(feature_history=True, linkage=True,
                                  inspection_times=True, inspection_rule="suspicion",
                                  detection_time=True),
            "detection_pmf": bad})
        assert r.status_code == 422, (bad, r.status_code)


def test_identification_requires_a_privileged_role(client, operator):
    r = client.post(f"{API}/inspection/identification", headers=operator, json={
        "practice": _practice()})
    assert r.status_code == 403
