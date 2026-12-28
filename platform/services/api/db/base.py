"""Engine and session plumbing.

PostgreSQL is the deployment target (packages/schema/ddl.sql). Tests run on SQLite
so the suite needs no server. The difference is not cosmetic and is documented in
docs/DEPLOYMENT.md: row-level security and the ENUM types are PostgreSQL-only, so
tenant isolation is additionally enforced in the repository layer and covered by
tests that run on both backends.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


_engine = None
_Session: sessionmaker | None = None


DB_URL_ENV = "HI_DB_URL"
_LEGACY_DB_URL_ENV = "HATCHERY_DB_URL"
_IN_MEMORY = "sqlite+pysqlite:///:memory:"


def resolve_db_url(url: str | None = None) -> str:
    """Decide which database to use, and refuse to guess in production.

    One name, HI_DB_URL, is canonical; HATCHERY_DB_URL is still read so an existing
    deployment keeps working, because two names for one setting is how a service
    ends up writing to a database nobody meant. When HI_ENV says production and
    neither is set, this raises instead of falling back to an in-memory database:
    a silent fallback there loses every write without an error.
    """
    if url:
        return url
    env_url = os.environ.get(DB_URL_ENV) or os.environ.get(_LEGACY_DB_URL_ENV)
    if env_url:
        return env_url
    if os.environ.get("HI_ENV", "development").lower() in {"production", "prod"}:
        raise RuntimeError(
            f"{DB_URL_ENV} is not set and HI_ENV is production. Refusing to start "
            "on an in-memory database, which would accept writes and lose them.")
    return _IN_MEMORY


def init_engine(url: str | None = None, echo: bool = False):
    global _engine, _Session
    url = resolve_db_url(url)
    kwargs = {"echo": echo, "future": True}
    if url.startswith("sqlite"):
        from sqlalchemy.pool import StaticPool
        kwargs.update(connect_args={"check_same_thread": False}, poolclass=StaticPool)
    _engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        # SQLite ignores CHECK constraints on foreign keys unless this is on.
        @event.listens_for(_engine, "connect")
        def _fk_on(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    _Session = sessionmaker(bind=_engine, expire_on_commit=False, future=True)
    Base.metadata.create_all(_engine)
    return _engine


def get_session() -> Session:
    if _Session is None:
        init_engine()
    assert _Session is not None
    return _Session()


@contextmanager
def session_scope() -> Iterator[Session]:
    s = get_session()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()
