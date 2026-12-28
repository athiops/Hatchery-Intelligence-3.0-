"""The transport-level controls, tested as a client meets them."""
from __future__ import annotations

import json
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.api.db import init_engine, resolve_db_url
from services.api.main import app
from services.api.middleware.hardening import (
    JsonLogFormatter, RateLimiter, RequestContextMiddleware, SecurityHeadersMiddleware,
)

API = "/api/v1"


@pytest.fixture()
def client():
    init_engine("sqlite+pysqlite:///:memory:")
    with TestClient(app) as c:
        yield c


def test_every_response_carries_the_security_headers(client):
    r = client.get(f"{API}/health")
    for header in ("content-security-policy", "x-content-type-options",
                   "x-frame-options", "referrer-policy", "cache-control"):
        assert header in r.headers, header
    assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_hsts_is_only_sent_in_production(client, monkeypatch):
    assert "strict-transport-security" not in client.get(f"{API}/health").headers
    monkeypatch.setenv("HI_ENV", "production")
    assert "strict-transport-security" in client.get(f"{API}/health").headers


def test_a_request_id_is_returned_and_an_incoming_one_is_honoured(client):
    assert client.get(f"{API}/health").headers.get("x-request-id")
    r = client.get(f"{API}/health", headers={"x-request-id": "abc123"})
    assert r.headers["x-request-id"] == "abc123"


def test_the_access_log_is_one_json_object_per_line_without_the_token(caplog):
    record = logging.LogRecord("hatchery.access", logging.INFO, __file__, 1,
                               "request", (), None)
    record.context = {"request_id": "r1", "status": 200,
                      "authorization": "Bearer super-secret-value"}
    line = JsonLogFormatter().format(record)
    payload = json.loads(line)
    assert payload["status"] == 200
    assert payload["authorization"] == "[redacted]"
    assert "super-secret-value" not in line


def test_the_log_records_the_route_template_not_the_populated_path():
    """An identifier in a path is data about a hatchery; the route template is not."""
    import services.api.middleware.hardening as h
    records: list[logging.LogRecord] = []
    handler = logging.Handler()
    handler.emit = records.append  # type: ignore[method-assign]
    h.LOGGER.addHandler(handler)
    try:
        init_engine("sqlite+pysqlite:///:memory:")
        with TestClient(app) as c:
            c.get(f"{API}/ingest/templates/observation")
    finally:
        h.LOGGER.removeHandler(handler)
    routes = [r.context["route"] for r in records if hasattr(r, "context")
              and "route" in r.context]
    assert any("{kind}" in route for route in routes), routes


def _limited_app(limit: int) -> FastAPI:
    small = FastAPI()

    @small.get("/ping")
    def ping() -> dict[str, str]:
        return {"ok": "yes"}

    @small.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    small.add_middleware(SecurityHeadersMiddleware)
    small.add_middleware(RequestContextMiddleware)
    small.add_middleware(RateLimiter, limit=limit, window_seconds=60.0)
    return small


def test_the_rate_limiter_refuses_past_the_limit_and_says_when_to_retry():
    c = TestClient(_limited_app(3))
    for _ in range(3):
        assert c.get("/ping").status_code == 200
    r = c.get("/ping")
    assert r.status_code == 429
    assert r.headers["retry-after"]
    body = r.json()
    assert body["limit"] == 3 and body["retry_after_seconds"] >= 1


def test_the_remaining_allowance_is_reported():
    c = TestClient(_limited_app(5))
    first = c.get("/ping")
    assert first.headers["x-ratelimit-limit"] == "5"
    assert int(first.headers["x-ratelimit-remaining"]) == 4


def test_health_is_exempt_so_a_probe_cannot_be_locked_out():
    c = TestClient(_limited_app(2))
    for _ in range(10):
        assert c.get("/api/v1/health").status_code == 200


def test_distinct_callers_get_distinct_allowances():
    c = TestClient(_limited_app(2))
    for _ in range(2):
        assert c.get("/ping", headers={"authorization": "Bearer one"}).status_code == 200
    assert c.get("/ping", headers={"authorization": "Bearer one"}).status_code == 429
    assert c.get("/ping", headers={"authorization": "Bearer two"}).status_code == 200


# --- configuration guards -------------------------------------------------

def test_production_refuses_to_start_on_an_in_memory_database(monkeypatch):
    monkeypatch.delenv("HI_DB_URL", raising=False)
    monkeypatch.delenv("HATCHERY_DB_URL", raising=False)
    monkeypatch.setenv("HI_ENV", "production")
    with pytest.raises(RuntimeError) as exc:
        resolve_db_url()
    assert "HI_DB_URL" in str(exc.value)


