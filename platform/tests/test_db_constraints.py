"""The database rejects violations; the application does not merely catch them."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from services.api.db import init_engine, get_session
from services.api.db.tables import Batch, Hatchery, IsolateSusceptibility, Observation

T0 = datetime(2027, 3, 14, 8, tzinfo=timezone.utc)


@pytest.fixture()
def session():
    init_engine("sqlite+pysqlite:///:memory:")
    s = get_session()
    s.add(Hatchery(hatchery_id="H1", provenance="real"))
    s.add(Batch(batch_id="B1", hatchery_id="H1", tank_id="T1", provenance="real"))
    s.commit()
    yield s
    s.close()


def _obs(**kw):
    base = dict(observation_id="o", batch_id="B1", variable="ph", value=7.9,
                measured_at=T0 - timedelta(hours=2), available_at=T0 - timedelta(hours=1),
                provenance="real")
    base.update(kw)
    return Observation(**base)


def test_reversed_timestamps_are_rejected_by_the_database(session):
    session.add(_obs(observation_id="o1", measured_at=T0, available_at=T0 - timedelta(hours=1)))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_a_null_value_must_be_explained(session):
    session.add(_obs(observation_id="o2", value=None, below_detection=False))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_a_censored_value_is_accepted_and_is_not_a_zero(session):
    session.add(_obs(observation_id="o3", value=None, below_detection=True))
    session.commit()
    row = session.get(Observation, "o3")
    assert row.value is None and row.below_detection is True


def test_provenance_is_constrained(session):
    session.add(_obs(observation_id="o4", provenance="definitely_real"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_susceptibility_requires_a_raw_measurement(session):
    session.add(IsolateSusceptibility(
        isolate_id="I1", agent="ceftazidime", antimicrobial_class="cephalosporins",
        interpretation="R", mic_value=None, zone_mm=None,
        breakpoint_standard="CLSI M45", breakpoint_version="3rd",
        result_available_at=T0, provenance="real"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_batch_identity_is_unique(session):
    session.add(Batch(batch_id="B2", hatchery_id="H1", tank_id="T1",
                      stock_date=None, provenance="real"))
    session.commit()  # NULL stock_date does not collide in SQL semantics
    session.add(Batch(batch_id="B3", hatchery_id="H1", tank_id="T9",
                      stock_date=T0, provenance="real"))
    session.commit()
    session.add(Batch(batch_id="B4", hatchery_id="H1", tank_id="T9",
                      stock_date=T0, provenance="real"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_parent_and_child_added_in_one_flush_insert_in_dependency_order():
    """Regression: without ORM relationships SQLAlchemy may insert a child first.

    Bare ForeignKey columns do not establish mapper-level dependencies, so the
    unit of work had no reason to insert hatchery before batch.
    """
    init_engine("sqlite+pysqlite:///:memory:")
    s = get_session()
    s.add(Hatchery(hatchery_id="HX", provenance="real"))
    s.add(Batch(batch_id="BX", hatchery_id="HX", tank_id="T1", provenance="real"))
    s.commit()  # must not raise
    assert s.get(Batch, "BX").hatchery_id == "HX"
    s.close()
