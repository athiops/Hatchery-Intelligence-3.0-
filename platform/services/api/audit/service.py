"""Append-only audit trail (audit 16.5, Module 11).

There is deliberately no update or delete function in this module. Removing a
record is not a supported operation at any role, including administrator.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.tables import AuditEvent


def record_event(
    session: Session, *, actor: str, action: str, entity: str,
    entity_id: Optional[str] = None,
    before: Optional[dict[str, Any]] = None,
    after: Optional[dict[str, Any]] = None,
) -> AuditEvent:
    ev = AuditEvent(
        actor=actor, action=action, entity=entity, entity_id=entity_id,
        before=before, after=after, occurred_at=datetime.now(timezone.utc),
    )
    session.add(ev)
    session.flush()
    return ev


def list_events(session: Session, *, entity: str | None = None, limit: int = 100):
    stmt = select(AuditEvent).order_by(AuditEvent.event_id.desc()).limit(limit)
    if entity:
        stmt = stmt.where(AuditEvent.entity == entity)
    return list(session.scalars(stmt))
