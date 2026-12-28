"""Regressions for defects the end-to-end journey exposed.

Each test here corresponds to a bug that was present and is now fixed. They are
kept separate from the feature tests so that the record of what went wrong stays
legible.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from services.api.db import init_engine
from services.api.main import app

API = "/api/v1"
T0 = datetime(2027, 5, 2, 6, tzinfo=timezone.utc)
FEATURES = ("temperature_c", "salinity_ppt", "ph", "dissolved_oxygen_mg_l")


@pytest.fixture()
def client():
    init_engine("sqlite+pysqlite:///:memory:")
    with TestClient(app) as c:
        yield c


def _token(c, username, role, hatchery_id=None):
    r = c.post(f"{API}/auth/token",
               json={"username": username, "role": role, "hatchery_id": hatchery_id})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def steward(client):
    admin = _token(client, "admin", "administrator")
    client.post(f"{API}/hatcheries", json={"hatchery_id": "H1"}, headers=admin)
    tok = _token(client, "steward", "data_steward", "H1")
    client.post(f"{API}/batches",
                json={"batch_id": "B1", "hatchery_id": "H1", "tank_id": "T1"}, headers=tok)
    return tok


def _observation(client, headers, variable, value, measured, available, **kw):
    body = {"batch_id": "B1", "variable": variable, "value": value,
            "measured_at": measured.isoformat(), "available_at": available.isoformat()}
    body.update(kw)
    return client.post(f"{API}/observations", json=body, headers=headers)


def _upload(client, headers, rows):
    cols = client.get(f"{API}/ingest/templates/observation").json()["columns"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for r in rows:
        w.writerow([r.get(c, "") for c in cols])
    return client.post(
        f"{API}/ingest/upload",
        data={"hatchery_id": "H1", "kind": "observation", "declared_provenance": "real"},
        files={"file": ("obs.csv", buf.getvalue().encode(), "text/csv")},
        headers=headers)


# --- bug 1: a rejected row rolled back the rows accepted before it ---------

def test_the_accepted_count_equals_the_rows_actually_stored(client, steward):
    """A rejection used to call session.rollback(), discarding every row already
    accepted in the same file. The job then reported an acceptance count that no
    stored row supported."""
    good = {"batch_id": "B1", "variable": "temperature_c", "value": "29.0",
            "measured_at": T0.isoformat(),
            "available_at": (T0 + timedelta(hours=1)).isoformat()}
    good2 = dict(good, value="29.2",
                 measured_at=(T0 + timedelta(days=1)).isoformat(),
                 available_at=(T0 + timedelta(days=1, hours=1)).isoformat())
    bad = dict(good, value="29.4",
               measured_at=(T0 + timedelta(days=2)).isoformat(),
               available_at=(T0 + timedelta(days=1)).isoformat())  # available first

    r = _upload(client, steward, [good, good2, bad])
    assert r.status_code == 201
    job = r.json()
    assert (job["accepted"], job["rejected"]) == (2, 1)

    stored = client.get(f"{API}/observations", params={"batch_id": "B1"},
                        headers=steward).json()
    assert len(stored) == job["accepted"]


def test_a_rejection_does_not_discard_a_row_accepted_after_it(client, steward):
    bad = {"batch_id": "B1", "variable": "ph", "value": "not-a-number",
           "measured_at": T0.isoformat(),
           "available_at": (T0 + timedelta(hours=1)).isoformat()}
    good = dict(bad, value="8.1")
    r = _upload(client, steward, [bad, good])
    assert r.json()["accepted"] == 1
    assert len(client.get(f"{API}/observations", params={"batch_id": "B1"},
                          headers=steward).json()) == 1


# --- bug 2: rejection detail echoed SQL, and the reason was a class name ---

def test_rejection_reasons_are_stable_codes_not_exception_class_names(client, steward):
    r = _upload(client, steward, [{"batch_id": "B404", "variable": "ph", "value": "8.0",
                                   "measured_at": T0.isoformat(),
                                   "available_at": T0.isoformat()}])
    rej = r.json()["rejections"]
    assert len(rej) == 1
    assert rej[0]["reason"] == "constraint_violated"
    assert not rej[0]["reason"].endswith("Error")


def test_a_database_rejection_does_not_echo_the_statement_or_its_parameters(client, steward):
    r = _upload(client, steward, [{"batch_id": "B404", "variable": "ph", "value": "8.0",
                                   "measured_at": T0.isoformat(),
                                   "available_at": T0.isoformat()}])
    detail = r.json()["rejections"][0]["detail"]
    for leak in ("INSERT INTO", "[SQL:", "[parameters:", "sqlite3."):
        assert leak not in detail
    assert "does not exist" in detail


def test_the_two_job_views_use_the_same_field_names(client, steward):
    """The upload response and the job lookup described one object in two
    vocabularies, so a caller had to translate between them."""
    posted = _upload(client, steward, [
        {"batch_id": "B1", "variable": "ph", "value": "8.1",
         "measured_at": T0.isoformat(),
         "available_at": (T0 + timedelta(hours=1)).isoformat()}]).json()
    fetched = client.get(f"{API}/ingest/jobs/{posted['job_id']}", headers=steward).json()
    for field in ("accepted", "rejected", "rejections"):
        assert field in fetched
        assert fetched[field] == posted[field]


# --- bug 3: naive timestamps from SQLite raised at comparison time ---------

def test_evaluating_a_stored_batch_does_not_raise_on_timestamp_comparison(client, steward):
    """Timestamps read back from SQLite are naive, and comparing one with the
    request's aware decision instant raised a TypeError inside the engine."""
    for i, name in enumerate(FEATURES):
        m = T0 + timedelta(hours=i)
        assert _observation(client, steward, name, 1.0 + i, m,
                            m + timedelta(hours=1)).status_code == 201
    r = client.post(f"{API}/eligibility/evaluate-batch",
                    json={"endpoint": "early", "batch_id": "B1",
                          "decision_instant": (T0 + timedelta(days=1)).isoformat(),
                          "horizon_hours": 48},
                    headers=steward)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["checks"]["features_present"] is True
    assert body["checks"]["history_valid"] is True


