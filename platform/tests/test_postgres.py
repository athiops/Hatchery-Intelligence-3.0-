"""The same contracts, exercised against PostgreSQL.

SQLite accepts things PostgreSQL refuses, and ignores some constraints the
production engine enforces. These tests run only when HI_TEST_PG_URL points at a
real PostgreSQL; they are skipped otherwise, and the skip is reported rather than
counted as a pass.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

PG_URL = os.environ.get("HI_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="HI_TEST_PG_URL is not set")

API = "/api/v1"
T0 = datetime(2027, 7, 1, 6, tzinfo=timezone.utc)
FEATURES = ("temperature_c", "salinity_ppt", "ph", "dissolved_oxygen_mg_l")


@pytest.fixture()
def client(monkeypatch):
    from services.api.db import init_engine
    from services.api.db.tables import Base
    from services.api.main import app
    engine = create_engine(PG_URL)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    # The app re-initialises the engine on startup from the environment, so the
    # environment is what has to point at PostgreSQL. Setting it only on the
    # session object would leave the app talking to its default database, which
    # is exactly the misconfiguration these tests exist to catch.
    monkeypatch.setenv("HI_DB_URL", PG_URL)
    init_engine(PG_URL)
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


def test_the_timestamp_check_constraint_is_enforced_by_postgres(client, steward):
    engine = create_engine(PG_URL)
    with engine.begin() as conn:
        with pytest.raises(Exception) as exc:
            conn.execute(text(
                "INSERT INTO observation (observation_id, batch_id, variable, value, "
                "measured_at, available_at, below_detection, provenance) VALUES "
                "('x', 'B1', 'ph', 8.0, '2027-07-02 06:00+00', '2027-07-01 06:00+00', "
                "false, 'real')"))
        assert "obs_timestamps_ordered" in str(exc.value)


def test_a_null_value_without_below_detection_is_refused_by_postgres(client, steward):
    engine = create_engine(PG_URL)
    with engine.begin() as conn:
        with pytest.raises(Exception) as exc:
            conn.execute(text(
                "INSERT INTO observation (observation_id, batch_id, variable, value, "
                "measured_at, available_at, below_detection, provenance) VALUES "
                "('y', 'B1', 'ph', NULL, '2027-07-01 06:00+00', '2027-07-01 07:00+00', "
                "false, 'real')"))
        assert "obs_null_value_explained" in str(exc.value)


def test_an_undeclared_provenance_is_refused_by_postgres(client, steward):
    engine = create_engine(PG_URL)
    with engine.begin() as conn:
        with pytest.raises(Exception) as exc:
            conn.execute(text(
                "INSERT INTO observation (observation_id, batch_id, variable, value, "
                "measured_at, available_at, below_detection, provenance) VALUES "
                "('z', 'B1', 'ph', 8.0, '2027-07-01 06:00+00', '2027-07-01 07:00+00', "
                "false, 'assumed')"))
        assert "obs_provenance" in str(exc.value)


def test_timestamps_survive_the_round_trip_with_their_zone(client, steward):
    m = T0
    r = client.post(f"{API}/observations",
                    json={"batch_id": "B1", "variable": "ph", "value": 8.1,
                          "measured_at": m.isoformat(),
                          "available_at": (m + timedelta(hours=1)).isoformat()},
                    headers=steward)
    assert r.status_code == 201
    row = client.get(f"{API}/observations", params={"batch_id": "B1"},
                     headers=steward).json()[0]
    assert row["measured_at"].startswith("2027-07-01T06:00")
    assert "+00:00" in row["measured_at"] or row["measured_at"].endswith("Z")


def test_eligibility_on_postgres_matches_the_sqlite_behaviour(client, steward):
    for i, name in enumerate(FEATURES):
        m = T0 + timedelta(hours=i)
        client.post(f"{API}/observations",
                    json={"batch_id": "B1", "variable": name, "value": 1.0 + i,
                          "measured_at": m.isoformat(),
                          "available_at": (m + timedelta(hours=1)).isoformat()},
                    headers=steward)
    r = client.post(f"{API}/eligibility/evaluate-batch",
                    json={"endpoint": "early", "batch_id": "B1",
                          "decision_instant": (T0 + timedelta(days=1)).isoformat()},
                    headers=steward)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["checks"]["features_present"] is True
    assert body["checks"]["history_valid"] is True
    assert body["verdict"] == "no_resolvable_label"


def test_a_scoring_request_on_postgres_still_abstains(client, steward):
    for i, name in enumerate(FEATURES):
        m = T0 + timedelta(hours=i)
        client.post(f"{API}/observations",
                    json={"batch_id": "B1", "variable": name, "value": 1.0 + i,
                          "measured_at": m.isoformat(),
                          "available_at": (m + timedelta(hours=1)).isoformat()},
                    headers=steward)
    r = client.post(f"{API}/decision/score-batch",
                    json={"endpoint": "early", "batch_id": "B1",
                          "decision_instant": (T0 + timedelta(days=1)).isoformat()},
                    headers=steward)
    body = r.json()
    assert body["outcome"] == "abstained"
    assert body["gate"] == "A"
    assert body["model_version"] is None


def test_the_hot_read_uses_the_declared_index(client, steward):
    """An index that exists but is not chosen has bought nothing, so the planner's
    own answer is the evidence. The table is loaded with the cardinality the index
    was designed for: many batches and several variables, which is what makes the
    leading columns selective."""
    owner = create_engine(PG_URL)
    admin = _token(client, "admin_idx", "administrator")
    with owner.begin() as conn:
        rows = []
        for b in range(40):
            conn.execute(text(
                "INSERT INTO batch (batch_id, hatchery_id, tank_id, provenance) "
                f"VALUES ('BK{b}', 'H1', 'T{b}', 'real')"))
            for v in FEATURES:
                for i in range(30):
                    rows.append(
                        f"('o{b}_{v}_{i}', 'BK{b}', '{v}', 29.0, "
                        f"'2027-07-01 06:00+00'::timestamptz + interval '{i} hours', "
                        f"'2027-07-01 07:00+00'::timestamptz + interval '{i} hours', "
                        "false, 'real')")
        for chunk in range(0, len(rows), 500):
            conn.execute(text(
                "INSERT INTO observation (observation_id, batch_id, variable, value, "
                "measured_at, available_at, below_detection, provenance) VALUES "
                + ", ".join(rows[chunk:chunk + 500])))
        conn.execute(text("ANALYZE observation"))
        plan = conn.execute(text(
            "EXPLAIN SELECT * FROM observation WHERE batch_id = 'BK7' "
            "AND variable = 'temperature_c' AND available_at <= '2027-07-10 00:00+00' "
            "ORDER BY available_at DESC LIMIT 1")).scalars().all()
    assert len(rows) == 40 * len(FEATURES) * 30
    assert any("ix_observation_batch_variable_available" in line for line in plan), \
        "the planner did not choose the composite index:\n" + "\n".join(plan)
    assert not any("Seq Scan" in line for line in plan), "\n".join(plan)


def test_audit_update_and_delete_are_revoked_for_an_unprivileged_role(client, steward):
    """The DDL revokes UPDATE and DELETE on audit_event from PUBLIC. The table's
    owner keeps those rights, so the revoke is only meaningful when checked as a
    non-owner, which is what the application role is."""
    owner = create_engine(PG_URL)
    with owner.begin() as conn:
        conn.execute(text("REVOKE UPDATE, DELETE ON audit_event FROM PUBLIC"))
        conn.execute(text("DROP ROLE IF EXISTS hi_app_test"))
        conn.execute(text("CREATE ROLE hi_app_test LOGIN"))
        conn.execute(text("GRANT SELECT, INSERT ON audit_event TO hi_app_test"))
        conn.execute(text("INSERT INTO audit_event (actor, action, entity, entity_id, "
                          "occurred_at) VALUES ('t', 'create', 'batch', 'B1', now())"))
    # Build the unprivileged URL by replacing the username, not by string
    # substitution on the URL: a URL whose owner is not literally "hi" would
    # otherwise leave this connecting as the owner, which can never be refused
    # and would turn the whole test into a silent pass.
    _app_url = make_url(PG_URL).set(username="hi_app_test", password=None)
    assert _app_url.username == "hi_app_test"
    assert make_url(PG_URL).username != "hi_app_test", (
        "PG_URL must not already be the unprivileged role")
    app_engine = create_engine(_app_url)
    try:
        for statement in ("UPDATE audit_event SET actor = 'forged'",
                          "DELETE FROM audit_event"):
            # Each attempt gets its own connection: a refused statement aborts the
            # transaction it was in, so reusing one would mask the second refusal.
            with app_engine.connect() as conn:
                with pytest.raises(Exception) as exc:
                    conn.execute(text(statement))
                assert "permission denied" in str(exc.value).lower(), statement
        with app_engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM audit_event")).scalar() >= 1
    finally:
        with owner.begin() as conn:
            conn.execute(text("REVOKE ALL ON audit_event FROM hi_app_test"))
            conn.execute(text("DROP ROLE IF EXISTS hi_app_test"))


def test_the_index_set_on_postgres_matches_what_the_models_declare(client):
    insp = inspect(create_engine(PG_URL))
    names = {i["name"] for i in insp.get_indexes("observation")}
    assert "ix_observation_batch_variable_available" in names
    assert {i["name"] for i in insp.get_indexes("audit_event")} >= {
        "ix_audit_entity_event", "ix_audit_actor_event"}


def test_the_migration_chain_leaves_the_audit_log_append_only(tmp_path):
    """The DDL revokes UPDATE and DELETE on audit_event; the migration chain
    must do the same, because a deployment is built by `alembic upgrade head`
    and not by running the DDL file.

    Note what the REVOKE does and does not do: on a freshly created table
    PostgreSQL grants nothing to PUBLIC, so the statement is defensive rather
    than load-bearing. What actually keeps the log append-only is that the
    application role is not the table owner and holds only SELECT and INSERT,
    which `test_audit_update_and_delete_are_revoked_for_an_unprivileged_role`
    establishes. This test pins the migration-applied state so the two cannot
    drift apart again.
    """
    import subprocess, os
    url = make_url(PG_URL)
    db = f"hi_migcheck_{os.getpid()}"
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        may_create = c.execute(text(
            "SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user"
        )).scalar()
        if not may_create:
            admin.dispose()
            pytest.skip(
                f"the test role {url.username!r} lacks CREATEDB, so the migration "
                "chain cannot be applied to a scratch database. Grant CREATEDB to "
                "run this check; it is reported as skipped, never as passed."
            )
        c.execute(text(f'DROP DATABASE IF EXISTS {db}'))
        c.execute(text(f'CREATE DATABASE {db}'))
    try:
        env = {**os.environ, "HI_DB_URL": str(url.set(database=db))}
        r = subprocess.run(["python3", "-m", "alembic", "upgrade", "head"],
                           capture_output=True, text=True, env=env,
                           cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        assert r.returncode == 0, r.stderr
        eng = create_engine(url.set(database=db))
        with eng.connect() as c:
            tables = inspect(eng).get_table_names()
            assert "audit_event" in tables
            for priv in ("UPDATE", "DELETE"):
                granted = c.execute(text(
                    "SELECT has_table_privilege('public','audit_event',:p)"),
                    {"p": priv}).scalar()
                assert granted is False, f"PUBLIC still holds {priv} on audit_event"
        eng.dispose()
    finally:
        with admin.connect() as c:
            c.execute(text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = :d"), {"d": db})
            c.execute(text(f'DROP DATABASE IF EXISTS {db}'))
        admin.dispose()
