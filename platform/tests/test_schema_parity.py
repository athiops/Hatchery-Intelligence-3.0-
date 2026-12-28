"""Schema drift guard (audit 16.6).

packages/schema is the single source of both the Pydantic models and the SQL DDL.
A field added to one and not the other fails the build. DB-only columns are
allowed but must be declared here, so adding one is a deliberate act.
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from packages.schema import (
    Batch, ClinicalEpisode, FollowupWindow, Hatchery,
    IsolateSusceptibility, Observation,
)

DDL_PATH = os.path.join(os.path.dirname(__file__), "..", "packages", "schema", "ddl.sql")

MODEL_FOR_TABLE = {
    "hatchery": Hatchery,
    "batch": Batch,
    "observation": Observation,
    "clinical_episode": ClinicalEpisode,
    "isolate_susceptibility": IsolateSusceptibility,
    "followup_window": FollowupWindow,
}

# Columns that exist in the database but not on the API model, by design.
DB_ONLY = {
    "clinical_episode": {"diagnostic_method"},
    "isolate_susceptibility": set(),
    "batch": set(),
    "observation": set(),
    "hatchery": set(),
    "followup_window": set(),
}

_RESERVED = {
    "primary", "unique", "constraint", "check", "foreign", "create", "alter",
    "revoke", "references",
}


def _columns(table: str) -> set[str]:
    """Column definitions only.

    Column defs sit at exactly four spaces of indent; constraint continuations
    are indented further. Keying on that avoids reading 'OR' out of a multi-line
    CHECK clause as though it were a column.
    """
    sql = open(DDL_PATH).read()
    m = re.search(rf"CREATE TABLE {table} \((.*?)\n\);", sql, re.S)
    assert m, f"table {table} not found in ddl.sql"
    cols = set()
    for raw in m.group(1).splitlines():
        if not re.match(r"^ {4}\S", raw):
            continue
        line = raw.strip()
        if line.startswith("--"):
            continue
        name = line.split()[0].strip(",").lower()
        if name in _RESERVED:
            continue
        cols.add(name)
    return cols


@pytest.mark.parametrize("table", sorted(MODEL_FOR_TABLE))
def test_every_model_field_has_a_column(table):
    missing = set(MODEL_FOR_TABLE[table].model_fields) - _columns(table)
    assert not missing, f"{table}: model fields with no column: {sorted(missing)}"


@pytest.mark.parametrize("table", sorted(MODEL_FOR_TABLE))
def test_every_column_has_a_model_field_or_is_declared_db_only(table):
    extra = _columns(table) - set(MODEL_FOR_TABLE[table].model_fields) - DB_ONLY[table]
    assert not extra, f"{table}: columns with no model field: {sorted(extra)}"


def _sql_normalised() -> str:
    return re.sub(r"\s+", " ", open(DDL_PATH).read())


def test_the_two_timestamp_constraint_is_in_the_ddl():
    """The single schema decision that, got wrong, invalidates the study."""
    sql = _sql_normalised()
    assert "measured_at TIMESTAMPTZ NOT NULL" in sql
    assert "available_at TIMESTAMPTZ NOT NULL" in sql
    assert "CHECK (measured_at <= available_at)" in sql


def test_result_available_at_is_required_for_susceptibility():
    """Assertion L5 is unverifiable without it."""
    assert "result_available_at TIMESTAMPTZ NOT NULL" in _sql_normalised()


def test_a_raw_measurement_is_required_so_results_stay_reinterpretable():
    assert "CHECK (mic_value IS NOT NULL OR zone_mm IS NOT NULL)" in _sql_normalised()


def test_audit_table_is_append_only():
    assert "REVOKE UPDATE, DELETE ON audit_event FROM PUBLIC;" in _sql_normalised()