def test_only_values_available_by_the_instant_are_used(client, steward):
    m = T0
    _observation(client, steward, "temperature_c", 29.0, m, m + timedelta(hours=1))
    # a later reading whose result lands after the decision instant
    _observation(client, steward, "temperature_c", 31.0, m + timedelta(hours=2),
                 m + timedelta(days=5))
    r = client.post(f"{API}/eligibility/evaluate-batch",
                    json={"endpoint": "early", "batch_id": "B1",
                          "decision_instant": (m + timedelta(days=1)).isoformat()},
                    headers=steward)
    assert r.json()["features_used"]["temperature_c"] == 29.0


def test_a_check_after_the_first_failure_is_not_reported_as_a_pass(client, steward):
    r = client.post(f"{API}/eligibility/evaluate-batch",
                    json={"endpoint": "early", "batch_id": "B1",
                          "decision_instant": T0.isoformat()},
                    headers=steward)
    checks = r.json()["checks"]
    assert checks["features_present"] is False
    assert checks["history_valid"] is None
    assert checks["prospective"] is None


# --- bug 4: the audit list omitted the recorded state ----------------------

def test_the_audit_list_returns_the_recorded_state(client, steward):
    admin = _token(client, "admin2", "administrator")
    events = client.get(f"{API}/audit/events", headers=admin).json()
    assert events
    created = [e for e in events if e["entity"] == "batch"]
    assert created and created[0]["after"], "an event without its state is not an audit record"


def test_an_abstention_is_logged_with_its_gate(client, steward):
    admin = _token(client, "admin3", "administrator")
    for i, name in enumerate(FEATURES):
        m = T0 + timedelta(hours=i)
        _observation(client, steward, name, 1.0 + i, m, m + timedelta(hours=1))
    r = client.post(f"{API}/decision/score-batch",
                    json={"endpoint": "early", "batch_id": "B1",
                          "decision_instant": (T0 + timedelta(days=1)).isoformat()},
                    headers=steward)
    assert r.json()["outcome"] == "abstained"
    events = client.get(f"{API}/audit/events", params={"entity": "decision"},
                        headers=admin).json()
    abstentions = [e for e in events if e["action"] == "abstain"]
    assert abstentions
    assert abstentions[0]["after"]["gate"] == "A"
    assert abstentions[0]["after"]["resolves_if"]


def test_an_operator_cannot_read_the_audit_log(client, steward):
    op = _token(client, "op9", "hatchery_operator", "H1")
    assert client.get(f"{API}/audit/events", headers=op).status_code == 403


def test_no_route_can_modify_an_audit_event(client, steward):
    admin = _token(client, "admin4", "administrator")
    for method in ("delete", "put", "patch"):
        r = getattr(client, method)(f"{API}/audit/events", headers=admin)
        assert r.status_code in (404, 405)