def test_the_canonical_name_wins_over_the_legacy_one(monkeypatch):
    monkeypatch.setenv("HI_DB_URL", "sqlite:///canonical.db")
    monkeypatch.setenv("HATCHERY_DB_URL", "sqlite:///legacy.db")
    assert resolve_db_url() == "sqlite:///canonical.db"


def test_the_legacy_name_is_still_read(monkeypatch):
    monkeypatch.delenv("HI_DB_URL", raising=False)
    monkeypatch.setenv("HATCHERY_DB_URL", "sqlite:///legacy.db")
    assert resolve_db_url() == "sqlite:///legacy.db"


# --- JWT secret guards -----------------------------------------------------

def test_production_refuses_an_unset_jwt_secret(monkeypatch):
    from services.api.auth import resolve_jwt_secret
    monkeypatch.delenv("HI_JWT_SECRET", raising=False)
    monkeypatch.delenv("HATCHERY_JWT_SECRET", raising=False)
    monkeypatch.setenv("HI_ENV", "production")
    with pytest.raises(RuntimeError) as exc:
        resolve_jwt_secret()
    assert "HI_JWT_SECRET" in str(exc.value)


def test_production_refuses_the_development_key(monkeypatch):
    from services.api.auth import _DEV_SECRET, resolve_jwt_secret
    monkeypatch.setenv("HI_JWT_SECRET", _DEV_SECRET)
    monkeypatch.setenv("HI_ENV", "production")
    with pytest.raises(RuntimeError) as exc:
        resolve_jwt_secret()
    assert "development JWT key" in str(exc.value)


def test_production_refuses_a_short_secret(monkeypatch):
    from services.api.auth import resolve_jwt_secret
    monkeypatch.setenv("HI_JWT_SECRET", "too-short")
    monkeypatch.setenv("HI_ENV", "production")
    with pytest.raises(RuntimeError) as exc:
        resolve_jwt_secret()
    assert "32 bytes" in str(exc.value)


def test_the_canonical_jwt_name_wins_over_the_legacy_one(monkeypatch):
    from services.api.auth import resolve_jwt_secret
    monkeypatch.delenv("HI_ENV", raising=False)
    monkeypatch.setenv("HI_JWT_SECRET", "canonical-secret-value-long-enough-for-hs256")
    monkeypatch.setenv("HATCHERY_JWT_SECRET", "legacy-secret-value-long-enough-for-hs256")
    assert resolve_jwt_secret().startswith("canonical")


def test_development_still_starts_without_a_secret(monkeypatch):
    from services.api.auth import _DEV_SECRET, resolve_jwt_secret
    monkeypatch.delenv("HI_JWT_SECRET", raising=False)
    monkeypatch.delenv("HATCHERY_JWT_SECRET", raising=False)
    monkeypatch.setenv("HI_ENV", "development")
    assert resolve_jwt_secret() == _DEV_SECRET


# --- the development token issuer must not run in production ---------------

def test_the_dev_token_issuer_is_refused_in_production(monkeypatch, tmp_path):
    """`POST /auth/token` mints a token for whatever role the caller asks for,
    with no authentication of its own. That is fine in development and is a
    privilege-escalation hole anywhere else: any caller could request an
    administrator token and read every tenant.

    A comment saying "development only" does not stop it running in production,
    so the guard has to be executable and has to be tested.
    """
    from fastapi.testclient import TestClient
    monkeypatch.setenv("HI_ENV", "production")
    monkeypatch.setenv("HI_DB_URL", f"sqlite+pysqlite:///{tmp_path/'p.db'}")
    monkeypatch.setenv("HI_JWT_SECRET", "a-real-production-secret-of-at-least-32-bytes")
    import importlib
    from services.api import auth as auth_mod
    importlib.reload(auth_mod)
    from services.api.main import app
    with TestClient(app) as c:
        r = c.post("/api/v1/auth/token",
                   json={"username": "attacker", "role": "administrator"})
    assert r.status_code == 404, r.text
    assert "identity provider" in r.json()["detail"]
    assert "access_token" not in r.text


def test_the_dev_token_issuer_works_outside_production(monkeypatch, tmp_path):
    """The guard must not break development, or it will be removed."""
    from fastapi.testclient import TestClient
    monkeypatch.setenv("HI_ENV", "development")
    monkeypatch.setenv("HI_DB_URL", f"sqlite+pysqlite:///{tmp_path/'d.db'}")
    import importlib
    from services.api import auth as auth_mod
    importlib.reload(auth_mod)
    from services.api.main import app
    with TestClient(app) as c:
        r = c.post("/api/v1/auth/token",
                   json={"username": "dev", "role": "administrator"})
    assert r.status_code == 200, r.text
    assert r.json()["access_token"]
