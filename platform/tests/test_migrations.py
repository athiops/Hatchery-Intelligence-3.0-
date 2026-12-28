"""The migrations must produce the schema the models declare.

A migration chain that drifts from the models is worse than none: the tests pass
against metadata-created tables while production runs on something else. These
tests run the chain and compare.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

from services.api.db.tables import Base

ROOT = Path(__file__).resolve().parents[1]


def _alembic(args: list[str], url: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, HI_DB_URL=url, PYTHONPATH=str(ROOT))
    return subprocess.run([sys.executable, "-m", "alembic", *args],
                          cwd=ROOT, env=env, capture_output=True, text=True)


@pytest.fixture()
def migrated(tmp_path):
    url = f"sqlite:///{tmp_path/'migrated.db'}"
    r = _alembic(["upgrade", "head"], url)
    assert r.returncode == 0, r.stderr
    return url


def test_the_chain_applies_from_empty(migrated):
    insp = inspect(create_engine(migrated))
    assert set(insp.get_table_names()) >= set(Base.metadata.tables) - {"alembic_version"}


def test_every_model_table_and_column_exists_after_migration(migrated):
    insp = inspect(create_engine(migrated))
    missing: list[str] = []
    for name, table in Base.metadata.tables.items():
        if name not in insp.get_table_names():
            missing.append(name)
            continue
        have = {c["name"] for c in insp.get_columns(name)}
        for col in table.columns:
            if col.name not in have:
                missing.append(f"{name}.{col.name}")
    assert not missing, f"the migration chain does not create: {missing}"


def test_the_declared_indexes_are_created(migrated):
    insp = inspect(create_engine(migrated))
    for table, index in [
        ("observation", "ix_observation_batch_variable_available"),
        ("observation", "ix_observation_available_at"),
        ("audit_event", "ix_audit_entity_event"),
        ("audit_event", "ix_audit_actor_event"),
        ("batch", "ix_batch_hatchery"),
    ]:
        names = {i["name"] for i in insp.get_indexes(table)}
        assert index in names, f"{index} missing on {table}: {sorted(names)}"


def test_autogenerate_detects_no_further_difference(migrated):
    """The real check: after applying the chain, asking Alembic what has changed
    must come back empty. A non-empty answer means the models and the migrations
    have diverged."""
    r = _alembic(["check"], migrated)
    assert r.returncode == 0, (
        "models and migrations have diverged:\n" + r.stdout + r.stderr)


def test_the_chain_downgrades_to_base(tmp_path):
    url = f"sqlite:///{tmp_path/'down.db'}"
    assert _alembic(["upgrade", "head"], url).returncode == 0
    r = _alembic(["downgrade", "base"], url)
    assert r.returncode == 0, r.stderr
    insp = inspect(create_engine(url))
    assert "observation" not in insp.get_table_names()


def test_migrations_refuse_to_run_without_an_explicit_database_url():
    env = {k: v for k, v in os.environ.items() if k != "HI_DB_URL"}
    env["PYTHONPATH"] = str(ROOT)
    r = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                       cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode != 0
    assert "HI_DB_URL" in r.stderr


def test_no_migration_file_contains_a_credential():
    for path in (ROOT / "migrations").rglob("*.py"):
        text = path.read_text()
        for token in ("password=", "://postgres:", "@localhost:5432", "secret"):
            assert token not in text.lower(), f"{path.name} appears to carry a credential"
    assert "sqlalchemy.url =" not in (ROOT / "alembic.ini").read_text()
